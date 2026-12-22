"""Only the new direct traffic and local Google account flows; synthetic responses."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from analytics_tool.google_api import install_desktop_secret, forget_local_token
from analytics_tool.traffic_loss import google_comparison, default_google_periods
from analytics_tool.site_profiles import make_profile
from analytics_tool.overview import build
from analytics_tool.tracking import History

PROP = "https://example.test/"
DATES = ("2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14")
TODAY = date(2026, 11, 18)

def item(path, clicks):
    return {"keys": [PROP + path], "clicks": clicks}

class GooglePilotFlow(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.query = self.client.sc.searchanalytics.return_value.query
        self.execute = self.query.return_value.execute

    def test_two_periods_exact_scope_missing_zero_and_source(self):
        self.execute.side_effect = [
            {"rows": [item("loss", 10), item("missing", 5), item("mobile?m=1", 8)]},
            {"rows": [item("loss", 0), item("new", 3), item("mobile", 2)]}]
        rows, note = google_comparison(self.client, PROP, DATES, TODAY)
        self.assertEqual(rows[0], (PROP+"loss", 10, 0, -10))
        self.assertTrue(all(r[3] is None for r in rows[1:]))
        self.assertIn("Google", note)
        self.assertEqual(self.query.call_count, 2)
        for call, start, end in zip(self.query.call_args_list, DATES[::2], DATES[1::2]):
            self.assertEqual(call.kwargs["siteUrl"], PROP)
            self.assertEqual(call.kwargs["body"], {"startDate": start, "endDate": end, "dimensions": ["page"],
                              "type": "web", "dataState": "final", "rowLimit": 5000})
        profile = make_profile("example", PROP, sc=PROP)
        traffic = dict(property=PROP, dates=DATES, rows=rows, source="google", notice=note, filter_label="web · final · sayfa")
        report = build(profile, traffic=traffic)
        self.assertEqual(report["actions"][0][1], "Search Console API")
        self.assertIn("API", report["actions"][0][-1])
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder)/"history.sqlite")
            db.import_metrics(profile, traffic)
            self.assertIn(("GSC API · web · final · sayfa", PROP+"loss", "tıklama"), db.series(profile))

    def test_incomplete_days_no_api_calls(self):
        with self.assertRaises(ValueError):
            google_comparison(self.client, PROP, DATES, date(2026,11,16))
        self.query.assert_not_called()
        self.assertEqual(default_google_periods(TODAY, 7), DATES)

    def test_reject_duplicates_or_foreign_property(self):
        for rows in ([item("x", 4), item("x", 5)], [{"keys": ["https://other.test/"], "clicks": 4}]):
            self.execute.side_effect = [{"rows": rows}]
            with self.assertRaises(ValueError):
                google_comparison(self.client, PROP, DATES, TODAY)

    def test_second_failure_is_not_a_zero_period(self):
        self.execute.side_effect = [{"rows": [item("loss", 10)]}, RuntimeError("unavailable")]
        with self.assertRaises(RuntimeError):
            google_comparison(self.client, PROP, DATES, TODAY)

    def test_import_and_forget_only_token(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, target, token, report = (root/p for p in ("download.json","client_secret.json","token.json","report.md"))
            target.write_text("old")
            source.write_text(json.dumps({"web": {"client_id":"dummy"}}))
            with self.assertRaisesRegex(ValueError, "Masaüstü"):
                install_desktop_secret(source, target)
            self.assertEqual(target.read_text(), "old")
            source.write_text(json.dumps({"installed": {"client_id":"dummy","client_secret":"dummy",
                              "auth_uri":"https://accounts.google.com/o/oauth2/auth","token_uri":"https://oauth2.googleapis.com/token"}}))
            install_desktop_secret(source, target)
            self.assertEqual(target.read_bytes(), source.read_bytes())
            good = target.read_bytes()
            malicious = json.loads(good)
            malicious["installed"]["token_uri"] = "https://other.test/token"
            source.write_text(json.dumps(malicious))
            with self.assertRaises(ValueError):
                install_desktop_secret(source, target)
            self.assertEqual(target.read_bytes(), good)
            self.assertEqual(list(root.glob(".oauth-*")), [])
            token.write_text("synthetic")
            report.write_text("keep")
            forget_local_token(token)
            forget_local_token(token)
            self.assertFalse(token.exists())
            self.assertTrue(target.exists())
            self.assertEqual(report.read_text(), "keep")

if __name__ == "__main__":
    unittest.main()
