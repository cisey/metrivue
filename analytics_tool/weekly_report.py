"""Safe local Markdown/CSV export for a loaded weekly comparison (stdlib only)."""
from collections.abc import Mapping
import csv
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
import io
import locale
import sys
from pathlib import Path
import re
from uuid import uuid4

from . import alerts, change_comparison, revenue_change, search_change, weekly
from .config import OUT
from .tracking import identity

REPORTS = Path(OUT) / "analiz"
SCOPES = {
    "GA4": ("Mülk · tüm trafik · mülk saati", "ga"),
    "GSC": ("Mülk · web/final · Pasifik", "sc"),
    "AdSense": ("Site · hesap saati", None),
}
NOTICE = ("Eksik değer — olarak gösterilir ve sıfır sayılmaz; 0 gerçek sıfırdır. "
          "Kalite 'Tam' değilse, para birimleri farklıysa veya önceki değer sıfırsa yüzde değişim hesaplanmaz. "
          "Kaynaklar kendi saat dilimlerindedir; farklı tarih ve kapsam olabilir. "
          "Notlar ve teknik olaylar gözlemdir, kesin neden kanıtı değildir. "
          "* doğrulanmamış değeri gösterir. Profil, trafik ve gelir bilgilerini paylaşmadan önce kontrol edin.")
NO_NOTES = "Bu dönemlerde kayıtlı not yok."
NO_EVENTS = "Bu dönemlerde teknik olay yok."
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?%?")
_MONEY_CELL = re.compile(r"(" + _NUMBER.pattern + r")( (?:[A-Z]{3}|\?)(?: \*)?)")
_MD_SPECIAL = re.compile(r"([\\`*_\[\]{}()|!#~])")


def sanitize(text, limit=None):
    collapsed = re.sub(r"[\r\n\t]+", " ", str(text))
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    return cleaned if limit is None else cleaned[:limit]


def md_cell(value):
    text = sanitize("" if value is None else value)
    text = _MD_SPECIAL.sub(r"\\\1", escape(text, quote=False))
    return text.replace("://", "\\://")


def csv_cell(value):
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        text = str(value)
        if _NUMBER.fullmatch(text):
            return text
    if isinstance(value, str) and _NUMBER.fullmatch(value):
        return value
    text = sanitize(value)
    if not text:
        return ""
    if text[0] in "=+-@\t\r\n" or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def csv_decimal_separator():
    """Use the OS user decimal separator, independent of the UI language.

    Windows Excel normally uses this setting, including user overrides.
    Do not call setlocale(), since it would alter the whole application.
    """
    separator = None
    if sys.platform == "win32":
        try:
            import ctypes
            buffer = ctypes.create_unicode_buffer(8)
            # Windows LOCALE_SDECIMAL (0x0000000E), user-default locale.
            if ctypes.windll.kernel32.GetLocaleInfoEx(None, 0xE, buffer, len(buffer)):
                separator = buffer.value
        except (AttributeError, OSError):
            pass
    if separator not in (".", ","):
        separator = locale.localeconv().get("decimal_point")
    return separator if separator in (".", ",") else "."


def csv_metric_cell(value, decimal_separator):
    """Localize only display-generated metric cells, never free-form text."""
    if isinstance(value, str) and _NUMBER.fullmatch(value):
        # A validated numeric literal is safe even with a leading sign.
        return value.replace(".", decimal_separator)
    if isinstance(value, str) and (match := _MONEY_CELL.fullmatch(value)):
        # Keep money text and its currency; retain existing text injection guard.
        value = match.group(1).replace(".", decimal_separator) + match.group(2)
    return csv_cell(value)


def display(value, suffix="", signed=False):
    if value is None or isinstance(value, bool):
        return "—"
    try:
        value = Decimal(str(value))
    except Exception:
        return "—"
    if not value.is_finite():
        return "—"
    if value.is_zero():
        return "0" + suffix
    if value.copy_abs() < Decimal("0.01"):
        return format(value.normalize(), "+.3g" if signed else ".3g") + suffix
    text = format(value, "+.2f" if signed else ".2f").rstrip("0").rstrip(".")
    return text + suffix


def _quality(report):
    return report.quality if isinstance(report.quality, str) else "Eksik"


def _currency(source, before, after):
    if source != "AdSense":
        return ""
    old = before.currency if isinstance(before.currency, str) else ""
    new = after.currency if isinstance(after.currency, str) else ""
    if old == new:
        return old or "?"
    return (old or "?") + " / " + (new or "?")


def _metric_cells(source, label, index, before, after):
    money = source == "AdSense" and index in (0, 4)
    ctr = label == "CTR"

    def measured(report):
        suffix = "%" if ctr else ""
        if money:
            suffix = " " + (report.currency or "?")
            if _quality(report) == "Uyarılı / doğrulanmadı":
                suffix += " *"
        return display(report.value(index), suffix)

    delta, percent = weekly.difference(before, after, index)
    return (measured(before), measured(after),
            display(delta, " " + after.currency if money else "", True),
            display(percent, "%", True))


def _period_for(day, spans):
    if not isinstance(day, str):
        return None
    return next((name for name, (start, end) in zip(("Önceki", "Güncel"), spans)
                 if start.isoformat() <= day <= end.isoformat()), None)


def _collect_notes(notes, spans):
    result = []
    for item in notes or ():
        if isinstance(item, Mapping):
            day, category, note = item.get("day"), item.get("category"), item.get("note")
        elif isinstance(item, (tuple, list)) and len(item) >= 3:
            day, category, note = item[:3]
        else:
            continue
        period = _period_for(day, spans)
        if period is None:
            continue
        result.append({
            "period": period,
            "day": sanitize(day, 10),
            "category": sanitize("" if category is None else category, 80),
            "note": sanitize("" if note is None else note, 240),
        })
    return result


def _collect_events(events, spans, profile, sample):
    result = []
    for event in events or ():
        if not isinstance(event, Mapping):
            continue
        if not sample and not alerts.event_matches_profile(profile, event):
            continue
        kind = event.get("kind")
        if kind not in ("Eşik uyarısı", "Teknik olay"):
            continue
        event_time = sanitize(event.get("event_time") or "", 40)
        try:
            spans_map = dict(zip(("Önceki", "Güncel"), spans))
            p_start = sanitize(event.get("period_start") or event_time[:10], 10)
            p_end = sanitize(event.get("period_end") or p_start, 10)
        except Exception:
            continue
        period = next((name for name, (start, end) in spans_map.items()
                       if (kind == "Eşik uyarısı" and (p_start, p_end) == (start.isoformat(), end.isoformat()))
                       or (kind == "Teknik olay" and start.isoformat() <= p_end <= end.isoformat())), None)
        if period is None:
            continue
        source_text = (event.get("source") if kind == "Eşik uyarısı" else event.get("target")) or ""
        result.append({
            "period": period,
            "time": event_time,
            "kind": kind,
            "source": sanitize(source_text, 400),
            "summary": sanitize(event.get("summary") or "", 500),
        })
    return result


def build_data(profile, dates, results, sample=False, notes=(), events=(), generated=None, change=None):
    """Build a pure report snapshot; rejects stale/malformed dates or results."""
    dates = tuple(dates)
    spans = weekly.periods(dates)
    if not isinstance(results, Mapping):
        raise ValueError("invalid results")
    profile = profile if isinstance(profile, Mapping) else {}
    if change is not None:
        if (not isinstance(change,change_comparison.Window)
                or change_comparison.window(change.event,change.days,change.buffer)!=change
                or change.dates!=dates or not change.ready()):
            raise ValueError("invalid change window")
        if change.event.sample!=bool(sample) or (not sample and (not profile or change.event.profile_key!=identity(profile))):
            raise ValueError("invalid change sample or profile scope")
        results=change_comparison.project_results(results,profile,dates,sample=sample)
    if sample:
        defaults = {"name": "TEMSİLİ", "url": "https://pilot.example/",
                    "ga": "TEMSİLİ", "sc": "TEMSİLİ",
                    "ad_account": "TEMSİLİ", "ad_domain": "TEMSİLİ"}
        profile = {**defaults, **{key: value for key, value in profile.items() if value}}
    sources, metrics = [], []
    for source, labels in weekly.LABELS.items():
        pair = results.get(source)
        if (not isinstance(pair, (tuple, list)) or len(pair) != 2
                or not all(isinstance(item, weekly.Total) for item in pair)):
            raise ValueError("invalid results")
        before, after = pair
        scope_text, _ = SCOPES[source]
        key = (profile.get("ga") if source == "GA4" else profile.get("sc") if source == "GSC"
               else " ".join(str(profile.get(k) or "") for k in ("ad_account", "ad_domain")).strip())
        currency = _currency(source, before, after)
        sources.append({
            "source": source,
            "scope": scope_text,
            "key": sanitize(key or "—", 200),
            "before_quality": _quality(before),
            "after_quality": _quality(after),
            "currency": currency,
        })
        for index, label in enumerate(labels):
            cells = _metric_cells(source, label, index, before, after)
            metrics.append({
                "source": source,
                "label": label,
                "before": cells[0],
                "after": cells[1],
                "delta": cells[2],
                "percent": cells[3],
                "before_quality": _quality(before),
                "after_quality": _quality(after),
                "currency": currency,
            })
    return {
        "sample": bool(sample),
        "change":change,
        "ga_timezone":change_comparison.ga_timezone(results) if change else None,
        "profile": {
            "name": sanitize(profile.get("name") or "—", 200),
            "url": sanitize(profile.get("url") or "—", 400),
        },
        "dates": tuple(day.isoformat() for day in (
            spans[0][0], spans[0][1], spans[1][0], spans[1][1])),
        "generated": "TEMSİLİ" if sample else (generated or datetime.now(timezone.utc).isoformat(timespec="seconds")),
        "sources": sources,
        "metrics": metrics,
        "revenue_analysis": revenue_change.evaluate(results.get("AdSense"), profile, dates, sample=sample),
        "search_analysis": search_change.evaluate(results.get("GSC"), profile, dates, sample=sample),
        "notes": _collect_notes(notes, spans),
        "events": _collect_events(events, spans, profile, bool(sample)),
    }


def title(data, tr):
    return ("TEMSİLİ — " if data["sample"] else "") + tr(change_comparison.LABEL if data.get("change") else "Haftalık performans")


def metadata(data, tr):
    previous, current = data["dates"][:2], data["dates"][2:]
    base = (
        (tr("Profil"), data["profile"]["name"]),
        (tr("URL"), data["profile"]["url"]),
        (tr("Önceki dönem"), previous[0] + " – " + previous[1]),
        (tr("Güncel dönem"), current[0] + " – " + current[1]),
        (tr("Veri türü"), tr("TEMSİLİ veri") if data["sample"] else tr("Gerçek veri")),
        (tr("Oluşturma UTC"), data["generated"]),
    )
    change=data.get("change")
    if change:
        event=change.event
        base+=( (tr("Değişiklik tarihi"),event.day),
                (tr("Tarih kaynağı"), "UTC" if event.basis=="utc" else tr("Kullanıcı tarihi")),
                (tr("Kategori"),tr(event.category)),
                (tr("Not"),sanitize(event.text,500)),
                (tr("Zaman / Aralık"),event.instant),
                (tr("Gün"),str(change.days)),
                (tr("Bekleme"),str(change.buffer)),
                (tr("GA4 saat dilimi"),data.get("ga_timezone") or tr("Bilinmiyor")),
                (tr("Not"),tr(change_comparison.NOTICE)),)
    return base


def sections(data, tr):
    source_headers = (tr("Kaynak"), tr("Kapsam"), tr("Kaynak kimliği"),
                      tr("Önceki kalite"), tr("Güncel kalite"), tr("Para birimi"))
    source_rows = [
        (item["source"], tr(item["scope"]), item["key"], tr(item["before_quality"]),
         tr(item["after_quality"]), item["currency"] or "—")
        for item in data["sources"]
    ]
    metric_headers = (tr("Kaynak"), tr("Metrik"), tr("Önceki"), tr("Güncel"), tr("Fark"), "%",
                      tr("Önceki kalite"), tr("Güncel kalite"), tr("Para birimi"))
    metric_rows = [
        (item["source"], tr(item["label"]), item["before"], item["after"], item["delta"],
         item["percent"], tr(item["before_quality"]), tr(item["after_quality"]), item["currency"])
        for item in data["metrics"]
    ]
    note_headers = (tr("Dönem"), tr("Tarih"), tr("Kategori"), tr("Not"))
    note_rows = [(tr(item["period"]), item["day"], tr(item["category"]), item["note"])
                 for item in data["notes"]] or [("", "", "", tr(NO_NOTES))]
    event_headers = (tr("Dönem"), tr("Zaman / Aralık"), tr("Tür"), tr("Kaynak / URL"), tr("Ayrıntı"))
    event_rows = [(tr(item["period"]), item["time"], tr(item["kind"]), tr(item["source"]), item["summary"])
                  for item in data["events"]] or [("", "", "", "", tr(NO_EVENTS))]
    return (
        (tr("Kaynak özeti"), source_headers, source_rows),
        (tr("Metrikler"), metric_headers, metric_rows),
        (tr("Notlar"), note_headers, note_rows),
        (tr("Teknik olaylar"), event_headers, event_rows),
        (tr(revenue_change.LABEL), (tr("Metrik"), tr("Önceki"), tr("Güncel"), tr(revenue_change.CONTRIBUTION)),
         revenue_change.rows(data.get("revenue_analysis", revenue_change.Analysis(revenue_change.PENDING)), tr)
         + [(tr(data.get("revenue_analysis", revenue_change.Analysis(revenue_change.PENDING)).status), "", "", ""),
            (tr(revenue_change.NOTICE), "", "", "")]),
        (tr(search_change.LABEL), (tr("Metrik"), tr("Önceki"), tr("Güncel"), tr(search_change.CONTRIBUTION)),
         search_change.rows(data.get("search_analysis", search_change.Analysis(search_change.PENDING)), tr)
         + [(tr(data.get("search_analysis", search_change.Analysis(search_change.PENDING)).status), "", "", ""),
            (tr(search_change.NOTICE), "", "", "")]),
    )


def markdown(data, tr):
    lines = ["# " + md_cell(title(data, tr)), ""]
    lines.extend("- " + md_cell(label) + ": " + md_cell(value) for label, value in metadata(data, tr))
    lines.extend(["", md_cell(tr(NOTICE))])
    for name, headers, rows in sections(data, tr):
        lines.extend(["", "## " + md_cell(name), "",
                      "| " + " | ".join(map(md_cell, headers)) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |"])
        lines.extend("| " + " | ".join(map(md_cell, row)) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def csv_text(data, tr, decimal_separator=None):
    decimal_separator = csv_decimal_separator() if decimal_separator is None else decimal_separator
    if decimal_separator not in (".", ","):
        raise ValueError("invalid decimal separator")
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")

    def row(*cells):
        writer.writerow([csv_cell(cell) for cell in cells])

    row(title(data, tr))
    for label, value in metadata(data, tr):
        row(label, value)
    row(tr("Not"), tr(NOTICE))
    for index, (name, headers, rows) in enumerate(sections(data, tr)):
        row()
        row(name)
        row(*headers)
        for values in rows:
            if index == 1:  # Metric rows only: columns Prior, Current, Delta, Percent.
                writer.writerow([csv_cell(cell) for cell in values[:2]]
                                + [csv_metric_cell(cell, decimal_separator) for cell in values[2:6]]
                                + [csv_cell(cell) for cell in values[6:]])
            elif index in (4, 5):  # Appended diagnosis sections; preserve old sections/order.
                writer.writerow([csv_cell(values[0])] +
                                [csv_metric_cell(cell, decimal_separator) for cell in values[1:]])
            else:
                row(*values)
    return out.getvalue()


def save_report(data, tr, folder=None):
    """Write a unique Markdown/CSV pair; never overwrite and roll back on failure."""
    folder = Path(REPORTS if folder is None else folder)
    folder.mkdir(parents=True, exist_ok=True)
    prefix = "TEMSILI_" if data["sample"] else ""
    stem = (prefix + "metrivue_haftalik_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            + "_" + uuid4().hex[:8])
    md_path, csv_path = folder / (stem + ".md"), folder / (stem + ".csv")
    contents = (
        (md_path, markdown(data, tr), "utf-8"),
        (csv_path, csv_text(data, tr), "utf-8-sig"),
    )
    created = []
    try:
        for path, content, encoding in contents:
            with path.open("x", encoding=encoding, newline="") as stream:
                created.append(path)
                stream.write(content)
    except OSError:
        for path in created:
            try:
                path.unlink()
            except OSError:
                pass
        raise
    return md_path, csv_path
