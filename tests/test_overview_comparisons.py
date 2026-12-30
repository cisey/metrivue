import unittest
from decimal import Decimal
from unittest.mock import MagicMock
from analytics_tool.overview import (build, demo, markdown, html_report, traffic_summary,
                                    revenue_summary, bar_fractions, loss_priority, metric_value)
from analytics_tool.overview_ui import OverviewTab
from analytics_tool.publisher import demo as publisher_demo
from analytics_tool.page_analysis import demo as page_demo
from analytics_tool.site_profiles import make_profile

PROP = "sc-domain:pilot.example"
BASE = "https://pilot.example/"
PROFILE = make_profile("Pilot", BASE, PROP, ad_account="accounts/pub-123", ad_domain="pilot.example")
DATES = ("2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14")


class OverviewComparisons(unittest.TestCase):
    def test_matched_only_totals_and_gross_loss(self):
        rows = [(BASE+"a", 100, 0, -100), (BASE+"b", 10, 30, 20),
                (BASE+"missing", 500, None, None), (BASE+"new", None, 800, None)]
        m = traffic_summary(rows, DATES)
        self.assertEqual((m["before"], m["current"], m["delta"]), (110, 30, -80))
        self.assertIn("2/4", m["note"])
        self.assertIn("Brüt kayıp 100, artış 20", m["note"])
        self.assertIn("Site toplamı değildir", m["note"])
        self.assertEqual(bar_fractions(m), (1.0, 30/110))
        self.assertEqual(traffic_summary(rows[2:], DATES)["current"], None)
        self.assertEqual(bar_fractions(traffic_summary(rows[2:], DATES)), None)

    def test_real_zero_distinct_from_unknown(self):
        m = traffic_summary([(BASE, 0, 0, 0)], DATES)
        self.assertEqual(bar_fractions(m), (0.0, 0.0))
        self.assertEqual(metric_value(m, "current"), "0 tıklama")
        self.assertEqual(metric_value(m, "percent"), "Bilinmiyor")

    def test_revenue_mismatch_and_warnings_no_chart(self):
        pub = publisher_demo()
        self.assertEqual(revenue_summary(pub)["percent"], -40)
        self.assertEqual(bar_fractions(revenue_summary(pub)), (1.0, 0.6))
        for current in ((Decimal(6), "EUR", False), (Decimal(6), "USD", True), (None, "USD", False)):
            pub["periods"] = (("a","b",current), ("c","d",(Decimal(10),"USD",False)))
            m = revenue_summary(pub)
            self.assertIsNone(m["delta"])
            self.assertIsNone(bar_fractions(m))
        pub["periods"] = (("a","b",(Decimal(-2),"USD",False)), ("c","d",(Decimal(10),"USD",False)))
        self.assertEqual(revenue_summary(pub)["delta"], -12)
        self.assertIsNone(bar_fractions(revenue_summary(pub)))

    def test_priority_and_exact_revenue_evidence(self):
        rows, _, currency = page_demo()
        traffic = dict(property=PROP, dates=DATES,
                       rows=[(BASE+"rehber", 1000, 500, -500), (BASE+"rehber?lang=en", 5, 4, -1)])
        report = build(PROFILE, traffic=traffic, page=dict(rows=rows, currency=currency,caption="Ayrı dönem"))
        losses = [r for r in report["actions"] if r[1]=="Search Console CSV"]
        self.assertEqual([r[0] for r in losses], [2,1])
        self.assertIn("8.25 USD", losses[0][3])
        self.assertIn("Ayrı dönem", losses[0][3])
        self.assertIn("gelir kaybı değil", losses[0][3])
        self.assertNotIn("tahmini gelir", losses[1][3])
        self.assertEqual(loss_priority(20,-6),2)
        self.assertEqual(loss_priority(2,-1),1)

    def test_outputs_show_separate_scope_and_scaled_bars(self):
        report = demo()
        self.assertEqual(len(report["comparisons"]),2)
        self.assertIn("Dönem karşılaştırmaları", markdown(report))
        html = html_report(report)
        self.assertIn("width:60.0000%", html)
        self.assertIn("Brüt kayıp 605, artış 30", html)
        self.assertIn("Site toplamı değildir", html)
        bad = publisher_demo()
        bad["account"]="different"
        self.assertFalse(build(PROFILE,publisher=bad)["comparisons"])

    def test_navigation_exact(self):
        tree = MagicMock()
        tree.get_children.return_value = ["a","b"]
        tree.item.side_effect = [(BASE+"rehber?m=1", "x"),(BASE+"rehber","y")]
        self.assertTrue(OverviewTab.select_exact_url(tree,BASE+"rehber"))
        tree.selection_set.assert_called_once_with("b")
        tree.see.assert_called_once_with("b")
        tree.reset_mock()
        tree.item.side_effect = [(BASE+"rehber?m=1", "x"),(BASE+"rehber","y")]
        self.assertFalse(OverviewTab.select_exact_url(tree,BASE+"rehber?lang=en"))
        tree.selection_set.assert_not_called()
