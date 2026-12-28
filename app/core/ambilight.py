"""Ambilight: samples the screen edges with `mss` and paints the keyboard
with the ambient colors of each side (smoothing included)."""
from __future__ import annotations

import threading
import time

import numpy as np

try:
    import mss
    HAS_MSS = True
except Exception:
    HAS_MSS = False

from .. import config as C


class AmbilightEngine(threading.Thread):
    """Captures a downscaled frame of monitor `monitor_index` and derives
    per-column colors (left->right) + overall level."""

    def __init__(self, device=None, monitor_index=0, fps=30, intensity=1.0):
        super().__init__(daemon=True)
        self.device = device
        self.monitor_index = monitor_index
        self.fps = fps
        self.intensity = intensity
        self.mode = "columns"        # columns | rows | grid
        self.on_frame = None         # callback(leds_rgb)
        self._stop = threading.Event()
        self.error = None
        self._smooth = np.zeros((C.LED_ROWS, C.MATRIX_COLS, 3))

    def stop(self):
        self._stop.set()

    def _grab(self, sct):
        mon = sct.monitors[min(self.monitor_index + 1, len(sct.monitors) - 1)]
        img = np.asarray(sct.grab(mon), dtype=np.float32)
        # img shape: (h, w, 4) BGRA
        h, w = img.shape[:2]
        small = img[::max(1, h // 24), ::max(1, w // 48), :3][:, :, ::-1]  # RGB
        return small

    def _edges(self, small):
        h, w = small.shape[:2]
        top = small[: max(1, h // 6), :, :].mean(axis=0)          # (w, 3)
        bottom = small[-max(1, h // 6):, :, :].mean(axis=0)
        left = small[:, : max(1, w // 6), :].mean(axis=1)         # (h, 3)
        right = small[:, -max(1, w // 6):, :].mean(axis=1)
        return top, bottom, left, right

    def run(self):
        if not HAS_MSS:
            self.error = "mss package not installed"
            return
        interval = 1.0 / max(5, self.fps)
        with mss.mss() as sct:
            while not self._stop.is_set():
                t0 = time.time()
                try:
                    small = self._grab(sct)
                    top, bottom, left, right = self._edges(small)
                    frame = self._paint(top, bottom, left, right)
                    if self.on_frame:
                        self.on_frame(frame)
                    if self.device is not None:
                        self.device.stream_frame(frame, self.device_channel)
                except Exception as e:
                    self.error = str(e)
                delay = interval - (time.time() - t0)
                if delay > 0:
                    time.sleep(delay)

    device_channel = "frame"

    def _paint(self, top, bottom, left, right):
        from .effects import MATRIX
        frame = np.zeros((C.LED_COUNT, 3), dtype=np.float32)
        a = self.intensity
        for i, (r, c) in enumerate(MATRIX):
            w_cols = C.MATRIX_COLS - 1
            fx = min(len(top) - 1, int(c / max(1, w_cols) * (len(top) - 1)))
            col_top = top[fx]
            fb = min(len(bottom) - 1, int(c / max(1, w_cols) * (len(bottom) - 1)))
            col_bottom = bottom[fb]
            fl = min(len(left) - 1, int(r / C.LED_ROWS * (len(left) - 1)))
            col_left = left[fl]
            fr_ = min(len(right) - 1, int(r / C.LED_ROWS * (len(right) - 1)))
            col_right = right[fr_]
            rgb = (col_top + col_bottom + col_left + col_right) * (a / 4.0)
            self._smooth[r, min(c, C.MATRIX_COLS - 1)] = (
                0.75 * self._smooth[r, min(c, C.MATRIX_COLS - 1)] + 0.25 * rgb)
            s = self._smooth[r, min(c, C.MATRIX_COLS - 1)]
            frame[i] = np.clip(s, 0, 255)
        return [tuple(int(v) for v in px) for px in frame]
