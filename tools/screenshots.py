"""Capture only the Windows app client area, using a mock keyboard."""
import ctypes
from pathlib import Path
import time
import win32gui
import win32ui
from PIL import Image
from app.ui.main_window import App


def capture(app):
    hwnd = app.winfo_id()
    w, h = app.winfo_width(), app.winfo_height()
    handle = win32gui.GetDC(hwnd)
    source = win32ui.CreateDCFromHandle(handle)
    dc = source.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(source, w, h)
    old = dc.SelectObject(bmp)
    try:
        if not ctypes.windll.user32.PrintWindow(hwnd, dc.GetSafeHdc(), 3):
            raise RuntimeError("PrintWindow failed")
        im = Image.frombytes("RGB", (w, h), bmp.GetBitmapBits(True), "raw", "BGRX")
        if len(set(im.convert("L").getdata())) < 80:
            raise RuntimeError("Empty capture")
        return im
    finally:
        dc.SelectObject(old)
        dc.DeleteDC()
        source.DeleteDC()
        win32gui.ReleaseDC(hwnd, handle)
        win32gui.DeleteObject(bmp.GetHandle())


def main():
    out = Path("docs/screenshots")
    out.mkdir(parents=True, exist_ok=True)
    app = App(mock=True)
    try:
        app.geometry("1020x680+0+0")
        for theme, page, name in [
            ("Abyss", "lighting", "lighting"), ("Carbon", "workshop", "workshop"),
            ("Carbon", "lighting", "carbon"), ("Emerald", "lighting", "emerald"),
            ("Violet Night", "lighting", "violet"), ("Light Glass", "lighting", "glass"),
            ("Light Warm", "lighting", "warm"),
            ("Carbon", "profiles", "profiles"), ("Carbon", "diag", "diagnostics"),
            ("Light Glass", "workshop", "light-theme")]:
            app.change_theme(theme)
            app.show_page(page)
            end = time.monotonic() + 2
            while time.monotonic() < end:
                app.update()
                time.sleep(.02)
            im = capture(app)
            print(name, im.size)
            im.save(out / (name + ".png"))
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
