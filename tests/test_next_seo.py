"""Synthetic page, query, technical and actual Tk entry-point evidence."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from analytics_tool.app import App
from analytics_tool import overview, traffic_loss, query_analysis, report_scope
from analytics_tool.technical import Crawl
from analytics_tool.traffic_loss_ui import TrafficLossTab

ROOT = "https://pilot.example/"
SECRET = "PRIVATE_58329"
URL = ROOT + "guide?key=" + SECRET
PROFILE = dict(name="fixture", url=ROOT, sc="sc-domain:pilot.example", ga="properties/123")
NOW = datetime.now(timezone.utc).replace(microsecond=0)
DATES = traffic_loss.default_google_periods(NOW.date(), 7)


def scan(url=URL, code=200, *, head="", **overrides):
    data = {ROOT+"robots.txt": (200, {}, b"User-agent: *\nAllow: /"),
            url: (code, {"Content-Type":"text/html"},
                  f'<html><head><title>Guide</title>{head}<link rel="canonical" href="{url}"></head><body>Guide</body></html>'.encode())}
    row = Crawl(ROOT, delay=0, transport=data.__getitem__).audit(url)
    row.update(scanned=NOW.isoformat())
    row.update(overrides)
    return row


def metric(key, clicks, impressions, pos=8):
    return dict(keys=[key], clicks=clicks, impressions=impressions,
                ctr=clicks/impressions if impressions else 0, position=pos)


def response(rows):
    return dict(responseAggregationType="byPage", rows=rows)


def fixture(old=40, new=10, dates=DATES, previous=None, current=None,
            page_override=None, page_meta=None, query_meta=None, load=True):
    api = Mock()
    query = api.sc.searchanalytics.return_value.query
    pages = [response([metric(URL,old,1000)]),response([dict(metric(URL,new,1000), **(page_override or {}))])]
    pages[1].update(page_meta or {})
    query.return_value.execute.side_effect = pages
    rows, _ = traffic_loss.google_comparison(api, PROFILE["sc"], dates, today=NOW.date())
    assert query.call_count == 2
    if load:
        responses = [response(previous if previous is not None else [metric("A",20,500),metric(SECRET,20,500)]),
                     response(current if current is not None else [metric("A",5,500),metric(SECRET,5,500)])]
        responses[1].update(query_meta or {})
        query.return_value.execute.side_effect = responses
        raw, counts = query_analysis.fetch_query_comparison(api, PROFILE["sc"], URL, dates, today=NOW.date())
        tab = SimpleNamespace(rows=rows, sample=False, loaded_scope=(PROFILE["sc"],dates), loaded_source="google")
        TrafficLossTab.remember_mix(tab, URL, dates, raw, counts)
        assert query.call_count == 4
    return rows


def choose(scans, traffic=None, selected=URL):
    return overview.next_seo(PROFILE, scans, traffic, selected, now=NOW)


class NextTests(unittest.TestCase):
    def test_direct_access_first(self):
        for code in (404,410,500,503):
            self.assertEqual(choose([scan(),scan(ROOT,code)],fixture()), (ROOT,NOW.isoformat(),code,None))

    def test_stable_tie(self):
        rows = [scan(ROOT+"b",404),scan(ROOT+"a",404)]
        self.assertEqual(choose(rows)[0], ROOT+"a")
        self.assertEqual(choose(rows),choose(rows[::-1]))

    def test_empty_or_failed(self):
        self.assertIsNone(choose([]))
        for changes in (dict(error="network"),dict(chain=[]),dict(final_url=ROOT),dict(status=True)):
            self.assertIsNone(choose([scan(URL,404,**changes)]))

    def test_complete_empty_refresh_allows_content(self):
        row = scan()
        self.assertEqual(row["meta_refresh"], [])
        self.assertIs(row["meta_refresh_truncated"], False)
        self.assertIsNotNone(choose([row], fixture()))

    def test_static_refresh_blocks_content(self):
        row = scan(head='<meta http-equiv="refresh" content="0;url=/replacement">')
        self.assertEqual(row["status"], 200)
        self.assertIs(row["html_complete"], True)
        self.assertEqual(row["meta_refresh"], ["0;url=/replacement"])
        self.assertIsNone(choose([row], fixture()))

    def test_absent_refresh_evidence_blocks_content(self):
        for key in ("meta_refresh", "meta_refresh_truncated"):
            row = scan()
            del row[key]
            self.assertIsNone(choose([row], fixture()))

    def test_malformed_refresh_evidence_blocks_content(self):
        for value in (None, "", False, 0, {}, (), [""], [None]):
            self.assertIsNone(choose([scan(meta_refresh=value)], fixture()))
        for flag in (None, 0, "", "false", []):
            self.assertIsNone(choose([scan(meta_refresh_truncated=flag)], fixture()))

    def test_truncated_refresh_blocks_content_even_if_empty(self):
        row = scan(head='<meta http-equiv="refresh" content="5">' * 6)
        self.assertIs(row["meta_refresh_truncated"], True)
        self.assertIsNone(choose([row], fixture()))
        row["meta_refresh"] = []
        self.assertIsNone(choose([row], fixture()))

    def test_access_check_does_not_require_refresh(self):
        row = scan(code=404)
        self.assertNotIn("meta_refresh", row)
        self.assertEqual(choose([row], fixture())[2], 404)

    def test_redirect(self):
        self.assertIsNone(choose([scan(chain=[(URL,301),(ROOT,200)])],fixture()))

    def test_stale_and_future(self):
        for stamp in ((NOW-timedelta(days=8)).isoformat(),(NOW+timedelta(seconds=1)).isoformat(),
                      "yesterday",NOW.replace(tzinfo=None).isoformat()):
            self.assertIsNone(choose([scan(URL,404,scanned=stamp)]))

    def test_other_origins(self):
        for u in ("https://sub.pilot.example/", "http://pilot.example/", "https://pilot.example:99/"):
            self.assertIsNone(choose([scan(u,404)]))

    def test_conflicting_duplicate(self):
        self.assertIsNone(choose([scan(URL,404), scan()],fixture()))

    def test_real_within_decline_and_legacy_rows(self):
        rows = fixture()
        self.assertEqual(rows, [(URL,40,10,-30)])
        mix = choose([scan()],rows)[3][-1]
        self.assertEqual((mix.net,mix.within,mix.weight),(Fraction(-3,100),Fraction(-3,100),0))
        self.assertNotIn(SECRET,repr(mix))

    def test_simpson_mix_only_no_title_action(self):
        rows = fixture(91,19,previous=[metric("A",90,900),metric("B",1,100)],
                       current=[metric("A",10,100),metric("B",9,900)])
        mix = rows.seo_mix[-1]
        self.assertEqual((mix.net,mix.within,mix.weight),(Fraction(-72,1000),0,Fraction(-72,1000)))
        self.assertIsNone(choose([scan()],rows))

    def test_missing_queries_and_partial_page_coverage(self):
        for kwargs in (dict(load=False),dict(current=[]),dict(current=[metric("A",10,1000)]),
                       dict(current=[metric("A",5,490),metric(SECRET,5,500)]),
                       dict(current=[metric("A",4,500),metric(SECRET,5,500)])):
            self.assertIsNone(choose([scan()],fixture(**kwargs)))

    def test_zero_clicks_valid(self):
        rows = fixture(new=0,current=[metric("A",0,500),metric(SECRET,0,500)])
        self.assertIsNotNone(choose([scan()],rows))

    def test_low_or_invalid_denominator(self):
        for n in (0, 99, None, True, float("inf"), 123.4):
            self.assertIsNone(choose([scan()],fixture(page_override=dict(impressions=n))))

    def test_invalid_rate_or_position(self):
        for changes in (dict(ctr=.2),dict(ctr=None),dict(ctr=float("nan")),dict(position=True),
                        dict(position=3),dict(position=21),dict(position=9.1),dict(position=None)):
            self.assertIsNone(choose([scan()],fixture(page_override=changes)))

    def test_unstable_query_positions_despite_stable_page(self):
        queries = [metric("A",5,500,6),metric(SECRET,5,500,10)]
        self.assertIsNone(choose([scan()],fixture(current=queries)))

    def test_unchanged_or_small_drop(self):
        for clicks in (6,10,18):
            self.assertIsNone(choose([scan()],fixture(old=clicks,previous=[
                metric("A",clicks//2,500),metric(SECRET,clicks//2,500)])))

    def test_wrong_source_or_scope(self):
        rows = fixture()
        rows.page_scope = ("csv", PROFILE["sc"], DATES)
        self.assertIsNone(choose([scan()],rows))
        rows = fixture()
        rows.diagnosis_scope = ("sc-domain:another.example",DATES)
        self.assertIsNone(choose([scan()],rows))

    def test_warning_and_aggregation(self):
        for extra in (dict(warnings=["partial"]),dict(responseAggregationType="byProperty"),
                      dict(metadata={"incomplete":True}),dict(nextPageToken=SECRET)):
            self.assertIsNone(choose([scan()],fixture(page_meta=extra)))
            self.assertIsNone(choose([scan()],fixture(query_meta=extra)))

    def test_capped_page_and_query(self):
        with patch.object(traffic_loss, "GOOGLE_LIMIT", 1):
            rows = fixture()
        self.assertEqual(len(rows),1)
        self.assertIsNone(choose([scan()],rows))
        with patch("analytics_tool.query_mix.GOOGLE_LIMIT",2):
            self.assertIsNone(choose([scan()],fixture()))

    def test_stale_period_and_gap(self):
        stale = traffic_loss.default_google_periods(NOW.date()-timedelta(days=20),7)
        self.assertIsNone(choose([scan()],fixture(dates=stale)))
        self.assertIsNone(choose([scan()],fixture(dates=stale[:2]+DATES[2:])))

    def test_exact_query_and_selection(self):
        self.assertIsNone(choose([scan(ROOT+"guide")],fixture()))
        for selection in (None, ROOT+"guide",URL+"2"):
            self.assertIsNone(choose([scan()],fixture(),selection))

    def test_incomplete_or_ambiguous_html(self):
        for changes in (dict(html_complete=False),dict(title=""),dict(robots=["robots:noindex"]),
                        dict(x_robots=["none"]),dict(canonical=[ROOT])):
            self.assertIsNone(choose([scan(**changes)],fixture()))

    def test_disagreement_and_no_mutation(self):
        rows=fixture()
        rows[0]=(URL,40,15,-25)
        self.assertIsNone(choose([scan()],rows))
        self.assertEqual(rows,[(URL,40,15,-25)])


class NextWindowTests(unittest.TestCase):
    def test_metrivue_pyw_next_seo(self):
        errors = []
        mainloop = App.mainloop

        def run(root):
            root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

            def drive():
                try:
                    self.exercise(root)
                except Exception as exc:
                    errors.append(exc)
                finally:
                    root.quit()
                    for timer in root.tk.call("after", "info"):
                        root.tk.call("after", "cancel", timer)
                    root.destroy()

            root.after(50, drive)
            mainloop(root)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple("analytics_tool.app", BASE=Path(tmp), TOKEN=Path(tmp)/"no-token", OUT=Path(tmp)), \
                patch("analytics_tool.tracking_ui.OUT", Path(tmp)), \
                patch.object(sys, "argv", ["metrivue.pyw"]), patch.object(App, "mainloop", run), \
                patch("analytics_tool.app.load_config", return_value={}), \
                patch("analytics_tool.diagnostics.start_log"), patch("analytics_tool.app.GoogleClient") as client, \
                patch("socket.getaddrinfo") as network:
            try:
                with self.assertRaises(SystemExit) as rc:
                    runpy.run_path(str(Path(__file__).resolve().parents[1]/"metrivue.pyw"), run_name="__main__")
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            self.assertEqual(rc.exception.code, 0)
            self.assertEqual(client.return_value.mock_calls, [])
            network.assert_not_called()

    def exercise(self, root):
        tab, tech, traffic, page = root.overview_tab, root.technical_tab, root.traffic_tab, root.page_tab
        root.open_section(tab)
        root.update()
        tech.base = ROOT
        tech.url.set(ROOT)
        tech.results = {URL: scan()}
        tech.insert(URL,tech.results[URL])
        traffic.set_profile(PROFILE)
        traffic.source.set("google")
        for var, value in zip(traffic.dates,DATES):
            var.set(value)
        traffic.loaded_source = "google"
        traffic.loaded_scope = (PROFILE["sc"],DATES)
        traffic.rows = fixture()
        item = traffic.tree.insert("", "end", values=traffic.display_row(traffic.rows[0]))
        traffic.tree.selection_set(item)
        traffic.update_query_action(loaded=True)
        page.loaded_period = DATES[2:]
        page.loaded_sc_property = PROFILE["sc"]
        page.loaded_gsc_ok = True
        page.rows = [dict(url=URL, views=Decimal(0), clicks=10, impressions=1000)]
        page._scope_model = report_scope.page_model({"GA4":"1 URL"},DATES[2:],profile=PROFILE)
        with patch.object(root,"active_profile",return_value=PROFILE) as active, \
                patch("analytics_tool.overview_ui.messagebox.askyesno", return_value=False) as ask, \
                patch("analytics_tool.overview_ui.messagebox.showinfo") as info, \
                patch("analytics_tool.ai_brief.build") as ai, patch("analytics_tool.technical.request") as fetch:
            for size in ("840x650","1334x678"):
                root.geometry(size+"+0+0")
                for lang in ("tr","en"):
                    for theme in ("light","dark"):
                        root.ui_preferences.update(language=lang,theme=theme)
                        root.apply_appearance()
                        root.update()
                        self.assertTrue(tab.next_button.winfo_ismapped())
                        self.assertGreaterEqual(tab.next_button.winfo_width(),tab.next_button.winfo_reqwidth())
                        tab.next_button.invoke()
                        self.assertTrue(ask.called,info.call_args)
                        prompt = ask.call_args.args[1]
                        self.assertIn("GSC web",prompt)
                        self.assertIn("GA4",prompt)
                        self.assertIn("sorgu içi" if lang=="tr" else "within queries",prompt)
                        self.assertNotIn(SECRET,prompt)
            page.rows[0]["clicks"] = 11
            tab.next_button.invoke()
            info.assert_called_once()
            page.rows[0]["clicks"] = 10
            tech.sample = True
            tab.next_button.invoke()
            self.assertIn("SAMPLE",info.call_args.args[1])
            tech.sample = False
            traffic.sample = True
            tab.next_button.invoke()
            self.assertEqual(info.call_count,3)
            traffic.sample = False
            active.return_value = dict(PROFILE,name="other")
            tab.next_button.invoke()
            self.assertEqual(info.call_count,4)
            active.return_value = PROFILE
            traffic.tree.selection_remove(item)
            tab.next_button.invoke()
            self.assertEqual(info.call_count,5)
            traffic.tree.selection_set(item)
            ask.return_value = True
            tab.next_button.invoke()
            root.update()
            self.assertEqual(tech.tree.item(tech.tree.selection()[0],"values")[0],URL)
            self.assertIsNone(tab.data)
            ai.assert_not_called()
            fetch.assert_not_called()
