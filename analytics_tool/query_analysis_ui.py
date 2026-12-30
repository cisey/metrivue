"""Read-only query detail dialog, explicit source and period."""
import tkinter as tk
from tkinter import ttk

from .appearance import apply_palette, localize
from .layout import wrapped_label
from . import report_scope
from .query_analysis import NOTICE, values
from . import query_mix, search_change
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
    if rows:
        tree.selection_set("0")
        tree.focus("0")
    show_diagnosis()
    dialog.scope_panel = report_scope.ScopePanel(
        frame, report_scope.query_model(url, dates, rows, counts, sample=sample), tr=app.tr, height=3)
    dialog.scope_panel.pack(fill="x", pady=(2, 2))
    actions = ttk.Frame(frame)
    actions.pack(side="bottom", before=table, fill="x", pady=(6, 0))
    ttk.Button(actions, text="Kapat", command=dialog.destroy).pack(side="right")

    def open_mix():
        if sample:
            result = query_mix.example()
        else:
            prop = (app.active_profile() or {}).get("sc")
            tab = app.traffic_tab
            if tab.sample or tab.loaded_source != "google" or tab.loaded_scope != (prop, dates):
                prop = None
            result = query_mix.for_view(rows, prop, url, dates, counts)
        show_mix(dialog, app, result, dates, sample)

    dialog.mix_button = ttk.Button(actions, command=open_mix)
    dialog.mix_button.pack(side="left")

    def relocalize(language):
        show_diagnosis()
        dialog.mix_button.configure(text=mix_title(language, sample))

    dialog._mv_relocalize = relocalize
    apply_palette(dialog, app.ui_preferences["theme"])
    localize(dialog, app.ui_preferences["language"])
    return dialog


def mix_title(language, sample):
    if sample:
        return "CTR · Simpson example" if language == "en" else "CTR · Simpson örneği"
    return "CTR breakdown" if language == "en" else "CTR ayrıştırması"


def mix_text(result, language):
    en = language == "en"

    def tr(turkish, english):
        return english if en else turkish

    lines = []
    if result.counts:
        lines.append(tr(f"{result.common} ortak sorgu · Dönen sorgu sayısı ",
                        f"{result.common} shared queries · Returned queries ")
                     + f"{result.counts[0]} → {result.counts[1]}")
        coverage = [f"{n}/{d} ({100*n/d:.2f}%)" for n, d in zip(result.included, result.observed)]
        lines.append(tr("Ortak / dönen gösterimler  ", "Shared / returned impressions  ") + " → ".join(coverage))
    if result.status == "ok":
        def rates(pair):
            return " → ".join(f"{float(r * 100):.4f}%" for r in pair)

        # Round in units of 0.0001 percentage points. Keep the displayed sum exact.
        net = round(result.net * 1_000_000)
        within = round(result.within * 1_000_000)
        lines.extend(["", tr("Ortak sorgularda CTR", "Observed shared CTR") + "   " + rates(result.rates),
                      tr("Sabit ağırlıkla CTR", "Fixed-mix CTR") + "   " + rates(result.fixed),
                      "", tr("Ağırlık etkisi + sorgu içi etki = net fark (yüzde puan)",
                             "Weight effect + within-query effect = net change (percentage points)"),
                      f"{(net-within)/10000:+.4f}  +  ({within/10000:+.4f})  =  {net/10000:+.4f}"])
        if result.net * result.within < 0:
            lines.append(tr("Yön tersine döndü. Gösterim dağılımı sabitken CTR diğer yönde değişti.",
                            "Direction reversed. With impression shares held fixed, CTR moved the other way."))
        lines.extend(["", tr(
            "CTR = tıklama / gösterim. Ağırlık = sorgunun ortak gösterimlerdeki payı. "
            "Sorgu içi etki, her CTR farkının iki dönemdeki ortalama ağırlığıyla çarpımlarının toplamıdır. "
            "Ağırlık etkisi, pay farklarının ortalama CTR ile çarpımlarının toplamıdır. Yuvarlama farkı bu terime eklenir.",
            "CTR = clicks / impressions. Weight = query share of shared impressions. "
            "Sum each CTR change times its mean weight across periods for the within-query effect. "
            "Sum share changes times mean CTR for the weight effect, which absorbs display rounding.")])
    else:
        lines.extend(["", tr("Ayrıştırma yapılamadı.", "Breakdown unavailable."), {
            "scope": tr("Kapsam doğrulanamadı veya kaynak uyarılı.", "Unverified scope or source warning."),
            "limit": tr("Satır sınırına ulaşıldı.", "Row limit reached."),
            "empty": tr("Bir dönemde veri yok.", "No rows for at least one period."),
            "invalid": tr("Eksik veya tutarsız ölçüm ya da sıfır gösterim.",
                          "Missing or inconsistent data, or zero impressions."),
            "coverage": tr("Ortak kapsam yetersiz.", "Insufficient overlap."),
        }[result.status]])
    n, i, pct = query_mix.MIN_COMMON, query_mix.MIN_IMPRESSIONS, query_mix.MIN_SHARE
    lines.extend(["", tr(
        f"Eşikler · En az {n} ortak sorgu, her dönemde en az {i} ortak gösterim ve dönen gösterimlerin en az %{pct}’i.",
        f"Guards · At least {n} shared queries, {i} shared impressions and {pct}% of returned impressions in each period."),
        tr("Yalnız iki dönemde dönen ortak sorgular. Tek dönemlik, anonim ve eksik sorgular sıfır sayılmaz. "
           "Sayfa veya mülk toplamı değildir. Gözlem, neden göstermez.",
           "Only queries returned in both periods. One-sided, anonymous and missing queries are never zeros. "
           "Not page or property totals. Observational only, no causal inference.")])
    return "\n".join(lines)


def show_mix(parent, app, result, dates, sample):
    window = tk.Toplevel(parent)
    window.transient(parent)
    window.geometry(f"{min(680, app.winfo_screenwidth()-40)}x{min(480, app.winfo_screenheight()-90)}")
    frame = ttk.Frame(window, padding=12)
    frame.pack(fill="both", expand=True)

    def close(event=None):
        window.destroy()
        parent.grab_set()
        parent.mix_button.focus_set()

    ttk.Button(frame, text="Kapat", command=close).pack(side="bottom", anchor="e", pady=(6, 0))
    view = tk.Text(frame, wrap="word", font="TkDefaultFont", padx=10, pady=8, spacing3=4, exportselection=False)
    scroll = ttk.Scrollbar(frame, command=view.yview)
    scroll.pack(side="right", fill="y")
    view.configure(yscrollcommand=scroll.set)
    view.pack(fill="both", expand=True)

    def render(language):
        window.title(mix_title(language, sample))
        if sample:
            heading = ("SYNTHETIC · Separate from the table" if language == "en" else "TEMSİLİ · Tablodan bağımsız")
            heading += "\nA   90/900 → 11/100     B   1/100 → 18/900"
        else:
            heading = f"GSC · web · {dates[0]} – {dates[1]} / {dates[2]} – {dates[3]}"
        view.configure(state="normal")
        view.delete("1.0", "end")
        view.insert("end", heading + "\n\n" + mix_text(result, language))
        view.configure(state="disabled")

    window._mv_relocalize = render
    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", close)
    apply_palette(window, app.ui_preferences["theme"])
    localize(window, app.ui_preferences["language"])
    window.grab_set()
    view.focus_set()
