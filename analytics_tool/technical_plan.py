"""Local plan over Multi-URL evidence. Only ordinals and typed facts leave this module."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from . import bulk_seo, diagnosis, noindex_policy
from .technical import scoped
from .url_migration import _url

# Keep diagnosis order within each tier. A block is an intent question only.
CHECKS = {
    "missing": diagnosis.HTTP, "server": diagnosis.HTTP,
    "robots": diagnosis.ROBOTS, "title": diagnosis.PAGE_TITLE,
    "absent": diagnosis.CANONICAL, "multiple": diagnosis.CANONICAL, "blank": diagnosis.CANONICAL,
}


@dataclass(frozen=True)
class Group:
    kind: str
    rows: tuple
    first: str
    last: str


@dataclass(frozen=True)
class Plan:
    total: int
    reviewed: int
    conflicts: int
    compared_at: str
    groups: tuple


def _same_origin(base, url):
    return bool(_url(base) and _url(url) and scoped(base, url) == url
                and urlsplit(base).scheme == urlsplit(url).scheme)


def _recent(utc, now):
    if not utc:
        return False
    try:
        return timedelta() <= now - datetime.fromisoformat(utc) <= timedelta(days=7)
    except (TypeError, ValueError, OverflowError):
        return False


def _signals(row, policy):
    checks = diagnosis.checks(row, str)
    http = checks[diagnosis.HTTP].found
    if http is True:
        return ["server" if row["status"] >= 500 else "missing"]
    if (http is None or not bulk_seo.verified_html(row) or policy.scope != "direct"
            or policy.header is None or policy.meta is None
            or row.get("meta_refresh") != [] or row.get("meta_refresh_truncated") is not False
            or checks[diagnosis.PAGE_TITLE].found is None or checks[diagnosis.CANONICAL].found is None):
        return None
    signals = []
    if policy.blocked:
        signals.append("robots")
    if checks[diagnosis.PAGE_TITLE].found:
        signals.append("title")
    if checks[diagnosis.CANONICAL].found:
        n = len(row["canonical"])
        signals.append("absent" if n == 0 else "blank" if n == 1 else "multiple")
    return signals


def build(base, urls, results, *, health=None, now=None):
    """Use the table's order, including pending rows. Never match by normalized path."""
    now = now or datetime.now(timezone.utc)
    counts = Counter(urls)
    buckets = defaultdict(list)
    reviewed = conflicts = 0
    compared = ""
    for number, url in enumerate(urls, 1):
        row = results.get(url)
        if (counts[url] != 1 or not _same_origin(base, url) or not isinstance(row, dict)
                or row.get("url") != url or row.get("error") != ""):
            continue
        policy = noindex_policy.inspect(row, url)
        if not _recent(policy.utc, now):
            continue
        signals = _signals(row, policy)
        if signals is None:
            continue
        # A separate SiteHealth snapshot can veto, never supply or upgrade, a finding.
        if isinstance(health, dict) and health.get("url") == url:
            evidence = health.get("publisher_evidence")
            stamp = health.get("scanned_at")
            if not isinstance(stamp, str) or not _recent(stamp, now) or not isinstance(evidence, dict):
                continue
            compared = datetime.fromisoformat(stamp).astimezone(timezone.utc).isoformat()
            status = evidence.get("page_status")
            if type(status) is not int or not 100 <= status <= 599 or not _url(evidence.get("final_url")):
                continue
            if evidence["final_url"] != url or status != row["status"]:
                conflicts += 1
                continue
        reviewed += 1
        for kind in signals:
            buckets[kind].append((number, policy.utc))

    def order(kind):
        check = CHECKS[kind]
        # Access before markup. Within each tier, direct evidence before uncertain
        # intent, then breadth and stable diagnosis order, independent of traffic.
        return check != diagnosis.HTTP, check == diagnosis.ROBOTS, -len(buckets[kind]), list(CHECKS).index(kind)

    groups = []
    for kind in sorted(buckets, key=order):
        numbers, times = zip(*buckets[kind])
        groups.append(Group(kind, numbers, min(times), max(times)))
    return Plan(len(urls), reviewed, conflicts, compared, tuple(groups))
