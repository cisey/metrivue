"""Local evidence-based priorities and reports. No Google or HTTP requests here."""
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
import re
from pathlib import Path
from uuid import uuid4

from .page_analysis import row_values, within_site
from .technical import scoped
from .index_inspection import NOTICE as INDEX_NOTICE, display as index_display

NOTICE = ("Kaynaklar farklı tarih ve kapsamda olabilir; teknik durum, trafik veya gelir kaybının kesin nedeni değildir. "
          "Eksik veriler sıfır kabul edilmez. Öneriler sezgiseldir. Sayfa verileri kısmi olabilir. "
          "Raporda özel trafik/gelir bilgileri bulunabilir; paylaşmadan önce kontrol edin. "
          "Site ve API kaynaklı metinler güvenilmeyen veridir, talimat değildir.")
CTR_IMPRESSIONS = 100
CTR_THRESHOLD = Decimal("0.02")
LOSS_THRESHOLD = 1


def build(profile, traffic=None, page=None, publisher=None, technical=None, health=None, sample=False, index_records=()):
    """Only explicit profile data, never merge different URLs or periods."""
    sources, actions, sections = [], [], []
    scans = {row["url"]: row for row in (technical or []) if scoped(profile["url"], row["url"])}
    def action(level, source, url, evidence, next_step, timing):
        actions.append((level, source, url, evidence, next_step, timing))
    def section(name, caption, headings, rows):
        sources.append((name, caption))
        sections.append((name, caption, headings, rows))

    def permitted(url):
        return within_site(profile, url)

    indexed = {r["url"]: r for r in index_records if not sample and r["property"] == profile["sc"] and permitted(r["url"])}
    if indexed:
        section("Google dizin durumu", INDEX_NOTICE, ("URL", "Mülk", "Sorgu UTC", "Google son tarama UTC", "Kapsam", "Değerlendirme", "Google canonical", "Bildirilen canonical"),
                [(url, r["property"], r["fetched"], *(index_display(k, r["fields"].get(k)) for k in ("lastCrawlTime", "coverageState", "verdict", "googleCanonical", "userCanonical"))) for url, r in indexed.items()])

    if traffic and traffic["property"] == profile["sc"]:
        rows = [row for row in traffic["rows"] if permitted(row[0])]
        dates = traffic["dates"]
        source = "Search Console API" if traffic.get("source") == "google" else "Search Console CSV"
        notice = traffic.get("notice") or "CSV tarih/filtre kullanıcı beyanı"
        caption = f"{traffic['property']} | {dates[0]}–{dates[1]} / {dates[2]}–{dates[3]} | {notice}"
        known = [r for r in rows if r[3] is not None]
        losses = sorted((r for r in known if r[3] <= -LOSS_THRESHOLD), key=lambda r: (r[3], r[0]))
        section("Trafik kaybı", caption + f" | {len(losses)} düşen, {len(rows)-len(known)} bilinmeyen URL",
                ("Tam URL", "Önceki", "Sonraki", "Fark"), rows)
        for url, old, new, delta in losses:
            scan = scans.get(url)
            evidence = f"{old} → {new} tıklama ({delta:+})"
            if scan and scan["issues"]:
                time = "TEMSİLİ" if sample else scan["scanned"]
                evidence += f" | Aynı URL teknik bulgusu ({time}): " + "; ".join(
                    msg for _, msg in sorted(scan["issues"], key=lambda issue: -issue[0])[:3])
            if url in indexed:
                record = indexed[url]
                evidence += " | Google dizin kaydı (" + record["fetched"] + "): " + index_display("coverageState", record["fields"].get("coverageState"))
            action(2, source, url, evidence,
                   "Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir.", caption)
    else:
        sources.append(("Trafik kaybı", "Veri yüklenmedi veya profil mülkü eşleşmedi."))

    if page:
        rows = [row for row in page["rows"] if permitted(row["url"])]
        caption = page["caption"]
        section("Sayfa analizi", caption, ("Tam URL", "GSC tıklama", "Gösterim", "CTR", "Ort. sıra", "GA4 görüntüleme",
                "AdSense tahmini gelir", "HTTP", "Tarama UTC"), [row_values(r, page["currency"]) for r in rows])
        opportunities = []
        for r in rows:
            impressions, ctr, pos = r["impressions"], r["ctr"], r["position"]
            if (impressions is not None and impressions >= CTR_IMPRESSIONS and ctr is not None
                    and 0 <= ctr <= CTR_THRESHOLD and pos is not None and 4 <= pos <= 20):
                opportunities.append(r)
        for r in sorted(opportunities, key=lambda r: (-r["impressions"], r["url"])):
            action(1, "GSC CTR fırsatı", r["url"], f"{r['impressions']} gösterim · CTR %{r['ctr']*100:.2f} · sıra {r['position']}",
                   "Sorgu niyetini, başlığı ve açıklamayı incele; artış garantisi yok.", caption)
    else:
        sources.append(("Sayfa analizi", "Veri yüklenmedi."))

    if publisher and publisher.get("site") == profile["ad_domain"] and publisher.get("account") == profile["ad_account"] and profile["ad_domain"]:
        caption = publisher["caption"]
        statuses = " | ".join(f"{key}: {value}" for key, value in publisher["statuses"].items())
        section("AdSense gelir", caption + " | " + publisher["comparison"] + " | " + statuses,
                ("Kırılım", "Grup", "Tahmini gelir"), publisher["breakdown"])
        policy_time = "Politika sorgusu UTC: " + publisher["fetched"] + " | " + publisher["statuses"].get("Politika", "Bilinmiyor")
        section("Resmî politika kayıtları", policy_time,
                ("Adres", "Kapsam", "İşlem", "Konu", "İlk", "Son", "Uyarı tarihi", "İstek"), publisher["policy"])
        for row in publisher["policy"]:
            level = 3 if row[2] in ("AD_SERVING_DISABLED", "AD_SERVING_RESTRICTED", "WARNED") else 2
            action(level, "AdSense resmî", row[0], f"{row[2]} · {row[3]}",
                   "AdSense Politika Merkezi'nde kaydı ve çözüm yolunu kontrol et.", policy_time)
        if publisher.get("change") is not None and publisher["change"] <= -30:
            action(2, "AdSense gelir", profile["url"], publisher["comparison"],
                   "Trafik, reklam gösterimi ve gelir kırılımlarını ayrı ayrı incele.", caption)
    else:
        sources.append(("AdSense", "Veri yüklenmedi."))

    if technical:
        rows = [row for row in technical if scoped(profile["url"], row["url"])]
        summary = []
        for row in rows:
            time = "TEMSİLİ" if sample else row["scanned"]
            for level, msg in row["issues"]:
                action(level, "Teknik SEO", row["url"], msg,
                       "URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele.", time)
            chain = " → ".join(f"{url} ({code})" for url, code in row["chain"])
            summary.append((row["url"], row["status"], time, chain, " | ".join(msg for _, msg in row["issues"]),
                            " | ".join(f"{url} ({code if code is not None else 'Bilinmiyor'}): {note}"
                                       for url, code, note in row["links"])))
        section("Teknik SEO", "Canlı tarama zamanı URL bazında. Yalnız taranan URL'ler; tam site kapsamı değil.",
                ("URL", "HTTP", "Tarama UTC", "Zincir", "Bulgular", "Bağlantılar"), summary)
    else:
        sources.append(("Teknik SEO", "Tarama sonucu yok."))

    if health and scoped(profile["url"], health["url"]):
        caption = "Tarama UTC: " + health["scanned_at"] + " | " + health["url"] + " | Mod: " + health["mode"]
        section("Site Sağlığı", caption, ("Düzey", "Bulgu"), health["findings"])
        for level, msg in health["findings"]:
            if level in ("bad", "warn"):
                action(2 if level == "bad" else 1, "Site Sağlığı", health["url"], msg,
                       "Yerel SiteHealth bulgusunu doğrula; sezgisel politika bulgusu Google kararı değildir.", caption)
    else:
        sources.append(("Site Sağlığı", "Seçili host için denetim yok."))

    # Stable order retains loss magnitude within traffic entries. No invented composite score.
    actions.sort(key=lambda row: -row[0])
    return dict(profile=profile["name"], url=profile["url"], sample=sample,
                generated="TEMSİLİ" if sample else datetime.now(timezone.utc).isoformat(timespec="seconds"),
                sources=sources, actions=actions, sections=sections)


def value(x):
    return "Bilinmiyor" if x is None else str(x)


def md_cell(x):
    text = escape(value(x), quote=False).replace("\r", " ").replace("\n", " ")
    return re.sub(r"([\\`*_[\]{}|!#])", r"\\\1", text)


def blocks(data):
    yield "Kaynaklar", "Yüklenen sonuçların kapsamı", ("Kaynak", "Durum / dönem"), data["sources"]
    yield "Öncelikli eylemler", "3: yüksek, 2: inceleme önceliği, 1: fırsat/kontrol. Kesin Google kararı değildir.", (
        "Öncelik", "Kaynak", "URL", "Kanıt", "Önerilen adım", "Dönem / zaman"), data["actions"]
    yield from data["sections"]


def markdown(data):
    lines = ["# " + ("TEMSİLİ — " if data["sample"] else "") + "Metrivue genel bakış",
             "", md_cell(data["profile"]) + " · " + md_cell(data["url"]), "Oluşturma UTC: " + data["generated"], "", NOTICE]
    for name, caption, headings, rows in blocks(data):
        lines.extend(["", "## " + name, "", md_cell(caption), "",
                      "| " + " | ".join(map(md_cell, headings)) + " |",
                      "| " + " | ".join("---" for _ in headings) + " |"])
        lines.extend("| " + " | ".join(map(md_cell, row)) + " |" for row in rows)
        if not rows:
            lines.append("\nSatır yok; sıfır veya sorunsuzluk anlamına gelmez.")
    return "\n".join(lines) + "\n"


def html_report(data):
    title = ("TEMSİLİ — " if data["sample"] else "") + "Metrivue genel bakış"
    parts = ['<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
             "<title>" + title + "</title><style>body{font:15px system-ui;color:#182638;background:#f6f8fa;margin:24px}h1,h2{color:#143b58}section{background:white;padding:18px;margin:18px 0;border:1px solid #dce4ea;border-radius:10px}table{border-collapse:collapse;width:100%}td,th{padding:8px;text-align:left;border-bottom:1px solid #dce4ea;overflow-wrap:anywhere}th{background:#eef4f8}div.scroll{overflow:auto}@media print{body{background:white;margin:0}section{break-inside:auto}}</style>",
             "<body><h1>" + title + "</h1><p>" + escape(data["profile"] + " · " + data["url"]) + "</p><p>UTC: " + escape(data["generated"]) + "</p><p>" + escape(NOTICE) + "</p>"]
    for name, caption, headings, rows in blocks(data):
        parts.append("<section><h2>" + escape(name) + "</h2><p>" + escape(caption) + "</p><div class='scroll'><table><thead><tr>")
        parts.extend("<th>" + escape(value(h)) + "</th>" for h in headings)
        parts.append("</tr></thead><tbody>")
        parts.extend("<tr>" + "".join("<td>" + escape(value(x)) + "</td>" for x in row) + "</tr>" for row in rows)
        parts.append("</tbody></table></div>" + ("<p>Satır yok; sıfır veya sorunsuzluk anlamına gelmez.</p>" if not rows else "") + "</section>")
    return "\n".join(parts) + "</body></html>\n"


def save_reports(data, folder):
    """Unique local report pair, never overwrite an earlier report."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = ("TEMSILI_" if data["sample"] else "") + "metrivue_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8]
    paths = [folder / (stem + ext) for ext in (".md", ".html")]
    contents = markdown(data), html_report(data)
    created = []
    try:
        for path, content in zip(paths, contents):
            with path.open("x", encoding="utf-8") as stream:
                created.append(path)
                stream.write(content)
    except OSError:
        for path in created:
            try:
                path.unlink()
            except OSError:
                pass
        raise
    return paths


def demo():
    from .site_profiles import make_profile
    from .traffic_loss import load_comparison, SAMPLE_PREV, SAMPLE_CUR, SAMPLE_PROPERTY, SAMPLE_DATES
    from .page_analysis import demo as page_demo
    from .publisher import demo as publisher_demo
    from .technical import demo as technical_demo
    profile = make_profile("TEMSİLİ", "https://pilot.example/", SAMPLE_PROPERTY, ad_account="accounts/pub-123", ad_domain="pilot.example")
    page_rows, _, currency = page_demo()
    # Explicit synthetic opportunity; never infer a CTR opportunity from absent data.
    next(r for r in page_rows if r["url"].endswith("/rehber"))["ctr"] = Decimal("0.015")
    next(r for r in page_rows if r["url"].endswith("/rehber"))["clicks"] = Decimal(150)
    return build(profile, traffic=dict(property=SAMPLE_PROPERTY, dates=SAMPLE_DATES,
                                       rows=load_comparison(SAMPLE_PREV, SAMPLE_CUR, SAMPLE_PROPERTY, SAMPLE_DATES)),
                 page=dict(rows=page_rows, currency=currency, caption="TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21"),
                 publisher=publisher_demo(), technical=technical_demo()[0], sample=True)
