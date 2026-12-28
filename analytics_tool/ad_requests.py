"""Two declared AdSense period totals. No report or account access."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from io import StringIO
from pathlib import Path
import re

from .publisher import recent_period

HEADER = "start_date,end_date,AD_REQUESTS,MATCHED_AD_REQUESTS"
LIMIT = 4096
SAMPLE = (("2025-01-01", "2025-01-07", "1000", "800"),
          ("2025-01-08", "2025-01-14", "1200", "900"))


class Invalid(ValueError):
    """Only fixed reason codes. Never include a field, filename or provider text."""


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    requests: int | None
    matched: int | None

    @property
    def rate(self):
        if not self.requests or self.matched is None:
            return None
        return Fraction(self.matched, self.requests)


def count(raw):
    if not isinstance(raw, str):
        raise Invalid("count")
    if not raw.strip():
        return None
    if not re.fullmatch(r"[0-9]{1,15}", raw.strip()):
        raise Invalid("count")
    return int(raw.strip())


def day(raw):
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    raise Invalid("dates")


def validate(rows):
    if (not isinstance(rows, (tuple, list)) or len(rows) != 2
            or any(not isinstance(row, (tuple, list)) or len(row) != 4 for row in rows)):
        raise Invalid("shape")
    periods = []
    for start, end, requests, matched in rows:
        p = Period(day(start), day(end), count(requests), count(matched))
        if p.start > p.end:
            raise Invalid("dates")
        if p.requests is not None and p.matched is not None and p.matched > p.requests:
            raise Invalid("matched")
        periods.append(p)
    a, b = periods
    if a.end >= b.start or a.end-a.start != b.end-b.start:
        raise Invalid("windows")
    if recent_period(b.end):
        raise Invalid("recent")
    return a, b


def compare(rows, confirmed):
    if confirmed is not True:
        raise Invalid("scope")
    a, b = validate(rows)
    return tuple((x, y, y-x if x is not None and y is not None else None)
                 for x, y in ((a.requests, b.requests), (a.matched, b.matched), (a.rate, b.rate)))


def read_template(path):
    """Read a bounded UTF-8 template only. Never infer localized export columns."""
    try:
        path = Path(path)
        if not path.is_file():
            raise Invalid("file")
        with path.open("rb") as stream:
            data = stream.read(LIMIT+1)
        if len(data) > LIMIT:
            raise Invalid("file")
        reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if next(reader, None) != HEADER.split(","):
            raise Invalid("header")
        rows = tuple(tuple(row) for row in reader)
    except (OSError, UnicodeError, csv.Error):
        raise Invalid("file") from None
    validate(rows)
    return rows


def display(value, rate=False, change=False):
    if value is None:
        return "—"
    if not rate:
        return f"{value:+d}" if change else str(value)
    # Subtract unrounded fractions, round once for display.
    magnitude = abs(value) * 100
    suffix = " pp" if change else "%"
    sign = "-" if value < 0 else "+" if change and value else ""
    if 0 < magnitude < Fraction(1, 100):
        return (">-0.01" if value < 0 else "<0.01") + suffix
    ticks = round(magnitude * 100)
    return f"{sign}{ticks//100}.{ticks%100:02d}{suffix}"
