"""Synthetic offline Monitor history, weekly evidence and Tk entrypoint."""
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from analytics_tool import history_signals as signals, weekly
from analytics_tool.app import App
from analytics_tool.tracking import History
from analytics_tool.weekly_ui import WeeklyWindow


PROFILE = dict(name="Example", _id="synthetic", url="https://site.example/",
               ga="properties/123", sc="sc-domain:site.example",
               ad_account="accounts/pub-1", ad_domain="site.example")
CSV = "GSC CSV · Web"
UNIT = "tıklama"
STAMP = "2024-09-01T00:00:00+00:00"


def points(values=(100, 102, 98, 100, 60), days=7):
    start = date(2024, 1, 1)
    return [((start + timedelta(days=i*days)).isoformat(),
             (start + timedelta(days=(i+1)*days-1)).isoformat(), v, STAMP)
            for i, v in enumerate(values)]


def check(data, source=CSV, unit=UNIT):
    return signals.evaluate(source, unit, data, today=date(2024, 10, 1))


def loaded(index=0):
    sample = points([100] * 6)
    dates = sample[index][:2] + sample[index+1][:2]
    scopes = {"GA4": (PROFILE["ga"], "all", "property_time", "UTC", tuple(weekly.GA)),
              "GSC": (PROFILE["sc"], "web", "final", "byProperty", "PT", "overall"),
              "AdSense": (PROFILE["ad_account"], PROFILE["ad_domain"], "ACCOUNT_TIME_ZONE")}
    data = {k: tuple(replace(t, scope=scopes[k]) for t in pair)
            for k, pair in weekly.demo(dates).items()}
    return dates, data


class Signals(unittest.TestCase):
    def test_last_period_excluded_from_baseline_and_evidence_is_order_independent(self):
        data = points()
        result = check(data[::-1])
        self.assertEqual((result.center, result.mad, result.threshold), (100, 1, 30))
        self.assertEqual((result.first, result.last), (data[0][0], data[3][1]))
        self.assertEqual((result.start, result.end), data[4][:2])
        self.assertEqual(result.state, "Düşüş sinyali")
        self.assertEqual(check(points([999, 100, 102, 98, 100, 60])).center, 100)

    def test_threshold_boundaries_and_count_floor(self):
        for value, state in ((130, "Artış sinyali"), (129, "Eşik altında"),
                             (71, "Eşik altında"), (70, "Düşüş sinyali")):
            self.assertEqual(check(points([100]*4+[value], days=14)).state, state)
        self.assertEqual(check(points([20]*4+[27])).threshold, 10)
        self.assertEqual(check(points([20]*4+[27])).state, "Eşik altında")

    def test_dispersion_and_outlier(self):
        noisy = check(points([75, 125, 75, 125, 60]))
        self.assertEqual((noisy.threshold, noisy.state), (75, "Eşik altında"))
        self.assertEqual(check(points([100, 100, 100, 5000, 60])).state, "Düşüş sinyali")

    def test_weekend_pattern_compares_whole_weeks_only(self):
        # Weekdays 100, weekends 20. Every full week includes both quiet days.
        daily = [100, 100, 100, 100, 100, 20, 20] * 5
        totals = [sum(daily[i:i+7]) for i in range(0, len(daily), 7)]
        result = check(points(totals))
        self.assertEqual((result.center, result.current, result.state), (540, 540, "Eşik altında"))
        self.assertEqual(check(points(daily, days=1)).state, signals.NEED)

    def test_return_to_normal_after_single_spike(self):
        weekly_values = [100, 100, 100, 100, 5000, 100]
        self.assertEqual(check(points(weekly_values[:-1])).state, "Artış sinyali")
        normal = check(points(weekly_values))
        self.assertEqual((normal.center, normal.current, normal.state), (100, 100, "Eşik altında"))

    def test_one_day_missing_cannot_turn_into_a_drop(self):
        data = points([100] * 4 + [0])
        self.assertEqual(check(data).state, "Düşüş sinyali")
        # Last observation either ends a day early or starts a day late.
        for start, end in (("2024-01-29", "2024-02-03"), ("2024-01-30", "2024-02-05")):
            result = check(data[:-1] + [(start, end, 0, STAMP)])
            self.assertIsNone(result.current)
            self.assertIn(result.state, (signals.NEED, signals.OVERLAP))

    def test_real_zero_missing_and_low_history(self):
        self.assertEqual(check(points([100]*4+[0])).state, "Düşüş sinyali")
        for values in ([0]*4+[50], [19]*4+[50], [0, 0, 100, 100, 0]):
            self.assertEqual(check(points(values)).state, signals.SMALL)
        for value in (None, "", "NaN", "Infinity", True, -1, 0.1, "1e800"):
            for index in (0, 4):
                values = [100]*5
                values[index] = value
                self.assertEqual(check(points(values)).state, signals.INVALID)
        self.assertEqual(check(points()[:4]).state, signals.NEED)
        self.assertEqual(check([]).state, signals.NEED)

    def test_dates_duplicates_overlap_gap_and_late_unverified_point(self):
        data = points()
        self.assertEqual(check(data + [data[-1]]).state, signals.OVERLAP)
        self.assertEqual(check(data[:2] + data[3:]).state, signals.OVERLAP)
        self.assertEqual(check(points(days=6)).state, signals.NEED)
        for start, end in (("2024-01-01", "2024-01-05"), ("2024-01-07", "2024-01-09")):
            self.assertEqual(check(data + [(start, end, 100, STAMP)]).state, signals.OVERLAP)
        for bad in ("x", "2024-01-08", "2024-05-01T00:00:00"):
            self.assertEqual(check(data + [("2024-02-05", "2024-02-11", 0, bad)]).state, signals.INVALID)
        self.assertEqual(check(data + [("bad", "2024-03-10", 1, STAMP)]).state, signals.INVALID)

    def test_close_buffer_at_import_and_clock(self):
        data = points()
        for when in ("2024-02-07T23:59:59Z", "2024-02-08T00:00:00+02:00", "2025-01-01T00:00:00Z"):
            self.assertEqual(check(data[:-1]+[(*data[-1][:3], when)]).state, signals.RECENT)
        closed = data[:-1]+[(*data[-1][:3], "2024-02-08T00:00:00Z")]
        self.assertEqual(check(closed).state, "Düşüş sinyali")
        self.assertEqual(check(data, "GSC API · web · final · sayfa").state, signals.UNVERIFIED)

    def test_revenue_precision_and_unknown_unit(self):
        money = points([Decimal("10.50")]*4 + [Decimal("7.35")])
        self.assertEqual(check(money, "AdSense", "EUR").threshold, Decimal("3.15"))
        self.assertEqual(check(money, "AdSense", "EUR").state, "Düşüş sinyali")
        self.assertEqual(check(money, "AdSense", "").state, signals.INVALID)
        self.assertEqual(check(money, "AdSense", "eur").state, signals.INVALID)


class LocalHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = History(Path(tmp.name)/"test.sqlite3")

    def test_verified_weekly_reimport_is_idempotent_and_isolated(self):
        for i in (0, 2, 4, 4):
            dates, data = loaded(i)
            self.assertEqual(set(signals.save_totals(self.db, PROFILE, data, dates)), set(weekly.LABELS))
        history = self.db.series(PROFILE)
        self.assertEqual(len(history), 3)
        for (source, resource, unit), rows in history.items():
            self.assertEqual(len(rows), 6)
            self.assertIsNotNone(signals.evaluate(source, unit, rows).center)
        self.assertFalse(self.db.series(dict(PROFILE, _id="different")))
        for field in ("ga", "sc", "ad_account", "ad_domain"):
            self.assertEqual(len(self.db.series(dict(PROFILE, **{field:"changed"}))), 2)
        self.assertFalse(self.db.alert_events(PROFILE))

    def test_timezone_and_currency_separate_even_on_the_same_profile(self):
        for i in (0, 2, 4):
            dates, data = loaded(i)
            if i == 4:
                data["GA4"] = tuple(replace(t, scope=(*t.scope[:3], "GMT", t.scope[4])) for t in data["GA4"])
                data["AdSense"] = tuple(replace(t, currency="EUR") for t in data["AdSense"])
            signals.save_totals(self.db, PROFILE, data, dates)
        series = self.db.series(PROFILE)
        self.assertEqual(len(series), 5)
        for (source, resource, unit), rows in series.items():
            result = signals.evaluate(source, unit, rows)
            self.assertEqual(result.center is not None, source == signals.SEARCH)

    def test_unverified_pairs_sample_stale_dates_and_mixed_currency(self):
        dates, data = loaded()
        save = lambda rows: signals.save_totals(self.db, PROFILE, rows, dates)
        self.assertFalse(save(weekly.demo(dates)))
        for key, (a, b) in data.items():
            for bad in (replace(b, scope=()), replace(b, period=a.period), replace(b, quality="Eksik"),
                        replace(b, quality="Uyarılı / doğrulanmadı"), replace(b, values=())):
                self.assertFalse(save({key:(a, bad)}))
        a, b = data["AdSense"]
        self.assertFalse(save({"AdSense":(a, replace(b, currency="EUR"))}))
        self.assertFalse(self.db.series(PROFILE))
        self.assertEqual(save({"GA4":data["GA4"], "GSC":()}), ("GA4",))

    def test_unknown_or_provisional_revenue_cannot_replace_a_real_measurement(self):
        def save(value, incomplete):
            pub = dict(site=PROFILE["ad_domain"], account=PROFILE["ad_account"],
                       periods=[("2024-01-01", "2024-01-07", (value, "USD", incomplete))])
            return self.db.import_metrics(PROFILE, publisher=pub)

        self.assertEqual(save(25, False), 1)
        for value, incomplete in ((0, True), (None, False), (0, None)):
            self.assertEqual(save(value, incomplete), 0)
        key = ("AdSense", PROFILE["ad_domain"], "USD")
        self.assertEqual(self.db.series(PROFILE)[key][0][2], 25)
        self.assertEqual(save(0, False), 1)
        self.assertEqual(self.db.series(PROFILE)[key][0][2], 0)

    def import_csv_with_missing_last_week(self):
        for i, values in enumerate(((100, 100), (100, 100), (40, None))):
            dates, _ = loaded(2 * i)
            traffic = dict(property=PROFILE["sc"], filter_label="Web", dates=dates,
                           rows=[(PROFILE["url"], *values, None)])
            self.db.import_metrics(PROFILE, traffic=traffic)
        return self.db.series(PROFILE)[CSV, PROFILE["url"], UNIT]

    def test_missing_last_csv_week_does_not_overwrite_or_extend_saved_history(self):
        rows = self.import_csv_with_missing_last_week()
        self.assertEqual(len(rows), 5)
        last = signals.evaluate(CSV, UNIT, rows)
        self.assertEqual((last.start, last.end, last.current), ("2024-01-29", "2024-02-04", 40))
        dates, _ = loaded(4)
        missing = dict(property=PROFILE["sc"], filter_label="Web", dates=dates,
                       rows=[(PROFILE["url"], None, None, None)])
        self.assertEqual(self.db.import_metrics(PROFILE, traffic=missing), 0)
        self.assertEqual(self.db.series(PROFILE)[CSV, PROFILE["url"], UNIT], rows)

    def test_existing_csv_filters_and_currencies_never_pool(self):
        for i in (0, 2, 4):
            dates, _ = loaded(i)
            traffic = dict(property=PROFILE["sc"], filter_label="web" if i else "news",
                           rows=[(PROFILE["url"], 100, 0, -100)], dates=dates)
            pub = dict(site=PROFILE["ad_domain"], account=PROFILE["ad_account"],
                       periods=[(*dates[n:n+2], (Decimal(7), "USD" if i else "EUR", False))
                                for n in (0, 2)])
            self.db.import_metrics(PROFILE, traffic, pub)
        history = self.db.series(PROFILE)
        self.assertEqual(len(history), 4)
        for (source, url, unit), rows in history.items():
            self.assertIsNone(signals.evaluate(source, unit, rows).center)

    def test_real_entrypoint_profile_language_layout_and_local_save(self):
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

        folder = self.db.path.parent
        with patch.multiple("analytics_tool.app", BASE=folder, TOKEN=folder/"no-token", OUT=folder), \
                patch("analytics_tool.tracking_ui.OUT", folder), \
                patch.object(sys, "argv", ["metrivue.pyw"]), patch.object(App, "mainloop", run), \
                patch("analytics_tool.app.load_config", return_value={}), \
                patch("analytics_tool.diagnostics.start_log"), patch("analytics_tool.app.GoogleClient") as client, \
                patch("analytics_tool.weekly.collect") as collect, patch("socket.getaddrinfo") as network:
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
            collect.assert_not_called()
            network.assert_not_called()

    def exercise(self, root):
        tab = root.tracking_tab
        tab.database = lambda: self.db
        root.active_profile = lambda: PROFILE
        root.open_section(tab)
        tab.example()
        tab.combo.current(1)
        tab.select_series()
        key = tab.selected_series_key()
        for size in ("840x650", "1334x678"):
            root.geometry(size + "+0+0")
            for language in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=language, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertEqual(tab.selected_series_key(), key)
                    text = tab.signal_text.get()
                    self.assertIn("Drop signal" if language == "en" else "Düşüş sinyali", text)
                    for token in ("1165", "700", "349.5", "2024-11-09"):
                        self.assertIn(token, text)
                    self.assertTrue(tab.signal_label.winfo_ismapped())
                    self.assertGreaterEqual(tab.signal_label.winfo_height(), tab.signal_label.winfo_reqheight())
                    self.assertGreaterEqual(tab.chart.winfo_height(), 80)
                    labels = [tab.chart.bbox(i) for i in tab.chart.find_withtag("chart-date")]
                    self.assertGreaterEqual(len(labels), 2)
                    for a, b in zip(labels, labels[1:]):
                        self.assertLess(a[2], b[0])
                    self.assertLessEqual(labels[-1][2], tab.chart.winfo_width())
        tab.combo.current(2)
        tab.select_series()
        self.assertIn("four preceding", tab.signal_text.get())
        tab.combo.current(0)
        tab.select_series()
        self.assertFalse(tab.signal_text.get())
        self.assertFalse(self.db.series(PROFILE))
        root.connected = True  # Local fixture only, no client method may be called.
        win = WeeklyWindow(root)
        try:
            win.geometry("760x540+0+0")
            dates, data = loaded()
            for var, value in zip(win.dates, dates):
                var.set(value)
            win.render(data, dates=dates)
            root.update()
            for button in (win.monitor_button, win.export_button, win.ai_brief_button):
                self.assertTrue(button.winfo_ismapped())
                self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
            with patch("analytics_tool.weekly_ui.messagebox.showinfo") as note:
                win.monitor_button.invoke()
                note.assert_called_once()
                self.assertEqual(len(self.db.series(PROFILE)), 3)
                self.assertFalse(tab.sample)
                self.assertNotIn("TEMSİLİ", tab.status.get())
                self.assertTrue(tab.signal_text.get())
                win.dates[0].set("2024-01-02")
                win.monitor_button.invoke()
                note.assert_called_once()
            self.import_csv_with_missing_last_week()
            tab.refresh(PROFILE)
            tab.combo.current(next(i for i, k in enumerate(tab._series_keys) if tab.series_labels[k][1] == CSV))
            tab.select_series()
            for lang, label, gap, csv_note in (
                    ("en", "Last saved measurement", "Later missing periods", "CSV export time"),
                    ("tr", "Son kayıtlı ölçüm", "Daha yeni eksik dönemler", "CSV dışa aktarım zamanı")):
                root.ui_preferences.update(language=lang)
                root.apply_appearance()
                root.update()
                text = tab.signal_text.get()
                for token in (label, gap, csv_note, "2024-02-04"):
                    self.assertIn(token, text)
                self.assertNotIn("2024-02-11", text)
            tab.reset()
            self.assertFalse(tab.signal_text.get())
        finally:
            win.destroy()
