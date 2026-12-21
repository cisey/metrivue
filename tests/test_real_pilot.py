import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
from analytics_tool.app import App
from analytics_tool.exporters import build_markdown_report
from analytics_tool.formatting import ReportRows, compose, match_site_to_prop
from analytics_tool.google_api import GoogleClient

class RealPilotTests(unittest.TestCase):
    def test_centered_summary_columns(self):
        app = Mock()
        app.ui_preferences = {"language": "tr"}
        table = {"cols": [("Metrik", "text"), ("Bu dönem", "text"), ("Önceki dönem", "text"), ("Değişim", "delta")],
                 "rows": [["Oturum", "120", "100", 20]], "summary": True}
        app.tree = MagicMock()
        with patch("analytics_tool.app.localize"):
            App.render(app, table)
        for header, column in zip(app.tree.heading.call_args_list, app.tree.column.call_args_list):
            self.assertEqual(header.kwargs["anchor"], column.kwargs["anchor"])
        self.assertEqual([c.kwargs["anchor"] for c in app.tree.column.call_args_list], ["w", "center", "center", "center"])

    def test_nested_navigation(self):
        app = Mock()
        target = SimpleNamespace(master=app.traffic_group)
        App.open_section(app, target)
        app.tabs.select.assert_called_once_with(app.traffic_group)
        app.traffic_group.select.assert_called_once_with(target)

    def test_full_markdown(self):
        rows = [[f"day-{i}", i] for i in range(365)]
        md = build_markdown_report({"T": {"cols": [("Day", "text"), ("Clicks", "int")], "rows": rows}},
                                   ["T"], {"s": "2025-01-01", "e": "2025-12-31"})
        self.assertIn("day-364", md)
        self.assertNotIn("ilk 200", md)

    def test_currency(self):
        cur = ReportRows(currency="TRY"); cur[()] = [20]
        prev = ReportRows(currency="USD"); prev[()] = [10]
        rep = {"dims": []}
        self.assertIsNone(compose(rep, [], [("Kazanç", "money")], cur, prev)["rows"][0][-1])
        prev.currency = "TRY"
        self.assertEqual(compose(rep, [], [("Kazanç", "money")], cur, prev)["rows"][0][-1], 100)

    def test_adsense_unit_retry_keeps_scope(self):
        client = GoogleClient()
        exc = ValueError("The combination of requested dimensions is unavailable.")
        exc.resp = SimpleNamespace(status=400)
        rows = ReportRows(currency="TRY"); rows[("unit",)] = [20]
        client.ad_rows = Mock(side_effect=[exc, rows])
        day = date(2025, 12, 1)
        rep = {"dims": ["AD_UNIT_NAME"], "mets": [("ESTIMATED_EARNINGS", "Kazanç", "money")]}
        table = client.make_ad(rep, "acct", (day, day), None, "example.com")
        self.assertEqual(table["cols"][0][0], "Reklam birimi kimliği")
        self.assertEqual([call.kwargs["ad_site"] for call in client.ad_rows.call_args_list], ["example.com"]*2)
        self.assertEqual(client.ad_rows.call_args.args[1]["dims"], ["AD_UNIT_ID"])
        client.ad_rows = Mock(side_effect=[exc, exc])
        self.assertTrue(client.make_ad(rep, "acct", (day, day), None, "example.com")["error"])

    def test_https_preference(self):
        self.assertEqual(match_site_to_prop("example GA4", ["http://example.com/", "https://example.com/"]), "https://example.com/")

if __name__ == "__main__":
    unittest.main()
