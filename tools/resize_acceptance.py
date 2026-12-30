"""Offline real Tk resize evidence; compare two isolated revisions on one runner.

Geometry changes are delivered by Tk and drained with update(), not estimated.
Wall times reflect this test host and are informational; redundant draw/write
counts are repeatable regression gates. No Google account or network is used.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter


def measure(source_root, destination):
    sys.path.insert(0, str(Path(source_root).resolve()))
    import tkinter as tk
    from tkinter import ttk
    from analytics_tool.app import App

    errors = []
    App.report_callback_exception = lambda _, exc_type, exc, tb: errors.append(
        (exc_type.__name__, str(exc)))
    app = App()
    try:
        assert not app.connected and not app.active_profile(), "Use an isolated offline checkout"
        app.maxsize(2000, 1200)
        app.overrideredirect(True)
        overview, tracking = app.overview_tab, app.tracking_tab
        app.open_section(overview)
        app.geometry("1334x678+0+0")
        app.update()
        overview.example()
        app.update()
        assert overview.tree.get_children() and overview.comparison_charts[0].find_all()

        counts = Counter()
        def watch(widget, name, label, predicate=lambda args, kwargs: True):
            original = getattr(widget, name)
            def perform(*args, **kwargs):
                if predicate(args, kwargs):
                    counts[label] += 1
                return original(*args, **kwargs)
            setattr(widget, name, perform)

        watch(app.viewport.canvas, "itemconfigure", "viewport_size_writes")
        watch(overview.tree, "column", "overview_column_writes", lambda a, k: "width" in k)
        for canvas in overview.comparison_charts:
            watch(canvas, "delete", "overview_chart_full_redraws", lambda a, k: a == ("all",))
        watch(tracking.chart, "delete", "tracking_chart_full_redraws", lambda a, k: a == ("all",))
        watch(app.traffic_tab.tree, "column", "traffic_column_writes", lambda a, k: "width" in k)

        def geometry(w, h):
            app.geometry(f"{w}x{h}+0+0")
            app.update()
            assert (app.winfo_width(), app.winfo_height()) == (w, h)

        def record(action):
            counts.clear()
            start = perf_counter()
            action()
            duration = (perf_counter() - start) * 1000
            assert not errors, errors
            return {"ms": round(duration, 2), "counts": dict(counts)}

        def drag():
            # Repeated width/height changes both across and within layout
            # thresholds, including the user's compact 760×450 size.
            for w, h in [(1334, 678), (1250, 650), (1200, 630), (1160, 620),
                         (1080, 610), (1000, 600), (940, 580), (890, 560),
                         (840, 500), (760, 450), (840, 550), (960, 600),
                         (1080, 610), (1160, 620), (1200, 630), (1250, 650),
                         (1334, 678)]:
                geometry(w, h)

        def duplicate_events(widgets):
            for _ in range(20):
                for widget in widgets:
                    widget.event_generate("<Configure>", width=widget.winfo_width(),
                                          height=widget.winfo_height(), when="tail")
            app.update()

        # Primitive requested sizes catch a larger source tile accidentally
        # changing the actual layout across themes or DPI.
        sizes = {}
        for theme in ("light", "dark"):
            app.ui_preferences["theme"] = theme
            app.apply_appearance()
            app.update()
            probe = ttk.Frame(app)
            widgets = (ttk.Button(probe, text="Resize"),
                       ttk.Button(probe, text="Resize", style="Primary.TButton"),
                       ttk.Entry(probe), ttk.Combobox(probe, values=("TR",)),
                       ttk.Frame(probe, style="Card.TFrame"))
            app.update_idletasks()
            sizes[theme] = [[w.winfo_reqwidth(), w.winfo_reqheight()] for w in widgets]
            probe.destroy()
        app.ui_preferences["theme"] = "light"
        app.apply_appearance()
        app.update()

        report = {"platform": sys.platform, "tk": app.tk.call("info", "patchlevel"),
                  "screen": [app.winfo_screenwidth(), app.winfo_screenheight()],
                  "scale": float(app.tk.call("tk", "scaling")), "requested_sizes": sizes}
        report["overview_drag"] = record(drag)
        selected = overview.tree.selection()
        report["overview_duplicate"] = record(lambda: duplicate_events(
            [app.viewport, overview, *[c for c in overview.comparison_charts if c.winfo_ismapped()]]))
        assert overview.tree.selection() == selected
        assert any(c.winfo_ismapped() and c.find_all() for c in overview.comparison_charts)

        app.open_section(tracking)
        tracking.example()
        tracking.panel.select(tracking.chart.master.master)
        app.update()
        assert tracking.chart.winfo_ismapped() and tracking.chart.find_all()
        report["tracking_drag"] = record(drag)
        report["tracking_duplicate"] = record(lambda: duplicate_events([app.viewport, tracking.chart]))
        assert tracking.chart.find_all()

        traffic = app.traffic_tab
        app.open_section(traffic)
        traffic.source.set("csv")
        traffic.switch_source()
        traffic.example()
        app.update()
        report["traffic_drag"] = record(drag)
        report["traffic_duplicate"] = record(lambda: duplicate_events([app.viewport, traffic]))
        assert traffic.tree.get_children()

        geometry(760, 450)
        assert app.viewport.horizontal.winfo_ismapped() and app.viewport.vertical.winfo_ismapped()
        app.viewport.canvas.xview_moveto(1)
        app.viewport.canvas.yview_moveto(1)
        app.update()
        assert app.viewport.canvas.xview()[0] > 0 and app.viewport.canvas.yview()[0] > 0
        geometry(1500, 850)
        assert not app.viewport.horizontal.winfo_ismapped() and not app.viewport.vertical.winfo_ismapped()
        assert app.viewport.canvas.xview()[0] == app.viewport.canvas.yview()[0] == 0
        assert not errors, errors
        output = Path(destination)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report), flush=True)
    finally:
        app.destroy()


def compare(before, after):
    base = json.loads(Path(before).read_text(encoding="utf-8"))
    candidate = json.loads(Path(after).read_text(encoding="utf-8"))
    assert base["requested_sizes"] == candidate["requested_sizes"], (
        "ttk tile must not change requested geometry", base["requested_sizes"], candidate["requested_sizes"])
    for phase, counter in (("overview_duplicate", "overview_chart_full_redraws"),
                           ("overview_duplicate", "overview_column_writes"),
                           ("overview_duplicate", "viewport_size_writes"),
                           ("tracking_duplicate", "tracking_chart_full_redraws"),
                           ("traffic_duplicate", "traffic_column_writes")):
        original = base[phase]["counts"].get(counter, 0)
        new = candidate[phase]["counts"].get(counter, 0)
        assert original > 0, ("baseline did not exercise resize path", phase, counter)
        assert new == 0, ("redundant drawing or writes persisted", phase, counter, original, new)
    for phase in ("overview_drag", "tracking_drag", "traffic_drag"):
        print(f"{phase}: {base[phase]['ms']}ms -> {candidate[phase]['ms']}ms (host-specific)")
        print(f"  {base[phase]['counts']} -> {candidate[phase]['counts']}")
    print("RESIZE_ACCEPTANCE: requested dimensions, no-op writes, charts and scrolling all passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output")
    parser.add_argument("--compare", nargs=2)
    args = parser.parse_args()
    if args.compare:
        compare(*args.compare)
    else:
        if not args.output:
            parser.error("--output is required when measuring")
        measure(args.source_root, args.output)
