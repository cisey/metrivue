"""Targeted synthetic offline tests for Paket 7 language/viewport declarations."""
from email.message import Message
import json
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import MagicMock

from analytics_tool import bulk_seo, language_audit
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate
from analytics_tool.technical import Crawl, detail
from analytics_tool.technical_ui import BulkSeoWindow, TechnicalTab
from SiteHealth import Page

HOST = "https://pilot.example"


def _html_resp(body, status=200):
    msg = Message()
    msg["Content-Type"] = "text/html; charset=utf-8"
    return status, msg, body.encode("utf-8")


def _audit_pages(pages):
    table = {HOST + "/robots.txt": (404, {}, b"")}
    table.update(pages)
    crawl = Crawl(HOST + "/", delay=0, transport=table.__getitem__)
    rows = {}
    for url in pages:
        rows[url] = crawl.audit(url, check_links=False)
    return rows, crawl


class LanguageAuditTests(unittest.TestCase):
    def test_static_html_declarations_invalid_conflicts_xdefault_viewport_and_unknown(self):
        template_html = (
            '<html><head><template>'
            '<link rel="alternate" hreflang="tr" href="/tpl">'
            '<meta name="viewport" content="width=device-width">'
            '</template></head><body><p>T</p></body></html>'
        )
        pages = {
            HOST + "/ok": _html_resp(
                '<html lang="tr"><head>'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<link rel="alternate" hreflang="tr" href="/ok">'
                '<link rel="alternate" hreflang="en-US" href="/en/ok">'
                '<link rel="alternate" hreflang="x-default" href="/ok">'
                '</head><body><p>Ok</p></body></html>'
            ),
            HOST + "/missing": _html_resp(
                '<html><head><meta name="viewport" content="width=1024"></head>'
                '<body><p>M</p></body></html>'
            ),
            HOST + "/invalid": _html_resp(
                '<html lang="en_US"><head><meta name="viewport" content="">'
                '<link rel="alternate" hreflang="tr_TR" href="/x">'
                '<link rel="alternate" hreflang="en" href="">'
                '</head><body><p>B</p></body></html>'
            ),
            HOST + "/conflict": _html_resp(
                '<html lang="tr"><head><meta name="viewport" content="width=device-width">'
                '<link rel="alternate" hreflang="en" href="/a">'
                '<link rel="alternate" hreflang="EN" href="/b">'
                '<link rel="alternate" hreflang="x-default" href="/a">'
                '<link rel="alternate" hreflang="x-default" href="/b">'
                '</head><body><p>C</p></body></html>'
            ),
            HOST + "/multi-html": _html_resp(
                '<html lang="tr"><html lang="en"><head></head><body><p>X</p></body></html>'
            ),
            HOST + "/template": _html_resp(template_html),
            HOST + "/partial": _html_resp(
                '<html lang="tr"><head><meta name="viewport" content="width=device-width"></head>'
                '<body><p>P'
            ),
        }
        rows, crawl = _audit_pages(pages)
        # Only robots.txt + audited pages; hreflang targets are never fetched.
        self.assertEqual(crawl.calls, 1 + len(pages))
        for target in ("/en/ok", "/a", "/b", "/x"):
            self.assertNotIn(HOST + target, crawl.cache)
        self.assertNotIn("html_lang", rows[HOST + "/partial"])
        self.assertNotIn("hreflang", rows[HOST + "/partial"])
        self.assertNotIn("viewport", rows[HOST + "/partial"])
        self.assertTrue(json.dumps(rows[HOST + "/ok"]))

        # Legacy SiteHealth parser still sees template tags; new evidence ignores them.
        legacy = Page()
        legacy.feed(template_html)
        legacy.close()
        self.assertTrue(any(
            tag == "meta" and attrs.get("name", "").lower() == "viewport"
            for tag, attrs, _, _ in legacy.tags
        ))

        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        by_url = {page["url"]: page["language"] for page in analysis["pages"]}

        ok = by_url[HOST + "/ok"]
        self.assertEqual(ok["html_lang"]["status"], "Dil etiketi geçerli")
        self.assertEqual(ok["html_lang"]["values"], ["tr"])
        self.assertEqual(ok["hreflang"]["status"], "hreflang geçerli")
        self.assertEqual(ok["hreflang"]["count"], 3)
        self.assertEqual(ok["hreflang"]["x_default"]["status"], "Var")
        self.assertEqual(ok["hreflang"]["x_default"]["hrefs"], ["/ok"])
        self.assertEqual(ok["viewport"]["status"], "Viewport: width=device-width")
        self.assertTrue(ok["viewport"]["width_device_width"])

        missing = by_url[HOST + "/missing"]
        self.assertEqual(missing["html_lang"]["status"], "Dil etiketi eksik")
        self.assertEqual(missing["hreflang"]["status"], "Gözlenmedi (0)")
        self.assertEqual(missing["hreflang"]["x_default"]["status"], "Yok")
        self.assertEqual(missing["viewport"]["status"], "Viewport: width=device-width yok")
        self.assertFalse(missing["viewport"]["width_device_width"])

        invalid = by_url[HOST + "/invalid"]
        self.assertEqual(invalid["html_lang"]["status"], "Dil etiketi geçersiz")
        self.assertEqual(invalid["html_lang"]["invalid"], ["en_US"])
        self.assertEqual(invalid["hreflang"]["status"], "hreflang geçersiz")
        self.assertIn("tr_TR", invalid["hreflang"]["invalid"])
        self.assertIn("en", invalid["hreflang"]["missing_hrefs"])
        self.assertEqual(invalid["viewport"]["status"], "Viewport içeriği boş")
        self.assertFalse(invalid["viewport"]["width_device_width"])

        conflict = by_url[HOST + "/conflict"]
        self.assertEqual(conflict["hreflang"]["status"], "hreflang çakışıyor")
        self.assertEqual(conflict["hreflang"]["conflicts"][0]["tag"], "en")
        self.assertEqual(conflict["hreflang"]["conflicts"][0]["hrefs"], ["/a", "/b"])
        self.assertEqual(conflict["hreflang"]["x_default"]["status"], "x-default çakışıyor")
        self.assertTrue(conflict["hreflang"]["x_default"]["conflicting"])

        self.assertEqual(by_url[HOST + "/multi-html"]["html_lang"]["status"], "Dil etiketi çakışıyor")
        self.assertEqual(by_url[HOST + "/multi-html"]["html_lang"]["conflicting"], ["en", "tr"])

        template = by_url[HOST + "/template"]
        self.assertEqual(template["html_lang"]["status"], "Dil etiketi eksik")
        self.assertEqual(template["hreflang"]["status"], "Gözlenmedi (0)")
        self.assertEqual(template["viewport"]["status"], "Viewport yok")

        partial = by_url[HOST + "/partial"]
        self.assertEqual(partial["html_lang"]["status"], "Bilinmiyor")
        self.assertEqual(partial["html_lang"]["values"], None)
        self.assertEqual(partial["hreflang"]["status"], "Bilinmiyor")
        self.assertEqual(partial["hreflang"]["count"], None)
        self.assertEqual(partial["viewport"]["status"], "Bilinmiyor")

        # Legacy complete row without new evidence keys stays unknown, never guessed.
        legacy_row = {
            "url": HOST + "/legacy", "status": 200, "chain": [(HOST + "/legacy", 200)],
            "error": "", "html_checked": True, "html_complete": True, "issues": [], "links": [],
        }
        legacy_analysis = language_audit.analyze_row(legacy_row, base_url=HOST + "/legacy")
        self.assertEqual(legacy_analysis["html_lang"]["status"], "Bilinmiyor")
        self.assertEqual(legacy_analysis["hreflang"]["x_default"]["status"], "Bilinmiyor")
        self.assertEqual(legacy_analysis["viewport"]["status"], "Bilinmiyor")
        self.assertEqual(language_audit.analyze_row(dict(legacy_row, status=True))["viewport"]["status"], "Bilinmiyor")
        self.assertEqual(language_audit.analyze_row(dict(legacy_row, html_complete=False))["html_lang"]["status"], "Bilinmiyor")

        md = bulk_seo.format_report(analysis, lambda text: text)
        self.assertIn("[Dil / Viewport]", md)
        self.assertIn(language_audit.LANGUAGE_ADVISORY, md)
        self.assertIn("hreflang çakışıyor", md)
        en_md = bulk_seo.format_report(analysis, lambda text: translate(text, "en"))
        self.assertIn("Language / Viewport", en_md)
        self.assertIn("Valid language tag", en_md)
        self.assertIn("Conflicting hreflang", en_md)
        self.assertIn("Viewport: width=device-width", en_md)
        self.assertIn("Static HTML language tag and viewport declarations only", en_md)
        self.assertNotIn("Dil etiketi", en_md)

    def test_evidence_limits_are_marked_partial_and_unknown(self):
        many_links = "".join(
            f'<link rel="alternate" hreflang="l{idx}" href="/p{idx}">'
            for idx in range(language_audit.MAX_HREFLANG + 3)
        )
        many_metas = "".join(
            '<meta name="viewport" content="width=1024">'
            for _ in range(language_audit.MAX_VIEWPORT_META + 2)
        )
        html_tags = "".join(f'<html lang="tr">' for _ in range(language_audit.MAX_HTML_LANG + 1))
        pages = {
            HOST + "/hreflang-limit": _html_resp(
                f'<html lang="tr"><head>{many_links}</head><body><p>L</p></body></html>'
            ),
            HOST + "/viewport-limit": _html_resp(
                f'<html><head>{many_metas}</head><body><p>V</p></body></html>'
            ),
            HOST + "/html-limit": _html_resp(f'{html_tags}<head></head><body><p>H</p></body></html>'),
        }
        rows, _ = _audit_pages(pages)
        self.assertTrue(rows[HOST + "/hreflang-limit"]["hreflang_truncated"])
        self.assertEqual(len(rows[HOST + "/hreflang-limit"]["hreflang"]), language_audit.MAX_HREFLANG)
        self.assertTrue(rows[HOST + "/viewport-limit"]["viewport_truncated"])
        self.assertTrue(rows[HOST + "/html-limit"]["html_lang_truncated"])

        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        by_url = {page["url"]: page["language"] for page in analysis["pages"]}
        hreflang = by_url[HOST + "/hreflang-limit"]["hreflang"]
        self.assertEqual(hreflang["status"], "Kısmi (sınır aşıldı)")
        self.assertEqual(hreflang["count"], language_audit.MAX_HREFLANG)
        self.assertTrue(language_audit.has_truncation(by_url[HOST + "/hreflang-limit"]))
        self.assertEqual(by_url[HOST + "/viewport-limit"]["viewport"]["status"], "Kısmi (sınır aşıldı)")
        self.assertIsNone(by_url[HOST + "/viewport-limit"]["viewport"]["width_device_width"])
        self.assertEqual(by_url[HOST + "/html-limit"]["html_lang"]["status"], "Kısmi (sınır aşıldı)")

    def test_language_tab_tr_en_and_sample_isolation(self):
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.busy = False
        app._set_busy = MagicMock()
        app.active_profile = lambda: None
        app.page_tab = MagicMock(sample=True, loaded_caption="", rows=[], currency=None)
        app.ui_preferences = {"theme": "light", "language": "tr"}
        app.palette = PALETTES["light"]
        app.tr = lambda text: translate(text, app.ui_preferences["language"])
        app.overview_tab = MagicMock()

        tab = TechnicalTab(app, app)
        tab.pack(fill="both", expand=True)
        tab.example()
        self.assertIsNone(tab.sitemap_evidence)
        tab.open_bulk_audit()
        window = tab.bulk_window
        self.assertIsInstance(window, BulkSeoWindow)
        self.assertEqual(len(window.notebook.tabs()), 5)
        window.geometry("840x650+0+0")
        window.notebook.select(4)
        window.update_idletasks()
        window.update()
        tree = window.trees["language"]
        self.assertTrue(tree.winfo_ismapped())
        home_iid = next(i for i in tree.get_children() if tree.item(i, "values")[0] == HOST + "/")
        values = tree.item(home_iid, "values")
        self.assertEqual(values[1], "Dil etiketi eksik")
        self.assertEqual(values[2], "Gözlenmedi (0)")
        self.assertEqual(values[3], "Yok")
        self.assertEqual(values[4], "Viewport yok")
        self.assertIn(language_audit.LANGUAGE_ADVISORY, window.row_details[("language", home_iid)])

        app.ui_preferences["language"] = "en"
        app.ui_preferences["theme"] = "dark"
        app.palette = PALETTES["dark"]
        apply_palette(window, "dark")
        localize(window, "en")
        window.update_idletasks()
        self.assertEqual(ttk.Style(window).theme_use(), "Metrivue_dark")
        self.assertEqual(window.notebook.tab(4, "text"), "Language / Viewport")
        values = tree.item(home_iid, "values")
        self.assertEqual(values[1], "Missing language tag")
        self.assertEqual(values[2], "Not observed (0)")
        self.assertEqual(values[3], "No")
        self.assertEqual(values[4], "No viewport")
        self.assertIn("Static HTML language tag and viewport declarations only", window.row_details[("language", home_iid)])
        tab.reset()
        self.assertFalse(window.winfo_exists())

    def test_invalid_hrefs_empty_xdefault_and_no_network_fetch(self):
        pages = {
            HOST + "/bad": _html_resp(
                '<html lang="tr"><head><meta name="viewport" content="width=device-width">'
                '<link rel="alternate" hreflang="tr" href="javascript:alert(1)">'
                '<link rel="alternate" hreflang="en" href="mailto:a@example.com">'
                '<link rel="alternate" hreflang="de" href="http://">'
                '<link rel="alternate" hreflang="fr" href="https://user:pass@pilot.example/x">'
                '<link rel="alternate" hreflang="es" href="https://pilot.example:bad/x">'
                '<link rel="alternate" hreflang="x-default" href="">'
                '</head><body><p>Bad</p></body></html>'
            ),
            HOST + "/xbad": _html_resp(
                '<html lang="tr"><head>'
                '<link rel="alternate" hreflang="x-default" href="javascript:void(0)">'
                '</head><body><p>X</p></body></html>'
            ),
        }
        rows, crawl = _audit_pages(pages)
        self.assertEqual(crawl.calls, 3)
        for target in ("javascript:alert(1)", "mailto:a@example.com", "https://user:pass@pilot.example/x"):
            self.assertNotIn(target, crawl.cache)
        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        by_url = {page["url"]: page["language"] for page in analysis["pages"]}

        bad = by_url[HOST + "/bad"]
        self.assertEqual(bad["hreflang"]["status"], "hreflang geçersiz")
        self.assertEqual({tag for tag, _ in bad["hreflang"]["invalid_hrefs"]}, {"tr", "en", "de", "fr", "es"})
        self.assertEqual(bad["hreflang"]["x_default"]["status"], "x-default boş")
        self.assertEqual(bad["hreflang"]["x_default"]["hrefs"], [""])
        self.assertNotIn("x-default", bad["hreflang"]["missing_hrefs"])
        self.assertEqual(bad["hreflang"]["conflicts"], [])

        xbad = by_url[HOST + "/xbad"]
        self.assertEqual(xbad["hreflang"]["status"], "hreflang geçersiz")
        self.assertEqual(xbad["hreflang"]["x_default"]["status"], "x-default geçersiz")
        self.assertEqual({tag for tag, _ in xbad["hreflang"]["invalid_hrefs"]}, {"x-default"})

    def test_long_values_overflow_before_clip_and_stay_partial(self):
        long_href = HOST + "/" + ("a" * 300)
        body = (
            '<html lang="' + ("t" * 100) + '"><head>'
            '<meta name="viewport" content="width=device-width, ' + ("x" * 300) + '">'
            f'<link rel="alternate" hreflang="tr" href="{long_href}">'
            f'<link rel="alternate" hreflang="tr" href="{long_href}">'
            '<link rel="alternate" hreflang="x-default" href="' + HOST + "/" + ("b" * 300) + '">'
            '</head><body><p>Long</p></body></html>'
        )
        rows, _ = _audit_pages({HOST + "/long": _html_resp(body)})
        row = rows[HOST + "/long"]
        self.assertTrue(row["html_lang_truncated"])
        self.assertTrue(row["hreflang_truncated"])
        self.assertTrue(row["viewport_truncated"])
        self.assertEqual(len(row["html_lang"][0]), language_audit.MAX_TAG_CHARS)
        self.assertEqual(len(row["hreflang"][0][1]), language_audit.MAX_HREF_CHARS)
        self.assertEqual(len(row["viewport"][0]), 240)

        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        lang = analysis["pages"][0]["language"]
        self.assertEqual(lang["html_lang"]["status"], "Kısmi (sınır aşıldı)")
        self.assertEqual(lang["html_lang"]["invalid"], [])
        self.assertEqual(lang["html_lang"]["conflicting"], [])
        self.assertEqual(lang["hreflang"]["status"], "Kısmi (sınır aşıldı)")
        self.assertEqual(lang["hreflang"]["conflicts"], [])
        self.assertEqual(lang["hreflang"]["x_default"]["status"], "Kısmi (sınır aşıldı)")
        self.assertEqual(lang["viewport"]["status"], "Kısmi (sınır aşıldı)")
        self.assertIsNone(lang["viewport"]["width_device_width"])
        self.assertTrue(language_audit.has_truncation(lang))

    def test_detail_uses_same_base_and_tr_en_new_text(self):
        pages = {
            HOST + "/blog/page": _html_resp(
                '<html lang="tr"><head><base href="/blog/">'
                '<meta name="viewport" content="width=device-width">'
                '<link rel="alternate" hreflang="tr" href="page">'
                f'<link rel="alternate" hreflang="tr" href="{HOST}/blog/page">'
                '<link rel="alternate" hreflang="x-default" href="/blog/page">'
                '</head><body><p>Page</p></body></html>'
            ),
        }
        rows, _ = _audit_pages(pages)
        row = rows[HOST + "/blog/page"]
        analysis = bulk_seo.analyze_observations(HOST + "/", [row])
        lang = analysis["pages"][0]["language"]
        self.assertEqual(lang["hreflang"]["status"], "hreflang geçerli")
        self.assertEqual(lang["hreflang"]["conflicts"], [])

        tr_detail = detail(row)
        self.assertIn("Dil / Viewport", tr_detail)
        self.assertIn("hreflang geçerli", tr_detail)
        self.assertNotIn("Çakışan etiketler: tr", tr_detail)
        en_detail = detail(row, lambda text: translate(text, "en"))
        self.assertIn("Language / Viewport", en_detail)
        self.assertIn("Valid hreflang", en_detail)
        self.assertIn("Invalid hrefs", en_detail)
        self.assertNotIn("hreflang geçerli", en_detail)

        # Without link_base, detail and bulk both resolve through the final chain URL.
        synthetic = {
            "url": HOST + "/x", "status": 200, "chain": [(HOST + "/x", 200)],
            "error": "", "html_checked": True, "html_complete": True, "issues": [], "links": [],
            "html_lang": ["tr"], "html_lang_truncated": False,
            "hreflang": [["tr", "/x"], ["tr", HOST + "/x"]], "hreflang_truncated": False,
            "viewport": ["width=device-width"], "viewport_truncated": False,
        }
        synthetic_analysis = bulk_seo.analyze_observations(HOST + "/", [synthetic])
        synthetic_lang = synthetic_analysis["pages"][0]["language"]
        self.assertEqual(synthetic_lang["hreflang"]["status"], "hreflang geçerli")
        self.assertEqual(synthetic_lang["hreflang"]["conflicts"], [])
        self.assertIn("hreflang geçerli", detail(synthetic))


if __name__ == "__main__":
    unittest.main()
