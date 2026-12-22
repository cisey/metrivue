"""Capture actual Tk client areas on an adequately sized virtual display."""
import base64
from pathlib import Path
import sys

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics_tool.app import App
from metrivue import check_pilot_layout


def main(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    app = App()
    def capture(root, name):
        root.update_idletasks()
        root.update()
        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        assert x >= 0 and y >= 0 and x+w <= root.winfo_screenwidth() and y+h <= root.winfo_screenheight(), (
            "client not entirely on the capture display", x, y, w, h)
        shot = ImageGrab.grab(bbox=(x, y, x+w, y+h))
        assert shot.size == (w, h), shot.size
        colors = shot.convert("RGB").getcolors(256)
        assert colors is None or len(colors) > 10, "blank screenshot"
        path = destination / (name + ".png")
        shot.save(path)
        # Small log thumbnails let the reviewer inspect the actual window;
        # full, unmodified PNGs remain in the workflow artifact.
        if not name.endswith(("-open", "-closed")):
            return
        shot.thumbnail((850, 700))
        import io
        output = io.BytesIO()
        shot.save(output, format="PNG")
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        for i in range(0, len(encoded), 4000):
            print(f"MVSHOT {name} {i//4000:04d} {encoded[i:i+4000]}", flush=True)

    try:
        check_pilot_layout(app, capture)
    finally:
        app.destroy()


if __name__ == "__main__":
    main(sys.argv[1])
