"""Offline static scan evidence and the real, no-argument Metrivue Tk entry point."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import metrivue
from analytics_tool import app, diagnosis as d, overview_ui, technical_ui, tracking_ui
from analytics_tool.appearance import translate, walk
from analytics_tool.site_profiles import make_profile
from analytics_tool.technical import Crawl
from analytics_tool.technical_diff import report, timeline

URL = "https://pilot.example/story?edition=1"
GOOD = '<title>Guide</title><link rel="canonical" href="/story?edition=1">'
BLOCKED = '<meta name="robots" content="noindex">'
TR = lambda s: s
EN = lambda s: translate(s, "en")


def scan(day, tags=GOOD, *, status=200, headers=None, url=URL):
    data = {"https://pilot.example/robots.txt": (404, {}, b""),
            url: (status, {"Content-Type": "text/html", **(headers or {})},
                  f"<html><head>{tags}</head><body>Example</body></html>".encode())}
    row = Crawl(url, delay=0, transport=data.__getitem__).audit(url, check_links=False)
    row["scanned"] = f"2026-11-{day:02d}T09:00:00+00:00"
    return row


def summary(current, previous=None, tr=EN):
    return "\n".join(line for _, line in d.explain(current, tr, previous))


class DiagnosisTests(unittest.TestCase):
    def test_new_persistent_and_cleared_findings_in_one_pair(self):
        old = scan(1, "")
        new = scan(2, BLOCKED + "<title>Guide</title>")
        text = summary(new, old)
        self.assertLess(text.index("Robots directive · New issue"), text.index("Canonical count · Still present"))
        self.assertIn("Verified · 0 → 0", text)
        self.assertIn("No longer observed\nPage title · empty or missing title → non-empty title", text)
        for label in ("Verified", "Possible explanation", "Check first", "How to recheck"):
            self.assertIn(label, text)
        first = summary(new, tr=TR)
        self.assertIn("Robots yönergesi · İlk gözlem", first)
        self.assertNotIn("Yeni bulgu", first)
        self.assertNotIn("Artık gözlenmedi", first)
        self.assertEqual(summary(new, old), text)

    def test_meta_to_header_is_still_present_and_template_is_not_evidence(self):
        old = scan(1, GOOD + BLOCKED)
        new = scan(2, headers={"X-Robots-Tag": "anotherbot: NONE"})
        self.assertIn("Robots directive · Still present", summary(new, old))
        self.assertIn("meta robots · noindex → X-Robots-Tag · none", summary(new, old))
        clean = scan(3, GOOD + "<template>" + BLOCKED + "</template>")
        self.assertIn((3, "Meta noindex sinyali"), clean["issues"])  # legacy audit is preserved
        self.assertIn("No longer observed\nRobots directive", summary(clean, new))

    def test_ambiguous_directives_cannot_be_declared_clear(self):
        old = scan(1, GOOD + '<meta name="googlebot" content="noindex,follow">')
        self.assertIn("meta googlebot · noindex", summary(old))
        for row in (scan(2, headers={"X-Robots-Tag": "x-noindex-policy"}),
                    dict(scan(2), robots=["unrecognized"])):
            text = summary(row, old)
            self.assertIn("Ambiguous directive", text)
            self.assertNotIn("No longer observed", text)

    def test_preview_none_is_not_an_indexing_directive(self):
        for directive in ("max-image-preview:none", "max-image-preview: none", "MAX-IMAGE-PREVIEW: NONE"):
            for tags, headers in ((GOOD + f'<meta name="robots" content="{directive}">', None),
                                  (GOOD, {"X-Robots-Tag": directive}),
                                  (GOOD, {"X-Robots-Tag": "googlebot: " + directive})):
                row = scan(2, tags, headers=headers)
                self.assertIs(d.checks(row, EN)[d.ROBOTS].found, False)
                self.assertFalse(any("noindex" in msg for _, msg in row["issues"]))
                self.assertIn("No longer observed", summary(row, scan(1, GOOD + BLOCKED)))
        for directive in ("max-image-preview: none, noindex", "googlebot: max-image-preview:none, none"):
            row = scan(2, headers={"X-Robots-Tag": directive})
            self.assertIs(d.checks(row, EN)[d.ROBOTS].found, True)
        malformed = scan(2, GOOD + '<meta name="robots" content="max-image-preview: noindex">')
        self.assertIsNone(d.checks(malformed, EN)[d.ROBOTS].found)

    def test_failed_partial_redirect_or_unverified_scan_cannot_clear_a_finding(self):
        old = scan(1, BLOCKED)
        new = scan(2)
        for changes in (dict(status=None, error="PRIVATE_FAILURE"), dict(html_complete=False),
                        dict(html_complete=1), dict(html_checked=1), dict(status=200.0),
                        dict(chain=[]), dict(chain={"bad": 1}), dict(chain=[(URL, 200.0)]),
                        dict(chain=[(URL, 302), (URL + "x", 200)]),
                        dict(chain=[(URL, 503)]), dict(final_url=URL + "x")):
            with self.subTest(changes=changes):
                text = summary(dict(new, **changes), old)
                self.assertIn("Insufficient evidence", text)
                self.assertNotIn("No longer observed", text)
                self.assertNotIn("PRIVATE_FAILURE", text)
        del new["html_complete"]
        self.assertNotIn("No longer observed", summary(new, old))

    def test_missing_fields_are_not_empty_and_issues_are_not_a_baseline(self):
        old = scan(1, BLOCKED)
        for field, key in (("x_robots", d.ROBOTS), ("robots", d.ROBOTS),
                           ("title", d.PAGE_TITLE), ("canonical", d.CANONICAL)):
            for missing in (None, False, [None], {}):
                row = dict(scan(2), **{field: missing})
                self.assertIsNone(d.checks(row, EN)[key].found)
                self.assertIn(EN(key) + " · ", summary(row, old).split("No longer observed")[0])
        legacy = dict(old, title=None, robots=None, canonical=None, issues=[])
        self.assertNotIn("New issue", summary(scan(2, BLOCKED), legacy))
        self.assertNotIn("No longer observed", summary(scan(2), legacy))

    def test_incomplete_baseline_and_unusable_times_are_not_a_verified_change(self):
        old, current = scan(1), scan(2)
        malformed = dict(old, chain={"not": "a chain"})
        self.assertIn("Request chain · Unknown", report(malformed, current, EN))
        text = summary(current, malformed)
        self.assertIn("Previous state unknown", text)
        self.assertNotIn("No longer observed", text)
        overlap = dict(old, scanned="2026-11-01T12:00:00+03:00")
        rows = [old, overlap, current, dict(old, scanned=42), None, scan(2, url=URL + "0")]
        self.assertEqual(list(timeline(rows, URL).values()), [current])
        text = summary(current, scan(1, "<title>Test</title>"))
        self.assertIn("Canonical count · 0 → 1", text)
        self.assertIn("Verify the canonical target separately.", text)

    def test_http_recheck_needs_direct_complete_html(self):
        old = scan(1, status=404)
        self.assertIn("HTTP access · Still present", summary(scan(2, status=503), old))
        self.assertIn("HTTP 404 → HTTP 200", summary(scan(2), old))
        self.assertIn("No longer observed\nHTTP access", summary(scan(2), old))
        for row in (scan(2, status=403), scan(2, headers={"Content-Type": "application/pdf"}),
                    dict(scan(2), html_complete=False)):
            self.assertNotIn("No longer observed", summary(row, old))

    def test_raw_payload_is_never_an_instruction_or_label(self):
        row = scan(2, '<link rel="canonical" href=""><link rel="canonical" href="/secret">'
                      '<title>PRIVATE_TITLE</title>' + BLOCKED)
        row["issues"] = [(3, "PRIVATE_ISSUE")]
        row["x_robots"] = ["noindex\n# PRIVATE_HEADER"]
        text = summary(row, scan(1))
        self.assertIn("2 · empty href", text)
        for secret in ("PRIVATE", "/secret", URL):
            self.assertNotIn(secret, text)

    def test_reject_different_url_or_incomparable_utc_instants(self):
        old = scan(1, BLOCKED)
        for row in (scan(2, url=URL + "0"), scan(2, url=URL.replace("https:", "http:")),
                    dict(scan(2), scanned="2026-11-01T12:00:00+03:00"),
                    dict(scan(2), scanned="2026-11-02"), dict(scan(2), scanned="invalid")):
            with self.assertRaises(ValueError):
                summary(row, old)
        with self.assertRaises(ValueError):
            summary(old, scan(2))


class DiagnosisTkTests(unittest.TestCase):
    def test_actual_entrypoint_offline(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            reports = folder / "analiz"
            stack.enter_context(patch.multiple(app, BASE=folder, TOKEN=folder / "absent"))
            stack.enter_context(patch.object(app, "load_config", return_value={}))
            stack.enter_context(patch.multiple(tracking_ui, OUT=folder, REPORTS=reports))
            stack.enter_context(patch.object(overview_ui, "REPORTS", reports))
            stack.enter_context(patch.object(technical_ui, "REPORTS", reports))
            stack.enter_context(patch("analytics_tool.diagnostics.start_log"))
            stack.enter_context(patch("tkinter.messagebox.showinfo"))
            google = stack.enter_context(patch.object(app, "GoogleClient"))
            fetch = stack.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("network")))
            run = stack.enter_context(patch.object(tracking_ui, "run_scan", side_effect=AssertionError("scan")))
            errors = []

            def start():
                root = real_app()
                root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

                def drive():
                    try:
                        self.exercise(root, reports)
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        root.quit()
                        for timer in root.tk.call("after", "info"):
                            root.tk.call("after", "cancel", timer)
                        root.destroy()

                root.update()
                root.after(0, drive)
                return root

            real_app = app.App
            # Real app initialization, mainloop and widgets. Only inject a driver and isolated paths.
            stack.enter_context(patch.object(app, "App", start))
            try:
                self.assertEqual(metrivue.main(["metrivue.pyw"]), 0)
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            fetch.assert_not_called()
            run.assert_not_called()
            self.assertEqual(google.return_value.mock_calls, [])

    def exercise(self, root, reports):
        tab, audit = root.tracking_tab, root.technical_tab
        root.open_section(audit)
        # The existing multi-URL example parses its own local fixture.
        audit.example_button.invoke()
        audit.tree.selection_set(next(i for i in audit.tree.get_children()
                                      if audit.tree.item(i, "values")[0] == "https://pilot.example/rehber"))
        root.update()
        self.assertIn("https://pilot.example/rehber", audit.detail.get("1.0", "end"))
        audit.diagnose_button.invoke()
        root.update()
        preview = audit.diagnosis_window
        self.assertIn("Robots yönergesi", next(w for w in walk(preview) if isinstance(w, tk.Text)).get("1.0", "end"))
        self.assertNotIn("Takip listesine ekle", [w.cget("text") for w in walk(preview) if isinstance(w, ttk.Button)])
        preview.destroy()
        root.open_section(tab)
        with patch.object(tab, "database", side_effect=AssertionError("sample touched history")):
            tab.example()
            tab.compare_button.invoke()
            root.update()
            win = tab.comparison
            body = next(w for w in walk(win) if isinstance(w, tk.Text))
            self.assertIn("TEMSİLİ", win.title())
            self.assertIn("Kanıt yetersiz", body.get("1.0", "end"))
            self.assertNotIn("Artık gözlenmedi", body.get("1.0", "end"))

        for name in ("A", "B"):
            root.profile_store.put(make_profile(name, "https://pilot.example/"), activate=True)
        root.refresh_profile_selection(apply=True)
        self.assertFalse(win.winfo_exists())
        db = tab.database()
        a, b = (root.profile_store.profiles[name] for name in ("A", "B"))
        db.add(a, scan(1, GOOD + BLOCKED))
        db.add(b, scan(2, "<title>PRIVATE_PROFILE</title>"))
        db.add(a, scan(2, "<title>PRIVATE_QUERY</title>", url=URL + "0"))
        root.profile_combo.set("A")
        root.select_profile()
        root.update()
        self.stage_selected_url(root, audit, tab, db, a)
        tab.compare_button.invoke()
        root.update()
        win = tab.comparison
        before, after = [w for w in walk(win) if isinstance(w, ttk.Combobox)]
        self.assertTrue(after.instate(["disabled"]))
        self.assertIn("İlk gözlem", next(w for w in walk(win) if isinstance(w, tk.Text)).get("1.0", "end"))
        db.add(a, scan(3))
        tab.refresh(a)
        initial = db.observations(a)
        tab.compare_button.invoke()
        win = tab.comparison
        body = next(w for w in walk(win) if isinstance(w, tk.Text))
        for width, height in ((840, 650), (1334, 678)):
            root.geometry(f"{width}x{height}+0+0")
            win.geometry(f"{min(width - 30, 840)}x{height - 50}+0+0")
            for lang in ("tr", "en"):
                for theme in ("light", "dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertTrue(body.winfo_ismapped())
                    self.assertIsNotNone(body.dlineinfo("5.0"))
                    self.assertEqual(body.cget("background"), root.palette["surface"])
                    self.assertEqual(body.tag_cget("clear", "foreground"), root.palette["good"])
                    self.assertEqual(str(body["state"]), "disabled")
                    text = body.get("1.0", "end-1c")
                    self.assertIn(root.tr("Artık gözlenmedi"), text)
                    self.assertIn(root.tr(d.RECHECK), text)
                    self.assertIn(root.tr(d.SCOPE), text)
                    if lang == "en":
                        self.assertNotIn("Seçili URL", text)
                    self.assertNotIn("PRIVATE", text)
                    self.assertNotIn("TEMSİLİ", text)
                    for w in walk(win):
                        if isinstance(w, (ttk.Button, ttk.Combobox)):
                            self.assertTrue(w.winfo_ismapped())
                            self.assertLessEqual(w.winfo_rootx() + w.winfo_width(),
                                                 win.winfo_rootx() + win.winfo_width())

        self.assertFalse(reports.exists())
        buttons = {w.cget("text"): w for w in walk(win) if isinstance(w, ttk.Button)}
        buttons["Compare scans"].invoke()
        root.update()
        self.assertGreater(body.yview()[0], 0)
        buttons["Save local Markdown"].invoke()
        saved, = reports.glob("metrivue_diff_*.md")
        self.assertEqual(saved.read_text(encoding="utf-8"), "".join("    " + s + "\n" for s in text.splitlines()))
        self.assertEqual(db.observations(a), initial)
        root.profile_combo.set("B")
        root.select_profile()
        self.assertFalse(win.winfo_exists())

    def stage_selected_url(self, root, audit, tab, db, profile):
        root.open_section(audit)
        first, second = scan(1, BLOCKED), scan(1, url=URL + "0")
        audit.results = {r["url"]: r for r in (first, second)}
        one, two = (audit.insert(r["url"], r) for r in (first, second))
        audit.tree.selection_set((one, two))
        root.update()
        self.assertTrue(audit.diagnose_button.instate(["disabled"]))
        audit.tree.selection_set(one)
        root.update()
        audit.diagnose_button.invoke()
        root.update()
        win = audit.diagnosis_window
        add = next(w for w in walk(win) if isinstance(w, ttk.Button) and w.cget("text") == "Takip listesine ekle")
        audit.tree.selection_set(two)
        root.update()
        tab.example()
        self.assertTrue(tab.sample)
        tab.urls.insert("end", "\n\nhttps://pilot.example/draft")
        original = tab.urls.get("1.0", "end-1c")
        initial = db.observations(profile)
        add.invoke()
        root.update()
        self.assertFalse(win.winfo_exists())
        self.assertTrue(tab.urls.winfo_ismapped())
        self.assertFalse(tab.sample)
        self.assertNotIn("TEMSİLİ", tab.combo.get())
        self.assertFalse(tab.add_selected("https://other.example/story"))
        self.assertEqual(tab.urls.get("1.0", "end-1c"), original + "\n" + URL)
        self.assertEqual(db.observations(profile), initial)
        self.assertIsNone(db.plan(profile))
        tab.settings_visible.set(False)
        tab.toggle_settings()
