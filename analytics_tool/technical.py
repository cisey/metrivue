"""Bounded, cancellable, same-host static technical SEO crawl (stdlib only)."""
from collections import deque
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit, urljoin, urldefrag
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

from SiteHealth import Page, indexing_signals, validate_http_url, _header_values, encode_http_url

from . import fragment_audit, language_audit

UA = "Metrivue"
MAX_BYTES = 4 * 1024 * 1024
MAX_EVIDENCE_LINKS = 2000
MAX_HTTP_EVIDENCE = 200
MAX_JSONLD_BLOCKS = 20
MAX_JSONLD_BYTES = 131072
MAX_JSONLD_NODES = 2000
MAX_JSONLD_DEPTH = 8
MAX_JSONLD_TYPES = 50
MAX_OG_TAGS = 20
CORE_OG_KEYS = ("og:title", "og:description", "og:image", "og:url")
MAX_META_REFRESH = 5
REDIRECTS = {301, 302, 303, 307, 308}
NOTICE = ("Yalnız seçili host; dış bağlantılar ve JavaScript taranmaz. robots.txt tarayıcı kuralları "
          "standart kütüphane ile yaklaşık değerlendirilir; Google indeks kararı değildir. "
          "İstek sınırı, ağ hatası veya robots engeli kırık bağlantı anlamına gelmez.")


# Google distinguishes bare noindex/none from the value of max-image-preview.
# A header may additionally prefix a rule with a crawler token. Do not treat
# arbitrary parameter values or malformed words as evidence of index blocking.
_ROBOTS_PARAMETER = frozenset(("max-image-preview", "max-snippet", "max-video-preview", "unavailable_after"))
_ROBOTS_WORD = re.compile(r"\b(?:noindex|none)\b", re.I | re.ASCII)
_ROBOTS_BLOCK = re.compile(r"^(noindex|none)(?=$|\s)", re.I | re.ASCII)


def robots_directives(value, *, header=False):
    """Return observed bare blocking tokens and whether related text is ambiguous."""
    tokens, ambiguous = set(), False
    for part in value.split(","):
        part = part.strip()
        name, sep, rest = part.partition(":")
        name = name.strip().lower()
        if header and sep and name not in _ROBOTS_PARAMETER and re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            part = rest.strip()
            name, sep, rest = part.partition(":")
            name = name.strip().lower()
        if sep and name in _ROBOTS_PARAMETER:
            if name == "max-image-preview" and rest.strip().lower() in ("none", "standard", "large"):
                continue
            if _ROBOTS_WORD.search(rest):
                ambiguous = True
            continue
        match = _ROBOTS_BLOCK.match(part)
        if match:
            tokens.add(match[1].lower())
        elif _ROBOTS_WORD.search(part):
            ambiguous = True
    return tuple(sorted(tokens)), ambiguous


def scoped(base, candidate):
    try:
        candidate = urldefrag(candidate)[0]
        validate_http_url(candidate)
        a, b = urlsplit(base), urlsplit(candidate)
        if a.hostname.lower() != b.hostname.lower():
            return None
        if a.port != b.port and (a.port is not None or b.port is not None):
            return None
        return candidate
    except (ValueError, AttributeError, TypeError):
        return None


def resolve(base, href):
    try:
        return urldefrag(urljoin(base, href))[0]
    except (ValueError, TypeError):
        return ""


def same_request_url(left, right):
    # Empty origin path and "/" have the same HTTP request target. Do not
    # equate other trailing slashes, query strings, or different schemes.
    try:
        return encode_http_url(left) == encode_http_url(right)
    except (ValueError, TypeError):
        return False


def exact_http_url(url):
    """Preserve scheme, port, case-sensitive path, and full query (incl. ?m=1)."""
    if not isinstance(url, str):
        return None
    try:
        cleaned = urldefrag(url.strip())[0]
        validate_http_url(cleaned)
        parts = urlsplit(cleaned)
        host = parts.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        netloc = f"{host}:{parts.port}" if parts.port is not None else host
        path = parts.path or "/"
        return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))
    except (ValueError, AttributeError, TypeError):
        return None


def safe_base_url(final_url, tags):
    """Resolve first non-empty <base href> safely; fall back to final_url."""
    for tag, attrs, _, _ in tags:
        if tag != "base":
            continue
        raw_href = (attrs.get("href") or "").strip()
        if not raw_href:
            continue
        candidate = resolve(final_url, raw_href)
        try:
            validate_http_url(candidate)
            return candidate
        except (ValueError, TypeError):
            return final_url
    return final_url


def _srcset_urls(raw):
    """Linear WHATWG-style srcset candidate URL parser preserving internal commas."""
    if not isinstance(raw, str) or not raw.strip():
        return []
    urls = []
    n = len(raw)
    pos = 0
    while pos < n:
        while pos < n and raw[pos] in " \t\n\r\f,":
            pos += 1
        if pos >= n:
            break
        start = pos
        while pos < n and raw[pos] not in " \t\n\r\f":
            pos += 1
        token = raw[start:pos]
        if token.endswith(","):
            candidate = token.rstrip(",")
            if candidate:
                urls.append(candidate)
            continue
        urls.append(token)
        paren_depth = 0
        while pos < n:
            ch = raw[pos]
            pos += 1
            if ch == "(":
                paren_depth += 1
            elif ch == ")" and paren_depth:
                paren_depth -= 1
            elif ch == "," and paren_depth == 0:
                break
    return urls


def _sanitize_short(text, limit=240):
    collapsed = re.sub(r"[\r\n\t]+", " ", str(text))
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    return cleaned[:limit]


def _extract_jsonld(blocks, overflow_count):
    valid = 0
    invalid = 0
    truncated = overflow_count
    types = set()
    for text, oversized in blocks:
        if oversized:
            truncated += 1
            continue
        stripped = text.strip()
        if not stripped:
            invalid += 1
            continue
        try:
            parsed = json.loads(stripped)
        except (ValueError, RecursionError):
            invalid += 1
            continue
        if not (isinstance(parsed, dict) or (isinstance(parsed, list) and any(isinstance(item, dict) for item in parsed))):
            invalid += 1
            continue
        stack = [(parsed, 0)]
        visited = 0
        hit_limit = False
        while stack:
            node, depth = stack.pop()
            visited += 1
            if visited > MAX_JSONLD_NODES or depth > MAX_JSONLD_DEPTH:
                hit_limit = True
                break
            if isinstance(node, dict):
                raw_type = node.get("@type")
                if isinstance(raw_type, str):
                    cleaned = _sanitize_short(raw_type, 80)
                    if cleaned and cleaned not in types:
                        if len(types) < MAX_JSONLD_TYPES:
                            types.add(cleaned)
                        else:
                            hit_limit = True
                elif isinstance(raw_type, list):
                    for item in raw_type:
                        if isinstance(item, str):
                            cleaned = _sanitize_short(item, 80)
                            if cleaned and cleaned not in types:
                                if len(types) < MAX_JSONLD_TYPES:
                                    types.add(cleaned)
                                else:
                                    hit_limit = True
                for val in node.values():
                    if isinstance(val, (dict, list)):
                        stack.append((val, depth + 1))
            elif isinstance(node, list):
                for item in node:
                    if isinstance(item, (dict, list)):
                        stack.append((item, depth + 1))
        if hit_limit:
            truncated += 1
        else:
            valid += 1
    return {
        "valid": valid,
        "invalid": invalid,
        "truncated": truncated,
        "types": sorted(types)[:MAX_JSONLD_TYPES],
    }


def _extract_open_graph(tags):
    core = {}
    extra = {}
    truncated = False
    for tag, attrs, _, _ in tags:
        if tag != "meta":
            continue
        prop = (attrs.get("property") or "").strip().lower()
        if not prop.startswith("og:") or len(prop) > 64:
            continue
        val = _sanitize_short(attrs.get("content", ""), 240)
        if prop in CORE_OG_KEYS:
            if prop not in core or (not core[prop] and val):
                core[prop] = val
            continue
        if prop in extra:
            if not extra[prop] and val:
                extra[prop] = val
            continue
        if len(extra) >= MAX_OG_TAGS:
            truncated = True
            continue
        extra[prop] = val
    return {**core, **extra}, truncated


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url):
    req = urllib.request.Request(encode_http_url(url), headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    try:
        response = urllib.request.build_opener(NoRedirect()).open(req, timeout=12)
    except urllib.error.HTTPError as exc:
        response = exc
    with response as r:
        status, headers = r.getcode(), r.headers
        raw = r.read(MAX_BYTES + 1) if 200 <= status < 300 else b""
    if len(raw) > MAX_BYTES:
        raise ValueError("Yanıt boyut sınırı")
    if "gzip" in headers.get("Content-Encoding", "").lower() or raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Açılmış yanıt boyut sınırı")
    return status, headers, raw


class TrackingPage(Page):
    """Collect heading text during the existing parse, including inline elements."""
    def __init__(self):
        super().__init__()
        self.headings = []
        self.in_heading = False
        self.complete = False
        self.ambiguous_attributes = False
        # Ranges into the existing tag list, exclusively for fragment evidence.
        self._fallback_start = None
        self._fallback_ranges = []
        self.template_depth = 0
        self._template_raw = None
        self._rcdata = None
        self._content_hasher = hashlib.sha256()
        self._content_tokens = 0
        self._in_jsonld = False
        self._jsonld_buf = []
        self._jsonld_bytes = 0
        self._jsonld_oversized = False
        self._jsonld_discard = False
        self._jsonld_blocks = []
        self._jsonld_overflow = 0

    def handle_starttag(self, tag, attrs):
        if self.template_depth:
            if self._template_raw:
                return
            if tag == "template":
                self.template_depth += 1
                return
            if tag in ("title", "textarea"):
                self._template_raw = tag
            return
        if self._rcdata:
            raw = self.get_starttag_text()
            if raw:
                self.handle_data(raw)
            return
        if tag == "template":
            self.template_depth += 1
            return
        names = [key for key, _ in attrs if key in ("href", "id", "name")]
        if self._fallback_start is None and len(names) != len(set(names)):
            self.ambiguous_attributes = True
        super().handle_starttag(tag, attrs)
        if tag == "noscript":
            if self._fallback_start is not None or (self.get_starttag_text() or "").endswith("/>"):
                self.ambiguous_attributes = True
            self._fallback_start = len(self.tags)
        if tag == "textarea" or (tag == "title" and not self._svg_depth):
            self._rcdata = tag
        if tag == "h1" and not self._skip:
            self.headings.append([])
            self.in_heading = True
        if tag == "script" and not self._in_jsonld:
            a = {k.lower(): (v or "") for k, v in attrs}
            if a.get("type", "").split(";", 1)[0].strip().lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buf = []
                self._jsonld_bytes = 0
                if len(self._jsonld_blocks) >= MAX_JSONLD_BLOCKS:
                    self._jsonld_overflow += 1
                    self._jsonld_oversized = True
                    self._jsonld_discard = True
                else:
                    self._jsonld_oversized = False
                    self._jsonld_discard = False

    def handle_data(self, data):
        if self.template_depth:
            return
        if self._in_jsonld and not self._jsonld_oversized:
            encoded_len = len(data.encode("utf-8", "replace"))
            if self._jsonld_bytes + encoded_len > MAX_JSONLD_BYTES:
                self._jsonld_oversized = True
                self._jsonld_buf = []
            else:
                self._jsonld_buf.append(data)
                self._jsonld_bytes += encoded_len
        super().handle_data(data)
        if self.in_heading and not self._skip:
            self.headings[-1].append(data)
        if not self._skip and not self._in_title and not self.in_head:
            for token in data.casefold().split():
                if self._content_tokens:
                    self._content_hasher.update(b" ")
                self._content_hasher.update(token.encode("utf-8"))
                self._content_tokens += 1

    def handle_endtag(self, tag):
        if self.template_depth:
            if self._template_raw:
                if tag == self._template_raw:
                    self._template_raw = None
                return
            if tag == "template":
                self.template_depth -= 1
            return
        if self._rcdata:
            if tag != self._rcdata:
                self.handle_data("</" + tag + ">")
                return
            self._rcdata = None
        if tag == "noscript":
            if self._fallback_start is None or len(self._fallback_ranges) >= MAX_EVIDENCE_LINKS:
                self.ambiguous_attributes = True
            else:
                self._fallback_ranges.append((self._fallback_start, len(self.tags)))
            self._fallback_start = None
        if tag == "script" and self._in_jsonld:
            if not self._jsonld_discard:
                self._jsonld_blocks.append(("".join(self._jsonld_buf), self._jsonld_oversized))
            self._in_jsonld = False
            self._jsonld_discard = False
            self._jsonld_buf = []
        super().handle_endtag(tag)
        if tag == "h1" and not self._skip:
            self.in_heading = False
        if tag in ("body", "html") and not self._skip:
            self.complete = True

    def fragment_tags(self):
        # Keep the noscript element itself but exclude fallback links, bases and targets.
        start = 0
        for first, end in self._fallback_ranges:
            for i in range(start, first):
                yield self.tags[i]
            start = end
        for i in range(start, len(self.tags)):
            yield self.tags[i]

    def is_complete(self):
        return bool(self.tags) and self.complete and not (
            self.in_heading or self._in_title or self.template_depth or self._rcdata or self._in_jsonld
        )

    def content_hash(self):
        return self._content_hasher.hexdigest() if self._content_tokens > 0 else ""


class Crawl:
    def __init__(self, base, budget=100, delay=0.5, stop=None, transport=request, on_request=None, pause=None):
        validate_http_url(base)
        if not 1 <= budget or delay < 0:
            raise ValueError("İstek sınırı veya bekleme geçersiz")
        self.base, self.budget, self.delay = base, budget, delay
        self.stop = stop or threading.Event()
        self.pause = pause
        self.transport = transport
        self.on_request = on_request
        self.calls = 0
        self.budget_limited = False
        self.cache = {}
        self.robots = {}
        self._robots_interruptions = {}
        self.sitemap_evidence = None

    def wait_if_paused(self):
        if self.stop.is_set():
            return False
        if self.pause is None:
            return True
        while self.pause.is_set() and not self.stop.is_set():
            self.stop.wait(0.05)
        return not self.stop.is_set()

    def _delay_wait(self):
        remaining = self.delay
        while remaining > 0:
            if not self.wait_if_paused():
                return False
            step = min(remaining, 0.05) if self.pause is not None else remaining
            started = time.monotonic()
            if self.stop.wait(step):
                return False
            remaining -= max(0.0, time.monotonic() - started)
        return True

    def raw(self, url):
        if not self.wait_if_paused():
            return None, {}, b"", "İptal"
        if url in self.cache:
            return self.cache[url]
        if self.calls >= self.budget:
            self.budget_limited = True
            return None, {}, b"", "İstek sınırı"
        if self.calls and not self._delay_wait():
            return None, {}, b"", "İptal"
        if not self.wait_if_paused():
            return None, {}, b"", "İptal"
        self.calls += 1
        if self.on_request is not None:
            self.on_request(self.calls)
        try:
            status, headers, body = self.transport(url)
            result = status, headers, body, ""
        except Exception as exc:
            result = None, {}, b"", "Alınamadı (" + type(exc).__name__ + ")"
        self.cache[url] = result
        return result

    def follow(self, url, respect_robots=True):
        chain, visited = [], set()
        for _ in range(11):
            if not scoped(self.base, url):
                return None, {}, b"", chain, "Kapsam dışı yönlendirme"
            if url in visited:
                return None, {}, b"", chain, "Yönlendirme döngüsü"
            visited.add(url)
            if respect_robots and not self.allowed(url):
                parsed = urlsplit(url)
                origin = parsed.scheme + "://" + parsed.netloc
                return None, {}, b"", chain, self._robots_interruptions.get(
                    origin, "robots.txt engeli veya okunamadı",
                )
            status, headers, body, error = self.raw(url)
            chain.append((url, status))
            if error or status not in REDIRECTS:
                return status, headers, body, chain, error
            location = headers.get("Location")
            if not location:
                return status, headers, body, chain, "Location eksik"
            url = resolve(url, location)
        return None, {}, b"", chain, "Yönlendirme sınırı"

    def rules(self, url):
        p = urlsplit(url)
        origin = p.scheme + "://" + p.netloc
        if origin not in self.robots:
            status, _, body, _, error = self.follow(origin + "/robots.txt", False)
            if error in ("İptal", "İstek sınırı"):
                self._robots_interruptions[origin] = error
            parser = None
            if not error and status in (200, 404, 410):
                parser = RobotFileParser()
                parser.parse(body.decode("utf-8", "replace").splitlines() if status == 200 else [])
            self.robots[origin] = parser, body if status == 200 and not error else b""
        return self.robots[origin]

    def allowed(self, url):
        parser, _ = self.rules(url)
        return parser is not None and parser.can_fetch(UA, url)

    def discover(self):
        """Read sitemap declarations and nested indexes, not arbitrary external URLs."""
        start = scoped(self.base, self.base)
        p = urlsplit(start)
        parser, robots = self.rules(start)
        origin = p.scheme + "://" + p.netloc
        declared = [line.split(":", 1)[1].strip() for line in robots.decode("utf-8", "replace").splitlines()
                    if line.lower().startswith("sitemap:")]
        pending = deque(declared or [origin + "/sitemap.xml"])
        urls, visited, notes = dict.fromkeys([start]), set(), []
        excluded = 0
        actual_urls, read_urlsets = set(), 0
        while pending and not self.stop.is_set():
            url = scoped(self.base, pending.popleft())
            if not url:
                notes.append("Kapsam dışı sitemap atlandı")
                continue
            if url in visited:
                continue
            if self.calls >= self.budget:
                notes.append("İstek sınırı; keşif eksik")
                break
            visited.add(url)
            status, _, body, _, error = self.follow(url)
            if status != 200 or error:
                notes.append(f"Sitemap okunamadı: {url} ({error or status})")
                continue
            try:
                # Reject DTD and entities, including common UTF-16/32 encodings.
                if re.search(br"<!\s*(?:DOCTYPE|ENTITY)", body.replace(b"\x00", b""), re.I):
                    raise ValueError("DTD")
                root = ET.fromstring(body)
                kind = root.tag.rsplit("}", 1)[-1]
                if kind not in ("sitemapindex", "urlset"):
                    raise ValueError("Sitemap türü")
                if kind == "urlset":
                    read_urlsets += 1
                for node in root:
                    if node.tag.rsplit("}", 1)[-1] != ("sitemap" if kind == "sitemapindex" else "url"):
                        continue
                    loc = next((n.text for n in node if n.tag.rsplit("}", 1)[-1] == "loc"), None)
                    target = scoped(self.base, (loc or "").strip())
                    if not target:
                        excluded += 1
                    else:
                        if kind == "sitemapindex":
                            pending.append(target)
                        else:
                            urls[target] = None
                            if target == (loc or "").strip():
                                actual_urls.add(target)
                            else:
                                excluded += 1
            except (ET.ParseError, ValueError):
                notes.append(f"XML okunamadı: {url}")
        if excluded:
            notes.append(f"Kapsam dışı sitemap veya URL atlandı: {excluded}")
        if self.stop.is_set():
            notes.append("İptal; keşif eksik")
        self.sitemap_evidence = dict(base=self.base, urls=tuple(sorted(actual_urls)),
                                     read_urlsets=read_urlsets,
                                     complete=bool(parser is not None and read_urlsets and not notes and not pending),
                                     discovered_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     notes=tuple(notes), declared=bool(declared))
        return list(urls), notes

    def audit(self, url, check_links=True):
        status, headers, body, chain, error = self.follow(url)
        issues, links = [], []
        html_checked = False
        evidence = {}
        def add(level, message):
            issues.append((level, message))
        if error:
            add(2 if "döngüsü" in error else 1, error)
        if status in (404, 410) or status is not None and status >= 500:
            add(3, f"HTTP {status}")
        elif status is not None and not 200 <= status < 300:
            add(1, f"HTTP {status}: doğrulanamadı")
        redirects = sum(code in REDIRECTS for _, code in chain)
        if redirects:
            add(2 if redirects > 1 else 1, f"{redirects} yönlendirme")
        x_robots = tuple(_header_values(headers, "X-Robots-Tag"))
        if status is not None and 200 <= status < 300 and not error:
            evidence["x_robots"] = x_robots
        if any(robots_directives(val, header=True)[0] for val in x_robots):
            add(2, "X-Robots-Tag noindex sinyali (aracı kapsamı kontrol edilmeli)")
        content_type = headers.get("Content-Type", "").lower()
        if status == 200 and not error and ("html" in content_type or not content_type and b"<html" in body[:1024].lower()):
            charset = headers.get_content_charset() if hasattr(headers, "get_content_charset") else None
            try:
                html = body.decode(charset or "utf-8", "replace")
            except LookupError:
                html = body.decode("utf-8", "replace")
            page = Page()
            page.feed(html)
            page.close()
            diff = TrackingPage()
            diff.feed(html)
            diff.close()
            # The parser can find issues without a closing document marker.
            html_checked = bool(page.tags)
            # Require a document boundary before interpreting absent values as empty.
            evidence["html_complete"] = diff.is_complete()
            signals = indexing_signals(page, headers)
            final = chain[-1][0]
            if evidence["html_complete"]:
                # Multi-URL only. Monitor uses check_links=False and keeps its existing record.
                if (check_links and diff._fallback_start is None and not diff.ambiguous_attributes
                        and "\ufffd" not in html
                        and "\x00" not in html and "text/html" == content_type.partition(";")[0].strip()):
                    evidence["fragments"] = fragment_audit.collect(final, diff.fragment_tags())
                diff_signals = indexing_signals(diff, headers)
                descriptions = [attrs.get("content", "").strip() for tag, attrs, _, _ in diff.tags
                                if tag == "meta" and attrs.get("name", "").lower() == "description"]
                link_base = safe_base_url(final, diff.tags)
                internal_seen = {}
                internal_truncated = False
                http_seen = {}
                http_truncated = False
                for tag, attrs, _, _ in diff.tags:
                    if tag != "a":
                        continue
                    href = (attrs.get("href") or "").strip()
                    if not href or href.startswith("#"):
                        continue
                    exact = exact_http_url(resolve(link_base, href))
                    if not exact:
                        continue
                    if scoped(self.base, exact):
                        if exact not in internal_seen:
                            if len(internal_seen) < MAX_EVIDENCE_LINKS:
                                internal_seen[exact] = None
                            else:
                                internal_truncated = True
                    if urlsplit(exact).scheme == "http":
                        if exact not in http_seen:
                            if len(http_seen) < MAX_HTTP_EVIDENCE:
                                http_seen[exact] = None
                            else:
                                http_truncated = True
                mixed_seen = {}
                mixed_truncated = False
                if urlsplit(final).scheme.lower() == "https":
                    for tag, attrs, _, _ in diff.tags:
                        candidates = []
                        if tag in ("script", "iframe", "embed", "audio"):
                            candidates = [attrs.get("src", "")]
                        elif tag == "object":
                            candidates = [attrs.get("data", "")]
                        elif tag == "link":
                            rels = set((attrs.get("rel") or "").lower().split())
                            if rels & {"stylesheet", "preload", "modulepreload"}:
                                candidates = [attrs.get("href", "")]
                        elif tag == "img":
                            candidates = [attrs.get("src", "")] + _srcset_urls(attrs.get("srcset", ""))
                        elif tag == "video":
                            candidates = [attrs.get("src", ""), attrs.get("poster", "")]
                        elif tag == "source":
                            candidates = [attrs.get("src", "")] + _srcset_urls(attrs.get("srcset", ""))
                        for raw_val in candidates:
                            raw_val = (raw_val or "").strip()
                            if not raw_val:
                                continue
                            exact = exact_http_url(resolve(link_base, raw_val))
                            if exact and urlsplit(exact).scheme == "http":
                                pair = (tag, exact)
                                if pair not in mixed_seen:
                                    if len(mixed_seen) < MAX_HTTP_EVIDENCE:
                                        mixed_seen[pair] = None
                                    else:
                                        mixed_truncated = True
                all_refresh = [
                    _sanitize_short(attrs.get("content", ""), 240)
                    for tag, attrs, _, _ in diff.tags
                    if tag == "meta" and attrs.get("http-equiv", "").strip().lower() == "refresh"
                ]
                meta_refresh = all_refresh[:MAX_META_REFRESH]
                meta_refresh_truncated = len(all_refresh) > MAX_META_REFRESH
                og_tags, og_truncated = _extract_open_graph(diff.tags)
                lang_evidence = language_audit.collect_html_evidence(diff.tags)
                evidence.update(
                    robots=diff_signals["robots"],
                    canonical=diff_signals["canonical"],
                    title=diff.title.strip(),
                    description=descriptions,
                    h1=["".join(parts).strip() for parts in diff.headings],
                    words=diff.words,
                    link_base=link_base,
                    content_hash=diff.content_hash(),
                    internal_links=list(internal_seen),
                    internal_links_truncated=internal_truncated,
                    http_links=list(http_seen),
                    http_links_truncated=http_truncated,
                    mixed_subresources=[[t, u] for t, u in mixed_seen],
                    mixed_subresources_truncated=mixed_truncated,
                    meta_refresh=meta_refresh,
                    meta_refresh_truncated=meta_refresh_truncated,
                    jsonld=_extract_jsonld(diff._jsonld_blocks, diff._jsonld_overflow),
                    open_graph=og_tags,
                    open_graph_truncated=og_truncated,
                    open_graph_core_checked=True,
                    **lang_evidence,
                )
            if any(robots_directives(val.partition(":")[2])[0] for val in signals["robots"]):
                add(3, "Meta noindex sinyali")
            if not page.title.strip():
                add(2, "Title eksik")
            if not any(t == "meta" and a.get("name", "").lower() == "description" and a.get("content", "").strip()
                       for t, a, _, _ in page.tags):
                add(1, "Meta description eksik")
            if page.h1 != 1:
                add(1, f"H1 sayısı: {page.h1}")
            canonicals = signals["canonical"]
            if not canonicals or not all(canonicals):
                add(1, "Canonical eksik")
            elif len(canonicals) > 1:
                add(2, "Birden çok canonical")
            elif not same_request_url(resolve(final, canonicals[0]), final):
                add(1, "Canonical farklı URL: " + resolve(final, canonicals[0]))
            base_href = next((a["href"] for t, a, _, _ in page.tags if t == "base" and a.get("href")), "")
            link_base = resolve(final, base_href)
            targets = dict.fromkeys(target for t, a, _, _ in page.tags if t == "a" and a.get("href") and not a["href"].startswith("#")
                                    for target in [scoped(self.base, resolve(link_base, a["href"]))] if target)
            for target in targets if check_links else ():
                if self.stop.is_set() or self.calls >= self.budget and target not in self.cache:
                    if not self.stop.is_set():
                        self.budget_limited = True
                    links.append((target, None, "İptal/istek sınırı"))
                    continue
                code, _, _, path, reason = self.follow(target)
                if code in (404, 410):
                    add(3, f"Kırık bağlantı ({code}): {target}")
                links.append((target, code, reason or (" → ".join(str(c) for _, c in path))))
        elif status == 200 and not error:
            add(1, "HTML olmayan veya tipi bilinmeyen yanıt; SEO incelenmedi")
        return dict(url=url, status=status, chain=chain, issues=issues, links=links,
                    scanned=datetime.now(timezone.utc).isoformat(timespec="seconds"), error=error,
                    html_checked=html_checked, **evidence)


def priority(row, metrics):
    hits = metrics.get(row["url"], {})
    clicks = hits.get("clicks")
    earnings = hits.get("earnings")
    return (-max((level for level, _ in row["issues"]), default=0),
            clicks is None, -(clicks or 0), earnings is None, -(earnings or 0), row["url"])


def demo():
    from email.message import Message
    host = "https://pilot.example"
    header = Message()
    header["Content-Type"] = "text/html; charset=utf-8"
    data = {host + "/robots.txt": (200, {}, b"User-agent: *\nSitemap: https://pilot.example/sitemap.xml"),
            host + "/sitemap.xml": (200, {}, b"<urlset><url><loc>https://pilot.example/rehber</loc></url><url><loc>https://pilot.example/eski</loc></url></urlset>"),
            host + "/": (200, header, b'<html><title>Anasayfa</title><h1 id="start">Ana</h1><a href="#start"></a><a href="#missing"></a><a href="/yok">Yok</a></html>'),
            host + "/rehber": (200, header, b'<html><meta name="robots" content="noindex"><h1>Rehber</h1></html>'),
            host + "/eski": (301, {"Location": "/ara"}, b""),
            host + "/ara": (302, {"Location": "/rehber"}, b""),
            host + "/yok": (404, {}, b"")}
    crawler = Crawl(host + "/", delay=0, transport=data.__getitem__)
    urls, notes = crawler.discover()
    return sorted((crawler.audit(url) for url in urls), key=lambda row: priority(row, {})), notes, crawler.calls


def detail(row, tr=None):
    tr = tr or (lambda text: text)
    lang_base = language_audit.base_url_for_row(row)
    lang_info = language_audit.analyze_row(row, base_url=lang_base)
    return "\n".join([row["url"], "HTTP: " + str(row["status"] if row["status"] is not None else "Bilinmiyor"),
                      "Zincir: " + " → ".join(f"{url} ({code})" for url, code in row["chain"]),
                      *[f"{level} | {message}" for level, message in row["issues"]],
                      f"{tr('Dil / Viewport')}: " + language_audit.format_row(lang_info, tr),
                      f"Bağlantı sayısı: {len(row['links'])}; HTTP sonucu bilinmeyen: {sum(code is None for _, code, _ in row['links'])}",
                      *[f"Bağlantı: {url} | {code if code is not None else 'Bilinmiyor'} | {note}" for url, code, note in row["links"]]])


def demo_output():
    rows, notes, calls = demo()
    return "\n".join(["TEMSİLİ — ağ isteği yok", NOTICE, f"Temsili istek: {calls}", *notes,
                      *(detail(row) for row in rows)])
