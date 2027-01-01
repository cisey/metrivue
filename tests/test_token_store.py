"""Only synthetic tokens, temporary folders and mocked OAuth flows (no account/network)."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from analytics_tool import token_store as store
from analytics_tool.config import SCOPES
from analytics_tool.google_api import forget_local_token, get_creds

INFO = {"token": "synthetic-access-token", "refresh_token": "synthetic-refresh-token",
        "client_id": "synthetic-client-id", "client_secret": "synthetic-client-secret",
        "token_uri": "https://oauth2.googleapis.com/token", "scopes": SCOPES,
        "expiry": "2099-01-01T00:00:00Z"}
RAW = json.dumps(INFO).encode()
NEW = dict(INFO, token="synthetic-renewed-token")


class TokenStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "token.json"
        self.secret = self.root / "client_secret.json"
        self.secret.write_text("{}")
        self.report = self.root / "report.md"
        self.report.write_text("synthetic report")

    def mock_oauth(self, info=INFO, valid=True, expired=False):
        cred = MagicMock()
        cred.valid = valid
        cred.expired = expired
        cred.refresh_token = info["refresh_token"]
        cred.to_json.return_value = json.dumps(info)
        credentials = MagicMock()
        credentials.Credentials.from_authorized_user_info.return_value = cred
        request = MagicMock()
        oauth = MagicMock()
        flow = oauth.InstalledAppFlow.from_client_secrets_file.return_value
        flow.run_local_server.return_value = cred
        modules = {"google.auth.transport.requests": request,
                   "google.oauth2.credentials": credentials,
                   "google_auth_oauthlib.flow": oauth}
        return cred, credentials, flow, modules

    def assert_saved(self, expected):
        info, rewrite = store.load_token(self.path)
        self.assertEqual(info, expected)
        self.assertFalse(rewrite)
        raw = self.path.read_bytes()
        if os.name == "nt":
            self.assertTrue(raw.startswith(store._MAGIC))
            self.assertNotIn(b"synthetic-", raw)
        else:
            self.assertEqual(json.loads(raw), expected)
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(list(self.root.glob(".token-*")), [])
        self.assertEqual(self.report.read_text(), "synthetic report")

    def test_native_roundtrip_and_no_plaintext_on_windows(self):
        self.assertEqual(store.load_token(self.path), (None, False))
        store.save_token(self.path, RAW.decode())
        self.assert_saved(INFO)
        forget_local_token(self.path)
        self.assertFalse(self.path.exists())
        self.assertTrue(self.secret.exists())
        self.assertTrue(self.report.exists())

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_native_windows_ciphertext_corruption_and_unknown_header(self):
        store.save_token(self.path, RAW.decode())
        cipher = self.path.read_bytes()
        for corrupt in (cipher[:-12], b"X" + cipher[1:]):
            self.path.write_bytes(corrupt)
            cred, credentials, flow, modules = self.mock_oauth()
            with patch.dict("sys.modules", modules), self.assertRaises(store.TokenStorageError):
                get_creds(self.secret, self.path)
            self.assertEqual(self.path.read_bytes(), corrupt)
            flow.run_local_server.assert_not_called()
            credentials.Credentials.from_authorized_user_info.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX fallback")
    def test_posix_restricts_legacy_and_refuses_windows_ciphertext(self):
        self.path.write_bytes(RAW)
        self.path.chmod(0o644)
        self.assertEqual(store.load_token(self.path), (INFO, True))
        store.save_token(self.path, RAW.decode())
        self.assert_saved(INFO)
        self.path.write_bytes(store._MAGIC + b"synthetic ciphertext")
        with self.assertRaises(store.TokenStorageError):
            store.load_token(self.path)
        self.assertTrue(self.path.read_bytes().startswith(store._MAGIC))

    def test_valid_legacy_oauth_migration_uses_same_scopes_and_no_relogin(self):
        self.path.write_bytes(RAW)
        if os.name != "nt":
            self.path.chmod(0o644)
        cred, credentials, flow, modules = self.mock_oauth()
        with patch.dict("sys.modules", modules):
            self.assertIs(get_creds(self.secret, self.path), cred)
        credentials.Credentials.from_authorized_user_info.assert_called_once_with(INFO, SCOPES)
        flow.run_local_server.assert_not_called()
        cred.refresh.assert_not_called()
        self.assert_saved(INFO)

    def test_actual_google_credentials_constructor_no_network(self):
        try:
            from google.oauth2.credentials import Credentials
        except ImportError:
            self.skipTest("google-auth not installed")
        self.path.write_bytes(RAW)
        if os.name != "nt":
            self.path.chmod(0o644)
        creds = get_creds(self.secret, self.path)
        self.assertIsInstance(creds, Credentials)
        self.assertEqual(creds.token, INFO["token"])
        self.assertEqual(creds.refresh_token, INFO["refresh_token"])
        self.assertEqual(set(creds.scopes), set(SCOPES))
        self.assertTrue(creds.valid)
        saved, needs_rewrite = store.load_token(self.path)
        self.assertEqual(saved["token"], INFO["token"])
        self.assertEqual(saved["refresh_token"], INFO["refresh_token"])
        self.assertFalse(needs_rewrite)

    def test_refresh_persists_only_updated_token_without_relogin(self):
        store.save_token(self.path, RAW.decode())
        cred, credentials, flow, modules = self.mock_oauth(NEW, False, True)
        with patch.dict("sys.modules", modules):
            self.assertIs(get_creds(self.secret, self.path), cred)
        credentials.Credentials.from_authorized_user_info.assert_called_once_with(INFO, SCOPES)
        cred.refresh.assert_called_once()
        request = modules["google.auth.transport.requests"].Request.return_value
        cred.refresh.call_args.args[0]("synthetic-url")
        request.assert_called_once_with("synthetic-url", timeout=30)
        flow.run_local_server.assert_not_called()
        self.assert_saved(NEW)

    def test_scope_mismatch_and_refresh_failure_relogin(self):
        for bad_scope in (True, False):
            old = dict(INFO, scopes=[SCOPES[0]]) if bad_scope else INFO
            store.save_token(self.path, json.dumps(old))
            cred, credentials, flow, modules = self.mock_oauth(NEW, False, True)
            cred.refresh.side_effect = RuntimeError("synthetic provider failure")
            with patch.dict("sys.modules", modules):
                self.assertIs(get_creds(self.secret, self.path), cred)
            flow.run_local_server.assert_called_once_with(port=0, prompt="consent", timeout_seconds=180)
            if bad_scope:
                credentials.Credentials.from_authorized_user_info.assert_not_called()
                cred.refresh.assert_not_called()
            else:
                cred.refresh.assert_called_once()
            self.assert_saved(NEW)

    def test_new_relogin_and_timeout_preserve_existing_token(self):
        cred, credentials, flow, modules = self.mock_oauth()
        with patch.dict("sys.modules", modules):
            self.assertIs(get_creds(self.secret, self.path), cred)
        self.assert_saved(INFO)
        old = dict(INFO, scopes=[SCOPES[0]])
        store.save_token(self.path, json.dumps(old))
        before = self.path.read_bytes()
        flow.run_local_server.side_effect = TimeoutError("synthetic timeout")
        with patch.dict("sys.modules", modules), self.assertRaises(TimeoutError):
            get_creds(self.secret, self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_dpapi_failure_never_overwrites_plaintext_or_prompts_relogin(self):
        self.path.write_bytes(RAW)
        cred, credentials, flow, modules = self.mock_oauth()
        with patch.object(store, "_windows", return_value=True), \
             patch.object(store, "_dpapi", side_effect=OSError("synthetic failure")), \
             patch.dict("sys.modules", modules), self.assertRaises(store.TokenStorageError) as exc:
            get_creds(self.secret, self.path)
        self.assertNotIn("synthetic", str(exc.exception))
        self.assertEqual(self.path.read_bytes(), RAW)
        self.assertEqual(list(self.root.glob(".token-*")), [])
        flow.run_local_server.assert_not_called()

    def test_failed_replace_after_refresh_preserves_encrypted_or_posix_token(self):
        store.save_token(self.path, RAW.decode())
        before = self.path.read_bytes()
        cred, credentials, flow, modules = self.mock_oauth(NEW, False, True)
        with patch.object(store.os, "replace", side_effect=OSError("synthetic failure")), \
             patch.dict("sys.modules", modules), self.assertRaises(store.TokenStorageError):
            get_creds(self.secret, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".token-*")), [])
        flow.run_local_server.assert_not_called()

    def test_failed_dpapi_new_login_creates_no_plaintext(self):
        cred, credentials, flow, modules = self.mock_oauth()
        with patch.object(store, "_windows", return_value=True), \
             patch.object(store, "_dpapi", side_effect=OSError("synthetic failure")), \
             patch.dict("sys.modules", modules), self.assertRaises(store.TokenStorageError):
            get_creds(self.secret, self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.root.glob(".token-*")), [])


if __name__ == "__main__":
    unittest.main()
