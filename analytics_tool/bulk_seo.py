"""Offline local bulk SEO analysis and safe Markdown export (stdlib only)."""
from collections import deque
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4

from .technical import REDIRECTS, exact_http_url, resolve, scoped

PX_ADVISORY = "Danışma amaçlı yaklaşık piksel tahmini; Google sıralama veya kesin kesilme garantisi değildir."
STRUCTURED_ADVISORY = "Yalnız statik HTML kanıtı; harici şema indirme veya Google zengin sonuç doğrulaması yapılmaz."
CORE_OG_KEYS = ("og:title", "og:description", "og:image", "og:url")
TITLE_FONT_PX = 20
DESC_FONT_PX = 14
TITLE_MAX_PX = 600
TITLE_MAX_CHARS = 60
TITLE_MIN_CHARS = 15
DESC_MAX_PX = 920
DESC_MAX_CHARS = 160
DESC_MIN_CHARS = 50


def sanitize_line(text, limit=240):
    collapsed = re.sub(r"[\r\n\t]+", " ", str(text))
    cleaned = "".join(ch for ch in collapsed if ch.isprintable()).strip()
    return cleaned[:limit]


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def verified_html(row):
    return (
        isinstance(row, Mapping)
        and row.get("status") == 200
        and not isinstance(row.get("status"), bool)
        and not row.get("error")
        and row.get("html_checked") is True
        and row.get("html_complete") is True
    )


def _valid_chain(row):
    chain = row.get("chain")
    if not isinstance(chain, (list, tuple)) or not chain:
        return []
    out = []
    for item in chain:
        if not isinstance(item, (list, tuple)) or len(item) != 2 or not isinstance(item[0], str):
            return []
        url = exact_http_url(item[0])
        code = item[1]
        if url is None or (code is not None and not _is_int(code)):
            return []
        out.append((url, code))
    return out


def row_final_url(row):
    if not isinstance(row, Mapping):
        return None
    status = row.get("status")
    chain = _valid_chain(row)
    if chain and _is_int(status) and not row.get("error") and chain[-1][1] == status:
        return chain[-1][0]
    raw_final = row.get("final_url")
    if isinstance(raw_final, str):
        return exact_http_url(raw_final)
    return None


def _utc_instant(value):
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if instant.tzinfo is None or instant.utcoffset() is None:
            return None
        return instant.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def select_scoped_latest(base_url, rows):
    """Keep one latest valid observation per exact scoped URL; drop ambiguous ties."""
    base = exact_http_url(base_url)
    if not base:
        return {}
    grouped = {}
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        raw_url = row.get("url")
        if not isinstance(raw_url, str) or scoped(base, raw_url) != raw_url:
            continue
        status = row.get("status")
        if status is not None and not _is_int(status):
            continue
        key = exact_http_url(raw_url)
        if not key:
            continue
        grouped.setdefault(key, []).append(row)

    selected = {}
    for key, items in grouped.items():
        if len(items) == 1:
            selected[key] = items[0]
            continue
        slots = {}
        for row in items:
            instant = _utc_instant(row.get("scanned"))
            if instant is None:
                continue
            slots[instant] = None if instant in slots else row
        if not slots:
            continue
        latest = max(slots)
        if slots[latest] is not None:
            selected[key] = slots[latest]
    return selected


def approx_px(text, font_px):
    """Deterministic advisory pixel width estimate; not a Google rendering guarantee."""
    normalized = " ".join(str(text).split())
    if not normalized:
        return 0
    total = 0.0
    for ch in normalized:
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            total += 1.0
        elif ch == " ":
            total += 0.28
        elif ch in "iIlj1|!.,;:'":
            total += 0.30
        elif ch in "ftrt()[]{}":
            total += 0.38
        elif ch in "mwMW@#%&":
            total += 0.85
        elif ch.isupper():
            total += 0.68
        else:
            total += 0.55
    return round(total * font_px)


def _length_note(chars, px, min_chars, max_chars, max_px):
    if chars == 0:
        return "Boş"
    if chars < min_chars:
        return "Kısa (danışma)"
    if chars > max_chars or px > max_px:
        return "Uzun (danışma)"
    return "Uygun (danışma)"


def _canonical_target(row, final_url):
    canonicals = row.get("canonical")
    if not isinstance(canonicals, (list, tuple)) or len(canonicals) != 1:
        return None
    raw = canonicals[0]
    if not isinstance(raw, str) or not raw.strip():
        return None
    base = row.get("link_base") if isinstance(row.get("link_base"), str) and row.get("link_base").strip() else final_url
    return exact_http_url(resolve(base, raw.strip()))


def _canonical_chain_status(row, final_url, obs_by_url):
    if not verified_html(row) or "canonical" not in row:
        return "Bilinmiyor"
    canonicals = row.get("canonical")
    if not isinstance(canonicals, (list, tuple)):
        return "Bilinmiyor"
    if not canonicals or all(not (isinstance(c, str) and c.strip()) for c in canonicals):
        return "Canonical eksik"
    if len(canonicals) > 1:
        return "Birden çok canonical"
    raw = canonicals[0]
    if not isinstance(raw, str) or not raw.strip():
        return "Geçersiz canonical URL"
    base = row.get("link_base") if isinstance(row.get("link_base"), str) and row.get("link_base").strip() else final_url
    target = exact_http_url(resolve(base, raw.strip()))
    if not target:
        return "Geçersiz canonical URL"
    if final_url and urlsplit(final_url).scheme == "https" and urlsplit(target).scheme == "http":
        return "HTTPS sayfada HTTP canonical"
    if target == final_url:
        return "Öz-canonical"
    if target not in obs_by_url:
        return "Farklı canonical (hedef taranmadı / bilinmiyor)"
    t_row = obs_by_url[target]
    if t_row.get("error") or t_row.get("status") is None:
        return "Canonical hedefi erişilemedi (bilinmiyor)"
    t_final = row_final_url(t_row)
    if t_final and t_final != target:
        return "Canonical → yönlendirme (zincir)"
    if t_row["status"] >= 400:
        return f"Canonical hedefi HTTP {t_row['status']}"
    if verified_html(t_row):
        t2 = _canonical_target(t_row, t_final or target)
        if t2 and t2 != target:
            if t2 == final_url:
                return "Canonical döngüsü"
            return "Canonical → başka canonical (zincir)"
    return "Farklı canonical (hedef 200)"


def _https_chain_status(row):
    chain = _valid_chain(row)
    if not chain:
        return "Bilinmiyor"
    schemes = [urlsplit(u).scheme for u, _ in chain]
    for prev_scheme, cur_scheme in zip(schemes, schemes[1:]):
        if prev_scheme == "https" and cur_scheme == "http":
            return "HTTPS düşüşü (downgrade)"
    error = row.get("error")
    if isinstance(error, str) and error.strip():
        return f"Hata: {sanitize_line(error, 80)}"
    if schemes[-1] == "http":
        return "Son URL HTTP"
    redirects = sum(code in REDIRECTS for _, code in chain)
    if redirects >= 2:
        return f"Yönlendirme zinciri ({redirects})"
    if redirects == 1:
        return "Tek yönlendirme → HTTPS"
    status = row.get("status")
    return f"Doğrudan HTTPS ({status if status is not None else '—'})"


def _root_nodes(start_node, redirect_edges):
    roots = set()
    if not start_node:
        return roots
    cur = start_node
    while cur and cur not in roots:
        roots.add(cur)
        cur = redirect_edges.get(cur)
    return roots


def analyze_observations(base_url, rows, sitemap_evidence=None):
    """Run all Paket 4 local SEO analyses solely on provided observations and sitemap."""
    start_node = exact_http_url(base_url)
    obs_by_url = select_scoped_latest(base_url, rows)

    sitemap_urls = []
    sitemap_set = set()
    sitemap_valid = False
    sitemap_complete = False
    if start_node and isinstance(sitemap_evidence, Mapping):
        ev_base = sitemap_evidence.get("base")
        if isinstance(ev_base, str) and scoped(start_node, ev_base):
            sitemap_valid = True
            sitemap_complete = bool(sitemap_evidence.get("complete"))
            seen_sm = set()
            for raw_u in sitemap_evidence.get("urls", ()) or ():
                if not isinstance(raw_u, str) or not scoped(start_node, raw_u):
                    continue
                exact = exact_http_url(raw_u)
                if exact and exact not in seen_sm:
                    seen_sm.add(exact)
                    sitemap_urls.append(exact)
            sitemap_set = seen_sm

    # (1) Duplicate candidates: exclude empty, partial/failed, redirect aliases, and single-canonical clusters.
    by_final = {}
    redirect_aliases = []
    for url, row in sorted(obs_by_url.items()):
        if not verified_html(row):
            continue
        final = row_final_url(row)
        if not final:
            continue
        by_final.setdefault(final, []).append((url, row))

    representatives = []
    for final, entries in sorted(by_final.items()):
        entries.sort(key=lambda item: (item[0] != final, item[0]))
        rep_url, rep_row = entries[0]
        representatives.append((rep_url, final, rep_row))
        for orig_url, _ in entries[1:]:
            redirect_aliases.append((orig_url, final))

    buckets = {"Title": {}, "Meta description": {}, "Tam içerik (hash)": {}}
    for rep_url, final, row in representatives:
        canon = _canonical_target(row, final)
        cluster_key = canon or final
        if "title" in row and isinstance(row["title"], str):
            norm_title = " ".join(row["title"].casefold().split())
            if norm_title:
                buckets["Title"].setdefault(norm_title, []).append((rep_url, final, cluster_key))
        if "description" in row and isinstance(row["description"], (list, tuple)):
            parts = [" ".join(p.casefold().split()) for p in row["description"] if isinstance(p, str) and p.strip()]
            norm_desc = " ".join(parts).strip()
            if norm_desc:
                buckets["Meta description"].setdefault(norm_desc, []).append((rep_url, final, cluster_key))
        raw_hash = row.get("content_hash")
        if isinstance(raw_hash, str) and re.fullmatch(r"[0-9a-f]{64}", raw_hash):
            buckets["Tam içerik (hash)"].setdefault(raw_hash, []).append((rep_url, final, cluster_key))

    duplicates = []
    canonical_aliases_skipped = 0
    for kind, mapping in buckets.items():
        for value, entries in sorted(mapping.items()):
            if len(entries) < 2:
                continue
            clusters = {}
            for rep_url, final, cluster_key in entries:
                clusters.setdefault(cluster_key, []).append((rep_url, final))
            if len(clusters) < 2:
                canonical_aliases_skipped += 1
                continue
            chosen = []
            for cluster_key, members in sorted(clusters.items()):
                members.sort(key=lambda item: (item[1] != cluster_key, item[0]))
                chosen.append(members[0][0])
            display_val = f"sha256:{value[:12]}…" if kind == "Tam içerik (hash)" else sanitize_line(value, 140)
            duplicates.append({"kind": kind, "count": len(chosen), "value": display_val, "urls": sorted(chosen)})

    # (2) Internal link graph, unique inlinks, reachable depth (0-1 BFS), orphan candidates.
    outlinks = {}
    inlink_sources = {}
    redirect_edges = {}
    verified_link_count = 0
    missing_link_evidence = 0
    truncated_links_count = 0
    all_internal_targets = set()

    for url, row in sorted(obs_by_url.items()):
        final = row_final_url(row)
        if final and final != url and start_node and scoped(start_node, final):
            redirect_edges[url] = final
        if not verified_html(row):
            missing_link_evidence += 1
            continue
        raw_links = row.get("internal_links")
        if not isinstance(raw_links, (list, tuple)):
            missing_link_evidence += 1
            continue
        verified_link_count += 1
        if row.get("internal_links_truncated"):
            truncated_links_count += 1
        src = final or url
        dst_set = outlinks.setdefault(src, set())
        for raw_dst in raw_links:
            if not isinstance(raw_dst, str) or not start_node or not scoped(start_node, raw_dst):
                continue
            dst = exact_http_url(raw_dst)
            if not dst:
                continue
            dst_set.add(dst)
            all_internal_targets.add(dst)
            if dst != src:
                inlink_sources.setdefault(dst, set()).add(src)

    depth_known = bool(start_node and start_node in obs_by_url)
    depths = {}
    if depth_known:
        depths[start_node] = 0
        queue = deque([start_node])
        while queue:
            cur = queue.popleft()
            d = depths[cur]
            redir = redirect_edges.get(cur)
            if redir and (redir not in depths or d < depths[redir]):
                depths[redir] = d
                queue.appendleft(redir)
            for nxt in sorted(outlinks.get(cur, ())):
                if nxt not in depths or d + 1 < depths[nxt]:
                    depths[nxt] = d + 1
                    queue.append(nxt)

    root_set = _root_nodes(start_node, redirect_edges)
    unscanned_sitemap = [u for u in sitemap_urls if u not in obs_by_url]
    unscanned_targets = sorted(u for u in all_internal_targets if u not in obs_by_url)
    partial_scope = bool(
        not sitemap_complete
        or missing_link_evidence > 0
        or unscanned_sitemap
        or truncated_links_count > 0
        or unscanned_targets
    )

    graph_nodes = sorted(set(obs_by_url) | sitemap_set)
    link_graph = []
    orphan_candidates = []
    for node in graph_nodes:
        in_sitemap = (node in sitemap_set) if sitemap_valid else None
        unique_inlinks = len(inlink_sources.get(node, ())) if verified_link_count > 0 else None
        depth = depths.get(node) if depth_known else None
        is_redirect = node in redirect_edges
        is_root = node in root_set
        scanned = node in obs_by_url
        status = obs_by_url[node].get("status") if scanned else None
        orphan = bool(
            verified_link_count > 0
            and unique_inlinks == 0
            and not is_root
            and not is_redirect
            and (in_sitemap is True or (scanned and status == 200))
        )
        if orphan:
            note = "Yetim adayı (kısmi kapsam)"
            orphan_candidates.append(node)
        elif not scanned:
            note = "Taranmadı"
        elif is_root:
            note = "Başlangıç"
        elif is_redirect:
            note = "Yönlendirme"
        elif verified_link_count == 0:
            note = "Bilinmiyor"
        else:
            note = "Bağlantılı" if unique_inlinks > 0 else "Bilinmiyor"
        link_graph.append({
            "url": node,
            "inlinks": unique_inlinks,
            "depth": depth,
            "in_sitemap": in_sitemap,
            "scanned": scanned,
            "orphan_candidate": orphan,
            "status_note": note,
        })

    # (3), (4), (5) Per-page evidence summary.
    pages = []
    for url, row in sorted(obs_by_url.items()):
        html_ok = verified_html(row)
        final = row_final_url(row)

        if html_ok and "title" in row and isinstance(row["title"], str):
            title_text = " ".join(row["title"].split())
            title_chars = len(title_text)
            title_px = approx_px(title_text, TITLE_FONT_PX)
            title_note = _length_note(title_chars, title_px, TITLE_MIN_CHARS, TITLE_MAX_CHARS, TITLE_MAX_PX)
        else:
            title_chars = title_px = None
            title_note = "Bilinmiyor"

        if html_ok and "description" in row and isinstance(row["description"], (list, tuple)):
            parts = [" ".join(p.split()) for p in row["description"] if isinstance(p, str) and p.strip()]
            desc_text = " ".join(parts).strip()
            desc_chars = len(desc_text)
            desc_px = approx_px(desc_text, DESC_FONT_PX)
            desc_note = _length_note(desc_chars, desc_px, DESC_MIN_CHARS, DESC_MAX_CHARS, DESC_MAX_PX)
        else:
            desc_chars = desc_px = None
            desc_note = "Bilinmiyor"

        if html_ok and isinstance(row.get("meta_refresh"), (list, tuple)):
            meta_refresh = [sanitize_line(item, 240) for item in row["meta_refresh"] if isinstance(item, str)]
        else:
            meta_refresh = None

        if html_ok and isinstance(row.get("http_links"), (list, tuple)):
            http_links = [u for u in row["http_links"] if isinstance(u, str)]
            http_links_truncated = bool(row.get("http_links_truncated"))
        else:
            http_links = None
            http_links_truncated = False

        if html_ok and isinstance(row.get("mixed_subresources"), (list, tuple)):
            if final and urlsplit(final).scheme == "https":
                mixed = [
                    (sanitize_line(item[0], 24), item[1])
                    for item in row["mixed_subresources"]
                    if isinstance(item, (list, tuple)) and len(item) == 2
                    and isinstance(item[0], str) and isinstance(item[1], str)
                ]
                mixed_note = ""
                mixed_truncated = bool(row.get("mixed_subresources_truncated"))
            elif final and urlsplit(final).scheme == "http":
                mixed = None
                mixed_note = "Uygulanamaz (HTTP)"
                mixed_truncated = False
            else:
                mixed = None
                mixed_note = "Bilinmiyor"
                mixed_truncated = False
        else:
            mixed = None
            mixed_note = "Bilinmiyor"
            mixed_truncated = False

        raw_jsonld = row.get("jsonld") if html_ok else None
        if (isinstance(raw_jsonld, Mapping)
                and _is_int(raw_jsonld.get("valid")) and raw_jsonld["valid"] >= 0
                and _is_int(raw_jsonld.get("invalid")) and raw_jsonld["invalid"] >= 0
                and _is_int(raw_jsonld.get("truncated")) and raw_jsonld["truncated"] >= 0):
            j_valid, j_invalid, j_trunc = raw_jsonld["valid"], raw_jsonld["invalid"], raw_jsonld["truncated"]
            j_types = [sanitize_line(t, 80) for t in raw_jsonld.get("types", ()) if isinstance(t, str)]
            if j_invalid > 0 or j_trunc > 0:
                j_status = "Uyarı (bozuk/sınır aşımı)"
            elif j_valid == 0:
                j_status = "Gözlenmedi (0)"
            else:
                j_status = f"Gözlendi ({j_valid})"
            jsonld_info = {
                "valid": j_valid,
                "invalid": j_invalid,
                "truncated": j_trunc,
                "types": j_types,
                "status": j_status,
            }
        else:
            jsonld_info = {
                "valid": None,
                "invalid": None,
                "truncated": None,
                "types": None,
                "status": "Bilinmiyor",
            }

        raw_og = row.get("open_graph") if html_ok else None
        if isinstance(raw_og, Mapping):
            clean_og = {
                sanitize_line(k, 64).lower(): sanitize_line(v, 240)
                for k, v in raw_og.items()
                if isinstance(k, str) and isinstance(v, str)
            }
            missing_core = [k for k in CORE_OG_KEYS if not clean_og.get(k, "").strip()]
            if not clean_og:
                og_status = "Gözlenmedi (0)"
            elif not missing_core:
                og_status = f"Temel OG mevcut ({len(clean_og)})"
            else:
                og_status = f"Eksik temel OG ({len(clean_og)})"
            og_info = {"tags": clean_og, "missing_core": missing_core, "status": og_status}
        else:
            og_info = {"tags": None, "missing_core": None, "status": "Bilinmiyor"}

        pages.append({
            "url": url,
            "final_url": final,
            "status": row.get("status"),
            "html_complete": html_ok,
            "title_chars": title_chars,
            "title_px": title_px,
            "title_note": title_note,
            "desc_chars": desc_chars,
            "desc_px": desc_px,
            "desc_note": desc_note,
            "meta_refresh": meta_refresh,
            "http_links": http_links,
            "http_links_truncated": http_links_truncated,
            "mixed_subresources": mixed,
            "mixed_note": mixed_note,
            "mixed_truncated": mixed_truncated,
            "https_chain": _https_chain_status(row),
            "canonical_chain": _canonical_chain_status(row, final, obs_by_url),
            "jsonld": jsonld_info,
            "open_graph": og_info,
        })

    return {
        "base": start_node or sanitize_line(base_url, 200),
        "scope": {
            "scanned": len(obs_by_url),
            "verified_html": sum(1 for row in obs_by_url.values() if verified_html(row)),
            "verified_links": verified_link_count,
            "missing_link_evidence": missing_link_evidence,
            "sitemap_valid": sitemap_valid,
            "sitemap_complete": sitemap_complete,
            "sitemap_count": len(sitemap_urls),
            "unscanned_sitemap": len(unscanned_sitemap),
            "unscanned_internal_targets": len(unscanned_targets),
            "truncated_links_pages": truncated_links_count,
            "depth_known": depth_known,
            "partial_scope": partial_scope,
        },
        "duplicates": duplicates,
        "redirect_aliases": redirect_aliases,
        "canonical_aliases_skipped": canonical_aliases_skipped,
        "link_graph": link_graph,
        "orphan_candidates": orphan_candidates,
        "pages": pages,
        "advisories": (PX_ADVISORY, STRUCTURED_ADVISORY),
    }


def sample_sitemap_evidence():
    """Synthetic sitemap aligned with technical.demo() for sample mode only."""
    return {
        "base": "https://pilot.example/",
        "urls": ("https://pilot.example/rehber", "https://pilot.example/eski"),
        "read_urlsets": 1,
        "complete": True,
        "notes": (),
        "declared": True,
    }


def format_report(analysis, tr, sample=False):
    """Build a sanitized plain-text report suitable for inert Markdown export."""
    sc = analysis["scope"]
    lines = [
        tr("TEMSİLİ") + " · " + tr("Toplu SEO denetimi") if sample else tr("Toplu SEO denetimi"),
        f"{tr('Kapsam')}: {sanitize_line(analysis['base'], 200)}",
        f"{tr('Taranan URL')}: {sc['scanned']} · {tr('Doğrulanmış HTML')}: {sc['verified_html']} · "
        f"{tr('Sitemap')}: {sc['sitemap_count']} ({tr('Tam') if sc['sitemap_complete'] else tr('Eksik')})",
    ]
    if sc["partial_scope"]:
        lines.append(tr("Kısmi kapsam: bağlantılar, derinlik ve yetim adayları kesin değildir."))
    for adv in analysis["advisories"]:
        lines.append(tr(adv))

    lines.append("")
    lines.append(f"[{tr('Yinelenmeler')}]")
    if not analysis["duplicates"]:
        lines.append(tr("Yinelenme adayı gözlenmedi."))
    else:
        for item in analysis["duplicates"]:
            lines.append(
                f"{tr(item['kind'])} ({item['count']}): {sanitize_line(item['value'], 140)} -> "
                + ", ".join(sanitize_line(u, 200) for u in item["urls"])
            )
    if analysis["redirect_aliases"]:
        lines.append(f"{tr('Atlanan redirect alias')}: {len(analysis['redirect_aliases'])}")
    if analysis["canonical_aliases_skipped"]:
        lines.append(f"{tr('Atlanan canonical grubu')}: {analysis['canonical_aliases_skipped']}")

    lines.append("")
    lines.append(f"[{tr('İç bağlantılar')}]")
    for node in analysis["link_graph"]:
        inlinks = "—" if node["inlinks"] is None else str(node["inlinks"])
        depth = "—" if node["depth"] is None else str(node["depth"])
        sm = "—" if node["in_sitemap"] is None else (tr("Var") if node["in_sitemap"] else tr("Yok"))
        lines.append(f"{sanitize_line(node['url'], 200)} | inlink={inlinks} | depth={depth} | sitemap={sm} | {tr(node['status_note'])}")

    lines.append("")
    lines.append(f"[{tr('Başlık / Meta / HTTPS')}]")
    for p in analysis["pages"]:
        t_txt = "—" if p["title_chars"] is None else f"{p['title_chars']}/{p['title_px']}px ({tr(p['title_note'])})"
        d_txt = "—" if p["desc_chars"] is None else f"{p['desc_chars']}/{p['desc_px']}px ({tr(p['desc_note'])})"
        mr = "—" if p["meta_refresh"] is None else str(len(p["meta_refresh"]))
        hl = "—" if p["http_links"] is None else str(len(p["http_links"]))
        mx = tr(p["mixed_note"]) if p["mixed_subresources"] is None else str(len(p["mixed_subresources"]))
        lines.append(
            f"{sanitize_line(p['url'], 200)} | Title={t_txt} | Meta={d_txt} | refresh={mr} | "
            f"HTTP_link={hl} | mixed={mx} | HTTPS={tr(p['https_chain'])} | Canonical={tr(p['canonical_chain'])}"
        )

    lines.append("")
    lines.append(f"[{tr('JSON-LD / OG')}]")
    for p in analysis["pages"]:
        j = p["jsonld"]
        og = p["open_graph"]
        j_types = "—" if j["types"] is None else (", ".join(j["types"]) or "—")
        og_miss = "—" if og["missing_core"] is None else (", ".join(og["missing_core"]) or "—")
        lines.append(
            f"{sanitize_line(p['url'], 200)} | JSON-LD={tr(j['status'])} [{j_types}] | "
            f"OG={tr(og['status'])} [eksik: {og_miss}]"
        )
    return "\n".join(lines)


def save_report(folder, text, sample=False):
    """Write report inside an inert 4-space indented Markdown code block."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    prefix = "TEMSILI_" if sample else ""
    path = folder / f"{prefix}metrivue_bulk_seo_{uuid4().hex}.md"
    stream = path.open("x", encoding="utf-8")
    try:
        with stream:
            stream.writelines("    " + line + "\n" for line in text.splitlines())
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path
