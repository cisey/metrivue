"""On-demand comparison and local profile annotations."""
from datetime import date
from decimal import Decimal
import queue
import sqlite3
import threading
from types import MappingProxyType
import tkinter as tk
from tkinter import messagebox, ttk

from . import weekly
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
    def __init__(self, app, sample=False, parent=None):
        super().__init__(parent or app)
        self.app, self.sample, self.tr = app, sample, app.tr
        self.profile = dict(app.active_profile() or {}) if not sample else {}
        self.profile_id = identity(self.profile) if self.profile else None
        self.revision = 0
        self.editing = None
        self.records = {}
        self.transient(parent or app)
        self.title(self.tr("Haftalık performans") + " · " +
                   (self.tr("Temsili örnek") if sample else self.profile.get("name", "—")))
        width = min(1020, self.winfo_screenwidth() - 40)
        self.geometry(f"{width}x{min(800, self.winfo_screenheight() - 90)}")
        self.minsize(760, 520)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        bar = ttk.Frame(body)
        bar.pack(fill="x")
        self.dates = [tk.StringVar(self, value=v) for v in weekly.defaults()]
        self.entries = []
        for i, var in enumerate(self.dates):
            if i in (0, 2):
                ttk.Label(bar, text=self.tr("Önceki" if i == 0 else "Güncel")).pack(side="left")
            entry = ttk.Entry(bar, textvariable=var, width=11, state="readonly" if sample else "normal")
            entry.pack(side="left", padx=3)
            self.entries.append(entry)
            var.trace_add("write", self.changed)
        if sample:
            ttk.Label(bar, text=self.tr("Temsili örnek")).pack(side="right")
        else:
            ttk.Button(bar, text=self.tr("Temsili örnek"), command=self.example).pack(side="right")
            self.fetch = ttk.Button(bar, text=self.tr("Google’dan getir"), command=self.load, style="Primary.TButton")
            self.fetch.pack(side="right", padx=4)
        self.status = tk.StringVar(self)
        status = ttk.Label(body, textvariable=self.status, wraplength=width - 50)
        status.pack(fill="x", pady=4)
        body.bind("<Configure>", lambda e: status.configure(wraplength=max(300, e.width - 30)))
        ttk.Label(body, text=self.tr("— bilinmiyor · CTR farkı yüzde puan · kalite önceki / güncel"),
                  style="Muted.TLabel").pack(anchor="w")
        if not sample and self.profile:
            self.editor(body)
        tables = ttk.Frame(body)
        tables.pack(fill="both", expand=True)
        tables.columnconfigure(0, weight=1)
        tables.rowconfigure(0, weight=4)
        tables.rowconfigure(2, weight=1)
        self.metrics = self.table(tables, 0, ("Metrik", "Önceki", "Güncel", "Fark", "%"), (236, 135, 135, 130, 88), 13)
        caption = self.tr("Değişiklik günlüğü") + " · " + self.tr("Notlar gözlemdir, neden kanıtı değildir.")
        ttk.Label(tables, text=caption).grid(row=1, column=0, sticky="w", pady=4)
        self.notes = self.table(tables, 2, ("Dönem", "Tarih", "Kategori", "Not"), (95, 110, 100, 500), 3)
        if sample:
            self.records = {1: (self.dates[2].get(), "Tema", "Demo · A → B")}
            self.render(weekly.demo())
        elif self.profile:
            self.status.set(self.tr(PERIOD_ERROR if app.connected else "Profil seçip Google’a bağlanın."))
            self.notes.bind("<<TreeviewSelect>>", self.select)
            self.reload_notes()
        else:
            self.status.set(self.tr("Profil seçin."))
        self.show_notes()

    def table(self, body, row, headings, widths, height):
        frame = ttk.Frame(body)
        frame.grid(row=row, column=0, sticky="nsew")
        tree = self.app.overview_tab.table(frame, headings, widths)
        tree.configure(height=height)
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
        if self.profile_id != (identity(active) if active else None):
            return False
        if scope(self.profile) != scope(active) or not self.app.connected:
            self.changed()
        self.profile = dict(active)
        self.title(self.tr("Haftalık performans") + " · " + active.get("name", "—"))
        return True

    def dates_text(self):
        return tuple(v.get() for v in self.dates)

    def changed(self, *_):
        self.revision += 1
        self.metrics.delete(*self.metrics.get_children())
        self.status.set(self.tr(PERIOD_ERROR))
        self.show_notes()

    def load(self):
        if self.app.busy or not self.sync_profile():
            return
        if not self.profile or not self.app.connected:
            self.status.set(self.tr("Profil seçip Google’a bağlanın."))
            return
        dates = self.dates_text()
        try:
            weekly.periods(dates)
        except ValueError:
            self.status.set(self.tr(PERIOD_ERROR))
            return
        self.changed()
        self.status.set(self.tr("Yükleniyor…"))
        self.app._set_busy(True)
        for widget in self.entries + [self.fetch]:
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
            for widget in self.entries + [self.fetch]:
                widget.configure(state="normal")
            if not self.sync_profile() or revision != self.revision:
                return
            if client is not self.app.client or resources != snapshot_resources(self.app):
                self.changed()
                return
            if result is None:
                self.status.set(self.tr("Sorgu hatası"))
            else:
                self.render(result)

        threading.Thread(target=worker, daemon=True).start()
        self.app.after(100, poll)

    def render(self, results):
        scopes = {
            "GA4": ("Mülk · tüm trafik · mülk saati", self.profile.get("ga")),
            "GSC": ("Mülk · web/final · Pasifik", self.profile.get("sc")),
            "AdSense": ("Site · hesap saati", " ".join(self.profile.get(k, "") for k in ("ad_account", "ad_domain")).strip()),
        }
        lines = []
        for source, labels in weekly.LABELS.items():
            before, after = results[source]
            scope, key = scopes[source]
            quality = self.tr(before.quality) + " / " + self.tr(after.quality)
            if before.currency and after.currency and before.currency != after.currency:
                quality += " · " + self.tr("Para birimi farklı")
            lines.append(f"{source} · {key or '—'} · {self.tr(scope)} · {quality}")
            for i, label in enumerate(labels):
                cells = metric_row(source, label, i, before, after)
                self.metrics.insert("", "end", values=(source + " · " + self.tr(label), *cells))
        self.status.set("\n".join(lines))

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
            ttk.Button(bar, text=self.tr(text), command=command).pack(side="left", padx=2)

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
