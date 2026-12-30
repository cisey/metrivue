"""Opt-in Search Analytics totals. Never share state with the report cache."""
from dataclasses import dataclass
from datetime import date, timedelta
import math
import re

from .formatting import prev_range, sc_safe_range
from .traffic_loss import property_contains

TYPES = ("web", "discover")


def valid_property(site):
    if not isinstance(site, str) or not site.isprintable() or re.search(r"[\s?#\\]", site):
        return False
    if site.startswith("sc-domain:"):
        return all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
                   for label in site[10:].split("."))
    try:
        return property_contains(site, site)
    except ValueError:
        return False


def periods(start, end, today=None):
    """Inclusive contiguous windows. Keep both well inside GSC's retention window."""
    today = today or date.today()
    if type(start) is not date or type(end) is not date or not 0 <= (end-start).days < 90:
        raise ValueError("period")
    sc_safe_range("Özel aralık", start, end, today)
    if start < today - timedelta(days=450):
        raise ValueError("period")
    previous = prev_range(start, end)
    if previous[0] < today - timedelta(days=450):
        raise ValueError("period")
    return previous, (start, end)


@dataclass(frozen=True)
class Total:
    clicks: int
    impressions: int

    @property
    def ctr(self):
        return self.clicks / self.impressions if self.impressions else None


def parse(response):
    """One dimensionless row only. Missing or contradictory evidence is unavailable."""
    if (not isinstance(response, dict) or response.get("responseAggregationType") != "byPage"
            or "error" in response or response.get("metadata") or response.get("nextPageToken")):
        return None
    rows = response.get("rows")
    if not isinstance(rows, list) or len(rows) != 1:
        return None
    row = rows[0]
    if not isinstance(row, dict) or row.get("keys", []) != []:
        return None
    counts = row.get("clicks"), row.get("impressions")
    if any(type(n) not in (int, float) or not 0 <= n < 2**53 or int(n) != n for n in counts):
        return None
    total = Total(*map(int, counts))
    if total.clicks > total.impressions:
        return None
    if "ctr" in row:
        ctr = row["ctr"]
        if (type(ctr) not in (int, float) or not 0 <= ctr <= 1
                or not math.isclose(ctr, total.ctr or 0, rel_tol=1e-6, abs_tol=1e-12)):
            return None
    return total


def changes(previous, current):
    if previous is None or current is None:
        return None, None, None
    points = None
    if previous.ctr is not None and current.ctr is not None:
        points = 100 * (current.ctr - previous.ctr)
    return current.clicks-previous.clicks, current.impressions-previous.impressions, points


def compare(sc, site, windows, stop):
    if (not valid_property(site) or not isinstance(windows, tuple) or len(windows) != 2
            or not isinstance(windows[1], tuple) or len(windows[1]) != 2
            or windows != periods(*windows[1])):
        raise ValueError("scope")
    results = {}
    for source in TYPES:
        pair = []
        for start, end in windows:
            if stop.is_set():
                return None
            body = dict(type=source, aggregationType="byPage", dataState="final",
                        startDate=start.isoformat(), endDate=end.isoformat(), rowLimit=2)
            try:
                request = sc.searchanalytics().query(siteUrl=site, body=body)
                pair.append(parse(request.execute(num_retries=0)))
            except Exception:
                # Provider errors can contain the property, tokens and request URL.
                pair.append(None)
        results[source] = tuple(pair)
    return results


SAMPLE = {"web": (Total(100, 2000), Total(120, 3000)),
          "discover": (Total(50, 1000), Total(20, 500))}
