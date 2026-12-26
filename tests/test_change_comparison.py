"""Offline date, provenance, export and actual Tk acceptance."""
import csv
import io
import tkinter as tk
import unittest
from datetime import date,timedelta
from dataclasses import replace
from unittest.mock import MagicMock,patch
from analytics_tool import change_comparison as cc, weekly, weekly_report
from analytics_tool.app import App
from analytics_tool.appearance import translate
from analytics_tool.google_api import GoogleClient

P={"name":"Test","url":"https://site.example/","ga":"properties/123","sc":"sc-domain:site.example","ad_account":"accounts/pub-1","ad_domain":"site.example"}
DAY=date(2024,4,30)
E=cc.Event(("note","1"),"2024-02-29","user","Reklam","=SUM(1,1)")

class ChangeMath(unittest.TestCase):
    def test_inclusive_windows_leap_and_wait(self):
        for n in cc.DAYS:
            for wait in cc.BUFFERS:
                w=cc.window(E,n,wait,today=DAY)
                a,b,c,d=map(date.fromisoformat,w.dates)
                self.assertEqual((b-a).days+1,n)
                self.assertEqual((d-c).days+1,n)
                self.assertEqual(b,date(2024,2,28))
                self.assertEqual(c,date(2024,2,29)+timedelta(days=wait+1))
                self.assertTrue(w.ready(DAY))
        w=cc.window(E,7,2,today=DAY)
        self.assertEqual(w.dates,("2024-02-22","2024-02-28","2024-03-03","2024-03-09"))
        self.assertFalse(w.ready(date(2024,3,12)))
        self.assertTrue(w.ready(date(2024,3,13)))
        for bad in (True,6,29):
            with self.assertRaises(ValueError):cc.window(E,bad,0,today=DAY)
        with self.assertRaises(ValueError):cc.window(E,7,4,today=DAY)
        with self.assertRaises(ValueError):cc.window(replace(E,day="2024-04-31"),7,today=DAY)
        with self.assertRaises(ValueError):cc.window(replace(E,day="2024-05-01"),7,today=DAY)

    def test_utc_event_identity_date_and_invalid_naive(self):
        events=[{"kind":"Teknik olay","dedup_key":"x","event_time":"2024-03-01T01:30:00+03:00","summary":"test"},
                {"kind":"Teknik olay","dedup_key":"y","event_time":"2024-03-01T01:30:00","summary":"invalid"}]
        options=cc.event_options({1:("2024-03-01","Tema","same"),2:("2024-03-01","Tema","same")},events,{},sample=True,today=DAY)
        event=next(x for x in options if x.key==("utc","x"))
        self.assertEqual(event.day,"2024-02-29");self.assertEqual(event.basis,"utc")
        self.assertEqual(event.instant,"2024-02-29T22:30:00+00:00")
        self.assertNotIn(("utc","y"),[x.key for x in options])
        self.assertNotEqual(options[1].key,options[2].key)
        with self.assertRaises(ValueError):cc.window(replace(event,day="2024-03-01"),7,today=DAY)

    def test_scope_quality_sample_zero_and_currency(self):
        w=cc.window(E,7,2,today=DAY)
        data=weekly.demo(w.dates)
        self.assertTrue(all(t.quality=="Tam" for pair in cc.project_results(data,{},w.dates,True).values() for t in pair))
        self.assertTrue(all(t.quality!="Tam" for pair in cc.project_results(data,P,w.dates,False).values() for t in pair))
        scopes={"GA4":(P["ga"],"all","property_time","Europe/Istanbul",tuple(weekly.GA)),
                "GSC":(P["sc"],"web","final","byProperty","PT","overall"),
                "AdSense":(P["ad_account"],P["ad_domain"],"ACCOUNT_TIME_ZONE")}
        real={source:tuple(replace(t,scope=scopes[source]) for t in pair) for source,pair in data.items()}
        good=cc.project_results(real,P,w.dates)
        self.assertEqual(good["GA4"][0].value(1),920)
        self.assertEqual(good["AdSense"][1].value(4),6)
        for source in real:
            bad=dict(real);a,b=real[source]
            for invalid in (replace(a,scope=("wrong",)),replace(a,period=w.dates[2:]),replace(a,quality="Eksik")):
                bad[source]=(invalid,b)
                self.assertIsNone(cc.project_results(bad,P,w.dates)[source][0].value(0))
        ga0,ga1=real["GA4"];real["GA4"]=(replace(ga0,values=(0,0,0)),ga1)
        self.assertEqual(cc.project_results(real,P,w.dates)["GA4"][0].value(0),0)
        self.assertIsNone(weekly.difference(*cc.project_results(real,P,w.dates)["GA4"],0)[1])
        a,b=real["AdSense"];real["AdSense"]=(a,replace(b,currency="EUR"))
        self.assertIsNone(cc.project_results(real,P,w.dates)["AdSense"][0].value(0))

    def test_actual_ga_request_strict_provenance_and_exact_big_int(self):
        w=cc.window(E,7,0,today=DAY); spans=weekly.periods(w.dates)
        data=MagicMock();client=GoogleClient(data=data)
        api=data.properties.return_value.runReport
        resp={"dimensionHeaders":[{"name":"dateRange"}],"metricHeaders":[{"name":m,"type":"TYPE_INTEGER"} for m in weekly.GA],
              "metadata":{"timeZone":"Europe/Istanbul"},"rowCount":2,
              "rows":[{"dimensionValues":[{"value":label}],"metricValues":[{"value":str(n)}]*3}
                      for label,n in (("cur",9007199254740993),("prev",10))]}
        api.return_value.execute.return_value=resp
        a,b=weekly.ga_pair(client,P,spans)
        self.assertEqual(api.call_count,1)
        self.assertEqual(b.value(0),9007199254740993)
        self.assertEqual(a.period,w.dates[:2]);self.assertEqual(b.scope[3],"Europe/Istanbul")
        for malformed in (dict(resp,metadata=False),dict(resp,rowCount=1),dict(resp,metadata={"timeZone":"Europe/Istanbul","samplingMetadatas":[{}]})):
            api.return_value.execute.return_value=malformed
            self.assertFalse(weekly.ga_pair(client,P,spans)[0].scope)

    def test_safe_report_context_and_sample_only(self):
        w=cc.window(replace(E,sample=True),7,2,today=DAY)
        data=weekly_report.build_data({},w.dates,weekly.demo(w.dates),True,change=w)
        for lang in ("tr","en"):
            tr=lambda t:translate(t,lang)
            self.assertIn(tr(cc.LABEL),weekly_report.title(data,tr))
            self.assertIn(tr(cc.NOTICE),weekly_report.markdown(data,tr))
            text=weekly_report.csv_text(data,tr,decimal_separator=",")
            self.assertIn("'=SUM(1,1)",text)
            self.assertIn(tr("Bekleme"),text)
        with self.assertRaises(ValueError):
            weekly_report.build_data(P,w.dates,weekly.demo(w.dates),False,change=replace(w,event=replace(E,key=("sample","change"))))

class ChangeTk(unittest.TestCase):
    def test_actual_weekly_sample_two_sizes_languages_themes_manual_gate(self):
        try: app=App()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            app.overview_tab.show_weekly(); app.update()
            real=app.overview_tab.weekly;real.example();app.update()
            sample=next(x for x in real.winfo_children() if isinstance(x,type(real)))
            sample.bottom_tabs.select(0)
            with patch("analytics_tool.weekly.collect",side_effect=AssertionError("sample must not fetch")) as collect:
                sample.change_box.current(0);sample.change_days.current(2);sample.change_wait.current(3)
                sample.apply_change();app.update()
                plan=sample.change_plan
                self.assertTrue(plan.ready());self.assertEqual(plan.days,28)
                self.assertEqual(sample.dates_text(),plan.dates)
                self.assertEqual(len(sample.metrics.get_children()),13)
                for width,height in ((1334,678),(840,650)):
                    sample.geometry(f"{width}x{height}+0+0")
                    for lang,theme in (("en","dark"),("tr","light")):
                        app.ui_preferences.update(language=lang,theme=theme);app.apply_appearance();app.update()
                        self.assertEqual(sample.change_plan,plan)
                        self.assertEqual(sample.change_options[sample.change_box.current()].key,plan.event.key)
                        self.assertIn(translate(cc.SAMPLE_READY,lang),sample.change_status.get())
                        self.assertTrue(sample.change_apply.winfo_ismapped())
                        self.assertLessEqual(sample.change_apply.winfo_rootx()+sample.change_apply.winfo_width(),sample.winfo_rootx()+sample.winfo_width())
                collect.assert_not_called()
            sample.destroy();real.destroy()
        finally: app.destroy()

    def test_real_window_uses_manual_fetch_only_and_blocks_incomplete(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from analytics_tool.tracking import History
        try: app=App()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            with TemporaryDirectory() as temp:
                profile=dict(P,_id="synthetic-change-profile")
                db=History(Path(temp)/"synthetic.sqlite3")
                newer=db.save_note(profile,weekly.utc_day().isoformat(),"Tema","Current change")
                older=db.save_note(profile,(weekly.utc_day()-timedelta(days=60)).isoformat(),"Reklam","Older change")
                app.active_profile=lambda:profile
                app.tracking_tab.database=lambda:db
                app.connected=True;app.busy=False;app.client=MagicMock()
                app.props={"ga":P["ga"]};app.sites={"sc":P["sc"]};app.accts={"ads":P["ad_account"]};app.ad_sites={P["ad_account"]:[P["ad_domain"]]}
                app._set_busy=MagicMock()
                from analytics_tool.weekly_ui import WeeklyWindow
                win=WeeklyWindow(app)
                try:
                    with patch("analytics_tool.weekly.collect") as collect, patch("analytics_tool.weekly_ui.threading.Thread") as thread:
                        idx=next(i for i,x in enumerate(win.change_options) if x.key==("note",str(newer)))
                        win.change_box.current(idx);win.apply_change()
                        self.assertFalse(win.change_plan.ready())
                        self.assertTrue(win.fetch.instate(["disabled"]))
                        win.load();collect.assert_not_called();thread.assert_not_called()
                        idx=next(i for i,x in enumerate(win.change_options) if x.key==("note",str(older)))
                        win.change_box.current(idx);win.apply_change()
                        self.assertTrue(win.change_plan.ready())
                        self.assertFalse(win.fetch.instate(["disabled"]))
                        collect.assert_not_called();thread.assert_not_called()
                        win.load()
                        thread.assert_called_once()
                        collect.assert_not_called() # network worker only after manual button
                        win.dates[0].set("2024-01-01")
                        self.assertIsNone(win.change_plan)
                finally:win.destroy()
        finally:app.destroy()
