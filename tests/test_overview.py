import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from analytics_tool.overview import build, demo, markdown, html_report, save_reports
from analytics_tool.site_profiles import make_profile
from analytics_tool.publisher import demo as publisher_demo
from analytics_tool.page_analysis import demo as page_demo

PROFILE = make_profile("Pilot", "https://pilot.example/", "sc-domain:pilot.example",
                       ad_account="accounts/pub-123", ad_domain="pilot.example")


class OverviewTests(unittest.TestCase):
    def test_demo_complete_and_separate(self):
        report = demo()
        self.assertTrue(report["sample"])
        sources = {r[1] for r in report["actions"]}
        self.assertTrue({"AdSense resmî", "AdSense gelir", "Teknik SEO", "GSC CTR fırsatı", "Search Console CSV"} <= sources)
        losses = [r for r in report["actions"] if r[1] == "Search Console CSV"]
        self.assertIn("Aynı URL teknik bulgusu", next(r[3] for r in losses if r[2].endswith("/rehber")))
        self.assertNotIn("Aynı URL teknik bulgusu", next(r[3] for r in losses if r[2].endswith("?lang=en")))
        self.assertIn("Kesin neden değildir", losses[0][4])

    def test_single_scan_exact_url_and_previous_separate(self):
        from analytics_tool.traffic_loss import sample_scan
        url = PROFILE["url"] + "rehber"
        record = sample_scan(url)
        record["previous"] = dict(record, scanned_at="2026-11-01T00:00:00+00:00", robots=(), x_robots=())
        traffic = dict(property=PROFILE["sc"], dates=("a","b","c","d"),
                       rows=[(url,100,20,-80),(url+"?m=1",100,20,-80)])
        report = build(PROFILE, traffic=traffic, single_records=[record])
        loss = {r[2]:r[3] for r in report["actions"]}
        self.assertIn("noindex", loss[url])
        self.assertNotIn("noindex", loss[url+"?m=1"])
        self.assertIn("noindex", markdown(report))
        self.assertIn("Önceki tarama UTC", markdown(report))
        self.assertIn("2026-11-01T00:00:00", html_report(report))
        rows, _, currency = page_demo()
        report = build(PROFILE, traffic=traffic, page=dict(rows=rows,currency=currency,caption="Ayrı"))
        self.assertIn("noindex", next(r[3] for r in report["actions"] if r[2]==url))

    def test_missing_and_wrong_scope(self):
        pub = publisher_demo()
        pub["site"] = "other.example"
        report = build(PROFILE, traffic=dict(property="sc-domain:other.example", dates=("a", "b", "c", "d"),
                          rows=[("https://other.example/", 100, 0, -100)]), publisher=pub)
        self.assertFalse(report["actions"])
        self.assertFalse(report["sections"])
        self.assertIn("Veri yüklenmedi", markdown(report))

    def test_ctr_requirements_and_missing_vs_zero(self):
        rows, _, currency = page_demo()
        r = next(r for r in rows if r["url"].endswith("/rehber"))
        r.update(impressions=Decimal(100), ctr=Decimal(0), position=Decimal(4), clicks=Decimal(0))
        report = build(PROFILE, page=dict(rows=rows, currency=currency, caption="2026-11-01–07"))
        self.assertEqual(sum(row[1] == "GSC CTR fırsatı" for row in report["actions"]), 2)
        r["ctr"] = None
        report = build(PROFILE, page=dict(rows=rows, currency=currency, caption="2026-11-01–07"))
        self.assertEqual(sum(row[1] == "GSC CTR fırsatı" for row in report["actions"]), 1)
        self.assertIn("Bilinmiyor", markdown(report))

    def test_report_safe_and_local_unique(self):
        report = build(PROFILE, health=dict(url=PROFILE["url"], scanned_at="test", mode="auto",
                       findings=[("bad", "<script>alert(1)</script> | [link](evil)")]))
        md, html = markdown(report), html_report(report)
        self.assertNotIn("<script>", md)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn(r"\|", md)
        with tempfile.TemporaryDirectory() as folder:
            first, second = save_reports(report, folder), save_reports(report, folder)
            self.assertEqual(len(set(first + second)), 4)
            self.assertEqual(first[0].read_text(encoding="utf-8"), md)
            self.assertTrue(first[1].read_text(encoding="utf-8").startswith("<!doctype html>"))

    def test_priority_and_no_fake_policy(self):
        report = build(PROFILE, publisher=publisher_demo())
        self.assertEqual(report["actions"][0][0], 3)
        pub = publisher_demo()
        pub["policy"] = []
        pub["change"] = None
        report = build(PROFILE, publisher=pub)
        self.assertFalse(report["actions"])
        self.assertIn("sorunsuzluk anlamına gelmez", markdown(report))


if __name__ == "__main__":
    unittest.main()
