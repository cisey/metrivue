"""Targeted offline regressions for post-pilot audit fixes."""
import csv
import datetime as dt
from decimal import Decimal
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from analytics_tool.app import App
from analytics_tool.exporters import export_table_csv
from analytics_tool.formatting import safe_api_error
from analytics_tool.google_api import GoogleClient
from analytics_tool.local_transfer import transfer_local_data
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.page_analysis_ui import PageAnalysisTab
from analytics_tool.site_profiles import make_profile
from analytics_tool.traffic_loss import remember_scan
from analytics_tool.traffic_loss_ui import TrafficLossTab


def _sensitive_http_error(status=400, code="INVALID_ARGUMENT"):
    exc = RuntimeError("https://private.example/accounts/pub-123456?token=secret-value")
    exc.resp = Mock(status=status)
    exc.content = (
        f'{{"error":{{"status":"{code}",'
        f'"message":"https://private.example/accounts/pub-123456?token=secret-value",'
        f'"details":[{{"reason":"private","fieldViolations":[{{"field":"filters[0].field","description":"secret-value"}}]}}]}}}}'
    ).encode("utf-8")
    return exc


class AuditFixTests(unittest.TestCase):
    def test_safe_api_error_hides_urls_and_tokens(self):
        msg = safe_api_error(_sensitive_http_error(400, "INVALID_ARGUMENT"))
        self.assertIn("HTTP 400", msg)
        self.assertIn("INVALID_ARGUMENT", msg)
        self.assertIn("alan: filters", msg)
        for leak in ("private.example", "pub-123456", "secret-value", "token="):
            self.assertNotIn(leak, msg)

    def test_fetch_worker_uses_safe_api_error(self):
        app = Mock()
        app.fetch_stop = threading.Event()
        app.q = queue.Queue()
        app.client.make_ga.side_effect = _sensitive_http_error(403, "PERMISSION_DENIED")
        s = dt.date(2026, 12, 1)
        App.fetch_worker(
            app, "properties/1", None, None, None, 0, s, s, s, s, False, "period", [], only_name="GA · Özet"
        )
        table_msg = [m for m in app.q.queue if m[0] == "table"][0]
        error_text = table_msg[2]["rows"][0][0]
        self.assertTrue(table_msg[2]["error"])
        self.assertIn("HTTP 403", error_text)
        self.assertIn("PERMISSION_DENIED", error_text)
        for leak in ("private.example", "pub-123456", "secret-value"):
            self.assertNotIn(leak, error_text)

    def test_make_ad_and_list_resources_hide_sensitive_details(self):
        first_err = RuntimeError("Unsupported combination of dimensions")
        first_err.resp = Mock(status=400)
        second_err = _sensitive_http_error(400, "INVALID_ARGUMENT")
        client = GoogleClient(admin=Mock(), sc=Mock(), ads=Mock())
        with patch.object(client, "ad_rows", side_effect=[first_err, second_err]):
            table = client.make_ad(
                {"name": "Reklam", "dims": ["AD_UNIT_NAME"], "mets": [("ESTIMATED_EARNINGS", "Gelir", "cur")]},
                "accounts/pub-123456",
                (dt.date(2026, 12, 1), dt.date(2026, 12, 7)),
                None,
                ad_site="pilot.example",
            )
        self.assertTrue(table["error"])
        text = table["rows"][0][0]
        self.assertIn("site filtresi kaldırılmadı", text)
        self.assertIn("HTTP 400", text)
        for leak in ("private.example", "pub-123456", "secret-value"):
            self.assertNotIn(leak, text)

        admin, sc, ads = Mock(), Mock(), Mock()
        admin.accountSummaries.return_value.list.return_value.execute.side_effect = _sensitive_http_error(403, "PERMISSION_DENIED")
        sc.sites.return_value.list.return_value.execute.side_effect = _sensitive_http_error(401, "UNAUTHENTICATED")
        ads.accounts.return_value.list.return_value.execute.side_effect = _sensitive_http_error(429, "RESOURCE_EXHAUSTED")
        with self.assertRaises(RuntimeError) as ctx:
            GoogleClient(admin=admin, sc=sc, ads=ads).list_resources()
        note = str(ctx.exception)
        self.assertIn("Analytics listesi alınamadı", note)
        self.assertIn("HTTP 403", note)
        self.assertIn("HTTP 401", note)
        self.assertIn("HTTP 429", note)
        for leak in ("private.example", "pub-123456", "secret-value"):
            self.assertNotIn(leak, note)

    def test_csv_export_formats_pos_max_two_decimals(self):
        table = {
            "cols": [("Sayfa", "text"), ("Ortalama Sıra", "pos")],
            "rows": [["https://pilot.example/a", 4.56789], ["https://pilot.example/b", 10.2], ["https://pilot.example/c", None]],
        }
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out.csv"
            export_table_csv(table, str(path))
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual(rows[1][1], "4,57")
        self.assertEqual(rows[2][1], "10,2")
        self.assertEqual(rows[3][1], "")

    def test_page_analysis_show_detail_includes_previous_scan(self):
        older = {
            "url": "https://pilot.example/a",
            "scanned_at": "2026-12-01T10:00:00+00:00",
            "final_url": "https://pilot.example/a",
            "status": 200,
            "robots": (),
            "x_robots": (),
            "canonical": "https://pilot.example/a",
            "error": None,
        }
        newer = dict(older, scanned_at="2026-12-10T10:00:00+00:00", status=404, previous=older)
        tab = PageAnalysisTab.__new__(PageAnalysisTab)
        tab.tree = Mock()
        tab.tree.selection.return_value = ("0",)
        tab.rows = [{"scan": newer}]
        tab.scan_button = Mock()
        tab.index_button = Mock()
        tab.sample = False
        tab.busy = False
        captured = []
        tab.detail_text = captured.append
        PageAnalysisTab.show_detail(tab)
        self.assertEqual(len(captured), 1)
        self.assertIn("Önceki kayıt (UTC): 2026-12-01T10:00:00+00:00", captured[0])
        self.assertIn("200 → 404", captured[0])

    def test_traffic_loss_selection_syncs_detail_with_history_and_missing_state(self):
        profile = make_profile("Example", "https://pilot.example/", "sc-domain:pilot.example")
        older = {
            "url": "https://pilot.example/a",
            "scanned_at": "2026-12-01T10:00:00+00:00",
            "final_url": "https://pilot.example/a",
            "status": 200,
            "robots": (),
            "x_robots": (),
            "canonical": "https://pilot.example/a",
            "error": None,
        }
        newer = dict(older, scanned_at="2026-12-10T10:00:00+00:00", status=301)
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "traffic_pilot.sqlite3"
            remember_scan(db, older)
            remember_scan(db, newer)
            tab = TrafficLossTab.__new__(TrafficLossTab)
            tab.app = Mock()
            tab.app.active_profile.return_value = profile
            tab.sample = False
            tab.busy = False
            tab.loaded_scope = ("sc-domain:pilot.example", ("2026-12-01", "2026-12-07", "2026-12-08", "2026-12-14"))
            tab.loaded_source = "google"
            tab.rows = [
                ("https://pilot.example/a", 20, 5, -15),
                ("https://pilot.example/b", 10, 4, -6),
            ]
            tab._history = {}
            tab._sample_scans = {}
            tab._scan_texts = {}
            tab.scan_records = {}
            tab.form_visible = Mock()
            tab.toggle_form = Mock()
            tab.scan_button = Mock()
            tab.index_button = Mock()
            tab.status = Mock()
            tab.update_query_action = Mock()
            tab.tree = Mock()
            tab.tree.insert.side_effect = ["item0", "item1"]
            tab.tree.get_children.return_value = ("item0", "item1")
            tab.tree.selection.return_value = ("item0",)
            tab.tree.item.side_effect = lambda item, _opt: (
                ("https://pilot.example/a", "20", "5", "-15")
                if item == "item0"
                else ("https://pilot.example/b", "10", "4", "-6")
            )
            details = []
            tab.set_detail = lambda text, record=None: details.append(text)
            with patch("analytics_tool.traffic_loss_ui.OUT", d):
                TrafficLossTab.render_results(tab)
            self.assertIn("https://pilot.example/a", tab._history)
            self.assertIn("Önceki kayıt (UTC): 2026-12-01T10:00:00+00:00", details[-1])
            self.assertIn("200 → 301", details[-1])

            tab.tree.selection.return_value = ("item1",)
            TrafficLossTab.on_select(tab)
            self.assertIn("https://pilot.example/b", details[-1])
            self.assertIn("yerel teknik tarama kaydı yok", details[-1])
            self.assertGreaterEqual(len(details[-1].splitlines()), 2)

    def test_overview_sitemap_fallback_from_page_tab(self):
        profile = make_profile("Example", "https://pilot.example/", "sc-domain:pilot.example")
        tab = OverviewTab.__new__(OverviewTab)
        tab.app = Mock()
        tab.app.active_profile.return_value = profile
        tab.app.tables = {}
        tab.app.last_info = {}
        tab.app.health_snapshot = None
        tab.app.index_records = {}
        tab.app.traffic_tab = Mock(sample=False, loaded_scope=None, scan_records={})
        tab.app.publisher_tab = Mock(sample=False, data=None)
        tab.app.technical_tab = Mock(sample=False, sitemap_evidence={"discovered": 2}, results={})
        tab.app.page_tab = Mock(
            sample=False,
            loaded_caption="loaded",
            loaded_period=("2026-12-14", "2026-12-20"),
            loaded_sc_property="sc-domain:pilot.example",
            loaded_gsc_ok=True,
            currency="USD",
            rows=[
                {"url": "https://pilot.example/a", "clicks": Decimal(5), "impressions": Decimal(50)},
                {"url": "https://pilot.example/b", "clicks": None, "impressions": None},
            ],
        )
        with patch("analytics_tool.overview_ui.build") as build_mock:
            OverviewTab.get_data(tab)
        sitemap_report = build_mock.call_args.kwargs["sitemap_report"]
        self.assertIsNotNone(sitemap_report)
        self.assertEqual(sitemap_report["property"], "sc-domain:pilot.example")
        self.assertEqual(sitemap_report["period"], ("2026-12-14", "2026-12-20"))
        self.assertEqual(sitemap_report["table"]["rows"], [("https://pilot.example/a", Decimal(5), Decimal(50))])

        tab.app.page_tab.loaded_gsc_ok = False
        with patch("analytics_tool.overview_ui.build") as build_mock:
            OverviewTab.get_data(tab)
        self.assertIsNone(build_mock.call_args.kwargs["sitemap_report"])

    def test_fetch_worker_only_name_fetches_single_report(self):
        app = Mock()
        app.fetch_stop = threading.Event()
        app.q = queue.Queue()
        app.client.make_sc.return_value = {"cols": [("Sayfa", "text")], "rows": [["https://pilot.example/"]]}
        s = dt.date(2026, 12, 1)
        App.fetch_worker(
            app,
            "properties/1",
            "https://pilot.example/",
            "accounts/pub-1",
            "pilot.example",
            0,
            s,
            s,
            s,
            s,
            False,
            "period",
            [],
            only_name="SC · Sayfalar",
        )
        app.client.make_sc.assert_called_once()
        app.client.make_ga.assert_not_called()
        app.client.make_ad.assert_not_called()
        app.client.make_combo.assert_not_called()
        done = [m for m in app.q.queue if m[0] == "done"][-1]
        self.assertEqual((done[2], done[3]), (1, 1))

    def test_transfer_local_data_allows_empty_ciktilar_subdirs_only(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "old"
            dst_empty = Path(d) / "new_empty"
            dst_file = Path(d) / "new_file"
            dst_ui = Path(d) / "new_ui"
            src.mkdir()
            (src / "ayarlar.json").write_text("{}", encoding="utf-8")
            (dst_empty / "ciktilar" / "analiz").mkdir(parents=True)
            copied = transfer_local_data(src, dst_empty)
            self.assertEqual(copied, 1)
            self.assertTrue((dst_empty / "ayarlar.json").is_file())

            (dst_file / "ciktilar" / "analiz").mkdir(parents=True)
            (dst_file / "ciktilar" / "analiz" / "old.md").write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                transfer_local_data(src, dst_file)

            dst_ui.mkdir()
            (dst_ui / "ui_settings.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                transfer_local_data(src, dst_ui)
