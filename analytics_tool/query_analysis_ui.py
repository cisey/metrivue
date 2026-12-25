"""Read-only query detail dialog, explicit source and period."""
import tkinter as tk
from tkinter import ttk

from .appearance import apply_palette, localize
from .layout import wrapped_label
from .query_analysis import NOTICE, values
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
    for row in rows:
        query, *metrics = values(row, "—")
        compact = [f"{metrics[i]} → {metrics[i+1]} ({metrics[i+2]})" for i in range(0, len(metrics), 3)]
        tree.insert("", "end", values=(query, *compact))
    vs = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
    hs = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    table.rowconfigure(0, weight=1)
    table.columnconfigure(0, weight=1)
    ttk.Button(frame, text="Kapat", command=dialog.destroy).pack(anchor="e", pady=(6, 0))
    apply_palette(dialog, app.ui_preferences["theme"])
    localize(dialog, app.ui_preferences["language"])
    return dialog
