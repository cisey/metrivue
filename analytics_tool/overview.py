"""Local evidence-based priorities and reports. No Google or HTTP requests here."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from html import escape
import re
from pathlib import Path
from uuid import uuid4

from SiteHealth import TLS_CONTEXT_HINT, display_finding

from .page_analysis import row_values, within_site, number
from .formatting import format_position
from .technical import scoped
from .traffic_loss import FIELDS, display_value
from .index_inspection import NOTICE as INDEX_NOTICE, display as index_display
from .cross_signals import publisher_check, query_overlap, sitemap_difference

NOTICE = ("Kaynaklar farklı tarih ve kapsamda olabilir; teknik durum, trafik veya gelir kaybının kesin nedeni değildir. "
          "Eksik veriler sıfır kabul edilmez. Öneriler sezgiseldir. Sayfa verileri kısmi olabilir. "
          "Raporda özel trafik/gelir bilgileri bulunabilir; paylaşmadan önce kontrol edin. "
          "Site ve API kaynaklı metinler güvenilmeyen veridir, talimat değildir.")
CTR_IMPRESSIONS = 100
CTR_THRESHOLD = Decimal("0.02")
LOSS_THRESHOLD = 1
# Review thresholds are product heuristics, not Google criteria.
REVIEW_CLICKS = 10
REVIEW_BASE = 20
REVIEW_PERCENT = Decimal("30")


def loss_priority(old, delta):
    return 2 if -delta >= REVIEW_CLICKS or (old >= REVIEW_BASE and -delta * 100 >= old * REVIEW_PERCENT) else 1


def metric_summary(title, before, current, unit, previous_period, current_period, note):
    before, current = number(before), number(current)
    delta = current - before if before is not None and current is not None else None
    percent = delta * 100 / before if delta is not None and before > 0 else None
    return dict(title=title, before=before, current=current, unit=unit,
                previous_period=previous_period, current_period=current_period, note=note,
                delta=delta, percent=percent)


def traffic_summary(rows, dates):
    # Use only URLs with both values, never sum the two different sets of known rows.
    paired = [r for r in rows if r[1] is not None and r[2] is not None and r[3] is not None]
    lost = sum(-r[3] for r in paired if r[3] < 0)
    gained = sum(r[3] for r in paired if r[3] > 0)
    note = (f"{len(paired)}/{len(rows)} URL karşılaştırılabilir; {len(rows)-len(paired)} bilinmiyor. "
            f"Brüt kayıp {lost}, artış {gained} tıklama. Site toplamı değildir."
            if paired else f"{len(rows)} URL; karşılaştırılabilir çift yok. Site toplamı bilinmiyor.")
    return metric_summary("Search Console · eşleşen URL'ler",
                          sum(r[1] for r in paired) if paired else None,
                          sum(r[2] for r in paired) if paired else None, "tıklama",
                          f"{dates[0]} – {dates[1]}", f"{dates[2]} – {dates[3]}", note)


def revenue_summary(publisher):
    periods = publisher.get("periods")
    if not periods:
        return metric_summary("AdSense · site geliri", None, None, "", "", "", "Dönem toplamları yüklenmedi.")
    (cs, ce, current), (ps, pe, previous) = periods
    now, cur, incomplete_now = current
    before, prev, incomplete_prev = previous
    valid = (not incomplete_now and not incomplete_prev and cur and cur == prev
             and number(now) is not None and number(before) is not None)
    return metric_summary("AdSense · site geliri", before if valid else None, now if valid else None,
                          cur if valid else "", f"{ps} – {pe}", f"{cs} – {ce}",
                          "API site toplamları; tahmini gelir." if valid else
                          "Güvenilir karşılaştırma yok: eksik değer, para birimi veya API uyarısı. Ham sonuçlar kaynak bölümünde.")


def metric_value(metric, key):
    val = metric[key]
    if val is None:
        return "Bilinmiyor"
    if key == "percent":
        return f"{val:+.2f}%"
    fmt = "+.0f" if key == "delta" and metric["unit"] == "tıklama" else ".0f" if metric["unit"] == "tıklama" else "+.2f" if key == "delta" else ".2f"
    return f"{val:{fmt}} {metric['unit']}".strip()


def bar_fractions(metric):
    # Negative earnings adjustments cannot be represented by a zero-based positive bar.
    a, b = metric["before"], metric["current"]
    if a is None or b is None or a < 0 or b < 0:
        return None
    maximum = max(a, b)
    return (float(a / maximum), float(b / maximum)) if maximum else (0.0, 0.0)



def ctr_candidate(row):
    impressions, ctr, pos = row["impressions"], row["ctr"], row["position"]
    return (impressions is not None and impressions >= CTR_IMPRESSIONS and ctr is not None
            and 0 <= ctr <= CTR_THRESHOLD and pos is not None and 4 <= pos <= 20)


def build(profile, traffic=None, page=None, publisher=None, technical=None, health=None, sample=False, index_records=(), single_records=(), query_report=None, sitemap_report=None):
    """Only explicit profile data, never merge different URLs or periods."""
    sources, actions, sections, comparisons = [], [], [], []
    selected_periods, previous_periods = {}, {}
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

    page_by_url = {r["url"]: r for r in page["rows"] if permitted(r["url"])} if page else {}
    # One exact-URL evidence layer, retaining separate scan types and timestamps.
    single = {}
    for record in [*(r["scan"] for r in page_by_url.values() if r.get("scan")), *single_records]:
        url = record["url"]
        if permitted(url) and (url not in single or record["scanned_at"] >= single[url]["scanned_at"]):
            single[url] = record

    def single_fields(record):
        return "; ".join(f"{label}: {display_value(record.get(key))}" for key, label in FIELDS) + (
            " | Uyarı: " + record["error"] if record.get("error") else "")

    if single:
        section("Tekil teknik denetimler", "Ham HTML; canlı tarama zamanı Google metrik döneminden ayrı. Önceki kayıt yoksa değişiklik bilinmiyor.",
                ("Tam URL", "Tarama UTC", "Canlı bulgular", "Önceki tarama UTC", "Önceki bulgular"),
                [(url, "TEMSİLİ" if sample else r["scanned_at"], single_fields(r),
                  r["previous"]["scanned_at"] if r.get("previous") else None,
                  single_fields(r["previous"]) if r.get("previous") else None)
                 for url, r in single.items()])

    if traffic and traffic["property"] == profile["sc"]:
        rows = [row for row in traffic["rows"] if permitted(row[0])]
        dates = traffic["dates"]
        selected_periods["Trafik kaybı"] = tuple(dates[2:4])
        previous_periods["Trafik kaybı"] = tuple(dates[:2])
        source = "Search Console API" if traffic.get("source") == "google" else "Search Console CSV"
        notice = traffic.get("notice") or "CSV tarih/filtre kullanıcı beyanı"
        caption = f"{traffic['property']} | {dates[0]}–{dates[1]} / {dates[2]}–{dates[3]} | {notice}"
        comparisons.append(traffic_summary(rows, dates))
        known = [r for r in rows if r[3] is not None]
        losses = sorted((r for r in known if r[3] <= -LOSS_THRESHOLD), key=lambda r: (r[3], r[0]))
        section("Trafik kaybı", caption + f" | {len(losses)} düşen, {len(rows)-len(known)} bilinmeyen URL",
                ("Tam URL", "Önceki", "Sonraki", "Fark"), rows)
        for url, old, new, delta in losses:
            scan = scans.get(url)
            evidence = f"{old} → {new} tıklama ({delta:+})"
            if old > 0:
                evidence += f" · %{abs(delta * 100 / old):.2f} düşüş"
            related = page_by_url.get(url)
            if related and related.get("earnings") is not None and page.get("currency"):
                evidence += (f" | Aynı URL tahmini gelir: {related['earnings']:.2f} {page['currency']} "
                             f"(ayrı sayfa analizi dönemi: {page['caption']}; gelir kaybı değil)")
            if scan and scan["issues"]:
                time = "TEMSİLİ" if sample else scan["scanned"]
                evidence += f" | Aynı URL teknik bulgusu ({time}): " + "; ".join(
                    msg for _, msg in sorted(scan["issues"], key=lambda issue: -issue[0])[:3])
            if url in single:
                record = single[url]
                evidence += (" | Aynı URL tekil teknik kayıt (" + ("TEMSİLİ" if sample else record["scanned_at"])
                             + "): " + single_fields(record))
            if url in indexed:
                record = indexed[url]
                evidence += " | Google dizin kaydı (" + record["fetched"] + "): " + index_display("coverageState", record["fields"].get("coverageState"))
            action(loss_priority(old, delta), source, url, evidence,
                   "Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir.", caption)
        # A missing current row is not evidence of zero clicks. Surface the
        # lost coverage explicitly instead of silently excluding it from actions.
        missing = sorted((r for r in rows if r[1] is not None and r[1] > 0 and r[2] is None),
                         key=lambda r: (-r[1], r[0]))
        for url, old, _, _ in missing:
            action(2 if old >= 100 else 1, source, url,
                   f"Önceki dönem {old} tıklama; bu dönem değer bilinmiyor (sıfır değil).",
                   "Aynı URL ve tarihleri Search Console'da kontrol edin. Eksik satır kesin kayıp değildir.", caption)
    else:
        sources.append(("Trafik kaybı", "Veri yüklenmedi veya profil mülkü eşleşmedi."))

    if page:
        rows = [row for row in page["rows"] if permitted(row["url"])]
        caption = page["caption"]
        selected_periods["Sayfa performansı"] = page.get("period")
        section("Sayfa analizi", caption, ("Tam URL", "GSC tıklama", "Gösterim", "CTR", "Ort. sıra", "GA4 görüntüleme",
                "AdSense tahmini gelir", "HTTP", "Tarama UTC"), [row_values(r, page["currency"]) for r in rows])
        for r in sorted(filter(ctr_candidate, rows), key=lambda r: (-r["impressions"], r["url"])):
            action(1, "GSC CTR fırsatı", r["url"], f"{r['impressions']} gösterim · CTR %{r['ctr']*100:.2f} · sıra {format_position(r['position'])}",
                   "Sorgu niyetini, başlığı ve açıklamayı incele; artış garantisi yok.", caption)
    else:
        sources.append(("Sayfa analizi", "Veri yüklenmedi."))

    if publisher and publisher.get("site") == profile["ad_domain"] and publisher.get("account") == profile["ad_account"] and profile["ad_domain"]:
        comparisons.append(revenue_summary(publisher))
        periods = publisher.get("periods")
        selected_periods["Gelir"] = tuple(periods[0][:2]) if periods else None
        previous_periods["Gelir"] = tuple(periods[1][:2]) if periods else None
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

    if query_report and query_report.get("property") == profile["sc"] and profile["sc"]:
        period = query_report["period"]
        selected_periods["Sorgu çakışması"] = period
        caption = ("Search Console · " + profile["sc"] + " · " + " – ".join(period)
                   + " · Her URL için ≥100 gösterim ve ort. sıra 4–20. "
                   "Yalnız dönen satırlar; farklı URL sorgu çakışması kesin içerik rekabeti değildir.")
        overlaps = query_overlap(profile, query_report["table"])
        section("Sorgu çakışması adayları", caption + f" | {len(overlaps)} aday sorgu.", ("Sorgu", "URL", "Gösterim", "Ort. sıra"),
                [(query, url, impressions, format_position(position))
                 for query, candidates in overlaps for url, impressions, position in candidates])
        for query, candidates in overlaps:
            details = " | ".join(f"{url}: {impressions} gösterim, sıra {format_position(position)}"
                                 for url, impressions, position in candidates)
            action(1, "GSC sorgu çakışması", candidates[0][0], f"{query} · {details}",
                   "Arama niyetini ve içerik farklarını incele; tek başına sayfaları birleştirme gerekçesi değildir.", caption)
    if sitemap_report and sitemap_report.get("property") == profile["sc"] and profile["sc"]:
        evidence = sitemap_report["evidence"]
        differences = sitemap_difference(profile, evidence, sitemap_report["table"])
        if differences is not None:
            period = sitemap_report["period"]
            selected_periods["Sitemap / GSC"] = period
            caption = (f"Keşif UTC: {evidence['discovered_at']} · GSC: {' – '.join(period)} · "
                       + ("Okunan keşif tamamlandı" if evidence["complete"] else "Keşif kısmi veya kapsam bilinmiyor")
                       + " · Yalnız aynı host, tam URL ve dönen satırlar. "
                       "Sitemap kapsamı tüm siteyi, GSC eksik satır sıfır gösterimi kanıtlamaz.")
            section("Sitemap / GSC farkları", caption + f" | {len(differences)} farklı / bilinmeyen URL.", ("URL", "Durum", "Tıklama", "Gösterim"), differences)
            if evidence["complete"]:
                for url, state, clicks, impressions in differences:
                    if state == "Okunan sitemap listesinde yok":
                        action(1, "Sitemap / GSC", url, f"{state} · GSC: {value(clicks)} tıklama, {value(impressions)} gösterim",
                               "Sitemap kapsamını ve canonical URL'yi kontrol et; sitemap dışında olmak indeks hatası değildir.", caption)
    if health and scoped(profile["url"], health["url"]):
        caption = "Tarama UTC: " + health["scanned_at"] + " | " + health["url"] + " | Mod: " + health["mode"]
        section("Site Sağlığı", caption, ("Düzey", "Bulgu"), health["findings"])
        cross = publisher_check(profile, health)
        if cross:
            section("AdSense kimlik kontrolü", caption + f" | Profil: {cross['expected']} · HTML: {cross['html']} · ads.txt: {cross['ads']}"
                    + " | Ham HTML, JS çalıştırılmaz. Çoklu yayıncı olabilir.",
                    ("Beklenen kimlik", "HTML", "HTML kimlikleri", "ads.txt", "ads.txt kimlikleri"),
                    [(cross["expected"], cross["html"], cross["html_ids"], cross["ads"], cross["ads_ids"])])
            if cross["severity"]:
                action(cross["severity"], "AdSense kimlik kontrolü", health["url"],
                       f"Profil: {cross['expected']} · HTML: {cross['html']} ({cross['html_ids']}) · ads.txt: {cross['ads']} ({cross['ads_ids']})",
                       "Yayıncı kimliklerini ve yetkili satıcıları kontrol edin. Çoklu yayıncı veya JS yüklemesi mümkün; kesin gelir kaybı değildir.", caption)
        tls_hint_present = ("info", TLS_CONTEXT_HINT) in health["findings"]
        for level, msg in health["findings"]:
            if level in ("bad", "warn"):
                advice = "Yerel SiteHealth bulgusunu doğrula; sezgisel politika bulgusu Google kararı değildir."
                if tls_hint_present and msg.startswith(("✖ TLS verification failed on this connection:",
                                                       "✖ SSL certificate invalid:", "✖ Could not open page:")):
                    advice = display_finding(TLS_CONTEXT_HINT, "tr")
                action(2 if level == "bad" else 1, "Site Sağlığı", health["url"], msg, advice, caption)
    else:
        sources.append(("Site Sağlığı", "Seçili host için denetim yok."))

    known_periods = {tuple(value) for value in selected_periods.values() if value}
    period_warning = ("Seçili kaynak dönemleri farklı; Kaynaklar ve dönemler bölümüne bakın." if len(known_periods) > 1 or len({p for p in previous_periods.values() if p}) > 1 else
                      "Bazı kaynak dönemleri bilinmiyor; eşit oldukları varsayılmaz." if len(selected_periods) > 1 and not all(selected_periods.values()) else "")
    # Stable order retains loss magnitude within traffic entries. No invented composite score.
    actions.sort(key=lambda row: -row[0])
    return dict(profile=profile["name"], url=profile["url"], sample=sample,
                generated="TEMSİLİ" if sample else datetime.now(timezone.utc).isoformat(timespec="seconds"),
                sources=sources, actions=actions, sections=sections, comparisons=comparisons,
                selected_periods=selected_periods, previous_periods=previous_periods, period_warning=period_warning)


def value(x):
    return "Bilinmiyor" if x is None else str(x)


def md_cell(x):
    text = escape(value(x), quote=False).replace("\r", " ").replace("\n", " ")
    return re.sub(r"([\\`*_[\]{}|!#])", r"\\\1", text)


def blocks(data):
    if data.get("comparisons"):
        yield "Dönem karşılaştırmaları", "Ayrı kaynaklar ve dönemler; birbirine oranlanmaz.", (
            "Metrik", "Önceki dönem", "Önceki", "Seçili dönem", "Seçili", "Fark", "Değişim", "Kapsam"), [
            (m["title"], m["previous_period"], metric_value(m, "before"), m["current_period"],
             metric_value(m, "current"), metric_value(m, "delta"), metric_value(m, "percent"), m["note"])
            for m in data["comparisons"]]
    yield "Kaynaklar", data.get("period_warning") or "Yüklenen sonuçların kapsamı", ("Kaynak", "Durum / dönem"), data["sources"]
    yield "Öncelikli eylemler", "3: yüksek, 2: inceleme önceliği, 1: fırsat/kontrol. Trafik kaybında en az 10 tıklama veya önceki en az 20 tıklamada %30 düşüş inceleme önceliğidir. Kesin Google kararı değildir.", (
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
             "<title>" + title + "</title><style>body{font:15px system-ui;color:#182638;background:#f6f8fa;margin:24px}h1,h2{color:#143b58}section{background:white;padding:18px;margin:18px 0;border:1px solid #dce4ea;border-radius:10px}table{border-collapse:collapse;width:100%}td,th{padding:8px;text-align:left;border-bottom:1px solid #dce4ea;overflow-wrap:anywhere}th{background:#eef4f8}div.scroll{overflow:auto}.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:12px}.metric{border:1px solid #dce4ea;padding:12px;border-radius:8px}.bar-track{height:9px;background:#e8edf1;margin:4px 0 10px}.bar-fill{height:100%;background:#176b98}.previous{background:#788d9e}@media print{body{background:white;margin:0}section{break-inside:auto}}</style>",
             "<body><h1>" + title + "</h1><p>" + escape(data["profile"] + " · " + data["url"]) + "</p><p>UTC: " + escape(data["generated"]) + "</p><p>" + escape(NOTICE) + "</p>"]
    if data.get("comparisons"):
        parts.append('<section><h2>Dönem karşılaştırmaları</h2><div class="charts">')
        for m in data["comparisons"]:
            parts.append('<div class="metric"><h3>' + escape(m["title"]) + '</h3>')
            fractions = bar_fractions(m)
            for i, (key, period) in enumerate((("before", "previous_period"), ("current", "current_period"))):
                parts.append("<p>" + escape(m[period] + " · " + metric_value(m, key)) + "</p>")
                if fractions is not None:
                    parts.append(f'<div class="bar-track"><div class="bar-fill {"previous" if i == 0 else ""}" style="width:{fractions[i]*100:.4f}%"></div></div>')
            parts.append("<p>" + escape("Fark: " + metric_value(m, "delta") + " · " + metric_value(m, "percent")) + "</p><p>" + escape(m["note"]) + "</p></div>")
        parts.append("</div></section>")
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
                 page=dict(rows=page_rows, currency=currency, caption="TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21", period=("2026-11-15", "2026-11-21")),
                 publisher=publisher_demo(), technical=technical_demo()[0], sample=True,
                 health=dict(url=profile["url"], mode="auto", scanned_at="TEMSİLİ", findings=(),
                             publisher_evidence=dict(page_status=200, final_url=profile["url"],
                                 html_publishers=("pub-456",), ads_txt_state="read",
                                 ads_txt_url=profile["url"] + "ads.txt", ads_txt_publishers=("pub-456",))),
                 query_report=dict(property=SAMPLE_PROPERTY, period=SAMPLE_DATES[2:],
                     table=dict(cols=[("Sorgu", "text"), ("Sayfa", "text"), ("Gösterim", "int"), ("Ort. sıra", "pos")],
                                rows=[("örnek sorgu", profile["url"] + "rehber", 400, 7),
                                      ("örnek sorgu", profile["url"] + "kelimeler", 200, 12)])),
                 sitemap_report=dict(property=SAMPLE_PROPERTY, period=SAMPLE_DATES[2:],
                     table=dict(cols=[("Sayfa", "text"), ("Tıklama", "int"), ("Gösterim", "int")],
                                rows=[(profile["url"] + "rehber", 700, 10000),
                                      (profile["url"] + "kelimeler", 20, 200)]),
                     evidence=dict(base=profile["url"], urls=(profile["url"] + "rehber", profile["url"] + "eski"),
                                   read_urlsets=1, complete=True, discovered_at="TEMSİLİ")))


def next_seo(profile, scans, traffic=None, selected=None, *, now=None):
    """One verification in the current session, never part of saved actions."""
    from . import diagnosis, technical
    from .technical_diff import timeline
    from .traffic_loss import validate_periods, GOOGLE_LIMIT
    from .url_migration import _url
    from urllib.parse import urlsplit
    now = now or datetime.now(timezone.utc)
    if not profile or not profile.get("url") or not _url(profile.get("url")):
        return None
    access, html, seen = [], {}, set()
    for row in scans:
        url = row.get("url") if isinstance(row, dict) else None
        if (not _url(url) or url.strip() != url or not scoped(profile["url"], url)
                or not within_site(profile, url) or urlsplit(profile["url"]).scheme != urlsplit(url).scheme):
            continue
        if url in seen:
            return None
        seen.add(url)
        stamp = next(iter(timeline([row], url)), None)
        if (not stamp or not timedelta(0) <= now-datetime.fromisoformat(stamp) <= timedelta(days=7)
                or row.get("error") != ""):
            continue
        checks = diagnosis.checks(row, str)
        if checks[diagnosis.HTTP].found is True:
            if (isinstance(row.get("issues"), (tuple, list))
                    and all(isinstance(item, (tuple, list)) and len(item) == 2
                            and type(item[0]) is int and 0 <= item[0] <= 3 for item in row["issues"])):
                access.append((row, stamp))
        elif (all(item.found is False for item in checks.values()) and row["canonical"][0] == url
              and type(row.get("meta_refresh")) is list and not row["meta_refresh"]
              and row.get("meta_refresh_truncated") is False):
            html[url] = stamp
    if access:
        best, stamp = min(access, key=lambda item: technical.priority(item[0], {}))
        return best["url"], stamp, best["status"], None

    proof = getattr(traffic, "seo_mix", None)
    if not proof:
        return None
    (prop, dates), url, pair, mix = proof
    if (url != selected or url not in html or not prop or prop != profile.get("sc")
            or traffic.diagnosis_scope != (prop, dates) or traffic.page_scope != ("google", prop, dates)
            or traffic.seo_pairs.get(url) != pair or not all(url in side for side in traffic.period_urls)
            or max(map(len, traffic.period_urls)) >= GOOGLE_LIMIT):
        return None
    try:
        a, b, c, d = validate_periods(*dates)
    except (TypeError, ValueError):
        return None
    if (c-b).days != 1 or not 4 <= (now.date()-d).days <= 14:
        return None
    old, new = pair
    if ([r for r in traffic if r[0] == url] != [(url, old[0], new[0], new[0]-old[0])]
            or new[0] >= old[0] or mix.status != "ok" or mix.net*100 > -1 or mix.within*100 > -1
            or not ctr_candidate(dict(impressions=new[1], ctr=mix.rates[1], position=new[3]))):
        return None
    return url, html[url], 200, (dates, old, new, mix)
