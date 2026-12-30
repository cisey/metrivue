"""Offline, exact two-factor interpretation of GSC clicks, not causality."""
from dataclasses import dataclass
from fractions import Fraction

from . import weekly
from .traffic_loss import property_contains
from .revenue_change import display

LABEL = "Arama farkı analizi"
NOTICE = ("Matematiksel gösterim ve CTR katkıları neden kanıtı değildir; ortalama sıra yalnız gözlemdir. "
          "Gösterilen değerler yuvarlanmıştır.")
PENDING = "Önce iki dönemin verisini yükleyin."
INCOMPLETE = "Eksik veya uyarılı Search Console verisi; katkı hesaplanamadı."
SCOPE = "Search Console mülkü veya dönem doğrulanamadı; katkı hesaplanamadı."
INVALID = "Tutarsız tıklama, gösterim veya CTR; katkı hesaplanamadı."
ZERO = "Sıfır gösterim: CTR tanımsız; katkı hesaplanamadı."
FACTORS = ("Gösterim", "CTR")
POSITION = "Ort. sıra (yalnız gözlem)"
TOTAL = "Toplam tıklama farkı"
CONTRIBUTION = "Tıklamaya katkı"
PAGE_UNAVAILABLE = "Aynı mülk/döneme ait seçili Google sayfa karşılaştırması yok."
PAGE_NOTICE = "Seçili sayfa (yalnız dönen satır; site toplamı değildir)"
QUERY_NOTICE = "Seçili sorgu (yalnız dönen satır; sayfa/site toplamı değildir)"
SAMPLE_SCOPE = ("sample", "web", "final", "byProperty", "PT", "overall")


@dataclass(frozen=True)
class Analysis:
    status: str
    old: tuple = ()
    new: tuple = ()
    delta: Fraction = None
    contributions: tuple = ()


def _value(v, integer=False):
    n = weekly.count(v) if integer else weekly.metric(v)
    if n is None or n < 0:
        return None
    return Fraction(n)


def compare_values(old, new, ctr_percent=True):
    """Compute exact contributions from measured counts; sanity-check provider CTR."""
    parsed = []
    for row in (old, new):
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            return Analysis(INCOMPLETE)
        c, i, r = (_value(row[0], True), _value(row[1], True), _value(row[2]))
        if c is None or i is None or r is None:
            return Analysis(INCOMPLETE if any(v is None for v in row[:3]) else INVALID)
        if ctr_percent:
            r /= 100
        if c > i or not 0 <= r <= 1 or (not i and r):
            return Analysis(INVALID)
        exact = c / i if i else None
        # API CTR is a floating-point ratio, not the basis of the identity.
        if exact is not None and abs(r - exact) > Fraction(1, 10**8):
            return Analysis(INVALID)
        pos = _value(row[3]) if len(row) > 3 else None
        if pos is not None and pos < 1:
            pos = None
        parsed.append((c, i, exact, pos))
    a, b = parsed
    delta = b[0] - a[0]
    if a[2] is None or b[2] is None:
        return Analysis(ZERO, a, b, delta)
    contributions = ((b[1] - a[1]) * (a[2] + b[2]) / 2,
                     (b[2] - a[2]) * (a[1] + b[1]) / 2)
    return Analysis("Tam", a, b, delta, contributions)


def evaluate(pair, profile, dates, sample=False):
    if not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(isinstance(t, weekly.Total) for t in pair):
        return Analysis(INCOMPLETE)
    # Position is independent observational data. Only its absence may leave
    # the prior weekly quality incomplete while click/impression attribution is valid.
    for t in pair:
        if t.quality == "Tam":
            continue
        if not (t.quality == "Eksik" and isinstance(t.values, (tuple, list))
                and len(t.values) == 4 and t.values[3] is None
                and all(v is not None for v in t.values[:3])):
            return Analysis(INCOMPLETE)
    try:
        expected = tuple(tuple(d.isoformat() for d in span) for span in weekly.periods(tuple(dates)))
        scope = SAMPLE_SCOPE if sample else (profile["sc"], "web", "final", "byProperty", "PT", "overall")
        if not sample and (not profile["sc"] or not property_contains(profile["sc"], profile["url"])):
            return Analysis(SCOPE)
        if tuple(t.period for t in pair) != expected or any(t.scope != scope or t.currency for t in pair):
            return Analysis(SCOPE)
        if any(not isinstance(t.values, (tuple, list)) for t in pair):
            return Analysis(INVALID)
    except (AttributeError, KeyError, TypeError, ValueError):
        return Analysis(SCOPE)
    return compare_values(*[tuple(t.value(i) for i in range(4)) for t in pair])


def _show(x, signed=False, percent=False):
    if x is None:
        return "—"
    return display(x * 100 if percent else x, signed=signed) + ("%" if percent else "")


def rows(result, tr):
    a, b = result.old, result.new
    output = []
    for i, label in enumerate(FACTORS):
        output.append((tr(label), _show(a[i+1] if a else None, percent=i == 1),
                       _show(b[i+1] if b else None, percent=i == 1),
                       _show(result.contributions[i] if result.contributions else None, signed=True)))
    output.append((tr(POSITION), _show(a[3] if a else None), _show(b[3] if b else None), "—"))
    output.append((tr(TOTAL), _show(a[0] if a else None), _show(b[0] if b else None),
                   _show(result.delta, signed=True)))
    return output


def selected_page(tab, profile, dates, sample=False):
    """Read only an existing, identically scoped Google comparison; never fetch."""
    try:
        if sample or tab.sample or tab.loaded_source != "google" or tab.busy:
            return None
        prop, loaded_dates = tab.loaded_scope
        if prop != profile["sc"] or tuple(loaded_dates) != tuple(dates) or getattr(tab.rows, "diagnosis_scope", None) != (prop, tuple(dates)):
            return None
        selection = tab.tree.selection()
        if not selection:
            return None
        url = tab.tree.item(selection[0], "values")[0]
        if not property_contains(prop, url):
            return None
        matches = [r for r in tab.rows if r[0] == url]
        if len(matches) != 1:
            return None
        _, old, new, delta = matches[0]
        a, b = _value(old, True), _value(new, True)
        if a is None or b is None or delta != b-a:
            return None
        return (url, _show(a), _show(b), _show(b-a, signed=True))
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        return None
