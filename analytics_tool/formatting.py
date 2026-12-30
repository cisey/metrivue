# -*- coding: utf-8 -*-
"""Tarih hesaplama, Türkçe biçimlendirme, tablo oluşturma ve site eşleştirme."""

import datetime as dt
from decimal import Decimal
import json
import math
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import LOWER_IS_BETTER_LABELS, NONE

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
_NOISE_WORDS = {
    "ga4", "ga", "analytics", "universal", "property",
    "rehberi", "guide", "web", "site", "blog", "com", "org", "net", "tr",
}


def display_utc(value, language="tr"):
    """Format explicit tz-aware ISO timestamps for display only; retain invalid/raw values."""
    if not isinstance(value, str) or "T" not in value:
        return value
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            return value
        stamp = stamp.astimezone(dt.timezone.utc)
        date = stamp.strftime("%Y-%m-%d" if language == "en" else "%d.%m.%Y")
        time = stamp.strftime("%H:%M:%S")
        if stamp.microsecond:
            time += f".{stamp.microsecond:06d}"
        return f"{date} {time} UTC"
    except (ValueError, OverflowError):
        return value


def valid_provider_timezone(value):
    """Accept an exact known IANA timezone, never fabricate one or trim provider evidence."""
    if not isinstance(value,str) or not value or len(value)>100 or value!=value.strip():
        return False
    if value in ("UTC","GMT","Etc/UTC","Etc/GMT"):
        return True
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)+",value):
        return False
    try:
        ZoneInfo(value)
        return True
    except (ZoneInfoNotFoundError,ValueError,OSError):
        return False


def resolve_range(label, cs="", ce="", today=None):
    """Tarih aralığı etiketini (başlangıç, bitiş) tarih çiftine çözer."""
    d = dt.timedelta
    t = today or dt.date.today()
    y = t - d(days=1)
    if label == "Bugün":
        return t, t
    if label == "Dün":
        return y, y
    if label == "Son 2 gün":
        return y - d(days=1), y
    if label == "Son 7 gün":
        return y - d(days=6), y
    if label == "Son 30 gün":
        return y - d(days=29), y
    if label == "Bu ay":
        return t.replace(day=1), t
    if label == "Geçen ay":
        e = t.replace(day=1) - d(days=1)
        return e.replace(day=1), e
    if label == "Son 3 ay":
        return y - d(days=89), y
    if label == "Son 6 ay":
        return y - d(days=179), y
    if label == "Son 1 yıl":
        return y - d(days=364), y
    s = dt.date.fromisoformat(cs.strip())
    e = dt.date.fromisoformat(ce.strip())
    if s > e:
        raise ValueError("Başlangıç tarihi bitişten sonra olamaz.")
    return s, e


def adsense_period_matches(response, start, end):
    """A CUSTOM ReportResult must identify both inclusive dates."""
    def matches(raw, day):
        return isinstance(raw, dict) and all(
            type(raw.get(key)) is int and raw[key] == getattr(day, key)
            for key in ("year", "month", "day"))
    return matches(response.get("startDate"), start) and matches(response.get("endDate"), end)


def currency_code(value):
    return value if isinstance(value, str) and re.fullmatch("[A-Z]{3}", value) else None


def sc_safe_range(label, start, end, today=None):
    """Common complete-period buffer when Search Console is selected."""
    cutoff = (today or dt.date.today()) - dt.timedelta(days=4)
    if end <= cutoff:
        return start, end
    if label.startswith("Son "):
        return cutoff - (end - start), cutoff
    if label == "Bu ay" and start <= cutoff:
        return start, cutoff
    raise ValueError(f"Search Console için bitiş {cutoff} veya öncesi olmalı (4 günlük veri gecikme payı).")


def comparison_is_complete(end, today=None):
    """A day that has not closed cannot be compared to a full prior day."""
    return end < (today or dt.date.today())


def suppress_partial_deltas(table):
    """Retain measured values but suppress comparison deltas for unfinished days."""
    indices = [i for i, (_, kind) in enumerate(table["cols"]) if kind == "delta"]
    if indices:
        for row in table["rows"]:
            for i in indices:
                row[i] = None
        table["notes"] = list(table.get("notes", ())) + [
            "Dönem tamamlanmadı; değişim yüzdesi hesaplanmadı. Ham değerler kısmi olabilir."]
    return table


def prev_range(s, e):
    """Verilen aralığın hemen öncesindeki eşit uzunlukta karşılaştırma dönemini döner."""
    n = (e - s).days + 1
    pe = s - dt.timedelta(days=1)
    ps = pe - dt.timedelta(days=n - 1)
    return ps, pe


def tr(s):
    """İngilizce ondalık/binlik ayraçlarını Türkçe biçime çevirir."""
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def fnum(v, d=0):
    """Sayıyı Türkçe binlik/ondalık ayracıyla biçimlendirir."""
    return tr(f"{v:,.{d}f}")


def format_position(value, *, change=False):
    if isinstance(value, float):
        value = Decimal(str(value))
    text = f"{value:+.2f}" if change else f"{value:.2f}"
    return text.rstrip("0").rstrip(".")


def fmt(kind, v):
    """Değeri sütun türüne göre okunabilir metne dönüştürür."""
    if v is None:
        return ""
    if kind == "text":
        return str(v)
    if kind == "int":
        return fnum(v, 0)
    if kind in ("float", "money"):
        return fnum(v, 2)
    if kind == "pct":
        return "%" + tr(f"{v * 100:.1f}")
    if kind == "pos":
        return tr(format_position(v))
    if kind == "dur":
        s = int(round(v))
        m, s = divmod(s, 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}sa {m}dk"
        if m:
            return f"{m}dk {s:02d}sn"
        return f"{s}sn"
    if kind == "delta":
        if math.isinf(v):
            return "yeni"
        return tr(f"{v:+.1f}") + "%"
    return str(v)


def delta(c, p):
    """İki dönem arasındaki yüzdelik değişimi hesaplar."""
    if c is None or p is None:
        return None
    if not p:
        return math.inf if c else None
    return (c - p) / abs(p) * 100


def fix_dim(name, v):
    """Tarih boyutunu YYYYMMDD biçiminden YYYY-MM-DD biçimine çevirir."""
    if name == "date" and len(v) == 8 and v.isdigit():
        return f"{v[:4]}-{v[4:6]}-{v[6:]}"
    return v


def short_err(ex):
    """API/sistem istisnasını tek satır kısa hata metnine indirger."""
    msg = getattr(ex, "reason", None) or str(ex)
    return str(msg).replace("\n", " ")[:400]


_API_ERROR_REASONS = {
    "invalidParameter": "Geçersiz parametre",
    "required": "Zorunlu parametre eksik",
    "badRequest": "Geçersiz istek",
    "INVALID_ARGUMENT": "Geçersiz istek parametresi",
    "FAILED_PRECONDITION": "İstek ön koşulu sağlanmadı",
    "PERMISSION_DENIED": "Erişim izni yok",
    "UNAUTHENTICATED": "Kimlik doğrulanamadı",
    "RESOURCE_EXHAUSTED": "Kaynak sınırına ulaşıldı",
    "NOT_FOUND": "Kaynak bulunamadı",
    "forbidden": "Erişim izni yok",
    "rateLimitExceeded": "Kaynak sınırına ulaşıldı",
    "userRateLimitExceeded": "Kaynak sınırına ulaşıldı",
    "quotaExceeded": "Kaynak sınırına ulaşıldı",
    "dailyLimitExceeded": "Kaynak sınırına ulaşıldı",
    "authError": "Kimlik doğrulanamadı",
    "accessNotConfigured": "Google API projede etkin değil",
}
_ALLOWED_ERROR_FIELDS = {
    "dimensions", "metrics", "filters", "startDate", "endDate", "dateRange",
    "orderBy", "reportingTimeZone", "limit", "rowLimit", "siteUrl", "property", "account",
}


def google_api_error_reason(exc):
    """Only render known API codes, fixed patterns, and allowlisted field names."""
    try:
        payload = json.loads(getattr(exc, "content", b""))
    except (TypeError, ValueError, RecursionError):
        payload = None
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, str):
            lower = reason.lower()
            if "combination" in lower and "dimension" in lower:
                return "Boyut/filtre kombinasyonu uyumsuz"
        return "Hata nedeni bilinmiyor"
    codes = []
    fields = []
    for key in ("details", "errors"):
        items = error.get(key)
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                code = item.get("reason")
                if isinstance(code, str):
                    codes.append(code)
                if key == "details":
                    violations = item.get("fieldViolations")
                    if isinstance(violations, list):
                        for violation in violations:
                            if isinstance(violation, dict) and isinstance(violation.get("field"), str):
                                root_field = re.split(r"[\.\[]", violation["field"], maxsplit=1)[0]
                                if root_field in _ALLOWED_ERROR_FIELDS and root_field not in fields:
                                    fields.append(root_field)
    status_code = error.get("status")
    if isinstance(status_code, str):
        codes.append(status_code)
    known_code = next((code for code in codes if code in _API_ERROR_REASONS), None)
    msg = error.get("message")
    if isinstance(msg, str) and "combination" in msg.lower() and "dimension" in msg.lower():
        text = f"Boyut/filtre kombinasyonu uyumsuz ({known_code})" if known_code else "Boyut/filtre kombinasyonu uyumsuz"
    elif known_code:
        text = f"{_API_ERROR_REASONS[known_code]} ({known_code})"
    elif fields:
        text = "Geçersiz istek parametresi"
    else:
        return "Hata nedeni bilinmiyor"
    if fields:
        text += f" · alan: {', '.join(fields)}"
    return text


def safe_api_error(exc):
    """Return bounded HTTP status and safe reason without leaking request URLs or tokens."""
    status = getattr(getattr(exc, "resp", None), "status", None)
    if isinstance(status, int) and 100 <= status <= 599:
        return f"Alınamadı (HTTP {status}) · {google_api_error_reason(exc)}"
    return f"Alınamadı ({type(exc).__name__})"


class ReportRows(dict):
    """Numeric values plus API provenance; compatible with existing row mappings."""
    def __init__(self, notes=(), restricted=(), incomplete=False, currency=None):
        super().__init__()
        self.notes = tuple(notes)
        self.restricted = frozenset(restricted)
        self.incomplete = incomplete
        self.currency = currency


def report_notes(*sources):
    return list(dict.fromkeys(note for source in sources
                              for note in getattr(source, "notes", ())))


def restricted_metrics(*sources):
    return set().union(*(getattr(source, "restricted", ()) for source in sources))


def incomplete_report(*sources):
    return any(getattr(source, "incomplete", False) for source in sources)


def compose(rep, labels, specs, cur, prev):
    """Rapor sözlüklerinden arayüz ve dışa aktarma için tablo yapısı üretir."""
    compare = prev is not None
    n = len(specs)
    restricted = restricted_metrics(cur, prev)
    notes = report_notes(cur, prev)
    incomplete = incomplete_report(cur, prev)
    money_present = any(kind == "money" for _, kind in specs)
    currency = getattr(cur, "currency", None)
    previous_currency = getattr(prev, "currency", None)
    currency_comparable = bool(currency and currency == previous_currency)
    if money_present:
        notes.append("Para birimi (bu dönem): " + (currency or "Bilinmiyor"))
        if compare:
            notes.append("Para birimi (önceki dönem): " + (previous_currency or "Bilinmiyor"))
            if not currency_comparable:
                notes.append("Para birimi eşleşmesi doğrulanmadı; parasal değişim hesaplanmadı.")
    display = [(lab + " (Yetki yok)" if metric in restricted else lab, kind)
               for metric, (lab, kind) in zip(rep.get("mets", [None] * n), specs)]
    if not rep["dims"]:
        c = cur.get((), [None] * n)
        p = prev.get((), [None] * n) if compare else None
        cols = [("Metrik", "text"), ("Bu dönem", "text")]
        if compare:
            cols += [("Önceki dönem", "text"), ("Değişim", "delta")]
        rows = []
        row_invert = []
        for i, (lab, kind) in enumerate(specs):
            row = [display[i][0], fmt(kind, c[i])]
            if compare:
                row += [fmt(kind, p[i]), None if incomplete or kind == "money" and not currency_comparable else delta(c[i], p[i])]
            rows.append(row)
            row_invert.append(lab in LOWER_IS_BETTER_LABELS)
        return {"cols": cols, "rows": rows, "summary": True, "row_invert": row_invert, "notes": notes}

    nd = len(rep["dims"])
    keys = set(cur) | set(prev or {})
    rows = []
    for k in keys:
        c = cur.get(k, [None] * n)
        row = list(k) + list(c)
        if compare:
            pv = prev.get(k, [None] * n)[0]
            row += [pv, None if incomplete or specs[0][1] == "money" and not currency_comparable else delta(c[0], pv)]
        rows.append(row)
    if rep.get("order_dim"):
        rows.sort(key=lambda r: r[:nd])
    else:
        rows.sort(key=lambda r: (r[nd] is not None, r[nd] or 0, (r[-2] or 0) if compare else 0, tuple(str(v) for v in r[:nd])), reverse=True)
    cols = [(l, "text") for l in labels] + display
    if compare:
        cols += [("Önceki " + display[0][0], specs[0][1]), ("Değişim " + display[0][0], "delta")]
    return {
        "cols": cols,
        "rows": rows,
        "invert_delta": specs[0][0] in LOWER_IS_BETTER_LABELS,
        "notes": notes,
    }


def _norm_ascii(text):
    return text.translate(_TR_MAP).lower()


def _strip_site_prefix(candidate):
    s = _norm_ascii(candidate).strip()
    for prefix in ("sc-domain:", "https://", "http://"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    if s.startswith("www."):
        s = s[4:]
    return s.rstrip("/")


def match_site_to_prop(prop_label, candidates):
    """GA4 mülk adına en uygun Search Console / AdSense sitesini bulur."""
    if not prop_label or prop_label == NONE or not candidates:
        return None
    base = _norm_ascii(prop_label.split(" (")[0])
    raw_tokens = re.findall(r"[a-z0-9]+", base)
    tokens = [t for t in raw_tokens if t not in _NOISE_WORDS and len(t) >= 3]
    if not tokens:
        tokens = [t for t in raw_tokens if len(t) >= 3]
    if not tokens:
        return None

    joined = "".join(tokens)
    norm_cands = []
    for cand in candidates:
        stripped = _strip_site_prefix(cand)
        alnum = re.sub(r"[^a-z0-9]", "", stripped)
        norm_cands.append((cand, alnum))

    if len(joined) >= 3:
        exact_matches = [cand for cand, alnum in norm_cands if joined in alnum]
        if exact_matches:
            best = min(exact_matches, key=len)
            # Only prefer alternative protocols for the exact same host/path.
            equivalents = [cand for cand in exact_matches if _strip_site_prefix(cand) == _strip_site_prefix(best)]
            return min(equivalents, key=lambda c: (0 if c.startswith("sc-domain:") else 1 if c.startswith("https://") else 2, len(c)))

    best_cand = None
    best_score = (0, 0)
    for cand, alnum in norm_cands:
        matched = [t for t in tokens if t in alnum]
        if not matched:
            continue
        score = (len(matched), sum(len(t) for t in matched))
        if score > best_score:
            best_score = score
            best_cand = cand
    if best_cand:
        equivalents = [cand for cand, _ in norm_cands if _strip_site_prefix(cand) == _strip_site_prefix(best_cand)]
        return min(equivalents, key=lambda c: (0 if c.startswith("sc-domain:") else 1 if c.startswith("https://") else 2, len(c)))
    return None


def sanitize_filename(text, fallback="dosya"):
    """Dosya adını Windows ve POSIX için güvenli hale getirir."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text or "")).strip(" .")
    return cleaned or fallback


def sort_report_rows(table, index, reverse=False):
    """Sort the visible report while retaining each row's interpretation."""
    flags = table.get("row_invert")
    paired = [(row, flags[i] if flags and i < len(flags) else table.get("invert_delta", False))
              for i, row in enumerate(table["rows"])]
    def key(entry):
        value = entry[0][index]
        return (1, value.casefold()) if isinstance(value, str) else (0, value)
    known = [entry for entry in paired if entry[0][index] is not None]
    unknown = [entry for entry in paired if entry[0][index] is None]
    ordered = sorted(known, key=key, reverse=reverse) + unknown
    table["rows"][:] = [row for row, _ in ordered]
    if flags is not None:
        table["row_invert"] = [flag for _, flag in ordered]
