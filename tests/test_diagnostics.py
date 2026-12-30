"""Targeted offline tests for private rotating logs and windowed stream handling."""
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import metrivue
from analytics_tool import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def tearDown(self):
        for handler in diagnostics.LOG.handlers[:]:
            if isinstance(handler, logging.handlers.RotatingFileHandler):
                diagnostics.LOG.removeHandler(handler)
                handler.close()

    def test_safe_diagnostics(self):
        with tempfile.TemporaryDirectory() as folder:
            path = diagnostics.start_log(folder)
            try:
                raise ValueError("SECRET_TOKEN account@example.test https://example.test/private")
            except ValueError as exc:
                diagnostics.failure("test.failure", exc)
            diagnostics.event("test.ok")
            content = path.read_text(encoding="utf-8")
            self.assertIn("test.failure ValueError", content)
            self.assertIn("test.ok", content)
            self.assertIn("test_diagnostics.py", content)
            for private in ("SECRET_TOKEN", "account@example.test", "https://example.test/private", folder):
                self.assertNotIn(private, content)
            handler = next(h for h in diagnostics.LOG.handlers if isinstance(h, logging.handlers.RotatingFileHandler))
            self.assertEqual((handler.maxBytes, handler.backupCount), (256 * 1024, 2))
            self.tearDown()

    def test_unwritable_directory_does_not_block_application(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "file"
            path.write_text("not a directory")
            self.assertIsNone(diagnostics.start_log(path))

    def test_no_console_does_not_log_private_output(self):
        import sys
        def launch(argv):
            assert sys.stdout is not None and sys.stderr is not None
            print("private oauth URL")
            return 0
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(diagnostics, "start_log", side_effect=lambda: original(folder)), \
                 patch.object(metrivue, "_main", side_effect=launch), \
                 patch.object(sys, "stdout", None), patch.object(sys, "stderr", None):
                self.assertEqual(metrivue.main(["metrivue"]), 0)
                self.assertIsNone(sys.stdout)
                self.assertIsNone(sys.stderr)
            content = (Path(folder) / "diagnostics/metrivue.log").read_text()
            self.assertIn("app.start", content)
            self.assertIn("app.exit", content)
            self.assertNotIn("private oauth URL", content)
            self.tearDown()

original = diagnostics.start_log
if __name__ == "__main__":
    unittest.main()
