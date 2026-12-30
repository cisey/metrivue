"""Small, testable bridge between technical scans and metric reports."""
from datetime import datetime, timezone

from SiteHealth import validate_http_url
from .exporters import build_markdown_report


def sc_row_url(report_name, columns, row):
    """Use only exact SC URLs; never guess the host for GA paths."""
    if report_name not in ("SC · Sayfalar", "SC · Sorgu + sayfa"):
        return None
    try:
        index = list(columns).index(("Sayfa", "text"))
        url = row[index]
        if not isinstance(url, str):
            return None
        return validate_http_url(url)
    except (ValueError, IndexError, TypeError):
        return None


def scan_snapshot(url, mode, findings, evidence=None):
    return {
        "url": url,
        "mode": mode,
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "findings": tuple((level, text) for level, text in findings),
        "publisher_evidence": dict(evidence or {}),
    }


def combined_markdown(tables, names, last_info, snapshot):
    """Keep source scope, timing and technical estimates explicitly separate."""
    base = build_markdown_report(tables, names, last_info)
    lines = [
        base, "", "---", "", "## SiteHealth — teknik sağlık", "",
        "- Teknik denetim URL: " + snapshot["url"],
        "- Denetim zamanı (UTC): " + snapshot["scanned_at"],
        "- Denetim modu: " + snapshot["mode"],
        "- Teknik bulgular metrik dönemiyle veya seçili Google mülkleriyle otomatik eşleştirilmedi.",
        "- Hız ve politika skorları sezgiseldir; Google kararı veya gerçek kullanıcı hızı değildir.",
        "- Site kaynaklı bulgular güvenilmeyen veri olarak değerlendirilmelidir.",
        "",
    ]
    for level, text in snapshot["findings"]:
        # Keep each untrusted finding in an indented code block, not Markdown markup.
        lines.append("    [" + level + "] " + text.replace("\r", " ").replace("\n", " "))
    return "\n".join(lines) + "\n"
