"""Local, opt-in weekly threshold alerts and deduplicated technical event helpers."""
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re

from SiteHealth import validate_http_url

from . import weekly
from .technical import scoped
from .traffic_loss import property_contains

METRIC_SPECS = (
    ("ga_sessions", "GA4", 1, "GA4 · Oturum"),
    ("gsc_clicks", "GSC", 0, "GSC · Tıklama"),
    ("adsense_earnings", "AdSense", 0, "AdSense · Tahmini gelir"),
)
LABEL_TO_SOURCE = {label: source for _, source, _, label in METRIC_SPECS}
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


def _parse_enabled(raw, strict=False):
    if isinstance(raw, bool):
        return raw
    if strict:
        raise ValueError(THRESHOLD_ERROR)
    if isinstance(raw, int):
        return bool(raw) if raw in (0, 1) else False
    return False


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
    scaled = value * Decimal(100)
    if scaled != scaled.to_integral_value():
        raise ValueError(THRESHOLD_ERROR)
    return Decimal(format_threshold(value))


def normalize_rules(raw, strict=False):
    if raw is None:
        return dict(DEFAULT_RULES)
    if not isinstance(raw, Mapping):
        if strict:
            raise ValueError(THRESHOLD_ERROR)
        return dict(DEFAULT_RULES)
    enabled = _parse_enabled(raw.get("enabled", False), strict=strict)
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


def _utc_instant(value):
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if instant.tzinfo is None or instant.utcoffset() is None:
            return None
        return instant.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def _resource_scope_id(profile, source):
    if not isinstance(profile, Mapping):
        return None
    raw_url = profile.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    url = raw_url.strip()
    try:
        validate_http_url(url)
    except (ValueError, TypeError):
        return None
    if source == "GA4":
        ga = profile.get("ga")
        if not isinstance(ga, str):
            return None
        ga = ga.strip()
        return ga if re.fullmatch(r"properties/[0-9]+", ga) else None
    if source == "GSC":
        sc = profile.get("sc")
        if not isinstance(sc, str):
            return None
        sc = sc.strip()
        if not sc:
            return None
        if sc.startswith("sc-domain:") and ".." in sc[len("sc-domain:"):]:
            return None
        try:
            return sc if property_contains(sc, url) else None
        except (ValueError, TypeError):
            return None
    if source == "AdSense":
        acct = profile.get("ad_account")
        dom = profile.get("ad_domain")
        if not isinstance(acct, str) or not isinstance(dom, str):
            return None
        acct, dom = acct.strip(), dom.strip()
        if (not re.fullmatch(r"accounts/pub-[0-9]+", acct)
                or not re.fullmatch(r"[a-zA-Z0-9.-]+", dom)
                or dom.startswith(".") or dom.endswith(".") or ".." in dom):
            return None
        try:
            return f"{acct}::{dom}" if property_contains("sc-domain:" + dom, url) else None
        except (ValueError, TypeError):
            return None
    return None


def event_matches_profile(profile, event):
    """Return True only when an alert event belongs to the profile's current scope."""
    if not isinstance(profile, Mapping) or not isinstance(event, Mapping):
        return False
    kind = event.get("kind")
    if kind == "Eşik uyarısı":
        source = LABEL_TO_SOURCE.get(event.get("source"))
        expected = _resource_scope_id(profile, source) if source else None
        return bool(expected) and event.get("target") == expected
    if kind == "Teknik olay":
        url = event.get("target")
        base = profile.get("url")
        return (isinstance(url, str) and isinstance(base, str) and bool(base.strip())
                and scoped(base, url) == url)
    return False


def _fmt_num(value):
    if value.is_zero():
        return "0"
    if value.copy_abs() < Decimal("0.01"):
        return format(value.normalize(), ".3g")
    text = format(value, ".2f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _fmt_pct(value):
    rounded = value.quantize(Decimal("0.01"))
    if rounded.is_zero():
        return "0"
    return format(rounded, "+.2f").rstrip("0").rstrip(".")


def evaluate_weekly_alerts(profile, dates, results, rules, today=None):
    """Evaluate opt-in drop thresholds strictly on complete, equal-scope totals."""
    if (not isinstance(profile, Mapping) or not profile or not isinstance(rules, Mapping)
            or not _parse_enabled(rules.get("enabled"), strict=False) or not isinstance(results, Mapping)):
        return []
    if not isinstance(dates, (tuple, list)) or len(dates) != 4 or not all(isinstance(d, str) for d in dates):
        return []
    try:
        weekly.periods(tuple(dates), today=today)
    except (ValueError, TypeError, OverflowError):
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
        if not isinstance(before.values, (tuple, list)) or not isinstance(after.values, (tuple, list)):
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
        delta = new - old
        pct_dec = delta * Decimal(100) / old
        if not pct_dec.is_finite() or pct_dec > -threshold:
            continue
        old_fmt = f"{_fmt_num(old)} {currency}".strip()
        new_fmt = f"{_fmt_num(new)} {currency}".strip()
        pct_fmt = _fmt_pct(pct_dec)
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


def _valid_observation(row, base_url):
    if not isinstance(row, Mapping):
        return False
    url = row.get("url")
    if not isinstance(url, str) or scoped(base_url, url) != url:
        return False
    status = row.get("status")
    if status is not None and (not isinstance(status, int) or isinstance(status, bool)):
        return False
    error = row.get("error", "")
    if error is not None and not isinstance(error, str):
        return False
    if "issues" not in row or not isinstance(row["issues"], (list, tuple)):
        return False
    if not all(isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[1], str) for item in row["issues"]):
        return False
    html_checked = row.get("html_checked", False)
    if html_checked is not None and not isinstance(html_checked, bool):
        return False
    html_complete = row.get("html_complete", True)
    if not isinstance(html_complete, bool):
        return False
    return True


def extract_technical_events(profile, observations):
    """Build deduplicated technical events strictly from comparable exact-URL scans."""
    if not isinstance(profile, Mapping) or not isinstance(profile.get("url"), str) or not profile.get("url").strip():
        return []
    from .tracking import baseline, changes

    base_url = profile["url"].strip()
    scans_by_url = {}
    for row in observations:
        if not _valid_observation(row, base_url):
            continue
        instant = _utc_instant(row.get("scanned"))
        if instant is None:
            continue
        slots = scans_by_url.setdefault(row["url"], {})
        slots[instant] = None if instant in slots else row

    events = []
    for url, slots in scans_by_url.items():
        ordered = sorted(
            ((instant, row) for instant, row in slots.items() if row is not None),
            key=lambda item: item[0],
        )
        seen = []
        for instant, row in ordered:
            old = baseline(seen, row)
            seen.append(row)
            if old is None:
                continue
            old_instant = _utc_instant(old.get("scanned"))
            if old_instant is None or old_instant >= instant:
                continue
            cur_utc = instant.isoformat()
            old_utc = old_instant.isoformat()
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
