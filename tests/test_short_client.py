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
        self.run_entry(self.exercise)

    def test_afc_close_before_reply(self):
        self.run_entry(self.afc_retry)

    def run_entry(self, exercise):
        errors = []
        mainloop = App.mainloop

        def run(root):
            root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

            def drive():
                try:
                    exercise(root)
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

    def afc_retry(self, root):
        from analytics_tool import weekly

        profile = dict(name="Mock", url="https://pilot.example/", _id="test-afc", ga="", sc="",
                       ad_account="accounts/pub-123", ad_domain="pilot.example")
        root.connected = True
        root.accts = {"Mock": profile["ad_account"]}
        root.ad_sites = {profile["ad_account"]: [profile["ad_domain"]]}
        with patch.object(root, "active_profile", return_value=profile) as active:
            win = root.overview_tab.show_weekly(revenue=True)
            root.update()
            dates = win.dates_text()
            broad = weekly.demo(dates)
            win.render(broad, dates)
            pair = tuple(weekly.Total((n, 100, 200, 5, n*10, 2), "Tam", "USD",
                                      weekly.afc_scope(profile), tuple(map(str, span)))
                         for n, span in zip((10, 15), weekly.periods(dates)))
            for close in ("button", "escape", "failed", "retry"):
                with self.subTest(close=close), patch("analytics_tool.weekly.collect_afc", return_value=pair) as collect, \
                        patch("analytics_tool.weekly_ui.threading.Thread") as worker, patch.object(root, "after") as timer:
                    if close == "failed":
                        collect.side_effect = OSError("offline")
                    self.assertFalse(win.afc_button.instate(["disabled"]))
                    win.afc_button.invoke()
                    poll = timer.call_args.args[1]
                    dialog = win.afc_window
                    root.update()
                    self.assertTrue(root.busy)
                    self.assertTrue(win.afc_button.instate(["disabled"]))
                    if close == "button":
                        dialog.close_button.invoke()
                    elif close == "escape":
                        dialog.close_button.focus_force()
                        root.update()
                        dialog.close_button.event_generate("<Escape>")
                    if close in ("button", "escape"):
                        self.assertFalse(dialog.winfo_exists())
                    poll()  # No reply yet. The action must remain disabled.
                    self.assertTrue(win.afc_button.instate(["disabled"]))
                    worker.call_args.kwargs["target"]()
                    timer.call_args.args[1]()
                    collect.assert_called_once()
                    self.assertFalse(root.busy)
                    self.assertFalse(win.afc_button.instate(["disabled"]))
                    self.assertIs(win.last_results, broad)
                    if close == "retry":
                        self.assertEqual(len(dialog.table.get_children()), 6)
                    elif close == "failed":
                        self.assertFalse(dialog.table.get_children())
                    else:
                        self.assertIsNone(win.afc_window)
            for invalid in (None, {}, dict(profile, _id="other"), dict(profile, url="https://other.example/"),
                            dict(profile, ad_account=""), dict(profile, ad_domain="")):
                active.return_value = invalid
                win.update_actions()
                self.assertTrue(win.afc_button.instate(["disabled"]))
            for key in ("ad_account", "ad_domain"):
                active.return_value = dict(profile, **{key: ""})
                win.sync_profile()
                self.assertTrue(win.afc_button.instate(["disabled"]))
            active.return_value = profile
            win.sync_profile()
            self.assertFalse(win.afc_button.instate(["disabled"]))
            root.connected = False
            win.update_actions()
            self.assertTrue(win.afc_button.instate(["disabled"]))
            win.destroy()
