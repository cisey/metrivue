# -*- coding: utf-8 -*-
"""Tkinter masaüstü arayüzü."""

import datetime as dt
from pathlib import Path
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import search_surfaces_ui
from .config import (
    AD_REPORTS,
    BASE,
    ALL_SITES,
    COMBO_NAME,
    GA_REPORTS,
    MODES,
    NONE,
    OUT,
    RANGES,
    REQ,
    SC_REPORTS,
    SECRET, TOKEN,
    load_config,
    save_config,
)
from .layout import wrapped_label, notice_button, set_indeterminate, bind_localized_status, AdaptiveViewport
from .exporters import export_markdown_report, export_table_csv
from .formatting import fmt, match_site_to_prop, prev_range, resolve_range, sc_safe_range, comparison_is_complete, sanitize_filename, safe_api_error, short_err, sort_report_rows
from .google_api import GoogleClient, read_desktop_secret, install_desktop_secret, forget_local_token
from .token_store import TokenStorageError
from .diagnostics import event as diagnostic_event, failure as diagnostic_failure
from SiteHealth import build_gui as build_health_gui
from .integration import scan_snapshot, combined_markdown, sc_row_url
from .traffic_loss_ui import TrafficLossTab
from .site_profiles import ProfileStore, MANUAL, resolve_resources
from .report_display import LocalizedVar
from .site_profiles_ui import manage_profiles
from .page_analysis_ui import PageAnalysisTab
from .publisher_ui import PublisherTab
from .technical_ui import TechnicalTab
from .overview_ui import OverviewTab
from .tracking_ui import TrackingTab
from .appearance import read_preferences, write_preferences, apply_palette, localize, translate, PALETTES, window_geometry, metric_count_text, CanonicalCombo


def _open_folder(path):
    """Çıktı klasörünü işletim sisteminin dosya yöneticisinde açar."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


class App(tk.Tk):
    """Analytics Analiz Aracı ana penceresi."""

    def __init__(self):
        super().__init__()
        self.title("Metrivue")
        self.geometry(window_geometry(self.winfo_screenwidth(), self.winfo_screenheight()))
        self.q = queue.Queue()
        self.tables = {}
        self.cur_table = None
        self.cur_name = None
        self.sort_state = {}
        self.props = {}
        self.sites = {}
        self.accts = {}
        self.ad_sites = {}
        self.busy = False
        self.fetching = False
        self.fetch_stop = threading.Event()
        self.connected = False
        self.index_records = {}
        self.health_snapshot = None
        self.tried_install = False
        self.last_info = {}
        self.cfg = load_config()
        self.ui_path = Path(BASE) / "ui_settings.json"
        self.ui_preferences = read_preferences(self.ui_path)
        self.palette = PALETTES[self.ui_preferences["theme"]]
        self.client = GoogleClient()
        self.names = (
            ["GA · " + r["name"] for r in GA_REPORTS]
            + ["SC · " + r["name"] for r in SC_REPORTS]
            + ["AD · " + r["name"] for r in AD_REPORTS]
            + [COMBO_NAME]
        )
        self.profile_error = ""
        try:
            self.profile_store = ProfileStore(Path(BASE) / "site_profiles.json")
        except (OSError, ValueError, TypeError) as exc:
            self.profile_store = None
            self.profile_error = str(exc)
        self.viewport = AdaptiveViewport(self, minimum=(840, 650))
        self.viewport.pack(fill="both", expand=True)
        surface = self.viewport.content
        header = ttk.Frame(surface, style="Brand.TFrame", padding=(12, 6, 12, 4))
        header.pack(fill="x")
        ttk.Label(header, text="Metrivue", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text="Neyin değiştiğini gör. Nedenini anla.", style="BrandTagline.TLabel").pack(side="left", padx=(12, 0))
        self.theme_button = ttk.Button(header, command=self.toggle_theme)
        self.theme_button.pack(side="right", padx=(8, 0))
        self.language_var = tk.StringVar(value="EN (beta)" if self.ui_preferences["language"] == "en" else "TR")
        language = ttk.Combobox(header, width=10, state="readonly", textvariable=self.language_var, values=("TR", "EN (beta)"))
        language.pack(side="right")
        language.bind("<<ComboboxSelected>>", self.switch_language)
        bar = ttk.Frame(surface, style="Brand.TFrame", padding=(12, 2, 12, 4))
        bar.pack(fill="x")
        ttk.Label(bar, text="Site:", style="BrandMuted.TLabel").pack(side="left")
        self.profile_combo = ttk.Combobox(bar, width=12, state="readonly")
        self.profile_combo.pack(side="left", padx=8, fill="x", expand=True)
        self.profile_combo.bind("<<ComboboxSelected>>", self.select_profile)
        self.profile_button = ttk.Button(bar, text="Siteleri yönet", command=self.open_profiles_from_header)
        self.profile_button.pack(side="left")
        self.btn_connect = ttk.Button(bar, text="Google'a Bağlan", command=self.connect_google)
        self.btn_connect.pack(side="left", padx=8)
        self.btn_forget = ttk.Button(bar, text="Yerel oturumu sil", command=self.disconnect_google)
        self.btn_forget.pack(side="left")
        self.btn_forget.config(state="normal" if Path(TOKEN).is_file() else "disabled")
        status_bar = ttk.Frame(surface, padding=(10, 0, 10, 4))
        status_bar.pack(fill="x")
        self.profile_status = tk.StringVar(value="")
        wrapped_label(status_bar, textvariable=self.profile_status, style="Muted.TLabel").pack(side="top", fill="x")
        self.connect_progress = ttk.Progressbar(status_bar, mode="determinate", value=0)
        self.tracking_notice = LocalizedVar(self, self)
        tracking_label = wrapped_label(status_bar, textvariable=self.tracking_notice, style="Alert.TLabel")
        def tracking_visibility(*_):
            if self.tracking_notice.get():
                tracking_label.pack(fill="x")
            else:
                tracking_label.pack_forget()
        self.tracking_notice.trace_add("write", tracking_visibility)
        self.tabs = ttk.Notebook(surface, style="Shell.TNotebook")
        self.overview_tab = OverviewTab(self.tabs, self, _open_folder)
        self.tabs.add(self.overview_tab, text="Genel Bakış")
        self.traffic_group = ttk.Notebook(self.tabs)
        self.tabs.add(self.traffic_group, text="Trafik")
        self.page_tab = PageAnalysisTab(self.traffic_group, self)
        self.traffic_group.add(self.page_tab, text="Sayfa performansı")
        self.traffic_tab = TrafficLossTab(self.traffic_group, self)
        self.traffic_group.add(self.traffic_tab, text="Trafik kaybı")
        self.metrics_tab = ttk.Frame(self.traffic_group)
        self.traffic_group.add(self.metrics_tab, text="Ayrıntılı raporlar")
        self.audit_group = ttk.Notebook(self.tabs)
        self.tabs.add(self.audit_group, text="Site Denetimi")
        self.health_tab = tk.Frame(self.audit_group)
        self.audit_group.add(self.health_tab, text="Tek sayfa")
        self.technical_tab = TechnicalTab(self.audit_group, self)
        self.audit_group.add(self.technical_tab, text="Çoklu URL")
        self.publisher_tab = PublisherTab(self.tabs, self)
        self.tabs.add(self.publisher_tab, text="Gelir")
        self.tracking_tab = TrackingTab(self.tabs, self)
        self.tabs.add(self.tracking_tab, text="Takip")
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(4, 8))
        compact = None

        def size_shell(event):
            nonlocal compact
            if event.widget is not self or self.viewport.detect_native_resize():
                return
            short = self.winfo_height() < 600
            if compact == short:
                return
            compact = short
            header.configure(padding=(8, 0) if compact else (12, 6, 12, 4))
            bar.configure(padding=(8, 0) if compact else (12, 2, 12, 4))
            status_bar.configure(padding=(10, 0, 10, 0 if compact else 4))
            self.tabs.pack_configure(pady=0 if compact else (4, 8))
            self.tabs.configure(style="Compact.Shell.TNotebook" if compact else "Shell.TNotebook")
            for book in (self.traffic_group, self.audit_group, self.overview_tab.notebook, self.tracking_tab.panel):
                book.configure(style="Compact.TNotebook" if compact else "TNotebook")
            for tree in (self.overview_tab.tree, self.traffic_tab.tree, self.technical_tab.tree,
                         self.publisher_tab.policy, self.publisher_tab.breakdown, self.tracking_tab.point_table):
                tree.configure(style="Compact.Treeview" if compact else "Treeview")
            for tab, padding in ((self.overview_tab, (14, 10)), (self.traffic_tab, 12),
                                 (self.technical_tab, 10), (self.publisher_tab, 10), (self.tracking_tab, 10)):
                tab.configure(padding=(5, 1) if compact else padding)

        self.bind("<Configure>", size_shell, add="+")
        self.bind("<<MetrivueResizeSettled>>", size_shell, add="+")
        self.set_health_url = build_health_gui(self.health_tab, on_result_evidence=self.on_health_result)
        self.build_ui()
        self.apply_appearance()
        self.refresh_profile_selection(apply=bool(self.profile_store and self.profile_store.active))
        self.tabs.select(self.overview_tab)
        self.update_profile_status()
        self.overview_tab.update_profile_actions()
        self.after(100, self.poll)

    def report_callback_exception(self, exc_type, value, tb):
        diagnostic_failure("tk.callback", value, tb)
        messagebox.showerror("Metrivue", self.tr("İşlem tamamlanamadı. Teşhis kaydı için diagnostics/metrivue.log dosyasını kontrol edin."))

    def open_section(self, target):
        self.viewport.canvas.yview_moveto(0)
        self.viewport.canvas.xview_moveto(0)
        parent = target.master
        if parent in (self.traffic_group, self.audit_group):
            self.tabs.select(parent)
            parent.select(target)
        else:
            self.tabs.select(target)

    def tr(self, text):
        return translate(text, self.ui_preferences["language"])

    def apply_appearance(self):
        self.palette = apply_palette(self, self.ui_preferences["theme"])
        localize(self, self.ui_preferences["language"])
        self.tracking_notice.relocalize(self.ui_preferences["language"])
        self.relabel_profile_combo()
        self.set_health_url.set_theme(self.ui_preferences["theme"] == "dark", self.palette)
        self.set_health_url.set_language(self.ui_preferences["language"])
        self.theme_button.config(text=self.tr("Açık tema" if self.ui_preferences["theme"] == "dark" else "Koyu tema"))
        self.tracking_tab.draw()
        self.overview_tab.draw_comparisons()
        self.refresh_report_language()

    def refresh_report_language(self):
        language = self.ui_preferences["language"]
        if getattr(self, "_report_language", None) == language:
            return
        self._report_language = language
        selected = self.lb.curselection()
        y = self.lb.yview()[0]
        self.lb.delete(0, "end")
        for name in self.names:
            self.lb.insert("end", self.tr(name))
        for index in selected:
            self.lb.selection_set(index)
        self.lb.yview_moveto(y)
        if self.cur_table:
            y, x = self.tree.yview()[0], self.tree.xview()[0]
            selection = [self.tree.index(item) for item in self.tree.selection()]
            self.render(self.cur_table)
            children = self.tree.get_children()
            self.tree.selection_set([children[i] for i in selection if i < len(children)])
            self.tree.yview_moveto(y)
            self.tree.xview_moveto(x)
        else:
            self.show_table(self.cur_name)

    def persist_appearance(self):
        try:
            write_preferences(self.ui_path, self.ui_preferences)
        except OSError:
            messagebox.showwarning(self.tr("Görünüm"), self.tr("Görünüm ayarları kaydedilemedi; bu oturumda uygulanır."))

    def toggle_theme(self):
        self.ui_preferences["theme"] = "dark" if self.ui_preferences["theme"] == "light" else "light"
        self.apply_appearance()
        self.persist_appearance()

    def switch_language(self, event=None):
        self.ui_preferences["language"] = "en" if self.language_var.get().startswith("EN") else "tr"
        self.apply_appearance()
        self.update_profile_status()
        self.persist_appearance()

    def active_profile(self):
        store = self.profile_store
        return store.profiles.get(store.active) if store else None

    def profiles_available(self):
        if self.busy or self.traffic_tab.busy or self.set_health_url.is_busy():
            messagebox.showinfo(self.tr("İşlem sürüyor"), self.tr("Siteyi değiştirmeden önce mevcut işlemin tamamlanmasını bekleyin."))
            return False
        return self.profile_store is not None

    def open_profiles_from_header(self):
        manual_url = (self.health_snapshot or {}).get("url") if not self.active_profile() else None
        self.open_profiles(manual_url=manual_url)

    def open_profiles(self, google_site=None, manual_url=None):
        if self.profiles_available():
            manage_profiles(self, google_site, manual_url=manual_url)

    def refresh_profile_selection(self, apply=False):
        store = self.profile_store
        if store is None:
            self.profile_combo.config(state="disabled")
            self.profile_button.config(state="disabled")
            self.profile_status.set("Site profilleri açılamadı: " + self.profile_error)
            return
        self.google_site_choices = {}
        if self.connected:
            for site in sorted(set(self.sites.values())):
                if any(p["sc"] == site for p in store.profiles.values()):
                    continue
                label = "Google: " + site
                while label in store.profiles:
                    label = "+" + label
                self.google_site_choices[label] = site
        names = sorted(store.profiles) + list(self.google_site_choices)
        self.profile_combo.config(values=[self.manual_profile_label(names)] + names)
        if store.active:
            self.profile_combo.set(store.active)
        else:
            self.profile_combo.current(0)
        if apply:
            self.apply_profile()
        else:
            self.update_profile_status()

    def manual_profile_label(self, names):
        label = self.tr(MANUAL)
        # A real user profile may share the translated sentinel; distinguish it.
        while label in names:
            label += " ·"
        return label

    def relabel_profile_combo(self):
        values = tuple(self.profile_combo.cget("values"))
        if not values:
            return
        index = self.profile_combo.current()
        localized = (self.manual_profile_label(values[1:]), *values[1:])
        if localized != values:
            self.profile_combo.configure(values=localized)
            if index >= 0:
                self.profile_combo.current(index)

    def select_profile(self, event=None):
        if not self.profiles_available():
            self.refresh_profile_selection()
            return
        name = self.profile_combo.get()
        if name in self.google_site_choices:
            site = self.google_site_choices[name]
            self.refresh_profile_selection()
            self.open_profiles(site)
            return
        try:
            self.profile_store.select(None if self.profile_combo.current() == 0 else name)
        except (OSError, ValueError) as exc:
            messagebox.showerror(self.tr("Site seçilemedi"), self.tr(str(exc)))
            self.refresh_profile_selection()
            return
        self.apply_profile()

    def apply_profile(self):
        profile = self.active_profile()
        self.set_health_url(profile["url"] if profile else "", clear_result=True)
        self.traffic_tab.set_profile(profile)
        self.page_tab.reset()
        self.publisher_tab.reset()
        self.technical_tab.reset(profile)
        self.overview_tab.reset()
        self.tracking_tab.reset(profile)
        self.tables = {}
        self.last_info = {}
        self.health_snapshot = None
        self.show_table(None)
        self.apply_profile_resources()
        self.update_profile_status()
        self.overview_tab.update_profile_actions()
        self.var_status.set("Site değişti. Raporları yeniden Getir ile yükleyin." if self.connected
                            else "Google bağlı değil; Site Sağlığı ve CSV incelemesi kullanılabilir.")

    def update_profile_status(self):
        if self.profile_store is None:
            self.profile_status.set(self.tr("Site profilleri açılamadı: ") + self.profile_error)
            return
        profile = self.active_profile()
        if not profile:
            detail = (f" · GA4: {len(self.props)} · SC: {len(self.sites)} · AdSense: {len(self.accts)}"
                      + self.tr(" · Üstteki Site listesinden Google mülkü seçin.") if self.connected else "")
            self.profile_status.set(self.tr("Manuel site seçimi") + " · " + self.tr("Google bağlı" if self.connected else "Google bağlı değil") + detail)
            return
        if not self.connected:
            self.profile_status.set(self.tr("Google bağlı değil") + " · " + self.tr("Yerel mod"))
            return
        ga, sc, ad, _ = resolve_resources(profile, self.props, self.sites, self.accts, self.ad_sites)
        parts = [label + self.tr(": seçili" if value else ": erişilemiyor" if configured else ": eşlenmedi")
                 for label, value, configured in (("GA4", ga, profile["ga"]), ("SC", sc, profile["sc"]),
                                                   ("AdSense", ad, profile["ad_account"]))]
        self.profile_status.set(self.tr("Google bağlı") + " · " + " · ".join(parts))

    def apply_profile_resources(self):
        profile = self.active_profile()
        if profile:
            ga, sc, ad, domain = resolve_resources(profile, self.props, self.sites, self.accts, self.ad_sites)
            self.cb_prop.set(ga or NONE)
            self.cb_site.set(sc or NONE)
            self.cb_ad.set(ad or NONE)
            self._refresh_ad_sites(preferred=domain)
            if not ad:
                self.cb_ad_site.set(ALL_SITES)
        else:
            for combo in (self.cb_prop, self.cb_site, self.cb_ad):
                combo.set(NONE)
            self._refresh_ad_sites()
        for combo in (self.cb_prop, self.cb_site, self.cb_ad, self.cb_ad_site):
            combo.config(state="disabled" if profile else "readonly")
        if profile:
            self.metrics_sources.pack_forget()
            self.metrics_source_summary.pack(fill="x", before=self.metrics_dates)
        else:
            self.metrics_source_summary.pack_forget()
            self.metrics_sources.pack(fill="x", pady=2, before=self.metrics_dates)

    def on_health_result(self, url, mode, findings, evidence=None):
        self.health_snapshot = scan_snapshot(url, mode, findings, evidence)

    def google_setup_ready(self):
        """Explain credential setup before opening the file picker; no request is sent."""
        dialog = tk.Toplevel(self)
        dialog.transient(self)
        dialog.title(self.tr("Google bağlantısı"))
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=self.tr("Google bağlantısı için bir kereye mahsus kurulum dosyası gerekir."),
                  wraplength=510).pack(anchor="w", pady=(0, 10))
        instructions = (
            "Google Cloud projenizde Analytics Data, Analytics Admin, Search Console ve AdSense Management API'lerini etkinleştirin.",
            "OAuth istemci türü olarak Masaüstü uygulaması seçin ve JSON dosyasını indirin. Web istemcisi uygun değildir.",
            "Metrivue salt okunur Google erişimi ister; JSON ve oturum yerel olarak saklanır.",
            "Google olmadan site denetimi ve CSV karşılaştırması yapabilirsiniz."
        )
        detail = ttk.Frame(frame)
        for i, text in enumerate(instructions, 1):
            ttk.Label(detail, text=f"{i}. " + self.tr(text), wraplength=500).pack(anchor="w", pady=4)
        ttk.Button(frame, text=self.tr("Adımları göster"), command=lambda: detail.pack(
            fill="x", before=actions, pady=4)).pack(anchor="w", pady=5)
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(10, 0))
        ready = False
        def proceed():
            nonlocal ready
            ready = True
            dialog.destroy()
        ttk.Button(actions, text=self.tr("Dosyam hazır"), command=proceed,
                   style="Primary.TButton").pack(side="left", padx=(0, 8))
        cancel = ttk.Button(actions, text=self.tr("Şimdilik Google'sız devam et"), command=dialog.destroy)
        cancel.pack(side="left")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        apply_palette(dialog, self.ui_preferences["theme"])
        cancel.focus_set()
        self.wait_window(dialog)
        return ready

    def choose_google_config(self):
        if not self.google_setup_ready():
            return False
        path = filedialog.askopenfilename(parent=self, title=self.tr("Google Masaüstü OAuth JSON dosyası"), filetypes=[("JSON", "*.json")])
        if not path:
            return False
        if Path(SECRET).exists() and not messagebox.askyesno("OAuth JSON", self.tr("Mevcut client_secret.json değiştirilsin mi?")):
            return False
        try:
            install_desktop_secret(path, SECRET)
        except (ValueError, OSError) as exc:
            messagebox.showerror("OAuth JSON", self.tr(str(exc)) if isinstance(exc, ValueError) else self.tr("Dosya okunamadı veya uygulama klasörüne yazılamadı."))
            return False
        return True

    def clear_google_views(self):
        if getattr(self, "surface_window", None):
            self.surface_window.close()
        self.index_records.clear()
        self.connected = False
        self.client = GoogleClient()
        self.props, self.sites, self.accts, self.ad_sites = {}, {}, {}, {}
        self.tables, self.last_info, self.sort_state = {}, {}, {}
        self.show_table(None)
        self.page_tab.reset()
        self.publisher_tab.reset()
        self.overview_tab.reset()
        self.technical_tab.clear_metrics()
        if self.traffic_tab.source.get() == "google":
            self.traffic_tab.set_profile(self.active_profile())
        for cb in (self.cb_prop, self.cb_site, self.cb_ad):
            cb.config(values=[NONE])
            cb.set(NONE)
        self.cb_ad_site.config(values=[ALL_SITES])
        self.cb_ad_site.set(ALL_SITES)
        self.refresh_profile_selection()

    def disconnect_google(self):
        if self.busy or self.traffic_tab.busy:
            return
        if not messagebox.askyesno(self.tr("Yerel oturumu sil"),
                                    self.tr("Bu klasördeki Google oturumu (token.json) silinsin mi? "
                                    "Kaydedilmiş raporlar, profiller ve geçmiş kalır. Tarayıcıdaki Google oturumu ve Google izinleri kapanmaz.")):
            return
        try:
            forget_local_token(TOKEN)
        except OSError:
            messagebox.showerror(self.tr("Oturum silinemedi"), self.tr("token.json silinemedi. Dosya izinlerini kontrol edin."))
            return
        self.clear_google_views()
        self._set_busy(False)
        self.var_status.set("Yerel Google oturumu silindi. Rapor dosyaları yerinde kaldı.")

    def connect_google(self):
        if self.busy or self.traffic_tab.busy:
            return
        if not Path(TOKEN).exists():
            try:
                read_desktop_secret(SECRET)
            except (OSError, ValueError):
                if not self.choose_google_config():
                    return
        self.clear_google_views()
        self.profile_status.set(self.tr("Google kaynakları yükleniyor…"))
        self.connect_progress.pack(fill="x")
        set_indeterminate(self.connect_progress, True)
        self._set_busy(True)
        threading.Thread(target=self.init_worker, daemon=True).start()

    def inspect_selected_url(self, event=None):
        table = self.cur_table
        selected = self.tree.selection()
        if not selected or not table or table.get("error"):
            return
        idx = self.tree.index(selected[0])
        url = sc_row_url(self.cur_name, table["cols"], table["rows"][idx])
        if url is None:
            messagebox.showinfo(self.tr("URL yok"), self.tr("Tam URL içeren Search Console sayfa raporunu seçin."))
            return
        if self.set_health_url(url):
            self.open_section(self.health_tab)
        else:
            messagebox.showinfo(self.tr("Denetim sürüyor"), self.tr("Mevcut denetimin bitmesini bekleyin."))

    def export_combined(self):
        if self.busy or not self.tables or not self.health_snapshot:
            messagebox.showinfo(self.tr("Veri eksik"), self.tr("Önce metrikleri ve bir site denetimini tamamlayın."))
            return
        if not messagebox.askyesno(self.tr("Birleşik rapor"), self.tr("Rapor farklı site ve dönem bilgileri içerebilir. Gelir ve URL verilerini paylaşmadan önce kontrol edin. Kaydedilsin mi?")):
            return
        path = filedialog.asksaveasfilename(defaultextension=".md", filetypes=[("Markdown", "*.md")], initialfile="metrivue_rapor.md")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as out:
                    out.write(combined_markdown(self.tables, self.names, self.last_info, self.health_snapshot))
                messagebox.showinfo(self.tr("Kaydedildi"), path)
            except OSError as ex:
                messagebox.showerror(self.tr("Kayıt hatası"), str(ex))

    # ---------------- arayüz ----------------
    def build_ui(self):
        st = ttk.Style(self)
        st.configure("Treeview", rowheight=24)
        top = ttk.Frame(self.metrics_tab, padding=8)
        top.pack(fill="x")

        connection = ttk.Frame(top)
        connection.pack(fill="x", pady=(0, 4))
        self.export_combined_button = ttk.Button(connection, text="Metrikler ve denetim raporu (.md)", command=self.export_combined)
        self.export_menu_button = ttk.Menubutton(connection, text="Rapor dışa aktar", takefocus=True)
        self.export_menu = tk.Menu(self.export_menu_button, tearoff=False, postcommand=self.populate_export_menu)
        self.export_menu_button.configure(menu=self.export_menu)
        self.export_menu_button.pack(side="left", padx=(0, 8))
        ttk.Button(connection, text="Bu URL'yi denetle", command=self.inspect_selected_url).pack(side="left")
        self.metrics_sources = r1 = ttk.Frame(top)
        r1.pack(fill="x", pady=2)
        r1.columnconfigure(1, weight=1)
        r1.columnconfigure(3, weight=1)
        ttk.Label(r1, text="Analytics sitesi:").grid(row=0, column=0, sticky="w")
        self.cb_prop = CanonicalCombo(r1, width=12, state="readonly", values=[NONE], translate_indexes=(0,))
        self.cb_prop.set(NONE)
        self.cb_prop.grid(row=0, column=1, sticky="ew", padx=(4, 12), pady=2)
        self.cb_prop.bind("<<ComboboxSelected>>", self.on_prop_change)

        ttk.Label(r1, text="Search Console sitesi:").grid(row=0, column=2, sticky="w")
        self.cb_site = CanonicalCombo(r1, width=12, state="readonly", values=[NONE], translate_indexes=(0,))
        self.cb_site.set(NONE)
        self.cb_site.grid(row=0, column=3, sticky="ew", padx=4, pady=2)
        self.cb_site.bind("<<ComboboxSelected>>", self.on_site_change)

        ttk.Label(r1, text="AdSense:").grid(row=1, column=0, sticky="w")
        self.cb_ad = CanonicalCombo(r1, width=12, state="readonly", values=[NONE], translate_indexes=(0,))
        self.cb_ad.set(NONE)
        self.cb_ad.grid(row=1, column=1, sticky="ew", padx=(4, 12), pady=2)
        self.cb_ad.bind("<<ComboboxSelected>>", self.on_ad_change)

        ttk.Label(r1, text="AdSense sitesi:").grid(row=1, column=2, sticky="w")
        self.cb_ad_site = CanonicalCombo(r1, width=12, state="readonly", values=[ALL_SITES], translate_indexes=(0,))
        self.cb_ad_site.set(ALL_SITES)
        self.cb_ad_site.grid(row=1, column=3, sticky="ew", padx=4, pady=2)

        self.metrics_dates = r2 = ttk.Frame(top)
        r2.pack(fill="x", pady=2)
        ttk.Label(r2, text="Tarih:").pack(side="left")
        self.cb_range = CanonicalCombo(r2, width=14, state="readonly", values=RANGES)
        saved_range = self.cfg.get("range", "Son 7 gün")
        self.cb_range.set(saved_range if saved_range in RANGES else "Son 7 gün")
        self.cb_range.pack(side="left", padx=(4, 8))
        self.cb_range.bind("<<ComboboxSelected>>", self.on_range_change)

        today = dt.date.today()
        default_start = (today - dt.timedelta(days=7)).isoformat()
        default_end = (today - dt.timedelta(days=1)).isoformat()
        self.e_start = ttk.Entry(r2, width=11)
        self.e_end = ttk.Entry(r2, width=11)
        self.e_start.insert(0, self.cfg.get("start") or default_start)
        self.e_end.insert(0, self.cfg.get("end") or default_end)
        self.e_start.pack(side="left")
        ttk.Label(r2, text=" → ").pack(side="left")
        self.e_end.pack(side="left", padx=(0, 12))

        self.var_cmp = tk.BooleanVar(value=self.cfg.get("compare", True))
        r3 = ttk.Frame(top)
        r3.pack(fill="x", pady=2)
        ttk.Checkbutton(r3, text="Önceki dönemle karşılaştır", variable=self.var_cmp).pack(side="left", padx=8)
        ttk.Label(r3, text="Trafik:").pack(side="left")
        self.cb_mode = CanonicalCombo(r3, width=18, state="readonly", values=MODES)
        mode_idx = self.cfg.get("mode", 0)
        self.cb_mode.current(mode_idx if mode_idx in (0, 1, 2) else 0)
        self.cb_mode.pack(side="left", padx=(4, 8))

        self.btn_get = ttk.Button(r3, text="Getir", command=self.on_fetch, state="disabled", style="Primary.TButton")
        self.btn_get.pack(side="left", padx=8)
        self.btn_cancel_fetch = ttk.Button(r3, text="İptal", state="disabled", command=self.cancel_metrics)
        self.btn_cancel_fetch.pack(side="left")
        self.metrics_source_summary = ttk.Label(top, text="Kaynaklar: üstteki site profili")
        notice_button(r3, "GSC seçiliyse ortak dönem 4 gün geriden biter. Trafik filtresi yalnızca GA4 raporlarını etkiler. Direct/Unassigned ayrımı sezgiseldir; bot tespiti değildir.").pack(side="right")
        self.btn_exp_md = ttk.Button(
            connection, text="Tüm metrikler (.md)", command=self.export_all, state="disabled"
        )
        self.btn_exp_csv = ttk.Button(
            connection, text="Tablo CSV", command=self.export_csv, state="disabled"
        )
        self.populate_export_menu()
        self.on_range_change()

        self.var_status = tk.StringVar(value="Google bağlı değil — bağlanmak için düğmeye basın.")
        self.lbl_status = tk.Label(top, textvariable=self.var_status, anchor="w", justify="left", font=("Segoe UI", 10))
        bind_localized_status(self.lbl_status, self.var_status)
        self.lbl_status.pack(fill="x", pady=2, anchor="w")
        top.bind("<Configure>", lambda e: self.lbl_status.configure(wraplength=max(120, e.width - 16)), add="+")
        self.pbar = ttk.Progressbar(top, mode="determinate", maximum=100)
        self.pbar.pack(fill="x", pady=2)

        body = ttk.Panedwindow(self.metrics_tab, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(body)
        body.add(left, weight=0)
        self.btn_get_selected = ttk.Button(
            left, text="Seçiliyi getir", command=lambda: self.on_fetch(selected_only=True), state="disabled"
        )
        self.btn_get_selected.pack(side="top", fill="x", pady=(0, 4))
        self.btn_surfaces = ttk.Button(left, text="Search / Discover", command=lambda: search_surfaces_ui.start(self))
        self.btn_surfaces.pack(side="top", fill="x", pady=(0, 4))
        self.lb = tk.Listbox(left, width=28, exportselection=False, activestyle="none", font=("Segoe UI", 10))
        for n in self.names:
            self.lb.insert("end", n)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", self.on_select)

        right = ttk.Frame(body)
        body.add(right, weight=1)
        self.tree = ttk.Treeview(right, show="headings")
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(right, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.tree.tag_configure("up", foreground="#0a7d2c")
        self.tree.tag_configure("down", foreground="#c62828")
        self.var_count = tk.StringVar(value="")
        wrapped_label(self.metrics_tab, textvariable=self.var_count).pack(fill="x", padx=10, pady=(0, 3))
        self.show_table(None)

    def populate_export_menu(self):
        self.export_menu.delete(0, "end")
        for button in (self.export_combined_button, self.btn_exp_md, self.btn_exp_csv):
            disabled = button.instate(("disabled",)) or self.busy
            if button is self.export_combined_button:
                disabled = disabled or not self.tables or not self.health_snapshot
            self.export_menu.add_command(label=button.cget("text"), command=button.invoke,
                                         state="disabled" if disabled else "normal")

    def _set_busy(self, busy):
        self.busy = busy
        weekly = self.overview_tab.weekly
        if weekly and weekly.winfo_exists():
            weekly.update_actions()
        state = "disabled" if busy else "normal"
        self.btn_surfaces.config(state=state)
        self.btn_connect.config(state=state)
        self.btn_forget.config(state="normal" if not busy and (self.connected or Path(TOKEN).is_file()) else "disabled")
        self.btn_get.config(state="normal" if not busy and self.connected else "disabled")
        self.btn_get_selected.config(state="normal" if not busy and self.connected else "disabled")
        self.btn_exp_md.config(state=state)
        self.btn_exp_csv.config(state=state)
        self.btn_cancel_fetch.config(state="normal" if busy and self.fetching and not self.fetch_stop.is_set() else "disabled")
        if not busy:
            set_indeterminate(self.connect_progress, False)
            self.connect_progress.pack_forget()

    def on_range_change(self, *_):
        label = self.cb_range.get()
        if label == "Özel aralık":
            self.e_start.config(state="normal")
            self.e_end.config(state="normal")
            return
        try:
            s, e = resolve_range(label)
            self.e_start.config(state="normal")
            self.e_end.config(state="normal")
            self.e_start.delete(0, "end")
            self.e_start.insert(0, s.isoformat())
            self.e_end.delete(0, "end")
            self.e_end.insert(0, e.isoformat())
        except Exception:
            pass
        self.e_start.config(state="disabled")
        self.e_end.config(state="disabled")

    def _refresh_ad_sites(self, preferred=None):
        acct = self.accts.get(self.cb_ad.get())
        domains = self.ad_sites.get(acct, []) if acct else []
        values = [ALL_SITES] + domains
        self.cb_ad_site.config(values=values)
        if preferred and preferred in values:
            self.cb_ad_site.set(preferred)
        else:
            self.cb_ad_site.set(ALL_SITES)

    def _auto_match_ad_site(self, hint):
        acct = self.accts.get(self.cb_ad.get())
        domains = self.ad_sites.get(acct, []) if acct else []
        if not domains:
            return
        matched = match_site_to_prop(hint, domains)
        if matched:
            self.cb_ad_site.set(matched)

    def on_prop_change(self, *_):
        if self.active_profile():
            return
        label = self.cb_prop.get()
        if label == NONE:
            return
        matched_sc = match_site_to_prop(label, self.sites)
        if matched_sc:
            self.cb_site.set(matched_sc)
        self._auto_match_ad_site(label)

    def on_site_change(self, *_):
        if self.active_profile():
            return
        site_label = self.cb_site.get()
        if site_label != NONE:
            self._auto_match_ad_site(site_label)

    def on_ad_change(self, *_):
        if self.active_profile():
            return
        self._refresh_ad_sites()
        hint = self.cb_prop.get() if self.cb_prop.get() != NONE else self.cb_site.get()
        if hint and hint != NONE:
            self._auto_match_ad_site(hint)

    def on_select(self, *_):
        sel = self.lb.curselection()
        if sel:
            self.show_table(self.names[sel[0]])

    # ---------------- tablo gösterimi ----------------
    def show_table(self, name):
        self.cur_name = name
        t = self.tables.get(name) if name else None
        self.cur_table = t
        self.tree.delete(*self.tree.get_children())
        if not t:
            self.tree["columns"] = ("m",)
            self.tree.heading("m", text="Mesaj")
            self.tree.column("m", width=600, anchor="w")
            self.tree.insert("", "end", values=(self.tr("Henüz veri yok. Siteyi ve tarihi seçip 'Getir'e bas."),))
            self.var_count.set("")
            localize(self.tree, self.ui_preferences["language"])
            return
        self.render(t)

    def render(self, t):
        cols = t["cols"]
        ids = [f"c{i}" for i in range(len(cols))]
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = ids
        for i, (lab, kind) in enumerate(cols):
            is_label = kind == "text" and (not t.get("summary") or i == 0)
            anchor = "w" if is_label else "e"
            width = 300 if is_label else max(135, len(translate(lab, self.ui_preferences["language"])) * 8 + 24)
            self.tree.heading(ids[i], text=lab, anchor=anchor, command=lambda i=i: self.sort_by(i))
            self.tree.column(ids[i], width=width, minwidth=140 if is_label else 75, anchor=anchor, stretch=False)
        di = next((i for i, c in enumerate(cols) if c[1] == "delta"), None)
        row_invert = t.get("row_invert")
        invert_all = t.get("invert_delta", False)
        for idx, r in enumerate(t["rows"]):
            vals = [fmt(k, v) for (_, k), v in zip(cols, r)]
            if t.get("summary") and vals:
                vals[0] = translate(vals[0], self.ui_preferences["language"])
            tag = ()
            if t.get("summary") and di is not None and r[di] is not None and r[di] != 0:
                is_inv = row_invert[idx] if (row_invert and idx < len(row_invert)) else invert_all
                positive = r[di] > 0
                if is_inv:
                    positive = not positive
                tag = ("up",) if positive else ("down",)
            self.tree.insert("", "end", values=vals, tags=tag)
        self.var_count.set(metric_count_text(len(t["rows"]), t.get("notes", ()), self.ui_preferences["language"]))
        localize(self.tree, self.ui_preferences["language"])

    def sort_by(self, idx):
        t = self.cur_table
        if not t or t.get("error"):
            return
        cols = t["cols"]
        if t.get("summary") and cols[idx][1] != "delta" and idx != 0:
            return
        rev = not self.sort_state.get((self.cur_name, idx), False)
        self.sort_state[(self.cur_name, idx)] = rev

        sort_report_rows(t, idx, reverse=rev)
        self.render(t)

    # ---------------- Getir ----------------
    def on_fetch(self, selected_only=False):
        if self.busy or not self.connected:
            return
        only_name = None
        if selected_only:
            sel = self.lb.curselection()
            if not sel:
                messagebox.showinfo(self.tr("Rapor seç"), self.tr("Önce soldaki listeden bir rapor seç."))
                return
            only_name = self.names[sel[0]]
        prop = self.props.get(self.cb_prop.get())
        site = self.sites.get(self.cb_site.get())
        acct = self.accts.get(self.cb_ad.get())
        ad_site_label = self.cb_ad_site.get() if acct else ALL_SITES
        ad_site = None if ad_site_label in ("", NONE, ALL_SITES) else ad_site_label
        profile = self.active_profile()
        if profile:
            ga, sc, ad, domain = resolve_resources(profile, self.props, self.sites, self.accts, self.ad_sites)
            if (prop, site, acct, ad_site) != (self.props.get(ga), self.sites.get(sc), self.accts.get(ad), domain):
                messagebox.showerror(self.tr("Kaynak eşleşmesi"), self.tr("Site eşleşmesi değişti. Siteyi yeniden seçin."))
                return
        mode = self.cb_mode.current()
        if not prop and not site and not acct:
            messagebox.showinfo(
                self.tr("Site seç"),
                self.tr("En az bir kaynak seçmelisin (Analytics, Search Console veya AdSense)."),
            )
            return
        if only_name is not None:
            missing = None
            if only_name.startswith("GA · ") and not prop:
                missing = "Analytics"
            elif only_name.startswith("SC · ") and not site:
                missing = "Search Console"
            elif only_name.startswith("AD · ") and not acct:
                missing = "AdSense"
            elif only_name == COMBO_NAME and not (prop and acct):
                missing = "Analytics ve AdSense"
            if missing:
                messagebox.showinfo(self.tr("Kaynak seç"), self.tr("Bu rapor için {source} kaynağı seçili olmalı.").format(source=self.tr(missing)))
                return
        try:
            s, e = resolve_range(self.cb_range.get(), self.e_start.get(), self.e_end.get())
            if site and (not selected_only or only_name.startswith("SC · ")):
                s, e = sc_safe_range(self.cb_range.get(), s, e)
                if self.cb_range.get() != "Özel aralık":
                    for entry, value in ((self.e_start, s), (self.e_end, e)):
                        entry.config(state="normal")
                        entry.delete(0, "end")
                        entry.insert(0, value.isoformat())
                        entry.config(state="disabled")
        except Exception as ex:
            messagebox.showerror(self.tr("Tarih hatası"), self.tr("Tarih okunamadı: {error}\nBiçim: 2026-10-19").format(error=self.tr(str(ex))))
            return
        compare = self.var_cmp.get()
        ps, pe = prev_range(s, e)
        partial_period = compare and not comparison_is_complete(e)
        info = (
            f"Dönem: {s} → {e}"
            + (f"   |   Önceki: {ps} → {pe}" if compare else "")
            + (f"   |   Trafik: {MODES[mode]}" if mode else "")
            + (" | Dönem tamamlanmadı; değişim yüzdesi gösterilmez." if partial_period else "")
        )
        same_scope = bool(
            selected_only and self.tables and self.last_info
            and self.last_info.get("s") == s
            and self.last_info.get("e") == e
            and self.last_info.get("compare") == compare
            and self.last_info.get("prop") == self.cb_prop.get()
            and self.last_info.get("site") == self.cb_site.get()
            and self.last_info.get("ad") == self.cb_ad.get()
            and self.last_info.get("ad_site") == ad_site_label
            and self.last_info.get("mode") == mode
        )
        if not same_scope:
            self.tables = {}
            self.show_table(None)
        expected_total = (
            (len(GA_REPORTS) if prop else 0)
            + (len(SC_REPORTS) if site else 0)
            + (len(AD_REPORTS) if acct else 0)
            + (1 if prop and acct else 0)
        )
        self.last_info = {
            "s": s,
            "e": e,
            "ps": ps,
            "pe": pe,
            "compare": compare,
            "partial_period": partial_period,
            "prop": self.cb_prop.get(),
            "site": self.cb_site.get(),
            "sc_property": site,
            "ad": self.cb_ad.get(),
            "ad_site": ad_site_label,
            "mode": mode,
        }
        if selected_only and len(set(self.tables) | {only_name}) < expected_total:
            self.last_info["partial_report"] = "Yalnız seçili raporlar çekildi."
        self.var_status.set(info)
        self.cfg.update({
            "prop": self.cb_prop.get(),
            "site": self.cb_site.get(),
            "ad": self.cb_ad.get(),
            "ad_site": ad_site_label,
            "mode": mode,
            "range": self.cb_range.get(),
            "compare": compare,
        })
        if self.cb_range.get() == "Özel aralık":
            self.cfg["start"] = s.isoformat()
            self.cfg["end"] = e.isoformat()
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self.fetch_stop.clear()
        self.fetching = True
        self._set_busy(True)
        excluded_channels = self.cfg.get("excluded_channels")
        threading.Thread(
            target=self.fetch_worker,
            args=(prop, site, acct, ad_site, mode, s, e, ps, pe, compare, info, excluded_channels, only_name),
            daemon=True,
        ).start()

    def cancel_metrics(self):
        if self.fetching:
            self.fetch_stop.set()
            self.btn_cancel_fetch.configure(state="disabled")
            self.var_status.set("İptal istendi. Devam eden API isteği tamamlanınca duracak.")

    def fetch_worker(self, prop, site, acct, ad_site, mode, s, e, ps, pe, compare, info, excluded_channels, only_name=None):
        todo = []
        if prop:
            todo += [("GA · " + r["name"], "ga", r) for r in GA_REPORTS]
        if site:
            todo += [("SC · " + r["name"], "sc", r) for r in SC_REPORTS]
        if acct:
            todo += [("AD · " + r["name"], "ad", r) for r in AD_REPORTS]
        if prop and acct:
            todo.append((COMBO_NAME, "combo", {}))
        if only_name is not None:
            todo = [item for item in todo if item[0] == only_name]
        cache = {}
        completed = 0
        unfinished = compare and not comparison_is_complete(e)
        for i, (name, kind, rep) in enumerate(todo, 1):
            if self.fetch_stop.is_set():
                break
            self.q.put(("progress", i - 1, len(todo), f"⏳ ÇEKİLİYOR {i}/{len(todo)}: {name}   |   {info}"))
            try:
                prev = (ps, pe) if (compare and rep.get("compare", True)) else None
                if kind == "ga":
                    t = self.client.make_ga(
                        rep, prop, (s, e), prev, mode=mode,
                        excluded_channels=excluded_channels, cache=cache,
                    )
                elif kind == "sc":
                    t = self.client.make_sc(rep, site, (s, e), prev)
                elif kind == "ad":
                    t = self.client.make_ad(rep, acct, (s, e), prev, ad_site=ad_site, cache=cache)
                else:
                    t = self.client.make_combo(
                        prop, acct, (s, e), ad_site=ad_site,
                        excluded_channels=excluded_channels, cache=cache,
                    )
            except Exception as ex:
                diagnostic_failure("google.report", ex)
                t = {"cols": [("Hata", "text")], "rows": [[safe_api_error(ex)]], "error": True}
            if unfinished and not t.get("error"):
                from .formatting import suppress_partial_deltas
                suppress_partial_deltas(t)
            self.q.put(("table", name, t))
            completed += 1
        self.q.put(("done", info, completed, len(todo)))

    # ---------------- başlangıç ----------------
    def init_worker(self):
        diagnostic_event("google.connect.start")
        try:
            self.q.put((
                "status",
                "Google'a bağlanılıyor... (ilk seferde tarayıcı açılır, giriş yap ve izin ver)",
            ))
            self.client.connect()
            props, sites, accts, ad_sites, note = self.client.list_resources()
            diagnostic_event("google.connect.ok")
            self.q.put(("init", props, sites, note, accts, ad_sites))
        except FileNotFoundError as ex:
            diagnostic_failure("google.config.missing", ex)
            self.q.put(("secret_missing",))
        except ImportError as ex:
            diagnostic_failure("google.import", ex)
            self.q.put(("importerr", str(ex), sys.executable))
        except Exception as ex:
            diagnostic_failure("google.connect.failed", ex)
            self.q.put(("fatal", str(ex) if isinstance(ex, (TimeoutError, ValueError, TokenStorageError)) else safe_api_error(ex)))

    def install_worker(self):
        exe = sys.executable
        if sys.platform == "win32" and exe.lower().endswith("pythonw.exe"):
            cand = exe[:-len("pythonw.exe")] + "python.exe"
            if os.path.exists(cand):
                exe = cand
        cmd = [exe, "-m", "pip", "install", "--upgrade"]
        if os.path.exists(REQ):
            cmd += ["-r", REQ]
        else:
            cmd += ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
        kw = {"capture_output": True, "text": True}
        if sys.platform == "win32":
            kw["creationflags"] = 0x08000000
        try:
            r = subprocess.run(cmd, **kw)
            if r.returncode != 0:
                self.q.put(("fatal", "Kurulum başarısız:\n" + (r.stderr or r.stdout)[-600:]))
                return
        except Exception as ex:
            self.q.put(("fatal", "Kurulum çalıştırılamadı: " + short_err(ex)))
            return
        import importlib
        importlib.invalidate_caches()
        self.init_worker()

    # ---------------- kuyruk ----------------
    def poll(self):
        try:
            while True:
                self.handle(self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def handle(self, m):
        kind = m[0]
        if kind == "surfaces":
            m[1].finish(m[2])
        elif kind == "status":
            self.var_status.set(m[1])
        elif kind == "init":
            self.index_records.clear()
            self.props, self.sites, self.accts, self.ad_sites = m[1], m[2], m[4], m[5]
            self.cb_prop.config(values=[NONE] + sorted(self.props))
            self.cb_site.config(values=[NONE] + sorted(self.sites))
            self.cb_ad.config(values=[NONE] + sorted(self.accts))

            if self.active_profile():
                self.apply_profile_resources()
            else:
                p = self.cfg.get("prop")
                if p in self.props:
                    self.cb_prop.set(p)
                elif len(self.props) == 1:
                    self.cb_prop.set(next(iter(self.props)))

                sv = self.cfg.get("site")
                if sv in self.sites:
                    self.cb_site.set(sv)
                elif self.cb_prop.get() != NONE:
                    self.on_prop_change()

                av = self.cfg.get("ad")
                if av in self.accts:
                    self.cb_ad.set(av)
                elif len(self.accts) == 1:
                    self.cb_ad.set(next(iter(self.accts)))

                self._refresh_ad_sites(preferred=self.cfg.get("ad_site"))
                if not self.cfg.get("ad_site") and self.cb_ad.get() != NONE:
                    hint = self.cb_prop.get() if self.cb_prop.get() != NONE else self.cb_site.get()
                    if hint and hint != NONE:
                        self._auto_match_ad_site(hint)

            self.connected = True
            profile = self.active_profile()
            if (profile and profile["sc"] in self.sites.values() and not self.traffic_tab.loaded_scope
                    and not any(var.get() for var in self.traffic_tab.paths)):
                self.traffic_tab.source.set("google")
                self.traffic_tab.switch_source()
            self.refresh_profile_selection()
            self.update_profile_status()
            self._set_busy(False)
            self.var_status.set(
                f"Hazır. {len(self.props)} Analytics sitesi, {len(self.sites)} Search Console sitesi, "
                f"{len(self.accts)} AdSense hesabı bulundu.{m[3]}"
            )
        elif kind == "secret_missing":
            self._set_busy(False)
            self.update_profile_status()
            if self.choose_google_config():
                self.connect_google()
            else:
                self.var_status.set("Google bağlantısı kurulmadı.")
        elif kind == "importerr":
            self.update_profile_status()
            self.var_status.set("Kütüphane hatası")
            if getattr(sys, "frozen", False):
                messagebox.showerror(self.tr("Paket hatası"), self.tr("Taşınabilir paketin Google bileşenleri eksik. "
                                     "ZIP dosyasını yeniden çıkarın.\n") + m[1])
            elif self.tried_install:
                messagebox.showerror(
                    self.tr("Kütüphane hatası"),
                    self.tr("Kurulumdan sonra da yüklenemedi:\n") + m[1] + self.tr("\n\nKullanılan Python:\n") + m[2],
                )
            elif messagebox.askyesno(
                self.tr("Kütüphane eksik"),
                self.tr("Bu uygulamanın kullandığı Python'da gerekli kütüphane yüklenemedi:\n")
                + m[1]
                + self.tr("\n\nKullanılan Python:\n")
                + m[2]
                + self.tr("\n\nŞimdi otomatik kurulsun mu? (1-2 dakika sürebilir)"),
            ):
                self.tried_install = True
                self.var_status.set("Kütüphaneler kuruluyor, bekle...")
                threading.Thread(target=self.install_worker, daemon=True).start()
                return
            self._set_busy(False)
        elif kind == "fatal":
            self.update_profile_status()
            self.var_status.set("Bağlantı hatası")
            self.connected = False
            self._set_busy(False)
            messagebox.showerror(self.tr("Bağlantı hatası"), self.tr(m[1]))
        elif kind == "progress":
            self.pbar["maximum"] = m[2]
            self.pbar["value"] = m[1]
            self.var_status.set(m[3])
            self.lbl_status.config(bg=self.palette["bg"], fg=self.palette["warn"])
            self.btn_get._mv_original_text = "⏳ Çekiliyor..."
            self.btn_get.config(text=self.tr("⏳ Çekiliyor..."))
            self.title(f"⏳ {m[1] + 1}/{m[2]} çekiliyor - Metrivue")
        elif kind == "table":
            self.tables[m[1]] = m[2]
            if self.cur_name == m[1]:
                self.show_table(m[1])
        elif kind == "done":
            self.fetching = False
            cancelled = len(m) > 3 and m[2] < m[3]
            if cancelled:
                self.last_info["partial_report"] = f"{m[2]}/{m[3]} rapor tamamlandı; kullanıcı iptal etti."
            partial_note = self.last_info.get("partial_report")
            self._set_busy(False)
            self.btn_get._mv_original_text = "Getir"
            self.btn_get.config(text=self.tr("Getir"))
            self.var_status.set(m[1] + (" | " + partial_note if partial_note else "   |   Bitti ✓"))
            self.pbar["value"] = 0
            self.lbl_status.config(bg=self.palette["bg"], fg=self.palette["warn" if partial_note else "good"])
            self.title("Metrivue")
            if not self.cur_name or self.cur_name not in self.tables:
                first = next((n for n in self.names if n in self.tables), None)
                if first:
                    self.lb.selection_clear(0, "end")
                    self.lb.selection_set(self.names.index(first))
                    self.show_table(first)

    # ---------------- dışa aktarma ----------------
    def export_csv(self):
        if self.busy:
            return
        t = self.cur_table
        if not t or t.get("error"):
            messagebox.showinfo(self.tr("Veri yok"), self.tr("Önce 'Getir'e bas ve soldan geçerli bir tablo seç."))
            return
        os.makedirs(OUT, exist_ok=True)
        default = sanitize_filename(
            (self.cur_name or "tablo").replace(" · ", "_").replace(" ", "_").replace("/", "-"),
            fallback="tablo",
        ) + ".csv"
        path = filedialog.asksaveasfilename(
            initialdir=OUT, initialfile=default, defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
        try:
            export_table_csv(t, path)
        except OSError as ex:
            messagebox.showerror(self.tr("CSV kaydedilemedi"), str(ex))
            return
        messagebox.showinfo(self.tr("Kaydedildi"), path)

    def export_all(self):
        if self.busy:
            return
        if not self.tables:
            messagebox.showinfo(self.tr("Veri yok"), self.tr("Önce 'Getir'e bas."))
            return
        try:
            path = export_markdown_report(self.tables, self.names, self.last_info, out_dir=OUT)
        except OSError as ex:
            messagebox.showerror(self.tr("Markdown kaydedilemedi"), str(ex))
            return
        messagebox.showinfo(
            self.tr("Kaydedildi"),
            self.tr("Rapor şuraya kaydedildi:\n")
            + path
            + self.tr("\n\nBu dosyayı bir yapay zeka aracına yükleyip soru sorabilirsin."),
        )
        _open_folder(OUT)


def main():
    """Uygulama giriş noktası."""
    App().mainloop()
