"""Offline, descriptive signals for one exact Monitor series at a time."""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from statistics import median

from . import weekly
from .change_comparison import project_results
from .formatting import currency_code
from .tracking import metric_identity, stamp, utcnow

GA = "GA4 · "
SEARCH = "GSC · web/final · PT"
NEED = "Son dönem ve öncesinde dört ardışık, eşit uzunlukta tam hafta dönemi gerekir."
OVERLAP = "Dönemler çakışıyor veya arada boşluk var."
INVALID = "Dönem, kayıt zamanı veya değer doğrulanamadı."
RECENT = "Dönem henüz tamamlanmamış veya çok erken kaydedilmiş."
SMALL = "Dört dönemin en az üçü pozitif olmalı. Medyan en az 20 sayım veya 5 para birimi olmalı."
UNVERIFIED = "Sayfa kaydının API kalitesi bilinmiyor. Doğrulanmış haftalık mülk toplamını kullanın."


@dataclass(frozen=True)
class Signal:
    state: str
    start: str = ""
    end: str = ""
    first: str = ""
    last: str = ""
    current: Decimal = None
    center: Decimal = None
    mad: Decimal = None
    threshold: Decimal = None


def evaluate(source, unit, points, today=None):
    """Never fall back to a better-looking older window. Dates are inclusive."""
    today = today or weekly.utc_day()
    money = source == "AdSense"
    if source.startswith("GSC API"):
        # The original table did not retain the byPage envelope or row-limit flags.
        return Signal(UNVERIFIED)
    if not (money and currency_code(unit) or source.startswith(GA) and unit == "oturum"
            or (source == SEARCH or source.startswith("GSC CSV · ")) and unit == "tıklama"):
        return Signal(INVALID)
    timeline = []
    try:
        for start, end, value, imported in points:
            a, b = date.fromisoformat(start), date.fromisoformat(end)
            if a > b or (start, end) != (a.isoformat(), b.isoformat()):
                return Signal(INVALID)
            timeline.append((a, b, value, imported))
        if not timeline:
            return Signal(NEED)
        timeline.sort(key=lambda row: (row[1], row[0]))
        start, end = timeline[-1][:2]
        days = (end - start).days + 1
        if days % 7:
            return Signal(NEED)
        window = [row for row in timeline if (end - row[1]).days < 5 * days]
        values = []
        for index, (a, b, raw, imported) in enumerate(reversed(window)):
            if index > 4 or (b - a).days + 1 != days or (end - b).days != index * days:
                return Signal(OVERLAP)
            instant = datetime.fromisoformat(imported)
            if instant.tzinfo is None:
                return Signal(INVALID)
            saved = instant.astimezone(timezone.utc).date()
            if saved > today or (saved - b).days < (3 if money else 4):
                return Signal(RECENT)
            number = weekly.metric(raw) if money else weekly.count(raw)
            if number is None or number < 0 or number > Decimal("1e18"):
                return Signal(INVALID)
            values.append(number)
    except (ValueError, TypeError, ArithmeticError):
        return Signal(INVALID)
    if len(values) != 5:
        return Signal(NEED)
    current, *reference = values
    center = median(reference)
    if center < (5 if money else 20) or sum(v > 0 for v in reference) < 3:
        return Signal(SMALL)
    mad = median(abs(v - center) for v in reference)
    threshold = max(center * Decimal("0.30"), mad * 3, Decimal(1 if money else 10))
    delta = current - center
    state = "Eşik altında"
    if abs(delta) >= threshold:
        state = "Düşüş sinyali" if delta < 0 else "Artış sinyali"
    return Signal(state, start.isoformat(), end.isoformat(), window[0][0].isoformat(),
                  window[-2][1].isoformat(), current, center, mad, threshold)


def save_totals(history, profile, results, dates):
    """Explicit save of already loaded, proven normal weekly pairs. No provider I/O."""
    pairs = project_results(results, profile, dates)
    imported = stamp(utcnow())
    rows, saved = [], []
    for provider, pair in pairs.items():
        if any(item.quality != "Tam" for item in pair):
            continue
        if provider == "GA4":
            source, resource, unit, index = GA + pair[0].scope[3], profile["ga"], "oturum", 1
        elif provider == "GSC":
            source, resource, unit, index = SEARCH, profile["sc"], "tıklama", 0
        else:
            source, resource, unit, index = "AdSense", profile["ad_domain"], pair[0].currency, 0
        if any(item.value(index) < 0 for item in pair):
            continue
        saved.append(provider)
        for item in pair:
            rows.append((metric_identity(profile, source), source, resource, *item.period, unit,
                         str(item.value(index)), imported))
    if rows:
        with history.db() as con:
            con.executemany("INSERT OR REPLACE INTO metrics VALUES (?,?,?,?,?,?,?,?)", rows)
    return tuple(saved)
