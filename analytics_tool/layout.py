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

class WindowsMoveSizeState:
    """Read the state of our own Windows GUI thread without a native callback.

    GUI_INMOVESIZE plus hwndMoveSize identifies the modal loop. The outer
    rectangle distinguishes sizing from a title-bar move. No global hook,
    subclass, input polling or cross-process window inspection is installed.
    """
    def __init__(self, root):
        import ctypes as C
        from ctypes import wintypes as W
        class GUIThreadInfo(C.Structure):
            _fields_ = [("cbSize", W.DWORD), ("flags", W.DWORD),
                        ("hwndActive", W.HWND), ("hwndFocus", W.HWND), ("hwndCapture", W.HWND),
                        ("hwndMenuOwner", W.HWND), ("hwndMoveSize", W.HWND), ("hwndCaret", W.HWND),
                        ("rcCaret", W.RECT)]
        api = C.WinDLL("user32", use_last_error=True)
        api.GetAncestor.argtypes = [W.HWND, W.UINT]
        api.GetAncestor.restype = W.HWND
        api.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
        api.GetWindowThreadProcessId.restype = W.DWORD
        api.GetGUIThreadInfo.argtypes = [W.DWORD, C.POINTER(GUIThreadInfo)]
        api.GetGUIThreadInfo.restype = W.BOOL
        api.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
        api.GetWindowRect.restype = W.BOOL
        self._api, self._C, self._info_type, self._rect_type = api, C, GUIThreadInfo, W.RECT
        self.hwnd = api.GetAncestor(root.winfo_id(), 2)  # GA_ROOT, only this app
        self.thread = api.GetWindowThreadProcessId(self.hwnd, None) if self.hwnd else 0

    def state(self):
        """Return (own modal loop active, outer size), or (False, None)."""
        C, api = self._C, self._api
        if not self.thread or not self.hwnd:
            return False, None
        rect = self._rect_type()
        if not api.GetWindowRect(self.hwnd, C.byref(rect)):
            return False, None
        size = (rect.right-rect.left, rect.bottom-rect.top)
        info = self._info_type()
        info.cbSize = C.sizeof(info)
        active = bool(api.GetGUIThreadInfo(self.thread, C.byref(info))
                      and info.flags & 0x00000002 and info.hwndMoveSize == self.hwnd)
        return active, size


def own_client_snapshot(root, hwnd, canvas):
    """In-memory paint of this application's client area, never desktop capture.

    The image is used only while the native sizing loop is active. No files,
    network, or other windows are involved. Fail closed to the normal layout
    hold when a bounded capture is unavailable.
    """
    import ctypes as C
    from ctypes import wintypes as W
    import struct
    width, height = root.winfo_width(), root.winfo_height()
    x, y = canvas.winfo_rootx()-root.winfo_rootx(), canvas.winfo_rooty()-root.winfo_rooty()
    cw, ch = min(canvas.winfo_width(), width-x), min(canvas.winfo_height(), height-y)
    if not (0 < width*height <= 3840*2160 and 0 <= x < width and 0 <= y < height
            and 0 < cw <= width-x and 0 < ch <= height-y):
        return None
    u, g = C.WinDLL("user32"), C.WinDLL("gdi32")
    for dll, name, args, result in (
        (u, "GetDC", [W.HWND], W.HDC),
        (u, "ReleaseDC", [W.HWND, W.HDC], C.c_int),
        (u, "PrintWindow", [W.HWND, W.HDC, W.UINT], W.BOOL),
        (g, "CreateCompatibleDC", [W.HDC], W.HDC),
        (g, "DeleteDC", [W.HDC], W.BOOL),
        (g, "CreateDIBSection", [W.HDC, C.c_void_p, W.UINT, C.POINTER(C.c_void_p), W.HANDLE, W.DWORD], W.HBITMAP),
        (g, "SelectObject", [W.HDC, W.HGDIOBJ], W.HGDIOBJ),
        (g, "DeleteObject", [W.HGDIOBJ], W.BOOL),
    ):
        f = getattr(dll, name); f.argtypes, f.restype = args, result
    dc = u.GetDC(hwnd)
    if not dc:
        return None
    mem = bitmap = previous = None
    try:
        mem = g.CreateCompatibleDC(dc)
        if not mem:
            return None
        ptr = C.c_void_p()
        info = C.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, width, -height,
                                                   1, 32, 0, 0, 0, 0, 0, 0))
        bitmap = g.CreateDIBSection(dc, info, 0, C.byref(ptr), None, 0)
        if not bitmap or not ptr.value:
            return None
        previous = g.SelectObject(mem, bitmap)
        if not previous or previous == C.c_void_p(-1).value:
            return None
        if not u.PrintWindow(hwnd, mem, 1): # PW_CLIENTONLY: our own top-level
            return None
        # Reject blank/failed paints; no pixels are retained outside the image.
        raw = C.string_at(ptr, width*height*4)
        if len(set(raw[::31])) < 4:
            return None
        if (x,y,cw,ch) == (0,0,width,height):
            clipped = raw
        else:
            clipped = b"".join(raw[(row*width+x)*4:(row*width+x+cw)*4] for row in range(y,y+ch))
        rgb = bytearray(cw*ch*3)
        rgb[0::3], rgb[1::3], rgb[2::3] = clipped[2::4], clipped[1::4], clipped[0::4]
        return tk.PhotoImage(master=root, data=f"P6\n{cw} {ch}\n255\n".encode()+rgb, format="PPM")
    finally:
        if previous and previous != C.c_void_p(-1).value:
            g.SelectObject(mem, previous)
        if bitmap:
            g.DeleteObject(bitmap)
        if mem:
            g.DeleteDC(mem)
        u.ReleaseDC(hwnd, dc)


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
        self.live_resize = False
        self._native_tracker = None
        self._last_native_size = None
        self._sizing_photo = None
        self._sizing_image = None
        self._native_poll_job = None
        self._preview_attempted = False
        self._settle_pending = False
        self.bind("<Configure>", self.resize, add="+")
        self.content.bind("<Map>", self.resize, add="+")
        self.bind("<Destroy>", self._cancel_resize, add="+")
        parent.bind("<FocusIn>", self._focus, add="+")
        parent.bind("<MouseWheel>", self._wheel, add="+")
        parent.bind("<Button-4>", self._wheel, add="+")
        parent.bind("<Button-5>", self._wheel, add="+")
        import sys
        if sys.platform == "win32":
            def install(event):
                if event.widget is not parent:
                    return
                try:
                    tracker = WindowsMoveSizeState(parent)
                    if not tracker.thread:
                        return
                    self._native_tracker = tracker
                    _, self._last_native_size = tracker.state()
                    if self._native_poll_job is None:
                        self._native_poll_job = self.after(16, self._poll_native_resize)
                except (OSError, AttributeError, tk.TclError):
                    pass  # normal Tk resize remains available
            parent.bind("<Map>", install, add="+")

    def detect_native_resize(self):
        """Run only in Tk's event loop; hold layout only during a real size drag."""
        tracker = self._native_tracker
        if tracker is None:
            return self.live_resize
        try:
            active, size = tracker.state()
        except (OSError, AttributeError):
            active, size = False, None
        if active and size is not None:
            if self._last_native_size is not None and size != self._last_native_size:
                self.live_resize = True
                self._settle_pending = True
            # Keep the last stable geometry while the mouse is held.
            if self._last_native_size is None:
                self._last_native_size = size
        else:
            if self.live_resize:
                self._settle_pending = True
            self.live_resize = False
            self._last_native_size = size
        return self.live_resize

    def _poll_native_resize(self):
        self._native_poll_job = None
        self.detect_native_resize()
        if self.live_resize:
            if not self._preview_attempted:
                self._preview_attempted = True
                self._activate_sizing_image()
        elif self._settle_pending or self._preview_attempted:
            self._clear_sizing_image()
            self._preview_attempted = self._settle_pending = False
            self.resize()
            self.master.event_generate("<<MetrivueResizeSettled>>", when="tail")
        if self._native_tracker:
            self._native_poll_job = self.after(16, self._poll_native_resize)

    def _activate_sizing_image(self):
        # Capture only the application's own client window. During the drag,
        # the compositor moves one bitmap rather than repainting the entire
        # native widget tree. The live widgets and selection remain intact.
        tracker = self._native_tracker
        if not tracker or not tracker.hwnd:
            return
        try:
            photo = own_client_snapshot(self.master, tracker.hwnd, self.canvas)
            if photo is None:
                return
            self._sizing_photo = photo
            self._sizing_image = self.canvas.create_image(self.canvas.canvasx(0), self.canvas.canvasy(0),
                                                         image=photo, anchor="nw")
            self.canvas.itemconfigure(self.item, state="hidden")
        except (OSError, AttributeError, tk.TclError, MemoryError):
            self._clear_sizing_image()

    def _clear_sizing_image(self):
        if self._sizing_image is not None:
            try:
                self.canvas.itemconfigure(self.item, state="normal")
                self.canvas.delete(self._sizing_image)
            except tk.TclError:
                pass
            self._sizing_image = None
        self._sizing_photo = None

    def resize(self, event=None):
        # Tk can deliver several Configure events in one geometry pass.
        # Coalesce them at idle, then read current (not stale event) size.
        if not self.detect_native_resize() and self._resize_job is None:
            self._resize_job = self.after_idle(self._apply_resize)

    def _cancel_resize(self, event):
        if event.widget is self:
            for attr in ("_resize_job", "_native_poll_job"):
                job = getattr(self, attr)
                if job is not None:
                    self.after_cancel(job)
                    setattr(self, attr, None)
            self._sizing_photo = None

    def _apply_resize(self):
        self._resize_job = None
        if self.detect_native_resize():
            return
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
