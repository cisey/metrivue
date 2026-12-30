"""Offline mathematical and actual Tk entry-point checks."""
import csv
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
import io
import random
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import revenue_change as rc, weekly, weekly_report
from analytics_tool.appearance import translate
from analytics_tool.app import App
from analytics_tool.site_profiles import make_profile

DATES = ("2024-03-03", "2024-03-09", "2024-03-10", "2024-03-16")
PROFILE = make_profile("Test", "https://site.example/", "sc-domain:site.example",
                       "properties/12", "accounts/pub-123", "site.example")
SCOPE = (PROFILE["ad_account"], PROFILE["ad_domain"], "ACCOUNT_TIME_ZONE")


def pair(old, new, currency="USD"):
    return tuple(weekly.Total(tuple(row), currency=currency, scope=SCOPE, period=dates)
                 for row, dates in ((old, DATES[:2]), (new, DATES[2:])))


def check(old, new):
    return rc.evaluate(pair(old, new), PROFILE, DATES)


class RevenueMath(unittest.TestCase):
    def test_exact_conservation_reversal_and_signs(self):
        a = (12, 1200, 2400)
        b = (9, 1500, 2700)
        r = check(a, b)
        self.assertEqual(r.delta, -3)
        self.assertEqual(r.contributions, (Fraction(143,60), Fraction(-67,60), Fraction(-64,15)))
        self.assertEqual(sum(r.contributions), r.delta)
        self.assertEqual(check(b, a).contributions, tuple(-x for x in r.contributions))
        self.assertEqual(check(a, a).contributions, (0, 0, 0))
        rng = random.Random(21)
        for _ in range(100):
            old, new = [tuple([Decimal(rng.randrange(400))/1000, rng.randrange(1,200), rng.randrange(1,400)])
                        for j in range(2)]
            r = check(old, new)
            self.assertEqual(sum(r.contributions), r.delta)
            self.assertEqual(check(new, old).contributions, tuple(-x for x in r.contributions))

    def test_only_one_factor_changes(self):
        self.assertEqual(check((1,10,20),(2,20,40)).contributions,(1,0,0))
        self.assertEqual(check((1,10,20),(2,10,40)).contributions,(0,1,0))
        self.assertEqual(check((1,10,20),(2,10,20)).contributions,(0,0,1))

    def test_missing_negative_fractional_counts_zero_and_tiny_units(self):
        for old in ((None,10,20),(-1,10,20),(1,-1,20),(1,10,2.3),(True,10,20),
                    (1,False,20),(1,0,2),(1,10,0),("bad",10,20)):
            self.assertFalse(check(old,(1,10,20)).contributions,old)
        for old in ((0,0,0),(0,10,0)):
            r=check(old,(1,10,20))
            self.assertEqual((r.status,r.delta,r.contributions),(rc.ZERO,1,()))
        r=check((0,10,20),(0,20,40))
        self.assertEqual(r.contributions,(0,0,0))
        r=check((0,10,20),(Decimal("1e-30"),10,20))
        self.assertEqual(r.contributions,(0,0,Fraction(1,10**30)))
        self.assertNotEqual(rc.display(r.delta,"USD"),"0 USD")
        self.assertEqual(rc.display(None,"USD"),"-")

    def test_incomplete_scope_period_currency_and_sample_isolation(self):
        p=pair((1,10,20),(2,10,20))
        for item in (replace(p[0],quality="Eksik"),replace(p[0],quality="Uyarılı / doğrulanmadı"),
                     replace(p[0],scope=()),replace(p[0],period=DATES[2:]),
                     replace(p[0],currency="TRY"),replace(p[0],currency="usd"),
                     replace(p[0],scope=("wrong",*SCOPE[1:]))):
            self.assertFalse(rc.evaluate((item,p[1]),PROFILE,DATES).contributions)
        for profile in ({}, dict(PROFILE,url="https://wrong.example/"),
                        dict(PROFILE,ad_domain="other.example"),dict(PROFILE,ad_account="wrong")):
            self.assertFalse(rc.evaluate(p,profile,DATES).contributions)
        for dates in (DATES[:3]+("2024-03-17",),DATES[2:]+DATES[:2]):
            self.assertFalse(rc.evaluate(p,PROFILE,dates).contributions)
        sample=weekly.demo(DATES)["AdSense"]
        self.assertTrue(rc.evaluate(sample,{},DATES,True).contributions)
        self.assertFalse(rc.evaluate(sample,PROFILE,DATES).contributions)
        self.assertFalse(rc.evaluate(p,PROFILE,DATES,True).contributions)

    def test_response_provenance_strict_dates_counts_and_units(self):
        start,end=weekly.periods(DATES)[0]
        client=MagicMock()
        call=client.ads.accounts.return_value.reports.return_value.generate
        response=dict(headers=[dict(name=n, type="METRIC_CURRENCY" if i==0 else "METRIC_TALLY")
                               for i,n in enumerate(weekly.ADS)],
                      totalMatchedRows="1",
                      rows=[dict(cells=[dict(value=x) for x in ("1","10","20","0")])],
                      totals=dict(cells=[dict(value=x) for x in ("1","10","20","0")]),
                      startDate=dict(year=start.year,month=start.month,day=start.day),
                      endDate=dict(year=end.year,month=end.month,day=end.day))
        response["headers"][0]["currencyCode"]="USD"
        call.return_value.execute.return_value=response
        get=lambda: weekly.adsense(client,PROFILE,start,end)
        self.assertEqual(get().scope,SCOPE)
        self.assertEqual(get().period,DATES[:2])
        self.assertEqual(call.call_args.kwargs["filters"],["OWNED_SITE_DOMAIN_NAME==site.example"])
        for key, val in (("startDate",None),("startDate",dict(year=2024,month=3,day=True)),
                         ("endDate",dict(year=2024,month=3,day=10)),
                         ("rows",[dict(cells=[dict(value=x) for x in ("2","10","20","0")])])):
            with patch.dict(response,{key:val}):
                got=get()
                self.assertFalse(got.scope)
        with patch.dict(response["headers"][1],type="METRIC_CURRENCY"):
            self.assertFalse(get().scope)

    def test_report_bilingual_sample_and_existing_layout(self):
        for lang in ("tr","en"):
            tr=lambda t:translate(t,lang)
            data=weekly_report.build_data({},DATES,weekly.demo(DATES),sample=True)
            self.assertEqual(data["revenue_analysis"].delta,-3)
            md=weekly_report.markdown(data,tr)
            self.assertIn(tr(rc.LABEL),md)
            self.assertIn(weekly_report.md_cell(tr(rc.NOTICE)),md)
            parsed=list(csv.reader(io.StringIO(weekly_report.csv_text(data,tr,decimal_separator=",")),delimiter=";"))
            self.assertIn([tr(rc.LABEL)],parsed)
            self.assertTrue(any(r and r[0]==tr(rc.TOTAL) and r[-1].endswith("-3 USD") for r in parsed))
            self.assertTrue(any(r==[tr("Metrikler")] for r in parsed))
            self.assertIn("TEMSİLİ",md)


class RevenueTk(unittest.TestCase):
    def test_real_entrypoint_sample_and_compact_layout(self):
        try:
            app=App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.overview_tab.show_weekly()
        app.update()
        weekly_window=app.overview_tab.weekly
        weekly_window.example()
        app.update()
        window=next(w for w in weekly_window.winfo_children() if isinstance(w,type(weekly_window)))
        for width,height in ((1020,800),(840,650),(760,520)):
            window.geometry(f"{width}x{height}+0+0")
            for lang in ("tr","en"):
                for theme in ("light","dark"):
                    app.ui_preferences.update(language=lang,theme=theme)
                    app.apply_appearance()
                    window.bottom_tabs.select(window.bottom_tabs.tabs()[-1])
                    app.update()
                    tree=window.revenue_table
                    self.assertEqual(len(tree.get_children()),4)
                    self.assertTrue(tree.winfo_ismapped())
                    self.assertGreater(tree.winfo_height(),24)
                    self.assertLessEqual(tree.winfo_rootx()+tree.winfo_width(),window.winfo_rootx()+window.winfo_width())
                    self.assertIn(translate(rc.NOTICE,lang),window.revenue_status.get())
                    self.assertEqual(window.bottom_tabs.tab(window.bottom_tabs.tabs()[-1],"text"),translate(rc.LABEL,lang))
                    self.assertEqual(tree.item(tree.get_children()[0],"values")[0],translate(rc.FACTORS[0],lang))
        window.changed()
        self.assertEqual(window._revenue.status,rc.PENDING)
        self.assertTrue(all(row[-1]=="-" for row in [tree.item(i,"values") for i in tree.get_children()]))
        window.destroy()
        weekly_window.destroy()


if __name__ == "__main__":
    unittest.main()
