"""Metrivue entry point: no arguments opens GUI; URL arguments use SiteHealth CLI."""
import sys

def main(argv=None):
    argv = sys.argv if argv is None else argv
    if len(argv) > 1:
        from SiteHealth import cli
        return cli(argv)
    from analytics_tool.app import main as gui
    gui()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
