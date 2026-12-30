import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from analytics_tool.appearance import PALETTES, preferences, read_preferences, write_preferences, translate, window_geometry, rounded_rows
from tools.build_pilot import MODULES, ROOT, build


class AppearanceTests(unittest.TestCase):
    def test_preferences_roundtrip_and_invalid(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ui.json"
            self.assertEqual(read_preferences(path), {"theme": "light", "language": "tr"})
            write_preferences(path, {"theme": "dark", "language": "en"})
            self.assertEqual(read_preferences(path), {"theme": "dark", "language": "en"})
            path.write_text("invalid", encoding="utf-8")
            self.assertEqual(read_preferences(path), preferences(None))
            self.assertEqual(preferences({"theme": "other", "language": "en"}), {"theme": "light", "language": "en"})

    def test_language_is_display_only(self):
        self.assertEqual(translate("Genel Bakış", "en"), "Overview")
        self.assertEqual(translate("Genel Bakış", "tr"), "Genel Bakış")
        self.assertEqual(translate("properties/123", "en"), "properties/123")
        self.assertEqual(translate("Neyin değiştiğini gör. Nedenini anla.", "en"), "See what changed. Understand why.")

    def test_small_screen_geometry(self):
        self.assertEqual(window_geometry(1366, 768), "1334x678")
        self.assertEqual(window_geometry(1920, 1080), "1440x850")

    def test_rounded_surface_spans(self):
        spans = rounded_rows()
        self.assertEqual(spans, spans[::-1])
        self.assertEqual(spans[9], (0, 18))
        self.assertGreater(spans[0][0], 0)
        self.assertTrue(all(0 <= a < b <= 18 for a,b in spans))
        soft = rounded_rows(24, 9)
        self.assertEqual(soft, soft[::-1])
        self.assertGreater(soft[0][0], spans[0][0])
        self.assertEqual(soft[12], (0, 24))
        self.assertTrue(all(0 <= a < b <= 24 for a,b in soft))

    def test_larger_tiles_keep_every_corner_and_flat_edge_pixel(self):
        from analytics_tool.appearance import (_rounded_image, CONTROL_TILE, CARD_TILE,
                                               SURFACE_LAYOUT_SIZE, SURFACE_BORDER)
        # A pure pixel model of the old 24×24 generator, independent of Tk.
        size, radius = 24, 9
        spans = rounded_rows(size, radius)
        old = [[None] * size for _ in range(size)]
        for y, (left, right) in enumerate(spans):
            old[y][left:right] = ["border"] * (right-left)
            if 0 < y < size-1:
                a = max(left+1, spans[y-1][0], spans[y+1][0])
                b = min(right-1, spans[y-1][1], spans[y+1][1])
                old[y][a:b] = ["fill"] * (b-a)

        class PhotoModel:
            def __init__(self, master, width, height):
                self.pixels = [[None] * width for _ in range(height)]

            def put(self, color, to):
                x1, y1, x2, y2 = to
                for y in range(y1, y2):
                    self.pixels[y][x1:x2] = [color] * (x2-x1)

        self.assertEqual((SURFACE_LAYOUT_SIZE, SURFACE_BORDER), (24, 10))
        for width, height in ((24, 24), CONTROL_TILE, CARD_TILE):
            with self.subTest(size=(width, height)), patch("analytics_tool.appearance.tk.PhotoImage", PhotoModel):
                image = _rounded_image(None, "fill", "border", tile=(width, height))
                def old_coord(pos, length):
                    if pos < SURFACE_BORDER:
                        return pos
                    if pos >= length-SURFACE_BORDER:
                        return size-(length-pos)
                    return SURFACE_BORDER+(pos-SURFACE_BORDER) % (size-2*SURFACE_BORDER)
                expected = [[old[old_coord(y, height)][old_coord(x, width)]
                             for x in range(width)] for y in range(height)]
                self.assertEqual(image.pixels, expected)
        # A Tk card of 900×450 previously tiles the 4×4 centre
        # 220×108 times. The 108×44 centre of the larger tile uses 9×10.
        from math import ceil
        old_tiles = ceil(880 / 4) * ceil(430 / 4)
        new_tiles = ceil(880 / (CARD_TILE[0]-20)) * ceil(430 / (CARD_TILE[1]-20))
        self.assertLess(new_tiles, old_tiles/100)

    def test_palette_contrast(self):
        def luminance(color):
            c = [int(color[i:i+2], 16)/255 for i in (1, 3, 5)]
            c = [x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in c]
            return sum(x*y for x,y in zip(c, (.2126,.7152,.0722)))
        for p in PALETTES.values():
            for role in ("text", "muted", "good", "bad", "warn", "accent", "disabled"):
                a,b = sorted((luminance(p[role]), luminance(p["surface"])))
                self.assertGreaterEqual((b+.05)/(a+.05), 4.5, (role,p))
            a,b = sorted((luminance(p["selected_text"]), luminance(p["selected"])))
            self.assertGreaterEqual((b+.05)/(a+.05), 4.5)
            for foreground, background in (("accent", "header"), ("muted", "header"),
                                           ("on_primary", "primary"), ("on_primary", "primary_hover"),
                                           ("on_primary", "primary_pressed")):
                a,b = sorted((luminance(p[foreground]), luminance(p[background])))
                self.assertGreaterEqual((b+.05)/(a+.05), 4.5, (foreground, background))

    def test_package_manifest_and_no_private_files(self):
        self.assertEqual(set(MODULES), {p.name for p in (ROOT / "analytics_tool").glob("*.py")})
        with tempfile.TemporaryDirectory() as folder:
            first = build(destination=Path(folder)/"a.zip")
            second = build(destination=Path(folder)/"b.zip")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertIn("Metrivue/baslat.bat", names)
                self.assertIn("Metrivue/analytics_tool/appearance.py", names)
                self.assertFalse(any(x in name for name in names for x in ("token.json", "client_secret.json", "ui_settings.json", "site_profiles.json", "ciktilar/", ".sqlite")))
                manifest = archive.read("Metrivue/SHA256SUMS.txt").decode()
                for line in manifest.splitlines():
                    digest, path = line.split("  ", 1)
                    self.assertEqual(hashlib.sha256(archive.read("Metrivue/" + path)).hexdigest(), digest)
                extracted = Path(folder) / "extracted"
                archive.extractall(extracted)
            pkg = extracted / "Metrivue"
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            env["PYTHONPATH"] = str(pkg)
            result = subprocess.run(
                [sys.executable, "-c",
                 "import analytics_tool.app; from analytics_tool.page_analysis import demo_output; assert 'TEMSİLİ' in demo_output()"],
                cwd=pkg, env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
