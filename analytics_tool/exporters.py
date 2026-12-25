# -*- coding: utf-8 -*-
"""CSV ve Markdown dışa aktarma yardımcıları."""

import csv
import os
from html import escape
import re

from .config import ALL_SITES, MODES, MODE_SLUGS, NONE, OUT
from .formatting import fmt, sanitize_filename


def export_table_csv(table, path):
    """Tek bir tabloyu Türkçe Excel uyumlu (UTF-8 BOM, ';' ayraçlı) CSV olarak kaydeder."""
    def cell(kind, v):
        if v is None:
            return ""
        if kind == "text":
            value = str(v)
            return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value
        if kind == "int":
            return str(int(round(v)))
        if kind == "pos":
            return fmt("pos", v)
        if kind == "delta":
            return fmt("delta", v)
        return f"{v:.4f}".replace(".", ",")

    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        notes = "; ".join(table.get("notes", []))
        w.writerow([c[0] for c in table["cols"]] + (["Veri durumu"] if notes else []))
        for r in table["rows"]:
            w.writerow([cell(k, v) for (_, k), v in zip(table["cols"], r)] + ([cell("text", notes)] if notes else []))


def choose_report_basename(last_info):
    """Seçili kaynaklara ve trafik moduna göre çakışmayan Markdown dosya adı üretir."""
    raw = None
    for key in ("prop", "site", "ad_site", "ad"):
        val = (last_info.get(key) or "").strip()
        if val and val not in (NONE, ALL_SITES):
            raw = val
            break
    safe = "".join(ch for ch in (raw or "site").split(" (")[0] if ch.isalnum())
    safe = sanitize_filename(safe, fallback="site")
    mode_idx = last_info.get("mode", 0)
    slug = MODE_SLUGS[mode_idx] if 0 <= mode_idx < len(MODE_SLUGS) else ""
    mode_suffix = f"_{slug}" if slug else ""
    return f"rapor_{safe}_{last_info['s']}_{last_info['e']}{mode_suffix}.md"


def esc(x):
    return re.sub(r"([\\`*_[\]{}|!#])", r"\\\1",
                  escape(str(x), quote=False).replace("\r", " ").replace("\n", " "))


def build_markdown_report(tables, names, last_info, row_limit=None):
    """Tüm çekilmiş tabloları tek bir Markdown metnine dönüştürür."""
    mode_idx = last_info.get("mode", 0)
    mode_label = MODES[mode_idx] if 0 <= mode_idx < len(MODES) else str(mode_idx)
    lines = [
        "# Analytics + Search Console raporu",
        "",
        f"- Analytics sitesi: {esc(last_info.get('prop', NONE))}",
        f"- Search Console sitesi: {esc(last_info.get('site', NONE))}",
        f"- AdSense hesabı: {esc(last_info.get('ad', NONE))}",
    ]
    if last_info.get("ad", NONE) not in ("", NONE):
        lines.append(f"- AdSense sitesi: {esc(last_info.get('ad_site', ALL_SITES))}")
    lines += [
        f"- Analytics trafik filtresi: {esc(mode_label)}",
        f"- Dönem: {esc(last_info['s'])} → {esc(last_info['e'])}",
    ]
    if last_info.get("compare"):
        lines.append(f"- Karşılaştırma dönemi: {esc(last_info['ps'])} → {esc(last_info['pe'])}")
    if last_info.get("partial_period"):
        lines.append("- Uyarı: Seçili dönem tamamlanmadı; değişim yüzdesi hesaplanmadı.")
    if last_info.get("partial_report"):
        lines.append("- Eksik rapor: " + esc(last_info["partial_report"]))
    limit_note = ("API'den alınan tüm satırlar aktarılır; API sınırları ve uyarılar geçerlidir."
                  if row_limit is None else f"Her tabloda en fazla ilk {row_limit} satır var.")
    lines += [f"- Not: {limit_note} Boş değer bilinmiyor; sıfır değildir.", ""]

    for name in names:
        t = tables.get(name)
        if not t:
            continue
        lines += ["", f"## {esc(name)}", ""]
        for note in t.get("notes", []):
            lines.append("- " + esc(note))
        if t.get("error"):
            lines.append("Hata: " + esc(t["rows"][0][0]))
            continue
        lines.append("| " + " | ".join(esc(c[0]) for c in t["cols"]) + " |")
        lines.append("|" + "|".join(["---"] * len(t["cols"])) + "|")
        for r in t["rows"][:row_limit]:
            lines.append("| " + " | ".join(esc(fmt(k, v)) for (_, k), v in zip(t["cols"], r)) + " |")
        if row_limit is not None and len(t["rows"]) > row_limit:
            lines.append(f"\n(Toplam {len(t['rows'])} satır, ilk {row_limit}'ü gösterildi)")
    return "\n".join(lines)


def export_markdown_report(tables, names, last_info, out_dir=OUT, row_limit=None):
    """Markdown raporunu çıktı klasörüne yazar ve dosya yolunu döner."""
    os.makedirs(out_dir, exist_ok=True)
    filename = choose_report_basename(last_info)
    path = os.path.join(out_dir, filename)
    content = build_markdown_report(tables, names, last_info, row_limit=row_limit)
    stem, ext = os.path.splitext(filename)
    index = 1
    while True:
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(content)
            return path
        except FileExistsError:
            index += 1
            path = os.path.join(out_dir, f"{stem}_{index}{ext}")
