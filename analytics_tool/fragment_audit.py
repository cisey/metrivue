"""Bounded, static same-document checks. Retain counts and link ordinals only."""
from collections import Counter
from typing import NamedTuple
import re
from urllib.parse import quote, unquote, urlsplit

MAX_LINKS = 2000
MAX_TARGETS = 4000
MAX_LENGTH = 4096
MAX_HINTS = 8
_BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")


class Summary(NamedTuple):
    matched: int = 0
    missing: int = 0
    ambiguous: int = 0
    empty: int = 0
    top: int = 0
    text: int = 0
    other: int = 0
    unknown: int = 0
    duplicates: int = 0
    dynamic: bool = False
    limited: bool = False
    missing_links: tuple = ()
    ambiguous_links: tuple = ()


def _resolve(base, reference):
    """Never send the fragment into a URL parser cache. Preserve empty queries."""
    if (len(reference) > MAX_LENGTH or not reference.isprintable() or "\\" in reference
            or _BAD_PERCENT.search(reference) or reference.startswith("///")):
        raise ValueError
    if not reference:
        return base
    # urljoin can collapse empty path segments, drop a trailing semicolon
    # or inherit a query when the reference explicitly contains an empty one.
    part = urlsplit(reference)
    if part.scheme and not re.match(r"(?i)^https?://[^/]", reference):
        raise ValueError
    if reference.startswith("//") and not part.netloc:
        raise ValueError
    parent = urlsplit(base)
    scheme = part.scheme or parent.scheme
    authority = part.netloc or parent.netloc
    path = part.path
    if not part.netloc:
        if not path:
            path = parent.path
        elif not path.startswith("/"):
            path = parent.path.rpartition("/")[0] + "/" + path

    # Only whole dot segments shorten a path. Never decode separators or queries.
    segments = (path or "/").split("/")[1:]
    resolved = []
    for i, segment in enumerate(segments):
        dots = re.sub("(?i)%2e", ".", segment)
        if dots not in (".", ".."):
            resolved.append(segment)
            continue
        if dots == ".." and resolved:
            resolved.pop()
        if i == len(segments) - 1:
            resolved.append("")
    query = "?" + part.query if "?" in reference else ""
    return scheme + "://" + authority + "/" + "/".join(resolved) + query


def _document(url):
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
            or not parts.netloc.isascii() or any(c.isspace() for c in parts.netloc)
            or "%" in parts.netloc or parts.netloc.endswith(":")):
        raise ValueError
    port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
    return (parts.scheme, parts.hostname, port, quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~[]|"),
            "?" in url, quote(parts.query, safe="/?%:@!$&()*+,;=-._~[]^`|{}"))


def _classify(href, base, document, targets, dynamic):
    ref, _, fragment = href.partition("#")
    try:
        if not base or len(href) > MAX_LENGTH or not href.isprintable():
            return "unknown"
        if _document(_resolve(base, ref)) != document:
            return "other"
        if not fragment:
            return "empty"
        if ":~:" in fragment:
            return "text" if ":~:text=" in fragment else "unknown"
        if _BAD_PERCENT.search(fragment):
            return "unknown"
        # HTML tries the serialized fragment first, then a single UTF-8 decode.
        literal = quote(fragment, safe="/?%:@!$&'()*+,;=-._~#[]^|{}\\")
        decoded = unquote(literal, errors="strict")
        if not decoded.isprintable():
            return "unknown"
        hits = targets[literal] or targets[decoded]
        if hits:
            return "matched" if hits == 1 else "ambiguous"
        if decoded.isascii() and decoded.lower() == "top":
            return "top"
        if dynamic or decoded.startswith(("/", "!", "~")):
            return "unknown"
        return "missing"
    except (ValueError, UnicodeError):
        return "unknown"


def collect(final_url, tags):
    """Only called on the complete TrackingPage parse, never on the link export."""
    try:
        final = _resolve("", final_url.partition("#")[0])
        document = _document(final)
    except (ValueError, UnicodeError):
        return None
    base = final
    has_base = dynamic = False
    links, targets = [], Counter()
    target_count = 0
    for tag, attrs, _, _ in tags:
        if tag == "base" and "href" in attrs and not has_base:
            has_base = True
            try:
                base = _resolve(final, attrs["href"].strip().partition("#")[0])
                _document(base)
            except (ValueError, UnicodeError):
                base = None
        if tag == "script" and attrs.get("type", "").lower() not in ("application/ld+json", "application/json"):
            dynamic = True
        if (tag in ("noscript", "iframe") or any(key.startswith("on") for key in attrs)
                or any(key in attrs for key in ("data-toggle", "data-bs-toggle", "data-target", "data-bs-target"))):
            dynamic = True
        # A single <a id=x name=x> is one destination, not two.
        for name in {attrs.get("id"), attrs.get("name") if tag == "a" else None}:
            if name:
                target_count += 1
                if target_count > MAX_TARGETS or len(name) > MAX_LENGTH:
                    return Summary(limited=True)
                targets[name] += 1
        href = attrs.get("href", "")
        if tag in ("a", "area") and "#" in href:
            if len(links) >= MAX_LINKS or len(href) > MAX_LENGTH:
                return Summary(limited=True)
            links.append(href.strip())
    counts = Counter()
    hints = {"missing": [], "ambiguous": []}
    for index, href in enumerate(links, 1):
        kind = _classify(href, base, document, targets, dynamic)
        counts[kind] += 1
        if kind in hints and len(hints[kind]) < MAX_HINTS:
            hints[kind].append(index)
    return Summary(**counts, dynamic=dynamic, duplicates=sum(n > 1 for n in targets.values()),
                   missing_links=tuple(hints["missing"]), ambiguous_links=tuple(hints["ambiguous"]))


def _valid(s):
    if type(s) is not Summary or type(s.dynamic) is not bool or type(s.limited) is not bool:
        return False
    if s.limited:
        return s == Summary(limited=True)
    counts = (s.matched, s.missing, s.ambiguous, s.empty, s.top, s.text, s.other, s.unknown)
    if (any(type(n) is not int or n < 0 for n in counts) or sum(counts) > MAX_LINKS
            or type(s.duplicates) is not int or not 0 <= s.duplicates <= MAX_TARGETS // 2
            or (s.dynamic and s.missing)):
        return False
    for indices, total in ((s.missing_links, s.missing), (s.ambiguous_links, s.ambiguous)):
        if (type(indices) is not tuple or len(indices) != min(total, MAX_HINTS)
                or any(type(n) is not int or not 1 <= n <= sum(counts) for n in indices)
                or tuple(sorted(set(indices))) != indices):
            return False
    return not set(s.missing_links).intersection(s.ambiguous_links)


def loaded(row, selected):
    from .noindex_policy import inspect
    evidence = inspect(row, selected)
    summary = row.get("fragments") if isinstance(row, dict) else None
    if (evidence.scope not in ("direct", "redirect") or not _valid(summary)
            or row.get("html_checked") is not True or row.get("html_complete") is not True):
        summary = None
    return evidence.utc, evidence.scope == "redirect", summary


def title(language):
    return "Page anchors" if language == "en" else "Sayfa içi hedefler"


def describe(snapshot, sample, number, language):
    def t(tr, en):
        return en if language == "en" else tr

    utc, redirected, s = snapshot
    label = t("TEMSİLİ", "SAMPLE") if sample else t("Yüklü tarama", "Loaded audit")
    lines = [label + " · " + t("Satır", "Row") + f" {number} · UTC {utc or '—'}",
             t("Yönlendirme sonrası son belge", "Final document after redirect") if redirected else ""]
    if s is None:
        lines.append(t("Bilinmiyor. Bu gözlemde tam statik HTML ve geçerli hedef özeti birlikte yok.",
                       "Unknown. This observation lacks complete static HTML or valid anchor evidence."))
    elif s.limited:
        lines.append(t("Kanıt sınırı aşıldı. Sonuç bilinmiyor.", "Evidence limit exceeded. Result unknown."))
    else:
        def hint(indices):
            return "   № " + ", ".join(map(str, indices)) if indices else ""

        lines.extend([
            t("Statik belgede eşleşen", "Matched in static HTML") + f"   {s.matched}",
            t("Hedef bulunamadı", "Target not found") + f"   {s.missing}" + hint(s.missing_links),
            t("Birden çok hedef", "Multiple targets") + f"   {s.ambiguous}" + hint(s.ambiguous_links),
            t("Yinelenen hedef adı sayısı", "Repeated target names") + f"   {s.duplicates}",
            t("Boş # / sayfa başı", "Empty # / top fallback") + f"   {s.empty} / {s.top}",
            t("Metin parçası / başka belge", "Text fragment / other document") + f"   {s.text} / {s.other}",
            t("Belirsiz", "Unknown") + f"   {s.unknown}", "",
            t("№, kaynakta # içeren a ve area bağlantılarının sırasıdır. İlk 8 örnek gösterilir. "
              "Hedef id veya a name yazımını, harf büyüklüğünü ve tekrarları kontrol edin.",
              "№ counts a and area links containing # in source order. First 8 examples per issue. "
              "Review id or a name spelling, case and duplicates.")])
        if s.dynamic:
            lines.append(t("Dinamik içerik olası. Eşleşmeyen hedefler belirsiz sayıldı.",
                           "Possible dynamic content. Unmatched targets count as unknown."))
    lines.extend(["", t("Sınırlar · 2.000 bağlantı, 4.000 hedef, değer başına 4.096 karakter. "
                        "JavaScript, metin hedefleri ve diğer belgeler incelenmez. SEO etkisi bilinmez.",
                        "Limits · 2,000 links, 4,000 targets, 4,096 characters per value. "
                        "JavaScript, text targets and other documents are not checked. SEO impact is unknown.")])
    return "\n".join(lines)
