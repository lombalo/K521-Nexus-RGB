"""Keyboard canvas: interactive per-key visual editor + live effect preview.

Renders the 104 keys from the official layout, supports:
  * left-drag painting with the active color
  * right-drag erasing
  * live preview frames from the effect engine (via set_preview)
  * per-key tooltip-ish status line callback
"""
from __future__ import annotations

import tkinter as tk

from ..core import leds as L
from .. import config as C


class KeyboardCanvas(tk.Frame):
    def __init__(self, master, on_paint=None, on_pick=None, cell=30, pad=3,
                 status_cb=None, **kw):
        super().__init__(master, **kw)
        self.on_paint = on_paint            # cb(light_index, color_or_None)
        self.on_pick = on_pick              # cb(key_name)
        self.status_cb = status_cb
        layout = L.load_layout()
        self.keys, self.by_led = L.build_key_map()
        self.led_colors = [(0, 0, 0)] * C.LED_COUNT      # live preview state
        self.custom = {}                                  # led_index -> (r,g,b)
        self.custom_mode = False
        self.cell = cell
        self.pad = pad

        bw = layout["board_width"]
        bh = layout["board_height"]
        scale = cell / 28.0
        W = int(bw * scale) + 20
        H = int(bh * scale) + 20
        self.canvas = tk.Canvas(self, width=W, height=H, bg="#10131a",
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.rects = {}
        for k in self.keys:
            x, y, w, h = k["x"], k["y"], k["w"], k["h"]
            x1 = 10 + x * scale
            y1 = 10 + y * scale
            x2 = x1 + max(10, w * scale)
            y2 = y1 + max(10, h * scale)
            tag = f"key{k['code']}_{k['row']}_{k['col']}"
            rid = self.canvas.create_rectangle(x1, y1, x2, y2, fill="#171b25",
                                               outline="#2a3040", width=1, tags=tag)
            label = k["desc"]
            cid = None
            if len(label) <= 3 and h >= 24 and w >= 24:
                cid = self.canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2,
                                              text=label, fill="#8b93a5",
                                              font=("Segoe UI", max(7, int(cell * 0.28))))
            self.rects[rid] = {"key": k, "label_id": cid, "tag": tag}
            self.canvas.tag_bind(tag, "<Button-1>", self._click)
            self.canvas.tag_bind(tag, "<Button-3>", self._rclick)
            self.canvas.tag_bind(tag, "<Enter>", self._hover)
            self.canvas.tag_bind(tag, "<ButtonRelease-1>", self._release)

        self.canvas.bind("<B1-Motion>", self._drag)
        self._painting = False

    # ------------------------------------------------------------ painting
    def _key_at(self, event):
        items = self.canvas.find_overlapping(event.x - 1, event.y - 1,
                                             event.x + 1, event.y + 1)
        for it in items:
            if it in self.rects:
                return self.rects[it]
        return None

    def _click(self, event):
        self._painting = True
        self._apply(event, erase=False)

    def _rclick(self, event):
        self._painting = True
        self._apply(event, erase=True)

    def _drag(self, event):
        if self._painting:
            self._apply(event, erase=(event.num == 3))

    def _release(self, event):
        self._painting = False

    def _hover(self, event):
        r = self._key_at(event)
        if r and self.status_cb:
            k = r["key"]
            led = k["light_index"]
            shared = self.by_led.get(led, [])
            extra = " (shared LED)" if len(shared) > 1 else ""
            act = "" if k["led_active"] else " [beyond 110-LED range]"
            self.status_cb(f"{k['name']}  -  LED {led}{extra}{act}")

    def _apply(self, event, erase):
        r = self._key_at(event)
        if not r:
            return
        k = r["key"]
        li = k["light_index"]
        if self.on_pick:
            self.on_pick(k["name"])
        if not k["led_active"]:
            return
        color = None if erase else self.current_color
        if self.on_paint:
            self.on_paint(li, color, r["key"])

    current_color = (0, 200, 255)

    def set_current_color(self, color):
        self.current_color = color

    # ------------------------------------------------------------- preview
    def set_preview(self, frame):
        """Update key fills from a 110-LED frame (engine callback)."""
        self.led_colors = frame
        # map led -> color
        led_color = {}
        for i, col in enumerate(frame):
            led_color[i] = col
        for rid, meta in self.rects.items():
            li = meta["key"]["light_index"]
            if not meta["key"]["led_active"]:
                col = (10, 12, 18)
            elif self.custom_mode and li in self.custom:
                col = self.custom[li]
            else:
                col = led_color.get(min(li, C.LED_COUNT - 1), (0, 0, 0))
            self._fill(rid, col)

    def _fill(self, rid, rgb):
        color = "#%02x%02x%02x" % tuple(max(0, min(255, v)) for v in rgb)
        self.canvas.itemconfigure(rid, fill=color)
        lid = self.rects[rid]["label_id"]
        if lid is not None:
            lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
            self.canvas.itemconfigure(lid, fill="#0c0e13" if lum > 140 else "#9aa2b1")

    # -------------------------------------------------------------- custom
    def paint_led(self, li, color):
        if color is None:
            self.custom.pop(li, None)
        else:
            self.custom[li] = tuple(color)
        self.refresh_custom()

    def set_custom_map(self, mapping):
        self.custom = {int(k): tuple(v) for k, v in mapping.items()}
        self.refresh_custom()

    def custom_mapping(self):
        return {li: list(v) for li, v in self.custom.items()}

    def clear_custom(self):
        self.custom.clear()
        self.refresh_custom()

    def refresh_custom(self):
        for rid, meta in self.rects.items():
            li = meta["key"]["light_index"]
            if meta["key"]["led_active"]:
                self._fill(rid, self.custom.get(li, (24, 28, 38)))
            else:
                self._fill(rid, (10, 12, 18))

    def enter_custom_mode(self):
        self.custom_mode = True
        self.refresh_custom()

    def exit_custom_mode(self):
        self.custom_mode = False
