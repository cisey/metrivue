"""On-demand comparison and local profile annotations."""
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
import queue
import re
import sqlite3
import threading
from types import MappingProxyType
import tkinter as tk
from tkinter import messagebox, ttk

from . import ai_brief, ai_brief_ui, alerts, change_comparison, goals, report_scope, revenue_change, search_change, weekly, weekly_report
from . import history_signals
from .appearance import translate, localize
from .markers import build_markers, format_marker
from .site_profiles import FIELDS
from .tracking import CATEGORIES, identity

PERIOD_ERROR = "Dönemler eşit ve çakışmasız olmalı. Son tarih en geç UTC bugün − 4 gün."


def display(value, suffix="", signed=False):
    if value is None:
        return "—"
    value = Decimal(str(value))
    if not value.is_finite():
        return "—"
    if value.is_zero():
        return "0" + suffix
    if value.copy_abs() < Decimal("0.01"):
        return format(value.normalize(), "+.3g" if signed else ".3g") + suffix
    text = format(value, "+.2f" if signed else ".2f").rstrip("0").rstrip(".")
    return text + suffix


def metric_row(source, label, index, before, after):
    money = source == "AdSense" and index in (0, 4)
    ctr = label == "CTR"

    def measured(report):
        suffix = "%" if ctr else ""
        if money:
            suffix = " " + (report.currency or "?")
            if report.quality == "Uyarılı / doğrulanmadı":
                suffix += " *"
        return display(report.value(index), suffix)

    delta, percent = weekly.difference(before, after, index)
    return (measured(before), measured(after),
            display(delta, " " + after.currency if money else "", True), display(percent, "%", True))


def scope(profile):
    return tuple(profile.get(field) for field in ("url", "ga", "sc", "ad_account", "ad_domain"))


def snapshot_resources(app):
    sites = {account: tuple(domains) for account, domains in app.ad_sites.items()}
    return tuple(MappingProxyType(dict(mapping)) for mapping in (app.props, app.sites, app.accts, sites))


class WeeklyWindow(tk.Toplevel):
    def __init__(self, app, sample=False, parent=None, initial_dates=None, sample_revenue_pair=None):
        super().__init__(parent or app)
        self.app, self.sample, self.tr = app, sample, app.tr
        self.profile = dict(app.active_profile() or {}) if not sample else {}
        self.profile_id = identity(self.profile) if self.profile else None
        self.revision = 0
        self.editing = None
        self.records = {}
        self.last_results = None
        self.last_dates = None
        self.change_results = None
        self.change_results_dates = None
        self._display_results = None
        self._scope_model = None
        self._scope_results = None
        self._scope_dates = None
        self._status_key = ""
        self._alert_status_key = ""
        self._goal_status_key = ""
        self.change_plan = None
        self.afc_window = None
        self.change_options = ()
        self._setting_change_dates = False
        self.event_records = []
        self.rules = dict(alerts.DEFAULT_RULES)
        self.goal_records = {}
        self.goal_results = []
        self.db = None
        self.transient(parent or app)
        self.title(self.tr("Haftalık performans") + " · " +
                   (self.tr("Temsili örnek") if sample else self.profile.get("name", "—")))
        width = min(1020, self.winfo_screenwidth() - 40)
        self.geometry(f"{width}x{min(800, self.winfo_screenheight() - 90)}")
        self.minsize(420, 300)
        from .layout import AdaptiveViewport
        self.viewport = AdaptiveViewport(self, minimum=(740, 760))
        self.viewport.pack(fill="both", expand=True)
        body = ttk.Frame(self.viewport.content, padding=10)
        body.pack(fill="both", expand=True)
        bar = ttk.Frame(body)
        bar.pack(fill="x")
        self.dates = [tk.StringVar(self, value=v) for v in (initial_dates or weekly.defaults())]
        self.entries = []
        for i, var in enumerate(self.dates):
            if i in (0, 2):
                ttk.Label(bar, text=("Önceki" if i == 0 else "Güncel")).pack(side="left")
            entry = ttk.Entry(bar, textvariable=var, width=11, state="readonly" if sample else "normal")
            entry.pack(side="left", padx=3)
            self.entries.append(entry)
            var.trace_add("write", self.changed)
        if sample:
            ttk.Label(bar, text="Temsili örnek").pack(side="right")
        else:
            ttk.Button(bar, text="Temsili örnek", command=self.example).pack(side="right")
            self.fetch = ttk.Button(bar, text="Google’dan getir", command=self.load, style="Primary.TButton")
            self.fetch.pack(side="right", padx=4)
            if not self.profile:
                self.fetch.configure(state="disabled")
                ttk.Button(body, text="Siteleri yönet", command=lambda: app.open_profiles()).pack(anchor="w", pady=3)
        self.status = tk.StringVar(self)
        status = ttk.Label(body, textvariable=self.status, wraplength=width - 50)
        status.pack(fill="x", pady=4)
        self.marker_text = tk.StringVar(self)
        self.marker_label = ttk.Label(body, textvariable=self.marker_text, style="Muted.TLabel",
                                      wraplength=width - 50)
        self.marker_label.pack(fill="x", pady=(0, 2))

        legend = ttk.Frame(body)
        legend.pack(fill="x")

        def resize(event):
            wrap = max(300, event.width - 30)
            status.configure(wraplength=wrap)
            self.marker_label.configure(wraplength=wrap)

        body.bind("<Configure>", resize)
        actions = ttk.Frame(legend)
        actions.pack(side="right")
        self.export_button = ttk.Button(actions, text="Haftalık raporu kaydet", command=self.export_report)
        self.export_button.pack(side="right")
        self.ai_brief_button = ttk.Button(actions, text="Yapay zekâ analiz dosyası", command=self.export_ai_brief)
        self.ai_brief_button.pack(side="right", padx=(0, 5))
        if not sample:
            self.monitor_button = ttk.Button(actions, text="Takibe kaydet", command=self.save_monitor)
            self.monitor_button.pack(side="right", padx=(0, 5))
        legend_text = ttk.Label(legend, text="— bilinmiyor · CTR farkı yüzde puan · kalite önceki / güncel",
                                style="Muted.TLabel")
        legend_text.pack(side="left", fill="x", expand=True, padx=(0, 5))
        legend.bind("<Configure>", lambda e: legend_text.configure(wraplength=max(120, e.width-actions.winfo_reqwidth()-10)))
        tables = ttk.Frame(body)
        tables.pack(fill="both", expand=True)
        tables.columnconfigure(0, weight=1)
        tables.rowconfigure(0, weight=3)
        tables.rowconfigure(1, weight=2)
        self.metrics = self.table(tables, 0, ("Metrik", "Önceki", "Güncel", "Fark", "%"), (236, 135, 135, 130, 88), 10)
        self.bottom_tabs = ttk.Notebook(tables)
        self.bottom_tabs.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        notes_tab = ttk.Frame(self.bottom_tabs, padding=(4, 4))
        alerts_tab = ttk.Frame(self.bottom_tabs, padding=(4, 4))
        goals_tab = ttk.Frame(self.bottom_tabs, padding=(4, 4))
        self.bottom_tabs.add(notes_tab, text="Değişiklik günlüğü")
        self.bottom_tabs.add(alerts_tab, text="Uyarılar ve olay geçmişi")
        self.bottom_tabs.add(goals_tab, text="KPI hedefleri")
        search_tab = ttk.Frame(self.bottom_tabs, padding=4)
        self.bottom_tabs.add(search_tab, text=search_change.LABEL)
        self.search_status = tk.StringVar(self)
        search_note = ttk.Label(search_tab, textvariable=self.search_status, wraplength=width-55, style="Muted.TLabel")
        search_note.pack(fill="x")
        search_tab.bind("<Configure>", lambda e: search_note.configure(wraplength=max(300, e.width-10)))
        search_frame = ttk.Frame(search_tab)
        search_frame.pack(fill="both", expand=True)
        self.search_table = self.app.overview_tab.table(search_frame, ("Metrik", "Önceki", "Güncel", search_change.CONTRIBUTION), (210, 140, 140, 180))
        self.search_table.configure(height=4)
        self._search = search_change.Analysis(search_change.PENDING)
        self._search_dates = None
        self.show_search()
        self.bottom_tabs.bind("<<NotebookTabChanged>>", lambda _: self.show_search(), add="+")
        scope_tab = ttk.Frame(self.bottom_tabs, padding=4)
        self.scope_tab = scope_tab
        self.bottom_tabs.add(scope_tab, text="Kapsam / kalite")
        self.scope_panel = report_scope.ScopePanel(scope_tab, None, tr=self.tr, height=4)
        self.scope_panel.pack(fill="both", expand=True)
        self.show_scope()
        self.revenue_tab = revenue_tab = ttk.Frame(self.bottom_tabs, padding=4)
        self.bottom_tabs.add(revenue_tab, text=revenue_change.LABEL)
        self.revenue_status = tk.StringVar(self)
        revenue_header = ttk.Frame(revenue_tab)
        revenue_header.pack(fill="x")
        self.revenue_note = ttk.Label(revenue_header, textvariable=self.revenue_status,
                                      wraplength=width-55, style="Muted.TLabel")
        if not sample:
            self.afc_button = ttk.Button(revenue_header, text="AdSense for Content (AFC)",
                                         command=self.load_afc)
            self.afc_button.pack(side="right", padx=(4, 0))
        self.revenue_note.pack(side="left", fill="x", expand=True)
        revenue_tab.bind("<Configure>", lambda event:
                         self.revenue_note.configure(wraplength=max(250, event.width -
                             (self.afc_button.winfo_reqwidth() if hasattr(self,"afc_button") else 0) - 20)))
        revenue_frame = ttk.Frame(revenue_tab)
        revenue_frame.pack(fill="both", expand=True)
        revenue_cols = ("Metrik", "Önceki", "Güncel", revenue_change.CONTRIBUTION)
        self.revenue_table = self.app.overview_tab.table(revenue_frame, revenue_cols,
                                                         (210, 140, 140, 180))
        self.revenue_table.configure(height=4)
        for col in revenue_cols:
            self.revenue_table.heading(col, text=col)
        self._revenue = revenue_change.Analysis(revenue_change.PENDING)
        self.show_revenue()


        caption = "Notlar gözlemdir, neden kanıtı değildir."
        ttk.Label(notes_tab, text=caption, style="Muted.TLabel").pack(anchor="w", pady=(0, 3))
        change_bar=ttk.Frame(notes_tab)
        change_bar.pack(fill="x",pady=(0,3))
        self.change_box=ttk.Combobox(change_bar,state="readonly",width=24)
        self.change_box.pack(side="left",fill="x",expand=True,padx=(0,4))
        ttk.Label(change_bar,text="Gün").pack(side="left")
        self.change_days=ttk.Combobox(change_bar,state="readonly",values=change_comparison.DAYS,width=4)
        self.change_days.current(0);self.change_days.pack(side="left",padx=3)
        ttk.Label(change_bar,text="Bekleme").pack(side="left")
        self.change_wait=ttk.Combobox(change_bar,state="readonly",values=change_comparison.BUFFERS,width=3)
        self.change_wait.current(0);self.change_wait.pack(side="left",padx=3)
        self.change_apply=ttk.Button(change_bar,text="Önce / sonra",command=self.apply_change)
        self.change_apply.pack(side="left",padx=3)
        for widget in (self.change_box,self.change_days,self.change_wait):
            widget.bind("<<ComboboxSelected>>",self.change_choice_changed)
        self.change_status=tk.StringVar(self)
        change_label=ttk.Label(notes_tab,textvariable=self.change_status,wraplength=width-55,style="Muted.TLabel")
        change_label.pack(fill="x",pady=(0,2))
        notes_tab.bind("<Configure>",lambda e:change_label.configure(wraplength=max(300,e.width-10)),add="+")
        if not sample and self.profile:
            self.editor(notes_tab)
        notes_frame = ttk.Frame(notes_tab)
        notes_frame.pack(fill="both", expand=True)
        self.notes = self.app.overview_tab.table(notes_frame, ("Dönem", "Tarih", "Kategori", "Not"), (95, 110, 100, 500))
        self.notes.configure(height=3)
        self.notes.column("Not", stretch=True, minwidth=200)
        for col in ("Dönem", "Tarih", "Kategori", "Not"):
            self.notes.heading(col, text=col)

        self.alerts_enabled = tk.BooleanVar(self, value=False)
        self.alert_ga = tk.StringVar(self, value=alerts.format_threshold(alerts.DEFAULT_RULES["ga_sessions"]))
        self.alert_gsc = tk.StringVar(self, value=alerts.format_threshold(alerts.DEFAULT_RULES["gsc_clicks"]))
        self.alert_ads = tk.StringVar(self, value=alerts.format_threshold(alerts.DEFAULT_RULES["adsense_earnings"]))
        self.alert_status = tk.StringVar(self, value="")
        rules_bar = ttk.Frame(alerts_tab)
        rules_bar.pack(fill="x", pady=(0, 3))
        rules_disabled = sample or not self.profile
        self.alerts_check = ttk.Checkbutton(
            rules_bar, text="Yerel eşik uyarıları",
            variable=self.alerts_enabled, state="disabled" if rules_disabled else "normal",
        )
        self.alerts_check.pack(side="left", padx=(0, 8))
        self.alert_entries = []
        for label_text, var in (("GA4 %", self.alert_ga), ("GSC %", self.alert_gsc), ("AdSense %", self.alert_ads)):
            ttk.Label(rules_bar, text=label_text).pack(side="left")
            entry = ttk.Entry(rules_bar, textvariable=var, width=5, state="readonly" if rules_disabled else "normal")
            entry.pack(side="left", padx=(3, 8))
            self.alert_entries.append(entry)
        if not rules_disabled:
            self.save_rules_btn = ttk.Button(
                rules_bar, text="Eşikleri kaydet", command=self.save_alert_rules,
            )
            self.save_rules_btn.pack(side="right")
        ttk.Label(
            alerts_tab,
            text="Yerel değerlendirme; yeni ağ isteği yok. Gözlemler kesin neden kanıtı değildir.",
            style="Muted.TLabel",
        ).pack(anchor="w")
        ttk.Label(alerts_tab, textvariable=self.alert_status).pack(anchor="w", pady=(0, 2))
        events_frame = ttk.Frame(alerts_tab)
        events_frame.pack(fill="both", expand=True)
        event_cols = ("Dönem", "Zaman / Aralık", "Tür", "Kaynak / URL", "Ayrıntı")
        self.events = self.app.overview_tab.table(events_frame, event_cols, (85, 130, 105, 190, 320))
        self.events.configure(height=4)
        self.events.column("Ayrıntı", stretch=True, minwidth=200)
        for col in event_cols:
            self.events.heading(col, text=col)

        ttk.Label(
            goals_tab,
            text="Hedefler yalnız bu profilde tutulur; yeni ağ isteği yapılmaz.",
            style="Muted.TLabel",
        ).pack(anchor="w")
        goal_bar = ttk.Frame(goals_tab)
        goal_bar.pack(fill="x", pady=(2, 2))
        self.goal_labels = [spec[3] for spec in goals.SPECS]
        self.goal_metric = tk.StringVar(self, value=self.tr(self.goal_labels[0]))
        self.goal_direction = tk.StringVar(self, value=goals.SYMBOLS[goals.SPECS[0][5]])
        self.goal_target = tk.StringVar(self)
        self.goal_currency = tk.StringVar(self)
        goal_disabled = sample or not self.profile
        ledger_state = "disabled" if goal_disabled else "readonly"
        ttk.Label(goal_bar, text="Metrik").pack(side="left")
        self.goal_metric_box = ttk.Combobox(
            goal_bar, textvariable=self.goal_metric, state=ledger_state,
            values=[self.tr(label) for label in self.goal_labels], width=18,
        )
        self.goal_metric_box.pack(side="left", padx=(3, 6))
        self.goal_metric_box._mv_relocalize = self.relabel_goal_metrics
        self.goal_direction_box = ttk.Combobox(
            goal_bar, textvariable=self.goal_direction, state=ledger_state,
            values=("≥", "≤"), width=3,
        )
        self.goal_direction_box.pack(side="left", padx=(0, 6))
        self.goal_target_entry = ttk.Entry(
            goal_bar, textvariable=self.goal_target, width=9,
            state="disabled" if goal_disabled else "normal",
        )
        self.goal_target_entry.pack(side="left", padx=(0, 4))
        self.goal_currency_label = ttk.Label(goal_bar, textvariable=self.goal_currency)
        self.goal_currency_label.pack(side="left", padx=(0, 6))
        self.goal_buttons = []
        if not goal_disabled:
            save_btn = ttk.Button(goal_bar, text="Hedefi kaydet", command=self.save_goal)
            save_btn.pack(side="right", padx=(2, 0))
            remove_btn = ttk.Button(goal_bar, text="Hedefi kaldır", command=self.remove_goal)
            remove_btn.pack(side="right", padx=(2, 0))
            self.goal_buttons = [save_btn, remove_btn]
        self.goal_status = tk.StringVar(self)
        ttk.Label(goals_tab, textvariable=self.goal_status, style="Muted.TLabel").pack(anchor="w", pady=(0, 2))
        goal_frame = ttk.Frame(goals_tab)
        goal_frame.pack(fill="both", expand=True)
        goal_cols = ("Metrik", "Yön", "Hedef", "Güncel", "Dönem", "Durum")
        self.goal_table = self.app.overview_tab.table(
            goal_frame, goal_cols, (170, 45, 110, 110, 160, 190),
        )
        self.goal_table.configure(height=4)
        for col in goal_cols:
            self.goal_table.heading(col, text=col)
        if not goal_disabled:
            self.goal_metric_box.bind("<<ComboboxSelected>>", lambda _: self.load_goal_editor())
            self.goal_table.bind("<<TreeviewSelect>>", self.select_goal_row)
        self.goal_metric_box.current(0)

        if sample:
            self.records = {1: (self.dates[2].get(), "Tema", "Demo · A → B")}
            self.event_records = alerts.demo_events(self.dates_text())
            self.render(weekly.demo(self.dates_text(), revenue_pair=sample_revenue_pair), dates=self.dates_text())
        elif self.profile:
            self.set_status(PERIOD_ERROR if app.connected else "Profil seçip Google’a bağlanın.")
            self.notes.bind("<<TreeviewSelect>>", self.select)
            self.reload_notes()
            self.reload_events()
            self.reload_goals()
        else:
            self.set_status("Profil seçin.")
        self.show_notes()
        self.show_events()
        self.show_goals()
        self.show_markers()
        self._mv_relocalize = self.relocalize
        localize(self, getattr(self.app, "ui_preferences", {}).get("language", "en" if self.tr("TEMSİLİ") == "SAMPLE" else "tr"))

    def set_status(self, key):
        self._status_key = key
        self.status.set(self.tr(key))

    def set_alert_status(self, key):
        self._alert_status_key = key
        self.alert_status.set(self.tr(key))

    def set_goal_status(self, key):
        self._goal_status_key = key
        self.goal_status.set(self.tr(key))

    def relocalize(self, language):
        # Repaint cached snapshots only; never evaluate or write alerts here.
        self.title(translate("Haftalık performans", language) + " · " +
                   (translate("Temsili örnek", language) if self.sample else self.profile.get("name", "—")))
        if hasattr(self, "category"):
            index = self.category.current()
            self.category.configure(values=[translate(c, language) for c in CATEGORIES])
            if index >= 0:
                self.category.current(index)
        if self._display_results is not None:
            self.render_metrics(self._display_results, update_status=self._status_key is None)
        if self._status_key is not None:
            self.set_status(self._status_key)
        self.set_alert_status(self._alert_status_key)
        self.set_goal_status(self._goal_status_key)
        self.show_notes()
        self.show_events()
        self.show_goals()
        self.show_markers()
        self.show_revenue()
        self.show_search()
        self.show_scope()
        self.update_actions()

    def show_scope(self, results=None, dates=None):
        if results is not None:
            self._scope_results = results
            self._scope_dates = tuple(dates) if dates is not None else self.dates_text()
        if self._scope_results is not None:
            profile = {} if self.sample else self.profile
            self._scope_model = report_scope.weekly_model(
                profile, self._scope_dates or self.dates_text(), self._scope_results, sample=self.sample)
        elif self._scope_model is None:
            self._scope_model = {"kind": "weekly", "sample": self.sample, "sources": [], "notes": []}
        if hasattr(self, "scope_panel"):
            self.scope_panel.set_model(self._scope_model, tr=self.tr)

    def refresh_change_options(self):
        if not hasattr(self,"change_box"):
            return
        index=self.change_box.current()
        old=self.change_options[index].key if 0<=index<len(self.change_options) else None
        options=change_comparison.event_options(self.records,self.event_records,self.profile,sample=self.sample)
        self.change_options=options
        self.change_box.configure(values=[change_comparison.event_label(x,self.tr) for x in options])
        index=next((i for i,x in enumerate(options) if x.key==old),-1)
        if index>=0:
            self.change_box.current(index)
        elif options:
            self.change_box.current(0)
        else:
            self.change_box.set("")
        self.change_apply.configure(state="normal" if options else "disabled")
        if self.change_plan is not None and self.change_plan.event not in options:
            self.change_plan=None
            self.changed()
        self.show_change_status()

    def show_change_status(self):
        if not hasattr(self,"change_status"): return
        plan=self.change_plan
        if plan is None:
            text=self.tr(change_comparison.PENDING)
        else:
            days=f"{plan.days} "+self.tr("gün")
            gap=f"{plan.buffer} "+self.tr("gün")
            context=change_comparison.event_label(plan.event,self.tr)
            key=change_comparison.INCOMPLETE if not plan.ready() else change_comparison.SAMPLE_READY if self.sample else change_comparison.LOADED if self._display_results is not None else change_comparison.READY
            text=f"{self.tr(change_comparison.LABEL)} · {context} · {days} / {self.tr('Bekleme')}: {gap}\n{self.tr(key)} · {self.tr(change_comparison.NOTICE)}"
            if self.change_results is not None:
                text+=" · "+self.tr("GA4 saat dilimi")+": "+(change_comparison.ga_timezone(self.change_results) or self.tr("Bilinmiyor"))
        self.change_status.set(text)
        self.update_actions()

    def update_actions(self):
        """A ready period alone cannot authorize a fetch or replace a loaded report."""
        plan = self.change_plan
        dates = self.dates_text()
        ready = plan is None or (plan.ready() and plan.dates == dates)
        if self.sample:
            loaded = ready and bool(self._display_results)
        else:
            active = self.app.active_profile()
            connected = bool(active and self.profile and self.app.connected
                             and self.profile_id == identity(active) and scope(active) == scope(self.profile)
                             and not getattr(self.app, "busy", False))
            self.fetch.configure(state="normal" if connected and ready else "disabled")
            # A closed AFC child skips profile sync when its pending reply arrives.
            # Restore the action from current eligibility, independent of that child.
            afc_ready = connected and plan is None and active.get("ad_account") and active.get("ad_domain")
            self.afc_button.configure(state="normal" if afc_ready else "disabled")
            results, period = ((self.change_results, self.change_results_dates) if plan else
                               (self.last_results, self.last_dates))
            loaded = connected and ready and bool(results) and tuple(period or ()) == dates
            self.monitor_button.configure(state="normal" if loaded and not plan and self.db else "disabled")
        for button in (self.export_button, self.ai_brief_button):
            button.configure(state="normal" if loaded else "disabled")

    def change_choice_changed(self,event=None):
        if self.change_plan is not None:
            self.change_plan=None
            self.changed()
        self.show_change_status()

    def apply_change(self):
        if self.app.busy: return
        if not self.sample and not self.sync_profile(): return
        index=self.change_box.current()
        if not 0<=index<len(self.change_options): return
        try:
            plan=change_comparison.window(self.change_options[index],int(self.change_days.get()),int(self.change_wait.get()))
        except (ValueError,TypeError):
            self.change_status.set(self.tr(change_comparison.INVALID));return
        self.change_plan=plan
        self._setting_change_dates=True
        try:
            for var,value in zip(self.dates,plan.dates): var.set(value)
        finally:
            self._setting_change_dates=False
        self.changed()
        if plan.ready() and self.sample:
            self.render(weekly.demo(plan.dates),dates=plan.dates)
        elif not plan.ready():
            self.set_status(change_comparison.INCOMPLETE)
        else:
            self.set_status(change_comparison.READY)
        self.show_change_status()

    def show_search(self):
        page = search_change.selected_page(getattr(self.app, "traffic_tab", None), self.profile, self._search_dates, sample=self.sample)
        url = page[0] if page else ""
        if len(url) > 120:  # The exact URL remains in the Traffic Loss result table.
            url = url[:119] + "…"
        context = self.tr(search_change.PAGE_UNAVAILABLE) if page is None else self.tr(search_change.PAGE_NOTICE) + ": " + url + " · " + " → ".join(page[1:3]) + " (" + page[3] + ")"
        self.search_status.set(self.tr(self._search.status) + " · " + self.tr(search_change.NOTICE) + "\n" + context)
        self.update_rows(self.search_table, [(f"search_{i}", (), values) for i, values in enumerate(search_change.rows(self._search, self.tr))])

    def show_revenue(self):
        self.revenue_status.set(self.tr(self._revenue.status) + " · " + self.tr(revenue_change.NOTICE))
        self.update_rows(self.revenue_table, [(f"revenue_{i}", (), values)
                         for i, values in enumerate(revenue_change.rows(self._revenue, self.tr))])

    def table(self, body, row, headings, widths, height):
        frame = ttk.Frame(body)
        frame.grid(row=row, column=0, sticky="nsew")
        tree = self.app.overview_tab.table(frame, headings, widths)
        tree.configure(height=height)
        for col in headings:
            tree.heading(col, text=col)
        if row == 0:
            for col in headings[1:]:
                tree.column(col, stretch=True, minwidth=85, anchor="e")
                tree.heading(col, anchor="e")
        else:
            tree.column("Not", stretch=True, minwidth=200)
        return tree

    def example(self):
        for child in self.winfo_children():
            if isinstance(child, WeeklyWindow):
                child.deiconify()
                child.lift()
                return
        WeeklyWindow(self.app, sample=True, parent=self)

    def sync_profile(self):
        active = self.app.active_profile() or {}
        self.update_actions()
        if self.profile_id != (identity(active) if active else None):
            self.close_afc()
            return False
        scope_changed = scope(self.profile) != scope(active)
        self.profile = dict(active)
        if scope_changed:
            self.reload_events(sync_rules=False)
            self.reload_goals()
        if scope_changed or not self.app.connected:
            self.changed()
        self.title(self.tr("Haftalık performans") + " · " + active.get("name", "—"))
        return True

    def dates_text(self):
        return tuple(v.get() for v in self.dates)

    def changed(self, *_):
        if self._setting_change_dates: return
        self.close_afc()
        if self.change_plan is not None and self.dates_text()!=self.change_plan.dates:
            self.change_plan=None
        self.revision += 1
        self.last_results = None
        self.last_dates = None
        self.change_results = None
        self.change_results_dates = None
        self._display_results = None
        self._scope_model = None
        self._scope_results = None
        self._scope_dates = None
        self.goal_results = []
        self.metrics.delete(*self.metrics.get_children())
        self._revenue = revenue_change.Analysis(revenue_change.PENDING)
        self.show_revenue()
        self._search = search_change.Analysis(search_change.PENDING)
        self._search_dates = None
        self.show_search()
        self.set_status(PERIOD_ERROR)
        self.set_alert_status("")
        self.show_notes()
        self.show_events()
        self.show_goals()
        self.show_markers()
        self.show_scope()
        self.show_change_status()

    def load(self):
        if self.app.busy or not self.sync_profile():
            return
        if not self.profile or not self.app.connected:
            self.set_status("Profil seçip Google’a bağlanın.")
            return
        dates = self.dates_text()
        if self.change_plan is not None and (dates!=self.change_plan.dates or not self.change_plan.ready()):
            self.set_status(change_comparison.INCOMPLETE);return
        try:
            weekly.periods(dates)
        except ValueError:
            self.set_status(PERIOD_ERROR)
            return
        self.changed()
        self.set_status("Yükleniyor…")
        self.app._set_busy(True)
        for widget in self.entries + [self.fetch, self.afc_button]:
            widget.configure(state="disabled")
        results = queue.Queue()
        client = self.app.client
        revision = self.revision
        profile = MappingProxyType({key: self.profile.get(key) for key in (*FIELDS, "_id")})
        resources = snapshot_resources(self.app)

        def worker():
            try:
                results.put(weekly.collect(client, profile, resources, dates))
            except Exception:
                results.put(None)

        def poll():
            try:
                result = results.get_nowait()
            except queue.Empty:
                self.app.after(100, poll)
                return
            self.app._set_busy(False)
            if not self.winfo_exists():
                return
            for widget in self.entries:
                widget.configure(state="normal")
            self.update_actions()
            if not self.sync_profile() or revision != self.revision:
                return
            if client is not self.app.client or resources != snapshot_resources(self.app):
                self.changed()
                return
            if result is None:
                self.set_status("Sorgu hatası")
            else:
                self.render(result, dates=dates)

        threading.Thread(target=worker, daemon=True).start()
        self.app.after(100, poll)

    def close_afc(self):
        window = self.afc_window
        self.afc_window = None
        if window is not None and window.winfo_exists():
            window.destroy()

    def load_afc(self):
        """Explicit, separate read-only query. Never feeds broad report consumers."""
        if self.sample or self.app.busy or not self.sync_profile():
            return
        if not self.profile or not self.app.connected:
            self.set_status("Profil seçip Google'a bağlanın.")
            return
        dates = self.dates_text()
        if self.change_plan is not None:
            messagebox.showinfo(self.tr("AdSense for Content (AFC)"),
                                self.tr("AFC karşılaştırması için normal haftalık dönemleri seçin."), parent=self)
            return
        try:
            weekly.periods(dates)
        except ValueError:
            self.set_status(PERIOD_ERROR)
            return
        if not self.profile.get("ad_account") or not self.profile.get("ad_domain"):
            messagebox.showinfo(self.tr("AdSense for Content (AFC)"),
                                self.tr("Önce site profiline AdSense sitesi eşleyin."), parent=self)
            return
        self.close_afc()
        client, resources, revision = self.app.client, snapshot_resources(self.app), self.revision
        profile = MappingProxyType({key: self.profile.get(key) for key in (*FIELDS, "_id")})
        window = self.afc_window = AFCWindow(self, profile, dates)
        self.app._set_busy(True)
        for widget in self.entries + [self.fetch, self.afc_button]:
            widget.configure(state="disabled")
        replies = queue.Queue()

        def worker():
            try:
                replies.put(weekly.collect_afc(client, profile, resources, dates))
            except Exception:
                replies.put(None)

        def poll():
            try:
                pair = replies.get_nowait()
            except queue.Empty:
                self.app.after(100, poll)
                return
            self.app._set_busy(False)
            if not self.winfo_exists():
                return
            for widget in self.entries:
                widget.configure(state="normal")
            self.update_actions()
            if (self.afc_window is not window or not window.winfo_exists() or not self.sync_profile()
                    or revision != self.revision or scope(profile) != scope(self.profile)
                    or client is not self.app.client or resources != snapshot_resources(self.app)):
                self.close_afc()
                return
            window.render(pair)

        threading.Thread(target=worker, daemon=True).start()
        self.app.after(100, poll)

    def render_metrics(self, results, update_status=True):
        scopes = {
            "GA4": ("Mülk · tüm trafik · mülk saati", self.profile.get("ga")),
            "GSC": ("Mülk · web/final · Pasifik", self.profile.get("sc")),
            "AdSense": ("Site · hesap saati", " ".join(self.profile.get(k, "") for k in ("ad_account", "ad_domain")).strip()),
        }
        lines = []
        entries = []
        for source, labels in weekly.LABELS.items():
            before, after = results[source]
            scope_text, key = scopes[source]
            quality = self.tr(before.quality) + " / " + self.tr(after.quality)
            if before.currency and after.currency and before.currency != after.currency:
                quality += " · " + self.tr("Para birimi farklı")
            lines.append(f"{source} · {key or '—'} · {self.tr(scope_text)} · {quality}")
            for i, label in enumerate(labels):
                cells = metric_row(source, label, i, before, after)
                entries.append((f"{source}_{i}", (), (source + " · " + self.tr(label), *cells)))
        self.update_rows(self.metrics, entries)
        if update_status:
            self._status_key = None
            self.status.set("\n".join(lines))

    @staticmethod
    def update_rows(tree, rows):
        """Update stable IDs in place, preserving selection, focus and scroll."""
        ids = {item for item, _, _ in rows}
        for item in tree.get_children():
            if item not in ids:
                tree.delete(item)
        for index, (item, tags, values) in enumerate(rows):
            if tree.exists(item):
                tree.item(item, tags=tags, values=values)
                if tree.index(item) != index:
                    tree.move(item, "", index)
            else:
                tree.insert("", index, iid=item, tags=tags, values=values)

    def render(self, results, dates=None):
        if self.change_plan is not None and tuple(dates or ())!=self.change_plan.dates:
            self.changed()
            self.set_status(change_comparison.STALE)
            return
        change_mode=self.change_plan is not None
        if change_mode:
            results=change_comparison.project_results(results,self.profile,dates,sample=self.sample)
        self._display_results = results
        self._search_dates = tuple(dates) if dates is not None else None
        self._search = search_change.evaluate(results.get("GSC"), self.profile, dates, sample=self.sample)
        self.show_search()
        self._revenue = revenue_change.evaluate(results.get("AdSense"), self.profile, dates,
                                                 sample=self.sample)
        self.show_revenue()
        self.render_metrics(results)
        self.show_scope(results, dates or self.dates_text())
        if change_mode:
            # Experiment results never enter normal KPI/alert caches.
            self.change_results=results
            self.change_results_dates=tuple(dates)
            self.last_results=None
            self.last_dates=None
            self.goal_results=[]
        elif self.sample:
            sample_dates = dates or self.dates_text()
            self.goal_results = goals.evaluate(
                goals.sample_profile(), sample_dates, results, goals.sample_goals(),
                today=weekly.utc_day(),
            )
        elif dates is not None:
            self.last_results = results
            self.last_dates = dates
            self.evaluate_loaded_alerts()
            self.evaluate_loaded_goals()
        else:
            self.goal_results = []
        self.show_goals()
        self.show_markers()
        self.show_change_status()

    def save_monitor(self):
        """Persist only an explicit selection of currently loaded normal results."""
        tab = self.app.tracking_tab
        if self.sample or self.app.busy or not self.profile or not self.sync_profile():
            return
        if (self.change_plan is not None or self.last_results is None or not self.last_dates
                or tuple(self.last_dates) != self.dates_text()):
            self.set_status("Önce normal haftalık karşılaştırmayı yükleyin.")
            return
        if not self.db:
            self.set_status("Yerel geçmiş açılamadı")
            return
        try:
            saved = history_signals.save_totals(self.db, self.profile, self.last_results, self.last_dates)
        except (OSError, sqlite3.Error):
            self.set_status("Yerel kayıt başarısız.")
            return
        if not saved:
            self.set_status("Doğrulanmış dönem çifti yok. Geçmiş değişmedi.")
            return
        try:
            was_sample = tab.sample
            tab.refresh(self.profile)
            if was_sample:
                tab.plan_status(self.profile)
        except (OSError, ValueError, sqlite3.Error):
            self.set_status("Kaydedildi. Takip görünümü yenilenemedi.")
            return
        note = self.tr("Kaydedilen kaynaklar") + " · " + ", ".join(saved)
        note += "\n" + self.tr("Yalnız doğrulanmış dönem çiftleri kaydedildi. Takip → Geçmiş grafikleri içinde metrik seçin.")
        messagebox.showinfo(self.tr("Takibe kaydet"), note, parent=self)

    def export_report(self):
        if not self.sample and not self.sync_profile():
            return
        dates = self.dates_text()
        if self.change_plan is not None and not self.change_plan.ready():
            self.set_status(change_comparison.INCOMPLETE);return
        if self.sample:
            profile = {
                "name": "TEMSİLİ", "url": "https://pilot.example/",
                "ga": "TEMSİLİ", "sc": "TEMSİLİ",
                "ad_account": "TEMSİLİ", "ad_domain": "TEMSİLİ",
            }
            results = weekly.demo(dates)
            notes = list(self.records.values())
            events = alerts.demo_events(dates)
        else:
            cached_results,cached_dates=(self.change_results,self.change_results_dates) if self.change_plan else (
                self.last_results,self.last_dates)
            if cached_results is None or cached_dates is None or tuple(cached_dates)!=tuple(dates):
                self.set_status("Önce iki dönemin verisini yükleyin.")
                return
            profile = dict(self.profile)
            results = cached_results
            notes = list(self.records.values())
            events = list(self.event_records)
        try:
            data = weekly_report.build_data(
                profile, dates, results, sample=self.sample, notes=notes, events=events,change=self.change_plan,
            )
        except ValueError:
            self.set_status(PERIOD_ERROR)
            return
        if not messagebox.askyesno(
            self.tr("Yerel rapor"),
            self.tr("Haftalık rapor Markdown ve CSV olarak yerelde kaydedilecek. "
                    "Profil, trafik ve gelir bilgilerini paylaşmadan önce kontrol edin. Devam edilsin mi?"),
            parent=self,
        ):
            return
        try:
            paths = weekly_report.save_report(data, self.tr)
        except OSError as exc:
            messagebox.showerror(self.title(), self.tr("Rapor kaydedilemedi") + ": " + str(exc), parent=self)
            return
        refresh = getattr(getattr(self.app, "overview_tab", None), "refresh_library", None)
        if callable(refresh):
            refresh()
        messagebox.showinfo(self.title(), self.tr("Kaydedildi: ") + " | ".join(path.name for path in paths),
                            parent=self)

    def export_ai_brief(self):
        """Export only the selected, already-loaded report; no provider calls."""
        existing = getattr(self, "ai_brief_preview", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return existing
        if not self.sample and not self.sync_profile():
            return
        dates = self.dates_text()
        if self.change_plan is not None and not self.change_plan.ready():
            self.set_status(change_comparison.INCOMPLETE)
            return
        try:
            weekly.periods(dates)
        except (ValueError, TypeError):
            self.set_status(PERIOD_ERROR)
            return
        if self.sample:
            profile, results = {}, weekly.demo(dates)
            notes, events = list(self.records.values()), alerts.demo_events(dates)
            saved_goals = goals.sample_goals()
        else:
            results, cached_dates = ((self.change_results, self.change_results_dates) if self.change_plan else
                                     (self.last_results, self.last_dates))
            if results is None or cached_dates is None or tuple(cached_dates) != tuple(dates):
                self.set_status("Önce iki dönemin verisini yükleyin.")
                return
            profile, notes, events = dict(self.profile), list(self.records.values()), list(self.event_records)
            saved_goals = dict(self.goal_records)
        sample = self.sample
        change_plan = self.change_plan
        # Fixed report context for the lifetime of this preview. A later
        # parent selection or change-window toggle must not change its data.
        dates = tuple(dates)
        results = {key: tuple(pair) if isinstance(pair, (tuple, list)) else pair
                   for key, pair in results.items()}
        notes = tuple(tuple(note) if isinstance(note, (tuple, list)) else note for note in notes)
        events = tuple(dict(event) if isinstance(event, Mapping) else event for event in events)
        saved_goals = {key: dict(value) if isinstance(value, Mapping) else value
                       for key, value in saved_goals.items()}
        selected_page = search_change.selected_page(getattr(self.app, "traffic_tab", None),
                                                    profile, dates, sample=sample)

        def builder(redact="money", relative_dates=False):
            return ai_brief.build(profile, dates, results, sample=sample,
                                  notes=notes, events=events, change=change_plan,
                                  saved_goals=saved_goals, selected_page=selected_page,
                                  language=getattr(self.app, "ui_preferences", {}).get("language", "tr"),
                                  redact=redact, relative_dates=relative_dates)

        def saved(path):
            refresh = getattr(getattr(self.app, "overview_tab", None), "refresh_library", None)
            if callable(refresh):
                refresh()
            self.set_status("Kaydedildi: " + path.name)

        try:
            initial = builder("money", False)
        except (ValueError, TypeError, ArithmeticError):
            self.set_status(PERIOD_ERROR)
            return
        self.ai_brief_preview = ai_brief_ui.AiBriefPreview(
            self, initial, sample, self.tr, builder=builder, on_saved=saved)
        return self.ai_brief_preview

    def reload_events(self, sync_rules=True):
        if self.sample or not self.db or not self.profile:
            return False
        try:
            self.db.sync_technical_events(self.profile)
            if sync_rules:
                rules = self.db.alert_rules(self.profile)
            event_records = self.db.alert_events(self.profile)
        except (OSError, sqlite3.Error):
            self.event_records = []
            self.set_alert_status("Yerel geçmiş açılamadı.")
            return False
        self.event_records = event_records
        if sync_rules:
            self.rules = rules
            self.alerts_enabled.set(bool(self.rules["enabled"]))
            self.alert_ga.set(alerts.format_threshold(self.rules["ga_sessions"]))
            self.alert_gsc.set(alerts.format_threshold(self.rules["gsc_clicks"]))
            self.alert_ads.set(alerts.format_threshold(self.rules["adsense_earnings"]))
        if self.alert_status.get() == self.tr("Yerel geçmiş açılamadı."):
            self.set_alert_status("")
        return True

    def show_events(self):
        rows = []
        try:
            spans = weekly.periods(self.dates_text())
        except ValueError:
            spans = ()
        for idx, event in enumerate(self.event_records):
            if not self.sample and not alerts.event_matches_profile(self.profile, event):
                continue
            p_start = event.get("period_start") or event["event_time"][:10]
            p_end = event.get("period_end") or p_start
            period = next(
                (self.tr(name) for name, (start, end) in zip(("Önceki", "Güncel"), spans)
                 if (event["kind"] == "Eşik uyarısı" and (p_start, p_end) == (start.isoformat(), end.isoformat()))
                 or (event["kind"] != "Eşik uyarısı" and start.isoformat() <= p_end <= end.isoformat())),
                "—",
            )
            source_col = self.tr(event["source"]) if event["kind"] == "Eşik uyarısı" else event["target"]
            rows.append((f"ev_{idx}", (), (period, event["event_time"], self.tr(event["kind"]),
                                             source_col, self.event_summary(event))))
        self.update_rows(self.events, rows)
        self.show_markers()
        self.refresh_change_options()

    def event_summary(self, event):
        text = event["summary"]
        if self.tr("TEMSİLİ") == "TEMSİLİ":
            return text
        # Threshold summaries are generated numeric comparisons, not user notes.
        if event["kind"] == "Eşik uyarısı":
            if self.sample and text.startswith("TEMSİLİ · "):
                text = "SAMPLE · " + text[len("TEMSİLİ · "):]
            return re.sub(r", eşik ([≥≤]) %([\d.,]+)", r", threshold \1 \2%", text)
        # Preserve arbitrary technical event details; translate bundled example only.
        if self.sample:
            return text.replace("TEMSİLİ · ", "SAMPLE · ", 1).replace(
                "Yeni bulgu: Meta noindex sinyali (önceki:", "New finding: Meta noindex signal (previous:")
        return text

    def evaluate_loaded_alerts(self, keep_status=False):
        if (self.change_plan is not None or self.sample or not self.db or self.last_results is None or self.last_dates is None
                or not self.sync_profile()):
            return
        triggered = alerts.evaluate_weekly_alerts(self.profile, self.last_dates, self.last_results, self.rules)
        try:
            added = self.db.record_alert_events(self.profile, triggered)
        except (OSError, sqlite3.Error):
            self.set_alert_status("Yerel geçmiş açılamadı.")
            return
        if not self.reload_events(sync_rules=False):
            return
        self.show_events()
        if triggered:
            if added:
                self.set_alert_status(f"{added} yeni yerel uyarı kaydedildi.")
            else:
                self.set_alert_status("Uyarılar zaten kayıtlı.")
        elif not keep_status:
            self.set_alert_status("")

    def save_alert_rules(self):
        if self.sample or not self.sync_profile() or not self.db:
            return
        try:
            saved = self.db.save_alert_rules(
                self.profile,
                bool(self.alerts_enabled.get()),
                {
                    "ga_sessions": self.alert_ga.get(),
                    "gsc_clicks": self.alert_gsc.get(),
                    "adsense_earnings": self.alert_ads.get(),
                },
            )
        except ValueError:
            messagebox.showerror(
                self.title(), self.tr("Eşik %0 ile %100 arasında olmalı (boş = kapalı)."), parent=self,
            )
            return
        except (OSError, sqlite3.Error):
            messagebox.showerror(self.title(), self.tr("Yerel geçmiş açılamadı."), parent=self)
            return
        self.rules = dict(saved)
        self.alerts_enabled.set(bool(saved["enabled"]))
        self.alert_ga.set(alerts.format_threshold(saved["ga_sessions"]))
        self.alert_gsc.set(alerts.format_threshold(saved["gsc_clicks"]))
        self.alert_ads.set(alerts.format_threshold(saved["adsense_earnings"]))
        self.set_alert_status("Eşikler kaydedildi." if not self.change_plan else "Eşikler kaydedildi; değişiklik dönemi değerlendirilmez.")
        self.evaluate_loaded_alerts(keep_status=True)

    def editor(self, body):
        bar = ttk.Frame(body)
        bar.pack(side="bottom", fill="x", pady=4)
        self.day = tk.StringVar(self, value=date.today().isoformat())
        self.note = tk.StringVar(self)
        ttk.Entry(bar, textvariable=self.day, width=12).pack(side="left")
        self.category = ttk.Combobox(bar, state="readonly", values=[self.tr(c) for c in CATEGORIES], width=10)
        self.category.current(0)
        self.category.pack(side="left", padx=4)
        ttk.Entry(bar, textvariable=self.note).pack(side="left", fill="x", expand=True)
        for text, command in (("Yeni", self.clear), ("Kaydet", self.save), ("Sil", self.delete)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=2)

    def reload_notes(self):
        try:
            self.db = self.app.tracking_tab.database()
            self.records = {key: fields for key, *fields in self.db.notes(self.profile)}
        except (sqlite3.Error, OSError):
            self.records = {}
            self.db = None
            messagebox.showerror(self.title(), self.tr("Günlük açılamadı."), parent=self)

    def show_notes(self):
        try:
            spans = weekly.periods(self.dates_text())
        except ValueError:
            spans = ()
        for key, (day, category, note) in self.records.items():
            period = next((self.tr(name) for name, (start, end) in zip(("Önceki", "Güncel"), spans)
                           if start.isoformat() <= day <= end.isoformat()), "—")
            values = (period, day, self.tr(category), note)
            if self.notes.exists(str(key)):
                self.notes.item(str(key), values=values)
            else:
                self.notes.insert("", "end", iid=str(key), values=values)
        self.show_markers()
        self.refresh_change_options()

    def selected(self):
        selection = self.notes.selection()
        return int(selection[0]) if selection else None

    def draft(self):
        if not self.profile_id:
            return None
        fields = (self.day.get(), CATEGORIES[self.category.current()], self.note.get())
        key = self.selected()
        if key is None and not fields[2]:
            return None
        if key is not None and fields == tuple(self.records[key]):
            return None
        return key, fields

    def restore_draft(self, draft):
        key, (day, category, note) = draft
        if key in self.records:
            # The queued selection event must not replace the draft with the saved text.
            self.editing = key
            self.notes.selection_set(str(key))
            self.notes.see(str(key))
        self.day.set(day)
        self.category.current(CATEGORIES.index(category))
        self.note.set(note)

    def select(self, _):
        key = self.selected()
        if key == self.editing:
            return
        self.editing = key
        if key is not None:
            day, category, note = self.records[key]
            self.day.set(day)
            self.category.current(CATEGORIES.index(category))
            self.note.set(note)

    def clear(self):
        self.editing = None
        self.notes.selection_remove(*self.notes.selection())
        self.day.set(date.today().isoformat())
        self.category.current(0)
        self.note.set("")

    def delete(self):
        if self.selected() and messagebox.askyesno(self.title(), self.tr("Seçili kayıt silinsin mi?"), parent=self):
            self.save(delete=True)

    def save(self, delete=False):
        if not self.sync_profile() or not self.db:
            return
        try:
            if delete:
                self.db.delete_note(self.profile, self.selected())
            else:
                self.db.save_note(self.profile, self.day.get(), CATEGORIES[self.category.current()],
                                  self.note.get(), self.selected())
        except ValueError:
            error = "Tarih bugün veya öncesi (YYYY-MM-DD), not 1–240 karakter olmalı."
            messagebox.showerror(self.title(), self.tr(error), parent=self)
            return
        except (OSError, sqlite3.Error):
            messagebox.showerror(self.title(), self.tr("Günlük açılamadı."), parent=self)
            return
        self.clear()
        self.notes.delete(*self.notes.get_children())
        self.reload_notes()
        self.show_notes()
        self.show_markers()

    def reload_goals(self):
        if self.sample or not self.db or not self.profile:
            self.goal_records = {}
            return False
        try:
            self.goal_records = self.db.kpi_goals(self.profile)
        except (OSError, sqlite3.Error):
            self.goal_records = {}
            self.set_goal_status("Yerel geçmiş açılamadı.")
            return False
        return True

    def selected_goal_metric(self):
        index = self.goal_metric_box.current()
        return goals.SPECS[index][0] if 0 <= index < len(goals.SPECS) else None

    def relabel_goal_metrics(self, language):
        index = self.goal_metric_box.current()
        values = tuple(translate(label, language) for label in self.goal_labels)
        if tuple(self.goal_metric_box.cget("values")) != values:
            self.goal_metric_box.configure(values=values)
            if index >= 0:
                self.goal_metric_box.current(index)

    def current_adsense_currency(self):
        if self.change_plan is not None: return ""
        pair = (self.last_results or {}).get("AdSense")
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            return ""
        before, after = pair
        if not all(isinstance(total, weekly.Total) for total in (before, after)):
            return ""
        if before.currency != after.currency:
            return ""
        if not isinstance(after.currency, str) or not goals.CURRENCY_RE.fullmatch(after.currency):
            return ""
        return after.currency

    def load_goal_editor(self):
        metric = self.selected_goal_metric()
        if metric is None:
            return
        spec = goals.BY_KEY[metric]
        saved = self.goal_records.get(metric)
        if saved:
            self.goal_direction.set(goals.SYMBOLS[saved["direction"]])
            self.goal_target.set(goals.format_target(saved["target"]))
            self.goal_currency.set(saved.get("currency", "") if spec[4] == "currency" else "")
        else:
            self.goal_direction.set(goals.SYMBOLS[spec[5]])
            self.goal_target.set("")
            self.goal_currency.set("")
        if spec[4] == "currency":
            loaded = self.current_adsense_currency()
            self.goal_currency.set(loaded or self.goal_currency.get() or "?")

    def select_goal_row(self, _=None):
        selection = self.goal_table.selection()
        if not selection:
            return
        metric = selection[0]
        if metric not in goals.BY_KEY:
            return
        index = next(index for index, spec in enumerate(goals.SPECS) if spec[0] == metric)
        self.goal_metric_box.current(index)
        self.load_goal_editor()

    def save_goal(self):
        if self.sample or not self.sync_profile() or not self.db:
            return
        metric = self.selected_goal_metric()
        if metric is None:
            return
        spec = goals.BY_KEY[metric]
        direction = "at_least" if self.goal_direction.get() == "≥" else "at_most"
        currency = ""
        if spec[4] == "currency":
            currency = (self.current_adsense_currency()
                        or self.goal_records.get(metric, {}).get("currency", ""))
        try:
            saved = self.db.save_kpi_goal(
                self.profile, metric, self.goal_target.get(), direction, currency,
            )
        except ValueError as exc:
            messagebox.showerror(self.title(), self.tr(str(exc)), parent=self)
            return
        except (OSError, sqlite3.Error):
            messagebox.showerror(self.title(), self.tr("Yerel geçmiş açılamadı."), parent=self)
            return
        self.reload_goals()
        key="KPI hedefi kaldırıldı." if saved is None else "KPI hedefi kaydedildi."
        if self.change_plan:
            key="KPI hedefi kaldırıldı; değişiklik dönemi değerlendirilmez." if saved is None else "KPI hedefi kaydedildi; değişiklik dönemi değerlendirilmez."
        self.set_goal_status(key)
        if saved is not None:
            self.goal_direction.set(goals.SYMBOLS[saved["direction"]])
            self.goal_target.set(goals.format_target(saved["target"]))
            self.goal_currency.set(saved.get("currency", "") if spec[4] == "currency" else "")
        self.evaluate_loaded_goals()
        self.show_goals()

    def remove_goal(self):
        if self.sample or not self.sync_profile() or not self.db:
            return
        metric = self.selected_goal_metric()
        if metric is None:
            return
        try:
            self.db.save_kpi_goal(self.profile, metric, "", None, "")
        except (ValueError, OSError, sqlite3.Error):
            messagebox.showerror(self.title(), self.tr("Yerel geçmiş açılamadı."), parent=self)
            return
        self.reload_goals()
        self.goal_target.set("")
        self.set_goal_status("KPI hedefi kaldırıldı; değişiklik dönemi değerlendirilmez." if self.change_plan else "KPI hedefi kaldırıldı.")
        self.evaluate_loaded_goals()
        self.show_goals()

    def evaluate_loaded_goals(self):
        if self.change_plan is not None or self.sample or self.last_results is None or self.last_dates is None:
            self.goal_results=[]
            return
        self.goal_results=goals.evaluate(
            self.profile,self.last_dates,self.last_results,self.goal_records,today=weekly.utc_day())

    def show_goals(self):
        display_rows = []
        rows = [] if self.change_plan is not None else self.goal_results
        if rows:
            for row in rows:
                label = self.tr(row["label"])
                status = self.tr(row["status"])
                if self.sample:
                    label = self.tr("TEMSİLİ") + " · " + label
                    status = self.tr("TEMSİLİ") + " · " + status
                tag = "up" if row["reached"] is True else "down" if row["reached"] is False else "unknown"
                display_rows.append((row["metric"], (tag,),
                    (label, goals.SYMBOLS[row["direction"]], row["target_text"],
                     row["value_text"], row["period"], status)))
        elif not self.sample:
            for key, saved in self.goal_records.items():
                spec = goals.BY_KEY[key]
                display_rows.append((key, (),
                    (self.tr(spec[3]), goals.SYMBOLS[saved["direction"]],
                     goals.format_target(saved["target"]) +
                     ((" " + saved["currency"]) if spec[4] == "currency" and saved["currency"] else ""),
                     "—", "—", self.tr("Değişiklik dönemi KPI hedeflerini değerlendirmez." if self.change_plan else "Dönem yüklenince hedef değerlendirilir."))))
        self.update_rows(self.goal_table, display_rows)
        auto_keys = (
            "Temsili hedef örneği; kaydedilmez.",
            "Profil seçin.",
            "Hedefler bu profilde kapalı. Hedef değeri girip kaydedin.",
            "Dönem yüklenince hedef değerlendirilir.",
            "Hedefler yerel olarak değerlendirildi; yeni ağ isteği yok.",
            "Değişiklik dönemi KPI hedeflerini değerlendirmez.",
        )
        auto_texts = set(auto_keys)
        current = self._goal_status_key
        if not self.change_plan and current in (
                "KPI hedefi kaldırıldı; değişiklik dönemi değerlendirilmez.",
                "KPI hedefi kaydedildi; değişiklik dönemi değerlendirilmez."):
            current=""
        if getattr(self, "goal_status", None) and (not current or current in auto_texts):
            if self.change_plan is not None:
                desired = "Değişiklik dönemi KPI hedeflerini değerlendirmez."
            elif self.sample:
                desired = "Temsili hedef örneği; kaydedilmez."
            elif not self.profile:
                desired = "Profil seçin."
            elif not self.goal_records:
                desired = "Hedefler bu profilde kapalı. Hedef değeri girip kaydedin."
            elif self.last_results is None and not self.goal_results:
                desired = "Dönem yüklenince hedef değerlendirilir."
            else:
                desired = "Hedefler yerel olarak değerlendirildi; yeni ağ isteği yok."
            self.set_goal_status(desired)

    def show_markers(self):
        if self.sample:
            records, events = self.records, self.event_records
        elif self.profile:
            records = self.records
            events = [event for event in self.event_records
                      if alerts.event_matches_profile(self.profile, event)]
        else:
            records, events = {}, []
        display_events = [dict(event, summary=self.event_summary(event)) for event in events]
        marker_rows = build_markers(self.dates_text(), records, display_events)
        if not marker_rows:
            text = self.tr("Bu dönemde tarih işareti yok.")
        else:
            text = self.tr("Tarih işaretleri") + ": " + " · ".join(
                format_marker(marker, self.tr) for marker in marker_rows
            )
        if self.sample:
            text = self.tr("TEMSİLİ") + " · " + text
        if self.change_plan:
            p=self.change_plan
            basis="UTC" if p.event.basis=="utc" else self.tr("Kullanıcı tarihi")
            text=f"{self.tr(change_comparison.LABEL)}: {p.event.day} ({basis}) · {p.days} {self.tr('gün')} · {self.tr('Bekleme')}: {p.buffer} {self.tr('gün')} | "+text
        self.marker_text.set(text)


class AFCWindow(tk.Toplevel):
    def __init__(self, parent, profile, dates):
        super().__init__(parent)
        self.parent, self.profile, self.dates = parent, dict(profile), tuple(dates)
        self.tr = parent.tr
        self.pair = None
        self.transient(parent)
        self.title(self.tr("AdSense for Content (AFC)"))
        self.geometry("760x450")
        self.minsize(320, 320)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.context = tk.StringVar(self)
        context = ttk.Label(body, textvariable=self.context, justify="left", wraplength=700)
        context.pack(fill="x", pady=(0, 6))
        self.status = tk.StringVar(self)
        info = ttk.Label(body, textvariable=self.status, justify="left", wraplength=700)
        info.pack(fill="x", pady=(0, 6))
        body.bind("<Configure>", lambda event: (context.configure(wraplength=max(260,event.width-20)),
                                                info.configure(wraplength=max(260,event.width-20))))
        self.close_button = ttk.Button(body,text="Kapat",command=self.destroy)
        self.close_button.pack(side="bottom",anchor="e",pady=(6,0))
        self.bind("<Escape>", lambda _: self.destroy())
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(frame, columns=("metric","previous","current","delta","percent"),
                                  show="headings", height=6)
        for key, width in zip(self.table["columns"], (180,125,125,125,80)):
            self.table.column(key,width=width,minwidth=width,stretch=False,
                              anchor="w" if key=="metric" else "e")
        self.table.grid(row=0,column=0,sticky="nsew")
        horizontal=ttk.Scrollbar(frame,orient="horizontal",command=self.table.xview)
        horizontal.grid(row=1,column=0,sticky="ew")
        vertical=ttk.Scrollbar(frame,orient="vertical",command=self.table.yview)
        vertical.grid(row=0,column=1,sticky="ns")
        self.table.configure(xscrollcommand=horizontal.set,yscrollcommand=vertical.set)
        self._mv_relocalize = self.relocalize
        self.relocalize(getattr(parent.app,"ui_preferences",{}).get("language","tr"))
        localize(self,getattr(parent.app,"ui_preferences",{}).get("language","tr"))

    def relocalize(self, language):
        tr=self.tr
        self.title(tr("AdSense for Content (AFC)"))
        self.context.set(self.profile.get("ad_domain","") + " · " + tr("Yalnızca AFC · hesap saati") + "\n" +
                         tr("Önceki") + ": " + self.dates[0] + " – " + self.dates[1] + "\n" +
                         tr("Güncel") + ": " + self.dates[2] + " – " + self.dates[3] + "\n" +
                         tr("Tüm reklam ürünlerinin toplamı değildir. Ayrı rapordur; takibe veya genel rapora eklenmez."))
        for key, label in zip(self.table["columns"],("Metrik","Önceki","Güncel","Fark","%")):
            self.table.heading(key,text=tr(label))
        self.table.delete(*self.table.get_children())
        if self.pair is None:
            self.status.set(tr("Yükleniyor…"))
            return
        if (not isinstance(self.pair, tuple) or len(self.pair) != 2
                or not all(isinstance(item,weekly.Total) for item in self.pair)):
            self.status.set(tr("Sorgu hatası"))
            return
        before, after = self.pair
        quality=tr(before.quality)+" / "+tr(after.quality)
        if not weekly.afc_pair_comparable(self.pair,self.profile,self.dates):
            self.status.set(quality+" · "+tr("AFC kapsamı veya dönemleri doğrulanamadı; karşılaştırma gösterilmiyor."))
            return
        self.status.set(quality+" · "+tr("AFC kapsamı ve iki dönem doğrulandı."))
        for index,label in enumerate(weekly.LABELS["AdSense"]):
            self.table.insert("", "end", values=(tr(label),*metric_row("AdSense",label,index,before,after)))

    def render(self, pair):
        self.pair = pair if pair is not None else False
        self.relocalize(getattr(self.parent.app,"ui_preferences",{}).get("language","tr"))
