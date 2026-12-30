"""Synthetic URL candidates and isolated Tk entrypoint."""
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
from analytics_tool.url_privacy import count, describe, Counts

BASE = "https://site.example/page"
MARK = "NOT_FOR_OUTPUT_93741"
PRIVATE = BASE + "?" + MARK + "=a%40site.example#access_token=" + MARK


def one(suffix):
    return count([BASE + suffix])


class Privacy(unittest.TestCase):
    def test_case_and_punctuation(self):
        for name in ("Api-Key", "Access_Token", "session.ID", "PASSWORD"):
            self.assertEqual(one("?" + name + "=x").secrets, 1)

    def test_fragment_router(self):
        self.assertEqual(one("#/sign?user_id=7&token=x"), Counts(1, 1, 1, 1, 0, 0))

    def test_fragment_email(self):
        self.assertEqual(one("#name%2Btag%40example.org").emails, 1)

    def test_slash_leading_values(self):
        for suffix in ("?token=/abc", "?password=/foo", "?token=//abc", "#route?token=/foo",
                       "?next=https://site.example/path?token=/foo", "?token=/", "?token=?x"):
            with self.subTest(suffix=suffix):
                self.assertEqual(one(suffix), Counts(1, 1, 1, 0, 0, 0))

    def test_path_segments_are_not_parameter_names(self):
        for suffix in ("?next=/path/token=foo", "#/route/password=foo", "?token=&path=/a/uid=1",
                       "?utm_source=https://site.example/token=x"):
            self.assertEqual(one(suffix), Counts(1, 0, 0, 0, 0, 0))

    def test_slash_secret_never_echoed(self):
        result = one("#route?token=//" + MARK)
        self.assertEqual(result.secrets, 1)
        for language in ("en", "tr"):
            self.assertNotIn(MARK, repr(result) + describe(result, False, language))

    def test_encoded_key(self):
        self.assertEqual(one("?%74%6fken=abc").secrets, 1)

    def test_double_encoding(self):
        self.assertEqual(one("#%2565mail%253Dhidden").emails, 1)

    def test_nested_target(self):
        self.assertEqual(one("?next=https%3A%2F%2Fx.example%2F%3Fuid%3D42").identifiers, 1)

    def test_email_in_campaign(self):
        self.assertEqual(one("?utm_content=someone%40example.org").emails, 1)

    def test_token_in_value(self):
        self.assertEqual(one("?data=Bearer%20abcdefg").secrets, 1)

    def test_uuid_in_value(self):
        self.assertEqual(one("?ref=12345678-1234-1234-1234-123456789abc").identifiers, 1)

    def test_ordinary_tracking(self):
        self.assertEqual(one("?utm_id=981&utm_medium=email&utm_campaign=token&utm_content=123456789#top").flagged, 0)

    def test_lookalikes(self):
        self.assertEqual(one("?tokenizer=a&mailbox=b&grid=1&userid_hint=2&notoken=3").flagged, 0)

    def test_empty_key_value(self):
        self.assertEqual(one("?token=&user_id=#email").flagged, 0)

    def test_repeated_categories(self):
        self.assertEqual(one("?token=a&token=b&uid=0#email=x&session=c"), Counts(1, 1, 1, 1, 1, 0))

    def test_invalid_base(self):
        for url in (None, "file:///bad", "https://[", "https://name:pass@site.example/a", "https://site.example:99999/"):
            self.assertEqual(count([url]), Counts(1, 0, 0, 0, 0, 1))

    def test_malformed_and_limits(self):
        for text in ("?x=%", "?q=%ff", "#x=%252540", "?x=%00", "?" + "x"*8200):
            self.assertEqual(one(text).incomplete, 1)

    def test_broken_escape_does_not_hide_other_field(self):
        self.assertEqual(one("?bad=%ZZ&password=x"), Counts(1, 1, 1, 0, 0, 1))

    def test_no_raw_output(self):
        c = count([PRIVATE])
        for language in ("en", "tr"):
            text = describe(c, False, language) + repr(c)
            for marker in (MARK, "site.example", "access_token", "%40"):
                self.assertNotIn(marker, text)
        self.assertEqual(c, Counts(1, 1, 1, 0, 1, 0))

    def test_empty_input(self):
        self.assertEqual(count([]), Counts(0, 0, 0, 0, 0, 0))


class PrivacyWindow(unittest.TestCase):
    def test_metrivue_pyw_url_privacy(self):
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
        self.assertIsNone(tab.privacy_window)
        tab.privacy_button.invoke()
        root.update()
        win = tab.privacy_window
        view = next(w for w in walk(win) if isinstance(w, tk.Text))
        self.assertIn("SAMPLE" if root.ui_preferences["language"] == "en" else "TEMSİLİ", view.get("1.0", "end"))
        win.destroy()
        with tempfile.TemporaryDirectory() as folder:
            for var, clicks in zip(tab.paths, (5, 4)):
                path = Path(folder) / f"{clicks}.csv"
                path.write_text(f"Page,Clicks\n{PRIVATE},{clicks}\n", encoding="utf8")
                var.set(str(path))
            tab.property.set("sc-domain:site.example")
            tab.confirmed.set(True)
            tab.compare_button.invoke()
            root.update()
            self.assertFalse(tab.sample)
            self.assertEqual(tab.rows, [(PRIVATE, 5, 4, -1)])
        with patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.ai_brief.save") as save, \
                patch("analytics_tool.diagnostics.event") as log, patch("analytics_tool.diagnostics.failure") as error, \
                patch("analytics_tool.exporters.export_table_csv") as csv, \
                patch("analytics_tool.exporters.export_markdown_report") as md:
            tab.privacy_button.invoke()
            root.update()
            win = tab.privacy_window
            view = next(w for w in walk(win) if isinstance(w, tk.Text))
            close = next(w for w in walk(win) if isinstance(w, ttk.Button))
            for size in ("840x650", "1334x678"):
                root.geometry(size + "+0+0")
                win.geometry("380x310" if size.startswith("840") else "550x480")
                for language in ("tr", "en"):
                    for theme in ("light", "dark"):
                        root.ui_preferences.update(language=language, theme=theme)
                        root.apply_appearance()
                        root.update()
                        for button in (close, tab.privacy_button, tab.query_button):
                            self.assertTrue(button.winfo_ismapped())
                            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
                        text = view.get("1.0", "end")
                        self.assertIn("Loaded traffic" if language == "en" else "Yüklenen trafik", text)
                        self.assertIn("1 / 1", text)
                        self.assertEqual(str(view.cget("state")), "disabled")
                        for needle in (MARK, "site.example", "access_token"):
                            self.assertNotIn(needle, win.title() + text + close.cget("text"))
            for sink in (ai, save, log, error, csv, md):
                sink.assert_not_called()
        self.assertEqual(tab.rows, [(PRIVATE, 5, 4, -1)])
        tab.confirmed.set(False)
        self.assertFalse(win.winfo_exists())
