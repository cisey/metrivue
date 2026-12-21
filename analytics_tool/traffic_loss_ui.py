"""A focused, Google-independent traffic loss tab."""
import csv
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog

from .config import OUT
from .traffic_loss import (
    SAMPLE_PREV, SAMPLE_CUR, SAMPLE_DATES, SAMPLE_PROPERTY, SCOPE_NOTICE,
    load_comparison, top_loss, inspect_url, sample_scan, remember_scan,
    technical_text, display_value,
)


class TrafficLossTab(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=12)
        self.rows = []
        self.first = None
        self.loaded_scope = None
        self.sample = False
        self.profile_name = None
        self.busy = False
        self.results = queue.Queue()
        self.paths = [tk.StringVar(value="") for _ in range(2)]
        self.dates = [tk.StringVar(value="") for _ in range(4)]
        self.property = tk.StringVar(value="")
        self.confirmed = tk.BooleanVar(value=False)
        for variable in (*self.paths, *self.dates, self.property):
            variable.trace_add("write", lambda *_: self.confirmed.set(False))
        self.status = tk.StringVar(value="CSV dosyalarını seçin veya temsili örneği açın.")
        ttk.Label(self, text="Trafik kaybını incele", font=("Segoe UI", 17, "bold")).pack(anchor="w")
        ttk.Label(self, text="İki Search Console sayfa dışa aktarımını Google hesabı olmadan karşılaştırın.").pack(anchor="w", pady=(3, 12))
        inputs = ttk.Frame(self)
        inputs.pack(fill="x")
        inputs.columnconfigure(1, weight=1)
        ttk.Label(inputs, text="Ortak mülk (sc-domain:… veya URL öneki)").grid(row=0, column=0, sticky="w")
        self.property_entry = ttk.Entry(inputs, textvariable=self.property)
        self.property_entry.grid(row=0, column=1, columnspan=2, sticky="ew", padx=6, pady=3)
        for i, title in enumerate(("Önceki dönem CSV", "Sonraki dönem CSV")):
            row = i + 1
            ttk.Label(inputs, text=title).grid(row=row, column=0, sticky="w")
            ttk.Entry(inputs, textvariable=self.paths[i]).grid(row=row, column=1, sticky="ew", padx=6, pady=3)
            ttk.Button(inputs, text="Dosya seç", command=lambda i=i: self.choose(i)).grid(row=row, column=2, sticky="ew")
        date_frame = ttk.Frame(self)
        date_frame.pack(fill="x", pady=6)
        for i, label in enumerate(("Önceki başlangıç", "Önceki bitiş", "Sonraki başlangıç", "Sonraki bitiş")):
            ttk.Label(date_frame, text=label).pack(side="left", padx=(0, 3))
            ttk.Entry(date_frame, textvariable=self.dates[i], width=12).pack(side="left", padx=(0, 10))
        ttk.Label(self, text="Tarih biçimi: YYYY-AA-GG · Eşit uzunluk, çakışma yok.").pack(anchor="w")
        ttk.Checkbutton(self, text="İki CSV'nin aynı Search Console mülkü, arama türü ve filtreleriyle dışa aktarıldığını onaylıyorum.",
                        variable=self.confirmed).pack(anchor="w", pady=4)
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=4)
        self.compare_button = ttk.Button(actions, text="Tıklamaları karşılaştır", command=self.compare)
        self.compare_button.pack(side="left")
        self.example_button = ttk.Button(actions, text="Temsili CSV örneğini göster", command=self.example)
        self.example_button.pack(side="left", padx=6)
        self.scan_button = ttk.Button(actions, text="En çok kayıp yaşayan URL'yi denetle", state="disabled", command=self.scan)
        self.scan_button.pack(side="left")
        ttk.Label(self, textvariable=self.status, wraplength=1150).pack(fill="x", anchor="w", pady=(2, 4))
        panel = ttk.Panedwindow(self, orient="vertical")
        panel.pack(fill="both", expand=True)
        table = ttk.Frame(panel)
        detail = ttk.Frame(panel)
        panel.add(table, weight=2)
        panel.add(detail, weight=1)
        self.tree = ttk.Treeview(table, columns=("url", "prev", "cur", "delta"), show="headings", height=8)
        for key, label, width in (("url", "Tam URL", 650), ("prev", "Önceki tıklama", 145),
                                  ("cur", "Sonraki tıklama", 145), ("delta", "Fark", 125)):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, anchor="w" if key == "url" else "e")
        self.tree.tag_configure("loss", foreground="#b42318")
        self.tree.tag_configure("unknown", foreground="#696969")
        vs = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        ttk.Label(detail, text="En çok kayıp yaşayan URL — teknik durum ve geçmiş").pack(anchor="w", pady=(5, 2))
        self.detail = tk.Text(detail, height=8, wrap="word", state="disabled", font=("Segoe UI", 10))
        scrollbar = ttk.Scrollbar(detail, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.set_detail("Önce CSV'leri karşılaştırın.")
        self.after(100, self.poll)

    def choose(self, i):
        path = filedialog.askopenfilename(parent=self, filetypes=[("CSV", "*.csv"), ("Tüm dosyalar", "*")])
        if path:
            self.paths[i].set(path)
            self.confirmed.set(False)

    def set_detail(self, text):
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", text)
        self.detail.config(state="disabled")

    def set_profile(self, profile):
        self.profile_name = profile["name"] if profile else None
        for var in (*self.paths, *self.dates):
            var.set("")
        self.property_entry.config(state="normal")
        self.property.set(profile["sc"] if profile else "")
        if profile:
            self.property_entry.config(state="readonly")
        self.confirmed.set(False)
        self.rows = []
        self.first = None
        self.loaded_scope = None
        self.sample = False
        self.tree.delete(*self.tree.get_children())
        self.scan_button.config(state="disabled")
        self.example_button.config(state="disabled" if profile else "normal")
        self.status.set(f"Seçili site: {self.profile_name}. CSV dosyalarını seçin." if profile
                        else "CSV dosyalarını seçin veya temsili örneği açın.")
        self.set_detail("Teknik denetim henüz yapılmadı.")

    def example(self):
        if self.busy or self.profile_name:
            return
        for var, path in zip(self.paths, (SAMPLE_PREV, SAMPLE_CUR)):
            var.set(str(path))
        for var, value in zip(self.dates, SAMPLE_DATES):
            var.set(value)
        self.property.set(SAMPLE_PROPERTY)
        self.confirmed.set(True)
        self.compare()

    def compare(self):
        if self.busy:
            return
        self.tree.delete(*self.tree.get_children())
        self.first = None
        self.loaded_scope = None
        self.rows = []
        self.scan_button.config(state="disabled")
        self.set_detail("Teknik denetim henüz yapılmadı.")
        try:
            if self.profile_name and not self.property.get().strip():
                raise ValueError("Önce Siteleri yönet ekranında Search Console mülkünü kaydedin veya manuel seçime geçin.")
            if not self.confirmed.get():
                raise ValueError("İki CSV'nin aynı mülk ve filtrelere ait olduğunu onaylayın.")
            paths = tuple(Path(var.get()).resolve() for var in self.paths)
            sample_paths = (SAMPLE_PREV.resolve(), SAMPLE_CUR.resolve())
            is_sample = any(p in sample_paths for p in paths)
            if is_sample and self.profile_name:
                raise ValueError("Temsili örnek için manuel site seçimine geçin.")
            dates = tuple(var.get().strip() for var in self.dates)
            prop = self.property.get().strip()
            if is_sample and (paths != sample_paths or dates != SAMPLE_DATES or prop != SAMPLE_PROPERTY):
                raise ValueError("Temsili ve gerçek verileri karıştırmayın; örnek düğmesini kullanın.")
            self.rows = load_comparison(*paths, prop, dates)
            self.sample = is_sample
            self.loaded_scope = (prop, dates)
        except (OSError, ValueError, csv.Error) as exc:
            self.status.set("Karşılaştırılamadı: " + str(exc))
            return
        first_item = None
        for row in self.rows:
            delta = row[3]
            tag = "unknown" if delta is None else "loss" if delta < 0 else ""
            item = self.tree.insert("", "end", values=tuple(display_value(v) for v in row), tags=(tag,))
            if first_item is None and delta is not None and delta < 0:
                first_item = item
        self.first = top_loss(self.rows)
        self.status.set(("TEMSİLİ veri. " if self.sample else "") + str(len(self.rows)) + " URL. " + SCOPE_NOTICE)
        if self.first:
            self.tree.selection_set(first_item)
            self.tree.see(first_item)
            self.scan_button.config(state="normal")
            self.set_detail(f"En büyük bilinen kayıp: {self.first[0]} ({self.first[3]} tıklama).")
            if self.sample:
                self.scan()
        else:
            self.set_detail("Karşılaştırılabilir negatif tıklama farkı bulunmadı.")

    def scan(self):
        if self.busy or not self.first:
            return
        url = self.first[0]
        if self.sample:
            self.set_detail(technical_text(sample_scan(url), sample=True))
            return
        self.busy = True
        for button in (self.compare_button, self.example_button, self.scan_button):
            button.config(state="disabled")
        self.set_detail("Teknik denetim çalışıyor: " + url)

        def worker():
            result = inspect_url(url)
            try:
                old = remember_scan(Path(OUT) / "traffic_pilot.sqlite3", result)
                text = technical_text(result, old)
            except Exception as exc:
                text = technical_text(result) + "\nYerel geçmiş okunamadı/kaydedilemedi: " + str(exc)
            self.results.put(text)
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            text = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.set_detail(text)
            self.busy = False
            for button in (self.compare_button, self.example_button, self.scan_button):
                button.config(state="normal")
            if self.profile_name:
                self.example_button.config(state="disabled")
        self.after(100, self.poll)
