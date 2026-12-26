"""Synthetic tests for opt-in profile KPI targets and compact date markers."""
from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import goals, markers, weekly
from analytics_tool.appearance import localize, translate
from analytics_tool.local_transfer import transfer_local_data
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.tracking import History, identity
from analytics_tool.weekly_ui import WeeklyWindow


def _profile(name="Alpha", url="https://alpha.example/", sc="sc-domain:alpha.example",
             ga="properties/10", ad_account="accounts/pub-10", ad_domain="alpha.example"):
    return persisted_profile(make_profile(name, url, sc, ga, ad_account, ad_domain))


def _dates():
    return ("2026-12-07", "2026-12-13", "2026-12-14", "2026-12-20")


def _today():
    return date(2026, 12, 24)


def _results(ga=(100, 1000, 2000), ga_cur=(100, 800, 1600),
             sc=(200, 5000, 4, 8.43), sc_cur=(250, 5000, 5, 7.52),
             ads=(Decimal("12"), 1200, 2400, 20, Decimal("10"), Decimal("2")),
             ads_cur=(Decimal("15"), 1500, 3300, 26, Decimal("10"), Decimal("2.2")),
             currency="TRY", currency_cur=None, quality="Tam", quality_cur="Tam"):
    cur = currency if currency_cur is None else currency_cur
    return {
        "GA4": (weekly.Total(ga, quality=quality), weekly.Total(ga_cur, quality=quality_cur)),
        "GSC": (weekly.Total(sc, quality=quality), weekly.Total(sc_cur, quality=quality_cur)),
        "AdSense": (weekly.Total(ads, quality=quality, currency=currency),
                    weekly.Total(ads_cur, quality=quality_cur, currency=cur)),
    }


class GoalCoreTests(unittest.TestCase):
    def setUp(self):
        self.a = _profile()
        self.b = _profile("Beta", "https://beta.example/", "sc-domain:beta.example",
                          "properties/20", "accounts/pub-20", "beta.example")

    def test_target_parsing_and_validation(self):
        self.assertIsNone(goals.parse_target(""))
        self.assertIsNone(goals.parse_target("   "))
        self.assertEqual(goals.parse_target("0"), Decimal("0"))
        self.assertEqual(goals.parse_target("200"), Decimal("200"))
        self.assertEqual(goals.parse_target("12,5"), Decimal("12.5"))
        self.assertEqual(goals.format_target(Decimal("200")), "200")
        self.assertEqual(goals.format_target(Decimal("0")), "0")
        for bad in ("-1", "-0.1", "1e2", "NaN", "Inf", "abc", True, False, float("inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    goals.parse_target(bad)

        self.assertIsNone(goals.parse_goal("gsc_clicks", "", "at_least"))
        with self.assertRaises(ValueError):
            goals.parse_goal("gsc_position", "0.5")
        with self.assertRaises(ValueError):
            goals.parse_goal("gsc_ctr", "101")
        with self.assertRaises(ValueError):
            goals.parse_goal("adsense_earnings", "20", "at_least", "")
        with self.assertRaises(ValueError):
            goals.parse_goal("adsense_earnings", "20", "at_least", "usd")
        with self.assertRaises(ValueError):
            goals.parse_goal("gsc_clicks", "20", "up")
        goal = goals.parse_goal("adsense_earnings", "20", "at_most", "TRY")
        self.assertEqual(goal, {"target": Decimal("20"), "direction": "at_most", "currency": "TRY"})
        self.assertEqual(goals.parse_goal("gsc_position", "8")["direction"], "at_most")
        for bad in ("1.5", "0.0001"):
            with self.subTest(count_target=bad):
                with self.assertRaises(ValueError) as error:
                    goals.parse_goal("gsc_clicks", bad, "at_least", "")
                self.assertEqual(str(error.exception), goals.COUNT_ERROR)
        self.assertEqual(goals.parse_goal("gsc_clicks", "5.0", "at_least", "")["target"], Decimal("5"))
        self.assertEqual(goals.parse_goal("gsc_ctr", "0,000001", "at_least", "")["target"],
                         Decimal("0.000001"))

    def test_target_lossless_fixed_serialization_bounds_and_roundtrip(self):
        self.assertEqual(goals.format_target(None), "")
        self.assertEqual(goals.format_target(Decimal("1E-7")), "0.0000001")
        self.assertEqual(goals.format_target(Decimal("1E-12")), "0.000000000001")
        self.assertEqual(goals.format_target(Decimal("200.50")), "200.5")
        self.assertEqual(goals.parse_target("+5"), Decimal("5"))
        self.assertEqual(goals.parse_target(",5"), Decimal("0.5"))
        self.assertEqual(goals.parse_target("-0"), Decimal("0"))
        accepted = (
            "0",
            "0.000000000001",
            "0.0000001",
            "1.25",
            "200",
            "9999999999999999999",
            "123456789012345678.123456789012",
        )
        for raw in accepted:
            with self.subTest(raw=raw):
                parsed = goals.parse_target(raw)
                text = goals.format_target(parsed)
                self.assertNotIn("e", text.lower())
                self.assertEqual(goals.parse_target(text), parsed)
                self.assertLessEqual(len(text), goals.MAX_TARGET_LENGTH)
        long_exact = Decimal("123456789012345678.123456789012")
        self.assertEqual(goals.format_target(long_exact), "123456789012345678.123456789012")
        self.assertEqual(goals.parse_target(goals.format_target(long_exact)), long_exact)

        rejected = (
            "0.0000000000001",        # too small exponent (< -12)
            "1.0000000000001",        # > 12 fractional digits
            "10000000000000000000",   # adjusted exponent 19
            "0" * 33 + "1",           # too long raw input
            "123456789012345678901234567890.12",
        )
        for raw in rejected:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError) as error:
                    goals.parse_target(raw)
                self.assertEqual(str(error.exception), goals.LIMIT_ERROR)
        for raw in (Decimal("1E-13"), Decimal("1E+19"), float("1e-13"), 1e19):
            with self.subTest(numeric=raw):
                with self.assertRaises(ValueError) as error:
                    goals.parse_target(raw)
                self.assertEqual(str(error.exception), goals.LIMIT_ERROR)
        with self.assertRaises(ValueError) as error:
            goals.format_target(Decimal("1E-13"))
        self.assertEqual(str(error.exception), goals.LIMIT_ERROR)
        with self.assertRaises(ValueError):
            goals.format_target(Decimal("1.0000000000001"))
        self.assertEqual(goals.load_goals([("gsc_clicks", "1.5", "at_least", "")]), {})

    def test_profile_storage_opt_in_zero_and_removal(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            self.assertEqual(db.kpi_goals(self.a), {})
            saved = db.save_kpi_goal(self.a, "gsc_clicks", "200", "at_least")
            self.assertEqual(saved["target"], Decimal("200"))
            self.assertEqual(db.kpi_goals(self.b), {})
            self.assertEqual(db.kpi_goals(self.a)["gsc_clicks"]["target"], Decimal("200"))
            db.save_kpi_goal(self.a, "gsc_ctr", "0", "at_least")
            self.assertEqual(db.kpi_goals(self.a)["gsc_ctr"]["target"], Decimal("0"))
            db.save_kpi_goal(self.a, "adsense_earnings", "30", "at_least", "TRY")
            self.assertEqual(db.kpi_goals(self.a)["adsense_earnings"]["currency"], "TRY")
            db.save_kpi_goal(self.a, "gsc_clicks", "", None)
            self.assertNotIn("gsc_clicks", db.kpi_goals(self.a))
            self.assertIn("gsc_ctr", db.kpi_goals(self.a))
            with self.assertRaises(ValueError):
                db.save_kpi_goal(self.a, "unknown", "1")
            with self.assertRaises(ValueError):
                db.save_kpi_goal(self.a, "adsense_earnings", "10", "at_least", "")
            # Defensive loader ignores corrupt rows.
            self.assertEqual(goals.load_goals([("bad", "1", "at_least", ""),
                                               ("gsc_clicks", "bad", "at_least", ""),
                                               ("gsc_clicks", "10", "bad", "")])["gsc_clicks"]["direction"],
                             "at_least")

    def test_tiny_fixed_targets_survive_database_roundtrip(self):
        accepted = (
            ("gsc_ctr", "0.000000000001", "at_least", ""),
            ("adsense_earnings", "0.0000001", "at_least", "TRY"),
            ("adsense_earnings", "0.000000000001", "at_least", "TRY"),
            ("gsc_position", "123456789012345678.123456789012", "at_most", ""),
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tracking.sqlite3"
            db = History(path)
            for metric, raw, direction, currency in accepted:
                with self.subTest(metric=metric, raw=raw):
                    saved = db.save_kpi_goal(self.a, metric, raw, direction, currency)
                    expected = goals.parse_target(raw)
                    self.assertEqual(saved["target"], expected)
                    reopened = History(path).kpi_goals(self.a)[metric]
                    self.assertEqual(reopened["target"], expected)
                    self.assertEqual(goals.format_target(reopened["target"]),
                                     goals.format_target(expected))
                    with db.db() as con:
                        stored = con.execute(
                            "SELECT target FROM kpi_goals WHERE profile=? AND metric=?",
                            (identity(self.a), metric),
                        ).fetchone()[0]
                    self.assertNotIn("e", stored.lower())
                    self.assertEqual(goals.parse_target(stored), expected)
            with self.assertRaises(ValueError) as error:
                db.save_kpi_goal(self.a, "gsc_ctr", "0.0000000000001", "at_least")
            self.assertEqual(str(error.exception), goals.LIMIT_ERROR)
            with self.assertRaises(ValueError) as error:
                db.save_kpi_goal(self.a, "gsc_clicks", "1.5", "at_least")
            self.assertEqual(str(error.exception), goals.COUNT_ERROR)
            # Existing stored tiny values remain intact after rejected saves.
            self.assertEqual(History(path).kpi_goals(self.a)["gsc_ctr"]["target"],
                             Decimal("0.000000000001"))

    def test_goals_survive_local_transfer_without_cross_profile_leak(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            target = Path(folder) / "target"
            target.mkdir()
            db = History(source / "ciktilar" / "tracking.sqlite3")
            db.save_kpi_goal(self.a, "gsc_clicks", "200", "at_least")
            db.save_kpi_goal(self.a, "adsense_earnings", "30", "at_least", "TRY")
            transfer_local_data(source, target)
            moved = History(target / "ciktilar" / "tracking.sqlite3")
            self.assertEqual(moved.kpi_goals(self.a)["gsc_clicks"]["target"], Decimal("200"))
            self.assertEqual(moved.kpi_goals(self.a)["adsense_earnings"]["currency"], "TRY")
            self.assertEqual(moved.kpi_goals(self.b), {})

    def test_evaluate_reached_not_reached_directions_and_period(self):
        saved = {
            "ga_sessions": {"target": Decimal("800"), "direction": "at_least", "currency": ""},
            "gsc_clicks": {"target": Decimal("250"), "direction": "at_least", "currency": ""},
            "gsc_impressions": {"target": Decimal("6000"), "direction": "at_least", "currency": ""},
            "gsc_ctr": {"target": Decimal("5"), "direction": "at_least", "currency": ""},
            "gsc_position": {"target": Decimal("8"), "direction": "at_most", "currency": ""},
            "adsense_earnings": {"target": Decimal("15"), "direction": "at_least", "currency": "TRY"},
        }
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), _results(), saved, today=_today())}
        self.assertEqual(rows["ga_sessions"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["gsc_clicks"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["gsc_impressions"]["status"], "Hedefe ulaşılmadı")
        self.assertEqual(rows["gsc_ctr"]["status"], "Hedefe ulaşıldı")
        self.assertEqual((rows["gsc_ctr"]["value_text"], rows["gsc_ctr"]["target_text"]), ("5%", "5%"))
        self.assertEqual(rows["gsc_position"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["adsense_earnings"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["adsense_earnings"]["value_text"], "15 TRY")
        self.assertEqual(rows["adsense_earnings"]["period"], "2026-12-14 – 2026-12-20")
        self.assertTrue(all(row["period"] == "2026-12-14 – 2026-12-20" for row in rows.values()))

        # Direction is explicit: lower clicks fail, higher position fails at_most.
        flipped = {
            "gsc_clicks": {"target": Decimal("300"), "direction": "at_most", "currency": ""},
            "gsc_position": {"target": Decimal("7"), "direction": "at_most", "currency": ""},
        }
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), _results(), flipped, today=_today())}
        self.assertEqual(rows["gsc_clicks"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["gsc_position"]["status"], "Hedefe ulaşılmadı")

    def test_evaluate_missing_zero_currency_scope_and_completion(self):
        saved = {
            "gsc_clicks": {"target": Decimal("0"), "direction": "at_least", "currency": ""},
            "adsense_earnings": {"target": Decimal("10"), "direction": "at_least", "currency": "TRY"},
            "ga_sessions": {"target": Decimal("100"), "direction": "at_least", "currency": ""},
        }
        zero = _results(sc_cur=(0, 5000, 0, 7.5), ads_cur=(Decimal("0"), 1500, 3300, 26, Decimal("0"), Decimal("2.2")))
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), zero, saved, today=_today())}
        self.assertEqual(rows["gsc_clicks"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["gsc_clicks"]["value_text"], "0")
        self.assertEqual(rows["adsense_earnings"]["status"], "Hedefe ulaşılmadı")
        self.assertEqual(rows["adsense_earnings"]["value_text"], "0 TRY")

        missing = _results(ga_cur=(100, None, 1600), sc_cur=(None, 5000, 0, 7.5))
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), missing, saved, today=_today())}
        self.assertEqual(rows["gsc_clicks"]["status"], "Eksik")
        self.assertEqual(rows["gsc_clicks"]["value_text"], "—")
        self.assertEqual(rows["ga_sessions"]["status"], "Eksik")

        warned = _results(quality_cur="Uyarılı / doğrulanmadı")
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), warned, saved, today=_today())}
        self.assertEqual(rows["ga_sessions"]["status"], "Eksik")
        unclear = _results(quality_cur="Kapsam belirsiz")
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), unclear, saved, today=_today())}
        self.assertEqual(rows["ga_sessions"]["status"], "Kapsam belirsiz")

        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), _results(), saved, today=_today())}
        changed = _results(currency_cur="USD")
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), changed, saved, today=_today())}
        self.assertEqual(rows["adsense_earnings"]["status"], "Para birimi uyuşmaz")
        unknown = _results(currency="", currency_cur="")
        rows = {row["metric"]: row for row in goals.evaluate(
            self.a, _dates(), unknown, saved, today=_today())}
        self.assertEqual(rows["adsense_earnings"]["status"], "Para birimi bilinmiyor")
        unknown_goal = {"adsense_earnings": {"target": Decimal("10"), "direction": "at_least", "currency": ""}}
        rows = goals.evaluate(self.a, _dates(), _results(), unknown_goal, today=_today())
        self.assertEqual(rows[0]["status"], "Para birimi bilinmiyor")

        for dates in (("2026-12-10", "2026-12-16", "2026-12-17", "2026-12-23"),
                      ("2026-12-07", "2026-12-14", "2026-12-14", "2026-12-21"),
                      ("2026-12-07", "2026-12-12", "2026-12-14", "2026-12-20"),
                      ("bad", "x", "y", "z")):
            with self.subTest(dates=dates):
                rows = {row["metric"]: row for row in goals.evaluate(
                    self.a, dates, _results(), saved, today=_today())}
                self.assertEqual(rows["gsc_clicks"]["status"], "Dönem tamamlanmadı veya geçersiz")

        wrong_sc = dict(self.a, sc="sc-domain:other.example")
        rows = {row["metric"]: row for row in goals.evaluate(
            wrong_sc, _dates(), _results(), saved, today=_today())}
        self.assertEqual(rows["gsc_clicks"]["status"], "Kapsam dışı")
        self.assertEqual(rows["adsense_earnings"]["status"], "Hedefe ulaşıldı")
        wrong_ad = dict(self.a, ad_domain="other.example")
        rows = {row["metric"]: row for row in goals.evaluate(
            wrong_ad, _dates(), _results(), saved, today=_today())}
        self.assertEqual(rows["adsense_earnings"]["status"], "Kapsam dışı")
        wrong_url = dict(self.a, url="https://other.example/")
        rows = {row["metric"]: row for row in goals.evaluate(
            wrong_url, _dates(), _results(), saved, today=_today())}
        self.assertEqual(rows["gsc_clicks"]["status"], "Kapsam dışı")
        self.assertEqual(rows["adsense_earnings"]["status"], "Kapsam dışı")
        self.assertEqual(goals.evaluate(self.a, _dates(), _results(), {}, today=_today()), [])
        self.assertEqual(goals.evaluate(None, _dates(), _results(), saved, today=_today()), [])

    def test_sample_goals_are_synthetic_and_distinct(self):
        rows = {row["metric"]: row for row in goals.evaluate(
            goals.sample_profile(), weekly.defaults(), weekly.demo(), goals.sample_goals(),
            today=weekly.utc_day())}
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows["gsc_clicks"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["gsc_position"]["status"], "Hedefe ulaşıldı")
        self.assertEqual(rows["adsense_earnings"]["status"], "Hedefe ulaşılmadı")
        self.assertEqual(rows["adsense_earnings"]["currency"], "USD")


class MarkerTests(unittest.TestCase):
    def test_user_and_utc_dates_multiple_and_unknown(self):
        dates = _dates()
        notes = {
            1: ("2026-12-14", "Tema", "Tema A"),
            2: ("2026-12-14", "İçerik", "İçerik B"),
            3: ("2026-12-21", "Teknik", "Dışarıda?"),
            4: ("bad-date", "Diğer", "Bozuk not"),
        }
        events = [
            {"kind": "Teknik olay", "source": "Yeni bulgu", "event_time": "2026-12-14T09:00:00+00:00",
             "summary": "Yeni bulgu: A"},
            {"kind": "Teknik olay", "source": "HTTP değişti", "event_time": "2026-12-14T23:30:00+00:00",
             "summary": "HTTP değişti: 200 → 404"},
            {"kind": "Teknik olay", "source": "Artık gözlenmedi", "event_time": "2026-12-14T01:00:00+03:00",
             "summary": "Önceki gün UTC"},
            {"kind": "Teknik olay", "source": "Yeni bulgu", "event_time": "2026-12-14T09:00:00",
             "summary": "Saat dilimi yok"},
            {"kind": "Teknik olay", "source": "Yeni bulgu", "event_time": "bad",
             "summary": "Bozuk zaman"},
            {"kind": "Eşik uyarısı", "source": "GSC · Tıklama", "event_time": "2026-12-14T10:00:00+00:00",
             "summary": "Uyarı dahil değil"},
        ]
        rows = markers.build_markers(dates, notes, events)
        by_key = {row["key"]: row for row in rows}
        self.assertEqual(by_key[("user", "2026-12-14")]["note_count"], 2)
        self.assertEqual(by_key[("utc", "2026-12-14")]["event_count"], 2)
        self.assertEqual(by_key[("utc", "2026-12-13")]["event_count"], 1)
        self.assertNotIn(("user", "2026-12-21"), by_key)  # outside selected periods
        self.assertEqual(by_key[("unknown", "user")]["note_count"], 1)
        self.assertEqual(by_key[("unknown", "utc")]["event_count"], 2)
        self.assertTrue(all(item["summary"] != "Uyarı dahil değil"
                            for row in rows for item in row["items"] if "summary" in item))
        self.assertEqual(by_key[("user", "2026-12-14")]["period"], "Güncel")
        self.assertEqual(by_key[("utc", "2026-12-13")]["period"], "Önceki")
        # Same calendar day remains separate user vs UTC markers.
        self.assertNotEqual(by_key[("user", "2026-12-14")]["key"],
                            by_key[("utc", "2026-12-14")]["key"])

        unfiltered = markers.build_markers(dates, notes, events, include_outside=True)
        self.assertIn(("user", "2026-12-21"), {row["key"] for row in unfiltered})
        self.assertEqual(next(row for row in unfiltered if row["key"] == ("user", "2026-12-21"))["period"],
                         "Dönem dışı")
        self.assertEqual(markers.build_markers(dates, {}, []), [])

    def test_compact_labels_tr_en_and_multiple_counts(self):
        dates = _dates()
        notes = {1: ("2026-12-14", "Tema", "A"), 2: ("2026-12-14", "İçerik", "B")}
        events = [{"kind": "Teknik olay", "source": "Yeni bulgu",
                   "event_time": "2026-12-14T09:00:00+00:00", "summary": "Bulgu"}]
        rows = markers.build_markers(dates, notes, events)
        user_label = markers.format_marker(rows[0], lambda text: text)
        utc_label = markers.format_marker(rows[1], lambda text: text)
        self.assertIn("2 not", user_label)
        self.assertIn("Kullanıcı tarihi", user_label)
        self.assertIn("2026-12-14 UTC", utc_label)
        self.assertIn("1 teknik olay", utc_label)
        self.assertNotIn("Bulgu", user_label)
        self.assertIn("Bulgu", utc_label)
        en_user = markers.format_marker(rows[0], lambda text: translate(text, "en"))
        en_utc = markers.format_marker(rows[1], lambda text: translate(text, "en"))
        self.assertIn("User date", en_user)
        self.assertIn("2 notes", en_user)
        self.assertIn("1 technical event", en_utc)
        self.assertNotIn("events", en_utc)
        single_note = markers.format_marker(
            markers.build_markers(dates, {"1": ("2026-12-14", "Tema", "A")}, [])[0],
            lambda text: translate(text, "en"),
        )
        self.assertIn("1 note", single_note)
        self.assertNotIn("notes", single_note)


class GoalMarkerUiTests(unittest.TestCase):
    def setUp(self):
        self.a = _profile()
        self.b = _profile("Beta", "https://beta.example/", "sc-domain:beta.example",
                          "properties/20", "accounts/pub-20", "beta.example")

    def make_app(self, db):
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
        app.tr = lambda text: translate(text, "en")
        app.overview_tab = OverviewTab(app, app, lambda: None)
        return app, active

    def test_sample_isolated_and_real_goal_marker_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            app, active = self.make_app(db)
            sample = WeeklyWindow(app, sample=True)
            self.assertEqual(len(sample.goal_table.get_children()), 3)
            self.assertTrue(sample.goal_metric_box.instate(["disabled"]))
            self.assertFalse(sample.goal_buttons)
            self.assertIn("SAMPLE", sample.marker_text.get())
            for item in sample.goal_table.get_children():
                values = sample.goal_table.item(item, "values")
                self.assertIn("SAMPLE", values[0])
                self.assertIn("SAMPLE", values[-1])
            app.tracking_tab.database.assert_not_called()
            sample.destroy()

            app.tr = lambda text: translate(text, "tr")
            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            self.assertEqual(window.goal_table.get_children(), ())
            self.assertIn("kapalı", window.goal_status.get())
            window.geometry("840x650")
            window.update_idletasks()
            window.bottom_tabs.select(2)
            window.update_idletasks()

            with patch("analytics_tool.weekly.utc_day", return_value=_today()):
                for var, val in zip(window.dates, _dates()):
                    var.set(val)
                window.render(_results(), dates=_dates())
            window.goal_metric.set(translate("GSC · Tıklama", "tr"))
            window.load_goal_editor()
            window.goal_direction.set("≥")
            window.goal_target.set("200")
            window.save_goal()
            self.assertEqual(window.goal_status.get(), "KPI hedefi kaydedildi.")
            values = window.goal_table.item("gsc_clicks", "values")
            self.assertEqual(values[0], "GSC · Tıklama")
            self.assertEqual(values[2], "200")
            self.assertEqual(values[3], "250")
            self.assertEqual(values[5], "Hedefe ulaşıldı")
            self.assertEqual(db.kpi_goals(self.a)["gsc_clicks"]["target"], Decimal("200"))
            self.assertEqual(db.kpi_goals(self.b), {})

            window.goal_metric.set("AdSense · Tahmini gelir")
            window.load_goal_editor()
            self.assertEqual(window.goal_currency.get(), "TRY")
            window.goal_target.set("20")
            window.save_goal()
            values = window.goal_table.item("adsense_earnings", "values")
            self.assertEqual(values[2], "20 TRY")
            self.assertEqual(values[3], "15 TRY")
            self.assertEqual(values[5], "Hedefe ulaşılmadı")

            db.save_note(self.a, _dates()[2], "Tema", "Yerel not")
            app.overview_tab.show_weekly()
            window.reload_notes()
            window.show_notes()
            self.assertIn("Kullanıcı tarihi", window.marker_text.get())
            self.assertIn("1 not", window.marker_text.get())
            self.assertIn(_dates()[2], window.marker_text.get())

            # Saving zero is explicit, blank removes only that goal.
            window.goal_metric.set("GSC · CTR")
            window.load_goal_editor()
            window.goal_target.set("0")
            window.save_goal()
            self.assertEqual(db.kpi_goals(self.a)["gsc_ctr"]["target"], Decimal("0"))
            window.goal_target.set("")
            window.save_goal()
            self.assertNotIn("gsc_ctr", db.kpi_goals(self.a))
            self.assertEqual(window.goal_status.get(), "KPI hedefi kaldırıldı.")

            # Profile switch never reuses Alpha goals or markers.
            active["p"] = self.b
            app.overview_tab.reset()
            app.overview_tab.show_weekly()
            beta = app.overview_tab.weekly
            self.assertEqual(beta.goal_table.get_children(), ())
            beta.geometry("840x650")
            beta.update_idletasks()
            beta.bottom_tabs.select(2)
            beta.update_idletasks()
            self.assertTrue(beta.goal_table.winfo_exists())
            beta.destroy()

    def test_real_window_goal_status_refreshes_after_load(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            db.save_kpi_goal(self.a, "gsc_clicks", "200", "at_least")
            app, active = self.make_app(db)
            app.tr = lambda text: translate(text, "tr")
            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            self.assertEqual(window.goal_status.get(), "Dönem yüklenince hedef değerlendirilir.")
            with patch("analytics_tool.weekly.utc_day", return_value=_today()):
                for var, val in zip(window.dates, _dates()):
                    var.set(val)
                window.render(_results(), dates=_dates())
            self.assertEqual(window.goal_status.get(),
                             "Hedefler yerel olarak değerlendirildi; yeni ağ isteği yok.")
            window.dates[0].set("2026-12-06")
            self.assertEqual(window.goal_status.get(), "Dönem yüklenince hedef değerlendirilir.")

    def test_open_goal_editor_relabels_without_retargeting_save_or_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            app, _ = self.make_app(db)
            lang = {"current": "tr"}
            app.tr = lambda text: translate(text, lang["current"])
            window = WeeklyWindow(app)
            self.assertEqual(db.save_kpi_goal(self.a, "ga_sessions", "50", "at_least")["target"],
                             Decimal("50"))
            clicks = next(index for index, spec in enumerate(goals.SPECS) if spec[0] == "gsc_clicks")
            window.goal_metric_box.current(clicks)
            window.load_goal_editor()
            window.goal_direction.set("≤")
            window.goal_target.set("123")
            for language in ("en", "tr", "en"):
                lang["current"] = language
                localize(app, language)
                app.update_idletasks()
                self.assertEqual(window.selected_goal_metric(), "gsc_clicks")
                self.assertEqual(window.goal_metric.get(), translate("GSC · Tıklama", language))
                self.assertEqual(window.goal_target.get(), "123")
                self.assertEqual(window.goal_direction.get(), "≤")
            window.save_goal()
            stored = db.kpi_goals(self.a)
            self.assertEqual(stored["gsc_clicks"]["target"], Decimal("123"))
            self.assertEqual(stored["gsc_clicks"]["direction"], "at_most")
            self.assertEqual(stored["ga_sessions"]["target"], Decimal("50"))
            lang["current"] = "tr"
            localize(app, "tr")
            self.assertEqual(window.selected_goal_metric(), "gsc_clicks")
            window.remove_goal()
            stored = db.kpi_goals(self.a)
            self.assertNotIn("gsc_clicks", stored)
            self.assertEqual(stored["ga_sessions"]["target"], Decimal("50"))

    def test_goal_validation_errors_and_disabled_without_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            db = History(Path(folder) / "tracking.sqlite3")
            app, active = self.make_app(db)
            active["p"] = None
            none_win = WeeklyWindow(app)
            self.assertFalse(none_win.goal_buttons)
            self.assertTrue(none_win.goal_metric_box.instate(["disabled"]))
            self.assertTrue(none_win.goal_target_entry.instate(["disabled"]))
            none_win.destroy()
            active["p"] = self.a
            app.overview_tab.show_weekly()
            window = app.overview_tab.weekly
            window.goal_metric.set(translate("GSC · Ort. sıra", "en"))
            window.load_goal_editor()
            window.goal_direction.set("≤")
            for bad, translated in (("0", "Average position target must be at least 1."),
                                    ("abc", "Target must be a finite non-negative number.")):
                window.goal_target.set(bad)
                with patch("analytics_tool.weekly_ui.messagebox.showerror") as error:
                    window.save_goal()
                    error.assert_called_once()
                    self.assertEqual(error.call_args.args[1], translated)
            window.goal_metric.set(translate("AdSense · Tahmini gelir", "en"))
            window.load_goal_editor()
            window.goal_target.set("20")
            with patch("analytics_tool.weekly_ui.messagebox.showerror") as error:
                window.save_goal()
                error.assert_called_once()
                self.assertEqual(error.call_args.args[1],
                                 translate("AdSense hedefi için güncel sonuçta bilinen para birimi gerekli.", "en"))
            self.assertEqual(db.kpi_goals(self.a), {})
