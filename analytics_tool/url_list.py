"""Local TXT/CSV URL list parsing, normalization and profile-scope filtering."""
import csv
import io
from pathlib import Path
from urllib.parse import urlsplit

from SiteHealth import validate_http_url
from .technical import exact_http_url, scoped

MAX_LIST_BYTES = 1024 * 1024
MAX_LIST_ROWS = 2000
MAX_SELECTED_URLS = 500

URL_HEADERS = {
    "url", "urls", "adres", "address", "addresses", "link", "links",
    "uri", "loc", "sayfa url", "sayfa url'si",
}


class ListReadError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _invalid_reason(text):
    try:
        parts = urlsplit(text)
    except ValueError:
        return "invalid"
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return "scheme"
    if parts.username is not None or parts.password is not None:
        return "credentials"
    try:
        _ = parts.port
    except ValueError:
        return "invalid"
    return "invalid"


def normalize_listed_url(raw):
    """Validate and normalize one absolute HTTP(S) URL without merging distinct paths/queries."""
    if not isinstance(raw, str):
        raise ValueError("invalid")
    text = raw.replace("\ufeff", "").strip()
    if not text:
        raise ValueError("empty")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError("whitespace")
    try:
        validate_http_url(text)
    except ValueError as exc:
        raise ValueError(_invalid_reason(text)) from exc
    normalized = exact_http_url(text)
    if not normalized:
        raise ValueError("invalid")
    return normalized


def _text_entries(text):
    entries = []
    truncated = False
    for line_number, line in enumerate(text.splitlines(), 1):
        raw = line.replace("\ufeff", "").strip()
        if not raw:
            continue
        if len(entries) >= MAX_LIST_ROWS:
            truncated = True
            break
        entries.append((line_number, raw))
    return entries, truncated


def _csv_entries(text):
    entries = []
    truncated = False
    column = None
    header_checked = False
    reader = csv.reader(io.StringIO(text), strict=True)
    try:
        for row_number, row in enumerate(reader, 1):
            cells = [cell.strip() for cell in row]
            if not any(cells):
                continue
            if not header_checked:
                header_checked = True
                lowered = [cell.casefold() for cell in cells]
                if not any(cell.startswith(("http://", "https://")) for cell in lowered):
                    for index, cell in enumerate(lowered):
                        if cell in URL_HEADERS:
                            column = index
                            break
                    if column is not None:
                        continue
            if column is not None:
                raw = cells[column] if column < len(cells) else ""
            else:
                absolute = [cell for cell in cells if cell.lower().startswith(("http://", "https://"))]
                raw = absolute[0] if absolute else cells[0]
            if len(entries) >= MAX_LIST_ROWS:
                truncated = True
                break
            entries.append((row_number, raw))
    except csv.Error as exc:
        raise ListReadError("format") from exc
    return entries, truncated


def classify_entries(entries, scope_base, rows_truncated=False, max_selected=MAX_SELECTED_URLS):
    """Validate, scope, deduplicate and cap rows, keeping input order and rejected rows."""
    valid, skipped, seen = [], [], {}
    counts = {"invalid": 0, "out_of_scope": 0, "duplicate": 0, "limit": 0}
    for line_number, raw in entries:
        try:
            url = normalize_listed_url(raw)
        except ValueError as exc:
            reason = str(exc) or "invalid"
            skipped.append({"line": line_number, "raw": raw, "url": "", "reason": reason, "first_line": None})
            counts["invalid"] += 1
            continue
        if not scoped(scope_base, url):
            skipped.append({"line": line_number, "raw": raw, "url": url, "reason": "scope", "first_line": None})
            counts["out_of_scope"] += 1
            continue
        if url in seen:
            skipped.append({"line": line_number, "raw": raw, "url": url, "reason": "duplicate",
                            "first_line": seen[url]})
            counts["duplicate"] += 1
            continue
        if len(valid) >= max_selected:
            skipped.append({"line": line_number, "raw": raw, "url": url, "reason": "limit", "first_line": None})
            counts["limit"] += 1
            continue
        seen[url] = line_number
        valid.append({"line": line_number, "raw": raw, "url": url})
    return {
        "valid": valid,
        "skipped": skipped,
        "counts": counts,
        "row_limit": bool(rows_truncated),
    }


def parse_text(text, filename="", scope_base="", max_selected=MAX_SELECTED_URLS):
    suffix = Path(filename).suffix.lower() if filename else ""
    entries, truncated = _csv_entries(text) if suffix == ".csv" else _text_entries(text)
    result = classify_entries(entries, scope_base, truncated, max_selected)
    result["total_rows"] = len(entries)
    result["scope"] = scope_base
    return result


def read_list_file(path, scope_base, max_selected=MAX_SELECTED_URLS):
    path = Path(path)
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_LIST_BYTES + 1)
    except OSError as exc:
        raise ListReadError("read") from exc
    if len(raw) > MAX_LIST_BYTES:
        raise ListReadError("size")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ListReadError("encoding") from exc
    result = parse_text(text, filename=path.name, scope_base=scope_base, max_selected=max_selected)
    result["path"] = str(path)
    return result
