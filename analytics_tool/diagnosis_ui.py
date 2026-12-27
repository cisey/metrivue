"""One local snapshot view for selected audits and exact-URL monitor history."""
import tkinter as tk
from tkinter import messagebox, ttk

from . import diagnosis
from .appearance import localize
from .technical_diff import timeline, report, save_report


def show(parent, url, rows, sample, folder, *, audit=False, add_to_monitor=None):
    app = parent.app
    tr = app.tr
    scans = timeline(rows, url)
    times = list(scans)
    if not times:
        messagebox.showinfo(tr(diagnosis.TITLE), tr("Geçerli ve benzersiz tarama zamanı bulunamadı."), parent=parent)
        return
    window = tk.Toplevel(parent)
    window.transient(parent.winfo_toplevel())
    window.geometry(f"{min(840, parent.winfo_screenwidth()-40)}x{min(640, parent.winfo_screenheight()-100)}")
    frame = ttk.Frame(window, padding=10)
    frame.pack(fill="both", expand=True)
    controls = ttk.Frame(frame)
    if not audit:
        controls.pack(fill="x")
    controls.columnconfigure(1, weight=1)
    before, after = [ttk.Combobox(controls, state="readonly", width=25) for _ in range(2)]
    for row, (label, combo) in enumerate((("Önce", before), ("Sonra", after))):
        ttk.Label(controls, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        combo.grid(row=row, column=1, sticky="ew", pady=2)
    before.configure(values=times[:-1] or times)
    before.current(max(0, len(times) - 2))
    palette = app.palette
    body = tk.Text(frame, wrap="word", background=palette["surface"], foreground=palette["text"],
                   selectbackground=palette["selected"], selectforeground=palette["selected_text"],
                   padx=12, pady=8, relief="flat", font=("Segoe UI", 10), spacing3=2)

    def render(event=None):
        later = times[before.current()+1:]
        after.configure(values=later)
        if not later:
            after.set(tr("İkinci tarama kaydı yok"))
            after.configure(state="disabled")
        elif after.get() not in later:
            after.current(len(later) - 1)
        previous = scans[before.get()] if later else None
        current = scans[after.get()] if later else scans[before.get()]
        timespan = before.get() + (" → " + after.get() if later else "")
        heading = (tr("TEMSİLİ") + " · " if sample else "") + tr(diagnosis.TITLE)
        window.title(heading)
        body.configure(state="normal")
        body.delete("1.0", "end")
        palette = app.palette
        for tag, role in (("heading", "accent"), ("finding", "bad"),
                          ("uncertain", "warn"), ("clear", "good")):
            body.tag_configure(tag, font=("Segoe UI", 11, "bold"), foreground=palette[role], spacing1=6)
        body.insert("end", heading + "\n", "heading")
        body.insert("end", url + "\n")
        if not (audit and sample):
            body.insert("end", f"UTC {timespan}\n")
        body.insert("end", tr(diagnosis.SCOPE) + "\n")
        if len(rows) != len(times):
            body.insert("end", tr("Geçersiz veya çakışan zamanlar dışarıda bırakıldı.") + "\n", "uncertain")
        for tag, line in diagnosis.explain(current, tr, previous):
            body.insert("end", line + "\n", tag)
        if not sample:
            body.insert("end", "\n" + tr(diagnosis.START if audit else diagnosis.RECHECK) + "\n")
        if previous:
            body.insert("end", "\n")
            body.mark_set("raw", "end-1c")
            body.mark_gravity("raw", "left")
            body.insert("end", report(previous, current, tr, sample))
            body.tag_add("heading", "raw", "raw lineend")
        body.configure(state="disabled")
        body.yview_moveto(0)

    def save():
        try:
            path = save_report(folder, body.get("1.0", "end-1c"), sample)
        except OSError as exc:
            messagebox.showerror(tr("Rapor kaydedilemedi"), str(exc), parent=window)
            return
        app.overview_tab.refresh_library()
        messagebox.showinfo(window.title(), str(path), parent=window)

    actions = ttk.Frame(frame)
    actions.pack(side="bottom", fill="x")
    ttk.Button(actions, text="Kapat", command=window.destroy).pack(side="right")
    ttk.Button(actions, text="Yerel Markdown kaydet", command=save).pack(side="left")
    if len(times) > 1:
        ttk.Button(actions, text="Teknik karşılaştırma", command=lambda: body.yview("raw")).pack(side="left", padx=6)
    if add_to_monitor and not sample:
        ttk.Button(actions, text="Takip listesine ekle", command=add_to_monitor,
                   style="Primary.TButton").pack(side="left", padx=6)
    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Control-s>", lambda _: save())
    scroll = ttk.Scrollbar(frame, command=body.yview)
    scroll.pack(side="right", fill="y", pady=8)
    body.configure(yscrollcommand=scroll.set)
    body.pack(fill="both", expand=True, pady=8)
    for combo in (before, after):
        combo.bind("<<ComboboxSelected>>", render)
    window._mv_relocalize = render
    localize(window, app.ui_preferences["language"])
    return window
