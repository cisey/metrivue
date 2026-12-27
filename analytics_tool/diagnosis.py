"""Explain selected static observations without fetching, persisting or inferring causality."""
from dataclasses import dataclass
import re
from typing import Optional

from .technical_diff import timeline

TITLE = "Akıllı teşhis ve düzeltme takibi"
SCOPE = ("Seçili URL’de HTTP 404/410 ve 5xx, robots, title ve canonical sayısı incelenir. "
         "Statik HTML ve HTTP, Google’ın dizin kararını veya trafik ve gelir değişiminin nedenini göstermez.")
START = ("Bu kayıt Takip geçmişine otomatik eklenmez. Profildeki URL listesini gözden geçirin. "
         "Değişiklikten önce ve sonra Şimdi tara ile kayıt alın.")
RECHECK = ("Değişiklikten sonra Takip’te aynı tam URL’yi Şimdi tara ile kontrol edin. "
           "Teşhis ve karşılaştırma ekranında iki UTC kaydını seçin.")
DIRECTIVE = re.compile(r"(?:^|[,:\s])(noindex|none)(?=$|[,\s])", re.IGNORECASE | re.ASCII)


@dataclass(frozen=True)
class Evidence:
    # None means this specific check could not be performed, never a clean result.
    found: Optional[bool]
    detail: str


# Review access first, then indexing directives, then on-page metadata.
HTTP = "HTTP erişimi"
ROBOTS = "Robots yönergesi"
PAGE_TITLE = "Sayfa başlığı"
CANONICAL = "Canonical sayısı"
GUIDES = {
    HTTP: (
        "Sayfa kaldırılmış veya sunucu isteği karşılayamamış olabilir.",
        "404/410 için yayın durumunu ve adresi, 5xx için sunucu kayıtlarını kontrol edin.",
        "Sayfa yayında kalacaksa aynı URL’de doğrudan HTTP 200 ve tam HTML arayın.",
    ),
    ROBOTS: (
        "Bu kural ilgili tarayıcının sayfayı dizine eklemesini engelleyebilir.",
        "Hedef tarayıcıyı ve yayın amacını kontrol edin. Meta için şablona, X-Robots-Tag için sunucuya bakın.",
        "Dizine eklenmesi isteniyorsa hem meta hem HTTP başlığında noindex/none sinyalini yeniden kontrol edin.",
    ),
    PAGE_TITLE: (
        "Şablon boş bir başlık üretiyor veya başlığı yalnız JavaScript ekliyor olabilir.",
        "Yayınlanan HTML’deki title alanını ve sayfanın başlık ayarını kontrol edin.",
        "Tam HTML’de boş olmayan bir title arayın.",
    ),
    CANONICAL: (
        "Şablon ve SEO eklentisi canonical etiketini atlıyor veya ikisi de ekliyor olabilir.",
        "Tercih edilen URL’yi belirleyin ve şablon ile eklenti çıktısını karşılaştırın.",
        "Tek dolu canonical beklenir. Hedefin doğru olduğunu ayrıca kontrol edin.",
    ),
}


def _strings(values):
    return isinstance(values, (list, tuple)) and all(isinstance(v, str) for v in values)


def _robots(meta, headers, tr):
    """Name the observed token and source without echoing arbitrary page or agent text."""
    if not _strings(meta) or not _strings(headers):
        return Evidence(None, tr("Alan kaydı eksik"))
    sources = []
    for entry in meta:
        name, sep, content = entry.partition(":")
        if not sep or name not in ("robots", "googlebot"):
            return Evidence(None, tr("Yönerge belirsiz"))
        sources.append(("meta " + name, content))
    sources.extend(("X-Robots-Tag", value) for value in headers)
    tokens = {}
    for source, value in sources:
        matched = False
        for match in DIRECTIVE.finditer(value):
            matched = True
            tokens[f"{source} · {match[1].lower()}"] = None
        if not matched and re.search(r"\b(?:noindex|none)\b", value, re.IGNORECASE):
            return Evidence(None, tr("Yönerge belirsiz"))
    if tokens:
        return Evidence(True, " + ".join(tokens))
    return Evidence(False, tr("noindex/none sinyali yok"))


def checks(row, tr):
    """Inspect typed evidence, never the issue count or a missing issue message."""
    status, chain = row.get("status"), row.get("chain")
    result = dict.fromkeys(GUIDES, Evidence(None, tr("HTML doğrulanamadı")))
    if row.get("error") not in (None, "") or type(status) is not int or not 100 <= status <= 599:
        result[HTTP] = Evidence(None, tr("Tarama başarısız"))
        return result
    code = f"HTTP {status}"
    if not (isinstance(chain, (list, tuple)) and len(chain) == 1
            and isinstance(chain[0], (list, tuple)) and tuple(chain[0]) == (row["url"], status)
            and type(chain[0][1]) is int
            and row.get("final_url", row["url"]) == row["url"]):
        result[HTTP] = Evidence(None, tr("Yönlendirme veya doğrulanamayan istek zinciri"))
        return result
    if status in (404, 410) or status >= 500:
        result[HTTP] = Evidence(True, code)
        return result
    if status != 200 or row.get("html_checked") is not True or row.get("html_complete") is not True:
        result[HTTP] = Evidence(None, code + " · " + tr("HTML doğrulanamadı"))
        return result

    result[HTTP] = Evidence(False, code)
    result[ROBOTS] = _robots(row.get("robots"), row.get("x_robots"), tr)
    result[PAGE_TITLE] = result[CANONICAL] = Evidence(None, tr("Alan kaydı eksik"))
    title = row.get("title")
    if isinstance(title, str):
        result[PAGE_TITLE] = Evidence(not title.strip(), tr("title dolu" if title.strip() else "title eksik veya boş"))
    canonical = row.get("canonical")
    if _strings(canonical):
        blank = any(not value.strip() for value in canonical)
        label = str(len(canonical)) + (" · " + tr("boş href") if blank else "")
        result[CANONICAL] = Evidence(len(canonical) != 1 or blank, label)
    return result


def explain(current, tr, previous=None):
    """Return styled lines in review order. Inputs belong to one profile snapshot."""
    if previous is not None:
        scans = timeline((previous, current), current["url"])
        if len(scans) != 2 or next(iter(scans.values())) is not previous:
            raise ValueError("Expected two increasing UTC scans of the same URL")
    old = checks(previous, tr) if previous is not None else {}
    new = checks(current, tr)
    lines, unknown, cleared = [], [], []
    for key, item in new.items():
        prior = old.get(key)
        pair = (prior.detail + " → " if prior else "") + item.detail
        if item.found is None:
            unknown.append(f"{tr(key)} · {pair}")
        elif item.found:
            if not prior:
                state = "İlk gözlem"
            elif prior.found is None:
                state = "Önceki durum bilinmiyor"
                pair = item.detail
            else:
                state = "Sürüyor" if prior.found else "Yeni bulgu"
            why, first, verify = GUIDES[key]
            lines.extend((
                ("finding", f"{tr(key)} · {tr(state)}"),
                ("text", f"{tr('Doğrulandı')} · {pair}"),
                ("text", f"{tr('Olasılık')} · {tr(why)}"),
                ("text", f"{tr('Önce kontrol edin')} · {tr(first)}"),
                ("text", f"{tr('Yeniden doğrulama')} · {tr(verify)}"),
            ))
        elif prior and prior.found:
            cleared.append(f"{tr(key)} · {pair}")
            if key == CANONICAL:
                cleared.append(tr("Canonical hedefi ayrıca doğrulanmalı."))
        elif prior and prior.found is None:
            unknown.append(f"{tr(key)} · {tr('Önceki durum bilinmiyor')} · {pair}")
    if unknown:
        lines.append(("uncertain", tr("Kanıt yetersiz")))
        lines.extend(("text", value) for value in unknown)
        lines.append(("text", tr("İstek zincirini ve HTML kapsamını kontrol edin.")))
        if any(old[key].found and new[key].found is None for key in old):
            lines.append(("text", tr("Bu bulguların giderildiği doğrulanamadı.")))
    if cleared:
        lines.append(("clear", tr("Artık gözlenmedi")))
        lines.extend(("text", value) for value in cleared)
    if not lines:
        lines.append(("clear", tr("Bu taramada incelenen dört kontrolde bulgu yok.")))
        lines.extend(("text", f"{tr(k)} · {v.detail}") for k, v in new.items())
    return lines
