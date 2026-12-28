"""Regression checks for the responsive right-side wallpaper; --gui adds mock UI smoke."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops
from app.ui import artwork, theme as T
from app.core import updater as U


class ArtworkTests(unittest.TestCase):
    def test_bundled_asset_and_right_wallpaper(self):
        self.assertTrue(artwork.available())
        for w, h in ((110, 680), (230, 700), (330, 800), (290, 380)):
            for dark, bg in ((True, "#05070d"), (False, "#eef2f9")):
                got = artwork.right_wallpaper(w, h, bg, dark)
                base = Image.new("RGB", (w, h), bg)
                self.assertEqual(got.size, (w, h))
                self.assertIsNotNone(ImageChops.difference(got, base).getbbox())
                self.assertEqual(got.getpixel((0, 0)), base.getpixel((0, 0)))
                self.assertEqual(got.getpixel((w - 1, h - 1)), base.getpixel((w - 1, h - 1)))

    def test_missing_asset_fallback(self):
        with patch.object(artwork, "_portrait", return_value=None):
            self.assertFalse(artwork.available())
            self.assertEqual(artwork.right_wallpaper(200, 600, "#101525", True).tobytes(),
                             Image.new("RGB", (200, 600), "#101525").tobytes())

    def test_old_toggle_preference_retired(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"theme":"Abyss","character_artwork":false}', encoding="utf-8")
            old = T.active_name()
            with patch.object(T, "_settings_path", return_value=str(path)):
                try:
                    T.load_choice()
                    T.set_theme("Light Glass", notify=False)
                    self.assertNotIn("character_artwork", path.read_text(encoding="utf-8"))
                    self.assertEqual(T.active_name(), "Light Glass")
                finally:
                    T.set_theme(old, notify=False)


def gui_smoke():
    from app.ui.main_window import App
    old_theme = T.active_name()
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(T, "_settings_path", return_value=str(Path(tmp) / "settings.json")):
            T.set_theme("Abyss", notify=False)
            app = App(mock=True)
            errors = []
            app.report_callback_exception = lambda typ, value, tb: errors.append(str(value))

            def pump(seconds=0.8):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    app.update()
                    time.sleep(0.02)

            try:
                app.geometry("1360x760")
                pump(2.5)
                assert not hasattr(app, "artwork_switch"), "obsolete switch remains"
                assert app.artwork_panel._photo is not None, (app.winfo_geometry(), app.artwork_panel.winfo_geometry(), app.artwork_panel.winfo_ismapped(), errors)
                assert app.artwork_panel.winfo_rootx() >= app.content.winfo_rootx() + app.content.winfo_width()
                for name in ("workshop", "profiles", "diag", "about", "lighting"):
                    app.show_page(name)
                    pump(0.55)
                    assert app.pages[name]._aphoto is not None, f"{name}: missing background"
                app.change_theme("Light Glass")
                pump()
                assert app.artwork_panel._photo is not None
                app.geometry("1200x680")
                pump()
                assert app.artwork_panel.winfo_rootx() >= app.content.winfo_rootx() + app.content.winfo_width()
                app.show_page("about")
                pump()
                app._update_checked(U.ReleaseInfo("v99.9.9", True))
                assert "Update" in app.nav_buttons["about"].cget("text")
                assert "v99.9.9" in app._update_message
                app._update_checked(U.ReleaseInfo("v1.11.1", False))
                assert "latest version" in app._update_message
                assert not errors, errors
            finally:
                app.destroy()
                T.set_theme(old_theme, notify=False)
    print("Right-side wallpaper and About updater mock GUI smoke passed.")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ArtworkTests))
    if not result.wasSuccessful():
        sys.exit(1)
    if "--gui" in sys.argv:
        gui_smoke()
