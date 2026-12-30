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


def contrast(a, b):
    def luminance(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))

    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


def check_button_contrast(app):
    import customtkinter as ctk
    from app.ui.widgets import RECORDED

    required = {"Firmware version (07 FD)", "Load selected", "Export...", "Import...",
                "Deep scan HID", "Save HID info", "Recover connection", "Clear",
                "Save log", "Check for updates", "Visit project website"}
    scores = []
    for ref, props in RECORDED:
        btn = ref()
        if not isinstance(btn, ctk.CTkButton) or not btn.winfo_exists():
            continue
        if btn.cget("fg_color") != T.GLASS_2 or "text_color_disabled" not in props:
            continue
        label = btn.cget("text")
        required.discard(label)
        assert btn.cget("text_color") == T.TEXT_SOFT, label
        assert btn.cget("text_color_disabled") == T.DISABLED, label
        for key in ("fg_color", "hover_color"):
            score = contrast(btn.cget("text_color"), btn.cget(key))
            assert score >= 4.5, (label, key, score)
            scores.append(score)
    assert not required, required
    assert app.cancel_btn.cget("text_color_disabled") == T.DISABLED
    if T.active_name().startswith("Light"):
        for bg in (T.GLASS_2, T.DANGER):
            assert contrast(T.DISABLED, bg) >= 4.5
    print(f"Contrast {T.active_name()}: {len(scores)//2} buttons, minimum {min(scores):.2f}:1")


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
                import customtkinter as ctk
                assert not hasattr(app, "artwork_panel")
                assert not hasattr(app, "artwork_switch")
                assert app._min_width <= 860
                for scale in (1.0, 1.25):
                    ctk.set_widget_scaling(scale)
                    ctk.set_window_scaling(scale)
                    for size in ("1020x680", "860x530"):
                        app.geometry(size)
                        pump(1.2)
                        page = app.pages["lighting"]
                        panel = app.mode_surface
                        assert not errors, errors
                        assert panel.sheet is not None
                        assert panel.winfo_width() >= page._parent_canvas.winfo_width() * .9, (panel.winfo_geometry(), page.winfo_geometry(), page._parent_canvas.winfo_geometry())
                        assert len(panel.buttons) == 10
                        assert app.grid_size()[0] == 2
                        assert app.content.winfo_width() >= app.winfo_width() * .7
                        for button in panel.buttons:
                            assert button.tile is not None
                            assert button.winfo_x()+button.winfo_width() <= panel.winfo_width()+1
                            assert button.winfo_y()+button.winfo_height() <= panel.winfo_height()+1
                        for widget in (app.apply_btn, app.off_btn, app.speed_slider.slider, app.dir_switch):
                            assert widget.winfo_ismapped()
                            assert widget.winfo_rootx()+widget.winfo_width() <= app.winfo_rootx()+app.winfo_width()
                        print("Lighting layout", size, scale, app.winfo_geometry(), panel.winfo_geometry())
                ctk.set_widget_scaling(1.0)
                ctk.set_window_scaling(1.0)
                app.geometry("1020x680")
                pump()
                app.mode_buttons["7"].command()
                pump()
                assert app.mode_key == "7" and app.mode_buttons["7"].active
                app.change_theme("Light Warm")
                pump()
                for name in ("workshop", "profiles", "diag", "about", "lighting"):
                    app.show_page(name)
                    pump(0.55)
                    assert app.pages[name]._aphoto is not None, f"{name}: missing background"
                check_button_contrast(app)
                for theme in ("Light Glass", "Light Warm", "Abyss", "Light Glass"):
                    app.change_theme(theme)
                    pump(.4)
                    check_button_contrast(app)
                assert app.mode_surface.sheet is not None
                assert app.mode_surface.sheet.getpixel((18, 20)) == Image.new("RGB", (1, 1), T.GLASS).getpixel((0, 0))
                app.show_page("about")
                pump()
                app._update_checked(U.ReleaseInfo("v99.9.9", True))
                assert "Update" in app.nav_buttons["about"].cget("text")
                assert "v99.9.9" in app._update_message
                app._update_checked(U.ReleaseInfo("v1.13.0", False))
                assert "latest version" in app._update_message
                assert not errors, errors
            finally:
                app.destroy()
                T.set_theme(old_theme, notify=False)
    print("Compact integrated wallpaper and About updater mock GUI smoke passed.")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ArtworkTests))
    if not result.wasSuccessful():
        sys.exit(1)
    if "--gui" in sys.argv:
        gui_smoke()
