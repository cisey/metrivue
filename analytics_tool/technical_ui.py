"""Select discovered URLs and inspect findings without blocking Tk."""
import queue
import threading
import tkinter as tk
from tkinter import ttk

from .technical import Crawl, NOTICE, demo, detail, priority, scoped
from .page_analysis import show_number
from SiteHealth import validate_http_url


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
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        self.progress = ttk.Progressbar(self, mode="determinate", maximum=1, value=0)
        ttk.Label(self, text="Teknik SEO", font=("Segoe UI", 17, "bold")).pack(anchor="w")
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
        notice_label = ttk.Label(self, text=NOTICE, wraplength=750)
        notice_label.pack(fill="x", pady=4)
        status_label = ttk.Label(self, textvariable=self.status, wraplength=750)
        status_label.pack(fill="x", pady=4)
        self.bind("<Configure>", lambda e: [label.configure(wraplength=max(240, e.width - 24))
                  for label in (notice_label, status_label)] if e.widget is self else None)
        self.progress.pack(fill="x", pady=(0, 4))
        pane = ttk.Panedwindow(self, orient="vertical")
        pane.pack(fill="both", expand=True)
        top, bottom = ttk.Frame(pane), ttk.Frame(pane)
        pane.add(top, weight=3)
        pane.add(bottom, weight=2)
        labels = ("URL", "HTTP", "Öncelik", "Bulgu", "Kırık", "GSC tıklama", "AdSense geliri", "Tarama UTC")
        self.tree = ttk.Treeview(top, columns=labels, show="headings", selectmode="extended")
        for name, width in zip(labels, (380, 80, 100, 70, 70, 110, 155, 190)):
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, stretch=False)
        vs = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.rowconfigure(0, weight=1)
        top.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_detail)
        self.detail = tk.Text(bottom, height=8, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(bottom, command=self.detail.yview)
        self.detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.after(100, self.poll)

    def reset(self, profile=None):
        self.base = None
        self.sample = False
        self.results = {}
        self.metrics = {}
        self.currency = None
        self.metric_caption = ""
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=1, value=0)
        self.tree.delete(*self.tree.get_children())
        self.url.set(profile["url"] if profile else "")
        self.status.set("URL'leri keşfedin veya temsili örneği açın.")
        self.write_detail("")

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
            self.write_detail(detail(row) if row else "Henüz denetlenmedi.")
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
                        self.example_button, self.scan_button, self.all_button):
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
            return "urls", urls, notes, crawl.calls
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
                _, urls, notes, calls = result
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
