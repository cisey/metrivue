"""Read-only comparison of one profile's tracking observations."""
from datetime import datetime, timezone
import json
from uuid import uuid4


def timeline(rows, url):
    """Exclude invalid and ambiguous instants instead of guessing scan order."""
    scans = {}
    for row in rows:
        if row.get("url") != url:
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


def verified_html(row):
    return (row.get("status") == 200 and not row.get("error")
            and row.get("html_checked") is True and row.get("html_complete", True))


def evidence(row):
    status = row.get("status")
    chain = row.get("chain")
    final = row.get("final_url")
    if chain and status and not row.get("error") and chain[-1][1] == status:
        final = chain[-1][0]
    values = {"HTTP": status, "Son URL": final, "İstek zinciri": chain or None}
    checked = verified_html(row)
    for key, label in HTML_FIELDS:
        values[label] = row.get(key) if checked else None
    values["X-Robots-Tag"] = row.get("x_robots") if status and 200 <= status < 300 and not row.get("error") else None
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

    def display(value):
        if value is None:
            return tr("Bilinmiyor")
        if value in ("", [], ()):
            return tr("Boş")
        if isinstance(value, (list, tuple)) and isinstance(value[0], (list, tuple)):
            return " → ".join(f"{url} ({display(code)})" for url, code in value)
        if isinstance(value, (list, tuple)):
            return " | ".join(display(item) for item in value)
        return json.dumps(value, ensure_ascii=False)

    old, new = map(evidence, scans.values())
    for field, left in old.items():
        right = new[field]
        if left is None or right is None:
            change = "Bilinmiyor"
        else:
            change = "Değişmedi" if left == right else "Değişti"
        lines.append(f"\n{tr(field)} · {tr(change)}")
        lines.append(f"{display(left)}  →  {display(right)}")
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
