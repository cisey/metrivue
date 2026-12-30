"""URL-exact combined page reports. Each Google source can fail independently."""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from SiteHealth import validate_http_url
from .formatting import adsense_period_matches, currency_code, format_position, google_api_error_reason
from .traffic_loss import property_contains
from .localized_status import page_status

LIMIT = 5000
NOTICE = ("Tam URL eşleşmesi; farklı host, yol, sorgu ve mobil URL'ler ayrı kalır. "
          "Bilinmiyor ≠ 0. En fazla 5.000 satır/kaynak alınır; Google tüm satırları döndürmeyebilir. "
          "Kaynakların saat dilimi ve güncelliği farklı olabilir. AdSense URL'si canonical olarak dönebilir. "
          "Teknik tarama tarihi, metrik döneminden bağımsızdır.")


def period(start, end):
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError as exc:
        raise ValueError("Tarih biçimi YYYY-AA-GG olmalı.") from exc
    if first > last:
        raise ValueError("Başlangıç bitişten sonra olamaz.")
    return first, last


def within_site(profile, url):
    try:
        validate_http_url(url)
        if profile["sc"]:
            return property_contains(profile["sc"], url)
        a, b = urlsplit(profile["url"]), urlsplit(url)
        return (a.scheme, a.netloc.lower()) == (b.scheme, b.netloc.lower())
    except (ValueError, TypeError, AttributeError):
        return False


def number(value):
    try:
        val = Decimal(str(value))
        return val if val.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def unique_rows(rows, profile, size, exact_host=None):
    """Reject ambiguous duplicates; never infer a missing count or URL."""
    output, duplicates = {}, set()
    excluded = 0
    for url, data in rows:
        if (not isinstance(url, str) or not within_site(profile, url) or len(data) != size
                or (exact_host and urlsplit(url).hostname != exact_host)):
            excluded += 1
            continue
        if url in output or url in duplicates:
            output.pop(url, None)
            duplicates.add(url)
            continue
        output[url] = tuple(number(v) for v in data)
    return output, excluded, len(duplicates)


def latest_history(path, profile):
    path = Path(path)
    if not path.is_file():
        return {}
    result = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for url, payload in db.execute("SELECT url, payload FROM scans ORDER BY scanned_at DESC"):
            if (url not in result or "previous" not in result[url]) and within_site(profile, url):
                entry = json.loads(payload)
                if entry.get("url") == url:
                    if url not in result:
                        result[url] = entry
                    elif entry.get("scanned_at", "") < result[url]["scanned_at"]:
                        result[url]["previous"] = entry
    return result


def joined_pages(profile, ga, sc, ads, history):
    keys = {profile["url"]} | ga.keys() | sc.keys() | ads.keys() | history.keys()
    rows = []
    for url in keys:
        if not within_site(profile, url):
            continue
        views, = ga.get(url, (None,))
        clicks, impressions, ctr, pos = sc.get(url, (None, None, None, None))
        earnings, = ads.get(url, (None,))
        rows.append(dict(url=url, views=views, clicks=clicks, impressions=impressions,
                         ctr=ctr, position=pos, earnings=earnings, scan=history.get(url)))
    def sort_key(row):
        return (row["clicks"] is None, -(row["clicks"] or 0), row["views"] is None,
                -(row["views"] or 0), row["url"])
    return sorted(rows, key=sort_key)


def adsense_error_reason(exc):
    """Only render known API codes. Free-text messages can contain request data."""
    return google_api_error_reason(exc)


def collect(client, profile, access, start, end, history_path):
    """One bounded call per available source. 'access' is exact resolved IDs from the app."""
    statuses, sources, currency = {}, {}, None

    def load(name, configured, allowed, size, getter):
        if not configured or not allowed:
            statuses[name] = "Eşlenmedi" if not configured else "Google kaynağı erişilemiyor"
            sources[name] = {}
            return
        try:
            raw, note = getter()
            if raw is None:
                sources[name] = {}
                statuses[name] = ("Sorgulanmadı · " + note) if note else "Sorgulanmadı"
                return
            host = profile["ad_domain"].lower() if name == "AdSense" else None
            entries, excluded, duplicate = unique_rows(raw, profile, size, host)
            sources[name] = entries
            statuses[name] = (f"{len(entries)} URL" if entries else "Satır dönmedi; sıfır varsayılmadı")
            if name == "AdSense" and raw and not entries:
                statuses[name] = "Geçerli sayfa satırı yok · Sayfa geliri bilinmiyor."
            elif name == "AdSense" and entries and (excluded or duplicate or note):
                statuses[name] += " · Kısmi sonuç"
            if excluded or duplicate:
                statuses[name] += f" · {excluded} kapsam/biçim dışı, {duplicate} yinelenen URL"
            if note:
                statuses[name] += " · " + note
        except Exception as exc:
            sources[name] = {}
            # Do not leak credentials or raw request URL into the report.
            status = getattr(getattr(exc, "resp", None), "status", None)
            if not isinstance(status, int) or not 100 <= status <= 599:
                status = None
            statuses[name] = "Alınamadı" + (f" (HTTP {status})" if status else f" ({type(exc).__name__})")
            if name == "AdSense" and status:
                statuses[name] += f" · {adsense_error_reason(exc)} · Sayfa geliri bilinmiyor."

    def ga():
        body = {"dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}],
                "dimensions": [{"name": "pageLocation"}],
                "metrics": [{"name": "screenPageViews"}],
                "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
                "limit": LIMIT}
        r = client.data.properties().runReport(property=profile["ga"], body=body).execute()
        result = r.get("rows", [])
        from .google_api import ga_completeness_notes
        note = " · ".join(ga_completeness_notes(r))
        return [(row["dimensionValues"][0]["value"], [row["metricValues"][0]["value"]]) for row in result], note

    def sc():
        from .formatting import sc_safe_range
        try:
            sc_safe_range("Özel aralık", start, end)
        except ValueError as exc:
            return None, str(exc)
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": ["page"],
                "rowLimit": LIMIT, "type": "web", "dataState": "final"}
        r = client.sc.searchanalytics().query(siteUrl=profile["sc"], body=body).execute()
        result = r.get("rows", [])
        note = "Web araması; üst satırlar, kapsam tam olmayabilir"
        if len(result) >= LIMIT:
            note += " · 5.000 satır sınırına ulaşıldı; sonuçlar eksik olabilir"
        return [(row["keys"][0], [row.get(k) for k in ("clicks", "impressions", "ctr", "position")])
                for row in result], note

    def ads():
        nonlocal currency
        from .publisher import recent_period
        today = datetime.now(timezone.utc).date()
        if recent_period(end, today):
            return None, "Bilinmiyor: bitiş en az 3 gün önce olmalı (UTC); güncel tahmini gelir önceliklendirilmez."
        # https://support.google.com/adsense/answer/11988478
        if start < today - timedelta(days=29):
            return None, "Sayfa geliri bilinmiyor. PAGE_URL için son 30 gün içinde bir dönem seçin (saat dilimi payı: 29 gün UTC)."
        # DOMAIN_CODE identifies the serving host, even for subdomains of a verified site.
        host = profile["ad_domain"].lower()
        if access[3] != profile["ad_domain"] or urlsplit(profile["url"]).hostname != host:
            return None, "Profil hostu ile seçili AdSense alan adı eşleştirilemedi. Sayfa geliri bilinmiyor."
        r = client.ads.accounts().reports().generate(
            account=profile["ad_account"], dateRange="CUSTOM",
            startDate_year=start.year, startDate_month=start.month, startDate_day=start.day,
            endDate_year=end.year, endDate_month=end.month, endDate_day=end.day,
            metrics=["ESTIMATED_EARNINGS"], dimensions=["PAGE_URL"],
            filters=["DOMAIN_CODE==" + host],
            orderBy=["-ESTIMATED_EARNINGS"], limit=LIMIT,
            reportingTimeZone="ACCOUNT_TIME_ZONE").execute()
        result = r.get("rows", [])
        headers = r.get("headers", [])
        if result and not adsense_period_matches(r, start, end):
            return [], "AdSense dönemi doğrulanamadı"
        if result and headers and [h.get("name") for h in headers] != ["PAGE_URL", "ESTIMATED_EARNINGS"]:
            return [], "AdSense sütunları doğrulanamadı"
        if result and int(r.get("totalMatchedRows", len(result))) < len(result):
            return [], "AdSense satır sayısı doğrulanamadı"
        currency = next((currency_code(h.get("currencyCode")) for h in headers
                         if h.get("name") == "ESTIMATED_EARNINGS"), None)
        notes = []
        if not result:
            notes.append("Sayfa geliri bilinmiyor. AdSense düşük trafik nedeniyle gösterim eşiğine "
                         "ulaşmayan sayfaları filtreleyebilir.")
        elif int(r.get("totalMatchedRows", len(result))) > len(result):
            notes.append("Kesilmiş sonuç")
        if r.get("warnings"):
            notes.append("AdSense API uyarı döndürdü")
            if result:
                notes.append("Düşük trafikli sayfalar filtrelenmiş olabilir")
        rows = []
        for row in result:
            cells = row.get("cells", [])
            url = cells[0].get("value") if cells else None
            rows.append((url, [cell.get("value") for cell in cells[1:]]))
        return rows, " · ".join(notes)

    load("GA4", profile["ga"], access[0], 1, ga)
    load("GSC", profile["sc"], access[1], 4, sc)
    load("AdSense", profile["ad_account"] and profile["ad_domain"], access[2] and access[3], 1, ads)
    try:
        history = latest_history(history_path, profile)
        statuses["Teknik"] = f"{len(history)} URL için yerel tarama kaydı" if history else "Geçmiş kayıt yok"
    except (OSError, ValueError, sqlite3.Error):
        statuses["Teknik"] = "Yerel geçmiş okunamadı"
        history = {}
    return joined_pages(profile, sources["GA4"], sources["GSC"], sources["AdSense"], history), {k: page_status(v) for k, v in statuses.items()}, currency


def show_number(value):
    return "Bilinmiyor" if value is None else format(value, "f")


def row_values(row, currency):
    scan = row["scan"]
    return (row["url"], show_number(row["clicks"]), show_number(row["impressions"]),
            "Bilinmiyor" if row["ctr"] is None else f'{row["ctr"] * 100:.2f}%',
            "Bilinmiyor" if row["position"] is None else format_position(row["position"]),
            show_number(row["views"]),
            "Bilinmiyor" if row["earnings"] is None else f'{row["earnings"]:.2f} {currency or "(para birimi bilinmiyor)"}',
            str(scan["status"]) if scan and scan.get("status") is not None else "Bilinmiyor",
            scan["scanned_at"] if scan else "Geçmiş yok")


def demo():
    from .traffic_loss import sample_scan
    from .site_profiles import make_profile
    profile = make_profile("TEMSİLİ", "https://pilot.example/rehber", "sc-domain:pilot.example")
    a = profile["url"]
    b = "https://pilot.example/rehber?m=1"
    c = "https://pilot.example/kelimeler"
    ga = {a: (Decimal(1200),), b: (Decimal(70),)}
    sc = {a: (Decimal(700), Decimal(10000), Decimal("0.07"), Decimal("5.4")),
          c: (Decimal(0), Decimal(100), Decimal(0), Decimal(20))}
    ads = {a: (Decimal("8.25"),), c: (Decimal(0),)}
    rows = joined_pages(profile, ga, sc, ads, {a: sample_scan(a)})
    return rows, {"GA4": "TEMSİLİ", "GSC": "TEMSİLİ", "AdSense": "TEMSİLİ", "Teknik": "TEMSİLİ yanıt; canlı tarama yok"}, "USD"


def demo_output():
    rows, statuses, currency = demo()
    return "\n".join(["TEMSİLİ — Sayfa analizi (canlı Google veya teknik tarama yapılmadı)",
                      "Örnek dönem: 2026-11-08 – 2026-11-14", NOTICE,
                      "Tam URL | GSC tıklama | Gösterim | CTR | Ort. sıra | GA4 görüntüleme | AdSense tahmini gelir | HTTP | Tarama UTC",
                      *(" | ".join(row_values(row, currency)) for row in rows),
                      *[f"{k}: {v}" for k, v in statuses.items()]])
