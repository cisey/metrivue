"""Offline tests for display-only English Overview and WeeklyWindow."""
from copy import deepcopy
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import overview, overview_display, weekly
from analytics_tool.app import App
from tkinter import ttk
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.tracking import CATEGORIES, History
from analytics_tool.weekly_ui import WeeklyWindow


class EnglishUiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.history = History(Path(self.temp.name) / "history.sqlite3")
        self.app.ui_preferences = {"theme": "light", "language": "tr"}
        self.app.palette = PALETTES["light"]
        self.app.tr = lambda value: translate(value, self.app.ui_preferences["language"])
        self.app.busy = False
        self.app.connected = True
        self.app.client = MagicMock()
        self.profile = persisted_profile(make_profile("İstanbul özel", "https://example.org/özel",
                                                       "sc-domain:example.org"))
        self.app.active_profile = lambda: self.profile
        self.app.tracking_tab = MagicMock()
        self.app.tracking_tab.database.return_value = self.history
        self.app.overview_tab = OverviewTab(self.app, self.app, lambda _: None)
        self.app.overview_tab.pack(fill="both", expand=True)
        self.app.geometry("1000x700")
        self.app.update()

    def switch(self, language, theme="light"):
        self.app.ui_preferences.update(language=language, theme=theme)
        self.app.palette = apply_palette(self.app, theme)
        localize(self.app, language)
        self.app.update()

    def test_overview_loaded_data_filter_and_selection_are_reversible(self):
        tab = self.app.overview_tab
        data = overview.demo()
        original = deepcopy(data)
        original_md = overview.markdown(data)
        tab.render(data)
        tab.filter_box.current(1)   # high
        tab.render_actions()
        ids = tab.tree.get_children()
        selected = ids[1]
        tab.tree.selection_set(selected)
        tab.select()
        tab.source_tree.selection_set("source_3")
        original_detail = tab.detail.get("1.0", "end")
        for lang, theme in (("en", "dark"), ("tr", "light"), ("en", "light")):
            self.switch(lang, theme)
            self.assertEqual(tab.filter_box.current(), 1)
            self.assertEqual(tab.filter_box.get(), "High" if lang == "en" else "Yüksek")
            self.assertEqual(tab.tree.get_children(), ids)
            self.assertEqual(tab.tree.selection(), (selected,))
            self.assertEqual(tab.source_tree.selection(), ("source_3",))
            if lang == "en":
                self.assertTrue(tab.summary.get().startswith("SAMPLE |"))
                self.assertIn("actions", tab.status.get())
                self.assertIn("Suggested action", tab.detail.get("1.0", "end"))
                self.assertEqual(tab.tree.item(selected, "values")[0], "High")
                self.assertEqual(tab.tree.item(selected, "values")[2], data["actions"][int(selected)][2])
                self.assertTrue(any("clicks" in str(canvas.itemcget(item, "text"))
                                    for canvas in tab.comparison_charts
                                    for item in canvas.find_all() if canvas.type(item) == "text"))
                self.assertEqual(tab.source_tree.item("source_0", "values")[0], "Search Console · matched URLs")
            else:
                self.assertEqual(tab.detail.get("1.0", "end"), original_detail)
            self.assertEqual(data, original)
            self.assertEqual(overview.markdown(data), original_md)
        tab.filter_box.current(0)
        tab.query.set("Broken link")
        self.assertEqual(len(tab.tree.get_children()), 1)
        self.switch("tr")
        self.assertEqual(len(tab.tree.get_children()), 1)
        self.assertIn("Kırık bağlantı", tab.tree.item(tab.tree.get_children()[0], "values")[3])

    def test_real_user_text_and_unknown_data_not_translated(self):
        raw = "İstanbul özel not, Google bağlantısı yok"
        self.assertEqual(overview_display.detail(raw, "en", False), raw)
        evidence = "1200 → 700 tıklama (-500) · %41.67 düşüş | https://example.org/özel"
        self.assertEqual(overview_display.detail(evidence, "en", False),
                         "1200 → 700 clicks (-500) · 41.67% decline | https://example.org/özel")
        metric = {"unit": "tıklama", "before": None}
        self.assertEqual(overview_display.metric(metric, "before", "en"), "Unknown")
        self.assertEqual(overview_display.metric({"unit": "tıklama", "before": 0}, "before", "en"), "0 clicks")

    def test_manual_profile_label_preserves_colliding_real_profile(self):
        app = self.app
        app.profile_combo = ttk.Combobox(app, state="readonly",
                                        values=("(Manuel seçim)", "(Manual selection)", "İstanbul özel"))
        app.manual_profile_label = lambda names: App.manual_profile_label(app, names)
        app.profile_combo.current(1)
        app.ui_preferences["language"] = "en"
        App.relabel_profile_combo(app)
        self.assertEqual(app.profile_combo.current(), 1)
        self.assertEqual(app.profile_combo.get(), "(Manual selection)")
        self.assertNotEqual(app.profile_combo.cget("values")[0], app.profile_combo.get())
        app.profile_combo.current(0)
        app.ui_preferences["language"] = "tr"
        App.relabel_profile_combo(app)
        self.assertEqual(app.profile_combo.current(), 0)
        self.assertEqual(app.profile_combo.get(), "(Manuel seçim)")
        self.assertEqual(app.profile_combo.cget("values")[1:], ("(Manual selection)", "İstanbul özel"))

    def test_weekly_window_loaded_values_notes_and_drafts_relocalize(self):
        # Samples use synthetic local values only. Real-window test uses temp DB.
        sample = WeeklyWindow(self.app, sample=True)
        original = deepcopy(sample.event_records)
        self.assertEqual(len(sample.metrics.get_children()), 13)
        row = "GSC_0"
        sample.metrics.selection_set(row)
        sample.bottom_tabs.select(1)
        window = WeeklyWindow(self.app)
        note_date = weekly.defaults()[2]
        self.history.save_note(self.profile, note_date, CATEGORIES[1], "Kişisel özgün not")
        window.reload_notes()
        window.show_notes()
        note_iid = window.notes.get_children()[0]
        window.notes.selection_set(note_iid)
        self.app.update()
        window.category.current(3)
        window.note.set("Kaydedilmemiş taslak")
        window.goal_metric_box.current(1)
        window.goal_target.set("123")
        window.goal_direction.set("≤")
        window.set_status("Önce iki dönemin verisini yükleyin.")
        with patch.object(window, "evaluate_loaded_alerts") as alerts:
            for lang, theme in (("en", "dark"), ("tr", "light"), ("en", "light")):
                self.switch(lang, theme)
                self.assertEqual(sample.metrics.selection(), (row,))
                self.assertEqual(sample.bottom_tabs.index(sample.bottom_tabs.select()), 1)
                self.assertEqual(sample.event_records, original)
                self.assertEqual(len(sample.metrics.get_children()), 13)
                self.assertEqual(window.category.current(), 3)
                self.assertEqual(window.category.get(), translate(CATEGORIES[3], lang))
                self.assertEqual(window.note.get(), "Kaydedilmemiş taslak")
                self.assertEqual(window.goal_target.get(), "123")
                self.assertEqual(window.goal_direction.get(), "≤")
                self.assertEqual(window.notes.item(note_iid, "values")[-1], "Kişisel özgün not")
                if lang == "en":
                    self.assertTrue(sample.title().startswith("Weekly performance"))
                    self.assertEqual(sample.metrics.item(row, "values")[0], "GSC · Clicks")
                    self.assertIn("Property", sample.status.get())
                    self.assertEqual(sample.bottom_tabs.tab(1, "text"), "Alerts & event history")
                    self.assertIn("threshold", sample.events.item("ev_0", "values")[-1])
                    self.assertIn("New finding", sample.events.item("ev_1", "values")[-1])
                    self.assertIn("New finding", sample.marker_text.get())
                    self.assertNotIn("TEMSİLİ", sample.marker_text.get())
                    self.assertEqual(window.status.get(), "Load the two periods first.")
                else:
                    self.assertEqual(sample.metrics.item(row, "values")[0], "GSC · Tıklama")
                    self.assertIn("Mülk", sample.status.get())
            alerts.assert_not_called()
        self.assertEqual(self.history.notes(self.profile)[0][-1], "Kişisel özgün not")
        self.app.client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
