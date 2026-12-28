"""Offline Search Console loss pilot, with an explicit, local technical timeline."""
import csv
import unicodedata
from contextlib import closing
import json
import re
import sqlite3
from datetime import date, datetime, timezone, timedelta
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

import SiteHealth

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SAMPLE_PREV = EXAMPLES / "trafik_onceki_TEMSILI.csv"
SAMPLE_CUR = EXAMPLES / "trafik_sonraki_TEMSILI.csv"
SAMPLE_DATES = ("2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14")
SAMPLE_PROPERTY = "sc-domain:pilot.example"
SCOPE_NOTICE = ("Mülk ve tarih aralığı kullanıcı beyanıdır; URL kapsamı kontrol edildi. "
                "CSV sayfa raporlarında tarih, arama türü ve filtreler doğrulanamaz. "
                "İki dışa aktarım aynı mülk, arama türü ve filtrelerden olmalıdır. "
                "Eksik satırlar ve boş tıklamalar bilinmiyor; sıfır değildir.")
NO_HISTORY = "Geçmiş kayıt yok, yalnız bugünkü durum."
CAUSAL_NOTICE = "Tarama zamanı ile trafik düşüşünün çakışması kesin neden değildir."


def validate_periods(previous_start, previous_end, current_start, current_end):
    try:
        p0, p1, c0, c1 = (date.fromisoformat(v) for v in
                          (previous_start, previous_end, current_start, current_end))
    except ValueError as exc:
        raise ValueError("Tarihleri YYYY-AA-GG biçiminde yazın.") from exc
    if p0 > p1 or c0 > c1 or p1 >= c0 or p1 - p0 != c1 - c0:
        raise ValueError("Dönemler eşit uzunlukta, sıralı ve çakışmasız olmalıdır.")
    return p0, p1, c0, c1


def property_contains(property_name, url):
    parsed = urlsplit(SiteHealth.validate_http_url(url))
    prop = property_name.strip()
    if prop.startswith("sc-domain:"):
        domain = prop[len("sc-domain:"):].lower()
        if not domain or not re.fullmatch(r"[a-z0-9.-]+", domain) or domain.startswith(".") or domain.endswith("."):
            raise ValueError("Geçerli bir sc-domain:alanadi yazın.")
        return parsed.hostname.lower() == domain or parsed.hostname.lower().endswith("." + domain)
    prefix = urlsplit(SiteHealth.validate_http_url(prop))
    if prefix.query or prefix.fragment:
        raise ValueError("Mülk URL öneki sorgu veya parça içeremez.")
    return (parsed.scheme == prefix.scheme and parsed.netloc.lower() == prefix.netloc.lower()
            and (parsed.path or "/").startswith(prefix.path or "/"))


def read_pages(path, property_name):
    """One row per exact URL. Reject ambiguous duplicate rows rather than summing."""
    pages = {}
    url_headers = {"top pages", "pages", "page", "url", "sayfa", "sayfalar",
                   "en iyi sayfalar", "en popüler sayfalar", "en çok kullanılan sayfalar"}
    click_headers = {"clicks", "click", "tıklamalar", "tıklama"}
    with open(path, encoding="utf-8-sig", newline="") as stream:
        first = stream.readline()
        stream.seek(0)
        for delimiter in (",", ";", "\t"):
            header = [unicodedata.normalize("NFC", h.strip()).lower().replace("i\u0307", "i") for h in next(csv.reader([first], delimiter=delimiter))]
            if sum(h in url_headers for h in header) == 1 and sum(h in click_headers for h in header) == 1:
                break
        else:
            raise ValueError("CSV'de sayfa URL ve tıklama sütunları bulunamadı.")
        ui = next(i for i, h in enumerate(header) if h in url_headers)
        ci = next(i for i, h in enumerate(header) if h in click_headers)
        reader = csv.reader(stream, delimiter=delimiter)
        next(reader)
        for row in reader:
            if not row or not any(row):
                continue
            if len(row) != len(header):
                raise ValueError(f"CSV satır {reader.line_num}: sütun sayısı uyuşmuyor.")
            url = row[ui].strip()
            if not property_contains(property_name, url):
                raise ValueError(f"CSV satır {reader.line_num}: URL beyan edilen mülkün dışında.")
            if url in pages:
                raise ValueError(f"CSV satır {reader.line_num}: yinelenen URL; sayfa düzeyi raporu kullanın.")
            raw = row[ci].strip()
            if not raw:
                count = None
            elif re.fullmatch(r"[0-9]+", raw):
                count = int(raw)
            elif re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", raw) or re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+", raw):
                count = int(raw.replace(",", "").replace(".", ""))
            else:
                raise ValueError(f"CSV satır {reader.line_num}: tıklama değeri geçerli bir tam sayı değil.")
            pages[url] = count
    return pages


def compare_pages(previous, current):
    rows = []
    for url in previous.keys() | current.keys():
        old, new = previous.get(url), current.get(url)
        delta = new - old if old is not None and new is not None else None
        rows.append((url, old, new, delta))
    return sorted(rows, key=lambda row: (row[3] is None, row[3] or 0, row[0]))


def load_comparison(previous_path, current_path, property_name, dates):
    validate_periods(*dates)
    if Path(previous_path).resolve() == Path(current_path).resolve():
        raise ValueError("İki ayrı dönem CSV dosyası seçin.")
    # Validate the property even if both files contain no data rows.
    if property_name.startswith("sc-domain:"):
        domain = property_name[len("sc-domain:"):]
        property_contains(property_name, "https://" + domain + "/")
    else:
        property_contains(property_name, property_name)
    return PageComparison.from_pages(read_pages(previous_path, property_name),
                                     read_pages(current_path, property_name), "csv", property_name, dates)


def sc_envelope_clear(response):
    """Only absent or correctly typed empty diagnostics are unambiguous."""
    return (isinstance(response, dict)
            and ("warnings" not in response or response["warnings"] == [] and isinstance(response["warnings"], list))
            and ("metadata" not in response or response["metadata"] == {} and isinstance(response["metadata"], dict)))


def sc_rows(response):
    if not isinstance(response, dict):
        raise ValueError("Invalid Search Console response")
    rows = response.get("rows", [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid Search Console rows")
    return rows


GOOGLE_LIMIT = 5000
GOOGLE_NOTICE = ("Search Console API · Web araması · yalnız tamamlanmış veri · sayfa boyutu. "
                 "Google yalnız üst satırları döndürebilir; eksik satır sıfır değildir.")


def default_google_periods(today=None, days=28):
    end = (today or date.today()) - timedelta(days=4)
    start = end - timedelta(days=days - 1)
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    return tuple(d.isoformat() for d in (previous_start, previous_end, start, end))


class PageComparison(list):
    """Existing rows plus strict provenance; the legacy display still uses rows."""
    diagnosis_scope = None

    @classmethod
    def from_pages(cls, previous, current, source, prop, dates):
        # Retain membership before the outer join folds missing rows and blank clicks into None.
        rows = cls(compare_pages(previous, current))
        rows.page_scope = (source, prop, tuple(dates))
        rows.period_urls = (frozenset(previous), frozenset(current))
        return rows


def google_comparison(client, prop, dates, today=None):
    """Fetch at most two exact-property, final web page reports."""
    from .formatting import sc_safe_range
    p0, p1, c0, c1 = validate_periods(*dates)
    sc_safe_range("Özel aralık", p0, p1, today)
    sc_safe_range("Özel aralık", c0, c1, today)
    if prop.startswith("sc-domain:"):
        property_contains(prop, "https://" + prop[len("sc-domain:"):] + "/")
    else:
        property_contains(prop, prop)
    notes = []
    verified = []
    # Numeric page evidence for a later local check, never add to display rows.
    observations = []
    def fetch(start, end, label):
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(),
                "dimensions": ["page"], "type": "web", "dataState": "final", "rowLimit": GOOGLE_LIMIT}
        result = client.sc.searchanalytics().query(siteUrl=prop, body=body).execute()
        rows = sc_rows(result)
        verified.append(result.get("responseAggregationType") == "byPage" and len(rows) <= GOOGLE_LIMIT and sc_envelope_clear(result))
        notes.append(f"{label}: {len(rows)} satır" + (" (sınıra ulaşıldı)" if len(rows) >= GOOGLE_LIMIT else ""))
        pages = {}
        totals = {}
        observations.append(totals)
        clean = result.keys() <= {"rows", "responseAggregationType", "warnings", "metadata"}
        for row in rows:
            keys = row.get("keys", [])
            if (not isinstance(keys, list) or len(keys) != 1 or not isinstance(keys[0], str)
                    or not property_contains(prop, keys[0]) or keys[0] in pages):
                raise ValueError("Google yanıtında geçersiz, kapsam dışı veya yinelenen URL.")
            value = row.get("clicks")
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                      or not float(value).is_integer() or value < 0):
                raise ValueError("Google yanıtında geçersiz tıklama sayısı.")
            pages[keys[0]] = int(value) if value is not None else None
            values = (value, row.get("impressions"), row.get("ctr"), row.get("position"))
            if (clean and row.keys() <= {"keys", "clicks", "impressions", "ctr", "position"}
                    and all(type(n) in (int, float) for n in values)):
                totals[keys[0]] = values
        return pages
    previous = fetch(p0, p1, "Önceki dönem")
    current = fetch(c0, c1, "Bu dönem")
    rows = PageComparison.from_pages(previous, current, "google", prop, dates)
    if all(verified):
        rows.diagnosis_scope = (prop, tuple(dates))
        if max(len(previous), len(current)) < GOOGLE_LIMIT:
            old, new = observations
            rows.seo_pairs = {u: (old[u], new[u]) for u in old.keys() & new.keys()}
    return rows, GOOGLE_NOTICE + " " + " · ".join(notes)


def top_loss(rows):
    return next((row for row in rows if row[3] is not None and row[3] < 0), None)


def inspect_url(url, fetcher=None, timestamp=None):
    """Use SiteHealth's bounded HTTP fetch and shared robots/canonical parser."""
    timestamp = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = dict(url=url, scanned_at=timestamp, final_url=None, status=None,
                  robots=None, x_robots=None, canonical=None, error=None)
    try:
        response = (fetcher or SiteHealth.fetch)(url)
        record.update(final_url=response["final"], status=response["status"])
        page = SiteHealth.Page()
        page.feed(response["html"])
        page.close()
        record.update(SiteHealth.indexing_signals(page, response["hdr"]))
    except HTTPError as exc:
        record.update(final_url=exc.geturl(), status=exc.code,
                      x_robots=tuple(SiteHealth._header_values(exc.headers, "X-Robots-Tag")),
                      error="HTTP yanıtı başarılı değil; HTML incelenmedi.")
        exc.close()
    except Exception as exc:
        record["error"] = str(exc)
    return record


FIELDS = (("status", "HTTP son yanıt"), ("final_url", "Son URL"),
          ("robots", "Robots meta"), ("x_robots", "X-Robots-Tag"), ("canonical", "Canonical (ham)"))


def display_value(value):
    if value is None:
        return "Bilinmiyor"
    if isinstance(value, (tuple, list)):
        return " | ".join(v or "(boş)" for v in value) if value else "Tespit edilmedi"
    return str(value)


def evidence_summary(record, language="tr", sample=False):
    """Summarize a direct observation without implying traffic causality."""
    from .noindex_policy import directives
    def t(tr, en):
        return en if language == "en" else tr
    prefix = t("TEMSİLİ · ", "SAMPLE · ") if sample else ""
    if record.get("status") != 200:
        status = record.get("status")
        found = f"HTTP {status}" if type(status) is int else t("Teknik yanıt bilinmiyor", "Technical response unknown")
        action = t("URL'nin erişilebilirliğini doğrulayın.", "Verify whether this URL is accessible.")
    elif record.get("final_url") != record.get("url"):
        found = t("Farklı son URL", "Different final URL")
        action = t("Yönlendirmeyi ve hedefi ayrı ayrı kontrol edin.", "Check the redirect and destination separately.")
    else:
        meta = directives(record.get("robots"), header=False)
        header = directives(record.get("x_robots"), header=True)
        if meta is True or header is True:
            sources = ("meta + X-Robots-Tag" if meta is True and header is True else
                       "meta" if meta is True else "X-Robots-Tag")
            found = f"noindex ({sources})"
            action = t("Dizine kapatma bilinçli mi kontrol edin.", "Check whether blocking indexing is intentional.")
        elif meta is None and header is None:
            found = t("Noindex kanıtı bilinmiyor.", "Noindex evidence unknown.")
            action = t("Ham teknik kaydı ve yayın amacını kontrol edin.", "Review the raw evidence and publishing intent.")
        else:
            found = t("Kesin noindex sinyali saptanmadı; kapsam sınırlı.", "No explicit noindex signal detected; scope is limited.")
            action = t("Ham teknik kaydı ve yayın amacını kontrol edin.", "Review the raw evidence and publishing intent.")
    return (prefix + t("Bulunan: ", "Observed: ") + found + "\n"
            + t("Sıradaki adım: ", "Next step: ") + action + "\n"
            + t("Teknik bulgu trafik kaybının kesin nedeni değildir.", "Technical evidence does not establish the cause of traffic loss."))


def technical_text(record, earlier=None, sample=False):
    lines = ["TEMSİLİ teknik yanıt — canlı tarama yapılmadı." if sample else "Teknik tarama (ham HTML)",
             "Taranan URL: " + record["url"], "Tarama zamanı (UTC): " + record["scanned_at"]]
    for key, label in FIELDS:
        lines.append(f"{label}: {display_value(record[key])}")
    if record["error"]:
        lines.append("Uyarı: " + record["error"])
    if earlier is not None and earlier["url"] == record["url"] and earlier["scanned_at"] < record["scanned_at"]:
        lines.append("Önceki kayıt (UTC): " + earlier["scanned_at"])
        for key, label in FIELDS:
            old, new = display_value(earlier[key]), display_value(record[key])
            lines.append(f"{label}: {old} → {new}" + (" (değişmedi)" if old == new else ""))
    else:
        lines.append(NO_HISTORY)
    lines.append(CAUSAL_NOTICE)
    return "\n".join(lines)


def remember_scan(path, record):
    """Return latest earlier record of the exact URL, then store valid HTTP observations."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS scans (url TEXT, scanned_at TEXT, payload TEXT, PRIMARY KEY(url, scanned_at))")
        earlier = db.execute("SELECT payload FROM scans WHERE url = ? AND scanned_at < ? ORDER BY scanned_at DESC LIMIT 1",
                             (record["url"], record["scanned_at"])).fetchone()
        if record["status"] is not None:
            db.execute("INSERT OR REPLACE INTO scans VALUES (?, ?, ?)",
                       (record["url"], record["scanned_at"], json.dumps(record, ensure_ascii=False)))
    return json.loads(earlier[0]) if earlier else None


def sample_scan(url):
    # Reserved .example domain; deterministic fixture, not a real HTTP observation.
    headers = Message()
    headers["X-Robots-Tag"] = "noindex"
    response = {"html": '<html><head><meta name="robots" content="noindex"><link rel="canonical" href="https://pilot.example/rehber"></head></html>',
                "final": url, "status": 200, "hdr": headers}
    return inspect_url(url, fetcher=lambda _: response, timestamp="2026-11-15T10:00:00+00:00")


def demo_output():
    rows = load_comparison(SAMPLE_PREV, SAMPLE_CUR, SAMPLE_PROPERTY, SAMPLE_DATES)
    first = top_loss(rows)
    lines = ["TEMSİLİ — Trafik kaybını incele", "Mülk: " + SAMPLE_PROPERTY,
             "Dönemler: " + " / ".join(SAMPLE_DATES), SCOPE_NOTICE,
             "URL | Önceki tıklama | Sonraki tıklama | Fark"]
    lines.extend(" | ".join(display_value(v) for v in row) for row in rows)
    lines.append("En çok bilinen kayıp: " + first[0])
    lines.append(technical_text(sample_scan(first[0]), sample=True))
    return "\n".join(lines)
