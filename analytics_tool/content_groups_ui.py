"""Local drill-down on the traffic tab's loaded, exact-URL page pairs."""
import tkinter as tk
from tkinter import font, messagebox, ttk

from . import content_groups
from .appearance import localize
from .layout import wrapped_label

TITLE = "İçerik grubu kayıpları"
HELP = ("Her satıra bir kural yazın. Aynı grup adıyla birden çok yol kullanılabilir.\n\n"
        "Rehber = /rehber\nRehber = /ipuclari\n\n"
        "/rehber kendi yolunu ve alt yolları, /rehber/ yalnız bu dizini, / yalnız ana sayfayı seçer. "
        "Büyük ve küçük harfler farklıdır. Kural mülk içindeki tüm hostlara uygulanır. "
        "Sorgu parametreleri kurala girmez. Tam URL’ler ayrı kalır.\n\n"
        "Birden çok gruba uyan URL yalnız Çakışan satırında sayılır. "
        "Eksik satır ve boş hücre hesap dışı kalır. Ölçülen sıfır hesaba katılır. "
        "Kayıp payı, iki dönemde de ölçülmüş URL’lerdeki brüt tıklama kaybı üzerinden hesaplanır. "
        "Brüt kayıp yoksa pay tanımsızdır. Kurallar diske kaydedilmez.")
COLUMNS = (("name", "Grup", 128), ("pairs", "Çift / URL", 92), ("before", "Önce", 64),
           ("after", "Sonra", 64), ("loss", "Kayıp", 64), ("gain", "Artış", 64),
           ("net", "Net", 64), ("share", "Kayıp payı", 96))


def share(loss, total, language):
    if not total:
        return "—"
    tenths = (loss * 1000 + total // 2) // total
    if loss and tenths == 0:
        return "<%0,1" if language == "tr" else "<0.1%"
    if loss < total and tenths == 1000:
        return ">%99,9" if language == "tr" else ">99.9%"
    if language == "tr":
        return f"%{tenths // 10},{tenths % 10}"
    return f"{tenths // 10}.{tenths % 10}%"


class GroupWindow(tk.Toplevel):
    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.tr = tab.app.tr
        self.rows = tab.rows
        self.source = tab.loaded_source
        self.prop, self.dates = tab.loaded_scope
        self.sample = tab.sample
        self.report = self.error = None
        root = tab.winfo_toplevel()
        self.transient(root)
        large_text = self.tk.call("tk", "scaling") >= 1.75
        # Keep the table and URL evidence usable after a resize at high DPI.
        width, height = (784, 600) if large_text else (660, 520)
        self.minsize(width, height)
        self.geometry(f"{min(1060, max(width, root.winfo_width()-32))}x{min(690, max(height, root.winfo_height()-40))}")
        self.bind("<Escape>", self.close)
        self.protocol("WM_DELETE_WINDOW", self.close)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text=TITLE, font=("Segoe UI", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Kapat", command=self.close).pack(side="right")
        ttk.Button(top, text="Kural bilgisi", command=lambda: messagebox.showinfo(
            self.tr(TITLE), self.tr(HELP), parent=self)).pack(side="right", padx=8)
        self.scope = wrapped_label(frame)
        self.scope.pack(fill="x", pady=(4, 8))
        wrapped_label(frame, text="Her satır bir kural · Grup adı = /yol · Örnek: Rehber = /rehber").pack(fill="x")
        editor = ttk.Frame(frame)
        editor.pack(fill="x", pady=4)
        self.rules = self.text_box(editor, 2 if large_text else 3)
        self.apply = ttk.Button(editor, text="Hesapla", command=self.calculate, style="Primary.TButton")
        self.apply.grid(row=0, column=2, padx=(8, 0))
        self.rules.bind("<Control-Return>", self.calculate)
        # Dynamic results must not be remembered as static translated widget captions.
        self.summary_value = tk.StringVar(self)
        self.summary = wrapped_label(frame, textvariable=self.summary_value, font=("Segoe UI", 11, "bold"))
        self.summary.pack(fill="x", pady=(4, 0))
        self.quality = tk.StringVar(self)
        wrapped_label(frame, textvariable=self.quality, style="Muted.TLabel").pack(fill="x", pady=(0, 8))
        pane = ttk.Frame(frame)
        pane.pack(expand=True, fill="both")
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(0, weight=3)
        pane.rowconfigure(1, weight=2)
        table = ttk.Frame(pane)
        table.grid(row=0, column=0, sticky="nsew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        tree = self.tree = ttk.Treeview(table, columns=[c[0] for c in COLUMNS], show="headings",
                                        selectmode="browse", height=5, style="Groups.Treeview")
        for key, label, width in COLUMNS:
            anchor = "w" if key == "name" else "e"
            tree.heading(key, text=label, anchor=anchor)
            tree.column(key, width=width, minwidth=width, anchor=anchor, stretch=key == "name")
        vertical = ttk.Scrollbar(table, command=tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        tree.bind("<<TreeviewSelect>>", self.detail)
        lower = ttk.Frame(pane)
        lower.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.body = self.text_box(lower, 4)
        self.body.configure(state="disabled")
        self._mv_relocalize = self.render
        if self.sample:
            self.rules.insert("1.0", self.tr("Rehber = /rehber\nTest = /testler"))
        self.rules.edit_modified(False)
        self.rules.bind("<<Modified>>", self.edited)
        localize(self, tab.app.ui_preferences["language"])
        if self.sample:
            self.calculate()
        self.rules.focus_set()

    def text_box(self, frame, height):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        p = self.tab.app.palette
        box = tk.Text(frame, width=1, height=height, wrap="word", padx=8, pady=4, font=("Segoe UI", 10),
                      background=p["surface"], foreground=p["text"], insertbackground=p["text"],
                      selectbackground=p["selected"], selectforeground=p["selected_text"],
                      relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=p["border"],
                      highlightcolor=p["accent"])
        scroll = ttk.Scrollbar(frame, command=box.yview)
        box.bind("<Tab>", lambda _: self.move_focus(box.tk_focusNext()))
        box.bind("<Shift-Tab>", lambda _: self.move_focus(box.tk_focusPrev()))
        box.configure(yscrollcommand=scroll.set)
        box.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return box

    @staticmethod
    def move_focus(target):
        target.focus_set()
        return "break"

    def close(self, event=None):
        self.withdraw()
        self.tab.groups_button.focus_set()

    def edited(self, event):
        if self.rules.edit_modified():
            self.rules.edit_modified(False)
            self.report = self.error = None
            self.render()

    def calculate(self, event=None):
        self.report = self.error = None
        self.rules.edit_modified(False)
        try:
            self.report = content_groups.analyze(self.rows, self.source, self.prop, self.dates,
                                                 self.rules.get("1.0", "end-1c"))
        except content_groups.RuleError as exc:
            self.error = exc.args[0]
        except ValueError:
            self.error = "scope"
        self.render()
        return "break"

    def render(self, language=None):
        tr = self.tr
        sample = tr("TEMSİLİ") + " · " if self.sample else ""
        self.title(sample + tr(TITLE))
        p0, p1, c0, c1 = self.dates
        if self.sample:
            label = tr("CSV · örnek dönemler")
        elif self.source == "google":
            label = tr("API · web · final · istenen dönemler (PT)")
        else:
            label = tr("CSV · mülk, tarihler ve filtreler kullanıcı beyanı")
        self.scope.configure(text=f"{sample}GSC · {label} · {self.prop}\n{p0} – {p1}  →  {c0} – {c1}")
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.quality.set("")
        if self.error is not None:
            warnings = {"scope": "Kapsam veya satırlar uyuşmuyor. Yeniden karşılaştırın.",
                        -1: "En çok 100 satır ve 32.768 karakter girin.",
                        0: "En az bir grup kuralı girin."}
            warning = warnings.get(self.error, "Geçersiz kural. Satır {line}")
            self.summary.configure(style="Alert.TLabel")
            self.summary_value.set(tr(warning).format(line=self.error))
        elif not self.report:
            self.summary.configure(style="Muted.TLabel")
            self.summary_value.set(tr("Karşılaştırmayı gruplamak için Hesapla’yı seçin."))
        else:
            report = self.report
            total = report.total
            counts = tuple(map(len, self.rows.period_urls))
            stats = tr("Satır {0} → {1} · Satır yok {2} → {3} · Boş tıklama {4} → {5}").format(
                *counts, *report.missing, *report.blanks)
            if report.blocked == "limit":
                note = tr("API satır sınırına ulaşıldı. Kısmi kapsam, katkı hesaplanmadı.")
            elif report.blocked:
                note = tr("API kapsamı doğrulanamadı. Yalnız URL sayıları gösterilir.")
            elif not total.totals:
                note = tr("İki dönemde de satır yok." if not self.rows else "Karşılaştırılabilir URL çifti yok.")
            else:
                t = total.totals
                note = tr("{0}/{1} URL · Tıklama {2} → {3} · Kayıp {4} · Artış {5} · Net {6:+}").format(
                    total.paired, len(self.rows), t.before, t.after, t.loss, t.gain, t.net)
            self.summary.configure(style="TLabel" if total.totals else "Alert.TLabel")
            self.summary_value.set(note)
            coverage = ("CSV’nin kırpılıp kırpılmadığı bilinmiyor." if self.source == "csv"
                        else "API yalnız üst satırları döndürebilir.")
            self.quality.set(stats + "\n" + tr(coverage) + " " + tr("Yalnız yüklü çiftler. Site toplamı gösterilmez."))
            for i, group in enumerate(report.groups):
                label = tr("Atanmamış") if group.name is None else (
                    tr("Çakışan") if not group.name else f"«{group.name}»")
                t = group.totals
                values = ("—",) * 6
                if t:
                    lang = self.tab.app.ui_preferences["language"]
                    values = (t.before, t.after, t.loss, t.gain, f"{t.net:+}", share(t.loss, total.totals.loss, lang))
                self.tree.insert("", "end", iid=str(i),
                                 values=(label, f"{group.paired}/{len(group.members)}", *values))
            iid = selected[0] if language and selected and self.tree.exists(selected[0]) else "0"
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
        self.fit_columns()
        self.detail()

    def fit_columns(self):
        # Leave room for translated headings, large counts and system DPI scaling.
        style = ttk.Style(self)
        heading = font.Font(self, font=style.lookup("Treeview.Heading", "font"))
        body = font.Font(self, font=style.lookup("Treeview", "font"))
        style.configure("Groups.Treeview", rowheight=max(26, body.metrics("linespace") + 4))
        rows = [self.tree.item(i, "values") for i in self.tree.get_children()]
        for index, (key, label, minimum) in enumerate(COLUMNS):
            widest = max((body.measure(row[index]) for row in rows), default=0)
            width = max(minimum, heading.measure(self.tr(label)) + 24, widest + 16)
            self.tree.column(key, width=width, minwidth=width)

    def detail(self, event=None):
        tr = self.tr
        selected = self.tree.selection()
        lines = []
        if self.report and selected:
            group = self.report.groups[int(selected[0])]
            lines.append(self.tree.item(selected[0], "values")[0])
            if not group.members:
                lines.append(tr("Bu kurala uyan URL yok."))
            for (url, old, new, delta), names in group.members:
                parts = []
                for value, urls in zip((old, new), self.rows.period_urls):
                    if url not in urls:
                        parts.append(tr("Satır yok"))
                    elif value is None:
                        parts.append(tr("Boş hücre"))
                    else:
                        parts.append("—" if self.report.blocked else str(value))
                change = f" ({delta:+})" if delta is not None and not self.report.blocked else ""
                conflict = " · " + " + ".join(names) if len(names) > 1 else ""
                lines.append(f"{parts[0]} → {parts[1]}{change} · {url}{conflict}")
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", "\n".join(lines))
        self.body.configure(state="disabled")
        self.body.yview_moveto(0)
