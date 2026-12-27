"""Local migration review. The plan never populates a crawl queue or a saved report."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font, ttk
from urllib.parse import urlsplit

from . import url_migration as migration
from .appearance import localize
from .layout import wrapped_label
from .technical import demo, scoped
from .url_list import ListReadError

TITLE = "URL taşıma denetimi"
FILTERS = ("all", "review", "unknown", "consistent")
LABELS = {
    "all": "Tüm satırlar", "review": "İncele", "unknown": "Kanıt eksik", "consistent": "Tutarlı",
    "blank": "Boş satır", "columns": "Sütun sayısı", "invalid_old": "Eski URL geçersiz",
    "invalid_new": "Yeni URL geçersiz", "empty_old": "Eski URL boş", "empty_new": "Yeni URL boş",
    "duplicate": "Tekrar", "conflict": "Hedef çakışması", "shared": "Ortak hedef", "self": "Aynı adres",
    "cycle": "Planda döngü", "chain": "Planda zincir", "skipped": "Değerlendirilmedi",
    "missing": "Kayıt yok", "scope": "Kapsam dışı", "partial": "Kısmi tarama",
    "unverified": "Doğrulanamadı", "loop": "Taramada döngü", "observed": "Gözlenen yanıt",
    "no_redirect": "Yönlendirme yok", "wrong": "Yanlış son URL", "not_200": "Hedef 200 değil",
    "multi": "Çok adımlı", "permanent": "Kalıcı · hedef 200", "temporary": "Geçici · hedef 200",
    "absent": "Eksik veya boş", "multiple": "Birden çok canonical", "same": "Son URL ile aynı",
    "different": "Son URL’den farklı", "invalid_canonical": "Adres çözülemedi",
}
ERRORS = {
    "read": "Dosya okunamadı.", "encoding": "Dosya UTF-8 olarak okunamadı.",
    "header": "İlk satırda old_url ve new_url başlıkları olmalı.",
    "format": "CSV biçimi geçersiz veya alan çok uzun.",
    "size": "Dosya boyutu sınırı aşıldı (en fazla 1 MiB).",
    "limit": "2.000 satır sınırı aşıldı. Dosya değerlendirilmedi.",
}
COLUMNS = (("line", "Satır", 52), ("state", "Durum", 94), ("plan", "CSV planı", 128),
           ("route", "Eski URL’den geçiş", 148), ("old", "Eski URL", 124), ("new", "Yeni URL", 124))


def activate_button(event):
    event.widget.invoke()
    return "break"


def next_step(check):
    move = check.move
    if move.duplicate_of:
        return "İlk satırı inceleyin. Tekrarı plandan çıkarın."
    if not move.old or not move.new:
        return "İki tam HTTP(S) adresi girin. Kullanıcı bilgisi ve # bölümü kullanmayın."
    if "conflict" in move.flags or "self" in move.flags:
        return "Her eski adres için tek ve farklı bir hedef seçin."
    if check.route == "loop" or check.target.state == "loop":
        return "Tarama döngüde durdu. Yönlendirme kurallarını iki uçta da kontrol edin."
    if check.route in ("wrong", "no_redirect", "temporary", "multi", "not_200") or (
            "cycle" in move.flags or "chain" in move.flags):
        return "Kalıcı taşıma için eski adresi tek adımda beklenen 200 sayfasına yönlendirmeyi kontrol edin."
    if "shared" in move.flags:
        return "Birden çok sayfanın aynı hedefte birleştirilmesi amaçlandı mı kontrol edin."
    if check.state == "review":
        return "Hedefin kendi HTTP yanıtını, canonical adresini ve tarayıcıya özel robots kurallarını inceleyin."
    if check.state == "consistent":
        return "Tek kalıcı adım ve iki ayrı 200 kaydı tutarlı. Bu gözlem Google’ın dizin kararını göstermez."
    return "Çoklu URL’de her iki adresin kayıtlarını ayrı ayrı kontrol edip CSV’yi yeniden açın."


class MigrationWindow(tk.Toplevel):
    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.tr = tab.app.tr
        self.checks = None
        self.error = None
        self.sample = False
        self.host = self.plan_origin = ""
        self.queries = {}
        root = tab.winfo_toplevel()
        self.transient(root)
        self.minsize(740, 540)
        self.geometry(f"{min(1160, max(740, root.winfo_width()-32))}x{min(740, max(540, root.winfo_height()-40))}")
        self.bind("<Escape>", self.close)
        self.protocol("WM_DELETE_WINDOW", self.close)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text=TITLE, font=("Segoe UI", 12, "bold")).pack(side="left")
        self.open_button = ttk.Button(top, text="CSV aç", style="Primary.TButton", command=self.choose)
        self.open_button.pack(side="left", padx=12)
        self.example_button = ttk.Button(top, text="Temsili örnek", command=lambda: self.load(migration.SAMPLE))
        self.example_button.pack(side="left")
        close = ttk.Button(top, text="Kapat", command=self.close)
        close.pack(side="right")
        for button in (self.open_button, self.example_button, close):
            button.bind("<Return>", activate_button)
        self.scope = tk.StringVar(self)
        wrapped_label(frame, textvariable=self.scope, style="Muted.TLabel").pack(fill="x", pady=(8, 4))
        summary = ttk.Frame(frame)
        summary.pack(fill="x", pady=(0, 8))
        self.summary = tk.StringVar(self)
        self.label = ttk.Label(summary, textvariable=self.summary, font=("Segoe UI", 10, "bold"))
        self.label.bind("<Configure>", lambda e: self.label.configure(wraplength=max(120, e.width - 4)))
        self.filter = ttk.Combobox(summary, width=14, state="readonly")
        self.filter.pack(side="right", padx=(8, 0))
        self.filter.bind("<<ComboboxSelected>>", self.render)
        self.label.pack(side="left", fill="x", expand=True)
        panes = ttk.Frame(frame)
        panes.pack(fill="both", expand=True)
        panes.columnconfigure(0, weight=1)
        panes.rowconfigure(0, weight=1)
        panes.rowconfigure(1, weight=1)
        table = ttk.Frame(panes)
        table.grid(row=0, column=0, sticky="nsew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = tree = ttk.Treeview(table, columns=[c[0] for c in COLUMNS], show="headings",
                                         height=6, selectmode="browse", style="Moves.Treeview")
        for key, label, width in COLUMNS:
            tree.heading(key, text=label, anchor="w")
            tree.column(key, width=width, minwidth=width, stretch=key in ("old", "new"))
        vs = ttk.Scrollbar(table, command=tree.yview)
        hs = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        tree.bind("<<TreeviewSelect>>", self.detail)
        detail = ttk.Frame(panes)
        detail.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        p = tab.app.palette
        self.body = tk.Text(detail, wrap="word", width=1, height=8, padx=8, pady=4, font=("Segoe UI", 10),
                            background=p["surface"], foreground=p["text"], relief="flat", borderwidth=0,
                            highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"],
                            selectbackground=p["selected"], selectforeground=p["selected_text"], takefocus=True)
        scroll = ttk.Scrollbar(detail, command=self.body.yview)
        self.body.configure(yscrollcommand=scroll.set, state="disabled")
        scroll.pack(side="right", fill="y")
        self.body.pack(side="left", expand=True, fill="both")
        self.body.bind("<Tab>", lambda e: self.focus_body_neighbor(True))
        self.body.bind("<Shift-Tab>", lambda e: self.focus_body_neighbor(False))
        self._mv_relocalize = self.render
        localize(self, tab.app.ui_preferences["language"])
        self.open_button.focus_set()

    def focus_body_neighbor(self, forward):
        (self.body.tk_focusNext() if forward else self.body.tk_focusPrev()).focus_set()
        return "break"

    def close(self, event=None):
        self.tab.close_migration()
        self.tab.migration_button.focus_set()

    def choose(self):
        path = filedialog.askopenfilename(parent=self, title=self.tr(TITLE), filetypes=[("CSV", "*.csv")])
        if path and self.winfo_exists():
            self.load(Path(path))

    def load(self, path):
        tab = self.tab
        self.checks, self.error, self.host, self.plan_origin = None, None, "", ""
        self.queries.clear()
        self.filter.current(0)
        self.sample = path == migration.SAMPLE
        try:
            moves = migration.read_map(path)
        except ListReadError as exc:
            self.error = ERRORS[exc.code]
        else:
            base, rows = "", []
            if self.sample:
                base = "https://pilot.example/"
                rows, _, _ = demo()  # fixed in-memory transport
            elif not tab.sample and tab.base and tab.base == tab.url.get().strip():
                profile = tab.app.active_profile()
                if not profile or scoped(profile["url"], tab.base):
                    base = tab.base
                    rows = [row for key, row in tab.results.items() if row.get("url") == key]
            if rows:
                self.host = urlsplit(base).netloc.rsplit("@", 1)[-1]
            self.checks = migration.review(moves, base, rows)
            origins = {urlsplit(url)[:2] for m in moves for url in (m.old, m.new) if url}
            # Short paths are unambiguous only if the whole file shares the displayed origin.
            if len(origins) == 1 and (not self.host or urlsplit(base)[:2] in origins):
                self.plan_origin = "://".join(origins.pop())
        self.render()

    def display_url(self, url, short=False):
        if not url:
            return "—"
        path, _, query = url.partition("?")
        if short:
            path = urlsplit(path).path
        if query:
            # Distinguish exact queries locally without printing their values.
            path += "?…" + str(self.queries.setdefault(query, len(self.queries) + 1))
        return path

    def plan(self, move, *, references=False):
        labels = []
        for flag in move.flags:
            label = self.tr(LABELS[flag])
            if references and flag in ("conflict", "shared", "chain", "cycle"):
                numbers = []
                for item in self.checks:
                    other = item.move
                    if other.line == move.line or not other.old or not other.new or other.duplicate_of:
                        continue
                    if ((flag == "conflict" and other.old == move.old)
                            or (flag == "shared" and other.new == move.new)
                            or (flag in ("chain", "cycle") and other.old == move.new)):
                        numbers.append("#" + str(other.line))
                if numbers:
                    label += " (" + ", ".join(numbers[:8]) + (", …" if len(numbers) > 8 else "") + ")"
            labels.append(label)
        if move.duplicate_of:
            labels.append("#" + str(move.duplicate_of))
        return " · ".join(labels) if labels else self.tr("Tek hedef")

    def render(self, event=None):
        tr = self.tr
        mark = tr("TEMSİLİ") + " · " if self.sample else ""
        self.title(mark + tr(TITLE))
        choice = max(0, self.filter.current())
        self.filter.configure(values=[tr(LABELS[key]) for key in FILTERS])
        self.filter.current(choice)
        self.filter.configure(state="readonly" if self.checks else "disabled")
        scope = tr("Çoklu URL kayıtları" if self.host else "Yalnız CSV planı")
        if self.plan_origin or self.host:
            scope += " · " + (self.plan_origin or self.host)
        if self.checks is None:
            scope = tr("Yerel denetim")
        self.scope.set(mark + scope + " · " + tr("Ağ isteği yok. Sorgular karşılaştırılır, değerleri gizlenir."))
        self.label.configure(style="Alert.TLabel" if self.error else "TLabel")
        if self.checks is None:
            self.summary.set(tr(self.error or "CSV seçin veya temsili örneği açın."))
        elif not self.checks:
            self.summary.set(tr("CSV’de veri satırı yok."))
        else:
            states = [item.state for item in self.checks]
            self.summary.set(tr("{0} satır · İncele {1} · Kanıt eksik {2} · Tutarlı {3}").format(
                len(states), *(states.count(s) for s in FILTERS[1:])))
        tree = self.tree
        selected = tree.selection()
        tree.delete(*tree.get_children())
        widths, sizes = {}, {}
        style = ttk.Style(self)
        head = font.Font(self, font=style.lookup("Treeview.Heading", "font"))
        body = font.Font(self, font=style.lookup("Treeview", "font"))
        style.configure("Moves.Treeview", rowheight=max(26, body.metrics("linespace") + 4))
        for key, label, minimum in COLUMNS:
            widths[key] = max(minimum, head.measure(tr(label)) + 24)
            if key in ("old", "new"):
                widths[key] = max(widths[key], body.measure("0" * 12) + 16)
        for index, check in enumerate(self.checks or ()):
            if choice and check.state != FILTERS[choice]:
                continue
            move = check.move
            short = bool(self.plan_origin)
            plan = self.plan(move)
            if len(move.flags) > 1:
                plan = tr(LABELS[move.flags[0]]) + f" (+{len(move.flags)-1})"
            values = (str(move.line), tr(LABELS[check.state]), plan, tr(LABELS[check.route]),
                      self.display_url(move.old, short), self.display_url(move.new, short))
            tree.insert("", "end", iid=str(index), values=values)
            for (key, _, _), value in zip(COLUMNS[:4], values):
                if value not in sizes:
                    sizes[value] = body.measure(value) + 16
                widths[key] = max(widths[key], sizes[value])
        for key, _, _ in COLUMNS:
            tree.column(key, width=widths[key], minwidth=widths[key])
        matches = tree.get_children()
        if matches:
            iid = selected[0] if event and selected and tree.exists(selected[0]) else matches[0]
            tree.selection_set(iid)
            tree.focus(iid)
            tree.see(iid)
        self.detail()

    def evidence(self, label, obs):
        tr = self.tr
        title = tr(label) + " · " + tr(LABELS[obs.state])
        if obs.utc and not self.sample:
            title += " · UTC " + obs.utc
        lines = [title]
        if obs.chain:
            lines.append(" → ".join(f"{code or '—'} {self.display_url(url)}" for url, code in obs.chain))
        if obs.state == "observed":
            canonical = tr(LABELS[obs.canonical])
            if obs.canonical_url and obs.canonical == "different":
                canonical += " · " + self.display_url(obs.canonical_url)
            robots = tr("Kanıt eksik")
            if obs.robots is not None:
                robots = " + ".join(obs.robots) or tr("Sinyal yok")
            lines.append(tr("Son yanıtta canonical") + " · " + canonical + "    |    noindex/none · " + robots)
        return lines

    def detail(self, event=None):
        tr = self.tr
        selected = self.tree.selection()
        if not self.checks:
            lines = [tr("UTF-8 CSV · En çok 1 MiB ve 2.000 veri satırı"), "",
                     "old_url,new_url", "https://pilot.example/eski,https://pilot.example/rehber", "",
                     tr("Virgül, noktalı virgül veya sekme kullanın. Başlıklar eski_url ve yeni_url da olabilir."),
                     tr("Yüklenmiş tarama yoksa yalnız eşlemeler incelenir. Kaynak dosya değiştirilmez.")]
        elif not selected:
            lines = [tr("Bu filtreye uyan satır yok.")]
        else:
            item = self.checks[int(selected[0])]
            move = item.move
            lines = [f"#{move.line}   {self.display_url(move.old)}  →  {self.display_url(move.new)}",
                     self.plan(move, references=True) + " · " + tr(LABELS[item.route]), tr(next_step(item))]
            if move.old and move.new and not move.duplicate_of:
                lines.extend(["", *self.evidence("Eski URL kaydı", item.source),
                              "", *self.evidence("Hedefin ayrı kaydı", item.target)])
                lines.extend(["", tr("Her kayıt kendi zamanına ve son yanıtına aittir. "
                                     "Robots sinyali tarayıcıya özel olabilir.")])
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        palette = self.tab.app.palette
        self.body.tag_configure("title", font=("Segoe UI", 10, "bold"), foreground=palette["text"])
        self.body.tag_configure("record", font=("Segoe UI", 10, "bold"), foreground=palette["accent"])
        self.body.insert("1.0", "\n".join(lines))
        self.body.tag_add("title", "1.0", "1.end")
        for i, line in enumerate(lines, 1):
            if line.startswith((tr("Eski URL kaydı") + " · ", tr("Hedefin ayrı kaydı") + " · ")):
                self.body.tag_add("record", f"{i}.0", f"{i}.end")
        self.body.configure(state="disabled")
        self.body.yview_moveto(0)
