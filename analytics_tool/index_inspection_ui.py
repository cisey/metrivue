"""Shared single-URL inspection dialog; no automatic or bulk requests."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from .index_inspection import detail, inspect, verified_property
from .appearance import apply_palette
from .diagnostics import failure


def open_inspection(app, url, source_property=None):
    if app.busy or app.traffic_tab.busy or not url:
        return
    if not app.connected:
        messagebox.showinfo("Google dizin durumu", "Önce Google'a bağlanın.", parent=app)
        return
    try:
        prop = verified_property(app.active_profile(), app.sites, url, source_property)
    except ValueError as exc:
        messagebox.showinfo("Google dizin durumu", str(exc), parent=app)
        return
    window = tk.Toplevel(app)
    window.title("Google dizin durumu")
    window.geometry("760x480")
    window.transient(app)
    window.grab_set()
    text = tk.Text(window, wrap="word", padx=12, pady=12)
    text.pack(fill="both", expand=True, padx=10, pady=10)
    bar = ttk.Frame(window)
    bar.pack(fill="x", padx=10, pady=(0, 10))
    progress = ttk.Progressbar(bar, mode="indeterminate")
    progress.pack(side="left", fill="x", expand=True)
    def show(message):
        text.config(state="normal")
        text.delete("1.0", "end")
        text.insert("end", message)
        text.config(state="disabled")
    def copy():
        window.clipboard_clear()
        window.clipboard_append(text.get("1.0", "end-1c"))
    ttk.Button(bar, text="Kopyala", command=copy).pack(side="left", padx=5)
    ttk.Button(bar, text="Kapat", command=window.destroy).pack(side="right")
    show("Google dizin kaydı sorgulanıyor…\n" + url)
    apply_palette(window, app.ui_preferences["theme"])
    app._set_busy(True)
    progress.start(15)
    results = queue.Queue()
    client = app.client
    language = app.ui_preferences["language"]
    def worker():
        try:
            results.put((inspect(client, prop, url, language), None))
        except Exception as exc:
            failure("google.index", exc)
            code = getattr(getattr(exc, "resp", None), "status", None)
            if code == 429:
                msg = "Google kota sınırı. Daha sonra tekrar deneyin."
            elif code in (401, 403):
                msg = "Google erişim veya kota hatası. Mülk iznini ve API kotasını kontrol edin."
            else:
                msg = "Google dizin kaydı alınamadı." + (f" (HTTP {code})" if code else "")
            results.put((None, msg))
    def poll():
        try:
            record, error = results.get_nowait()
        except queue.Empty:
            app.after(100, poll)
            return
        app._set_busy(False)
        if record:
            app.index_records[(prop, url)] = record
            app.overview_tab.reset()
        if window.winfo_exists():
            progress.stop()
            show(detail(record) if record else error + "\nDizin durumu bilinmiyor.")
    threading.Thread(target=worker, daemon=True).start()
    app.after(100, poll)
