"""Live audio analysis for Music mode.

Primary source: WASAPI loopback (system audio, Windows) via the `soundcard`
package. Fallback: microphone input. Produces `AudioSnapshot(level, bands)`.
"""
from __future__ import annotations

import math
import threading
import time

import numpy as np

try:
    import soundcard as sc
    HAS_SOUNDCARD = True
except Exception:
    HAS_SOUNDCARD = False


class AudioSnapshot:
    __slots__ = ("level", "bands")

    def __init__(self, level, bands):
        self.level = level
        self.bands = bands


class AudioAnalyzer(threading.Thread):
    """Captures audio and computes a smoothed level + log-spaced bands."""

    def __init__(self, n_bands=10, source="loopback", device_id=None):
        super().__init__(daemon=True)
        self.n_bands = n_bands
        self.source = source            # "loopback" | "mic"
        self.device_id = device_id
        self.snapshot = AudioSnapshot(0.0, [0.0] * n_bands)
        self._stop = threading.Event()
        self.error = None
        self._smooth = [0.0] * n_bands
        self._lvl_smooth = 0.0
        self.SAMPLES = 1024
        self.RATE = 48000

    def stop(self):
        self._stop.set()

    # --------------------------------------------------------------- sources
    def _open_recorder(self):
        if not HAS_SOUNDCARD:
            raise RuntimeError("soundcard package not installed")
        if self.source == "loopback":
            for spk in sc.all_speakers():
                if self.device_id and spk.id != self.device_id:
                    continue
                try:
                    mic = sc.get_microphone(spk.id, include_loopback=True)
                    if mic is not None:
                        return mic.recorder(samplerate=self.RATE, blocksize=self.SAMPLES)
                except Exception:
                    continue
            # any loopback-capable mic
            for m in sc.all_microphones(include_loopback=True):
                if m.isloopback:
                    return m.recorder(samplerate=self.RATE, blocksize=self.SAMPLES)
            raise RuntimeError("no loopback audio source found")
        mic = (sc.default_microphone() if not self.device_id
               else sc.get_microphone(self.device_id))
        if mic is None:
            raise RuntimeError("no microphone found")
        return mic.recorder(samplerate=self.RATE, blocksize=self.SAMPLES)

    # ----------------------------------------------------------------- thread
    def run(self):
        while not self._stop.is_set():
            try:
                self._run_recorder()
            except Exception as e:
                self.error = str(e)
                if self._stop.wait(2.0):
                    return

    def _run_recorder(self):
        with self._open_recorder() as rec:
            self.error = None
            window = np.hanning(self.SAMPLES)
            freqs = np.fft.rfftfreq(self.SAMPLES, 1.0 / self.RATE)
            edges = np.logspace(np.log10(40), np.log10(12000), self.n_bands + 1)
            while not self._stop.is_set():
                try:
                    data = rec.record(numframes=self.SAMPLES)
                except Exception:
                    break
                mono = data.mean(axis=1)
                spec = np.abs(np.fft.rfft(mono * window))
                # level (RMS, scaled)
                lvl = float(np.sqrt(np.mean(mono ** 2)) * 9.0)
                self._lvl_smooth = 0.72 * self._lvl_smooth + 0.28 * min(1.5, lvl)
                # bands (log spaced mean magnitude)
                new_bands = []
                for i in range(self.n_bands):
                    lo, hi = np.searchsorted(freqs, edges[i]), np.searchsorted(freqs, edges[i + 1])
                    m = float(spec[lo:max(lo + 1, hi)].mean()) if hi > lo else 0.0
                    v = min(1.0, m / 1200.0)
                    self._smooth[i] = 0.68 * self._smooth[i] + 0.32 * v
                    new_bands.append(min(1.0, self._smooth[i]))
                self.snapshot = AudioSnapshot(min(1.0, self._lvl_smooth), new_bands)
