"""Scrollable local preview for the weekly AI brief; Save writes exact bytes."""
import tkinter as tk
from tkinter import messagebox, ttk

from . import ai_brief
from .appearance import apply_palette, localize, translate

PREVIEW_ERROR = "Önizleme oluşturulamadı; kaydetme devre dışı. Seçimi değiştirin veya iptal edin."

NOTICE = ("Önizleme yalnız yerelde kaydedilir; hiçbir yapay zekâ API'sine veri gönderilmez. "
          "Gizleme tam anonimlik garantisi değildir; kalan toplamlar hassas olabilir. "
          "Kaydetmeden önce tam metni inceleyin.")


class AiBriefPreview(tk.Toplevel):
    """Show the exact text that Save will write; Cancel/Escape writes nothing."""

    def __init__(self, parent, text, sample, tr, builder=None, on_saved=None):
        super().__init__(parent)
        self.parent_window = parent
        self.sample = sample
        self.tr = tr
        self.builder = builder
        self.on_saved = on_saved
        self.preview_text = text
        self.saved_path = None
        self.preview_valid = True
        self._initializing = True
        self.title(tr("Yerel analiz dosyası önizlemesi"))
        width = min(980, max(560, self.winfo_screenwidth() - 60))
        height = min(720, max(420, self.winfo_screenheight() - 100))
        self.geometry(f"{width}x{height}")
        self.minsize(520, 360)
        self.transient(parent)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.notice_text = tr(NOTICE)
        self.notice = ttk.Label(body, text=self.notice_text, wraplength=width - 40, style="Muted.TLabel")
        self.notice.pack(fill="x", pady=(0, 6))
        body.bind("<Configure>", lambda event: self.notice.configure(wraplength=max(240, event.width - 24)), add="+")

        controls = ttk.Frame(body)
        controls.pack(fill="x", pady=(0, 3))
        ttk.Label(controls, text="Gizleme").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.redact_var = tk.StringVar(self, value="money")
        self.redaction_buttons = []
        for index, (value, label) in enumerate((("money", "Geliri gizle (varsayılan güvenli)"),
                             ("amounts", "Tüm sayısal tutarları gizle"),
                             ("none", "Tam dosya (gizleme yok)"))):
            button = ttk.Radiobutton(controls, text=label, value=value, variable=self.redact_var,
                                     command=self.refresh_preview)
            button.grid(row=1 + index // 2, column=index % 2, sticky="w", padx=(0, 8))
            if not callable(builder):
                button.configure(state="disabled")
            self.redaction_buttons.append(button)
        date_row = ttk.Frame(body)
        date_row.pack(fill="x", pady=(0, 5))
        self.relative_var = tk.BooleanVar(self, value=False)
        self.relative_check = ttk.Checkbutton(date_row, text="Göreli tarihler (mutlak tarih yok)",
                                              variable=self.relative_var, command=self.refresh_preview)
        self.relative_check.pack(side="left")
        if not callable(builder):
            self.relative_check.configure(state="disabled")
        ttk.Label(body, text="Önizleme (kaydedilecek tam metin)",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 2))
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.preview = tk.Text(frame, wrap="none", height=14, width=40, state="disabled",
                               font=("Segoe UI", 9))
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.preview.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=self.preview.xview)
        self.preview.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.preview.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self._show_text(self.preview_text)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        self.save_button = ttk.Button(buttons, text="Kaydet", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="right")
        self.cancel_button = ttk.Button(buttons, text="İptal", command=self.cancel)
        self.cancel_button.pack(side="right", padx=(0, 6))
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _: self.cancel())
        self.bind("<Control-s>", lambda _: self.save())
        self._mv_relocalize = self.relocalize
        apply_palette(self, getattr(getattr(parent, "app", parent), "ui_preferences", {}).get("theme", "light"))
        localize(self, getattr(getattr(parent, "app", parent), "ui_preferences", {}).get("language", "tr"))
        self._initializing = False
        self.preview.focus_set()

    def relocalize(self, language):
        self.tr = lambda text: translate(text, language)
        self.title(self.tr("Yerel analiz dosyası önizlemesi"))
        self.notice.configure(text=self.tr(NOTICE))
        if not self._initializing and callable(self.builder):
            self.refresh_preview()

    def _show_text(self, text):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", text)
        self.preview.configure(state="disabled")

    @property
    def preview_bytes(self):
        if not self.preview_valid:
            raise ValueError("invalid preview")
        return self.preview_text.encode("utf-8")

    def displayed_text(self):
        return self.preview.get("1.0", "end-1c")

    def refresh_preview(self):
        if not callable(self.builder):
            return
        # Fail closed before rebuilding: a failed redaction must never leave
        # previously unredacted text savable under a newly selected safe option.
        self.preview_valid = False
        self.preview_text = None
        self.save_button.configure(state="disabled")
        self._show_text("")
        try:
            text = self.builder(self.redact_var.get(), bool(self.relative_var.get()))
            if not isinstance(text, str) or not text:
                raise ValueError("invalid preview")
            self._show_text(text)
        except Exception:
            self._show_text(self.tr(PREVIEW_ERROR))
            return
        self.preview_text = text
        self.preview_valid = True
        self.save_button.configure(state="normal")

    def save(self):
        if self.saved_path is not None:
            return self.saved_path
        if not self.preview_valid or self.displayed_text() != self.preview_text:
            return None
        try:
            path = ai_brief.save(self.preview_text, self.sample)
        except OSError as exc:
            messagebox.showerror(self.title(), self.tr("Rapor kaydedilemedi") + ": " + str(exc), parent=self)
            return None
        self.saved_path = path
        if callable(self.on_saved):
            self.on_saved(path)
        self.destroy()
        return path

    def cancel(self):
        self.destroy()
