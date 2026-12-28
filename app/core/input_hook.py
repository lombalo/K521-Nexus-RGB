"""Global key-listener for Reactive Typing (optional, pynput based).

Maps HID usage codes (as in the layout JSON) to LED indices and feeds the
effect engine's `pressed` map. Falls back silently when pynput is missing
(e.g. unsupported display server).
"""
from __future__ import annotations

import threading
import time

from .. import config as C
from .leds import build_key_map

try:
    import pynput  # noqa: F401
    HAS_KEYLISTENER_OK = True
except Exception:
    HAS_KEYLISTENER_OK = False


def _code_from_pynput(key):
    """Translate a pynput key into the layout's HID usage code."""
    try:
        from pynput.keyboard import KeyCode, Key
    except Exception:
        return None
    if isinstance(key, KeyCode):
        ch = (key.char or "").lower()
        if not ch:
            # non-printable KeyCode has .vk
            return _vk_to_usage(getattr(key, "vk", None))
        if ch in "abcdefghijklmnopqrstuvwxyz":
            return 0x04 + (ord(ch) - ord("a"))
        if ch in "0123456789":
            # digits row: 1->0x1E .. 0->0x27
            return 0x1E + ((int(ch) + 9) % 10)
        simple = {" ": 0x2C, "`": 0x35, "-": 0x2D, "=": 0x2E, "[": 0x2F,
                  "]": 0x30, "\\": 0x31, ";": 0x33, "'": 0x34, ",": 0x36,
                  ".": 0x37, "/": 0x38, "\n": 0x28, "\t": 0x2B}
        if ch in simple:
            return simple[ch]
        return None
    special = {
        Key.esc: 0x29, Key.f1: 0x3A, Key.f2: 0x3B, Key.f3: 0x3C, Key.f4: 0x3D,
        Key.f5: 0x3E, Key.f6: 0x3F, Key.f7: 0x40, Key.f8: 0x41, Key.f9: 0x42,
        Key.f10: 0x43, Key.f11: 0x44, Key.f12: 0x45,
        Key.enter: 0x28, Key.tab: 0x2B, Key.space: 0x2C, Key.backspace: 0x2A,
        Key.caps_lock: 0x39, Key.shift: 0xE1, Key.shift_r: 0xE5,
        Key.ctrl: 0xE0, Key.ctrl_r: 0xE4, Key.alt: 0xE2, Key.alt_r: 0xE6,
        Key.cmd: 0xE3, Key.cmd_r: 0xE7,
        Key.up: 0x52, Key.down: 0x51, Key.left: 0x50, Key.right: 0x4F,
        Key.delete: 0x4C, Key.home: 0x4A, Key.end: 0x4D,
        Key.page_up: 0x4B, Key.page_down: 0x4E, Key.insert: 0x49,
        Key.print_screen: 0x46, Key.scroll_lock: 0x47, Key.pause: 0x48,
    }
    return special.get(key)


def _vk_to_usage(vk):
    if not isinstance(vk, int):
        return None
    if 0x41 <= vk <= 0x5A:            # A..Z
        return 0x04 + (vk - 0x41)
    if 0x30 <= vk <= 0x39:            # 0..9
        return 0x1E + ((vk - 0x30 + 9) % 10)
    vk_map = {0x20: 0x2C, 0x0D: 0x28, 0x09: 0x2B, 0x08: 0x2A, 0x1B: 0x29,
              0x70: 0x3A, 0x71: 0x3B, 0x72: 0x3C, 0x73: 0x3D, 0x74: 0x3E,
              0x75: 0x3F, 0x76: 0x40, 0x77: 0x41, 0x78: 0x42, 0x79: 0x43,
              0x7A: 0x44, 0x7B: 0x45}
    return vk_map.get(vk)


class KeyListener(threading.Thread):
    def __init__(self, engine):
        super().__init__(daemon=True)
        self.engine = engine
        keys, _ = build_key_map()
        self.usage_to_led = {}
        for k in keys:
            if k["led_active"]:
                self.usage_to_led.setdefault(k["code"], k["light_index"])
        self._stop = threading.Event()
        self.error = None

    def stop(self):
        self._stop.set()

    def run(self):
        try:
            from pynput import keyboard
        except Exception as e:
            self.error = f"pynput unavailable: {e}"
            return

        def on_press(key):
            code = _code_from_pynput(key)
            if code is None:
                return
            led = self.usage_to_led.get(code)
            if led is not None:
                self.engine.note_press(led)

        try:
            with keyboard.Listener(on_press=on_press) as listener:
                while not self._stop.is_set() and listener.running:
                    time.sleep(0.2)
                listener.stop()
        except Exception as e:
            self.error = str(e)

