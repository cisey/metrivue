"""Metrivue entry point: no arguments opens GUI; URL arguments use SiteHealth CLI."""
import sys

def main(argv=None):
    argv = sys.argv if argv is None else argv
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

if __name__ == "__main__":
    raise SystemExit(main())
