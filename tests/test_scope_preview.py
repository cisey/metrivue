"""Synthetic off-line tests for scope/quality panel and redacted AI brief preview."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import re
import tempfile
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import (ai_brief, ai_brief_ui, alerts, change_comparison, goals, report_scope,
                            weekly, weekly_report)
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate
from analytics_tool.google_api import GoogleClient
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.page_analysis_ui import PageAnalysisTab
from analytics_tool.publisher import demo as publisher_demo
from analytics_tool.publisher_ui import PublisherTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.technical import scoped
from analytics_tool.tracking import History, identity
from analytics_tool.weekly_ui import WeeklyWindow

DATES = ("2024-03-03", "2024-03-09", "2024-03-10", "2024-03-16")


def profile():
    return persisted_profile(make_profile(
        "PRIVATE-NAME-secret@example.com", "https://private.example/rehber",
        "sc-domain:private.example", "properties/987656789",
        "accounts/pub-123456789", "private.example",
    ))


def scopes(p):
    return {
        "GA4": (p["ga"], "all", "property_time", "Etc/UTC", tuple(weekly.GA)),
        "GSC": (p["sc"], "web", "final", "byProperty", "PT", "overall"),
        "AdSense": (p["ad_account"], p["ad_domain"], "ACCOUNT_TIME_ZONE"),
    }


def real_results(dates=DATES):
    p = profile()
    data = weekly.demo(dates)
    return {key: tuple(replace(t, scope=scopes(p)[key]) for t in pair)
            for key, pair in data.items()}


def distinctive_results():
    p = profile()
    data = {
        "GA4": (weekly.Total((11111, 33333, 44444), scope=scopes(p)["GA4"], period=DATES[:2]),
                weekly.Total((22222, 33334, 44445), scope=scopes(p)["GA4"], period=DATES[2:])),
        "GSC": (weekly.Total((8888, 55550, Decimal("16"), Decimal("3.456")),
                             scope=scopes(p)["GSC"], period=DATES[:2]),
                weekly.Total((9999, 55550, Decimal("18"), Decimal("3.4")),
                             scope=scopes(p)["GSC"], period=DATES[2:])),
        "AdSense": (
            weekly.Total((Decimal("98765.43"), 1000, 4567, 89, Decimal("98765.43"), Decimal("4.567")),
                         currency="USD", scope=scopes(p)["AdSense"], period=DATES[:2]),
            weekly.Total((Decimal("87654.32"), 2000, 6000, 100, Decimal("43827.16"), Decimal("3")),
                         currency="USD", scope=scopes(p)["AdSense"], period=DATES[2:]),
        ),
    }
    return data


def distinctive_inputs(p):
    secret_note = "SECRET-NOTE-URL https://private.example/q?token=SECRET-QUERY PRIVATE-NAME-secret@example.com TOKEN-ABC"
    notes = [("2024-03-12", "Tema", secret_note)] * 37
    base_event = {
        "kind": "Teknik olay", "source": "Yeni bulgu",
        "target": scoped(p["url"], p["url"] + "door?token=SECRET-QUERY#frag"),
        "event_time": "2024-03-12T09:00:00+00:00",
        "period_start": "2024-03-12", "period_end": "2024-03-12",
        "summary": "Yeni bulgu: Meta noindex sinyali (önceki: 2024-03-04)",
    }
    events = [base_event, dict(base_event, summary=secret_note,
                               target=scoped(p["url"], p["url"] + "other?q=SECRET-QUERY"))]
    goals_saved = {
        "ga_sessions": {"target": Decimal("33333"), "direction": "at_least", "currency": ""},
        "gsc_clicks": {"target": Decimal("8888"), "direction": "at_least", "currency": ""},
        "adsense_earnings": {"target": Decimal("123456.78"), "direction": "at_least", "currency": "USD"},
    }
    selected = ("https://private.example/q?SECRET-QUERY", "777", "888", "111")
    return notes, events, goals_saved, selected


class ScopeContractTests(unittest.TestCase):
    def test_weekly_scope_evidence_separates_requested_and_returned(self):
        p = profile()
        model = report_scope.weekly_model(p, DATES, real_results())
        by_source = {row["source"]: row for row in model["sources"]}
        for source in ("GA4", "GSC"):
            self.assertIsNone(by_source[source]["prev"]["returned_dates"])
            self.assertIsNone(by_source[source]["cur"]["returned_dates"])
            self.assertEqual(by_source[source]["prev"]["bound_dates"], DATES[:2])
            self.assertEqual(by_source[source]["cur"]["bound_dates"], DATES[2:])
        self.assertEqual(by_source["AdSense"]["prev"]["returned_dates"], DATES[:2])
        self.assertEqual(by_source["AdSense"]["cur"]["returned_dates"], DATES[2:])
        sample = report_scope.weekly_model({}, DATES, weekly.demo(DATES), sample=True)
        self.assertTrue(all(side["returned_dates"] is None for row in sample["sources"]
                            for side in (row["prev"], row["cur"])))
        for language in ("tr", "en"):
            tr = lambda text: translate(text, language)
            text = "\n".join(report_scope.format_lines(model, tr))
            if language == "en":
                self.assertIn("Requested scope: Property · all traffic · property time zone", text)
                self.assertIn("Property · web · final · byProperty · Pacific Time", text)
                self.assertIn("account calendar", text)
                self.assertIn("Requested dates: 2024-03-03 – 2024-03-09 / 2024-03-10 – 2024-03-16", text)
                self.assertIn("Provider-returned dates: 2024-03-03 – 2024-03-09 / 2024-03-10 – 2024-03-16", text)
                self.assertIn("Provider-returned dates: Unknown / Unknown", text)
                self.assertIn("Retained request-bound period evidence: 2024-03-03 – 2024-03-09 / 2024-03-10 – 2024-03-16", text)
                self.assertIn("Warnings: None", text)
                self.assertIn("Comparison: Available", text)
                self.assertIn("do not add or equate", text)
            else:
                self.assertIn("İstenen kapsam: Mülk · tüm trafik · mülk saat dilimi", text)
                self.assertIn("Sağlayıcının döndürdüğü tarihler", text)
                self.assertIn("Karşılaştırma: Hesaplanabilir", text)
            self.assertNotIn("987656789", text.replace("properties/987656789", ""))
            self.assertNotIn("123456789", text.replace("accounts/pub-123456789", ""))

    def test_wrong_scope_currency_period_missing_and_legacy(self):
        p = profile()
        bad = real_results()
        a, b = bad["GA4"]
        bad["GA4"] = (a, replace(b, scope=("properties/OTHER-SECRET", *b.scope[1:])))
        en = lambda text: translate(text, "en")
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, bad), en))
        self.assertIn("Scope mismatch", text)
        self.assertIn("Comparison: Unavailable", text)
        self.assertNotIn("OTHER-SECRET", text)

        bad = real_results()
        a, b = bad["GSC"]
        bad["GSC"] = (a, replace(b, period=DATES[:2]))
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, bad), en))
        self.assertIn("Period mismatch", text)
        self.assertIn("Provider-returned dates: Unknown / Unknown", text)
        self.assertIn("Retained request-bound period evidence: 2024-03-03 – 2024-03-09 / 2024-03-03 – 2024-03-09", text)

        bad = real_results()
        a, b = bad["AdSense"]
        bad["AdSense"] = (a, replace(b, currency="TRY"))
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, bad), en))
        self.assertIn("Currency mismatch", text)
        self.assertIn("USD / TRY", text)

        bad = real_results()
        a, b = bad["GA4"]
        bad["GA4"] = (replace(a, scope=(), period=()), replace(b, scope=(), period=()))
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, bad), en))
        self.assertIn("Missing provenance", text)
        self.assertIn("Provider-returned dates: Unknown / Unknown", text)

        bad = real_results()
        a, b = bad["GA4"]
        bad["GA4"] = (replace(a, scope=(), period=(), quality="Uyarılı / doğrulanmadı"),
                      replace(b, scope=(), period=(), quality="Uyarılı / doğrulanmadı"))
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, bad), en))
        self.assertIn("Legacy / unverified", text)
        self.assertIn("Legacy/warned value unverified; no delta", text)

    def test_zero_distinct_from_no_rows_and_row_limit_unknown(self):
        p = profile()
        data = real_results()
        a, b = data["GA4"]
        data["GA4"] = (replace(a, values=(0, None, 5)), b)
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, data),
                                                   lambda x: translate(x, "en")))
        self.assertIn("Measured zero (0 is a real zero)", text)
        self.assertIn("Totals row only; row-limit evidence not retained", text)
        data = real_results()
        a, b = data["GSC"]
        data["GSC"] = (replace(a, values=(None, None, None, None), quality="Eksik"), b)
        text = "\n".join(report_scope.format_lines(report_scope.weekly_model(p, DATES, data),
                                                   lambda x: translate(x, "en")))
        self.assertIn("Missing/no rows; zero was not assumed", text)
        self.assertNotIn("Measured zero (0 is a real zero)", text)

    def test_scope_never_verifies_invalid_or_empty_measurements(self):
        p = profile()
        for values in ((), (None, None, None), (True, "bad", -5), (0, None, 5)):
            data = real_results()
            a, b = data["GA4"]
            data["GA4"] = (replace(a, values=values), b)
            row = report_scope.weekly_model(p, DATES, data)["sources"][0]
            self.assertFalse(row["comparison_available"], values)
            self.assertIn(("values",), row["reasons"])
        data = real_results()
        a,b = data["GA4"]
        data["GA4"] = (replace(a, values=(0, 0, 0)), b)
        row = report_scope.weekly_model(p, DATES, data)["sources"][0]
        self.assertTrue(row["comparison_available"])
        self.assertEqual(row["prev"]["measurement"], "measured-zero")
        a, b = data["GA4"]
        data["GA4"] = (replace(a, scope=(), period=()), b)
        row = report_scope.weekly_model(p, DATES, data)["sources"][0]
        self.assertEqual(row["prev"]["measurement"], "unverified-values")
        self.assertFalse(row["comparison_available"])
        self.assertFalse(report_scope.weekly_model({}, DATES, data)["sources"][0]["comparison_available"])
        self.assertFalse(report_scope.weekly_model(p, ("bad",)*4, data)["sources"][0]["comparison_available"])
        a, b = data["AdSense"]
        data["AdSense"] = (a, replace(b, currency="1?X"))
        self.assertFalse(report_scope.weekly_model(p, DATES, data)["sources"][2]["comparison_available"])

    def test_query_empty_or_disjoint_rows_do_not_claim_comparison(self):
        class Rows(list):
            diagnosis_verified = True
        models = [
            report_scope.query_model("https://private.example", DATES, Rows(), (0, 0)),
            report_scope.query_model("https://private.example", DATES, Rows([("old", (1,), (None,), (None,))]), (1, 1)),
            report_scope.query_model("https://private.example", DATES, Rows(), (None, 1)),
        ]
        for model in models:
            self.assertFalse(model["sources"][0]["comparison_available"])
            self.assertIn(("values",), model["sources"][0]["reasons"])
        rows = Rows([("same", (1,), (2,), (1,))])
        source = report_scope.query_model("https://private.example", DATES, rows, (1, 1))["sources"][0]
        self.assertTrue(source["comparison_available"])
        self.assertEqual(source["prev"]["bound_dates"], DATES[:2])
        self.assertIsNone(source["prev"]["returned_dates"])

    def test_detailed_page_publisher_query_models_are_local(self):
        p = profile()
        statuses = {
            "GA4": "1 URL",
            "GSC": "Alınamadı (HTTP 500)",
            "AdSense": "Satır dönmedi; sıfır varsayılmadı · Kısmi sonuç · Kesilmiş sonuç",
        }
        en = lambda x: translate(x, "en")
        model = report_scope.page_model(statuses, ("2024-03-10", "2024-03-16"),
                                        currency=None, profile=p, rows=[])
        text = "\n".join(report_scope.format_lines(model, en))
        self.assertIn("Requested scope: Property · all traffic", text)
        self.assertIn("pageLocation rows", text)
        self.assertIn("Requested row limit 5000", text)
        self.assertIn("Satır dönmedi; sıfır varsayılmadı", text)
        self.assertIn("Currency unknown", text)
        self.assertIn("Source unavailable", text)
        self.assertIn("not added", text)

        data = publisher_demo()
        text = "\n".join(report_scope.format_lines(
            report_scope.publisher_model(data, sample=True), en))
        self.assertIn("Site · account calendar", text)
        self.assertIn("Sample; no real comparison", text)
        self.assertIn("Official policy records are independent", text)

        class Rows(list):
            diagnosis_verified = False
        text = "\n".join(report_scope.format_lines(
            report_scope.query_model("https://private.example/", DATES, Rows(), (0, 0), sample=False), en))
        self.assertIn("Property · web · final · query dimension · auto aggregation · Pacific Time", text)
        self.assertIn("Comparison: Unavailable", text)
        self.assertIn("query table contains only returned top rows", text)
        verified = Rows()
        verified.diagnosis_verified = True
        text = "\n".join(report_scope.format_lines(
            report_scope.query_model("https://private.example/", DATES, verified, (5000, 1)), en))
        self.assertIn("Partial/truncated rows", text)


class RedactionTests(unittest.TestCase):
    def setUp(self):
        self.p = profile()

    def build(self, redact, language, relative=False, change=None, dates=DATES, data=None):
        p = self.p
        notes, events, saved_goals, selected = distinctive_inputs(p)
        if data is None:
            data = distinctive_results()
            scopes_p = scopes(p)
            data = {key: tuple(replace(t, scope=scopes_p[key]) for t in pair)
                    for key, pair in data.items()}
        return ai_brief.build(
            p, dates, data,
            notes=notes, events=events, change=change, saved_goals=saved_goals,
            selected_page=selected, language=language, redact=redact,
            relative_dates=relative, relative_anchor="2024-03-20",
        )

    def assert_no_secrets(self, text):
        for raw in ("PRIVATE-NAME", "secret@example.com", "private.example",
                    "987656789", "123456789", "TOKEN-ABC", "SECRET-NOTE",
                    "SECRET-QUERY", "SECRET-EVENT", "https://", "properties/",
                    "accounts/pub-", "sc-domain:"):
            self.assertNotIn(raw, text, raw)

    def test_all_redaction_modes_both_languages(self):
        for language in ("tr", "en"):
            full = self.build("none", language)
            self.assert_no_secrets(full)
            self.assertIn("98765.43", full)
            self.assertNotIn("[redacted]", full)
            for relative in (False, True):
                money = self.build("money", language, relative=relative)
                self.assert_no_secrets(money)
                self.assertIn("[redacted]", money)
                for amount in ("98765.43", "87654.32", "43827.16", "123456.78",
                               "80036", "79685", "98,765", "87,654"):
                    self.assertNotIn(amount, money, (language, relative, amount))
                for row in money.splitlines():
                    if row.startswith("| adsense.earnings |") or row.startswith("| adsense.page_rpm |"):
                        cells = [cell.strip() for cell in row.strip("|").split("|")]
                        self.assertEqual(cells[2:], ["[redacted]"] * 4, row)
                self.assertIn("adsense\\_earnings", money)
                for row in money.splitlines():
                    if row.startswith("| adsense\\_earnings |"):
                        self.assertEqual(row.count("[redacted]"), 3)

                amounts = self.build("amounts", language, relative=relative)
                self.assert_no_secrets(amounts)
                self.assertEqual(amounts.count("[redacted]") > 5, True)
                for amount in ("11111", "22222", "33333", "33334", "44444", "44445",
                               "8888", "9999", "55550", "98765.43", "87654.32",
                               "43827.16", "123456.78", "777", "888", "| 37 |",
                               "3.456", "4.567"):
                    self.assertNotIn(amount, amounts, (language, relative, amount))
                self.assertIn("increase" if language == "en" else "artış", amounts)
                self.assertIn("[redacted]", amounts)

                if relative:
                    self.assertNotRegex(money, r"\b\d{4}-\d{2}-\d{2}\b")
                    self.assertNotRegex(amounts, r"\b\d{4}-\d{2}-\d{2}\b")
                    self.assertNotIn("2024-03-03", money)
                    self.assertNotIn("2024-03-12", amounts)
                    self.assertIn("D+0", money)
                    self.assertIn("D-8", amounts)
                else:
                    self.assertIn("2024-03-03", money)
                    self.assertIn("2024-03-12", amounts)

    def test_revenue_threshold_occurrence_is_not_exposed_by_redaction(self):
        p = profile()
        def event(source):
            return {"kind": "Eşik uyarısı", "source": source,
                    "target": alerts._resource_scope_id(p, alerts.LABEL_TO_SOURCE[source]),
                    "period_start": DATES[2], "period_end": DATES[3]}
        events = [event("AdSense · Tahmini gelir"), event("GA4 · Oturum")]
        for language in ("tr", "en"):
            for redact in ("none", "money", "amounts"):
                text = ai_brief.build(p, DATES, real_results(), events=events,
                                      language=language, redact=redact)
                rows = [line for line in text.splitlines() if "recorded-threshold-alert" in line]
                self.assertTrue(any("ga\\_sessions" in row for row in rows), redact)
                self.assertEqual(any("adsense\\_earnings" in row for row in rows), redact == "none")

    def test_relative_dates_change_event_and_export_anchor(self):
        p = self.p
        event = change_comparison.Event(("note", "secret-id"), "2024-03-10", "user",
                                        "Reklam", "SECRET-CHANGE", profile_key=identity(p))
        plan = change_comparison.window(event, 7, 2)
        data = real_results(plan.dates)
        for redact in ("none", "money", "amounts"):
            text = self.build(redact, "en", relative=True, change=plan, dates=plan.dates, data=data)
            self.assert_no_secrets(text)
            self.assertNotRegex(text, r"\b\d{4}-\d{2}-\d{2}\b")
            self.assertIn("| event-day | D-10 |", text)
            self.assertIn("| relative-date-anchor | reference-day", text)
            self.assertRegex(text, r"\| export-created-UTC \| D[+-]\d+ \d{2}:\d{2}:\d{2} UTC \|")

    def test_redaction_marker_distinct_unknown_zero_and_default_compatible(self):
        p = self.p
        scopes_p = scopes(p)
        data = {key: tuple(replace(t, scope=scopes_p[key]) for t in pair)
                for key, pair in distinctive_results().items()}
        a, b = data["GA4"]
        data["GA4"] = (replace(a, values=(0, None, 5)), b)
        text = self.build("amounts", "en", data=data)
        self.assertIn("[redacted]", text)
        self.assertIn("`unknown`", text)
        self.assertIn("`0` is a measured zero", text)
        self.assertIn("not `unknown` or `0`", text)
        self.assertNotIn("unknown | unknown | unknown | unknown", text)  # redacted rows differ
        default = ai_brief.build(p, DATES, data)
        self.assertNotIn("[redacted]", default)
        self.assertIn("98765.43", default)
        self.assertIn(ai_brief.SCHEMA, default)


class ScopePreviewUiTests(unittest.TestCase):
    def make_app(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        p = profile()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        history = History(Path(temp.name) / "history.sqlite3")
        app.busy = False
        app.connected = True
        app.client = MagicMock()
        app.active_profile = lambda: p
        app.ui_preferences = {"theme": "light", "language": "tr"}
        app.palette = PALETTES["light"]
        app.tr = lambda text: translate(text, app.ui_preferences["language"])
        app.tracking_tab = MagicMock()
        app.tracking_tab.database.return_value = history
        app.overview_tab = OverviewTab(app, app, lambda: None)
        return app, p

    def test_weekly_scope_tab_and_preview_controls_both_sizes_themes_lang(self):
        app, p = self.make_app()
        sample = WeeklyWindow(app, sample=True)
        for width, height in ((840, 650), (1334, 678)):
            sample.geometry(f"{width}x{height}+0+0")
            for theme, lang in (("light", "tr"), ("dark", "en")):
                app.ui_preferences.update(theme=theme, language=lang)
                apply_palette(sample, theme)
                localize(sample, lang)
                sample.bottom_tabs.select(sample.scope_tab)
                sample.update()
                self.assertEqual(sample.bottom_tabs.tab(sample.scope_tab, "text"),
                                 translate("Kapsam / kalite", lang))
                content = sample.scope_panel.text.get("1.0", "end")
                if lang == "en":
                    self.assertIn("Requested scope", content)
                    self.assertIn("Provider-returned dates", content)
                    self.assertIn("Comparison: Available", content)
                else:
                    self.assertIn("İstenen kapsam", content)
                    self.assertIn("Karşılaştırma: Hesaplanabilir", content)
                self.assertTrue(sample.scope_panel.winfo_ismapped())
        app.ui_preferences.update(theme="dark", language="en")
        apply_palette(sample, "dark")
        localize(sample, "en")
        sample.ai_brief_button.invoke()
        preview = sample.ai_brief_preview
        self.assertTrue(preview.winfo_exists())
        for width, height in ((840, 650), (1334, 678)):
            preview.geometry(f"{width}x{height}+0+0")
            for theme, lang in (("light", "tr"), ("dark", "en")):
                app.ui_preferences.update(theme=theme, language=lang)
                apply_palette(preview, theme)
                localize(preview, lang)
                preview.update()
                for button in (preview.save_button, preview.cancel_button, *preview.redaction_buttons, preview.relative_check):
                    self.assertTrue(button.winfo_ismapped())
                    self.assertLessEqual(button.winfo_rootx() - preview.winfo_rootx() + button.winfo_width(),
                                         preview.winfo_width())
                self.assertEqual(preview.redact_var.get(), "money")
                self.assertIn("[redacted]", preview.preview_text)
                self.assertEqual(preview.displayed_text(), preview.preview_text)
        # A change in the parent after opening cannot change the preview snapshot.
        initial = preview.preview_text
        sample.change_plan = object()
        preview.redaction_buttons[1].invoke()
        self.assertTrue(preview.preview_valid)
        self.assertIn("[redacted]", preview.preview_text)
        self.assertNotIn("event-window", "\n".join(
            line for line in preview.preview_text.splitlines() if line.startswith("| comparison |")))
        self.assertNotEqual(initial, preview.preview_text)
        preview.cancel_button.invoke()
        app.client.assert_not_called()
        self.assertEqual(app.client.mock_calls, [])
        sample.destroy()

    def test_preview_failure_cannot_save_stale_unredacted_bytes(self):
        app, _ = self.make_app()
        secret = "SENSITIVE-UNREDACTED-1234"
        def builder(mode, relative):
            if mode == "money":
                raise ValueError("injected")
            return secret if mode == "none" else "[redacted]"
        preview = ai_brief_ui.AiBriefPreview(app, secret, False, app.tr, builder=builder)
        preview.redact_var.set("none")
        preview.refresh_preview()
        self.assertTrue(preview.preview_valid)
        self.assertEqual(preview.displayed_text(), secret)
        with patch.object(ai_brief, "save") as save:
            preview.redact_var.set("money")
            preview.refresh_preview()
            self.assertFalse(preview.preview_valid)
            self.assertNotIn(secret, preview.displayed_text())
            self.assertEqual(str(preview.save_button["state"]), "disabled")
            self.assertIsNone(preview.save())
            save.assert_not_called()
            preview.redact_var.set("amounts")
            preview.refresh_preview()
            self.assertTrue(preview.preview_valid)
            self.assertEqual(preview.displayed_text(), "[redacted]")
        preview.cancel()

    def test_detailed_scope_buttons_use_loaded_local_data(self):
        app, p = self.make_app()
        page = PageAnalysisTab(app, app)
        page.pack(fill="both", expand=True)
        page.example()
        self.assertIsNotNone(page._scope_model)
        dialog = page.show_scope()
        self.assertTrue(dialog.winfo_exists())
        content = dialog.scope_panel.text.get("1.0", "end")
        self.assertIn("pageLocation", content)
        dialog.destroy()
        publisher = PublisherTab(app, app)
        publisher.pack(fill="both", expand=True)
        publisher.example()
        dialog = publisher.show_scope()
        self.assertTrue(dialog.winfo_exists())
        content = dialog.scope_panel.text.get("1.0", "end")
        self.assertIn("AdSense", content)
        self.assertIn("hesap", content.lower())
        dialog.destroy()
        app.client.assert_not_called()
        app.tracking_tab.database.assert_not_called()


if __name__ == "__main__":
    unittest.main()
