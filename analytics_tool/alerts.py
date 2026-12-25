"""Local, opt-in weekly threshold alerts and deduplicated technical event helpers."""
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re

from . import weekly
from .technical import scoped
from .traffic_loss import property_contains

METRIC_SPECS = (
    ("ga_sessions", "GA4", 1, "GA4 · Oturum"),
    ("gsc_clicks", "GSC", 0, "GSC · Tıklama"),
    ("adsense_earnings", "AdSense", 0, "AdSense · Tahmini gelir"),
)
DEFAULT_RULES = {
    "enabled": False,
    "ga_sessions": Decimal("20"),
    "gsc_clicks": Decimal("20"),
    "adsense_earnings": Decimal("30"),
}
RULE_KEYS = tuple(spec[0] for spec in METRIC_SPECS)
TECH_EVENT_KINDS = ("HTTP değişti", "Yeni bulgu", "Artık gözlenmedi")
THRESHOLD_ERROR = "Eşik %0 ile %100 arasında olmalı (boş = kapalı)."


def sanitize_text(text, limit=280):
    collapsed = re.sub(r"[\r\n\t]+", " ", str(text))
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    return cleaned[:limit]


def format_threshold(value):
    if value is None:
        return ""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def parse_threshold(raw):
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(THRESHOLD_ERROR)
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if not re.fullmatch(r"\d+(?:[.,]\d{1,2})?", text):
            raise ValueError(THRESHOLD_ERROR)
        try:
            value = Decimal(text.replace(",", "."))
        except InvalidOperation as exc:
            raise ValueError(THRESHOLD_ERROR) from exc
    elif isinstance(raw, (int, float, Decimal)):
        try:
            value = raw if isinstance(raw, Decimal) else Decimal(str(raw))
        except InvalidOperation as exc:
            raise ValueError(THRESHOLD_ERROR) from exc
        if not value.is_finite():
            raise ValueError(THRESHOLD_ERROR)
    else:
        raise ValueError(THRESHOLD_ERROR)
    if not (Decimal("0") < value <= Decimal("100")):
        raise ValueError(THRESHOLD_ERROR)
    return Decimal(format_threshold(value))


def normalize_rules(raw, strict=False):
    if raw is None:
        return dict(DEFAULT_RULES)
    if not isinstance(raw, Mapping):
        if strict:
            raise ValueError(THRESHOLD_ERROR)
        return dict(DEFAULT_RULES)
    enabled_raw = raw.get("enabled", False)
    if strict:
        if not isinstance(enabled_raw, bool):
            raise ValueError(THRESHOLD_ERROR)
        enabled = enabled_raw
    else:
        enabled = bool(enabled_raw)
    out = {"enabled": enabled}
    for key in RULE_KEYS:
        val = raw.get(key)
        if strict:
            out[key] = parse_threshold(val)
        else:
            try:
                out[key] = parse_threshold(val)
            except ValueError:
                out[key] = None
    return out


def metric_dedup_key(rule_key, resource_id, dates, currency=""):
    payload = ["metric", rule_key, resource_id, *dates, currency]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()


def tech_dedup_key(url, old_utc, cur_utc, kind, msg):
    payload = ["tech", url, old_utc, cur_utc, kind, msg]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()


def _utc_iso(value):
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError, OverflowError):
        return None
    if instant.tzinfo is None:
        return None
    return instant.astimezone(timezone.utc).isoformat(timespec="seconds")


def _resource_scope_id(profile, source):
    if source == "GA4":
        ga = (profile.get("ga") or "").strip()
        return ga or None
    if source == "GSC":
        sc = (profile.get("sc") or "").strip()
        if not sc:
            return None
        try:
            return sc if property_contains(sc, profile.get("url", "")) else None
        except (ValueError, TypeError):
            return None
    if source == "AdSense":
        acct = (profile.get("ad_account") or "").strip()
        dom = (profile.get("ad_domain") or "").strip()
        if not (acct and dom):
            return None
        try:
            return f"{acct}::{dom}" if property_contains("sc-domain:" + dom, profile.get("url", "")) else None
        except (ValueError, TypeError):
            return None
    return None


def _fmt_num(value):
    if value.copy_abs() < Decimal("0.01") and not value.is_zero():
        return format(value.normalize(), ".3g")
    text = format(value, ".2f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def evaluate_weekly_alerts(profile, dates, results, rules, today=None):
    """Evaluate opt-in drop thresholds strictly on complete, equal-scope totals."""
    if not profile or not isinstance(rules, Mapping) or not rules.get("enabled") or not isinstance(results, Mapping):
        return []
    if not isinstance(dates, (tuple, list)) or len(dates) != 4 or not all(isinstance(d, str) for d in dates):
        return []
    try:
        weekly.periods(tuple(dates), today=today)
    except (ValueError, TypeError):
        return []

    events = []
    for rule_key, source, index, label in METRIC_SPECS:
        try:
            threshold = parse_threshold(rules.get(rule_key))
        except ValueError:
            continue
        if threshold is None:
            continue
        res_id = _resource_scope_id(profile, source)
        if not res_id:
            continue
        pair = results.get(source)
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            continue
        before, after = pair
        if not (isinstance(before, weekly.Total) and isinstance(after, weekly.Total)):
            continue
        if before.quality != "Tam" or after.quality != "Tam":
            continue
        if source == "AdSense":
            if (not isinstance(before.currency, str) or not re.fullmatch(r"[A-Z]{3}", before.currency)
                    or before.currency != after.currency):
                continue
            currency = before.currency
        else:
            if before.currency != "" or after.currency != "":
                continue
            currency = ""
        raw_old, raw_new = before.value(index), after.value(index)
        if raw_old is None or raw_new is None or isinstance(raw_old, bool) or isinstance(raw_new, bool):
            continue
        parser = weekly.metric if source == "AdSense" else weekly.count
        old, new = parser(raw_old), parser(raw_new)
        if old is None or new is None or old <= 0:
            continue
        delta, pct = weekly.difference(before, after, index)
        if delta is None or pct is None:
            continue
        pct_dec = (new - old) * Decimal(100) / old
        if pct_dec > -threshold:
            continue
        old_fmt = f"{_fmt_num(old)} {currency}".strip()
        new_fmt = f"{_fmt_num(new)} {currency}".strip()
        pct_fmt = format(pct_dec, "+.2f").rstrip("0").rstrip(".")
        thr_fmt = format_threshold(threshold)
        summary = sanitize_text(
            f"{old_fmt} → {new_fmt} ({pct_fmt}%, eşik ≥ %{thr_fmt}) · {dates[0]}..{dates[1]} / {dates[2]}..{dates[3]}"
        )
        events.append({
            "dedup_key": metric_dedup_key(rule_key, res_id, dates, currency),
            "event_time": dates[3],
            "kind": "Eşik uyarısı",
            "source": label,
            "target": res_id,
            "summary": summary,
            "period_start": dates[2],
            "period_end": dates[3],
        })
    return events


def extract_technical_events(profile, observations):
    """Build deduplicated technical events strictly from comparable exact-URL scans."""
    if not profile or not profile.get("url"):
        return []
    from .tracking import baseline, changes

    seen_by_url = {}
    events = []
    for row in observations:
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if not isinstance(url, str) or scoped(profile["url"], url) != url:
            continue
        cur_utc = _utc_iso(row.get("scanned"))
        if not cur_utc:
            continue
        seen = seen_by_url.setdefault(url, [])
        old = baseline(seen, row)
        seen.append(row)
        if old is None:
            continue
        old_utc = _utc_iso(old.get("scanned"))
        if not old_utc or old_utc >= cur_utc:
            continue
        for kind, msg in changes(old, row):
            if kind not in TECH_EVENT_KINDS:
                continue
            events.append({
                "dedup_key": tech_dedup_key(url, old_utc, cur_utc, kind, msg),
                "event_time": cur_utc,
                "kind": "Teknik olay",
                "source": kind,
                "target": url,
                "summary": sanitize_text(f"{kind}: {msg} (önceki: {old_utc[:10]})"),
                "period_start": cur_utc[:10],
                "period_end": cur_utc[:10],
            })
    return events


def demo_events(dates):
    """Pure in-memory synthetic events for WeeklyWindow(sample=True)."""
    p0, p1, c0, c1 = dates
    return [
        {
            "dedup_key": "sample-metric",
            "event_time": c1,
            "kind": "Eşik uyarısı",
            "source": "GSC · Tıklama",
            "target": "sc-domain:pilot.example",
            "summary": f"TEMSİLİ · 500 → 350 (-30%, eşik ≥ %20) · {p0}..{p1} / {c0}..{c1}",
            "period_start": c0,
            "period_end": c1,
        },
        {
            "dedup_key": "sample-tech",
            "event_time": f"{c0}T09:00:00+00:00",
            "kind": "Teknik olay",
            "source": "Yeni bulgu",
            "target": "https://pilot.example/rehber",
            "summary": f"TEMSİLİ · Yeni bulgu: Meta noindex sinyali (önceki: {p0})",
            "period_start": c0,
            "period_end": c0,
        },
    ]
