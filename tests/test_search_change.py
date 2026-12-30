"""Offline search-change attribution and scope regression tests."""
import csv
import io
import random
import tkinter as tk
import unittest
from dataclasses import replace
from fractions import Fraction
from unittest.mock import MagicMock
from datetime import date

from analytics_tool import weekly, weekly_report, search_change as sc
from analytics_tool.appearance import translate
from analytics_tool.app import App
from analytics_tool.traffic_loss import SAMPLE_DATES, google_comparison
from analytics_tool.query_analysis import fetch_query_comparison, sample_comparison
from analytics_tool.query_analysis_ui import show_queries

DATES = ("2024-03-03", "2024-03-09", "2024-03-10", "2024-03-16")
PROFILE = {"name": "=1+1", "url": "https://site.example/", "sc": "sc-domain:site.example"}
SCOPE = (PROFILE["sc"], "web", "final", "byProperty", "PT", "overall")

def values(c, i, pos=4):
    return (c, i, c * 100 / i if i else 0, pos)

def pair(a, b, scope=SCOPE):
    return tuple(weekly.Total(v, scope=scope, period=d) for v,d in zip((a,b),(DATES[:2],DATES[2:])))


class SearchMath(unittest.TestCase):
    def test_exact_conservation_and_symmetry(self):
        rng=random.Random(34)
        for _ in range(300):
            old_i,new_i=rng.randrange(1,1000),rng.randrange(1,1000)
            a,b=values(rng.randrange(old_i+1),old_i),values(rng.randrange(new_i+1),new_i)
            r=sc.evaluate(pair(a,b),PROFILE,DATES)
            self.assertEqual(sum(r.contributions),r.delta)
            self.assertEqual(sc.evaluate(pair(b,a),PROFILE,DATES).contributions,tuple(-x for x in r.contributions))
        self.assertEqual(sc.compare_values(values(10,100),values(20,200)).contributions,(10,0))
        self.assertEqual(sc.compare_values(values(10,100),values(20,100)).contributions,(0,10))
        self.assertEqual(sc.compare_values(values(50,100),values(0,120)).delta,-50)

    def test_unknown_zero_invalid_and_position(self):
        for old in ((None,100,0,4),(True,100,1,4),(10,100,11,4),(101,100,100,4),(1,0,0,4),(0,0,1,4),
                    (10,-1,10,4),(1,2.5,40,4)):
            self.assertFalse(sc.compare_values(old,values(20,100)).contributions)
        r=sc.compare_values(values(0,0,None),values(5,100,6))
        self.assertEqual((r.status,r.delta,r.contributions),(sc.ZERO,5,()))
        r=sc.compare_values(values(0,10,None),values(0,20,8))
        self.assertEqual(r.contributions,(0,0))
        self.assertIsNone(r.old[3])
        self.assertEqual(sc.rows(r,lambda v:v)[2][-1],"—")

    def test_scope_and_dates_and_samples(self):
        p=pair(values(10,100),values(20,200))
        for q in ((replace(p[0],scope=()),p[1]),(replace(p[0],period=DATES[2:]),p[1]),(replace(p[0],quality="Uyarılı / doğrulanmadı"),p[1]),(replace(p[0],quality="Eksik"),p[1])):
            self.assertFalse(sc.evaluate(q,PROFILE,DATES).contributions)
        partial=replace(p[0],quality="Eksik",values=(*p[0].values[:3],None))
        self.assertTrue(sc.evaluate((partial,p[1]),PROFILE,DATES).contributions)
        self.assertFalse(sc.evaluate(p,dict(PROFILE,url="https://other.example"),DATES).contributions)
        self.assertFalse(sc.evaluate(p,PROFILE,DATES[2:]+DATES[:2]).contributions)
        self.assertFalse(sc.evaluate(p,PROFILE,DATES,True).contributions)
        s=weekly.demo(DATES)["GSC"]
        self.assertTrue(sc.evaluate(s,{},DATES,True).contributions)
        self.assertFalse(sc.evaluate(s,PROFILE,DATES).contributions)

    def test_weekly_provenance_without_extra_calls(self):
        client=MagicMock()
        response={"rows":[{"clicks":10,"impressions":100,"ctr":.1,"position":4}],"responseAggregationType":"byProperty"}
        api=client.sc.searchanalytics.return_value.query
        api.return_value.execute.return_value=response
        for start,end in weekly.periods(DATES):
            total=weekly.search(client,PROFILE,start,end)
            self.assertEqual(total.scope,SCOPE)
            self.assertEqual(total.period,(str(start),str(end)))
        self.assertEqual(api.call_count,2)
        self.assertEqual(api.call_args.kwargs["body"]["dataState"],"final")
        for metadata in ({"responseAggregationType":"byPage"},{"responseAggregationType":None},{"warnings":["warning"]},{"metadata":{"first_incomplete_date":"x"}}):
            api.return_value.execute.return_value=dict(response,**metadata)
            got=weekly.search(client,PROFILE,*weekly.periods(DATES)[0])
            self.assertFalse(sc.evaluate((got,pair(values(10,100),values(20,200))[1]),PROFILE,DATES).contributions)

    def test_page_and_query_returned_rows_only(self):
        cli=MagicMock()
        url="https://site.example/a"
        cli.sc.searchanalytics.return_value.query.return_value.execute.side_effect=[
            {"responseAggregationType":"byPage","rows":[{"keys":[url],"clicks":10},{"keys":["https://site.example/old"],"clicks":2}]},
            {"responseAggregationType":"byPage","rows":[{"keys":[url],"clicks":5}]}]
        rows,_=google_comparison(cli,PROFILE["sc"],DATES,today=date(2024,4,1))
        self.assertIsNone(next(x[3] for x in rows if x[0].endswith("/old")))
        tab=MagicMock(sample=False,loaded_source="google",busy=False,loaded_scope=(PROFILE["sc"],DATES),rows=rows)
        tab.tree.selection.return_value=("0",)
        tab.tree.item.return_value=(url,)
        self.assertEqual(sc.selected_page(tab,PROFILE,DATES),(url,"10","5","-5"))
        tab.loaded_source="csv"
        self.assertIsNone(sc.selected_page(tab,PROFILE,DATES))
        tab.loaded_source="google"; tab.tree.item.return_value=("https://site.example/old",)
        self.assertIsNone(sc.selected_page(tab,PROFILE,DATES))
        api=cli.sc.searchanalytics.return_value.query
        api.return_value.execute.side_effect=[{"responseAggregationType":"byPage","rows":[{"keys":["q"],"clicks":10,"impressions":100,"ctr":.1}]},
                                              {"responseAggregationType":"byPage","rows":[{"keys":["q"],"clicks":5,"impressions":100,"ctr":.05}]}]
        qr,counts=fetch_query_comparison(cli,PROFILE["sc"],url,DATES,today=date(2024,4,1))
        self.assertTrue(qr.diagnosis_verified)
        self.assertEqual(sc.compare_values(*qr[0][1:3],ctr_percent=False).contributions,(0,-5))

    def test_strict_provider_envelope(self):
        cli=MagicMock()
        api=cli.sc.searchanalytics.return_value.query
        url="https://site.example/a"
        day=date(2024,4,1)
        sc_total={"responseAggregationType":"byProperty","rows":[{"clicks":10,"impressions":100,"ctr":.1}]}
        for metadata in ({"warnings":False},{"warnings":None},{"warnings":""},{"warnings":{}},
                         {"metadata":0},{"metadata":None},{"metadata":[]},{"metadata":""},
                         {"warnings":["partial"]},{"metadata":{"incomplete":True}},
                         {"warnings":[],"metadata":{}}):
            expected=metadata=={"warnings":[],"metadata":{}}
            api.return_value.execute.return_value=dict(sc_total,**metadata)
            result=weekly.search(cli,PROFILE,*weekly.periods(DATES)[0])
            self.assertEqual(bool(result.scope),expected,metadata)
            for key in (url,"q"):
                api.return_value.execute.return_value=dict(responseAggregationType="byPage",
                        rows=[dict(keys=[key],clicks=10,impressions=100,ctr=.1)],**metadata)
                if key==url:
                    result,_=google_comparison(cli,PROFILE["sc"],DATES,today=day)
                    self.assertEqual(bool(result.diagnosis_scope),expected,metadata)
                else:
                    result,_=fetch_query_comparison(cli,PROFILE["sc"],url,DATES,today=day)
                    self.assertEqual(result.diagnosis_verified,expected,metadata)
        for payload in (None,[],{"rows":None},{"rows":{}},{"rows":[None]},
                        {"rows":[{"keys":"q","clicks":10}]},{"rows":[{"keys":[1]}]}):
            api.return_value.execute.return_value=payload
            self.assertFalse(weekly.search(cli,PROFILE,*weekly.periods(DATES)[0]).scope)
            with self.assertRaises(ValueError):
                fetch_query_comparison(cli,PROFILE["sc"],url,DATES,today=day)
            with self.assertRaises(ValueError):
                google_comparison(cli,PROFILE["sc"],DATES,today=day)

    def test_bilingual_exports_keep_existing_sections_and_formula_guard(self):
        results=weekly.demo(DATES); results["GSC"]=pair(values(1,100),values(2,100))
        for lang in ("tr","en"):
            tr=lambda t:translate(t,lang)
            data=weekly_report.build_data(PROFILE,DATES,results,notes=[("2024-03-07","Tema","=SUM(1,1)")])
            self.assertEqual(data["search_analysis"].delta,1)
            md=weekly_report.markdown(data,tr); csv_data=weekly_report.csv_text(data,tr,decimal_separator=",")
            self.assertIn(tr(sc.NOTICE),md)
            self.assertIn(tr(sc.LABEL),md)
            self.assertIn("'=SUM(1,1)",csv_data)
            rows=list(csv.reader(io.StringIO(csv_data),delimiter=";"))
            self.assertIn([tr(sc.LABEL)],rows)
            self.assertIn([tr(sc.TOTAL),"1","2","+1"],rows)
            self.assertIn([tr("Metrikler")],rows)

class SearchTk(unittest.TestCase):
    def test_entrypoint_sample_language_size_and_selected_query(self):
        try:
            app=App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.overview_tab.show_weekly(); app.update()
        w=app.overview_tab.weekly; w.example(); app.update()
        v=next(x for x in w.winfo_children() if isinstance(x,type(w)))
        for width,height in ((1334,678),(840,650),(760,520)):
            v.geometry(f"{width}x{height}+0+0")
            for lang in ("tr","en"):
                for theme in ("light","dark"):
                    app.ui_preferences.update(language=lang,theme=theme);app.apply_appearance()
                    tab=next(x for x in v.bottom_tabs.tabs() if v.bottom_tabs.tab(x,"text")==translate(sc.LABEL,lang))
                    v.bottom_tabs.select(tab);app.update()
                    tree=v.search_table
                    self.assertTrue(tree.winfo_ismapped())
                    self.assertEqual(len(tree.get_children()),4)
                    self.assertGreater(tree.winfo_height(),24)
                    self.assertEqual(tree.item("search_3","values")[-1],"+50")
                    self.assertIn(translate(sc.NOTICE,lang),v.search_status.get())
                    self.assertLessEqual(tree.winfo_rootx()+tree.winfo_width(),v.winfo_rootx()+v.winfo_width())
        v.changed(); self.assertEqual(v._search.status,sc.PENDING)
        v.destroy();w.destroy()
        rows,counts=sample_comparison()
        dialog=show_queries(app,"https://pilot.example/a",SAMPLE_DATES,rows,counts,sample=True)
        app.update()
        def walk(widget):
            yield widget
            for child in widget.winfo_children():
                yield from walk(child)
        from tkinter import ttk
        tree=next(x for x in walk(dialog) if isinstance(x,ttk.Treeview))
        caption=next(x for x in walk(dialog) if isinstance(x,ttk.Label) and x.cget("textvariable") and
                     translate(sc.QUERY_NOTICE,"en") in app.getvar(x.cget("textvariable")))
        self.assertIn("Total clicks difference: -50",app.getvar(caption.cget("textvariable")))
        tree.selection_set("1");tree.event_generate("<<TreeviewSelect>>");app.update()
        self.assertIn(translate(sc.INCOMPLETE,"en"),app.getvar(caption.cget("textvariable")))
        dialog.destroy()
