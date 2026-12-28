"""Local-only scope, quality and consistency evidence for loaded reports.

This module never calls a provider. It only interprets the provenance already
stored on loaded totals, statuses and report payloads; missing metadata stays
unknown and true zero stays distinct from "no rows".
"""
from collections.abc import Mapping
from .localized_status import LocalizedStatus, combine, generated_phrase
from datetime import date
import tkinter as tk
from tkinter import ttk

from . import ai_brief, alerts, weekly
from .appearance import apply_palette, localize
from .formatting import currency_code, valid_provider_timezone

PROOFS = {
    "verified": "Doğrulandı",
    "scope-mismatch": "Kapsam uyuşmazlığı",
    "period-mismatch": "Dönem uyuşmazlığı",
    "legacy-unverified": "Eski / doğrulanmamış",
    "not-verified": "Doğrulanmadı",
    "missing-provenance": "Kanıt yok",
    "not-retained": "Yanıttan saklanmadı",
}

REQUESTED_WEEKLY = {
    "GA4": "Mülk · tüm trafik · mülk saat dilimi",
    "GSC": "Mülk · web · final · byProperty · Pasifik Time",
    "AdSense": "Site · hesap takvimi · hesap saat dilimi (ad dönmez) · para birimi",
}
REQUESTED_PAGE = {
    "GA4": "Mülk · tüm trafik · mülk saat dilimi · pageLocation satırları",
    "GSC": "Mülk · web · final · page boyutu · Pasifik Time",
    "AdSense": "Site · PAGE_URL · hesap takvimi · hesap saat dilimi (ad dönmez) · para birimi",
}
REQUESTED_QUERY = "Mülk · web · final · sorgu boyutu · otomatik toplama · Pasifik Time"
UNKNOWN = None


def _dates_text(span):
    return span[0] + " – " + span[1] if isinstance(span, (tuple, list)) and len(span) == 2 else None


def _valid_period(value):
    if (isinstance(value, (tuple, list)) and len(value) == 2
            and all(isinstance(day, str) and len(day) == 10 for day in value)):
        try:
            if all(date.fromisoformat(day).isoformat() == day for day in value) and value[0] <= value[1]:
                return tuple(value)
        except ValueError:
            pass
    return None


def _valid_tz(value):
    return value if valid_provider_timezone(value) else None


def _mapping(profile, source, sample):
    if sample:
        return "TEMSİLİ" if source != "AdSense" else "TEMSİLİ · pilot.example"
    profile = profile if isinstance(profile, dict) else {}
    if source == "GA4":
        return profile.get("ga") or None
    if source == "GSC":
        return profile.get("sc") or None
    parts = [profile.get("ad_account"), profile.get("ad_domain")]
    return " · ".join(str(part) for part in parts if part) or None


def _proof(source, total, profile, requested_span, sample):
    scope = total.scope if isinstance(total.scope, tuple) else ()
    period = _valid_period(total.period)
    quality = total.quality if isinstance(total.quality, str) else "Eksik"
    if not sample and not alerts._resource_scope_id(profile, source):
        proof = "scope-mismatch"
    elif period and requested_span and period != requested_span:
        proof = "period-mismatch"
    elif not scope:
        proof = "legacy-unverified" if quality == "Uyarılı / doğrulanmadı" else "missing-provenance"
    else:
        if source == "GA4":
            tz = scope[3] if len(scope) == 5 else None
            expected = (("sample" if sample else profile.get("ga")), "all", "property_time", tz, tuple(weekly.GA))
            exact = (len(scope) == 5 and valid_provider_timezone(tz) and scope == expected
                     and (not sample or tz == "Etc/UTC"))
        elif source == "GSC":
            expected = (("sample" if sample else profile.get("sc")), "web", "final", "byProperty", "PT", "overall")
            exact = scope == expected
        else:
            expected = (("sample", "sample", "ACCOUNT_TIME_ZONE") if sample
                        else (profile.get("ad_account"), profile.get("ad_domain"), "ACCOUNT_TIME_ZONE"))
            exact = scope == expected
        if not exact:
            proof = "scope-mismatch"
        elif period and requested_span and period != requested_span:
            proof = "period-mismatch"
        elif period and requested_span and period == requested_span:
            proof = "verified"
        else:
            proof = "not-verified"
    timezone = {
        "GA4": _valid_tz(scope[3]) if len(scope) == 5 else None,
        "GSC": "Pacific Time (PT)" if proof == "verified" else None,
        "AdSense": "ACCOUNT_TIME_ZONE" if proof == "verified" else None,
    }[source]
    currency = currency_code(total.currency) if source == "AdSense" else None
    return proof, period, timezone, currency, quality


def _measurement(source, total, proof):
    """Reuse the numeric validation used by the AI brief, not raw truthiness."""
    required = {"GA4": 3, "GSC": 4, "AdSense": 4}[source]
    try:
        values = ai_brief._safe_values(source, total, "scope-mismatch"
                                      if proof in ("scope-mismatch", "period-mismatch") else proof)
    except (ValueError, TypeError, ArithmeticError):
        values = (None,) * required
    base = values[:required]
    raw = total.values if isinstance(total.values, (tuple, list)) else ()
    exists = any(value is not None for value in raw[:required])
    complete = len(base) == required and all(value is not None for value in base)
    note = ("unverified-values" if exists and proof != "verified"
            else "measured-zero" if any(value == 0 for value in base)
            else "invalid-values" if exists and (not base or all(value is None for value in base))
            else "missing-not-zero" if not base or all(value is None for value in base) else None)
    return note, complete


def _weekly_row(source, pair, profile, requested_spans, sample):
    before, after = pair
    spans = requested_spans or ((None, None), (None, None))
    sides = []
    for total, span in zip((before, after), spans):
        proof, period, timezone, currency, quality = _proof(source, total, profile, span, sample)
        measurement, complete = _measurement(source, total, proof)
        sides.append({
            "proof": proof, "bound_dates": period,
            # GA4 dateRange labels and GSC aggregation scope bind responses to
            # requests; neither returns inclusive start/end strings. Strict
            # AdSense totals do check response start/end. Samples never return dates.
            "returned_dates": period if source == "AdSense" and not sample and proof == "verified" else None,
            "quality": quality, "timezone": timezone, "currency": currency,
            "measurement": measurement, "values_complete": complete,
        })
    reasons = []
    if any(side["proof"] != "verified" for side in sides):
        reasons.append(("proof", sides[0]["proof"], sides[1]["proof"]))
    if not all(side["values_complete"] for side in sides):
        reasons.append(("values",))
    if any(side["proof"] == "period-mismatch" for side in sides):
        reasons.append(("period",))
    if any(side["quality"] != "Tam" for side in sides):
        reasons.append(("quality", sides[0]["quality"], sides[1]["quality"]))
    if any(side["proof"] == "verified" and side["timezone"] is None for side in sides):
        reasons.append(("timezone", "unknown"))
    elif all(side["timezone"] is not None for side in sides) and sides[0]["timezone"] != sides[1]["timezone"]:
        reasons.append(("timezone", "mismatch"))
    elif sides[0]["proof"] != "verified" or sides[1]["proof"] != "verified":
        reasons.append(("timezone", "unknown"))
    if source == "AdSense":
        cur0, cur1 = sides[0]["currency"], sides[1]["currency"]
        if cur0 is None or cur1 is None:
            reasons.append(("currency", "unknown"))
        elif cur0 != cur1:
            reasons.append(("currency", "mismatch"))
    return {
        "source": source, "sample": sample, "local_mapping": _mapping(profile, source, sample),
        "requested_scope": REQUESTED_WEEKLY[source],
        "requested_prev_dates": _valid_period(spans[0]) if isinstance(spans, (tuple, list)) and len(spans) == 2 else None,
        "requested_cur_dates": _valid_period(spans[1]) if isinstance(spans, (tuple, list)) and len(spans) == 2 else None,
        "prev": sides[0], "cur": sides[1],
        "comparison_available": not reasons, "reasons": reasons,
        "row_limit": "totals-only",
        "details": [],
    }


def _requested_dates(dates):
    dates = tuple(dates or ())
    if len(dates) == 2:
        return (None, _valid_period(dates))
    if len(dates) != 4:
        return (None, None)
    return (_valid_period(dates[:2]), _valid_period(dates[2:]))


def weekly_model(profile, dates, results, sample=False):
    """Evidence model for already-loaded weekly totals; no provider calls."""
    spans = _requested_dates(dates)
    try:
        weekly.periods(tuple(dates or ()))
    except (ValueError, TypeError):
        spans = (None, None)
    profile = dict(profile) if isinstance(profile, Mapping) else {}
    sources = []
    results = results if isinstance(results, Mapping) else {}
    for source in ("GA4", "GSC", "AdSense"):
        pair = results.get(source)
        if (not isinstance(pair, (tuple, list)) or len(pair) != 2
                or not all(isinstance(item, weekly.Total) for item in pair)):
            pair = (weekly.Total(quality="Eksik"),) * 2
        sources.append(_weekly_row(source, pair, profile, spans, sample))
    model = {"kind": "weekly", "sample": bool(sample), "sources": sources,
             "requested_prev_dates": spans[0], "requested_cur_dates": spans[1],
             "notes": ["cross-source", "provenance-unknown", "zero-not-missing"]}
    return model


def _status_flags(status):
    text = status if isinstance(status, str) else ""
    flags = []
    if any(word in text for word in ("Alınamadı", "Eşlenmedi", "Sorgulanmadı", "erişilemiyor", "Kaynağı erişilemiyor")):
        flags.append("unavailable")
    if any(word in text for word in ("5.000", "Kesilmiş", "Kısmi", "sınırına ulaşıldı", "satır sınırı")):
        flags.append("row-limit")
    if any(word in text for word in ("uyarı", "Uyarı", "warning")) and "API uyarı" in text or "AdSense API uyarı döndürdü" in text:
        flags.append("provider-warning")
    if any(word in text for word in ("Satır dönmedi", "satır dönmedi", "sıfır varsayılmadı")):
        flags.append("no-rows")
    if any(word in text for word in ("Geçerli sayfa satırı yok", "Sayfa geliri bilinmiyor", "dönemi doğrulanamadı",
                                     "sütunları doğrulanamadı", "satır sayısı doğrulanamadı")):
        flags.append("scope-uncertain")
    if "dönemi doğrulanamadı" in text or "sütunları doğrulanamadı" in text or "satır sayısı doğrulanamadı" in text:
        flags.append("period-or-shape-mismatch")
    return flags


def page_model(statuses, dates, currency=None, sample=False, profile=None, rows=None):
    """Evidence model for a loaded combined page report (already-fetched data)."""
    spans = _requested_dates(dates)
    statuses = statuses if isinstance(statuses, dict) else {}
    sources = []
    for source in ("GA4", "GSC", "AdSense"):
        status = statuses.get(source, "")
        flags = _status_flags(status)
        quality = "Tam"
        if "unavailable" in flags:
            quality = "Sorgu hatası" if any(word in status for word in ("Alınamadı", "erişilemiyor")) else "Eşleşme yok"
        elif flags:
            quality = "Kapsam belirsiz" if "scope-uncertain" in flags or "period-or-shape-mismatch" in flags else "Eksik"
        side = {
            "proof": "verified" if sample else "not-retained",
            "returned_dates": None,
            "quality": quality,
            "timezone": None,
            "currency": currency_code(currency) if source == "AdSense" else None,
            "measurement": ("no-rows" if "no-rows" in flags else
                            "measured-zero" if rows and any(isinstance(row, Mapping) and
                                weekly.metric(row.get("earnings")) == 0 for row in rows) and source == "AdSense"
                            else "missing-not-zero" if "unavailable" in flags else None),
        }
        if sample:
            side["proof"] = "not-retained"
        reasons = []
        if "unavailable" in flags:
            reasons.append(("status", "unavailable"))
        if "scope-uncertain" in flags or "period-or-shape-mismatch" in flags:
            reasons.append(("status", "scope-uncertain"))
        if "row-limit" in flags:
            reasons.append(("template", "partial"))
        if "provider-warning" in flags:
            reasons.append(("template", "provider-warning"))
        if source == "AdSense" and currency_code(currency) is None:
            reasons.append(("currency", "unknown"))
        if not sample and not reasons:
            reasons.append(("proof", "not-retained", "not-retained"))
        if sample:
            reasons.append(("status", "sample"))
        previous = {"proof": "not-applicable", "returned_dates": None, "quality": None,
                    "timezone": None, "currency": None, "measurement": None}
        sources.append({
            "source": source, "sample": bool(sample), "local_mapping": _mapping(profile, source, sample),
            "requested_scope": REQUESTED_PAGE[source],
            "requested_prev_dates": None, "requested_cur_dates": spans[1] if spans else None,
            "prev": previous,
            "cur": side,
            "comparison_available": False,
            "reasons": reasons,
            "row_limit": "5000-requested" if source in ("GA4", "GSC", "AdSense") else "not-applicable",
            "details": [status] if isinstance(status, str) and status else [],
        })
    return {"kind": "page", "sample": bool(sample), "sources": sources,
            "requested_prev_dates": None,
            "requested_cur_dates": spans[1] if spans else None,
            "notes": ["cross-source", "page-exact-join", "provenance-unknown", "zero-not-missing", "technical-separate"]}


def publisher_model(data, sample=False, profile=None):
    """Evidence model for the loaded AdSense center result."""
    data = data if isinstance(data, dict) else {}
    periods = data.get("periods") if isinstance(data.get("periods"), tuple) else ()
    sides, requested = [], []
    for entry in periods[:2]:
        if isinstance(entry, (tuple, list)) and len(entry) == 3 and isinstance(entry[2], (tuple, list)) and len(entry[2]) == 3:
            span = _valid_period(entry[:2])
            value, currency, incomplete = entry[2]
            requested.append(span)
            sides.append({
                "proof": "not-retained",
                "returned_dates": None,
                "quality": "Uyarılı / doğrulanmadı" if incomplete else ("Eksik" if value is None else "Tam"),
                "timezone": None,
                "currency": currency_code(currency),
                "measurement": "measured-zero" if value == 0 and not isinstance(value, bool) else
                               "missing-not-zero" if value is None else None,
            })
    while len(sides) < 2:
        sides.append({"proof": "not-retained", "returned_dates": None, "quality": "Eksik",
                      "timezone": None, "currency": None, "measurement": "missing-not-zero"})
    reasons = []
    if any(side["quality"] != "Tam" for side in sides):
        reasons.append(("quality", sides[0]["quality"], sides[1]["quality"]))
    if any(side["proof"] != "verified" for side in sides):
        reasons.append(("proof", "not-retained", "not-retained"))
    cur0, cur1 = sides[0]["currency"], sides[1]["currency"]
    if cur0 is None or cur1 is None:
        reasons.append(("currency", "unknown"))
    elif cur0 != cur1:
        reasons.append(("currency", "mismatch"))
    if "hesaplanamadı" in str(data.get("comparison", "")) and not reasons:
        reasons.append(("status", "incomplete"))
    if sample:
        reasons.append(("status", "sample"))
    if sample:
        mapping = "TEMSİLİ"
    else:
        parts = [data.get("account"), data.get("site")]
        mapping = " · ".join(str(part) for part in parts if part) or None
    statuses = data.get("statuses") if isinstance(data.get("statuses"), dict) else {}
    details = [value for value in statuses.values() if isinstance(value, str) and value]
    limits = []
    for label, status in statuses.items():
        text = str(status)
        if any(word in text for word in ("satır", "Kesilmiş", "eksik", "uyarı", "10 sayfa")):
            limits.append(combine(generated_phrase(label), ": ", status) if isinstance(status, LocalizedStatus) else f"{label}: {text}")
    source = {
        "source": "AdSense", "sample": bool(sample), "local_mapping": mapping,
        "requested_scope": "Site · hesap takvimi · hesap saat dilimi (ad dönmez) · para birimi",
        "requested_prev_dates": requested[1] if len(requested) > 1 else None,
        "requested_cur_dates": requested[0] if requested else None,
        "prev": sides[1], "cur": sides[0],
        "comparison_available": not reasons, "reasons": reasons,
        "row_limit": "5000-requested",
        "details": details, "limit_details": limits,
        "policy_independent": True,
    }
    return {"kind": "publisher", "sample": bool(sample), "sources": [source],
            "requested_prev_dates": requested[1] if len(requested) > 1 else None,
            "requested_cur_dates": requested[0] if requested else None,
            "notes": ["publisher-scope", "provenance-unknown", "zero-not-missing"]}


def query_model(url, dates, rows, counts, sample=False):
    """Evidence model for the loaded GSC query dialog (no extra fetch)."""
    spans = _requested_dates(dates)
    counts = (tuple(counts) if isinstance(counts, (tuple, list)) and len(counts) == 2
              and all(type(count) is int and count >= 0 for count in counts) else (None, None))
    verified = bool(getattr(rows, "diagnosis_verified", False)) and not sample and all(spans)
    truncated = any(type(count) is int and count >= 5000 for count in counts)
    available_rows = bool(rows) and all(type(count) is int and count > 0 for count in counts)
    comparable_rows = available_rows and any(
        isinstance(row, (tuple, list)) and len(row) == 4 and isinstance(row[3], (tuple, list))
        and row[3] and ai_brief._numeric(row[3][0], "signed-count") is not None for row in rows)
    quality = "Kapsam belirsiz" if not verified and not sample else ("Eksik" if truncated or not comparable_rows else "Tam")
    side = {
        "proof": "verified" if verified else ("not-retained" if sample else "missing-provenance"),
        "returned_dates": None,
        "quality": quality,
        "timezone": "Pacific Time (PT)" if verified else None,
        "currency": None,
    }
    sides = [{**side, "bound_dates": span if verified else None,
              "measurement": "no-rows" if count == 0 else "missing-not-zero" if count is None else None}
             for count, span in zip(counts, spans)]
    reasons = []
    if not verified and not sample:
        reasons.append(("proof", side["proof"], side["proof"]))
    if not comparable_rows:
        reasons.append(("values",))
    if truncated:
        reasons.append(("template", "partial"))
    if sample:
        reasons.append(("status", "sample"))
    source = {
        "source": "GSC", "sample": bool(sample), "local_mapping": url or None,
        "requested_scope": REQUESTED_QUERY,
        "requested_prev_dates": spans[0] if spans else None,
        "requested_cur_dates": spans[1] if spans else None,
        "prev": sides[0],
        "cur": sides[1],
        "comparison_available": not reasons, "reasons": reasons,
        "row_limit": "5000-requested",
        "details": [" / ".join(str(count) if count is not None else "?" for count in counts)] + (["5.000 satır sınırına ulaşıldı; sonuçlar eksik olabilir"]
                                                       if truncated and not sample else []),
    }
    return {"kind": "query", "sample": bool(sample), "sources": [source],
            "requested_prev_dates": spans[0] if spans else None,
            "requested_cur_dates": spans[1] if spans else None,
            "notes": ["query-returned-rows", "provenance-unknown", "zero-not-missing"]}


def _proof_label(tr, code):
    if code == "not-applicable":
        return tr("Uygulanamaz")
    return tr(PROOFS.get(code, PROOFS["missing-provenance"]))


def _side_text(tr, side, key, source=None):
    if key == "currency" and source not in (None, "AdSense"):
        return tr("Uygulanamaz")
    if key == "dates":
        if side is None:
            return tr("Bilinmiyor")
        if side.get("quality") is None and side.get("proof") == "not-applicable":
            return tr("Önceki dönem yok")
        return _dates_text(side.get("returned_dates")) or tr("Bilinmiyor")
    if key == "bound-dates":
        return (_dates_text(side.get("bound_dates")) if side else None) or tr("Bilinmiyor")
    if key == "quality":
        if side is None or side.get("quality") is None:
            return tr("Uygulanamaz")
        return tr(str(side.get("quality"))) + " (" + _proof_label(tr, side.get("proof")) + ")"
    if key == "timezone":
        value = side.get("timezone") if side else None
        if value == "ACCOUNT_TIME_ZONE":
            return tr("Hesap takvimi (ACCOUNT_TIME_ZONE; tam ad dönmez)")
        return value or tr("Bilinmiyor")
    if key == "currency":
        return (side.get("currency") if side else None) or tr("Bilinmiyor")
    return ""


def _reason_text(tr, reason):
    kind = reason[0]
    if kind == "proof":
        return tr("Kapsam/tarih kanıtı doğrulanmadı") + ": " + _proof_label(tr, reason[1]) + " / " + _proof_label(tr, reason[2])
    if kind == "period":
        return tr("Saklanan dönem kanıtı istenen tarihle aynı değil")
    if kind == "values":
        return tr("Geçerli karşılaştırılabilir değerler eksik veya tutarsız")
    if kind == "quality":
        return tr("Kalite Tam değil") + ": " + tr(str(reason[1])) + " / " + tr(str(reason[2]))
    if kind == "timezone":
        return (tr("Saat dilimi uyuşmuyor") if reason[1] == "mismatch" else tr("Saat dilimi bilinmiyor"))
    if kind == "currency":
        return (tr("Para birimi uyuşmuyor") if reason[1] == "mismatch" else tr("Para birimi bilinmiyor"))
    if kind == "template":
        return (tr("Kısmi/kırpılmış satırlar") if reason[1] == "partial"
                else tr("Sağlayıcı uyarısı") if reason[1] == "provider-warning"
                else tr("Şablon/hesap kullanılamıyor"))
    if kind == "status":
        mapping = {"unavailable": "Kaynak yüklenemedi", "scope-uncertain": "Kapsam belirsiz",
                   "incomplete": "Eksik veya uyarılı sonuç", "sample": "Temsili örnek; gerçek karşılaştırma yok"}
        return tr(mapping.get(reason[1], "Durum doğrulanamadı"))
    return tr("Kanıt doğrulanamadı")


def format_lines(model, tr):
    """Render a compact plain-text panel; all data stays local."""
    lines = []
    if model.get("sample"):
        lines.append(tr("TEMSİLİ · Kapsam ve kalite"))
    else:
        lines.append(tr("Kapsam ve kalite"))
    for row in model.get("sources", []):
        mapping = row.get("local_mapping") or tr("Bilinmiyor")
        lines.append("")
        lines.append(f"{row['source']} · {tr('yerel eşleme (yalnız yerel)')}: {mapping}")
        lines.append(tr("İstenen kapsam") + ": " + tr(row.get("requested_scope", "")))
        lines.append(tr("İstenen tarihler") + ": " +
                     (_dates_text(row.get("requested_prev_dates")) or tr("Uygulanamaz")) + " / " +
                     (_dates_text(row.get("requested_cur_dates")) or tr("Uygulanamaz")))
        lines.append(tr("Sağlayıcının döndürdüğü tarihler") + ": " +
                     _side_text(tr, row.get("prev"), "dates") + " / " +
                     _side_text(tr, row.get("cur"), "dates"))
        if model.get("kind") in ("weekly", "query"):
            lines.append(tr("İstekle ilişkilendirilen dönem kanıtı") + ": " +
                         _side_text(tr, row.get("prev"), "bound-dates") + " / " +
                         _side_text(tr, row.get("cur"), "bound-dates"))
        lines.append(tr("Kalite") + ": " + _side_text(tr, row.get("prev"), "quality") + " / " +
                     _side_text(tr, row.get("cur"), "quality"))
        lines.append(tr("Saat dilimi") + ": " + _side_text(tr, row.get("prev"), "timezone") + " / " +
                     _side_text(tr, row.get("cur"), "timezone"))
        lines.append(tr("Para birimi") + ": " + _side_text(tr, row.get("prev"), "currency", row.get("source")) + " / " +
                     _side_text(tr, row.get("cur"), "currency", row.get("source")))
        row_limit = row.get("row_limit")
        if row_limit == "totals-only":
            limit_text = tr("Yalnız toplam satırı; satır sınırı kanıtı saklanmadı")
        elif row_limit == "5000-requested":
            limit_text = tr("İstenen satır sınırı 5000; dönen satır sayısı ayrı kanıt olarak saklanmadı")
        else:
            limit_text = tr("Kanıt yok")
        warnings = []
        for side in (row.get("prev"), row.get("cur")):
            if not isinstance(side, dict):
                continue
            measurement = side.get("measurement")
            if measurement == "measured-zero":
                warnings.append(tr("Ölçülmüş sıfır (0 gerçek sıfırdır)"))
            elif measurement == "missing-not-zero":
                warnings.append(tr("Eksik/satır yok; sıfır varsayılmadı"))
            elif measurement == "no-rows":
                warnings.append(tr("Satır dönmedi; sıfır varsayılmadı"))
            elif measurement == "unverified-values":
                warnings.append(tr("Değer var; kapsam veya dönem doğrulanmadı"))
            elif measurement == "invalid-values":
                warnings.append(tr("Değer var; geçerli ölçüm olarak yorumlanamaz"))
            quality = side.get("quality")
            if quality == "Uyarılı / doğrulanmadı":
                warnings.append(tr("Eski/uyarılı değer doğrulanmadı; fark verilmez"))
            elif quality == "Eksik":
                warnings.append(tr("Eksik değer bilinmiyor; sıfır değildir"))
            elif quality == "Kapsam belirsiz":
                warnings.append(tr("Kapsam belirsiz; karşılaştırma güvenilir değil"))
            elif quality in ("Eşleşme yok", "Sorgu hatası"):
                warnings.append(tr(str(quality)))
        for detail in row.get("limit_details", ()):
            warnings.append(tr(detail) if isinstance(detail, LocalizedStatus) else detail)
        warnings = list(dict.fromkeys(warnings))
        lines.append(tr("Uyarılar") + ": " + ("; ".join(warnings) if warnings else tr("Uyarı yok")))
        lines.append(tr("Satır sınırı") + ": " + limit_text)
        if row.get("comparison_available"):
            lines.append(tr("Karşılaştırma") + ": " + tr("Hesaplanabilir"))
        else:
            reasons = "; ".join(_reason_text(tr, reason) for reason in row.get("reasons", ()))
            lines.append(tr("Karşılaştırma") + ": " + tr("Hesaplanamadı") + " — " + reasons)
        if row.get("details") and model.get("kind") != "query":
            lines.append(tr("Sağlayıcı/rapor durumu") + ": " + " | ".join(tr(item) if isinstance(item, LocalizedStatus) else str(item) for item in row["details"]))
        elif row.get("details"):
            lines.append(tr("Dönen satırlar") + ": " + " | ".join(tr(item) if isinstance(item, LocalizedStatus) else str(item) for item in row["details"]))
        if row.get("policy_independent"):
            lines.append(tr("Resmî politika kayıtları seçili gelir döneminden bağımsızdır; boş liste güvence değildir."))
    lines.append("")
    notes = model.get("notes", ())
    if "cross-source" in notes:
        lines.append(tr("GA4 mülk, GSC web/final mülk ve AdSense site toplamları farklı kapsam, takvim ve saat dilimindedir; birbirine eklenmez veya eşitlenmez."))
    if "page-exact-join" in notes:
        lines.append(tr("Sayfa raporu yalnız tam URL eşleşmesiyle birleştirilir; farklı host/yol/sorgu ayrıdır ve kaynak değerleri toplanmaz."))
    if "query-returned-rows" in notes:
        lines.append(tr("Sorgu tablosu yalnız dönen üst satırlardır; sayfa/site toplamı değildir."))
    if "publisher-scope" in notes:
        lines.append(tr("AdSense geliri tahminidir; dönemler hesap takvimindedir; kırılımlar birbirine eklenmez."))
    if "technical-separate" in notes:
        lines.append(tr("Teknik tarama tarihi ve kapsamı metrik döneminden bağımsızdır."))
    if "provenance-unknown" in notes:
        lines.append(tr("Yanıttan saklanmayan sağlayıcı tarih/saat dilimi bilgisi Bilinmiyor kalır; tahmin edilmez."))
        if model.get("kind") in ("weekly", "query"):
            lines.append(tr("GA4 ve GSC istek tarihleriyle ilişkilendirilen kanıt dönen tarih değildir; AdSense tam yanıt tarihleri ayrıca doğrulanır."))
    if "zero-not-missing" in notes:
        lines.append(tr("— / Bilinmiyor / satır yok sıfır değildir; 0 ölçülmüş gerçek sıfırdır."))
    return lines


class ScopePanel(ttk.Frame):
    """Compact read-only wrapped panel for loaded local evidence."""

    def __init__(self, parent, model=None, tr=lambda text: text, height=6):
        super().__init__(parent, padding=(2, 2))
        self.tr = tr
        self.model = model or {"sources": [], "notes": []}
        self.text = tk.Text(self, wrap="word", height=height, width=40, state="disabled",
                            font=("Segoe UI", 9))
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._render()
        self._mv_relocalize = self.relocalize

    def set_model(self, model, tr=None):
        if model is not None:
            self.model = model
        if tr is not None:
            self.tr = tr
        self._render()

    def relocalize(self, language):
        from .appearance import translate
        self.tr = lambda text: translate(text, language)
        self._render()

    def _render(self):
        content = "\n".join(format_lines(self.model, self.tr))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", content)
        self.text.configure(state="disabled")


def open_scope_dialog(app, model, title="Kapsam / kalite", parent=None):
    dialog = tk.Toplevel(parent or app)
    dialog.title(app.tr(title))
    dialog.transient(parent or app)
    dialog.geometry(f"{min(800, max(560, app.winfo_screenwidth() - 60))}x{min(560, max(380, app.winfo_screenheight() - 140))}")
    dialog.minsize(520, 320)
    body = ttk.Frame(dialog, padding=10)
    body.pack(fill="both", expand=True)
    panel = ScopePanel(body, model, tr=app.tr, height=10)
    panel.pack(fill="both", expand=True)
    dialog.scope_panel = panel
    ttk.Button(body, text="Kapat", command=dialog.destroy).pack(anchor="e", pady=(6, 0))
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    apply_palette(dialog, getattr(app, "ui_preferences", {}).get("theme", "light"))
    localize(dialog, getattr(app, "ui_preferences", {}).get("language", "tr"))
    return dialog
