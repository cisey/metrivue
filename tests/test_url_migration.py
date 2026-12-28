"""Synthetic URL migration plans and native Multi-URL crawl evidence. No live requests."""
import copy
import random
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from analytics_tool import app, overview_ui, technical_ui, tracking_ui
from analytics_tool import url_migration as migration
from analytics_tool.site_profiles import make_profile
from analytics_tool.technical import Crawl, demo
from analytics_tool.url_list import ListReadError, MAX_LIST_BYTES, MAX_LIST_ROWS

HOST = "https://pilot.example"
BASE = HOST + "/"
OLD = BASE + "old"
NEW = BASE + "new"
OTHER = BASE + "other"
STAMP = "2026-12-15T09:00:00+00:00"
PAIR = migration.Move(2, OLD, NEW, ())


def html(head='<link rel="canonical" href="/new">', headers=None):
    return 200, dict({"Content-Type": "text/html"}, **(headers or {})), (
        "<html><head>" + head + "</head><body><h1>Page</h1></body></html>").encode()


def fixture(first=301, page=None, extra=None, urls=(OLD, NEW)):
    replies = {BASE + "robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
               OLD: (first, {"Location": "/new"}, b""), NEW: page or html()}
    replies["http://pilot.example/robots.txt"] = replies[BASE + "robots.txt"]
    replies.update(extra or {})
    crawl = Crawl(BASE, delay=0, transport=replies.__getitem__)
    rows = [crawl.audit(url, check_links=False) for url in urls]
    for row in rows:
        row["scanned"] = STAMP
    return rows


def check(rows, base=BASE):
    original = copy.deepcopy(rows)
    result = migration.review([PAIR], base, rows)[0]
    if original != rows:
        raise AssertionError("Review changed existing scan data")
    return result


class Plans(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private.csv"
            payload = data if isinstance(data, bytes) else data.encode("utf-8")
            path.write_bytes(payload)
            try:
                return migration.read_map(path)
            finally:
                self.assertEqual(path.read_bytes(), payload)

    def test_synthetic_file_with_no_scans_and_with_demo(self):
        moves = migration.read_map(migration.SAMPLE)
        self.assertEqual(len(moves), 12)
        local = migration.review(moves)
        self.assertEqual(local[0].route, "missing")
        self.assertEqual(local[-1].state, "unknown")
        self.assertEqual(local[0].move.flags, ("shared", "chain"))
        self.assertEqual(local[3].move.flags, ("cycle",))
        self.assertEqual(local[5].move.duplicate_of, 2)
        self.assertIn("conflict", local[6].move.flags)
        self.assertEqual(local[8].move.flags, ("empty_new",))
        self.assertEqual(local[9].move.flags, ("empty_old",))
        self.assertEqual(local[10].move.flags, ("invalid_old",))
        with patch("urllib.request.build_opener", side_effect=AssertionError("network")):
            rows, _, _ = demo()
            observed = migration.review(moves, BASE, rows)
        self.assertEqual(observed[0].route, "multi")
        self.assertEqual(observed[0].source.chain[-1], (HOST + "/rehber", 200))
        self.assertEqual(observed[0].target.robots, ("meta robots · noindex",))
        self.assertEqual(observed[1].route, "no_redirect")
        self.assertEqual(observed[6].route, "skipped")

    def test_reversed_turkish_headers_quoting_and_empty_rows(self):
        text = (f'\ufeffYENİ URL;ESKİ URL\r\n"{NEW}?a=1;b=2";{OLD}\r\n\r\n;{OLD}\n'
                f'{NEW};\n{NEW};{OLD};extra\n"bad\nurl";{OLD}\n{NEW};{OLD}\n')
        moves = self.load(text)
        self.assertEqual(moves[0], migration.Move(2, OLD, NEW + "?a=1;b=2", ("conflict",)))
        self.assertEqual([m.line for m in moves], [2, 3, 4, 5, 6, 7, 9])
        self.assertEqual([m.flags for m in moves[1:-1]],
                         [("blank",), ("empty_new",), ("empty_old",), ("columns",), ("invalid_new",)])
        self.assertEqual(self.load("old_url,new_url\n"), [])
        self.assertEqual(self.load(f"new_url\told_url\n{NEW}\t{OLD}\n"), [PAIR])

    def test_invalid_urls_and_credentials_do_not_survive_validation(self):
        bad = ["//host/p", "ftp://host.invalid/", "https://secret:pass@pilot.example/private",
               "https://user@pilot.example/", "https://bad host/", "http://[", "https://a:99999",
               "https://a:0/", "https://a:/", "https://a..b/", "https://-bad.example",
               "http://[::1]extra/page", "https://999.0.0.1/", OLD + "|bad", OLD + "<tag>",
               OLD + "#fragment", OLD + "%Z2", OLD + "\0", OLD + "\\test", OLD + "\t"]
        rows = self.load("old_url,new_url\n" + "".join(f"{u},{u}\n" for u in bad))
        for row in rows:
            self.assertEqual((row.old, row.new, row.flags), ("", "", ("invalid_old", "invalid_new")))
        self.assertNotIn("secret", repr(rows))

    def test_explicit_headers_encoding_and_limits_fail_closed(self):
        for data, reason in ((b"\xff", "encoding"), ("", "header"), ("source,price\n", "header"),
                             ("old_url,old_url\n", "header"), ('old,new\n"unterminated', "format"),
                             (b"x" * (MAX_LIST_BYTES + 1), "size"),
                             ("old,new\n" + f"{OLD},{NEW}\n" * (MAX_LIST_ROWS + 1), "limit")):
            with self.assertRaises(ListReadError) as cm:
                self.load(data)
            self.assertEqual(cm.exception.code, reason)
        with self.assertRaises(ListReadError) as cm:
            migration.read_map(migration.SAMPLE.with_name("missing-local-file.csv"))
        self.assertEqual(cm.exception.code, "read")
        self.assertNotIn("missing-local-file", str(cm.exception))

    def test_normalization_preserves_distinct_targets(self):
        plan = self.load(f"old,new\n{OLD},{NEW}\nHTTPS://PILOT.EXAMPLE/old,{NEW}\n"
                         f"{OLD}?a=1,{NEW}/\n{OLD}?a=2,{NEW}?id=1\n{OLD}/,{NEW}?id=2\n"
                         f"{OLD.upper()},{NEW.upper()}\nhttps://pilot.example:443/old,http://pilot.example/new\n")
        self.assertEqual(plan[1].duplicate_of, 2)
        self.assertTrue(all(not row.flags for row in plan[2:]))
        self.assertEqual(plan[-1].old, "https://pilot.example:443/old")
        self.assertEqual(plan[-1].new, "http://pilot.example/new")
        self.assertEqual(self.load(f"old,new\n{HOST},{BASE}")[0].flags, ("self",))
        addr = "https://[2001:db8::1]:8443/a"
        self.assertEqual(self.load(f"old,new\n{addr},{NEW}")[0].old, addr)

    def test_branching_cycles_and_shared_destinations_against_reachability(self):
        rng = random.Random(952)
        for _ in range(45):
            pairs = [(rng.randrange(8), rng.randrange(8)) for _ in range(15)]
            text = "old,new\n" + "".join(f"{BASE}{a},{BASE}{b}\n" for a, b in pairs)
            rows = self.load(text)
            paths = set(pairs)
            for k in range(8):
                paths.update((a, b) for a in range(8) for b in range(8)
                             if (a, k) in paths and (k, b) in paths)
            for i, ((a, b), row) in enumerate(zip(pairs, rows)):
                if pairs.index((a, b)) != i:
                    self.assertEqual(row.duplicate_of, pairs.index((a, b)) + 2)
                    continue
                self.assertEqual("self" in row.flags, a == b)
                self.assertEqual("cycle" in row.flags, a != b and (b, a) in paths)
                self.assertEqual("shared" in row.flags, len({x for x, y in pairs if y == b}) > 1)
                self.assertEqual("conflict" in row.flags, len({y for x, y in pairs if x == a}) > 1)

    def test_long_plan_uses_no_recursive_path_walk(self):
        rows = self.load("old,new\n" + "".join(f"{BASE}{i},{BASE}{i+1}\n" for i in range(MAX_LIST_ROWS)))
        self.assertEqual(len(rows), MAX_LIST_ROWS)
        self.assertEqual(rows[0].flags, ("chain",))
        self.assertFalse(rows[-1].flags)


class Observations(unittest.TestCase):
    def test_permanent_landing_needs_its_own_record_and_verified_html(self):
        for code in (301, 308):
            rows = fixture(code)
            item = check(rows)
            self.assertEqual((item.route, item.state), ("permanent", "consistent"))
            self.assertEqual(item.source.chain, ((OLD, code), (NEW, 200)))
            self.assertEqual(item.target.chain, ((NEW, 200),))
            self.assertEqual(item.target.canonical_url, NEW)
            self.assertEqual(item.source.robots, ())
            for partial in (rows[:1], rows[1:], []):
                self.assertEqual(check(partial).state, "unknown")
            self.assertEqual(check(rows[:1]).route, "permanent")
            self.assertEqual(check(rows[:1]).target.state, "missing")

    def test_temporary_missing_wrong_and_multi_hop(self):
        for code in (302, 303, 307):
            result = check(fixture(first=code))
            self.assertEqual((result.route, result.state), ("temporary", "review"))
        for response in (html(), (404, {}, b""), (503, {}, b"")):
            result = check(fixture(extra={OLD: response}))
            self.assertEqual(result.route, "no_redirect")
            self.assertEqual(result.source.chain[0][1], response[0])
        for wrong in (OTHER, NEW + "/", NEW + "?m=1", "http://pilot.example/new"):
            result = check(fixture(extra={OLD: (301, {"Location": wrong}, b""), wrong: html()}))
            self.assertEqual(result.route, "wrong")
            self.assertEqual(result.target.canonical, "same")
            # The HTTP landing can be self-canonical and still be the wrong HTTPS destination.
            self.assertEqual(result.source.canonical, "same" if wrong.startswith("http:") else "different")
            self.assertEqual(result.source.canonical_url, "http://pilot.example/new" if wrong.startswith("http:") else NEW)
        trace = fixture(extra={OLD: (301, {"Location": OTHER}, b""), OTHER: (308, {"Location": NEW}, b"")})
        self.assertEqual(check(trace).route, "multi")

    def test_terminal_http_and_separate_target_disagreement(self):
        for status in (204, 403, 404, 410, 503):
            result = check(fixture(page=(status, {}, b"")))
            self.assertEqual(result.route, "not_200")
            self.assertEqual(result.state, "review")
            self.assertEqual(result.target.canonical, "unknown")
        old, _ = fixture()
        alt = fixture(page=(404, {}, b""))[1]
        alt["scanned"] = "2026-12-16T10:00:00+01:00"
        result = check([old, alt])
        self.assertEqual(result.route, "permanent")
        self.assertEqual(result.target.chain, ((NEW, 404),))
        self.assertNotEqual(result.target.utc, result.source.utc)
        self.assertEqual(result.state, "review")
        redirect = fixture(page=(302, {"Location": OTHER}, b""), extra={OTHER: html()})[1]
        self.assertEqual(check([old, redirect]).state, "review")

    def test_live_loop_signal_not_plan_loop_and_unfinished_traces_are_not_success(self):
        result = check(fixture(page=(301, {"Location": OLD}, b"")))
        self.assertEqual((result.route, result.state), ("loop", "review"))
        self.assertEqual(result.move.flags, ())
        for response in ((301, {}, b""), (301, {"Location": "https://outside.example/"}, b""),
                         (301, {"Location": OTHER}, b"")):
            result = check(fixture(extra={OLD: response}))
            self.assertEqual(result.route, "partial")
            self.assertEqual(result.source.chain[0], (OLD, 301))
            self.assertIsNone(result.source.robots)
            self.assertEqual(result.source.canonical, "unknown")
            self.assertEqual(result.state, "unknown")

    def test_robots_headers_and_meta_are_scoped_to_the_measured_response(self):
        for tag, expected in (("robots", "meta robots · noindex"), ("googlebot", "meta googlebot · noindex")):
            result = check(fixture(page=html(f'<meta name="{tag}" content="noindex">')))
            self.assertEqual(result.target.robots, (expected,))
            self.assertEqual(result.state, "review")
        result = check(fixture(page=html(headers={"X-Robots-Tag": "bot: none"})))
        self.assertEqual(result.target.robots, ("X-Robots-Tag · none",))
        for token in ("max-image-preview:none", "index, follow"):
            self.assertEqual(check(fixture(page=html(headers={"X-Robots-Tag": token}))).state, "consistent")
        result = check(fixture(page=html(headers={"X-Robots-Tag": "not a noindex token"})))
        self.assertIsNone(result.target.robots)
        self.assertEqual(result.state, "unknown")
        rows = fixture(page=html(headers={"X-Robots-Tag": "noindex"}))
        rows[1]["html_complete"] = False
        self.assertEqual(check(rows).target.robots, ("X-Robots-Tag · noindex",))

    def test_canonical_base_and_incomplete_html(self):
        for tag, expected in (("", "absent"), ('<link rel="canonical" href="">', "absent"),
                              ('<link rel="canonical" href="/new">' * 2, "multiple"),
                              ('<link rel="canonical" href="/new?x=2">', "different"),
                              ('<base href="/a/"><link rel="canonical" href="new">', "different"),
                              ('<base href="/a/"><link rel="canonical" href="../new">', "same"),
                              ('<link rel="canonical" href="//">', "invalid_canonical"),
                              ('<link rel="canonical" href="#">', "invalid_canonical"),
                              ('<link rel="canonical" href="?">', "invalid_canonical"),
                              ('<link rel="canonical" href="https://user:pw@host.test/">', "invalid_canonical")):
            result = check(fixture(page=html(tag)))
            self.assertEqual(result.target.canonical, expected, tag)
            self.assertEqual(result.state, "consistent" if expected == "same" else "review")
        for field in ("html_complete", "html_checked", "canonical", "robots", "x_robots", "link_base"):
            rows = fixture()
            rows[1].pop(field)
            result = check(rows)
            self.assertNotEqual(result.state, "consistent", field)
            if field == "link_base":
                self.assertEqual(result.target.canonical, "unknown")
        incomplete = check(fixture(page=(200, {"Content-Type": "text/html"}, b"<html><head>")))
        self.assertEqual(incomplete.state, "unknown")
        self.assertEqual(incomplete.target.canonical, "unknown")
        self.assertIsNone(incomplete.target.robots)

    def test_malformed_trace_scope_and_time_do_not_supply_evidence(self):
        for base in ("", "https://another.example/", "https://pilot.example:8080/"):
            result = check(fixture(), base)
            self.assertEqual(result.state, "unknown")
            self.assertFalse(result.source.chain)
        bad = [[], [(OTHER, 301), (NEW, 200)], [(OLD, 200), (NEW, 200)], [(OLD, 301), (NEW, True)],
               [(OLD, 301), (OLD, 301), (NEW, 200)], [(OLD, 301), (NEW, 500)],
               [(OLD, 301), ("https://outside.example/", 301), (NEW, 200)], [()],
               [(OLD, 301), (NEW, 200.0)]]
        for change in ([{"chain": chain} for chain in bad] +
                       [{"final_url": OTHER}, {"status": True}, {"scanned": "2026-12-20"},
                        {"error": "İstek sınırı"}, {"error": None}, {"status": 200.0}]):
            rows = fixture()
            rows[0].update(change)
            self.assertNotEqual(check(rows).state, "consistent", change)
        rows = fixture()
        self.assertEqual(check(rows + [rows[0].copy()]).route, "unverified")
        self.assertEqual(check(rows + [dict(rows[0], scanned="bad")]).route, "unverified")
        bad = dict(rows[0], scanned="2026-12-16T00:00:00Z", status=True)
        self.assertEqual(check(rows + [bad]).route, "unverified")
        rows.append(dict(rows[0], scanned="2026-12-16T00:00:00Z", error="İptal", status=None))
        self.assertEqual(check(rows).route, "partial")


class MigrationWindowTest(unittest.TestCase):
    def test_real_entrypoint_offline_scope_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            reports = folder / "reports"
            stack.enter_context(patch.multiple(app, BASE=folder, TOKEN=folder / "no-token", OUT=folder))
            stack.enter_context(patch.object(app, "load_config", return_value={}))
            stack.enter_context(patch.multiple(tracking_ui, OUT=folder, REPORTS=reports))
            stack.enter_context(patch.object(technical_ui, "REPORTS", reports))
            stack.enter_context(patch.object(overview_ui, "REPORTS", reports))
            stack.enter_context(patch("analytics_tool.diagnostics.start_log"))
            stack.enter_context(patch.object(sys, "argv", ["metrivue.pyw"]))
            google = stack.enter_context(patch.object(app, "GoogleClient"))
            network = stack.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("network")))
            scan = stack.enter_context(patch("analytics_tool.technical.request", side_effect=AssertionError("scan")))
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

                root.after(50, drive)
                mainloop(root)

            stack.enter_context(patch.object(app.App, "mainloop", run))
            try:
                with self.assertRaises(SystemExit) as rc:
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "metrivue.pyw"), run_name="__main__")
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            self.assertEqual(rc.exception.code, 0)
            self.assertEqual(google.return_value.mock_calls, [])
            network.assert_not_called()
            scan.assert_not_called()
            self.assertFalse(reports.exists())

    def exercise(self, root, folder):
        tab = root.technical_tab
        root.geometry("840x650+0+0")
        root.open_section(tab)
        tab.example_button.invoke()
        root.update()
        before = copy.deepcopy(tab.results)
        tab.migration_button.invoke()
        root.update()
        win = tab.migration_window
        self.assertIsNone(win.checks)
        self.assertIn("old_url,new_url", win.body.get("1.0", "end"))
        win.example_button.invoke()
        root.update()
        self.assertEqual(len(win.tree.get_children()), 12)
        self.assertIn("(#3)", win.body.get("1.0", "end"))
        self.assertIn("(#4)", win.body.get("1.0", "end"))
        self.assertIn("(#9)", win.plan(win.checks[6].move, references=True))
        self.assertEqual(tab.results, before)
        self.assertTrue(win.sample)
        for width, height in ((840, 650), (1334, 678)):
            root.geometry(f"{width}x{height}+0+0")
            win.geometry(f"{min(width-32, 1160)}x{height-40}+0+0")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertIn("SAMPLE" if lang == "en" else "TEMSİLİ", win.title())
                    self.assertIn("Review 11" if lang == "en" else "İncele 11", win.summary.get())
                    self.assertEqual(win.tree.item("0", "values")[3], root.tr("Çok adımlı"))
                    self.assertEqual(win.tree.heading("route", "text"), root.tr("Eski URL’den geçiş"))
                    self.assertEqual(win.body.cget("background"), root.palette["surface"])
                    self.assertTrue(win.tree.bbox("0"))
                    self.assertIsNotNone(win.body.dlineinfo("2.0"))
                    self.assertIn("301 https://pilot.example/eski", win.body.get("1.0", "end"))
                    self.assertIn("meta robots · noindex", win.body.get("1.0", "end"))
                    self.assertTrue(tab.other_button.winfo_ismapped())
                    tab.populate_other_tools()
                    self.assertEqual(tab.other_menu.entrycget(tab.tool_buttons.index(tab.migration_button), "label"),
                                     tab.migration_button.cget("text"))
                    self.assertTrue(tab.entry.winfo_ismapped())
                    for widget in (win.open_button, win.example_button, win.filter, win.tree, win.body):
                        self.assertTrue(widget.winfo_ismapped())
                        self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),
                                             win.winfo_rootx()+win.winfo_width())
                        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),
                                             win.winfo_rooty()+win.winfo_height())
        for n, expected in ((2, 1), (3, 0), (0, 12)):
            win.filter.current(n)
            win.filter.event_generate("<<ComboboxSelected>>")
            root.update()
            self.assertEqual(len(win.tree.get_children()), expected)
            if not expected:
                self.assertIn("No rows match", win.body.get("1.0", "end"))
        self.local_csv(root, folder, win)

    def local_csv(self, root, folder, win):
        tab = root.technical_tab
        path = folder / "private-fixture.csv"
        first = f"{HOST}/eski,{HOST}/rehber"
        path.write_text("old,new\n" + first, encoding="utf8")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            win.open_button.invoke()
        root.update()
        self.assertFalse(win.sample)
        self.assertEqual(win.checks[0].route, "missing")  # no example data in a file review
        self.assertNotIn("SAMPLE", win.title())
        self.assertIn("CSV plan only", win.scope.get())
        self.assertIn(HOST, win.scope.get())
        self.assertEqual(win.tree.item("0", "values")[-2:], ("/eski", "/rehber"))

        for name in ("A", "B"):
            root.profile_store.put(make_profile(name, BASE), activate=True)
        root.refresh_profile_selection(apply=True)
        self.assertFalse(win.winfo_exists())
        tab.commit_import(BASE, (OLD, NEW))
        rows = fixture()
        tab.messages.put(("rows", rows, len(rows), 0, "complete"))
        tab.poll()
        root.update()
        tab.migration_button.invoke()
        root.update()
        win = tab.migration_window
        raw = (f"old_url,new_url\n{OLD},{NEW}\n{OLD}?secret=42,{NEW}?secret=43\n"
               f"https://hidden:pw@pilot.example/page,{NEW}\n{BASE}{'a'*512},{OTHER}\n")
        path.write_bytes(raw.encode())
        win.load(path)
        root.update()
        self.assertEqual(win.checks[0].state, "consistent")
        self.assertIn("200 " + NEW, win.body.get("1.0", "end"))
        self.assertIn(STAMP, win.body.get("1.0", "end"))
        self.assertEqual(path.read_bytes(), raw.encode())
        for iid in win.tree.get_children():
            win.tree.selection_set(iid)
            root.update()
            visible = win.body.get("1.0", "end") + repr(win.tree.item(iid, "values")) + win.summary.get()
            for value in ("secret", "hidden", "pw@", "private-fixture"):
                self.assertNotIn(value, visible)
            if iid == "1":
                self.assertIn("?…1", visible)
                self.assertIn("?…2", visible)
        self.assertIn("a"*512, win.body.get("1.0", "end"))
        path.write_text(f"old,new\n{OLD},{NEW}\nhttp://pilot.example/old,http://pilot.example/new\n"
                        f"{HOST}:8443/old,{HOST}:8443/new\n", encoding="utf8")
        win.load(path)
        root.update()
        self.assertEqual([win.tree.item(str(i), "values")[-2] for i in range(3)],
                         [OLD, "http://pilot.example/old", HOST + ":8443/old"])
        self.assertEqual(win.checks[2].source.state, "scope")
        path.write_bytes(b"\xff")
        win.load(path)
        root.update()
        self.assertIn("UTF-8", win.summary.get())
        self.assertIsNone(win.checks)
        self.assertFalse(win.queries)
        self.assertEqual(win.tree.get_children(), ())
        self.assertNotIn("a"*512, win.body.get("1.0", "end"))
        path.write_text("old,new\n", encoding="utf8")
        win.load(path)
        root.update()
        self.assertIn("No data rows", win.summary.get())
        root.profile_combo.set("A")
        root.select_profile()
        root.update()
        self.assertFalse(win.winfo_exists())
        self.assertFalse(tab.results)
        tab.migration_button.invoke()
        root.update()
        win = tab.migration_window
        tab.url.set("https://outside.example/")
        self.assertFalse(win.winfo_exists())
        tab.migration_button.invoke()
        win = tab.migration_window
        tab.busy(True)
        self.assertFalse(win.winfo_exists())
        self.assertTrue(tab.migration_button.instate(["disabled"]))
        tab.busy(False)
        self.assertFalse(tab.migration_button.instate(["disabled"]))
