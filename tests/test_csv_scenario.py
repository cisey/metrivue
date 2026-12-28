"""Offline scenarios using synthetic loaded CSV rows only."""
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from analytics_tool.app import App
from analytics_tool.appearance import walk
from analytics_tool.csv_scenario import calculate, describe
from analytics_tool.traffic_loss import (
    PageComparison, SAMPLE_PROPERTY as PROP, SAMPLE_DATES as DATES, SAMPLE_PREV, SAMPLE_CUR,
    load_comparison, compare_pages, top_loss,
)

A, B, C = ("https://pilot.example/" + k for k in ("a?private=value", "b", "c"))


def pair(old, new, source="csv", dates=DATES):
    return PageComparison.from_pages(old, new, source, PROP, dates)


def run_case(rows):
    return calculate(rows, PROP, DATES, True)


class Sensitivity(unittest.TestCase):
    def setUp(self):
        self.rows = load_comparison(SAMPLE_PREV, SAMPLE_CUR, PROP, DATES)

    def test_sample_net_and_no_mutation(self):
        original = list(self.rows)
        loss = top_loss(self.rows)
        result = run_case(self.rows)
        self.assertEqual((result.paired, result.measured.net, result.assumed.net), (4, -575, -730))
        self.assertEqual(result.missing, (1, 1))
        self.assertEqual(self.rows, original)
        self.assertEqual(top_loss(self.rows), loss)

    def test_gain_loss_balance(self):
        r = run_case(self.rows)
        for t in (r.measured, r.assumed):
            self.assertEqual(t.net, t.gain - t.loss)
        self.assertEqual((r.assumed.gain, r.assumed.loss), (75, 805))

    def test_after_only(self):
        r = run_case(pair({A: 1}, {A: 1, B: 10}))
        self.assertEqual((r.assumed.gain, r.missing), (10, (1, 0)))

    def test_before_only(self):
        r = run_case(pair({A: 1, B: 20}, {A: 1}))
        self.assertEqual((r.assumed.loss, r.missing), (20, (0, 1)))

    def test_measured_zero_and_absent(self):
        r = run_case(pair({A: 0, B: 0}, {A: 0, C: 0}))
        self.assertEqual((r.zeros, r.missing, r.assumed.net), ((2, 2), (1, 1), 0))

    def test_full_overlap(self):
        r = run_case(pair({A: 10}, {A: 0}))
        self.assertEqual(r.assumed, r.measured)
        self.assertEqual(r.measured.loss, 10)

    def test_disjoint(self):
        r = run_case(pair({A: 10}, {B: 0}))
        self.assertIsNone(r.measured)
        self.assertIsNone(r.assumed)

    def test_blank_in_shared_row(self):
        r = run_case(pair({A: 10, B: None}, {A: 3, B: 8}))
        self.assertEqual((r.blanks, r.missing, r.measured.net), ((1, 0), (0, 0), -7))
        self.assertIsNone(r.assumed)

    def test_blank_in_unmatched_row(self):
        r = run_case(pair({A: 10}, {A: 3, B: None}))
        self.assertEqual((r.blanks, r.missing), ((0, 1), (1, 0)))
        self.assertIsNone(r.assumed)

    def test_empty_period(self):
        for old, new in [({}, {A: 0}), ({A: 0}, {}), ({}, {})]:
            with self.assertRaises(ValueError):
                run_case(pair(old, new))

    def test_detached_google_or_missing_membership(self):
        broken = pair({A: 1}, {A: 0})
        del broken.period_urls
        for rows in (broken, list(self.rows), pair({A: 1}, {A: 0}, "google")):
            with self.assertRaises(ValueError):
                run_case(rows)

    def test_unconfirmed_scope_or_stale_dates(self):
        for prop, dates, ok in ((PROP, DATES, False), (PROP, DATES, 1),
                                (PROP+"x", DATES, True), (PROP, DATES[::-1], True)):
            with self.assertRaises(ValueError):
                calculate(self.rows, prop, dates, ok)

    def test_overlap_or_unequal_windows(self):
        for start in ("2026-11-07", "2026-11-09"):
            dates = (*DATES[:2], start, DATES[3])
            with self.assertRaises(ValueError):
                calculate(pair({A: 0}, {A: 1}, dates=dates), PROP, dates, True)

    def test_duplicate_incomplete_or_modified_delta(self):
        for row in (None, self.rows[0], (A, 0, 1, 2)):
            rows = pair({A: 0}, {A: 1})
            if row is None:
                rows.clear()
            elif row[0] == A:
                rows[0] = row
            else:
                rows.append(rows[0])
            with self.assertRaises(ValueError):
                run_case(rows)

    def test_invalid_count_types(self):
        for value in (True, -1, 1.5, float("nan")):
            with self.assertRaises(ValueError):
                run_case(pair({A: value}, {A: 1}))

    def test_real_parser_blank_zero_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"a.csv", Path(tmp)/"b.csv"
            a.write_text(f"Page,Clicks\n{A},0\n{B},\n", encoding="utf8")
            b.write_text(f"Page,Clicks\n{A},1\n{C},2\n", encoding="utf8")
            rows = load_comparison(a, b, PROP, DATES)
            self.assertEqual(rows, compare_pages({A: 0, B: None}, {A: 1, C: 2}))
            self.assertEqual(run_case(rows).blanks, (1, 0))
            self.assertIsNone(run_case(rows).assumed)
            for line in (f"{A},1\n{A},0", f"{A},bad", "https://other.example/,1"):
                a.write_text("Page,Clicks\n"+line, encoding="utf8")
                with self.assertRaises(ValueError):
                    load_comparison(a, b, PROP, DATES)

    def test_language_and_privacy(self):
        for language, marker in (("en", "Loaded CSV"), ("tr", "Yüklenen CSV")):
            text = describe(run_case(pair({A: 1}, {A: 0})), DATES, False, language)
            self.assertIn(marker, text)
            self.assertNotIn("private", text)
            self.assertNotIn(PROP, text)


class ScenarioWindow(unittest.TestCase):
    def test_metrivue_pyw_csv_scenario(self):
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
        tab = root.traffic_tab
        root.open_section(tab)
        tab.source.set("csv")
        tab.switch_source()
        tab.example()
        root.update()
        original = list(tab.rows)
        self.assertIsNone(tab.scenario_window)
        tab.scenario_button.invoke()
        root.update()
        win = tab.scenario_window
        body = next(w for w in walk(win) if isinstance(w, tk.Text))
        close = next(w for w in walk(win) if isinstance(w, ttk.Button))
        for size in ("840x650", "1334x678"):
            root.geometry(size + "+0+0")
            win.geometry("390x310" if size.startswith("840") else "610x510")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    for button in (close, tab.scenario_button, tab.groups_button):
                        self.assertTrue(button.winfo_ismapped())
                        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
                    text = body.get("1.0", "end")
                    self.assertIn("SAMPLE CSV" if lang == "en" else "TEMSİLİ CSV", text)
                    for token in ("-575", "-730", "-155"):
                        self.assertIn(token, text)
                        self.assertNotIn(token, tab.status.get())
                    self.assertEqual(str(body.cget("state")), "disabled")
                    self.assertEqual(tab.rows, original)
        tab.confirmed.set(False)
        self.assertFalse(win.winfo_exists())
        self.assertEqual(str(tab.scenario_button.cget("state")), "disabled")
        tab.confirmed.set(True)
        tab.open_scenario()
        self.assertIsNone(tab.scenario_window)
