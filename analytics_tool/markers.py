"""Compact date markers for local change notes and UTC technical events."""
from collections.abc import Mapping
from datetime import date, datetime, timezone


def _parse_day(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
        return parsed.isoformat() if parsed.isoformat() == value else None
    except ValueError:
        return None


def _parse_utc(value):
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError, OverflowError):
        return None
    if instant.tzinfo is None or instant.utcoffset() is None:
        return None
    try:
        return instant.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _spans(dates):
    if (not isinstance(dates, (tuple, list)) or len(dates) != 4
            or not all(isinstance(day, str) for day in dates)):
        return ()
    try:
        parsed = tuple(date.fromisoformat(day) for day in dates)
    except ValueError:
        return ()
    if any(day.isoformat() != raw for day, raw in zip(parsed, dates)):
        return ()
    return ((parsed[0], parsed[1], "Önceki"), (parsed[2], parsed[3], "Güncel"))


def _period_for(day, spans):
    if not spans:
        return "—"
    for start, end, name in spans:
        if start <= day <= end:
            return name
    return None


def _notes(notes):
    if isinstance(notes, Mapping):
        iterable = notes.values()
    else:
        iterable = notes or ()
    for item in iterable:
        if isinstance(item, Mapping):
            day, category, text = item.get("day"), item.get("category", ""), item.get("note", "")
        elif isinstance(item, (list, tuple)) and len(item) >= 3:
            # Accept both (day, category, note) and DB-style (id, day, category, note).
            if len(item) >= 4:
                _, day, category, text = item[:4]
            else:
                day, category, text = item[:3]
        else:
            continue
        yield day, str(category), str(text)


def _technical_events(events):
    for event in events or ():
        if not isinstance(event, Mapping) or event.get("kind") != "Teknik olay":
            continue
        yield event


def build_markers(dates, notes, events, include_outside=False):
    """Return grouped markers; notes use user dates, technical events use UTC.

    Notes and technical events are kept in separate groups even on the same
    calendar day. Multiple items on one date retain a count and item list.
    Items with missing/invalid dates are reported as unknown rather than dropped.
    """
    spans = _spans(dates)
    groups = {}

    def add(group_key, marker, item):
        group = groups.setdefault(group_key, marker)
        if item["type"] == "note":
            group["note_count"] += 1
        else:
            group["event_count"] += 1
        group["items"].append(item)

    for raw_day, category, text in _notes(notes):
        day_text = _parse_day(raw_day)
        if day_text is None:
            add(("unknown", "user"), {
                "key": ("unknown", "user"), "basis": "user", "date": None,
                "period": "—", "note_count": 0, "event_count": 0, "items": [],
            }, {"type": "note", "category": category, "text": text[:280], "time": ""})
            continue
        day = date.fromisoformat(day_text)
        period = _period_for(day, spans)
        if period is None:
            if not include_outside:
                continue
            period = "Dönem dışı"
        add(("user", day_text), {
            "key": ("user", day_text), "basis": "user", "date": day_text,
            "period": period, "note_count": 0, "event_count": 0, "items": [],
        }, {"type": "note", "category": category, "text": text[:280], "time": ""})

    for event in _technical_events(events):
        instant = _parse_utc(event.get("event_time"))
        if instant is None:
            add(("unknown", "utc"), {
                "key": ("unknown", "utc"), "basis": "utc", "date": None,
                "period": "—", "note_count": 0, "event_count": 0, "items": [],
            }, {"type": "event", "category": str(event.get("source", "")),
                "text": str(event.get("summary", ""))[:280], "time": ""})
            continue
        day = instant.date()
        day_text = day.isoformat()
        period = _period_for(day, spans)
        if period is None:
            if not include_outside:
                continue
            period = "Dönem dışı"
        add(("utc", day_text), {
            "key": ("utc", day_text), "basis": "utc", "date": day_text,
            "period": period, "note_count": 0, "event_count": 0, "items": [],
        }, {"type": "event", "category": str(event.get("source", "")),
            "text": str(event.get("summary", ""))[:280],
            "time": instant.strftime("%Y-%m-%d %H:%M UTC")})

    basis_order = {"user": 0, "utc": 1}
    def sort_key(marker):
        if marker["date"] is None:
            return (1, "", basis_order.get(marker["basis"], 2))
        return (0, marker["date"], basis_order.get(marker["basis"], 2))
    return sorted(groups.values(), key=sort_key)


def format_marker(marker, tr):
    """One compact TR/EN marker label; callers may split markers with separators."""
    period = marker["period"]
    if period == "Önceki":
        period = tr("Önceki")
    elif period == "Güncel":
        period = tr("Güncel")
    elif period == "Dönem dışı":
        period = tr("Dönem dışı")
    if marker["date"] is None:
        date_text = tr("Tarihi bilinmeyen")
        if marker["basis"] == "utc":
            date_text += " (UTC)"
        elif marker["basis"] == "user":
            date_text += " (" + tr("Kullanıcı tarihi") + ")"
    elif marker["basis"] == "user":
        date_text = f'{marker["date"]} ({tr("Kullanıcı tarihi")})'
    else:
        date_text = f'{marker["date"]} UTC'
    counts = []
    if marker["note_count"]:
        counts.append(tr(f'{marker["note_count"]} not'))
    if marker["event_count"]:
        counts.append(tr(f'{marker["event_count"]} teknik olay'))
    label = f"{period} · {date_text}: " + ", ".join(counts)
    if len(marker["items"]) == 1:
        item = marker["items"][0]
        detail = item["text"] if not item["time"] else f'{item["time"]} · {item["text"]}'
        label += " — " + detail
    return label
