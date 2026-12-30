"""Read-only Google text Search noindex policy for a selected technical observation."""
from dataclasses import dataclass
import re
from typing import Optional

from .technical import REDIRECTS, scoped
from .technical_diff import timeline
from .url_migration import _url

# Each X-Robots-Tag field has its own scope. Parameters never switch agents.
_PARAMETERS = {"max-snippet", "max-video-preview", "max-image-preview", "unavailable_after"}
_BLOCK = {"noindex", "none"}
_NEUTRAL = {"index", "all", "follow", "nofollow", "nosnippet", "noarchive", "nocache",
            "noimageindex", "notranslate", "indexifembedded", "nositelinkssearchbox",
            "noodp", "noydir"}


def _rule(part):
    name, colon, value = part.partition(":")
    if not colon:
        words = set(part.split())
        if not words or words - _BLOCK - _NEUTRAL:
            return None
        return bool(words & _BLOCK)
    name, value = name.strip(), value.strip()
    if name == "max-image-preview" and value in {"none", "standard", "large"}:
        return False
    if name in {"max-snippet", "max-video-preview"} and re.fullmatch(r"-1|[0-9]+", value):
        return False
    # Timed availability and unsupported syntax cannot prove absence.
    return None


def directives(values, *, header):
    """True = explicit applicable block, False = reviewed without block, None = unknown."""
    if not isinstance(values, (list, tuple)):
        return None
    uncertain = False
    for raw in values:
        if not isinstance(raw, str) or not raw.strip() or re.search(r"[\x00-\x08\x0a-\x1f\x7f]", raw):
            uncertain = True
            continue
        agent = ""
        text = raw.lower()
        if not header:
            agent, colon, text = text.partition(":")
            agent = agent.strip()
            if not colon or not re.fullmatch(r"[a-z][a-z0-9_-]*", agent):
                uncertain = True
                continue
            if agent not in {"robots", "googlebot"}:
                continue
        for part in text.split(","):
            part = part.strip()
            key, colon, rest = part.partition(":")
            key = key.strip()
            if header and colon and key not in _PARAMETERS:
                if key in _NEUTRAL | _BLOCK or not re.fullmatch(r"[a-z][a-z0-9_-]*", key):
                    uncertain = True
                    agent = None
                    continue
                agent, part = key, rest.strip()
            if header and agent not in ("", "googlebot"):
                continue
            result = _rule(part)
            if result is True:
                return True
            uncertain |= result is None
    return None if uncertain else False


@dataclass(frozen=True)
class Evidence:
    scope: str
    utc: str = ""
    meta: Optional[bool] = None
    header: Optional[bool] = None

    @property
    def blocked(self):
        if self.scope != "direct":
            return None
        if self.meta is True or self.header is True:
            return True
        if self.meta is False and self.header is False:
            return False

    def verdict(self, intent):
        if intent not in ("block", "allow"):
            return "unknown"
        if self.blocked is None:
            return "inconclusive"
        return "expected" if self.blocked == (intent == "block") else "unexpected"


def inspect(row, selected):
    """Do not borrow a destination observation for a redirecting source."""
    invalid = Evidence("invalid")
    if not isinstance(row, dict) or row.get("url") != selected or not _url(selected):
        return invalid
    scanned = row.get("scanned")
    if not isinstance(scanned, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", scanned):
        return invalid
    times = timeline([row], selected)
    if not times:
        return invalid
    utc = next(iter(times))
    chain = row.get("chain")
    if (row.get("error") != "" or type(row.get("status")) is not int or row["status"] != 200
            or not isinstance(chain, (list, tuple)) or not 1 <= len(chain) <= 11):
        return Evidence("invalid", utc)
    seen = set()
    for i, hop in enumerate(chain):
        if not isinstance(hop, (list, tuple)) or len(hop) != 2:
            return invalid
        url, code = hop
        if (not _url(url) or url in seen or not scoped(selected, url) or type(code) is not int
                or (i == 0 and url != selected)
                or (code != 200 if i == len(chain)-1 else code not in REDIRECTS)):
            return invalid
        seen.add(url)
    if row.get("final_url", url) != url:
        return invalid
    if len(chain) > 1:
        return Evidence("redirect", utc)
    meta = None
    if row.get("html_checked") is True and row.get("html_complete") is True:
        meta = directives(row.get("robots"), header=False)
    return Evidence("direct", utc, meta, directives(row.get("x_robots"), header=True))


def describe(evidence, intent, sample, number, language):
    def t(tr, en):
        return en if language == "en" else tr

    status = evidence.verdict(intent)
    state = {True: "noindex / none", False: t("noindex gözlenmedi", "noindex absent"),
             None: t("bilinmiyor", "unknown")}
    label = {
        "unknown": t("Beklenti belirtilmedi", "Intent unknown"),
        "expected": t("Beklentiyle uyumlu", "As expected"),
        "unexpected": t("Beklentiyle uyumsuz", "Unexpected"),
        "inconclusive": t("Kanıt yetersiz", "Inconclusive"),
    }[status]
    source = t("TEMSİLİ", "SAMPLE") if sample else t("Yüklü tarama", "Loaded audit")
    lines = [f"{source} · " + t("Seçili satır", "Selected row") + f" {number}",
             "UTC · " + (evidence.utc or "—"), "", label, ""]
    if evidence.scope == "redirect":
        lines.append(t("Yönlendirme. Son yanıtın yönergeleri başlangıç URL’sine uygulanamaz. "
                       "Hedef için kendi denetim satırını seçin.",
                       "Redirect. Final response directives cannot be assigned to the source URL. "
                       "Select the destination’s own audit row."))
    elif evidence.scope != "direct":
        lines.append(t("Tam URL, tarih veya başarılı doğrudan HTTP 200 yanıtı doğrulanamadı.",
                       "Exact URL, date or direct HTTP 200 response could not be verified."))
    else:
        lines.extend(["HTTP 200 · " + t("Doğrudan yanıt", "Direct response"),
                      "Robots meta · " + state[evidence.meta],
                      "X-Robots-Tag · " + state[evidence.header]])
        if evidence.blocked is None:
            lines.append(t("Eksik HTML, eksik başlık kaydı veya belirsiz kural. Yokluk doğrulanamaz.",
                           "Incomplete HTML, missing header evidence or ambiguous rule. Absence is unverified."))
        if status == "unexpected":
            lines.append(t("Sayfa şablonunu ve sunucunun yanıt başlıklarını kontrol edin.",
                           "Review the page template and server response headers."))
    lines.extend(["", t("Google metin araması · Yalnız statik yanıtta geçerli noindex veya none kontrol edilir. "
                        "robots.txt tarama iznini düzenler. Google’ın dizin kararı bilinmiyor. "
                        "Seçim yalnız bu pencere içindir.",
                        "Google text Search · Only applicable noindex or none in the static response is checked. "
                        "robots.txt controls crawling. Google’s indexing decision is unknown. "
                        "Your choice applies only in this window.")])
    return "\n".join(lines)
