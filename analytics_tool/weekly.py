"""Two independent property/site totals per provider, in chronological order."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re

from .formatting import adsense_period_matches, currency_code, sc_safe_range
from .page_analysis import number
from .publisher import conflicting_total, report_args
from .site_profiles import resolve_resources
from .traffic_loss import default_google_periods, property_contains, validate_periods, sc_envelope_clear, sc_rows

GA = ["activeUsers", "sessions", "screenPageViews"]
SC = ["clicks", "impressions", "ctr", "position"]
ADS = ["ESTIMATED_EARNINGS", "PAGE_VIEWS", "IMPRESSIONS", "CLICKS"]
AFC_PRODUCT = "AFC"
AFC_SCOPE_TAG = "PRODUCT_CODE=AFC"


def afc_scope(profile):
    """Separate product and metric identity; never interchangeable with site totals."""
    return (profile["ad_account"], profile["ad_domain"], "ACCOUNT_TIME_ZONE", AFC_SCOPE_TAG, tuple(ADS))


def is_afc_scope(candidate):
    return isinstance(candidate, tuple) and len(candidate) == 5 and candidate[3] == AFC_SCOPE_TAG


def afc_pair_comparable(pair, profile, dates):
    """Only exact product, site, requested dates, complete evidence and same currency."""
    if not isinstance(pair, tuple) or len(pair) != 2:
        return False
    try:
        spans = periods(dates)
        expected = afc_scope(profile)
        return all(isinstance(item, Total) and item.quality == "Tam" and item.scope == expected
                   and item.period == tuple(day.isoformat() for day in span)
                   and currency_code(item.currency)
                   and len(item.values) == len(LABELS["AdSense"])
                   and all(value is not None for value in item.values[:4])
                   for item, span in zip(pair, spans)) and pair[0].currency == pair[1].currency
    except (KeyError, TypeError, ValueError):
        return False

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
    # Exact provenance for local revenue attribution; other reports need not set it.
    scope: tuple = ()
    period: tuple = ()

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
    if is_afc_scope(before.scope) or is_afc_scope(after.scope):
        if before.scope != after.scope or before.scope[4] != tuple(ADS):
            return None, None
        try:
            if len(before.period) != 2 or len(after.period) != 2:
                return None, None
            periods((*before.period, *after.period))
        except (TypeError, ValueError):
            return None, None
    if (before.quality != "Tam" or after.quality != "Tam" or None in (old, new)
            or before.currency != after.currency):
        return None, None
    change = new - old
    return change, change * 100 / old if old > 0 else None


def metric(value):
    if isinstance(value, str) and not re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", value):
        return None
    parsed = number(value)
    # Reject extreme exponents before calculating ratios or formatting fixed-point values.
    if parsed is None or not -324 <= parsed.adjusted() <= 308:
        return None
    return parsed


def count(value):
    parsed = metric(value)
    if parsed is None or parsed < 0 or parsed != parsed.to_integral_value():
        return None
    return parsed


def ga_pair(client, profile, ranges):
    previous, current = ranges
    rows = client.ga_rows(profile["ga"], dict(dims=[], mets=GA, strict_totals=True), current, previous)
    result = []
    for report in reversed(rows):
        metrics = report.get((), [])
        if len(metrics) != len(GA) or len(report) != 1:
            result.append(Total(quality="Eksik"))
            continue
        values = [count(value) for value in metrics]
        item=total(values, bool(report.notes) or report.incomplete)
        result.append(Total(item.values,item.quality, scope=getattr(report,"diagnosis_scope",()),
                            period=getattr(report,"diagnosis_period",())))
    return tuple(result)


def search(client, profile, start, end):
    body = dict(startDate=start.isoformat(), endDate=end.isoformat(), type="web",
                dataState="final", aggregationType="byProperty")
    response = client.sc.searchanalytics().query(siteUrl=profile["sc"], body=body).execute()
    try:
        rows = sc_rows(response)
    except ValueError:
        return Total(quality="Kapsam belirsiz")
    if not rows:
        return Total(quality="Eksik")
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
            or rows[0].get("keys", []) != [] or response.get("responseAggregationType", "byProperty") != "byProperty"):
        return Total(quality="Kapsam belirsiz")
    clicks, impressions, ctr, position = (rows[0].get(key) for key in SC)
    ctr, position = metric(ctr), metric(position)
    values = (count(clicks), count(impressions),
              ctr * 100 if ctr is not None and 0 <= ctr <= 1 else None,
              position if position is not None and position >= 1 else None)
    result = total(values, not sc_envelope_clear(response))
    verified = response.get("responseAggregationType") == "byProperty" and sc_envelope_clear(response)
    return Total(result.values, result.quality, scope=(profile["sc"], "web", "final", "byProperty", "PT", "overall") if verified else (),
                 period=(start.isoformat(), end.isoformat()) if verified else ())


def adsense(client, profile, start, end, *, product=None):
    if product not in (None, AFC_PRODUCT):
        raise ValueError("Unsupported AdSense product scope")
    args = report_args(profile, start, end, ADS)
    if product == AFC_PRODUCT:
        # Preserve the exact site filter; a second filter is AND, never fallback.
        args["filters"] = [*args["filters"], "PRODUCT_CODE==" + AFC_PRODUCT]

    response = client.ads.accounts().reports().generate(**args).execute()
    headers = response.get("headers", [])
    names = [h["name"] for h in headers]
    rows = response.get("rows", [])
    if sorted(names) != sorted(ADS) or not isinstance(rows, list) or len(rows) > 1:
        return Total(quality="Kapsam belirsiz")
    matched = count(response.get("totalMatchedRows", len(rows)))
    if matched is None or ("totalMatchedRows" in response and matched == 0):
        return Total(quality="Eksik")
    cells = response.get("totals", {}).get("cells", [])
    if rows:
        row_cells = rows[0].get("cells", [])
        if not isinstance(row_cells, list) or len(row_cells) != len(names):
            return Total(quality="Eksik")
        if not cells:
            cells = row_cells
    if conflicting_total(response):
        return Total(quality="Kapsam belirsiz")
    if len(cells) != len(names):
        return Total(quality="Eksik")
    # Earnings can include negative adjustments. Only event counts must be nonnegative.
    data = {name: metric(cell.get("value")) if name == "ESTIMATED_EARNINGS" else count(cell.get("value"))
            for name, cell in zip(names, cells)}
    currency = currency_code(headers[names.index(ADS[0])].get("currencyCode")) or ""
    exact_period = adsense_period_matches(response, start, end)
    # Keep legacy totals visible, but do not compare unverified periods.
    warning = response.get("warnings") or not currency or matched > len(rows) or not exact_period
    values = [data.get(key) for key in ADS]
    earnings, pages, impressions, _ = values
    result = total(values, warning, currency)
    rpm = per_page = None
    if pages and pages > 0:
        if earnings is not None:
            rpm = earnings * 1000 / pages
        if impressions is not None:
            per_page = impressions / pages
    # Only the known request scope and checked inclusive response dates are used.
    # Contradictory row counts are not a complete comparison.
    quality = "Kapsam belirsiz" if matched < len(rows) else result.quality
    def metric_cells_are_consistent():
        if rows and response.get("totals", {}).get("cells"):
            raw = rows[0].get("cells", [])
            parsed = [metric(cell.get("value")) if name == ADS[0] else count(cell.get("value"))
                      for name, cell in zip(names, raw)]
            if any(v is None for v in parsed) or parsed != [data[name] for name in names]:
                return False
        for header in headers:
            expected_type = "METRIC_CURRENCY" if header["name"] == ADS[0] else "METRIC_TALLY"
            if header.get("type") != expected_type or (
                    expected_type == "METRIC_TALLY" and header.get("currencyCode")):
                return False
        return True
    exact_period = (exact_period and ("warnings" not in response or isinstance(response["warnings"],list) and not response["warnings"])
                    and metric_cells_are_consistent()
                    and "totalMatchedRows" in response and matched == len(rows))
    if product == AFC_PRODUCT:
        exact_period = exact_period and bool(currency) and all(value is not None for value in values)
        if not exact_period:
            # Narrow comparison never treats malformed/missing provenance as complete.
            quality = "Uyarılı / doğrulanmadı"
    requested_scope = afc_scope(profile) if product == AFC_PRODUCT else (
        profile["ad_account"], profile["ad_domain"], "ACCOUNT_TIME_ZONE")
    # Only attach evidence when the request's dimensions and dates are exact.
    # Keep the existing weekly report behavior for older totals-only responses.
    return Total(result.values + (rpm, per_page), quality, currency,
                 requested_scope if exact_period else (),
                 (start.isoformat(), end.isoformat()) if exact_period else ())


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


def collect_afc(client, profile, resources, dates):
    """Two explicit AFC site totals, kept out of the ordinary weekly result map."""
    spans = periods(dates)
    _, _, account, domain = resolve_resources(profile, *resources)
    skipped = Total(quality="Eşleşme yok")
    failed = Total(quality="Sorgu hatası")
    if not account or not domain or not property_contains("sc-domain:" + domain, profile["url"]):
        return skipped, skipped
    def read(span):
        try:
            return adsense(client, profile, *span, product=AFC_PRODUCT)
        except Exception:
            return failed
    return tuple(read(span) for span in spans)


def demo(dates=None, revenue_pair=None):
    spans = periods(tuple(dates or defaults()))
    ads_values = ((12, 1200, 2400, 20, 10, 2), (9, 1500, 2700, 18, 6, 1.8))
    if revenue_pair is not None:
        # Explicit, local-only synthetic fixture: preserve the originating sample totals.
        from decimal import Decimal
        amounts = tuple(Decimal(str(value)) for value in revenue_pair)
        if len(amounts) != 2 or any(not value.is_finite() or value < 0 for value in amounts):
            raise ValueError("Invalid sample revenue")
        ads_values = tuple((value, pages, impressions, clicks, value * 1000 / pages, ratio)
                           for value, (_, pages, impressions, clicks, _, ratio) in zip(amounts, ads_values))
    scope = ("sample", "sample", "ACCOUNT_TIME_ZONE")
    return {
        "GA4": tuple(Total(values,scope=("sample","all","property_time","Etc/UTC",tuple(GA)),
                           period=tuple(day.isoformat() for day in span))
                     for values,span in zip(((800,920,1500),(900,1020,1700)),spans)),
        "GSC": tuple(Total(values, scope=("sample", "web", "final", "byProperty", "PT", "overall"),
                           period=tuple(day.isoformat() for day in span))
                     for values, span in zip(((200, 5000, 4, 8.43), (250, 5000, 5, 7.52)), spans)),
        "AdSense": tuple(Total(values, currency="USD", scope=scope,
                               period=tuple(day.isoformat() for day in span))
                         for values, span in zip(ads_values, spans)),
    }
