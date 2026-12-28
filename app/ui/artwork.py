"""Local, optional Nexus character wallpaper and sidebar illustration.

Pure Pillow rendering: no hardware access, network, or extra dependencies.
The art stays *behind* the UI; UI cards and controls retain their theme colors.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageOps

ASSET_NAME = "nexus_character.jpg"


def artwork_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "app" / "assets" / ASSET_NAME


@lru_cache(maxsize=1)
def _portrait():
    try:
        with Image.open(artwork_path()) as source:
            return source.convert("RGB")
    except (OSError, ValueError):
        return None


def available() -> bool:
    return _portrait() is not None


def sidebar_image(width: int, height: int, background: str, dark: bool):
    """Fit the character to the available sidebar, with no layout effects."""
    w, h = max(1, int(width)), max(1, int(height))
    base = Image.new("RGB", (w, h), background)
    source = _portrait()
    if source is None or w < 20 or h < 20:
        return base
    portrait = ImageOps.fit(source, (w, h), Image.Resampling.LANCZOS,
                            centering=(0.5, 0.13))
    if not dark:
        portrait = Image.blend(portrait, base, 0.16)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1),
                                          radius=min(12, w // 4, h // 4), fill=255)
    # A short feather into the surrounding glass, particularly at the bottom.
    fade = Image.new("L", (1, h), 255)
    fd = fade.load()
    for y in range(h):
        fd[0, y] = int(255 * min(1.0, (h - 1 - y) / max(1, h * 0.13)))
    mask = ImageChops.multiply(mask, fade.resize((w, h)))
    return Image.composite(portrait, base, mask)


def wallpaper_image(base: Image.Image, dark: bool):
    """Composite a soft vignette of the same art into the upper-right page.

    Keep a natural portrait aspect ratio and avoid stretching it across a
    tall scrollable page. The fade leaves text-bearing panels untouched.
    """
    source = _portrait()
    w, h = base.size
    if source is None or w < 64 or h < 64:
        return base
    pw = min(w, max(180, round(w * 0.62)), 730)
    ph = min(h, round(pw * 1.5))
    portrait = ImageOps.fit(source, (pw, ph), Image.Resampling.LANCZOS,
                            centering=(0.5, 0.12))
    opacity = 0.52 if dark else 0.23
    # Smooth left-to-right entrance and lower fade, at native pixel size.
    xmask = Image.new("L", (pw, 1))
    xp = xmask.load()
    for x in range(pw):
        t = min(1.0, x / max(1, pw * 0.48))
        xp[x, 0] = int(255 * opacity * t * t * (3 - 2 * t))
    ymask = Image.new("L", (1, ph))
    yp = ymask.load()
    for y in range(ph):
        t = min(1.0, (ph - 1 - y) / max(1, ph * 0.27))
        yp[0, y] = int(255 * t * t * (3 - 2 * t))
    mask = ImageChops.multiply(xmask.resize((pw, ph)), ymask.resize((pw, ph)))
    out = base.copy()
    out.paste(portrait, (w - pw, 0), mask)
    return out
