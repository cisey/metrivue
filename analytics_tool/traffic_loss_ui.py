"""A focused, Google-independent traffic loss tab."""
import csv
import queue
import sqlite3
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .config import OUT
from . import csv_scenario, url_privacy
from .appearance import apply_palette, localize
from .content_groups_ui import GroupWindow
from . import report_display as view
from .layout import BusyProgress, ScrollForm, wrapped_label, result_split, set_indeterminate
from .index_inspection_ui import open_inspection
from .page_analysis import latest_history
from .query_mix import verified_page_mix
from .query_analysis import fetch_query_comparison, sample_comparison
from .query_analysis_ui import show_queries
from .traffic_loss import (
    SAMPLE_PREV, SAMPLE_CUR, SAMPLE_DATES, SAMPLE_PROPERTY, SCOPE_NOTICE,
    load_comparison, top_loss, inspect_url, sample_scan, remember_scan,
    technical_text, display_value, google_comparison, default_google_periods, validate_periods,
)


class TrafficLossTab(ttk.Frame):
    def __init__(self, parent, app=None):
        super().__init__(parent, padding=12)
        self.app = app
        self.scan_records = {}
        self._history = {}
        self._sample_scans = {}
        self._scan_texts = {}
        self.loaded_source = None
        self.loaded_notice = ""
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
        self.status = view.LocalizedVar(self, app, value="CSV dosyalarını seçin veya temsili örneği açın.")
        source_bar = ttk.Frame(self)
        source_bar.pack(fill="x", pady=(0, 5))
        self.source = tk.StringVar(value="csv")
        self.source_buttons = []
        for value, label in (("google", "Google'dan getir"), ("csv", "CSV dosyaları")):
            button = ttk.Radiobutton(source_bar, text=label, variable=self.source, value=value,
                                     command=self.switch_source)
            button.pack(side="left", padx=(0, 14))
            self.source_buttons.append(button)
        self.scenario_window = None
        self.scenario_button = ttk.Button(source_bar, text=csv_scenario.title(self.status.language),
                                          command=self.open_scenario, state="disabled")
        self.groups_window = None
        self.groups_current = False
        self.groups_button = ttk.Button(source_bar, text="İçerik grupları", command=self.open_groups, state="disabled")
        self.groups_button.pack(side="left", padx=4)
        self.scenario_button.pack(side="left")
        for var in (*self.paths, *self.dates, self.property, self.confirmed, self.source):
            var.trace_add("write", self.invalidate_groups)
        self.form_visible = tk.BooleanVar(value=True)
        ttk.Checkbutton(source_bar, text="Karşılaştırma ayarları", variable=self.form_visible,
                        command=self.toggle_form).pack(side="right")
        self.viewport = ScrollForm(self)
        self.form = self.viewport.content
        self.step_files = ttk.Label(self.form, text="1. Dosyalar ve mülk")
        self.step_files.pack(anchor="w", pady=(0, 2))
        self.inputs = inputs = ttk.Frame(self.form)
        inputs.pack(fill="x")
        inputs.columnconfigure(1, weight=1)
        ttk.Label(inputs, text="Search Console mülkü").grid(row=0, column=0, sticky="w")
        self.property_entry = ttk.Entry(inputs, textvariable=self.property)
        self.property_entry.grid(row=0, column=1, columnspan=2, sticky="ew", padx=6, pady=3)
        self.csv_widgets = []
        for i, title in enumerate(("Önceki dönem CSV", "Sonraki dönem CSV")):
            row = i + 1
            label = ttk.Label(inputs, text=title)
            entry = ttk.Entry(inputs, textvariable=self.paths[i])
            button = ttk.Button(inputs, text="Dosya seç", command=lambda i=i: self.choose(i))
            label.grid(row=row, column=0, sticky="w")
            entry.grid(row=row, column=1, sticky="ew", padx=6, pady=3)
            button.grid(row=row, column=2, sticky="ew")
            self.csv_widgets.extend((label, entry, button))
        self.step_dates = ttk.Label(self.form, text="2. Dönemler")
        self.step_dates.pack(anchor="w", pady=(4, 0))
        date_frame = ttk.Frame(self.form)
        date_frame.pack(fill="x", pady=2)
        for i, label in enumerate(("Önceki başlangıç", "Önceki bitiş", "Sonraki başlangıç", "Sonraki bitiş")):
            ttk.Label(date_frame, text=label).grid(row=i//2, column=(i%2)*2, sticky="w", padx=(0, 4))
            ttk.Entry(date_frame, textvariable=self.dates[i], width=12).grid(row=i//2, column=(i%2)*2+1, sticky="w", padx=(0, 10))
        ttk.Label(self.form, text="Tarih biçimi: YYYY-AA-GG · Eşit uzunluk, çakışma yok.").pack(anchor="w")
        self.confirm_button = ttk.Checkbutton(self.form, text="İki CSV aynı mülk, arama türü ve filtrelerle dışa aktarıldı.",
                        variable=self.confirmed)
        self.step_confirm = ttk.Label(self.form, text="3. Onayla ve karşılaştır")
        self.step_confirm.pack(anchor="w", pady=(3, 0))
        self.confirm_button.pack(anchor="w", pady=4)
        self.actions = actions = ttk.Frame(self)
        actions.pack(fill="x", pady=1)
        self.compare_button = ttk.Button(actions, text="Karşılaştır", style="Primary.TButton", command=self.compare)
        self.compare_button.pack(side="left")
        self.example_button = ttk.Button(actions, text="Temsili örnek", command=self.example)
        self.example_button.pack(side="left", padx=6)
        self.scan_button = ttk.Button(actions, text="Bu URL'yi denetle", state="disabled", command=self.scan)
        self.scan_button.pack(side="left")
        self.index_button = ttk.Button(actions, text="Google dizin durumu", command=self.index, state="disabled")
        self.index_button.pack(side="left", padx=6)
        ttk.Button(actions, text="Bilgi", command=lambda: messagebox.showinfo(
            view.label("Kapsam ve dönem", self.status.language),
            view.label(self.loaded_notice or SCOPE_NOTICE, self.status.language), parent=self)).pack(side="right")
        self.progress = BusyProgress(self, fill="x", after=actions)
        self.viewport.bind_fields()
        wrapped_label(self, textvariable=self.status).pack(fill="x", anchor="w", pady=2)
        table, detail = result_split(self)
        self.result_panel = table.master
        self.tree = ttk.Treeview(table, columns=("url", "prev", "cur", "delta"), show="headings", height=8)
        for key, label, width in (("url", "Tam URL", 650), ("prev", "Önceki tıklama", 145),
                                  ("cur", "Sonraki tıklama", 145), ("delta", "Fark", 125)):
            anchor = "w" if key == "url" else "e"
            self.tree.heading(key, text=label, anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor, stretch=False)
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
        heading = ttk.Frame(detail)
        heading.pack(fill="x")
        ttk.Label(heading, text="Seçili URL — teknik durum ve geçmiş").pack(side="left")
        self.query_button = ttk.Button(heading, text="Arama sorguları", state="disabled", command=self.queries)
        self.query_button.pack(side="right")
        self.privacy_window = None
        self.privacy_button = ttk.Button(heading, text=url_privacy.title(self.status.language),
                                         command=self.open_privacy, state="disabled")
        self.privacy_button.pack(side="right", padx=5)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.detail = tk.Text(detail, height=6, wrap="word", state="disabled", takefocus=True, font=("Segoe UI", 10))
        scrollbar = ttk.Scrollbar(detail, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        # Keep the evidence summary scrollable even in short client areas.
        last_short = None
        def resize(event):
            nonlocal last_short
            short = event.height < 350
            detail_height = 2 if short else 5 if event.width < 1050 else 6
            if int(self.detail.cget("height")) != detail_height:
                self.detail.configure(height=detail_height)
            url_width = max(200, min(650, event.width - 465))
            if self.tree.column("url", "width") != url_width:
                self.tree.column("url", width=url_width)
            if short != last_short:
                last_short = short
                source_bar.pack_configure(pady=0 if short else (0, 5))
                actions.pack_configure(pady=0 if short else 4)
                heading.pack_configure(pady=0 if short else (5, 2))

        self.bind("<Configure>", resize, add="+")
        self._mv_relocalize = self.relocalize
        self.set_detail("Önce iki dönemi karşılaştırın.")
        self.after(100, self.poll)
        self.toggle_form()

    def toggle_form(self):
        if self.form_visible.get():
            self.viewport.pack(fill="both", expand=True)
        else:
            self.viewport.pack_forget()
        panel = getattr(self, "result_panel", None)
        if panel is not None:
            if self.form_visible.get():
                panel.pack_forget()
            elif not panel.winfo_manager():
                panel.pack(fill="both", expand=True)

    def switch_source(self):
        google = self.source.get() == "google"
        if self.busy:
            self.source.set(self.loaded_source or "csv")
            return
        self.clear_results()
        self.form_visible.set(True)
        self.toggle_form()
        self.confirmed.set(False)
        self.property_entry.config(state="readonly" if google or self.profile_name else "normal")
        for widget in self.csv_widgets:
            widget.grid_remove() if google else widget.grid()
        self.step_dates._mv_original_text = "Dönemler" if google else "2. Dönemler"
        self.step_dates.configure(text=view.label(self.step_dates._mv_original_text, self.status.language))
        if google:
            self.step_files.pack_forget()
            self.step_confirm.pack_forget()
            self.confirm_button.pack_forget()
            self.example_button.pack_forget()
            for var, value in zip(self.dates, default_google_periods()):
                var.set(value)
            self.status.set("Seçili site profiliyle iki eşit dönemi Google'dan getirin.")
        else:
            self.step_files.pack(anchor="w", pady=(0, 2), before=self.inputs)
            self.step_confirm.pack(anchor="w", pady=(3, 0))
            self.confirm_button.pack(anchor="w", pady=2)
            self.example_button.pack(side="left", padx=6, before=self.scan_button)
            self.example_button.config(state="disabled" if self.profile_name else "normal")
            self.status.set("İki CSV seçip tarih ve filtreleri onaylayın.")

    def invalidate_groups(self, *_):
        self.groups_current = False
        self.groups_button.configure(state="disabled")
        self.scenario_button.configure(state="disabled")
        self.privacy_button.configure(state="disabled")
        if self.privacy_window and self.privacy_window.winfo_exists():
            self.privacy_window.destroy()
        self.privacy_window = None
        if self.scenario_window and self.scenario_window.winfo_exists():
            self.scenario_window.destroy()
        self.scenario_window = None
        if self.groups_window and self.groups_window.winfo_exists():
            self.groups_window.destroy()
        self.groups_window = None

    def open_privacy(self):
        if not self.app or self.busy or not self.groups_current or not self.rows:
            return
        if self.privacy_window and self.privacy_window.winfo_exists():
            self.privacy_window.lift()
            return
        counts = url_privacy.count(row[0] for row in self.rows)
        sample = self.sample
        win = self.privacy_window = tk.Toplevel(self.app)
        win.transient(self.app)
        win.geometry(f"{min(550, win.winfo_screenwidth()-40)}x{min(480, win.winfo_screenheight()-90)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Button(frame, text="Kapat", command=win.destroy).pack(side="bottom", anchor="e", pady=(6, 0))
        body = tk.Text(frame, wrap="word", font="TkDefaultFont", padx=10, pady=8, spacing3=3, exportselection=False)
        scroll = ttk.Scrollbar(frame, command=body.yview)
        scroll.pack(side="right", fill="y")
        body.configure(yscrollcommand=scroll.set)
        body.pack(fill="both", expand=True)

        def render(language):
            win.title(url_privacy.title(language))
            body.configure(state="normal")
            body.delete("1.0", "end")
            body.insert("end", url_privacy.describe(counts, sample, language))
            body.configure(state="disabled")

        win._mv_relocalize = render
        win.bind("<Escape>", lambda event: win.destroy())
        apply_palette(win, self.app.ui_preferences["theme"])
        localize(win, self.app.ui_preferences["language"])

    def open_scenario(self):
        if (not self.app or self.busy or not self.groups_current or self.loaded_source != "csv"
                or self.source.get() != "csv" or not self.confirmed.get() or not self.loaded_scope):
            return
        if self.scenario_window and self.scenario_window.winfo_exists():
            self.scenario_window.lift()
            return
        prop, dates = self.loaded_scope
        try:
            result = csv_scenario.calculate(self.rows, prop, dates, self.confirmed.get())
        except (TypeError, ValueError, AttributeError, OverflowError):
            result = None
        win = self.scenario_window = tk.Toplevel(self.app)
        win.transient(self.app)
        win.geometry(f"{min(610, win.winfo_screenwidth()-40)}x{min(510, win.winfo_screenheight()-90)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Button(frame, text="Kapat", command=win.destroy).pack(side="bottom", anchor="e", pady=(6, 0))
        body = tk.Text(frame, wrap="word", font="TkDefaultFont", padx=10, pady=8, spacing3=3, exportselection=False)
        scroll = ttk.Scrollbar(frame, command=body.yview)
        scroll.pack(side="right", fill="y")
        body.configure(yscrollcommand=scroll.set)
        body.pack(fill="both", expand=True)

        def render(language):
            win.title(csv_scenario.title(language))
            if result is None:
                text = ("Empty period or invalid CSV evidence." if language == "en"
                        else "Boş dönem veya geçersiz CSV kanıtı.")
            else:
                text = csv_scenario.describe(result, dates, self.sample, language)
            body.configure(state="normal")
            body.delete("1.0", "end")
            body.insert("end", text)
            body.configure(state="disabled")

        win._mv_relocalize = render
        win.bind("<Escape>", lambda event: win.destroy())
        apply_palette(win, self.app.ui_preferences["theme"])
        localize(win, self.app.ui_preferences["language"])

    def open_groups(self):
        if not self.groups_current or self.busy or not self.app:
            return
        if not self.groups_window or not self.groups_window.winfo_exists():
            self.groups_window = GroupWindow(self)
        self.groups_window.deiconify()
        self.groups_window.lift()
        self.groups_window.rules.focus_set()

    def clear_results(self):
        self.invalidate_groups()
        self.tree.delete(*self.tree.get_children())
        self.first = None
        self.loaded_scope = None
        self.loaded_source = None
        self.loaded_notice = ""
        self.rows = []
        self.sample = False
        self._history.clear()
        self._sample_scans.clear()
        self.scan_button.config(state="disabled")
        self.index_button.config(state="disabled")
        self.query_button.config(state="disabled")
        self.set_detail("Teknik denetim henüz yapılmadı.")

    def choose(self, i):
        path = filedialog.askopenfilename(parent=self, filetypes=[("CSV", "*.csv"), (view.label("Tüm dosyalar", self.status.language), "*")])
        if path:
            self.paths[i].set(path)
            self.confirmed.set(False)

    def relocalize(self, language):
        self.status.relocalize(language)
        self.privacy_button.configure(text=url_privacy.title(language))
        self.scenario_button.configure(text=csv_scenario.title(language))
        for item, row in zip(self.tree.get_children(), self.rows):
            self.tree.item(item, values=self.display_row(row))
        self.set_detail(getattr(self, "_detail_raw", ""), getattr(self, "_detail_record", None))

    def display_row(self, row):
        return (row[0], *(view.label(display_value(value), self.status.language) for value in row[1:]))

    def set_detail(self, text, record=None):
        from .traffic_loss import evidence_summary
        self._detail_raw, self._detail_record = text, record
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        if record is not None:
            self.detail.insert("end", evidence_summary(record, self.status.language, self.sample) + "\n\n")
        self.detail.insert("end", view.technical_detail(text, self.status.language, self.sample))
        self.detail.config(state="disabled")

    def set_profile(self, profile):
        self.scan_records.clear()
        self._scan_texts.clear()
        self.profile_name = profile["name"] if profile else None
        for var in (*self.paths, *self.dates):
            var.set("")
        self.property_entry.config(state="normal")
        self.property.set(profile["sc"] if profile else "")
        if profile:
            self.property_entry.config(state="readonly")
        self.confirmed.set(False)
        self.clear_results()
        self.example_button.config(state="disabled" if profile else "normal")
        self.status.set(f"Seçili site: {self.profile_name}. CSV dosyalarını seçin." if profile
                        else "CSV dosyalarını seçin veya temsili örneği açın.")
        self.set_detail("Teknik denetim henüz yapılmadı.")
        self.source.set("google" if profile and self.app and self.app.connected and profile["sc"] else "csv")
        self.switch_source()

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
        if self.busy or (self.app and self.app.busy):
            return
        if self.source.get() == "google":
            self.compare_google()
            return
        self.clear_results()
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
            self.loaded_source = "csv"
            self.loaded_notice = SCOPE_NOTICE
        except (OSError, ValueError, csv.Error) as exc:
            self.form_visible.set(True)
            self.toggle_form()
            self.status.set("Karşılaştırılamadı: " + str(exc))
            return
        self.render_results()

    def render_results(self):
        self.form_visible.set(False)
        self.toggle_form()
        self._history.clear()
        self._sample_scans.clear()
        if not self.sample and self.app and self.app.active_profile():
            try:
                history = latest_history(Path(OUT) / "traffic_pilot.sqlite3", self.app.active_profile())
                urls = {r[0] for r in self.rows}
                self._history = {url: rec for url, rec in history.items() if url in urls}
            except (OSError, ValueError, sqlite3.Error):
                self._history = {}
        first_item = None
        for row in self.rows:
            delta = row[3]
            tag = "unknown" if delta is None else "loss" if delta < 0 else ""
            item = self.tree.insert("", "end", values=self.display_row(row), tags=(tag,))
            if first_item is None and delta is not None and delta < 0:
                first_item = item
        self.first = top_loss(self.rows)
        if self.rows:
            self.scan_button.config(state="normal")
        if self.rows:
            if not self.sample:
                self.index_button.config(state="normal")
            if first_item is None:
                self.tree.selection_set(self.tree.get_children()[0])
        prop, dates = self.loaded_scope
        self.status.set(("TEMSİLİ veri. " if self.sample else "") + f"{prop} · {dates[0]}–{dates[1]} / {dates[2]}–{dates[3]} · "
                        + str(len(self.rows)) + " URL · Eksikler bilinmiyor; kapsam: Bilgi.")
        if self.first:
            self.tree.selection_set(first_item)
            self.tree.see(first_item)
            self.scan_button.config(state="normal")
            if self.sample:
                self.scan()
            else:
                self.show_selected_detail()
        elif self.rows:
            self.show_selected_detail()
        else:
            self.set_detail("Karşılaştırılabilir negatif tıklama farkı bulunmadı.")
        self.update_query_action(loaded=True)

    def compare_google(self):
        profile = self.app.active_profile() if self.app else None
        if not profile or not self.app.connected or profile["sc"] not in self.app.sites.values():
            self.status.set("Önce Google'a bağlanıp Search Console mülkü eşlenmiş site profili seçin.")
            return
        prop = profile["sc"]
        dates = tuple(var.get().strip() for var in self.dates)
        self.clear_results()
        try:
            from .formatting import sc_safe_range
            p0, p1, c0, c1 = validate_periods(*dates)
            sc_safe_range("Özel aralık", p0, p1)
            sc_safe_range("Özel aralık", c0, c1)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.busy = True
        self.app._set_busy(True)
        self.compare_button.config(state="disabled")
        set_indeterminate(self.progress, True)
        for button in self.source_buttons:
            button.config(state="disabled")
        self.status.set("Google: iki dönem alınıyor…")
        def worker():
            try:
                rows, notice = google_comparison(self.app.client, prop, dates)
                self.results.put(("google", rows, notice, prop, dates))
            except Exception as exc:
                # Do not show request URLs or credential contents.
                if isinstance(exc, ValueError):
                    message = "Tarih, mülk veya Google satırları geçersiz; tarihleri ve site seçimini kontrol edin."
                else:
                    code = getattr(getattr(exc, "resp", None), "status", None)
                    message = f"Google raporu alınamadı (HTTP {code})." if code else "Google raporu alınamadı."
                self.results.put(("google_error", message))
        threading.Thread(target=worker, daemon=True).start()

    def on_select(self, event=None):
        self.update_query_action()
        self.show_selected_detail()

    def show_selected_detail(self):
        if self.busy:
            return
        selection = self.tree.selection()
        if not selection:
            return
        values = self.tree.item(selection[0], "values")
        if not values:
            return
        url = values[0]
        if self.sample:
            record = self._sample_scans.get(url)
            if record:
                self.set_detail(technical_text(record, record.get("previous"), sample=True), record)
                return
        else:
            record = self.scan_records.get(url) or self._history.get(url)
            if record:
                text = self._scan_texts.get(url) or technical_text(record, record.get("previous"), sample=False)
                self.set_detail(text, record)
                return
        delta = display_value(next((row[3] for row in self.rows if row[0] == url), None))
        self.set_detail(
            f"Seçili URL: {url} (fark: {delta} tıklama)\n"
            "Bu URL için yerel teknik tarama kaydı yok. Hızlı URL kontrolü ile denetleyebilirsiniz."
        )

    def update_query_action(self, event=None, *, loaded=False):
        if loaded:
            # Form inputs may have changed while a Google worker was running.
            current = (self.property.get().strip(), tuple(d.get().strip() for d in self.dates))
            self.groups_current = self.loaded_scope == current and self.loaded_source == self.source.get()
        self.groups_button.configure(state="normal" if self.app and self.groups_current and not self.busy else "disabled")
        ready = self.app and self.groups_current and self.rows and not self.busy
        self.privacy_button.configure(state="normal" if ready else "disabled")
        available = self.app and self.groups_current and self.loaded_source == "csv" and not self.busy
        self.scenario_button.configure(state="normal" if available else "disabled")
        enabled = self.app and self.tree.selection() and self.loaded_scope and not self.busy and (
            self.sample or self.loaded_source == "google")
        self.query_button.config(state="normal" if enabled else "disabled")

    def remember_mix(self, url, dates, rows, counts):
        if not hasattr(self.rows, "seo_pairs"):
            return
        self.rows.seo_mix = None
        if (not self.sample and self.loaded_source == "google" and self.loaded_scope
                and self.loaded_scope == self.rows.diagnosis_scope and tuple(dates) == self.loaded_scope[1]):
            pair = self.rows.seo_pairs.get(url)
            mix = verified_page_mix(rows, self.loaded_scope[0], url, dates, counts, pair)
            if mix is not None:
                # Keep no query strings. The proof belongs only to this page comparison.
                self.rows.seo_mix = (self.loaded_scope, url, pair, mix)

    def queries(self):
        if not self.app or self.busy or self.app.busy or not self.loaded_scope or not self.tree.selection():
            return
        url = self.tree.item(self.tree.selection()[0], "values")[0]
        prop, dates = self.loaded_scope
        if self.sample:
            rows, counts = sample_comparison()
            show_queries(self.app, url, dates, rows, counts, sample=True)
            return
        profile = self.app.active_profile()
        if (self.loaded_source != "google" or not self.app.connected or not profile
                or profile["sc"] != prop or prop not in self.app.sites.values()):
            return
        # A failed or incompatible refresh must not reuse the prior mix.
        if hasattr(self.rows, "seo_pairs"):
            self.rows.seo_mix = None
        self.busy = True
        self.app._set_busy(True)
        set_indeterminate(self.progress, True)
        self.update_query_action()
        for button in (*self.source_buttons, self.compare_button, self.example_button, self.scan_button, self.index_button):
            button.config(state="disabled")
        def worker():
            try:
                rows, counts = fetch_query_comparison(self.app.client, prop, url, dates)
                self.results.put(("queries", url, dates, rows, counts))
            except Exception as exc:
                code = getattr(getattr(exc, "resp", None), "status", None)
                self.results.put(("query_error", code))
        threading.Thread(target=worker, daemon=True).start()

    def index(self):
        selection = self.tree.selection()
        if not self.app or self.busy or self.sample or not selection or not self.loaded_scope:
            return
        url = self.tree.item(selection[0], "values")[0]
        open_inspection(self.app, url, self.loaded_scope[0])

    def scan(self):
        selection = self.tree.selection()
        if self.busy or not selection or (self.app and self.app.busy):
            return
        url = self.tree.item(selection[0], "values")[0]
        if self.sample:
            rec = sample_scan(url)
            self._sample_scans[url] = rec
            self.set_detail(technical_text(rec, sample=True), rec)
            return
        self.busy = True
        self.update_query_action()
        if self.app:
            self.app._set_busy(True)
        set_indeterminate(self.progress, True)
        for button in self.source_buttons:
            button.config(state="disabled")
        for button in (self.compare_button, self.example_button, self.scan_button):
            button.config(state="disabled")
        self.set_detail("Teknik denetim çalışıyor: " + url)

        def worker():
            result = inspect_url(url)
            try:
                old = remember_scan(Path(OUT) / "traffic_pilot.sqlite3", result)
                text = technical_text(result, old)
                if old:
                    result["previous"] = old
            except Exception as exc:
                text = technical_text(result) + "\nYerel geçmiş okunamadı/kaydedilemedi: " + str(exc)
            self.results.put(("scan", text, result))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            text = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            set_indeterminate(self.progress, False)
            for button in self.source_buttons:
                button.config(state="normal")
            self.busy = False
            if text[0] in ("queries", "query_error"):
                self.app._set_busy(False)
                self.compare_button.config(state="normal")
                self.scan_button.config(state="normal")
                self.index_button.config(state="normal")
                self.update_query_action()
                if text[0] == "queries":
                    self.remember_mix(*text[1:])
                    show_queries(self.app, *text[1:])
                else:
                    message = self.app.tr("Sorgular alınamadı.")
                    if text[1]:
                        message += f" (HTTP {text[1]})"
                    messagebox.showerror(self.app.tr("Arama sorguları"), message, parent=self)
            elif text[0] in ("google", "google_error"):
                self.app._set_busy(False)
                self.compare_button.config(state="normal")
                if text[0] == "google":
                    _, self.rows, self.loaded_notice, prop, dates = text
                    self.loaded_scope = (prop, dates)
                    self.loaded_source = "google"
                    self.render_results()
                else:
                    self.form_visible.set(True)
                    self.toggle_form()
                    self.status.set("Karşılaştırılamadı: " + text[1])
            else:
                if self.app:
                    self.app._set_busy(False)
                self.scan_records[text[2]["url"]] = text[2]
                self._scan_texts[text[2]["url"]] = text[1]
                self.show_selected_detail()
                for button in (self.compare_button, self.example_button, self.scan_button):
                    button.config(state="normal")
                if self.profile_name:
                    self.example_button.config(state="disabled")
            self.update_query_action()
        self.after(100, self.poll)
