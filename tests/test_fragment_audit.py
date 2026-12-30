"""Offline fragment observations from the real crawler and Tk entrypoint."""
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
from email.message import Message
import json

from analytics_tool import fragment_audit as frag
from analytics_tool.technical import Crawl

ROOT = "https://pilot.example"
URL = ROOT + "/dir/page?x=1"
SECRET = "PRIVATE_72154"


def audit(content, url=URL, complete=True, links=True, mime="text/html"):
    h = Message()
    h["Content-Type"] = mime + "; charset=utf-8"
    html = "<html><body>" + content + ("</body></html>" if complete else "")
    data = {ROOT+"/robots.txt": (200, {}, b"User-agent: *\\nAllow: /"), url: (200, h, html.encode())}
    return Crawl(ROOT+"/", delay=0, transport=data.__getitem__).audit(url, check_links=links)


def check(content, url=URL):
    return audit(content, url)["fragments"]


class FragmentTests(unittest.TestCase):
    def test_forward_reference_exact_case(self):
        s = check('<a href="#Ab"></a><a href="#ab"></a><h2 id="Ab">')
        self.assertEqual((s.matched, s.missing, s.missing_links), (1, 1, (2,)))

    def test_legacy_anchor_only(self):
        s = check('<a name="here"></a><input name="ignored"><area href="#here"><a href="#ignored">')
        self.assertEqual((s.matched, s.missing), (1, 1))

    def test_duplicate_and_collision(self):
        s = check('<a id="a" name="a"></a><a name="b"></a><b id="b"><p id="c"><i id="c">'
                  '<a href="#a"><a href="#b"><a href="#c">')
        self.assertEqual((s.matched, s.duplicates, s.ambiguous_links), (1, 2, (2, 3)))

    def test_unicode_plus_and_entities(self):
        s = check('<b id="ç+ay &amp; süt"><a href="#%C3%A7+ay%20%26%20s%C3%BCt">'
                  '<a href="#ç+ay &amp; süt">')
        self.assertEqual(s.matched, 2)

    def test_no_normalization(self):
        self.assertEqual(check('<b id="é"><a href="#e%CC%81">').missing, 1)

    def test_literal_before_decode(self):
        s = check('<p id="%61"><b id="a"><b id="a"><a href="#%61">')
        self.assertEqual(s.matched, 1)

    def test_decode_once(self):
        self.assertEqual(check('<b id="A"><a href="#%2541">').missing, 1)
        self.assertEqual(check('<b id="%41"><a href="#%2541">').matched, 1)

    def test_bad_encoding(self):
        for bad in ("%", "%G0", "%f", "%FF", "%c0%af", "%00"):
            with self.subTest(bad=bad):
                self.assertEqual(check(f'<a href="#{bad}">').unknown, 1)

    def test_special_targets(self):
        s = check('<a href="#"><a href="#TOP"><a href="#:~:text=test"><a href="#a:~:text=test">')
        self.assertEqual((s.empty, s.top, s.text, s.missing), (1, 1, 2, 0))
        self.assertEqual(check('<a href="#top"><i id="top">').matched, 1)

    def test_relative_and_absolute(self):
        s = check('<b id="x"><a href="./page?x=1#x"><a href="../dir/page?x=1#x">'
                  '<a href="//PILOT.EXAMPLE:443/dir/page?x=1#x"><a href="?x=1#x">')
        self.assertEqual(s.matched, 4)

    def test_other_page_query_origin_port_scheme(self):
        links = ("page", "/Dir/page?x=1", "?x=2", "?", "http://pilot.example/dir/page?x=1",
                 "//elsewhere.example/dir/page?x=1", "//pilot.example:80/dir/page?x=1")
        s = check("".join(f'<a href="{h}#z">' for h in links))
        self.assertEqual((s.other, s.missing), (len(links), 0))

    def test_empty_query_is_distinct(self):
        self.assertEqual(check('<a href="?#a">', ROOT + "/").other, 1)

    def test_first_base_and_absolute_override(self):
        s = check(f'<a href="#z"><base href="/else"><base href="{URL}"><a href="{URL}#z"><b id="z">')
        self.assertEqual((s.matched, s.other), (1, 1))
        self.assertEqual(check('<base href=""><base href="/other"><a href="#z">').missing, 1)

    def test_bad_base_is_unknown(self):
        self.assertEqual(check('<base href="javascript:void(0)"><a href="#z">').unknown, 1)

    def test_dynamic_and_hash_routes(self):
        s = check('<script src="app.js"></script><a href="#z"><a href="#present"><b id="present">')
        self.assertEqual((s.matched, s.missing, s.unknown), (1, 0, 1))
        self.assertEqual(check('<a href="#/app"><a href="#!section">').unknown, 2)
        self.assertEqual(check('<a onclick="app()" href="#z">').unknown, 1)

    def test_template_and_script_contents_not_live(self):
        s = check('<template><b id="z"><a href="#x"></template>'
                  '<script type="application/json">"<a href=#x>"</script><a href="#z">')
        self.assertEqual(s, frag.Summary(missing=1, missing_links=(1,)))

    def test_noscript_target_only_real_crawl(self):
        url = "https://site.example/p"
        html = b'<html><body><a href="#fake"></a><noscript><b id="fake">literal</b></noscript></body></html>'
        responses = {"https://site.example/robots.txt": (404, {}, b""),
                     url: (200, {"Content-Type": "text/html"}, html)}
        calls = []

        def transport(request):
            calls.append(request)
            return responses[request]

        row = Crawl(url, delay=0, transport=transport).audit(url)
        self.assertEqual(frag.loaded(row, url)[2], frag.Summary(unknown=1, dynamic=True))
        self.assertEqual(calls, ["https://site.example/robots.txt", url])

    def test_noscript_duplicate_and_named_target(self):
        s = check('<i id="real"></i><noscript><i id="real"></i><a name="old"></a></noscript>'
                  '<a href="#real"></a><a href="#old"></a>')
        self.assertEqual(s, frag.Summary(matched=1, unknown=1, dynamic=True))

    def test_noscript_href_not_counted(self):
        s = check('<noscript><a href="#hidden"></a><area href="#other"></noscript>'
                  '<a href="#ok"></a><b id="ok"></b><noscript><a href="#ok"></a></noscript>')
        self.assertEqual(s, frag.Summary(matched=1, dynamic=True))

    def test_noscript_base_ignored_only_for_fragment_evidence(self):
        html = ('<noscript><base href="/fallback/"></noscript><base href="/dir/">'
                '<a href="page?x=1#ok"></a><b id="ok"></b>')
        row = audit(html)
        self.assertEqual(row["fragments"], frag.Summary(matched=1, dynamic=True))
        # The older technical parser still sees its original first base.
        self.assertIn(ROOT + "/fallback/page?x=1", row["internal_links"])
        monitor = audit(html, links=False)
        self.assertNotIn("fragments", monitor)
        self.assertEqual(monitor["internal_links"], row["internal_links"])

    def test_noscript_unbalanced_or_nested(self):
        for markup in ("<noscript>", "</noscript>", "<noscript/>", "<noscript><noscript></noscript></noscript>"):
            self.assertIsNone(frag.loaded(audit(markup + '<a href="#x">'), URL)[2])

    def test_document_path_separators_and_parameters(self):
        for url, ref in (("/p", "/p;"), ("/p;", "/p"), ("/x/p", "/x//p"),
                         ("/x/p", "../x//p"), ("/x/p", "/x%2Fp"),
                         ("/a%5Bb%5D", "/a[b]"), ("/p?x=%5Bx%5D", "?x=[x]"),
                         ("/p?x=+", "?x=%20"), ("/p?x=1", "?"), ("/p?", "/p")):
            with self.subTest(url=url, ref=ref):
                self.assertEqual(check(f'<a href="{ref}#x"><b id="x">', ROOT+url).other, 1)

    def test_document_relative_and_dot_segments(self):
        for url, ref in (("/x//p", "p"), ("/x//p", "./p"), ("/p;", "p;"), ("/p?", "?"),
                         ("/p", "/dir/%2e./p"), ("/p", ROOT+"/a/../p")):
            with self.subTest(url=url, ref=ref):
                self.assertEqual(check(f'<a href="{ref}#x"><b id="x">', ROOT+url).matched, 1)

    def test_incomplete_old_and_ambiguous_records(self):
        for row in (audit('<a href="#x">', complete=False), audit('<a href="#x" href="#y">'),
                    audit('<a href="#x">', mime="application/pdf"), audit("", links=False),
                    dict(audit(""), html_complete=False), dict(audit(""), scanned="unknown"),
                    dict(audit(""), fragments={"missing": SECRET})):
            self.assertIsNone(frag.loaded(row, URL)[2])
        self.assertEqual(check(""), frag.Summary())
        self.assertIsNone(frag.loaded(audit(""), URL+"x")[2])

    def test_capture_limits(self):
        for html in ('<a href="#a">' * (frag.MAX_LINKS + 1),
                     '<b id="a">' * (frag.MAX_TARGETS + 1), '<a href="#' + "x"*frag.MAX_LENGTH + '">'):
            self.assertEqual(check(html), frag.Summary(limited=True))

    def test_only_bounded_ordinals(self):
        s = check('<a href="#absent">' * 15)
        self.assertEqual((s.missing, s.missing_links), (15, tuple(range(1, 9))))

    def test_no_new_requests_or_raw_fragment(self):
        calls = []
        data = {ROOT+"/robots.txt": (404, {}, b""), URL: (200, {"Content-Type": "text/html"},
                f'<html><a href="#{SECRET}"></a></html>'.encode())}

        def transport(url):
            calls.append(url)
            return data[url]

        row = Crawl(ROOT+"/", delay=0, transport=transport).audit(URL)
        self.assertEqual(calls, [ROOT+"/robots.txt", URL])
        snapshot = frag.loaded(row, URL)
        self.assertEqual(snapshot[2].missing, 1)
        self.assertNotIn(SECRET, json.dumps(row["fragments"]))
        for lang in ("en", "tr"):
            self.assertNotIn(SECRET, frag.describe(snapshot, False, 1, lang))

    def test_redirect_final_document(self):
        data = {ROOT+"/robots.txt": (404, {}, b""), URL: (301, {"Location": "/new"}, b""),
                ROOT+"/new": (200, {"Content-Type": "text/html"},
                              b'<html><a href="new#x"><b id="x"></html>')}
        row = Crawl(ROOT+"/", delay=0, transport=data.__getitem__).audit(URL)
        _, redirected, s = frag.loaded(row, URL)
        self.assertTrue(redirected)
        self.assertEqual(s.matched, 1)

    def test_invalid_evidence_not_printed(self):
        for bad in (frag.Summary(missing=SECRET), frag.Summary(missing=1, missing_links=(SECRET,)),
                    frag.Summary(dynamic=True, missing=1, missing_links=(1,))):
            snapshot = frag.loaded(dict(audit(""), fragments=bad), URL)
            self.assertIsNone(snapshot[2])
            self.assertNotIn(SECRET, frag.describe(snapshot, False, 1, "en"))

    def test_data_toggle_may_be_dynamic(self):
        self.assertEqual(check('<a data-bs-toggle="tab" href="#z">').unknown, 1)


class FragmentWindow(unittest.TestCase):
    def test_metrivue_pyw_fragment_audit(self):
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
            tab.fragment_button.invoke()
            root.update()
            win = tab.policy_window
            body = next(w for w in walk(win) if isinstance(w, tk.Text))
            self.assertFalse(any(isinstance(w, ttk.Radiobutton) for w in walk(win)))
            return win, body

        win, body = select(items[ROOT+"/"])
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
                    self.assertGreaterEqual(tab.other_button.winfo_width(), tab.other_button.winfo_reqwidth())
                    tab.populate_other_tools()
                    for button in (tab.fragment_button, tab.policy_button, tab.migration_button):
                        self.assertFalse(button.winfo_ismapped())
                        index = tab.tool_buttons.index(button)
                        self.assertEqual(tab.other_menu.entrycget(index, "label"), button.cget("text"))
                        self.assertEqual(tab.other_menu.entrycget(index, "state"),
                                         "disabled" if button.instate(("disabled",)) else "normal")
                    self.assertGreater(tab.entry.winfo_width(), 110)
                    colors.add(str(body.cget("background")))
                    text = body.get("1.0", "end")
                    self.assertIn("SAMPLE" if lang == "en" else "TEMSİLİ", text)
                    self.assertIn("Target not found" if lang == "en" else "Hedef bulunamadı", text)
                    self.assertIn("№ 2", text)
                    self.assertNotIn(ROOT, text)
                    self.assertEqual(str(body.cget("state")), "disabled")
                    body.yview_moveto(1)
                    root.update()
                    self.assertEqual(body.yview()[1], 1.0)
        self.assertEqual(len(colors), 2)
        tab.tree.selection_set(items[ROOT+"/eski"])
        root.update()
        self.assertFalse(win.winfo_exists())
        win, body = select(items[ROOT+"/eski"])
        self.assertIn("Final document after redirect", body.get("1.0", "end"))
        tab.reset()
        root.update()
        self.assertFalse(win.winfo_exists())
        tab.base = ROOT + "/"
        tab.url.set(tab.base)
        row = audit(f'<a href="#{SECRET}">')
        tab.results[URL] = row
        item = tab.insert(URL, row)
        with patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.technical.request") as fetch, \
                patch("analytics_tool.diagnostics.event") as log, patch("analytics_tool.ai_brief.save") as save:
            win, body = select(item)
            text = body.get("1.0", "end")
            self.assertIn("Loaded audit", text)
            self.assertIn("№ 1", text)
            self.assertNotIn(SECRET, text)
            tab.url.set(ROOT + "/changed")
            root.update()
            self.assertFalse(win.winfo_exists())
            for sink in (ai, fetch, log, save):
                sink.assert_not_called()
