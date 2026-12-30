import tempfile
import threading
import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path

from analytics_tool.tracking import History, settings, changes, technical_points, demo, run_scan
from analytics_tool.site_profiles import make_profile

PROFILE = make_profile("Pilot", "https://pilot.example/", "sc-domain:pilot.example",
                       ad_account="accounts/pub-123", ad_domain="pilot.example")
NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = History(Path(self.tmp.name) / "tracking.sqlite3")

    def test_plan_claim_persists_no_repeat_no_cross_profile(self):
        config = settings(PROFILE, [PROFILE["url"]], 24, 8, .5)
        self.db.set_plan(PROFILE, config, True, NOW)
        other = dict(PROFILE, name="Other")
        self.assertIsNone(self.db.claim([PROFILE], NOW))
        self.assertIsNone(self.db.claim([other], NOW + timedelta(days=4)))
        self.assertEqual(self.db.claim([PROFILE], NOW + timedelta(days=4)), (PROFILE, config))
        db2 = History(self.db.path)
        self.assertIsNone(db2.claim([PROFILE], NOW + timedelta(days=4)))
        self.assertIsNotNone(db2.claim([PROFILE], NOW + timedelta(days=5)))
        db2.disable(PROFILE)
        self.assertIsNone(db2.claim([PROFILE], NOW + timedelta(days=30)))

    def test_scope_and_observation_isolation(self):
        with self.assertRaises(ValueError):
            settings(PROFILE, ["https://other.example/"], 24, 8, .5)
        with self.assertRaises(ValueError):
            settings(PROFILE, [PROFILE["url"] + "#fragment"], 24, 8, .5)
        a, b, c = demo()
        for row in (a, b, c):
            self.db.add(PROFILE, row)
        self.assertEqual(len(self.db.observations(PROFILE)), 3)
        self.assertEqual(self.db.latest(PROFILE, a["url"])["status"], None)
        self.assertEqual(self.db.observations(dict(PROFILE, sc="")), [])

    def test_known_changes_and_unknown_not_resolved(self):
        a, b, c = demo()
        self.assertIn(("Yeni bulgu", "Meta noindex sinyali"), changes(a,b))
        self.assertIn(("Artık gözlenmedi", "Title eksik"), changes(a,b))
        self.assertEqual(changes(b,c)[0][0], "Bilinmiyor")
        self.assertIsNone(technical_points([a,b,c])[-1][1])
        d = dict(b, status=404, html_checked=False, issues=[(3,"HTTP 404")])
        self.assertEqual([kind for kind, _ in changes(b,d)], ["HTTP değişti", "Bilinmiyor"])

    def test_metric_periods_units_zero_and_missing(self):
        traffic = dict(property=PROFILE["sc"], filter_label="Web all", dates=("2026-11-01","2026-11-07","2026-11-08","2026-11-14"),
                       rows=[(PROFILE["url"], 30, 0, -30), ("https://pilot.example/missing", None, 7, None)])
        pub = dict(site=PROFILE["ad_domain"], account=PROFILE["ad_account"], periods=(
            ("2026-11-01","2026-11-07",(Decimal("4.5"),"USD",False)),
            ("2026-11-08","2026-11-14",(Decimal(0),"USD",False)),
            ("2026-11-15","2026-11-21",(Decimal(9),"EUR",True))))
        self.assertEqual(self.db.import_metrics(PROFILE, traffic, pub, NOW), 5)
        self.db.import_metrics(PROFILE, traffic, pub, NOW + timedelta(days=1))
        series = self.db.series(PROFILE)
        self.assertEqual(len(series[("GSC CSV · Web all", PROFILE["url"], "tıklama")]), 2)
        self.assertEqual(series[("AdSense", PROFILE["ad_domain"], "USD")][-1][2], Decimal(0))
        self.assertNotIn(("AdSense",PROFILE["ad_domain"],"EUR"), series)
        self.assertEqual(self.db.import_metrics(PROFILE, dict(traffic, filter_label=""), dict(pub, account="wrong")), 0)

    def test_scheduled_scan_no_link_crawl_and_cancel(self):
        host = PROFILE["url"].rstrip("/")
        seen = []
        def request(url):
            seen.append(url)
            if url.endswith("/robots.txt"):
                return 404, {}, b""
            return 200, {"Content-Type":"text/html"}, b'<html><title>A</title><a href="/target">A</a></html>'
        cfg = settings(PROFILE, [PROFILE["url"]], 1, 8, .5)
        cfg["delay"] = 0  # no waiting in fixture
        result = run_scan(self.db, PROFILE, cfg, threading.Event(), request)
        self.assertEqual(result[:3], (1,1,2))
        self.assertEqual(seen, [host + "/robots.txt", host + "/"])
        stop = threading.Event()
        stop.set()
        self.assertEqual(run_scan(self.db, PROFILE, cfg, stop, request)[:3], (0,1,0))
        self.assertEqual(len(self.db.observations(PROFILE)), 1)


if __name__ == "__main__":
    unittest.main()
