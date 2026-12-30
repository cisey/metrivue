"""Offline regressions at the public report, export and tracking boundaries."""
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock

from analytics_tool import page_analysis, publisher, weekly
from analytics_tool.exporters import export_table_csv
from analytics_tool.google_api import GoogleClient
from analytics_tool.site_profiles import make_profile
from analytics_tool.tracking import History


def api_date(day):
    return dict(year=day.year, month=day.month, day=day.day)


class ReportContracts(unittest.TestCase):
    def setUp(self):
        self.client = GoogleClient(data=MagicMock(), sc=MagicMock(), ads=MagicMock())
        self.ga = self.client.data.properties.return_value.runReport.return_value.execute
        self.sc = self.client.sc.searchanalytics.return_value.query.return_value.execute
        self.ads = self.client.ads.accounts.return_value.reports.return_value.generate.return_value.execute
        self.profile = make_profile("Sample", "https://pilot.example/",
                                    ad_account="accounts/pub-123", ad_domain="pilot.example")
        self.span = (date(2025, 1, 8), date(2025, 1, 14))
        self.old = publisher.previous_period(*self.span)
        self.header = dict(name="ESTIMATED_EARNINGS", currencyCode="USD")
        self.ad = dict(headers=[self.header], startDate=api_date(self.span[0]), endDate=api_date(self.span[1]),
                       totals=dict(cells=[dict(value="0")]))
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_unverified_revenue_cannot_trigger_drop_or_replace_history(self):
        history = History(self.folder / "test.sqlite3")
        def save(value):
            return history.import_metrics(self.profile, publisher=dict(
                site=self.profile["ad_domain"], account=self.profile["ad_account"],
                periods=[(*map(str, self.span), value)]))

        self.ads.return_value = self.ad
        real_zero, _ = publisher.report(self.client, self.profile, *self.span)
        self.assertEqual(publisher.income_change(real_zero, (Decimal(10), "USD", False)), -100)
        self.assertEqual(save(real_zero), 1)
        for invalid in (dict(totalMatchedRows="0"), dict(startDate=api_date(self.old[0])),
                        dict(endDate=None), dict(headers=[dict(self.header, currencyCode="???")]),
                        dict(rows=[self.ad["totals"]] * 2), dict(totalMatchedRows="2")):
            with self.subTest(invalid=invalid):
                self.ads.return_value = dict(self.ad, **invalid)
                current, _ = publisher.report(self.client, self.profile, *self.span)
                before = (Decimal(10), current[1], False)
                self.assertIsNone(publisher.income_change(current, before))
                self.assertNotIn("GELİR DÜŞÜŞÜ", publisher.comparison(current, before))
                self.assertEqual(save(current), 0)
        self.ads.return_value = dict(self.ad, totalMatchedRows="0")
        self.assertIsNone(publisher.report(self.client, self.profile, *self.span)[0][0])
        self.assertEqual(len(history.series(self.profile)), 1)

    def test_wrong_period_not_attributed_to_selected_page_or_breakdown(self):
        today = datetime.now(timezone.utc).date()
        days = (today - timedelta(days=12), today - timedelta(days=5))
        self.ads.return_value = dict(self.ad, headers=[dict(name="PAGE_URL"), self.header],
                                     rows=[dict(cells=[dict(value=self.profile["url"]), dict(value="1")])])
        rows, states, _ = page_analysis.collect(self.client, self.profile, (None, None, "a", "pilot.example"),
                                                *days, self.folder / "absent.sqlite")
        self.assertIsNone(rows[0]["earnings"])
        self.assertIn("dönem", states["AdSense"])
        result, _ = publisher.report(self.client, self.profile, *days, "PAGE_URL")
        self.assertEqual(result, [])

    def test_missing_both_dates_is_unverified_even_for_weekly_totals(self):
        self.ads.return_value = dict(headers=[self.header] + [dict(name=m) for m in weekly.ADS[1:]],
                                     totals=dict(cells=[dict(value="1")] * 4))
        result = weekly.adsense(self.client, self.profile, *self.span)
        self.assertNotEqual(result.quality, "Tam")

    def test_detailed_adsense_short_cells_do_not_shift_or_abort(self):
        rep = dict(dims=[], mets=[("ESTIMATED_EARNINGS", "Income", "money"), ("CLICKS", "Clicks", "int")])
        self.ads.return_value = dict(self.ad, headers=[self.header, dict(name="CLICKS")])
        table = self.client.make_ad(rep, "accounts/pub-123", self.span, None)
        self.assertEqual([row[1] for row in table["rows"]], ["", ""])
        self.assertTrue(table["notes"])

    def test_detailed_adsense_no_matches_or_date_mismatch(self):
        rep = dict(dims=[], mets=[("ESTIMATED_EARNINGS", "Income", "money")])
        for invalid in (dict(totalMatchedRows="0"), dict(endDate=api_date(self.old[1])), dict(startDate=None)):
            with self.subTest(invalid=invalid):
                self.ads.return_value = dict(self.ad, **invalid)
                table = self.client.make_ad(rep, "accounts/pub-123", self.span, None)
                self.assertEqual(table["rows"][0][1], "")

    def test_ga_never_guesses_current_period_or_overwrites_duplicate(self):
        def row(period, value):
            return dict(dimensionValues=[dict(value=period)], metricValues=[dict(value=value)])
        for rows in ([row("other", "0")], [row("cur", "0"), row("cur", "1")],
                     [dict(metricValues=[dict(value="0")])]):
            with self.subTest(rows=rows):
                self.ga.return_value = dict(dimensionHeaders=[dict(name="dateRange")],
                                            rows=[row("prev", "10"), *rows])
                table = self.client.make_ga(dict(dims=[], mets=["sessions"]), "properties/1", self.span, self.old)
                self.assertEqual(table["rows"][0][1:], ["", "10", None])
                self.assertTrue(table["notes"])

    def test_ga_bad_shape_keeps_unambiguous_rows_and_real_zero(self):
        rep = dict(dims=["country"], mets=["sessions", "activeUsers"])
        valid = dict(dimensionValues=[dict(value="A")], metricValues=[dict(value="0"), dict(value="0")])
        partial = dict(dimensionValues=[dict(value="B")], metricValues=[dict(value="8")])
        self.ga.return_value = dict(rows=[valid, partial])
        table = self.client.make_ga(rep, "properties/1", self.span, None)
        self.assertEqual(table["rows"], [["A", 0, 0]])
        self.assertTrue(table["notes"])
        self.ga.return_value = dict(metricHeaders=[dict(name=m) for m in reversed(rep["mets"])], rows=[valid])
        self.assertFalse(self.client.make_ga(rep, "properties/1", self.span, None)["rows"])

    def test_search_console_short_keys_do_not_shift_clicks_into_csv_page(self):
        rep = dict(dims=["query", "page"])
        row = dict(keys=["=1+1", "https://pilot.example/"], clicks=0, impressions=10, ctr=0, position=1.25)
        self.sc.side_effect = [dict(rows=[row, dict(row, keys=["bad"], clicks=48)]),
                               dict(rows=[dict(row, clicks=10)])]
        table = self.client.make_sc(rep, "sc-domain:pilot.example", self.span, self.old)
        self.assertEqual(len(table["rows"]), 1)
        self.assertIsNone(table["rows"][0][-1])
        self.assertTrue(table["notes"])
        path = self.folder / "out.csv"
        export_table_csv(table, str(path))
        with path.open(encoding="utf-8-sig", newline="") as f:
            header, data = csv.reader(f, delimiter=";")
        self.assertEqual(len(header), len(data))
        self.assertEqual(data[:3], ["'=1+1", "https://pilot.example/", "0"])
        self.assertEqual(data[5], "1,25")

    def test_conflicting_totals_never_override_an_aggregate_row(self):
        self.ads.return_value = dict(self.ad, totalMatchedRows="1", rows=[dict(cells=[dict(value="10")])])
        current, _ = publisher.report(self.client, self.profile, *self.span)
        self.assertIsNone(publisher.income_change(current, (Decimal(10), "USD", False)))
        rep = dict(dims=[], mets=[("ESTIMATED_EARNINGS", "Income", "money")])
        self.assertFalse(self.client.ad_rows("accounts/pub-123", rep, *self.span))
        rest = [dict(value="100")] * 3
        self.ads.return_value = dict(self.ad, headers=[self.header] + [dict(name=m) for m in weekly.ADS[1:]],
                                     totalMatchedRows="1", rows=[dict(cells=[dict(value="10"), *rest])],
                                     totals=dict(cells=[dict(value="0"), *rest]))
        result = weekly.adsense(self.client, self.profile, *self.span)
        self.assertNotEqual(result.quality, "Tam")
        self.assertFalse(result.scope)

    def test_detailed_adsense_valid_zero_and_truncation(self):
        rep = dict(dims=["DATE"], mets=[("ESTIMATED_EARNINGS", "Income", "money")])
        payload = dict(self.ad, headers=[dict(name="DATE"), self.header],
                       rows=[dict(cells=[dict(value="2025-01-08"), dict(value="0")])])
        for count, incomplete in (("1", False), ("2", True)):
            self.ads.return_value = dict(payload, totalMatchedRows=count)
            result = self.client.ad_rows("accounts/pub-123", rep, *self.span, ad_site="pilot.example")
            self.assertEqual(result, {("2025-01-08",): [0]})
            self.assertEqual(result.incomplete, incomplete)
            self.assertEqual(result.currency, "USD")

    def test_ga_consistent_dual_rows_support_date_range_first(self):
        rep = dict(dims=["country"], mets=["sessions"])
        payload = dict(dimensionHeaders=[dict(name="dateRange"), dict(name="country")],
                       metricHeaders=[dict(name="sessions")],
                       rows=[dict(dimensionValues=[dict(value=name), dict(value="A")],
                                  metricValues=[dict(value=v)]) for name, v in (("prev", "10"), ("cur", "0"))])
        for count, delta in ((2, -100), (1, None), (3, None)):
            self.ga.return_value = dict(payload, rowCount=count)
            table = self.client.make_ga(rep, "properties/1", self.span, self.old)
            self.assertEqual(table["rows"], [["A", 0, 10, delta]])

    def test_gsc_invalid_metrics_and_duplicate_rows_never_overwrite_valid_zero(self):
        base = dict(keys=["A"], clicks=0, impressions=12, ctr=0, position=1)
        other = dict(base, keys=["B"])
        self.sc.return_value = dict(rows=[base, other, dict(other, clicks=4), other,
                                          dict(base, keys=["C"], clicks=True, position=0, ctr=1.2)])
        rows = self.client.sc_rows("sc-domain:pilot.example", dict(dims=["query"]), *self.span)
        self.assertEqual(rows, {("A",): [0, 12, 0, 1], ("C",): [None, 12, None, None]})
        self.assertTrue(rows.incomplete)
