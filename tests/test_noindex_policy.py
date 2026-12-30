"""Noindex intent and exact, offline technical observations."""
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
from email.message import Message

from analytics_tool.noindex_policy import describe, directives, inspect
from analytics_tool.technical import Crawl, demo, robots_directives

ROOT = "https://pilot.example"
SECRET = "PRIVATE_72154"
URL = ROOT + "/page?token=" + SECRET


def audit(meta="", headers=(), mime="text/html", complete=True):
    h = Message()
    h["Content-Type"] = mime
    for field in headers:
        h["X-Robots-Tag"] = field
    body = "<html><head>" + meta + "</head><body>test" + ("</body></html>" if complete else "")
    data = {ROOT+"/robots.txt": (200, {}, b"User-agent: *\\nAllow: /"), URL: (200, h, body.encode())}
    return Crawl(ROOT+"/", delay=0, transport=data.__getitem__).audit(URL, check_links=False)


def header(*values):
    return directives(values, header=True)


class PolicyTests(unittest.TestCase):
    def test_unknown_default_and_opt_in(self):
        e = inspect(audit(headers=["noindex"]), URL)
        self.assertEqual(e.verdict(None), "unknown")
        self.assertEqual(e.verdict("unknown"), "unknown")
        self.assertEqual(e.verdict("block"), "expected")
        self.assertEqual(e.verdict("allow"), "unexpected")

    def test_complete_empty(self):
        e = inspect(audit(), URL)
        self.assertIs(e.blocked, False)
        self.assertEqual(e.verdict("allow"), "expected")
        self.assertEqual(e.verdict("block"), "unexpected")

    def test_multiple_tags_strongest(self):
        row = audit('<meta name="robots" content="index"><meta name="GOOGLEBOT" content="NONE">')
        self.assertIs(inspect(row, URL).meta, True)

    def test_other_meta_names(self):
        row = audit('<meta name="otherbot" content="none"><meta name="googlebot-news" content="noindex">')
        self.assertIs(inspect(row, URL).blocked, False)

    def test_broad_signal_preserved(self):
        raw = "otherbot: index, noindex"
        row = audit(headers=[raw])
        before = deepcopy(row)
        self.assertTrue(robots_directives(raw, header=True)[0])
        self.assertIs(inspect(row, URL).blocked, False)
        self.assertEqual(before, row)

    def test_agent_persists(self):
        for name in ("otherbot", "googlebot-news", "GoogleBot-Image"):
            self.assertIs(header(name + ": follow, max-image-preview:none, none"), False)
        self.assertIs(header("Googlebot: follow, NoIndex"), True)

    def test_agent_change(self):
        self.assertIs(header("otherbot: index, googlebot: noindex"), True)
        self.assertIs(header("googlebot: follow, otherbot: index, noindex"), False)

    def test_header_reset_and_cross_channel(self):
        row = audit('<meta name="robots" content="index">', ["otherbot: all, noindex", "none"])
        self.assertEqual(len(row["x_robots"]), 2)
        self.assertIs(inspect(row, URL).header, True)
        self.assertIs(inspect(row, URL).blocked, True)

    def test_unqualified_strongest(self):
        self.assertIs(header("noindex, googlebot: index"), True)
        self.assertIs(header("noimageindex, nofollow, nosnippet"), False)

    def test_parameter_values_do_not_block(self):
        self.assertIs(header("max-image-preview:none, max-snippet:0, max-video-preview:-1"), False)
        self.assertIs(header("max-image-preview: standard, noindex"), True)
        self.assertIsNone(header("max-image-preview: noindex"))

    def test_malformed(self):
        for raw in ("noindex: none", "noindex-ish", "noindex=1", "googlebot:", "", "allow,",
                    "googlebot: noindex\\nfoo", "max-snippet: noindex", "noindex maybe"):
            with self.subTest(raw=raw):
                self.assertIsNone(header(raw))
        for value in (None, "noindex", [0], {}, [None]):
            self.assertIsNone(directives(value, header=True))
        self.assertIsNone(directives(["noindex"], header=False))

    def test_missing_differs_from_empty(self):
        for key in ("x_robots", "robots", "html_complete", "html_checked", "chain", "scanned", "status", "error"):
            row = audit()
            del row[key]
            self.assertIsNone(inspect(row, URL).blocked, key)

    def test_partial_html(self):
        r = audit('<meta name="robots" content="noindex">', complete=False)
        self.assertIsNone(inspect(r, URL).blocked)
        self.assertIs(inspect(audit(headers=["noindex"], complete=False), URL).blocked, True)

    def test_non_html_header_only(self):
        self.assertIs(inspect(audit(headers=["none"], mime="application/pdf"), URL).blocked, True)
        self.assertIsNone(inspect(audit(mime="application/pdf"), URL).blocked)

    def test_robots_disallow_is_not_noindex(self):
        row = audit(headers=["noindex"])
        row.update(error="robots.txt engeli", status=None, chain=[])
        self.assertEqual(inspect(row, URL).verdict("block"), "inconclusive")

    def test_redirect_separation(self):
        rows = {r["url"]: r for r in demo()[0]}
        old, new = ROOT+"/eski", ROOT+"/rehber"
        self.assertEqual(inspect(rows[old], old).scope, "redirect")
        self.assertIsNone(inspect(rows[old], old).blocked)
        self.assertIsNone(inspect(rows[old], new).blocked)
        self.assertIs(inspect(rows[new], new).blocked, True)

    def test_exact_query_and_chain(self):
        row = audit(headers=["noindex"])
        self.assertIsNone(inspect(row, URL+"&extra=1").blocked)
        for changes in (dict(status=404), dict(final_url=ROOT), dict(chain=[(ROOT, 200)]),
                        dict(chain=[(URL, 301), (URL, 200)]), dict(chain=[(URL, True)]),
                        dict(chain=[(URL, 301), ("https://outside.example/", 200)])):
            self.assertIsNone(inspect({**row, **changes}, URL).blocked)

    def test_date_provenance(self):
        row = audit()
        for value in ("", "2024-05-01", "2024-05-01T01:02:03", "invalid", SECRET):
            self.assertIsNone(inspect(dict(row, scanned=value), URL).blocked)
        row["scanned"] = "2024-05-01T01:02:03+03:00"
        self.assertEqual(inspect(row, URL).utc, "2024-04-30T22:02:03+00:00")

    def test_raw_strings_never_in_output(self):
        row = audit(headers=[SECRET])
        e = inspect(row, URL)
        for language in ("tr", "en"):
            text = describe(e, "block", False, 3, language)
            self.assertNotIn(SECRET, repr(e)+text)
            self.assertNotIn(ROOT, text)
            self.assertIn(e.utc, text)


    def test_agent_scope_resets_only_on_new_field_or_qualifier(self):
        for name in ("otherbot", "googlebot-news", "googlebot"):
            for rule in ("none", "noindex"):
                first = name + ": follow, max-snippet:-1, " + rule
                self.assertIs(header(first), name == "googlebot")
                self.assertIs(header(name + ": follow", rule), True)

    def test_missing_does_not_cancel_verified_block(self):
        row = audit('<meta name="googlebot" content="noindex">')
        del row["x_robots"]
        self.assertIs(inspect(row, URL).blocked, True)
        row["html_complete"] = 1
        self.assertIsNone(inspect(row, URL).blocked)

    def test_unrelated_rows_do_not_supply_evidence(self):
        old = audit(headers=["none"])
        new = audit()
        self.assertIs(inspect(old, URL).blocked, True)
        self.assertIs(inspect(new, URL).blocked, False)


class PolicyWindow(unittest.TestCase):
    def test_metrivue_pyw_noindex_policy(self):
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
        tab.example_button.invoke()
        root.update()
        items = {tab.tree.item(i, "values")[0]: i for i in tab.tree.get_children()}

        def select(item):
            tab.tree.selection_set(item)
            root.update()
            tab.policy_button.invoke()
            root.update()
            win = tab.policy_window
            choices = {str(w.cget("value")): w for w in walk(win) if isinstance(w, ttk.Radiobutton)}
            body = next(w for w in walk(win) if isinstance(w, tk.Text))
            self.assertTrue(choices["unknown"].instate(["selected"]))
            return win, choices, body

        win, choices, body = select(items[ROOT+"/rehber"])
        choices["block"].invoke()
        colors = set()
        for size in ("840x650", "1334x678"):
            root.geometry(size + "+0+0")
            win.geometry("370x310" if size.startswith("840") else "550x480")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertTrue(tab.other_button.winfo_ismapped())
                    tab.populate_other_tools()
                    for button in (tab.policy_button, tab.migration_button):
                        self.assertFalse(button.winfo_ismapped())
                        self.assertEqual(tab.other_menu.entrycget(tab.tool_buttons.index(button), "label"), button.cget("text"))
                    for button in choices.values():
                        self.assertTrue(button.winfo_ismapped())
                        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
                    colors.add(str(body.cget("background")))
                    text = body.get("1.0", "end")
                    self.assertIn("SAMPLE" if lang == "en" else "TEMSİLİ", text)
                    self.assertIn("As expected" if lang == "en" else "Beklentiyle uyumlu", text)
                    self.assertNotIn(ROOT, text)
                    self.assertEqual(str(body.cget("state")), "disabled")
        self.assertEqual(len(colors), 2)
        choices["allow"].invoke()
        self.assertIn("Unexpected", body.get("1.0", "end"))
        tab.tree.selection_set(items[ROOT+"/eski"])
        root.update()
        self.assertFalse(win.winfo_exists())
        win, choices, body = select(items[ROOT+"/eski"])
        choices["block"].invoke()
        self.assertIn("Inconclusive", body.get("1.0", "end"))
        self.assertIn("Redirect", body.get("1.0", "end"))
        tab.reset()
        root.update()
        self.assertFalse(win.winfo_exists())
        tab.base = ROOT + "/"
        tab.url.set(tab.base)
        row = audit(headers=["googlebot: none"])
        original = deepcopy(row)
        tab.results[URL] = row
        item = tab.insert(URL, row)
        with patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.technical.request") as fetch:
            win, choices, body = select(item)
            choices["allow"].invoke()
            self.assertIn("Loaded audit", body.get("1.0", "end"))
            self.assertIn("Unexpected", body.get("1.0", "end"))
            self.assertNotIn(SECRET, body.get("1.0", "end"))
            self.assertEqual(row, original)
            tab.url.set(ROOT + "/changed")
            root.update()
            self.assertFalse(win.winfo_exists())
            self.assertTrue(tab.policy_button.instate(["disabled"]))
            ai.assert_not_called()
            fetch.assert_not_called()
