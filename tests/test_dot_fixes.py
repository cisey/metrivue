import csv
import unittest
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

from analytics_tool.config import MS
from analytics_tool.exporters import export_markdown_report, export_table_csv
from analytics_tool.formatting import compose
from analytics_tool.google_api import GoogleClient, parse_ga_response
from analytics_tool.publisher import collect, validate_closed_period


class DotFixes(unittest.TestCase):
    def test_restricted_ga_dual_and_csv(self):
        response = {
            "metricHeaders": [{"name": "totalAdRevenue"}, {"name": "sessions"}],
            "dimensionHeaders": [{"name": "dateRange"}],
            "metadata": {"schemaRestrictionResponse": {"activeMetricRestrictions": [
                {"metricName": "totalAdRevenue", "restrictedMetricTypes": ["REVENUE_DATA"]}]}},
            "rows": [{"dimensionValues": [{"value": period}],
                      "metricValues": [{"value": "0"}, {"value": amount}]}
                     for period, amount in [("cur", "0"), ("prev", "10")]]
        }
        cur, prev = parse_ga_response(response, [], dual=True)
        rep = {"dims": [], "mets": ["totalAdRevenue", "sessions"]}
        table = compose(rep, [], [MS[m] for m in rep["mets"]], cur, prev)
        self.assertEqual(table["rows"][0], ["Reklam geliri (Yetki yok)", "", "", None])
        self.assertEqual(table["rows"][1][-1], -100)
        self.assertIn("Yetki yok", table["notes"][0])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.csv"
            export_table_csv(table, str(path))
            with path.open(encoding="utf-8-sig") as stream:
                rows = list(csv.reader(stream, delimiter=";"))
            self.assertEqual(rows[1][1:4], ["", "", ""])
            self.assertIn("Yetki yok", rows[1][-1])

    def test_incomplete_metadata_suppresses_comparison(self):
        response = {"metadata": {"subjectToThresholding": True, "samplingMetadatas": [{}]},
                    "rowCount": 2, "rows": [{"metricValues": [{"value": "2"}]}]}
        cur = parse_ga_response(response, [], metric_names=["sessions"])
        table = compose({"dims": [], "mets": ["sessions"]}, [], [MS["sessions"]], cur, {(): [10]})
        self.assertIsNone(table["rows"][0][-1])
        self.assertEqual(len(table["notes"]), 3)

    def test_ga_date_truncation_suppresses_change(self):
        response = {"metadata": {"dataTruncationReasons": [{"truncationType": "DATA_TRUNCATION_TYPE_DATE_RANGE"}]},
                    "dimensionHeaders": [{"name": "dateRange"}],
                    "rows": [{"dimensionValues": [{"value": period}], "metricValues": [{"value": value}]}
                             for period, value in (("cur", "20"), ("prev", "100"))]}
        cur, prev = parse_ga_response(response, [], dual=True, metric_names=["sessions"])
        table = compose({"dims": [], "mets": ["sessions"]}, [], [MS["sessions"]], cur, prev)
        self.assertIsNone(table["rows"][0][-1])
        self.assertIn("veri kesintisi", " ".join(table["notes"]))

    def test_adsense_warning_propagation(self):
        ads = MagicMock()
        ads.accounts.return_value.reports.return_value.generate.return_value.execute.return_value = {
            "warnings": ["partial"], "totals": {"cells": [{"value": "20"}]}}
        client = GoogleClient(ads=ads)
        rep = {"dims": [], "mets": [("ESTIMATED_EARNINGS", "Kazanç", "money")]}
        old = date(2026, 11, 1)
        table = client.make_ad(rep, "acct", (old, old), (old, old))
        self.assertIsNone(table["rows"][0][-1])
        self.assertIn("API uyarısı", table["notes"][0])

    def test_recent_adsense_rejected_before_requests(self):
        today = datetime.now(timezone.utc).date()
        client = GoogleClient(ads=MagicMock())
        for end in (today, today - timedelta(days=1), today - timedelta(days=2)):
            with self.assertRaisesRegex(ValueError, "3 gün"):
                collect(client, {}, (), end, end)
        client.ads.accounts.assert_not_called()
        validate_closed_period(today - timedelta(days=3))

    def test_markdown_never_overwrites_and_escapes(self):
        info = {"prop": "Example", "s": date(2026, 11, 1), "e": date(2026, 11, 7),
                "site": '<script>alert(1)</script>'}
        name = "Test"
        first = {name: {"cols": [("X", "text")], "rows": [["a|b"]], "notes": ["Yetki yok"]}}
        second = {name: {"cols": [("X", "text")], "rows": [["changed"]]}}
        with TemporaryDirectory() as folder:
            a = Path(export_markdown_report(first, [name], info, out_dir=folder))
            original = a.read_text(encoding="utf-8")
            b = Path(export_markdown_report(second, [name], info, out_dir=folder))
            self.assertNotEqual(a, b)
            self.assertEqual(original, a.read_text(encoding="utf-8"))
            self.assertIn("&lt;script&gt;", original)
            self.assertIn(r"a\|b", original)
            self.assertIn("Yetki yok", original)

    def test_combo_requires_verified_scope_and_timezone(self):
        day = date(2026, 11, 1)
        key = (day.isoformat(),)
        cache = {"ga_split_daily": ({key: [100]}, {key: [10]}), "ad_daily": {key: [5, 80]}}
        table = GoogleClient().make_combo("prop", "acct", (day, day), ad_site="example.com", cache=cache)
        self.assertEqual(table["rows"][0][1:5], [100, 10, 80, 5])
        self.assertIsNone(table["rows"][0][-1])
        self.assertIn("saat dilimi", table["notes"][0])
