"""Measure mapped widgets in the actual entry point, without live data."""
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from analytics_tool.app import App


class ShortClientTests(unittest.TestCase):
    def test_metrivue_pyw_short_client(self):
        errors = []
        mainloop = App.mainloop

        def run(root):
            root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

            def drive():
                try:
                    self.exercise(root)
                except Exception as exc:
                    errors.append(exc)
                finally:
                    root.quit()
                    for timer in root.tk.call("after", "info"):
                        root.tk.call("after", "cancel", timer)
                    root.destroy()

            root.after(50, drive)
            mainloop(root)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple("analytics_tool.app", BASE=Path(tmp), TOKEN=Path(tmp)/"no-token", OUT=Path(tmp)), \
                patch("analytics_tool.tracking_ui.OUT", Path(tmp)), \
                patch.object(sys, "argv", ["metrivue.pyw"]), patch.object(App, "mainloop", run), \
                patch("analytics_tool.app.load_config", return_value={}), \
                patch("analytics_tool.diagnostics.start_log"), patch("analytics_tool.app.GoogleClient") as client, \
                patch("socket.getaddrinfo") as network:
            try:
                with self.assertRaises(SystemExit) as rc:
                    runpy.run_path(str(Path(__file__).resolve().parents[1]/"metrivue.pyw"), run_name="__main__")
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            self.assertEqual(rc.exception.code, 0)
            self.assertEqual(client.return_value.mock_calls, [])
            network.assert_not_called()

    def visible(self, widget, parent):
        self.assertTrue(widget.winfo_ismapped(), str(widget))
        for axis, dimension in (("rootx", "width"), ("rooty", "height")):
            offset = getattr(widget, "winfo_"+axis)() - getattr(parent, "winfo_"+axis)()
            size = getattr(widget, "winfo_"+dimension)()
            self.assertGreaterEqual(offset, 0, str(widget))
            self.assertGreaterEqual(size, getattr(widget, "winfo_req"+dimension)(), str(widget))
            self.assertLessEqual(offset+size, getattr(parent, "winfo_"+dimension)(), str(widget))

    def exercise(self, root):
        root.maxsize(max(1600, root.winfo_screenwidth()), max(900, root.winfo_screenheight()))
        overview, traffic = root.overview_tab, root.traffic_tab
        tech, income, tracking = root.technical_tab, root.publisher_tab, root.tracking_tab
        root.geometry("760x450+0+0")
        root.update()
        self.visible(overview.start_weekly, overview)
        overview.start_sample.invoke()
        root.update()
        cases = [(overview, overview.tree, overview.next_button, overview.related_button),
                 (traffic, traffic.tree, traffic.compare_button, traffic.query_button),
                 (tech, tech.tree, tech.settings_button, tech.other_button),
                 (income, income.policy, income.scope_button, income.request_button),
                 (tracking, tracking.point_table, tracking.profile_link, tracking.compare_button)]
        for width, height in ((760, 450), (1366, 768)):
            root.geometry(f"{width}x{height}+0+0")
            root.update()
            if (root.winfo_width(), root.winfo_height()) != (width, height):
                root.overrideredirect(True)
                root.geometry(f"{width}x{height}+0+0")
                root.update()
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertEqual((root.winfo_width(), root.winfo_height()), (width, height))
                    counts = []
                    for tab, tree, *buttons in cases:
                        root.open_section(tab)
                        root.update()
                        for button in buttons:
                            self.visible(button, tab)
                        self.assertTrue(tree.winfo_ismapped())
                        boxes = [tree.bbox(i) for i in tree.get_children()]
                        rows = sum(1 for b in boxes if b and b[1]+b[3] <= tree.winfo_height())
                        self.assertGreaterEqual(rows, min(3 if width > 1000 else 1, len(boxes)), str(tree))
                        self.assertGreater(rows, 0)
                        counts.append(rows)
                    print("CLIENT_ROWS", width, height, lang, theme, counts, flush=True)
                    root.open_section(traffic)
                    traffic.form_visible.set(True)
                    traffic.toggle_form()
                    root.update()
                    self.visible(traffic.compare_button, traffic)
                    self.assertFalse(traffic.progress.winfo_ismapped())
                    traffic.confirm_button.focus_force()
                    root.update()
                    self.visible(traffic.confirm_button, traffic.viewport.canvas)
                    traffic.form_visible.set(False)
                    traffic.toggle_form()
        from analytics_tool.layout import set_indeterminate
        for tab in (traffic, tracking, income):
            root.open_section(tab)
            set_indeterminate(tab.progress, True)
            root.update()
            self.assertTrue(tab.progress.winfo_ismapped())
            set_indeterminate(tab.progress, False)
            root.update()
            self.assertFalse(tab.progress.winfo_ismapped())
        root.open_section(tracking)
        tracking.settings_visible.set(True)
        tracking.toggle_settings()
        root.update()
        for key, target in (("<Tab>", tracking.urls.tk_focusNext()),
                            ("<Shift-Tab>", tracking.urls.tk_focusPrev())):
            tracking.urls.focus_force()
            root.update()
            tracking.urls.event_generate(key)
            root.update()
            self.assertEqual(root.focus_get(), target)
        self.weekly_actions(root)

    def weekly_actions(self, root):
        from analytics_tool.weekly_ui import AFCWindow, WeeklyWindow
        from analytics_tool import weekly
        window = root.overview_tab.show_weekly()
        window.show_change_status()
        for button in (window.fetch, window.export_button, window.ai_brief_button, window.monitor_button):
            self.assertTrue(button.instate(["disabled"]))
        window.destroy()
        profile = dict(name="Mock", url="https://pilot.example/", _id="test-scope",
                       ga="properties/123", sc="", ad_account="", ad_domain="")
        with patch.object(root, "active_profile", return_value=profile), patch("analytics_tool.weekly.collect") as fetch:
            win = WeeklyWindow(root)
            win.show_change_status()
            self.assertTrue(win.fetch.instate(["disabled"]))
            root.connected = True
            win.sync_profile()
            self.assertFalse(win.fetch.instate(["disabled"]))
            self.assertTrue(win.export_button.instate(["disabled"]))
            dates = win.dates_text()
            win.render(weekly.demo(dates), dates)
            self.assertFalse(win.export_button.instate(["disabled"]))
            win.dates[0].set("")
            for button in (win.export_button, win.ai_brief_button, win.monitor_button):
                self.assertTrue(button.instate(["disabled"]))
            afc = AFCWindow(win, profile, dates)
            root.update()
            afc.close_button.focus_force()
            root.update()
            afc.close_button.event_generate("<Escape>")
            root.update()
            self.assertFalse(afc.winfo_exists())
            self.assertTrue(win.winfo_exists())
            fetch.assert_not_called()
            win.destroy()
            root.connected = False
