"""Synthetic technical action plans and real Tk entry point."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from analytics_tool.app import App
from analytics_tool.technical import Crawl
from analytics_tool.technical_plan import build

ROOT = "https://pilot.example/"
SECRET = "PRIVATE_58329"
URL = ROOT + "guide?key=" + SECRET
PROFILE = dict(name="fixture", url=ROOT, sc="sc-domain:pilot.example", ga="properties/123")
NOW = datetime.now(timezone.utc).replace(microsecond=0)


def scan(url=URL, code=200, *, head="", **overrides):
    data = {ROOT+"robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            url: (code, {"Content-Type":"text/html"},
                  f'<html><head><title>Guide</title>{head}<link rel="canonical" href="{url}"></head><body>Guide</body></html>'.encode())}
    row = Crawl(ROOT, delay=0, transport=data.__getitem__).audit(url)
    row.update(scanned=NOW.isoformat())
    row.update(overrides)
    return row

def plan(*rows, health=None):
    return build(ROOT, [r["url"] for r in rows], {r["url"]: r for r in rows}, health=health, now=NOW)


def kinds(result):
    return [g.kind for g in result.groups]


def site(status, url=URL):
    return dict(scanned_at=NOW.isoformat(), url=url, findings=[(3, SECRET)],
                publisher_evidence=dict(page_status=status, final_url=url))


class PlanTests(unittest.TestCase):
    def test_group_shared_and_order_by_breadth(self):
        p = plan(scan(title="", canonical=[]), scan(ROOT+"b", canonical=[]))
        self.assertEqual(kinds(p), ["absent", "title"])
        self.assertEqual(p.groups[0].rows, (1, 2))

    def test_priority_over_breadth(self):
        p = plan(scan(title=""), scan(ROOT+"a", title=""), scan(ROOT+"b", 503), scan(ROOT+"c", 410))
        self.assertEqual(kinds(p), ["missing", "server", "title"])

    def test_status_must_be_direct(self):
        for row in (scan(code=404, chain=[(URL, 301), (ROOT, 404)]), scan(code=500, final_url=ROOT),
                    scan(code=500, error="limit"), scan(code=500, chain=[(URL, 200)])):
            self.assertEqual(plan(row).reviewed, 0)

    def test_true_zero_not_missing(self):
        row = scan(canonical=())
        self.assertEqual(kinds(plan(row)), ["absent"])
        del row["canonical"]
        self.assertEqual(plan(row).reviewed, 0)

    def test_distinct_canonical_actions(self):
        self.assertEqual(kinds(plan(scan(canonical=[" "]), scan(ROOT+"a", canonical=[ROOT, URL]))),
                         ["multiple", "blank"])

    def test_clean_measured(self):
        p = plan(scan())
        self.assertEqual((p.reviewed, p.groups), (1, ()))

    def test_pending_and_duplicates(self):
        p = build(ROOT, [URL, ROOT, URL], {URL: scan(code=404)}, now=NOW)
        self.assertEqual((p.total, p.reviewed), (3, 0))

    def test_exact_binding(self):
        self.assertEqual(build(ROOT, [ROOT], {ROOT: scan(code=404)}).reviewed, 0)

    def test_query_distinct(self):
        self.assertEqual(plan(scan(code=404), scan(URL+"2", 410)).groups[0].rows, (1, 2))

    def test_host_scheme_port(self):
        for url in ("https://other.example/", "http://pilot.example/", ROOT[:-1]+":8443/", ROOT+"#x"):
            self.assertEqual(plan(dict(scan(code=404), url=url, chain=[(url,404)])).reviewed, 0)

    def test_age_boundary(self):
        for delta, expected in ((604800, 1), (604801, 0), (-1, 0)):
            self.assertEqual(plan(scan(code=404, scanned=(NOW-timedelta(seconds=delta)).isoformat())).reviewed,
                             expected)
        self.assertEqual(plan(scan(code=500, scanned="yesterday")).reviewed, 0)

    def test_incomplete_and_limits(self):
        for fields in (dict(html_complete=False), dict(html_checked=False), dict(meta_refresh_truncated=True),
                       dict(meta_refresh=None), dict(title=None), dict(x_robots=None)):
            self.assertEqual(plan(scan(canonical=[], **fields)).reviewed, 0)

    def test_meta_refresh(self):
        row = scan(head='<meta http-equiv="refresh" content="0;url=/move">', title="")
        self.assertEqual(plan(row).reviewed, 0)

    def test_intent_last(self):
        p = plan(scan(head='<meta name="robots" content="none">', title=""),
                 scan(ROOT+"a", x_robots=["googlebot: noindex"]))
        self.assertEqual(kinds(p), ["title", "robots"])
        self.assertEqual(p.groups[-1].rows, (1, 2))

    def test_no_false_noindex(self):
        for header in ("otherbot: follow, noindex", "googlebot-news: none", "max-image-preview:none"):
            self.assertFalse(plan(scan(x_robots=[header])).groups)

    def test_untrusted_text_not_ranked_or_echoed(self):
        p = plan(scan(issues=[(3, SECRET)], title=SECRET, canonical=[]), health=site(200))
        self.assertNotIn(SECRET, repr(p))
        self.assertEqual(kinds(p), ["absent"])
        self.assertEqual(p.compared_at, NOW.isoformat())

    def test_sitehealth_conflict(self):
        for health in (site(200), dict(site(404), publisher_evidence=dict(page_status=404, final_url=ROOT))):
            p = plan(scan(code=404), health=health)
            self.assertEqual((p.reviewed, p.conflicts), (0, 1))

    def test_other_url_never_compared(self):
        p = plan(scan(code=404), health=site(200, URL+"other"))
        self.assertEqual((p.reviewed, p.compared_at), (1, ""))

    def test_unknown_status_never_zero(self):
        for status in (None, 0, "404", True):
            self.assertFalse(plan(scan(code=404), health=site(status)).reviewed)

    def test_group_time_span(self):
        old = (NOW-timedelta(hours=4)).isoformat()
        g = plan(scan(code=404), scan(ROOT, 404, scanned=old)).groups[0]
        self.assertEqual((g.first, g.last), (old, NOW.isoformat()))


class PlanWindowTests(unittest.TestCase):
    def test_metrivue_pyw_technical_plan(self):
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
        tab.plan_button.invoke()
        root.update()
        win = tab.plan_window
        for size, popup in (("840x650","550x450"),("1334x678","740x530")):
            root.geometry(size+"+0+0")
            win.geometry(popup+"+0+0")
            for lang in ("tr","en"):
                for theme in ("light","dark"):
                    root.ui_preferences.update(language=lang, theme=theme)
                    root.apply_appearance()
                    root.update()
                    self.assertIn("TEMSİLİ" if lang=="tr" else "SAMPLE", win.heading.cget("text"))
                    self.assertNotIn("pilot.example", win.body.get("1.0","end"))
                    self.assertGreater(win.body.winfo_height(), 70)
                    for button in (tab.plan_button, win.open_button):
                        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        with patch.object(root, "active_profile", return_value=PROFILE) as profile, \
                patch.object(root.tracking_tab, "add_selected") as monitor, \
                patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.app.diagnostic_event") as log:
            tab.reset(PROFILE)
            tab.base = ROOT
            for url in (URL+"2", URL):
                tab.results[url] = scan(url, 404)
                tab.insert(url, tab.results[url])
            tab.plan_button.invoke()
            win = tab.plan_window
            self.assertNotIn(SECRET, win.body.get("1.0", "end"))
            self.assertIn("Monitor", win.body.get("1.0", "end"))
            profile.return_value = dict(PROFILE, name="different")
            win.open_button.invoke()
            self.assertFalse(tab.tree.selection())
            profile.return_value = PROFILE
            tab.plan_button.invoke()
            win = tab.plan_window
            win.number.current(1)
            win.open_button.invoke()
            root.update()
            self.assertEqual(tab.tree.item(tab.tree.selection()[0], "values")[0], URL)
            self.assertTrue(tab.diagnosis_window.winfo_exists())
            monitor.assert_not_called()
            ai.assert_not_called()
            self.assertNotIn(SECRET, repr(log.mock_calls))
