"""Local preview detached from bulk SEO reports, saves and network clients."""
import tkinter as tk
from tkinter import ttk

from .appearance import apply_palette, localize
from .layout import wrapped_label
from .link_removal import simulate


def title(language, sample):
    if sample:
        return "Example link removal" if language == "en" else "Örnek bağlantı kaldırma"
    return "Simulate link removal" if language == "en" else "Bağlantı kaldırmayı dene"


class RemovalWindow(tk.Toplevel):
    def __init__(self, parent, graph):
        super().__init__(parent)
        self.transient(parent)
        self.graph = graph
        self.sample = parent.sample
        self.preview = None
        self.geometry(f"{min(760, self.winfo_screenwidth()-40)}x{min(560, self.winfo_screenheight()-90)}")
        self.minsize(540, 410)
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        self.scope = wrapped_label(frame, text="")
        self.scope.pack(fill="x", pady=(0, 5))
        form = ttk.Frame(frame)
        form.pack(fill="x")
        self.labels, self.boxes = [], []
        self.nodes = sorted(graph.edges)
        self.sources = [n for n in self.nodes if graph.edges[n]]
        self.targets = ()
        for col, values in enumerate((self.nodes, self.sources, ())):
            form.columnconfigure(col, weight=1)
            label = ttk.Label(form)
            label.grid(row=0, column=col, sticky="w")
            box = ttk.Combobox(form, state="readonly", width=7, values=values)
            box.grid(row=1, column=col, sticky="ew", padx=(0, 6))
            box.bind("<<ComboboxSelected>>", self.changed)
            self.labels.append(label)
            self.boxes.append(box)
        self.run_button = ttk.Button(form, command=self.run, state="disabled")
        self.run_button.grid(row=1, column=3)
        bottom = ttk.Frame(frame)
        bottom.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(bottom, text="Kapat", command=self.destroy).pack(side="right")
        self.info = ttk.Button(bottom, command=self.explain)
        self.info.pack(side="left")
        self.status = wrapped_label(frame, text="")
        self.status.pack(fill="x", pady=6)
        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, show="headings", columns=("id", "depth", "incoming", "change"), height=7)
        for col, width in zip(self.tree["columns"], (60, 133, 135, 200)):
            self.tree.column(col, width=width, minwidth=50, stretch=True)
        scroll = ttk.Scrollbar(table, command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _: self.destroy())
        self._mv_relocalize = self.render
        apply_palette(self, parent.app.ui_preferences["theme"])
        localize(self, parent.app.ui_preferences["language"])

    def changed(self, event):
        self.preview = None
        if event.widget is self.boxes[1]:
            self.targets = self.graph.edges.get(self.value(1), ())
            self.boxes[2].set("")
            self.boxes[2].configure(values=self.targets)
        self.run_button.configure(state="normal" if all(b.current() >= 0 for b in self.boxes) else "disabled")
        self.render(self.language)

    def value(self, index):
        pos = self.boxes[index].current()
        if pos >= 0:
            return (self.nodes, self.sources, self.targets)[index][pos]

    def run(self):
        self.preview = simulate(self.graph, *(self.value(i) for i in range(3)))
        self.render(self.language)

    def tr(self, tr, en):
        return en if self.language == "en" else tr

    def explain(self):
        from tkinter import messagebox
        messagebox.showinfo(self.title(), self.tr(
            "Tek bir kaynak → hedef ilişkisi kaldırılır. Tekrarlar tek sayılır. Başlangıç derinliği 0, "
            "her bağlantı 1 adımdır. — bu grafikte yol yok demektir. Gelen sayısı farklı kaynak sayfası sayısıdır. "
            "Kendine bağlantı sayılmaz. Başlangıç, sıfır gelen adaylarından çıkarılır. "
            "Erişilemeyen döngülerde hâlâ gelen bağlantı olabilir.\n\n"
            "Yalnız aynı kökenden doğrudan HTTP 200, tam HTML ve kırpılmamış bağlantı listeleri alınır. "
            "Yönlendirmeler izlenmez. Eksik sayfalar alternatif yolları gizleyebilir. "
            "Site değişmez. Google taraması ve SEO etkisi bilinmiyor.",
            "Remove one source → target relationship. Repeated links count once. The root is at depth 0, "
            "each link adds one step. — means no path in this graph. Inbound counts distinct other pages. "
            "Self-links do not count. The root is excluded from zero-inbound candidates. "
            "Unreachable cycles may still have inbound links.\n\n"
            "Only same-origin direct HTTP 200, complete HTML and untruncated link lists qualify. "
            "Redirects are not followed. Missing pages may hide alternate paths. "
            "No site changes. Google crawling and SEO impact remain unknown."), parent=self)

    def render(self, language):
        self.language = language
        tr, g, p = self.tr, self.graph, self.preview
        self.title(title(language, self.sample))
        self.info.configure(text=tr("Yöntem ve sınırlar", "Method and limits"))
        self.run_button.configure(text=tr("Önizle", "Preview"))
        for label, texts in zip(self.labels, (("Başlangıç", "Root"), ("Kaynak", "Source"), ("Hedef", "Target"))):
            label.configure(text=tr(*texts))
        if self.sample:
            scope = tr("TEMSİLİ · Tablodan bağımsız. 1 → 2 kısa yolu, 2 → 5 döngü girişini kaldırır.",
                       "SAMPLE · Separate from the table. 1 → 2 removes a shortcut, 2 → 5 the entrance to a cycle.")
        else:
            scope = tr("Yüklü gözlem · № İç bağlantılar tablosundaki satırdır.",
                       "Loaded observations · № is the row in Internal links.")
            if g.dates:
                scope += f"\nUTC {min(g.dates.values())} → {max(g.dates.values())}"
            scope += "\n" + tr("Dahil / hariç", "Included / excluded") + f"  {len(g.edges)} / {g.excluded}"
            scope += tr(" · Yönlendirme / kırpılmış", " · Redirected / capped") + f"  {g.redirected} / {g.truncated}"
            scope += tr(" · Dışarıda kalan bağlantı", " · Omitted links") + f"  {g.outside_links}"
        if g.partial:
            scope += "\n" + tr("Kısmi grafik. Eksik yollar bilinmiyor.", "Partial graph. Missing paths are unknown.")
        self.scope.configure(text=scope)
        for col, label in zip(self.tree["columns"], ("№", tr("Derinlik", "Depth"), tr("Gelen", "Inbound"),
                                                    tr("Önce → sonra", "Before → after"))):
            self.tree.heading(col, text=label)
        self.tree.delete(*self.tree.get_children())
        if not p:
            if g.limited:
                message = tr("2.000 sayfa sınırı aşıldı. Simülasyon yok.", "2,000-page limit exceeded. No simulation.")
            elif not self.sources:
                message = tr("Doğrulanmış bağlantı yok. Sonuç bilinmiyor.", "No verified edge. Result unknown.")
            else:
                message = tr("Üç satır numarasını seçin. Yalnız gözlenen grafik değişimi gösterilir.",
                             "Choose three row numbers. The preview covers the observed graph only.")
            self.status.configure(text=message)
            return
        a, b = p.before, p.after
        lost, deeper, zero = p.lost, p.deeper, p.new_zero
        summary = tr("Yalnız bu grafikte · Erişilen", "This graph only · Reachable")
        summary += f"  {len(a.depth)} → {len(b.depth)}"
        summary += tr(" · Geleni olmayan", " · Zero inbound") + f"  {len(a.zero)} → {len(b.zero)}"
        summary += "\n" + tr("Yeni erişilemeyen", "Newly unreachable") + f"  {len(lost)}"
        summary += tr(" · Derinleşen", " · Deeper") + f"  {len(deeper)}"
        summary += tr(" · Yeni sıfır gelen", " · Newly zero inbound") + f"  {len(zero)}"
        if p.source == p.target:
            summary += "\n" + tr("Kendine bağlantı. Gelen sayısına dahil değildir.", "Self-link. Excluded from inbound counts.")
        self.status.configure(text=summary)
        affected = lost | zero | deeper
        for n in sorted(self.nodes, key=lambda i: (i != p.target, i not in affected, i)):
            notes = []
            if n == p.root:
                notes.append(tr("Başlangıç", "Root"))
            if n == p.target:
                notes.append(tr("Hedef", "Target"))
            if n in lost:
                notes.append(tr("Yol kesildi", "Path lost"))
            elif n in deeper:
                notes.append(tr("Daha derin", "Deeper"))
            if n in b.zero:
                notes.append(tr("Yeni sıfır" if n in zero else "Sıfır", "New zero" if n in zero else "Zero"))
            self.tree.insert("", "end", iid=str(n), values=(
                n, f"{a.depth.get(n, '—')} → {b.depth.get(n, '—')}",
                f"{a.inbound[n]} → {b.inbound[n]}", " · ".join(notes)))
