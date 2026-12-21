import gzip
import io
import unittest
from email.message import Message
from unittest.mock import MagicMock, Mock, patch
from urllib.request import Request

import SiteHealth
from analytics_tool.config import GA_REPORTS, SC_REPORTS, AD_REPORTS
from analytics_tool.integration import combined_markdown, scan_snapshot, sc_row_url
from analytics_tool.app import App


class BridgeTests(unittest.TestCase):
    def test_report_inventory(self):
        self.assertEqual((len(GA_REPORTS), len(SC_REPORTS), len(AD_REPORTS)), (19, 7, 6))

    def test_sc_row_url(self):
        self.assertEqual(sc_row_url("SC · Sorgu + sayfa", [("Sorgu", "text"), ("Sayfa", "text")],
                                    ["query", "https://example.com/a?key=1"]),
                         "https://example.com/a?key=1")

    def test_no_guessed_ga_host(self):
        self.assertIsNone(sc_row_url("GA · Sayfalar", [("Sayfa", "text")], ["/page"]))

    def test_invalid_sc_url(self):
        for url in ("//example.com", "file:///etc/passwd", "https://user:pass@example.com"):
            self.assertIsNone(sc_row_url("SC · Sayfalar", [("Sayfa", "text")], [url]))

    def test_snapshot_is_independent_and_labels_scope(self):
        findings = [("warn", "example\n# injected header")]
        snapshot = scan_snapshot("https://example.com", "auto", findings)
        findings.clear()
        text = combined_markdown({}, [], {"s": "2026-01-01", "e": "2026-01-08"}, snapshot)
        self.assertIn("https://example.com", text)
        self.assertIn("Denetim zamanı (UTC)", text)
        self.assertIn("otomatik eşleştirilmedi", text)
        self.assertIn("    [warn] example # injected header", text)


class SafetyTests(unittest.TestCase):
    def test_reject_non_http_and_credentials(self):
        for url in ("ftp://example.com", "file:///etc/passwd", "https://user@example.com", "https://", "https://example.com:99999"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                SiteHealth.validate_http_url(url)

    def test_redirect_rejects_ftp(self):
        handler = SiteHealth.HttpOnlyRedirect()
        with self.assertRaises(ValueError):
            handler.redirect_request(Request("https://example.com"), None, 302, "Moved", {}, "ftp://example.com")

    def response(self, body, encoding=None):
        response = Mock()
        response.read.side_effect = io.BytesIO(body).read
        response.geturl.return_value = "https://example.com/"
        response.headers = Message()
        if encoding:
            response.headers["Content-Encoding"] = encoding
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        return opener

    def test_large_response_rejected(self):
        with patch.object(SiteHealth, "MAX_RESPONSE_BYTES", 64), patch.object(
            SiteHealth.urllib.request, "build_opener", return_value=self.response(b"x" * 65)
        ), self.assertRaisesRegex(ValueError, "size limit"):
            SiteHealth.fetch("https://example.com")

    def test_gzip_expansion_rejected(self):
        raw = gzip.compress(b"x" * 4096)
        with patch.object(SiteHealth, "MAX_RESPONSE_BYTES", 128), patch.object(
            SiteHealth.urllib.request, "build_opener", return_value=self.response(raw, "gzip")
        ), self.assertRaisesRegex(ValueError, "Decompressed"):
            SiteHealth.fetch("https://example.com")

    def test_valid_gzip(self):
        with patch.object(SiteHealth.urllib.request, "build_opener",
                          return_value=self.response(gzip.compress(b"hello"), "gzip")):
            self.assertEqual(SiteHealth.fetch("https://example.com")["html"], "hello")


class ConnectionTests(unittest.TestCase):
    def test_fetch_blocked_before_connection(self):
        app = Mock(busy=False, connected=False)
        App.on_fetch(app)
        app.props.get.assert_not_called()

    def test_connection_failure_allows_retry(self):
        app = Mock()
        with patch("analytics_tool.app.messagebox.showerror"):
            App.handle(app, ("fatal", "offline"))
        self.assertFalse(app.connected)
        app._set_busy.assert_called_once_with(False)
