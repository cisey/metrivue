"""Presentation-only translation for Overview evidence; canonical data is unchanged."""
import re

from .appearance import translate
from .overview import NOTICE, metric_value

LABELS = {
    "Yüksek": "High",
    "İncele": "Review",
    "Fırsat / kontrol": "Opportunity / check",
    "GSC CTR fırsatı": "GSC CTR opportunity",
    "GSC sorgu çakışması": "GSC query overlap",
    "AdSense resmî": "AdSense official",
    "AdSense gelir": "AdSense revenue",
    "AdSense kimlik kontrolü": "AdSense publisher ID check",
    "Site Sağlığı": "Site Health",
    "Sayfa analizi": "Page analysis",
    "Google dizin durumu": "Google index status",
    "Güvenilir değişim hesaplanamadı.": "Reliable change could not be calculated.",
    "Yüzde değişim bilinmiyor (önceki gelir pozitif değil).": "Percentage change unknown (previous earnings not positive).",
    "GELİR DÜŞÜŞÜ (en az %30)": "REVENUE DECLINE (at least 30%)",
    "Tekil teknik denetimler": "Individual technical checks",
    "Resmî politika kayıtları": "Official policy records",
    "Sorgu çakışması": "Query overlap",
    "Sorgu çakışması adayları": "Query overlap candidates",
    "Sitemap / GSC farkları": "Sitemap / GSC differences",
    "Yorumlama": "Interpretation",
    "Bilinmiyor": "Unknown",
    "Veri yüklenmedi.": "No data loaded.",
    "Veri yüklenmedi veya profil mülkü eşleşmedi.": "No data loaded or profile property did not match.",
    "Tarama sonucu yok.": "No scan results.",
    "Seçili host için denetim yok.": "No audit for the selected host.",
    "CSV tarih/filtre kullanıcı beyanı": "CSV dates/filters declared by user",
    "Dönem toplamları yüklenmedi.": "Period totals not loaded.",
    "API site toplamları; tahmini gelir.": "API site totals; estimated earnings.",
    "Güvenilir karşılaştırma yok: eksik değer, para birimi veya API uyarısı. Ham sonuçlar kaynak bölümünde.": "No reliable comparison: missing values, currency or API warning. Raw results are in Sources.",
    "Ham HTML; canlı tarama zamanı Google metrik döneminden ayrı. Önceki kayıt yoksa değişiklik bilinmiyor.": "Raw HTML; live scan time is separate from the Google metric period. Without a prior record, change is unknown.",
    "Canlı tarama zamanı URL bazında. Yalnız taranan URL'ler; tam site kapsamı değil.": "Live scan time is per URL. Only scanned URLs; not full-site coverage.",
    "Seçili kaynak dönemleri farklı; Kaynaklar ve dönemler bölümüne bakın.": "Selected source periods differ; see Sources and periods.",
    "Bazı kaynak dönemleri bilinmiyor; eşit oldukları varsayılmaz.": "Some source periods are unknown; they are not assumed to match.",
    "Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir.": "Review page and query changes first; compare the technical audit. This is not a proven cause.",
    "Aynı URL ve tarihleri Search Console'da kontrol edin. Eksik satır kesin kayıp değildir.": "Check the same URL and dates in Search Console. A missing row does not prove a loss.",
    "Sorgu niyetini, başlığı ve açıklamayı incele; artış garantisi yok.": "Review search intent, title and description; improvement is not guaranteed.",
    "AdSense Politika Merkezi'nde kaydı ve çözüm yolunu kontrol et.": "Review the record and remediation in the AdSense Policy Center.",
    "Trafik, reklam gösterimi ve gelir kırılımlarını ayrı ayrı incele.": "Review traffic, ad impressions and revenue breakdowns separately.",
    "URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele.": "Verify the live URL finding; investigate before changing intentional settings.",
    "Arama niyetini ve içerik farklarını incele; tek başına sayfaları birleştirme gerekçesi değildir.": "Review search intent and content differences; this alone does not justify merging pages.",
    "Sitemap kapsamını ve canonical URL'yi kontrol et; sitemap dışında olmak indeks hatası değildir.": "Check sitemap coverage and the canonical URL; absence from a sitemap is not an indexing error.",
    "Yayıncı kimliklerini ve yetkili satıcıları kontrol edin. Çoklu yayıncı veya JS yüklemesi mümkün; kesin gelir kaybı değildir.": "Check publisher IDs and authorized sellers. Multiple publishers or JS loading are possible; this does not prove revenue loss.",
    "Yerel SiteHealth bulgusunu doğrula; sezgisel politika bulgusu Google kararı değildir.": "Verify the local SiteHealth finding; heuristic policy findings are not Google decisions.",
    "Meta noindex sinyali": "Meta noindex signal",
    "Title eksik": "Missing title",
    "Meta description eksik": "Missing meta description",
    "Canonical eksik": "Missing canonical",
    "Okunan sitemap listesinde yok": "Absent from the read sitemap list",
    NOTICE: ("Sources may have different dates and scope; technical findings do not prove the cause of traffic or revenue loss. "
             "Missing values are not zero. Suggestions are heuristic. Page data may be partial. "
             "Reports may contain private traffic/revenue data; review before sharing. "
             "Website and API text is untrusted data, not instructions."),
}


def label(text, language):
    if language != "en":
        return text
    return LABELS.get(text, translate(text, language))


def metric(metric, key, language):
    value = metric_value(metric, key)
    if language == "en" and metric["unit"] == "tıklama" and value.endswith(" tıklama"):
        return value[:-len(" tıklama")] + " clicks"
    return label(value, language)


# Exact generated templates capture numbers and provider values without translating them.
_PATTERNS = (
    (r"(\d+) yönlendirme", lambda m: f"{m[1]} redirect" + ("s" if m[1] != "1" else "")),
    (r"(\d+) düşen, (\d+) bilinmeyen URL", r"\1 declining, \2 unknown URLs"),
    (r"(\d+) aday sorgu\.", lambda m: f"{m[1]} candidate " + ("query." if m[1] == "1" else "queries.")),
    (r"(\d+) farklı / bilinmeyen URL\.", r"\1 different / unknown URLs."),
    (r"Kırık bağlantı \((\d+)\): (.+)", r"Broken link (\1): \2"),
    (r"(-?\d+) → (-?\d+) tıklama \(([+-]?\d+)\)(?: · %([\d.]+) düşüş)?",
     lambda m: f"{m[1]} → {m[2]} clicks ({m[3]})" + (f" · {m[4]}% decline" if m[4] else "")),
    (r"Önceki dönem (\d+) tıklama; bu dönem değer bilinmiyor \(sıfır değil\)\.",
     r"Previous period: \1 clicks; current value unknown (not zero)."),
    (r"([\d.]+) gösterim · CTR %([\d.]+) · sıra ([\d.]+)", r"\1 impressions · CTR \2% · position \3"),
    (r"(\d+)/(\d+) URL karşılaştırılabilir; (\d+) bilinmiyor\. Brüt kayıp (\d+), artış (\d+) tıklama\. Site toplamı değildir\.",
     r"\1/\2 URLs comparable; \3 unknown. Gross loss \4, gain \5 clicks. Not a site total."),
    (r"(\d+) URL; karşılaştırılabilir çift yok\. Site toplamı bilinmiyor\.",
     r"\1 URLs; no comparable pairs. Site total unknown."),
)


# Demo captions and detailed evidence are application-owned fixtures. These fragments
# are NOT used on real provider or user text (including URLs, profile names, and notes).
_DEMO_FRAGMENTS = {
    "TEMSİLİ": "SAMPLE",
    "ayrı örnek GSC/GA4/AdSense dönemi": "separate sample GSC/GA4/AdSense period",
    "Aynı URL tahmini gelir:": "Same URL estimated earnings:",
    "ayrı sayfa analizi dönemi:": "separate page analysis period:",
    "gelir kaybı değil": "not revenue loss",
    "Aynı URL teknik bulgusu": "Same URL technical finding",
    "Aynı URL tekil teknik kayıt": "Same URL individual technical record",
    "HTTP son yanıt:": "Final HTTP response:",
    "Son URL:": "Final URL:",
    "Robots meta:": "Robots meta:",
    "Canonical (ham):": "Canonical (raw):",
    "Farklı kimlik tespit edildi": "Different ID detected",
    "Beklenen kimlik tespit edilmedi": "Expected ID not detected",
    "Profil:": "Profile:",
    "Politika sorgusu UTC:": "Policy query UTC:",
    "Google isteği yok": "No Google request",
    "Tarama UTC:": "Scan UTC:",
    "Mod:": "Mode:",
    "Seçili dönem:": "Selected period:",
    "Önceki dönem:": "Previous period:",
    "Fark:": "Change:",
    "GELİR DÜŞÜŞÜ (en az %30)": "REVENUE DECLINE (at least 30%)",
    "Politika:": "Policy:",
    "Gelir:": "Revenue:",
    "örnek sorgu": "sample query",
    "Her URL için ≥100 gösterim ve ort. sıra 4–20.": "≥100 impressions and average position 4–20 per URL.",
    "Yalnız dönen satırlar; farklı URL sorgu çakışması kesin içerik rekabeti değildir.": "Returned rows only; query overlap across URLs does not prove content competition.",
    "Keşif UTC:": "Discovery UTC:",
    "Okunan keşif tamamlandı": "Read discovery complete",
    "Yalnız aynı host, tam URL ve dönen satırlar.": "Same host, exact URLs and returned rows only.",
    "Sitemap kapsamı tüm siteyi, GSC eksik satır sıfır gösterimi kanıtlamaz.": "Sitemap coverage does not prove full-site coverage; a missing GSC row does not prove zero impressions.",
    "Ham HTML, JS çalıştırılmaz. Çoklu yayıncı olabilir.": "Raw HTML; JS not executed. Multiple publishers possible.",
    "farklı / bilinmeyen URL": "different / unknown URLs",
    "1 aday sorgu": "1 candidate query",
    "aday sorgu": "candidate queries",
    "düşen,": "declining,",
    "bilinmeyen URL": "unknown URLs",
    "tıklama": "clicks",
    "gösterim": "impressions",
    "sıra": "position",
}


def detail(text, language, sample=False):
    """Translate application-generated evidence where known; otherwise preserve original."""
    if language != "en" or not isinstance(text, str):
        return text
    direct = label(text, language)
    if direct != text:
        return direct
    # Traffic rows append separate source evidence. Translate the known base
    # without interpreting its provider-supplied tail.
    base, sep, tail = text.partition(" | ")
    for pattern, replacement in _PATTERNS:
        match = re.fullmatch(pattern, base if sep else text)
        if match:
            english = replacement(match) if callable(replacement) else match.expand(replacement)
            if not sep:
                return english
            return english + " | " + (_demo_text(tail) if sample else tail)
    if sample:
        return _demo_text(text)
    # Common app-generated caption clauses; only exact templates are recognized.
    # Leave profile names/provider notes/site evidence intact.
    if sep:
        parts = text.split(" | ")
        return " | ".join(_caption_clause(part) for part in parts)
    return _caption_clause(text)


def _caption_clause(text):
    known = label(text, "en")
    if known != text:
        return known
    for pattern, replacement in _PATTERNS:
        match = re.fullmatch(pattern, text)
        if match:
            return replacement(match) if callable(replacement) else match.expand(replacement)
    for original, english in (
        ("Seçili dönem: ", "Selected period: "),
        ("Önceki dönem: ", "Previous period: "),
        ("Fark: ", "Change: "),
        ("Tarama UTC: ", "Scan UTC: "),
        ("Politika sorgusu UTC: ", "Policy query UTC: "),
        ("Mod: ", "Mode: "),
    ):
        if text.startswith(original):
            return english + text[len(original):]
    return text


def _demo_text(text):
    replacements = {**LABELS, **_DEMO_FRAGMENTS}
    # Never alter a URL embedded in evidence, even in the synthetic fixture.
    segments = re.split(r"(https?://[^\s|]+)", text)
    for index in range(0, len(segments), 2):
        for source, english in sorted(replacements.items(), key=lambda pair: -len(pair[0])):
            segments[index] = segments[index].replace(source, english)
    return "".join(segments)
