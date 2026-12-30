import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import url_list
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate, walk
from analytics_tool.technical import Crawl
from analytics_tool.technical_ui import TechnicalTab, UrlListWindow, _scan_outcome

HOST = "https://pilot.example"


class UrlListTests(unittest.TestCase):
    def test_txt_normalization_scope_dedup_and_rejected_rows(self):
        text = (
            "\ufeff\n"
            " HTTPS://PILOT.Example/Path?x=1#frag \n"
            "https://pilot.example/Path?x=1\n"
            "/path\n"
            "ftp://pilot.example/a\n"
            "https://u:p@pilot.example/a\n"
            "https://other.example/a\n"
            "https://pilot.example:8443/a\n"
            "https://pilot.example/a b\n"
            "https://pilot.example\n"
        )
        result = url_list.parse_text(text, "list.txt", HOST + "/")
        self.assertEqual([item["url"] for item in result["valid"]],
                         [HOST + "/Path?x=1", HOST + "/"])
        self.assertEqual([item["line"] for item in result["valid"]], [2, 10])
        reasons = [(item["line"], item["reason"]) for item in result["skipped"]]
        self.assertEqual(reasons, [
            (3, "duplicate"), (4, "scheme"), (5, "scheme"), (6, "credentials"),
            (7, "scope"), (8, "scope"), (9, "whitespace"),
        ])
        self.assertEqual(result["skipped"][0]["first_line"], 2)
        self.assertEqual(result["counts"], {"invalid": 4, "out_of_scope": 2, "duplicate": 1, "limit": 0})

    def test_csv_header_column_no_header_and_limits(self):
        data = (
            "Sayfa,URL\n"
            "A,https://pilot.example/a\n"
            'B,"https://pilot.example/a#frag"\n'
            "C,https://pilot.example/b?m=1\n"
            "D,notaurl\n"
            "E,https://other.example/\n"
        )
        result = url_list.parse_text(data, "pages.csv", HOST + "/")
        self.assertEqual([item["url"] for item in result["valid"]],
                         [HOST + "/a", HOST + "/b?m=1"])
        self.assertEqual([(item["line"], item["reason"]) for item in result["skipped"]],
                         [(3, "duplicate"), (5, "scheme"), (6, "scope")])

        no_header = "Başlık,https://pilot.example/x\nDiğer,notaurl\n"
        result = url_list.parse_text(no_header, "pages.csv", HOST + "/")
        self.assertEqual([item["url"] for item in result["valid"]], [HOST + "/x"])
        self.assertEqual(result["skipped"][0]["reason"], "scheme")

        limited = url_list.parse_text(
            "\n".join(f"{HOST}/{i}" for i in range(5)), "list.txt", HOST + "/", max_selected=2
        )
        self.assertEqual([item["url"] for item in limited["valid"]], [HOST + "/0", HOST + "/1"])
        self.assertEqual(limited["counts"]["limit"], 3)

        with patch.object(url_list, "MAX_LIST_ROWS", 2):
            capped = url_list.parse_text(f"{HOST}/a\n{HOST}/b\n{HOST}/c\n", "list.txt", HOST + "/")
        self.assertTrue(capped["row_limit"])
        self.assertEqual([item["url"] for item in capped["valid"]], [HOST + "/a", HOST + "/b"])

    def test_csv_parse_errors_become_safe_list_read_errors(self):
        overlong = "A," + ("a" * 140000) + "\n"
        with self.assertRaises(url_list.ListReadError) as raised:
            url_list.parse_text(overlong, "pages.csv", HOST + "/")
        self.assertEqual(raised.exception.code, "format")
        with self.assertRaises(url_list.ListReadError) as raised:
            url_list.parse_text('A,"https://pilot.example/a\n', "pages.csv", HOST + "/")
        self.assertEqual(raised.exception.code, "format")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.csv"
            path.write_text(overlong, encoding="utf-8")
            with self.assertRaises(url_list.ListReadError) as raised:
                url_list.read_list_file(path, HOST + "/")
            self.assertEqual(raised.exception.code, "format")

    def test_file_read_limits_encoding_and_profile_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "list.txt"
            path.write_bytes(b"\xef\xbb\xbf" + f"{HOST}/a\n{HOST}/a\n".encode("utf-8"))
            result = url_list.read_list_file(path, "https://pilot.example/")
            self.assertEqual([item["url"] for item in result["valid"]], [HOST + "/a"])
            self.assertEqual(result["counts"]["duplicate"], 1)

            path.write_text(f"{HOST}/a\nhttps://other.example/a\n", encoding="utf-8")
            scoped = url_list.read_list_file(path, "https://other.example/")
            self.assertEqual([item["url"] for item in scoped["valid"]], ["https://other.example/a"])
            self.assertEqual(scoped["counts"]["out_of_scope"], 1)

            with patch.object(url_list, "MAX_LIST_BYTES", 10):
                with self.assertRaises(url_list.ListReadError) as raised:
                    url_list.read_list_file(path, HOST + "/")
                self.assertEqual(raised.exception.code, "size")

            path.write_bytes(b"\xff\xfe\x00bad")
            with self.assertRaises(url_list.ListReadError) as raised:
                url_list.read_list_file(path, HOST + "/")
            self.assertEqual(raised.exception.code, "encoding")


class PauseResumeTests(unittest.TestCase):
    def test_wait_if_paused_blocks_without_busy_looping_and_cancels_promptly(self):
        class StrictPause:
            def __init__(self):
                self.event = threading.Event()
                self.wait_calls = 0

            def is_set(self):
                return self.event.is_set()

            def wait(self, timeout=None):
                self.wait_calls += 1
                return self.event.wait(timeout)

            def set(self):
                self.event.set()

            def clear(self):
                self.event.clear()

        pause, stop = StrictPause(), threading.Event()
        seen = []
        crawl = Crawl(HOST, delay=0, stop=stop, pause=pause,
                      transport=lambda url: seen.append(url) or (200, {}, b""))
        pause.set()
        result = []
        worker = threading.Thread(target=lambda: result.append(crawl.raw(HOST + "/a")))
        worker.start()
        time.sleep(0.2)
        self.assertTrue(worker.is_alive())
        self.assertEqual(pause.wait_calls, 0)
        self.assertEqual(seen, [])
        started = time.monotonic()
        stop.set()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertEqual(seen, [])
        self.assertEqual(result[0][3], "İptal")

        pause, stop = StrictPause(), threading.Event()
        seen = []
        crawl = Crawl(HOST, delay=0, stop=stop, pause=pause,
                      transport=lambda url: seen.append(url) or (200, {}, b""))
        pause.set()
        result = []
        worker = threading.Thread(target=lambda: result.append(crawl.raw(HOST + "/a")))
        worker.start()
        time.sleep(0.15)
        self.assertTrue(worker.is_alive())
        self.assertEqual(seen, [])
        pause.clear()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(pause.wait_calls, 0)
        self.assertEqual(seen, [HOST + "/a"])
        self.assertEqual(result[0][0], 200)

    def test_scan_outcome_marks_last_url_budget_exhaustion_partial(self):
        message = type("Header", (), {
            "get": lambda self, key, default="": "text/html" if key == "Content-Type" else default,
            "get_content_charset": lambda self: "utf-8",
        })()
        data = {
            HOST + "/robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            HOST + "/": (200, message, b'<html><title>Home</title><body><a href="/b">B</a></body></html>'),
            HOST + "/b": (200, message, b'<html><title>B</title><body>B</body></html>'),
        }
        crawl = Crawl(HOST + "/", budget=2, delay=0, transport=data.__getitem__)
        row = crawl.audit(HOST + "/")
        self.assertIn((HOST + "/b", None, "İptal/istek sınırı"), row["links"])
        self.assertEqual(_scan_outcome([row], 1, False), "partial")

        complete = {"url": HOST + "/", "status": 200, "error": "", "links": []}
        self.assertEqual(_scan_outcome([complete], 1, False), "complete")
        self.assertEqual(_scan_outcome([{"url": HOST + "/", "status": None, "error": "İstek sınırı", "links": []}],
                                       1, False), "partial")
        self.assertEqual(_scan_outcome([complete], 2, False), "partial")
        self.assertEqual(_scan_outcome([complete], 1, True), "cancelled")

    def test_redirect_budget_denial_is_partial_not_broken_or_complete(self):
        from email.message import Message
        header = Message()
        header["Content-Type"] = "text/html; charset=utf-8"
        responses = {
            HOST + "/robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            HOST + "/": (200, header, b'<html><title>Home</title><h1>Home</h1><a href="/go">Go</a></html>'),
            HOST + "/go": (302, {"Location": "/end"}, b""),
            HOST + "/end": (200, header, b"<h1>End</h1>"),
        }
        for budget, expected in ((3, "partial"), (4, "complete")):
            crawl = Crawl(HOST, budget=budget, delay=0, transport=responses.__getitem__)
            row = crawl.audit(HOST + "/")
            self.assertEqual(crawl.calls, budget)
            self.assertEqual(crawl.budget_limited, expected == "partial")
            self.assertEqual(_scan_outcome([row], 1, False), expected)
            if expected == "partial":
                self.assertIn((HOST + "/go", None, "İstek sınırı"), row["links"])
            self.assertFalse(any("Kırık bağlantı" in message for _, message in row["issues"]))
        self.assertEqual(_scan_outcome([{"links": [(HOST + "/go", None, "İptal")]}], 1, False),
                         "cancelled")

    def test_robots_redirect_budget_denial_is_partial_and_does_not_fetch_page(self):
        seen = []

        def transport(url):
            seen.append(url)
            return 302, {"Location": "/robots-final.txt"}, b""

        crawl = Crawl(HOST, budget=1, delay=0, transport=transport)
        row = crawl.audit(HOST + "/")
        self.assertEqual(seen, [HOST + "/robots.txt"])
        self.assertIsNone(row["status"])
        self.assertEqual(row["error"], "İstek sınırı")
        self.assertTrue(crawl.budget_limited)
        self.assertEqual(_scan_outcome([row], 1, False), "partial")

    def test_pause_finishes_active_request_then_blocks_new_network_and_resumes(self):
        pause, stop = threading.Event(), threading.Event()
        started, release = threading.Event(), threading.Event()
        seen = []

        def transport(url):
            seen.append(url)
            if url == HOST + "/a":
                started.set()
                release.wait(2)
            return 200, {}, b"ok"

        crawl = Crawl(HOST, delay=0, stop=stop, pause=pause, transport=transport)
        results = []
        first = threading.Thread(target=lambda: results.append(crawl.raw(HOST + "/a")))
        first.start()
        self.assertTrue(started.wait(2))
        pause.set()
        release.set()
        first.join(2)
        self.assertFalse(first.is_alive())
        self.assertEqual(results[0][0], 200)
        self.assertEqual(seen, [HOST + "/a"])

        second = threading.Thread(target=lambda: results.append(crawl.raw(HOST + "/b")))
        second.start()
        time.sleep(0.15)
        self.assertTrue(second.is_alive())
        self.assertEqual(seen, [HOST + "/a"])

        pause.clear()
        second.join(2)
        self.assertFalse(second.is_alive())
        self.assertEqual(seen, [HOST + "/a", HOST + "/b"])
        self.assertEqual(results[1][0], 200)

    def test_cancel_while_paused_returns_without_starting_request(self):
        pause, stop = threading.Event(), threading.Event()
        seen = []
        crawl = Crawl(HOST, delay=0, stop=stop, pause=pause, transport=lambda url: seen.append(url) or (200, {}, b""))
        pause.set()
        result = []
        worker = threading.Thread(target=lambda: result.append(crawl.raw(HOST + "/a")))
        worker.start()
        time.sleep(0.1)
        self.assertTrue(worker.is_alive())
        stop.set()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(seen, [])
        self.assertEqual(result[0][3], "İptal")

    def test_audit_pause_between_requests_continues_without_restart(self):
        pause, stop = threading.Event(), threading.Event()
        seen = []
        host = HOST
        message = type("Header", (), {"get": lambda self, key, default="": "text/html" if key == "Content-Type" else default,
                                      "get_content_charset": lambda self: "utf-8"})()
        table = {
            host + "/robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            host + "/": (200, message, b'<html><title>Home</title><body><a href="/b">B</a></body></html>'),
            host + "/b": (200, message, b'<html><title>B</title><body>B</body></html>'),
        }

        def transport(url):
            seen.append(url)
            return table[url]

        def on_request(calls):
            if calls == 2:
                pause.set()

        crawl = Crawl(host + "/", delay=0, stop=stop, pause=pause, transport=transport, on_request=on_request)
        rows = []
        worker = threading.Thread(target=lambda: rows.append(crawl.audit(host + "/")))
        worker.start()
        deadline = time.time() + 2
        while len(seen) < 2 and time.time() < deadline:
            time.sleep(0.01)
        time.sleep(0.1)
        self.assertTrue(worker.is_alive())
        self.assertEqual(seen, [host + "/robots.txt", host + "/"])
        pause.clear()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(seen, [host + "/robots.txt", host + "/", host + "/b"])
        self.assertEqual(rows[0]["status"], 200)
        self.assertEqual(len(rows), 1)


class UrlListUiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.busy = False
        self.app._set_busy = lambda busy: setattr(self.app, "busy", busy)
        self.app.active_profile = lambda: None
        self.app.page_tab = MagicMock(sample=True, loaded_caption="", rows=[], currency=None)
        self.app.ui_preferences = {"theme": "light", "language": "tr"}
        self.app.palette = PALETTES["light"]
        self.app.tr = lambda text: translate(text, self.app.ui_preferences["language"])
        self.app.overview_tab = MagicMock()
        self.tab = TechnicalTab(self.app, self.app)
        self.tab.pack(fill="both", expand=True)

    def _analysis(self, text, scope=HOST + "/"):
        return url_list.parse_text(text, "list.txt", scope)

    def test_import_dialog_scope_selection_tr_en_themes_and_two_sizes(self):
        analysis = self._analysis(
            f"{HOST}/a\n{HOST}/b?m=1\n{HOST}/a#x\nhttps://other.example/a\nnotaurl\n"
        )
        self.tab.url.set(HOST + "/")
        window = UrlListWindow(self.app, self.tab, analysis, HOST + "/", parent=self.app)
        self.addCleanup(lambda: window.winfo_exists() and window.destroy())
        self.assertEqual(len(window.tree.get_children()), 2)
        self.assertEqual(len(window.tree.selection()), 2)
        self.tab.update_idletasks()
        self.tab.update()
        for width, height in ((900, 600), (700, 430)):
            window.geometry(f"{width}x{height}+0+0")
            for theme, lang in (("light", "tr"), ("dark", "en")):
                self.app.ui_preferences.update(theme=theme, language=lang)
                self.app.palette = PALETTES[theme]
                apply_palette(window, theme)
                localize(window, lang)
                window.update_idletasks()
                window.update()
                self.assertEqual(ttk.Style(window).theme_use(), "Metrivue_" + theme)
                for widget in walk(window):
                    if widget.winfo_ismapped() and isinstance(widget, ttk.Button):
                        right = widget.winfo_rootx() - window.winfo_rootx() + widget.winfo_width()
                        self.assertLessEqual(right, window.winfo_width(), (width, height, theme, lang, str(widget)))
                if lang == "en":
                    self.assertEqual(window.title(), "Import URL list")
                    self.assertEqual(window.tree.heading("Satır", "text"), "Line")
                    self.assertEqual(window.import_button.cget("text"), "Import selected")
                    self.assertIn("notaurl", window.skipped_text.get("1.0", "end"))
                    self.assertIn("Outside profile scope", window.skipped_text.get("1.0", "end"))
                else:
                    self.assertIn("Yalnızca http/https desteklenir", window.skipped_text.get("1.0", "end"))

        self.app.ui_preferences["language"] = "tr"
        localize(window, "tr")
        window.clear_selection()
        with patch("analytics_tool.technical_ui.messagebox.showinfo") as info:
            window.import_selected()
        info.assert_called_once()
        self.assertEqual(self.tab.tree.get_children(), ())
        window.tree.selection_set(window.tree.get_children()[1])
        window.import_selected()
        self.assertFalse(window.winfo_exists())
        self.assertEqual(self.tab.base, HOST + "/")
        self.assertEqual([self.tab.tree.item(i, "values")[0] for i in self.tab.tree.get_children()],
                         [HOST + "/b?m=1"])
        self.assertIn("1 URL içe aktarıldı", self.tab.status.get())
        self.assertIsNone(self.tab.import_window)

        # A profile out of scope rejects the import and leaves the list unchanged.
        self.app.active_profile = lambda: {"url": "https://other.example/"}
        before = list(self.tab.tree.get_children())
        self.assertIsNone(self.tab.commit_import(HOST + "/", [HOST + "/c"]))
        self.assertEqual(list(self.tab.tree.get_children()), before)
        self.assertIn("profilin hostunda", self.tab.status.get())

    def test_import_dialog_selective_import_and_profile_reset(self):
        self.app.active_profile = lambda: {"url": HOST + "/blog"}
        self.tab.url.set(HOST + "/blog")
        analysis = self._analysis(f"{HOST}/blog/a\n{HOST}/blog/b\n{HOST}/c\nhttps://other.example/x\n",
                                  scope=HOST + "/blog")
        self.assertEqual([entry["url"] for entry in analysis["valid"]],
                         [HOST + "/blog/a", HOST + "/blog/b", HOST + "/c"])
        self.assertEqual(analysis["counts"]["out_of_scope"], 1)
        self.tab.reset(self.app.active_profile())
        # Simulate an existing result from the old profile which must be cleared on a new base.
        self.tab.base = HOST + "/old"
        self.tab.results = {"old": {"url": HOST + "/old"}}
        added, already = self.tab.commit_import(HOST + "/blog", [HOST + "/blog/a", HOST + "/blog/a"])
        self.assertEqual((added, already), (1, 1))
        self.assertEqual(list(self.tab.results), [])
        self.assertEqual(self.tab.base, HOST + "/blog")
        self.assertEqual([self.tab.tree.item(i, "values")[0] for i in self.tab.tree.get_children()],
                         [HOST + "/blog/a"])

    def test_open_import_reads_file_and_reports_encoding_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "list.txt"
            path.write_text(f"{HOST}/a\nhttps://other.example/a\nnotaurl\n", encoding="utf-8")
            self.tab.url.set(HOST + "/")
            with patch("analytics_tool.technical_ui.filedialog.askopenfilename", return_value=str(path)):
                self.tab.open_import()
            window = self.tab.import_window
            self.assertIsNotNone(window)
            self.assertEqual(len(window.tree.get_children()), 1)
            self.assertIn("notaurl", window.skipped_text.get("1.0", "end"))
            window.close()
            self.assertIsNone(self.tab.import_window)

            bad = Path(folder) / "bad.txt"
            bad.write_bytes(b"\xff\xfe\x00bad")
            with patch("analytics_tool.technical_ui.filedialog.askopenfilename", return_value=str(bad)), \
                    patch("analytics_tool.technical_ui.messagebox.showerror") as error_mock:
                self.tab.open_import()
            error_mock.assert_called_once()
            self.assertIn("UTF-8", self.tab.status.get())
            self.assertIsNone(self.tab.import_window)

            bad_csv = Path(folder) / "bad.csv"
            bad_csv.write_text("A," + ("a" * 140000) + "\n", encoding="utf-8")
            with patch("analytics_tool.technical_ui.filedialog.askopenfilename", return_value=str(bad_csv)), \
                    patch("analytics_tool.technical_ui.messagebox.showerror") as error_mock:
                self.tab.open_import()
            error_mock.assert_called_once()
            self.assertIn("CSV biçimi geçersiz", self.tab.status.get())
            self.assertEqual(translate("CSV biçimi geçersiz veya alan çok uzun.", "en"),
                             "CSV format is invalid or a field is too long.")
            self.assertIsNone(self.tab.import_window)

    def test_pause_toggle_and_complete_partial_cancelled_status(self):
        self.tab.url.set(HOST + "/")
        self.tab.base = HOST + "/"
        self.tab.sample = False
        self.tab._job_label = "Teknik tarama sürüyor..."
        for url in (HOST + "/a", HOST + "/b"):
            self.tab.insert(url)
        self.app.busy = True
        self.tab._worker = SimpleNamespace(is_alive=lambda: True)
        self.tab.toggle_pause()
        self.assertTrue(self.tab.pause.is_set())
        self.assertIn("Duraklatıldı", self.tab.status.get())
        self.assertEqual(self.tab.pause_text.get(), "Devam et")
        self.tab.show_progress(1, 2, 3, 100)
        self.assertIn("Duraklatıldı", self.tab.status.get())
        self.tab.toggle_pause()
        self.assertFalse(self.tab.pause.is_set())
        self.assertEqual(self.tab.pause_text.get(), "Duraklat")
        self.assertIn("Teknik", self.tab.status.get())
        self.tab._worker = SimpleNamespace(is_alive=lambda: False)
        self.tab.pause.set()
        self.tab.toggle_pause()
        self.assertFalse(self.tab.pause.is_set())
        self.assertIn("yeniden başlatmanız gerekiyor", self.tab.status.get())

        self.app.busy = False
        self.tab.busy(False)
        self.tab.messages.put(("rows", [], 2, 4, "cancelled"))
        self.tab.poll()
        self.assertIn("İptal edildi; sonuçlar kısmi.", self.tab.status.get())
        self.tab.messages.put(("rows", [], 2, 4, "partial"))
        self.tab.poll()
        self.assertIn("Kısmi tarama; taranmayanlar bekliyor.", self.tab.status.get())
        row = {"url": HOST + "/a", "status": 200, "issues": [], "links": [], "scanned": "2026-12-26T00:00:00+00:00"}
        self.tab.messages.put(("rows", [row], 1, 3, "complete"))
        self.tab.poll()
        self.assertIn("Tamamlandı.", self.tab.status.get())


if __name__ == "__main__":
    unittest.main()
