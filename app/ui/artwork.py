"""Local Nexus character wallpaper, rendered behind the right-side visual area."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageColor, ImageOps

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


def right_wallpaper(width: int, height: int, background: str, dark: bool):
    """A full-height, naturally proportioned portrait with feathered edges.

    The image is never stretched to fit a tall, narrow window. A portrait crop
    is centered in the available space; the upper/lower areas fade into the
    active theme. The left edge blends into the adjacent application surface.
    """
    w, h = max(1, int(width)), max(1, int(height))
    base = Image.new("RGB", (w, h), background)
    source = _portrait()
    if source is None or w < 24 or h < 40:
        return base
    ph = min(h, max(40, round(w * 1.72)))
    yoff = max(0, (h - ph) // 2)
    portrait = ImageOps.fit(source, (w, ph), Image.Resampling.LANCZOS,
                            centering=(0.5, 0.15))
    # Soft ambient magenta/blue glow, bound to the current theme.
    tint = ImageColor.getrgb("#15143b" if dark else "#e5d9fa")
    bg = ImageColor.getrgb(background)
    px = Image.new("RGB", (1, h))
    for y in range(h):
        strength = (1 - abs((2 * y / max(1, h - 1)) - 1)) * (0.30 if dark else 0.25)
        px.putpixel((0, y), tuple(round(a + (b - a) * strength) for a, b in zip(bg, tint)))
    base = px.resize((w, h))
    if not dark:
        portrait = Image.blend(portrait, Image.new("RGB", (w, ph), background), 0.16)
    xmask = Image.new("L", (w, 1))
    for x in range(w):
        t = min(1.0, x / max(1, w * 0.20))
        xmask.putpixel((x, 0), round(255 * t * t * (3 - 2 * t)))
    ymask = Image.new("L", (1, ph))
    for y in range(ph):
        t = min(1.0, y / max(1, ph * 0.09),
                (ph - 1 - y) / max(1, ph * 0.18))
        ymask.putpixel((0, y), round(255 * t * t * (3 - 2 * t)))
    mask = ImageChops.multiply(xmask.resize((w, ph)), ymask.resize((w, ph)))
    base.paste(portrait, (0, yoff), mask)
    return base
