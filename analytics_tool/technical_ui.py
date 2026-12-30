"""Select discovered URLs and inspect findings without blocking Tk."""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import bulk_seo, diagnosis_ui, fragment_audit, language_audit, noindex_policy, url_list
from .appearance import apply_palette, localize
from . import link_removal, link_removal_ui
from . import report_display as view
from .layout import wrapped_label, notice_button, result_split
from .overview_ui import REPORTS
from .technical_plan_ui import PlanWindow
from .technical import Crawl, NOTICE, demo, detail, priority, scoped
from .url_migration_ui import MigrationWindow, activate_button
from .page_analysis import show_number
from SiteHealth import validate_http_url

SKIP_REASONS = {
    "empty": "Boş URL",
    "whitespace": "Boşluk veya kontrol karakteri içeriyor",
    "scheme": "Yalnızca http/https desteklenir",
    "credentials": "Kimlik bilgisi içeren URL kabul edilmez",
    "invalid": "Geçersiz URL",
    "scope": "Profil kapsamı dışında (farklı host veya port)",
    "duplicate": "Tekrar eden URL",
    "limit": "Liste sınırı aşıldı (en fazla 500 URL)",
}


def _display_raw(raw, limit=160):
    text = "".join(ch for ch in str(raw).replace("\ufeff", "") if ch.isprintable())
    return text[:limit] + ("…" if len(text) > limit else "")


def _scan_outcome(rows, total, cancelled, *, budget_limited=False):
    if cancelled:
        return "cancelled"
    interrupted = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        interrupted.add(row.get("error"))
        for entry in row.get("links", ()) or ():
            if len(entry) == 3 and entry[1] is None:
                interrupted.add(entry[2])
    if "İptal" in interrupted:
        return "cancelled"
    if budget_limited or len(rows) < total or interrupted.intersection(("İstek sınırı", "İptal/istek sınırı")):
        return "partial"
    return "complete"


class UrlListWindow(tk.Toplevel):
    def __init__(self, app, tab, analysis, base, parent=None):
        super().__init__(parent or app)
        self.app = app
        self.tab = tab
        self.analysis = analysis
        self.base = base
        self.transient(parent or app)
        width = min(900, self.winfo_screenwidth() - 40)
        height = min(600, self.winfo_screenheight() - 100)
        self.geometry(f"{width}x{height}")
        self.minsize(700, 430)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.summary_var = tk.StringVar(self)
        wrapped_label(body, textvariable=self.summary_var, style="Muted.TLabel").pack(fill="x", pady=(0, 4))

        tree_frame = ttk.Frame(body)
        tree_frame.pack(fill="both", expand=True)
        columns = ("Satır", "URL")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="extended", height=10)
        for name, width in zip(columns, (70, 760)):
            self.tree.heading(name, text=name, anchor="w")
            self.tree.column(name, width=width, minwidth=50, stretch=True, anchor="w")
        vs = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        items = []
        for index, entry in enumerate(self.analysis["valid"]):
            items.append(self.tree.insert("", "end", iid=f"u{index}", values=(entry["line"], entry["url"])))
        if items:
            self.tree.selection_set(items)

        self.skipped_var = tk.StringVar(self)
        wrapped_label(body, textvariable=self.skipped_var, style="Muted.TLabel").pack(fill="x", pady=(6, 2))
        skipped_frame = ttk.Frame(body)
        skipped_frame.pack(fill="x")
        self.skipped_text = tk.Text(skipped_frame, height=5, wrap="word", state="disabled")
        skipped_scroll = ttk.Scrollbar(skipped_frame, orient="vertical", command=self.skipped_text.yview)
        self.skipped_text.configure(yscrollcommand=skipped_scroll.set)
        skipped_scroll.pack(side="right", fill="y")
        self.skipped_text.pack(side="left", fill="both", expand=True)

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        self.select_all_button = ttk.Button(actions, text="Tümünü seç", command=self.select_all)
        self.select_all_button.pack(side="left")
        self.clear_button = ttk.Button(actions, text="Seçimi temizle", command=self.clear_selection)
        self.clear_button.pack(side="left", padx=(5, 0))
        self.cancel_button = ttk.Button(actions, text="Kapat", command=self.close)
        self.cancel_button.pack(side="right")
        self.import_button = ttk.Button(actions, text="Seçilenleri içe aktar", style="Primary.TButton",
                                        command=self.import_selected)
        self.import_button.pack(side="right", padx=(0, 5))

        prefs = getattr(app, "ui_preferences", {"theme": "light", "language": "tr"})
        self._mv_relocalize = lambda _lang: self.refresh_text()
        apply_palette(self, prefs.get("theme", "light"))
        self.refresh_text()
        localize(self, prefs.get("language", "tr"))
        self.protocol("WM_DELETE_WINDOW", self.close)

    def refresh_text(self):
        tr = self.app.tr
        self.title(tr("URL listesi içe aktar"))
        valid_count = len(self.analysis["valid"])
        skipped = self.analysis["skipped"]
        summary = (f"{tr('Kapsam')}: {self.analysis.get('scope') or self.base} · "
                   f"{tr('Geçerli URL')}: {valid_count} · {tr('Atlanan satırlar')}: {len(skipped)}")
        if self.analysis.get("row_limit"):
            summary += " · " + tr("Satır sınırı aşıldı; liste kısmi.")
        self.summary_var.set(summary)
        self.skipped_var.set(tr("Atlanan satırlar"))
        if not skipped:
            text = tr("Geçersiz veya kapsam dışı satır yok.")
        else:
            lines = []
            for item in skipped[:300]:
                reason = tr(SKIP_REASONS.get(item["reason"], item["reason"]))
                line = f"{tr('Satır')} {item['line']}: {_display_raw(item['raw'])!r} — {reason}"
                if item.get("first_line"):
                    line += " " + tr("(ilk satır: {0})").format(item["first_line"])
                lines.append(line)
            if len(skipped) > 300:
                lines.append(tr("İlk 300 atlanan satır gösteriliyor."))
            text = "\n".join(lines)
        self.skipped_text.configure(state="normal")
        self.skipped_text.delete("1.0", "end")
        self.skipped_text.insert("1.0", text)
        self.skipped_text.configure(state="disabled")

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    def clear_selection(self):
        self.tree.selection_remove(self.tree.selection())

    def close(self):
        if self.tab.import_window is self:
            self.tab.import_window = None
        self.destroy()

    def import_selected(self):
        selected = [self.analysis["valid"][int(iid[1:])]["url"] for iid in self.tree.selection()]
        if not selected:
            messagebox.showinfo(self.title(), self.app.tr("En az bir URL seçin."), parent=self)
            return
        result = self.tab.commit_import(self.base, selected)
        if result is not None:
            self.close()


class BulkSeoWindow(tk.Toplevel):
    """Non-modal, compact viewer for local Paket 4 bulk SEO audit results."""
    def __init__(self, app, analysis, sample=False, parent=None, *, observations=()):
        super().__init__(parent or app)
        self.app = app
        self.analysis = analysis
        self.sample = sample
        self.row_details = {}
        # Keep the same observation snapshot as this viewer, outside the exported analysis.
        self.observations = tuple(observations)
        self.simulation = None
        self.transient(parent or app)
        width = min(960, self.winfo_screenwidth() - 40)
        height = min(640, self.winfo_screenheight() - 100)
        self.geometry(f"{width}x{height}")
        self.minsize(740, 460)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.summary_var = tk.StringVar(self)
        self.summary_label = wrapped_label(body, textvariable=self.summary_var, style="Muted.TLabel")
        self.summary_label.pack(fill="x", pady=(0, 4))

        self.notebook = ttk.Notebook(body)
        self.notebook.pack(fill="both", expand=True)
        self.trees = {}
        specs = (
            ("duplicates", "Yinelenmeler", ("Tür", "Sayı", "Değer / Özet", "URL'ler"), (140, 60, 260, 420)),
            ("links", "İç bağlantılar", ("URL", "Benzersiz inlink", "Derinlik", "Sitemap", "Durum"), (340, 115, 75, 80, 200)),
            ("meta", "Başlık / Meta / HTTPS", ("URL", "Title (kr/px)", "Meta (kr/px)", "Meta refresh", "HTTP link", "Karışık alt kaynak", "HTTPS / Canonical"), (240, 125, 125, 95, 80, 125, 280)),
            ("structured", "JSON-LD / OG", ("URL", "JSON-LD", "Şema türleri", "Open Graph", "Eksik temel OG"), (260, 165, 180, 160, 200)),
            ("language", "Dil / Viewport", ("URL", "html lang", "hreflang", "x-default", "Viewport"), (300, 120, 150, 120, 230)),
        )
        for key, tab_label, cols, widths in specs:
            frame = ttk.Frame(self.notebook, padding=(4, 4))
            self.notebook.add(frame, text=tab_label)
            tree = ttk.Treeview(frame, columns=cols, show="headings", height=8)
            for col, col_w in zip(cols, widths):
                anchor = "e" if col in ("Sayı", "Benzersiz inlink", "Derinlik", "Meta refresh", "HTTP link", "Karışık alt kaynak") else "w"
                tree.heading(col, text=col, anchor=anchor)
                tree.column(col, width=col_w, stretch=False, anchor=anchor)
            if key == "links":
                tree.configure(show=("tree", "headings"))
                tree.column("#0", width=70, stretch=False)
                tree.heading("#0", text="№")
            vs = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            hs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
            tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
            tree.grid(row=0, column=0, sticky="nsew")
            vs.grid(row=0, column=1, sticky="ns")
            hs.grid(row=1, column=0, sticky="ew")
            frame.rowconfigure(0, weight=1)
            frame.columnconfigure(0, weight=1)
            tree.bind("<<TreeviewSelect>>", lambda _e, k=key: self.show_selected(k))
            self.trees[key] = tree

        detail_frame = ttk.Frame(body)
        detail_frame.pack(fill="x", pady=(6, 4))
        self.detail = tk.Text(detail_frame, height=4, wrap="word", state="disabled")
        detail_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side="right", fill="y")
        self.detail.pack(side="left", fill="both", expand=True)

        actions = ttk.Frame(body)
        actions.pack(fill="x")
        self.export_button = ttk.Button(actions, text="Yerel Markdown kaydet", command=self.export_md)
        self.export_button.pack(side="left")
        self.simulate_button = ttk.Button(actions, command=self.open_simulation)
        self.simulate_button.pack(side="left", padx=6)
        self.close_button = ttk.Button(actions, text="Kapat", command=self.destroy)
        self.close_button.pack(side="right")

        prefs = getattr(app, "ui_preferences", {"theme": "light", "language": "tr"})
        self._mv_relocalize = lambda _lang: self.render()
        apply_palette(self, prefs.get("theme", "light"))
        self.render()
        localize(self, prefs.get("language", "tr"))

    def open_simulation(self):
        if self.simulation and self.simulation.winfo_exists():
            self.simulation.lift()
            return
        if self.sample:
            graph = link_removal.example()
        else:
            self.notebook.select(self.trees["links"].master)
            graph = link_removal.build(self.analysis["base"], self.observations,
                                       [n["url"] for n in self.analysis["link_graph"]],
                                       partial=self.analysis["scope"]["partial_scope"])
        self.simulation = link_removal_ui.RemovalWindow(self, graph)

    def tr(self, text):
        return self.app.tr(text)

    def write_detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def show_selected(self, key):
        tree = self.trees[key]
        selected = tree.selection()
        if not selected:
            self.write_detail("")
            return
        self.write_detail(self.row_details.get((key, selected[0]), ""))

    def render(self):
        tr = self.tr
        language = getattr(self.app, "ui_preferences", {}).get("language", "tr")
        self.simulate_button.configure(text=link_removal_ui.title(language, self.sample))
        title = tr("Toplu SEO denetimi")
        if self.sample:
            title += " · " + tr("TEMSİLİ")
        self.title(title)

        sc = self.analysis["scope"]
        has_truncation = any(
            p.get("meta_refresh_truncated")
            or p.get("http_links_truncated")
            or p.get("mixed_truncated")
            or p["open_graph"].get("truncated")
            or bool(p["jsonld"]["truncated"])
            or language_audit.has_truncation(p["language"])
            for p in self.analysis["pages"]
        )
        summary_lines = [
            (tr("TEMSİLİ") + " · " if self.sample else "")
            + f"{tr('Kapsam')}: {self.analysis['base']} · {tr('Taranan URL')}: {sc['scanned']} · "
            + f"{tr('Doğrulanmış HTML')}: {sc['verified_html']} · {tr('Sitemap')}: {sc['sitemap_count']} "
            + f"({tr('Tam') if sc['sitemap_complete'] else tr('Eksik')})",
            (tr("Kısmi kapsam: bağlantılar, derinlik ve yetim adayları kesin değildir.") + " " if sc["partial_scope"] else "")
            + (tr("Sınır aşıldı; tam sayı bilinmiyor.") + " " if has_truncation else "")
            + tr(bulk_seo.PX_ADVISORY),
            tr(bulk_seo.STRUCTURED_ADVISORY),
            tr(language_audit.LANGUAGE_ADVISORY),
        ]
        self.summary_var.set("\n".join(summary_lines))

        self.row_details.clear()
        for tree in self.trees.values():
            tree.delete(*tree.get_children())

        dup_tree = self.trees["duplicates"]
        if not self.analysis["duplicates"]:
            iid = dup_tree.insert("", "end", values=(tr("Yinelenme adayı gözlenmedi."), "0", "—", "—"))
            self.row_details[("duplicates", iid)] = tr("Yinelenme adayı gözlenmedi.")
        else:
            for idx, item in enumerate(self.analysis["duplicates"]):
                urls_text = ", ".join(item["urls"])
                iid = dup_tree.insert(
                    "", "end", iid=f"dup_{idx}",
                    values=(tr(item["kind"]), str(item["count"]), item["value"], urls_text),
                )
                self.row_details[("duplicates", iid)] = f"{tr(item['kind'])} ({item['count']})\n{item['value']}\n" + "\n".join(item["urls"])

        link_tree = self.trees["links"]
        for idx, node in enumerate(self.analysis["link_graph"]):
            inlinks = "—" if node["inlinks"] is None else str(node["inlinks"])
            depth = "—" if node["depth"] is None else str(node["depth"])
            sm = "—" if node["in_sitemap"] is None else tr("Var" if node["in_sitemap"] else "Yok")
            iid = link_tree.insert(
                "", "end", iid=f"lnk_{idx}", text=str(idx + 1),
                values=(node["url"], inlinks, depth, sm, tr(node["status_note"])),
            )
            self.row_details[("links", iid)] = (
                f"{node['url']}\n{tr('Benzersiz inlink')}: {inlinks} · {tr('Derinlik')}: {depth} · "
                f"{tr('Sitemap')}: {sm}\n{tr(node['status_note'])}"
            )

        meta_tree = self.trees["meta"]
        for idx, p in enumerate(self.analysis["pages"]):
            t_col = "—" if p["title_chars"] is None else f"{p['title_chars']} / {p['title_px']}px"
            d_col = "—" if p["desc_chars"] is None else f"{p['desc_chars']} / {p['desc_px']}px"
            mr_col = "—" if p["meta_refresh"] is None else (f"{len(p['meta_refresh'])}+" if p.get("meta_refresh_truncated") else str(len(p["meta_refresh"])))
            hl_col = "—" if p["http_links"] is None else (f"{len(p['http_links'])}+" if p.get("http_links_truncated") else str(len(p["http_links"])))
            mx_col = tr(p["mixed_note"]) if p["mixed_subresources"] is None else (f"{len(p['mixed_subresources'])}+" if p.get("mixed_truncated") else str(len(p["mixed_subresources"])))
            hc_col = f"{tr(p['https_chain'])} · {tr(p['canonical_chain'])}"
            iid = meta_tree.insert(
                "", "end", iid=f"meta_{idx}",
                values=(p["url"], t_col, d_col, mr_col, hl_col, mx_col, hc_col),
            )
            lines = [
                p["url"],
                f"Title: {t_col} ({tr(p['title_note'])}) | Meta: {d_col} ({tr(p['desc_note'])})",
                f"HTTPS: {tr(p['https_chain'])} | Canonical: {tr(p['canonical_chain'])}",
            ]
            if p.get("meta_refresh_truncated") or p.get("http_links_truncated") or p.get("mixed_truncated"):
                lines.append(tr("Sınır aşıldı; tam sayı bilinmiyor."))
            if p["meta_refresh"]:
                lines.append("Meta refresh: " + " | ".join(p["meta_refresh"]))
            if p["http_links"]:
                lines.append("HTTP link: " + ", ".join(p["http_links"][:10]))
            if p["mixed_subresources"]:
                lines.append(tr("Karışık alt kaynak") + ": " + ", ".join(f"{t}:{u}" for t, u in p["mixed_subresources"][:10]))
            self.row_details[("meta", iid)] = "\n".join(lines)

        st_tree = self.trees["structured"]
        for idx, p in enumerate(self.analysis["pages"]):
            j, og = p["jsonld"], p["open_graph"]
            j_types = "—" if j["types"] is None else (", ".join(j["types"]) or "—")
            og_miss = "—" if og["missing_core"] is None else (", ".join(og["missing_core"]) or "—")
            iid = st_tree.insert(
                "", "end", iid=f"st_{idx}",
                values=(p["url"], tr(j["status"]), j_types, tr(og["status"]), og_miss),
            )
            detail_lines = [
                p["url"],
                f"JSON-LD: {tr(j['status'])} | {tr('Şema türleri')}: {j_types}",
                f"Open Graph: {tr(og['status'])} | {tr('Eksik temel OG')}: {og_miss}",
                tr(bulk_seo.STRUCTURED_ADVISORY),
            ]
            self.row_details[("structured", iid)] = "\n".join(detail_lines)

        lang_tree = self.trees["language"]
        for idx, p in enumerate(self.analysis["pages"]):
            lang = p["language"]
            hl, hf, vp = lang["html_lang"], lang["hreflang"], lang["viewport"]
            iid = lang_tree.insert(
                "", "end", iid=f"lang_{idx}",
                values=(p["url"], tr(hl["status"]), tr(hf["status"]), tr(hf["x_default"]["status"]), tr(vp["status"])),
            )
            self.row_details[("language", iid)] = "\n".join([
                p["url"],
                language_audit.format_row(lang, tr),
                tr(language_audit.LANGUAGE_ADVISORY),
            ])

        self.write_detail(
            tr(bulk_seo.PX_ADVISORY) + "\n" + tr(bulk_seo.STRUCTURED_ADVISORY) + "\n"
            + tr(language_audit.LANGUAGE_ADVISORY)
        )

    def export_md(self):
        text = bulk_seo.format_report(self.analysis, self.tr, sample=self.sample)
        try:
            path = bulk_seo.save_report(REPORTS, text, sample=self.sample)
        except OSError as exc:
            messagebox.showerror(self.tr("Rapor kaydedilemedi"), str(exc), parent=self)
            return
        if hasattr(self.app, "overview_tab") and hasattr(self.app.overview_tab, "refresh_library"):
            self.app.overview_tab.refresh_library()
        messagebox.showinfo(self.title(), str(path), parent=self)


class TechnicalTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.url = tk.StringVar()
        self.budget = tk.StringVar(value="100")
        self.delay = tk.StringVar(value="0.5")
        self.status = view.LocalizedVar(self, app, value="Site URL'sini girin ve sitemap'i keşfedin.")
        self.messages = queue.Queue()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.base = None
        self.sample = False
        self.results = {}
        self.sitemap_evidence = None
        self.bulk_window = None
        self.diagnosis_window = None
        self.import_window = None
        self._job_label = ""
        self._worker = None
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        self.plan_window = None
        self.plan_profile = None
        self.progress_bar = progress_bar = ttk.Frame(self)
        self.progress = ttk.Progressbar(progress_bar, mode="determinate", maximum=1, value=0)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        ttk.Label(bar, text="Site URL").pack(side="left")
        self.entry = ttk.Entry(bar, textvariable=self.url, width=42)
        self.settings_label = tk.StringVar(self)
        self.settings_button = ttk.Button(bar, textvariable=self.settings_label, command=self.toggle_scan_settings)
        self.settings_button.pack(side="right", padx=(6, 0))
        self.entry.pack(side="left", padx=4, fill="x", expand=True)
        self.settings_frame = ttk.Frame(self)
        ttk.Label(self.settings_frame, text="İstek bütçesi").pack(side="left")
        self.budget_entry = ttk.Entry(self.settings_frame, textvariable=self.budget, width=6)
        self.budget_entry.pack(side="left", padx=4)
        ttk.Label(self.settings_frame, text="Bekleme (sn)").pack(side="left")
        self.delay_entry = ttk.Entry(self.settings_frame, textvariable=self.delay, width=5)
        self.delay_entry.pack(side="left", padx=4)
        for var in (self.budget, self.delay):
            var.trace_add("write", self.update_settings_label)
        self.update_settings_label()

        self.migration_window = None
        self.policy_window = None
        # Keep the original command/state controls as the single source of truth.
        # Their menu entries reflect disabled states and invoke the same callbacks.
        self.migration_button = ttk.Button(self, text="URL taşıma", command=self.open_migration)
        self.policy_button = ttk.Button(self, text="Noindex", command=self.open_policy, state="disabled")
        self.fragment_button = ttk.Button(self, text=fragment_audit.title(self.status.language),
                                          command=lambda: self.open_audit_detail(fragments=True), state="disabled")
        self.example_button = ttk.Button(self, text="Temsili örnek", command=self.example)
        self.diagnose_button = ttk.Button(self, text="Akıllı teşhis", command=self.diagnose, state="disabled")
        self.import_button = ttk.Button(self, text="Liste içe aktar", command=self.open_import)
        self.bulk_button = ttk.Button(self, text="Toplu SEO denetimi", command=self.open_bulk_audit)
        self.tool_buttons = (self.example_button, self.import_button, self.bulk_button, self.migration_button,
                             self.policy_button, self.fragment_button, self.diagnose_button)
        self.url.trace_add("write", self.policy_base_changed)
        self.url.trace_add("write", self.close_migration)

        self.actions_frame = actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(0, 4))
        self.discover_button = ttk.Button(actions, text="URL'leri keşfet", style="Primary.TButton", command=self.discover)
        self.discover_button.pack(side="left", padx=(0, 5))
        self.all_button = ttk.Button(actions, text="Tümünü seç", command=lambda: self.tree.selection_set(self.tree.get_children()))
        self.all_button.pack(side="left", padx=(0, 5))
        self.scan_button = ttk.Button(actions, text="Seçili URL'leri denetle", command=self.scan)
        self.scan_button.pack(side="left", padx=(0, 5))
        self.plan_button = ttk.Button(actions, text="Eylem planı", command=self.open_plan)
        self.plan_button.pack(side="left", padx=(0, 5))
        self.other_button = ttk.Menubutton(actions, text="Diğer araçlar", takefocus=True)
        self.other_menu = tk.Menu(self.other_button, tearoff=False, postcommand=self.populate_other_tools)
        self.other_button.configure(menu=self.other_menu)
        self.other_button.pack(side="left")
        self.other_button.bind("<Return>", self.post_other_tools)
        self.populate_other_tools()
        notice_button(actions, NOTICE, tr=lambda text: view.label(text, self.status.language)).pack(side="right")
        wrapped_label(self, textvariable=self.status).pack(fill="x", pady=2)

        self.pause_text = tk.StringVar(self, value="Duraklat")
        self.pause_button = ttk.Button(progress_bar, textvariable=self.pause_text, command=self.toggle_pause, state="disabled")
        self.pause_button._mv_relocalize = lambda _lang: self._refresh_pause_text()
        self.pause_button.pack(side="right", padx=(6, 0))
        self.cancel_button = ttk.Button(progress_bar, text="İptal", command=self.stop_job, state="disabled")
        self.cancel_button.pack(side="right", padx=(6, 0))
        self.progress.pack(fill="x", expand=True, side="left")
        top, bottom = result_split(self)
        self.result_panel = top.master
        labels = ("URL", "HTTP", "Öncelik", "Bulgu", "Kırık", "GSC tıklama", "AdSense geliri", "Tarama UTC")
        self.tree = ttk.Treeview(top, columns=labels, show="headings", selectmode="extended")
        for name, width in zip(labels, (380, 80, 100, 70, 70, 110, 155, 190)):
            anchor = "w" if name in ("URL", "Tarama UTC") else "center" if name in ("HTTP", "Öncelik") else "e"
            self.tree.heading(name, text=name, anchor=anchor)
            self.tree.column(name, width=width, stretch=False, anchor=anchor)
        vs = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.rowconfigure(0, weight=1)
        top.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_detail)
        self.detail = tk.Text(bottom, height=3, wrap="word", state="disabled", takefocus=True)
        def resize_detail(event):
            height = 2 if event.height < 350 else 3
            if int(self.detail.cget("height")) != height:
                self.detail.configure(height=height)
        self.bind("<Configure>", resize_detail, add="+")
        scroll = ttk.Scrollbar(bottom, command=self.detail.yview)
        self.detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self._mv_relocalize = self.relocalize
        self.write_detail(self.app.tr("Bulguları görmek için satır seçin."))
        self.after(100, self.poll)

    def update_settings_label(self, *_):
        tr = self.app.tr
        self.settings_label.set(f"{tr('Tarama ayarları')} · {self.budget.get()} {tr('istek')} · {self.delay.get()} s")

    def toggle_scan_settings(self):
        if self.settings_frame.winfo_manager():
            self.settings_frame.pack_forget()
        else:
            self.settings_frame.pack(fill="x", before=self.actions_frame, pady=(0, 4))

    def populate_other_tools(self):
        self.other_menu.delete(0, "end")
        for button in self.tool_buttons:
            state = "disabled" if button.instate(("disabled",)) else "normal"
            self.other_menu.add_command(label=button.cget("text"), command=button.invoke, state=state)

    def post_other_tools(self, event=None):
        if not self.other_button.instate(("disabled",)):
            self.populate_other_tools()
            try:
                self.other_menu.tk_popup(self.other_button.winfo_rootx(),
                                         self.other_button.winfo_rooty() + self.other_button.winfo_height())
            finally:
                self.other_menu.grab_release()
        return "break"

    def relocalize(self, language):
        self.plan_button.configure(text="Action plan" if language == "en" else "Eylem planı")
        self.fragment_button.configure(text=fragment_audit.title(language))
        previous = self.status.language
        self.status.relocalize(language)
        self.update_settings_label()
        for item in self.tree.get_children():
            values = list(self.tree.item(item, "values"))
            for index, keys in ((2, ("Yüksek", "Orta", "İncele", "Bulgu yok", "Bekliyor")),
                                (5, ("Bilinmiyor",)), (6, ("Bilinmiyor",)), (7, ("TEMSİLİ",))):
                canonical = next((key for key in keys if values[index] == view.label(key, previous)), None)
                if canonical is not None:
                    values[index] = view.label(canonical, language)
            self.tree.item(item, values=values)
        self.show_detail()

    def close_plan(self):
        if self.plan_window and self.plan_window.winfo_exists():
            self.plan_window.destroy()
        self.plan_window = None

    def open_plan(self):
        self.close_plan()
        if not self.app.busy:
            self.plan_window = PlanWindow(self)

    def reset(self, profile=None, keep_dialog=False):
        self.plan_profile = dict(profile) if profile else None
        self.close_plan()
        self.close_policy()
        self.set_audit_actions(state="disabled")
        self.close_diagnosis()
        self.diagnose_button.configure(state="disabled")
        if self.bulk_window and self.bulk_window.winfo_exists():
            self.bulk_window.destroy()
        self.bulk_window = None
        if not keep_dialog and self.import_window and self.import_window.winfo_exists():
            self.import_window.destroy()
        if not keep_dialog:
            self.import_window = None
        self.stop.set()
        self.pause.clear()
        self._job_label = ""
        self._refresh_pause_text()
        self.base = None
        self.sample = False
        self.results = {}
        self.sitemap_evidence = None
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=1, value=0)
        self.tree.delete(*self.tree.get_children())
        self.url.set(profile["url"] if profile else "")
        self.status.set("URL'leri keşfedin veya temsili örneği açın.")
        self.write_detail(self.app.tr("Bulguları görmek için satır seçin."))

    def _refresh_pause_text(self):
        tr = getattr(self.app, "tr", lambda text: text)
        self.pause_text.set(tr("Devam et" if self.pause.is_set() else "Duraklat"))

    def open_import(self):
        if self.app.busy:
            return
        try:
            base = validate_http_url(self.url.get().strip())
            profile = self.app.active_profile()
            if profile and not scoped(profile["url"], base):
                raise ValueError("URL seçili profilin hostunda olmalı.")
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return
        path = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=self.app.tr("URL listesi seç"),
            filetypes=[(self.app.tr("URL listeleri"), "*.txt *.csv"),
                       ("TXT", "*.txt"), ("CSV", "*.csv"),
                       (self.app.tr("Tüm dosyalar"), "*.*")],
        )
        if not path:
            return
        scope_base = profile["url"] if profile else base
        try:
            analysis = url_list.read_list_file(path, scope_base)
        except url_list.ListReadError as exc:
            messages = {
                "size": "Dosya boyutu sınırı aşıldı (en fazla 1 MiB).",
                "encoding": "Dosya UTF-8 olarak okunamadı.",
                "read": "Dosya okunamadı.",
                "format": "CSV biçimi geçersiz veya alan çok uzun.",
            }
            message = self.app.tr(messages.get(exc.code, "URL listesi okunamadı."))
            self.status.set(message)
            messagebox.showerror(self.app.tr("URL listesi içe aktarılamadı"), message, parent=self.winfo_toplevel())
            return
        if self.import_window and self.import_window.winfo_exists():
            self.import_window.destroy()
        self.import_window = UrlListWindow(self.app, self, analysis, base, parent=self.winfo_toplevel())

    def commit_import(self, base, urls):
        if self.app.busy:
            self.status.set("Devam eden işlemin bitmesini bekleyin.")
            return None
        try:
            validate_http_url(base)
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return None
        profile = self.app.active_profile()
        if profile and not scoped(profile["url"], base):
            self.status.set("URL seçili profilin hostunda olmalı.")
            return None
        if self.sample or self.base != base:
            self.reset(profile, keep_dialog=True)
            self.url.set(base)
            self.base = base
            self.metric_snapshot()
        existing = {self.tree.item(item, "values")[0] for item in self.tree.get_children()}
        added_iids = []
        already = 0
        for url in urls:
            if not isinstance(url, str) or not scoped(base, url):
                continue
            if url in existing:
                already += 1
                continue
            iid = self.insert(url)
            if iid:
                existing.add(url)
                added_iids.append(iid)
        if added_iids:
            self.tree.selection_set(added_iids)
            self.tree.focus(added_iids[0])
        added = len(added_iids)
        self.status.set(f"{added} URL içe aktarıldı · {already} URL listede zaten vardı.")
        return added, already

    def open_bulk_audit(self):
        tr = self.app.tr
        if self.sample:
            base_url = "https://pilot.example/"
            rows = list(self.results.values())
            sitemap = bulk_seo.sample_sitemap_evidence()
            sample = True
        else:
            if not self.results or not self.base:
                messagebox.showinfo(tr("Toplu SEO denetimi"), tr("Önce URL'leri denetleyin veya temsili örneği açın."), parent=self)
                return
            profile = self.app.active_profile()
            if profile and not scoped(profile["url"], self.base):
                messagebox.showinfo(tr("Toplu SEO denetimi"), tr("URL seçili profilin hostunda olmalı."), parent=self)
                return
            base_url = self.base
            rows = list(self.results.values())
            sitemap = self.sitemap_evidence
            sample = False
        analysis = bulk_seo.analyze_observations(base_url, rows, sitemap_evidence=sitemap)
        if self.bulk_window and self.bulk_window.winfo_exists():
            self.bulk_window.destroy()
        self.bulk_window = BulkSeoWindow(self.app, analysis, sample=sample, parent=self.winfo_toplevel(),
                                         observations=rows)

    def clear_metrics(self):
        """Keep technical results but remove in-memory Google values on disconnect."""
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        for item in self.tree.get_children():
            self.tree.set(item, "GSC tıklama", view.label("Bilinmiyor", self.status.language))
            self.tree.set(item, "AdSense geliri", view.label("Bilinmiyor", self.status.language))
        # Previous status can include Google period information.
        if self.tree.get_children():
            self.status.set("Teknik sonuçlar korunuyor; Google metrikleri temizlendi.")

    def write_detail(self, text):
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", text)
        self.detail.config(state="disabled")

    def show_detail(self, event=None):
        selected = self.tree.selection()
        url = self.tree.item(selected[0], "values")[0] if selected else None
        row = self.results.get(url)
        available = len(selected) == 1 and row and not self.scan_button.instate(["disabled"])
        self.diagnose_button.configure(state="normal" if available else "disabled")
        self.set_audit_actions(state="normal" if available and self.policy_scope(url) else "disabled")
        if self.policy_window and self.policy_window.winfo_exists():
            if selected != self.policy_window.policy_selection or id(row) != self.policy_window.observation_id:
                self.close_policy()
        text = self.app.tr("Henüz denetlenmedi.") if selected else self.app.tr("Bulguları görmek için satır seçin.")
        self.write_detail(detail(row, self.app.tr) if row else text)

    def policy_scope(self, url):
        return self.sample or bool(self.base and self.url.get().strip() == self.base and scoped(self.base, url))

    def close_policy(self):
        if self.policy_window and self.policy_window.winfo_exists():
            self.policy_window.destroy()
        self.policy_window = None

    def policy_base_changed(self, *_):
        self.close_plan()
        self.close_policy()
        selected = self.tree.selection()
        url = self.tree.item(selected[0], "values")[0] if len(selected) == 1 else None
        ready = url and self.results.get(url) and self.policy_scope(url) and not self.scan_button.instate(["disabled"])
        self.set_audit_actions(state="normal" if ready else "disabled")

    def set_audit_actions(self, state):
        self.policy_button.configure(state=state)
        self.fragment_button.configure(state=state)

    def open_policy(self):
        self.open_audit_detail(fragments=False)

    def open_audit_detail(self, *, fragments):
        selected = self.tree.selection()
        if len(selected) != 1 or self.app.busy or self.scan_button.instate(["disabled"]):
            return
        url = self.tree.item(selected[0], "values")[0]
        row = self.results.get(url)
        if not row or not self.policy_scope(url):
            return
        if self.policy_window and self.policy_window.winfo_exists():
            self.policy_window.lift()
            return
        evidence = fragment_audit.loaded(row, url) if fragments else noindex_policy.inspect(row, url)
        number, sample = self.tree.index(selected[0]) + 1, self.sample
        win = self.policy_window = tk.Toplevel(self.app)
        win.policy_selection, win.observation_id = selected, id(row)
        win.transient(self.app)
        win.geometry(f"{min(560, win.winfo_screenwidth()-40)}x{min(490, win.winfo_screenheight()-90)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        intent = tk.StringVar(win, value="unknown")
        choices = {}
        for key in (() if fragments else ("unknown", "block", "allow")):
            button = ttk.Radiobutton(frame, variable=intent, value=key,
                                     command=lambda: render(self.app.ui_preferences["language"]))
            button.pack(anchor="w")
            choices[key] = button
        ttk.Button(frame, text="Kapat", command=win.destroy).pack(side="bottom", anchor="e", pady=(6, 0))
        body = tk.Text(frame, wrap="word", font="TkDefaultFont", padx=10, pady=8, spacing3=3, exportselection=False)
        scroll = ttk.Scrollbar(frame, command=body.yview)
        scroll.pack(side="right", fill="y")
        body.configure(yscrollcommand=scroll.set)
        body.pack(fill="both", expand=True)

        def render(language):
            if fragments:
                win.title(fragment_audit.title(language))
                text = fragment_audit.describe(evidence, sample, number, language)
            else:
                en = language == "en"
                win.title("Noindex policy" if en else "Noindex beklentisi")
                choices["unknown"].configure(text="Intent unknown" if en else "Beklenti belirtilmedi")
                choices["block"].configure(text="I expect noindex" if en else "Noindex bekliyorum")
                choices["allow"].configure(text="Noindex should be absent" if en else "Noindex olmamalı")
                text = noindex_policy.describe(evidence, intent.get(), sample, number, language)
            body.configure(state="normal")
            body.delete("1.0", "end")
            body.insert("end", text)
            body.configure(state="disabled")
            body.yview_moveto(0)

        win._mv_relocalize = render
        win.bind("<Escape>", lambda event: win.destroy())
        apply_palette(win, self.app.ui_preferences["theme"])
        localize(win, self.app.ui_preferences["language"])
        win.grab_set()
        (body if fragments else choices["unknown"]).focus_set()

    def open_migration(self):
        if self.app.busy:
            return
        if not self.migration_window or not self.migration_window.winfo_exists():
            self.migration_window = MigrationWindow(self)
        self.migration_window.lift()
        self.migration_window.open_button.focus_set()

    def close_migration(self, *_):
        if self.migration_window and self.migration_window.winfo_exists():
            self.migration_window.checks = None
            self.migration_window.queries.clear()
            self.migration_window.destroy()
        self.migration_window = None

    def close_diagnosis(self):
        if self.diagnosis_window and self.diagnosis_window.winfo_exists():
            self.diagnosis_window.destroy()
        self.diagnosis_window = None

    def diagnose(self):
        selected = self.tree.selection()
        if len(selected) != 1 or self.scan_button.instate(["disabled"]):
            return
        url = self.tree.item(selected[0], "values")[0]
        row = self.results.get(url)
        if not row:
            return
        profile = self.app.active_profile() if not self.sample else None
        can_add = profile and scoped(profile["url"], url) == url

        def add_to_monitor():
            # Use the URL displayed in this snapshot, even if the table selection has moved.
            tab = self.app.tracking_tab
            if self.app.active_profile() != profile or self.results.get(url) is not row:
                self.close_diagnosis()
                return
            if not tab.add_selected(url):
                messagebox.showinfo(self.app.tr("Akıllı teşhis"), self.app.tr("Takip listesi değişmedi. Profili ve takip durumunu kontrol edin."),
                                    parent=self.diagnosis_window)
                return
            self.close_diagnosis()
            self.app.open_section(tab)
            tab.settings_visible.set(True)
            tab.toggle_settings()
            tab.urls.see("end")
            tab.urls.focus_set()

        self.close_diagnosis()
        self.diagnosis_window = diagnosis_ui.show(self, url, [row], self.sample, REPORTS, audit=True,
                                                   add_to_monitor=add_to_monitor if can_add else None)

    def options(self):
        budget, delay = int(self.budget.get()), float(self.delay.get())
        if budget < 1 or not 0.5 <= delay <= 60:
            raise ValueError("Pozitif istek bütçesi ve 0,5–60 saniye bekleme girin.")
        return budget, delay

    def busy(self, busy):
        self.app._set_busy(busy)
        if busy:
            self.close_policy()
            self.set_audit_actions(state="disabled")
            self.close_plan()
            self.close_migration()
            self.close_diagnosis()
            self.diagnose_button.configure(state="disabled")
        for control in (self.entry, self.budget_entry, self.delay_entry, self.discover_button,
                        self.example_button, self.scan_button, self.all_button, self.import_button,
                        self.bulk_button, self.migration_button, self.plan_button, self.settings_button,
                         self.other_button):
            control.config(state="disabled" if busy else "normal")
        self.cancel_button.config(state="normal" if busy else "disabled")
        self.pause_button.config(state="normal" if busy else "disabled")
        if busy:
            self.progress_bar.pack(fill="x", pady=(0, 4), before=self.result_panel)
        else:
            self.progress_bar.pack_forget()
        if not busy:
            self.show_detail()
            self.pause.clear()
            self._refresh_pause_text()

    def stop_job(self):
        self.stop.set()
        self.pause.clear()
        self._refresh_pause_text()
        self.status.set("İptal isteniyor; devam eden HTTP isteğinin bitmesi bekleniyor.")

    def toggle_pause(self):
        if not self.app.busy:
            return
        if self.pause.is_set():
            if self._worker is not None and not self._worker.is_alive():
                self.pause.clear()
                self._refresh_pause_text()
                self.status.set("Duraklatılan işlem sona erdi; yeniden başlatmanız gerekiyor.")
                return
            self.pause.clear()
            self._refresh_pause_text()
            self.status.set(self._job_label or "Devam ediyor…")
        else:
            self.pause.set()
            self._refresh_pause_text()
            self.status.set("Duraklatıldı; aktif istek bittiğinde yeni istek başlatılmayacak.")

    def run(self, job, total=None):
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.progress.stop()
        # Discovery has no known total, and a single URL can require many HTTP requests.
        if total is None or total == 1:
            self.progress.configure(mode="indeterminate", maximum=100, value=0)
            self.progress.start(20)
        else:
            self.progress.configure(mode="determinate", maximum=total, value=0)
        self.busy(True)
        self._refresh_pause_text()
        def worker():
            try:
                self.messages.put(job())
            except Exception as exc:
                self.messages.put(("error", f"İşlem tamamlanamadı ({type(exc).__name__})."))
        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()

    def metric_snapshot(self):
        self.metrics, self.currency, self.metric_caption = {}, None, " | Metrik kaynağı: yok."
        page = self.app.page_tab
        if self.app.active_profile() and not page.sample and page.loaded_caption and page.rows:
            self.metrics = {row["url"]: row for row in page.rows if scoped(self.base, row["url"])}
            self.currency = page.currency
            self.metric_caption = " | Metrik kaynağı: " + page.loaded_caption

    def insert(self, url, row=None):
        level = max((n for n, _ in row["issues"]), default=0) if row else None
        labels = {3: "Yüksek", 2: "Orta", 1: "İncele", 0: "Bulgu yok", None: "Bekliyor"}
        hits = self.metrics.get(url, {})
        revenue = hits.get("earnings")
        return self.tree.insert("", "end", values=(url, row["status"] if row and row["status"] is not None else "—",
                         view.label(labels[level], self.status.language), len(row["issues"]) if row else "—",
                         sum(code in (404, 410) for _, code, _ in row["links"]) if row else "—",
                         view.label(show_number(hits.get("clicks")), self.status.language), view.label(show_number(revenue), self.status.language) + (" " + self.currency if revenue is not None and self.currency else ""),
                         (view.label("TEMSİLİ", self.status.language) if self.sample else row["scanned"]) if row else "—"))

    def discover(self):
        if self.app.busy:
            return
        try:
            base = validate_http_url(self.url.get().strip())
            profile = self.app.active_profile()
            if profile and not scoped(profile["url"], base):
                raise ValueError("URL seçili profilin hostunda olmalı.")
            budget, delay = self.options()
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return
        self.reset(profile)
        self.url.set(base)
        self.base = base
        self.metric_snapshot()
        self._job_label = "Sitemap keşfi sürüyor..."
        self.status.set(self._job_label)
        def job():
            crawl = Crawl(base, budget, delay, self.stop,
                          on_request=lambda calls: self.messages.put(("progress", None, None, calls, budget)),
                          pause=self.pause)
            urls, notes = crawl.discover()
            return "urls", urls, notes, crawl.calls, crawl.sitemap_evidence
        self.run(job)

    def scan(self):
        if self.app.busy:
            return
        if self.sample or not self.base:
            self.status.set("Canlı tarama için önce kendi sitenizin URL’lerini keşfedin.")
            return
        if self.url.get().strip() != self.base:
            self.status.set("URL değişti; önce yeniden keşfedin.")
            return
        selected = [self.tree.item(i, "values")[0] for i in self.tree.selection()]
        self.metric_snapshot()
        selected.sort(key=lambda url: priority({"url": url, "issues": []}, self.metrics))
        if not selected:
            self.status.set("Önce taranacak URL'leri seçin.")
            return
        try:
            budget, delay = self.options()
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return
        for item in self.tree.get_children():
            hits = self.metrics.get(self.tree.item(item, "values")[0], {})
            revenue = hits.get("earnings")
            self.tree.set(item, "GSC tıklama", view.label(show_number(hits.get("clicks")), self.status.language))
            self.tree.set(item, "AdSense geliri", view.label(show_number(revenue), self.status.language) + (" " + self.currency if revenue is not None and self.currency else ""))
        self._job_label = "Teknik tarama sürüyor..." + self.metric_caption
        self.status.set(self._job_label)
        def job():
            rows = []
            total = len(selected)
            crawl = Crawl(self.base, budget, delay, self.stop,
                          on_request=lambda calls: self.messages.put(("progress", len(rows), total, calls, budget)),
                          pause=self.pause)
            for url in selected:
                if self.stop.is_set() or crawl.calls >= crawl.budget:
                    break
                self.messages.put(("progress", len(rows), total, crawl.calls, budget))
                rows.append(crawl.audit(url))
                self.messages.put(("progress", len(rows), total, crawl.calls, budget))
            outcome = _scan_outcome(rows, total, self.stop.is_set(), budget_limited=crawl.budget_limited)
            return "rows", rows, total, crawl.calls, outcome
        self.run(job, total=len(selected))

    def example(self):
        if self.app.busy:
            return
        self.reset(self.app.active_profile())
        self.sample = True
        rows, _, calls = demo()
        self.results = {row["url"]: row for row in rows}
        for row in rows:
            self.insert(row["url"], row)
        self.status.set(f"TEMSİLİ · {len(rows)} URL, {calls} temsili istek; canlı ağ yok.")

    def show_progress(self, done, total, calls, budget):
        if self.stop.is_set():
            return
        if getattr(self, "pause", None) is not None and self.pause.is_set():
            self.status.set("Duraklatıldı; aktif istek bittiğinde yeni istek başlatılmayacak.")
            return
        if total is None:
            self.status.set(f"Sitemap keşfi sürüyor… {calls}/{budget} istek (bütçe).")
        else:
            if total > 1:
                self.progress.configure(value=done)
            self.status.set(f"Teknik tarama: {done}/{total} URL işlendi · {calls}/{budget} istek (bütçe).")

    def poll(self):
        try:
            result = self.messages.get_nowait()
        except queue.Empty:
            pass
        else:
            if result[0] == "progress":
                self.show_progress(*result[1:])
                self.after(10, self.poll)
                return
            self.progress.stop()
            self.busy(False)
            if result[0] == "urls":
                _, urls, notes, calls, self.sitemap_evidence = result
                self.progress.configure(mode="determinate", maximum=1,
                                        value=0 if self.stop.is_set() or any("eksik" in n or "okunamadı" in n for n in notes) else 1)
                for url in urls:
                    self.insert(url)
                self.status.set(f"{len(urls)} URL · {calls} istek. " + " | ".join(notes) + self.metric_caption)
            elif result[0] == "rows":
                _, rows, total, calls = result[:4]
                outcome = result[4] if len(result) > 4 else (
                    "cancelled" if self.stop.is_set() else ("complete" if len(rows) == total else "partial"))
                urls = [self.tree.item(i, "values")[0] for i in self.tree.get_children()]
                self.results.update((row["url"], row) for row in rows)
                self.tree.delete(*self.tree.get_children())
                for row in sorted(self.results.values(), key=lambda row: priority(row, self.metrics)):
                    self.insert(row["url"], row)
                for url in urls:
                    if url not in self.results:
                        self.insert(url)
                self.progress.configure(mode="determinate", maximum=max(1, total),
                                        value=len(rows))
                suffix = ("İptal edildi; sonuçlar kısmi." if outcome == "cancelled" else
                          "Kısmi tarama; taranmayanlar bekliyor." if outcome == "partial" else
                          "Tamamlandı.")
                self.status.set(f"{len(rows)}/{total} URL işlendi · {calls} istek. " + suffix + self.metric_caption)
            else:
                self.progress.configure(mode="determinate", maximum=1, value=0)
                self.status.set(result[1])
        self.after(100, self.poll)
