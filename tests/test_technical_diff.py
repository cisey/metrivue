from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from analytics_tool.appearance import PALETTES, localize, translate, walk
from analytics_tool.technical import Crawl
from analytics_tool.technical_diff import HTML_FIELDS, evidence, report, save_report, timeline
from analytics_tool.tracking import History, changes, demo, technical_points
from analytics_tool.tracking_ui import TrackingTab


def english(text):
    return translate(text, "en")


class TechnicalDiffTests(unittest.TestCase):
    def setUp(self):
        self.old, self.new, self.failed = demo()
        self.url = self.old["url"]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def audit(self, body):
        host = "https://pilot.example"
        data = {host + "/robots.txt": (404, {}, b""),
                self.url: (301, {"Location": "/new"}, b""),
                host + "/new": (200, {"Content-Type": "text/html", "X-Robots-Tag": "none"}, body)}
        crawl = Crawl(host, transport=data.__getitem__, delay=0)
        result = crawl.audit(self.url, check_links=False)
        self.assertEqual(crawl.calls, 3)
        result["scanned"] = self.new["scanned"]
        return result

    def test_redirect_and_observed_empty(self):
        row = self.audit(b'<html><title></title><h1>A <em>B</em></h1><meta name="description" content="D">'
                         b'<meta name="robots" content="noindex"><link rel="canonical" href="/new"></html>')
        old = dict(self.old, title="Home", chain=[(self.url, 200)])
        text = report(row, old, english)
        self.assertIn('Title · Changed\n"Home"  →  Empty', text)
        self.assertIn('H1 · Unknown\nUnknown  →  "A B"', text)
        self.assertIn("Final URL · Changed", text)
        self.assertIn(self.url + " (301)", text)
        self.assertIn("robots: noindex", text)
        self.assertEqual(row["x_robots"], ("none",))
        self.assertEqual(row["description"], ["D"])
        self.assertEqual(row["canonical"], ("/new",))

    def test_missing_html_error_and_http_only(self):
        for body in (b"", b"<html><title>partial</title>", b"not html"):
            row = self.audit(body)
            self.assertFalse(row["html_complete"])
            self.assertEqual(changes(self.old, row)[0][0], "Bilinmiyor")
        for row in (self.failed, dict(self.new, error="timeout"), dict(self.new, status=404),
                    dict(self.new, html_checked=False)):
            text = report(dict(self.old, title="A"), dict(row, title=""), english)
            self.assertIn('Title · Unknown\n"A"  →  Unknown', text)
        self.assertIn("HTTP · Changed\n200  →  404", report(self.old, dict(self.new, status=404), english))
        empty = self.audit(b"<html></html>")
        self.assertEqual(evidence(empty)["Kelime sayısı"], 0)
        self.assertEqual(evidence(empty)["H1"], [])

    def test_optional_html_tags_do_not_hide_existing_findings(self):
        row = self.audit(b"<!doctype html><title>A</title><body><h1>A</h1></body>")
        self.assertIsNotNone(technical_points([row])[0][1])
        self.assertEqual(evidence(row)["Title"], "A")

    def test_partial_document_and_template_end_do_not_verify_html(self):
        partial = self.audit(b'<html><title>A</title>')
        template = b'<template><meta name="robots" content="noindex"></body></template>'
        fake_end = self.audit(b'<html><title>A</title>' + template)
        for row in (partial, fake_end):
            self.assertIsNone(technical_points([row])[0][1])
            self.assertIsNone(evidence(row)["Robots meta"])
        full = self.audit(b'<html><body>' + template + b'</body></html>')
        self.assertEqual(evidence(full)["Robots meta"], ())

    def test_non_html_robots_header_is_independent_of_body(self):
        def scan(headers):
            return Crawl(self.url, delay=0, transport=lambda url: (404, {}, b"") if url.endswith("/robots.txt")
                         else (200, {"Content-Type": "application/pdf", **headers}, b"%PDF-1.7")).audit(self.url)
        old = dict(scan({"X-Robots-Tag": "noindex"}), scanned=self.old["scanned"])
        new = dict(scan({}), scanned=self.new["scanned"])
        self.assertIn('X-Robots-Tag · Changed\n"noindex"  →  Empty', report(old, new, english))
        self.assertIsNone(evidence(new)["Title"])

    def test_valid_distinct_instants_only(self):
        invalid = [dict(self.old, scanned=value) for value in (None, "bad", "2025-01-01")]
        same = dict(self.old, scanned="2026-11-08T12:00:00+03:00")
        self.assertEqual(list(timeline(invalid + [self.new, same, self.old], self.url).values()), [self.new])
        for other in (same, dict(self.new, url=self.url + "/")):
            with self.assertRaises(ValueError):
                report(self.old, other, english)

    def test_legacy_sqlite_exact_profile_and_url(self):
        path = self.folder / "tracking.sqlite3"
        profile = {"_id": "first", "url": self.url}
        raw = json.dumps(self.old)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE observations(id INTEGER PRIMARY KEY, profile TEXT, observed TEXT, url TEXT, payload TEXT)")
            db.execute("INSERT INTO observations VALUES(1,?,?,?,?)", ("first", self.old["scanned"], self.url, raw))
        history = History(path)
        history.add(profile, self.audit(b"<html><title>A</title></html>"))
        history.add(dict(profile, _id="second"), self.failed)
        history.add(profile, dict(self.failed, url=self.url + "?v=2"))
        rows = History(path).observations(profile, self.url)
        self.assertEqual(len(rows), 2)
        self.assertIn('Title · Unknown\nUnknown  →  "A"', report(*rows, english))
        with history.db() as db:
            self.assertEqual(db.execute("SELECT payload FROM observations WHERE id=1").fetchone()[0], raw)

    def test_local_markdown_is_inert_and_unique(self):
        text = report(self.old, dict(self.new, title="<img src='https://pilot.example'>\n# heading"), english)
        first = save_report(self.folder, text, False)
        self.assertNotEqual(first, save_report(self.folder, text, False))
        self.assertTrue(all(line.startswith("    ") for line in first.read_text(encoding="utf-8").splitlines()))

    def test_sample_dialog_languages_and_profile_reset(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.ui_preferences = {"language": "tr"}
        app.tr = lambda text: translate(text, app.ui_preferences["language"])
        app.palette = PALETTES["dark"]
        tab = TrackingTab(app, app)
        with patch.object(tab, "available", return_value=True), patch.object(tab, "database", side_effect=AssertionError):
            tab.example()
            tab.compare()
        window = tab.comparison
        self.assertIsNone(app.grab_current())
        body = next(w for w in walk(window) if isinstance(w, tk.Text))
        self.assertIn("Tarama başarısız", body.get("1.0", "end"))
        self.assertEqual(body.cget("background"), app.palette["surface"])
        before, after = [w for w in walk(window) if isinstance(w, ttk.Combobox)]
        before.current(0)
        app.ui_preferences["language"] = "en"
        localize(window, "en")
        after.current(0)
        localize(window, "en")
        self.assertIn("Title · Changed", body.get("1.0", "end"))
        tab.reset()
        self.assertFalse(window.winfo_exists())

    def test_template_preserves_legacy_audit_and_isolates_diff_evidence(self):
        host = "https://pilot.example"
        body = (
            b'<html><body><template>'
            b'<title>Tpl Title</title>'
            b'<meta name="description" content="Tpl Desc">'
            b'<meta name="robots" content="noindex">'
            b'<link rel="canonical" href="https://pilot.example/other">'
            b'<h1>Tpl H1</h1>'
            b'<a href="/broken">Broken</a>'
            b'</body></template></body></html>'
        )
        data = {
            host + "/robots.txt": (404, {}, b""),
            self.url: (200, {"Content-Type": "text/html"}, body),
            host + "/broken": (404, {}, b""),
        }
        crawl = Crawl(host, transport=data.__getitem__, delay=0)
        row = crawl.audit(self.url, check_links=True)
        messages = [msg for _, msg in row["issues"]]
        self.assertIn("Meta noindex sinyali", messages)
        self.assertIn("Canonical farklı URL: https://pilot.example/other", messages)
        self.assertIn("Kırık bağlantı (404): https://pilot.example/broken", messages)
        self.assertNotIn("Title eksik", messages)
        self.assertNotIn("Meta description eksik", messages)
        self.assertFalse(any(msg.startswith("H1 sayısı:") for msg in messages))
        self.assertIn(("https://pilot.example/broken", 404, "404"), row["links"])

        self.assertTrue(row["html_complete"])
        ev = evidence(row)
        self.assertEqual(ev["Title"], "")
        self.assertEqual(ev["Meta description"], [])
        self.assertEqual(ev["H1"], [])
        self.assertEqual(ev["Canonical"], ())
        self.assertEqual(ev["Robots meta"], ())
        self.assertEqual(ev["Kelime sayısı"], 0)

        unclosed_in_tpl = self.audit(
            b'<html><body><template><h1>unclosed</template><title>Real</title><h1>Real H1</h1></body></html>'
        )
        self.assertTrue(unclosed_in_tpl["html_complete"])
        self.assertEqual(evidence(unclosed_in_tpl)["Title"], "Real")
        self.assertEqual(evidence(unclosed_in_tpl)["H1"], ["Real H1"])

        valid_rcdata = self.audit(
            b'<html><body><template><title>Tpl</title><textarea>Text</textarea></template>'
            b'<title>Real</title><h1>Real H1</h1></body></html>'
        )
        self.assertTrue(valid_rcdata["html_complete"])
        self.assertEqual(evidence(valid_rcdata)["Title"], "Real")
        self.assertEqual(evidence(valid_rcdata)["H1"], ["Real H1"])

        for partial_body in (
            b'<html><title>Part</title><h1>H</h1>',
            b'<html><body><title>unclosed</body></html>',
            b'<html><body><h1>unclosed</body></html>',
            b'<html><body><p>ok</p></body><template>unclosed',
            b'<html><body><template><title>unclosed</template><title>Real</title><h1>Real H1</h1></body></html>',
            b'<html><body><template><title>unclosed</textarea></template></body></html>',
            b'<html><body><template><textarea>unclosed</title></template></body></html>',
        ):
            partial = self.audit(partial_body)
            self.assertFalse(partial["html_complete"], partial_body)
            for key, label in HTML_FIELDS:
                self.assertNotIn(key, partial, (partial_body, key))
                self.assertIsNone(evidence(partial)[label], (partial_body, label))

    def test_rcdata_title_textarea_literal_tags_and_fake_closings_are_not_dom_evidence(self):
        body = (
            b'<html lang="tr"><head><title>Ger\xc3\xa7ek Ba\xc5\x9fl\xc4\xb1k</title></head><body>'
            b'<textarea><meta name="viewport" content="width=1">'
            b'<link rel="alternate" hreflang="xx" href="https://evil.example/">'
            b'<script type="application/ld+json">{"@type":"Product"}</script>'
            b'<h1>Fake</h1></body></html></textarea>'
            b'<h1>Ger\xc3\xa7ek H1</h1><p>g\xc3\xb6r\xc3\xbcn\xc3\xbcr metin</p></body></html>'
        )
        row = self.audit(body)
        self.assertTrue(row["html_complete"])
        self.assertEqual(row["title"], "Gerçek Başlık")
        self.assertEqual(row["h1"], ["Gerçek H1"])
        self.assertEqual(row["description"], [])
        self.assertEqual(row["canonical"], ())
        self.assertEqual(row["robots"], ())
        self.assertEqual(row["html_lang"], ["tr"])
        self.assertEqual(row["hreflang"], [])
        self.assertEqual(row["viewport"], [])
        self.assertEqual(row["jsonld"], {"valid": 0, "invalid": 0, "truncated": 0, "types": []})

        fake_title = self.audit(
            b'<html><head><title>Ger\xc3\xa7ek '
            b'<meta name="viewport" content="width=9">'
            b'<link rel="alternate" hreflang="de" href="https://evil.example/">'
            b'<script type="application/ld+json">{"@type":"Product"}</script>'
            b'Ba\xc5\x9fl\xc4\xb1k</title></head><body><h1>H1</h1></body></html>'
        )
        self.assertTrue(fake_title["html_complete"])
        self.assertIn("Gerçek ", fake_title["title"])
        self.assertIn("Başlık", fake_title["title"])
        self.assertEqual(fake_title["viewport"], [])
        self.assertEqual(fake_title["hreflang"], [])
        self.assertEqual(fake_title["jsonld"]["valid"], 0)

        self.assertFalse(self.audit(b'<html><title>A</title><textarea></body></html>')["html_complete"])
        self.assertFalse(self.audit(
            b'<html><title>A</title><body><textarea>unclosed</body></html>'
        )["html_complete"])
        self.assertTrue(self.audit(
            b'<html><title>A</title><body><textarea>ok</textarea></body></html>'
        )["html_complete"])

        template_in_rcdata = self.audit(
            b'<html><body><textarea><template><title>Tpl</title></template></textarea>'
            b'<title>Real</title><h1>Real H1</h1></body></html>'
        )
        self.assertTrue(template_in_rcdata["html_complete"])
        self.assertEqual(template_in_rcdata["title"], "Real")
        self.assertEqual(template_in_rcdata["h1"], ["Real H1"])

        nested_template = self.audit(
            b'<html><body><template><template><meta name="robots" content="noindex"></template>'
            b'<meta name="description" content="Fake"></template>'
            b'<h1>Real H1</h1></body></html>'
        )
        self.assertTrue(nested_template["html_complete"])
        self.assertEqual(nested_template["description"], [])
        self.assertEqual(nested_template["robots"], ())
        self.assertEqual(nested_template["h1"], ["Real H1"])

    def test_rcdata_preserves_real_meta_links_lang_title_textarea_words_and_complete_document(self):
        body = (
            b'<html lang="tr"><head><title>Ger\xc3\xa7ek Ba\xc5\x9fl\xc4\xb1k</title>'
            b'<meta name="viewport" content="width=device-width">'
            b'<meta name="description" content="A\xc3\xa7\xc4\xb1klama">'
            b'<link rel="alternate" hreflang="en" href="https://pilot.example/en">'
            b'<link rel="canonical" href="https://pilot.example/new">'
            b'</head><body><h1>Ba\xc5\x9fl\xc4\xb1k</h1>'
            b'<textarea>literal metin</textarea><p>g\xc3\xb6vde kelime</p></body></html>'
        )
        row = self.audit(body)
        self.assertTrue(row["html_complete"])
        self.assertEqual(row["title"], "Gerçek Başlık")
        self.assertEqual(row["description"], ["Açıklama"])
        self.assertEqual(row["canonical"], ("https://pilot.example/new",))
        self.assertEqual(row["h1"], ["Başlık"])
        self.assertEqual(row["html_lang"], ["tr"])
        self.assertEqual(row["hreflang"], [["en", "https://pilot.example/en"]])
        self.assertEqual(row["viewport"], ["width=device-width"])
        self.assertGreater(row["words"], 4)

    def test_equivalent_empty_representations_and_none_vs_zero(self):
        left = dict(self.old, title="", description=[], h1=(), canonical=(), robots=(), x_robots=(),
                    words=0, chain=[(self.url, 200)])
        right = dict(self.new, title="", description=(), h1=[], canonical=[], robots=[], x_robots="",
                     words=0, chain=[[self.url, 200]])
        en_text = report(left, right, english)
        tr_text = report(left, right, lambda s: s)
        self.assertNotIn("Changed", en_text)
        self.assertNotIn("Değişti", tr_text)
        for field in ("Title", "Meta description", "H1", "Canonical", "Robots meta", "X-Robots-Tag"):
            self.assertIn(f"{field} · Unchanged\nEmpty  →  Empty", en_text)
        self.assertIn("Word count · Unchanged\n0  →  0", en_text)
        self.assertIn("Request chain · Unchanged", en_text)

        live = self.audit(
            b'<html><title>T</title><h1>H</h1><meta name="robots" content="noindex">'
            b'<link rel="canonical" href="/new"></html>'
        )
        stored = json.loads(json.dumps(live))
        stored["scanned"] = self.old["scanned"]
        self.assertNotIn("Değişti", report(stored, live, lambda s: s))

        absent = self.audit(b'<html><title>T</title></html>')
        absent["scanned"] = self.old["scanned"]
        empty_tags = self.audit(
            b'<html><title>T</title><meta name="description" content=""><h1></h1><link rel="canonical" href=""></html>'
        )
        diff_empty = report(absent, empty_tags, lambda s: s)
        self.assertNotIn("Değişti\nBoş  →  Boş", diff_empty)
        self.assertIn('Meta description · Değişti\nBoş  →  ""', diff_empty)
        self.assertIn('H1 · Değişti\nBoş  →  ""', diff_empty)
        self.assertIn('Canonical · Değişti\nBoş  →  ""', diff_empty)
        empty_stored = json.loads(json.dumps(empty_tags))
        empty_stored["scanned"] = self.old["scanned"]
        self.assertNotIn("Değişti", report(empty_stored, empty_tags, lambda s: s))
        self.assertIn('""  →  ""', report(empty_stored, empty_tags, lambda s: s))

        legacy_unknown = report(self.old, right, english)
        for field in ("Title", "Meta description", "H1", "Canonical", "Robots meta", "X-Robots-Tag"):
            self.assertIn(f"{field} · Unknown\nUnknown  →  Empty", legacy_unknown)
        self.assertIn("Word count · Unknown\nUnknown  →  0", legacy_unknown)

        self.assertIn("Word count · Unknown\n0  →  Unknown",
                      report(dict(self.old, words=0), dict(self.new, words=False), english))
        self.assertIn("Word count · Unknown\n0  →  Unknown",
                      report(dict(self.old, words=0), dict(self.new, words=""), english))

