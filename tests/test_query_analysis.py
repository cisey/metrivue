import unittest
from datetime import date
from unittest.mock import MagicMock

from analytics_tool.query_analysis import fetch_query_comparison, sample_comparison, values, parse_rows
from analytics_tool.traffic_loss import SAMPLE_DATES


class QueryAnalysisTests(unittest.TestCase):
    def test_two_exact_page_requests_and_unknown_values(self):
        client = MagicMock()
        query = client.sc.searchanalytics.return_value.query
        query.return_value.execute.side_effect = [
            {"rows": [{"keys": ["same"], "clicks": 12, "impressions": 100, "ctr": .12, "position": 4},
                      {"keys": ["old"], "clicks": 7}]},
            {"rows": [{"keys": ["same"], "clicks": 0, "impressions": 100, "ctr": 0, "position": 8},
                      {"keys": ["new"], "clicks": 2}]}
        ]
        url = "https://example.com/post?m=1"
        rows, counts = fetch_query_comparison(client, "sc-domain:example.com", url, SAMPLE_DATES, today=date(2026, 12, 22))
        self.assertEqual(counts, (2, 2))
        self.assertEqual(query.call_count, 2)
        for call, (start, end) in zip(query.call_args_list, (SAMPLE_DATES[:2], SAMPLE_DATES[2:])):
            self.assertEqual(call.kwargs["siteUrl"], "sc-domain:example.com")
            body = call.kwargs["body"]
            self.assertEqual((body["startDate"], body["endDate"]), (start, end))
            self.assertEqual(body["dimensions"], ["query"])
            self.assertEqual(body["dataState"], "final")
            self.assertEqual(body["aggregationType"], "auto")
            self.assertEqual(body["dimensionFilterGroups"][0]["filters"], [
                {"dimension": "page", "operator": "equals", "expression": url}])
        self.assertEqual(rows[0][0], "same")
        self.assertEqual(rows[0][3], (-12, 0, -.12, 4))
        self.assertTrue(all(r[3][0] is None for r in rows[1:]))
        self.assertIn("-12.00 pp", values(rows[0]))
        self.assertIn("Bilinmiyor", values(rows[1]))

    def test_refuses_outside_scope_or_recent_period_before_request(self):
        client = MagicMock()
        for url, today in (("https://elsewhere.com/post", date(2026, 12, 22)),
                           ("https://example.com/post", date(2026, 11, 15))):
            with self.assertRaises(ValueError):
                fetch_query_comparison(client, "sc-domain:example.com", url, SAMPLE_DATES, today=today)
        client.sc.searchanalytics.assert_not_called()

    def test_duplicate_invalid_and_missing_position(self):
        for rows in ([{"keys": ["q"]}, {"keys": ["q"]}],
                     [{"keys": ["q"], "clicks": -1}],
                     [{"keys": ["q"], "ctr": 1.1}],
                     [{"keys": ["q"], "position": float("nan")}]):
            with self.assertRaises(ValueError):
                parse_rows({"rows": rows})
        self.assertEqual(parse_rows({"rows": [{"keys": ["q"], "position": 0}]}),
                         {"q": (None, None, None, None)})

    def test_sample_is_offline_and_nonzero_unknown_distinguished(self):
        rows, counts = sample_comparison()
        self.assertEqual(counts, (2, 2))
        self.assertEqual(rows[0][3][0], -50)
        self.assertEqual(len(values(rows[0])), 13)
        self.assertIsNone(rows[-1][3][0])
