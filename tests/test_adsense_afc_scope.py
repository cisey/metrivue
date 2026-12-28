"""Offline AFC-only comparison: explicit filters, strict provenance and separate UI."""
from dataclasses import replace
from datetime import date
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import weekly
from analytics_tool.app import App
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.weekly_ui import WeeklyWindow, AFCWindow

DATES=("2026-11-01","2026-11-07","2026-11-08","2026-11-14")
PROFILE=persisted_profile(make_profile("Fixture","https://pilot.example/",
    ad_account="accounts/pub-123",ad_domain="pilot.example"))
RESOURCES=({}, {}, {"ad":PROFILE["ad_account"]}, {PROFILE["ad_account"]:[PROFILE["ad_domain"]]})


def response(start,end,amount="10", **overrides):
    cells=[{"value":str(v)} for v in (amount,100,200,5)]
    data={"headers":[{"name":m,"type":"METRIC_CURRENCY" if i==0 else "METRIC_TALLY"}
                     for i,m in enumerate(weekly.ADS)],
          "startDate":dict(year=start.year,month=start.month,day=start.day),
          "endDate":dict(year=end.year,month=end.month,day=end.day),
          "rows":[{"cells":cells}],"totals":{"cells":cells},"totalMatchedRows":"1"}
    data["headers"][0]["currencyCode"]="USD"
    data.update(overrides)
    return data


class AFCContractTests(unittest.TestCase):
    def setUp(self):
        self.client=MagicMock()
        self.generate=self.client.ads.accounts.return_value.reports.return_value.generate
        spans=weekly.periods(DATES)
        self.responses=[response(*span, amount=amount) for span,amount in zip(spans,("10","15"))]
        self.generate.return_value.execute.side_effect=self.responses

    def test_explicit_product_and_distinct_scope(self):
        pair=weekly.collect_afc(self.client, PROFILE, RESOURCES,DATES)
        self.assertEqual(self.generate.call_count,2)
        self.client.data.assert_not_called()
        self.client.sc.assert_not_called()
        for call in self.generate.call_args_list:
            args=call.kwargs
            self.assertEqual(args["filters"],["OWNED_SITE_DOMAIN_NAME==pilot.example","PRODUCT_CODE==AFC"])
            self.assertEqual(args["reportingTimeZone"],"ACCOUNT_TIME_ZONE")
            self.assertNotIn("dimensions", args)
        self.assertTrue(weekly.afc_pair_comparable(pair,PROFILE,DATES))
        self.assertEqual(weekly.difference(*pair,0),(5,50))
        self.assertEqual(pair[0].scope,weekly.afc_scope(PROFILE))
        self.assertEqual(pair[0].scope[-1],tuple(weekly.ADS))
        self.assertEqual(pair[0].period,DATES[:2])
        self.assertEqual(pair[1].period,DATES[2:])
        self.generate.return_value.execute.side_effect=None
        self.generate.return_value.execute.return_value=self.responses[0]
        ordinary=weekly.adsense(self.client,PROFILE,*weekly.periods(DATES)[0])
        self.assertEqual(self.generate.call_args.kwargs["filters"],["OWNED_SITE_DOMAIN_NAME==pilot.example"])
        self.assertEqual(ordinary.scope, (PROFILE["ad_account"],PROFILE["ad_domain"],"ACCOUNT_TIME_ZONE"))
        self.assertEqual(weekly.difference(ordinary,pair[1],0),(None,None))
        self.assertEqual(weekly.difference(pair[0],ordinary,0),(None,None))
        self.assertFalse(weekly.afc_pair_comparable((ordinary,pair[1]),PROFILE,DATES))

    def test_fail_closed_no_other_product_or_unmapped_query(self):
        for product in ("AFS","ALL","AFC,AFS","",True):
            with self.subTest(product=product):
                with self.assertRaises(ValueError):
                    weekly.adsense(self.client,PROFILE,*weekly.periods(DATES)[0],product=product)
        wrong=dict(PROFILE,url="https://other.example/")
        for profile,resources in ((PROFILE,({}, {}, {}, {})), (wrong,RESOURCES)):
            pair=weekly.collect_afc(self.client,profile,resources,DATES)
            self.assertFalse(weekly.afc_pair_comparable(pair,profile,DATES))
        self.generate.assert_not_called()

    def test_warnings_missing_or_ambiguous_metadata_suppress_comparison(self):
        for change in ({"warnings":["Some requested dimensions are incompatible"]},
                       {"warnings":""},{"warnings":None},{"endDate":None},
                       {"totalMatchedRows":"2"},{"totalMatchedRows":"0"},{"totalMatchedRows":None},
                       {"rows":[]}, {"headers":[{"name":x,"type":"METRIC_TALLY"} for x in weekly.ADS]},
                       {"headers":[dict(h,currencyCode="???") if i==0 else h for i,h in enumerate(self.responses[0]["headers"])]}):
            with self.subTest(change=change):
                self.generate.return_value.execute.side_effect=None
                self.generate.return_value.execute.return_value=dict(self.responses[0],**change)
                got=weekly.adsense(self.client,PROFILE,*weekly.periods(DATES)[0],product="AFC")
                self.assertNotEqual(got.quality,"Tam")
                self.assertFalse(got.scope)
                self.assertFalse(got.period)

    def test_two_period_evidence_currency_and_metric_identity(self):
        pair=weekly.collect_afc(self.client,PROFILE,RESOURCES,DATES)
        for changed in (replace(pair[1],currency="EUR"),
                        replace(pair[1],period=pair[0].period),
                        replace(pair[1],scope=(*pair[1].scope[:-1],("CLICKS",))),
                        replace(pair[1],scope=weekly.afc_scope(dict(PROFILE,ad_domain="other.example"))),
                        replace(pair[1],quality="Uyarılı / doğrulanmadı")):
            self.assertFalse(weekly.afc_pair_comparable((pair[0],changed),PROFILE,DATES))
            self.assertEqual(weekly.difference(pair[0],changed,0),(None,None))


class AFCTkTests(unittest.TestCase):
    def setUp(self):
        try:self.app=App()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        if self.app.active_profile() or self.app.connected:
            self.skipTest("Checkout must have no real account")
        self.app.ui_preferences["language"]="en"
        self.app.apply_appearance()

    def test_sample_no_afc_and_separate_real_dialog(self):
        app=self.app
        sample=WeeklyWindow(app,sample=True)
        self.assertFalse(hasattr(sample,"afc_button"))
        sample.destroy()
        app.connected=True
        app.busy=False
        app.client=MagicMock()
        app.props, app.sites, app.accts, app.ad_sites=RESOURCES
        with patch.object(app,"active_profile",return_value=PROFILE):
            win=WeeklyWindow(app,initial_dates=DATES)
            win.geometry("1020x650")
            win.bottom_tabs.select(win.revenue_tab)
            app.update()
            self.assertTrue(win.afc_button.winfo_ismapped())
            self.assertEqual(win.afc_button.cget("text"),"AdSense for Content (AFC)")
            broad=weekly.demo(DATES)
            win.last_results=broad
            win.last_dates=DATES
            pair=tuple(weekly.Total((n,100,200,5,n*10,2),"Tam","USD",
                      weekly.afc_scope(PROFILE),tuple(str(x) for x in span))
                       for n,span in zip((10,15),weekly.periods(DATES)))
            with patch("analytics_tool.weekly.collect_afc",return_value=pair) as fetch, \
                    patch("analytics_tool.weekly_ui.threading.Thread") as thread, \
                    patch.object(app,"after") as after, patch.object(app,"_set_busy"):
                win.afc_button.invoke()
                thread.call_args.kwargs["target"]()
                after.call_args.args[1]()
                fetch.assert_called_once()
            dialog=win.afc_window
            self.assertIsInstance(dialog,AFCWindow)
            self.assertEqual(len(dialog.table.get_children()),6)
            self.assertIn("AFC scope and both periods verified",dialog.status.get())
            self.assertIn("Not an all-product total",dialog.context.get())
            self.assertIs(win.last_results,broad)
            self.assertEqual(win.last_dates,DATES)
            self.assertFalse(hasattr(dialog,"export_button"))
            self.assertFalse(hasattr(dialog,"monitor_button"))
            for theme in ("light","dark"):
                app.ui_preferences["theme"]=theme
                app.apply_appearance()
                for size in ("760x450","320x360"):
                    dialog.geometry(size);app.update()
                    self.assertTrue(dialog.table.winfo_ismapped())
                    self.assertGreater(dialog.table.winfo_width(),100)
                    self.assertTrue(dialog.close_button.winfo_ismapped())
                    self.assertLessEqual(dialog.close_button.winfo_y()+dialog.close_button.winfo_height(),
                                         dialog.winfo_height())
            dialog.render((pair[0],replace(pair[1],scope=())))
            self.assertFalse(dialog.table.get_children())
            self.assertIn("comparison not shown",dialog.status.get())
            dialog.render(("bad",))
            self.assertFalse(dialog.table.get_children())
            win.dates[0].set("2026-10-31")
            self.assertIsNone(win.afc_window)
            self.assertFalse(dialog.winfo_exists())
            win.destroy()
