import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from analytics_tool.publisher import collect, comparison, policies, previous_period, report
from analytics_tool.site_profiles import make_profile

PROFILE = make_profile("Pilot", "https://www.pilot.example/", ad_account="accounts/pub-123", ad_domain="pilot.example")
START, END = date(2026, 11, 8), date(2026, 11, 14)


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.client = SimpleNamespace(ads=MagicMock())
        self.accounts = self.client.ads.accounts.return_value

    def test_policy_scope_and_pagination(self):
        listing = self.accounts.policyIssues.return_value.list
        listing.return_value.execute.side_effect = [
            {"policyIssues": [{"site": "other.example"}, {"site": "other.pilot.example"}], "nextPageToken": "2"},
            {"policyIssues": [{"site": "www.pilot.example", "uri": "www.pilot.example/a", "action": "WARNED",
                               "policyTopics": [{"topic": "test", "type": "POLICY"}]}]}]
        rows, status = policies(self.client, PROFILE)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:4], ("www.pilot.example/a", "—", "WARNED", "test (POLICY)"))
        self.assertEqual(listing.call_args.kwargs["pageToken"], "2")
        self.assertEqual(listing.call_args.kwargs["parent"], PROFILE["ad_account"])

    def test_empty_is_not_guarantee_and_page_cap(self):
        self.accounts.policyIssues.return_value.list.return_value.execute.return_value = {"nextPageToken": "more"}
        rows, status = policies(self.client, PROFILE)
        self.assertEqual(rows, [])
        self.assertIn("garantisi değil", status)
        self.assertIn("eksik", status)
        self.assertEqual(self.accounts.policyIssues.return_value.list.call_count, 10)

    def test_independent_reports_and_scope(self):
        self.accounts.policyIssues.return_value.list.return_value.execute.return_value = {}
        generate = self.accounts.reports.return_value.generate
        def response(**kwargs):
            dim = kwargs.get("dimensions", [])
            if dim == ["TRAFFIC_SOURCE_NAME"]:
                raise RuntimeError("unsupported")
            header = {"name": "ESTIMATED_EARNINGS", "currencyCode": "USD"}
            data = {"headers": [{"name": dim[0]}, header], "rows": [{"cells": [{"value": "Group"}, {"value": "0"}]}]} if dim else {
                "headers": [header], "totals": {"cells": [{"value": "6" if kwargs["startDate_day"] == 8 else "10"}]}}
            for key in ("startDate", "endDate"):
                data[key] = {part: kwargs[key + "_" + part] for part in ("year", "month", "day")}
            return SimpleNamespace(execute=lambda: data)
        generate.side_effect = response
        result = collect(self.client, PROFILE, (None, None, "account", "pilot.example"), START, END)
        self.assertEqual(len(result["breakdown"]), 2)
        self.assertIn("0.00 USD", result["breakdown"][0])
        self.assertIn("Alınamadı", result["statuses"]["Trafik kaynağı"])
        self.assertIn("-40.00%", result["comparison"])
        self.assertEqual(generate.call_count, 5)
        for call in generate.call_args_list:
            self.assertEqual(call.kwargs["filters"], ["OWNED_SITE_DOMAIN_NAME==pilot.example"])
            self.assertEqual(call.kwargs["account"], PROFILE["ad_account"])
        self.assertEqual(previous_period(START, END), (date(2026, 11, 1), date(2026, 11, 7)))
        with self.assertRaises(ValueError):
            collect(self.client, PROFILE, (None, None, "account", "other.example"), START, END)
        self.assertEqual(generate.call_count, 5)

    def test_empty_and_incomplete_aggregate(self):
        generate = self.accounts.reports.return_value.generate
        generate.return_value.execute.return_value = {"headers": [{"name": "ESTIMATED_EARNINGS", "currencyCode": "USD"}], "rows": []}
        generate.return_value.execute.return_value.update(
            startDate=dict(year=2026, month=11, day=8), endDate=dict(year=2026, month=11, day=14))
        value, _ = report(self.client, PROFILE, START, END)
        self.assertEqual(value, (None, "USD", False))
        generate.return_value.execute.return_value["totals"] = {"cells": [{"value": "0"}]}
        generate.return_value.execute.return_value["warnings"] = ["partial"]
        value, _ = report(self.client, PROFILE, START, END)
        self.assertEqual(value, (Decimal(0), "USD", True))

    def test_comparison_guardrails(self):
        curr = (Decimal(0), "USD", False)
        self.assertIn("-100.00%", comparison(curr, (Decimal(10), "USD", False)))
        for prev in [(None, "USD", False), (Decimal(10), "EUR", False), (Decimal(10), "USD", True)]:
            self.assertIn("hesaplanamadı", comparison(curr, prev))
            self.assertNotIn("GELİR DÜŞÜŞÜ", comparison(curr, prev))
        self.assertIn("Yüzde değişim bilinmiyor", comparison(curr, curr))


if __name__ == "__main__":
    unittest.main()
