"""Single screen for source-separated URL reports and technical observations."""
from datetime import date, timedelta
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk

from .config import OUT
from . import report_display as view, report_scope
from .layout import wrapped_label, notice_button, result_split, set_indeterminate
from .index_inspection_ui import open_inspection
from .page_analysis import collect, demo, period, row_values, NOTICE
from .site_profiles import resolve_resources
from .traffic_loss import inspect_url, remember_scan, technical_text

HISTORY = Path(OUT) / "traffic_pilot.sqlite3"


class PageAnalysisTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.busy = False
        self.sample = False
        self.rows = []
        self.currency = None
        self.loaded_caption = None
        self.loaded_period = None
        self.loaded_sc_property = None
        self.loaded_gsc_ok = False
        self._scope_model = None
        self.scope_dialog = None
        self.messages = queue.Queue()
        today = date.today()
        self.start = tk.StringVar(value=(today - timedelta(days=10)).isoformat())
        self.end = tk.StringVar(value=(today - timedelta(days=4)).isoformat())
        self._report_status = None
        self.status = view.LocalizedVar(self, app, value="Site seçin ve Google'a bağlanın veya temsili örneği açın.", formatter=self.display_status)
        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=6)
        ttk.Label(controls, text="Sonraki getirme dönemi").pack(side="left", padx=(0, 6))
        ttk.Entry(controls, textvariable=self.start, width=12).pack(side="left", padx=4)
        ttk.Label(controls, text="–").pack(side="left")
        ttk.Entry(controls, textvariable=self.end, width=12).pack(side="left", padx=4)
        self.load_button = ttk.Button(controls, text="Sayfaları getir", style="Primary.TButton", command=self.load)
        self.load_button.pack(side="left", padx=6)
        self.demo_button = ttk.Button(controls, text="Temsili örnek", command=self.example)
        self.demo_button.pack(side="left", padx=4)
        inspect_controls = ttk.Frame(self)
        inspect_controls.pack(fill="x", pady=(0, 4))
        self.scan_button = ttk.Button(inspect_controls, text="Bu URL'yi denetle", command=self.scan, state="disabled")
        self.scan_button.pack(side="left", padx=4)
        self.index_button = ttk.Button(inspect_controls, text="Google dizin durumu", command=self.index, state="disabled")
        self.index_button.pack(side="left", padx=4)
        self.progress = ttk.Progressbar(self, mode="determinate", value=0)
        self.progress.pack(fill="x", pady=(0, 3))
        notice_button(inspect_controls, NOTICE, tr=lambda text: view.label(text, self.status.language)).pack(side="right")
        self.scope_button = ttk.Button(inspect_controls, text="Kapsam / kalite", command=self.show_scope)
        self.scope_button.pack(side="right", padx=(0, 4))
        wrapped_label(self, textvariable=self.status).pack(fill="x", anchor="w", pady=2)
        frame, details = result_split(self)
        cols = ("url", "clicks", "impressions", "ctr", "position", "views", "revenue", "http", "scanned")
        labels = ("Tam URL", "GSC tıklama", "Gösterim", "CTR", "Ort. sıra", "GA4 görüntüleme",
                  "AdSense tahmini gelir", "HTTP", "Tarama (UTC)")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=10)
        for col, label in zip(cols, labels):
            anchor = "w" if col in ("url", "scanned") else "center" if col == "http" else "e"
            self.tree.heading(col, text=label, anchor=anchor)
            self.tree.column(col, width=410 if col == "url" else 190 if col == "scanned" else 130,
                             stretch=False, anchor=anchor)
        vs = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_detail)
        ttk.Label(details, text="Seçili URL'nin teknik kaydı").pack(anchor="w")
        self.detail = tk.Text(details, wrap="word", height=3, state="disabled", takefocus=True)
        scrollbar = ttk.Scrollbar(details, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self._mv_relocalize = self.relocalize
        self.after(100, self.poll)

    def display_status(self, raw, language):
        if self._report_status and raw == self._report_status[0]:
            _, name, start, end, statuses = self._report_status
            prefix = view.label("Gösterilen: ", language) if statuses is not None else ""
            return prefix + view.page_report_status(name, start, end, statuses, language)
        display = view.status_text(raw, language)
        return view.label("Gösterilen: ", language) + display if self.sample and self.rows else display

    def set_report_status(self, raw, name, start, end, statuses=None):
        self._report_status = (raw, name, start, end, statuses)
        self.status.set(raw)

    def relocalize(self, language):
        self.status.relocalize(language)
        for i, row in enumerate(self.rows):
            if self.tree.exists(str(i)):
                self.tree.item(str(i), values=self.display_row(row))
        self.detail_text(getattr(self, "_detail_raw", ""))

    def display_row(self, row):
        values = row_values(row, self.currency)
        return (values[0], *(view.label(value, self.status.language) for value in values[1:]))

    def detail_text(self, text):
        self._detail_raw = text
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", view.technical_detail(text, self.status.language, self.sample))
        self.detail.config(state="disabled")

    def reset(self):
        self.rows = []
        self.sample = False
        self.currency = None
        self.loaded_caption = None
        self.loaded_period = None
        self.loaded_sc_property = None
        self.loaded_gsc_ok = False
        self._scope_model = None
        self._report_status = None
        self.tree.delete(*self.tree.get_children())
        self.scan_button.config(state="disabled")
        self.index_button.config(state="disabled")
        self.detail_text("")
        self.status.set("Site değişti. Yeni sayfa raporunu getirin veya temsili örneği açın.")

    def set_busy(self, busy):
        self.busy = busy
        self.app._set_busy(busy)
        set_indeterminate(self.progress, busy)
        for button in (self.load_button, self.demo_button):
            button.config(state="disabled" if busy else "normal")
        for button in (self.scan_button, self.index_button):
            button.config(state="disabled" if busy or self.sample or not self.tree.selection() else "normal")

    def render(self, selected=None):
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), values=self.display_row(row))
        if self.rows:
            self.tree.selection_set(str(selected if selected is not None else 0))
            self.show_detail()
        else:
            self.detail_text("")
            self.scan_button.config(state="disabled")
            self.index_button.config(state="disabled")

    def show_scope(self):
        if self._scope_model is None:
            return None
        self.scope_dialog = report_scope.open_scope_dialog(
            self.app, self._scope_model, parent=self)
        return self.scope_dialog

    def example(self):
        if self.app.busy or self.busy:
            return
        self.rows, statuses, self.currency = demo()
        self.sample = True
        self._scope_model = report_scope.page_model(
            statuses, ("2026-11-08", "2026-11-14"), currency=self.currency,
            sample=True, profile=None, rows=self.rows)
        self.status.set("TEMSİLİ · 2026-11-08 – 2026-11-14 · Google ve canlı tarama yok.")
        self.render()

    def load(self):
        if self.app.busy or self.busy:
            return
        profile = self.app.active_profile()
        if not profile or not self.app.connected:
            self.status.set("Önce bir site profili seçin ve üst çubuktan Google'a bağlanın.")
            return
        try:
            start, end = period(self.start.get(), self.end.get())
        except ValueError as exc:
            self.status.set(str(exc))
            return
        profile = dict(profile)
        access = resolve_resources(profile, self.app.props, self.app.sites, self.app.accts, self.app.ad_sites)
        self.reset()
        self.set_busy(True)
        heading = f"{profile['name']} · {start} – {end} · Tüm GA4 trafiği, GSC web araması."
        self.set_report_status(heading + " Raporlar alınıyor...", profile["name"], str(start), str(end))
        sc_prop = profile["sc"] if access[1] else None
        def worker():
            try:
                rows, statuses, currency = collect(self.app.client, profile, access, start, end, HISTORY)
                gsc_status = statuses.get("GSC", "")
                gsc_ok = bool(sc_prop) and not gsc_status.startswith(
                    ("Eşlenmedi", "Google kaynağı erişilemiyor", "Alınamadı", "Sorgulanmadı"))
                message = heading + " | " + " | ".join(f"{k}: {v}" for k, v in statuses.items())
                self.messages.put(("data", rows, currency, message, (start.isoformat(), end.isoformat()), sc_prop, gsc_ok,
                                   (profile["name"], str(start), str(end), dict(statuses), profile)))
            except Exception as exc:
                self.messages.put(("error", f"Rapor alınamadı ({type(exc).__name__})."))
        threading.Thread(target=worker, daemon=True).start()

    def show_detail(self, event=None):
        selected = self.tree.selection()
        if not selected:
            return
        row = self.rows[int(selected[0])]
        for button in (self.scan_button, self.index_button):
            button.config(state="disabled" if self.sample or self.busy else "normal")
        if row["scan"]:
            self.detail_text(technical_text(row["scan"], row["scan"].get("previous"), sample=self.sample))
        else:
            self.detail_text("Bu URL için teknik tarama kaydı yok. " + ("Temsili veri." if self.sample else "İsterseniz denetleyin."))

    def index(self):
        selected = self.tree.selection()
        if selected and not self.sample and not self.busy:
            open_inspection(self.app, self.rows[int(selected[0])]["url"])

    def scan(self):
        if self.sample or self.app.busy or self.busy or not self.tree.selection():
            return
        idx = int(self.tree.selection()[0])
        url = self.rows[idx]["url"]
        self.set_busy(True)
        self.detail_text("Teknik denetim: " + url)
        def worker():
            record = inspect_url(url)
            try:
                previous = remember_scan(HISTORY, record)
                text = technical_text(record, previous)
                if previous:
                    record["previous"] = previous
            except Exception:
                text = technical_text(record) + "\nKayıt geçmişi yerelde saklanamadı."
            self.messages.put(("scan", idx, record, text))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            result = self.messages.get_nowait()
        except queue.Empty:
            pass
        else:
            self.set_busy(False)
            if result[0] == "data":
                _, self.rows, self.currency, status, self.loaded_period, self.loaded_sc_property, self.loaded_gsc_ok, meta = result
                self.loaded_caption = status
                self._scope_model = report_scope.page_model(
                    meta[3], self.loaded_period, currency=self.currency, sample=False,
                    profile=meta[4] if len(meta) > 4 else None, rows=self.rows)
                self.set_report_status(status, *meta[:4])
                self.render()
            elif result[0] == "scan":
                _, idx, record, text = result
                self.rows[idx]["scan"] = record
                self.render(selected=idx)
                self.detail_text(text)
            else:
                self.status.set(result[1])
        self.after(100, self.poll)
