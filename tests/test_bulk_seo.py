"""Targeted positive and negative regressions for Paket 4 local bulk SEO audit."""
from email.message import Message
import json
from pathlib import Path
import sqlite3
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import MagicMock, patch

from analytics_tool import bulk_seo
from analytics_tool.appearance import PALETTES, apply_palette, localize, translate, walk
from analytics_tool.site_profiles import make_profile, persisted_profile
from analytics_tool.technical import Crawl, MAX_JSONLD_BLOCKS, MAX_JSONLD_BYTES, exact_http_url
from analytics_tool.technical_ui import BulkSeoWindow, TechnicalTab
from analytics_tool.tracking import History

HOST = "https://pilot.example"


def _html_resp(body, headers=None, status=200):
    msg = Message()
    msg["Content-Type"] = "text/html; charset=utf-8"
    for k, v in (headers or {}).items():
        msg[k] = v
    raw = body.encode("utf-8") if isinstance(body, str) else body
    return status, msg, raw


def _audit_map(pages, base=HOST + "/", check_links=False):
    table = {HOST + "/robots.txt": (404, {}, b"")}
    table.update(pages)
    crawl = Crawl(base, delay=0, transport=table.__getitem__)
    out = {}
    for url in pages:
        if url.endswith("/robots.txt"):
            continue
        out[url] = crawl.audit(url, check_links=check_links)
    return out, crawl


class BulkSeoTests(unittest.TestCase):
    def test_duplicates_exclude_empty_partial_redirect_and_canonical_aliases(self):
        body_post = (
            '<html><head><title>Ortak Başlık</title>'
            '<meta name="description" content="Ortak Açıklama">'
            f'<link rel="canonical" href="{HOST}/post"></head>'
            '<body><h1>Post</h1><p>Aynı gövde metni burada.</p></body></html>'
        )
        body_mobile = (
            '<html><head><title>Ortak   Başlık</title>'
            '<meta name="description" content="ortak açıklama">'
            f'<link rel="canonical" href="{HOST}/post"></head>'
            '<body><h1>Post</h1><p>aynı GÖVDE metni burada.</p></body></html>'
        )
        body_other = (
            '<html><head><title>ortak başlık</title>'
            '<meta name="description" content="Ortak açıklama">'
            f'<link rel="canonical" href="{HOST}/other"></head>'
            '<body><h1>Post</h1><p>Aynı gövde metni burada.</p></body></html>'
        )
        body_empty_1 = '<html><head><title></title><meta name="description" content="  "></head><body></body></html>'
        body_empty_2 = '<html><head><title>   </title><meta name="description" content=""></head><body></body></html>'
        body_partial = '<html><head><title>ortak başlık</title><meta name="description" content="ortak açıklama"></head><body>Aynı gövde metni burada.'

        # Canonical alias only (/a + /b -> /master) must not be flagged as duplicate.
        body_master = '<html><head><title>Tekil</title><link rel="canonical" href="https://pilot.example/master"></head><body><p>Benzersiz</p></body></html>'
        body_alias = '<html><head><title>Tekil</title><link rel="canonical" href="https://pilot.example/master"></head><body><p>Benzersiz</p></body></html>'

        pages = {
            HOST + "/post": _html_resp(body_post),
            HOST + "/post?m=1": _html_resp(body_mobile),
            HOST + "/other": _html_resp(body_other),
            HOST + "/old-post": (301, {"Location": "/post"}, b""),
            HOST + "/empty1": _html_resp(body_empty_1),
            HOST + "/empty2": _html_resp(body_empty_2),
            HOST + "/partial": _html_resp(body_partial),
            HOST + "/404": _html_resp(body_post, status=404),
            HOST + "/alias-a": _html_resp(body_master),
            HOST + "/alias-b": _html_resp(body_alias),
        }
        rows, _ = _audit_map(pages)

        # Raw HTML/body must never be stored in the observation dict; only 64-hex hash.
        self.assertNotIn("Aynı gövde metni burada.", json.dumps(rows[HOST + "/post"], ensure_ascii=False))
        self.assertRegex(rows[HOST + "/post"]["content_hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(rows[HOST + "/empty1"]["content_hash"], "")
        self.assertNotIn("content_hash", rows[HOST + "/partial"])

        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        self.assertEqual(analysis["redirect_aliases"], [(HOST + "/old-post", HOST + "/post")])
        self.assertEqual(analysis["canonical_aliases_skipped"], 2)  # /alias-a+/alias-b for title & hash

        dups_by_kind = {d["kind"]: d for d in analysis["duplicates"]}
        self.assertEqual(set(dups_by_kind), {"Title", "Meta description", "Tam içerik (hash)"})
        for kind in ("Title", "Meta description", "Tam içerik (hash)"):
            # Only the two distinct canonical clusters (/other and /post) appear.
            self.assertEqual(dups_by_kind[kind]["urls"], [HOST + "/other", HOST + "/post"])
            self.assertEqual(dups_by_kind[kind]["count"], 2)
        self.assertTrue(dups_by_kind["Tam içerik (hash)"]["value"].startswith("sha256:"))

    def test_template_isolated_from_bulk_evidence_and_legacy_audit_preserved(self):
        body = (
            '<html><body>'
            '<template>'
            '<base href="https://evil.example/">'
            '<title>Tpl Title</title>'
            '<meta name="description" content="Tpl Desc">'
            '<meta http-equiv="refresh" content="0;url=/tpl">'
            '<meta property="og:title" content="Tpl OG">'
            '<a href="/tpl-link">Tpl</a>'
            '<img src="http://pilot.example/tpl.png">'
            '<script type="application/ld+json">{"@type":"Product"}</script>'
            '<meta name="robots" content="noindex">'
            '</template>'
            '<p>Gerçek içerik</p>'
            '</body></html>'
        )
        rows, _ = _audit_map({HOST + "/": _html_resp(body)})
        row = rows[HOST + "/"]
        # Legacy SiteHealth.Page behavior remains intact (sees template tags).
        self.assertTrue(any("noindex" in msg for _, msg in row["issues"]))
        self.assertFalse(any("Title eksik" in msg for _, msg in row["issues"]))
        # Paket 4 TrackingPage evidence ignores everything inside <template>.
        self.assertEqual(row["title"], "")
        self.assertEqual(row["description"], [])
        self.assertEqual(row["link_base"], HOST + "/")
        self.assertEqual(row["meta_refresh"], [])
        self.assertEqual(row["internal_links"], [])
        self.assertEqual(row["http_links"], [])
        self.assertEqual(row["mixed_subresources"], [])
        self.assertEqual(row["open_graph"], {})
        self.assertEqual(row["jsonld"], {"valid": 0, "invalid": 0, "truncated": 0, "types": []})

    def test_link_graph_inlinks_depth_orphan_candidates_base_url_and_query_semantics(self):
        pages = {
            HOST + "/": _html_resp(
                '<html><head><base href="/blog/"><title>Ana</title></head>'
                '<body>'
                '<a href="a">A1</a>'
                '<a href="a#frag">A2</a>'
                '<a href="/">Self</a>'
                '<a href="a?m=1">AMobile</a>'
                '<a href="a/">ATrail</a>'
                '<a href="A">ACaps</a>'
                '<a href="https://evil.example/ext">Ext</a>'
                '</body></html>'
            ),
            HOST + "/blog/a": _html_resp(
                '<html><head><base href="javascript:alert(1)"><title>A</title></head>'
                '<body><a href="/blog/b">B</a><a href="/blog/a">Self</a></body></html>'
            ),
            HOST + "/blog/a?m=1": _html_resp('<html><title>AM</title><body><p>Mobile</p></body></html>'),
            HOST + "/blog/a/": _html_resp('<html><title>AT</title><body><p>Slash</p></body></html>'),
            HOST + "/blog/A": _html_resp('<html><title>AC</title><body><p>Upper</p></body></html>'),
            HOST + "/blog/b": _html_resp('<html><title>B</title><body><p>Leaf</p></body></html>'),
            HOST + "/orphan": _html_resp('<html><title>O</title><body><p>Orphan</p></body></html>'),
        }
        rows, crawl = _audit_map(pages, check_links=False)
        # Zero extra requests beyond robots.txt + 7 audited pages.
        self.assertEqual(crawl.calls, 8)
        self.assertEqual(rows[HOST + "/"]["link_base"], HOST + "/blog/")
        self.assertEqual(rows[HOST + "/blog/a"]["link_base"], HOST + "/blog/a")  # unsafe base ignored
        home_links = rows[HOST + "/"]["internal_links"]
        self.assertIn(HOST + "/blog/a", home_links)
        self.assertIn(HOST + "/blog/a?m=1", home_links)
        self.assertIn(HOST + "/blog/a/", home_links)
        self.assertIn(HOST + "/blog/A", home_links)
        self.assertNotIn("https://evil.example/ext", home_links)
        # Distinct query/slash/case variants must remain separate.
        self.assertEqual(exact_http_url(HOST + "/blog/a?m=1#x"), HOST + "/blog/a?m=1")
        self.assertNotEqual(exact_http_url(HOST + "/blog/a"), exact_http_url(HOST + "/blog/a?m=1"))
        self.assertNotEqual(exact_http_url(HOST + "/blog/a"), exact_http_url(HOST + "/blog/a/"))
        self.assertNotEqual(exact_http_url(HOST + "/blog/a"), exact_http_url(HOST + "/blog/A"))

        sitemap = {
            "base": HOST + "/",
            "urls": (HOST + "/orphan", HOST + "/unscanned", "https://evil.example/ignore"),
            "complete": False,
        }
        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values(), sitemap_evidence=sitemap)
        self.assertTrue(analysis["scope"]["partial_scope"])
        by_url = {n["url"]: n for n in analysis["link_graph"]}
        self.assertNotIn("https://evil.example/ignore", by_url)
        # Self-link and duplicate #frag link must not inflate unique inlinks.
        self.assertEqual(by_url[HOST + "/"]["inlinks"], 0)
        self.assertEqual(by_url[HOST + "/"]["depth"], 0)
        self.assertEqual(by_url[HOST + "/blog/a"]["inlinks"], 1)
        self.assertEqual(by_url[HOST + "/blog/a"]["depth"], 1)
        self.assertEqual(by_url[HOST + "/blog/b"]["inlinks"], 1)
        self.assertEqual(by_url[HOST + "/blog/b"]["depth"], 2)
        self.assertIsNone(by_url[HOST + "/orphan"]["depth"])
        self.assertTrue(by_url[HOST + "/orphan"]["orphan_candidate"])
        self.assertEqual(by_url[HOST + "/orphan"]["status_note"], "Yetim adayı (kısmi kapsam)")
        self.assertFalse(by_url[HOST + "/unscanned"]["orphan_candidate"])
        self.assertEqual(by_url[HOST + "/unscanned"]["status_note"], "Taranmadı")
        self.assertTrue(by_url[HOST + "/unscanned"]["in_sitemap"])

        # Without start node scanned, depth is unknown (None), never 0.
        without_home = [r for u, r in rows.items() if u != HOST + "/"]
        no_root_analysis = bulk_seo.analyze_observations(HOST + "/", without_home, sitemap_evidence=sitemap)
        self.assertFalse(no_root_analysis["scope"]["depth_known"])
        self.assertTrue(all(n["depth"] is None for n in no_root_analysis["link_graph"]))

        # Wrong-host sitemap is ignored.
        wrong_sm = bulk_seo.analyze_observations(HOST + "/", rows.values(), sitemap_evidence={"base": "https://other.example/", "urls": (HOST + "/x",), "complete": True})
        self.assertFalse(wrong_sm["scope"]["sitemap_valid"])
        self.assertEqual(wrong_sm["scope"]["sitemap_count"], 0)

    def test_title_meta_px_advisory_and_meta_refresh(self):
        pages = {
            HOST + "/ok": _html_resp(
                '<html><head><title>Kısa ve net bir başlık örneği</title>'
                '<meta name="description" content="Bu sayfa için yeterli uzunlukta örnek bir meta açıklama metni yer almaktadır.">'
                '<meta http-equiv="refresh" content="5;url=/yeni">'
                '</head><body><p>Test</p></body></html>'
            ),
            HOST + "/empty": _html_resp('<html><head><title></title></head><body></body></html>'),
            HOST + "/partial": _html_resp('<html><head><title>Yarım</title>'),
        }
        rows, _ = _audit_map(pages)
        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        by_url = {p["url"]: p for p in analysis["pages"]}

        ok = by_url[HOST + "/ok"]
        self.assertGreater(ok["title_chars"], 0)
        self.assertGreater(ok["title_px"], 0)
        self.assertEqual(ok["meta_refresh"], ["5;url=/yeni"])

        empty = by_url[HOST + "/empty"]
        self.assertEqual(empty["title_chars"], 0)
        self.assertEqual(empty["title_px"], 0)
        self.assertEqual(empty["title_note"], "Boş")
        self.assertEqual(empty["meta_refresh"], [])

        partial = by_url[HOST + "/partial"]
        self.assertIsNone(partial["title_chars"])
        self.assertIsNone(partial["title_px"])
        self.assertEqual(partial["title_note"], "Bilinmiyor")
        self.assertIsNone(partial["meta_refresh"])

        report_text = bulk_seo.format_report(analysis, lambda t: t)
        self.assertIn(bulk_seo.PX_ADVISORY, report_text)

    def test_http_links_vs_mixed_subresources_and_https_canonical_chains(self):
        https_only_link = (
            '<html><head><title>Links</title></head><body>'
            '<a href="http://other.example/page">HTTP Link</a>'
            '</body></html>'
        )
        https_mixed = (
            '<html><head><title>Mixed</title>'
            '<link rel="stylesheet" href="http://cdn.example/a.css">'
            '<script src="http://cdn.example/a.js"></script>'
            '<link rel="canonical" href="http://pilot.example/plain">'
            '</head><body>'
            '<img src="http://cdn.example/a.png" srcset="http://cdn.example/a2.png 2x, https://cdn.example/ok.png 3x">'
            '<iframe src="http://cdn.example/frame"></iframe>'
            '</body></html>'
        )
        canon_redir_src = f'<html><head><link rel="canonical" href="{HOST}/redir"></head><body></body></html>'
        canon_404_src = f'<html><head><link rel="canonical" href="{HOST}/missing"></head><body></body></html>'
        canon_loop_a = f'<html><head><link rel="canonical" href="{HOST}/loop-b"></head><body></body></html>'
        canon_loop_b = f'<html><head><link rel="canonical" href="{HOST}/loop-a"></head><body></body></html>'
        canon_chain_a = f'<html><head><link rel="canonical" href="{HOST}/chain-b"></head><body></body></html>'
        canon_chain_b = f'<html><head><link rel="canonical" href="{HOST}/dest"></head><body></body></html>'
        canon_unscanned = f'<html><head><link rel="canonical" href="{HOST}/not-crawled"></head><body></body></html>'
        http_page = (
            '<html><head><title>Plain HTTP</title></head>'
            '<body><img src="http://cdn.example/ok.png"></body></html>'
        )
        data = {
            HOST + "/robots.txt": (404, {}, b""),
            "http://pilot.example/robots.txt": (404, {}, b""),
            HOST + "/links": _html_resp(https_only_link),
            HOST + "/mixed": _html_resp(https_mixed),
            HOST + "/c-redir": _html_resp(canon_redir_src),
            HOST + "/redir": (301, {"Location": "/dest"}, b""),
            HOST + "/dest": _html_resp("<html><body>Dest</body></html>"),
            HOST + "/c-404": _html_resp(canon_404_src),
            HOST + "/missing": (404, {}, b""),
            HOST + "/loop-a": _html_resp(canon_loop_a),
            HOST + "/loop-b": _html_resp(canon_loop_b),
            HOST + "/chain-a": _html_resp(canon_chain_a),
            HOST + "/chain-b": _html_resp(canon_chain_b),
            HOST + "/c-unscanned": _html_resp(canon_unscanned),
            "https://pilot.example/downgrade": (301, {"Location": "http://pilot.example/plain"}, b""),
            "http://pilot.example/plain": _html_resp(http_page),
        }
        crawl = Crawl(HOST + "/", delay=0, transport=data.__getitem__)
        rows = [crawl.audit(u, check_links=False) for u in data if not u.endswith("/robots.txt")]
        # Verify zero extra fetch for unscanned canonical target or external links.
        self.assertNotIn(HOST + "/not-crawled", crawl.cache)

        # Synthetic row with missing chain -> Bilinmiyor.
        rows.append({
            "url": HOST + "/no-chain", "status": 200, "chain": [], "error": "",
            "html_checked": True, "html_complete": True, "issues": [], "links": [],
        })
        analysis = bulk_seo.analyze_observations(HOST + "/", rows)
        by_url = {p["url"]: p for p in analysis["pages"]}

        self.assertEqual(by_url[HOST + "/links"]["http_links"], ["http://other.example/page"])
        self.assertEqual(by_url[HOST + "/links"]["mixed_subresources"], [])

        mixed = by_url[HOST + "/mixed"]
        self.assertEqual(
            set(mixed["mixed_subresources"]),
            {
                ("link", "http://cdn.example/a.css"),
                ("script", "http://cdn.example/a.js"),
                ("img", "http://cdn.example/a.png"),
                ("img", "http://cdn.example/a2.png"),
                ("iframe", "http://cdn.example/frame"),
            },
        )
        self.assertEqual(mixed["canonical_chain"], "HTTPS sayfada HTTP canonical")
        self.assertIsNone(by_url["http://pilot.example/plain"]["mixed_subresources"])
        self.assertEqual(by_url["http://pilot.example/plain"]["mixed_note"], "Uygulanamaz (HTTP)")
        self.assertEqual(by_url[HOST + "/downgrade"]["https_chain"], "HTTPS düşüşü (downgrade)")
        self.assertEqual(by_url[HOST + "/no-chain"]["https_chain"], "Bilinmiyor")
        self.assertEqual(by_url[HOST + "/c-redir"]["canonical_chain"], "Canonical → yönlendirme (zincir)")
        self.assertEqual(by_url[HOST + "/c-404"]["canonical_chain"], "Canonical hedefi HTTP 404")
        self.assertEqual(by_url[HOST + "/loop-a"]["canonical_chain"], "Canonical döngüsü")
        self.assertEqual(by_url[HOST + "/chain-a"]["canonical_chain"], "Canonical → başka canonical (zincir)")
        self.assertEqual(by_url[HOST + "/c-unscanned"]["canonical_chain"], "Farklı canonical (hedef taranmadı / bilinmiyor)")

    def test_bounded_jsonld_and_open_graph_evidence(self):
        nested = '{"@type":"Thing"' + ',"child":{"@type":"Item"' * 10 + '}' * 10 + '}'
        oversized = '{"@type":"Huge","data":"' + ("x" * (MAX_JSONLD_BYTES + 100)) + '"}'
        too_many_blocks = "".join('<script type="application/ld+json">{"@type":"WebPage"}</script>' for _ in range(MAX_JSONLD_BLOCKS + 3))
        pages = {
            HOST + "/valid": _html_resp(
                '<html><head>'
                '<meta property="og:title" content="Başlık">'
                '<meta property="og:description" content="Açıklama">'
                '<meta property="og:image" content="https://pilot.example/img.png">'
                '<meta property="og:url" content="https://pilot.example/valid">'
                '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Article"},{"@type":["FAQPage","WebPage"]}]}</script>'
                '<script type="application/ld+json">[{"@type":"BreadcrumbList"}]</script>'
                '</head><body></body></html>'
            ),
            HOST + "/bad": _html_resp(
                '<html><head>'
                '<meta property="og:title" content="Eksik OG">'
                '<script type="application/ld+json">{broken</script>'
                '<script type="application/ld+json">   </script>'
                '<script type="application/ld+json">"primitive"</script>'
                f'<script type="application/ld+json">{oversized}</script>'
                f'<script type="application/ld+json">{nested}</script>'
                '</head><body></body></html>'
            ),
            HOST + "/many": _html_resp(f'<html><head>{too_many_blocks}</head><body></body></html>'),
            HOST + "/unclosed": _html_resp('<html><head><script type="application/ld+json">{"@type":"Article"}</body></html>'),
            HOST + "/none": _html_resp('<html><head><title>Yok</title></head><body></body></html>'),
        }
        rows, crawl = _audit_map(pages)
        # No external schema fetches.
        self.assertFalse(any("schema.org" in u for u in crawl.cache))
        analysis = bulk_seo.analyze_observations(HOST + "/", rows.values())
        by_url = {p["url"]: p for p in analysis["pages"]}

        valid = by_url[HOST + "/valid"]
        self.assertEqual(valid["jsonld"]["status"], "Gözlendi (2)")
        self.assertEqual(valid["jsonld"]["types"], ["Article", "BreadcrumbList", "FAQPage", "WebPage"])
        self.assertEqual(valid["open_graph"]["status"], "Temel OG mevcut (4)")
        self.assertEqual(valid["open_graph"]["missing_core"], [])

        bad = by_url[HOST + "/bad"]
        self.assertEqual(bad["jsonld"]["status"], "Uyarı (bozuk/sınır aşımı)")
        self.assertEqual(bad["jsonld"]["invalid"], 3)
        self.assertEqual(bad["jsonld"]["truncated"], 2)
        self.assertEqual(bad["open_graph"]["status"], "Eksik temel OG (1)")
        self.assertEqual(bad["open_graph"]["missing_core"], ["og:description", "og:image", "og:url"])

        self.assertEqual(by_url[HOST + "/many"]["jsonld"]["truncated"], 3)
        self.assertFalse(rows[HOST + "/unclosed"]["html_complete"])
        self.assertEqual(by_url[HOST + "/unclosed"]["jsonld"]["status"], "Bilinmiyor")
        self.assertEqual(by_url[HOST + "/none"]["jsonld"]["status"], "Gözlenmedi (0)")
        self.assertEqual(by_url[HOST + "/none"]["open_graph"]["status"], "Gözlenmedi (0)")

    def test_legacy_sqlite_scope_isolation_and_inert_local_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tracking.sqlite3"
            profile = persisted_profile(make_profile("Pilot", HOST + "/"))
            legacy_row = {
                "url": HOST + "/legacy",
                "scanned": "2026-11-01T09:00:00+00:00",
                "status": 200,
                "error": "",
                "html_checked": True,
                "issues": [(1, "Canonical eksik")],
                "chain": [[HOST + "/legacy", 200]],
                "links": [],
            }
            history = History(path)
            history.add(profile, legacy_row)
            rows = history.observations(profile)
            # Add out-of-scope host and different port rows to verify filtering.
            rows.extend([
                dict(legacy_row, url="https://other.example/x"),
                dict(legacy_row, url="https://pilot.example:8443/x"),
            ])
            analysis = bulk_seo.analyze_observations(HOST + "/", rows)
            self.assertEqual(len(analysis["pages"]), 1)
            page = analysis["pages"][0]
            self.assertIsNone(page["title_chars"])
            self.assertIsNone(page["http_links"])
            self.assertIsNone(page["mixed_subresources"])
            self.assertEqual(page["jsonld"]["status"], "Bilinmiyor")
            self.assertEqual(page["open_graph"]["status"], "Bilinmiyor")

            # Inert export neutralizes HTML/Markdown/control characters and stays unique.
            evil_row = dict(
                legacy_row,
                url=HOST + "/evil",
                html_complete=True,
                title="<script>alert(1)</script>\n# Heading\r\tLine",
                description=["ok"],
                canonical=[],
                meta_refresh=["0;url=javascript:alert(1)"],
                http_links=[],
                mixed_subresources=[],
                jsonld={"valid": 0, "invalid": 0, "truncated": 0, "types": []},
                open_graph={},
            )
            evil_analysis = bulk_seo.analyze_observations(HOST + "/", [evil_row])
            text = bulk_seo.format_report(evil_analysis, lambda t: t, sample=True)
            first = bulk_seo.save_report(Path(folder) / "reports", text, sample=True)
            second = bulk_seo.save_report(Path(folder) / "reports", text, sample=True)
            self.assertNotEqual(first, second)
            self.assertTrue(first.name.startswith("TEMSILI_metrivue_bulk_seo_"))
            content_lines = first.read_text(encoding="utf-8").splitlines()
            self.assertTrue(all(line.startswith("    ") for line in content_lines))

    def test_bulk_seo_ui_tr_en_dark_light_two_sizes_and_sample_isolation(self):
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
        # Sample sitemap must never pollute TechnicalTab.sitemap_evidence.
        self.assertIsNone(tab.sitemap_evidence)
        tab.open_bulk_audit()
        window = tab.bulk_window
        self.assertIsInstance(window, BulkSeoWindow)
        self.assertIsNone(app.grab_current())
        self.assertIn("TEMSİLİ", window.title())
        self.assertEqual(len(window.notebook.tabs()), 5)

        for width, height in ((1334, 678), (840, 650)):
            window.geometry(f"{width}x{height}+0+0")
            for theme, lang in (("light", "tr"), ("dark", "en")):
                app.ui_preferences["theme"] = theme
                app.ui_preferences["language"] = lang
                app.palette = PALETTES[theme]
                apply_palette(window, theme)
                localize(window, lang)
                window.update_idletasks()
                window.update()
                self.assertEqual(ttk.Style(window).theme_use(), "Metrivue_" + theme)
                for idx in range(5):
                    window.notebook.select(idx)
                    window.update_idletasks()
                    key = ("duplicates", "links", "meta", "structured", "language")[idx]
                    self.assertTrue(window.trees[key].winfo_ismapped())
                for widget in walk(window):
                    if widget.winfo_ismapped() and isinstance(widget, ttk.Button):
                        right = widget.winfo_rootx() - window.winfo_rootx() + widget.winfo_width()
                        self.assertLessEqual(right, window.winfo_width(), (width, height, theme, lang, str(widget)))

        self.assertIn("Bulk SEO audit", window.title())
        with tempfile.TemporaryDirectory() as folder:
            with patch("analytics_tool.technical_ui.REPORTS", Path(folder)), \
                    patch("analytics_tool.technical_ui.messagebox.showinfo") as info_mock:
                window.export_md()
            info_mock.assert_called_once()
            saved = list(Path(folder).glob("TEMSILI_metrivue_bulk_seo_*.md"))
            self.assertEqual(len(saved), 1)
            app.overview_tab.refresh_library.assert_called_once()

        tab.reset()
        self.assertFalse(window.winfo_exists())

    def test_p1_redirect_inlinks_root_depth_and_incomplete_link_evidence(self):
        # / -> /post -> 301 /post/ 200 (with self-link /post/ -> /post and collision / -> /post/)
        # plus second verified source /other 200 and a synthetic redirect loop /r1 -> /r2 -> /r1.
        pages = {
            HOST + "/": _html_resp(
                '<html><title>Home</title><body>'
                f'<a href="{HOST}/post">P1</a>'
                f'<a href="{HOST}/post/">P2</a>'
                f'<a href="{HOST}/other">O</a>'
                '</body></html>'
            ),
            HOST + "/post": (301, {"Location": "/post/"}, b""),
            HOST + "/post/": _html_resp(f'<html><title>Post</title><body><a href="{HOST}/post">Self</a></body></html>'),
            HOST + "/other": _html_resp('<html><title>Other</title><body><p>Leaf</p></body></html>'),
            HOST + "/orphan": _html_resp('<html><title>Orphan</title><body><p>Alone</p></body></html>'),
        }
        rows_map, _ = _audit_map(pages)
        rows = list(rows_map.values()) + [
            {"url": HOST + "/r1", "status": 301, "chain": [(HOST + "/r1", 301), (HOST + "/r2", 200)],
             "error": "", "html_checked": False, "html_complete": False, "issues": [], "links": []},
            {"url": HOST + "/r2", "status": 301, "chain": [(HOST + "/r2", 301), (HOST + "/r1", 200)],
             "error": "", "html_checked": False, "html_complete": False, "issues": [], "links": []},
        ]
        sitemap = {"base": HOST + "/", "urls": (HOST + "/post/", HOST + "/unscanned"), "complete": True}
        analysis = bulk_seo.analyze_observations(HOST + "/", rows, sitemap_evidence=sitemap)
        by_url = {n["url"]: n for n in analysis["link_graph"]}
        self.assertEqual(by_url[HOST + "/post/"]["depth"], 1)
        self.assertEqual(by_url[HOST + "/post/"]["inlinks"], 1)
        self.assertFalse(by_url[HOST + "/post/"]["orphan_candidate"])
        self.assertEqual(by_url[HOST + "/post/"]["status_note"], "Bağlantılı")
        self.assertFalse(by_url[HOST + "/unscanned"]["orphan_candidate"])
        self.assertEqual(by_url[HOST + "/unscanned"]["status_note"], "Taranmadı")

        # Invalid/incomplete/legacy root -> depth_known=False and all depths None.
        bad_roots = [
            {"url": HOST + "/", "status": 500, "chain": [(HOST + "/", 500)], "error": "", "html_checked": False, "html_complete": False, "issues": [], "links": []},
            {"url": HOST + "/", "status": 200, "chain": [(HOST + "/", 200)], "error": "timeout", "html_checked": False, "html_complete": False, "issues": [], "links": []},
            {"url": HOST + "/", "status": 200, "chain": [(HOST + "/", 200)], "error": "", "html_checked": True, "html_complete": False, "issues": [], "links": []},
            {"url": HOST + "/", "status": 200, "chain": [(HOST + "/", 200)], "error": "", "html_checked": True, "html_complete": True, "issues": [], "links": []},
        ]
        for bad_root in bad_roots:
            with self.subTest(bad_root=bad_root):
                res = bulk_seo.analyze_observations(HOST + "/", [bad_root, rows_map[HOST + "/post/"]])
                self.assertFalse(res["scope"]["depth_known"])
                self.assertTrue(all(n["depth"] is None for n in res["link_graph"]))

        # Valid redirect root exception: / -> 301 -> /tr/ (200 verified HTML + internal_links -> /a).
        redir_root_data = {
            HOST + "/robots.txt": (404, {}, b""),
            HOST + "/": (301, {"Location": "/tr/"}, b""),
            HOST + "/tr/": _html_resp(f'<html><title>TR</title><body><a href="{HOST}/a">A</a></body></html>'),
            HOST + "/a": _html_resp('<html><title>A</title><body><p>Page</p></body></html>'),
        }
        rr_crawl = Crawl(HOST + "/", delay=0, transport=redir_root_data.__getitem__)
        rr_rows = [rr_crawl.audit(HOST + "/", check_links=False), rr_crawl.audit(HOST + "/a", check_links=False)]
        rr_analysis = bulk_seo.analyze_observations(HOST + "/", rr_rows)
        self.assertTrue(rr_analysis["scope"]["depth_known"])
        rr_map = {n["url"]: n for n in rr_analysis["link_graph"]}
        self.assertEqual(rr_map[HOST + "/"]["depth"], 0)
        self.assertEqual(rr_map[HOST + "/a"]["depth"], 1)

        # Single verified source: 0 inlink becomes None (unknown), never orphan.
        single = bulk_seo.analyze_observations(HOST + "/", [rows_map[HOST + "/"]])
        self.assertIsNone(single["link_graph"][0]["inlinks"])
        self.assertFalse(single["link_graph"][0]["orphan_candidate"])

        # Missing or truncated link evidence: keep positive inlinks, make 0 unknown (None), never orphan.
        incomplete_rows = [
            rows_map[HOST + "/"],
            rows_map[HOST + "/post"],
            rows_map[HOST + "/post/"],
            rows_map[HOST + "/orphan"],
            {"url": HOST + "/err", "status": 500, "chain": [(HOST + "/err", 500)], "error": "", "html_checked": False, "html_complete": False, "issues": [], "links": []},
        ]
        inc = bulk_seo.analyze_observations(HOST + "/", incomplete_rows)
        inc_map = {n["url"]: n for n in inc["link_graph"]}
        self.assertEqual(inc_map[HOST + "/post/"]["inlinks"], 1)
        self.assertIsNone(inc_map[HOST + "/orphan"]["inlinks"])
        self.assertFalse(inc_map[HOST + "/orphan"]["orphan_candidate"])

        truncated_home = dict(rows_map[HOST + "/"], internal_links_truncated=True)
        trunc = bulk_seo.analyze_observations(HOST + "/", [truncated_home, rows_map[HOST + "/post"], rows_map[HOST + "/post/"], rows_map[HOST + "/orphan"]])
        trunc_map = {n["url"]: n for n in trunc["link_graph"]}
        self.assertEqual(trunc_map[HOST + "/post/"]["inlinks"], 1)
        self.assertIsNone(trunc_map[HOST + "/orphan"]["inlinks"])
        self.assertFalse(trunc_map[HOST + "/orphan"]["orphan_candidate"])

    def test_p2_og_core_priority_truncation_flags_and_jsonld_limits(self):
        extra_og = "".join(f'<meta property="og:extra{i}" content="v{i}">' for i in range(21))
        core_og = (
            '<meta property="og:title" content="T">'
            '<meta property="og:description" content="D">'
            '<meta property="og:image" content="https://pilot.example/i.png">'
            '<meta property="og:url" content="https://pilot.example/og">'
        )
        http_anchors = "".join(f'<a href="http://ext.example/l{i}">L{i}</a>' for i in range(205))
        mixed_imgs = "".join(f'<img src="http://cdn.example/m{i}.png">' for i in range(205))
        refreshes = "".join(f'<meta http-equiv="refresh" content="{i};url=/r{i}">' for i in range(7))
        types_55 = ",".join(f'{{"@type":"Type{i}"}}' for i in range(55))
        nested = '{"@type":"Thing"' + ',"child":{"@type":"Item"' * 10 + '}' * 10 + '}'

        pages = {
            HOST + "/og": _html_resp(f'<html><head>{extra_og}{core_og}</head><body></body></html>'),
            HOST + "/limits": _html_resp(f'<html><head>{refreshes}</head><body>{http_anchors}{mixed_imgs}</body></html>'),
            HOST + "/types55": _html_resp(f'<html><head><script type="application/ld+json">{{"@graph":[{types_55}]}}</script></head><body></body></html>'),
            HOST + "/deep": _html_resp(f'<html><head><script type="application/ld+json">{nested}</script></head><body></body></html>'),
        }
        rows_map, _ = _audit_map(pages)
        rows = list(rows_map.values()) + [
            {
                "url": HOST + "/legacy-og-trunc", "status": 200, "chain": [(HOST + "/legacy-og-trunc", 200)],
                "error": "", "html_checked": True, "html_complete": True, "issues": [], "links": [],
                "open_graph": {f"og:extra{i}": f"v{i}" for i in range(20)},
                "open_graph_truncated": True,
            },
            {
                "url": HOST + "/legacy-jsonld", "status": 200, "chain": [(HOST + "/legacy-jsonld", 200)],
                "error": "", "html_checked": True, "html_complete": True, "issues": [], "links": [],
            },
        ]
        analysis = bulk_seo.analyze_observations(HOST + "/", rows)
        by_url = {p["url"]: p for p in analysis["pages"]}

        og = by_url[HOST + "/og"]["open_graph"]
        self.assertEqual(og["missing_core"], [])
        self.assertTrue(og["truncated"])
        self.assertEqual(og["status"], "Temel OG mevcut (24+)")

        leg_og = by_url[HOST + "/legacy-og-trunc"]["open_graph"]
        self.assertIsNone(leg_og["missing_core"])
        self.assertEqual(leg_og["status"], "OG sınır aşıldı (20+)")

        lim = by_url[HOST + "/limits"]
        self.assertTrue(lim["http_links_truncated"])
        self.assertTrue(lim["mixed_truncated"])
        self.assertTrue(lim["meta_refresh_truncated"])

        md = bulk_seo.format_report(analysis, lambda t: t)
        self.assertIn("HTTP_link=200+", md)
        self.assertIn("mixed=200+", md)
        self.assertIn("refresh=5+", md)
        self.assertIn("Sınır aşıldı; tam sayı bilinmiyor.", md)

        t55 = by_url[HOST + "/types55"]["jsonld"]
        self.assertEqual(len(t55["types"]), 50)
        self.assertEqual(t55["truncated"], 1)
        self.assertEqual(t55["valid"], 0)
        self.assertEqual(t55["status"], "Uyarı (bozuk/sınır aşımı)")

        deep = by_url[HOST + "/deep"]["jsonld"]
        self.assertEqual(deep["valid"], 0)
        self.assertGreaterEqual(deep["truncated"], 1)

        leg_j = by_url[HOST + "/legacy-jsonld"]["jsonld"]
        self.assertEqual(leg_j["status"], "Bilinmiyor")
        self.assertIsNone(leg_j["types"])

        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.ui_preferences = {"theme": "light", "language": "tr"}
        app.palette = PALETTES["light"]
        app.tr = lambda text: translate(text, "tr")
        win = BulkSeoWindow(app, analysis)
        win.update_idletasks()
        limits_iid = next(i for i in win.trees["meta"].get_children() if win.trees["meta"].item(i, "values")[0] == HOST + "/limits")
        vals = win.trees["meta"].item(limits_iid, "values")
        self.assertEqual(vals[3], "5+")
        self.assertEqual(vals[4], "200+")
        self.assertEqual(vals[5], "200+")
        self.assertIn("Sınır aşıldı; tam sayı bilinmiyor.", win.row_details[("meta", limits_iid)])
        win.destroy()

    def test_p3_canonical_http204_missing_final_and_bounded_cycles(self):
        pages = {
            HOST + "/to-204": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/empty-204"></head><body></body></html>'),
            HOST + "/empty-204": (204, {}, b""),
            HOST + "/c1": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/c2"></head><body></body></html>'),
            HOST + "/c2": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/c3"></head><body></body></html>'),
            HOST + "/c3": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/c1"></head><body></body></html>'),
            HOST + "/lasso": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/c2"></head><body></body></html>'),
            HOST + "/lin1": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/lin2"></head><body></body></html>'),
            HOST + "/lin2": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/dest"></head><body></body></html>'),
            HOST + "/dest": _html_resp('<html><head></head><body>Dest</body></html>'),
            HOST + "/tail1": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/tail2"></head><body></body></html>'),
            HOST + "/tail2": _html_resp(f'<html><head><link rel="canonical" href="{HOST}/unscanned"></head><body></body></html>'),
        }
        for idx in range(13):
            nxt = HOST + f"/h{idx + 1}" if idx < 12 else HOST + "/dest"
            pages[HOST + f"/h{idx}"] = _html_resp(f'<html><head><link rel="canonical" href="{nxt}"></head><body></body></html>')
        rows_map, _ = _audit_map(pages)
        rows = list(rows_map.values()) + [
            {"url": HOST + "/no-final-rel", "status": 200, "chain": [], "error": "",
             "html_checked": True, "html_complete": True, "canonical": ["/target"], "issues": [], "links": []},
            {"url": HOST + "/no-final-abs", "status": 200, "chain": [], "error": "",
             "html_checked": True, "html_complete": True, "canonical": [HOST + "/target"], "issues": [], "links": []},
        ]
        analysis = bulk_seo.analyze_observations(HOST + "/", rows)
        by_url = {p["url"]: p for p in analysis["pages"]}

        self.assertEqual(by_url[HOST + "/to-204"]["canonical_chain"], "Canonical hedefi HTTP 204")
        self.assertEqual(by_url[HOST + "/no-final-rel"]["canonical_chain"], "Bilinmiyor")
        self.assertEqual(by_url[HOST + "/no-final-abs"]["canonical_chain"], "Bilinmiyor")
        self.assertEqual(by_url[HOST + "/c1"]["canonical_chain"], "Canonical döngüsü")
        self.assertEqual(by_url[HOST + "/lasso"]["canonical_chain"], "Canonical döngüsü")
        self.assertEqual(by_url[HOST + "/lin1"]["canonical_chain"], "Canonical → başka canonical (zincir)")
        self.assertEqual(by_url[HOST + "/tail1"]["canonical_chain"], "Canonical zinciri (hedef taranmadı / bilinmiyor)")
        self.assertEqual(by_url[HOST + "/h0"]["canonical_chain"], "Canonical zincir sınırı aşıldı")

    def test_p4_srcset_parsing_unclosed_21st_jsonld_and_en_markdown(self):
        blocks_20 = "".join('<script type="application/ld+json">{"@type":"WebPage"}</script>' for _ in range(20))
        pages = {
            HOST + "/s": _html_resp(
                '<html><head><base href="http://cdn.example/"><title>Srcset</title></head>'
                '<body>'
                '<img srcset="/a.png 1x,/b.png 2x">'
                '<img srcset="data:image/png;base64,iVBORw0KGgo=,abc 1x, https://cdn.example/w_100,h_100/x.jpg 2x, http://cdn.example/ok.png 3x">'
                '</body></html>'
            ),
            HOST + "/unclosed21": _html_resp(
                f'<html><head>{blocks_20}</head><body><p>Ok</p></body>'
                '<script type="application/ld+json">{"@type":"Late"'
            ),
            HOST + "/og-en": _html_resp('<html><head><meta property="og:title" content="Title Only"></head><body></body></html>'),
        }
        rows_map, _ = _audit_map(pages)
        mixed_set = {tuple(x) for x in rows_map[HOST + "/s"]["mixed_subresources"]}
        self.assertEqual(
            mixed_set,
            {
                ("img", "http://cdn.example/a.png"),
                ("img", "http://cdn.example/b.png"),
                ("img", "http://cdn.example/ok.png"),
            },
        )
        self.assertFalse(rows_map[HOST + "/unclosed21"]["html_complete"])
        self.assertNotIn("jsonld", rows_map[HOST + "/unclosed21"])

        analysis = bulk_seo.analyze_observations(HOST + "/", rows_map.values())
        by_url = {p["url"]: p for p in analysis["pages"]}
        self.assertEqual(by_url[HOST + "/unclosed21"]["jsonld"]["status"], "Bilinmiyor")

        en_md = bulk_seo.format_report(analysis, lambda t: translate(t, "en"))
        self.assertNotIn("[eksik:", en_md)
        self.assertIn("[Missing OG:", en_md)



if __name__ == "__main__":
    unittest.main()
