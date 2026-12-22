"""Focused tests for URL identity, optional source data and report scope."""
from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from analytics_tool.page_analysis import collect, demo, joined_pages, unique_rows, latest_history, row_values
from analytics_tool.site_profiles import make_profile
from analytics_tool.traffic_loss import remember_scan, sample_scan


class PageAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.profile = make_profile("Example", "https://pilot.example/rehber", "sc-domain:pilot.example",
                                    "properties/123", "accounts/pub-123", "pilot.example")

    def test_exact_join_missing_vs_zero(self):
        rows, _, currency = demo()
        result = {r["url"]: r for r in rows}
        self.assertEqual(result["https://pilot.example/rehber"]["clicks"], Decimal(700))
        mobile = result["https://pilot.example/rehber?m=1"]
        self.assertIsNone(mobile["clicks"])
        self.assertIsNone(mobile["earnings"])
        zero = result["https://pilot.example/kelimeler"]
        self.assertEqual(zero["clicks"], Decimal(0))
        self.assertEqual(zero["earnings"], Decimal(0))
        self.assertIn("0.00 USD", row_values(zero, currency))

    def test_outside_scope_duplicates_and_non_numeric(self):
        url = self.profile["url"]
        data, excluded, duplicates = unique_rows(
            [(url, ["5"]), (url, ["6"]), ("https://foreign.example/a", ["1"]),
             ("https://pilot.example/other", ["NaN"]), ("/relative", ["3"])], self.profile, 1)
        self.assertEqual(excluded, 2)
        self.assertEqual(duplicates, 1)
        self.assertNotIn(url, data)
        self.assertIsNone(data["https://pilot.example/other"][0])

    def test_independent_sources_and_explicit_adsense_site(self):
        client = Mock()
        url = self.profile["url"]
        run = client.data.properties.return_value.runReport
        run.return_value.execute.return_value = {
            "rows": [{"dimensionValues": [{"value": url}], "metricValues": [{"value": "12"}]}],
            "rowCount": 1,
        }
        sc = client.sc.searchanalytics.return_value.query
        sc.return_value.execute.side_effect = RuntimeError("unavailable")
        ads = client.ads.accounts.return_value.reports.return_value.generate
        ads.return_value.execute.return_value = {
            "rows": [{"cells": [{"value": url}, {"value": "0"}]}],
            "headers": [{"name": "PAGE_URL"}, {"name": "ESTIMATED_EARNINGS", "currencyCode": "TRY"}],
            "totalMatchedRows": "1",
        }
        with tempfile.TemporaryDirectory() as d:
            rows, statuses, currency = collect(client, self.profile, ("g", "s", "a", "pilot.example"),
                                              date(2026, 12, 1), date(2026, 12, 7), Path(d) / "absent.sqlite")
        self.assertEqual(rows[0]["views"], Decimal(12))
        self.assertEqual(rows[0]["earnings"], Decimal(0))
        self.assertIsNone(rows[0]["clicks"])
        self.assertEqual(currency, "TRY")
        self.assertIn("Alınamadı", statuses["GSC"])
        self.assertEqual(run.call_args.kwargs["body"]["dimensions"], [{"name": "pageLocation"}])
        self.assertEqual(ads.call_args.kwargs["filters"], ["OWNED_SITE_DOMAIN_NAME==pilot.example"])
        self.assertEqual(ads.call_args.kwargs["dimensions"], ["PAGE_URL"])

    def test_truncated_ga_and_recent_adsense(self):
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date()
        client = Mock()
        url = self.profile["url"]
        client.data.properties.return_value.runReport.return_value.execute.return_value = {
            "metadata": {"dataTruncationReasons": [{"truncationType": "DATA_TRUNCATION_TYPE_DATE_RANGE"}]},
            "rows": [{"dimensionValues": [{"value": url}], "metricValues": [{"value": "20"}]}]}
        with tempfile.TemporaryDirectory() as d:
            rows, statuses, currency = collect(client, self.profile, ("g", None, "a", "pilot.example"),
                                               today, today, Path(d) / "absent.sqlite")
        self.assertIn("veri kesintisi", statuses["GA4"])
        self.assertIn("3 gün", statuses["AdSense"])
        self.assertIsNone(rows[0]["earnings"])
        self.assertIsNone(currency)
        client.ads.accounts.assert_not_called()

    def test_no_unconfirmed_api_calls(self):
        client = Mock()
        with tempfile.TemporaryDirectory() as d:
            rows, statuses, _ = collect(client, self.profile, (None, None, "account", None),
                                       date(2026, 12, 1), date(2026, 12, 7), Path(d) / "absent.sqlite")
        self.assertEqual(client.mock_calls, [])
        self.assertEqual(statuses["AdSense"], "Google kaynağı erişilemiyor")
        self.assertIsNone(rows[0]["earnings"])

    def test_history_exact_url_and_timestamp(self):
        url = self.profile["url"]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.sqlite"
            record = sample_scan(url)
            remember_scan(path, record)
            remember_scan(path, dict(record, url="https://foreign.example/rehber"))
            history = latest_history(path, self.profile)
            rows = joined_pages(self.profile, {url+"?m=1": (Decimal(3),)}, {}, {}, history)
            row = {r["url"]: r for r in rows}
            self.assertEqual(row[url]["scan"]["scanned_at"], record["scanned_at"])
            self.assertIsNone(row[url+"?m=1"]["scan"])
