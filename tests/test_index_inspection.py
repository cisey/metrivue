import unittest
from unittest.mock import MagicMock
from analytics_tool.index_inspection import inspect, verified_property, detail
from analytics_tool.overview import build
from analytics_tool.site_profiles import make_profile
from SiteHealth import display_finding

PROP = "https://example.test/"
URL = PROP + "m?m=1"

class IndexInspectionTests(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.request = self.client.sc.urlInspection.return_value.index.return_value.inspect
        self.request.return_value.execute.return_value = {"inspectionResult": {"indexStatusResult":{
            "verdict":"PASS", "coverageState":"Indexed", "googleCanonical":PROP+"m",
            "lastCrawlTime":"2026-12-10T00:00:00Z"}}}
        self.profile = make_profile("example", PROP, sc=PROP)

    def test_exact_request_and_unknown(self):
        rec = inspect(self.client, PROP, URL)
        self.request.assert_called_once_with(body={"inspectionUrl":URL, "siteUrl":PROP, "languageCode":"tr-TR"})
        self.request.return_value.execute.assert_called_once_with(num_retries=0)
        self.assertIn("Bilinmiyor", detail(rec))
        self.assertIn("canlı test değildir", detail(rec))
        self.assertEqual(rec["url"], URL)
        self.assertEqual(rec["fields"]["googleCanonical"], PROP+"m")

    def test_unverified_scope_blocks(self):
        for profile, sites, url, source in [(None, {}, URL, None),
            (self.profile, {}, URL, PROP), (self.profile, {"x":PROP}, "http://example.test/m", PROP),
            (self.profile, {"x":PROP}, URL, "sc-domain:example.test"),
            (self.profile, {"x":PROP}, URL+"#fragment", PROP)]:
            with self.assertRaises(ValueError):
                verified_property(profile, sites, url, source)
        self.assertEqual(verified_property(self.profile, {"x":PROP}, URL, PROP), PROP)
        with self.assertRaises(ValueError):
            inspect(self.client, PROP, "https://other.test/")
        self.request.assert_not_called()

    def test_empty_response_is_not_failure_verdict(self):
        self.request.return_value.execute.return_value = {}
        with self.assertRaises(ValueError):
            inspect(self.client, PROP, URL)

    def test_overview_only_exact_url_and_property(self):
        rec = inspect(self.client, PROP, URL)
        traffic = dict(property=PROP, dates=("a","b","c","d"),
                       rows=[(URL,100,50,-50),(PROP+"m",90,60,-30)])
        report = build(self.profile, traffic=traffic, index_records=[rec,dict(rec, property="https://other.test/")])
        self.assertIn("Google dizin kaydı", report["actions"][0][3])
        self.assertNotIn("Google dizin kaydı", report["actions"][1][3])
        section = next(s for s in report["sections"] if s[0]=="Google dizin durumu")
        self.assertEqual(len(section[3]),1)
        self.assertIn("2026-12-10T00:00:00Z",section[3][0])

    def test_localized_view_keeps_raw_values(self):
        msg = "GA4 tag present: G-ABCDEF123"
        self.assertEqual(display_finding(msg,"en"),msg)
        self.assertEqual(display_finding(msg,"tr"),"GA4 etiketi bulundu: G-ABCDEF123")
        self.assertIn("62 gün",display_finding("SSL certificate valid until 2027-02-22 (62 days left)","tr"))
        self.assertEqual(display_finding("★ SPEED SCORE: 100/100","tr"),"★ HIZ PUANI: 100/100")
        self.assertIn("ÖLÇÜLEMEDİ",display_finding("★ SPEED SCORE: NOT MEASURED — page could not be opened","tr"))
