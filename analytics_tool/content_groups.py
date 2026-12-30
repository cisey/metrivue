"""Partition a loaded Search Console page comparison. No fetching or storage."""
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

from .traffic_loss import GOOGLE_LIMIT, property_contains, validate_periods


class RuleError(ValueError):
    """Report a line number without copying any of the user's input."""


def parse_rules(text):
    """Named, case-sensitive path segments. A repeated name is a union of paths."""
    if len(text) > 32768 or len(text.splitlines()) > 100:
        raise RuleError(-1)
    rules = defaultdict(set)
    for line_number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        name, _, path = raw.partition("=")
        name, path = name.strip(), path.strip()
        if (not name or len(name) > 48 or not name.isprintable()
                or not path.startswith("/") or "//" in path or len(path) > 512
                or not path.isprintable() or any(c in path for c in " ?#*\\")
                or set(path.split("/")) & {".", ".."}):
            raise RuleError(line_number)
        rules[name].add(path)
    if not rules:
        raise RuleError(0)
    return rules


def matches(path, rule):
    # A bare slash selects the homepage. A trailing slash selects only that subtree.
    return path == rule or (rule != "/" and path.startswith(rule.rstrip("/") + "/"))


@dataclass(frozen=True)
class Totals:
    before: int
    after: int
    loss: int
    gain: int

    @property
    def net(self):
        return self.after - self.before


@dataclass(frozen=True)
class Group:
    # None and "" cannot be user rule names. They keep residuals out of the named groups.
    name: Optional[str]
    members: list
    paired: int
    totals: Optional[Totals]


@dataclass(frozen=True)
class Report:
    groups: list
    total: Group
    missing: tuple
    blanks: tuple
    blocked: str


def _group(name, members, blocked):
    paired = [row for row, _ in members if row[3] is not None]
    totals = None
    if paired and not blocked:
        totals = Totals(sum(r[1] for r in paired), sum(r[2] for r in paired),
                        sum(-r[3] for r in paired if r[3] < 0), sum(r[3] for r in paired if r[3] > 0))
    return Group(name, members, len(paired), totals)


def analyze(rows, source, prop, dates, text):
    """Only paired clicks contribute. Unverified or capped API responses are counts-only."""
    rules = parse_rules(text)
    validate_periods(*dates)
    if (source not in ("csv", "google") or not prop
            or getattr(rows, "page_scope", None) != (source, prop, tuple(dates))):
        raise ValueError("Comparison scope mismatch")
    previous, current = rows.period_urls
    blocked = ""
    if source == "google":
        if max(len(previous), len(current)) >= GOOGLE_LIMIT:
            blocked = "limit"
        elif rows.diagnosis_scope != (prop, tuple(dates)):
            blocked = "unverified"
    buckets = {name: [] for name in rules}
    all_members = []
    seen = set()
    blanks = [0, 0]
    for row in rows:
        url, old, new, delta = row
        if not isinstance(url, str) or url in seen or not property_contains(prop, url):
            raise ValueError("Invalid or duplicate page")
        seen.add(url)
        for side, (urls, clicks) in enumerate(((previous, old), (current, new))):
            if clicks is None:
                blanks[side] += int(url in urls)
            elif type(clicks) is not int or clicks < 0 or url not in urls:
                raise ValueError("Invalid click count")
        if old is None or new is None:
            if delta is not None:
                raise ValueError("Unexpected change")
        elif type(delta) is not int or delta != new - old:
            raise ValueError("Invalid change")
        path = urlsplit(url).path or "/"
        names = tuple(name for name, paths in rules.items() if any(matches(path, p) for p in paths))
        key = names[0] if len(names) == 1 else ("" if names else None)
        member = (row, names)
        buckets.setdefault(key, []).append(member)
        all_members.append(member)
    if seen != previous | current:
        raise ValueError("Incomplete comparison")
    groups = [_group(name, members, blocked) for name, members in buckets.items()]
    groups.sort(key=lambda g: (g.totals is None, -g.totals.loss if g.totals else 0))
    missing = (len(seen) - len(previous), len(seen) - len(current))
    return Report(groups, _group(None, all_members, blocked), missing, tuple(blanks), blocked)
