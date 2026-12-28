"""Local CTR decomposition for one observed, exact-page query pair."""
from dataclasses import dataclass
from fractions import Fraction
from math import isclose

from .traffic_loss import GOOGLE_LIMIT

MIN_COMMON = 2
MIN_IMPRESSIONS = 100
MIN_SHARE = 80


@dataclass(frozen=True)
class Mix:
    """Aggregate values only. Rates are fractions, not percentages."""
    status: str
    common: int = 0
    counts: tuple = ()
    observed: tuple = ()
    included: tuple = ()
    rates: tuple = ()
    fixed: tuple = ()

    @property
    def net(self):
        if self.rates:
            return self.rates[1] - self.rates[0]

    @property
    def within(self):
        if self.fixed:
            return self.fixed[1] - self.fixed[0]

    @property
    def weight(self):
        if self.rates:
            return self.net - self.within


def _valid(key, metrics):
    if not isinstance(key, str) or not key.strip() or not isinstance(metrics, tuple) or len(metrics) != 4:
        return False
    clicks, impressions, ctr, _ = metrics
    return (type(clicks) is int and type(impressions) is int
            and 0 <= clicks <= impressions < 2**53 and impressions > 0
            and type(ctr) in (float, int) and 0 <= ctr <= 1
            and isclose(ctr, clicks / impressions, rel_tol=1e-7))


def decompose(previous, current):
    """Use parsed maps before the display union pads absent keys with None."""
    periods = previous, current
    counts = tuple(map(len, periods))
    if max(counts) >= GOOGLE_LIMIT:
        return Mix("limit")
    if not min(counts):
        return Mix("empty")
    if not all(_valid(k, v) for period in periods for k, v in period.items()):
        return Mix("invalid")

    common = previous.keys() & current.keys()
    observed = tuple(sum(v[1] for v in period.values()) for period in periods)
    included = tuple(sum(period[k][1] for k in common) for period in periods)
    summary = len(common), counts, observed, included
    if (len(common) < MIN_COMMON or min(included) < MIN_IMPRESSIONS
            or any(n * 100 < MIN_SHARE * d for n, d in zip(included, observed))):
        return Mix("coverage", *summary)

    rates = tuple(Fraction(sum(p[k][0] for k in common), total) for p, total in zip(periods, included))
    # Exact midpoint standardization. Net minus the fixed-weight difference
    # equals sum((w1-w0)*(r0+r1)/2), including half the interaction.
    fixed = [Fraction(0), Fraction(0)]
    for k in common:
        weight = sum(Fraction(p[k][1], n) for p, n in zip(periods, included)) / 2
        for t, p in enumerate(periods):
            fixed[t] += weight * Fraction(*p[k][:2])
    return Mix("ok", *summary, rates, tuple(fixed))


def for_view(rows, prop, url, dates, counts):
    """Reject detached tables, stale profiles, changed rows or period labels."""
    if (not prop or getattr(rows, "diagnosis_verified", False) is not True
            or not isinstance(dates, (tuple, list)) or not isinstance(counts, tuple)
            or any(type(n) is not int for n in counts)
            or getattr(rows, "_mix_context", None) != (prop, url, tuple(dates), counts, tuple(rows))):
        return Mix("scope")
    return rows._mix


def example():
    return decompose({"A": (90, 900, .10, None), "B": (1, 100, .01, None)},
                     {"A": (11, 100, .11, None), "B": (18, 900, .02, None)})
