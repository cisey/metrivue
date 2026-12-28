"""Display-only helpers for reporting tabs; never rewrite provider/user data."""
import re
import tkinter as tk

from .appearance import translate
from .localized_status import LocalizedStatus, display_status
from .overview_display import detail as overview_detail


def ui_language(app):
    prefs = getattr(app, "ui_preferences", {})
    if "language" in prefs:
        return prefs["language"]
    tr = getattr(app, "tr", None)
    return "en" if callable(tr) and tr("TEMSİLİ") == "SAMPLE" else "tr"


class LocalizedVar(tk.StringVar):
    """Keep the canonical string independently of its language-specific display."""

    def __init__(self, owner, app, value="", formatter=None):
        self.raw = value
        self.language = ui_language(app)
        self.formatter = formatter or status_text
        super().__init__(master=owner, value=value)

    def set(self, value):
        self.raw = value
        super().set(value)

    def relocalize(self, language):
        self.language = language
        super().set(self.raw)

    def display(self, language):
        return self.formatter(self.get(), language)


LABELS = {
    "Bilinmiyor": "Unknown",
    "Geçmiş yok": "No history",
    "Alınamadı": "Unavailable",
    "Eşlenmedi": "Not mapped",
    "AdSense toplamı satırla uyuşmuyor": "AdSense total conflicts with the row",
    "AdSense dönemi doğrulanamadı": "AdSense period could not be verified",
    "AdSense sütunları doğrulanamadı": "AdSense columns could not be verified",
    "AdSense satır sayısı doğrulanamadı": "AdSense row count could not be verified",
    "Satır yok; sıfır varsayılmadı": "No rows, zero was not assumed",
    "Google kaynağı erişilemiyor": "Google resource unavailable",
    "Sorgulanmadı": "Not queried",
    "Önce iki dönemi karşılaştırın.": "Compare the two periods first.",
    "Karşılaştırılabilir negatif tıklama farkı bulunmadı.": "No comparable negative click difference found.",
    "Bu URL için teknik tarama kaydı yok. Temsili veri.": "No technical scan record for this URL. Sample data.",
    "Bu URL için teknik tarama kaydı yok. İsterseniz denetleyin.": "No technical scan record for this URL. Run an audit if needed.",
    "Önce Siteleri yönet ekranında Search Console mülkünü kaydedin veya manuel seçime geçin.": "Save the Search Console property in Manage sites or switch to manual selection.",
    "İki CSV'nin aynı mülk ve filtrelere ait olduğunu onaylayın.": "Confirm both CSVs use the same property and filters.",
    "Temsili örnek için manuel site seçimine geçin.": "Switch to manual site selection for the sample.",
    "Temsili ve gerçek verileri karıştırmayın; örnek düğmesini kullanın.": "Do not mix sample and real data; use the sample button.",
    "Tarih, mülk veya Google satırları geçersiz; tarihleri ve site seçimini kontrol edin.": "Invalid dates, property or Google rows; review dates and site selection.",
    "Google raporu alınamadı.": "Could not retrieve Google report.",
    "TEMSİLİ; Google isteği yok": "SAMPLE; no Google request",
    "TEMSİLİ yanıt; canlı tarama yok": "SAMPLE response; no live scan",
    "CSV için kaynak/arama türü/filtre adı girin; farklı filtreleri ayrı adlandırın.": "Enter source/search type/filter for CSV; give different filters distinct names.",
    "Takip hatası": "Monitor error",
    "Henüz denetlenmedi.": "Not audited yet.",
    "Önceki gözlem yok.": "No previous observation.",
    "İki gözlemden biri erişilemedi; bulgu değişimi doğrulanamadı.": "One observation unavailable; finding change could not be verified.",
    "İstek sınırı": "Request limit",
    "İptal/istek sınırı": "Cancelled/request limit",
    "Pozitif istek bütçesi ve 0,5–60 saniye bekleme girin.": "Enter a positive request budget and a 0.5–60 second delay.",
}


def label(value, language):
    if language != "en" or not isinstance(value, str):
        return value
    return LABELS.get(value, translate(value, language))


def status_text(text, language):
    """Translate known UI-generated templates, leaving captured payloads unchanged."""
    if language != "en" or not isinstance(text, str):
        return text
    exact = label(text, language)
    if exact != text:
        return exact
    for prefix, english in (
        ("Karşılaştırılamadı: ", "Could not compare: "),
        ("Teknik denetim çalışıyor: ", "Technical audit running: "),
        ("Teknik denetim: ", "Technical audit: "),
        ("Plan etkin · Sonraki çalışma UTC: ", "Plan enabled · Next run UTC: "),
        ("Yerel geçmiş açılamadı: ", "Could not open local history: "),
        ("Plan kaydedilemedi: ", "Could not save plan: "),
        ("Plan durdurulamadı: ", "Could not stop plan: "),
        ("Tarama başlatılamadı: ", "Could not start scan: "),
        ("Yerel plan kontrolü başarısız: ", "Local plan check failed: "),
        ("Geçmiş yenilenemedi: ", "Could not refresh history: "),
        ("Metrikler kaydedilemedi: ", "Could not save metrics: "),
    ):
        if text.startswith(prefix):
            payload = text[len(prefix):]
            # Known application validation messages may be translated; arbitrary
            # exceptions, filenames, URLs and user/provider values are preserved.
            return english + (label(payload, language) if prefix == "Karşılaştırılamadı: " else payload)
    for pattern, replacement in (
        (r"(TEMSİLİ veri\. )?(.+) · (\d+) URL · Eksikler bilinmiyor; kapsam: Bilgi\.",
         lambda m: ("SAMPLE data. " if m[1] else "") + m[2] + f" · {m[3]} URLs · Missing values unknown; scope: Info."),
        (r"Seçili site: (.+)\. CSV dosyalarını seçin\.", r"Selected site: \1. Select CSV files."),
        (r"Google raporu alınamadı \(HTTP (\d+)\)\.", r"Could not retrieve Google report (HTTP \1)."),
        (r"Rapor alınamadı \(([^)]+)\)\.", r"Could not retrieve report (\1)."),
        (r"(.+?) · Tüm GA4 trafiği, GSC web araması\.(.*)", lambda m: m[1] + " · All GA4 traffic, GSC web search." + page_status_tail(m[2], language)),
        (r"(.+) · Teknik takip taraması sürüyor\.\.\.", r"\1 · Technical monitoring scan running…"),
        (r"(\d+) bilinen dönem değeri kaydedildi/güncellendi\. Temsili ve eksik veriler kaydedilmedi\.",
         r"\1 known period values saved/updated. Sample and missing data were not saved."),
        (r"(.+) · Takip: (\d+)/(\d+) URL · (\d+) istek · (\d+) yeni, (\d+) artık gözlenmiyor, (\d+) HTTP değişimi, (\d+) bilinmiyor\.",
         r"\1 · Monitor: \2/\3 URLs · \4 requests · \5 new, \6 no longer observed, \7 HTTP changes, \8 unknown."),
        (r"(.+) · Takip: Hata: (.+)", r"\1 · Monitor: Error: \2"),
        (r"Takip: (.+) · sonuç hazır", r"Monitor: \1 · result ready"),
        (r"TEMSİLİ · (\d+) URL, (\d+) temsili istek; canlı ağ yok\.", r"SAMPLE · \1 URLs, \2 sample requests; no live network."),
        (r"İşlem tamamlanamadı \(([^)]+)\)\.", r"Could not complete operation (\1)."),
    ):
        m = re.fullmatch(pattern, text, flags=re.S)
        if m:
            return replacement(m) if callable(replacement) else m.expand(replacement)
    return text


def page_status_tail(tail, language):
    """A flattened live tail is opaque; its separators may belong to providers."""
    if tail == " Raporlar alınıyor..." and language == "en":
        return " Retrieving reports…"
    return tail


def page_report_status(name, start, end, statuses, language):
    """Render trusted app headings from structured fields; values are opaque."""
    scope = "All GA4 traffic, GSC web search." if language == "en" else "Tüm GA4 trafiği, GSC web araması."
    heading = f"{name} · {start} – {end} · {scope}"
    if statuses is None:
        return heading + (" Retrieving reports…" if language == "en" else " Raporlar alınıyor...")
    # The mapping identifies genuine app-source boundaries. Never split or
    # translate provider text, even if it contains a lookalike source label.
    return heading + " | " + " | ".join(
        f"{label(source, language)}: {display_status(value, language)}" for source, value in statuses.items()
    )


def source_status(part, language):
    name, sep, value = part.partition(": ")
    known_sources = ("GA4", "GSC", "AdSense", "Teknik", "Politika", "Gelir",
                     "Seçili gelir", "Önceki gelir", "Trafik kaynağı", "Tarayıcı",
                     "İşletim sistemi", "Ülke", "Cihaz")
    if language != "en" or not sep or name not in known_sources:
        return part
    # Do not translate arbitrary provider messages, only known app statuses.
    return str(label(name, language)) + sep + str(label(value, language))


def revenue_summary(text, language):
    return overview_detail(text, language, sample=False)


def revenue_status(data, language, sample):
    caption, fetched = data["caption"], data["fetched"]
    if sample and language == "en" and caption.startswith("TEMSİLİ · "):
        caption = "SAMPLE · " + caption[len("TEMSİLİ · "):]
    prefix = "Policy query UTC: " if language == "en" else "Politika sorgusu UTC: "
    parts = [f"{label(key, language)}: {display_status(value, language) if isinstance(value, LocalizedStatus) else label(value, language)}"
             for key, value in data["statuses"].items()]
    return caption + "\n" + prefix + (label(fetched, language) if sample else fetched) + "\n" + " | ".join(parts)


def technical_detail(text, language, sample=False):
    """Translate known headings, never rewrite raw technical evidence values."""
    if language != "en":
        return text
    if not sample:
        # Live technical_text contains unrestricted multiline HTML attribute
        # values and error text. There is no trustworthy line delimiter for
        # distinguishing those from app headings. Keep the whole evidence exact.
        # Only recognize the complete, app-generated no-record/status templates.
        fixed = (
            "Önce iki dönemi karşılaştırın.",
            "Karşılaştırılabilir negatif tıklama farkı bulunmadı.",
            "Teknik denetim henüz yapılmadı.",
            "Bu URL için teknik tarama kaydı yok. Temsili veri.",
            "Bu URL için teknik tarama kaydı yok. İsterseniz denetleyin.",
        )
        if text in fixed:
            return label(text, language)
        if re.fullmatch(r"Teknik denetim(?: çalışıyor)?: [^\r\n]+", text):
            return status_text(text, language)
        match = re.fullmatch(
            r"Seçili URL: ([^\r\n]+) \(fark: ([^\r\n]+) tıklama\)\n"
            r"Bu URL için yerel teknik tarama kaydı yok\. Hızlı URL kontrolü ile denetleyebilirsiniz\.",
            text)
        if match:
            return (f"Selected URL: {match[1]} (change: {label(match[2], language)} clicks)\n"
                    "No local technical scan record for this URL. Run Quick URL check to audit it.")
        return text
    exact = status_text(text, language)
    if exact != text:
        return exact
    result = []
    for line in text.splitlines():
        known = label(line, language)
        if known == line:
            for tr, en in (
                ("Seçili URL: ", "Selected URL: "),
                ("Taranan URL: ", "Scanned URL: "),
                ("Tarama zamanı (UTC): ", "Scan time (UTC): "),
                ("HTTP son yanıt: ", "Final HTTP response: "),
                ("Son URL: ", "Final URL: "),
                ("Canonical (ham): ", "Canonical (raw): "),
            ):
                if line.startswith(tr):
                    known = en + line[len(tr):]
                    if tr == "Seçili URL: ":
                        known = re.sub(r" \(fark: (.+) tıklama\)$", r" (change: \1 clicks)", known)
                    break
            else:
                if sample:
                    known = {
                        "TEMSİLİ teknik yanıt — canlı tarama yapılmadı.": "SAMPLE technical response — no live scan.",
                        "Geçmiş kayıt yok, yalnız bugünkü durum.": "No history; only current state.",
                        "Tarama zamanı ile trafik düşüşünün çakışması kesin neden değildir.": "A matching scan date and traffic drop do not prove causation.",
                    }.get(line, line)
                if line == "Bu URL için yerel teknik tarama kaydı yok. Hızlı URL kontrolü ile denetleyebilirsiniz.":
                    known = "No local technical scan record for this URL. Run Quick URL check to audit it."
        result.append(known)
    return "\n".join(result)

def monitor_evidence(text, language, sample):
    if language != "en" or not sample:
        return text
    base, sep, tail = text.partition(" [Önceki geçerli: ")
    known = label(base, language)
    return (overview_detail(base, language, sample=True) if known == base else known) + (" [Previous valid: " + tail if sep else "")
