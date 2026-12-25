"""Profile-scoped, opt-in KPI targets on completed weekly periods. Offline only."""
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import re

from . import alerts, weekly

SPECS = (
    ("ga_sessions", "GA4", 1, "GA4 · Oturum", "count", "at_least"),
    ("gsc_clicks", "GSC", 0, "GSC · Tıklama", "count", "at_least"),
    ("gsc_impressions", "GSC", 1, "GSC · Gösterim", "count", "at_least"),
    ("gsc_ctr", "GSC", 2, "GSC · CTR", "percent", "at_least"),
    ("gsc_position", "GSC", 3, "GSC · Ort. sıra", "position", "at_most"),
    ("adsense_earnings", "AdSense", 0, "AdSense · Tahmini gelir", "currency", "at_least"),
)
BY_KEY = {spec[0]: spec for spec in SPECS}
DIRECTIONS = ("at_least", "at_most")
SYMBOLS = {"at_least": "≥", "at_most": "≤"}
TARGET_ERROR = "Hedef sıfır veya pozitif, sonlu bir sayı olmalı."
POSITION_ERROR = "Ortalama sıra hedefi en az 1 olmalı."
CTR_ERROR = "CTR hedefi %0 ile %100 arasında olmalı."
COUNT_ERROR = "Sayım hedefi tam sayı olmalı."
LIMIT_ERROR = "Hedef çok büyük, çok küçük veya çok uzun."
CURRENCY_ERROR = "AdSense hedefi için güncel sonuçta bilinen para birimi gerekli."
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
TEXT_RE = re.compile(r"^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$")
MAX_INTEGER_EXPONENT = 18
MIN_DECIMAL_EXPONENT = -12
MAX_FRACTION_DIGITS = 12
MAX_TARGET_LENGTH = 32


def _fmt(value):
    if value is None:
        return "—"
    if not value.is_finite():
        return "—"
    if value.is_zero():
        return "0"
    if value.copy_abs() < Decimal("0.01"):
        return format(value.normalize(), ".4g")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _canonical_fixed(value):
    """Serialize an accepted target losslessly as a bounded fixed decimal string."""
    if not value.is_finite() or value < 0:
        raise ValueError(TARGET_ERROR)
    if value.is_zero():
        return "0"
    if not (MIN_DECIMAL_EXPONENT <= value.adjusted() <= MAX_INTEGER_EXPONENT):
        raise ValueError(LIMIT_ERROR)
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if not text or text == "-0":
        text = "0"
    fraction = text.partition(".")[2]
    if len(text) > MAX_TARGET_LENGTH or len(fraction) > MAX_FRACTION_DIGITS:
        raise ValueError(LIMIT_ERROR)
    return text


def format_target(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        raise ValueError(TARGET_ERROR)
    try:
        decimal = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(TARGET_ERROR) from exc
    return _canonical_fixed(decimal)


def parse_target(raw):
    """Return a nonnegative finite Decimal target; blank is off/None; zero is explicit."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(TARGET_ERROR)
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if len(text) > MAX_TARGET_LENGTH:
            raise ValueError(LIMIT_ERROR)
        if not TEXT_RE.fullmatch(text):
            raise ValueError(TARGET_ERROR)
        try:
            value = Decimal(text.replace(",", "."))
        except InvalidOperation as exc:
            raise ValueError(TARGET_ERROR) from exc
    elif isinstance(raw, (int, float, Decimal)):
        try:
            value = raw if isinstance(raw, Decimal) else Decimal(str(raw))
        except InvalidOperation as exc:
            raise ValueError(TARGET_ERROR) from exc
    else:
        raise ValueError(TARGET_ERROR)
    return Decimal(_canonical_fixed(value))


def parse_goal(metric, raw_target, direction=None, currency=""):
    """Validate one goal. A blank target means remove/off and returns None."""
    if metric not in BY_KEY:
        raise ValueError(TARGET_ERROR)
    key, source, _, _, kind, default_direction = BY_KEY[metric]
    target = parse_target(raw_target)
    if direction is None:
        direction = default_direction
    if direction not in DIRECTIONS:
        raise ValueError(TARGET_ERROR)
    if target is None:
        return None
    if kind == "count" and "." in format_target(target):
        raise ValueError(COUNT_ERROR)
    if kind == "position" and target < 1:
        raise ValueError(POSITION_ERROR)
    if kind == "percent" and target > 100:
        raise ValueError(CTR_ERROR)
    if kind == "currency":
        if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
            raise ValueError(CURRENCY_ERROR)
    else:
        currency = ""
    return {"target": target, "direction": direction, "currency": currency}


def load_goals(rows):
    """Defensively load stored goal rows, skipping corrupt entries."""
    out = {}
    if not isinstance(rows, (list, tuple)):
        return out
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 4:
            continue
        metric, raw_target, direction, currency = row[:4]
        if metric not in BY_KEY:
            continue
        spec = BY_KEY[metric]
        try:
            target = parse_target(raw_target)
        except ValueError:
            continue
        if target is None:
            continue
        if direction not in DIRECTIONS:
            direction = spec[5]
        if spec[4] == "count" and "." in format_target(target):
            continue
        if spec[4] == "position" and target < 1:
            continue
        if spec[4] == "percent" and target > 100:
            continue
        if spec[4] == "currency":
            if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
                currency = ""
        else:
            currency = ""
        out[metric] = {"target": target, "direction": direction, "currency": currency}
    return out


def _value_text(value, kind, currency=""):
    if value is None:
        return "—"
    if kind == "percent":
        return _fmt(value) + "%"
    if kind == "currency":
        return _fmt(value) + (" " + currency if currency else " ?")
    return _fmt(value)


def _target_text(value, kind, currency=""):
    if value is None:
        return "—"
    text = format_target(value)
    if kind == "percent":
        return text + "%"
    if kind == "currency":
        return text + (" " + currency if currency else " ?")
    return text


def evaluate(profile, dates, results, saved, today=None):
    """Evaluate saved targets without network calls on equal, completed periods.

    Missing/incomplete values, unmapped scope, unknown currency and currency
    mismatches never count as reached. A real zero is compared as zero.
    """
    if not isinstance(saved, Mapping) or not saved:
        return []
    if not isinstance(profile, Mapping) or not profile or not isinstance(results, Mapping):
        return []
    valid_dates = False
    period_text = "—"
    if (isinstance(dates, (tuple, list)) and len(dates) == 4
            and all(isinstance(day, str) for day in dates)):
        period_text = f"{dates[2]} – {dates[3]}"
        try:
            weekly.periods(tuple(dates), today=today)
            valid_dates = True
        except (ValueError, TypeError, OverflowError):
            valid_dates = False
    out = []
    for metric, _, _, _, kind, default_direction in SPECS:
        raw_goal = saved.get(metric)
        if not isinstance(raw_goal, Mapping):
            continue
        direction = raw_goal.get("direction", default_direction)
        if direction not in DIRECTIONS:
            direction = default_direction
        row = {
            "metric": metric,
            "label": BY_KEY[metric][3],
            "direction": direction,
            "target": None,
            "current": None,
            "currency": raw_goal.get("currency", "") if kind == "currency" else "",
            "value_text": "—",
            "target_text": "—",
            "period": period_text,
            "status": "Eksik",
            "reached": None,
        }
        out.append(row)
        if kind == "currency" and not (
                isinstance(row["currency"], str) and CURRENCY_RE.fullmatch(row["currency"])):
            try:
                target = parse_target(raw_goal.get("target"))
            except ValueError:
                target = None
            if target is not None:
                row["target"] = target
                row["target_text"] = format_target(target) + " ?"
            row["status"] = "Para birimi bilinmiyor"
            continue
        try:
            parsed_goal = parse_goal(metric, raw_goal.get("target"), direction, row["currency"])
        except ValueError:
            row["status"] = "Hedef geçersiz"
            continue
        if parsed_goal is None:
            row["status"] = "Eksik"
            continue
        target = parsed_goal["target"]
        row["target"] = target
        row["target_text"] = _target_text(target, kind, parsed_goal["currency"])
        if not valid_dates:
            row["status"] = "Dönem tamamlanmadı veya geçersiz"
            continue
        source = BY_KEY[metric][1]
        index = BY_KEY[metric][2]
        if not alerts._resource_scope_id(profile, source):
            row["status"] = "Kapsam dışı"
            continue
        pair = results.get(source)
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            row["status"] = "Eksik"
            continue
        before, after = pair
        if not (isinstance(before, weekly.Total) and isinstance(after, weekly.Total)):
            row["status"] = "Eksik"
            continue
        if not isinstance(before.values, (tuple, list)) or not isinstance(after.values, (tuple, list)):
            row["status"] = "Eksik"
            continue
        if before.quality != "Tam" or after.quality != "Tam":
            row["status"] = "Kapsam belirsiz" if "Kapsam belirsiz" in (before.quality, after.quality) else "Eksik"
            continue
        if kind == "currency":
            stored_currency = parsed_goal["currency"]
            current_cur, previous_cur = after.currency, before.currency
            if (not isinstance(current_cur, str) or not CURRENCY_RE.fullmatch(current_cur)
                    or not isinstance(previous_cur, str) or not CURRENCY_RE.fullmatch(previous_cur)):
                row["status"] = "Para birimi bilinmiyor"
                continue
            if current_cur != previous_cur or current_cur != stored_currency:
                row["status"] = "Para birimi uyuşmaz"
                continue
            row["currency"] = current_cur
        elif before.currency != "" or after.currency != "":
            row["status"] = "Para birimi uyuşmaz"
            continue
        raw_old, raw_new = before.value(index), after.value(index)
        if (raw_old is None or raw_new is None
                or isinstance(raw_old, bool) or isinstance(raw_new, bool)):
            row["status"] = "Eksik"
            continue
        parser = weekly.count if kind == "count" else weekly.metric
        old, new = parser(raw_old), parser(raw_new)
        if old is None or new is None:
            row["status"] = "Eksik"
            continue
        if kind == "percent" and not (Decimal("0") <= new <= Decimal("100")):
            row["status"] = "Eksik"
            continue
        if kind == "position" and new < 1:
            row["status"] = "Eksik"
            continue
        row["current"] = new
        row["value_text"] = _value_text(new, kind, row["currency"])
        row["target_text"] = _target_text(target, kind, row["currency"])
        reached = new >= target if direction == "at_least" else new <= target
        row["reached"] = reached
        row["status"] = "Hedefe ulaşıldı" if reached else "Hedefe ulaşılmadı"
    return out


def sample_profile():
    return {
        "_id": "sample",
        "name": "TEMSİLİ",
        "url": "https://pilot.example/",
        "sc": "sc-domain:pilot.example",
        "ga": "properties/1",
        "ad_account": "accounts/pub-1",
        "ad_domain": "pilot.example",
    }


def sample_goals():
    return {
        "gsc_clicks": {"target": Decimal("200"), "direction": "at_least", "currency": ""},
        "gsc_position": {"target": Decimal("8"), "direction": "at_most", "currency": ""},
        "adsense_earnings": {"target": Decimal("20"), "direction": "at_least", "currency": "USD"},
    }
