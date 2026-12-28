"""Canonical Turkish diagnostics with an English display view.

Only application-generated phrases are tagged. Provider/user text is never
parsed or rewritten. The str value remains the original for legacy callers,
quality classification, serialization and exports.
"""
import re


class LocalizedStatus(str):
    def __new__(cls, original, english):
        value = super().__new__(cls, original)
        value.english = english
        return value

    def __reduce__(self):
        return self.__class__, (str(self), self.english)


def display_status(value, language):
    return value.english if language == "en" and isinstance(value, LocalizedStatus) else str(value)


def combine(*parts, sep=""):
    return LocalizedStatus(sep.join(str(part) for part in parts),
                           sep.join(display_status(part, "en") for part in parts))


PHRASES = {
    "Politika": "Policy",
    "Trafik kaynağı": "Traffic source",
    "Tarayıcı": "Browser",
    "İşletim sistemi": "Operating system",
    "Seçili gelir": "Selected revenue",
    "Önceki gelir": "Previous revenue",
    "Gelir": "Revenue",
    "Eşlenmedi": "Not mapped",
    "Google kaynağı erişilemiyor": "Google resource unavailable",
    "Sorgulanmadı": "Not queried",
    "Satır dönmedi; sıfır varsayılmadı": "No rows returned; zero was not assumed",
    "Geçerli sayfa satırı yok": "No valid page rows",
    "Sayfa geliri bilinmiyor.": "Page revenue is unknown.",
    "Kısmi sonuç": "Partial result",
    "Web araması; üst satırlar, kapsam tam olmayabilir": "Web search; top rows, coverage may be incomplete",
    "5.000 satır sınırına ulaşıldı; sonuçlar eksik olabilir": "5,000-row limit reached; results may be incomplete",
    "Bilinmiyor: bitiş en az 3 gün önce olmalı (UTC); güncel tahmini gelir önceliklendirilmez.": "Unknown: end date must be at least 3 days ago (UTC); recent estimated revenue is not prioritized.",
    "Sayfa geliri bilinmiyor. PAGE_URL için son 30 gün içinde bir dönem seçin (saat dilimi payı: 29 gün UTC).": "Page revenue is unknown. For PAGE_URL, select a period within the last 30 days (time-zone buffer: 29 UTC days).",
    "Profil hostu ile seçili AdSense alan adı eşleştirilemedi. Sayfa geliri bilinmiyor.": "Profile host could not be matched to the selected AdSense domain. Page revenue is unknown.",
    "AdSense dönemi doğrulanamadı": "AdSense period could not be verified",
    "AdSense sütunları doğrulanamadı": "AdSense columns could not be verified",
    "AdSense satır sayısı doğrulanamadı": "AdSense row count could not be verified",
    "Sayfa geliri bilinmiyor. AdSense düşük trafik nedeniyle gösterim eşiğine ulaşmayan sayfaları filtreleyebilir.": "Page revenue is unknown. AdSense may filter pages below the impression threshold due to low traffic.",
    "Kesilmiş sonuç": "Truncated result",
    "AdSense API uyarı döndürdü": "AdSense API returned a warning",
    "Düşük trafikli sayfalar filtrelenmiş olabilir": "Low-traffic pages may have been filtered",
    "Geçmiş kayıt yok": "No history records",
    "Yerel geçmiş okunamadı": "Could not read local history",
    "GA4 eşikleme uygulayabilir; veri eksik olabilir.": "GA4 may apply thresholding; data may be incomplete.",
    "GA4 satır gruplaması nedeniyle veri kaybı bildiriyor.": "GA4 reports data loss due to row grouping.",
    "GA4 örneklenmiş veri döndürdü.": "GA4 returned sampled data.",
    "GA4 veri kesintisi bildiriyor; tarih aralığı eksik olabilir.": "GA4 reports a data interruption; the date range may be incomplete.",
    "GA4 satır sınırı veya tutarsız satır sayısı: sonuçlar eksik.": "GA4 row limit or inconsistent row count: results are incomplete.",
    "Eşleşen kayıt yok; uygunluk garantisi değil": "No matching records; not a compliance guarantee",
    "İlk 10 sayfa; liste eksik": "First 10 pages; list is incomplete",
    "Satır yok; sıfır varsayılmadı": "No rows; zero was not assumed",
    "API uyarısı veya eksik sonuç": "API warning or incomplete result",
    "AdSense toplamı satırla uyuşmuyor": "AdSense total conflicts with the row",
    "Toplam alındı": "Total received",
    "Toplam bilinmiyor": "Total unknown",
    "Boyut/filtre kombinasyonu uyumsuz": "Incompatible dimension/filter combination",
    "Hata nedeni bilinmiyor": "Error reason unknown",
    "Geçersiz parametre": "Invalid parameter",
    "Zorunlu parametre eksik": "Required parameter missing",
    "Geçersiz istek": "Invalid request",
    "Geçersiz istek parametresi": "Invalid request parameter",
    "İstek ön koşulu sağlanmadı": "Request precondition not met",
    "Erişim izni yok": "Permission denied",
    "Kimlik doğrulanamadı": "Authentication failed",
    "Kaynak sınırına ulaşıldı": "Resource limit reached",
    "Kaynak bulunamadı": "Resource not found",
    "Google API projede etkin değil": "Google API is not enabled in the project",
}


def generated_phrase(text):
    """Call only on text constructed by our own bounded status generators."""
    english = PHRASES.get(text)
    if text in ("1 URL", "1 satır", "1 eşleşen kayıt"):
        english = {"1 URL": "1 URL", "1 satır": "1 row", "1 eşleşen kayıt": "1 matching record"}[text]
    if english is None:
        for expression, template in (
            (r"(\d+) URL", "{0} URLs"),
            (r"(\d+) satır", "{0} rows"),
            (r"(\d+) eşleşen kayıt", "{0} matching records"),
            (r"(\d+) URL için yerel tarama kaydı", "Local scan records for {0} URLs"),
            (r"(\d+) kapsam/biçim dışı, (\d+) yinelenen URL", "{0} outside scope/invalid, {1} duplicate URLs"),
            (r"Alınamadı \(([^\r\n]+)\)", "Unavailable ({0})"),
            (r"Search Console için bitiş (\d{4}-\d{2}-\d{2}) veya öncesi olmalı \(4 günlük veri gecikme payı\)\.",
             "Search Console end date must be {0} or earlier (4-day data delay buffer)."),
            (r"alan: ([a-zA-Z, ]+)", "field: {0}"),
        ):
            match = re.fullmatch(expression, text)
            if match:
                english = template.format(*match.groups())
                break
    if english is None:
        # Formatting.google_api_error_reason emits only allowlisted codes.
        match = re.fullmatch(r"(.+) \(([A-Za-z_]+)\)", text)
        if match and match[1] in PHRASES:
            english = f"{PHRASES[match[1]]} ({match[2]})"
    return LocalizedStatus(text, english if english is not None else text)


def page_status(text):
    # page_analysis.collect builds this separator-delimited status only from
    # fixed application cues, counts and allowlisted error fields. No arbitrary
    # provider warning text or user strings are included in that map.
    return combine(*(generated_phrase(part) for part in text.split(" · ")), sep=" · ")
