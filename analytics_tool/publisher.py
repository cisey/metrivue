"""Read-only, explicitly site-scoped AdSense publisher reports."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import re
from urllib.parse import urlsplit

from .formatting import adsense_period_matches, currency_code
from .page_analysis import number
from .localized_status import combine, generated_phrase

DIMENSIONS = {"Trafik kaynağı": "TRAFFIC_SOURCE_NAME", "Tarayıcı": "BROWSER_TYPE_NAME",
              "İşletim sistemi": "OS_TYPE_NAME"}
LIMIT = 5000
NOTICE = ("Gelir tahminidir; dönemler hesap saat dilimindedir. Kırılımlar birbirine eklenmez. "
          "Resmî politika kayıtları seçili gelir döneminden bağımsızdır; boş liste güvence değildir. "
          "Gelir düşüşü tek başına neden veya politika ihlali göstermez.")


def date_text(value):
    if not value:
        return "—"
    return "{year:04d}-{month:02d}-{day:02d}".format(**value)


def policies(client, profile):
    hosts = {urlsplit(profile["url"]).hostname.lower(), profile["ad_domain"].lower()}
    rows, seen = [], set()
    token = None
    for _ in range(10):
        args = dict(parent=profile["ad_account"], pageSize=100)
        if token:
            args["pageToken"] = token
        response = client.ads.accounts().policyIssues().list(**args).execute()
        for issue in response.get("policyIssues", []):
            if issue.get("site", "").lower() not in hosts:
                continue
            name = issue.get("name")
            if name and name in seen:
                continue
            if name:
                seen.add(name)
            topics = ", ".join(t.get("topic", "?") + " (" + t.get("type", "?") + ")"
                               for t in issue.get("policyTopics", []))
            rows.append((issue.get("uri") or issue.get("siteSection") or issue["site"],
                         issue.get("entityType", "—"), issue.get("action", "—"), topics or "—",
                         date_text(issue.get("firstDetectedDate")), date_text(issue.get("lastDetectedDate")),
                         date_text(issue.get("warningEscalationDate")), issue.get("adRequestCount", "—")))
        token = response.get("nextPageToken")
        if not token:
            break
    status = generated_phrase(f"{len(rows)} eşleşen kayıt" if rows else "Eşleşen kayıt yok; uygunluk garantisi değil")
    if token:
        status = combine(status, generated_phrase("İlk 10 sayfa; liste eksik"), sep=" · ")
    return rows, status


def report_args(profile, start, end, metrics):
    return dict(account=profile["ad_account"], dateRange="CUSTOM",
                startDate_year=start.year, startDate_month=start.month, startDate_day=start.day,
                endDate_year=end.year, endDate_month=end.month, endDate_day=end.day,
                metrics=metrics, filters=["OWNED_SITE_DOMAIN_NAME==" + profile["ad_domain"]],
                reportingTimeZone="ACCOUNT_TIME_ZONE")


def conflicting_total(response):
    """Without dimensions, a returned row and its total must agree."""
    rows = response.get("rows", [])
    totals = response.get("totals", {}).get("cells", [])
    if not rows or not totals:
        return False
    cells = rows[0].get("cells", [])
    return len(cells) != len(totals) or any(
        number(a.get("value")) != number(b.get("value")) for a, b in zip(cells, totals))


def report(client, profile, start, end, dimension=None):
    args = report_args(profile, start, end, ["ESTIMATED_EARNINGS"])
    if dimension:
        args.update(dimensions=[dimension], orderBy=["-ESTIMATED_EARNINGS"], limit=LIMIT)
    response = client.ads.accounts().reports().generate(**args).execute()
    headers = response.get("headers", [])
    names = [h.get("name") for h in headers]
    expected = ["ESTIMATED_EARNINGS"] + ([dimension] if dimension else [])
    unknown = [] if dimension else (None, None, True)
    if not adsense_period_matches(response, start, end):
        return unknown, generated_phrase("AdSense dönemi doğrulanamadı")
    if len(names) != len(expected) or set(names) != set(expected):
        return unknown, generated_phrase("AdSense sütunları doğrulanamadı")
    index = names.index("ESTIMATED_EARNINGS")
    currency = currency_code(headers[index].get("currencyCode"))
    rows = response.get("rows", [])
    matched = str(response.get("totalMatchedRows", len(rows)))
    if not re.fullmatch("[0-9]{1,19}", matched):
        return unknown, generated_phrase("AdSense satır sayısı doğrulanamadı")
    matched = int(matched)
    if matched < len(rows) or (not dimension and len(rows) > 1):
        return unknown, generated_phrase("AdSense satır sayısı doğrulanamadı")
    if "totalMatchedRows" in response and matched == 0:
        return unknown, generated_phrase("Satır yok; sıfır varsayılmadı")
    if any(len(row.get("cells", [])) != len(names) for row in rows):
        return unknown, generated_phrase("AdSense sütunları doğrulanamadı")
    incomplete = bool(response.get("warnings")) or matched > len(rows) or not currency
    note = combine(" · ", generated_phrase("API uyarısı veya eksik sonuç")) if incomplete else ""
    if response.get("warnings"):
        note = combine(note, ": ", "; ".join(" ".join(str(w).split())[:500] for w in response["warnings"]))
    if dimension:
        key = names.index(dimension)
        return [(row["cells"][key]["value"], number(row["cells"][index].get("value")), currency)
                for row in rows], combine(generated_phrase(f"{len(rows)} satır" if rows else "Satır yok; sıfır varsayılmadı"), note)
    if conflicting_total(response):
        return unknown, generated_phrase("AdSense toplamı satırla uyuşmuyor")
    # Aggregate queried directly, never obtained by summing breakdowns.
    cells = response.get("totals", {}).get("cells", [])
    if not cells and len(rows) == 1:
        cells = rows[0].get("cells", [])
    value = number(cells[index].get("value")) if len(cells) == len(names) else None
    return (value, currency, incomplete), combine(generated_phrase("Toplam alındı" if value is not None else "Toplam bilinmiyor"), note)


def previous_period(start, end):
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def money(value, currency):
    return "Bilinmiyor" if value is None else f"{value:.2f} {currency or '(para birimi bilinmiyor)'}"


def income_change(current, previous):
    now, cur, incomplete_now = current
    before, prev, incomplete_prev = previous
    if incomplete_now or incomplete_prev or now is None or before is None or not cur or cur != prev or before <= 0:
        return None
    return (now - before) * 100 / before


def comparison(current, previous):
    now, cur, incomplete_now = current
    before, prev, incomplete_prev = previous
    text = f"Seçili dönem: {money(now, cur)} | Önceki dönem: {money(before, prev)}"
    if incomplete_now or incomplete_prev or now is None or before is None or not cur or cur != prev:
        return text + " | Güvenilir değişim hesaplanamadı."
    delta = now - before
    text += f" | Fark: {delta:+.2f} {cur}"
    if before <= 0:
        return text + " | Yüzde değişim bilinmiyor (önceki gelir pozitif değil)."
    percent = delta * 100 / before
    return text + f" ({percent:+.2f}%)" + (" | GELİR DÜŞÜŞÜ (en az %30)" if percent <= -30 else "")


def recent_period(end, today=None):
    # Conservative buffer for account time zones and reporting delays.
    today = today or datetime.now(timezone.utc).date()
    return end > today - timedelta(days=3)


def validate_closed_period(end):
    if recent_period(end):
        raise ValueError("AdSense karşılaştırması için bitiş tarihi en az 3 gün önce olmalı (UTC).")


def collect(client, profile, access, start, end):
    validate_closed_period(end)
    if not (profile.get("ad_account") and profile.get("ad_domain") and access[2] and access[3] == profile["ad_domain"]):
        raise ValueError("Seçili site için doğrulanmış AdSense eşleştirmesi gerekli.")
    earlier_start, earlier_end = previous_period(start, end)
    statuses = {}
    def load(label, getter, fallback):
        try:
            result, statuses[label] = getter()
            return result
        except Exception as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            statuses[label] = generated_phrase("Alınamadı (" + (f"HTTP {status}" if status else type(exc).__name__) + ")")
            return fallback
    policy = load("Politika", lambda: policies(client, profile), [])
    breakdown = []
    for label, dimension in DIMENSIONS.items():
        breakdown.extend((label, name, money(value, currency)) for name, value, currency in
                         load(label, lambda: report(client, profile, start, end, dimension), []))
    unknown = (None, None, True)
    current = load("Seçili gelir", lambda: report(client, profile, start, end), unknown)
    previous = load("Önceki gelir", lambda: report(client, profile, earlier_start, earlier_end), unknown)
    caption = f"{profile['name']} · {profile['ad_domain']} | {start}–{end} / {earlier_start}–{earlier_end}"
    return dict(site=profile["ad_domain"], account=profile["ad_account"], caption=caption, comparison=comparison(current, previous), policy=policy, breakdown=breakdown,
                statuses=statuses, change=income_change(current, previous),
                periods=((start.isoformat(), end.isoformat(), current), (earlier_start.isoformat(), earlier_end.isoformat(), previous)), fetched=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def demo():
    return dict(site="pilot.example", account="accounts/pub-123", caption="TEMSİLİ · pilot.example | 2026-11-08–14 / 2026-11-01–07",
                comparison=comparison((Decimal("6"), "USD", False), (Decimal("10"), "USD", False)),
                policy=[("pilot.example/ornek", "PAGE", "WARNED", "ads-obscuring-content (POLICY)",
                         "2026-11-10", "2026-11-14", "2026-11-21", "12")],
                breakdown=[("Trafik kaynağı", "Organic", "4.00 USD"), ("Trafik kaynağı", "Other", "2.00 USD"),
                           ("Tarayıcı", "Chrome", "5.00 USD"), ("Tarayıcı", "Safari", "1.00 USD"),
                           ("İşletim sistemi", "Android", "4.50 USD"), ("İşletim sistemi", "Windows", "1.50 USD")],
                statuses={"Politika": "TEMSİLİ", "Gelir": "TEMSİLİ"}, change=Decimal("-40"),
                periods=(("2026-11-08", "2026-11-14", (Decimal("6"), "USD", False)),
                         ("2026-11-01", "2026-11-07", (Decimal("10"), "USD", False))), fetched="TEMSİLİ; Google isteği yok")


def demo_output():
    data = demo()
    return "\n".join([data["caption"], data["comparison"], NOTICE, "Politika | Kapsam | İşlem | Konu | İlk | Son | Uyarı sonu | Reklam isteği",
                      *(" | ".join(row) for row in data["policy"]), "Kırılım | Grup | Tahmini gelir",
                      *(" | ".join(row) for row in data["breakdown"]), data["fetched"]])
