from contextlib import closing
import sqlite3
import tempfile
import tkinter as tk
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from analytics_tool import weekly
from analytics_tool.appearance import translate
from analytics_tool.google_api import GoogleClient
from analytics_tool.local_transfer import transfer_local_data
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.tracking import History
from analytics_tool.weekly_ui import WeeklyWindow, metric_row


def profile():
    return persisted_profile(make_profile("Demo", "https://site.example/", "sc-domain:site.example",
                                          "properties/12", "accounts/pub-123", "site.example"))


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.profile = p = profile()
        self.resources = ({"a": p["ga"]}, {"b": p["sc"]}, {"c": p["ad_account"]},
                          {p["ad_account"]: [p["ad_domain"]]})
        self.client = GoogleClient(data=MagicMock(), sc=MagicMock(), ads=MagicMock())
        self.ga = self.client.data.properties.return_value.runReport
        self.sc = self.client.sc.searchanalytics.return_value.query
        self.ads = self.client.ads.accounts.return_value.reports.return_value.generate
        self.ga_result = dict(dimensionHeaders=[dict(name="dateRange")],
                              metricHeaders=[dict(name=m) for m in weekly.GA],
                              rows=[dict(dimensionValues=[dict(value=key)],
                                         metricValues=[dict(value=str(n)) for n in values])
                                    for key, values in (("cur", (2, 4, 8)), ("prev", (1, 2, 4)))])
        self.ga.return_value.execute.return_value = self.ga_result
        self.sc.return_value.execute.return_value = dict(rows=[dict(clicks=10, impressions=100,
                                                                    ctr=0.1, position=6.126)])
        self.ads_result = dict(headers=[dict(name=m) for m in weekly.ADS],
                               totals=dict(cells=[dict(value=v) for v in ("1.25", "100", "250", "0")]))
        self.ads_result["headers"][0]["currencyCode"] = "TRY"
        def respond(**kwargs):
            for key in ("startDate", "endDate"):
                self.ads_result[key] = {part: kwargs[key + "_" + part] for part in ("year", "month", "day")}
            return self.ads.return_value
        self.ads.side_effect = respond
        self.ads.return_value.execute.return_value = self.ads_result

    def collect(self):
        return weekly.collect(self.client, self.profile, self.resources, weekly.defaults())

    def test_periods(self):
        previous, current = weekly.periods(weekly.defaults())
        self.assertEqual(current[1], weekly.utc_day() - timedelta(days=4))
        self.assertEqual(current[0] - previous[0], timedelta(days=7))
        self.assertEqual(current[0] - previous[1], timedelta(days=1))
        dates = ("2024-02-28", "2024-02-29", "2024-03-03", "2024-03-04")
        weekly.periods(dates, date(2024, 3, 8))
        with self.assertRaises(ValueError):
            weekly.periods(dates, date(2024, 3, 7))
        for end in ("2024-02-28", "2024-03-03", "bad"):
            with self.assertRaises(ValueError):
                weekly.periods((dates[0], end, *dates[2:]))

    def test_direct_totals_and_budget(self):
        data = self.collect()
        for request, count in ((self.ga, 1), (self.sc, 2), (self.ads, 2)):
            self.assertEqual(request.call_count, count)
            self.assertEqual(request.return_value.execute.call_count, count)
        self.assertEqual(data["GA4"][0].values, (1, 2, 4))
        self.assertEqual(weekly.difference(*data["GA4"], 1), (2, 100))
        self.assertEqual(len(self.ga.call_args.kwargs["body"]["dateRanges"]), 2)
        for call in self.sc.call_args_list:
            body = call.kwargs["body"]
            self.assertNotIn("dimensions", body)
            self.assertEqual((body["type"], body["dataState"], body["aggregationType"]), ("web", "final", "byProperty"))
        self.assertEqual(data["GSC"][0].value(2), 10)
        for call in self.ads.call_args_list:
            self.assertEqual(call.kwargs["filters"], ["OWNED_SITE_DOMAIN_NAME==site.example"])
            self.assertNotIn("dimensions", call.kwargs)
        self.assertEqual(data["AdSense"][0].values, (1.25, 100, 250, 0, 12.5, 2.5))

    def test_independent_failures_and_missing(self):
        self.ga.return_value.execute.side_effect = RuntimeError("private response")
        self.sc.return_value.execute.side_effect = [dict(rows=[]), RuntimeError()]
        data = self.collect()
        self.assertEqual(data["GA4"][0].quality, "Sorgu hatası")
        self.assertEqual(data["GSC"][0].quality, "Eksik")
        self.assertIsNone(data["GSC"][0].value(0))
        self.assertEqual(data["AdSense"][1].value(3), 0)
        self.ga.return_value.execute.assert_called_once()
        self.assertEqual(self.sc.call_count, 2)

    def test_unmapped_or_wrong_scope(self):
        self.resources = ({}, {}, {}, {})
        self.collect()
        for request in (self.ga, self.sc, self.ads):
            request.assert_not_called()

    def test_domain_and_aggregation_guards(self):
        self.profile["url"] = "https://wrong.example/"
        self.collect()
        self.sc.assert_not_called()
        self.ads.assert_not_called()
        self.profile = profile()
        self.sc.return_value.execute.return_value["responseAggregationType"] = "byPage"
        self.ga_result["rows"][1]["dimensionValues"][0]["value"] = "cur"
        data = self.collect()
        self.assertEqual(data["GSC"][0].quality, "Kapsam belirsiz")
        self.assertIsNone(data["GA4"][1].value(0))

    def test_missing_currency_no_matches_and_zero_denominator(self):
        self.ads_result["headers"][0].pop("currencyCode")
        self.ads_result["totals"]["cells"][1]["value"] = "0"
        pair = self.collect()["AdSense"]
        self.assertIsNone(pair[0].value(4))
        self.assertEqual(weekly.difference(*pair, 0), (None, None))
        self.ads_result["totalMatchedRows"] = "0"
        self.assertIsNone(self.collect()["AdSense"][0].value(0))

    def test_subcent_amounts_and_signed_changes(self):
        def row(old, new):
            pair = [weekly.total((Decimal(v),), currency="TRY") for v in (old, new)]
            return metric_row("AdSense", "Tahmini gelir", 0, *pair)

        self.assertEqual(row("0.001", "0.002"), ("0.001 TRY", "0.002 TRY", "+0.001 TRY", "+100%"))
        self.assertEqual(row("0.002", "0.001")[2], "-0.001 TRY")
        self.assertEqual(row("0", "0.00001"), ("0 TRY", "0.00001 TRY", "+0.00001 TRY", "—"))

    def assert_unreliable(self, source):
        pair = self.collect()[source]
        self.assertNotEqual(pair[1].quality, "Tam")
        self.assertEqual(weekly.difference(*pair, 0), (None, None))

    def test_ga_header_width_and_counts(self):
        row = self.ga_result["rows"][0]
        values = row["metricValues"]
        for invalid in (values[:-1], values + [dict(value="4")], None, [None] * 3):
            with patch.dict(row, metricValues=invalid):
                self.assert_unreliable("GA4")
        for invalid in ("NaN", "inf", "-1", "0.5", True):
            with patch.dict(values[0], value=invalid):
                self.assert_unreliable("GA4")
        self.ga_result["metricHeaders"].reverse()
        self.assert_unreliable("GA4")

    def test_gsc_bounds_and_malformed_rows(self):
        response = self.sc.return_value.execute.return_value
        row = response["rows"][0]
        for name, invalid in (("clicks", -1), ("impressions", -2), ("ctr", -0.001), ("ctr", 1.001),
                              ("position", 0.9), ("position", "NaN"), ("position", "Inf")):
            with self.subTest(name=name, value=invalid), patch.dict(row, {name: invalid}):
                self.assert_unreliable("GSC")
        for ctr in (0, 1):
            with patch.dict(row, ctr=ctr, clicks=0, position=1):
                self.assertEqual(self.collect()["GSC"][0].quality, "Tam")
        for rows in ([None], [{"keys": ["url"]}], [row, row]):
            with patch.dict(response, rows=rows):
                self.assert_unreliable("GSC")

    def test_adsense_counts_currency_and_negative_adjustments(self):
        cells = self.ads_result["totals"]["cells"]
        for cell in cells[1:]:
            with patch.dict(cell, value="-1"):
                self.assert_unreliable("AdSense")
        for code in ("", "   ", "tl", "US1", "usd", "TRY ", 123):
            with patch.dict(self.ads_result["headers"][0], currencyCode=code):
                self.assert_unreliable("AdSense")
        for invalid in ("NaN", "-Infinity", "bad", "1e999999"):
            with patch.dict(cells[0], value=invalid):
                self.assert_unreliable("AdSense")
        with patch.dict(cells[0], value="-0.001"):
            report = self.collect()["AdSense"][0]
            self.assertEqual(report.quality, "Tam")
            self.assertEqual(report.value(0), Decimal("-0.001"))
            self.assertEqual(report.value(4), Decimal("-0.01"))
            self.assertEqual(report.value(3), 0)

    def test_warnings_and_deltas(self):
        self.ga_result["metadata"] = dict(subjectToThresholding=True)
        self.ads_result["warnings"] = ["partial"]
        data = self.collect()
        for key in ("GA4", "AdSense"):
            self.assertEqual(weekly.difference(*data[key], 0), (None, None))
        cells = metric_row("AdSense", "Tahmini gelir", 0, *data["AdSense"])
        self.assertIn("TRY *", cells[0])
        self.assertEqual(cells[-1], "—")
        total = weekly.total
        self.assertEqual(weekly.difference(total((0,)), total((4,)), 0), (4, None))
        self.assertEqual(weekly.difference(total((None,)), total((4,)), 0), (None, None))
        self.assertEqual(weekly.difference(total((1,), currency="USD"), total((4,), currency="TRY"), 0),
                         (None, None))


class NotesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        self.target = Path(temp.name) / "target"
        self.target.mkdir()
        path = self.source / "ciktilar" / "tracking.sqlite3"
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as con, con:
            con.execute("CREATE TABLE legacy (value INTEGER)")
        self.history = History(path)
        self.a, self.b = profile(), profile()

    def test_edit_delete_and_transfer(self):
        db = self.history
        day = "2023-01-02"
        record = db.save_note(self.a, day, "Tema", "A < B")
        self.assertFalse(db.notes(self.b))
        with self.assertRaises(ValueError):
            db.save_note(self.b, day, "Tema", "B", record)
        with self.assertRaises(ValueError):
            db.delete_note(self.b, record)
        db.save_note(self.a, day, "Teknik", "Yeni", record)
        self.assertEqual(db.notes(self.a), [(record, day, "Teknik", "Yeni")])
        transfer_local_data(self.source, self.target)
        new = History(self.target / "ciktilar" / "tracking.sqlite3")
        with new.db() as con:
            con.execute("SELECT * FROM legacy")
        self.assertEqual(db.notes(self.a), new.notes(self.a))
        db.delete_note(self.a, record)
        self.assertFalse(db.notes(self.a))
        for note in ("", "a" * 241, "x\ny"):
            with self.assertRaises(ValueError):
                db.save_note(self.a, day, "Tema", note)

    def make_app(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.tr = lambda text: translate(text, "en")
        app.active_profile = lambda: self.a
        app.connected = False
        app.tracking_tab = MagicMock()
        app.tracking_tab.database.return_value = self.history
        app.overview_tab = tab = OverviewTab(app, app, lambda: None)
        return app

    def test_rename_remap_and_late_response(self):
        app = self.make_app()
        app.connected = True
        app.busy = False
        app.client = MagicMock()
        app._set_busy = MagicMock()
        account = self.a["ad_account"]
        app.props, app.sites, app.accts = {"id": self.a["ga"]}, {}, {}
        app.ad_sites = {account: ["site.example"]}
        tab = app.overview_tab
        tab.show_weekly()
        window = tab.weekly
        window.note.set("Draft A")
        window.render(weekly.demo())
        self.a["name"] = "Renamed"
        tab.reset()
        self.assertIn("Renamed", window.title())
        self.assertEqual(window.note.get(), "Draft A")
        self.assertEqual(len(window.metrics.get_children()), 13)
        self.a["ga"] = "properties/34"
        tab.reset()
        self.assertFalse(window.metrics.get_children())
        with patch("analytics_tool.weekly.collect", return_value=weekly.demo()) as collect, \
                patch("analytics_tool.weekly_ui.threading.Thread") as thread, patch.object(app, "after") as after:
            window.load()
            self.a["ga"] = "properties/56"
            app.props.clear()
            app.ad_sites[account].clear()
            tab.reset()
            thread.call_args.kwargs["target"]()
            _, snapshot, resources, _ = collect.call_args.args
            self.assertEqual(snapshot["ga"], "properties/34")
            self.assertEqual(resources[0]["id"], "properties/12")
            self.assertEqual(resources[3][account], ("site.example",))
            with self.assertRaises(TypeError):
                snapshot["ga"] = "changed"
            # Restore the original scope before polling. The old response stays invalid.
            self.a["ga"] = "properties/34"
            app.props["id"] = "properties/12"
            app.ad_sites[account].append("site.example")
            tab.reset()
            after.call_args.args[1]()
        self.assertFalse(window.metrics.get_children())
        self.assertEqual(window.note.get(), "Draft A")
        self.assertFalse(window.fetch.instate(["disabled"]))
        window.save()
        self.assertEqual(self.history.notes(self.a)[0][-1], "Draft A")

    def test_profile_reset_and_offline_sample(self):
        app = self.make_app()
        tab = app.overview_tab
        sample = WeeklyWindow(app, sample=True)
        self.assertIsNone(app.grab_current())
        self.assertEqual(len(sample.metrics.get_children()), 13)
        app.tracking_tab.database.assert_not_called()
        sample.destroy()
        self.history.save_note(self.a, weekly.defaults()[0], "Tema", "A")
        tab.show_weekly()
        window = tab.weekly
        tab.show_weekly()
        self.assertIs(tab.weekly, window)
        self.assertIsNone(app.grab_current())
        window.example()
        window.example()
        self.assertEqual(sum(isinstance(w, WeeklyWindow) for w in window.winfo_children()), 1)
        self.assertIsNone(app.grab_current())
        app.busy = False
        app.connected = True
        app.props, app.sites, app.accts, app.ad_sites = {}, {}, {}, {}
        app.client = MagicMock()
        # Drive just this window's callbacks, without pumping timers from other Tk tests.
        app._set_busy = MagicMock()
        with patch("analytics_tool.weekly.collect", return_value=weekly.demo()) as collect, \
                patch("analytics_tool.weekly_ui.threading.Thread") as thread, patch.object(app, "after") as after:
            window.load()
            thread.call_args.kwargs["target"]()
            after.call_args.args[1]()
            collect.assert_called_once()
            app._set_busy.assert_called_with(False)
        self.assertEqual(len(window.metrics.get_children()), 13)
        key = window.notes.get_children()[0]
        self.assertEqual(window.notes.item(key, "values")[0], "Previous")
        window.notes.selection_set(key)
        with patch("analytics_tool.weekly_ui.messagebox.askyesno", return_value=False):
            window.delete()
        self.assertTrue(self.history.notes(self.a))
        # A successful URL inspection resets the overview on the same profile.
        window.note.set("Unsaved draft")
        tab.reset()
        self.assertEqual(window.note.get(), "Unsaved draft")
        self.assertEqual(len(window.metrics.get_children()), 13)
        # Google reconnect clears provider data while preserving the local editor.
        app.connected = False
        tab.reset()
        self.assertFalse(window.metrics.get_children())
        self.assertEqual(window.note.get(), "Unsaved draft")
        app.active_profile = lambda: self.b
        tab.reset()
        self.assertFalse(window.winfo_exists())
        tab.show_weekly()
        self.assertFalse(tab.weekly.metrics.get_children())
        self.assertFalse(tab.weekly.notes.get_children())
        self.assertEqual(tab.weekly.note.get(), "")
        tab.weekly.note.set("Draft B")
        app.active_profile = lambda: self.a
        tab.reset()
        tab.show_weekly()
        tab.weekly.select(None)
        self.assertEqual(tab.weekly.note.get(), "Unsaved draft")
        self.assertEqual(tab.weekly.selected(), int(key))
        tab.weekly.save()
        self.assertEqual(len(self.history.notes(self.a)), 1)
        self.assertEqual(self.history.notes(self.a)[0][-1], "Unsaved draft")
        self.assertFalse(self.history.notes(self.b))
        app.active_profile = lambda: self.b
        tab.reset()
        tab.show_weekly()
        self.assertEqual(tab.weekly.note.get(), "Draft B")
