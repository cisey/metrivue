"""Opt-in local scheduler and historical chart, independent of Google login."""
from decimal import Decimal
from pathlib import Path
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import ttk, messagebox, font
import math

from .config import OUT
from .formatting import display_utc
from . import diagnosis, diagnosis_ui, history_signals, report_display as view
from .layout import BusyProgress, ScrollForm, wrapped_label, notice_button, set_indeterminate
from .tracking import History, settings, run_scan, baseline, comparable_changes, technical_points, demo, NOTICE
from .technical import scoped
from .overview_ui import REPORTS

TECH_PREFIX = "Teknik bulgu sayısı · "
SIGNAL_NOTICE = ("Geçmiş grafikleri içinden metrik seçin. Son değeri önceki dört eşit ve ardışık dönemin "
                 "medyanıyla karşılaştırırız. MAD, medyandan mutlak uzaklıkların medyanıdır. Eşik medyanın "
                 "%30’u, MAD’in üç katı ve 10 sayım veya 1 para birimi arasındaki en büyük değerdir. CSV "
                 "kapsamını siz tanımlarsınız. Haftalık performans → Takibe kaydet ile yüklü ve doğrulanmış "
                 "oturum, tıklama ve gelir çiftlerini ekleyebilirsiniz.")


class TrackingTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.db = None
        self.comparison = None
        self.stop = threading.Event()
        self.messages = queue.Queue()
        self.running = False
        self.sample = False
        self.hours = tk.StringVar(value="24")
        self.budget = tk.StringVar(value="100")
        self.delay = tk.StringVar(value="0.5")
        self.filter_label = tk.StringVar()
        self.status = view.LocalizedVar(self, app, value="Site profili seçin.")
        self.alert = view.LocalizedVar(self, app)
        self.series_var = tk.StringVar()
        self.series = {}
        self.series_labels = {}
        self._series_keys = []
        self._change_rows = []
        self.graph_points = []
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=4)
        self.profile_actions = []
        for label, callback in (("Tara ve geçmişe kaydet", self.manual), ("Planı etkinleştir", self.enable),
                                ("Planı durdur", self.disable), ("İptal", self.cancel),
                                ("Temsili örnek", self.example)):
            button = ttk.Button(toolbar, text=label, command=callback,
                                style="Primary.TButton" if callback == self.manual else "TButton")
            button.pack(side="left", padx=(0, 5))
            if callback in (self.manual, self.enable, self.disable):
                self.profile_actions.append(button)
                button.configure(state="disabled")
        options = ttk.Frame(self)
        self.profile_link = ttk.Button(options, text="Siteleri yönet", command=lambda: app.open_profiles())
        self.profile_link.pack(side="left", padx=(0, 5))
        notice_button(toolbar, NOTICE, tr=lambda text: view.label(text, self.status.language)).pack(side="right")
        options.pack(fill="x", pady=2)
        self.settings_visible = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="Takip ayarları", variable=self.settings_visible,
                        command=self.toggle_settings).pack(side="left")
        method = notice_button(options, SIGNAL_NOTICE, tr=app.tr)
        method.configure(text="Sapma yöntemi")
        method.pack(side="right")
        wrapped_label(self, textvariable=self.status).pack(fill="x")
        alert_label = wrapped_label(self, textvariable=self.alert, style="Alert.TLabel")
        self.alert.trace_add("write", lambda *_: alert_label.pack(fill="x", before=self.panel)
                             if self.alert.get() else alert_label.pack_forget())
        self.viewport = ScrollForm(self)
        self.settings_frame = frame = self.viewport.content
        ttk.Label(frame, text="Takip URL'leri (bir satırda bir URL)").pack(anchor="w")
        self.urls = tk.Text(frame, height=3, wrap="none")
        self.urls.pack(fill="x")

        def traverse(event):
            target = self.urls.tk_focusPrev() if event.state & 1 else self.urls.tk_focusNext()
            target.focus_set()
            return "break"

        self.urls.bind("<Tab>", traverse)
        self.urls.bind("<Shift-Tab>", traverse)
        if self.tk.call("tk", "windowingsystem") == "x11":
            self.urls.bind("<ISO_Left_Tab>", traverse)
        ttk.Button(frame, text="Çoklu URL seçimlerini ekle", command=self.add_selected).pack(anchor="w", pady=3)
        controls = ttk.Frame(frame)
        controls.pack(fill="x")
        for label, var, width in (("Aralık (saat)", self.hours, 7), ("İstek bütçesi", self.budget, 7), ("Bekleme (sn)", self.delay, 6)):
            ttk.Label(controls, text=label).pack(side="left")
            ttk.Entry(controls, textvariable=var, width=width).pack(side="left", padx=(4, 12))
        metrics = ttk.Frame(frame)
        metrics.pack(fill="x", pady=4)
        ttk.Label(metrics, text="CSV filtre adı").pack(side="left")
        ttk.Entry(metrics, textvariable=self.filter_label, width=16).pack(side="left", padx=4)
        ttk.Button(metrics, text="Metrik dönemlerini kaydet", command=self.import_metrics).pack(side="left", padx=4)
        self.viewport.bind_fields()
        self.viewport.canvas.configure(height=210)
        self.panel = panel = ttk.Notebook(self)
        panel.pack(fill="both", expand=True)
        self.progress = BusyProgress(self, fill="x", before=panel)
        graph, log = ttk.Frame(panel), ttk.Frame(panel)
        panel.add(graph, text="Geçmiş grafikleri")
        panel.add(log, text="Son değişimler")
        selectors = ttk.Frame(graph)
        selectors.pack(fill="x", pady=4)
        self.compare_button = ttk.Button(selectors, text="Teşhis ve karşılaştırma", state="disabled",
                                         command=self.compare)
        self.compare_button.pack(side="right", padx=(6, 0))
        self.combo = ttk.Combobox(selectors, textvariable=self.series_var, state="readonly")
        self.combo.pack(fill="x", expand=True)
        self.combo.bind("<<ComboboxSelected>>", self.select_series)
        self.signal_text = tk.StringVar(self)
        self.signal_label = wrapped_label(graph, textvariable=self.signal_text)
        self.graph_body = graph_body = ttk.Frame(graph)
        graph_body.pack(fill="both", expand=True)
        self.chart = tk.Canvas(graph_body, background="#fff", width=300, height=110, highlightthickness=0)
        self.chart.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self._chart_size = None
        self._chart_resize_job = None
        self.chart.bind("<Configure>", self.request_chart_resize)
        self.bind("<Destroy>", self._cancel_chart_resize, add="+")
        self.point_table = self.table(graph_body, ("Dönem başlangıcı / tarama UTC", "Dönem bitişi", "Değer", "Kayıt UTC"), (260, 160, 120, 230), side="left")
        self.change_table = self.table(log, ("URL", "Son tarama UTC", "Durum", "Bulgu"), (380, 200, 150, 500))
        self._mv_relocalize = self.relocalize
        self.after(250, self.poll)
        self.after(3000, self.tick)

    def selected_series_key(self):
        index = self.combo.current()
        return self._series_keys[index] if 0 <= index < len(self._series_keys) else ""

    def set_series_labels(self, selected=None):
        self._series_keys = list(self.series)
        labels = []
        for key in self._series_keys:
            kind, source, url, unit = self.series_labels[key]
            if kind == "technical":
                label = ("Technical finding count · " if self.status.language == "en" else TECH_PREFIX) + url
            else:
                if self.status.language == "en":
                    if self.sample and source.endswith(" · TEMSİLİ"):
                        source = source[:-len(" · TEMSİLİ")] + " · SAMPLE"
                    elif source == "GSC API · web · final · sayfa":
                        source = "GSC API · web · final · page"
                    unit = {"tıklama": "clicks", "oturum": "sessions"}.get(unit, unit)
                label = f"{source} · {url} ({unit})"
            while label in labels:
                label += " ·"
            labels.append(label)
        self.combo.configure(values=labels)
        if labels:
            self.combo.current(self._series_keys.index(selected) if selected in self._series_keys else 0)
        else:
            self.series_var.set("")

    def relocalize(self, language):
        key = self.selected_series_key()
        self.status.relocalize(language)
        self.alert.relocalize(language)
        self.set_series_labels(key)
        self.show_signal()
        for item, row in zip(self.change_table.get_children(), self._change_rows):
            self.change_table.item(item, values=self.display_change(row))
        # Keep the existing selected point, chart and all selection IDs intact.
        for item, row in zip(self.point_table.get_children(), self.graph_points):
            self.point_table.item(item, values=self.display_point(row))
        self.draw()

    def display_point(self, point):
        start, end, value, imported = point
        language = self.status.language
        return (display_utc(start, language), display_utc(end, language),
                view.label("Bilinmiyor", language) if value is None else value,
                display_utc(view.label(imported, language) if self.sample else imported, language))

    def display_change(self, row):
        url, scanned, kind, msg = row
        return (url, display_utc(scanned, self.status.language), view.label(kind, self.status.language),
                view.monitor_evidence(msg, self.status.language, self.sample))

    def toggle_settings(self):
        if self.settings_visible.get():
            self.viewport.pack(fill="x", before=self.panel)
        else:
            self.viewport.pack_forget()

    @staticmethod
    def table(parent, cols, widths, side="top"):
        frame = ttk.Frame(parent)
        frame.pack(side=side, fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=3)
        for col, width in zip(cols, widths):
            anchor = "e" if col == "Değer" else "w"
            tree.heading(col, text=col, anchor=anchor)
            tree.column(col, width=width, stretch=False, anchor=anchor)
        vs = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        hs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def database(self):
        if self.db is None:
            self.db = History(Path(OUT) / "tracking.sqlite3")
        return self.db

    def available(self):
        return not (self.running or self.app.busy or self.app.traffic_tab.busy or self.app.set_health_url.is_busy())

    def reset(self, profile=None):
        if self.comparison and self.comparison.winfo_exists():
            self.comparison.destroy()
        self.sample = False
        self.urls.delete("1.0", "end")
        self.filter_label.set("")
        self.hours.set("24")
        self.budget.set("100")
        self.delay.set("0.5")
        self.series = {}
        self.series_labels = {}
        self._series_keys = []
        self._change_rows = []
        self.graph_points = []
        self.combo.config(values=[])
        self.show_signal()
        self.compare_button.configure(state="disabled")
        self.series_var.set("")
        self.change_table.delete(*self.change_table.get_children())
        self.point_table.delete(*self.point_table.get_children())
        self.draw()
        for button in self.profile_actions:
            button.configure(state="normal" if profile else "disabled")
        if profile:
            self.profile_link.pack_forget()
        elif not self.profile_link.winfo_manager():
            self.profile_link.pack(side="left", padx=(0, 5))
        self.status.set("Site profili seçin.")
        if not profile:
            return
        self.urls.insert("1.0", profile["url"])
        try:
            plan = self.database().plan(profile)
            if plan:
                cfg = plan["config"]
                self.urls.delete("1.0", "end")
                self.urls.insert("1.0", "\n".join(cfg["urls"]))
                self.hours.set(str(cfg["hours"]))
                self.budget.set(str(cfg["budget"]))
                self.delay.set(str(cfg["delay"]))
            self.plan_status(profile)
            self.refresh(profile)
        except Exception as exc:
            self.status.set("Yerel geçmiş açılamadı: " + type(exc).__name__)

    def plan_status(self, profile):
        plan = self.database().plan(profile)
        self.status.set("Plan etkin · Sonraki çalışma UTC: " + plan["due"] if plan and plan["enabled"]
                        else "Plan kapalı. Şimdi tara veya planı etkinleştir.")

    def config(self, profile):
        return settings(profile, self.urls.get("1.0", "end").splitlines(), int(self.hours.get()),
                        int(self.budget.get()), float(self.delay.get()))

    def add_selected(self, url=None):
        """Stage exact URLs in the editor only. A scan or schedule is a separate action."""
        profile = self.app.active_profile()
        tab = self.app.technical_tab
        if not profile or tab.sample or not self.available():
            return False
        candidates = [url] if url is not None else [tab.tree.item(i, "values")[0] for i in tab.tree.selection()]
        valid = [item for item in dict.fromkeys(candidates) if item and scoped(profile["url"], item) == item]
        if self.sample and valid:
            # Never show a real draft alongside sample charts. Preserve the editor and the saved plan.
            try:
                self.refresh(profile)
                self.plan_status(profile)
            except (OSError, ValueError, sqlite3.Error):
                self.status.set("Yerel geçmiş açılamadı.")
                return False
        draft = self.urls.get("1.0", "end-1c")
        present = {line.strip() for line in draft.splitlines()}
        additions = [item for item in valid if item not in present]
        if additions:
            prefix = "\n" if draft and not draft.endswith("\n") else ""
            self.urls.insert("end", prefix + "\n".join(additions))
        return bool(valid)

    def enable(self):
        profile = self.app.active_profile()
        if not profile or not self.available():
            return
        try:
            cfg = self.config(profile)
            prompt = (f"{len(cfg['urls'])} URLs will be scanned every {cfg['hours']} hours only while the app is open. Enable plan?"
                      if self.status.language == "en" else f"{len(cfg['urls'])} URL her {cfg['hours']} saatte bir, yalnız uygulama açıkken taranacak. Etkinleştirilsin mi?")
            if not messagebox.askyesno(view.label("Yerel takip", self.status.language), prompt, parent=self):
                return
            self.database().set_plan(profile, cfg, True)
            self.plan_status(profile)
        except Exception as exc:
            self.status.set("Plan kaydedilemedi: " + str(exc))

    def disable(self):
        profile = self.app.active_profile()
        if profile:
            try:
                self.database().disable(profile)
                self.plan_status(profile)
            except Exception as exc:
                self.status.set("Plan durdurulamadı: " + type(exc).__name__)

    def manual(self):
        profile = self.app.active_profile()
        if profile and self.available():
            try:
                self.start(profile, self.config(profile))
            except Exception as exc:
                self.status.set("Tarama başlatılamadı: " + str(exc))

    def cancel(self):
        if self.running:
            self.stop.set()
            self.status.set("İptal isteniyor; açık HTTP isteği bekleniyor.")

    def tick(self):
        try:
            # A ttk dropdown's grab can belong to a Tcl-only window.
            if (self.available() and not self.tk.call("grab", "current", self._w)
                    and self.app.profile_store and self.app.profile_store.profiles):
                claimed = self.database().claim(list(self.app.profile_store.profiles.values()))
                if claimed:
                    self.start(*claimed)
        except Exception as exc:
            self.status.set("Yerel plan kontrolü başarısız: " + type(exc).__name__)
        finally:
            self.after(15000, self.tick)

    def start(self, profile, cfg):
        db = self.database()
        self.stop = threading.Event()
        self.running = True
        set_indeterminate(self.progress, True)
        self.app._set_busy(True)
        self.status.set(f"{profile['name']} · Teknik takip taraması sürüyor...")
        def worker():
            try:
                result = run_scan(db, profile, cfg, self.stop)
                self.messages.put((profile, result, None))
            except Exception as exc:
                self.messages.put((profile, None, type(exc).__name__))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            profile, result, error = self.messages.get_nowait()
        except queue.Empty:
            pass
        else:
            self.running = False
            set_indeterminate(self.progress, False)
            self.app._set_busy(False)
            self.alert.set(f"{profile['name']} · Takip: " + (f"{result[0]}/{result[1]} URL · {result[2]} istek · {result[3]['Yeni bulgu']} yeni, {result[3]['Artık gözlenmedi']} artık gözlenmiyor, {result[3]['HTTP değişti']} HTTP değişimi, {result[3]['Bilinmiyor']} bilinmiyor."
                                                           if result else f"Hata: {error}"))
            try:
                active = self.app.active_profile()
                if active:
                    self.refresh(active)
                    self.plan_status(active)
                # In-app notification visible outside tracking tab.
                self.app.tracking_notice.set(f"Takip: {profile['name']} · sonuç hazır" if result else "Takip hatası")
                self.bell()
            except Exception as exc:
                self.status.set("Geçmiş yenilenemedi: " + type(exc).__name__)
        self.after(250, self.poll)

    def import_metrics(self):
        profile = self.app.active_profile()
        if not profile or not self.available():
            return
        tab, pub = self.app.traffic_tab, self.app.publisher_tab
        traffic = None
        if not tab.sample and tab.loaded_scope and tab.profile_name == profile["name"]:
            label = "web · final · sayfa" if tab.loaded_source == "google" else self.filter_label.get().strip()
            if not label:
                self.status.set("CSV için kaynak/arama türü/filtre adı girin; farklı filtreleri ayrı adlandırın.")
                return
            prop, dates = tab.loaded_scope
            traffic = dict(property=prop, dates=dates, rows=tab.rows, filter_label=label, source=tab.loaded_source)
        try:
            count = self.database().import_metrics(profile, traffic, pub.data if not pub.sample else None)
            self.refresh(profile)
            self.status.set(f"{count} bilinen dönem değeri kaydedildi/güncellendi. Temsili ve eksik veriler kaydedilmedi.")
        except Exception as exc:
            self.status.set("Metrikler kaydedilemedi: " + type(exc).__name__)

    def refresh(self, profile):
        db = self.database()
        rows = db.observations(profile)
        metrics = db.series(profile)
        groups = {}
        for row in rows:
            groups.setdefault(row["url"], []).append(row)
        if self.sample and self.comparison and self.comparison.winfo_exists():
            self.comparison.destroy()
        self.sample = False
        self.load_charts(groups, metrics)

    def load_charts(self, groups, metrics):
        previous = self.selected_series_key()
        self.change_table.delete(*self.change_table.get_children())
        self.series = {}
        self.series_labels = {}
        log = []
        for url, rows in groups.items():
            self.series[TECH_PREFIX + url] = [(time, "", value, time) for time, value in technical_points(rows)]
            self.series_labels[TECH_PREFIX + url] = ("technical", "", url, "")
            for i, row in enumerate(rows):
                for kind, msg in comparable_changes(baseline(rows[:i], row), row):
                    log.append((url, row["scanned"], kind, msg))
        self._change_rows = sorted(log, key=lambda item: item[1], reverse=True)[:200]
        for item in self._change_rows:
            self.change_table.insert("", "end", values=self.display_change(item))
        for (source, url, unit), points in metrics.items():
            key = f"{source} · {url} ({unit})"
            while key in self.series:
                key += " ·"
            self.series[key] = points
            self.series_labels[key] = ("metric", source, url, unit)
        self.set_series_labels(previous)
        self.select_series()

    def example(self):
        if not self.available():
            return
        if self.comparison and self.comparison.winfo_exists():
            self.comparison.destroy()
        self.sample = True
        self.settings_visible.set(False)
        self.toggle_settings()
        rows = demo()
        metrics = {("GSC CSV · TEMSİLİ", rows[0]["url"], "tıklama"): [
                    ("2024-10-06", "2024-10-12", Decimal(1150), "2024-11-20T12:00:00+00:00"),
                    ("2024-10-13", "2024-10-19", Decimal(1180), "2024-11-20T12:00:00+00:00"),
                    ("2024-10-20", "2024-10-26", Decimal(1160), "2024-11-20T12:00:00+00:00"),
                    ("2024-10-27", "2024-11-02", Decimal(1170), "2024-11-20T12:00:00+00:00"),
                    ("2024-11-03", "2024-11-09", Decimal(700), "2024-11-20T12:00:00+00:00")],
                   ("AdSense · TEMSİLİ", "pilot.example", "USD"): [
                    ("2024-10-27", "2024-11-02", Decimal(10), "2024-11-20T12:00:00+00:00"),
                    ("2024-11-03", "2024-11-09", Decimal(6), "2024-11-20T12:00:00+00:00")]}
        self.load_charts({rows[0]["url"]: rows}, metrics)
        self.status.set("TEMSİLİ · veri kaydedilmedi, ağ isteği yapılmadı.")

    def select_series(self, event=None):
        key = self.selected_series_key()
        self.compare_button.configure(state="normal" if key.startswith(TECH_PREFIX) else "disabled")
        self.graph_points = self.series.get(key, [])
        self.show_signal()
        self.point_table.delete(*self.point_table.get_children())
        for point in self.graph_points:
            self.point_table.insert("", "end", values=self.display_point(point))
        self.draw()

    def show_signal(self):
        key = self.selected_series_key()
        if not key or self.series_labels[key][0] != "metric":
            self.signal_text.set("")
            self.signal_label.pack_forget()
            return
        tr = self.app.tr
        _, source, _, unit = self.series_labels[key]
        if self.sample and source == "AdSense · TEMSİLİ":
            source = "AdSense"
        result = history_signals.evaluate(source, unit, self.graph_points)
        title = tr("TEMSİLİ") + " · " if self.sample else ""
        title += tr("Son kayıtlı ölçüm" if result.center is not None else "Yerel sapma")
        title += " · " + tr(result.state)
        if result.center is not None:
            change = (result.current - result.center) * 100 / result.center
            title += f"  {change:+.1f}%   ·   {result.start} → {result.end}   ·   "
            title += f"{result.current} {tr(unit) if unit in ('oturum', 'tıklama') else unit}"
            title += f"\n{result.first} → {result.last}   ·   " + tr("4 dönem medyanı") + f" {result.center}"
            title += f"   ·   MAD {result.mad}   ·   " + tr("Mutlak eşik") + f" {result.threshold}"
            floor = 1 if source == "AdSense" else 10
            title += "\n" + tr("Eşik bu üç değerin en büyüğüdür") + f" · {tr('Medyanın %30’u')} · 3 × MAD · {floor}"
            title += "   ·   " + tr("Sinyal nedeni açıklamaz.")
            title += "\n" + tr("Daha yeni eksik dönemler bilinmiyor.")
        if source.startswith("GSC CSV · "):
            title += " " + tr("CSV dışa aktarım zamanı ve filtreleri doğrulanamaz.")
        self.signal_text.set(title)
        self.signal_label.configure(style="Alert.TLabel" if result.state in ("Düşüş sinyali", "Artış sinyali") else "TLabel")
        if not self.signal_label.winfo_manager():
            self.signal_label.pack(fill="x", before=self.graph_body, pady=(0, 4))

    def compare(self):
        tr = self.app.tr
        key = self.selected_series_key()
        if not key.startswith(TECH_PREFIX):
            return
        url = key[len(TECH_PREFIX):]
        title = tr(diagnosis.TITLE)
        sample = self.sample
        if sample:
            rows = demo()
            for row in rows[:2]:
                row.update(chain=[(row["url"], 200)], html_complete=True, x_robots=[])
            rows[0].update(title="", canonical=[], robots=[], h1=["Rehber"])
            rows[1].update(title="Pilot", canonical=[], robots=["robots: noindex"], h1=["Pilot"])
        else:
            profile = self.app.active_profile()
            if not profile or scoped(profile["url"], url) != url:
                return
            try:
                rows = self.database().observations(profile, url)
            except (OSError, ValueError, sqlite3.Error):
                messagebox.showerror(title, tr("Yerel geçmiş açılamadı"), parent=self)
                return
        if self.comparison and self.comparison.winfo_exists():
            self.comparison.destroy()
        self.comparison = diagnosis_ui.show(self, url, rows, sample, REPORTS)

    def request_chart_resize(self, event):
        if self._chart_resize_job is None:
            self._chart_resize_job = self.after_idle(self._draw_resized_chart)

    def _cancel_chart_resize(self, event):
        if event.widget is self and self._chart_resize_job is not None:
            self.after_cancel(self._chart_resize_job)
            self._chart_resize_job = None

    def _draw_resized_chart(self):
        self._chart_resize_job = None
        size = self.chart.winfo_width(), self.chart.winfo_height()
        if self.chart.winfo_ismapped() and size != self._chart_size:
            self.draw()

    def draw(self):
        c = self.chart
        self._chart_size = c.winfo_width(), c.winfo_height()
        c.delete("all")
        p = self.app.palette
        c.configure(background=p["surface"])
        width, height = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        points = self.graph_points[-30:]
        values = [float(p[2]) for p in points if p[2] is not None and math.isfinite(float(p[2]))]
        if not values:
            c.create_text(width / 2, height / 2, text=self.app.tr("Bilinen veri yok"), fill=p["muted"])
            return
        low, high = min(0, min(values)), max(0, max(values))
        if low == high:
            high = low + 1
        # Measure the actual translated caption before positioning the plot.
        # Reserve room for wrapped text and for the top tick/marker radius.
        caption = c.create_text(8, 5, text=self.app.tr("Son 30 gözlem · sıralı, zaman ölçekli değil"),
                                anchor="nw", width=max(1, width-16), font=("Segoe UI", 8),
                                fill=p["muted"], tags=("chart-caption",))
        caption_bottom = c.bbox(caption)[3]
        date_font = font.Font(c, family="Segoe UI", size=8)
        label_width = date_font.measure("0000-00-00") + 8
        left, right = 68, max(70, width - max(24, label_width // 2))
        all_dates_fit = (right - left) / len(points) >= label_width
        top = max(26, caption_bottom + 12)
        bottom = max(top + 1, height - 38)
        for i in range(3):
            val = low + (high-low)*i/2
            y = bottom - (bottom-top)*i/2
            c.create_line(left, y, right, y, fill=p["border"], tags=("chart-grid",))
            c.create_text(left-8, y, text=f"{val:.2f}", anchor="e", fill=p["muted"], tags=("chart-tick",))
        for i, (start, end, value, imported) in enumerate(points):
            x = left + (right-left)*(i+0.5)/len(points)
            if value is not None and math.isfinite(float(value)):
                y = bottom - (float(value)-low)/(high-low)*(bottom-top)
                c.create_oval(x-4, y-4, x+4, y+4, fill=p["accent"], outline="", tags=("chart-point",))
            else:
                c.create_text(x, bottom-6, text="?", fill=p["warn"], tags=("chart-point",))
            if i in (0, len(points)-1) or (len(points) <= 5 and all_dates_fit):
                c.create_text(x, bottom+12, text=start[:10], font=date_font,
                              fill=p["text"], tags=("chart-date",))
