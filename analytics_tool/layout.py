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


def wrapped_label(parent, *, wrap_width=None, **kwargs):
    """Wrap at the actual available width, not a desktop-sized constant."""
    source = kwargs.get("textvariable")
    label = ttk.Label(parent, wraplength=700, **kwargs)
    if isinstance(source, tk.StringVar):
        bind_localized_status(label, source)
    def resize(event):
        if event.widget is parent and label.winfo_exists():
            width = wrap_width(event.width) if wrap_width is not None else max(120, event.width - 30)
            if int(label.cget("wraplength")) != width:
                label.configure(wraplength=width)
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

        # Canvas changes also trigger content Configure notifications. Keep
        # only one queued calculation and avoid writing the same geometry.
        self._resize_job = None
        self._content_width = None
        self._scrollregion = None

        def layout():
            self._resize_job = None
            width = canvas.winfo_width()
            if width != self._content_width:
                self._content_width = width
                canvas.itemconfigure(item, width=width)
            region = canvas.bbox(item)
            if region != self._scrollregion:
                self._scrollregion = region
                canvas.configure(scrollregion=region)

        def resize(_):
            if self._resize_job is None:
                self._resize_job = self.after_idle(layout)

        def cancel(event):
            if event.widget is self and self._resize_job is not None:
                self.after_cancel(self._resize_job)
                self._resize_job = None

        self.content.bind("<Configure>", resize)
        self.content.bind("<Map>", resize)
        canvas.bind("<Configure>", resize)
        self.bind("<Destroy>", cancel, add="+")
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

class AdaptiveViewport(ttk.Frame):
    """Keep the full native layout reachable when the client area cannot fit it.

    The minimum content size is in 96-DPI logical pixels; fonts retain their
    normal size at higher DPI. Scrollbars appear only when either axis needs
    space. This does not resize the OS window or alter system scaling.
    """
    def __init__(self, parent, minimum=(840, 650)):
        super().__init__(parent)
        self.minimum = minimum
        self.canvas = canvas = tk.Canvas(self, width=1, height=1, highlightthickness=0,
                                         background=ttk.Style(self).lookup("TFrame", "background"))
        self.vertical = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.horizontal = ttk.Scrollbar(self, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=self.vertical.set, xscrollcommand=self.horizontal.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.content = ttk.Frame(canvas)
        self.item = canvas.create_window(0, 0, anchor="nw", window=self.content)
        self._resize_job = None
        self._layout_size = None
        self._scrollbars = (False, False)
        self.bind("<Configure>", self.resize, add="+")
        self.content.bind("<Map>", self.resize, add="+")
        self.bind("<Destroy>", self._cancel_resize, add="+")
        parent.bind("<FocusIn>", self._focus, add="+")
        parent.bind("<MouseWheel>", self._wheel, add="+")
        parent.bind("<Button-4>", self._wheel, add="+")
        parent.bind("<Button-5>", self._wheel, add="+")

    def resize(self, event=None):
        # Tk can deliver several Configure events in one geometry pass.
        # Coalesce them at idle, then read current (not stale event) size.
        if self._resize_job is None:
            self._resize_job = self.after_idle(self._apply_resize)

    def _cancel_resize(self, event):
        if event.widget is self and self._resize_job is not None:
            self.after_cancel(self._resize_job)
            self._resize_job = None

    def _apply_resize(self):
        self._resize_job = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or h < 2:
            return
        ratio = max(1.0, self.winfo_fpixels("1i") / 96.0)
        mw, mh = (round(v * ratio) for v in self.minimum)
        need_x, need_y = w < mw, h < mh
        # Either scrollbar can consume the last few available pixels.
        need_x = need_x or (need_y and w-self.vertical.winfo_reqwidth() < mw)
        need_y = need_y or (need_x and h-self.horizontal.winfo_reqheight() < mh)
        old_x, old_y = self._scrollbars
        if need_y != old_y:
            if need_y:
                self.vertical.grid(row=0, column=1, sticky="ns")
            else:
                self.vertical.grid_remove()
        if need_x != old_x:
            if need_x:
                self.horizontal.grid(row=1, column=0, sticky="ew")
            else:
                self.horizontal.grid_remove()
        self._scrollbars = need_x, need_y
        width = max(mw, w-(self.vertical.winfo_reqwidth() if need_y else 0))
        height = max(mh, h-(self.horizontal.winfo_reqheight() if need_x else 0))
        size = width, height
        if size != self._layout_size:
            self._layout_size = size
            self.canvas.itemconfigure(self.item, width=width, height=height)
            self.canvas.configure(scrollregion=(0, 0, width, height))
        # Returning to a fitting layout must not leave old scroll offsets.
        if not need_x and (old_x or self.canvas.xview()[0] != 0):
            self.canvas.xview_moveto(0)
        if not need_y and (old_y or self.canvas.yview()[0] != 0):
            self.canvas.yview_moveto(0)

    def _contains(self, widget):
        while widget is not None:
            if widget is self.content:
                return True
            widget = getattr(widget, "master", None)
        return False

    def reveal(self, widget):
        if not self._contains(widget) or not widget.winfo_ismapped():
            return
        for axis, edge, extent, origin, view, total, setview in (
            ("x", widget.winfo_rootx(), widget.winfo_width(), self.canvas.winfo_rootx(),
             self.canvas.winfo_width(), self.content.winfo_width(), self.canvas.xview_moveto),
            ("y", widget.winfo_rooty(), widget.winfo_height(), self.canvas.winfo_rooty(),
             self.canvas.winfo_height(), self.content.winfo_height(), self.canvas.yview_moveto),
        ):
            offset = edge-origin
            if offset < 0 or offset + min(extent, view) > view:
                current = self.canvas.canvasx(0) if axis == "x" else self.canvas.canvasy(0)
                delta = offset if offset < 0 else offset + min(extent, view) - view
                setview(max(0, (current+delta)/max(1,total)))

    def _focus(self, event):
        if isinstance(event.widget, (ttk.Notebook, tk.Canvas)):
            return
        self.after_idle(lambda: self.reveal(event.widget) if event.widget.winfo_exists() else None)

    def _wheel(self, event):
        widget = event.widget
        if not self._contains(widget) and widget is not self.canvas:
            return
        # Preserve the widget's own scroll/selection behavior.
        if isinstance(widget, (ttk.Treeview, ttk.Combobox, tk.Text, tk.Listbox, tk.Canvas)) and widget is not self.canvas:
            return
        if not self.vertical.winfo_ismapped():
            return
        amount = -1 if getattr(event, "num", None)==4 else 1 if getattr(event, "num", None)==5 else -int(event.delta/120)
        if amount:
            self.canvas.yview_scroll(amount, "units")
            return "break"
