"""Read-only query detail dialog, explicit source and period."""
import tkinter as tk
from tkinter import ttk

from .appearance import apply_palette, localize
from .layout import wrapped_label
from . import report_scope
from .query_analysis import NOTICE, values
from . import search_change
from .traffic_loss import GOOGLE_LIMIT


def show_queries(app, url, dates, rows, counts, sample=False):
    dialog = tk.Toplevel(app)
    dialog.title(app.tr("Arama sorguları"))
    dialog.transient(app)
    dialog.grab_set()
    dialog.geometry(f"{min(880, app.winfo_screenwidth()-40)}x{min(520, app.winfo_screenheight()-90)}")
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    wrapped_label(frame, text=url).pack(fill="x")
    wrapped_label(frame, text=f"{dates[0]} – {dates[1]} / {dates[2]} – {dates[3]}").pack(fill="x")
    prefix = app.tr("TEMSİLİ — CSV'den çıkarılmadı; Google isteği yok.") if sample else app.tr("Search Console · web")
    limit_note = (" · 5.000 satır sınırına ulaşıldı; sonuçlar eksik olabilir"
                  if not sample and any(c >= GOOGLE_LIMIT for c in counts) else "")
    wrapped_label(frame, text=f"{prefix} · {counts[0]} / {counts[1]}{limit_note}").pack(fill="x")
    wrapped_label(frame, text=app.tr(NOTICE)).pack(fill="x", pady=4)
    if not rows:
        ttk.Label(frame, text="Sorgu satırı dönmedi; sıfır varsayılmadı.").pack(anchor="w")
    table = ttk.Frame(frame)
    table.pack(fill="both", expand=True)
    ttk.Label(frame, text="Önceki → Sonraki (Fark)").pack(anchor="w")
    cols = ("query", "clicks", "impressions", "ctr", "position")
    labels = ("Sorgu", "Tıklama", "Gösterim", "CTR", "Ort. sıra")
    tree = ttk.Treeview(table, columns=cols, show="headings", height=8)
    for col, label in zip(cols, labels):
        anchor = "w" if col == "query" else "e"
        tree.heading(col, text=label, anchor=anchor)
        tree.column(col, width=220 if col == "query" else 185, stretch=False, anchor=anchor)
    for index, row in enumerate(rows):
        query, *metrics = values(row, "—")
        compact = [f"{metrics[i]} → {metrics[i+1]} ({metrics[i+2]})" for i in range(0, len(metrics), 3)]
        tree.insert("", "end", iid=str(index), values=(query, *compact))
    vs = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
    hs = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    table.rowconfigure(0, weight=1)
    table.columnconfigure(0, weight=1)
    diagnosis = tk.StringVar(dialog)
    diagnosis_label = ttk.Label(frame, textvariable=diagnosis, wraplength=780, style="Muted.TLabel")
    diagnosis_label.pack(fill="x", pady=3)
    frame.bind("<Configure>", lambda e: diagnosis_label.configure(wraplength=max(280, e.width-20)), add="+")
    def show_diagnosis(event=None):
        selected = tree.selection()
        if not selected:
            result = search_change.Analysis(search_change.PENDING)
        elif not sample and not getattr(rows, "diagnosis_verified", False):
            result = search_change.Analysis(search_change.SCOPE)
        else:
            result = search_change.compare_values(*rows[int(selected[0])][1:3], ctr_percent=False)
        values_ = search_change.rows(result, app.tr)
        diagnosis.set(app.tr(search_change.QUERY_NOTICE) + " · " + app.tr(result.status) + " · " +
                      " | ".join(f"{row[0]}: {row[-1]}" for row in (values_[0], values_[1], values_[-1])) +
                      "\n" + app.tr(search_change.NOTICE))
    tree.bind("<<TreeviewSelect>>", show_diagnosis)
    dialog._mv_relocalize = lambda language: show_diagnosis()
    if rows:
        tree.selection_set("0")
        tree.focus("0")
    show_diagnosis()
    dialog.scope_panel = report_scope.ScopePanel(
        frame, report_scope.query_model(url, dates, rows, counts, sample=sample), tr=app.tr, height=3)
    dialog.scope_panel.pack(fill="x", pady=(2, 2))
    ttk.Button(frame, text="Kapat", command=dialog.destroy).pack(anchor="e", pady=(6, 0))
    apply_palette(dialog, app.ui_preferences["theme"])
    localize(dialog, app.ui_preferences["language"])
    return dialog
