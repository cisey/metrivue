"""One confirmed request batch, no report, history or export integration."""
from datetime import date
from threading import Event, Thread
import tkinter as tk
from tkinter import messagebox, ttk

from . import search_surfaces as model
from .appearance import apply_palette, localize
from .config import RANGES
from .formatting import resolve_range, sc_safe_range
from .layout import wrapped_label


def selection(app):
    if not app.connected or app.busy or app.traffic_tab.busy or not app.var_cmp.get():
        return None
    site = app.sites.get(app.cb_site.get())
    profile = app.active_profile()
    if not model.valid_property(site) or (profile is not None and profile.get("sc") != site):
        return None
    label = app.cb_range.get()
    if label not in RANGES or app.client.sc is None:
        return None
    try:
        current = resolve_range(label, app.e_start.get(), app.e_end.get())
        windows = model.periods(*sc_safe_range(label, *current))
    except (ValueError, OverflowError):
        return None
    return app.client.sc, site, windows


def start(app):
    existing = getattr(app, "surface_window", None)
    if existing and existing.winfo_exists():
        existing.lift()
    elif not app.busy and not app.traffic_tab.busy:
        app.surface_window = SurfaceWindow(app)


def worker(queue, dialog, scope, stop):
    try:
        result = model.compare(*scope, stop)
    except Exception:
        result = None
    queue.put(("surfaces", dialog, result))


class SurfaceWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.scope = selection(app)
        self.stop = Event()
        self.running = self.sample = False
        self.result = None
        self.transient(app)
        self.geometry(f"{min(750, self.winfo_screenwidth()-40)}x{min(540, self.winfo_screenheight()-90)}")
        self.minsize(550, 430)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _: self.close())
        box = ttk.Frame(self, padding=10)
        box.pack(fill="both", expand=True)
        actions = ttk.Frame(box)
        actions.pack(side="bottom", fill="x", pady=(6, 0))
        self.fetch = ttk.Button(actions, command=self.confirm, style="Primary.TButton")
        self.fetch.pack(side="left")
        self.demo = ttk.Button(actions, command=self.example)
        self.demo.pack(side="left", padx=6)
        self.dismiss = ttk.Button(actions, command=self.close)
        self.dismiss.pack(side="right")
        self.summary = wrapped_label(box, text="")
        self.summary.pack(fill="x", pady=(0, 6))
        self.note = wrapped_label(box, text="")
        self.note.pack(side="bottom", fill="x", pady=(6, 0))
        table = ttk.Frame(box)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("source", "metric", "a", "b", "delta"), show="headings", height=6)
        for key, width in zip(self.tree["columns"], (92, 110, 107, 107, 107)):
            self.tree.column(key, width=width, minwidth=86, anchor="e" if key in ("a", "b", "delta") else "w")
        for side, orient, view in (("bottom", "horizontal", "x"), ("right", "vertical", "y")):
            bar = ttk.Scrollbar(table, orient=orient, command=getattr(self.tree, view+"view"))
            bar.pack(side=side, fill=view)
            self.tree.configure(**{view+"scrollcommand": bar.set})
        self.tree.pack(fill="both", expand=True)
        self._mv_relocalize = self.render
        apply_palette(self, app.ui_preferences["theme"])
        localize(self, app.ui_preferences["language"])
        self.grab_set()
        self.focus_set()

    def close(self):
        self.stop.set()
        self.app.surface_window = None
        self.scope = self.result = None
        self.destroy()

    def example(self):
        if not self.running:
            self.sample = True
            self.result = model.SAMPLE
            self.render(self.language)

    def confirm(self):
        if self.running or not self.scope or self.sample or self.result is not None:
            return
        if self.scope != selection(self.app):
            self.scope = None
            self.render(self.language)
            return
        prompt = "GSC · " + self.scope[1] + "\n" + self.summary.cget("text").split("\n", 1)[1] + "\n\n" + self.tr(
            "Bu mülk için Google’a en fazla 4 salt okunur Search Console sorgusu gönderilsin mi?",
            "Send up to 4 read-only Search Console queries to Google for this property?")
        if not messagebox.askyesno(self.title(), prompt, parent=self, default="no"):
            return
        if not self.scope or self.scope != selection(self.app):
            return
        self.running = True
        self.app._set_busy(True)
        self.render(self.language)
        try:
            Thread(target=worker, args=(self.app.q, self, self.scope, self.stop), daemon=True).start()
        except RuntimeError:
            self.finish(None)

    def finish(self, result):
        if not self.running:
            return
        self.running = False
        self.app._set_busy(False)
        if self.stop.is_set() or not self.winfo_exists():
            return
        if result is None or self.scope != selection(self.app):
            self.scope = None
        else:
            self.result = result
        self.render(self.language)

    def tr(self, tr, en):
        return en if self.language == "en" else tr

    def render(self, language):
        self.language = language
        t = self.tr
        self.title("Search Console · Web / Discover")
        self.fetch.configure(text=t("Karşılaştır…", "Compare…"), state="normal" if
                             self.scope and not self.running and self.result is None else "disabled")
        self.demo.configure(text=t("Yerel örnek", "Local sample"),
                            state="disabled" if self.running or self.result is not None else "normal")
        self.dismiss.configure(text=t("Durdur ve kapat", "Stop and close") if self.running else t("Kapat", "Close"))
        if self.sample:
            header = t("TEMSİLİ · Yerel örnek", "SAMPLE · Local example")
            windows = ((date(2025, 1, 1), date(2025, 1, 7)), (date(2025, 1, 8), date(2025, 1, 14)))
        elif self.scope:
            _, site, windows = self.scope
            header = "GSC · " + (site if len(site) <= 70 else site[:67] + "…")
            if self.running:
                header += t(" · Alınıyor…", " · Loading…")
        else:
            header = t("Karşılaştırma hazır değil. Ayrıntılı raporlarda Google’a bağlanın, GSC mülkünü seçin, "
                       "önceki dönem karşılaştırmasını açın ve geçerli tarih seçin. Sonra bu pencereyi yeniden açın.",
                       "Not ready. In Detailed reports connect Google, select a GSC property, enable previous period "
                       "comparison and choose valid dates. Then reopen this window.")
            windows = None
        if windows:
            for label, (a, b) in zip((t("Önceki", "Previous"), t("Güncel", "Current")), windows):
                header += f"\n{label}   {a} → {b}  PT"
        self.summary.configure(text=header)
        self.note.configure(text=t(
            "GSC · final · byPage · Pasifik tarihleri. En fazla 90 gün, 4 gün gecikme payı. "
            "Toplamlar her günün kapsamını kanıtlamaz. Discover gösterim eşiği nedeniyle veri olmayabilir. "
            "— bilinmiyor. CTR farkı yüzde puandır. GA4 oturumlarıyla eşdeğer değildir. "
            "Site trafiği toplamı veya neden çıkarılamaz.",
            "GSC · final · byPage · Pacific dates. Up to 90 days with a 4-day lag buffer. "
            "Totals cannot verify every day. Discover data may be absent below its impression threshold. "
            "— unknown. CTR change in percentage points. These are not GA4 sessions. "
            "No site traffic total or cause can be inferred."))
        for key, name in zip(self.tree["columns"], (t("Kaynak", "Source"), t("Ölçüm", "Metric"),
                             t("Önceki", "Previous"), t("Güncel", "Current"), t("Fark", "Change"))):
            self.tree.heading(key, text=name)
        self.tree.delete(*self.tree.get_children())
        if self.result is None:
            return
        for source, pair in self.result.items():
            for key, name, delta in zip(("clicks", "impressions", "ctr"),
                    (t("Tıklama", "Clicks"), t("Gösterim", "Impressions"), "CTR"), model.changes(*pair)):
                values = [getattr(row, key, None) for row in pair]
                cells = ["—" if v is None else f"{v:.2%}" if key == "ctr" else str(v) for v in values]
                diff = "—" if delta is None else f"{delta:+.2f} pp" if key == "ctr" else f"{delta:+d}"
                self.tree.insert("", "end", iid=source+key, values=(source.title(), name, *cells, diff))
