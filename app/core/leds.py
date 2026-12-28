"""LED layout: key -> LED index mapping and 6x19 matrix helpers.

Source of truth: official layouts/kb-k600t.xml (converted to k521_layout.json).
Matrix addressing (reverse engineered): light_index = row + 6*col, column-major,
6 rows. Upload size 110 LEDs -> 19 columns (last column partially populated).
"""
from __future__ import annotations

import json
import os

from .. import config as C

_LAYOUT_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                            "layouts", "k521_layout.json")

_layout_cache = None


def load_layout():
    global _layout_cache
    if _layout_cache is None:
        with open(_LAYOUT_PATH, "r", encoding="utf-8") as f:
            _layout_cache = json.load(f)
    return _layout_cache


def led_position(index: int):
    """Return (row, col) in the 6x19 matrix for a linear LED index."""
    return index % C.LED_ROWS, index // C.LED_ROWS


def build_key_map():
    """Return {light_index: [key, ...]} and [{...key...}] enriched with matrix pos."""
    layout = load_layout()
    keys = []
    by_led = {}
    for k in layout["keys"]:
        li = k["light_index"]
        row, col = led_position(min(li, C.LED_COUNT - 1))
        k2 = dict(k)
        k2["led_row"] = row
        k2["led_col"] = col
        k2["led_active"] = li < C.LED_COUNT
        keys.append(k2)
        by_led.setdefault(li, []).append(k2["name"])
    return keys, by_led


def build_matrix():
    """Return list of LED_COUNT (row,col) tuples for effect math."""
    return [led_position(i) for i in range(C.LED_COUNT)]


def default_frame(color=(0, 0, 0)):
    return [tuple(color)] * C.LED_COUNT


def color_bytes(frame):
    """Clamp a frame into byte tuples."""
    out = []
    for r, g, b in frame:
        out.append((max(0, min(255, int(r))),
                    max(0, min(255, int(g))),
                    max(0, min(255, int(b)))))
    return out
