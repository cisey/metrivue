"""Read-only comparison of one profile's tracking observations."""
from datetime import datetime, timezone
import json
from uuid import uuid4


def timeline(rows, url):
    """Exclude invalid and ambiguous instants instead of guessing scan order."""
    scans = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("url") != url or not isinstance(row.get("scanned"), str):
            continue
        try:
            instant = datetime.fromisoformat(row["scanned"].replace("Z", "+00:00"))
            if instant.tzinfo is None:
                continue
            utc = instant.astimezone(timezone.utc).isoformat()
        except (KeyError, AttributeError, ValueError, OverflowError):
            continue
        scans[utc] = None if utc in scans else row
    return {time: scans[time] for time in sorted(scans, key=datetime.fromisoformat) if scans[time]}


HTML_FIELDS = (("title", "Title"), ("description", "Meta description"), ("h1", "H1"),
               ("canonical", "Canonical"), ("robots", "Robots meta"),
               ("words", "Kelime sayısı"))
SCALAR_INT_FIELDS = frozenset(("HTTP", "Kelime sayısı"))
SCALAR_TEXT_FIELDS = frozenset(("Son URL", "Title"))
SEQUENCE_TEXT_FIELDS = frozenset(("Meta description", "H1", "Canonical", "Robots meta", "X-Robots-Tag"))
CHAIN_FIELD = "İstek zinciri"


def _is_valid_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _normalize_value(field, value):
    if value is None:
        return None
    if field in SCALAR_INT_FIELDS:
        return value if _is_valid_int(value) else None
    if field in SCALAR_TEXT_FIELDS:
        if value in ("", [], ()):
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, (list, tuple)) and len(value) == 1 and isinstance(value[0], str):
            return value[0]
        return str(value)
    if field == CHAIN_FIELD:
        if isinstance(value, (list, tuple)) and value and all(
            isinstance(item, (list, tuple)) and len(item) == 2 for item in value
        ):
            return tuple(
                (url, code if (code is None or _is_valid_int(code)) else None)
                for url, code in value
            )
        return None
    if field in SEQUENCE_TEXT_FIELDS:
        if value in ("", [], ()):
            return ()
        if isinstance(value, str):
            return (value,)
        if isinstance(value, (list, tuple)):
            return tuple(value)
        return (value,)
    return value


def verified_html(row):
    return (row.get("status") == 200 and not row.get("error")
            and row.get("html_checked") is True and row.get("html_complete", True))


def evidence(row):
    status = row.get("status")
    valid_status = _is_valid_int(status)
    chain = row.get("chain")
    final = row.get("final_url")
    if (isinstance(chain, (list, tuple)) and chain and valid_status and not row.get("error")
            and isinstance(chain[-1], (list, tuple)) and len(chain[-1]) == 2
            and chain[-1][1] == status):
        final = chain[-1][0]
    values = {"HTTP": status, "Son URL": final, "İstek zinciri": chain or None}
    checked = verified_html(row)
    for key, label in HTML_FIELDS:
        values[label] = row.get(key) if checked else None
    values["X-Robots-Tag"] = (
        row.get("x_robots") if valid_status and 200 <= status < 300 and not row.get("error") else None
    )
    return values


def report(before, after, tr, sample=False):
    scans = timeline([before, after], before["url"])
    if len(scans) != 2:
        raise ValueError("Expected two distinct scans of one URL")
    lines = [tr("TEMSİLİ") if sample else tr("Teknik karşılaştırma"), before["url"]]
    for label, (time, row) in zip(("Önce", "Sonra"), scans.items()):
        state = ""
        if row.get("error") or row.get("status") is None:
            state = " · " + tr("Tarama başarısız")
        elif not verified_html(row):
            state = " · " + tr("HTML doğrulanamadı")
        lines.append(f"{tr(label)} UTC  {time}{state}")

    def display(field, value):
        if value is None:
            return tr("Bilinmiyor")
        if field == CHAIN_FIELD:
            return " → ".join(
                f"{url} ({tr('Bilinmiyor') if code is None else json.dumps(code, ensure_ascii=False)})"
                for url, code in value
            )
        if field in SEQUENCE_TEXT_FIELDS:
            if not value:
                return tr("Boş")
            return " | ".join(
                tr("Bilinmiyor") if item is None else json.dumps(item, ensure_ascii=False)
                for item in value
            )
        if field in SCALAR_TEXT_FIELDS and value == "":
            return tr("Boş")
        return json.dumps(value, ensure_ascii=False)

    old, new = map(evidence, scans.values())
    for field, raw_left in old.items():
        left = _normalize_value(field, raw_left)
        right = _normalize_value(field, new[field])
        if left is None or right is None:
            change = "Bilinmiyor"
        else:
            change = "Değişmedi" if left == right else "Değişti"
        lines.append(f"\n{tr(field)} · {tr(change)}")
        lines.append(f"{display(field, left)}  →  {display(field, right)}")
    return "\n".join(lines)


def save_report(folder, text, sample):
    """Keep page-controlled strings inside a Markdown indented code block."""
    folder.mkdir(parents=True, exist_ok=True)
    prefix = "TEMSILI_" if sample else ""
    path = folder / f"{prefix}metrivue_diff_{uuid4().hex}.md"
    stream = path.open("x", encoding="utf-8")
    try:
        with stream:
            stream.writelines("    " + line + "\n" for line in text.splitlines())
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path
