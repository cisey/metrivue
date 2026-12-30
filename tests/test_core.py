# -*- coding: utf-8 -*-
"""Çekirdek modüller için birim testleri."""

import datetime as dt
import math
import os
import tempfile
import unittest
from unittest.mock import MagicMock

from analytics_tool import config
from analytics_tool.exporters import (
    build_markdown_report,
    choose_report_basename,
    export_table_csv,
)
from analytics_tool.formatting import (
    compose,
    delta,
    fmt,
    match_site_to_prop,
    prev_range,
    resolve_range,
)
from analytics_tool.google_api import GoogleClient, parse_ga_response


class TestConfigAndPaths(unittest.TestCase):
    def test_base_points_to_project_root(self):
        self.assertTrue(os.path.isfile(os.path.join(config.BASE, "analytics_analiz.pyw")))
        self.assertTrue(os.path.isfile(os.path.join(config.BASE, "analytics_analiz.py")))
        self.assertEqual(config.GA_REPORTS[1]["special"], "split_summary")
        self.assertEqual(config.GA_REPORTS[2]["special"], "split_daily")


class TestDateAndFormatting(unittest.TestCase):
    def test_resolve_range_presets_and_custom(self):
        ref = dt.date(2026, 12, 8)
        self.assertEqual(resolve_range("Bugün", today=ref), (ref, ref))
        self.assertEqual(resolve_range("Dün", today=ref), (dt.date(2026, 12, 7), dt.date(2026, 12, 7)))
        self.assertEqual(resolve_range("Son 7 gün", today=ref), (dt.date(2026, 12, 1), dt.date(2026, 12, 7)))
        self.assertEqual(resolve_range("Bu ay", today=ref), (dt.date(2026, 12, 1), ref))
        self.assertEqual(resolve_range("Geçen ay", today=ref), (dt.date(2026, 11, 1), dt.date(2026, 11, 30)))
        self.assertEqual(
            resolve_range("Özel aralık", "2026-10-01", "2026-10-19", today=ref),
            (dt.date(2026, 10, 1), dt.date(2026, 10, 19)),
        )
        with self.assertRaises(ValueError):
            resolve_range("Özel aralık", "2026-10-20", "2026-10-19", today=ref)

    def test_prev_range(self):
        s, e = dt.date(2026, 12, 1), dt.date(2026, 12, 7)
        self.assertEqual(prev_range(s, e), (dt.date(2026, 11, 24), dt.date(2026, 11, 30)))

    def test_delta_and_fmt(self):
        self.assertTrue(math.isinf(delta(10, 0)))
        self.assertEqual(fmt("delta", delta(10, 0)), "yeni")
        self.assertIsNone(delta(0, 0))
        self.assertEqual(fmt("delta", None), "")
        large_delta = delta(2e9, 1)
        self.assertFalse(math.isinf(large_delta))
        self.assertNotEqual(fmt("delta", large_delta), "yeni")

        self.assertEqual(fmt("int", 12345), "12.345")
        self.assertEqual(fmt("money", 1234.5), "1.234,50")
        self.assertEqual(fmt("pct", 0.1234), "%12,3")
        self.assertEqual(fmt("dur", 3665), "1sa 1dk")
        self.assertEqual(fmt("dur", 65), "1dk 05sn")
        self.assertEqual(fmt("dur", 9), "9sn")

    def test_compose_summary_row_invert_and_breakdown_tiebreak(self):
        rep_sum = {"name": "Özet", "dims": [], "mets": ["activeUsers", "bounceRate"]}
        tbl = compose(
            rep_sum,
            [],
            [("Kullanıcı", "int"), ("Hemen çıkma", "pct")],
            {(): [100, 0.5]},
            {(): [80, 0.4]},
        )
        self.assertTrue(tbl["summary"])
        self.assertEqual(tbl["row_invert"], [False, True])

        rep_pages = {"name": "Sayfalar", "dims": ["pagePath"]}
        cur = {("/a",): [10], ("/b",): [0], ("/c",): [0]}
        prev = {("/a",): [5], ("/b",): [1], ("/c",): [50]}
        tbl_pages = compose(rep_pages, ["Sayfa yolu"], [("Görüntüleme", "int")], cur, prev)
        ordered_paths = [r[0] for r in tbl_pages["rows"]]
        self.assertEqual(ordered_paths, ["/a", "/c", "/b"])
        self.assertFalse(tbl_pages["invert_delta"])

        rep_sc_pages = {"name": "Sayfalar", "dims": ["page"]}
        tbl_sc = compose(rep_sc_pages, ["Sayfa"], [("Ort. sıra", "pos")], {("/x",): [3.0]}, {("/x",): [5.0]})
        self.assertTrue(tbl_sc["invert_delta"])

    def test_match_site_to_prop(self):
        sc_sites = [
            "sc-domain:mckahveci.blogspot.com",
            "sc-domain:phrasalverb.org",
            "https://example.net/",
        ]
        self.assertEqual(
            match_site_to_prop("mckahveci - GA4 (312409205)", sc_sites),
            "sc-domain:mckahveci.blogspot.com",
        )
        self.assertEqual(
            match_site_to_prop("Phrasal Verb Rehberi (555457323)", sc_sites),
            "sc-domain:phrasalverb.org",
        )
        ad_domains = ["mckahveci.blogspot.com", "phrasalverb.org"]
        self.assertEqual(
            match_site_to_prop("Phrasal Verb Rehberi (555457323)", ad_domains),
            "phrasalverb.org",
        )
        self.assertIsNone(match_site_to_prop("Alakasiz Proje (999)", sc_sites))
        self.assertIsNone(match_site_to_prop(config.NONE, sc_sites))


class TestGoogleClientAndParsing(unittest.TestCase):
    def test_parse_ga_response_single_and_dual(self):
        single = {
            "rows": [
                {
                    "dimensionValues": [{"value": "20261201"}],
                    "metricValues": [{"value": "15"}, {"value": "20"}],
                }
            ]
        }
        self.assertEqual(parse_ga_response(single, ["date"], dual=False), {("2026-12-01",): [15.0, 20.0]})

        dual = {
            "dimensionHeaders": [{"name": "country"}, {"name": "dateRange"}],
            "rows": [
                {
                    "dimensionValues": [{"value": "Turkey"}, {"value": "cur"}],
                    "metricValues": [{"value": "42"}],
                },
                {
                    "dimensionValues": [{"value": "Turkey"}, {"value": "prev"}],
                    "metricValues": [{"value": "30"}],
                },
            ],
        }
        cur, prev = parse_ga_response(dual, ["country"], dual=True)
        self.assertEqual(cur, {("Turkey",): [42.0]})
        self.assertEqual(prev, {("Turkey",): [30.0]})

        dual_summary = {
            "dimensionHeaders": [{"name": "dateRange"}],
            "rows": [
                {"dimensionValues": [{"value": "date_range_0"}], "metricValues": [{"value": "100"}]},
                {"dimensionValues": [{"value": "date_range_1"}], "metricValues": [{"value": "80"}]},
            ],
        }
        cur_s, prev_s = parse_ga_response(dual_summary, [], dual=True)
        self.assertEqual(cur_s, {(): [100.0]})
        self.assertEqual(prev_s, {(): [80.0]})

    def test_list_resources_survives_ga_admin_failure(self):
        admin = MagicMock()
        admin.accountSummaries.return_value.list.return_value.execute.side_effect = RuntimeError("Admin API disabled")

        sc = MagicMock()
        sc.sites.return_value.list.return_value.execute.return_value = {
            "siteEntry": [{"siteUrl": "sc-domain:example.com", "permissionLevel": "siteOwner"}]
        }

        ads = MagicMock()
        ads.accounts.return_value.list.return_value.execute.return_value = {
            "accounts": [{"name": "accounts/pub-123", "displayName": "Test AdSense"}]
        }
        ads.accounts.return_value.sites.return_value.list.return_value.execute.return_value = {
            "sites": [{"domain": "example.com"}, {"domain": "blog.example.com"}]
        }

        client = GoogleClient(data=MagicMock(), admin=admin, sc=sc, ads=ads)
        props, sites, accts, ad_sites, note = client.list_resources()
        self.assertEqual(props, {})
        self.assertEqual(sites, {"sc-domain:example.com": "sc-domain:example.com"})
        self.assertEqual(accts, {"Test AdSense (pub-123)": "accounts/pub-123"})
        self.assertEqual(ad_sites["accounts/pub-123"], ["blog.example.com", "example.com"])
        self.assertIn("Analytics listesi alınamadı", note)

    def test_ad_rows_site_filter_behavior(self):
        ads = MagicMock()
        ads.accounts.return_value.reports.return_value.generate.return_value.execute.return_value = {
            "rows": [{"cells": [{"value": "2026-12-01"}, {"value": "1.25"}, {"value": "100"}, {"value": "200"}, {"value": "3"}, {"value": "12.5"}, {"value": "0.4"}, {"value": "0.015"}]}]
        }
        client = GoogleClient(ads=ads)
        rep = {"dims": ["DATE"], "order_dim": True}
        s, e = dt.date(2026, 12, 1), dt.date(2026, 12, 1)

        client.ad_rows("accounts/pub-1", rep, s, e, ad_site="example.com")
        kw_filtered = ads.accounts.return_value.reports.return_value.generate.call_args.kwargs
        self.assertEqual(kw_filtered["filters"], ["OWNED_SITE_DOMAIN_NAME==example.com"])

        client.ad_rows("accounts/pub-1", rep, s, e, ad_site=config.ALL_SITES)
        kw_all = ads.accounts.return_value.reports.return_value.generate.call_args.kwargs
        self.assertNotIn("filters", kw_all)

    def test_make_combo_reuses_cache_without_extra_api_calls(self):
        data = MagicMock()
        ads = MagicMock()
        client = GoogleClient(data=data, ads=ads)
        cache = {
            "ga_split_daily": (
                {("2026-12-01",): [200.0, 120.0]},
                {("2026-12-01",): [50.0, 5.0]},
            ),
            "ad_daily": {
                ("2026-12-01",): [4.0, 300.0, 500.0, 2.0, 13.3, 2.0, 0.01],
            },
        }
        tbl = client.make_combo(
            "properties/1",
            "accounts/pub-1",
            (dt.date(2026, 12, 1), dt.date(2026, 12, 1)),
            ad_site="example.com",
            cache=cache, comparable_scope=True,
        )
        data.properties.assert_not_called()
        ads.accounts.assert_not_called()
        self.assertEqual(tbl["rows"], [["2026-12-01", 200.0, 50.0, 300.0, 4.0, 20.0]])


class TestExporters(unittest.TestCase):
    def test_choose_report_basename_fallbacks_and_mode_slug(self):
        name_sc_only = choose_report_basename({
            "prop": config.NONE,
            "site": "sc-domain:phrasalverb.org",
            "ad": config.NONE,
            "ad_site": config.ALL_SITES,
            "mode": 0,
            "s": dt.date(2026, 11, 1),
            "e": dt.date(2026, 11, 7),
        })
        self.assertEqual(name_sc_only, "rapor_scdomainphrasalverborg_2026-11-01_2026-11-07.md")
        self.assertNotIn("Yok", name_sc_only)

        name_clean_mode = choose_report_basename({
            "prop": "mckahveci - GA4 (312409205)",
            "site": config.NONE,
            "ad": config.NONE,
            "ad_site": config.ALL_SITES,
            "mode": 1,
            "s": dt.date(2026, 11, 1),
            "e": dt.date(2026, 11, 7),
        })
        self.assertEqual(name_clean_mode, "rapor_mckahveciGA4_2026-11-01_2026-11-07_temiz.md")

    def test_build_markdown_report_and_csv_export(self):
        tables = {
            "GA · Sayfalar": {
                "cols": [("Sayfa", "text"), ("Görüntüleme", "int")],
                "rows": [[f"/p-{i}|x", i] for i in range(250)],
            }
        }
        last_info = {
            "prop": "Test (123)",
            "site": config.NONE,
            "ad": "Ad (pub-1)",
            "ad_site": "example.com",
            "mode": 1,
            "compare": True,
            "s": dt.date(2026, 12, 1),
            "e": dt.date(2026, 12, 7),
            "ps": dt.date(2026, 11, 24),
            "pe": dt.date(2026, 11, 30),
        }
        md = build_markdown_report(tables, ["GA · Sayfalar"], last_info, row_limit=200)
        self.assertIn("- AdSense sitesi: example.com", md)
        self.assertIn(r"/p-0\|x", md)
        self.assertIn("Toplam 250 satır, ilk 200'ü gösterildi", md)
        self.assertNotIn("Claude", md)

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "out.csv")
            export_table_csv(
                {
                    "cols": [("Metrik", "text"), ("Sayı", "int"), ("Oran", "pct"), ("Değişim", "delta")],
                    "rows": [["Ziyaret", 12, 0.25, math.inf]],
                },
                csv_path,
            )
            with open(csv_path, "r", encoding="utf-8-sig") as f:
                content = f.read()
            self.assertIn("Metrik;Sayı;Oran;Değişim", content)
            self.assertIn("Ziyaret;12;0,2500;yeni", content)


if __name__ == "__main__":
    unittest.main()
