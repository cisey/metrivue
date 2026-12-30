"""Targeted Claude findings, including a real Tk smoke test when a display exists."""
import datetime as dt
import json
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch
from decimal import Decimal

from analytics_tool.appearance import apply_palette
from analytics_tool.formatting import compose, delta, sc_safe_range
from analytics_tool.google_api import GoogleClient, get_creds
from analytics_tool.site_profiles import ProfileStore, make_profile
from analytics_tool.tracking import History, identity, settings, baseline, demo, comparable_changes
from analytics_tool.traffic_loss import read_pages
from analytics_tool.exporters import export_table_csv


class PilotFixTests(unittest.TestCase):
    def test_ttk_entry_is_not_classic_widget(self):
        # Actual Python inheritance, without requiring a window server.
        root = object.__new__(tk.Tk)
        entry = object.__new__(ttk.Entry)
        combo = object.__new__(ttk.Combobox)
        for w in (root, entry, combo):
            w.configure = Mock()
            w.winfo_children = Mock(return_value=[])
        root.option_add = Mock()
        root.winfo_children.return_value = [entry, combo]
        with (patch("analytics_tool.appearance.ttk.Style") as style,
              patch("analytics_tool.appearance.tkfont.Font") as font):
            style.return_value.theme_names.return_value = ()
            # This fixture deliberately has no Tcl interpreter; mock only
            # the measured font, not the widget classes under test.
            font.return_value.metrics.return_value = 20
            apply_palette(root, "dark")
        entry.configure.assert_not_called()
        combo.configure.assert_not_called()

    def test_real_tk_open_when_display_available(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        root.destroy()
        from analytics_tool.app import App
        with tempfile.TemporaryDirectory() as folder, patch("analytics_tool.app.BASE", folder), patch("analytics_tool.app.load_config", return_value={}):
            app = App()
            try:
                app.update_idletasks()
                app.toggle_theme()
                app.language_var.set("EN (beta)")
                app.switch_language()
                app.update_idletasks()
                self.assertTrue(app.winfo_exists())
            finally:
                app.destroy()

    def test_missing_rows_and_explicit_zero(self):
        rep = {"dims": ["query"]}
        rows = compose(rep, ["Sorgu"], [("Tıklama", "int"), ("Sıra", "pos")],
                       {("new",): [7, 3], ("zero",): [0, 4]}, {("old",): [10, 6], ("zero",): [5, 4]})["rows"]
        by = {r[0]: r for r in rows}
        self.assertEqual(by["old"], ["old", None, None, 10, None])
        self.assertEqual(by["new"], ["new", 7, 3, None, None])
        self.assertEqual(by["zero"][-1], -100)
        self.assertIsNone(delta(None, 10))
        self.assertIsNone(delta(10, None))

    def test_sc_range(self):
        today = dt.date(2026,12,21)
        self.assertEqual(sc_safe_range("Son 7 gün", dt.date(2026,12,14), dt.date(2026,12,20), today),
                         (dt.date(2026,12,11), dt.date(2026,12,17)))
        with self.assertRaises(ValueError):
            sc_safe_range("Özel aralık", today, today, today)
        client = GoogleClient(sc=Mock())
        with self.assertRaises(ValueError):
            client.sc_rows("sc-domain:example.org", {"dims":[]}, dt.date.today(), dt.date.today())
        client.sc.searchanalytics.assert_not_called()

    def test_legacy_profile_edit_and_history(self):
        old = make_profile("Old", "https://pilot.example/", "sc-domain:pilot.example")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"profiles.json"
            path.write_text(json.dumps({"version":1,"active":"Old","profiles":[old]}), encoding="utf-8")
            db = History(Path(folder)/"history.sqlite3")
            db.add(old, demo()[0])
            db.set_plan(old, settings(old,[old["url"]],24,10,.5), True)
            # Create old-format metric row directly to test migration.
            with db.db() as con:
                con.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?)",
                    (identity(old),"GSC CSV · Web",old["url"],"2026-11-01","2026-11-07","tıklama","7","2026-11-08"))
            store = ProfileStore(path)
            store.put(make_profile("New", old["url"], "https://pilot.example/"), previous="Old")
            new = ProfileStore(path).profiles["New"]
            self.assertEqual(identity(old),identity(new))
            self.assertEqual(len(db.observations(new)),1)
            self.assertTrue(db.plan(new)["enabled"])
            self.assertEqual(db.series(new), {})
            store.put(make_profile("New", old["url"], old["sc"]), previous="New")
            self.assertEqual(next(iter(db.series(store.profiles["New"]).values()))[0][2],Decimal(7))

    def test_skip_failed_baseline(self):
        a,b,c = demo()
        result = comparable_changes(baseline([a,c], b), b)
        self.assertTrue(any(kind == "Yeni bulgu" for kind,_ in result))
        self.assertIn(a["scanned"],result[0][1])

    def test_turkish_csv_and_excel_formula(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"in.csv"
            path.write_text("En İyi Sayfalar,Tıklamalar\nhttps://pilot.example/,5\n",encoding="utf-8-sig")
            self.assertEqual(read_pages(path,"sc-domain:pilot.example"),{"https://pilot.example/":5})
            out = Path(folder)/"out.csv"
            export_table_csv({"cols":[("Sorgu","text")],"rows":[["=1+1"]]},out)
            self.assertIn("'=1+1",out.read_text(encoding="utf-8-sig"))

    def test_oauth_callback_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder)/"client_secret.json"
            secret.write_text("{}", encoding="utf-8")
            oauth = MagicMock()
            flow = oauth.InstalledAppFlow.from_client_secrets_file.return_value
            flow.run_local_server.side_effect = AttributeError("no redirect")
            modules = {"google.auth.transport.requests": MagicMock(),
                       "google.oauth2.credentials": MagicMock(),
                       "google_auth_oauthlib.flow": oauth}
            with patch.dict("sys.modules", modules):
                with self.assertRaisesRegex(TimeoutError, "yeniden deneyin"):
                    get_creds(secret, Path(folder)/"token.json")
            flow.run_local_server.assert_called_once_with(port=0, prompt="consent", timeout_seconds=180)
            self.assertFalse((Path(folder)/"token.json").exists())

    def test_no_account_wide_combo(self):
        client = GoogleClient(data=Mock(), ads=Mock())
        report = client.make_combo("properties/1","accounts/pub-123",(dt.date(2026,11,1),dt.date(2026,11,7)))
        self.assertTrue(report["error"])
        client.data.properties.assert_not_called()


if __name__ == "__main__":
    unittest.main()
