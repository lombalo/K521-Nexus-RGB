"""Regression checks for optional Nexus artwork; --gui adds mock UI smoke."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

from app.ui import artwork, theme as T


class ArtworkTests(unittest.TestCase):
    def test_bundled_asset_and_sidebar(self):
        self.assertTrue(artwork.available(), "bundled Nexus character is missing")
        for w, h in ((192, 110), (192, 255), (220, 480)):
            for dark, bg in ((True, "#0c1322"), (False, "#eef2f9")):
                got = artwork.sidebar_image(w, h, bg, dark)
                self.assertEqual(got.size, (w, h))
                self.assertIsNotNone(ImageChops.difference(
                    got, Image.new("RGB", (w, h), bg)).getbbox())
                self.assertEqual(got.getpixel((0, 0)), Image.new("RGB", (1, 1), bg).getpixel((0, 0)))

    def test_wallpaper_fades_and_preserves_size(self):
        for w, h in ((760, 600), (900, 2400), (1280, 900)):
            base = Image.new("RGB", (w, h), "#101525")
            dark = artwork.wallpaper_image(base, True)
            light = artwork.wallpaper_image(base, False)
            self.assertEqual(dark.size, base.size)
            self.assertEqual(light.size, base.size)
            self.assertEqual(dark.getpixel((0, h // 2)), base.getpixel((0, h // 2)))
            self.assertEqual(dark.getpixel((w - 1, h - 1)), base.getpixel((w - 1, h - 1)))
            self.assertIsNotNone(ImageChops.difference(base, dark).getbbox())
            self.assertNotEqual(dark.tobytes(), light.tobytes())

    def test_missing_art_graceful_fallback(self):
        base = Image.new("RGB", (200, 200), "#101525")
        with patch.object(artwork, "_portrait", return_value=None):
            self.assertFalse(artwork.available())
            self.assertIs(artwork.wallpaper_image(base, True), base)
            self.assertEqual(artwork.sidebar_image(200, 200, "#101525", True).tobytes(),
                             base.tobytes())

    def test_persist_art_toggle_and_theme(self):
        old_theme, old_art = T.active_name(), T.artwork_enabled()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(T, "_settings_path", return_value=str(Path(tmp) / "settings.json")):
                try:
                    T.load_choice()
                    self.assertTrue(T.artwork_enabled())
                    T.set_artwork_enabled(False)
                    T.set_theme("Light Glass", notify=False)
                    T.load_choice()
                    self.assertEqual(T.active_name(), "Light Glass")
                    self.assertFalse(T.artwork_enabled())
                    T.set_artwork_enabled(True)
                    T.load_choice()
                    self.assertTrue(T.artwork_enabled())
                finally:
                    T.set_theme(old_theme, notify=False)
                    T.set_artwork_enabled(old_art)


def gui_smoke():
    """Exercise actual Tk images, page navigation, theme changes and toggle."""
    from app.ui.main_window import App
    old_theme, old_art = T.active_name(), T.artwork_enabled()
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(T, "_settings_path", return_value=str(Path(tmp) / "settings.json")):
            T.set_theme("Abyss", notify=False)
            T.set_artwork_enabled(True)
            app = App(mock=True)
            errors = []
            app.report_callback_exception = lambda typ, value, tb: errors.append(str(value))

            def pump(seconds=0.7):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    app.update()
                    time.sleep(0.02)

            try:
                pump(1.5)
                assert app.artwork_panel._photo is not None, "sidebar artwork not rendered"
                assert app.pages["lighting"]._asize[-1] is True
                app.artwork_var.set(False)
                app._toggle_artwork()
                pump()
                assert app.artwork_panel._photo is None
                assert app.pages["lighting"]._asize[-1] is False
                app.artwork_var.set(True)
                app._toggle_artwork()
                pump()
                app.change_theme("Light Glass")
                pump()
                assert app.artwork_panel._photo is not None
                for name in ("workshop", "profiles", "diag", "about", "lighting"):
                    app.show_page(name)
                    pump(0.5)
                    assert app.pages[name]._aphoto is not None, f"{name}: missing page background"
                app.change_theme("Abyss")
                app.geometry("980x680")
                pump()
                panel = app.artwork_panel
                assert panel.winfo_rooty() + panel.winfo_height() <= app.artwork_switch.winfo_rooty()
                assert not errors, errors
            finally:
                app.destroy()
                T.set_theme(old_theme, notify=False)
                T.set_artwork_enabled(old_art)
    print("Artwork GUI smoke test passed (mock device, themes, pages, resizing and toggle).")


if __name__ == "__main__":
    gui = "--gui" in sys.argv
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ArtworkTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    if gui:
        gui_smoke()
