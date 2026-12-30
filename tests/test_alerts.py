"""Synthetic regressions for local opt-in threshold alerts and technical events."""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sqlite3
import tempfile
import threading
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import alerts, weekly
from analytics_tool.appearance import translate
from analytics_tool.local_transfer import transfer_local_data
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.tracking import History, identity, run_scan, settings
from analytics_tool.weekly_ui import WeeklyWindow


def _profile(name="Alpha", url="https://alpha.example/", sc="sc-domain:alpha.example",
             ga="properties/10", ad_account="accounts/pub-10", ad_domain="alpha.example"):
    return persisted_profile(make_profile(name, url, sc, ga, ad_account, ad_domain))


def _dates():
    return ("2026-12-07", "2026-12-13", "2026-12-14", "2026-12-20")


def _today():
    return date(2026, 12, 24)


def _complete_results(ga=(100, 1000, 2000), ga_cur=(100, 750, 1500),
                      sc=(200, 5000, 4, 8), sc_cur=(140, 4000, 3.5, 9),
                      ads=(Decimal("100"), 1000, 2000, 20, Decimal("100"), Decimal("2")),
                      ads_cur=(Decimal("65"), 900, 1800, 15, Decimal("72.22"), Decimal("2")),
                      currency="TRY", currency_cur=None):
    cur = currency if currency_cur is None else currency_cur
    return {
        "GA4": (weekly.total(ga), weekly.total(ga_cur)),
        "GSC": (weekly.total(sc), weekly.total(sc_cur)),
        "AdSense": (weekly.total(ads, currency=currency), weekly.total(ads_cur, currency=cur)),
    }


def _scan_row(url, scanned, status=200, error="", html_checked=True, html_complete=True, issues=()):
    return {
        "url": url,
        "scanned": scanned,
        "status": status,
        "error": error,
        "html_checked": html_checked,
        "html_complete": html_complete,
        "issues": list(issues),
        "chain": [[url, status]] if status is not None else [],
        "links": [],
    }


class AlertsCoreTests(unittest.TestCase):
    def setUp(self):
        self.a = _profile("Alpha", "https://alpha.example/", "sc-domain:alpha.example",
                          "properties/10", "accounts/pub-10", "alpha.example")
        self.b = _profile("Beta", "https://beta.example/", "sc-domain:beta.example",
                          "properties/20", "accounts/pub-20", "beta.example")
        self.rules_on = {
            "enabled": True,
            "ga_sessions": Decimal("20"),
            "gsc_clicks": Decimal("20"),
            "adsense_earnings": Decimal("30"),
        }

    def test_threshold_validation(self):
        self.assertIsNone(alerts.parse_threshold(None))
        self.assertIsNone(alerts.parse_threshold(""))
        self.assertIsNone(alerts.parse_threshold("   "))
        self.assertEqual(alerts.parse_threshold("20"), Decimal("20"))
        self.assertEqual(alerts.parse_threshold("12,5"), Decimal("12.5"))
        self.assertEqual(alerts.parse_threshold("100.00"), Decimal("100"))
        self.assertEqual(alerts.parse_threshold(Decimal("0.25")), Decimal("0.25"))
        for bad in (0, -5, 100.01, "0", "-1", "100.1", "1e2", "NaN", "Inf", "abc", True, False):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    alerts.parse_threshold(bad)

        # Stored corrupt values degrade to None without crashing or triggering.
        coerced = alerts.normalize_rules(
            {"enabled": True, "ga_sessions": "bad", "gsc_clicks": "0", "adsense_earnings": "15,5"},
            strict=False,
        )
        self.assertIsNone(coerced["ga_sessions"])
        self.assertIsNone(coerced["gsc_clicks"])
        self.assertEqual(coerced["adsense_earnings"], Decimal("15.5"))

    def test_opt_in_and_valid_drops_only(self):
        results = _complete_results()
        self.assertEqual(
            alerts.evaluate_weekly_alerts(self.a, _dates(), results, dict(self.rules_on, enabled=False), today=_today()),
            [],
        )
        events = alerts.evaluate_weekly_alerts(self.a, _dates(), results, self.rules_on, today=_today())
        self.assertEqual([e["source"] for e in events], ["GA4 · Oturum", "GSC · Tıklama", "AdSense · Tahmini gelir"])
        self.assertIn("-25%", events[0]["summary"])
        self.assertIn("-30%", events[1]["summary"])
        self.assertIn("TRY", events[2]["summary"])
        self.assertIn("-35%", events[2]["summary"])

        # Smaller drop (-19%), flat (0%), growth (+20%), and disabled metric (None) do not fire.
        mild = _complete_results(
            ga=(100, 100, 200), ga_cur=(100, 81, 180),
            sc=(100, 1000, 10, 5), sc_cur=(100, 1000, 10, 5),
            ads=(Decimal("100"), 100, 200, 10, Decimal("1000"), Decimal("2")),
            ads_cur=(Decimal("120"), 100, 200, 10, Decimal("1200"), Decimal("2")),
        )
        self.assertEqual(alerts.evaluate_weekly_alerts(self.a, _dates(), mild, self.rules_on, today=_today()), [])
        only_gsc_off = dict(self.rules_on, ga_sessions=None, adsense_earnings=None)
        self.assertEqual(
            [e["source"] for e in alerts.evaluate_weekly_alerts(self.a, _dates(), results, only_gsc_off, today=_today())],
            ["GSC · Tıklama"],
        )

    def test_false_alarm_guards(self):
        cases = [
            ("missing_none", _complete_results(ga_cur=(100, None, 1000), sc_cur=(200, 5000, 4, 8),
                                               ads_cur=(Decimal("100"), 1000, 2000, 20, Decimal("100"), Decimal("2"))),
             self.a, _dates()),
            ("quality_eksik", {"GA4": (weekly.total((10, 100, 200)), weekly.Total((10, 10, 20), quality="Eksik"))}, self.a, _dates()),
            ("quality_warn", {"GSC": (weekly.total((100, 100, 10, 5)), weekly.Total((10, 100, 10, 5), quality="Uyarılı / doğrulanmadı"))}, self.a, _dates()),
            ("quality_err", {"GSC": (weekly.total((100, 100, 10, 5)), weekly.Total(quality="Sorgu hatası"))}, self.a, _dates()),
            ("quality_unclear", {"GSC": (weekly.total((100, 100, 10, 5)), weekly.Total((10, 100, 10, 5), quality="Kapsam belirsiz"))}, self.a, _dates()),
            ("quality_unmapped", {"GA4": (weekly.Total(quality="Eşleşme yok"), weekly.Total(quality="Eşleşme yok"))}, self.a, _dates()),
            ("prev_zero", _complete_results(ga=(100, 0, 100), ga_cur=(100, 0, 0), sc=(0, 10, 0, 1), sc_cur=(0, 5, 0, 1),
                                            ads=(Decimal("0"), 10, 20, 0, Decimal("0"), Decimal("2")),
                                            ads_cur=(Decimal("-5"), 10, 20, 0, Decimal("-500"), Decimal("2"))), self.a, _dates()),
            ("prev_negative", _complete_results(ads=(Decimal("-5"), 10, 20, 0, Decimal("-500"), Decimal("2")),
                                                ads_cur=(Decimal("-10"), 10, 20, 0, Decimal("-1000"), Decimal("2")),
                                                ga_cur=(100, 1000, 2000), sc_cur=(200, 5000, 4, 8)), self.a, _dates()),
            ("currency_mismatch", _complete_results(currency="USD", currency_cur="TRY",
                                                    ga_cur=(100, 1000, 2000), sc_cur=(200, 5000, 4, 8)), self.a, _dates()),
            ("currency_missing", _complete_results(currency="", currency_cur="",
                                                   ga_cur=(100, 1000, 2000), sc_cur=(200, 5000, 4, 8)), self.a, _dates()),
            ("currency_bad", _complete_results(currency="tl", currency_cur="tl",
                                               ga_cur=(100, 1000, 2000), sc_cur=(200, 5000, 4, 8)), self.a, _dates()),
            ("recent_period", _complete_results(), self.a, ("2026-12-10", "2026-12-16", "2026-12-17", "2026-12-23")),
            ("overlapping_period", _complete_results(), self.a, ("2026-12-07", "2026-12-14", "2026-12-14", "2026-12-21")),
            ("unequal_period", _complete_results(), self.a, ("2026-12-07", "2026-12-12", "2026-12-14", "2026-12-20")),
            ("wrong_sc_domain", _complete_results(ga_cur=(100, 1000, 2000),
                                                  ads_cur=(Decimal("100"), 1000, 2000, 20, Decimal("100"), Decimal("2"))),
             dict(self.a, sc="sc-domain:other.example"), _dates()),
            ("wrong_ad_domain", _complete_results(ga_cur=(100, 1000, 2000), sc_cur=(200, 5000, 4, 8)),
             dict(self.a, ad_domain="other.example"), _dates()),
            ("bool_values", {"GA4": (weekly.total((10, True, 20)), weekly.total((10, False, 20)))}, self.a, _dates()),
        ]
        for label, results, profile, dates in cases:
            with self.subTest(case=label):
                self.assertEqual(alerts.evaluate_weekly_alerts(profile, dates, results, self.rules_on, today=_today()), [])

    def test_deduplication_and_profile_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            db.save_alert_rules(self.a, True, {"ga_sessions": "20", "gsc_clicks": "20", "adsense_earnings": "30"})
            self.assertFalse(db.alert_rules(self.b)["enabled"])
            results = _complete_results()
            ev1 = alerts.evaluate_weekly_alerts(self.a, _dates(), results, db.alert_rules(self.a), today=_today())
            self.assertEqual(db.record_alert_events(self.a, ev1), 3)
            # Re-running same period pair even with a changed threshold produces 0 duplicates.
            tweaked = dict(self.rules_on, ga_sessions=Decimal("10"), gsc_clicks=Decimal("10"), adsense_earnings=Decimal("10"))
            ev2 = alerts.evaluate_weekly_alerts(self.a, _dates(), results, tweaked, today=_today())
            self.assertEqual(db.record_alert_events(self.a, ev2), 0)
            # A distinct period pair records fresh events.
            other_dates = ("2026-11-30", "2026-12-06", "2026-12-07", "2026-12-13")
            ev3 = alerts.evaluate_weekly_alerts(self.a, other_dates, results, self.rules_on, today=_today())
            self.assertEqual(db.record_alert_events(self.a, ev3), 3)
            self.assertEqual(len(db.alert_events(self.a)), 6)
            self.assertEqual(db.alert_events(self.b), [])

    def test_technical_event_history_and_partial_html_safety(self):
        url = "https://alpha.example/post"
        mobile = "https://alpha.example/post?m=1"
        obs = [
            _scan_row(url, "2026-12-01T09:00:00+00:00", issues=[(2, "Title eksik")]),
            # Failed scan is skipped by baseline().
            _scan_row(url, "2026-12-02T09:00:00+00:00", status=None, error="Alınamadı", html_checked=False, html_complete=False),
            # Complete scan compared against 2026-12-01 emits Yeni bulgu + Artık gözlenmedi.
            _scan_row(url, "2026-12-03T09:00:00+00:00", issues=[(3, "Meta noindex sinyali")]),
            # Partial HTML emits no false resolution and blocks HTML diff against itself.
            _scan_row(url, "2026-12-04T09:00:00+00:00", html_complete=False, issues=[]),
            # HTTP change is still recorded without falsely resolving HTML issues.
            _scan_row(url, "2026-12-05T09:00:00+00:00", status=404, html_checked=False, html_complete=False, issues=[(3, "HTTP 404")]),
            # Unchanged valid baseline check produces no event.
            _scan_row(url, "2026-12-06T09:00:00+00:00", status=404, html_checked=False, html_complete=False, issues=[(3, "HTTP 404")]),
            # Mobile variant is isolated; naive timestamp & out-of-scope URL are ignored.
            _scan_row(mobile, "2026-12-04T09:00:00+00:00", issues=[(2, "Title eksik")]),
            _scan_row(url, "2026-12-07T09:00:00", issues=[(3, "Meta noindex sinyali")]),
            _scan_row("https://evil.example/post", "2026-12-04T09:00:00+00:00", status=404, html_checked=False),
        ]
        events = alerts.extract_technical_events(self.a, obs)
        pairs = [(e["source"], e["target"], e["event_time"]) for e in events]
        self.assertIn(("Yeni bulgu", url, "2026-12-03T09:00:00+00:00"), pairs)
        self.assertIn(("Artık gözlenmedi", url, "2026-12-03T09:00:00+00:00"), pairs)
        self.assertIn(("HTTP değişti", url, "2026-12-05T09:00:00+00:00"), pairs)
        self.assertEqual(len(events), 3)
        self.assertFalse(any(e["target"] in (mobile, "https://evil.example/post") for e in events))

        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            for row in obs:
                if row["url"].startswith("https://alpha.example/"):
                    db.add(self.a, row)
            self.assertEqual(db.sync_technical_events(self.a), 3)
            self.assertEqual(db.sync_technical_events(self.a), 0)

            # run_scan also syncs technical events without extra network requests.
            calls = []
            def transport(target):
                calls.append(target)
                if target.endswith("/robots.txt"):
                    return 404, {}, b""
                return 200, {"Content-Type": "text/html"}, b"<html><title>Ok</title></html>"
            cfg = settings(self.b, [self.b["url"]], 1, 8, 0.5)
            cfg["delay"] = 0
            row_old = _scan_row(self.b["url"], "2026-11-01T09:00:00+00:00", issues=[(2, "Title eksik")])
            db.add(self.b, row_old)
            run_scan(db, self.b, cfg, threading.Event(), transport)
            self.assertEqual(len(calls), 2)
            self.assertTrue(db.alert_events(self.b))

    def test_legacy_sqlite_and_local_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "src"
            dst = Path(folder) / "dst"
            dst.mkdir()
            db_path = src / "ciktilar" / "tracking.sqlite3"
            db_path.parent.mkdir(parents=True)
            with closing(sqlite3.connect(db_path)) as con, con:
                con.execute("CREATE TABLE legacy (value INTEGER)")
                con.execute("INSERT INTO legacy VALUES (42)")
                con.execute(
                    "CREATE TABLE observations(id INTEGER PRIMARY KEY AUTOINCREMENT, profile TEXT NOT NULL, "
                    "observed TEXT NOT NULL, url TEXT NOT NULL, payload TEXT NOT NULL)"
                )
            history = History(db_path)
            url = self.a["url"]
            history.add(self.a, _scan_row(url, "2026-12-01T09:00:00+00:00", issues=[(2, "Title eksik")]))
            history.add(self.a, _scan_row(url, "2026-12-02T09:00:00+00:00", status=404, html_checked=False, html_complete=False, issues=[(3, "HTTP 404")]))
            history.save_alert_rules(self.a, True, {"ga_sessions": "15", "gsc_clicks": "", "adsense_earnings": "25"})
            self.assertEqual(history.sync_technical_events(self.a), 1)

            transfer_local_data(src, dst)
            migrated = History(dst / "ciktilar" / "tracking.sqlite3")
            with migrated.db() as con:
                self.assertEqual(con.execute("SELECT value FROM legacy").fetchone()[0], 42)
            self.assertEqual(migrated.alert_rules(self.a)["ga_sessions"], Decimal("15"))
            self.assertIsNone(migrated.alert_rules(self.a)["gsc_clicks"])
            self.assertEqual(len(migrated.alert_events(self.a)), 1)

    def test_weekly_window_alerts_ui_tr_en_theme_and_sample_isolation(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            active = {"p": self.a}
            app.active_profile = lambda: active["p"]
            app.connected = True
            app.busy = False
            app.client = MagicMock()
            app._set_busy = MagicMock()
            app.props, app.sites, app.accts, app.ad_sites = {}, {}, {}, {}
            app.tracking_tab = MagicMock()
            app.tracking_tab.database.return_value = db
            app.tr = lambda text: translate(text, "en")
            app.overview_tab = OverviewTab(app, app, lambda: None)

            sample = WeeklyWindow(app, sample=True)
            self.assertIsNone(app.grab_current())
            self.assertEqual(len(sample.events.get_children()), 2)
            app.tracking_tab.database.assert_not_called()
            sample.destroy()

            app.tr = lambda text: translate(text, "tr")
            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            window.geometry("760x520")
            window.update()
            window.bottom_tabs.select(1)
            window.update()
            self.assertTrue(window.alerts_check.winfo_ismapped())
            self.assertTrue(window.events.winfo_ismapped())
            window.alerts_enabled.set(True)
            window.alert_ga.set("20")
            window.alert_gsc.set("20")
            window.alert_ads.set("30")
            window.save_alert_rules()

            with patch("analytics_tool.weekly.collect", return_value=_complete_results()) as collect_mock, \
                    patch("analytics_tool.weekly.utc_day", return_value=_today()):
                for var, val in zip(window.dates, _dates()):
                    var.set(val)
                window.render(_complete_results(), dates=_dates())
                self.assertEqual(len(window.events.get_children()), 3)
                window.save_alert_rules()
                self.assertEqual(len(window.events.get_children()), 3)
                collect_mock.assert_not_called()

            active["p"] = self.b
            app.overview_tab.reset()
            app.overview_tab.show_weekly()
            self.assertEqual(len(app.overview_tab.weekly.events.get_children()), 0)
            self.assertFalse(app.overview_tab.weekly.alerts_enabled.get())

    def test_b1_remapped_property_scope_isolation_preserves_db_and_hides_ids(self):
        remapped = persisted_profile(
            make_profile(
                self.a["name"], self.a["url"], self.a["sc"],
                "properties/99", self.a["ad_account"], self.a["ad_domain"],
            ),
            previous=self.a,
        )
        self.assertEqual(identity(remapped), identity(self.a))
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            events = alerts.evaluate_weekly_alerts(self.a, _dates(), _complete_results(), self.rules_on, today=_today())
            self.assertEqual(db.record_alert_events(self.a, events), 3)

            remapped_events = db.alert_events(remapped)
            self.assertEqual(len(remapped_events), 2)
            self.assertFalse(any(e["source"] == "GA4 · Oturum" for e in remapped_events))

            with db.db() as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM alert_events").fetchone()[0], 3)
            self.assertEqual(len(db.alert_events(self.a)), 3)

            try:
                app = tk.Tk()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            self.addCleanup(app.destroy)
            active = {"p": self.a}
            app.active_profile = lambda: active["p"]
            app.connected = True
            app.busy = False
            app.client = MagicMock()
            app._set_busy = MagicMock()
            app.props, app.sites, app.accts, app.ad_sites = {}, {}, {}, {}
            app.tracking_tab = MagicMock()
            app.tracking_tab.database.return_value = db
            app.tr = lambda text: translate(text, "tr")
            app.overview_tab = OverviewTab(app, app, lambda: None)

            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            self.assertEqual(len(window.events.get_children()), 3)

            active["p"] = remapped
            app.overview_tab.reset()
            rows = window.events.get_children()
            self.assertEqual(len(rows), 2)
            for item_id in rows:
                joined = " | ".join(str(v) for v in window.events.item(item_id, "values"))
                for secret in ("properties/10", "properties/99", "accounts/pub-10"):
                    self.assertNotIn(secret, joined)

    def test_b2_technical_events_chronological_and_utc_collision_safe(self):
        url_ooo = "https://alpha.example/out-of-order"
        obs_ooo = [
            _scan_row(url_ooo, "2026-12-01T10:00:00+00:00", issues=[(2, "Title eksik")]),
            _scan_row(url_ooo, "2026-12-01T09:00:00+00:00", issues=[]),
            _scan_row(url_ooo, "2026-12-01T11:00:00+00:00", issues=[(2, "Title eksik")]),
        ]
        events_ooo = alerts.extract_technical_events(self.a, obs_ooo)
        self.assertEqual(len(events_ooo), 1)
        self.assertEqual(events_ooo[0]["source"], "Yeni bulgu")
        self.assertEqual(events_ooo[0]["event_time"], "2026-12-01T10:00:00+00:00")
        self.assertIn("(önceki: 2026-12-01)", events_ooo[0]["summary"])

        url_col = "https://alpha.example/collide"
        obs_col = [
            _scan_row(url_col, "2026-12-01T08:00:00+00:00", issues=[]),
            _scan_row(url_col, "2026-12-01T09:00:00+00:00", issues=[]),
            _scan_row(url_col, "2026-12-01T12:00:00+03:00", issues=[(2, "Title eksik")]),
            _scan_row(url_col, "2026-12-01T10:00:00+00:00", issues=[(3, "Meta noindex sinyali")]),
        ]
        events_col = alerts.extract_technical_events(self.a, obs_col)
        self.assertEqual(len(events_col), 1)
        self.assertEqual(events_col[0]["source"], "Yeni bulgu")
        self.assertEqual(events_col[0]["event_time"], "2026-12-01T10:00:00+00:00")
        self.assertIn("Meta noindex sinyali", events_col[0]["summary"])

        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            for row in obs_ooo + obs_col:
                db.add(self.a, row)
            db.sync_technical_events(self.a)
            with db.db() as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM observations").fetchone()[0], len(obs_ooo) + len(obs_col))

    def test_b3_threshold_two_decimal_parity_db_roundtrip_and_no_negative_zero(self):
        for bad in (0.125, 0.001, 0.1 + 0.2, Decimal("0.125"), Decimal("0.001"), "0.125", "0.001"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    alerts.parse_threshold(bad)

        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            valid_pairs = (
                (Decimal("12.5"), Decimal("12.5")),
                (0.25, Decimal("0.25")),
                (0.01, Decimal("0.01")),
                ("12,50", Decimal("12.5")),
                (100, Decimal("100")),
                (Decimal("20.00"), Decimal("20")),
            )
            for raw, expected in valid_pairs:
                with self.subTest(raw=raw):
                    db.save_alert_rules(self.a, True, {"ga_sessions": raw, "gsc_clicks": "", "adsense_earnings": ""})
                    loaded = db.alert_rules(self.a)
                    self.assertEqual(loaded["ga_sessions"], expected)

        self.assertEqual(alerts._fmt_pct(Decimal("-0.002")), "0")
        self.assertEqual(alerts._fmt_pct(Decimal("-0.0")), "0")
        self.assertEqual(alerts._fmt_num(Decimal("-0.0")), "0")

        tiny_drop = {"GA4": (weekly.total((10, 10000, 20000)), weekly.total((10, 9999, 20000)))}
        tiny_rules = {"enabled": True, "ga_sessions": Decimal("0.01"), "gsc_clicks": None, "adsense_earnings": None}
        events = alerts.evaluate_weekly_alerts(self.a, _dates(), tiny_drop, tiny_rules, today=_today())
        self.assertEqual(len(events), 1)
        self.assertIn("-0.01%", events[0]["summary"])
        self.assertNotIn("-0%", events[0]["summary"])

    def test_b4_weekly_ui_localization_status_clear_db_handling_refresh_and_disabled_controls(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            active = {"p": self.a}
            app.active_profile = lambda: active["p"]
            app.connected = True
            app.busy = False
            app.client = MagicMock()
            app._set_busy = MagicMock()
            app.props, app.sites, app.accts, app.ad_sites = {}, {}, {}, {}
            app.tracking_tab = MagicMock()
            app.tracking_tab.database.return_value = db
            app.tr = lambda text: translate(text, "en")
            app.overview_tab = OverviewTab(app, app, lambda: None)

            sample = WeeklyWindow(app, sample=True)
            self.assertTrue(sample.alerts_check.instate(["disabled"]))
            self.assertTrue(all(e.instate(["readonly"]) for e in sample.alert_entries))
            self.assertFalse(hasattr(sample, "save_rules_btn"))
            sample.destroy()

            active["p"] = None
            none_win = WeeklyWindow(app)
            self.assertTrue(none_win.alerts_check.instate(["disabled"]))
            self.assertTrue(all(e.instate(["readonly"]) for e in none_win.alert_entries))
            self.assertFalse(hasattr(none_win, "save_rules_btn"))
            none_win.destroy()

            active["p"] = self.a
            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            window.alerts_enabled.set(True)
            window.alert_ga.set("20")
            window.alert_gsc.set("20")
            window.alert_ads.set("30")
            with patch.object(db, "alert_rules", side_effect=sqlite3.OperationalError("boom")) as read_mock:
                window.save_alert_rules()
                read_mock.assert_not_called()
            self.assertEqual(window.alert_status.get(), "Thresholds saved.")

            with patch("analytics_tool.weekly.utc_day", return_value=_today()):
                for var, val in zip(window.dates, _dates()):
                    var.set(val)
                window.render(_complete_results(), dates=_dates())
                self.assertEqual(window.alert_status.get(), "3 new local alerts recorded.")
                window.render(_complete_results(), dates=_dates())
                self.assertEqual(window.alert_status.get(), "Alerts already recorded.")

                window.dates[0].set("2026-12-06")
                self.assertEqual(window.alert_status.get(), "")

                for var, val in zip(window.dates, _dates()):
                    var.set(val)
                mild = _complete_results(
                    ga_cur=(100, 990, 1980), sc_cur=(190, 4900, 3.8, 8.2),
                    ads_cur=(Decimal("95"), 990, 1980, 19, Decimal("96"), Decimal("2")),
                )
                window.render(_complete_results(), dates=_dates())
                self.assertEqual(window.alert_status.get(), "Alerts already recorded.")
                window.render(mild, dates=_dates())
                self.assertEqual(window.alert_status.get(), "")

                only_ga = _complete_results(
                    sc_cur=(190, 4900, 3.8, 8.2),
                    ads_cur=(Decimal("95"), 990, 1980, 19, Decimal("96"), Decimal("2")),
                )
                other_dates = ("2026-11-30", "2026-12-06", "2026-12-07", "2026-12-13")
                for var, val in zip(window.dates, other_dates):
                    var.set(val)
                window.render(only_ga, dates=other_dates)
                self.assertEqual(window.alert_status.get(), "1 new local alert recorded.")

            db.add(self.a, _scan_row(self.a["url"], "2026-12-01T09:00:00+00:00", issues=[(2, "Title eksik")]))
            db.add(self.a, _scan_row(self.a["url"], "2026-12-02T09:00:00+00:00", issues=[(3, "Meta noindex sinyali")]))
            app.client.reset_mock()
            before_count = len(window.events.get_children())
            app.overview_tab.show_weekly()
            self.assertIs(app.overview_tab.weekly, window)
            self.assertEqual(len(window.events.get_children()), before_count + 2)
            self.assertEqual(app.client.mock_calls, [])

    def test_b5_direct_call_and_corrupt_sqlite_defenses(self):
        str_results = {"GA4": (weekly.Total(("100", "1000", "2000")), weekly.Total(("100", "700", "1400")))}
        events = alerts.evaluate_weekly_alerts(self.a, _dates(), str_results, self.rules_on, today=_today())
        self.assertEqual(len(events), 1)
        self.assertIn("-30%", events[0]["summary"])
        bad_total = {"GA4": (weekly.Total(values=123), weekly.Total(values=456))}
        self.assertEqual(alerts.evaluate_weekly_alerts(self.a, _dates(), bad_total, self.rules_on, today=_today()), [])

        for disabled_raw in ("false", "0"):
            with self.subTest(disabled_raw=disabled_raw):
                self.assertFalse(alerts.normalize_rules({"enabled": disabled_raw, "ga_sessions": "20"}, strict=False)["enabled"])
                self.assertEqual(
                    alerts.evaluate_weekly_alerts(
                        self.a, _dates(), _complete_results(), {"enabled": disabled_raw, "ga_sessions": 20}, today=_today()
                    ),
                    [],
                )

        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            for raw in ("false", "0"):
                with db.db() as con:
                    con.execute(
                        "INSERT OR REPLACE INTO alert_rules(profile, enabled, ga_sessions, gsc_clicks, adsense_earnings, updated) "
                        "VALUES(?, ?, '20', '20', '30', '2026-12-20T00:00:00+00:00')",
                        (identity(self.a), raw),
                    )
                self.assertFalse(db.alert_rules(self.a)["enabled"])

        url = "https://alpha.example/corrupt"
        corrupt_obs = [
            _scan_row(url, "2026-12-01T09:00:00+00:00", issues=[(2, "Title eksik")]),
            _scan_row(url, "2026-12-01T10:00:00+00:00", status=True, issues=[]),
            _scan_row(url, "2026-12-01T11:00:00+00:00", status=False, issues=[]),
            {"url": url, "scanned": "2026-12-01T12:00:00+00:00", "status": 200, "error": "", "html_checked": True},
            {"url": url, "scanned": "2026-12-01T13:00:00+00:00", "status": 200, "error": "", "html_checked": True, "issues": None},
            {"url": url, "scanned": "2026-12-01T14:00:00+00:00", "status": 200, "error": "", "html_checked": True, "issues": ["bad_item"]},
            _scan_row(url, "9999-12-31T23:59:59-05:00", status=500, issues=[(3, "HTTP 500")]),
            _scan_row(url, "0001-01-01T00:00:00+05:00", status=500, issues=[(3, "HTTP 500")]),
            _scan_row(url, "2026-12-02T09:00:00+00:00", issues=[(3, "Meta noindex sinyali")]),
        ]
        corrupt_events = alerts.extract_technical_events(self.a, corrupt_obs)
        self.assertEqual(
            {(e["source"], e["event_time"]) for e in corrupt_events},
            {("Yeni bulgu", "2026-12-02T09:00:00+00:00"), ("Artık gözlenmedi", "2026-12-02T09:00:00+00:00")},
        )

        ga_only = {"GA4": _complete_results()["GA4"]}
        ads_only = {"AdSense": _complete_results()["AdSense"]}
        for bad_ga in ("bad", "properties/abc", "properties/", 123):
            with self.subTest(bad_ga=bad_ga):
                self.assertEqual(alerts.evaluate_weekly_alerts(dict(self.a, ga=bad_ga), _dates(), ga_only, self.rules_on, today=_today()), [])
        for bad_acct in ("bad", "accounts/other", "accounts/pub-abc"):
            with self.subTest(bad_acct=bad_acct):
                self.assertEqual(alerts.evaluate_weekly_alerts(dict(self.a, ad_account=bad_acct), _dates(), ads_only, self.rules_on, today=_today()), [])
        for bad_dom in ("../evil", ".alpha.example", "alpha..example"):
            with self.subTest(bad_dom=bad_dom):
                self.assertEqual(alerts.evaluate_weekly_alerts(dict(self.a, ad_domain=bad_dom), _dates(), ads_only, self.rules_on, today=_today()), [])
        for bad_url in ("", "ftp://alpha.example/"):
            with self.subTest(bad_url=bad_url):
                self.assertEqual(alerts.evaluate_weekly_alerts(dict(self.a, url=bad_url), _dates(), _complete_results(), self.rules_on, today=_today()), [])

