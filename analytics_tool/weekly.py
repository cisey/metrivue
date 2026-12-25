"""Two independent property/site totals per provider, in chronological order."""
from dataclasses import dataclass
from datetime import datetime, timezone

from .formatting import sc_safe_range
from .page_analysis import number
from .publisher import date_text, report_args
from .site_profiles import resolve_resources
from .traffic_loss import default_google_periods, property_contains, validate_periods

GA = ["activeUsers", "sessions", "screenPageViews"]
SC = ["clicks", "impressions", "ctr", "position"]
ADS = ["ESTIMATED_EARNINGS", "PAGE_VIEWS", "IMPRESSIONS", "CLICKS"]
LABELS = {
    "GA4": ("Etkin kullanıcı", "Oturum", "Görüntüleme"),
    "GSC": ("Tıklama", "Gösterim", "CTR", "Ort. sıra"),
    "AdSense": ("Tahmini gelir", "Sayfa gösterimi", "Reklam gösterimi", "Tıklama",
                "Sayfa RPM", "Gösterim / sayfa"),
}


def utc_day():
    return datetime.now(timezone.utc).date()


def defaults():
    return default_google_periods(utc_day(), days=7)


def periods(dates, today=None):
    start, end, first, last = validate_periods(*dates)
    if tuple(dates) != tuple(day.isoformat() for day in (start, end, first, last)):
        raise ValueError("YYYY-MM-DD")
    sc_safe_range("Özel aralık", first, last, today or utc_day())
    return (start, end), (first, last)


@dataclass(frozen=True)
class Total:
    values: tuple = ()
    quality: str = "Tam"
    currency: str = ""

    def value(self, index):
        return self.values[index] if index < len(self.values) else None


def total(values, warning=False, currency=""):
    quality = "Tam"
    if warning:
        quality = "Uyarılı / doğrulanmadı"
    elif None in values:
        quality = "Eksik"
    return Total(tuple(values), quality, currency)


def difference(before, after, index):
    old, new = before.value(index), after.value(index)
    if (before.quality != "Tam" or after.quality != "Tam" or None in (old, new)
            or before.currency != after.currency):
        return None, None
    change = new - old
    return change, change * 100 / old if old > 0 else None


def ga_pair(client, profile, ranges):
    previous, current = ranges
    rows = client.ga_rows(profile["ga"], dict(dims=[], mets=GA, strict_totals=True), current, previous)
    result = []
    for report in reversed(rows):
        metrics = report.get((), [])
        values = [number(metrics[i]) if i < len(metrics) else None for i in range(len(GA))]
        result.append(total(values, bool(report.notes) or report.incomplete))
    return tuple(result)


def search(client, profile, start, end):
    body = dict(startDate=start.isoformat(), endDate=end.isoformat(), type="web",
                dataState="final", aggregationType="byProperty")
    response = client.sc.searchanalytics().query(siteUrl=profile["sc"], body=body).execute()
    rows = response.get("rows", [])
    if not rows:
        return Total(quality="Eksik")
    if len(rows) != 1 or rows[0].get("keys") or response.get("responseAggregationType", "byProperty") != "byProperty":
        return Total(quality="Kapsam belirsiz")
    values = [number(rows[0].get(key)) for key in SC]
    if values[2] is not None:
        values[2] *= 100
    return total(values, response.get("warnings") or response.get("metadata"))


def adsense(client, profile, start, end):
    args = report_args(profile, start, end, ADS)
    response = client.ads.accounts().reports().generate(**args).execute()
    headers = response.get("headers", [])
    names = [h["name"] for h in headers]
    rows = response.get("rows", [])
    if sorted(names) != sorted(ADS) or len(rows) > 1:
        return Total(quality="Kapsam belirsiz")
    if "totalMatchedRows" in response and int(response["totalMatchedRows"]) == 0:
        return Total(quality="Eksik")
    cells = response.get("totals", {}).get("cells", [])
    if not cells and rows:
        cells = rows[0].get("cells", [])
    if len(cells) != len(names):
        return Total(quality="Eksik")
    data = {name: number(cell.get("value")) for name, cell in zip(names, cells)}
    currency = headers[names.index(ADS[0])].get("currencyCode") or ""
    warning = (response.get("warnings") or not currency
               or int(response.get("totalMatchedRows", len(rows))) > len(rows)
               or any(key in response and date_text(response[key]) != day.isoformat()
                      for key, day in (("startDate", start), ("endDate", end))))
    values = [data.get(key) for key in ADS]
    earnings, pages, impressions, _ = values
    result = total(values, warning, currency)
    rpm = per_page = None
    if pages and pages > 0:
        if earnings is not None:
            rpm = earnings * 1000 / pages
        if impressions is not None:
            per_page = impressions / pages
    return Total(result.values + (rpm, per_page), result.quality, currency)


def collect(client, profile, resources, dates):
    ranges = periods(dates)
    ga, sc, account, domain = resolve_resources(profile, *resources)
    skipped = Total(quality="Eşleşme yok")
    failed = Total(quality="Sorgu hatası")
    results = {key: (skipped, skipped) for key in LABELS}
    if ga:
        try:
            results["GA4"] = ga_pair(client, profile, ranges)
        except Exception:
            results["GA4"] = failed, failed

    def read(fetch, span):
        try:
            return fetch(client, profile, *span)
        except Exception:
            return failed

    def covers(prop):
        try:
            return property_contains(prop, profile["url"])
        except ValueError:
            return False

    if sc and covers(profile["sc"]):
        results["GSC"] = tuple(read(search, span) for span in ranges)
    if account and domain and covers("sc-domain:" + domain):
        results["AdSense"] = tuple(read(adsense, span) for span in ranges)
    return results


def demo():
    return {
        "GA4": (total((800, 920, 1500)), total((900, 1020, 1700))),
        "GSC": (total((200, 5000, 4, 8.43)), total((250, 5000, 5, 7.52))),
        "AdSense": (total((12, 1200, 2400, 20, 10, 2), currency="USD"),
                    total((15, 1500, 3300, 26, 10, 2.2), currency="USD")),
    }
