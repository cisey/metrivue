"""Exact selected-page Search Console query comparison; missing is not zero."""
import math

from .traffic_loss import GOOGLE_LIMIT, property_contains, validate_periods
from .formatting import format_position, sc_safe_range

METRICS = ("clicks", "impressions", "ctr", "position")
NOTICE = ("Yalnız web araması ve tamamlanmış veri; dönem başına en fazla 5.000 üst sorgu satırı. "
          "Anonim ve dönmeyen sorgular nedeniyle toplamlar sayfa raporuyla eşleşmeyebilir. "
          "— bilinmiyor, sıfır değildir; değişim tek başına kesin neden değildir.")


def parse_rows(response):
    result = {}
    for row in response.get("rows", []):
        keys = row.get("keys", [])
        if len(keys) != 1 or not isinstance(keys[0], str) or not keys[0] or keys[0] in result:
            raise ValueError("Invalid or duplicate query")
        values = []
        for key in METRICS:
            value = row.get(key)
            if value is not None:
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or not math.isfinite(value) or value < 0
                        or (key in ("clicks", "impressions") and not float(value).is_integer())
                        or (key == "ctr" and value > 1)
                        or (key == "position" and 0 < value < 1)):
                    raise ValueError("Invalid query metric")
                if key in ("clicks", "impressions"):
                    value = int(value)
            values.append(None if key == "position" and value == 0 else value)
        result[keys[0]] = tuple(values)
    return result


def compare_queries(previous, current):
    missing = (None,) * len(METRICS)
    rows = []
    for query in previous.keys() | current.keys():
        old, new = previous.get(query, missing), current.get(query, missing)
        changes = tuple(b - a if a is not None and b is not None else None
                        for a, b in zip(old, new))
        rows.append((query, old, new, changes))
    return sorted(rows, key=lambda r: (r[3][0] is None, r[3][0] or 0, r[0]))


class QueryComparison(list):
    diagnosis_verified = False


def fetch_query_comparison(client, prop, url, dates, today=None):
    if not property_contains(prop, url):
        raise ValueError("URL outside property")
    p0, p1, c0, c1 = validate_periods(*dates)
    sc_safe_range("Özel aralık", p0, p1, today)
    sc_safe_range("Özel aralık", c0, c1, today)

    verified = []
    def fetch(start, end):
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(),
                "dimensions": ["query"], "type": "web", "dataState": "final",
                "rowLimit": GOOGLE_LIMIT, "aggregationType": "auto",
                "dimensionFilterGroups": [{"groupType": "and", "filters": [
                    {"dimension": "page", "operator": "equals", "expression": url}]}]}
        response = client.sc.searchanalytics().query(siteUrl=prop, body=body).execute()
        verified.append(response.get("responseAggregationType") == "byPage" and isinstance(response.get("rows", []), list) and len(response.get("rows", [])) <= GOOGLE_LIMIT and not response.get("warnings") and not response.get("metadata"))
        return parse_rows(response)

    old, new = fetch(p0, p1), fetch(c0, c1)
    rows = QueryComparison(compare_queries(old, new))
    rows.diagnosis_verified = all(verified)
    return rows, (len(old), len(new))


def sample_comparison():
    return compare_queries(
        {"örnek sorgu": (100, 1000, .1, 4), "eski sorgu": (15, 200, .075, 8)},
        {"örnek sorgu": (50, 900, 50/900, 7), "yeni sorgu": (10, 100, .1, 5)}), (2, 2)


def values(row, unknown="Bilinmiyor"):
    query, old, new, changes = row

    def fmt(value, index, change=False):
        if value is None:
            return unknown
        if index < 2:
            return f"{value:+d}" if change else str(value)
        if index == 2:
            return f"{value * 100:+.2f} pp" if change else f"{value * 100:.2f}%"
        return format_position(value, change=change)

    return (query, *(fmt(group[i], i, group is changes)
                     for i in range(len(METRICS)) for group in (old, new, changes)))
