"""Select discovered URLs and inspect findings without blocking Tk."""
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import bulk_seo, language_audit
from .appearance import apply_palette, localize
from .layout import wrapped_label, notice_button, result_split
from .overview_ui import REPORTS
from .technical import Crawl, NOTICE, demo, detail, priority, scoped
from .page_analysis import show_number
from SiteHealth import validate_http_url


class BulkSeoWindow(tk.Toplevel):
    """Non-modal, compact viewer for local Paket 4 bulk SEO audit results."""
    def __init__(self, app, analysis, sample=False, parent=None):
        super().__init__(parent or app)
        self.app = app
        self.analysis = analysis
        self.sample = sample
        self.row_details = {}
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
        self.close_button = ttk.Button(actions, text="Kapat", command=self.destroy)
        self.close_button.pack(side="right")

        prefs = getattr(app, "ui_preferences", {"theme": "light", "language": "tr"})
        self._mv_relocalize = lambda _lang: self.render()
        apply_palette(self, prefs.get("theme", "light"))
        self.render()
        localize(self, prefs.get("language", "tr"))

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
                "", "end", iid=f"lnk_{idx}",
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
        self.status = tk.StringVar(value="Site URL'sini girin ve sitemap'i keşfedin.")
        self.messages = queue.Queue()
        self.stop = threading.Event()
        self.base = None
        self.sample = False
        self.results = {}
        self.sitemap_evidence = None
        self.bulk_window = None
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        self.progress = ttk.Progressbar(self, mode="determinate", maximum=1, value=0)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        ttk.Label(bar, text="Site URL").pack(side="left")
        self.entry = ttk.Entry(bar, textvariable=self.url, width=42)
        self.entry.pack(side="left", padx=4, fill="x", expand=True)
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(0, 4))
        ttk.Label(actions, text="İstek bütçesi").pack(side="left")
        self.budget_entry = ttk.Entry(actions, textvariable=self.budget, width=6)
        self.budget_entry.pack(side="left", padx=4)
        ttk.Label(actions, text="Bekleme (sn)").pack(side="left")
        self.delay_entry = ttk.Entry(actions, textvariable=self.delay, width=5)
        self.delay_entry.pack(side="left", padx=4)
        self.discover_button = ttk.Button(actions, text="URL'leri keşfet", style="Primary.TButton", command=self.discover)
        self.discover_button.pack(side="left", padx=4)
        self.example_button = ttk.Button(actions, text="Temsili örnek", command=self.example)
        self.example_button.pack(side="left")
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=4)
        self.all_button = ttk.Button(actions, text="Tümünü seç", command=lambda: self.tree.selection_set(self.tree.get_children()))
        self.all_button.pack(side="left")
        self.scan_button = ttk.Button(actions, text="Seçili URL'leri denetle", command=self.scan)
        self.scan_button.pack(side="left", padx=5)
        self.cancel_button = ttk.Button(actions, text="İptal", command=self.stop_job, state="disabled")
        self.cancel_button.pack(side="left")
        self.bulk_button = ttk.Button(actions, text="Toplu SEO denetimi", command=self.open_bulk_audit)
        self.bulk_button.pack(side="left", padx=(5, 0))
        notice_button(actions, NOTICE).pack(side="right")
        wrapped_label(self, textvariable=self.status).pack(fill="x", pady=2)
        self.progress.pack(fill="x", pady=(0, 4))
        top, bottom = result_split(self)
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
        self.detail = tk.Text(bottom, height=3, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(bottom, command=self.detail.yview)
        self.detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.after(100, self.poll)

    def reset(self, profile=None):
        if self.bulk_window and self.bulk_window.winfo_exists():
            self.bulk_window.destroy()
        self.bulk_window = None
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
        self.write_detail("")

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
        self.bulk_window = BulkSeoWindow(self.app, analysis, sample=sample, parent=self.winfo_toplevel())

    def clear_metrics(self):
        """Keep technical results but remove in-memory Google values on disconnect."""
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        for item in self.tree.get_children():
            self.tree.set(item, "GSC tıklama", "Bilinmiyor")
            self.tree.set(item, "AdSense geliri", "Bilinmiyor")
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
        if selected:
            row = self.results.get(self.tree.item(selected[0], "values")[0])
            self.write_detail(detail(row, self.app.tr) if row else "Henüz denetlenmedi.")
        else:
            self.write_detail("")

    def options(self):
        budget, delay = int(self.budget.get()), float(self.delay.get())
        if budget < 1 or not 0.5 <= delay <= 60:
            raise ValueError("Pozitif istek bütçesi ve 0,5–60 saniye bekleme girin.")
        return budget, delay

    def busy(self, busy):
        self.app._set_busy(busy)
        for control in (self.entry, self.budget_entry, self.delay_entry, self.discover_button,
                        self.example_button, self.scan_button, self.all_button, self.bulk_button):
            control.config(state="disabled" if busy else "normal")
        self.cancel_button.config(state="normal" if busy else "disabled")

    def stop_job(self):
        self.stop.set()
        self.status.set("İptal isteniyor; devam eden HTTP isteğinin bitmesi bekleniyor.")

    def run(self, job, total=None):
        self.stop = threading.Event()
        self.progress.stop()
        # Discovery has no known total, and a single URL can require many HTTP requests.
        if total is None or total == 1:
            self.progress.configure(mode="indeterminate", maximum=100, value=0)
            self.progress.start(20)
        else:
            self.progress.configure(mode="determinate", maximum=total, value=0)
        self.busy(True)
        def worker():
            try:
                self.messages.put(job())
            except Exception as exc:
                self.messages.put(("error", f"İşlem tamamlanamadı ({type(exc).__name__})."))
        threading.Thread(target=worker, daemon=True).start()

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
        self.tree.insert("", "end", values=(url, row["status"] if row and row["status"] is not None else "—",
                         labels[level], len(row["issues"]) if row else "—",
                         sum(code in (404, 410) for _, code, _ in row["links"]) if row else "—",
                         show_number(hits.get("clicks")), show_number(revenue) + (" " + self.currency if revenue is not None and self.currency else ""),
                         ("TEMSİLİ" if self.sample else row["scanned"]) if row else "—"))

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
        self.status.set("Sitemap keşfi sürüyor...")
        def job():
            crawl = Crawl(base, budget, delay, self.stop,
                          on_request=lambda calls: self.messages.put(("progress", None, None, calls, budget)))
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
            self.tree.set(item, "GSC tıklama", show_number(hits.get("clicks")))
            self.tree.set(item, "AdSense geliri", show_number(revenue) + (" " + self.currency if revenue is not None and self.currency else ""))
        self.status.set("Teknik tarama sürüyor..." + self.metric_caption)
        def job():
            rows = []
            total = len(selected)
            crawl = Crawl(self.base, budget, delay, self.stop,
                          on_request=lambda calls: self.messages.put(("progress", len(rows), total, calls, budget)))
            for url in selected:
                if self.stop.is_set() or crawl.calls >= crawl.budget:
                    break
                self.messages.put(("progress", len(rows), total, crawl.calls, budget))
                rows.append(crawl.audit(url))
                self.messages.put(("progress", len(rows), total, crawl.calls, budget))
            return "rows", rows, total, crawl.calls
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
                _, rows, total, calls = result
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
                suffix = ("İptal edildi; sonuçlar kısmi." if self.stop.is_set() else
                          "Taranmayanlar bekliyor." if len(rows) < total else "İşlem tamamlandı.")
                self.status.set(f"{len(rows)}/{total} URL işlendi · {calls} istek. " + suffix + self.metric_caption)
            else:
                self.progress.configure(mode="determinate", maximum=1, value=0)
                self.status.set(result[1])
        self.after(100, self.poll)
