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
        ttk.Label(self, text="Teknik SEO", font=("Segoe UI", 17, "bold")).pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        ttk.Label(bar, text="Site URL").pack(side="left")
        self.entry = ttk.Entry(bar, textvariable=self.url, width=42)
        self.entry.pack(side="left", padx=4)
        ttk.Label(bar, text="İstek bütçesi").pack(side="left")
        self.budget_entry = ttk.Entry(bar, textvariable=self.budget, width=6)
        self.budget_entry.pack(side="left", padx=4)
        ttk.Label(bar, text="Bekleme (sn)").pack(side="left")
        self.delay_entry = ttk.Entry(bar, textvariable=self.delay, width=5)
        self.delay_entry.pack(side="left", padx=4)
        self.discover_button = ttk.Button(bar, text="URL'leri keşfet", command=self.discover)
        self.discover_button.pack(side="left", padx=4)
        self.example_button = ttk.Button(bar, text="Temsili örnek", command=self.example)
        self.example_button.pack(side="left")
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=4)
        self.all_button = ttk.Button(actions, text="Tümünü seç", command=lambda: self.tree.selection_set(self.tree.get_children()))
        self.all_button.pack(side="left")
        self.scan_button = ttk.Button(actions, text="Seçili URL'leri denetle", command=self.scan)
        self.scan_button.pack(side="left", padx=5)
        self.cancel_button = ttk.Button(actions, text="İptal", command=self.stop_job, state="disabled")
        self.cancel_button.pack(side="left")
        ttk.Label(self, text=NOTICE, wraplength=1150).pack(fill="x", pady=4)
        ttk.Label(self, textvariable=self.status, wraplength=1150).pack(fill="x", pady=4)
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
        self.tree.delete(*self.tree.get_children())
        self.url.set(profile["url"] if profile else "")
        self.status.set("URL'leri keşfedin veya temsili örneği açın.")
        self.write_detail("")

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

    def run(self, job):
        self.stop = threading.Event()
        self.busy(True)
        def worker():
            try:
                self.messages.put(job())
            except Exception as exc:
                self.messages.put(("error", f"İşlem tamamlanamadı ({type(exc).__name__})."))
        threading.Thread(target=worker, daemon=True).start()

    def metric_snapshot(self):
        page = self.app.page_tab
        if self.app.active_profile() and not page.sample and page.loaded_caption and page.rows:
            self.metrics = {row["url"]: row for row in page.rows if scoped(self.base, row["url"])}
            self.currency = page.currency
            self.metric_caption = " | Metrik kaynağı: " + page.loaded_caption.split(" | ")[0]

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
            crawl = Crawl(base, budget, delay, self.stop)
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
        selected.sort(key=lambda url: priority({"url": url, "issues": []}, self.metrics))
        if not selected:
            self.status.set("Önce taranacak URL'leri seçin.")
            return
        try:
            budget, delay = self.options()
        except (ValueError, TypeError) as exc:
            self.status.set(str(exc))
            return
        self.status.set("Teknik tarama sürüyor...")
        def job():
            crawl = Crawl(self.base, budget, delay, self.stop)
            rows = []
            for url in selected:
                if self.stop.is_set() or crawl.calls >= crawl.budget:
                    break
                rows.append(crawl.audit(url))
            return "rows", rows, len(selected), crawl.calls
        self.run(job)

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

    def poll(self):
        try:
            result = self.messages.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy(False)
            if result[0] == "urls":
                _, urls, notes, calls = result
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
                self.status.set(f"{len(rows)}/{total} URL işlendi · {calls} istek; taranmayanlar bekliyor. " + self.metric_caption)
            else:
                self.status.set(result[1])
        self.after(100, self.poll)
