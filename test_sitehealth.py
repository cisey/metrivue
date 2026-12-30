import io
import json
import os
import socket
import ssl
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from unittest import mock

import SiteHealth


def _make_headers(**items):
    msg = EmailMessage()
    for k, v in items.items():
        if isinstance(v, (list, tuple)):
            for item in v:
                msg[k] = item
        else:
            msg[k] = v
    return msg


def _make_fetch_response(html, url="https://example.com/2026/05/post-slug",
                         headers=None, elapsed=0.2, gzip_on=True):
    raw = html.encode("utf-8")
    return {
        "html": html,
        "final": url,
        "hdr": headers if headers is not None else _make_headers(),
        "elapsed": elapsed,
        "size": len(raw),
        "size_compressed": len(raw) // 2 if gzip_on else len(raw),
        "gzip": gzip_on,
    }


def _article_html(words=600, extra_head="", extra_body="", adsense=False,
                  include_canonical=True, include_h2=True):
    filler = " ".join(["word"] * words)
    canonical_tag = '<link rel="canonical" href="https://example.com/post">' if include_canonical else ""
    h2_tag = "<h2>Subheading</h2>" if include_h2 else ""
    adsense_head = (
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1234567890123456"></script>'
        if adsense else ""
    )
    adsense_body = (
        '<ins class="adsbygoogle" data-ad-client="ca-pub-1234567890123456" data-ad-slot="111222"></ins>'
        if adsense else ""
    )
    return (
        '<!doctype html><html lang="en"><head>'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="description" content="Sample description">'
        '<meta property="og:type" content="article">'
        '<script type="application/ld+json">{"@type":"Article"}</script>'
        '<title>Article Title</title>'
        f"{canonical_tag}{adsense_head}{extra_head}"
        "</head><body>"
        "<h1>Main Heading</h1>"
        f"{h2_tag}<p>{filler}</p>{adsense_body}{extra_body}"
        "</body></html>"
    )


class TestPageParser(unittest.TestCase):
    def test_svg_title_does_not_overwrite_document_title(self):
        html = (
            '<html lang="tr"><head><title>Main Page Title</title></head>'
            "<body>"
            '<svg><title>Icon Tooltip</title><text>Hidden SVG Words</text></svg>'
            "<noscript><p>Noscript fallback words</p></noscript>"
            "<template><p>Template words</p></template>"
            "<script>var x = 'script words';</script>"
            "<style>.a { color: red; }</style>"
            "<h1>Heading One</h1><h2>Heading Two</h2>"
            '<p>Real visible body words here</p>'
            '<img src="a.png" alt="ok"><img src="b.png">'
            "</body></html>"
        )
        p = SiteHealth.Page()
        p.feed(html)
        p.close()
        self.assertEqual(p.title.strip(), "Main Page Title")
        # 3 words in <title> + 9 words in visible body (svg/noscript/template/script/style excluded)
        self.assertEqual(p.words, 12)
        self.assertEqual(p.lang, "tr")
        self.assertEqual(p.h1, 1)
        self.assertEqual(p.h2, 1)
        self.assertEqual(p.img_missing_alt, 1)

    def test_skipped_tags_word_count_exact(self):
        html = (
            "<html><head><title>Title</title></head><body>"
            "<svg><title>SVG</title>one two</svg>"
            "<noscript>three four</noscript>"
            "<template>five six</template>"
            "<script>seven eight</script>"
            "<style>nine ten</style>"
            "<p>alpha beta gamma</p>"
            "</body></html>"
        )
        p = SiteHealth.Page()
        p.feed(html)
        p.close()
        self.assertEqual(p.title, "Title")
        # 1 word in <title> + 3 words in <p>
        self.assertEqual(p.words, 4)


class TestHelpers(unittest.TestCase):
    def test_parse_ads_txt(self):
        txt = (
            "# comment line\n"
            "\n"
            "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0 # inline\n"
            "RESELLER.EXAMPLE.COM, pub-9999999999999999, RESELLER\n"
            "malformed line without commas\n"
            "google.com, missing_third_field\n"
        )
        entries = SiteHealth._parse_ads_txt(txt)
        self.assertEqual(
            entries,
            [
                ("google.com", "pub-1234567890123456"),
                ("reseller.example.com", "pub-9999999999999999"),
            ],
        )

    def test_robots_blocks_all(self):
        self.assertEqual(
            SiteHealth._robots_blocks_all("User-agent: *\nDisallow: /\n"),
            (True, "*"),
        )
        self.assertEqual(
            SiteHealth._robots_blocks_all("User-agent: *\n# Disallow: /\nAllow: /\n"),
            (False, ""),
        )
        self.assertEqual(
            SiteHealth._robots_blocks_all("User-agent: *\nDisallow: /\nAllow: /\n"),
            (False, ""),
        )
        self.assertEqual(
            SiteHealth._robots_blocks_all(
                "User-agent: *\nAllow: /\n\nUser-agent: Googlebot\nDisallow: / # block\n"
            ),
            (True, "googlebot"),
        )
        self.assertEqual(
            SiteHealth._robots_blocks_all(
                "User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nAllow: /\n"
            ),
            (False, ""),
        )


class TestCheckSSL(unittest.TestCase):
    def test_verified_cert(self):
        future = datetime.now(timezone.utc) + timedelta(days=45, hours=2)
        past = datetime.now(timezone.utc) - timedelta(days=10)
        fake_cert = {
            "notBefore": past.strftime("%b %d %H:%M:%S %Y GMT"),
            "notAfter": future.strftime("%b %d %H:%M:%S %Y GMT"),
            "subject": ((("commonName", "example.com"),),),
            "issuer": ((("organizationName", "Let's Encrypt"),),),
            "subjectAltName": (("DNS", "example.com"), ("DNS", "www.example.com")),
        }

        ssock = mock.MagicMock()
        ssock.getpeercert.return_value = fake_cert
        ssock.__enter__.return_value = ssock

        sock = mock.MagicMock()
        sock.__enter__.return_value = sock

        ctx = mock.MagicMock()
        ctx.wrap_socket.return_value = ssock

        with mock.patch("SiteHealth.ssl.create_default_context", return_value=ctx), \
                mock.patch("SiteHealth.socket.create_connection", return_value=sock):
            res = SiteHealth.check_ssl("example.com", port=8443)

        self.assertTrue(res["ok"])
        self.assertTrue(res["verified"])
        self.assertFalse(res["expired"])
        self.assertEqual(res["subject"], "example.com")
        self.assertEqual(res["issuer"], "Let's Encrypt")
        self.assertEqual(res["sans"], ["example.com", "www.example.com"])
        self.assertGreaterEqual(res["days_left"], 44)

    def test_verification_error_preserves_error_and_marks_unverified(self):
        sock = mock.MagicMock()
        sock.__enter__.return_value = sock

        ctx = mock.MagicMock()
        ctx.wrap_socket.side_effect = ssl.SSLCertVerificationError("self-signed certificate")

        with mock.patch("SiteHealth.ssl.create_default_context", return_value=ctx), \
                mock.patch("SiteHealth.socket.create_connection", return_value=sock):
            res = SiteHealth.check_ssl("selfsigned.example")

        self.assertFalse(res["ok"])
        self.assertFalse(res["verified"])
        self.assertIn("certificate verification failed", res["error"])
        self.assertIn("self-signed certificate", res["error"])

    def test_socket_timeout(self):
        with mock.patch("SiteHealth.socket.create_connection", side_effect=socket.timeout("timed out")):
            res = SiteHealth.check_ssl("slow.example")
        self.assertFalse(res["ok"])
        self.assertFalse(res["verified"])
        self.assertIn("timed out", res["error"])


class TestRunCheck(unittest.TestCase):
    def _ssl_ok(self):
        return {
            "ok": True,
            "verified": True,
            "error": "",
            "not_before": datetime.now(timezone.utc) - timedelta(days=10),
            "not_after": datetime.now(timezone.utc) + timedelta(days=90),
            "days_left": 90,
            "expired": False,
            "subject": "example.com",
            "issuer": "Test CA",
            "sans": ["example.com"],
        }

    def test_policy_risk_isolated_from_structure_seo(self):
        html = _article_html(words=650, adsense=True, include_canonical=False, include_h2=False)

        def fake_fetch(u, timeout=20):
            if u.endswith("/ads.txt"):
                return _make_fetch_response("google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n", u)
            if u.endswith("/robots.txt"):
                raise OSError("robots timeout")
            return _make_fetch_response(html, u)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()):
            findings = SiteHealth.run_check("https://example.com/2026/05/post-slug", mode="auto")

        texts = [t for _, t in findings]
        self.assertIn("── STRUCTURE / SEO ──", texts)
        self.assertIn("★ POLICY RISK: LOW (heuristic)", texts)

    def test_forced_adsense_mode_on_non_adsense_article(self):
        html = _article_html(words=100, adsense=False)

        def fake_fetch(u, timeout=20):
            if u.endswith("/ads.txt"):
                return _make_fetch_response("# only comment\n", u)
            if u.endswith("/robots.txt"):
                return _make_fetch_response("User-agent: *\nAllow: /\n", u)
            return _make_fetch_response(html, u)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()):
            findings = SiteHealth.run_check("https://example.com/2026/05/post-slug", mode="adsense")

        policy_lines = [t for _, t in findings if "★ POLICY RISK:" in t]
        self.assertEqual(len(policy_lines), 1)
        self.assertNotIn("no AdSense detected", policy_lines[0])
        self.assertIn("MEDIUM", policy_lines[0])

    def test_general_mode_on_adsense_page_skips_policy(self):
        html = _article_html(words=600, adsense=True)

        def fake_fetch(u, timeout=20):
            if u.endswith("/robots.txt"):
                return _make_fetch_response("User-agent: *\nAllow: /\n", u)
            return _make_fetch_response(html, u)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()):
            findings = SiteHealth.run_check("https://example.com/2026/05/post-slug", mode="general")

        texts = [t for _, t in findings]
        self.assertIn("★ POLICY RISK: SKIPPED — general mode", texts)

    def test_noindex_meta_googlebot_and_x_robots_tag(self):
        html = _article_html(
            words=600,
            extra_head='<meta name="googlebot" content="noindex">',
        )
        headers = _make_headers(**{"X-Robots-Tag": "none", "Content-Encoding": "gzip"})

        def fake_fetch(u, timeout=20):
            if u.endswith("/robots.txt"):
                return _make_fetch_response("User-agent: *\nAllow: /\n", u)
            return _make_fetch_response(html, u, headers=headers)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()):
            findings = SiteHealth.run_check("https://example.com/2026/05/post-slug", mode="general")

        bad_texts = [t for lvl, t in findings if lvl == "bad"]
        self.assertTrue(any("meta googlebot" in t and "X-Robots-Tag header" in t for t in bad_texts))

    def test_ads_txt_multiple_publishers_and_comments(self):
        html = _article_html(
            words=600,
            adsense=True,
            extra_body='<ins class="adsbygoogle" data-ad-client="ca-pub-9999999999999999"></ins>',
        )

        def fake_fetch(u, timeout=20):
            if u.endswith("/ads.txt"):
                return _make_fetch_response(
                    "# google.com, pub-9999999999999999, DIRECT, f08c47fec0942fa0\n"
                    "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n",
                    u,
                )
            if u.endswith("/robots.txt"):
                return _make_fetch_response("User-agent: *\nAllow: /\n", u)
            return _make_fetch_response(html, u)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()):
            findings = SiteHealth.run_check("https://example.com/2026/05/post-slug", mode="auto")

        warn_texts = [t for lvl, t in findings if lvl == "warn"]
        self.assertTrue(any("missing: ca-pub-9999999999999999" in t for t in warn_texts))

    def test_custom_https_port_passed_to_check_ssl(self):
        html = _article_html(words=600)

        def fake_fetch(u, timeout=20):
            if u.endswith("/robots.txt"):
                return _make_fetch_response("User-agent: *\nAllow: /\n", u)
            return _make_fetch_response(html, u)

        with mock.patch("SiteHealth.fetch", side_effect=fake_fetch), \
                mock.patch("SiteHealth.check_ssl", return_value=self._ssl_ok()) as ssl_mock:
            SiteHealth.run_check("https://example.com:8443/2026/05/post-slug", mode="general")

        ssl_mock.assert_called_once_with("example.com", port=8443)

    def test_fetch_failure_does_not_crash(self):
        with mock.patch("SiteHealth.fetch", side_effect=OSError("connection refused")):
            findings = SiteHealth.run_check("https://down.example")
        self.assertEqual(findings[0][0], "bad")
        self.assertIn("Could not open page", findings[0][1])
        self.assertIn(("score_gray", "★ SPEED SCORE: NOT MEASURED — page could not be opened"), findings)
        self.assertIn(("score_gray", "★ POLICY RISK: NOT MEASURED — page could not be opened"), findings)


class TestCLIAndHeadless(unittest.TestCase):
    def test_cli_flags_before_url_and_json(self):
        sample_findings = [("ok", "HTTPS in use"), ("score_green", "★ SPEED SCORE: 100/100")]
        buf = io.StringIO()
        with mock.patch("SiteHealth.run_check", return_value=sample_findings) as rc, \
                redirect_stdout(buf):
            code = SiteHealth.cli(["SiteHealth.py", "--mode", "general", "httpbin.org", "--json"])

        self.assertEqual(code, 0)
        rc.assert_called_once_with("https://httpbin.org", mode="general")
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["url"], "https://httpbin.org")
        self.assertEqual(payload["mode"], "general")
        self.assertEqual(len(payload["findings"]), 2)

    def test_cli_shorthand_flags(self):
        buf = io.StringIO()
        with mock.patch("SiteHealth.run_check", return_value=[("ok", "ok")]) as rc, \
                redirect_stdout(buf):
            SiteHealth.cli(["SiteHealth.py", "--adsense", "example.com"])
        rc.assert_called_once_with("https://example.com", mode="adsense")

        buf2 = io.StringIO()
        with mock.patch("SiteHealth.run_check", return_value=[("ok", "ok")]) as rc2, \
                redirect_stdout(buf2):
            SiteHealth.cli(["SiteHealth.py", "--general", "example.com"])
        rc2.assert_called_once_with("https://example.com", mode="general")

    def test_import_without_tkinter(self):
        repo_dir = os.path.dirname(os.path.abspath(__file__))
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['tkinter'] = None; import SiteHealth; print(SiteHealth.APP_VERSION)",
            ],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stdout.strip(), SiteHealth.APP_VERSION)


if __name__ == "__main__":
    unittest.main()
