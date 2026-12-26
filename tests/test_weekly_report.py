"""Targeted synthetic tests for Paket 8 safe local weekly report export."""
import csv
from decimal import Decimal
import io
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import alerts, weekly, weekly_report
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.tracking import History
from analytics_tool.weekly_ui import WeeklyWindow

DATES = ("2024-03-03", "2024-03-09", "2024-03-10", "2024-03-16")


def profile():
    return persisted_profile(make_profile(
        "Site", "https://site.example/", "sc-domain:site.example",
        "properties/12", "accounts/pub-123", "site.example",
    ))


def results():
    return {
        "GA4": (weekly.Total((100, 0, 50)), weekly.Total((120, 5, 0))),
        "GSC": (weekly.Total((10, 100, Decimal("10"), Decimal("6.5"))),
                weekly.total((None, 100, None, None))),
        "AdSense": (
            weekly.Total((Decimal("1.25"), 100, 250, 0, Decimal("12.5"), Decimal("2.5")), currency="TRY"),
            weekly.Total((Decimal("1.50"), 120, 300, 5, Decimal("12.5"), Decimal("2.5")), currency="TRY"),
        ),
    }


def events():
    return [
        {"kind": "Eşik uyarısı", "event_time": "2024-03-16", "source": "GA4 · Oturum",
         "target": "properties/12", "summary": "0 → 5 (eşik ≥ %20)",
         "period_start": "2024-03-10", "period_end": "2024-03-16"},
        {"kind": "Eşik uyarısı", "event_time": "2024-03-16", "source": "GSC · Tıklama",
         "target": "sc-domain:site.example", "summary": "10 → 5 (-50%)",
         "period_start": "2024-03-10", "period_end": "2024-03-16"},
        {"kind": "Eşik uyarısı", "event_time": "2024-03-16", "source": "GSC · Tıklama",
         "target": "properties/99", "summary": "wrong profile",
         "period_start": "2024-03-10", "period_end": "2024-03-16"},
        {"kind": "Teknik olay", "event_time": "2024-03-11T09:00:00+00:00", "source": "Yeni bulgu",
         "target": "https://site.example/a", "summary": "Yeni bulgu: Meta noindex (önceki: 2024-03-03)",
         "period_start": "2024-03-11", "period_end": "2024-03-11"},
        {"kind": "Teknik olay", "event_time": "2024-01-01T09:00:00+00:00", "source": "Yeni bulgu",
         "target": "https://site.example/old", "summary": "out of period",
         "period_start": "2024-01-01", "period_end": "2024-01-01"},
    ]


class WeeklyReportDataTests(unittest.TestCase):
    def test_real_report_values_quality_zero_currency_notes_events(self):
        tr = lambda text: translate(text, "tr")
        notes = [
            ("2024-03-04", "Tema", "Önceki not"),
            ("2024-03-12", "Teknik", "Güncel not"),
            ("2024-02-01", "Diğer", "Kapsam dışı not"),
        ]
        data = weekly_report.build_data(profile(), DATES, results(), notes=notes, events=events(), generated="2024-03-20T00:00:00+00:00")
        self.assertFalse(data["sample"])
        self.assertEqual(data["profile"]["name"], "Site")
        self.assertEqual(data["dates"], DATES)
        self.assertEqual([n["note"] for n in data["notes"]], ["Önceki not", "Güncel not"])
        self.assertEqual([e["source"] for e in data["events"]], ["GA4 · Oturum", "GSC · Tıklama", "https://site.example/a"])
        metrics = {(m["source"], m["label"]): m for m in data["metrics"]}
        views = metrics[("GA4", "Görüntüleme")]
        self.assertEqual((views["before"], views["after"], views["delta"], views["percent"]), ("50", "0", "-50", "-100%"))
        sessions = metrics[("GA4", "Oturum")]
        self.assertEqual((sessions["before"], sessions["after"], sessions["delta"], sessions["percent"]), ("0", "5", "+5", "—"))
        clicks = metrics[("GSC", "Tıklama")]
        self.assertEqual((clicks["before"], clicks["after"], clicks["delta"], clicks["percent"]), ("10", "—", "—", "—"))
        self.assertEqual((clicks["before_quality"], clicks["after_quality"]), ("Tam", "Eksik"))
        earnings = metrics[("AdSense", "Tahmini gelir")]
        self.assertEqual((earnings["before"], earnings["after"], earnings["currency"]), ("1.25 TRY", "1.5 TRY", "TRY"))

        md = weekly_report.markdown(data, tr)
        self.assertIn("# Haftalık performans", md)
        self.assertIn("https\\://site.example/", md)
        self.assertIn("2024-03-03 – 2024-03-09", md)
        self.assertIn("2024-03-10 – 2024-03-16", md)
        self.assertIn("Gerçek veri", md)
        self.assertIn("Tam", md)
        self.assertIn("Eksik", md)
        self.assertIn("TRY", md)
        self.assertIn("Önceki not", md)
        self.assertIn("Güncel not", md)
        self.assertNotIn("Kapsam dışı not", md)
        self.assertIn("https\\://site.example/a", md)
        self.assertIn("10 → 5", md)
        self.assertNotIn("wrong profile", md)
        self.assertNotIn("out of period", md)
        self.assertNotIn("TEMSİLİ", md)
        event_row = next(line for line in md.splitlines() if "GA4 · Oturum" in line)
        self.assertNotIn("properties/12", event_row)

        parsed = list(csv.reader(io.StringIO(weekly_report.csv_text(data, tr)), delimiter=";"))
        self.assertEqual(parsed[0], ["Haftalık performans"])
        flat = [cell for row in parsed for cell in row]
        self.assertIn("Gerçek veri", flat)
        self.assertIn("—", flat)
        self.assertIn("0", flat)
        self.assertIn("TRY", flat)
        self.assertIn("Güncel not", flat)
        self.assertNotIn("Kapsam dışı not", flat)

    def test_currency_mismatch_suppresses_change(self):
        tr = lambda text: text
        bad = results()
        bad["AdSense"] = (
            weekly.Total((Decimal("1"), 100, 100, 1, Decimal("10"), Decimal("1")), currency="USD"),
            weekly.Total((Decimal("2"), 100, 100, 1, Decimal("20"), Decimal("1")), currency="TRY"),
        )
        data = weekly_report.build_data(profile(), DATES, bad)
        earnings = next(m for m in data["metrics"] if m["source"] == "AdSense" and m["label"] == "Tahmini gelir")
        self.assertEqual(earnings["currency"], "USD / TRY")
        self.assertEqual((earnings["delta"], earnings["percent"]), ("—", "—"))

    def test_sample_data_is_separated_and_uses_no_real_notes_or_events(self):
        tr = lambda text: translate(text, "en")
        data = weekly_report.build_data(
            {}, DATES, weekly.demo(), sample=True,
            notes=[("2024-03-12", "Tema", "Sample note")],
            events=alerts.demo_events(DATES),
        )
        self.assertTrue(data["sample"])
        self.assertEqual(data["profile"]["name"], "TEMSİLİ")
        md = weekly_report.markdown(data, tr)
        self.assertIn("# TEMSİLİ — Weekly performance", md)
        self.assertIn("SAMPLE data", md)
        self.assertIn("Sample note", md)
        self.assertIn("TEMSİLİ · 500 → 350", md)
        self.assertNotIn("Real data", md)
        csv_row = list(csv.reader(io.StringIO(weekly_report.csv_text(data, tr)), delimiter=";"))
        self.assertEqual(csv_row[0], ["TEMSİLİ — Weekly performance"])
        self.assertIn("SAMPLE data", [cell for row in csv_row for cell in row])

    def test_csv_formula_and_markdown_html_link_injection_safety(self):
        tr = lambda text: text
        evil_profile = {
            "name": '=HYPERLINK("http://evil","x")',
            "url": "+SUM(1,1)",
            "ga": "@malicious",
            "sc": "sc-domain:site.example",
            "ad_account": "-1+2",
            "ad_domain": "site.example",
        }
        evil_notes = [
            ("2024-03-12", "@cmd", "=note <script>alert(1)</script>"),
            ("2024-03-13", "Tema",
             "-2+3 <img src=x onerror=alert(1)> **bold** | pipe [click](javascript:alert(1)) https://evil.example"),
        ]
        data = weekly_report.build_data(evil_profile, DATES, results(), notes=evil_notes)
        md = weekly_report.markdown(data, tr)
        self.assertNotIn("<script", md)
        self.assertNotIn("<img", md)
        self.assertIn("&lt;script&gt;", md)
        self.assertIn("&lt;img src=x onerror=alert\\(1\\)&gt;", md)
        self.assertNotIn("](javascript", md)
        self.assertIn("\\[click\\]\\(javascript", md)
        self.assertNotIn("https://evil.example", md)
        self.assertIn("https\\://evil.example", md)
        self.assertIn("\\*\\*bold\\*\\*", md)
        self.assertIn("\\| pipe", md)

        parsed = list(csv.reader(io.StringIO(weekly_report.csv_text(data, tr)), delimiter=";"))
        flat = [cell for row in parsed for cell in row]
        self.assertIn("'=HYPERLINK(\"http://evil\",\"x\")", flat)
        self.assertIn("'+SUM(1,1)", flat)
        self.assertIn("'@malicious", flat)
        self.assertIn("'@cmd", flat)
        self.assertIn("'=note <script>alert(1)</script>", flat)
        for raw in ('=HYPERLINK("http://evil","x")', "+SUM(1,1)", "@malicious", "@cmd",
                    "=note <script>alert(1)</script>",
                    "-2+3 <img src=x onerror=alert(1)> **bold** | pipe [click](javascript:alert(1)) https://evil.example"):
            self.assertNotIn(raw, flat)
            self.assertTrue(any(cell.startswith("'" + raw) for cell in flat), raw)

    def test_unique_local_pair_tr_en_and_no_overwrite(self):
        tr = lambda text: translate(text, "tr")
        en = lambda text: translate(text, "en")
        self.assertNotEqual(en(weekly_report.NOTICE), weekly_report.NOTICE)
        sample = weekly_report.build_data(
            {}, DATES, weekly.demo(), sample=True,
            notes=[("2024-03-12", "Tema", "Sample note")], events=alerts.demo_events(DATES),
        )
        real = weekly_report.build_data(profile(), DATES, results())
        with tempfile.TemporaryDirectory() as folder:
            first = weekly_report.save_report(sample, tr, folder=folder)
            second = weekly_report.save_report(sample, tr, folder=folder)
            self.assertEqual(len({first[0], first[1], second[0], second[1]}), 4)
            self.assertTrue(first[0].name.startswith("TEMSILI_metrivue_haftalik_"))
            self.assertEqual(first[0].suffix, ".md")
            self.assertEqual(first[1].suffix, ".csv")
            self.assertEqual(first[0].read_text(encoding="utf-8"), second[0].read_text(encoding="utf-8"))
            self.assertTrue(first[1].read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertIn("TEMSİLİ veri", first[0].read_text(encoding="utf-8"))
            self.assertIn("Sample note", first[0].read_text(encoding="utf-8"))
            saved_real = weekly_report.save_report(real, en, folder=folder)
            self.assertTrue(saved_real[0].name.startswith("metrivue_haftalik_"))
            md_en = saved_real[0].read_text(encoding="utf-8")
            csv_en = saved_real[1].read_text(encoding="utf-8-sig")
            for text in (md_en, csv_en):
                self.assertIn("Real data", text)
                self.assertIn("Source summary", text)
                self.assertIn("Technical events", text)
                self.assertIn("No technical events in these periods.", text)
            self.assertIn("# Weekly performance", md_en)
            self.assertNotIn("Haftalık performans", md_en)


class WeeklyReportCsvCellTests(unittest.TestCase):
    def test_signed_numeric_cells_stay_numeric_and_formula_text_stays_guarded(self):
        for value in ("+5", "-5", "0", "-0", "12.5", "+12.5", ".5", "+.5",
                      "1e-05", "+1e-05", "-1E-5", "+5%", "-100%"):
            self.assertEqual(weekly_report.csv_cell(value), value)
        self.assertEqual(weekly_report.csv_cell(Decimal("5")), "5")
        self.assertEqual(weekly_report.csv_cell(Decimal("-0.00001")), "-0.00001")
        self.assertEqual(weekly_report.csv_cell(5), "5")
        self.assertEqual(weekly_report.csv_cell(True), "True")
        self.assertEqual(weekly_report.csv_cell(None), "")
        self.assertEqual(weekly_report.csv_cell("—"), "—")
        self.assertEqual(weekly_report.csv_cell("1.25 TRY"), "1.25 TRY")
        self.assertEqual(weekly_report.csv_cell("1.234,56"), "1.234,56")
        for raw in ("=1+1", "+SUM(A1)", "-2+3", "@cmd", "+5+1", "+5 TRY",
                    " +5", "\r\n+5", "=cmd\nfoo", "-1e+5x"):
            cell = weekly_report.csv_cell(raw)
            self.assertTrue(cell.startswith("'"), (raw, cell))

    def test_excel_decimal_locale_keeps_metrics_numeric_and_text_unchanged(self):
        metrics = results()
        metrics["GSC"] = (
            weekly.Total((10, 100, Decimal("7.86"), Decimal("7.86"))),
            weekly.Total((9, 100, Decimal("7.12"), Decimal("7.12"))),
        )
        metrics["AdSense"] = (
            weekly.Total((Decimal("1.25"), 100, 250, 0, Decimal("12.5"), Decimal("3.71")), currency="TRY"),
            weekly.Total((Decimal("1.50"), 120, 300, 5, Decimal("12.5"), Decimal("3.7")), currency="TRY"),
        )
        data = weekly_report.build_data(
            profile(), DATES, metrics, notes=[("2024-03-12", "Tema", "7.86")])
        # Representative exact delta independent of source arithmetic.
        row = next(m for m in data["metrics"] if m["source"] == "GSC" and m["label"] == "Ort. s\u0131ra")
        row["delta"] = "-0.73"
        for language in ("tr", "en"):
            tr = lambda value: translate(value, language)
            md = weekly_report.markdown(data, tr)
            for separator in (",", "."):
                with self.subTest(language=language, separator=separator):
                    with patch.object(weekly_report, "csv_decimal_separator", return_value=separator):
                        parsed = list(csv.reader(io.StringIO(weekly_report.csv_text(data, tr)), delimiter=";"))
                    cells = { (r[0], r[1]): r[2:6] for r in parsed if len(r) == 9 }
                    def expected(*values):
                        return [v.replace(".", separator) for v in values]
                    self.assertEqual(cells[("GSC", tr("Ort. s\u0131ra"))][:3], expected("7.86", "7.12", "-0.73"))
                    self.assertEqual(cells[("GSC", tr("CTR"))][:2], expected("7.86%", "7.12%"))
                    self.assertEqual(cells[("AdSense", tr("G\u00f6sterim / sayfa"))][:2], expected("3.71", "3.7"))
                    self.assertEqual(cells[("AdSense", tr("Tahmini gelir"))][:3],
                                     expected("1.25 TRY", "1.5 TRY", "'+0.25 TRY"))
                    self.assertEqual(cells[("GA4", tr("Oturum"))][:3], ["0", "5", "+5"])
                    self.assertIn("7.86", [r[-1] for r in parsed if len(r) == 4])
                    self.assertEqual(weekly_report.markdown(data, tr), md)
            self.assertIn("7.86", md)
            self.assertIn("-0.73", md)
        for raw in ("=1+1", "+SUM(A1)", "-2+3", "@cmd", "-1e+5x"):
            self.assertTrue(weekly_report.csv_metric_cell(raw, ",").startswith("'"))
        for raw, expected in (("-0.73", "-0,73"), ("+7.12%", "+7,12%"),
                              ("0", "0"), ("0.00001", "0,00001")):
            self.assertEqual(weekly_report.csv_metric_cell(raw, ","), expected)
        with self.assertRaises(ValueError):
            weekly_report.csv_text(data, lambda v: v, decimal_separator=";")

    def test_display_and_csv_keep_positive_negative_zero_unknown_units_and_tiny_values(self):
        tr = lambda text: text
        self.assertEqual(weekly_report.display(Decimal("5"), signed=True), "+5")
        self.assertEqual(weekly_report.display(Decimal("-5"), signed=True), "-5")
        self.assertEqual(weekly_report.display(Decimal("0"), "%", True), "0%")
        self.assertEqual(weekly_report.display(None), "—")
        self.assertEqual(weekly_report.display(Decimal("1234.5"), " TRY", True), "+1234.5 TRY")
        self.assertEqual(weekly_report.display(Decimal("1234.5"), "%", True), "+1234.5%")
        self.assertEqual(weekly_report.display(Decimal("0.00001"), "", True), "+0.00001")
        self.assertEqual(weekly_report.display(Decimal("0.0000001"), "", True), "+1e-7")
        self.assertEqual(weekly_report.display(Decimal("0.0000001"), "%"), "1e-7%")
        self.assertEqual(weekly_report.csv_cell(weekly_report.display(Decimal("0.0000001"), "", True)),
                         "+1e-7")

        data = weekly_report.build_data(profile(), DATES, results(),
                                        generated="2024-03-20T00:00:00+00:00")
        parsed = list(csv.reader(io.StringIO(weekly_report.csv_text(data, tr)), delimiter=";"))
        flat = [cell for row in parsed for cell in row]
        self.assertIn("+5", flat)
        self.assertNotIn("'+5", flat)
        for raw in ("=HYPERLINK(\"http://evil\",\"x\")", "+SUM(1,1)", "@malicious",
                    "-1+2"):
            self.assertFalse(any(cell == raw for cell in flat), raw)


class WeeklyReportUiTests(unittest.TestCase):
    def make_app(self, history):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        self.profile = profile()
        app.busy = False
        app.connected = False
        app.client = MagicMock()
        app.active_profile = lambda: self.profile
        app.ui_preferences = {"theme": "light", "language": "tr"}
        app.palette = PALETTES["light"]
        app.tr = lambda text: translate(text, app.ui_preferences["language"])
        app.tracking_tab = MagicMock()
        app.tracking_tab.database.return_value = history
        app.overview_tab = OverviewTab(app, app, lambda: None)
        return app

    def test_ui_sample_export_stale_guard_library_and_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            history = History(Path(folder) / "tracking.sqlite3")
            app = self.make_app(history)
            reports = Path(folder) / "reports"
            with patch("analytics_tool.weekly_report.REPORTS", reports), \
                    patch("analytics_tool.overview_ui.REPORTS", reports):
                sample = WeeklyWindow(app, sample=True)
                self.assertIsNone(app.grab_current())
                self.assertTrue(sample.export_button.winfo_exists())
                for width, height in ((1334, 678), (840, 650)):
                    sample.geometry(f"{width}x{height}+0+0")
                    for theme, lang, label in (("light", "tr", "Haftalık raporu kaydet"),
                                               ("dark", "en", "Save weekly report")):
                        app.ui_preferences.update(theme=theme, language=lang)
                        apply_palette(sample, theme)
                        localize(sample, lang)
                        sample.update()
                        self.assertTrue(sample.export_button.winfo_ismapped())
                        self.assertEqual(sample.export_button.cget("text"), label)
                        right = (sample.export_button.winfo_rootx() - sample.winfo_rootx()
                                 + sample.export_button.winfo_width())
                        self.assertLessEqual(right, sample.winfo_width(), (width, height, theme, lang))
                        self.assertEqual(len(sample.metrics.get_children()), 13)
                app.ui_preferences.update(theme="light", language="tr")
                apply_palette(sample, "light")
                localize(sample, "tr")
                with patch("analytics_tool.weekly_ui.messagebox.askyesno", return_value=True) as ask, \
                        patch("analytics_tool.weekly_ui.messagebox.showinfo") as info:
                    sample.export_report()
                ask.assert_called_once()
                info.assert_called_once()
                app.tracking_tab.database.assert_not_called()
                saved = sorted(reports.iterdir())
                self.assertEqual({p.suffix for p in saved}, {".md", ".csv"})
                self.assertTrue(all(p.name.startswith("TEMSILI_metrivue_haftalik_") for p in saved))
                app.overview_tab.refresh_library()
                listed = [app.overview_tab.library_tree.item(i, "values")[0]
                          for i in app.overview_tab.library_tree.get_children()]
                self.assertEqual(set(listed), {p.name for p in saved})

                real = WeeklyWindow(app)
                app.connected = True
                with patch("analytics_tool.weekly_ui.messagebox.askyesno", return_value=True), \
                        patch("analytics_tool.weekly_ui.messagebox.showinfo"):
                    real.export_report()
                    self.assertEqual(real.status.get(), "Önce iki dönemin verisini yükleyin.")
                    self.assertEqual(len(list(reports.iterdir())), 2)
                    real.last_results = weekly.demo()
                    real.last_dates = real.dates_text()
                    real.export_report()
                names_after_real = {p.name for p in reports.iterdir()}
                self.assertEqual(len(names_after_real), 4)
                self.assertTrue(any(n.startswith("metrivue_haftalik_") and not n.startswith("TEMSILI_")
                                    for n in names_after_real))
                with patch("analytics_tool.weekly_ui.messagebox.askyesno", return_value=True) as stale_ask, \
                        patch("analytics_tool.weekly_ui.messagebox.showinfo"):
                    real.last_dates = ("2020-01-01", "2020-01-07", "2020-01-08", "2020-01-14")
                    real.export_report()
                    self.assertEqual(real.status.get(), "Önce iki dönemin verisini yükleyin.")
                    real.last_dates = real.dates_text()
                    real.last_results = weekly.demo()
                    real.dates[0].set("2024-03-04")
                    self.assertIsNone(real.last_results)
                    real.export_report()
                    self.assertEqual(real.status.get(), "Önce iki dönemin verisini yükleyin.")
                self.assertEqual(stale_ask.call_count, 0)
                self.assertEqual({p.name for p in reports.iterdir()}, names_after_real)
                real.destroy()
                sample.destroy()

    def test_library_lists_csv_md_html_only(self):
        with tempfile.TemporaryDirectory() as folder:
            history = History(Path(folder) / "tracking.sqlite3")
            app = self.make_app(history)
            reports = Path(folder) / "reports"
            reports.mkdir()
            for name in ("a.md", "b.csv", "c.html", "d.txt", "e.json"):
                (reports / name).write_text("x", encoding="utf-8")
            with patch("analytics_tool.overview_ui.REPORTS", reports):
                app.overview_tab.refresh_library()
            listed = {app.overview_tab.library_tree.item(i, "values")[0]
                      for i in app.overview_tab.library_tree.get_children()}
            self.assertEqual(listed, {"a.md", "b.csv", "c.html"})


if __name__ == "__main__":
    unittest.main()
