import ssl
import unittest
from urllib.error import URLError
from unittest.mock import patch

import SiteHealth
from analytics_tool.appearance import translate, metric_count_text
from analytics_tool.config import GA_REPORTS, SC_REPORTS, AD_REPORTS, COMBO_NAME
from analytics_tool.formatting import sort_report_rows


class ReportPolishTests(unittest.TestCase):
    def test_sort_keeps_direction_metadata_and_unknown_last(self):
        table = {"rows": [["Oturum", "12", "10", 20], ["Hemen çıkma", "%40", "%50", -20],
                          ["Kullanıcı", "", "10", None]], "row_invert": [False, True, False]}
        for reverse in (False, True):
            sort_report_rows(table, 3, reverse)
            self.assertEqual(table["rows"][-1][0], "Kullanıcı")
            self.assertEqual(dict((row[0], flag) for row, flag in zip(table["rows"], table["row_invert"])),
                             {"Oturum": False, "Hemen çıkma": True, "Kullanıcı": False})
        sort_report_rows(table, 0)
        self.assertEqual(table["rows"][0][0], "Hemen çıkma")
        self.assertTrue(table["row_invert"][0])

    def test_unknown_stays_last_in_normal_report(self):
        table = {"rows": [["a", None], ["b", 0], ["c", 2]]}
        sort_report_rows(table, 1, True)
        self.assertEqual(table["rows"], [["c", 2], ["b", 0], ["a", None]])
        self.assertNotIn("row_invert", table)

    def test_report_translation_preserves_identifiers(self):
        names = [prefix + r["name"] for prefix, reps in (("GA · ", GA_REPORTS), ("SC · ", SC_REPORTS), ("AD · ", AD_REPORTS)) for r in reps]
        names.append(COMBO_NAME)
        untranslated_allowed = {"AD · Site", "AD · Platform"}
        self.assertEqual(len(names), 33)
        for name in names:
            self.assertEqual(translate(name, "tr"), name)
            if name not in untranslated_allowed:
                self.assertNotEqual(translate(name, "en"), name, name)
        self.assertEqual(translate("GA · Özet", "en"), "GA · Summary")
        self.assertEqual(translate("Önceki Gösterim", "en"), "Previous Impressions")
        self.assertEqual(translate("Değişim Tıklama", "en"), "Change Clicks")
        self.assertEqual(translate("Hemen çıkma (Yetki yok)", "en"), "Bounce rate (No access)")
        self.assertEqual(translate("https://example.com/Özet", "en"), "https://example.com/Özet")
        self.assertEqual(metric_count_text(3, ["API kanıtı"], "en"),
                         "3 rows · Blank means unknown (not zero)\nAPI kanıtı")

    def test_tls_hint_without_disabling_validation_or_concluding_site_fault(self):
        error = URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))
        with patch("SiteHealth.fetch", side_effect=error) as fetch:
            findings = SiteHealth.run_check("https://example.com")
        fetch.assert_called_once_with("https://example.com")
        self.assertIn(("info", SiteHealth.TLS_CONTEXT_HINT), findings)
        self.assertIn(("score_gray", "★ SPEED SCORE: NOT MEASURED — page could not be opened"), findings)
        self.assertIn("site hatası kesinleşmedi", SiteHealth.display_finding(SiteHealth.TLS_CONTEXT_HINT, "tr"))
        with patch("SiteHealth.fetch", side_effect=OSError("connection timeout")):
            findings = SiteHealth.run_check("https://example.com")
        self.assertNotIn(("info", SiteHealth.TLS_CONTEXT_HINT), findings)


    def test_separate_tls_probe_and_overview_context(self):
        from test_sitehealth import _article_html, _make_fetch_response
        from analytics_tool.overview import build
        from analytics_tool.integration import scan_snapshot
        from analytics_tool.site_profiles import make_profile
        url = "https://example.com/"
        def fetch(target, timeout=20):
            body = "User-agent: *\nAllow: /" if target.endswith("/robots.txt") else _article_html()
            return dict(_make_fetch_response(body, target), status=200)
        with patch("SiteHealth.fetch", side_effect=fetch), patch("SiteHealth.check_ssl", return_value={
            "ok": False, "error": "certificate verification failed: unable to get local issuer certificate"
        }):
            findings = SiteHealth.run_check(url, mode="general")
        self.assertFalse(any("SSL certificate invalid" in msg for _, msg in findings))
        self.assertIn(("info", SiteHealth.TLS_CONTEXT_HINT), findings)
        self.assertTrue(any(msg.startswith("✖ TLS verification failed on this connection:") for _, msg in findings))
        report = build(make_profile("Example", url), health=scan_snapshot(url, "general", findings))
        action = next(row for row in report["actions"] if row[3].startswith("✖ TLS verification failed"))
        self.assertIn("site hatası kesinleşmedi", action[4])
        self.assertIn("Doğrulama atlanmadı", action[4])
