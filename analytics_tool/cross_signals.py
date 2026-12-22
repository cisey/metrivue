"""Offline cross-source observations, not Google verdicts or causal claims."""
from collections import defaultdict
from urllib.parse import urlsplit

from SiteHealth import validate_http_url
from .page_analysis import within_site, number
from .technical import scoped


def publisher_check(profile, snapshot):
    """Compare only structured, successfully retrieved content in selected scope."""
    account, domain = profile.get("ad_account", ""), profile.get("ad_domain", "")
    evidence = snapshot.get("publisher_evidence", {})
    if not account.startswith("accounts/pub-") or not domain:
        return None
    expected = account.removeprefix("accounts/")

    def in_domain(url):
        try:
            host = urlsplit(validate_http_url(url)).hostname.lower()
        except (ValueError, TypeError, AttributeError):
            return False
        return host == domain.lower() or host.endswith("." + domain.lower())

    if (not in_domain(snapshot.get("url")) or not in_domain(evidence.get("final_url"))
            or evidence.get("page_status") != 200):
        return None
    html = set(evidence.get("html_publishers", ()))
    ads = set(evidence.get("ads_txt_publishers", ()))
    readable = evidence.get("ads_txt_state") == "read" and in_domain(evidence.get("ads_txt_url"))
    html_status = "Eşleşti" if expected in html else "Farklı kimlik tespit edildi" if html else "Ham HTML'de tespit edilmedi"
    ads_status = ("Eşleşti" if expected in ads else "Beklenen kimlik tespit edilmedi") if readable else "Bilinmiyor / denetlenmedi"
    severity = 3 if (html and expected not in html) or (readable and expected in html and expected not in ads) else (
        2 if readable and expected not in ads else 0)
    return dict(expected=expected, html=html_status, ads=ads_status, severity=severity,
                html_ids=", ".join(sorted(html)) or "Bilinmiyor", ads_ids=", ".join(sorted(ads)) if readable and ads else "Bilinmiyor")


def query_overlap(profile, table):
    """One candidate per query; ignore absent metrics and obvious same-path variants."""
    if not table or table.get("error"):
        return []
    columns = table.get("cols", ())
    required = (("Sorgu", "text"), ("Sayfa", "text"), ("Gösterim", "int"), ("Ort. sıra", "pos"))
    try:
        indices = [list(columns).index(col) for col in required]
    except ValueError:
        return []
    groups = defaultdict(dict)
    seen = set()
    duplicates = set()
    for row in table.get("rows", ()):
        try:
            query, url, impressions, position = (row[i] for i in indices)
            if not isinstance(query, str) or not query.strip() or not within_site(profile, url):
                continue
            key = (query, url)
            if key in seen:
                duplicates.add(key)
                continue
            seen.add(key)
            impressions, position = number(impressions), number(position)
            if impressions is not None and impressions >= 100 and position is not None and 4 <= position <= 20:
                groups[query][url] = (impressions, position)
        except (IndexError, TypeError, ValueError):
            continue
    for query, url in duplicates:
        groups[query].pop(url, None)
    output = []
    for query, candidates in groups.items():
        # A parameter/mobile or trailing slash variant does not suffice for this signal.
        paths = {}
        for url, (impressions, position) in sorted(candidates.items(), key=lambda entry: (-entry[1][0], entry[0])):
            parts = urlsplit(url)
            key = (parts.hostname, parts.path.rstrip("/") or "/")
            paths.setdefault(key, (url, impressions, position))
        if len(paths) >= 2:
            output.append((query, tuple(paths.values())))
    return sorted(output, key=lambda item: (-sum(row[1] for row in item[1]), item[0]))


def sitemap_difference(profile, evidence, table):
    """Compare actual sitemap loc entries with positive/zero/unknown GSC rows."""
    if not evidence or not evidence.get("read_urlsets") or not scoped(profile["url"], evidence.get("base")):
        return None
    if not table or table.get("error"):
        return None
    try:
        columns = list(table["cols"])
        i_url, i_clicks, i_impressions = [columns.index(col) for col in
                                         (("Sayfa", "text"), ("Tıklama", "int"), ("Gösterim", "int"))]
    except (KeyError, ValueError):
        return None
    def in_scope(url):
        return scoped(evidence["base"], url) == url and within_site(profile, url)
    urls = {url for url in evidence["urls"] if in_scope(url)}
    metrics, duplicate = {}, set()
    for row in table["rows"]:
        try:
            url = row[i_url]
            if not in_scope(url):
                continue
            if url in metrics:
                duplicate.add(url)
                continue
            metrics[url] = (number(row[i_clicks]), number(row[i_impressions]))
        except (ValueError, IndexError, TypeError):
            continue
    for url in duplicate:
        metrics.pop(url, None)
    output = []
    for url in sorted(urls | metrics.keys()):
        clicks, impressions = metrics.get(url, (None, None))
        positive = any(v is not None and v > 0 for v in (clicks, impressions))
        if url not in urls and positive:
            output.append((url, "Okunan sitemap listesinde yok", clicks, impressions))
        elif url in urls and not positive:
            state = "Sıfır gösterim (dönen satır)" if impressions == 0 else "GSC gösterimi bilinmiyor"
            output.append((url, state, clicks, impressions))
    return output
