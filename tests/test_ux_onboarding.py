"""Offline checks for the starter and exact sample evidence navigation."""
import tkinter as tk
import unittest
from unittest.mock import patch
from tkinter import ttk
from analytics_tool.appearance import walk
from analytics_tool.traffic_loss import sample_scan, evidence_summary
from analytics_tool.app import App


class EvidenceSummaryTests(unittest.TestCase):
    def test_direct_robots_and_causality(self):
        record = sample_scan("https://pilot.example/rehber")
        summary = evidence_summary(record, "en", True)
        self.assertIn("SAMPLE · Observed: noindex (meta + X-Robots-Tag)", summary)
        self.assertIn("intentional", summary)
        self.assertIn("does not establish", summary)

    def test_redirect_and_agent_scopes_are_not_source_blocks(self):
        record = sample_scan("https://pilot.example/rehber")
        redirected = dict(record, final_url="https://pilot.example/other")
        self.assertNotIn("noindex", evidence_summary(redirected, "en"))
        scoped = dict(record, robots=("googlebot-image: noindex",),
                      x_robots=("max-image-preview: none",))
        self.assertIn("No explicit noindex signal", evidence_summary(scoped, "en"))
        unknown = dict(record, robots=None, x_robots=None)
        self.assertIn("evidence unknown", evidence_summary(unknown, "en"))
        failed = dict(record, status=404)
        self.assertIn("HTTP 404", evidence_summary(failed, "en"))
        self.assertNotIn("Observed: noindex", evidence_summary(failed, "en"))


class StarterTests(unittest.TestCase):
    def test_sample_walkthrough_exact_source_no_network(self):
        try:
            app = App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        # Tests run only on an isolated checkout; never overwrite an existing profile.
        if app.active_profile() or app.connected:
            self.skipTest("The checkout has an active profile")
        app.geometry("1334x678+0+0")
        app.update()
        overview = app.overview_tab
        self.assertTrue(overview.start.winfo_ismapped())
        self.assertFalse(overview.notebook.winfo_ismapped())
        self.assertTrue(overview.start_refresh.instate(("disabled",)))
        self.assertFalse(overview.start_refresh.winfo_ismapped())
        self.assertFalse(overview.status_label.winfo_ismapped())
        with patch("SiteHealth.fetch", side_effect=AssertionError("unexpected HTTP")), \
                patch("urllib.request.urlopen", side_effect=AssertionError("unexpected HTTP")):
            overview.start_sample.invoke()
            app.update()
            self.assertTrue(overview.data["sample"])
            self.assertTrue(all(t.sample for t in (app.traffic_tab, app.page_tab,
                app.technical_tab, app.publisher_tab, app.tracking_tab)))
            selected = overview.data["actions"][int(overview.tree.selection()[0])]
            self.assertEqual(selected[1:3], ("Search Console CSV", "https://pilot.example/rehber"))
            box = overview.tree.bbox(overview.tree.selection()[0])
            self.assertTrue(box)
            self.assertLessEqual(box[1] + box[3], overview.tree.winfo_height())
            self.assertTrue(overview.next_button.instate(("disabled",)))
            overview.source_button.invoke()
            app.update()
            self.assertEqual(app.traffic_group.select(), str(app.traffic_tab))
            detail = app.traffic_tab.detail
            self.assertIn("noindex", detail.get("1.0", "2.0"))
            self.assertTrue(all(detail.dlineinfo(f"{i}.0") for i in (1, 2, 3)))
            self.assertTrue(all(b.instate(("disabled",)) for b in app.tracking_tab.profile_actions))
            # Sample overview must not silently replace an existing non-sample comparison.
            app.traffic_tab.sample = False
            app.traffic_tab.loaded_scope = ("manual.example", ("a", "b", "c", "d"))
            before = app.traffic_tab.rows
            overview.example()
            self.assertIs(app.traffic_tab.rows, before)
            self.assertFalse(app.traffic_tab.sample)


    def test_oauth_preparation_cancel_and_ready_do_not_contact_google(self):
        try:
            app = App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.ui_preferences["language"] = "en"
        app.apply_appearance()
        def click(text):
            def find_button():
                for widget in walk(app):
                    if isinstance(widget, ttk.Button) and widget.cget("text") == text:
                        widget.invoke()
                        return
                # Avoid an unattended dialog if the expected button disappears.
                for widget in app.winfo_children():
                    if isinstance(widget, tk.Toplevel):
                        widget.destroy()
            app.after(50, find_button)
        with patch("analytics_tool.app.filedialog.askopenfilename", return_value="") as picker, \
                patch("analytics_tool.app.install_desktop_secret") as install:
            click("Continue without Google for now")
            self.assertFalse(app.choose_google_config())
            picker.assert_not_called()
            click("My file is ready")
            self.assertFalse(app.choose_google_config())
            picker.assert_called_once()
            install.assert_not_called()
