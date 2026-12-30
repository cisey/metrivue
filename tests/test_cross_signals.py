import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import SiteHealth
from test_sitehealth import _article_html, _make_fetch_response

from analytics_tool.cross_signals import publisher_check, query_overlap, sitemap_difference
from analytics_tool.integration import scan_snapshot
from analytics_tool.overview import build
from analytics_tool.site_profiles import make_profile
from analytics_tool.technical import Crawl

HOST = "https://example.com"
PROFILE = make_profile("Example", HOST + "/", "sc-domain:example.com",
                       ad_account="accounts/pub-1234567890123456", ad_domain="example.com")
EXPECTED = "pub-1234567890123456"
OTHER = "pub-9876543210987654"
QUERY_COLS = [("Sorgu", "text"), ("Sayfa", "text"), ("Tıklama", "int"),
              ("Gösterim", "int"), ("TO (CTR)", "pct"), ("Ort. sıra", "pos")]
PAGE_COLS = QUERY_COLS[1:]


class CrossSignalTests(unittest.TestCase):
    def snapshot(self, **updates):
        ev = dict(final_url=HOST + "/", page_status=200, html_publishers=(EXPECTED,),
                  ads_txt_state="read", ads_txt_url=HOST + "/ads.txt", ads_txt_publishers=(EXPECTED,))
        ev.update(updates)
        return scan_snapshot(HOST + "/", "auto", [], ev)

    def test_publisher_match_and_other_id_are_review_not_verdict(self):
        self.assertEqual(publisher_check(PROFILE, self.snapshot())["severity"], 0)
        mismatch = self.snapshot(html_publishers=(OTHER,), ads_txt_publishers=(OTHER,))
        report = build(PROFILE, health=mismatch)
        action = next(a for a in report["actions"] if a[1] == "AdSense kimlik kontrolü")
        self.assertEqual(action[0], 3)
        self.assertIn("kesin gelir kaybı değildir", action[4])
        self.assertEqual(publisher_check(PROFILE, self.snapshot(html_publishers=(EXPECTED, OTHER)))["severity"], 0)

    def test_absent_html_cross_domain_and_blogger_not_mismatch(self):
        self.assertEqual(publisher_check(PROFILE, self.snapshot(html_publishers=(), ads_txt_state="blogger_skipped"))["severity"], 0)
        self.assertIsNone(publisher_check(PROFILE, self.snapshot(final_url="https://foreign.example/")))
        self.assertEqual(publisher_check(PROFILE, self.snapshot(ads_txt_url="https://foreign.example/ads.txt",
                                                               ads_txt_publishers=(OTHER,)))["severity"], 0)
        self.assertIsNone(publisher_check(PROFILE, self.snapshot(page_status=403)))

    def test_actual_scan_records_structured_publisher_evidence_without_extra_requests(self):
        html = _article_html(adsense=True)
        def fetch(url, timeout=20):
            body = (f"google.com, {EXPECTED}, DIRECT\ngoogle.com, {OTHER}, invalid" if url.endswith("/ads.txt")
                    else "User-agent: *\nAllow: /" if url.endswith("/robots.txt") else html)
            return dict(_make_fetch_response(body, url), status=200)
        ssl_ok = {"ok": True, "days_left": 70, "not_after": datetime(2027, 3, 1, tzinfo=timezone.utc), "expired": False,
                  "subject": "example.com", "issuer": "Test", "sans": ["example.com"]}
        with patch("SiteHealth.fetch", side_effect=fetch) as mock_fetch, patch("SiteHealth.check_ssl", return_value=ssl_ok):
            normal = SiteHealth.run_check(HOST + "/post")
            initial_calls = mock_fetch.call_count
            evidence = {}
            structured = SiteHealth.run_check(HOST + "/post", evidence=evidence)
        self.assertEqual(normal, structured)
        self.assertEqual(mock_fetch.call_count, initial_calls * 2)
        self.assertEqual(evidence["ads_txt_publishers"], (EXPECTED,))
        self.assertEqual(evidence["html_publishers"], (EXPECTED,))

    def test_overlap_ignores_variants_missing_and_outside_scope(self):
        table = dict(cols=QUERY_COLS, rows=[
            ["q", HOST+"/a", 1, 200, .005, 7.12678],
            ["q", HOST+"/a?m=1", 1, 150, .005, 8],
            ["q", HOST+"/b", 1, 120, .008, 9],
            ["q", HOST+"/missing", None, None, None, None],
            ["q", "https://other.example/c", 1, 1000, .01, 5],
            ["variant", HOST+"/x", 2, 400, .005, 8],
            ["variant", HOST+"/x?m=1", 2, 300, .005, 8],
        ])
        rows = query_overlap(PROFILE, table)
        self.assertEqual([r[0] for r in rows], ["q"])
        self.assertEqual([item[0] for item in rows[0][1]], [HOST+"/a", HOST+"/b"])
        report = build(PROFILE, query_report=dict(property=PROFILE["sc"], period=("2026-11-01","2026-11-07"), table=table))
        self.assertEqual(report["actions"][0][1], "GSC sorgu çakışması")
        overlap = next(section for section in report["sections"] if section[0] == "Sorgu çakışması adayları")
        self.assertEqual(overlap[3][0][-1], "7.13")
        self.assertIn("sıra 7.13", report["actions"][0][3])
        self.assertEqual(table["rows"][0][-1], 7.12678)
        self.assertFalse(build(PROFILE, query_report=dict(property="sc-domain:foreign.example", period=("a","b"), table=table))["actions"])

    def test_sitemap_seed_not_counted_and_missing_gsc_not_zero(self):
        data = {HOST+"/robots.txt": (200, {}, b"User-agent: *\nSitemap: https://example.com/sitemap.xml"),
                HOST+"/sitemap.xml": (200, {}, b"<urlset><url><loc>https://example.com/a</loc></url><url><loc>https://example.com/b</loc></url></urlset>")}
        crawler = Crawl(HOST+"/", delay=0, transport=data.__getitem__)
        urls, _ = crawler.discover()
        self.assertIn(HOST+"/", urls)
        evidence = crawler.sitemap_evidence
        self.assertNotIn(HOST+"/", evidence["urls"])
        self.assertTrue(evidence["complete"])
        table = dict(cols=PAGE_COLS, rows=[[HOST+"/", 5, 100, .05, 7], [HOST+"/a", 0, 0, 0, None]])
        diffs = sitemap_difference(PROFILE, evidence, table)
        by_url = {row[0]: row[1:] for row in diffs}
        self.assertEqual(by_url[HOST+"/"][0], "Okunan sitemap listesinde yok")
        self.assertEqual(by_url[HOST+"/a"][0], "Sıfır gösterim (dönen satır)")
        self.assertEqual(by_url[HOST+"/b"], ("GSC gösterimi bilinmiyor", None, None))
        source = dict(property=PROFILE["sc"], period=("a","b"), table=table, evidence=evidence)
        self.assertTrue(any(r[1] == "Sitemap / GSC" for r in build(PROFILE, sitemap_report=source)["actions"]))
        source["evidence"] = dict(evidence, complete=False)
        self.assertFalse(build(PROFILE, sitemap_report=source)["actions"])

    def test_partial_sitemap_does_not_claim_completeness(self):
        data = {HOST+"/robots.txt": (200, {}, b"User-agent: *\nSitemap: https://example.com/index.xml"),
                HOST+"/index.xml": (200, {}, b"<sitemapindex><sitemap><loc>https://example.com/child.xml</loc></sitemap></sitemapindex>")}
        crawler = Crawl(HOST+"/", budget=2, delay=0, transport=data.__getitem__)
        crawler.discover()
        self.assertFalse(crawler.sitemap_evidence["complete"])
        self.assertEqual(crawler.sitemap_evidence["read_urlsets"], 0)
