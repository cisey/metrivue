"""Static HTML language/hreflang/viewport declarations (stdlib only, offline)."""
from collections.abc import Mapping
import re
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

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


def _clean_attr(value, limit):
    return sanitize_line(value or "", limit)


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


def _normalize_target(base_url, href):
    if not href:
        return ""
    try:
        joined = urljoin(base_url, href) if isinstance(base_url, str) and base_url.strip() else href
        joined = urldefrag(joined)[0]
        parts = urlsplit(joined)
        if parts.scheme and parts.netloc:
            return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))
        return joined
    except (ValueError, TypeError):
        return href


def collect_html_evidence(tags):
    """Bounded declarations from the parser output of one complete static HTML page."""
    html_lang = []
    html_lang_truncated = False
    hreflang = []
    hreflang_truncated = False
    viewport = []
    viewport_truncated = False
    for tag, attrs, _, _ in tags:
        if tag == "html":
            if len(html_lang) < MAX_HTML_LANG:
                html_lang.append(_clean_attr(attrs.get("lang", ""), MAX_TAG_CHARS))
            else:
                html_lang_truncated = True
        elif tag == "link":
            rels = set((attrs.get("rel") or "").lower().split())
            if "alternate" in rels and "hreflang" in attrs:
                if len(hreflang) < MAX_HREFLANG:
                    hreflang.append([
                        _clean_attr(attrs.get("hreflang", ""), MAX_TAG_CHARS),
                        _clean_attr(attrs.get("href", ""), MAX_HREF_CHARS),
                    ])
                else:
                    hreflang_truncated = True
        elif tag == "meta" and (attrs.get("name") or "").strip().lower() == "viewport":
            if len(viewport) < MAX_VIEWPORT_META:
                viewport.append(_clean_attr(attrs.get("content", ""), 240))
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
    cleaned = [_clean_attr(item, MAX_TAG_CHARS) for item in raw if isinstance(item, str)]
    values = [item for item in cleaned if item]
    invalid = [item for item in values if not _valid_lang_tag(item)]
    distinct = {item.lower() for item in values}
    conflicting = sorted(distinct) if len(distinct) > 1 else []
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
    missing_hrefs = []
    targets_by_tag = {}
    display_by_tag = {}
    x_default_hrefs = []
    x_default_targets = set()
    x_default_present = False
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        raw_tag, raw_href = item
        if not isinstance(raw_tag, str) or not isinstance(raw_href, str):
            continue
        tag = _clean_attr(raw_tag, MAX_TAG_CHARS)
        href = _clean_attr(raw_href, MAX_HREF_CHARS)
        declarations.append([tag, href])
        norm = tag.lower()
        display = display_by_tag.setdefault(norm, tag)
        if not norm:
            invalid.append("")
        elif norm == "x-default":
            x_default_present = True
            if not href:
                missing_hrefs.append(tag)
            x_default_hrefs.append(href)
            x_default_targets.add(_normalize_target(base_url, href))
        elif not _valid_lang_tag(tag):
            invalid.append(tag)
        if not href and norm != "x-default":
            missing_hrefs.append(tag)
        target = _normalize_target(base_url, href)
        targets_by_tag.setdefault(norm, set()).add(target)
        display_by_tag.setdefault(norm, display)
    conflicts = []
    for norm in sorted(targets_by_tag):
        targets = targets_by_tag[norm]
        if len(targets) > 1:
            hrefs = []
            for decl_tag, decl_href in declarations:
                if decl_tag.lower() == norm and decl_href not in hrefs:
                    hrefs.append(decl_href)
            conflicts.append({"tag": display_by_tag.get(norm, norm), "hrefs": hrefs})
    x_default_conflict = len(x_default_targets) > 1
    if not x_default_present:
        x_default_status = "Bilinmiyor" if truncated else "Yok"
    elif x_default_conflict:
        x_default_status = "x-default çakışıyor"
    else:
        x_default_status = "Var"
    if truncated:
        status = "Kısmi (sınır aşıldı)"
    elif not declarations:
        status = "Gözlenmedi (0)"
    elif invalid or missing_hrefs:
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
    values = [_clean_attr(item, 240) for item in raw if isinstance(item, str)]
    present = bool(values)
    width_ok = any(_viewport_width_ok(item) for item in values if item)
    if truncated and not width_ok:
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
    return " | ".join([
        f"{tr('html lang')}: {tr(hl['status'])} [{sanitize_line(hl_values, 120)}]",
        f"hreflang: {tr(hf['status'])} ({tr('Sayı')} {count_text}) [{sanitize_line(declarations, 240)}]",
        f"x-default: {x_default_text}",
        f"{tr('Geçersiz etiketler')}: {sanitize_line(invalid, 160)}",
        f"{tr('Çakışan etiketler')}: {sanitize_line(conflicts, 240)}",
        f"Viewport: {tr(vp['status'])} [{sanitize_line(vp_values, 160)}]",
    ])
