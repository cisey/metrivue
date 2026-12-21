"""Focused tests for the pilot delivery, with no external services."""
import tempfile
import unittest
from pathlib import Path
from email.message import Message

from analytics_tool.traffic_loss import (
    compare_pages, load_comparison, read_pages, validate_periods, top_loss,
    technical_text, remember_scan, inspect_url, sample_scan, NO_HISTORY,
    SAMPLE_PREV, SAMPLE_CUR, SAMPLE_DATES, SAMPLE_PROPERTY,
)


class TrafficPilotTests(unittest.TestCase):
    def test_periods_and_sample_pair(self):
        rows = load_comparison(SAMPLE_PREV, SAMPLE_CUR, SAMPLE_PROPERTY, SAMPLE_DATES)
        self.assertEqual(top_loss(rows), ("https://pilot.example/rehber", 1200, 700, -500))
        self.assertEqual(rows[1], ("https://pilot.example/kelimeler", 100, 0, -100))
        self.assertEqual(len(rows), 6)
        for invalid in (("2026-11-01","2026-11-07","2026-11-07","2026-11-13"),
                        ("2026-11-01","2026-11-07","2026-11-08","2026-11-13")):
            with self.assertRaises(ValueError):
                validate_periods(*invalid)

    def test_missing_zero_exact_urls(self):
        old = {"https://example.com/a": 10, "https://example.com/zero": 12,
               "https://example.com/a?q=1": 5, "https://www.example.com/a": 3}
        new = {"https://example.com/zero": 0, "https://example.com/a?q=2": 1,
               "https://example.com/blank": None}
        rows = compare_pages(old, new)
        self.assertEqual(rows[0], ("https://example.com/zero", 12, 0, -12))
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r[3] is None for r in rows[1:]))

    def test_property_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "pages.csv"
            p.write_text("Sayfa;Tıklamalar\nhttps://www.example.com/a;0\n", encoding="utf-8-sig")
            self.assertEqual(read_pages(p, "sc-domain:example.com"), {"https://www.example.com/a": 0})
            with self.assertRaises(ValueError):
                read_pages(p, "https://example.com/")
            p.write_text("Top pages,Clicks\nhttps://example.com/a,1\nhttps://example.com/a,2\n")
            with self.assertRaises(ValueError):
                read_pages(p, "sc-domain:example.com")

    def test_history_missing_and_exact_timeline(self):
        url = "https://pilot.example/rehber"
        previous = sample_scan(url)
        self.assertIn(NO_HISTORY, technical_text(previous, sample=True))
        self.assertIn("canlı tarama yapılmadı", technical_text(previous, sample=True))
        current = dict(previous, scanned_at="2026-11-16T10:00:00+00:00", robots=(), x_robots=())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.sqlite3"
            self.assertIsNone(remember_scan(path, previous))
            earlier = remember_scan(path, current)
            self.assertEqual(earlier["scanned_at"], previous["scanned_at"])
            text = technical_text(current, earlier)
            self.assertIn("robots: noindex → Tespit edilmedi", text)
            self.assertIn("kesin neden değildir", text)
            distinct = dict(current, url=url+"?lang=en")
            self.assertIsNone(remember_scan(path, distinct))

    def test_http_indexing_signals(self):
        headers = Message()
        headers["X-Robots-Tag"] = "noindex"
        r = inspect_url("https://pilot.example/a", fetcher=lambda _: {
            "html": '<meta name="googlebot" content="noindex"><link rel="canonical" href="/a">',
            "final": "https://pilot.example/b", "status": 200, "hdr": headers,
        })
        self.assertEqual(r["status"], 200)
        self.assertEqual(r["robots"], ("googlebot: noindex",))
        self.assertEqual(r["x_robots"], ("noindex",))
        self.assertEqual(r["canonical"], ("/a",))
        self.assertEqual(r["final_url"], "https://pilot.example/b")
