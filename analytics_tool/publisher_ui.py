"""AdSense center; all network work is explicitly requested."""
from datetime import date, timedelta
import queue
import threading
import tkinter as tk
from tkinter import ttk

from . import ad_requests_ui
from . import report_display as view, report_scope
from .layout import wrapped_label, notice_button, set_indeterminate
from .page_analysis import period
from .publisher import collect, demo, NOTICE, validate_closed_period
from .site_profiles import resolve_resources


class PublisherTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.data = None
        self.sample = False
        self._scope_model = None
        self.scope_dialog = None
        self.messages = queue.Queue()
        today = date.today()
        self.start = tk.StringVar(value=(today - timedelta(days=10)).isoformat())
        self.end = tk.StringVar(value=(today - timedelta(days=4)).isoformat())
        self._result_status = None
        self.status = view.LocalizedVar(self, app, value="AdSense eşleştirilmiş site seçin veya temsili örneği açın.", formatter=self.display_status)
        self.summary = view.LocalizedVar(self, app, formatter=view.revenue_summary)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        ttk.Label(bar, text="Sonraki getirme dönemi").pack(side="left", padx=(0, 6))
        ttk.Entry(bar, textvariable=self.start, width=12).pack(side="left", padx=4)
        ttk.Label(bar, text="–").pack(side="left")
        ttk.Entry(bar, textvariable=self.end, width=12).pack(side="left", padx=4)
        self.load_button = ttk.Button(bar, text="Raporları getir", style="Primary.TButton", command=self.load)
        self.load_button.pack(side="left", padx=6)
        self.demo_button = ttk.Button(bar, text="Temsili örnek", command=self.example)
        self.demo_button.pack(side="left")
        notice_button(bar, NOTICE, tr=lambda text: view.label(text, self.status.language)).pack(side="right")
        self.scope_button = ttk.Button(bar, text="Kapsam / kalite", command=self.show_scope)
        self.scope_button.pack(side="right", padx=(0, 4))
        summary_row = ttk.Frame(self)
        summary_row.pack(fill="x", pady=2)
        self.change_button = ttk.Button(summary_row, text="Değişimi incele", command=self.show_change,
                                        state="disabled")
        self.change_button.pack(side="right", padx=(6, 0))
        wrapped_label(summary_row, textvariable=self.summary, font=("Segoe UI", 11, "bold")).pack(side="left", fill="x", expand=True)
        wrapped_label(self, textvariable=self.status).pack(fill="x", pady=2)
        row = ttk.Frame(self)
        row.pack(fill="x")
        self.request_window = None
        self.change_window = None
        self.request_button = ttk.Button(row, text=ad_requests_ui.title(self.status.language), command=self.show_requests)
        self.request_button.pack(side="right", padx=(6, 0))
        self.progress = ttk.Progressbar(row, mode="determinate", value=0)
        self.progress.pack(side="left", fill="x", expand=True, pady=2)
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        self.policy = self.table(notebook, "Resmî politika kayıtları",
                                 ("Adres", "Kapsam", "İşlem", "Konu", "İlk tespit", "Son tespit", "Uyarı tarihi", "Etkilenen istek"),
                                 (260, 115, 210, 350, 110, 110, 110, 120))
        self.breakdown = self.table(notebook, "Gelir kırılımları · yalnız seçili dönem",
                                    ("Kırılım", "Grup", "Tahmini gelir"), (220, 400, 240))
        self._mv_relocalize = self.relocalize
        self.after(100, self.poll)

    def display_status(self, raw, language):
        if self.data is not None and raw == self._result_status:
            return view.label("Gösterilen: ", language) + view.revenue_status(self.data, language, self.sample)
        return view.status_text(raw, language)

    def display_row(self, row, key):
        # Only the dimension label and generated money/unknown cue translate.
        # AdSense group/category names and policy action/topic stay original.
        if key == "breakdown":
            return (view.label(row[0], self.status.language), row[1], view.label(row[2], self.status.language))
        return row

    def relocalize(self, language):
        self.request_button.configure(text=ad_requests_ui.title(language))
        self.status.relocalize(language)
        self.summary.relocalize(language)
        if self.data:
            for tree, key in ((self.policy, "policy"), (self.breakdown, "breakdown")):
                for item, row in zip(tree.get_children(), self.data[key]):
                    tree.item(item, values=self.display_row(row, key))

    def table(self, notebook, title, labels, widths):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=title)
        tree = ttk.Treeview(frame, columns=labels, show="headings")
        for label, width in zip(labels, widths):
            anchor = "e" if label in ("Tahmini gelir", "Etkilenen istek") else "w"
            tree.heading(label, text=label, anchor=anchor)
            tree.column(label, width=width, stretch=False, anchor=anchor)
        vs = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        hs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def show_change(self):
        """Move the existing requested periods to earnings analysis; never fetch automatically."""
        if self.app.busy or not self.data or not self.data.get("periods"):
            return
        from .weekly_ui import WeeklyWindow
        from . import weekly
        current, previous = self.data["periods"]
        dates = (*previous[:2], *current[:2])
        try:
            weekly.periods(dates)
        except (TypeError, ValueError):
            self.status.set("Geçerli dönemleri yeniden seçin.")
            return
        if self.sample:
            # The revenue screen's existing synthetic amounts are carried explicitly.
            if self.change_window is None or not self.change_window.winfo_exists():
                self.change_window = WeeklyWindow(self.app, sample=True, initial_dates=dates,
                                                  sample_revenue_pair=(previous[2][0], current[2][0]))
            self.change_window.bottom_tabs.select(self.change_window.revenue_tab)
            self.change_window.set_status("Örnek gelir değişimi · destekleyici metrikler temsili.")
            self.change_window.deiconify()
            self.change_window.lift()
            return
        profile = self.app.active_profile()
        if not profile or (profile.get("ad_account"), profile.get("ad_domain")) != (self.data.get("account"), self.data.get("site")):
            self.status.set("Seçili site için AdSense hesabı ve alan adı eşleştirilmeli.")
            return
        self.app.overview_tab.show_weekly(dates=dates, revenue=True)

    def show_scope(self):
        if self._scope_model is None:
            return None
        self.scope_dialog = report_scope.open_scope_dialog(
            self.app, self._scope_model, parent=self)
        return self.scope_dialog

    def show_requests(self):
        if self.app.busy:
            return
        if self.request_window is None:
            self.request_window = ad_requests_ui.RequestWindow(self)
        else:
            self.request_window.lift()

    def reset(self):
        if self.request_window is not None:
            self.request_window.close()
        if self.change_window is not None and self.change_window.winfo_exists():
            self.change_window.destroy()
        self.change_window = None
        self.data = None
        self.change_button.configure(state="disabled")
        self._scope_model = None
        self._result_status = None
        self.sample = False
        for tree in (self.policy, self.breakdown):
            tree.delete(*tree.get_children())
        self.summary.set("")
        self.status.set("Site değişti; raporları yeniden getirin.")

    def render(self, data, sample=False):
        self.reset()
        self.data = data
        self.sample = sample
        self._scope_model = report_scope.publisher_model(
            data, sample=sample, profile=self.app.active_profile())
        self.summary.set(data["comparison"])
        self.change_button.configure(state="normal" if data.get("periods") else "disabled")
        self._result_status = data["caption"] + "\nPolitika sorgusu UTC: " + data["fetched"] + "\n" + \
                              " | ".join(f"{k}: {v}" for k, v in data["statuses"].items())
        self.status.set(self._result_status)
        for tree, key in ((self.policy, "policy"), (self.breakdown, "breakdown")):
            for row in data[key]:
                tree.insert("", "end", values=self.display_row(row, key))

    def example(self):
        if not self.app.busy:
            self.render(demo(), sample=True)

    def load(self):
        if self.app.busy:
            return
        profile = self.app.active_profile()
        if not profile or not self.app.connected:
            self.status.set("Site profili seçin ve üst çubuktan Google'a bağlanın.")
            return
        access = resolve_resources(profile, self.app.props, self.app.sites, self.app.accts, self.app.ad_sites)
        if not access[2] or not access[3]:
            self.status.set("Seçili site için AdSense hesabı ve alan adı eşleştirilmeli.")
            return
        try:
            start, end = period(self.start.get(), self.end.get())
            validate_closed_period(end)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.reset()
        self.status.set("Raporlar getiriliyor...")
        self.app._set_busy(True)
        set_indeterminate(self.progress, True)
        for button in (self.load_button, self.demo_button):
            button.config(state="disabled")

        def worker():
            try:
                self.messages.put((True, collect(self.app.client, profile, access, start, end)))
            except Exception as exc:
                self.messages.put((False, f"Rapor alınamadı ({type(exc).__name__})."))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            ok, result = self.messages.get_nowait()
        except queue.Empty:
            pass
        else:
            self.app._set_busy(False)
            set_indeterminate(self.progress, False)
            for button in (self.load_button, self.demo_button):
                button.config(state="normal")
            if ok:
                self.render(result)
            else:
                self.status.set(result)
        self.after(100, self.poll)
