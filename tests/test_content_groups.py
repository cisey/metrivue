"""Exact-URL partitioning, provenance and offline Tk coverage for content group losses."""
import random
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from tkinter import font, ttk
from unittest.mock import Mock, patch

from analytics_tool import app, overview, overview_ui, tracking_ui, traffic_loss_ui
from analytics_tool import content_groups as groups
from analytics_tool.content_groups_ui import HELP, share
from analytics_tool.site_profiles import make_profile
from analytics_tool.traffic_loss import (
    SAMPLE_DATES, SAMPLE_PROPERTY, GOOGLE_LIMIT, PageComparison,
    google_comparison, load_comparison,
)

PROP = SAMPLE_PROPERTY
DATES = SAMPLE_DATES
ROOT = "https://pilot.example"
RULES = "Guide = /guide\nGuide = /guide/topic\nGuide = /help\nTopic = /guide/topic\nHome = /"


def compare(before, after, rules=RULES):
    rows = PageComparison.from_pages(before, after, "csv", PROP, DATES)
    return groups.analyze(rows, "csv", PROP, DATES, rules)


def response(pages, **extra):
    return dict({"responseAggregationType": "byPage",
                 "rows": [{"keys": [url], "clicks": clicks} for url, clicks in pages.items()]}, **extra)


def loaded_api(old, new):
    client = Mock()
    query = client.sc.searchanalytics.return_value.query
    query.return_value.execute.side_effect = [old, new]
    rows, _ = google_comparison(client, PROP, DATES, today=date(2026, 12, 20))
    return rows, query


class Groups(unittest.TestCase):
    def test_exact_paths_own_hosts_repeated_group_and_conflicts(self):
        paths = ("/guide", "/guide?a=1", "/guide?a=2", "/help/a", "/guide/topic/z", "/guides",
                 "/Guide", "/guide%2Ftopic", "/news?name=/guide", "/")
        old = {ROOT + path: 10 for path in paths}
        old["https://mobile.pilot.example/guide"] = 10
        new = {url: 7 for url in old}
        new[ROOT + "/guide?a=2"] = 31
        result = compare(old, new)
        by_name = {g.name: g for g in result.groups}
        self.assertEqual(by_name["Guide"].totals, groups.Totals(50, 59, 12, 21))
        self.assertEqual(by_name["Guide"].totals.net, 9)
        self.assertEqual(by_name[""].paired, 1)
        self.assertEqual(by_name[""].members[0][1], ("Guide", "Topic"))
        self.assertEqual(by_name[None].paired, 4)
        self.assertEqual(by_name["Home"].paired, 1)
        self.assertIsNone(by_name["Topic"].totals)
        self.assertEqual(result.total.totals, groups.Totals(110, 101, 30, 21))
        self.assertEqual(share(12, 30, "tr"), "%40,0")
        self.assertEqual(share(12, 30, "en"), "40.0%")

    def test_loss_share_extremes_do_not_round_to_zero_or_all(self):
        huge = 10**25
        for lang, expected in (("en", ("—", "0.0%", "<0.1%", ">99.9%", "100.0%")),
                               ("tr", ("—", "%0,0", "<%0,1", ">%99,9", "%100,0"))):
            self.assertEqual(tuple(share(n, d, lang) for n, d in ((0, 0), (0, huge), (1, huge),
                                                                (huge - 1, huge), (huge, huge))), expected)

    def test_url_prefix_property_and_rule_order(self):
        prop = ROOT + "/news/"
        page = prop + "today?a=2"
        rows = PageComparison.from_pages({page: 4}, {page: 0}, "csv", prop, DATES)
        for rules in ("A = /news\nB = /news/today", "B = /news/today\nA = /news"):
            result = groups.analyze(rows, "csv", prop, DATES, rules)
            self.assertEqual(result.groups[0].name, "")
            self.assertEqual(result.groups[0].totals.loss, 4)
            self.assertEqual(sum(g.paired for g in result.groups), 1)
        for other in (ROOT + "/newspaper", "http://pilot.example/news/", "https://sub.pilot.example/news/"):
            rows = PageComparison.from_pages({other: 4}, {other: 0}, "csv", prop, DATES)
            with self.assertRaises(ValueError):
                groups.analyze(rows, "csv", prop, DATES, RULES)

    def test_csv_membership_blanks_missing_zero_and_overview_agree(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new = (Path(folder) / name for name in ("a.csv", "b.csv"))
            old.write_text(f"URL;Clicks\n{ROOT}/guide;0\n{ROOT}/x;\n{ROOT}/gone;100\n{ROOT}/y;3\n", encoding="utf8")
            new.write_text(f"URL;Clicks\n{ROOT}/guide;9\n{ROOT}/x;0\n{ROOT}/new;7\n{ROOT}/y;\n", encoding="utf8")
            rows = load_comparison(old, new, PROP, DATES)
        original = list(rows)
        result = groups.analyze(rows, "csv", PROP, DATES, RULES)
        self.assertEqual(result.blanks, (1, 1))
        self.assertEqual(result.missing, (1, 1))
        self.assertEqual(result.total.paired, 1)
        self.assertEqual(result.total.totals, groups.Totals(0, 9, 0, 9))
        self.assertEqual(share(0, 0, "en"), "—")
        self.assertEqual(overview.traffic_summary(rows, DATES)["delta"], result.total.totals.net)
        self.assertEqual(original, rows)

    def test_empty_unpaired_and_measured_zero(self):
        for a, b in (({}, {}), ({ROOT: 4}, {}), ({ROOT: None}, {ROOT: 0})):
            result = compare(a, b)
            self.assertIsNone(result.total.totals)
            self.assertFalse(any(g.totals for g in result.groups))
        self.assertEqual(compare({ROOT: 0}, {ROOT: 0}).total.totals, groups.Totals(0, 0, 0, 0))

    def test_rules_are_explicit_and_literal(self):
        for rule in ("", "No equals", "= /a", "A = ", "X = http://elsewhere.example/x", "X = /foo?m=1",
                     "A = //x", "x = /a/*", "a = /..", "x = /a#s", "X = /a b", "a = /x\n" * 101):
            with self.subTest(rule=rule), self.assertRaises(groups.RuleError):
                groups.parse_rules(rule)
        self.assertEqual(groups.parse_rules("İçerik = /a.b\nİçerik = /a.b\n"), {"İçerik": {"/a.b"}})
        self.assertFalse(groups.matches("/axb", "/a.b"))
        self.assertFalse(groups.matches("/a", "/a/"))
        self.assertTrue(groups.matches("/a/b", "/a/"))
        self.assertFalse(groups.matches("/a", "/"))

    def test_api_scope_limit_and_incomplete_evidence(self):
        single = response({ROOT: 10})
        for extra in ({"responseAggregationType": "byProperty"}, {"warnings": ["partial"]},
                      {"metadata": {"incomplete": True}}, {"responseAggregationType": None}):
            rows, call = loaded_api(single, response({ROOT: 3}, **extra))
            result = groups.analyze(rows, "google", PROP, DATES, RULES)
            self.assertEqual(result.blocked, "unverified")
            self.assertIsNone(result.total.totals)
            self.assertFalse(any(g.totals for g in result.groups))
            self.assertEqual(call.call_count, 2)
        capped = response({f"{ROOT}/{i}": 3 for i in range(GOOGLE_LIMIT)})
        for a, b in ((capped, response({ROOT + "/0": 5})), (response({ROOT + "/0": 5}), capped)):
            rows, query = loaded_api(a, b)
            result = groups.analyze(rows, "google", PROP, DATES, RULES)
            self.assertEqual(result.blocked, "limit")
            self.assertEqual(result.total.paired, 1)
            self.assertIsNone(result.total.totals)
            self.assertEqual(query.call_count, 2)

    def test_verified_pair_and_mismatched_sources(self):
        rows, query = loaded_api(response({ROOT: 100}), response({ROOT: 0}))
        self.assertEqual(groups.analyze(rows, "google", PROP, DATES, RULES).total.totals.net, -100)
        for source, prop, dates in (("google", "sc-domain:other.example", DATES), ("csv", PROP, DATES),
                                    ("google", PROP, ("2026-10-01", "2026-10-07", *DATES[2:])),
                                    ("google", PROP, (*DATES[:2], *DATES[:2]))):
            with self.assertRaises(ValueError):
                groups.analyze(rows, source, prop, dates, RULES)
        self.assertEqual(query.call_count, 2)
        with self.assertRaises(ValueError):
            groups.analyze(list(rows), "google", PROP, DATES, RULES)
        rows.diagnosis_scope = (PROP, DATES[::-1])
        self.assertEqual(groups.analyze(rows, "google", PROP, DATES, RULES).blocked, "unverified")

    def test_duplicate_unknown_bad_counts_and_scope_rejected(self):
        with self.assertRaises(ValueError):
            compare({"https://other.example/a": 1}, {})
        for mutation in ([], [(ROOT, 2, 1, -1)] * 2, [(ROOT, 2, 1, 13)], [(ROOT, 1, None, 2)],
                         [(ROOT, True, 0, -1)], [(ROOT, -3, 0, 3)], [(ROOT, 1.5, 1, None)]):
            rows = PageComparison.from_pages({ROOT: 2}, {ROOT: 1}, "csv", PROP, DATES)
            rows[:] = mutation
            with self.assertRaises(ValueError):
                groups.analyze(rows, "csv", PROP, DATES, RULES)

    def test_random_partitions_reconcile_gross_and_net_only_over_pairs(self):
        rng = random.Random(803)
        pages = [f"{ROOT}/{part}/{i}" for i in range(30) for part in ("guide", "guide/topic", "x", "help")]
        for _ in range(40):
            a, b = ({u: rng.choice([None, 0, 3, 10, 10**25]) for u in pages if rng.random() < .8} for _ in range(2))
            report = compare(a, b)
            seen = [r[0] for g in report.groups for r, _ in g.members]
            self.assertCountEqual(seen, a.keys() | b.keys())
            valid = [u for u in a.keys() & b.keys() if a[u] is not None and b[u] is not None]
            self.assertEqual(report.total.paired, len(valid))
            losses = sum(max(a[u] - b[u], 0) for u in valid)
            gains = sum(max(b[u] - a[u], 0) for u in valid)
            self.assertEqual(report.total.totals, groups.Totals(sum(a[u] for u in valid), sum(b[u] for u in valid),
                                                               losses, gains))
            for metric in ("before", "after", "loss", "gain", "net"):
                self.assertEqual(sum(getattr(g.totals, metric) for g in report.groups if g.totals),
                                 getattr(report.total.totals, metric))
            self.assertEqual(report.total.totals.net, gains - losses)


class GroupWindowTest(unittest.TestCase):
    def test_windows_entrypoint_and_local_only_workflow(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            stack.enter_context(patch.multiple(app, BASE=folder, TOKEN=folder / "no-token", OUT=folder))
            stack.enter_context(patch.object(app, "load_config", return_value={}))
            stack.enter_context(patch.multiple(tracking_ui, OUT=folder, REPORTS=folder / "reports"))
            stack.enter_context(patch.object(traffic_loss_ui, "OUT", folder))
            stack.enter_context(patch.object(overview_ui, "REPORTS", folder / "reports"))
            stack.enter_context(patch("analytics_tool.diagnostics.start_log"))
            stack.enter_context(patch.object(sys, "argv", ["metrivue.pyw"]))
            google = stack.enter_context(patch.object(app, "GoogleClient"))
            network = stack.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("network")))
            scan = stack.enter_context(patch.object(traffic_loss_ui, "inspect_url", side_effect=AssertionError("scan")))
            errors = []
            mainloop = app.App.mainloop

            def run(root):
                root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

                def drive():
                    try:
                        self.exercise(root, folder)
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        root.quit()
                        for timer in root.tk.call("after", "info"):
                            root.tk.call("after", "cancel", timer)
                        root.destroy()

                root.update()
                root.after(0, drive)
                mainloop(root)

            stack.enter_context(patch.object(app.App, "mainloop", run))
            try:
                with self.assertRaises(SystemExit) as exit_code:
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "metrivue.pyw"), run_name="__main__")
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            self.assertEqual(exit_code.exception.code, 0)
            self.assertEqual(google.return_value.mock_calls, [])
            network.assert_not_called()
            scan.assert_not_called()
            self.assertFalse((folder / "reports").exists())

    def exercise(self, root, folder):
        tab = root.traffic_tab
        root.open_section(tab)
        root.geometry("840x650+0+0")
        root.update()
        self.assertTrue(tab.groups_button.instate(["disabled"]))
        tab.example_button.invoke()
        root.update()
        self.assertTrue(tab.sample)
        original = list(tab.rows)
        tab.groups_button.invoke()
        root.update()
        win = tab.groups_window
        self.assertEqual(win.report.total.totals, groups.Totals(1520, 945, 605, 30))
        self.assertIn("/rehber?lang=en", win.body.get("1.0", "end"))
        self.assertEqual(win.tree.item("0", "values")[1:7], ("2/2", "1270", "765", "505", "0", "-505"))
        for width, height in ((840, 650), (1334, 678)):
            root.geometry(f"{width}x{height}+0+0")
            win.geometry(f"{width-32}x{height-40}+0+0")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertTrue(tab.groups_button.winfo_ismapped())
                    self.assertIn("SAMPLE" if lang == "en" else "TEMSİLİ", win.title())
                    self.assertIn("605", win.summary_value.get())
                    self.assertIn("-575", win.summary.cget("text"))
                    self.assertIn("Missing rows" if lang == "en" else "Satır yok", win.quality.get())
                    self.assertEqual(win.tree.item("0", "values")[-1], "83.5%" if lang == "en" else "%83,5")
                    self.assertEqual(win.tree.item("1", "values")[0], root.tr("Atanmamış"))
                    self.assertEqual(win.tree.heading("share", "text"), root.tr("Kayıp payı"))
                    self.assertEqual(win.body.cget("background"), root.palette["surface"])
                    self.assertEqual(win.rules.cget("foreground"), root.palette["text"])
                    self.assertTrue(win.tree.bbox("0"))
                    heading = font.Font(win, font=ttk.Style(win).lookup("Treeview.Heading", "font"))
                    for col in win.tree["columns"]:
                        measured = heading.measure(win.tree.heading(col, "text"))
                        self.assertGreaterEqual(win.tree.column(col, "width"), measured + 16)
                    self.assertIsNotNone(win.body.dlineinfo("2.0"))
                    for widget in (win.rules, win.apply, win.summary, win.tree, win.body):
                        self.assertTrue(widget.winfo_ismapped())
                        self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                             win.winfo_rootx() + win.winfo_width())
                        self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                             win.winfo_rooty() + win.winfo_height())
        win.geometry("1x1+0+0")
        root.update()
        self.assertEqual((win.winfo_width(), win.winfo_height()), win.minsize())
        self.assertTrue(win.tree.bbox("0"))
        self.assertIsNotNone(win.body.dlineinfo("2.0"))
        self.assertIn("Repeat a group", root.tr(HELP))
        self.enter(win, "A = /rehber\nB = /rehber\nZero = /does-not-match")
        root.update()
        self.assertIn("A + B", win.body.get("1.0", "end"))
        self.assertEqual(win.tree.item("0", "values")[0], "Overlapping")
        self.assertEqual(tab.rows, original)
        self.enter(win, "A = /bad?secret")
        root.update()
        self.assertIn("line 1", win.summary_value.get())
        self.assertNotIn("secret", win.summary_value.get())
        self.assertEqual(win.tree.get_children(), ())
        self.assertEqual(win.body.get("1.0", "end-1c"), "")
        win.close()
        root.update()
        tab.groups_button.invoke()
        root.update()
        self.assertIs(tab.groups_window, win)
        tab.dates[0].set("2026-10-30")
        self.assertFalse(win.winfo_exists())
        self.assertTrue(tab.groups_button.instate(["disabled"]))
        self.real_csv(root, folder)
        self.google_fixture(root)

    def enter(self, win, text):
        win.rules.delete("1.0", "end")
        win.rules.insert("1.0", text)
        win.update()
        self.assertIsNone(win.report)
        self.assertFalse(win.tree.get_children())
        win.apply.invoke()
        win.update()

    def real_csv(self, root, folder):
        tab = root.traffic_tab
        for i, values in enumerate((("40", "", "0"), ("15", "10", "0"))):
            path = folder / f"period-{i}.csv"
            path.write_text("URL,Clicks\n" + "".join(f"{ROOT}/guide/{j},{n}\n"
                                                       for j, n in enumerate(values)), encoding="utf8")
            tab.paths[i].set(str(path))
        for var, day in zip(tab.dates, DATES):
            var.set(day)
        tab.confirmed.set(True)
        tab.compare_button.invoke()
        root.update()
        tab.groups_button.invoke()
        win = tab.groups_window
        self.assertNotIn("SAMPLE", win.title())
        self.assertIn("user-declared", win.scope.cget("text"))
        self.assertEqual(win.rules.get("1.0", "end-1c"), "")
        self.enter(win, "Local = /guide")
        self.assertIn("CSV truncation unknown", win.quality.get())
        self.assertIn("Blank cell", win.body.get("1.0", "end"))
        self.assertEqual(win.report.total.totals.net, -25)
        tab.confirmed.set(False)
        self.assertFalse(win.winfo_exists())
        self.assertTrue(tab.groups_button.instate(["disabled"]))

    def google_fixture(self, root):
        tab = root.traffic_tab
        for name in ("Site A", "Site B"):
            root.profile_store.put(make_profile(name, ROOT + "/", PROP), activate=True)
        root.refresh_profile_selection(apply=True)
        tab.source.set("google")
        tab.switch_source()
        for var, day in zip(tab.dates, DATES):
            var.set(day)
        rows, query = loaded_api(response({ROOT: 1}), response({ROOT: 5}, warnings=["partial"]))
        tab.results.put(("google", rows, "fixture", PROP, DATES))
        tab.poll()
        tab.groups_button.invoke()
        win = tab.groups_window
        self.enter(win, "Example = /")
        self.assertIn("unverified", win.summary_value.get())
        self.assertIn("only top rows", win.quality.get())
        self.assertNotIn("1 → 5", win.body.get("1.0", "end"))
        self.assertEqual(win.tree.item("0", "values")[2:], ("—",) * 6)
        self.assertEqual(query.call_count, 2)
        tab.clear_results()
        self.assertFalse(win.winfo_exists())
        verified, query = loaded_api(response({ROOT: 18}), response({ROOT: 0}))
        tab.results.put(("google", verified, "fixture", PROP, DATES))
        tab.poll()
        tab.groups_button.invoke()
        win = tab.groups_window
        self.enter(win, "Example = /")
        self.assertIn("18 → 0 (-18)", win.body.get("1.0", "end"))
        self.assertEqual(win.tree.item("0", "values")[-1], "100.0%")
        self.assertEqual(query.call_count, 2)
        root.profile_combo.set("Site A")
        root.select_profile()
        root.update()
        self.assertFalse(win.winfo_exists())
        self.assertTrue(tab.groups_button.instate(["disabled"]))
        # A worker completes after the user edited a date. Its rows are no longer current.
        tab.source.set("google")
        tab.switch_source()
        for field, day in zip(tab.dates, DATES):
            field.set(day)
        tab.dates[0].set("2026-10-30")
        tab.results.put(("google", verified, "fixture", PROP, DATES))
        tab.poll()
        root.update()
        self.assertTrue(tab.groups_button.instate(["disabled"]))
        self.assertIsNone(tab.groups_window)
