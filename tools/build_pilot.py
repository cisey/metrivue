"""Create a deterministic, stdlib-only source ZIP for the Windows pilot.

Explicit allowlist: never package credentials, profiles, local history or output.
No executable is built and Python remains a prerequisite.
"""
from pathlib import Path
import hashlib
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "LICENSE", "README.md", "SiteHealth.py", "metrivue.py", "metrivue.pyw",
    "analytics_analiz.py", "analytics_analiz.pyw", "baslat.bat", "kur.bat", "requirements.txt", "Metrivue.spec",
    "docs/AI_BRIEF.md", "docs/CHANGE_COMPARISON.md", "docs/SEARCH_CHANGE.md", "docs/SCOPE_QUALITY.md", "docs/PILOT.md", "docs/STATUS.md", "docs/TOKEN_STORAGE.md", "docs/ROADMAP.md", "docs/SOURCES.md",
    "docs/GMETRICS_UPSTREAM.md", "docs/SITEHEALTH_UPSTREAM.md", "docs/SONRAKI-TESLIM.md",
)
MODULES = (
    "technical_diff.py", "diagnosis.py", "diagnosis_ui.py", "change_comparison.py",
    "history_signals.py", "content_groups.py", "csv_scenario.py", "content_groups_ui.py", "url_privacy.py", "url_migration.py", "url_migration_ui.py",
    "__init__.py", "alerts.py", "app.py", "appearance.py", "bulk_seo.py", "link_removal.py", "link_removal_ui.py", "config.py", "cross_signals.py", "diagnostics.py", "exporters.py", "formatting.py", "goals.py", "google_api.py", "token_store.py", "language_audit.py",
    "index_inspection.py", "index_inspection_ui.py", "integration.py", "layout.py", "local_transfer.py", "markers.py", "overview.py", "overview_display.py", "overview_ui.py", "page_analysis.py", "page_analysis_ui.py",
    "ad_requests.py", "ad_requests_ui.py", "publisher.py", "publisher_ui.py", "report_display.py", "localized_status.py", "report_scope.py", "query_analysis.py", "query_mix.py", "query_analysis_ui.py", "site_profiles.py", "site_profiles_ui.py", "technical.py", "technical_plan.py", "technical_plan_ui.py", "fragment_audit.py", "noindex_policy.py",
    "weekly.py", "weekly_ui.py", "weekly_report.py", "ai_brief.py", "ai_brief_ui.py", "search_change.py", "search_surfaces.py", "search_surfaces_ui.py", "revenue_change.py",
    "technical_ui.py", "tracking.py", "tracking_ui.py", "traffic_loss.py", "traffic_loss_ui.py", "url_list.py",
)
EXAMPLES = (
    "url_tasima_TEMSILI.csv",
    "adsense_merkezi_TEMSILI.txt", "genel_bakis_TEMSILI.html", "genel_bakis_TEMSILI.md",
    "sayfa_analizi_TEMSILI.txt", "takip_TEMSILI.txt", "teknik_seo_TEMSILI.txt",
    "trafik_onceki_TEMSILI.csv", "trafik_sonraki_TEMSILI.csv", "trafik_sonuc_TEMSILI.txt",
)


def build(root=ROOT, destination=None):
    root = Path(root)
    destination = Path(destination or root / "dist" / "Metrivue-pilot.zip")
    destination.parent.mkdir(parents=True, exist_ok=True)
    paths = sorted(FILES + tuple("analytics_tool/" + x for x in MODULES) + tuple("examples/" + x for x in EXAMPLES))
    def entry(name):
        info = zipfile.ZipInfo("Metrivue/" + name, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        return info
    contents = []
    for path in paths:
        file = root / path
        if file.is_symlink() or not file.is_file() or root.resolve() not in file.resolve().parents:
            raise ValueError("Invalid package entry: " + path)
        raw = file.read_bytes()
        if path.endswith(".bat"):
            raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        contents.append((path, raw))
    manifest = "".join(hashlib.sha256(raw).hexdigest() + "  " + path + "\n" for path, raw in contents)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, raw in contents:
            archive.writestr(entry(path), raw)
        archive.writestr(entry("SHA256SUMS.txt"), manifest.encode("utf-8"))
    return destination


if __name__ == "__main__":
    path = build(destination=sys.argv[1] if len(sys.argv) > 1 else None)
    print(path)
    print("SHA256: " + hashlib.sha256(path.read_bytes()).hexdigest())
