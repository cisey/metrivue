"""Capture actual Windows Tk windows for the two-size overview acceptance."""
import base64
import ctypes
from pathlib import Path
import sys

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics_tool.app import App
from metrivue import check_overview_layout


def main(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    app = App()
    user32 = ctypes.windll.user32
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]

    def capture(root, name):
        root.update_idletasks()
        root.update()
        hwnd = user32.GetAncestor(root.winfo_id(), 2)
        shot = ImageGrab.grab(window=hwnd)
        assert shot.width >= root.winfo_width() and shot.height >= root.winfo_height(), shot.size
        assert shot.convert("RGB").getcolors(256) is None or len(shot.convert("RGB").getcolors(256)) > 10, "blank screenshot"
        path = destination / (name + ".png")
        shot.save(path)
        # Small log thumbnails let the reviewer inspect the actual window;
        # full, unmodified PNGs remain in the workflow artifact.
        shot.thumbnail((850, 700))
        import io
        output = io.BytesIO()
        shot.save(output, format="PNG")
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        for i in range(0, len(encoded), 4000):
            print(f"MVSHOT {name} {i//4000:04d} {encoded[i:i+4000]}", flush=True)

    try:
        check_overview_layout(app, capture)
    finally:
        app.destroy()


if __name__ == "__main__":
    main(sys.argv[1])
