"""English report UI regressions, with real Tk and synthetic fixtures only."""
from contextlib import closing
from copy import deepcopy
from email.message import Message
from pathlib import Path
import json
import sqlite3
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool.appearance import PALETTES, apply_palette, localize, translate, walk
from analytics_tool import report_display as view
from analytics_tool.traffic_loss_ui import TrafficLossTab
from analytics_tool.traffic_loss import inspect_url, technical_text, remember_scan
from analytics_tool.page_analysis_ui import PageAnalysisTab
from analytics_tool.publisher_ui import PublisherTab
from analytics_tool.tracking_ui import TrackingTab, TECH_PREFIX
from analytics_tool.technical_ui import TechnicalTab
from analytics_tool.site_profiles_ui import manage_profiles


class ReportingLanguageTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        a = self.app
        a.ui_preferences = {"language": "tr", "theme": "light"}
        a.palette = PALETTES["light"]
        a.tr = lambda key: translate(key, a.ui_preferences["language"])
        a.busy = False
        a.active_profile = lambda: None
        a.profile_store = None
        a.connected = False
        a._set_busy = MagicMock()
        a.client = MagicMock()
        a.set_health_url = MagicMock()
        a.set_health_url.is_busy.return_value = False
        a.traffic_tab = TrafficLossTab(a, a)
        a.page_tab = PageAnalysisTab(a, a)
        a.publisher_tab = PublisherTab(a, a)
        a.tracking_tab = TrackingTab(a, a)
        a.technical_tab = TechnicalTab(a, a)
        a.tracking_notice = view.LocalizedVar(a, a)
        a.geometry("1000x700")

    def switch(self, lang):
        self.app.ui_preferences["language"] = lang
        self.app.palette = apply_palette(self.app, "dark" if lang == "en" else "light")
        localize(self.app, lang)
        self.app.update_idletasks()
        self.app.update()

    def assert_status_displayed(self, tab, language):
        wanted = tab.status.display(language)
        displayed = [self.app.getvar(widget.cget("textvariable")) for widget in walk(tab)
                     if isinstance(widget, ttk.Label) and widget.cget("textvariable")]
        self.assertIn(wanted, displayed)

    def test_reports_keep_data_scope_selection_and_missing_values(self):
        a = self.app
        traffic, pages, revenue, technical = a.traffic_tab, a.page_tab, a.publisher_tab, a.technical_tab
        traffic.example()
        pages.example()
        revenue.example()
        technical.example()
        raw = deepcopy((traffic.rows, traffic.loaded_scope, pages.rows, revenue.data, technical.results))
        raw_status = [tab.status.get() for tab in (traffic, pages, revenue, technical)]
        selected = []
        for tree in (traffic.tree, pages.tree, revenue.breakdown, technical.tree):
            item = tree.get_children()[1]
            tree.selection_set(item)
            selected.append((tree, item))
        for lang in ("en", "tr", "en"):
            self.switch(lang)
            self.assertEqual((traffic.rows, traffic.loaded_scope, pages.rows, revenue.data, technical.results), raw)
            for i, tab in enumerate((traffic, pages, revenue, technical)):
                self.assertEqual(tab.status.get(), raw_status[i])
                self.assert_status_displayed(tab, lang)
            for tree, item in selected:
                self.assertEqual(tree.selection(), (item,))
            values = [pages.tree.item(item, "values") for item in pages.tree.get_children()]
            if lang == "en":
                self.assertIn("SAMPLE data", traffic.status.display(lang))
                self.assertIn("Unknown", values[1])
                self.assertIn("0.00 USD", values[1])
                self.assertIn("REVENUE DECLINE", revenue.summary.display(lang))
                self.assertIn("Policy query UTC", revenue.status.display(lang))
                self.assertEqual(revenue.breakdown.item(revenue.breakdown.get_children()[0], "values")[0], "Traffic source")
                self.assertTrue(technical.status.display(lang).startswith("SAMPLE"))
                self.assertTrue(all("TEMSİLİ" not in technical.tree.item(item, "values") for item in technical.tree.get_children()))
            else:
                self.assertIn("Bilinmiyor", values[1])
                self.assertEqual(revenue.breakdown.item(revenue.breakdown.get_children()[0], "values")[0], "Trafik kaynağı")
        a.client.assert_not_called()

    def test_monitor_series_selection_and_settings_do_not_change_on_toggle(self):
        tab = self.app.tracking_tab
        tab.example()
        original = deepcopy(tab.series)
        tab.combo.current(1)
        tab.select_series()
        key = tab.selected_series_key()
        points = deepcopy(tab.graph_points)
        tab.filter_label.set("İstanbul özel filtre")
        tab.hours.set("37")
        tab.settings_visible.set(True)
        tab.toggle_settings()
        for lang in ("en", "tr", "en"):
            self.switch(lang)
            self.assertEqual(tab.selected_series_key(), key)
            self.assertEqual(tab.graph_points, points)
            self.assertEqual(tab.series, original)
            self.assertEqual(tab.filter_label.get(), "İstanbul özel filtre")
            self.assertEqual(tab.hours.get(), "37")
            self.assertTrue(tab.settings_visible.get())
            self.assertTrue(tab.compare_button.instate(["disabled"]))
            self.assert_status_displayed(tab, lang)
            self.assertIn("SAMPLE" if lang == "en" else "TEMSİLİ", tab.combo.get())
            self.assertIn("clicks" if lang == "en" else "tıklama", tab.combo.get())
        tab.combo.current(0)
        tab.select_series()
        self.assertTrue(tab.selected_series_key().startswith(TECH_PREFIX))
        self.assertFalse(tab.compare_button.instate(["disabled"]))
        self.assertIn("Technical finding count", tab.combo.get())
        self.assertIn("Unknown", tab.point_table.item(tab.point_table.get_children()[-1], "values"))
        self.app.client.assert_not_called()

    def test_real_parser_multiline_evidence_is_not_treated_as_ui_headings(self):
        url = "https://example.invalid/"
        response = {
            "html": '<link rel="canonical" href="https://example.invalid/a\nBilinmiyor">'
                    '<meta name="robots" content="index\nSon URL: raw-evidence">',
            "final": url, "status": 200, "hdr": Message(),
        }
        record = inspect_url(url, fetcher=lambda _: response, timestamp="2026-12-15T12:00:00+00:00")
        original = deepcopy(record)
        raw = technical_text(record)
        self.assertIn("https://example.invalid/a\nBilinmiyor", raw)
        self.assertIn("index\nSon URL: raw-evidence", raw)
        for language in ("en", "tr"):
            self.assertEqual(view.technical_detail(raw, language, sample=False), raw)
        # Actual report detail widget must preserve the same raw content on repaint.
        for tab in (self.app.traffic_tab, self.app.page_tab):
            execute = tab.set_detail if isinstance(tab, TrafficLossTab) else tab.detail_text
            execute(raw)
            self.switch("en")
            self.assertEqual(tab.detail.get("1.0", "end-1c"), raw)
            self.switch("tr")
            self.assertEqual(tab.detail.get("1.0", "end-1c"), raw)
        self.assertEqual(record, original)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.sqlite3"
            remember_scan(path, record)
            with closing(sqlite3.connect(path)) as db:
                stored = json.loads(db.execute("SELECT payload FROM scans").fetchone()[0])
            self.assertEqual(stored["canonical"], list(record["canonical"]))
            self.assertEqual(stored["robots"], list(record["robots"]))
            self.assertEqual(technical_text(stored), raw)

    def test_live_page_provider_tail_uses_structured_source_boundaries(self):
        tab = self.app.page_tab
        name = "İstanbul · Tüm GA4 trafiği, GSC web araması."
        start, end = "2026-01-01", "2026-01-07"
        provider = "kapsam özgün | AdSense: Bilinmiyor | Teknik: Geçmiş yok"
        statuses = {"GA4": provider, "Teknik": "gerçek kaynak durumu"}
        raw = view.page_report_status(name, start, end, statuses, "tr")
        expected = (f"{name} · {start} – {end} · All GA4 traffic, GSC web search. | "
                    f"GA4: {provider} | Technical: gerçek kaynak durumu")
        # Simulate actual worker result with a synthetic adversarial provider message.
        tab.messages.put(("data", [], None, raw, (start, end), None, False,
                          (name, start, end, statuses)))
        tab.poll()
        for lang in ("en", "tr", "en"):
            self.switch(lang)
            self.assertEqual(tab.loaded_caption, raw)
            self.assertEqual(tab.status.get(), raw)
            prefix = "Displaying: " if lang == "en" else "Gösterilen: "
            self.assertEqual(tab.status.display(lang), prefix + (expected if lang == "en" else raw))
            self.assert_status_displayed(tab, lang)
        self.assertEqual(statuses["GA4"], provider)
        # A legacy flattened caption cannot know where provider text ends.
        opaque = " | GA4: " + provider
        self.assertEqual(view.page_status_tail(opaque, "en"), opaque)

    def test_site_profile_prompt_follows_active_language(self):
        a = self.app
        a.profile_store = MagicMock(profiles={}, active=None)
        a.sites = {"Google: sc-domain:pilot.example": "sc-domain:pilot.example"}
        a.props, a.accts, a.ad_sites = {}, {}, {}
        a.profiles_available = lambda: True
        a.refresh_profile_selection = MagicMock()
        for language, save_label, title, question in (
                ("en", "Save and select", "Site profile", "Do you own the entered URL"),
                ("tr", "Kaydet ve seç", "Site profili", "Girilen URL ve Google")):
            self.switch(language)
            manage_profiles(a, "sc-domain:pilot.example")
            dialog = next(child for child in a.winfo_children() if isinstance(child, tk.Toplevel))
            button = next(widget for widget in walk(dialog)
                          if isinstance(widget, ttk.Button) and widget.cget("text") == save_label)
            with patch("analytics_tool.site_profiles_ui.messagebox.askyesno", return_value=False) as ask:
                button.invoke()
                self.assertEqual(ask.call_args.args[0], title)
                self.assertIn(question, ask.call_args.args[1])
                a.profile_store.put.assert_not_called()
            dialog.destroy()

    def test_monitor_chart_caption_reserves_space_above_points_and_ticks(self):
        tab = self.app.tracking_tab
        tab.pack(fill="both", expand=True)
        tab.example()
        # Select GSC fixture with highest first point, previously overlapping caption.
        tab.combo.current(1)
        tab.select_series()
        points, series = deepcopy(tab.graph_points), deepcopy(tab.series)
        for width, height in ((840, 650), (1334, 678)):
            self.app.geometry(f"{width}x{height}+0+0")
            self.app.update()
            for lang in ("tr", "en"):
                with self.subTest(size=(width, height), language=lang):
                    self.switch(lang)
                    chart = tab.chart
                    self.assertGreaterEqual(chart.winfo_height(), 80)
                    captions = chart.find_withtag("chart-caption")
                    self.assertEqual(len(captions), 1)
                    caption = chart.bbox(captions[0])
                    self.assertGreaterEqual(caption[0], 0)
                    self.assertLessEqual(caption[2], chart.winfo_width())
                    self.assertIn("30", chart.itemcget(captions[0], "text"))
                    plotted = chart.find_withtag("chart-point")
                    self.assertEqual(len(plotted), len(points))
                    self.assertTrue(chart.find_withtag("chart-tick"))
                    for item in (*plotted, *chart.find_withtag("chart-tick")):
                        self.assertGreaterEqual(chart.bbox(item)[1], caption[3]+2)
                    self.assertEqual(tab.graph_points, points)
                    self.assertEqual(tab.series, series)
                    self.assertEqual(tab.selected_series_key(), list(series)[1])

    def test_exact_status_templates_preserve_user_and_provider_values(self):
        raw = "İstanbul özel · 2026-01-01 – 2026-01-07 · Tüm GA4 trafiği, GSC web araması. | GA4: sağlayıcı özgün ileti"
        self.assertEqual(view.status_text(raw, "en"),
                         "İstanbul özel · 2026-01-01 – 2026-01-07 · All GA4 traffic, GSC web search. | GA4: sağlayıcı özgün ileti")
        self.assertEqual(view.status_text(raw, "tr"), raw)
        self.assertEqual(view.status_text("Plan kaydedilemedi: özel dosya adı", "en"),
                         "Could not save plan: özel dosya adı")
        self.assertEqual(view.monitor_evidence("Kişisel sağlayıcı verisi", "en", False), "Kişisel sağlayıcı verisi")


if __name__ == "__main__":
    unittest.main()
