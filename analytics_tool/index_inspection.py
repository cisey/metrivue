"""Read-only Google index snapshot; never a live URL test or indexing request."""
from datetime import datetime, timezone
from urllib.parse import urlsplit
from .traffic_loss import property_contains

NOTICE = "Google'ın kayıtlı dizin durumu; canlı test değildir. Trafik kaybının nedenini tek başına kanıtlamaz."
FIELDS = (
    ("verdict", "Google değerlendirmesi"), ("coverageState", "Dizin kapsamı"),
    ("lastCrawlTime", "Google son tarama (UTC)"), ("pageFetchState", "Google sayfayı alma"),
    ("robotsTxtState", "robots.txt"), ("indexingState", "Dizine ekleme izni"),
    ("googleCanonical", "Google'ın seçtiği canonical"), ("userCanonical", "Bildirilen canonical"),
    ("crawledAs", "Tarayıcı türü"),
)
LABELS = {
    "PASS": "Geçti", "FAIL": "Başarısız", "NEUTRAL": "Nötr",
    "PARTIAL": "Kısmi", "ALLOWED": "İzinli", "DISALLOWED": "Engelli",
    "INDEXING_ALLOWED": "İzinli", "BLOCKED_BY_META_TAG": "Meta etiketi engeli",
    "BLOCKED_BY_HTTP_HEADER": "HTTP başlığı engeli", "BLOCKED_BY_ROBOTS_TXT": "robots.txt engeli",
    "SUCCESSFUL": "Başarılı", "NOT_FOUND": "Bulunamadı", "SOFT_404": "Soft 404",
    "SERVER_ERROR": "Sunucu hatası", "REDIRECT_ERROR": "Yönlendirme hatası",
    "ACCESS_DENIED": "Erişim reddedildi", "MOBILE": "Mobil", "DESKTOP": "Masaüstü",
}


def verified_property(profile, sites, url, source_property=None):
    prop = profile.get("sc") if profile else None
    if not prop or prop not in sites.values() or (source_property is not None and source_property != prop):
        raise ValueError("Önce erişilebilir Search Console mülkü eşlenmiş site profili seçin.")
    if urlsplit(url).fragment or not property_contains(prop, url):
        raise ValueError("URL seçili Search Console mülkünün kapsamında değil.")
    return prop


def inspect(client, prop, url, language="tr"):
    if urlsplit(url).fragment or not property_contains(prop, url):
        raise ValueError("URL mülk kapsamında değil.")
    response = client.sc.urlInspection().index().inspect(body={
        "inspectionUrl": url, "siteUrl": prop, "languageCode": "tr-TR" if language == "tr" else "en-US",
    }).execute(num_retries=0)
    result = response.get("inspectionResult", {}).get("indexStatusResult")
    if not isinstance(result, dict) or not result:
        raise ValueError("Google dizin durumu döndürmedi.")
    fields = {key: result[key] for key, _ in FIELDS if isinstance(result.get(key), str) and result[key]}
    if not fields:
        raise ValueError("Google dizin durumu döndürmedi.")
    return dict(property=prop, url=url, fetched=datetime.now(timezone.utc).isoformat(timespec="seconds"), fields=fields)


def display(key, value):
    if not value or value.endswith("_UNSPECIFIED"):
        return "Bilinmiyor"
    # Do not translate URLs or free-form Google coverage text.
    return LABELS.get(value, value) if key not in ("coverageState", "googleCanonical", "userCanonical", "lastCrawlTime") else value


def detail(record):
    return "\n".join([NOTICE, record["url"], "Mülk: " + record["property"],
                      "Sorgu zamanı (UTC): " + record["fetched"], "",
                      *(label + ": " + display(key, record["fields"].get(key)) for key, label in FIELDS)])
