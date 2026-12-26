"""Static HTML language/hreflang/viewport declarations (stdlib only, offline)."""
from collections.abc import Mapping
import re
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

from SiteHealth import validate_http_url

MAX_HTML_LANG = 10
MAX_HREFLANG = 50
MAX_VIEWPORT_META = 5
MAX_TAG_CHARS = 80
MAX_HREF_CHARS = 240

LANGUAGE_ADVISORY = (
    "Yalnız statik HTML dil etiketi ve viewport beyanı; dil etiketleri biçimsel kontrol edilir, "
    "gerçek mobil simülasyon, dil tespiti, kayıtlı kod veya dış URL doğrulaması yapılmaz. "
    "Eksik/doğrulanmamış veri bilinmiyor kalır."
)


def sanitize_line(text, limit=240):
    collapsed = re.sub(r"[\r\n\t]+", " ", str(text))
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    return cleaned[:limit]


def _clip_attr(value, limit):
    """Return (sanitized clipped value, overflowed). Overflow must stay visible."""
    if value is None:
        value = ""
    elif not isinstance(value, str):
        value = str(value)
    collapsed = re.sub(r"[\r\n\t]+", " ", value)
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    if len(cleaned) > limit:
        return cleaned[:limit], True
    return cleaned, False


def _clean_attr(value, limit):
    return _clip_attr(value, limit)[0]


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_chain(row):
    chain = row.get("chain")
    if not isinstance(chain, (list, tuple)) or not chain:
        return []
    out = []
    for item in chain:
        if not isinstance(item, (list, tuple)) or len(item) != 2 or not isinstance(item[0], str):
            return []
        url = exact_absolute_http_url(item[0])
        code = item[1]
        if url is None or (code is not None and not _is_int(code)):
            return []
        out.append((url, code))
    return out


def row_final_url(row):
    if not isinstance(row, Mapping):
        return None
    status = row.get("status")
    chain = _valid_chain(row)
    if chain and _is_int(status) and not row.get("error") and chain[-1][1] == status:
        return chain[-1][0]
    raw_final = row.get("final_url")
    if isinstance(raw_final, str):
        return exact_absolute_http_url(raw_final)
    return None


def base_url_for_row(row, final_url=None):
    """Use the same link_base/final URL resolution for detail and bulk reports."""
    if isinstance(row, Mapping):
        link_base = row.get("link_base")
        if isinstance(link_base, str) and link_base.strip():
            return link_base
    if final_url is None:
        final_url = row_final_url(row)
    if isinstance(final_url, str) and final_url.strip():
        return final_url
    return None


def exact_absolute_http_url(url):
    """Validate and normalize an absolute HTTP(S) URL without fetching it."""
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
    except (ValueError, TypeError, AttributeError):
        return None


def _resolve_target(base_url, href):
    if not isinstance(href, str) or not href.strip():
        return None
    raw = href.strip()
    try:
        base = base_url.strip() if isinstance(base_url, str) and base_url.strip() else None
        joined = urljoin(base, raw) if base else raw
    except (ValueError, TypeError):
        return None
    return exact_absolute_http_url(joined)


def _valid_lang_tag(tag):
    """BCP 47-like syntax check only; not an IANA registry lookup."""
    if not isinstance(tag, str):
        return False
    cleaned = tag.strip()
    if not cleaned or len(cleaned) > 64 or any(ch.isspace() for ch in cleaned):
        return False
    parts = cleaned.split("-")
    if any(not part or not re.fullmatch(r"[A-Za-z0-9]+", part) for part in parts):
        return False
    first = parts[0].lower()
    if first == "x":
        return len(parts) >= 2 and all(re.fullmatch(r"[A-Za-z0-9]{1,8}", part) for part in parts[1:])
    if first == "i":
        return len(parts) >= 2 and all(re.fullmatch(r"[A-Za-z0-9]{1,8}", part) for part in parts[1:])
    if not re.fullmatch(r"[A-Za-z]{2,3}|[A-Za-z]{4}|[A-Za-z]{5,8}", parts[0]):
        return False
    index = 1
    if index < len(parts) and re.fullmatch(r"[A-Za-z]{4}", parts[index]):
        index += 1
    if index < len(parts) and re.fullmatch(r"[A-Za-z]{2}|\d{3}", parts[index]):
        index += 1
    while index < len(parts):
        part = parts[index]
        if re.fullmatch(r"[A-Za-z0-9]{5,8}|\d[A-Za-z0-9]{3}", part):
            index += 1
            continue
        if len(part) == 1 and part.lower() != "x":
            index += 1
            if index >= len(parts) or not re.fullmatch(r"[A-Za-z0-9]{2,8}", parts[index]):
                return False
            while index < len(parts) and re.fullmatch(r"[A-Za-z0-9]{2,8}", parts[index]):
                index += 1
            continue
        if part.lower() == "x":
            return index + 1 < len(parts) and all(
                re.fullmatch(r"[A-Za-z0-9]{1,8}", tail) for tail in parts[index + 1:]
            )
        return False
    return True


def collect_html_evidence(tags):
    """Bounded declarations from one complete static HTML page; overflow is flagged."""
    html_lang = []
    html_lang_truncated = False
    hreflang = []
    hreflang_truncated = False
    viewport = []
    viewport_truncated = False
    for tag, attrs, _, _ in tags:
        if tag == "html":
            if len(html_lang) < MAX_HTML_LANG:
                value, overflow = _clip_attr(attrs.get("lang", ""), MAX_TAG_CHARS)
                html_lang.append(value)
                html_lang_truncated = html_lang_truncated or overflow
            else:
                html_lang_truncated = True
        elif tag == "link":
            rels = set((attrs.get("rel") or "").lower().split())
            if "alternate" in rels and "hreflang" in attrs:
                if len(hreflang) < MAX_HREFLANG:
                    tag_value, tag_overflow = _clip_attr(attrs.get("hreflang", ""), MAX_TAG_CHARS)
                    href_value, href_overflow = _clip_attr(attrs.get("href", ""), MAX_HREF_CHARS)
                    hreflang.append([tag_value, href_value])
                    hreflang_truncated = hreflang_truncated or tag_overflow or href_overflow
                else:
                    hreflang_truncated = True
        elif tag == "meta" and (attrs.get("name") or "").strip().lower() == "viewport":
            if len(viewport) < MAX_VIEWPORT_META:
                value, overflow = _clip_attr(attrs.get("content", ""), 240)
                viewport.append(value)
                viewport_truncated = viewport_truncated or overflow
            else:
                viewport_truncated = True
    return {
        "html_lang": html_lang,
        "html_lang_truncated": html_lang_truncated,
        "hreflang": hreflang,
        "hreflang_truncated": hreflang_truncated,
        "viewport": viewport,
        "viewport_truncated": viewport_truncated,
    }


def _verified_html(row):
    return (
        isinstance(row, Mapping)
        and row.get("status") == 200
        and not isinstance(row.get("status"), bool)
        and not row.get("error")
        and row.get("html_checked") is True
        and row.get("html_complete") is True
    )


def _unknown():
    return {
        "html_lang": {
            "status": "Bilinmiyor",
            "values": None,
            "invalid": None,
            "conflicting": None,
            "truncated": False,
        },
        "hreflang": {
            "status": "Bilinmiyor",
            "count": None,
            "declarations": None,
            "invalid": None,
            "invalid_hrefs": None,
            "missing_hrefs": None,
            "conflicts": None,
            "x_default": {"status": "Bilinmiyor", "hrefs": None},
            "truncated": False,
        },
        "viewport": {
            "status": "Bilinmiyor",
            "present": None,
            "width_device_width": None,
            "values": None,
            "truncated": False,
        },
    }


def _viewport_width_ok(content):
    for part in re.split(r"[,;]", content or ""):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        if key.strip().lower() == "width" and value.strip().strip("'\"").lower() == "device-width":
            return True
    return False


def _analyze_html_lang(row):
    raw = row.get("html_lang")
    if not isinstance(raw, (list, tuple)):
        return _unknown()["html_lang"]
    truncated = bool(row.get("html_lang_truncated"))
    cleaned = []
    for item in raw:
        if not isinstance(item, str):
            continue
        value, overflow = _clip_attr(item, MAX_TAG_CHARS)
        truncated = truncated or overflow
        cleaned.append(value)
    values = [item for item in cleaned if item]
    invalid = [] if truncated else [item for item in values if not _valid_lang_tag(item)]
    distinct = {item.lower() for item in values}
    conflicting = [] if truncated else (sorted(distinct) if len(distinct) > 1 else [])
    if truncated:
        status = "Kısmi (sınır aşıldı)"
    elif not values:
        status = "Dil etiketi eksik"
    elif invalid:
        status = "Dil etiketi geçersiz"
    elif conflicting:
        status = "Dil etiketi çakışıyor"
    else:
        status = "Dil etiketi geçerli"
    return {
        "status": status,
        "values": values,
        "invalid": invalid,
        "conflicting": conflicting,
        "truncated": truncated,
    }


def _analyze_hreflang(row, base_url):
    raw = row.get("hreflang")
    if not isinstance(raw, (list, tuple)):
        return _unknown()["hreflang"]
    truncated = bool(row.get("hreflang_truncated"))
    declarations = []
    invalid = []
    invalid_hrefs = []
    missing_hrefs = []
    targets_by_tag = {}
    display_by_tag = {}
    x_default_hrefs = []
    x_default_targets = set()
    x_default_present = False
    x_default_empty = False
    x_default_invalid = False
    x_default_uncertain = False
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        raw_tag, raw_href = item
        if not isinstance(raw_tag, str) or not isinstance(raw_href, str):
            continue
        tag, tag_overflow = _clip_attr(raw_tag, MAX_TAG_CHARS)
        href, href_overflow = _clip_attr(raw_href, MAX_HREF_CHARS)
        if tag_overflow or href_overflow:
            truncated = True
        declarations.append([tag, href])
        norm = tag.lower()
        display_by_tag.setdefault(norm, tag)
        if not norm:
            if not tag_overflow:
                invalid.append("")
        elif norm == "x-default":
            x_default_present = True
            x_default_hrefs.append(href)
            if href_overflow:
                x_default_uncertain = True
            elif not href:
                x_default_empty = True
            else:
                target = _resolve_target(base_url, href)
                if target is None:
                    invalid_hrefs.append([tag, href])
                    x_default_invalid = True
                else:
                    x_default_targets.add(target)
            continue
        elif not _valid_lang_tag(tag) and not tag_overflow:
            invalid.append(tag)
        if not href:
            if not href_overflow:
                missing_hrefs.append(tag)
        elif not href_overflow:
            target = _resolve_target(base_url, href)
            if target is None:
                invalid_hrefs.append([tag, href])
            else:
                targets_by_tag.setdefault(norm, set()).add(target)
    conflicts = []
    if not truncated:
        for norm in sorted(targets_by_tag):
            targets = targets_by_tag[norm]
            if len(targets) > 1:
                hrefs = []
                for decl_tag, decl_href in declarations:
                    if decl_tag.lower() == norm and decl_href not in hrefs:
                        hrefs.append(decl_href)
                conflicts.append({"tag": display_by_tag.get(norm, norm), "hrefs": hrefs})
    x_default_conflict = (not truncated) and len(x_default_targets) > 1
    if not x_default_present:
        x_default_status = "Bilinmiyor" if truncated else "Yok"
    elif truncated or x_default_uncertain:
        x_default_status = "Kısmi (sınır aşıldı)"
    elif x_default_invalid:
        x_default_status = "x-default geçersiz"
    elif x_default_empty:
        x_default_status = "x-default boş"
    elif x_default_conflict:
        x_default_status = "x-default çakışıyor"
    elif x_default_targets:
        x_default_status = "Var"
    else:
        x_default_status = "x-default boş"
    if truncated:
        status = "Kısmi (sınır aşıldı)"
    elif not declarations:
        status = "Gözlenmedi (0)"
    elif invalid or missing_hrefs or invalid_hrefs or x_default_empty or x_default_invalid:
        status = "hreflang geçersiz"
    elif conflicts or x_default_conflict:
        status = "hreflang çakışıyor"
    else:
        status = "hreflang geçerli"
    return {
        "status": status,
        "count": len(declarations),
        "declarations": declarations,
        "invalid": invalid,
        "invalid_hrefs": invalid_hrefs,
        "missing_hrefs": missing_hrefs,
        "conflicts": conflicts,
        "x_default": {
            "status": x_default_status,
            "hrefs": x_default_hrefs,
            "conflicting": x_default_conflict,
        },
        "truncated": truncated,
    }


def _analyze_viewport(row):
    raw = row.get("viewport")
    if not isinstance(raw, (list, tuple)):
        return _unknown()["viewport"]
    truncated = bool(row.get("viewport_truncated"))
    values = []
    for item in raw:
        if not isinstance(item, str):
            continue
        value, overflow = _clip_attr(item, 240)
        truncated = truncated or overflow
        values.append(value)
    present = bool(values)
    width_ok = any(_viewport_width_ok(item) for item in values if item)
    if truncated:
        width_value = None
        status = "Kısmi (sınır aşıldı)" if present else "Bilinmiyor"
    elif not present:
        width_value = None
        status = "Viewport yok"
    elif not any(item for item in values):
        width_value = False
        status = "Viewport içeriği boş"
    elif width_ok:
        width_value = True
        status = "Viewport: width=device-width"
    else:
        width_value = False
        status = "Viewport: width=device-width yok"
    return {
        "status": status,
        "present": present if values is not None else None,
        "width_device_width": width_value,
        "values": values,
        "truncated": truncated,
    }


def analyze_row(row, base_url=None):
    """Analyze one observation; incomplete HTML or missing evidence stays unknown."""
    if not _verified_html(row):
        return _unknown()
    if "html_lang" not in row or "hreflang" not in row or "viewport" not in row:
        return _unknown()
    return {
        "html_lang": _analyze_html_lang(row),
        "hreflang": _analyze_hreflang(row, base_url),
        "viewport": _analyze_viewport(row),
    }


def has_truncation(info):
    return any(info[key].get("truncated") for key in ("html_lang", "hreflang", "viewport"))


def format_row(info, tr):
    hl = info["html_lang"]
    hf = info["hreflang"]
    vp = info["viewport"]
    hl_values = "—" if hl["values"] is None else (", ".join(hl["values"]) or "—")
    if hf["count"] is None:
        count_text = "—"
    else:
        count_text = f"{hf['count']}+" if hf.get("truncated") else str(hf["count"])
    if hf["declarations"] is None:
        declarations = "—"
    else:
        declarations = "; ".join(
            f"{tag or '—'} -> {href or '—'}" for tag, href in hf["declarations"]
        ) or "—"
    invalid = "—" if hf["invalid"] is None and hf["missing_hrefs"] is None else ", ".join(
        [tag or "—" for tag in (hf["invalid"] or [])] + (hf["missing_hrefs"] or [])
    ) or "—"
    invalid_hrefs = "—" if hf.get("invalid_hrefs") is None else (
        "; ".join(f"{tag or '—'} -> {href or '—'}" for tag, href in hf["invalid_hrefs"]) or "—"
    )
    if hf["conflicts"] is None:
        conflicts = "—"
    else:
        conflicts = "; ".join(
            f"{item['tag']}: {', '.join(item['hrefs'])}" for item in hf["conflicts"]
        ) or "—"
    x_default = hf["x_default"]
    x_default_text = tr(x_default["status"])
    if x_default["hrefs"]:
        x_default_text += " [" + ", ".join(x_default["hrefs"]) + "]"
    vp_values = "—" if vp["values"] is None else (", ".join(vp["values"]) or "—")
    invalid_href_label = tr("Geçersiz href'ler")
    return " | ".join([
        f"{tr('html lang')}: {tr(hl['status'])} [{sanitize_line(hl_values, 120)}]",
        f"hreflang: {tr(hf['status'])} ({tr('Sayı')} {count_text}) [{sanitize_line(declarations, 240)}]",
        f"x-default: {x_default_text}",
        f"{tr('Geçersiz etiketler')}: {sanitize_line(invalid, 160)}",
        f"{invalid_href_label}: {sanitize_line(invalid_hrefs, 240)}",
        f"{tr('Çakışan etiketler')}: {sanitize_line(conflicts, 240)}",
        f"Viewport: {tr(vp['status'])} [{sanitize_line(vp_values, 160)}]",
    ])
