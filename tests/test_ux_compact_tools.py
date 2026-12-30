"""Offline UX controls, display-only language/time, and scan safeguards."""
import tkinter as tk
import unittest
from unittest.mock import patch
from analytics_tool.app import App
from analytics_tool.appearance import PALETTES, CanonicalCombo
from analytics_tool.config import NONE, ALL_SITES
from analytics_tool.formatting import display_utc
from tkinter import ttk


class PresentationTests(unittest.TestCase):
    def test_display_utc_only_with_explicit_timezone(self):
        source = "2026-11-08T12:00:10.123456+03:00"
        self.assertEqual(display_utc(source, "en"), "2026-11-08 09:00:10.123456 UTC")
        self.assertEqual(display_utc(source, "tr"), "08.11.2026 09:00:10.123456 UTC")
        for raw in ("", "2026-11-08", "2026-11-08T12:00:10", "unknown", "2026-99-01T00:00:00Z"):
            self.assertEqual(display_utc(raw), raw)

    def test_input_border_contrast(self):
        def lum(h):
            values = [v / 255 for v in bytes.fromhex(h[1:])]
            lin = [v / 12.92 if v <= .04045 else ((v + .055)/1.055)**2.4 for v in values]
            return sum(v * f for v, f in zip(lin, (.2126, .7152, .0722)))
        for palette in PALETTES.values():
            a, b = sorted((lum(palette["surface"]), lum(palette["input_border"])))
            self.assertGreaterEqual((b + .05)/(a + .05), 3)


class CompactUiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        if self.app.active_profile() or self.app.connected:
            self.skipTest("The checkout has an active profile")
        self.app.geometry("1334x678+0+0")
        self.app.ui_preferences["language"] = "en"
        self.app.apply_appearance()
        self.app.update()

    def test_menu_actions_and_busy_controls(self):
        app = self.app
        t = app.technical_tab
        app.open_section(t)
        app.update()
        self.assertTrue(t.other_button.winfo_ismapped())
        self.assertFalse(t.settings_frame.winfo_ismapped())
        self.assertFalse(t.progress_bar.winfo_ismapped())
        self.assertIn("Select a row", t.detail.get("1.0", "end"))
        t.populate_other_tools()
        self.assertEqual(t.other_menu.index("end")+1, 7)
        self.assertTrue(all(not b.winfo_ismapped() for b in t.tool_buttons))
        index = t.tool_buttons.index(t.policy_button)
        self.assertEqual(t.other_menu.entrycget(index, "state"), "disabled")
        t.settings_button.invoke()
        app.update()
        self.assertTrue(t.budget_entry.winfo_ismapped())
        t.budget.set("42")
        t.delay.set("0.8")
        self.assertIn("42 requests", t.settings_label.get())
        t.settings_button.invoke()
        self.assertEqual(t.options(), (42, .8))
        with patch("analytics_tool.technical.request", side_effect=AssertionError("unexpected HTTP")):
            t.other_menu.invoke(t.tool_buttons.index(t.example_button))
            app.update()
            self.assertTrue(t.sample)
            t.tree.selection_set(t.tree.get_children()[0])
            app.update()
            t.populate_other_tools()
            self.assertEqual(t.other_menu.entrycget(index, "state"), "normal")
            t.other_menu.invoke(index)
            app.update()
            self.assertTrue(t.policy_window.winfo_exists())
            t.close_policy()
        t.busy(True)
        app.update()
        self.assertTrue(t.progress_bar.winfo_ismapped())
        self.assertTrue(t.pause_button.winfo_ismapped())
        self.assertTrue(t.cancel_button.winfo_ismapped())
        self.assertTrue(t.other_button.instate(("disabled",)))
        t.populate_other_tools()
        self.assertTrue(all(t.other_menu.entrycget(i, "state") == "disabled" for i in range(7)))
        t.busy(False)
        app.update()
        self.assertFalse(t.progress_bar.winfo_ismapped())

    def test_csv_steps_hide_empty_result_panel(self):
        t = self.app.traffic_tab
        self.app.open_section(t)
        self.app.update()
        self.assertTrue(t.form.winfo_ismapped())
        self.assertFalse(t.result_panel.winfo_ismapped())
        self.assertEqual(t.step_files.cget("text"), "1. Files and property")
        self.assertEqual(t.step_dates.cget("text"), "2. Periods")
        self.assertEqual(t.step_confirm.cget("text"), "3. Confirm and compare")
        with patch("SiteHealth.fetch", side_effect=AssertionError("unexpected HTTP")):
            t.example_button.invoke()
            self.app.update()
        self.assertTrue(t.sample)
        self.assertTrue(t.result_panel.winfo_ismapped())
        self.assertFalse(t.form.winfo_ismapped())

    def test_canonical_combo_collisions_and_localization(self):
        app = self.app
        c = app.cb_prop
        c.config(values=[NONE, "(None)", "Tümü"])
        c.current(0)
        self.assertEqual(c.get(), NONE)
        self.assertNotEqual(c.tk.call(c._w, "get"), "(None)")
        c.current(1)
        self.assertEqual(c.get(), "(None)")
        self.assertEqual(c.tk.call(c._w, "get"), "(None)")
        c.current(2)
        self.assertEqual(c.get(), "Tümü")
        app.cb_range.set("Son 7 gün")
        self.assertEqual(app.cb_range.tk.call(app.cb_range._w, "get"), "Last 7 days")
        self.assertEqual(app.cb_range.get(), "Son 7 gün")
        app.cb_mode.current(0)
        self.assertEqual(app.cb_mode.tk.call(app.cb_mode._w, "get"), "All")
        self.assertEqual(app.cb_mode.get(), "Tümü")
        app.ui_preferences["language"] = "tr"
        app.apply_appearance()
        self.assertEqual(app.cb_range.get(), "Son 7 gün")
        self.assertEqual(app.cb_range.tk.call(app.cb_range._w, "get"), "Son 7 gün")
        self.assertEqual(c.get(), "Tümü")
        self.assertEqual(app.cb_ad_site.get(), ALL_SITES)
