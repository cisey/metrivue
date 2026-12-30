"""Review a local URL move plan against existing Multi-URL observations only."""
import csv
import io
from ipaddress import IPv4Address, IPv6Address
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlsplit

from .bulk_seo import verified_html
from .technical import REDIRECTS, robots_directives, scoped
from .technical_diff import timeline
from .url_list import MAX_LIST_BYTES, MAX_LIST_ROWS, ListReadError, normalize_listed_url

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "url_tasima_TEMSILI.csv"


@dataclass(frozen=True)
class Move:
    line: int
    old: str
    new: str
    flags: tuple
    duplicate_of: Optional[int] = None


def _url(raw):
    """Keep query, path, scheme and port distinct. Never echo rejected userinfo."""
    if (not isinstance(raw, str) or not raw.isprintable() or any(ch in raw for ch in '#\\<>"`{}|^')
            or re.search(r"%(?![a-fA-F0-9]{2})", raw)):
        return ""
    try:
        url = normalize_listed_url(raw)
        parts = urlsplit(url)
        authority = urlsplit(raw).netloc
        if authority.endswith(":") or parts.port == 0:
            return ""
        if "[" in authority or "]" in authority:
            # urlsplit can silently drop extra text after the closing IPv6 bracket.
            if not re.fullmatch(r"\[[^\[\]]+\](?::[0-9]+)?", authority):
                return ""
            IPv6Address(parts.hostname)
        elif re.fullmatch(r"(?:[0-9]+\.){3}[0-9]+", parts.hostname):
            IPv4Address(parts.hostname)
        else:
            host = parts.hostname.encode("idna").decode("ascii").rstrip(".")
            if not host or any(not re.fullmatch(r"(?!-)[a-zA-Z0-9-]{1,63}(?<!-)", label)
                               for label in host.split(".")):
                return ""
        return url
    except ValueError:
        return ""


def _cycle(edges, old, new):
    # A plan may branch. Test reachability per edge without assuming a preferred target.
    seen, pending = set(), [new]
    while pending:
        node = pending.pop()
        if node == old:
            return True
        if node not in seen:
            seen.add(node)
            pending.extend(edges.get(node, ()))
    return False


def _reader(text):
    old_names = {"old_url", "eski_url", "old", "eski", "source_url"}
    new_names = {"new_url", "yeni_url", "new", "yeni", "target_url"}
    for delimiter in (",", ";", "\t"):
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        try:
            names = [v.strip().lower().replace("i\u0307", "i").replace(" ", "_")
                     for v in next(reader, ())]
        except csv.Error:
            continue
        if len(names) == 2:
            for index in (0, 1):
                if names[index] in old_names and names[1-index] in new_names:
                    return reader, index
    raise ListReadError("header")


def read_map(path):
    """Reject oversize/incomplete files as a unit. Keep every data line visible."""
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(MAX_LIST_BYTES + 1)
    except OSError:
        raise ListReadError("read") from None
    if len(data) > MAX_LIST_BYTES:
        raise ListReadError("size")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ListReadError("encoding") from None
    reader, index = _reader(text)
    moves, first = [], {}
    edges, sources = defaultdict(set), defaultdict(set)
    try:
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if len(moves) >= MAX_LIST_ROWS:
                raise ListReadError("limit")
            if not any(cell.strip() for cell in row):
                moves.append(Move(line, "", "", ("blank",)))
                continue
            if len(row) != 2:
                moves.append(Move(line, "", "", ("columns",)))
                continue
            a, b = row[index].strip(" "), row[1-index].strip(" ")
            old, new = _url(a), _url(b)
            flags = []
            if not old:
                flags.append("invalid_old" if a else "empty_old")
            if not new:
                flags.append("invalid_new" if b else "empty_new")
            pair = old, new
            if flags:
                moves.append(Move(line, old, new, tuple(flags)))
            elif pair in first:
                moves.append(Move(line, old, new, ("duplicate",), first[pair]))
            else:
                first[pair] = line
                edges[old].add(new)
                sources[new].add(old)
                moves.append(Move(line, old, new, ()))
    except csv.Error:
        raise ListReadError("format") from None

    result = []
    for move in moves:
        if move.flags:
            result.append(move)
            continue
        old, new = move.old, move.new
        flags = []
        if len(edges[old]) > 1:
            flags.append("conflict")
        if len(sources[new]) > 1:
            flags.append("shared")
        if old == new:
            flags.append("self")
        elif new in edges:
            flags.append("cycle" if _cycle(edges, old, new) else "chain")
        result.append(Move(move.line, old, new, tuple(flags)))
    return result


@dataclass(frozen=True)
class Observation:
    state: str
    utc: str = ""
    chain: tuple = ()
    canonical: str = "unknown"
    canonical_url: str = ""
    # None = not assessed; () = both meta and headers checked, no blocking signal.
    robots: Optional[tuple] = None


def _strings(value):
    return isinstance(value, (tuple, list)) and all(isinstance(x, str) for x in value)


def _canonical(row, final):
    values = row.get("canonical")
    if not verified_html(row) or not _strings(values):
        return "unknown", ""
    if not values or len(values) == 1 and not values[0].strip():
        return "absent", ""
    if len(values) > 1:
        return "multiple", ""
    href = values[0].strip()
    base = _url(row.get("link_base"))
    try:
        # Without a recorded document base a relative href cannot be verified.
        parsed = urlsplit(href)
        # urljoin can silently reuse the current URL for a bare "?", "#" or "//".
        if "#" in href or href == "?" or href.startswith("//") and not parsed.netloc:
            return "invalid_canonical", ""
        if parsed.scheme:
            target = _url(href)
        elif not base:
            return "unknown", ""
        else:
            target = _url(urljoin(base, href)) if href.isprintable() else ""
    except ValueError:
        target = ""
    if not target:
        return "invalid_canonical", ""
    return ("same" if target == final else "different"), target


def _robots(row):
    signals = []
    uncertain = False
    for header, values in ((True, row.get("x_robots")), (False, row.get("robots"))):
        if not _strings(values) or not header and not verified_html(row):
            uncertain = True
            continue
        for value in values:
            source = "X-Robots-Tag"
            if not header:
                source, sep, value = value.partition(":")
                if not sep or source not in ("googlebot", "robots"):
                    uncertain = True
                    continue
                source = "meta " + source
            tokens, ambiguous = robots_directives(value, header=header)
            uncertain |= ambiguous
            signals.extend(f"{source} · {token}" for token in tokens)
    if signals:
        return tuple(dict.fromkeys(signals))
    return None if uncertain else ()


def _observe(base, key, records):
    """Accept only an ordered, scoped request trace for this URL. Never splice scans."""
    if not base or not key:
        return Observation("missing")
    if not scoped(base, key):
        return Observation("scope")
    if not records:
        return Observation("missing")
    # A malformed newer record or tied timestamps cannot rehabilitate an older scan.
    invalid = Observation("unverified")
    times = [next(iter(timeline((row,), row["url"])), "") for row in records]
    when = max(times)
    if "" in times or times.count(when) != 1:
        return invalid
    row = records[times.index(when)]
    trace = row.get("chain")
    if not isinstance(trace, (tuple, list)):
        return invalid
    chain = []
    seen = set()
    for hop in trace:
        if not isinstance(hop, (tuple, list)) or len(hop) != 2:
            return invalid
        url, code = _url(hop[0]), hop[1]
        if (not url or not scoped(base, url) or url in seen or not chain and url != key
                or chain and chain[-1][1] not in REDIRECTS
                or code is not None and (type(code) is not int or not 100 <= code <= 599)):
            return invalid
        chain.append((url, code))
        seen.add(url)
    status, error = row.get("status"), row.get("error")
    if isinstance(error, str) and error:
        if error == "Yönlendirme döngüsü" and chain and chain[-1][1] in REDIRECTS and status is None:
            return Observation("loop", when, tuple(chain))
        return Observation("partial", when, tuple(chain))
    if not chain or error != "" or type(status) is not int or status != chain[-1][1]:
        return invalid
    final = chain[-1][0]
    if 300 <= status < 400 or status < 200 or _url(row.get("final_url", final)) != final:
        return invalid
    canonical, target = _canonical(row, final)
    robots = _robots(row) if 200 <= status < 300 else None
    return Observation("observed", when, tuple(chain), canonical, target, robots)


def _route(move, source):
    if (not move.old or not move.new or move.duplicate_of
            or "conflict" in move.flags or move.old == move.new):
        return "skipped"
    if source.state != "observed":
        return source.state
    if len(source.chain) == 1:
        return "no_redirect"
    if source.chain[-1][0] != move.new:
        return "wrong"
    if source.chain[-1][1] != 200:
        return "not_200"
    if len(source.chain) > 2:
        return "multi"
    return "permanent" if source.chain[0][1] in (301, 308) else "temporary"


@dataclass(frozen=True)
class Check:
    move: Move
    source: Observation
    target: Observation
    route: str

    @property
    def state(self):
        if self.move.flags or self.route in ("wrong", "loop", "no_redirect", "multi", "temporary", "not_200"):
            return "review"
        if self.target.state == "loop" or self.target.state == "observed" and len(self.target.chain) > 1:
            return "review"
        for obs in (self.source, self.target):
            if obs.state == "observed" and (obs.chain[-1][1] != 200 or obs.robots
                                            or obs.canonical not in ("unknown", "same")):
                return "review"
        if (self.route == "permanent" and self.target.state == "observed"
                and all(o.canonical == "same" and o.robots == () for o in (self.source, self.target))):
            return "consistent"
        return "unknown"


def review(moves, base="", rows=()):
    """File-only review works even without a profile or any scan evidence."""
    base = _url(base)
    moves = tuple(moves)
    keys = {key for move in moves for key in (move.old, move.new)}
    records = defaultdict(list)
    for row in rows:
        key = _url(row.get("url")) if isinstance(row, dict) else ""
        if key and key in keys:
            records[key].append(row)
    observations = {key: _observe(base, key, records[key]) for key in keys}
    return [Check(move, observations[move.old], observations[move.new], _route(move, observations[move.old]))
            for move in moves]
