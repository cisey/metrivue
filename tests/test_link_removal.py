"""Exact scoped graph simulations and actual offline entrypoint."""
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
from copy import deepcopy
import random

from analytics_tool import bulk_seo, link_removal as model
from analytics_tool.technical import Crawl, MAX_EVIDENCE_LINKS

ROOT = "https://pilot.example/"
STAMP = "2024-01-13T13:00:00+03:00"
SECRET = "PRIVATE_8841"


def obs(url, links=(), **changes):
    row = dict(url=url, scanned=STAMP, status=200, chain=[(url, 200)], error="",
               html_complete=True, html_checked=True, internal_links=list(links),
               internal_links_truncated=False)
    row.update(changes)
    return row


def graph(edges):
    urls = [ROOT + str(i) for i in range(1, len(edges)+1)]
    rows = [obs(url, [urls[j-1] for j in targets]) for url, targets in zip(urls, edges)]
    return model.build(ROOT, rows, urls, partial=False)


def independent(edges, root, skip):
    # Repeated relaxation over an edge set, independent of the production BFS.
    pairs = {(i, j) for i, row in enumerate(edges, 1) for j in row} - {skip}
    distance = {root: 0}
    for _ in edges:
        for src, dst in pairs:
            if src in distance and distance[src]+1 < distance.get(dst, len(edges)+1):
                distance[dst] = distance[src]+1
    incoming = {n: len({i for i, j in pairs if j == n and i != j}) for n in range(1, len(edges)+1)}
    return distance, incoming


class RemovalTests(unittest.TestCase):
    def test_cut_branch_is_not_all_zero(self):
        p = model.simulate(graph([[2], [3], []]), 1, 1, 2)
        self.assertEqual(p.lost, {2, 3})
        self.assertEqual(p.new_zero, {2})
        self.assertEqual(p.after.inbound[3], 1)

    def test_cycle_loses_only_access(self):
        p = model.simulate(model.example(), 1, 2, 5)
        self.assertEqual(p.lost, {5, 6})
        self.assertFalse(p.new_zero)
        self.assertEqual(p.after.inbound[6], 1)

    def test_longer_independent_path(self):
        p = model.simulate(model.example(), 1, 1, 2)
        self.assertFalse(p.lost)
        self.assertEqual(p.deeper, {2, 5, 6})
        self.assertEqual((p.before.depth[2], p.after.depth[2]), (1, 3))

    def test_equal_shortest_path(self):
        p = model.simulate(graph([[2, 3], [4], [4], []]), 1, 2, 4)
        self.assertEqual(p.before.depth, p.after.depth)
        self.assertEqual(p.after.inbound[4], 1)

    def test_self_link_and_root_exclusion(self):
        p = model.simulate(graph([[1], [2]]), 1, 2, 2)
        self.assertEqual(p.before, p.after)
        self.assertEqual(p.after.zero, {2})
        self.assertEqual(p.after.depth, {1: 0})

    def test_deduplicate_and_preserve_reverse(self):
        p = model.simulate(graph([[2, 2], [1]]), 1, 1, 2)
        self.assertEqual(p.before.inbound[2], 1)
        self.assertEqual(p.after.inbound[1], 1)
        self.assertEqual(p.lost, {2})

    def test_unreachable_source_can_change_inbound(self):
        p = model.simulate(graph([[], [3], []]), 1, 2, 3)
        self.assertFalse(p.lost)
        self.assertEqual(p.new_zero, {3})
        self.assertEqual(p.before.zero, {2})

    def test_explicit_entry_changes_answer(self):
        g = graph([[2], [3], []])
        self.assertEqual(model.simulate(g, 2, 1, 2).after.depth, {2: 0, 3: 1})
        self.assertNotIn(2, model.simulate(g, 2, 1, 2).after.zero)

    def test_nonexistent_edge_invalid_root_and_boolean(self):
        for args in ((None, 1, 2), (0, 1, 2), (True, 1, 2), (1, 2, 1), (1, 1, 4)):
            with self.assertRaises(ValueError):
                model.simulate(graph([[2], []]), *args)

    def test_query_and_path_distinctions_keep_private_values_out(self):
        urls = [ROOT, ROOT+"X", ROOT+"x", ROOT+"x/", ROOT+"x?token="+SECRET, ROOT+"x?token=a"]
        g = model.build(ROOT, [obs(ROOT, urls[1:]), *(obs(u) for u in urls[1:])], urls)
        self.assertEqual(g.edges[1], (2, 3, 4, 5, 6))
        p = model.simulate(g, 1, 1, 5)
        self.assertEqual(p.lost, {5})
        self.assertNotIn(SECRET, repr(g)+repr(p))

    def test_exclude_other_scheme_host_port(self):
        urls = [ROOT, "http://pilot.example/a", "https://sub.pilot.example/a", "https://pilot.example:8443/a"]
        g = model.build(ROOT, [obs(ROOT, urls[1:]), *(obs(u) for u in urls[1:])], urls, partial=False)
        self.assertEqual(dict(g.edges), {1: ()})
        self.assertTrue(g.partial)
        self.assertEqual(g.outside_links, 3)

    def test_missing_and_capped_evidence_are_not_leaves(self):
        for key in ("html_complete", "internal_links", "internal_links_truncated", "chain", "scanned", "error"):
            bad = obs(ROOT)
            del bad[key]
            self.assertFalse(model.build(ROOT, [bad], [ROOT]).edges)
        bad = obs(ROOT, internal_links_truncated=True)
        g = model.build(ROOT, [bad, obs(ROOT+"b", [ROOT])], [ROOT, ROOT+"b"], partial=False)
        self.assertEqual((g.truncated, g.outside_links, g.partial), (1, 1, True))
        with self.assertRaises(ValueError):
            model.simulate(g, 1, 2, 1)

    def test_malformed_evidence(self):
        for change in (dict(error="timeout"), dict(scanned="bad"), dict(status=404), dict(html_complete=1),
                       dict(internal_links_truncated=0), dict(internal_links=[None]), dict(internal_links=ROOT),
                       dict(internal_links=[ROOT]*(MAX_EVIDENCE_LINKS+1)), dict(final_url=ROOT+"another")):
            self.assertFalse(model.build(ROOT, [obs(ROOT, **change)], [ROOT]).edges)

    def test_redirect_not_borrowed(self):
        dest = ROOT+"final"
        redirect = obs(ROOT, [ROOT], chain=[(ROOT, 301), (dest, 200)])
        g = model.build(ROOT, [redirect, obs(dest, [ROOT])], [ROOT, dest], partial=False)
        self.assertEqual((g.redirected, g.edges, g.partial), (1, {2: ()}, True))

    def test_duplicate_observations_excluded(self):
        self.assertFalse(model.build(ROOT, [obs(ROOT), obs(ROOT, [ROOT])], [ROOT]).edges)
        self.assertFalse(model.build(ROOT, [obs(ROOT)], [ROOT, ROOT]).edges)

    def test_no_scope_and_unobserved_nodes(self):
        self.assertFalse(model.build("", [obs(ROOT)], [ROOT]).edges)
        g = model.build(ROOT, [obs(ROOT, [ROOT+"x"])], [ROOT, ROOT+"x"], partial=False)
        self.assertEqual(g.edges, {1: ()})
        self.assertTrue(g.partial)
        self.assertEqual(g.dates[1], "2024-01-13T10:00:00+00:00")

    def test_immutable_snapshot(self):
        rows = [obs(ROOT, [ROOT+"b"]), obs(ROOT+"b")]
        original = deepcopy(rows)
        g = model.build(ROOT, rows, [ROOT, ROOT+"b"], partial=False)
        self.assertFalse(g.partial)
        p = model.simulate(g, 1, 1, 2)
        self.assertEqual(rows, original)
        rows[0]["internal_links"].clear()
        self.assertEqual(model.simulate(g, 1, 1, 2), p)
        with self.assertRaises(TypeError):
            g.edges[1] = ()

    def test_limit_does_not_silently_crop(self):
        urls = [ROOT+str(i) for i in range(model.MAX_NODES+1)]
        g = model.build(ROOT, [], urls)
        self.assertTrue(g.limited)
        self.assertFalse(g.edges)

    def test_seeded_graphs_against_relaxation(self):
        rng = random.Random(883)
        for _ in range(120):
            n = rng.randrange(2, 15)
            edges = [[rng.randrange(1, n+1) for _ in range(rng.randrange(0, n+1))] for _ in range(n)]
            src, dst, root = (rng.randrange(1, n+1) for _ in range(3))
            edges[src-1].append(dst)
            p = model.simulate(graph(edges), root, src, dst)
            for state, skip in ((p.before, None), (p.after, (src, dst))):
                self.assertEqual((state.depth, state.inbound), independent(edges, root, skip))
                self.assertEqual(state.zero, {i for i, v in state.inbound.items() if i != root and not v})


def observations():
    dest = ROOT+"b?token="+SECRET
    h = {"Content-Type": "text/html"}
    data = {ROOT+"robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            ROOT: (200, h, f'<html><body><a href="{dest}">test</a></body></html>'.encode()),
            dest: (200, h, b"<html><body>target</body></html>")}
    crawl = Crawl(ROOT, delay=0, transport=data.__getitem__)
    return {u: crawl.audit(u, check_links=False) for u in (ROOT, dest)}


class LoadedGraph(unittest.TestCase):
    def test_real_crawl_and_bulk_table(self):
        rows = list(observations().values())
        result = bulk_seo.analyze_observations(ROOT, rows)
        urls = [n["url"] for n in result["link_graph"]]
        self.assertEqual(urls, [ROOT, ROOT+"b?token="+SECRET])
        g = model.build(result["base"], rows, urls, partial=result["scope"]["partial_scope"])
        self.assertEqual(g.edges, {1: (2,), 2: ()})


class RemovalWindowTests(unittest.TestCase):
    def test_metrivue_pyw_link_removal(self):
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
        tab = root.technical_tab
        root.open_section(tab)

        def launch():
            tab.bulk_button.invoke()
            root.update()
            parent = tab.bulk_window
            parent.simulate_button.invoke()
            root.update()
            win = parent.simulation
            self.assertIsNone(win.preview)
            self.assertTrue(win.run_button.instate(["disabled"]))
            return parent, win

        def choose(win, src, dst):
            for i, value in enumerate((1, src, dst)):
                box = win.boxes[i]
                box.current((win.nodes, win.sources, win.targets)[i].index(value))
                box.event_generate("<<ComboboxSelected>>")
                root.update()
                self.assertIsNone(win.preview)
                self.assertFalse(win.tree.get_children())
            win.run_button.invoke()
            root.update()

        tab.example_button.invoke()
        root.update()
        parent, win = launch()
        choose(win, 1, 2)
        self.assertEqual(win.preview.deeper, {2, 5, 6})
        for size, popup in (("840x650", "560x450"), ("1334x678", "740x540")):
            root.geometry(size+"+0+0")
            win.geometry(popup+"+0+0")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertIn("TEMSİLİ" if lang == "tr" else "SAMPLE", win.scope.cget("text"))
                    self.assertGreater(win.tree.winfo_height(), 50)
                    self.assertGreaterEqual(win.run_button.winfo_width(), win.run_button.winfo_reqwidth())
                    self.assertEqual(win.tree.set("2", "depth"), "1 → 3")
        choose(win, 2, 5)
        self.assertEqual(win.preview.lost, {5, 6})
        self.assertFalse(win.preview.new_zero)
        tab.reset()
        root.update()
        self.assertFalse(win.winfo_exists())
        tab.base = ROOT
        tab.url.set(ROOT)
        tab.results = observations()
        with patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.bulk_seo.save_report") as save, \
                patch("analytics_tool.technical.request") as fetch:
            parent, win = launch()
            self.assertFalse(win.sample)
            self.assertIn("UTC", win.scope.cget("text"))
            self.assertEqual(str(parent.trees["links"].item("lnk_1", "text")), "2")
            before = bulk_seo.format_report(parent.analysis, root.tr)
            win.geometry("540x410")
            choose(win, 1, 2)
            self.assertGreater(win.tree.winfo_height(), 50)
            self.assertEqual(win.preview.new_zero, {2})
            self.assertEqual(win.preview.lost, {2})
            self.assertEqual(before, bulk_seo.format_report(parent.analysis, root.tr))
            for w in walk(win):
                if isinstance(w, (ttk.Label, ttk.Button)):
                    self.assertNotIn(SECRET, w.cget("text"))
            for mock in (ai, save, fetch):
                mock.assert_not_called()
