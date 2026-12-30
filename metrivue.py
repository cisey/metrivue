"""Metrivue entry point: no arguments opens GUI; URL arguments use SiteHealth CLI."""
import os
import sys
import threading

def check_overview_layout(app, capture=None):
    """Actual Tk acceptance limited to the two reported window sizes."""
    from tkinter import ttk
    from analytics_tool.overview_display import detail as display_evidence

    def assert_readable(overview):
        tree, detail = overview.tree, overview.detail
        assert tree.winfo_ismapped() and detail.winfo_ismapped()
        rows = tree.get_children()
        assert len(rows) >= 3
        # At least three complete visible rows, not merely an existing widget.
        for item in rows[:3]:
            box = tree.bbox(item)
            assert box and box[1] + box[3] <= tree.winfo_height(), (box, tree.winfo_height())
        assert detail.winfo_height() >= 36, detail.winfo_height()
        assert detail.dlineinfo("1.0") and detail.dlineinfo("2.0"), detail.winfo_height()
        assert overview.source_button.winfo_ismapped()
        return tree.winfo_height(), detail.winfo_height()

    app.open_section(app.overview_tab)
    # Hosted Windows desktops can be smaller than the requested client size.
    # Raise Tk's test-window max before geometry; never change production sizing.
    app.maxsize(max(2000, app.winfo_screenwidth()), max(1200, app.winfo_screenheight()))
    overview = app.overview_tab
    for width, height in ((1334, 678), (840, 650)):
        app.geometry(f"{width}x{height}+0+0")
        app.update_idletasks()
        app.update()
        if (app.winfo_width(), app.winfo_height()) != (width, height):
            # A constrained CI window manager can still cap decorated windows.
            # Test the same exact Tk client area undecorated in that case.
            app.overrideredirect(True)
            app.geometry(f"{width}x{height}+0+0")
            app.update_idletasks()
            app.update()
        assert (app.winfo_width(), app.winfo_height()) == (width, height), (
            "client geometry", app.winfo_width(), app.winfo_height(), width, height)
        for theme in ("light", "dark"):
            app.ui_preferences["theme"] = theme
            app.apply_appearance()
            overview.chart_visible.set(True)
            overview.chart_choice.set(0)
            overview.example()
            app.update()
            assert ttk.Style(app).theme_use() == "Metrivue_" + theme
            assert overview.comparison_strip.winfo_ismapped()
            info = assert_readable(overview)
            rows = overview.tree.get_children()
            # Select a visible row through Tk and deliver the selection event;
            # avoid host-dependent synthetic double-click timing.
            target = rows[1]
            overview.tree.focus(target)
            overview.tree.selection_set(target)
            overview.tree.event_generate("<<TreeviewSelect>>")
            app.update()
            assert overview.tree.selection() == (target,), overview.tree.selection()
            evidence = overview.data["actions"][int(target)][3]
            assert display_evidence(evidence, app.ui_preferences["language"], overview.data["sample"]) in overview.detail.get("1.0", "end")
            assert overview.comparison_charts[0].find_all()
            if capture:
                capture(app, f"{width}x{height}-{theme}-open")
            if overview.compact_charts:
                assert overview.chart_picker.winfo_ismapped()
                overview.chart_picker.winfo_children()[1].invoke()
                app.update()
                assert overview.comparison_charts[1].winfo_ismapped()
                assert not overview.comparison_charts[0].winfo_ismapped()
                assert_readable(overview)
            else:
                assert all(chart.winfo_ismapped() for chart in overview.comparison_charts)
            table_width = overview.tree.winfo_width()
            text = overview.detail.get("1.0", "end")
            overview.chart_toggle.invoke()
            app.update()
            assert not overview.comparison_strip.winfo_ismapped()
            collapsed = assert_readable(overview)
            assert overview.tree.winfo_width() > table_width
            assert overview.tree.selection() == (target,)
            assert overview.detail.get("1.0", "end") == text
            if capture:
                capture(app, f"{width}x{height}-{theme}-closed")
            overview.chart_toggle.invoke()
            app.update()
            assert overview.comparison_strip.winfo_ismapped()
            assert_readable(overview)
            print(f"OVERVIEW {width}x{height} {theme} open table/detail={info} closed={collapsed}", flush=True)


def check_pilot_layout(app, capture=None):
    """Real Tk checks of the changed screen layouts; offline fixtures only."""
    from tkinter import ttk
    from analytics_tool.appearance import walk

    def visible(tree, count=3):
        rows = tree.get_children()
        assert len(rows) >= count, (str(tree), len(rows))
        assert tree.winfo_ismapped(), str(tree)
        for item in rows[:count]:
            box = tree.bbox(item)
            assert box and box[1] + box[3] <= tree.winfo_height(), (str(tree), box, tree.winfo_height())

    def detail_visible(detail):
        assert detail.winfo_ismapped() and detail.winfo_height() >= 36, (str(detail), detail.winfo_height())
        assert detail.dlineinfo("1.0") and detail.dlineinfo("2.0"), str(detail)

    def bounds():
        viewport = app.viewport
        canvas = viewport.canvas
        # In a fitting layout every control must stay within the original
        # client bounds. A DPI-scaled overflow is acceptable *only* if the
        # horizontal scrollbar exists and scrolling reveals the entire
        # control, not merely that its Tk widget is mapped.
        start_x, start_y = canvas.xview()[0], canvas.yview()[0]
        for widget in walk(app):
            if widget.winfo_ismapped() and isinstance(widget, (ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Entry)):
                right = widget.winfo_rootx() - app.winfo_rootx() + widget.winfo_width()
                if not viewport.horizontal.winfo_ismapped():
                    assert right <= app.winfo_width(), (str(widget), right, app.winfo_width())
                else:
                    assert viewport._contains(widget), str(widget)
                    assert canvas.xview()[1] - canvas.xview()[0] < 1, "horizontal scrollbar has no range"
                    viewport.reveal(widget)
                    app.update_idletasks()
                    left = widget.winfo_rootx() - canvas.winfo_rootx()
                    assert left >= -1 and left + widget.winfo_width() <= canvas.winfo_width() + 1, (
                        "unreachable horizontal control", str(widget), left, widget.winfo_width(), canvas.winfo_width())
        canvas.xview_moveto(start_x)
        canvas.yview_moveto(start_y)
        app.update_idletasks()

    check_overview_layout(app, capture)
    for width, height in ((1334, 678), (840, 650)):
        app.geometry(f"{width}x{height}+0+0")
        app.update()
        assert (app.winfo_width(), app.winfo_height()) == (width, height)
        for theme in ("light", "dark"):
            app.ui_preferences["theme"] = theme
            app.apply_appearance()
            for name, tab in (("traffic", app.traffic_tab), ("pages", app.page_tab),
                              ("technical", app.technical_tab), ("income", app.publisher_tab),
                              ("tracking", app.tracking_tab), ("metrics", app.metrics_tab)):
                app.open_section(tab)
                app.update()
                if name == "traffic":
                    tab.source.set("csv")
                    tab.switch_source()
                    app.update()
                    # All four date fields and CSV inputs must be reachable.
                    bounds()
                    tab.example()
                    app.update()
                    visible(tab.tree)
                    detail_visible(tab.detail)
                    tab.form_visible.set(True)
                    tab.toggle_form()
                    app.update()
                    bounds()
                    tab.form_visible.set(False)
                    tab.toggle_form()
                    # The selected example opens an actual read-only query table.
                    from tkinter import Toplevel
                    before = set(app.winfo_children())
                    assert str(tab.query_button.cget("state")) == "normal"
                    tab.query_button.invoke()
                    app.update()
                    dialogs = [w for w in app.winfo_children() if w not in before and isinstance(w, Toplevel)]
                    assert len(dialogs) == 1
                    query_tree = next(w for w in walk(dialogs[0]) if isinstance(w, ttk.Treeview))
                    visible(query_tree)
                    assert "—" in str(query_tree.item(query_tree.get_children()[-1], "values"))
                    dialogs[0].destroy()
                    # An exact translated status is display-only and reversible.
                    from analytics_tool.appearance import localize
                    raw = "İki CSV seçip tarih ve filtreleri onaylayın."
                    old_status = tab.status.get()
                    tab.status.set(raw)
                    localize(tab, "en")
                    status_label = next(w for w in walk(tab) if isinstance(w, ttk.Label) and hasattr(w, "_mv_relocalize")
                                        and app.getvar(w.cget("textvariable")) == "Choose two CSVs and confirm dates and filters.")
                    assert tab.status.get() == raw
                    localize(tab, app.ui_preferences["language"])
                    tab.status.set(old_status)
                elif name == "pages":
                    tab.example()
                    app.update()
                    visible(tab.tree)
                    # No real scan: detail text is a synthetic layout fixture.
                    tab.detail_text("TEMSİLİ teknik kayıt\nİkinci satır")
                    app.update()
                    detail_visible(tab.detail)
                elif name == "technical":
                    tab.example()
                    app.update()
                    visible(tab.tree)
                    tab.tree.selection_set(tab.tree.get_children()[0])
                    tab.show_detail()
                    app.update()
                    detail_visible(tab.detail)
                elif name == "income":
                    tab.example()
                    tab.breakdown.master.master.select(tab.breakdown.master)
                    app.update()
                    visible(tab.breakdown)
                elif name == "tracking":
                    tab.example()
                    tab.panel.select(tab.chart.master.master)
                    app.update()
                    visible(tab.point_table)
                    assert tab.chart.winfo_height() >= 80, tab.chart.winfo_height()
                    assert tab.chart.find_all()
                else:
                    original_language = app.ui_preferences["language"]
                    original_table, original_name = app.cur_table, app.cur_name
                    table = {"cols": [("Metrik", "text"), ("Bu dönem", "text"),
                                      ("Önceki dönem", "text"), ("Değişim", "delta")],
                             "rows": [["Oturum", "120", "100", 20], ["Hemen çıkma", "%40", "%50", -20],
                                      ["Kullanıcı", "", "100", None]],
                             "summary": True, "row_invert": [False, True, False]}
                    app.cur_table, app.cur_name = table, "GA · Özet"
                    app.render(table)
                    app.sort_state.pop((app.cur_name, 3), None)
                    app.sort_by(3)
                    assert table["rows"][-1][0] == "Kullanıcı"
                    for row, item in zip(table["rows"], app.tree.get_children()):
                        assert (("up",) if row[0] != "Kullanıcı" else ()) == tuple(app.tree.item(item, "tags"))
                    app.ui_preferences["language"] = "en"
                    app.apply_appearance()
                    app.update()
                    assert app.lb.get(0) == "GA · Summary"
                    assert app.tree.heading("c1", "text") == "Current period"
                    assert "Bounce rate" in [app.tree.item(i, "values")[0] for i in app.tree.get_children()]
                    assert "Hemen çıkma" in [r[0] for r in table["rows"]]
                    app.ui_preferences["language"] = original_language
                    app.cur_table, app.cur_name = original_table, original_name
                    app.apply_appearance()
                    app.render({"cols": [("Sayfa yolu", "text"), ("Görüntüleme", "int")],
                                "rows": [["/ornek-" + str(i), i] for i in range(10)]})
                    app.update()
                    visible(app.tree)
                    assert app.tree.column("c0", "width") >= 140
                app.update()
                bounds()
                if capture:
                    capture(app, f"{width}x{height}-{theme}-{name}")
                print(f"PILOT_LAYOUT {width}x{height} {theme} {name} OK", flush=True)


def _main(argv=None):
    argv = sys.argv if argv is None else argv
    if argv[1:] == ["--portable-check"] and getattr(sys, "frozen", False):
        from pathlib import Path
        from analytics_tool.config import BASE
        from analytics_tool.traffic_loss import demo_output
        from analytics_tool.app import App
        from google.auth.credentials import AnonymousCredentials
        from googleapiclient.discovery import build
        import google_auth_oauthlib.flow
        import google_auth_httplib2
        assert Path(BASE) == Path(sys.executable).resolve().parent
        assert "TEMSİLİ" in demo_output()
        for service, version in (("analyticsdata", "v1beta"), ("analyticsadmin", "v1beta"),
                                 ("searchconsole", "v1"), ("adsense", "v2")):
            build(service, version, credentials=AnonymousCredentials(),
                  static_discovery=True, cache_discovery=False)
        app = App()
        try:
            app.update_idletasks()
            app.update()
            assert len(app.tabs.tabs()) == 5
            check_overview_layout(app)
            app.open_section(app.traffic_tab)
            app.traffic_tab.source.set("google")
            app.traffic_tab.switch_source()
            assert all(not widget.winfo_manager() == "grid" for widget in app.traffic_tab.csv_widgets)
            assert all(var.get() for var in app.traffic_tab.dates)
            app.traffic_tab.source.set("csv")
            app.traffic_tab.switch_source()
            app.traffic_tab.example()
            assert app.traffic_tab.sample and app.traffic_tab.first[3] == -500
            app.technical_tab.insert("https://pilot.example/")
            app.clear_google_views()
            assert app.technical_tab.tree.get_children()
            app.open_section(app.metrics_tab)
            app.render({"cols": [("Metrik", "text"), ("Bu dönem", "text"), ("Önceki dönem", "text"), ("Değişim", "delta")],
                        "rows": [["Oturum", "120", "100", 20]], "summary": True})
            for col in ("c1", "c2", "c3"):
                heading = str(app.tree.heading(col, "anchor"))
                column = str(app.tree.column(col, "anchor"))
                assert heading == column == "e", (col, heading, column)
        finally:
            app.destroy()
        print("Portable package: sample CSV, offline Google discovery and Tk startup OK")
        return 0
    if argv[1:] == ["--traffic-demo"]:
        from analytics_tool.traffic_loss import demo_output
        print(demo_output())
        return 0
    if argv[1:] == ["--page-demo"]:
        from analytics_tool.page_analysis import demo_output
        print(demo_output())
        return 0
    if argv[1:] == ["--adsense-demo"]:
        from analytics_tool.publisher import demo_output
        print(demo_output())
        return 0
    if argv[1:] == ["--seo-demo"]:
        from analytics_tool.technical import demo_output
        print(demo_output())
        return 0
    if argv[1:] == ["--overview-demo"]:
        from analytics_tool.overview import demo, markdown
        print(markdown(demo()), end="")
        return 0
    if argv[1:] == ["--tracking-demo"]:
        from analytics_tool.tracking import demo_output
        print(demo_output())
        return 0
    if len(argv) > 1:
        from SiteHealth import cli
        return cli(argv)
    from analytics_tool.app import main as gui
    gui()
    return 0

def main(argv=None):
    argv = sys.argv if argv is None else argv
    gui = len(argv) == 1
    smoke = argv[1:] == ["--portable-check"] and getattr(sys, "frozen", False)
    windowed = sys.stdout is None or sys.stderr is None
    if not (gui or smoke or windowed):
        if getattr(sys, "frozen", False) and sys.platform == "win32" and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8")
        return _main(argv)  # Console launcher preserves the existing CLI output and errors.

    from analytics_tool.diagnostics import start_log, event, failure
    path = start_log()
    original = (sys.stdout, sys.stderr)
    with open(os.devnull, "w", encoding="utf-8") as sink:
        # Windowed PyInstaller/pythonw may set standard streams to None.
        # Discard incidental output (including OAuth links), don't dump it into logs.
        if sys.stdout is None:
            sys.stdout = sink
        if sys.stderr is None:
            sys.stderr = sink
        old_hook = threading.excepthook
        def thread_error(args):
            failure("worker.unhandled", args.exc_value, args.exc_traceback)
            if not windowed:
                old_hook(args)
        threading.excepthook = thread_error
        try:
            event("app.start")
            if windowed and not (gui or smoke):
                if sys.platform == "win32":
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(None, "Komut satırı için Metrivue-CLI.exe kullanın.",
                                                     "Metrivue", 0x40)
                return 2
            result = _main(argv)
            if smoke:
                event("portable.check.ok")
            return result
        except Exception as exc:
            failure("app.unhandled", exc)
            if not windowed:
                raise
            if smoke:
                return 1  # No blocking Windows dialog in automated smoke checks.
            if sys.platform == "win32":
                import ctypes
                note = "Uygulama başlatılamadı. " + ("Yerel teşhis kaydı: diagnostics/metrivue.log" if path
                                                     else "Teşhis dosyası yazılamadı; klasör izinlerini kontrol edin.")
                ctypes.windll.user32.MessageBoxW(None, note, "Metrivue", 0x10)
            return 1
        finally:
            event("app.exit")
            threading.excepthook = old_hook
            sys.stdout, sys.stderr = original


if __name__ == "__main__":
    raise SystemExit(main())
