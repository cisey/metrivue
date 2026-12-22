# sitehealth.pyw — Site Health Checker (AdSense-aware)
# Single-file, stdlib-only. Python 3.8+.
#
# Usage (GUI):  pythonw SiteHealth.py
# Usage (CLI):  python SiteHealth.py https://example.com [--json] [--mode auto|general|adsense]
#
# Modes:
#   auto     (default) — AdSense checks only if AdSense is detected
#   general            — SEO/a11y/speed only, skip all AdSense checks
#   adsense            — always run AdSense checks (ads.txt, publisher ID, ad density)

import argparse
import gzip
import io
import queue
import json
import ssl
import socket
import sys
import time
import threading
import urllib.request
import urllib.parse
import urllib.error
import re
from html.parser import HTMLParser
from datetime import datetime, timezone

APP_NAME = "SiteHealth"
APP_VERSION = "2.5.0"
UA = ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
      "Chrome/124 Mobile Safari/537.36")

COUNTERS = ("mc.yandex.", "facebook.com/tr", "google-analytics.com",
            "googletagmanager.com", "doubleclick.net", "bat.bing.com")
HIDDEN_1 = re.compile(r'(?:text-indent|left|right)\s*:\s*-\s*9{3,}px', re.I)
HIDDEN_2 = re.compile(r'font-size\s*:\s*0\s*(?:px|pt|em|rem|%)?\s*(?:;|$)', re.I)
JSONLD_RE = re.compile(
    r'<script[^>]*\btype\s*=\s*["\']application/ld\+json["\'][^>]*>',
    re.I)
ADSENSE_SRC_OK = ("https://pagead2.googlesyndication.com",
                  "//pagead2.googlesyndication.com")


# ───────────────────────── fetch ─────────────────────────
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


def validate_http_url(url):
    """Accept only HTTP(S), a hostname and no embedded credentials."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only HTTP(S) URLs with a hostname are supported")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs must not contain credentials")
    if any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("URL contains control characters")
    _ = parsed.port
    return url


def encode_http_url(url):
    """Encode request path/query only; never decode reserved or existing escapes."""
    validate_http_url(url)
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = urllib.parse.quote(parts.query, safe="/?%:@!$&'()*+,;=-._~")
    # Keep the host/port as supplied; do not change the reporting identity.
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, ""))


class HttpOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, encode_http_url(newurl))


def fetch(url, timeout=20):
    req = urllib.request.Request(encode_http_url(url), headers={
        "User-Agent": UA,
        "Accept-Encoding": "gzip",
    })
    t0 = time.perf_counter()
    opener = urllib.request.build_opener(HttpOnlyRedirect())
    with opener.open(req, timeout=timeout) as r:
        validate_http_url(r.geturl())
        raw = r.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("HTTP response exceeds size limit")
        elapsed = time.perf_counter() - t0
        hdr = r.headers
        final = r.geturl()
        status = r.getcode()
    enc = (hdr.get("Content-Encoding") or "").strip().lower()
    size_compressed = len(raw)
    if "gzip" in enc:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_RESPONSE_BYTES + 1)
        except (OSError, EOFError) as exc:
            raise ValueError("Invalid gzip response") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Decompressed response exceeds size limit")
    charset = hdr.get_content_charset() or "utf-8"
    try:
        html = raw.decode(charset, "replace")
    except LookupError:
        html = raw.decode("utf-8", "replace")
    return {
        "html": html, "final": final, "hdr": hdr, "elapsed": elapsed, "status": status,
        "size": len(raw), "size_compressed": size_compressed,
        "gzip": "gzip" in enc,
    }


# ───────────────────────── SSL certificate ─────────────────────────
def check_ssl(hostname, port=443, timeout=10):
    """
    Connects to hostname:port via TLS and reads the peer certificate.
    Returns dict with:
      ok           : True if connection+cert fetch succeeded
      error        : str, if ok is False
      not_before   : datetime or None
      not_after    : datetime or None
      days_left    : int or None (negative if expired)
      expired      : bool
      subject      : str (CN or first SAN)
      issuer       : str (CN of issuer)
      sans         : list[str]
    """
    result = {
        "ok": False, "verified": False, "error": "",
        "not_before": None, "not_after": None,
        "days_left": None, "expired": False,
        "subject": "", "issuer": "", "sans": [],
    }

    cert = None
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
    except ssl.SSLCertVerificationError as e:
        result["error"] = "certificate verification failed: " + str(e)
        return result
    except (socket.timeout, socket.gaierror, ConnectionRefusedError, OSError) as e:
        result["error"] = str(e)
        return result
    except Exception as e:
        result["error"] = str(e)
        return result

    if not cert:
        result["error"] = "no certificate returned"
        return result

    result["ok"] = True
    result["verified"] = True

    # Parse expiry date (always UTC, format: 'Mar 15 12:00:00 2027 GMT')
    def parse_dt(s):
        if not s:
            return None
        try:
            return datetime.strptime(s, "%b %d %H:%M:%S %Y %Z").replace(
                tzinfo=timezone.utc)
        except ValueError:
            return None

    not_before = parse_dt(cert.get("notBefore"))
    not_after = parse_dt(cert.get("notAfter"))
    result["not_before"] = not_before
    result["not_after"] = not_after

    if not_after:
        now = datetime.now(timezone.utc)
        delta = not_after - now
        result["days_left"] = delta.days
        result["expired"] = delta.total_seconds() < 0

    # Subject
    subj = dict(x[0] for x in cert.get("subject", ()))
    result["subject"] = subj.get("commonName", "")

    # Issuer
    iss = dict(x[0] for x in cert.get("issuer", ()))
    result["issuer"] = (iss.get("organizationName")
                        or iss.get("commonName") or "")

    # SANs
    sans = []
    for t, v in cert.get("subjectAltName", ()):
        if t == "DNS":
            sans.append(v)
    result["sans"] = sans

    return result


# ───────────────────────── HTML parser ─────────────────────────
SKIP_TAGS = ("script", "style", "noscript", "template", "svg")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []          # (tag, attrs, raw, in_head)
        self.in_head = False
        self.title = ""
        self._in_title = False
        self._title_captured = False
        self._svg_depth = 0
        self._skip = 0
        self.words = 0
        self.h1 = 0
        self.h2 = 0
        self.img_missing_alt = 0
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        raw = self.get_starttag_text() or ""
        if tag == "head":
            self.in_head = True
        elif tag == "body":
            self.in_head = False
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "svg":
            self._svg_depth += 1
        self.tags.append((tag, a, raw, self.in_head))
        if tag == "title" and self._svg_depth == 0 and not self._title_captured:
            self._in_title = True
        if tag in SKIP_TAGS:
            self._skip += 1
        if tag == "h1":
            self.h1 += 1
        if tag == "h2":
            self.h2 += 1
        if tag == "img" and not a.get("alt", "").strip():
            self.img_missing_alt += 1

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        if tag == "title" and self._in_title:
            self._in_title = False
            self._title_captured = True
        if tag == "svg" and self._svg_depth:
            self._svg_depth -= 1
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1

    def handle_data(self, d):
        if self._in_title:
            self.title += d
        if not self._skip:
            self.words += len(re.findall(r"\w+", d))


# ───────────────────────── helpers ─────────────────────────
def _is_lazy(attrs):
    """Image tag looks lazy-loaded by any modern technique."""
    if attrs.get("loading", "").lower() == "lazy":
        return True
    if "data-src" in attrs or "data-lazy-src" in attrs or "data-original" in attrs:
        return True
    cls = attrs.get("class", "").lower()
    if "lazyload" in cls or "lazy-load" in cls or "lazy" in cls.split():
        return True
    return False


def _has_size_info(attrs):
    """Image declares size via width/height, srcset, or inline aspect-ratio."""
    if "width" in attrs and "height" in attrs:
        return True
    if "srcset" in attrs and attrs.get("srcset", "").strip():
        return True
    style = attrs.get("style", "")
    if "aspect-ratio" in style or "width" in style:
        return True
    return False


def _is_article_page(html, path, og_type, ld_json_present):
    """Heuristic: URL date pattern, og:type=article, long slug,
    or JSON-LD Article/BlogPosting/NewsArticle."""
    if re.search(r'/\d{4}/\d{1,2}/(?:\d{1,2}/)?[^/]+', path):
        return True
    if og_type == "article":
        return True
    last = path.rstrip("/").split("/")[-1]
    if last.count("-") >= 4:
        return True
    if ld_json_present and re.search(
            r'"@type"\s*:\s*\[?\s*"(?:Article|BlogPosting|NewsArticle)"', html):
        return True
    return False


def _normalize_url(url):
    """Prepend https:// if no http:// or https:// scheme is present."""
    if not url.startswith(("http://", "https://")):
        return "https://" + url
    return url


def _header_values(hdr, name):
    """Return all values for HTTP header `name` as a list."""
    if hdr is None:
        return []
    if hasattr(hdr, "get_all"):
        vals = hdr.get_all(name)
        if vals:
            return list(vals)
    val = hdr.get(name) if hasattr(hdr, "get") else None
    return [val] if val else []


def indexing_signals(page, headers):
    """Shared raw HTML and HTTP indexing signals (not Google's index decision)."""
    robots = tuple(
        f"{a.get('name', '').lower()}: {a.get('content', '')}"
        for tag, a, _, _ in page.tags
        if tag == "meta" and a.get("name", "").lower() in ("robots", "googlebot")
    )
    canonical = tuple(
        a.get("href", "") for tag, a, _, _ in page.tags
        if tag == "link" and "canonical" in a.get("rel", "").lower().split()
    )
    return {
        "robots": robots,
        "x_robots": tuple(_header_values(headers, "X-Robots-Tag")),
        "canonical": canonical,
    }


def _parse_ads_txt(text):
    """Parse ads.txt lines into a list of (domain, publisher_id) lowercase tuples."""
    entries = []
    for raw_line in text.replace("\r", "").split("\n"):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) >= 3 and parts[0] and parts[1]:
            entries.append((parts[0].lower(), parts[1].lower()))
    return entries


def _robots_blocks_all(text):
    """
    Evaluate whether robots.txt blocks crawling of '/' for Googlebot or '*'.
    Follows RFC 9309: if any Googlebot group exists, evaluate only Googlebot
    groups; otherwise evaluate '*' groups.
    Returns (blocked: bool, matched_agent: str).
    """
    groups = []
    current_agents = []
    current_rules = []
    seen_rule = False

    def flush():
        if current_agents:
            groups.append((list(current_agents), list(current_rules)))

    for raw_line in text.replace("\r", "").split("\n"):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            if seen_rule:
                flush()
                current_agents = []
                current_rules = []
                seen_rule = False
            continue
        if ":" not in line:
            continue
        field, val = line.split(":", 1)
        field = field.strip().lower()
        val = val.strip()
        if field == "user-agent":
            if seen_rule:
                flush()
                current_agents = []
                current_rules = []
                seen_rule = False
            if val:
                current_agents.append(val.lower())
        elif field in ("disallow", "allow") and current_agents:
            seen_rule = True
            current_rules.append((field, val))

    flush()

    def group_blocks_root(rules):
        disallow_root = any(f == "disallow" and v == "/" for f, v in rules)
        allow_root = any(f == "allow" and v == "/" for f, v in rules)
        return disallow_root and not allow_root

    googlebot_groups = [rules for agents, rules in groups if "googlebot" in agents]
    if googlebot_groups:
        if any(group_blocks_root(rules) for rules in googlebot_groups):
            return True, "googlebot"
        return False, ""

    wildcard_groups = [rules for agents, rules in groups if "*" in agents]
    if any(group_blocks_root(rules) for rules in wildcard_groups):
        return True, "*"
    return False, ""


# ───────────────────────── checks ─────────────────────────
TLS_CONTEXT_HINT = ("TLS verification failed on this connection. Check the device date/time and "
                    "compare the browser's certificate result on this same device. "
                    "The cause may be in the local trust store, network, or site certificate chain; "
                    "the site fault is not confirmed. Verification was not bypassed.")


def is_tls_verification_failure(error):
    """Recognize the actual SSL exception, including urllib's wrapper."""
    reason = getattr(error, "reason", error)
    return isinstance(reason, ssl.SSLCertVerificationError)


def check(url, emit, mode="auto", evidence=None):
    """
    emit(level, text) — level in {ok,bad,warn,info,section,
                                   meta_speed, meta_is_article,
                                   meta_adsense, meta_effective_mode}
    """
    try:
        r = fetch(url)
    except Exception as e:
        emit("bad", "✖ Could not open page: " + str(e))
        if is_tls_verification_failure(e):
            emit("info", TLS_CONTEXT_HINT)
        emit("meta_speed", "unknown")
        return

    html = r["html"]
    p = urllib.parse.urlparse(r["final"])
    base = p.scheme + "://" + p.netloc
    is_blogger = p.hostname == "blogspot.com" or (p.hostname or "").endswith(".blogspot.com")

    P = Page()
    try:
        P.feed(html)
        P.close()
    except Exception:
        pass

    tags = P.tags
    metas = [a for t, a, _, _ in tags if t == "meta"]
    links = [a for t, a, _, _ in tags if t == "link"]
    imgs = [a for t, a, _, _ in tags if t == "img"]

    def meta(name, key="name"):
        for a in metas:
            if a.get(key, "").lower() == name:
                return a.get("content", "")
        return None

    og_type = (meta("og:type", "property") or "").lower()
    ld_present = bool(JSONLD_RE.search(html))
    is_article = _is_article_page(html, p.path, og_type, ld_present)

    # AdSense detection (multiple signals)
    srcs = [a["src"] for t, a, _, _ in tags
            if t == "script" and "adsbygoogle" in a.get("src", "")]
    pubs = sorted(set(re.findall(r"ca-pub-\d{10,}", html)))
    if evidence is not None:
        evidence.update(final_url=r["final"], page_status=r.get("status"),
                        html_publishers=tuple(pub[3:] for pub in pubs),
                        ads_txt_state="not_checked", ads_txt_publishers=(), ads_txt_url=None)
    ins_units = [
        a for t, a, _, _ in tags
        if t == "ins" and (
            "adsbygoogle" in a.get("class", "").lower()
            or "data-ad-client" in a
            or "data-ad-slot" in a
        )
    ]
    ins = len(ins_units)
    has_adsense = bool(srcs or pubs or ins)

    # Mode resolution
    effective_mode = mode
    if mode == "auto":
        effective_mode = "adsense" if has_adsense else "general"

    emit("meta_is_article", "1" if is_article else "0")
    emit("meta_adsense", "1" if has_adsense else "0")
    emit("meta_effective_mode", effective_mode)

    if r["final"] != url:
        emit("info", "→ Redirected: " + r["final"])
    if is_article:
        emit("info", "Page type: article page")
    else:
        emit("info", "Page type: looks like a home/list page. "
                     "Scan an article URL for content checks.")
    if mode == "auto":
        emit("info", f"Mode: auto → {effective_mode}")
    else:
        emit("info", f"Mode: {effective_mode}")

    # ═══════════ BASIC ═══════════
    emit("section", "── BASIC ──")

    if p.scheme == "https":
        emit("ok", "HTTPS in use")
    else:
        emit("bad", "Site is not HTTPS")

    # SSL certificate expiry (only for HTTPS)
    if p.scheme == "https":
        host = p.hostname or p.netloc
        port = p.port or 443
        ssl_info = check_ssl(host, port=port)
        if not ssl_info["ok"]:
            err = ssl_info.get("error", "unknown error")
            if "certificate verification failed" in err:
                emit("bad", "✖ TLS verification failed on this connection: " + err)
                emit("info", TLS_CONTEXT_HINT)
            else:
                emit("warn", "SSL certificate could not be read: " + err)
        else:
            days = ssl_info["days_left"]
            date_str = (ssl_info["not_after"].strftime("%Y-%m-%d")
                        if ssl_info["not_after"] else "?")
            if ssl_info["expired"]:
                emit("bad", f"✖ SSL certificate EXPIRED "
                            f"({abs(days)} days ago) — visitors see "
                            f"security warnings!")
            elif days is not None and days < 7:
                emit("bad", f"✖ SSL certificate expires in {days} day(s) "
                            f"({date_str}) — renew NOW!")
            elif days is not None and days < 30:
                emit("warn", f"SSL certificate expires in {days} days "
                             f"({date_str}) — renew soon")
            elif days is not None:
                emit("ok", f"SSL certificate valid until {date_str} "
                           f"({days} days left)")

            info_bits = []
            if ssl_info["subject"]:
                info_bits.append("issued to: " + ssl_info["subject"])
            if ssl_info["issuer"]:
                info_bits.append("issuer: " + ssl_info["issuer"])
            if info_bits:
                emit("info", "SSL " + "; ".join(info_bits))

    vp = meta("viewport")
    if vp is None:
        emit("bad", "No viewport meta tag (broken on mobile)")
    elif "device-width" in vp.lower():
        emit("ok", "viewport correct (width=device-width)")
    else:
        emit("bad", "viewport has fixed width: " + vp)

    if any(a.get(k, "").startswith("[http")
           for t, a, _, _ in tags for k in ("src", "href")):
        emit("bad", 'Broken markdown-style link: src="[url](url)"')

    if P.lang:
        emit("ok", f"html lang attribute present: {P.lang}")
    else:
        emit("warn", "html lang attribute missing (a11y/SEO)")

    # ── AdSense section (only in adsense mode) ──
    if effective_mode == "adsense":
        if not srcs:
            emit("warn", "adsbygoogle.js not found (no AdSense script). "
                         "Fine if the site doesn't use AdSense.")
        else:
            broken = [x for x in srcs
                      if not x.startswith(ADSENSE_SRC_OK)
                      or "](" in x or "[" in x]
            if broken:
                for x in broken:
                    emit("bad", "AdSense script URL broken: " + x[:90])
            else:
                emit("ok", "AdSense script URL looks fine")

        if pubs:
            emit("ok", "Publisher ID found: " + ", ".join(pubs))

        if srcs and ins == 0:
            emit("warn", "No ad unit (<ins>). Harmless if auto ads are on "
                         "(they get injected after load).")
        elif ins:
            emit("ok", f"{ins} ad unit(s) found on page")
    elif has_adsense:
        emit("info", "AdSense detected but mode is 'general' — skipping "
                     "AdSense-specific checks.")

    # GA4
    ids = sorted(set(re.findall(r"G-[A-Z0-9]{6,}", html)))
    if ids and "googletagmanager.com" in html:
        emit("ok", "GA4 tag present: " + ", ".join(ids))
    elif "googletagmanager.com" in html:
        emit("warn", "Google Tag Manager present but no GA4 ID (G-...) found")
    else:
        emit("warn", "No GA4 / Google tag found (another analytics may be used)")

    signals = indexing_signals(P, r["hdr"])
    noindex_sources = []
    for directive in signals["robots"]:
        name, _, val = directive.partition(":")
        if re.search(r"\b(?:noindex|none)\b", val, re.I):
            noindex_sources.append(f"meta {name}")
    for val in signals["x_robots"]:
        if re.search(r"\b(?:noindex|none)\b", val, re.I):
            noindex_sources.append("X-Robots-Tag header")
    if noindex_sources:
        srcs_str = ", ".join(dict.fromkeys(noindex_sources))
        emit("bad", f"Page has 'noindex' ({srcs_str}) — hidden from Google")
    else:
        emit("ok", "No noindex")

    title = re.sub(r"\s+", " ", P.title).strip()
    if title:
        emit("ok", "<title> present")
        if len(title) > 70:
            emit("warn", f"Title too long ({len(title)} chars, ~60 recommended): "
                         f"{title[:60]}...")
    else:
        emit("bad", "<title> missing")

    if meta("description"):
        emit("ok", "meta description present")
    else:
        emit("warn", "meta description missing")

    # Open Graph
    og_props = set()
    for a in metas:
        prop = a.get("property", "").lower()
        if prop.startswith("og:"):
            og_props.add(prop)
    if og_props:
        emit("ok", f"Open Graph tags present ({len(og_props)})")
    else:
        emit("warn", "No Open Graph tags (bad social previews)")

    # JSON-LD
    if ld_present:
        emit("ok", "JSON-LD structured data present")
    else:
        emit("warn", "No JSON-LD structured data")

    # Alt text
    if imgs:
        if P.img_missing_alt == 0:
            emit("ok", "All images have alt text")
        elif P.img_missing_alt <= len(imgs) * 0.3:
            emit("warn", f"{P.img_missing_alt}/{len(imgs)} images missing alt text")
        else:
            emit("bad", f"{P.img_missing_alt}/{len(imgs)} images missing alt text (a11y/SEO)")
    else:
        emit("info", "No images found on page")

    # ── ads.txt (only in adsense mode) ──
    if effective_mode == "adsense":
        if is_blogger:
            if evidence is not None:
                evidence["ads_txt_state"] = "blogger_skipped"
            emit("ok", "Blogger subdomain: ads.txt usually not required")
        else:
            try:
                txt_response = fetch(base + "/ads.txt", timeout=10)
                txt = txt_response["html"]
                if evidence is not None:
                    evidence["ads_txt_url"] = txt_response.get("final")
                    evidence["ads_txt_state"] = "unreadable"
                if "<html" in txt[:500].lower():
                    emit("bad", "ads.txt missing (URL returns an HTML page)")
                else:
                    entries = _parse_ads_txt(txt)
                    google_pubs = {pid for dom, pid in entries
                                   if dom == "google.com"}
                    if evidence is not None and txt_response.get("status") == 200:
                        # Preserve only structured evidence; CLI messages/schema remain unchanged.
                        valid_entries = []
                        for line in txt.splitlines():
                            fields = [part.strip().lower() for part in line.split("#", 1)[0].split(",")]
                            if (len(fields) >= 3 and fields[0] and fields[1]
                                    and fields[2] in ("direct", "reseller")):
                                valid_entries.append((fields[0], fields[1]))
                        evidence["ads_txt_publishers"] = tuple(sorted({
                            pid for dom, pid in valid_entries
                            if dom == "google.com" and re.fullmatch(r"pub-\d{10,}", pid)}))
                        evidence["ads_txt_state"] = "read" if valid_entries else "unverified"
                    if not google_pubs:
                        emit("bad", "ads.txt present but no active google.com line")
                    elif pubs:
                        matched = [pub for pub in pubs
                                   if pub.replace("ca-", "").lower() in google_pubs]
                        missing = [pub for pub in pubs if pub not in matched]
                        if not missing:
                            emit("ok", "ads.txt present with matching publisher ID")
                        elif matched:
                            emit("warn", "ads.txt matches " + ", ".join(matched) +
                                         " but missing: " + ", ".join(missing))
                        else:
                            emit("warn", "ads.txt has google.com but publisher ID "
                                         f"{', '.join(pubs)} not found")
                    else:
                        emit("warn", "ads.txt has google.com line but no "
                                     "ca-pub-* ID found on page to match against")
            except urllib.error.HTTPError as e:
                if evidence is not None:
                    evidence["ads_txt_state"] = "unreadable"
                if e.code == 404:
                    emit("bad", "ads.txt not found (404)")
                else:
                    emit("warn", f"ads.txt could not be read (HTTP {e.code})")
            except Exception:
                if evidence is not None:
                    evidence["ads_txt_state"] = "unreadable"
                emit("warn", "ads.txt could not be read (connection error, retry)")

    # ═══════════ SPEED ═══════════
    emit("section", "── SPEED ──")
    speed = 100

    times = [r["elapsed"]]
    for _ in range(2):
        try:
            times.append(fetch(r["final"])["elapsed"])
        except Exception:
            pass
    median = sorted(times)[len(times) // 2]
    detail = ", ".join(f"{x:.2f}" for x in times)
    label = (f"Page download time (median {median:.2f}s; samples: {detail}; "
             f"from your connection, rough estimate)")
    if median < 1.0:
        emit("ok", label)
    elif median < 2.5:
        emit("warn", label)
        speed -= 3
    else:
        emit("warn", label)
        speed -= 8

    kb = r["size"] / 1024
    if r["gzip"]:
        emit("ok", f"Compression on: HTML {r['size_compressed']/1024:.0f} KB "
                   f"→ {kb:.0f} KB")
    else:
        emit("bad", "Server does not send gzip (wasted traffic)")
        speed -= 15
    if kb > 300:
        emit("bad", f"HTML too large ({kb:.0f} KB)")
        speed -= 15
    elif kb > 150:
        emit("warn", f"HTML large ({kb:.0f} KB)")
        speed -= 8

    cc = (r["hdr"].get("Cache-Control") or "").lower()
    emit("info", "Page cache setting: " + (cc if cc else "unspecified") +
                 " (usually fine for HTML)")

    rb = [a for t, a, _, h in tags
          if h and t == "script" and a.get("src") and "async" not in a
          and "defer" not in a and a.get("type", "").lower() != "module"]
    rb += [a for t, a, _, h in tags
           if h and t == "link" and "stylesheet" in a.get("rel", "").lower()]
    if len(rb) > 4:
        emit("warn", f"{len(rb)} render-blocking resources "
                     f"(scripts/CSS blocking head) — consider async/defer")
        speed -= min(15, (len(rb) - 4) * 3)
    else:
        emit("ok", f"Few render-blocking resources ({len(rb)})")

    requests = (sum(1 for t, a, _, _ in tags if t == "script" and a.get("src"))
                + sum(1 for a in links if "stylesheet" in a.get("rel", "").lower())
                + len(imgs)
                + sum(1 for t, _, _, _ in tags if t == "iframe"))
    if requests > 60:
        emit("bad", f"High request count (~{requests})")
        speed -= 10
    elif requests > 35:
        emit("warn", f"Request count a bit high (~{requests})")
        speed -= 5
    else:
        emit("ok", f"Request count reasonable (~{requests})")

    n = len(imgs)
    if n < 4:
        emit("info", f"Few images ({n}), skipping lazy/size checks")
    else:
        rest = imgs[1:]
        lazy = sum(1 for a in rest if _is_lazy(a))
        if lazy >= len(rest) * 0.5:
            emit("ok", f"{lazy}/{len(rest)} images lazy-loaded (first excluded)")
        elif lazy > 0:
            emit("warn", f"Only {lazy}/{len(rest)} images lazy-loaded")
            speed -= 5
        else:
            emit("warn", f"No images lazy-loaded except the first ({len(rest)} images)")
            speed -= 8
        sized = sum(1 for a in imgs if _has_size_info(a))
        if sized < n * 0.5:
            emit("warn", "Most images lack width/height/srcset (may cause "
                         "layout shift)")
            speed -= 5
        else:
            emit("ok", f"{sized}/{n} images declare size (width/height/srcset)")

    # ═══════════ POLICY RISK ═══════════
    if effective_mode == "adsense":
        emit("section", "── POLICY RISK (heuristic, not a verdict) ──")

        words = P.words
        if is_article:
            if words >= 500:
                emit("ok", f"Text length looks sufficient (~{words} words; "
                           f"menus/sidebar text included)")
            elif words >= 250:
                emit("warn", f"Text a bit short (~{words} words; menu/sidebar "
                             f"text included)")
            else:
                emit("bad", f"Very little text (~{words} words) — 'thin content' risk")

            if ins > 0:
                ratio = words / ins
                if ratio < 150:
                    emit("bad", f"High ad density: {ins} ads, ~{words} words "
                                f"(~{ratio:.0f} words per ad)")
                elif ratio < 300:
                    emit("warn", f"Ad density borderline: ~{ratio:.0f} words per ad")
                else:
                    emit("ok", f"Ad density reasonable (~{ratio:.0f} words per ad)")
            else:
                emit("info", "Ad density not computed (no <ins> ad unit visible)")
        else:
            emit("info", "Text length and ad density not measured on a "
                         "home/list page. Scan an article URL.")

        # Hidden text
        hidden, skipped = [], set()
        for t, a, raw, _ in tags:
            st = a.get("style", "")
            if not st or not (HIDDEN_1.search(st) or HIDDEN_2.search(st)):
                continue
            src = a.get("src", "").lower()
            if t == "img" and any(x in src for x in COUNTERS):
                u = "https:" + src if src.startswith("//") else src
                skipped.add(urllib.parse.urlparse(u).netloc or src[:30])
            else:
                snippet = re.sub(r"\s+", " ", raw)
                if len(snippet) > 170:
                    snippet = snippet[:170] + "..."
                hidden.append(snippet)
        if skipped:
            emit("info", "Tracking pixel images not counted as hidden text (" +
                         ", ".join(sorted(skipped)) + ")")
        if hidden:
            emit("warn", f"{len(hidden)} tag(s) show hidden-text technique "
                         f"(-9999px or font-size:0); can be legitimate. First hit:\n    "
                         + hidden[0])
    else:
        emit("section", "── POLICY RISK ──")
        emit("info", "Skipped — site does not use AdSense (general mode). "
                     "Use --mode adsense to force.")

    # ── Structure / SEO (always) ──
    emit("section", "── STRUCTURE / SEO ──")
    if P.h1 == 1:
        emit("ok", "One <h1> heading")
    elif P.h1 == 0:
        emit("warn", "No <h1> (heading hierarchy looks incomplete)")
    else:
        emit("info", f"{P.h1} <h1> tags (theme-related, usually harmless)")

    if P.h2 == 0:
        if is_article and P.h1 >= 1:
            emit("warn", "No <h2> subheadings (SEO/structure)")
        elif not is_article:
            emit("info", "No <h2> on this page (home/list page, normal)")

    if signals["canonical"]:
        emit("ok", "canonical tag present")
    else:
        emit("warn", "No canonical tag (duplicate-content risk)")

    try:
        rt = fetch(base + "/robots.txt", timeout=10)["html"]
        blocked, agent = _robots_blocks_all(rt)
        if blocked and agent == "googlebot":
            emit("bad", "robots.txt blocks Googlebot (Disallow: /)")
        elif blocked:
            emit("bad", "robots.txt blocks the whole site (Disallow: /)")
        else:
            emit("ok", "robots.txt does not block the site")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            emit("info", "robots.txt missing (nothing blocked either)")
        else:
            emit("warn", f"robots.txt could not be read (HTTP {e.code})")
    except Exception:
        emit("warn", "robots.txt could not be read (connection error, retry)")

    emit("meta_speed", str(max(0, min(100, speed))))


# ───────────────────────── scoring wrapper ─────────────────────────
def run_check(url, mode="auto", evidence=None):
    """Runs checks, returns list of (level, text) with score entries appended."""
    findings = []

    def emit(level, text):
        findings.append((level, text))

    if evidence is None:
        check(url, emit, mode=mode)
    else:
        evidence.clear()
        check(url, emit, mode=mode, evidence=evidence)

    # Extract meta channels
    is_article = False
    has_adsense = False
    effective_mode = mode
    speed = 100
    cleaned = []
    for lvl, txt in findings:
        if lvl == "meta_is_article":
            is_article = txt == "1"
            continue
        if lvl == "meta_adsense":
            has_adsense = txt == "1"
            continue
        if lvl == "meta_effective_mode":
            effective_mode = txt
            continue
        if lvl == "meta_speed":
            speed = None if txt == "unknown" else int(txt)
            continue
        cleaned.append((lvl, txt))
    findings = cleaned

    # Policy score (only within the POLICY RISK section, stopping at next section)
    policy_start = next((i for i, (t, m) in enumerate(findings)
                         if t == "section" and "POLICY" in m), None)
    policy = None
    if policy_start is not None and effective_mode == "adsense":
        policy_slice = []
        for t, m in findings[policy_start + 1:]:
            if t == "section":
                break
            policy_slice.append((t, m))
        pbad = sum(1 for t, _ in policy_slice if t == "bad")
        pwarn = sum(1 for t, _ in policy_slice if t == "warn")
        if pbad >= 2 or (pbad and pwarn >= 2):
            policy = "HIGH"
        elif pbad or pwarn >= 2:
            policy = "MEDIUM"
        else:
            policy = "LOW"

    # An unsuccessful fetch is not evidence of a slow site or absent ads.
    if speed is None:
        findings.append(("score_gray", "★ SPEED SCORE: NOT MEASURED — page could not be opened"))
        findings.append(("score_gray", "★ POLICY RISK: NOT MEASURED — page could not be opened"))
        return findings

    # Speed score line
    if speed >= 80:
        findings.append(("score_green", f"★ SPEED SCORE: {speed}/100"))
    elif speed >= 50:
        findings.append(("score_yellow", f"★ SPEED SCORE: {speed}/100"))
    else:
        findings.append(("score_red", f"★ SPEED SCORE: {speed}/100"))

    # Policy score line
    if effective_mode != "adsense":
        if mode == "general" and has_adsense:
            findings.append(("score_gray",
                             "★ POLICY RISK: SKIPPED — general mode"))
        else:
            findings.append(("score_gray",
                             "★ POLICY RISK: N/A — no AdSense detected"))
    elif not is_article:
        findings.append(("score_gray",
                         "★ POLICY RISK: NOT MEASURED — home/list page, "
                         "scan an article URL"))
    elif policy is None:
        findings.append(("score_gray", "★ POLICY RISK: N/A"))
    else:
        color = {"HIGH": "score_red", "MEDIUM": "score_yellow",
                 "LOW": "score_green"}[policy]
        findings.append((color, f"★ POLICY RISK: {policy} (heuristic)"))

    return findings


# ───────────────────────── CLI ─────────────────────────
def cli(argv):
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description="Single-file, stdlib-only site health checker.",
    )
    parser.add_argument("url", help="URL or domain to check")
    parser.add_argument("--json", action="store_true",
                        help="Output findings as JSON")
    parser.add_argument("--version", action="version",
                        version=f"{APP_NAME} {APP_VERSION}")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--mode", choices=("auto", "general", "adsense"),
                            default="auto", help="Check mode (default: auto)")
    mode_group.add_argument("--general", action="store_true",
                            help="Shorthand for --mode general")
    mode_group.add_argument("--adsense", action="store_true",
                            help="Shorthand for --mode adsense")

    ns = parser.parse_args(argv[1:])
    mode = ns.mode
    if ns.general:
        mode = "general"
    elif ns.adsense:
        mode = "adsense"

    url = _normalize_url(ns.url)
    findings = run_check(url, mode=mode)

    if ns.json:
        out = {
            "url": url,
            "version": APP_VERSION,
            "mode": mode,
            "findings": [{"level": t, "text": m} for t, m in findings],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for t, m in findings:
            if t in ("section", "score_green", "score_yellow",
                     "score_red", "score_gray"):
                print()
            print(m)
        errs = sum(1 for t, _ in findings if t == "bad")
        warns = sum(1 for t, _ in findings if t == "warn")
        print(f"\nSUMMARY: {errs} error(s), {warns} warning(s)")
    return 0


# ───────────────────────── GUI ─────────────────────────
# Presentation only: preserve original findings for CLI, JSON and analysis.
_HEALTH_TR = {
    "── BASIC ──": "── TEMEL KONTROLLER ──",
    "── SPEED ──": "── HIZ ──",
    "── POLICY RISK (heuristic, not a verdict) ──": "── POLİTİKA RİSKİ (tahmini, resmî karar değil) ──",
    "── POLICY RISK ──": "── POLİTİKA RİSKİ ──",
    "── STRUCTURE / SEO ──": "── YAPI / SEO ──",
    "Page type: article page": "Sayfa türü: makale",
    "Page type: looks like a home/list page. Scan an article URL for content checks.": "Sayfa türü: ana sayfa/liste gibi görünüyor. İçerik kontrolleri için makale adresini denetleyin.",
    "HTTPS in use": "HTTPS kullanılıyor",
    "Site is not HTTPS": "Site HTTPS kullanmıyor",
    "No viewport meta tag (broken on mobile)": "Viewport etiketi yok (mobil görünüm bozulabilir)",
    "viewport correct (width=device-width)": "Viewport doğru (width=device-width)",
    "html lang attribute missing (a11y/SEO)": "HTML dil etiketi eksik (erişilebilirlik/SEO)",
    "No GA4 / Google tag found (another analytics may be used)": "Ham HTML'de GA4/Google etiketi bulunamadı; başka ölçüm aracı veya JavaScript kullanılabilir.",
    "Google Tag Manager present but no GA4 ID (G-...) found": "Google Tag Manager var, ham HTML'de GA4 kimliği (G-...) bulunamadı.",
    "No noindex": "noindex bulunmadı",
    "<title> present": "<title> etiketi var",
    "<title> missing": "<title> etiketi eksik",
    "meta description present": "Meta açıklama var",
    "meta description missing": "Meta açıklama eksik",
    "No Open Graph tags (bad social previews)": "Open Graph etiketleri yok (sosyal medya önizlemeleri)",
    "JSON-LD structured data present": "JSON-LD yapılandırılmış veri var",
    "No JSON-LD structured data": "JSON-LD yapılandırılmış veri yok",
    "All images have alt text": "Tüm görsellerde alternatif metin var",
    "No images found on page": "Sayfada görsel bulunamadı",
    "Blogger subdomain: ads.txt usually not required": "Blogger alt alan adı: ads.txt genellikle gerekli değil",
    "adsbygoogle.js not found (no AdSense script). Fine if the site doesn't use AdSense.": "Ham HTML'de AdSense betiği bulunamadı; dinamik yükleniyor olabilir.",
    "AdSense script URL looks fine": "AdSense betiğinin adresi uygun görünüyor",
    "No ad unit (<ins>). Harmless if auto ads are on (they get injected after load).": "Reklam birimi (<ins>) yok; otomatik reklamlar sonradan yüklenebilir.",
    "AdSense detected but mode is 'general' — skipping AdSense-specific checks.": "AdSense tespit edildi; genel modda AdSense kontrolleri atlanıyor.",
    "ads.txt present with matching publisher ID": "ads.txt mevcut ve yayıncı kimliği eşleşiyor",
    "ads.txt missing (URL returns an HTML page)": "ads.txt yok (adres HTML sayfası döndürüyor)",
    "ads.txt present but no active google.com line": "ads.txt var ancak etkin google.com kaydı yok",
    "ads.txt not found (404)": "ads.txt bulunamadı (404)",
    "ads.txt could not be read (connection error, retry)": "ads.txt okunamadı (bağlantı hatası, tekrar deneyin)",
    "Server does not send gzip (wasted traffic)": "Sunucu gzip sıkıştırması göndermiyor",
    "Most images lack width/height/srcset (may cause layout shift)": "Çoğu görselde boyut bilgisi yok (yerleşim kayabilir)",
    "Ad density not computed (no <ins> ad unit visible)": "Reklam yoğunluğu ölçülmedi (görünür <ins> reklam birimi yok)",
    "Text length and ad density not measured on a home/list page. Scan an article URL.": "Ana sayfa/liste için metin uzunluğu ve reklam yoğunluğu ölçülmedi. Makale adresini denetleyin.",
    "Skipped — site does not use AdSense (general mode). Use --mode adsense to force.": "Genel mod: AdSense tespit edilmediği için atlandı. İsterseniz AdSense modunu seçin.",
    TLS_CONTEXT_HINT: ("Bu bağlantıda TLS doğrulaması başarısız. Cihazın tarih/saatini ve aynı cihazdaki tarayıcının "
                       "sertifika sonucunu kontrol edin. Yerel güven deposu, ağ veya site sertifika zinciri kaynaklı olabilir; "
                       "site hatası kesinleşmedi. Doğrulama atlanmadı."),
    "One <h1> heading": "Bir adet <h1> başlığı var",
    "No <h1> (heading hierarchy looks incomplete)": "<h1> yok (başlık hiyerarşisi eksik görünüyor)",
    "No <h2> subheadings (SEO/structure)": "<h2> alt başlıkları yok (SEO/yapı)",
    "No <h2> on this page (home/list page, normal)": "Bu sayfada <h2> yok (ana sayfa/liste için normal)",
    "canonical tag present": "Canonical etiketi var",
    "No canonical tag (duplicate-content risk)": "Canonical etiketi yok (yinelenen içerik riski)",
    "robots.txt blocks Googlebot (Disallow: /)": "robots.txt Googlebot'u engelliyor (Disallow: /)",
    "robots.txt blocks the whole site (Disallow: /)": "robots.txt tüm siteyi engelliyor (Disallow: /)",
    "robots.txt does not block the site": "robots.txt tüm siteyi engellemiyor",
    "robots.txt missing (nothing blocked either)": "robots.txt bulunamadı",
    "robots.txt could not be read (connection error, retry)": "robots.txt okunamadı (bağlantı hatası, tekrar deneyin)",
    "★ SPEED SCORE: NOT MEASURED — page could not be opened": "★ HIZ PUANI: ÖLÇÜLEMEDİ — sayfa açılamadı",
    "★ POLICY RISK: NOT MEASURED — page could not be opened": "★ POLİTİKA RİSKİ: ÖLÇÜLEMEDİ — sayfa açılamadı",
    "★ POLICY RISK: SKIPPED — general mode": "★ POLİTİKA RİSKİ: ATLANDI — genel mod",
    "★ POLICY RISK: N/A — no AdSense detected": "★ POLİTİKA RİSKİ: DEĞERLENDİRİLMEDİ — AdSense tespit edilmedi",
    "★ POLICY RISK: NOT MEASURED — home/list page, scan an article URL": "★ POLİTİKA RİSKİ: ÖLÇÜLMEDİ — makale adresini denetleyin",
    "★ POLICY RISK: N/A": "★ POLİTİKA RİSKİ: DEĞERLENDİRİLMEDİ",
    **{f"★ POLICY RISK: {en} (heuristic)": f"★ POLİTİKA RİSKİ: {tr} (tahmini)" for en, tr in (("HIGH", "YÜKSEK"), ("MEDIUM", "ORTA"), ("LOW", "DÜŞÜK"))},
}
_HEALTH_PATTERNS = (
    (r"→ Redirected: (.*)", r"→ Yönlendirildi: \1"),
    (r"Mode: (.*)", r"Mod: \1"),
    (r"✖ Could not open page: (.*)", r"✖ Sayfa açılamadı: \1"),
    (r"✖ Unexpected error: (.*)", r"✖ Beklenmeyen hata: \1"),
    (r"✖ (?:SSL certificate invalid|TLS verification failed on this connection): (.*)", r"✖ Bu bağlantıda TLS doğrulaması başarısız: \1"),
    (r"SSL certificate could not be read: (.*)", r"SSL sertifikası okunamadı: \1"),
    (r"SSL certificate valid until (.*?) \((\d+) days left\)", r"SSL sertifikası \1 tarihine kadar geçerli (\2 gün kaldı)"),
    (r"SSL issued to: (.*?); issuer: (.*)", r"SSL sahibi: \1; sağlayıcı: \2"),
    (r"✖ SSL certificate EXPIRED \((\d+) days ago\).*", r"✖ SSL sertifikasının süresi \1 gün önce dolmuş"),
    (r"(?:✖ )?SSL certificate expires in (\d+) day\(s\) \((.*?)\).*", r"SSL sertifikası \2 tarihinde sona eriyor (\1 gün)"),
    (r"SSL certificate expires in (\d+) days \((.*?)\).*", r"SSL sertifikası \2 tarihinde sona eriyor (\1 gün)"),
    (r"html lang attribute present: (.*)", r"HTML dil etiketi: \1"),
    (r"viewport has fixed width: (.*)", r"Viewport sabit genişlikte: \1"),
    (r"Publisher ID found: (.*)", r"Yayıncı kimliği bulundu: \1"),
    (r"GA4 tag present: (.*)", r"GA4 etiketi bulundu: \1"),
    (r"AdSense script URL broken: (.*)", r"AdSense betik adresi hatalı: \1"),
    (r"(\d+) ad unit\(s\) found on page", r"Sayfada \1 reklam birimi bulundu"),
    (r"Page has 'noindex' \((.*?)\) — hidden from Google", r"Sayfada noindex var (\1); indekslemeyi engelleyebilir"),
    (r"Title too long \((\d+) chars, ~60 recommended\): (.*)", r"Başlık uzun (\1 karakter, yaklaşık 60 önerilir): \2"),
    (r"Open Graph tags present \((\d+)\)", r"Open Graph etiketleri var (\1)"),
    (r"(\d+/\d+) images missing alt text.*", r"\1 görselde alternatif metin eksik"),
    (r"Page download time \(median (.*?)s; samples: (.*?); from your connection, rough estimate\)", r"Sayfa indirme süresi (medyan \1 sn; örnekler: \2; bağlantınızdan yaklaşık ölçüm)"),
    (r"Compression on: HTML (.*)", r"Sıkıştırma açık: HTML \1"),
    (r"HTML too large \((.*?)\)", r"HTML çok büyük (\1)"),
    (r"HTML large \((.*?)\)", r"HTML büyük (\1)"),
    (r"Page cache setting: (.*?) \(usually fine for HTML\)", r"Sayfa önbellek ayarı: \1 (HTML için genellikle uygun)"),
    (r"Few render-blocking resources \((\d+)\)", r"Sayfa oluşturmayı engelleyen kaynak az (\1)"),
    (r"(\d+) render-blocking resources .*", r"\1 oluşturmayı engelleyen kaynak; async/defer değerlendirin"),
    (r"High request count \((.*?)\)", r"İstek sayısı yüksek (\1)"),
    (r"Request count a bit high \((.*?)\)", r"İstek sayısı biraz yüksek (\1)"),
    (r"Request count reasonable \((.*?)\)", r"İstek sayısı makul (\1)"),
    (r"Few images \((\d+)\), skipping lazy/size checks", r"Görsel sayısı az (\1); yükleme/boyut kontrolleri atlandı"),
    (r"(\d+/\d+) images lazy-loaded \(first excluded\)", r"\1 görsel gecikmeli yükleniyor (ilk görsel hariç)"),
    (r"Only (\d+/\d+) images lazy-loaded", r"Yalnız \1 görsel gecikmeli yükleniyor"),
    (r"No images lazy-loaded except the first \((\d+) images\)", r"İlk görsel dışındaki \1 görselde gecikmeli yükleme yok"),
    (r"(\d+/\d+) images declare size \(width/height/srcset\)", r"\1 görsel boyut bilgisi içeriyor (width/height/srcset)"),
    (r"Tracking pixel images not counted as hidden text \((.*)\)", r"Takip pikselleri gizli metin sayılmadı (\1)"),
    (r"(\d+) <h1> tags \(theme-related, usually harmless\)", r"\1 adet <h1> etiketi (tema nedeniyle olabilir)"),
    (r"(ads.txt|robots.txt) could not be read \(HTTP (\d+)\)", r"\1 okunamadı (HTTP \2)"),
    (r"High ad density: (\d+) ads, ~(\d+) words \(~(\d+) words per ad\)", r"Reklam yoğunluğu yüksek: \1 reklam, ~\2 kelime (reklam başına ~\3 kelime)"),
    (r"Ad density borderline: ~(\d+) words per ad", r"Reklam yoğunluğu sınırda: reklam başına ~\1 kelime"),
    (r"Ad density reasonable \(~(\d+) words per ad\)", r"Reklam yoğunluğu makul (reklam başına ~\1 kelime)"),
    (r"★ SPEED SCORE: (\d+/100)", r"★ HIZ PUANI: \1"),
)


def display_finding(text, language):
    if language != "tr":
        return text
    if text in _HEALTH_TR:
        return _HEALTH_TR[text]
    for pattern, replacement in _HEALTH_PATTERNS:
        if re.fullmatch(pattern, text):
            return re.sub(pattern, replacement, text, count=1)
    return text


def build_gui(parent=None, on_result=None, on_result_evidence=None):
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError as e:
        print(f"GUI unavailable (tkinter could not be imported: {e}). "
              "Pass a URL to use CLI mode.", file=sys.stderr)
        sys.exit(1)

    standalone = parent is None
    root = tk.Tk() if standalone else parent
    if standalone:
        root.title(f"{APP_NAME} {APP_VERSION}")
        root.geometry("860x840")

    style = ttk.Style(root)
    if standalone:
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

    top = tk.Frame(root)
    top.pack(fill="x", padx=10, pady=(10, 4))
    label_url = tk.Label(top, text="Site URL:")
    label_url.pack(side="left")
    entry = tk.Entry(top, font=("Segoe UI", 11))
    entry.pack(side="left", fill="x", expand=True, padx=8)
    btn = tk.Button(top, text="Check") if standalone else ttk.Button(top, text="Check", style="Primary.TButton")
    btn.pack(side="left")

    mode_row = tk.Frame(root)
    mode_row.pack(fill="x", padx=10, pady=(0, 6))
    mode_label = tk.Label(mode_row, text="Mode:")
    mode_label.pack(side="left")

    mode_var = tk.StringVar(value="auto")
    mode_buttons = []
    for title, value in [("Auto", "auto"), ("General", "general"), ("AdSense", "adsense")]:
        radio = ttk.Radiobutton(mode_row, text=title, variable=mode_var,
                                value=value, style="Health.TRadiobutton")
        radio.pack(side="left", padx=4)
        mode_buttons.append(radio)

    default_bg = root.cget("bg")
    default_fg = label_url.cget("fg")
    entry_bg = entry.cget("bg")
    entry_fg = entry.cget("fg")

    state = {"last_findings": None, "dark": False, "busy": False, "language": "en"}
    def label(en, tr):
        return tr if state["language"] == "tr" else en

    results = queue.Queue()

    def poll_results():
        try:
            url, mode, findings, evidence = results.get_nowait()
        except queue.Empty:
            pass
        else:
            show(findings)
            if on_result:
                on_result(url, mode, findings)
            if on_result_evidence:
                on_result_evidence(url, mode, findings, evidence)
        root.after(100, poll_results)

    def set_url(url, clear_result=False):
        if state["busy"]:
            return False
        entry.delete(0, "end")
        entry.insert(0, url)
        if clear_result:
            state["last_findings"] = None
            box.config(state="normal")
            box.delete("1.0", "end")
            box.config(state="disabled")
        return True

    def start():
        url = entry.get().strip()
        if state["busy"] or not url:
            return
        url = _normalize_url(url)
        mode = mode_var.get()
        state["busy"] = True
        state["last_findings"] = None
        btn.config(state="disabled", text=label("Checking...", "Denetleniyor..."))
        box.config(state="normal")
        box.delete("1.0", "end")
        progress.configure(mode="indeterminate", value=0)
        progress.start(15)
        box.insert("end", label(f"Scanning: {url}  (mode={mode})\n", f"Denetleniyor: {url}  (mod={mode})\n"))
        box.config(state="disabled")

        def worker():
            evidence = {}
            try:
                findings = (run_check(url, mode=mode, evidence=evidence) if on_result_evidence
                            else run_check(url, mode=mode))
            except Exception as e:
                evidence.clear()
                findings = [("bad", "✖ Unexpected error: " + str(e))]
            results.put((url, mode, findings, evidence))

        threading.Thread(target=worker, daemon=True).start()

    def show(findings):
        state["last_findings"] = findings
        state["busy"] = False
        progress.stop()
        progress.configure(mode="determinate", value=0)
        box.config(state="normal")
        box.delete("1.0", "end")
        for lvl, txt in findings:
            if lvl in ("section", "score_green", "score_yellow",
                       "score_red", "score_gray"):
                box.insert("end", "\n")
            box.insert("end", display_finding(txt, state["language"]) + "\n", lvl)
        errs = sum(1 for t, _ in findings if t == "bad")
        warns = sum(1 for t, _ in findings if t == "warn")
        box.insert("end", label(f"\nSUMMARY: {errs} error(s), {warns} warning(s)\n", f"\nÖZET: {errs} hata, {warns} uyarı\n"),
                   "title")
        box.config(state="disabled")
        btn.config(state="normal", text=label("Check", "Denetle"))

    def copy_report():
        if not state["last_findings"]:
            return
        text = "\n".join(display_finding(m, state["language"]) for _, m in state["last_findings"])
        root.clipboard_clear()
        root.clipboard_append(text)
        messagebox.showinfo(APP_NAME, label("Report copied to clipboard.", "Rapor panoya kopyalandı."))

    def save_report():
        if not state["last_findings"]:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("JSON", "*.json")],
            initialfile="sitehealth_report.txt",
        )
        if not path:
            return
        if path.endswith(".json"):
            data = {"findings": [{"level": t, "text": m}
                                 for t, m in state["last_findings"]]}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        else:
            with open(path, "w", encoding="utf-8") as f:
                for _, m in state["last_findings"]:
                    f.write(display_finding(m, state["language"]) + "\n")
        messagebox.showinfo(APP_NAME, label("Saved: ", "Kaydedildi: ") + path)

    def set_theme(dark, palette=None):
        state["dark"] = bool(dark)
        bg = palette["bg"] if palette else "#1e1e1e" if dark else default_bg
        fg = palette["text"] if palette else "#e0e0e0" if dark else default_fg
        root.configure(bg=bg)
        style.configure("Health.TRadiobutton", background=bg, foreground=fg)
        style.map("Health.TRadiobutton",
                  background=[("active", bg)],
                  foreground=[("active", fg)])
        for w in (top, mode_row, bar):
            w.configure(bg=bg)
            for child in w.winfo_children():
                if child is entry:
                    continue
                try:
                    child.configure(bg=bg, fg=fg)
                except tk.TclError:
                    pass
        if state["dark"]:
            entry.configure(bg="#2d2d2d", fg="#e0e0e0",
                            insertbackground="#e0e0e0")
            box.configure(bg="#1e1e1e", fg="#e0e0e0",
                          insertbackground="#e0e0e0")
            tag_colors = [
                ("ok", "#7cffa0"), ("bad", "#ff7c7c"),
                ("warn", "#ffc97c"), ("info", "#a0a0a0"),
                ("section", "#ffffff"),
                ("score_green", "#7cffa0"), ("score_yellow", "#ffc97c"),
                ("score_red", "#ff7c7c"), ("score_gray", "#a0a0a0"),
                ("title", "#ffffff"),
            ]
        else:
            entry.configure(bg=entry_bg, fg=entry_fg,
                            insertbackground="black")
            box.configure(bg="white", fg="black", insertbackground="black")
            tag_colors = [
                ("ok", "#1a7f37"), ("bad", "#c62828"),
                ("warn", "#b26a00"), ("info", "#666666"),
                ("section", "#333333"),
                ("score_green", "#1a7f37"), ("score_yellow", "#b26a00"),
                ("score_red", "#c62828"), ("score_gray", "#666666"),
                ("title", "black"),
            ]
        if palette:
            entry.configure(bg=palette["surface"], fg=fg, insertbackground=fg)
            box.configure(bg=palette["surface"], fg=fg, insertbackground=fg)
            tag_colors = [(tag, palette[role]) for tag, role in (
                ("ok", "good"), ("bad", "bad"), ("warn", "warn"), ("info", "muted"),
                ("section", "text"), ("score_green", "good"), ("score_yellow", "warn"),
                ("score_red", "bad"), ("score_gray", "muted"), ("title", "text"))]
        for tag, color in tag_colors:
            box.tag_config(tag, foreground=color)

    def toggle_theme():
        set_theme(not state["dark"])

    def set_language(language):
        state["language"] = language
        label_url.config(text=label("Site URL:", "Site adresi:"))
        mode_label.config(text=label("Mode:", "Mod:"))
        for radio, en, tr in zip(mode_buttons, ("Auto", "General", "AdSense"), ("Otomatik", "Genel", "AdSense")):
            radio.config(text=label(en, tr))
        btn.config(text=label("Checking...", "Denetleniyor...") if state["busy"] else label("Check", "Denetle"))
        copy_button.config(text=label("Copy report", "Raporu kopyala"))
        save_button.config(text=label("Save report", "Raporu kaydet"))
        if state["last_findings"] and not state["busy"]:
            show(state["last_findings"])

    btn.config(command=start)
    entry.bind("<Return>", lambda e: start())

    bar = tk.Frame(root)
    bar.pack(fill="x", padx=10)
    copy_button = (tk.Button if standalone else ttk.Button)(bar, text="Copy report", command=copy_report)
    copy_button.pack(side="left")
    save_button = (tk.Button if standalone else ttk.Button)(bar, text="Save report", command=save_report)
    save_button.pack(side="left", padx=6)
    if standalone:
        tk.Button(bar, text="Toggle theme", command=toggle_theme).pack(side="left")

    progress = ttk.Progressbar(root, mode="determinate", value=0)
    progress.pack(fill="x", padx=10, pady=(3, 0))
    result_frame = ttk.Frame(root)
    result_frame.pack(fill="both", expand=True, padx=10, pady=(6, 10))
    box = tk.Text(result_frame, font=("Segoe UI", 10), wrap="word", spacing1=1, spacing3=1)
    scroll = ttk.Scrollbar(result_frame, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    box.pack(side="left", fill="both", expand=True)

    box.tag_config("ok", foreground="#1a7f37")
    box.tag_config("bad", foreground="#c62828")
    box.tag_config("warn", foreground="#b26a00")
    box.tag_config("info", foreground="#666666")
    box.tag_config("section", font=("Segoe UI", 11, "bold"), foreground="#333333")
    box.tag_config("score_green", font=("Segoe UI", 12, "bold"),
                   foreground="#1a7f37")
    box.tag_config("score_yellow", font=("Segoe UI", 12, "bold"),
                   foreground="#b26a00")
    box.tag_config("score_red", font=("Segoe UI", 12, "bold"),
                   foreground="#c62828")
    box.tag_config("score_gray", font=("Segoe UI", 12, "bold"),
                   foreground="#666666")
    box.tag_config("title", font=("Segoe UI", 11, "bold"))
    box.config(state="disabled")

    entry.focus()
    root.after(100, poll_results)
    if standalone:
        root.mainloop()
    set_url.is_busy = lambda: state["busy"]
    set_url.set_theme = set_theme
    set_url.set_language = set_language
    return set_url


# ───────────────────────── main ─────────────────────────
if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv))
    build_gui()