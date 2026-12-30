"""Ephemeral, offline comparison separate from the publisher report model."""
import tkinter as tk
from tkinter import filedialog, ttk

from . import ad_requests as model
from .appearance import apply_palette, localize
from .layout import wrapped_label


def title(lang):
    return "Ad requests" if lang == "en" else "Reklam istekleri"


MESSAGES = {
    "scope": ("Önce ortak kapsamı doğrulayın.", "Confirm the common scope first."),
    "count": ("Sayılar 1–15 basamaklı olmalı. Ayraç, işaret veya yüzde kullanmayın.",
              "Use 1–15 digits without separators, signs or percentages."),
    "matched": ("Eşleşen istek sayısı toplam isteği aşamaz.", "Matched requests cannot exceed requests."),
    "dates": ("Geçerli başlangıç ve bitiş tarihleri girin.", "Enter valid start and end dates."),
    "windows": ("Önceki dönem önce gelmeli. Gün sayıları eşit olmalı, tarihler çakışmamalı.",
                "Put the earlier period first. Use equal day counts and no overlap."),
    "recent": ("Bitiş en az 3 gün önce olmalı (UTC).", "End at least 3 days ago (UTC)."),
    "file": ("UTF-8 CSV okunamadı. Sınır 4 KiB.", "Cannot read UTF-8 CSV. Limit 4 KiB."),
    "header": ("Desteklenmeyen CSV başlığı.", "Unsupported CSV header."),
    "shape": ("Önceki ve güncel dönem için 4 sütunlu iki satır gerekli.",
              "Expected two rows of four columns, previous then current."),
    "manual": ("Elle giriş · Yalnız dönem toplamlarını girin.", "Manual entry · Use period totals only."),
    "csv": ("Yerel CSV · Kapsamı doğrulayın.", "Local CSV · Confirm the scope."),
    "sample": ("TEMSİLİ · Yerel örnek. Kendi veriniz için temizleyin.",
               "SAMPLE · Local example. Clear before entering your data."),
    "done": ("Kullanıcı beyanı · Hesap ve kapsam bağımsız doğrulanmadı.",
             "User declaration · Account and scope not independently verified."),
}


class RequestWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.transient(parent.winfo_toplevel())
        self.geometry(f"{min(740, self.winfo_screenwidth()-40)}x{min(530, self.winfo_screenheight()-90)}")
        self.minsize(550, 450)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _: self.close())
        self.source = self.message = "manual"
        self.result = None
        self.filling = False
        box = ttk.Frame(self, padding=10)
        box.pack(fill="both", expand=True)
        actions = ttk.Frame(box)
        actions.pack(side="bottom", fill="x", pady=(5, 0))
        self.buttons = []
        for command in (self.calculate, self.load, self.example, self.clear, self.close):
            button = ttk.Button(actions, command=command)
            button.pack(side="right" if command == self.close else "left", padx=2)
            self.buttons.append(button)
        self.buttons[0].configure(style="Primary.TButton")
        self.status = wrapped_label(box, text="", style="Muted.TLabel")
        self.status.pack(fill="x", pady=(0, 5))
        grid = ttk.Frame(box)
        grid.pack(fill="x")
        self.labels = []
        for i in range(7):
            label = ttk.Label(grid)
            label.grid(row=0 if i < 5 else i-4, column=i if i < 5 else 0, sticky="w", padx=2)
            self.labels.append(label)
        self.fields = []
        self.entries = []
        self.traces = []
        for i in range(8):
            column = 1+i%4
            grid.columnconfigure(column, weight=1)
            var = tk.StringVar(self)
            self.traces.append(var.trace_add("write", self.edited))
            field = ttk.Entry(grid, textvariable=var, width=10, exportselection=False)
            field.grid(row=1+i//4, column=column, sticky="ew", padx=2, pady=2)
            self.fields.append(var)
            self.entries.append(field)
        self.declaration = wrapped_label(box, text="")
        self.declaration.pack(fill="x", pady=(6, 0))
        self.confirmed = tk.BooleanVar(self, False)
        self.check = ttk.Checkbutton(box, variable=self.confirmed, command=self.invalidate)
        self.check.pack(anchor="w", pady=(0, 5))
        self.note = wrapped_label(box, text="")
        self.note.pack(side="bottom", fill="x", pady=(5, 0))
        table = ttk.Frame(box)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("metric", "previous", "current", "change"), show="headings", height=3)
        for key in self.tree["columns"]:
            self.tree.column(key, width=155, minwidth=150, anchor="w" if key == "metric" else "e")
        for side, axis in (("bottom", "x"), ("right", "y")):
            bar = ttk.Scrollbar(table, orient="horizontal" if axis == "x" else "vertical",
                                command=getattr(self.tree, axis+"view"))
            bar.pack(side=side, fill=axis)
            self.tree.configure(**{axis+"scrollcommand": bar.set})
        self.tree.pack(fill="both", expand=True)
        self._mv_relocalize = self.render
        prefs = parent.app.ui_preferences
        apply_palette(self, prefs["theme"])
        localize(self, prefs["language"])
        self.grab_set()
        self.entries[0].focus_set()

    def close(self):
        for var, callback in zip(self.fields, self.traces):
            var.trace_remove("write", callback)
            var.set("")
        self.result = None
        self.parent.request_window = None
        self.destroy()

    def invalidate(self):
        self.message = self.source
        self.result = None
        self.render(self.language)

    def edited(self, *_):
        if not self.filling:
            self.source = "manual"
            self.confirmed.set(False)
            self.invalidate()

    def fill(self, source, rows):
        self.filling = True
        self.source = source
        for var, value in zip(self.fields, rows[0]+rows[1]):
            var.set(value)
        self.filling = False
        self.confirmed.set(False)
        self.invalidate()

    def clear(self):
        self.fill("manual", (("",)*4, ("",)*4))

    def example(self):
        self.fill("sample", model.SAMPLE)
        self.result = model.compare(model.SAMPLE, True)
        self.render(self.language)

    def load(self):
        path = filedialog.askopenfilename(parent=self, title="AdSense CSV", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            rows = model.read_template(path)
        except model.Invalid as exc:
            self.message = str(exc)
            self.render(self.language)
            return
        self.fill("csv", rows)

    def calculate(self):
        if self.source == "sample":
            return
        values = tuple(var.get() for var in self.fields)
        try:
            self.result = model.compare((values[:4], values[4:]), self.confirmed.get())
            self.message = "done"
        except model.Invalid as exc:
            self.result = None
            self.message = str(exc)
        self.render(self.language)

    def render(self, language):
        self.language = language
        def t(tr, en):
            return en if language == "en" else tr
        self.title("AdSense · " + title(language))
        sample = self.source == "sample"
        for label, text in zip(self.labels, ("", t("Başlangıç", "Start"), t("Bitiş", "End"),
                                t("İstek", "Requests"), t("Eşleşen", "Matched"),
                                t("Önceki", "Previous"), t("Güncel", "Current"))):
            label.configure(text=text)
        for entry in self.entries:
            entry.configure(state="readonly" if sample else "normal")
        self.declaration.configure(text=t(
            "İki tam dönem için hesap, site, ürün, saat dilimi ve filtreler aynı. Tarihler YYYY-MM-DD (dahil).",
            "Both full periods share account, site, product, time zone and filters. Dates YYYY-MM-DD (inclusive)."))
        self.check.configure(text=t("Bu kapsamı doğruluyorum", "I confirm this scope"),
                             state="disabled" if sample else "normal")
        for button, name in zip(self.buttons, (t("Hesapla", "Calculate"), "CSV", t("Örnek", "Sample"),
                                                t("Temizle", "Clear"), t("Kapat", "Close"))):
            button.configure(text=name)
        self.buttons[0].configure(state="disabled" if sample else "normal")
        empty = all(not v.get() for v in self.fields)
        for button in self.buttons[1:3]:
            button.configure(state="normal" if empty else "disabled")
        message = t(*MESSAGES[self.message])
        if self.message == "done":
            message = ("CSV" if self.source == "csv" else t("Elle giriş", "Manual entry")) + " · " + message
        if empty:
            message += "\n" + model.HEADER
        self.status.configure(text=message)
        self.note.configure(text=t(
            "Eşleşme oranı = eşleşen istek / istek. Fark güncel eksi önceki (oran için yüzde puan). "
            "Boş değer ve sıfır paydalı oran bilinmiyor (—). Gösterim, gelir veya neden çıkarılamaz. Yalnız yerel.",
            "Match rate = matched requests / requests. Change is current minus previous (percentage points for rate). "
            "Blanks and rates with zero denominator are unknown (—). No inference about impressions, earnings or cause. Local only."))
        for key, name in zip(self.tree["columns"], (t("Ölçüm", "Metric"), t("Önceki", "Previous"),
                                                    t("Güncel", "Current"), t("Fark", "Change"))):
            self.tree.heading(key, text=name)
        self.tree.delete(*self.tree.get_children())
        if self.result:
            for i, name in enumerate((t("Reklam isteği", "Ad requests"), t("Eşleşen istek", "Matched requests"),
                                      t("Eşleşme oranı", "Match rate"))):
                cells = [model.display(v, rate=i == 2, change=j == 2) for j, v in enumerate(self.result[i])]
                self.tree.insert("", "end", iid=str(i), values=(name, *cells))
