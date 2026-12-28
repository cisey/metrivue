"""Small Tk layout helpers shared by the pilot screens."""
import tkinter as tk
from tkinter import ttk, messagebox


def bind_localized_status(label, source):
    """Translate only the visible value, leaving the source StringVar intact."""
    from .appearance import translate
    display = tk.StringVar(master=label, value=source.get())
    label.configure(textvariable=display)
    label._mv_display_language = "tr"
    def refresh(*_):
        formatter = getattr(source, "display", None)
        display.set(formatter(label._mv_display_language) if callable(formatter)
                    else translate(source.get(), label._mv_display_language))
    def relocalize(language):
        label._mv_display_language = language
        refresh()
    def cleanup(event):
        if event.widget is label:
            source.trace_remove("write", trace)
    trace = source.trace_add("write", refresh)
    label._mv_relocalize = relocalize
    label.bind("<Destroy>", cleanup, add="+")
    return label


def wrapped_label(parent, **kwargs):
    """Wrap at the actual available width, not a desktop-sized constant."""
    source = kwargs.get("textvariable")
    label = ttk.Label(parent, wraplength=700, **kwargs)
    if isinstance(source, tk.StringVar):
        bind_localized_status(label, source)
    def resize(event):
        if event.widget is parent:
            label.configure(wraplength=max(120, event.width - 30))
    parent.bind("<Configure>", resize, add="+")
    return label


def notice_button(parent, text, tr=lambda text: text):
    """Keep methodological caveats available without consuming result space."""
    return ttk.Button(parent, text="Bilgi", command=lambda: messagebox.showinfo(
        tr("Kapsam ve yorumlama"), tr(text), parent=parent))


def result_split(parent):
    """A flexible table and an independently reserved two-plus-line detail."""
    panel = ttk.Frame(parent)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(0, weight=1)
    table, detail = ttk.Frame(panel), ttk.Frame(panel)
    table.grid(row=0, column=0, sticky="nsew")
    detail.grid(row=1, column=0, sticky="ew", pady=(3, 0))
    return table, detail


class ScrollForm(ttk.Frame):
    """Bound tall settings to the remaining client area and reveal keyboard focus."""
    def __init__(self, parent):
        super().__init__(parent)
        canvas = tk.Canvas(self, highlightthickness=0, width=1, height=1)
        scroll = ttk.Scrollbar(self, command=canvas.yview)
        scroll.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        canvas.configure(yscrollcommand=scroll.set)
        self.content = ttk.Frame(canvas)
        item = canvas.create_window(0, 0, anchor="nw", window=self.content)

        def resize(_):
            canvas.itemconfigure(item, width=canvas.winfo_width())
            canvas.configure(scrollregion=canvas.bbox(item))

        self.content.bind("<Configure>", resize)
        self.content.bind("<Map>", resize)
        canvas.bind("<Configure>", resize)
        self.canvas = canvas

    def reveal(self, event):
        canvas = self.canvas
        y = event.widget.winfo_rooty() - canvas.winfo_rooty()
        bottom = y + event.widget.winfo_height()
        offset = y if y < 0 else max(0, bottom - canvas.winfo_height())
        if offset:
            canvas.yview_moveto((canvas.canvasy(0) + offset) / max(1, self.content.winfo_height()))

    def bind_fields(self):
        def visit(parent):
            for child in parent.winfo_children():
                child.bind("<FocusIn>", self.reveal, add="+")
                visit(child)
        visit(self.content)


class BusyProgress(ttk.Progressbar):
    """Reserve space only while the existing job is running."""
    def __init__(self, parent, **packing):
        super().__init__(parent, mode="determinate", value=0)
        self.packing = packing


def set_indeterminate(bar, active):
    if isinstance(bar, BusyProgress):
        if active:
            bar.pack(**bar.packing)
        else:
            bar.pack_forget()
    if active:
        bar.configure(mode="indeterminate", value=0)
        bar.start(15)
    else:
        bar.stop()
        bar.configure(mode="determinate", value=0)
