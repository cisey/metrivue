"""Exact, local attribution of two valid AdSense site totals (not causality)."""
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import permutations

from . import weekly
import re
from .traffic_loss import property_contains

LABEL = "Gelir farkı analizi"
NOTICE = ("Matematiksel katkılar kesin neden değildir. Üç etkenin tüm sıralamaları "
          "eşit ağırlıklıdır (Shapley); gösterilen değerler yuvarlanmıştır.")
PENDING = "Önce iki dönemin verisini yükleyin."
INCOMPLETE = "Eksik veya uyarılı AdSense verisi; katkı hesaplanamadı."
SCOPE = "Site, para birimi veya dönem doğrulanamadı; katkı hesaplanamadı."
INVALID = "Negatif veya tutarsız değer; katkı hesaplanamadı."
ZERO = "Sıfır sayfa veya reklam gösterimi; oran tanımsız, katkı hesaplanamadı."
TOTAL = "Toplam gelir farkı"
FACTORS = ("Sayfa gösterimi", "Gösterim / sayfa", "Gösterim RPM")
CONTRIBUTION = "Gelire katkı"
SAMPLE_SCOPE = ("sample", "sample", "ACCOUNT_TIME_ZONE")


@dataclass(frozen=True)
class Analysis:
    status: str
    currency: str = ""
    delta: Fraction = None
    previous: tuple = ()
    current: tuple = ()
    contributions: tuple = ()


def _value(value, count=False):
    if isinstance(value, bool):
        return None
    value = weekly.count(value) if count else weekly.metric(value)
    if value is None or value < 0:
        return None
    return Fraction(value)


def _product(factors):
    return factors[0] * factors[1] * factors[2] / 1000


def _shapley(old, new):
    # Each order telescopes from old earnings to new earnings exactly;
    # rational arithmetic avoids cancellation or rounding residuals.
    contributions = [Fraction(0)] * 3
    for order in permutations(range(3)):
        state = list(old)
        for i in order:
            previous = _product(state)
            state[i] = new[i]
            contributions[i] += _product(state) - previous
    return tuple(value / 6 for value in contributions)


def evaluate(pair, profile, dates, sample=False):
    if not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(
            isinstance(t, weekly.Total) for t in pair):
        return Analysis(INCOMPLETE)
    before, after = pair
    if any(t.quality != "Tam" for t in pair):
        return Analysis(INCOMPLETE)
    try:
        spans = weekly.periods(tuple(dates))
        expected = tuple(tuple(d.isoformat() for d in span) for span in spans)
        if sample:
            scope = SAMPLE_SCOPE
        else:
            account, domain = profile.get("ad_account"), profile.get("ad_domain")
            if not all(isinstance(v, str) and v and v == v.strip() for v in (account, domain)):
                return Analysis(SCOPE)
            if not property_contains("sc-domain:" + domain, profile["url"]):
                return Analysis(SCOPE)
            scope = (account, domain, "ACCOUNT_TIME_ZONE")
        if tuple(t.period for t in pair) != expected or any(t.scope != scope for t in pair):
            return Analysis(SCOPE)
    except (TypeError, ValueError, AttributeError, KeyError):
        return Analysis(SCOPE)
    currency = before.currency if isinstance(before.currency, str) and re.fullmatch("[A-Z]{3}", before.currency) else ""
    if not currency or after.currency != currency:
        return Analysis(SCOPE)
    values = tuple(tuple(_value(t.value(i), i != 0) for i in range(3)) for t in pair)
    if any(v is None for row in values for v in row):
        return Analysis(INVALID, currency)
    for revenue, pages, impressions in values:
        if (not pages and impressions) or (not impressions and revenue):
            return Analysis(INVALID, currency)
    delta = values[1][0] - values[0][0]
    if any(not pages or not impressions for _, pages, impressions in values):
        # Known earnings delta, but no arbitrary rate at undefined denominators.
        return Analysis(ZERO, currency, delta)
    old, new = tuple((pages, impressions / pages, revenue * 1000 / impressions)
                     for revenue, pages, impressions in values)
    return Analysis("Tam", currency, delta, old, new, _shapley(old, new))


def display(value, currency="", signed=False):
    if value is None:
        return "-"
    if value == 0:
        return "0" + (" " + currency if currency else "")
    with localcontext() as ctx:
        ctx.prec = 12
        decimal = Decimal(value.numerator) / Decimal(value.denominator)
        # Significant figures, including tiny nonzero amounts and large values.
        number = format(decimal, "+.9g" if signed else ".9g")
        if "e" not in number.lower() and "." in number:
            number = number.rstrip("0").rstrip(".")
    return number + (" " + currency if currency else "")


def rows(analysis, tr):
    lines = []
    for i, label in enumerate(FACTORS):
        unit = analysis.currency if i == 2 else ""
        old = analysis.previous[i] if analysis.previous else None
        new = analysis.current[i] if analysis.current else None
        value = analysis.contributions[i] if analysis.contributions else None
        lines.append((tr(label), display(old, unit), display(new, unit),
                      display(value, analysis.currency, signed=True)))
    lines.append((tr(TOTAL), "-", "-", display(analysis.delta, analysis.currency, signed=True)))
    return lines
