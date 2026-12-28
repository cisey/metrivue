"""Counterfactual on a frozen subset of the loaded Multi-URL graph, by row number."""
from collections import Counter, deque
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlsplit

from .bulk_seo import verified_html
from .noindex_policy import inspect
from .technical import MAX_EVIDENCE_LINKS
from .url_migration import _url

MAX_NODES = 2000


@dataclass(frozen=True)
class Graph:
    edges: Mapping[int, tuple]
    dates: Mapping[int, str]
    partial: bool
    excluded: int
    redirected: int
    truncated: int
    outside_links: int
    limited: bool = False


@dataclass(frozen=True)
class State:
    depth: Mapping[int, int]
    inbound: Mapping[int, int]
    zero: frozenset


@dataclass(frozen=True)
class Preview:
    root: int
    source: int
    target: int
    before: State
    after: State

    @property
    def lost(self):
        return self.before.depth.keys() - self.after.depth.keys()

    @property
    def deeper(self):
        return {n for n, d in self.after.depth.items() if d > self.before.depth[n]}

    @property
    def new_zero(self):
        return self.after.zero - self.before.zero


def _origin(url):
    p = urlsplit(url)
    return p.scheme, p.hostname, p.port


def _key(raw):
    # Match the existing link table's request identity, never merge a fragment,
    # whitespace, credentials or a trailing empty query with a clean URL.
    if not isinstance(raw, str) or raw.strip() != raw or raw.partition("?")[1:] == ("?", "") or "\ufeff" in raw:
        return ""
    return _url(raw)


def build(base, rows, urls, *, partial=True):
    """Only direct, complete observations. No redirect alias or guessed leaf."""
    if len(rows) > MAX_NODES or len(urls) > MAX_NODES:
        return Graph({}, {}, True, 0, 0, 0, 0, limited=True)
    if not _key(base):
        return Graph({}, {}, True, len(urls), 0, 0, 0)
    origin = _origin(base)
    if any(not isinstance(url, str) for url in urls):
        return Graph({}, {}, True, len(urls), 0, 0, 0)
    positions = {url: i for i, url in enumerate(urls, 1)}
    if len(positions) != len(urls):
        return Graph({}, {}, True, len(urls), 0, 0, 0)
    keys = [_key(r.get("url")) if isinstance(r, dict) else "" for r in rows]
    occurrences = Counter(keys)
    eligible, dates = {}, {}
    redirected = truncated = 0
    for key, row in zip(keys, rows):
        if not key or occurrences[key] != 1 or key not in positions or _origin(key) != origin:
            continue
        proof = inspect(row, row["url"])
        if proof.scope == "redirect":
            redirected += 1
            continue
        if proof.scope != "direct" or not verified_html(row):
            continue
        links = row.get("internal_links")
        if row.get("internal_links_truncated") is True:
            truncated += 1
            continue
        if (row.get("internal_links_truncated") is not False
                or not isinstance(links, (list, tuple)) or len(links) > MAX_EVIDENCE_LINKS
                or any(not isinstance(v, str) or not v or "#" in v for v in links)):
            continue
        eligible[key] = links
        dates[positions[key]] = proof.utc

    # O(V + E) membership checks. Only keep integer positions, never URL strings.
    edges = {}
    outside = 0
    for key, links in eligible.items():
        targets = set()
        for dst in links:
            if dst in eligible:
                targets.add(positions[dst])
            else:
                outside += 1
        edges[positions[key]] = tuple(sorted(targets))
    excluded = len(urls) - len(edges)
    incomplete = partial is not False or bool(excluded or outside or len(rows) != len(edges))
    return Graph(MappingProxyType(edges), MappingProxyType(dates), incomplete, excluded,
                 redirected, truncated, outside)


def _state(edges, root, inbound, skip=None):
    depth = {root: 0}
    queue = deque([root])
    while queue:
        src = queue.popleft()
        for dst in edges[src]:
            if dst not in depth and (src, dst) != skip:
                depth[dst] = depth[src] + 1
                queue.append(dst)
    zero = frozenset(n for n, count in inbound.items() if n != root and not count)
    return State(MappingProxyType(depth), MappingProxyType(inbound), zero)


def simulate(graph, root, source, target):
    if (graph.limited or any(type(n) is not int or n not in graph.edges for n in (root, source, target))
            or target not in graph.edges[source]):
        raise ValueError("Choose a verified root and observed edge")
    inbound = dict.fromkeys(graph.edges, 0)
    for src, targets in graph.edges.items():
        for dst in targets:
            if src != dst:
                inbound[dst] += 1
    before = _state(graph.edges, root, inbound)
    after_counts = inbound.copy()
    if source != target:
        after_counts[target] -= 1
    after = _state(graph.edges, root, after_counts, (source, target))
    return Preview(root, source, target, before, after)


def example():
    """Independent teaching graph, never substituted for loaded observations."""
    edges = {1: (2, 3), 2: (5,), 3: (4,), 4: (2,), 5: (6,), 6: (5, 6)}
    return Graph(MappingProxyType(edges), MappingProxyType({}), False, 0, 0, 0, 0)
