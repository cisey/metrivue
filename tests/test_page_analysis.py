"""Focused tests for URL identity, optional source data and report scope."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from analytics_tool.formatting import fmt, sort_report_rows

from analytics_tool.page_analysis import adsense_error_reason, collect, demo, joined_pages, unique_rows, latest_history, row_values
from analytics_tool.site_profiles import make_profile
from analytics_tool.traffic_loss import remember_scan, sample_scan


def dated(response, today):
    for key, days in (("startDate", 10), ("endDate", 5)):
        day = today - timedelta(days=days)
        response[key] = dict(year=day.year, month=day.month, day=day.day)
    return response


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
        today = datetime.now(timezone.utc).date()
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
        dated(ads.return_value.execute.return_value, today)
        with tempfile.TemporaryDirectory() as d:
            rows, statuses, currency = collect(client, self.profile, ("g", "s", "a", "pilot.example"),
                                              today - timedelta(days=10), today - timedelta(days=5),
                                              Path(d) / "absent.sqlite")
        self.assertEqual(rows[0]["views"], Decimal(12))
        self.assertEqual(rows[0]["earnings"], Decimal(0))
        self.assertIsNone(rows[0]["clicks"])
        self.assertEqual(currency, "TRY")
        self.assertIn("Alınamadı", statuses["GSC"])
        self.assertEqual(run.call_args.kwargs["body"]["dimensions"], [{"name": "pageLocation"}])
        self.assertEqual(ads.call_args.kwargs["filters"], ["DOMAIN_CODE==pilot.example"])
        self.assertEqual(statuses["AdSense"], "1 URL")
        self.assertEqual(ads.call_args.kwargs["dimensions"], ["PAGE_URL"])
        self.assertEqual(ads.call_args.kwargs["metrics"], ["ESTIMATED_EARNINGS"])

    def collect_ads(self, response, expected_calls=1):
        today = datetime.now(timezone.utc).date()
        client = Mock()
        generate = client.ads.accounts.return_value.reports.return_value.generate
        generate.return_value.execute.return_value = dated(response, today)
        with tempfile.TemporaryDirectory() as directory:
            rows, statuses, _ = collect(
                client, self.profile, (None, None, "a", "pilot.example"),
                today - timedelta(days=10), today - timedelta(days=5), Path(directory) / "absent.sqlite")
        self.assertEqual(generate.call_count, expected_calls)
        return rows, statuses["AdSense"]

    def test_ads_empty_with_and_without_warning(self):
        for warnings in ([], ["mock-warning"]):
            with self.subTest(warnings=warnings):
                rows, status = self.collect_ads({"totalMatchedRows": "0", "warnings": warnings})
                self.assertIsNone(rows[0]["earnings"])
                self.assertIn("Satır dönmedi", status)
                self.assertIn("düşük trafik", status)
                self.assertEqual("uyarı" in status, bool(warnings))
                self.assertNotIn("mock-warning", status)

    def test_ads_partial_keeps_only_exact_host(self):
        urls = [self.profile["url"], "https://other.pilot.example/a", "https://foreign.example/",
                "/relative", "https://user@pilot.example/a"]
        rows, status = self.collect_ads({
            "rows": [{"cells": [{"value": url}, {"value": "2.50"}]} for url in urls],
            "totalMatchedRows": "6", "warnings": ["mock-warning"],
        })
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["earnings"], Decimal("2.50"))
        self.assertIn("4 kapsam/biçim dışı", status)
        self.assertIn("Kısmi sonuç", status)
        self.assertIn("Kesilmiş sonuç", status)
        self.assertNotIn("mock-warning", status)

    def test_ads_wrong_host_only_is_unknown(self):
        rows, status = self.collect_ads({
            "rows": [{"cells": [{"value": "https://other.pilot.example/"}, {"value": "1"}]}]})
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["earnings"])
        self.assertIn("Geçerli sayfa satırı yok", status)
        self.assertNotIn("düşük trafik", status)

    def test_ads_parent_domain_does_not_expand_scope(self):
        self.profile["url"] = "https://www.pilot.example/"
        rows, status = self.collect_ads({}, expected_calls=0)
        self.assertIsNone(rows[0]["earnings"])
        self.assertIn("Sorgulanmadı", status)
        self.assertIn("eşleştirilemedi", status)

    def test_page_revenue_outside_window_or_rejected_is_unknown(self):
        today = datetime.now(timezone.utc).date()
        client = Mock()
        error = RuntimeError("private response")
        error.resp = Mock(status=400)
        error.content = (b'{"error":{"message":"https://private.example/accounts/pub-123?token=private",'
                         b'"details":[{"reason":"private"}],"status":"INVALID_ARGUMENT"}}')
        ads = client.ads.accounts.return_value.reports.return_value.generate
        ads.return_value.execute.side_effect = error
        client.sc.searchanalytics.return_value.query.return_value.execute.return_value = {
            "rows": [{"keys": [self.profile["url"]], "position": 4.56789}]}
        with tempfile.TemporaryDirectory() as d:
            for days, message in [(31, "30 gün"), (10, "HTTP 400")]:
                rows, statuses, currency = collect(
                    client, self.profile, (None, "s", "a", "pilot.example"),
                    today - timedelta(days=days), today - timedelta(days=5), Path(d) / "absent.sqlite")
                self.assertIn(message, statuses["AdSense"])
                self.assertNotIn("private", statuses["AdSense"])
                self.assertIsNone(rows[0]["earnings"])
                self.assertIsNone(currency)
                self.assertEqual(row_values(rows[0], currency)[4], "4.57")
                self.assertEqual(rows[0]["position"], Decimal("4.56789"))
                if days == 31:
                    ads.assert_not_called()
        ads.assert_called_once()
        self.assertEqual(statuses["AdSense"], "Alınamadı (HTTP 400) · Geçersiz istek parametresi "
                         "(INVALID_ARGUMENT) · Sayfa geliri bilinmiyor.")

    def test_adsense_error_reason_only_displays_known_codes(self):
        error = RuntimeError("private")
        error.content = b'{"error":{"errors":[{"reason":"invalidParameter","location":"private"}]}}'
        self.assertEqual(adsense_error_reason(error), "Geçersiz parametre (invalidParameter)")
        error.content = (
            b'{"error":{"status":"INVALID_ARGUMENT",'
            b'"message":"Unsupported combination of dimension PAGE_URL and filter https://private.example",'
            b'"details":[{"fieldViolations":[{"field":"filters[0].field","description":"private secret"},'
            b'{"field":"privateField","description":"secret"}]}]}}'
        )
        reason = adsense_error_reason(error)
        self.assertEqual(reason, "Boyut/filtre kombinasyonu uyumsuz (INVALID_ARGUMENT) · alan: filters")
        self.assertNotIn("private", reason)
        self.assertNotIn("secret", reason)
        error.content = (
            b'{"error":{"message":"Invalid combination of dimensions",'
            b'"details":[{"fieldViolations":[{"field":"dimensions.name","description":"secret"}]}]}}'
        )
        self.assertEqual(adsense_error_reason(error), "Boyut/filtre kombinasyonu uyumsuz · alan: dimensions")
        for content in (b"private", b'{"error":{"status":"TOKEN_PRIVATE","message":"private"}}',
                        b'{"error":{"details":[{"reason":[]}],"status":{}}}'):
            error.content = content
            self.assertEqual(adsense_error_reason(error), "Hata nedeni bilinmiyor")

    def test_skipped_sources_and_29_day_utc_buffer(self):
        today = datetime.now(timezone.utc).date()
        client = Mock()
        client.ads.accounts.return_value.reports.return_value.generate.return_value.execute.return_value = {
            "rows": [],
            "headers": [{"name": "PAGE_URL"}, {"name": "ESTIMATED_EARNINGS", "currencyCode": "USD"}],
        }
        client.sc.searchanalytics.return_value.query.return_value.execute.return_value = {"rows": []}
        with tempfile.TemporaryDirectory() as d:
            _, statuses_30, _ = collect(
                client, self.profile, (None, "s", "a", "pilot.example"),
                today - timedelta(days=30), today - timedelta(days=5), Path(d) / "absent.sqlite")
            self.assertTrue(statuses_30["AdSense"].startswith("Sorgulanmadı · "))
            self.assertIn("30 gün", statuses_30["AdSense"])
            self.assertIn("29 gün UTC", statuses_30["AdSense"])
            self.assertNotIn("Satır dönmedi", statuses_30["AdSense"])
            client.ads.accounts.assert_not_called()

            _, statuses_29, _ = collect(
                client, self.profile, (None, "s", "a", "pilot.example"),
                today - timedelta(days=29), today - timedelta(days=5), Path(d) / "absent.sqlite")
            client.ads.accounts.return_value.reports.return_value.generate.assert_called_once()
            self.assertNotIn("Sorgulanmadı", statuses_29["AdSense"])

            _, statuses_recent_gsc, _ = collect(
                client, self.profile, (None, "s", None, None),
                today, today, Path(d) / "absent.sqlite")
            self.assertTrue(statuses_recent_gsc["GSC"].startswith("Sorgulanmadı · "))
            self.assertNotIn("Satır dönmedi", statuses_recent_gsc["GSC"])

    def test_gsc_5000_row_cap_warning(self):
        today = datetime.now(timezone.utc).date()
        client = Mock()
        url = self.profile["url"]
        client.sc.searchanalytics.return_value.query.return_value.execute.return_value = {
            "rows": [{"keys": [f"{url}/{i}"], "clicks": 1, "impressions": 10, "ctr": 0.1, "position": 5.0}
                     for i in range(5000)]
        }
        with tempfile.TemporaryDirectory() as d:
            _, statuses, _ = collect(
                client, self.profile, (None, "s", None, None),
                today - timedelta(days=10), today - timedelta(days=5), Path(d) / "absent.sqlite")
        self.assertIn("5.000 satır sınırına ulaşıldı; sonuçlar eksik olabilir", statuses["GSC"])

    def test_position_sort_uses_unrounded_numbers(self):
        self.assertEqual(fmt("pos", 5.405), fmt("pos", Decimal("5.405")))
        table = {"rows": [[10.2], [2.344], [None], [2.341]]}
        sort_report_rows(table, 0)
        self.assertEqual(table["rows"], [[2.341], [2.344], [10.2], [None]])
        self.assertEqual([fmt("pos", row[0]) for row in table["rows"]], ["2,34", "2,34", "10,2", ""])

    def test_truncated_ga_and_recent_adsense(self):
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
