"""Offline acceptance of UX package 2, using only bundled sample data."""
import tkinter as tk
import unittest
from unittest.mock import patch
from analytics_tool.app import App
from analytics_tool.appearance import walk
from analytics_tool.publisher import demo
from analytics_tool.site_profiles import make_profile
from tkinter import ttk


class RelatedPeriodTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        if self.app.active_profile() or self.app.connected:
            self.skipTest("The checkout has an active profile")
        self.app.ui_preferences["language"] = "en"
        self.app.apply_appearance()
        self.app.geometry("1334x678+0+0")
        self.app.update()

    def test_startup_summary_and_exact_related_row_filter(self):
        app = self.app
        overview = app.overview_tab
        manage = [w for w in walk(app) if isinstance(w, ttk.Button)
                  and w.winfo_ismapped() and w.cget("text") == "Manage sites"]
        self.assertEqual(len(manage), 1)
        self.assertFalse(overview.start_refresh.winfo_ismapped())
        self.assertFalse(overview.status_label.winfo_ismapped())
        with patch("SiteHealth.fetch", side_effect=AssertionError("unexpected HTTP")):
            overview.start_sample.invoke()
            app.update()
        selected = overview.data["actions"][int(overview.tree.selection()[0])]
        self.assertEqual(selected[2], "https://pilot.example/rehber")
        overview.related_button.invoke()
        app.update()
        rows = [overview.tree.item(item, "values") for item in overview.tree.get_children()]
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(row[2] == selected[2] for row in rows))
        self.assertIn("Exact URL filter", overview.status.get())
        overview.query.set("/rehber")
        app.update()
        self.assertIsNone(overview.exact_query)
        self.assertTrue(any("?" in overview.tree.item(item, "values")[2] for item in overview.tree.get_children()))

    def test_sample_earnings_exact_amounts_periods_and_no_fetch(self):
        app = self.app
        revenue = app.publisher_tab
        revenue.start.set("2025-01-01")
        revenue.end.set("2025-01-07")
        revenue.example()
        with patch("analytics_tool.weekly.collect", side_effect=AssertionError("unexpected Google call")):
            revenue.change_button.invoke()
            app.update()
            window = revenue.change_window
            self.assertTrue(window.sample)
            self.assertEqual(window.dates_text(), ("2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14"))
            self.assertEqual(window._revenue.delta, -4)
            self.assertEqual(window.bottom_tabs.select(), str(window.revenue_tab))
            revenue.change_button.invoke()
            self.assertIs(revenue.change_window, window)
        self.assertEqual(revenue.start.get(), "2025-01-01")
        self.assertIn("Displaying:", revenue.status.display("en"))
        self.assertIn("2026-11-08", revenue.status.display("en"))
        self.assertEqual(window._revenue.status, "Tam")

    def test_real_revenue_carries_dates_only_and_rejects_wrong_profile(self):
        app = self.app
        revenue = app.publisher_tab
        data = demo()
        profile = make_profile("Local fixture", "https://pilot.example/", ad_account=data["account"], ad_domain=data["site"])
        with patch.object(app, "active_profile", return_value=profile), \
                patch.object(app.overview_tab, "show_weekly") as weekly, \
                patch("analytics_tool.weekly.collect", side_effect=AssertionError("unexpected Google call")):
            revenue.render(data, sample=False)
            revenue.change_button.invoke()
            weekly.assert_called_once_with(dates=("2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14"), revenue=True)
        with patch.object(app, "active_profile", return_value=None), patch.object(app.overview_tab, "show_weekly") as weekly:
            revenue.change_button.invoke()
            weekly.assert_not_called()

    def test_next_fetch_and_displayed_period_are_distinct(self):
        app = self.app
        page = app.page_tab
        page.start.set("2025-01-01")
        page.end.set("2025-01-07")
        page.example()
        app.open_section(page)
        app.update()
        self.assertEqual(page.start.get(), "2025-01-01")
        self.assertIn("Displaying:", page.status.display("en"))
        self.assertIn("2026-11-08", page.status.display("en"))
        labels = [w.cget("text") for w in walk(page) if isinstance(w, ttk.Label) and w.winfo_ismapped()]
        self.assertIn("Next fetch period", labels)
