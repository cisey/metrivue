"""Synthetic Search Analytics only. Never connect or load a user configuration."""
from datetime import date, timedelta
from pathlib import Path
import runpy
import sys
import tempfile
from threading import Event
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch, call

from analytics_tool.app import App
from analytics_tool import search_surfaces as model, search_surfaces_ui as ui
from analytics_tool.google_api import GoogleClient

SITE = "sc-domain:pilot.example"
TOKEN = "SECRET_317774"
DAY = date.today() - timedelta(days=10)
WINDOWS = model.periods(DAY-timedelta(days=6), DAY)


def response(c=10, i=200, **kw):
    return {"responseAggregationType": "byPage", "rows": [dict(clicks=c, impressions=i, **kw)]}


def service(*answers):
    sc = Mock()
    request = sc.searchanalytics.return_value.query.return_value
    request.execute.side_effect = answers
    return sc


def app_stub():
    app = SimpleNamespace(connected=True, busy=False, traffic_tab=SimpleNamespace(busy=False),
                          sites={SITE: SITE}, client=GoogleClient(sc=Mock()), active_profile=lambda: None)
    for k, v in dict(cb_site=SITE, cb_range="Özel aralık", var_cmp=True,
                     e_start=str(WINDOWS[1][0]), e_end=str(DAY)).items():
        setattr(app, k, Mock())
        getattr(app, k).get.return_value = v
    return app


class SurfaceTests(unittest.TestCase):
    def test_four_totals_no_dimensions_or_retries(self):
        sc = service(response(), response(30), response(5), response(0))
        result = model.compare(sc, SITE, WINDOWS, Event())
        query = sc.searchanalytics.return_value.query
        self.assertEqual(query.call_args_list, [
            call(siteUrl=SITE, body={"startDate": str(a), "endDate": str(b), "type": source,
                 "rowLimit": 2, "aggregationType": "byPage", "dataState": "final"})
            for source in ("web", "discover") for a, b in WINDOWS])
        self.assertEqual(query.return_value.execute.call_args_list, [call(num_retries=0)]*4)
        self.assertEqual(model.changes(*result["web"])[:2], (20, 0))
        self.assertEqual(model.changes(*result["discover"]), (-5, 0, -2.5))

    def test_existing_default_report_unchanged(self):
        sc = service(response(keys=["a"], ctr=0.05, position=2))
        GoogleClient(sc=sc).sc_rows(SITE, {"dims": ["query"]}, *WINDOWS[1])
        body = sc.searchanalytics.return_value.query.call_args.kwargs["body"]
        self.assertEqual(body["dimensions"], ["query"])
        self.assertNotIn("type", body)
        self.assertNotIn("aggregationType", body)

    def test_contiguous_leap(self):
        self.assertEqual(model.periods(date(2024,3,1), date(2024,3,2), date(2024,4,1))[0],
                         (date(2024,2,28), date(2024,2,29)))

    def test_date_validation(self):
        for start, end in [(None, DAY), (DAY, None), ("", DAY), (DAY, DAY-timedelta(days=1)),
                           (DAY-timedelta(days=90), DAY), (DAY, date.today()-timedelta(days=3)),
                           (DAY-timedelta(days=420), DAY-timedelta(days=390))]:
            with self.assertRaises(ValueError):
                model.periods(start, end)
        self.assertEqual(model.periods(DAY-timedelta(days=89), DAY)[1][1], DAY)

    def test_missing_or_overlapping_windows_no_request(self):
        sc = Mock()
        for bad in (None, (), (None, None), WINDOWS[::-1], (WINDOWS[1], WINDOWS[1]), (None, WINDOWS[1])):
            with self.assertRaises(ValueError):
                model.compare(sc, SITE, bad, Event())
        sc.searchanalytics.assert_not_called()

    def test_properties(self):
        for site in (None, "", "sc-domain:", "sc-domain:x..com", "x", "https://u:p@pilot.example/",
                     "https://pilot.example/?token="+TOKEN, "https://pilot.example/#x", "bad\nsite"):
            self.assertFalse(model.valid_property(site))
        self.assertTrue(model.valid_property("https://pilot.example/area/"))

    def test_scope_approved_exactly(self):
        app = app_stub()
        self.assertEqual(ui.selection(app), (app.client.sc, SITE, WINDOWS))
        app.active_profile = lambda: {"sc": "https://pilot.example/"}
        self.assertIsNone(ui.selection(app))
        app.active_profile = lambda: {"sc": SITE}
        app.sites.clear()
        self.assertIsNone(ui.selection(app))

    def test_disconnected_or_busy(self):
        app = app_stub()
        app.connected = False
        self.assertIsNone(ui.selection(app))
        app.connected = app.busy = True
        self.assertIsNone(ui.selection(app))
        app.busy = False
        app.traffic_tab.busy = True
        self.assertIsNone(ui.selection(app))

    def test_unknown_range_and_compare_off(self):
        app = app_stub()
        app.cb_range.get.return_value = "unknown"
        self.assertIsNone(ui.selection(app))
        app.cb_range.get.return_value = "Son 7 gün"
        self.assertEqual(ui.selection(app)[2][1][1], date.today()-timedelta(days=4))
        app.var_cmp.get.return_value = False
        self.assertIsNone(ui.selection(app))

    def test_missing_or_property_aggregation(self):
        for value in (None, "auto", "byProperty", "byNewsShowcasePanel", "BY_PAGE"):
            self.assertIsNone(model.parse(dict(response(), responseAggregationType=value)))

    def test_partial_or_error(self):
        for kwargs in (dict(error=TOKEN), dict(metadata={"first_incomplete_date": str(DAY)}),
                       dict(nextPageToken=TOKEN)):
            self.assertIsNone(model.parse(dict(response(), **kwargs)))

    def test_empty_and_duplicate_rows(self):
        for rows in (None, {}, [], [None], [{}], response()["rows"]*2):
            self.assertIsNone(model.parse(dict(response(), rows=rows)))
        self.assertIsNone(model.parse({"responseAggregationType": "byPage"}))

    def test_unexpected_dimensions(self):
        for keys in ([TOKEN], "", {}, None):
            self.assertIsNone(model.parse(response(keys=keys)))
        self.assertEqual(model.parse(response(keys=[], position=0)), model.Total(10, 200))

    def test_invalid_metrics(self):
        for bad in (None, "", True, -1, 1.1, 2**53, 10**500, float("inf"), float("nan")):
            self.assertIsNone(model.parse(response(bad, 5)))
            self.assertIsNone(model.parse(response(0, bad)))
        self.assertIsNone(model.parse(response(6, 5)))
        for key in ("clicks", "impressions"):
            raw = response()
            del raw["rows"][0][key]
            self.assertIsNone(model.parse(raw))

    def test_ctr_consistency(self):
        for ctr in (1.2, -1, False, float("nan"), 0.3, None):
            self.assertIsNone(model.parse(response(ctr=ctr)))
        self.assertEqual(model.parse(response(10., 200., ctr=0.05)).ctr, 0.05)

    def test_zero_denominator(self):
        zero = model.parse(response(0, 0, ctr=0))
        self.assertIsNone(zero.ctr)
        self.assertEqual(model.changes(zero, model.Total(0, 100)), (0, 100, None))
        self.assertEqual(model.parse(response(0, 5)).ctr, 0)

    def test_missing_period_suppresses_only_own_change(self):
        sc = service(response(), response(), {}, response(0))
        result = model.compare(sc, SITE, WINDOWS, Event())
        self.assertEqual(model.changes(*result["web"]), (0, 0, 0))
        self.assertEqual(model.changes(*result["discover"]), (None, None, None))
        self.assertEqual(result["discover"][1].clicks, 0)

    def test_provider_failure_never_echoed(self):
        sc = service(*[RuntimeError(TOKEN)]*4)
        with self.assertNoLogs():
            result = model.compare(sc, SITE, WINDOWS, Event())
        self.assertEqual(result, {"web": (None, None), "discover": (None, None)})
        self.assertNotIn(TOKEN, repr(result))
        self.assertEqual(sc.searchanalytics.call_count, 4)

    def test_cancel_between_calls(self):
        stop = Event()
        sc = service()
        sc.searchanalytics.return_value.query.return_value.execute.side_effect = lambda **kw: stop.set()
        self.assertIsNone(model.compare(sc, SITE, WINDOWS, stop))
        self.assertEqual(sc.searchanalytics.call_count, 1)


class SurfaceWindowTests(unittest.TestCase):
    def test_metrivue_pyw_search_surfaces(self):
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

    def exercise(self, root):
        root.open_section(root.metrics_tab)
        root.update()

        def launch():
            root.btn_surfaces.invoke()
            root.update()
            return root.surface_window

        win = launch()
        self.assertTrue(win.fetch.instate(["disabled"]))
        win.demo.invoke()
        for size, popup in (("840x650", "550x430"), ("1334x678", "740x520")):
            root.geometry(size+"+0+0")
            win.geometry(popup+"+0+0")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertIn("TEMSİLİ" if lang == "tr" else "SAMPLE", win.summary.cget("text"))
                    self.assertEqual(len(win.tree.get_children()), 6)
                    self.assertEqual(win.tree.set("webctr", "delta"), "-1.00 pp")
                    self.assertGreater(win.tree.winfo_height(), 75)
                    self.assertGreaterEqual(win.dismiss.winfo_width(), win.dismiss.winfo_reqwidth())
        win.close()
        sc = service(response(), response(0, 0), response(), RuntimeError(TOKEN))
        root.client = GoogleClient(sc=sc)
        root.connected = True
        root.sites = {SITE: SITE}
        root.cb_site.set(SITE)
        root.cb_range.set("Son 7 gün")
        root.on_range_change()
        root.var_cmp.set(True)
        root._set_busy(False)
        tables, info = dict(root.tables), dict(root.last_info)
        with patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.app.diagnostic_event") as log, \
                patch.object(ui.messagebox, "askyesno", side_effect=[False, True]) as ask:
            win = launch()
            self.assertFalse(win.tree.get_children())
            self.assertIn(SITE, win.summary.cget("text"))
            win.fetch.invoke()
            sc.searchanalytics.assert_not_called()
            self.assertIn("4", ask.call_args.args[1])
            self.assertIn(SITE, ask.call_args.args[1])
            win.fetch.invoke()
            self.assertTrue(root.busy)
            win.confirm()
            end = time.monotonic()+5
            while root.busy and time.monotonic() < end:
                root.update()
                time.sleep(.01)
            self.assertFalse(root.busy)
            self.assertEqual(ask.call_count, 2)
            self.assertEqual(sc.searchanalytics.call_count, 4)
            self.assertEqual(win.tree.set("webclicks", "b"), "0")
            self.assertEqual(win.tree.set("webctr", "b"), "—")
            self.assertEqual(win.tree.set("discoverclicks", "delta"), "—")
            self.assertTrue(win.fetch.instate(["disabled"]))
            self.assertNotIn(TOKEN, str(win.result)+win.summary.cget("text")+win.note.cget("text"))
            self.assertEqual((root.tables, root.last_info), (tables, info))
            ai.assert_not_called()
            self.assertNotIn(SITE, str(log.mock_calls))
            self.assertNotIn(TOKEN, str(log.mock_calls))
            win.close()
            win = launch()
            root.sites.clear()
            win.fetch.invoke()
            self.assertIsNone(win.scope)
            self.assertEqual(ask.call_count, 2)
            self.assertEqual(sc.searchanalytics.call_count, 4)
            win.close()
