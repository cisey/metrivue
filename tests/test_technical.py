import threading
import queue
from types import SimpleNamespace
from unittest.mock import Mock
from analytics_tool.technical_ui import TechnicalTab
import unittest
from decimal import Decimal

from analytics_tool.technical import Crawl, demo, priority, scoped

HOST = "https://pilot.example"


class MetricSnapshotTests(unittest.TestCase):
    def test_refresh_and_clear_snapshot_with_full_warnings(self):
        from types import SimpleNamespace
        from analytics_tool.technical_ui import TechnicalTab
        page = SimpleNamespace(sample=False, loaded_caption="Yeni dönem | GA4: eksik | AdSense: 3 gün",
                               rows=[{"url":"https://pilot.example/a", "clicks": 10}], currency=None)
        tab = SimpleNamespace(app=SimpleNamespace(page_tab=page, active_profile=lambda: {"url":"https://pilot.example/"}),
                              base="https://pilot.example/", metrics={"old": {}}, currency="USD", metric_caption="Eski dönem")
        TechnicalTab.metric_snapshot(tab)
        self.assertEqual(list(tab.metrics), ["https://pilot.example/a"])
        self.assertIn("GA4: eksik | AdSense: 3 gün", tab.metric_caption)
        page.sample = True
        TechnicalTab.metric_snapshot(tab)
        self.assertEqual(tab.metrics, {})
        self.assertIsNone(tab.currency)
        self.assertNotIn("Yeni dönem", tab.metric_caption)


class TechnicalTests(unittest.TestCase):
    def test_demo_broken_and_redirect(self):
        rows, notes, calls = demo()
        self.assertEqual(calls, 7)
        self.assertFalse(notes)
        home = next(r for r in rows if r["url"] == HOST + "/")
        self.assertTrue(any("Kırık bağlantı (404)" in msg for _, msg in home["issues"]))
        old = next(r for r in rows if r["url"].endswith("/eski"))
        self.assertEqual([code for _, code in old["chain"]], [301, 302, 200])
        self.assertTrue(any("noindex" in msg for _, msg in old["issues"]))

    def test_nested_sitemap_and_scope(self):
        data = {
            HOST + "/robots.txt": (200, {}, b"User-agent: *\nSitemap: https://pilot.example/index.xml"),
            HOST + "/index.xml": (200, {}, b"<sitemapindex><sitemap><loc>https://pilot.example/child.xml</loc></sitemap><sitemap><loc>https://foreign.example/map.xml</loc></sitemap></sitemapindex>"),
            HOST + "/child.xml": (200, {}, b"<urlset><url><loc>https://pilot.example/a</loc></url><url><loc>https://pilot.example/a?m=1</loc></url><url><loc>https://foreign.example/a</loc></url></urlset>"),
        }
        crawl = Crawl(HOST + "/", delay=0, transport=data.__getitem__)
        urls, notes = crawl.discover()
        self.assertEqual(urls, [HOST + "/", HOST + "/a", HOST + "/a?m=1"])
        self.assertEqual(crawl.calls, 3)
        self.assertIn("Kapsam dışı sitemap", notes[0])
        self.assertIsNone(scoped(HOST, "https://pilot.example:8443/a"))
        self.assertIsNone(scoped(HOST, "https://user@pilot.example/a"))

    def test_redirect_and_robots(self):
        seen = []
        data = {HOST + "/robots.txt": (200, {}, b"User-agent: *\nDisallow: /private"),
                HOST + "/a": (302, {"Location": "https://foreign.example/b"}, b""),
                HOST + "/loop": (301, {"Location": "/loop"}, b"")}
        def transport(url):
            seen.append(url)
            return data[url]
        crawl = Crawl(HOST, delay=0, transport=transport)
        self.assertIn("Kapsam dışı", crawl.audit(HOST + "/a")["error"])
        self.assertIn("döngüsü", crawl.audit(HOST + "/loop")["error"])
        self.assertIn("robots.txt", crawl.audit(HOST + "/private")["error"])
        self.assertEqual(seen, [HOST + "/robots.txt", HOST + "/a", HOST + "/loop"])

    def test_budget_and_unknown(self):
        data = {HOST + "/robots.txt": (404, {}, b""),
                HOST + "/": (200, {"Content-Type": "text/html"}, b'<html><a href="/yok">Link</a></html>')}
        crawl = Crawl(HOST, budget=2, delay=0, transport=data.__getitem__)
        row = crawl.audit(HOST + "/")
        self.assertEqual(crawl.calls, 2)
        self.assertIsNone(row["links"][0][1])
        self.assertFalse(any("Kırık" in msg for _, msg in row["issues"]))
        stop = threading.Event()
        stop.set()
        crawl = Crawl(HOST, delay=0, stop=stop, transport=data.__getitem__)
        self.assertEqual(crawl.discover()[0], [HOST])
        self.assertEqual(crawl.calls, 0)

    def test_request_progress_counts_actual_requests(self):
        seen = []
        crawl = Crawl(HOST, budget=2, delay=0,
                      transport=lambda url: (200, {}, b""),
                      on_request=seen.append)
        crawl.raw(HOST + "/a")
        crawl.raw(HOST + "/a")  # cache hit, no network request
        crawl.raw(HOST + "/b")
        crawl.raw(HOST + "/c")  # budget exhausted
        self.assertEqual(seen, [1, 2])

    def test_progress_messages_keep_worker_busy_and_cancel_visible(self):
        tab = SimpleNamespace(messages=queue.Queue(), stop=threading.Event(),
                              progress=Mock(), status=Mock(), busy=Mock(), after=Mock())
        tab.poll = lambda: TechnicalTab.poll(tab)
        tab.show_progress = lambda *args: TechnicalTab.show_progress(tab, *args)
        tab.messages.put(("progress", 2, 5, 18, 100))
        tab.poll()
        tab.busy.assert_not_called()
        tab.progress.configure.assert_called_once_with(value=2)
        self.assertIn("2/5", tab.status.set.call_args.args[0])
        self.assertIn("18/100", tab.status.set.call_args.args[0])
        tab.stop.set()
        tab.status.reset_mock()
        tab.messages.put(("progress", 3, 5, 20, 100))
        tab.poll()
        tab.status.set.assert_not_called()
        tab.messages.put(("error", "İşlem tamamlanamadı."))
        tab.poll()
        tab.progress.stop.assert_called_once()
        tab.busy.assert_called_once_with(False)

    def test_priority_exact_and_technical_first(self):
        a, b, c = [{"url": HOST + suffix, "issues": [(level, "test")]}
                   for suffix, level in (("/a", 3), ("/b", 3), ("/c", 1))]
        metrics = {b["url"]: {"clicks": Decimal(5)}, c["url"]: {"clicks": Decimal(999)},
                   a["url"] + "?m=1": {"clicks": Decimal(10000)}}
        self.assertEqual(sorted((a, b, c), key=lambda row: priority(row, metrics)), [b, a, c])


if __name__ == "__main__":
    unittest.main()
