"""Regression for English warnings observed on actual page and revenue reports.

Only synthetic Google replies are used: no credentials, real records, or network.
"""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from analytics_tool import page_analysis, publisher, report_display, report_scope
from analytics_tool.appearance import translate
from analytics_tool.site_profiles import make_profile


class LiveStatusLocalizationTests(unittest.TestCase):
    def setUp(self):
        self.profile = make_profile("İstanbul | AdSense: Bilinmiyor", "https://pilot.example/", "sc-domain:pilot.example",
                                    "properties/123", "accounts/pub-123", "pilot.example")
        self.name = self.profile["name"]
        self.today = datetime.now(timezone.utc).date()
        self.start, self.end = self.today - timedelta(days=10), self.today - timedelta(days=5)
        self.client = MagicMock()

    def test_page_empty_ads_complete_gsc_and_ga4(self):
        self.client.data.properties.return_value.runReport.return_value.execute.return_value = {
            "rows": [{"dimensionValues": [{"value": self.profile["url"]}], "metricValues": [{"value": "12"}]}],
            "rowCount": 1, "metadata": {"subjectToThresholding": True},
        }
        self.client.sc.searchanalytics.return_value.query.return_value.execute.return_value = {
            "rows": [{"keys": [self.profile["url"]], "clicks": 1, "impressions": 5, "ctr": .2, "position": 3}]}
        self.client.ads.accounts.return_value.reports.return_value.generate.return_value.execute.return_value = {
            "rows": [], "warnings": ["TÜRKÇE RAW"], "totalMatchedRows": "0"}
        with TemporaryDirectory() as folder:
            rows, statuses, currency = page_analysis.collect(
                self.client, self.profile, ("g", "s", "a", "pilot.example"), self.start, self.end,
                Path(folder) / "absent.sqlite")
        original = deepcopy(statuses)
        caption = report_display.page_report_status(self.name, str(self.start), str(self.end), statuses, "en")
        self.assertIn(self.name, caption)
        self.assertIn("GA4 may apply thresholding", caption)
        self.assertIn("Web search; top rows, coverage may be incomplete", caption)
        self.assertIn("No rows returned; zero was not assumed", caption)
        self.assertIn("AdSense API returned a warning", caption)
        self.assertIn("Page revenue is unknown. AdSense may filter pages", caption)
        self.assertIn("Technical: No history records", caption)
        self.assertNotIn("TÜRKÇE RAW", caption)
        self.assertEqual(statuses, original)
        self.assertIsNone(rows[0]["earnings"])
        self.assertIn("Satır dönmedi; sıfır varsayılmadı", statuses["AdSense"])
        self.assertEqual(json.loads(json.dumps(statuses, ensure_ascii=False)), statuses)
        scope = report_scope.page_model(statuses, (str(self.start), str(self.end)), profile=self.profile, rows=rows)
        self.assertIn("No rows returned; zero was not assumed", "\n".join(report_scope.format_lines(scope, lambda t: translate(t, "en"))))

    def test_publisher_warning_preserved_and_quality_still_incomplete(self):
        raw = "Özgün sağlayıcı uyarısı | GA4: Bilinmiyor · API uyarısı veya eksik sonuç"
        self.client.ads.accounts.return_value.policyIssues.return_value.list.return_value.execute.return_value = {}
        def generate(**kwargs):
            header = {"name": "ESTIMATED_EARNINGS", "currencyCode": "USD"}
            dimension = kwargs.get("dimensions", [])
            response = {"headers": ([{"name": dimension[0]}, header] if dimension else [header]),
                        "rows": ([{"cells": [{"value": "Türkçe grup"}, {"value": "5"}]}] if dimension else []),
                        "warnings": [raw]}
            if not dimension:
                response["totals"] = {"cells": [{"value": "12"}]}
            for k in ("startDate", "endDate"):
                response[k] = {key: kwargs[k + "_" + key] for key in ("year", "month", "day")}
            return SimpleNamespace(execute=lambda: response)
        self.client.ads.accounts.return_value.reports.return_value.generate.side_effect = generate
        data = publisher.collect(self.client, self.profile, (None, None, "a", "pilot.example"), self.start, self.end)
        original = deepcopy(data)
        english = report_display.revenue_status(data, "en", False)
        self.assertIn("Policy: No matching records; not a compliance guarantee", english)
        self.assertIn("Traffic source: 1 row · API warning or incomplete result: " + raw, english)
        self.assertIn("Selected revenue: Total received · API warning or incomplete result: " + raw, english)
        self.assertIn(self.name, english)
        self.assertEqual(data["breakdown"][0][1], "Türkçe grup")
        self.assertIn("Güvenilir değişim hesaplanamadı", data["comparison"])
        self.assertIsNone(data["change"])
        self.assertEqual(data, original)
        self.assertIn("API uyarısı veya eksik sonuç: " + raw, report_display.revenue_status(data, "tr", False))
        model = report_scope.publisher_model(data, profile=self.profile)
        self.assertIn("API warning or incomplete result: " + raw, "\n".join(report_scope.format_lines(model, lambda t: translate(t, "en"))))

    def test_opaque_legacy_text_not_reparsed(self):
        raw = "Satır dönmedi; sıfır varsayılmadı · API uyarısı veya eksik sonuç: özgün"
        self.assertIn(raw, report_display.page_report_status(self.name, "2026-01-01", "2026-01-07", {"GA4": raw}, "en"))

    def test_localized_prompt_templates_do_not_translate_profile_name(self):
        key = "Girilen URL ve Google mülk/hesap eşleştirmeleri size mi ait ve doğru mu?"
        self.assertEqual(translate(key, "tr"), key)
        self.assertIn("Do you own", translate(key, "en"))
        key = "{name} profili silinsin mi? Raporlar ve tarama geçmişi silinmez."
        self.assertIn(self.name, translate(key, "en").format(name=self.name))


if __name__ == "__main__":
    unittest.main()
