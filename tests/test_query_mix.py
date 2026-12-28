"""Synthetic exact-page GSC pairs. No credentials, calls or raw-query output."""
from fractions import Fraction as F
from pathlib import Path
import random
import runpy
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool.app import App
from analytics_tool.appearance import walk
from analytics_tool.query_analysis import fetch_query_comparison, sample_comparison
from analytics_tool.query_analysis_ui import mix_text, show_queries
from analytics_tool.query_mix import decompose, example, for_view
from analytics_tool.traffic_loss import GOOGLE_LIMIT

PROP = "sc-domain:site.example"
URL = "https://site.example/a"
DATES = ("2024-01-01", "2024-01-07", "2024-01-08", "2024-01-14")
SECRET = "private query / hidden@example.invalid"


def metric(c, i):
    return c, i, c/i if i else 0, None


OLD = {SECRET: metric(90, 900), "B": metric(1, 100)}
NEW = {SECRET: metric(11, 100), "B": metric(18, 900)}


def response(data):
    return {"responseAggregationType": "byPage", "rows": [
        dict(keys=[k], clicks=c, impressions=i, ctr=r) for k, (c, i, r, _) in data.items()]}


def fixture(old=None, new=None):
    client = MagicMock()
    query = client.sc.searchanalytics.return_value.query
    query.return_value.execute.side_effect = [old if old is not None else response(OLD),
                                              new if new is not None else response(NEW)]
    rows, counts = fetch_query_comparison(client, PROP, URL, DATES)
    return rows, counts, query


class QueryMixTests(unittest.TestCase):
    def test_simpson_every_rate_up_but_net_down(self):
        r = decompose(OLD, NEW)
        self.assertEqual(r, example())
        self.assertEqual(r.rates, (F(91, 1000), F(29, 1000)))
        self.assertEqual(r.fixed, (F(55, 1000), F(65, 1000)))
        self.assertEqual((r.weight, r.within, r.net), (F(-72, 1000), F(1, 100), F(-62, 1000)))
        self.assertIn("Direction reversed", mix_text(r, "en"))
        self.assertIn("Yön tersine", mix_text(r, "tr"))

    def test_random_exact_midpoint_identity(self):
        rng = random.Random(342)
        for _ in range(100):
            def period():
                return {str(x): metric(rng.randrange(51), rng.randrange(50, 10000)) for x in range(6)}
            a, b = period(), period()
            r = decompose(a, b)
            total_a, total_b = r.included
            effect = sum((F(b[k][1], total_b) - F(a[k][1], total_a)) *
                         (F(*a[k][:2]) + F(*b[k][:2])) / 2 for k in a)
            self.assertEqual(r.weight, effect)
            self.assertEqual(r.net, effect + r.within)
            self.assertEqual(decompose(b, a).within, -r.within)

    def test_constant_rates_weight_only(self):
        r = decompose(OLD, {SECRET: metric(10, 100), "B": metric(9, 900)})
        self.assertEqual(r.within, 0)
        self.assertLess(r.weight, 0)

    def test_constant_weights_within_only_and_measured_zero(self):
        r = decompose(OLD, {SECRET: metric(0, 900), "B": metric(0, 100)})
        self.assertEqual(r.weight, 0)
        self.assertEqual(r.within, F(-91, 1000))
        self.assertEqual(r.rates[1], 0)

    def test_one_sided_keys_only_affect_coverage_inclusive_boundary(self):
        r = decompose({**OLD, "x": metric(250, 250)}, {**NEW, "X": metric(0, 200)})
        self.assertEqual(r.common, 2)
        self.assertEqual(r.counts, (3, 3))
        self.assertEqual(r.included, (1000, 1000))
        self.assertEqual(r.observed, (1250, 1200))
        self.assertEqual(r.rates, example().rates)

    def test_one_period_below_eighty_percent(self):
        r = decompose(OLD, {**NEW, "extra": metric(1, 251)})
        self.assertEqual(r.status, "coverage")
        self.assertIn("1000/1251", mix_text(r, "tr"))
        self.assertIsNone(r.net)
        self.assertFalse(r.fixed)

    def test_too_few_shared_queries_or_no_overlap(self):
        for k in (SECRET, "other"):
            self.assertIsNone(decompose(OLD, {k: metric(1, 900)}).weight)

    def test_volume_floor_each_period(self):
        self.assertIsNone(decompose({SECRET: metric(0, 49), "B": metric(0, 50)}, NEW).net)
        self.assertIsNotNone(decompose({SECRET: metric(0, 50), "B": metric(0, 50)}, NEW).net)

    def test_empty_and_missing_rows(self):
        for old in ({"responseAggregationType": "byPage"}, response({})):
            rows, counts, _ = fixture(old)
            self.assertEqual(for_view(rows, PROP, URL, DATES, counts).status, "empty")

    def test_returned_null_even_if_one_sided_is_not_absent(self):
        for k in ("B", "only"):
            rows, counts, _ = fixture(response({**OLD, k: (None,)*4}))
            self.assertEqual(for_view(rows, PROP, URL, DATES, counts).status, "invalid")

    def test_bad_cells_do_not_become_zeros(self):
        for c, i, r in [(0, 0, 0), (1, 10, None), (None, 10, 0), (1, None, .1),
                        (1, 10, .11), (1, 10, float("nan")), (1, 10, float("inf")),
                        (2, 1, 1), (0, 100, .00001), (True, 100, .01), (1.5, 100, .015),
                        (1, 2**53, 0)]:
            with self.subTest(values=(c, i, r)):
                self.assertEqual(decompose(OLD, {**NEW, "B": (c, i, r, None)}).status, "invalid")

    def test_blank_and_duplicate_queries(self):
        self.assertIsNone(decompose({**OLD, "  ": metric(1, 10)}, NEW).net)
        duplicate = response(OLD)
        duplicate["rows"].append(dict(keys=[SECRET], clicks=0))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            fixture(duplicate)

    def test_row_limit_even_with_complete_visible_overlap(self):
        data = {str(i): metric(1, 10) for i in range(GOOGLE_LIMIT)}
        self.assertEqual(decompose(data, data).status, "limit")

    def test_source_warnings_unknown_aggregation_or_truncation(self):
        for change in (dict(warnings=["partial"]), dict(metadata={"first_incomplete_date": "2024-01-01"}),
                       dict(responseAggregationType="byProperty"), dict(truncated=True), dict(warnings=None)):
            rows, counts, _ = fixture(new={**response(NEW), **change})
            self.assertEqual(for_view(rows, PROP, URL, DATES, counts).status, "scope")

    def test_unexpected_row_flag_does_not_change_legacy_table(self):
        a = response(OLD)
        a["rows"][0]["anonymized"] = True
        rows, counts, _ = fixture(a)
        self.assertTrue(rows.diagnosis_verified)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(for_view(rows, PROP, URL, DATES, counts).net)

    def test_invalid_periods_before_requests(self):
        client = MagicMock()
        for start in ("2024-01-07", "2024-01-09"):
            with self.assertRaises(ValueError):
                fetch_query_comparison(client, PROP, URL, (*DATES[:2], start, DATES[3]))
        client.sc.searchanalytics.assert_not_called()

    def test_provenance_scope_counts_mutation_and_detached_union(self):
        rows, counts, _ = fixture()
        for p, url, dates, n in [(PROP+"x", URL, DATES, counts), (PROP, URL+"b", DATES, counts),
                                 (PROP, URL, DATES[::-1], counts), (PROP, URL, DATES, (1, 2))]:
            self.assertEqual(for_view(rows, p, url, dates, n).status, "scope")
        self.assertIsNone(for_view(list(rows), PROP, URL, DATES, counts).net)
        sample, n = sample_comparison()
        self.assertIsNone(for_view(sample, PROP, URL, DATES, n).net)
        rows[0] = rows[1]
        self.assertIsNone(for_view(rows, PROP, URL, DATES, counts).net)

    def test_two_original_calls_no_new_call_or_query_in_aggregate(self):
        rows, counts, query = fixture()
        for lang in ("tr", "en"):
            result = for_view(rows, PROP, URL, DATES, counts)
            self.assertEqual(result, example())
            self.assertNotIn(SECRET, repr(result) + mix_text(result, lang))
            self.assertNotIn(URL, mix_text(result, lang))
        self.assertEqual(query.call_count, 2)
        self.assertEqual(query.return_value.execute.call_count, 2)
        for call in query.call_args_list:
            body = call.kwargs["body"]
            self.assertEqual((body["type"], body["dataState"], body["dimensions"]), ("web", "final", ["query"]))
            self.assertEqual(body["dimensionFilterGroups"][0]["filters"][0]["expression"], URL)


class QueryMixWindow(unittest.TestCase):
    def test_metrivue_pyw_traffic_queries_and_loaded_dialog(self):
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
        tab.query_button.invoke()
        root.update()
        dialog = next(w for w in root.winfo_children() if hasattr(w, "mix_button"))
        tree = next(w for w in walk(dialog) if isinstance(w, ttk.Treeview))
        selected = tree.selection()
        self.assertTrue(dialog.mix_button.winfo_ismapped())
        dialog.mix_button.invoke()
        root.update()
        window = next(w for w in dialog.winfo_children() if isinstance(w, tk.Toplevel))
        view = next(w for w in walk(window) if isinstance(w, tk.Text))
        close = next(w for w in walk(window) if isinstance(w, ttk.Button))
        colors = set()
        for size in ("840x650", "1334x678"):
            root.geometry(size + "+0+0")
            window.geometry("410x320+0+0" if size.startswith("840") else "680x480+0+0")
            for language in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=language, theme=theme)
                    root.apply_appearance()
                    root.update()
                    colors.add(str(view.cget("background")))
                    self.assertTrue(close.winfo_ismapped())
                    self.assertGreaterEqual(close.winfo_width(), close.winfo_reqwidth())
                    self.assertGreater(view.winfo_height(), 100)
                    self.assertEqual(str(view.cget("state")), "disabled")
                    text = view.get("1.0", "end")
                    self.assertIn("SYNTHETIC" if language == "en" else "TEMSİLİ", text)
                    self.assertIn("-7.2000  +  (+1.0000)  =  -6.2000", text)
                    view.yview_moveto(1)
                    root.update()
                    self.assertEqual(view.yview()[1], 1.0)
        self.assertEqual(len(colors), 2)
        close.invoke()
        root.update()
        self.assertEqual(tree.selection(), selected)
        self.assertEqual(root.grab_current(), dialog)
        dialog.destroy()

        # Exercise the loaded path without a Google client or a real profile.
        rows, counts, query = fixture()
        root.active_profile = lambda: {"sc": PROP}
        tab.sample, tab.loaded_source, tab.loaded_scope = False, "google", (PROP, DATES)
        dialog = show_queries(root, URL, DATES, rows, counts)
        root.update()
        for scope in (PROP, "sc-domain:other.example"):
            tab.loaded_scope = (scope, DATES)
            dialog.mix_button.invoke()
            root.update()
            window = next(w for w in dialog.winfo_children() if isinstance(w, tk.Toplevel))
            text = next(w for w in walk(window) if isinstance(w, tk.Text)).get("1.0", "end")
            self.assertNotIn(SECRET, text)
            self.assertNotIn("SYNTHETIC", text)
            self.assertIn(DATES[0], text)
            self.assertEqual("-6.2000" in text, scope == PROP)
            self.assertEqual("Breakdown unavailable" in text, scope != PROP)
            next(w for w in walk(window) if isinstance(w, ttk.Button)).invoke()
        self.assertEqual(query.call_count, 2)
        dialog.destroy()
