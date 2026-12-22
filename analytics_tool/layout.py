"""Small Tk layout helpers shared by the pilot screens."""
import tkinter as tk
from tkinter import ttk, messagebox


def wrapped_label(parent, **kwargs):
    """Wrap at the actual available width, not a desktop-sized constant."""
    source = kwargs.get("textvariable")
    if isinstance(source, tk.StringVar):
        # Keep original status/data values untouched. Only the label gets a
        # translated copy of exact, known presentation strings.
        from .appearance import translate
        display = tk.StringVar(master=parent, value=source.get())
        kwargs["textvariable"] = display
    label = ttk.Label(parent, wraplength=700, **kwargs)
    if isinstance(source, tk.StringVar):
        label._mv_display_language = "tr"
        def refresh(*_):
            display.set(translate(source.get(), label._mv_display_language))
        def relocalize(language):
            label._mv_display_language = language
            refresh()
        def cleanup(event):
            if event.widget is label:
                source.trace_remove("write", trace)
        trace = source.trace_add("write", refresh)
        label._mv_relocalize = relocalize
        label.bind("<Destroy>", cleanup, add="+")
    def resize(event):
        if event.widget is parent:
            label.configure(wraplength=max(120, event.width - 30))
    parent.bind("<Configure>", resize, add="+")
    return label


def notice_button(parent, text):
    """Keep methodological caveats available without consuming result space."""
    return ttk.Button(parent, text="Bilgi", command=lambda: messagebox.showinfo(
        "Kapsam ve yorumlama", text, parent=parent))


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


def set_indeterminate(bar, active):
    if active:
        bar.configure(mode="indeterminate", value=0)
        bar.start(15)
    else:
        bar.stop()
        bar.configure(mode="determinate", value=0)
