"""Metrivue entry point: no arguments opens GUI; URL arguments use SiteHealth CLI."""
import os
import sys
import threading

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
            from tkinter import ttk
            style = ttk.Style(app)
            for theme in ("light", "dark", "light"):
                app.ui_preferences["theme"] = theme
                app.apply_appearance()
                app.update_idletasks()
                assert style.theme_use() == "Metrivue_" + theme
                assert style.layout("TButton")[0][0] == "MV.Button"
                assert style.layout("Primary.TButton")[0][0] == "MV.Primary"
                assert style.layout("TNotebook.Tab")[0][0] == "MV.Tab"
                app.open_section(app.overview_tab)
                app.overview_tab.example()
                app.update_idletasks()
                assert app.overview_tab.comparison_charts[0].find_all()
                for child in (app.page_tab, app.traffic_tab, app.metrics_tab,
                              app.health_tab, app.technical_tab, app.publisher_tab, app.tracking_tab):
                    app.open_section(child)
                    app.update_idletasks()
                    assert app.tabs.select() == str(child if child.master == app.tabs else child.master)
            for child in (app.page_tab, app.traffic_tab, app.metrics_tab,
                          app.health_tab, app.technical_tab, app.publisher_tab, app.tracking_tab):
                app.open_section(child)
                app.update_idletasks()
                assert app.tabs.select() == str(child if child.master == app.tabs else child.master)
            app.open_section(app.overview_tab)
            app.geometry("840x650")
            app.update()
            app.overview_tab.example()
            app.update()
            overview = app.overview_tab
            assert overview.compact_charts and overview.chart_picker.winfo_ismapped()
            assert overview.comparison_charts[0].winfo_ismapped()
            assert not overview.comparison_charts[1].winfo_ismapped()
            overview.chart_choice.set(1)
            overview.layout_charts()
            app.update()
            assert overview.comparison_charts[1].winfo_ismapped()
            assert not overview.comparison_charts[0].winfo_ismapped()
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
                assert heading == column == "center", (col, heading, column)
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
