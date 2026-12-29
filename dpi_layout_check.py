"""Actual offline Windows/Tk compact-window regression.

Pass a Tk scaling value (96, 120 or 144 DPI = 1.3333, 1.6667 or 2.0).
A separate Python process per scale avoids cross-root Tcl timers.
"""
import sys
import tkinter as tk
from unittest.mock import patch
from analytics_tool.app import App
from analytics_tool.weekly_ui import WeeklyWindow


def visible_rows(viewport, tree):
    viewport.reveal(tree)
    tree.update()
    top = viewport.canvas.winfo_rooty()
    bottom = top + viewport.canvas.winfo_height()
    return sum(1 for row in tree.get_children() if (box := tree.bbox(row))
               and box[1] + box[3] <= tree.winfo_height()
               and top <= tree.winfo_rooty() + box[1]
               and tree.winfo_rooty() + box[1] + box[3] <= bottom)


def run(scale):
    original = tk.Tk.__init__
    def scaled_init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.tk.call("tk", "scaling", scale)

    with patch.object(tk.Tk, "__init__", scaled_init):
        app = App()
    try:
        assert not app.connected and not app.active_profile(), "Use an isolated offline checkout"
        app.maxsize(2000, 1200)
        app.geometry("760x450+0+0")
        app.update()
        assert (app.winfo_width(), app.winfo_height()) == (760, 450)
        assert app.viewport.vertical.winfo_ismapped()
        for theme, language in (("light", "tr"), ("dark", "en")):
            app.ui_preferences.update(theme=theme, language=language)
            app.apply_appearance()
            for name, tab, tree in (
                ("overview", app.overview_tab, app.overview_tab.tree),
                ("traffic", app.traffic_tab, app.traffic_tab.tree),
                ("pages", app.page_tab, app.page_tab.tree),
                ("technical", app.technical_tab, app.technical_tab.tree),
                ("income", app.publisher_tab, app.publisher_tab.breakdown),
                ("tracking", app.tracking_tab, app.tracking_tab.point_table),
            ):
                app.open_section(tab)
                app.update()
                tab.example()
                app.update()
                if name == "income":
                    tree.master.master.select(tree.master)
                if name == "tracking":
                    tab.panel.select(tab.chart.master.master)
                app.update()
                count = visible_rows(app.viewport, tree)
                assert count >= 3, (scale, theme, name, count)
                print("DPI", scale, theme, language, name, count, "visible rows", flush=True)
            window = WeeklyWindow(app, sample=True)
            try:
                window.geometry("760x450+0+0")
                window.update()
                assert visible_rows(window.viewport, window.metrics) >= 3
                window.bottom_tabs.select(window.revenue_tab)
                window.update()
                assert visible_rows(window.viewport, window.revenue_table) >= 3
                print("DPI", scale, theme, language, "weekly metrics and revenue OK", flush=True)
            finally:
                window.destroy()
        # Expand beyond the minimum; no scrollbars or stale offsets remain.
        app.overrideredirect(True)
        app.geometry("1500x1100+0+0")
        app.update()
        assert not app.viewport.horizontal.winfo_ismapped()
        assert not app.viewport.vertical.winfo_ismapped()
        assert app.viewport.canvas.xview()[0] == 0 and app.viewport.canvas.yview()[0] == 0
    finally:
        app.destroy()


if __name__ == "__main__":
    run(float(sys.argv[1]))
