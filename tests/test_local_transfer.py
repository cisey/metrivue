from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analytics_tool.local_transfer import transfer_local_data
from analytics_tool.site_profiles import ProfileStore, make_profile


class LocalTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.old, self.new = root / "old", root / "new"
        self.old.mkdir()
        self.new.mkdir()

    def test_known_data_and_profile_identity_preserved(self):
        store = ProfileStore(self.old / "site_profiles.json")
        store.put(make_profile("Blog", "https://example.com/"), activate=True)
        profile_id = store.profiles["Blog"]["_id"]
        (self.old / "ayarlar.json").write_text('{"excluded_channels":["Direct"]}')
        (self.old / "ui_settings.json").write_text('{"theme":"dark"}')
        for name in ("token.json", "client_secret.json", "Metrivue.exe"):
            (self.old / name).write_text("private")
        out = self.old / "ciktilar"
        (out / "analiz").mkdir(parents=True)
        (out / "analiz" / "report.md").write_text("report")
        (out / "token.json").write_text("private")
        (out / "unknown.json").write_text("unknown")
        (out / "malware.exe").write_text("not a report")
        with closing(sqlite3.connect(out / "tracking.sqlite3")) as con, con:
            con.execute("CREATE TABLE history (name TEXT)")
            con.execute("INSERT INTO history VALUES ('Blog')")
        self.assertEqual(transfer_local_data(self.old, self.new), 5)
        restored = ProfileStore(self.new / "site_profiles.json")
        self.assertEqual(restored.profiles["Blog"]["_id"], profile_id)
        self.assertEqual(restored.active, "Blog")
        with closing(sqlite3.connect(self.new / "ciktilar" / "tracking.sqlite3")) as con, con:
            self.assertEqual(con.execute("SELECT name FROM history").fetchone(), ("Blog",))
        self.assertEqual((self.new / "ciktilar" / "analiz" / "report.md").read_text(), "report")
        for relative in ("token.json", "client_secret.json", "Metrivue.exe", "ciktilar/token.json",
                         "ciktilar/unknown.json", "ciktilar/malware.exe"):
            self.assertFalse((self.new / relative).exists())
            self.assertTrue((self.old / relative).exists())

    def test_refuses_existing_data_without_partial_copy(self):
        (self.old / "ayarlar.json").write_text("{}")
        (self.new / "ui_settings.json").write_text('{"theme":"light"}')
        with self.assertRaises(ValueError):
            transfer_local_data(self.old, self.new)
        self.assertFalse((self.new / "ayarlar.json").exists())
        self.assertEqual(json.loads((self.new / "ui_settings.json").read_text()), {"theme": "light"})

    def test_refuses_active_database_sidecar(self):
        out = self.old / "ciktilar"
        out.mkdir()
        (out / "tracking.sqlite3-wal").touch()
        (self.old / "ayarlar.json").write_text("{}")
        with self.assertRaises(ValueError):
            transfer_local_data(self.old, self.new)
        self.assertFalse(list(self.new.iterdir()))

    def test_rolls_back_failed_copy(self):
        (self.old / "ayarlar.json").write_text("{}")
        (self.old / "ui_settings.json").write_text("{}")
        with patch("analytics_tool.local_transfer.shutil.copyfileobj", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                transfer_local_data(self.old, self.new)
        self.assertFalse(list(self.new.iterdir()))

    def test_refuses_symlink_report(self):
        out = self.old / "ciktilar"
        out.mkdir()
        secret = self.old / "token.json"
        secret.write_text("{}")
        try:
            (out / "report.txt").symlink_to(secret)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            transfer_local_data(self.old, self.new)
        self.assertFalse(list(self.new.iterdir()))

    def test_same_or_nested_folder_refused(self):
        nested = self.old / "new"
        nested.mkdir()
        for target in (self.old, nested):
            with self.assertRaises(ValueError):
                transfer_local_data(self.old, target)
