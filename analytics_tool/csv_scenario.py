"""Opt-in sensitivity view. Never materialize imputed rows."""
from dataclasses import dataclass
from typing import Optional

from .content_groups import Totals, analyze
from .traffic_loss import PageComparison


@dataclass(frozen=True)
class Scenario:
    paired: int
    measured: Optional[Totals]
    missing: tuple
    blanks: tuple
    zeros: tuple
    assumed: Optional[Totals] = None


def calculate(rows, prop, dates, confirmed):
    membership = getattr(rows, "period_urls", None)
    if (confirmed is not True or not isinstance(rows, PageComparison)
            or not isinstance(membership, tuple) or len(membership) != 2
            or not all(isinstance(side, frozenset) and side for side in membership)):
        raise ValueError("Missing CSV evidence")
    # Reuse the exact same scope, union, metric and delta checks as content groups.
    # Only the overall total matters, independent of the path partition.
    report = analyze(rows, "csv", prop, dates, "Root = /")
    base = report.total.totals
    zeros = tuple(sum(row[i] == 0 for row in rows) for i in (1, 2))
    evidence = report.total.paired, base, report.missing, report.blanks, zeros
    if base is None or any(report.blanks):
        return Scenario(*evidence)
    previous, current = membership
    extra_gain = sum(new for url, _, new, _ in rows if url not in previous)
    extra_loss = sum(old for url, old, _, _ in rows if url not in current)
    return Scenario(*evidence, Totals(base.before + extra_loss, base.after + extra_gain,
                                      base.loss + extra_loss, base.gain + extra_gain))


def title(language):
    return "What-if scenario" if language == "en" else "Varsayımsal senaryo"


def describe(result, dates, sample, language):
    def t(tr, en):
        return en if language == "en" else tr

    def totals(value):
        return (f"{value.before} → {value.after}   ·   "
                + t("Artış − kayıp = net", "Gain − loss = net")
                + f"   {value.gain} − {value.loss} = {value.net:+d}")

    label = t("TEMSİLİ CSV", "SAMPLE CSV") if sample else t("Yüklenen CSV", "Loaded CSV")
    lines = [label + " · " + t("Tıklamalar", "Clicks"),
             f"{dates[0]} – {dates[1]}  /  {dates[2]} – {dates[3]}", "",
             t("Ölçülen · eşleşen URL", "Measured · paired URLs") + f"  {result.paired}",
             totals(result.measured) if result.measured else t("Ölçülebilir çift yok.", "No measured pair."),
             "", t("Önce / sonra", "Before / after") + "   ·   " +
             t("Ölçülen sıfır", "Measured zeros") + "  %d / %d" % result.zeros +
             "   ·   " + t("Boş hücre", "Blank cells") + "  %d / %d" % result.blanks,
             t("Satırı olmayan URL", "Absent rows") + "  %d / %d" % result.missing, "",
             title(language) + t(" · Ölçüm değildir", " · Not a measurement")]
    s, m = result.assumed, result.measured
    if s:
        lines.extend([t("Yalnız dönmeyen satırda 0 varsayılır.", "Assume 0 only for an absent row."),
                      t("Yalnız sonraki dönemde", "After only") + f"  {result.missing[0]} URL → +{s.gain-m.gain}",
                      t("Yalnız önceki dönemde", "Before only") + f"  {result.missing[1]} URL → −{s.loss-m.loss}",
                      totals(s), t("Ölçülen nete fark", "Difference from measured net") +
                      f"  {s.net-m.net:+d}   ·   {sum(result.missing)} URL"])
    else:
        lines.append(t("Boş hücre veya eşleşme eksikliği nedeniyle hesaplanmadı.",
                       "Unavailable due to blank cells or no measured overlap."))
    lines.extend(["", t("Mülk, tarihler ve ortak filtreler beyana dayanır. CSV kapsamı ve kırpılma doğrulanamaz. "
                        "Eksik satırın gerçek değeri bilinmiyor. Bu sonuç neden göstermez ve kaydedilmez.",
                        "Property, dates and shared filters are declared. CSV coverage and truncation cannot be verified. "
                        "Absent values remain unknown. No causal inference. This view is not saved.")])
    return "\n".join(lines)
