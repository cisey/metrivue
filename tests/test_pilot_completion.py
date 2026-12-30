"""Targeted regressions for Claude and Carbon's pilot findings."""
import datetime as dt
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch

import SiteHealth
from analytics_tool.app import App
from analytics_tool.config import save_config, load_config
from analytics_tool.formatting import comparison_is_complete, suppress_partial_deltas
from analytics_tool.google_api import GoogleClient
from analytics_tool.overview import build, demo
from analytics_tool.site_profiles import make_profile
from analytics_tool.technical import Crawl, same_request_url, request
from analytics_tool.exporters import build_markdown_report


class PilotCompletionTests(unittest.TestCase):
    def test_missing_current_clicks_are_action_not_zero(self):
        profile = make_profile("Pilot", "https://example.org/", "sc-domain:example.org")
        dates = ("2026-10-01", "2026-10-07", "2026-10-08", "2026-10-14")
        report = build(profile, traffic=dict(property=profile["sc"], dates=dates,
            rows=[("https://example.org/a", 1000, None, None),
                  ("https://example.org/b", 10, 12, 2)]))
        self.assertEqual(len(report["actions"]), 1)
        self.assertIn("1000 tıklama", report["actions"][0][3])
        self.assertIn("bilinmiyor", report["actions"][0][3])
        self.assertEqual(report["comparisons"][0]["current"], 12)
        self.assertEqual(report["comparisons"][0]["before"], 10)

    def test_unfinished_period_retains_raw_values(self):
        t = dt.date(2026, 12, 22)
        self.assertFalse(comparison_is_complete(t, t))
        self.assertTrue(comparison_is_complete(t-dt.timedelta(days=1), t))
        table = {"cols": [("Bu dönem", "int"), ("Önceki", "int"), ("Değişim", "delta")],
                 "rows": [[30, 100, -70]]}
        suppress_partial_deltas(table)
        self.assertEqual(table["rows"], [[30, 100, None]])
        self.assertIn("tamamlanmadı", table["notes"][0])

    def test_unicode_request_preserves_query_and_existing_escapes(self):
        url = "https://example.org/hakkımızda/iki kelime/%2F?q=çay &x=%20#frag"
        expected = "https://example.org/hakk%C4%B1m%C4%B1zda/iki%20kelime/%2F?q=%C3%A7ay%20&x=%20"
        self.assertEqual(SiteHealth.encode_http_url(url), expected)
        self.assertEqual(SiteHealth.encode_http_url(expected), expected)
        for bad in ("file:///tmp/a", "https://user@host/a", "https://host/a\n"):
            with self.assertRaises(ValueError):
                SiteHealth.encode_http_url(bad)
        response = MagicMock()
        response.__enter__.return_value = response
        response.getcode.return_value = 404
        response.headers = {}
        response.read.return_value = b""
        with patch("analytics_tool.technical.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = response
            self.assertEqual(request(url)[0], 404)
            self.assertEqual(opener.return_value.open.call_args.args[0].full_url, expected)

    def test_robots_none_and_root_canonical(self):
        host = "https://example.org"
        data = {host+"/robots.txt": (404, {}, b""), host: (200,
            {"Content-Type": "text/html", "X-Robots-Tag": "none"},
            b'<html><head><title>Home</title><meta name="robots" content="none"><link rel="canonical" href="https://example.org/"></head><h1>Home</h1></html>')}
        row = Crawl(host, transport=data.__getitem__, delay=0).audit(host, check_links=False)
        self.assertTrue(any("Meta noindex" in msg for _, msg in row["issues"]))
        self.assertTrue(any("X-Robots-Tag noindex" in msg for _, msg in row["issues"]))
        self.assertFalse(any("Canonical farklı" in msg for _, msg in row["issues"]))
        self.assertFalse(same_request_url(host+"/a", host+"/a/"))
        self.assertFalse(same_request_url(host+"/?m=1", host+"/"))

    def test_config_replace_failure_preserves_previous(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "ayarlar.json"
            save_config({"range": "Dün"}, p)
            with patch("analytics_tool.config.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    save_config({"range": "Bugün"}, p)
            self.assertEqual(load_config(p), {"range": "Dün"})
            self.assertEqual(list(Path(folder).iterdir()), [p])

    def test_adsense_site_discovery_failure_visible(self):
        ads = MagicMock()
        ads.accounts.return_value.list.return_value.execute.return_value = {
            "accounts": [{"name": "accounts/pub-1"}]}
        ads.accounts.return_value.sites.return_value.list.return_value.execute.side_effect = RuntimeError("private details")
        admin, sc = MagicMock(), MagicMock()
        admin.accountSummaries.return_value.list.return_value.execute.return_value = {}
        sc.sites.return_value.list.return_value.execute.return_value = {}
        client = GoogleClient(admin=admin, sc=sc, ads=ads)
        _, _, accounts, sites, notes = client.list_resources()
        self.assertTrue(accounts)
        self.assertEqual(sites, {"accounts/pub-1": []})
        self.assertIn("AdSense site listesi alınamadı", notes)
        self.assertNotIn("private details", notes)

    def test_fetch_cancel_preserves_completed_reports(self):
        app = Mock()
        app.fetch_stop = threading.Event()
        app.q = queue.Queue()
        def first(*args, **kwargs):
            app.fetch_stop.set()
            return {"cols": [("Metrik", "text")], "rows": [["A"]]}
        app.client.make_ga.side_effect = first
        s = dt.date(2026, 10, 1)
        App.fetch_worker(app, "properties/1", None, None, None, 0, s, s, s, s, False, "period", [])
        self.assertEqual(app.client.make_ga.call_count, 1)
        messages = list(app.q.queue)
        self.assertEqual(messages[-1][0], "done")
        self.assertEqual(messages[-1][2], 1)
        self.assertGreater(messages[-1][3], 1)
        self.assertTrue(any(m[0] == "table" for m in messages))

    def test_period_warning_and_export(self):
        report = demo()
        self.assertIn("dönemleri farklı", report["period_warning"])
        self.assertNotEqual(report["selected_periods"]["Trafik kaybı"], report["selected_periods"]["Sayfa performansı"])
        text = build_markdown_report({}, [], {"s": "2026-12-22", "e": "2026-12-22",
                                            "partial_period": True, "partial_report": "1/33 rapor"})
        self.assertIn("Eksik rapor", text)
        self.assertIn("tamamlanmadı", text)

    def test_turkish_density_display_does_not_change_english(self):
        en = "High ad density: 5 ads, ~200 words (~40 words per ad)"
        self.assertEqual(SiteHealth.display_finding(en, "en"), en)
        self.assertIn("Reklam yoğunluğu yüksek", SiteHealth.display_finding(en, "tr"))
