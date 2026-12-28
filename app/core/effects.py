"""Software effect engine - generates 110-LED frames in real time.

This is where the app goes beyond the official software: instead of the six
onboard firmware effects, effects are rendered per-frame by the PC and streamed
to the keyboard through the custom-frame channels (0xF1 / 0x8B).

The engine is hardware-agnostic: it only produces frames; the device layer
decides how they are transmitted. This allows full offline testing.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque

from .. import config as C
from . import leds as L

# ---------------------------------------------------------------- utilities

def clamp(v):
    return max(0, min(255, int(v)))


def lerp(a, b, t):
    return a + (b - a) * t


def blend(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def hsv_to_rgb(h, s, v):
    h = (h % 360) / 360.0
    i = int(h * 6)
    f = h * 6 - i
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    r, g, b = [(v, t, p), (q, v, p), (p, v, t),
               (p, q, v), (t, p, v), (v, p, q)][i % 6]
    return (clamp(r * 255), clamp(g * 255), clamp(b * 255))


MATRIX = L.build_matrix()          # [(row,col) x 110]
MAX_ROW = C.LED_ROWS - 1
MAX_COL = max(c for _, c in MATRIX)

# central coordinates for radial effects
_center_row = MAX_ROW / 2.0
_center_col = max(c for _, c in MATRIX) / 2.0
RADIUS_MAX = max(math.hypot(r - _center_row, (c - _center_col) * 0.55)
                 for r, c in MATRIX)


# ---------------------------------------------------------------- registry

class Effect:
    def __init__(self, key, name, fn, desc=""):
        self.key, self.name, self.fn, self.desc = key, name, fn, desc


REGISTRY = {}


def effect(key, name, desc=""):
    def deco(fn):
        REGISTRY[key] = Effect(key, name, fn, desc)
        return fn
    return deco


# ------------------------------------------------------------ state helper

class Ctx:
    """Per-render context handed to each effect function."""
    def __init__(self, t, params, audio=None, pressed=None):
        self.t = t                      # seconds since effect start
        self.params = params            # dict: color1, color2, speed, density...
        self.audio = audio              # AudioSnapshot or None
        self.pressed = pressed          # {led_index: age_seconds} or None

    def speed(self, base=1.0):
        # speed slider 0..4 -> multiplier (official range 0..4)
        return base * (0.35 + 0.55 * self.params.get("speed", 3) ** 1.35)


# ------------------------------------------------------------- the effects

@effect("rainbow_wave", "Rainbow Wave",
        "Smooth rainbow flowing across the whole board")
def fx_rainbow_wave(ctx: Ctx):
    out = []
    sp = ctx.speed(2.2)
    scale = 0.20 * ctx.params.get("density", 3)
    for r, c in MATRIX:
        h = (c * scale + r * 12 + ctx.t * sp * 90) % 360
        out.append(hsv_to_rgb(h, 1.0, 1.0))
    return out


@effect("color_wave", "Dual-Color Wave",
        "Two chosen colors sweeping like a sine wave")
def fx_color_wave(ctx: Ctx):
    out = []
    sp = ctx.speed(2.0)
    c1, c2 = ctx.params.get("color1", C.DEFAULT_COLOR), ctx.params.get("color2", (255, 0, 80))
    scale = 0.55 * ctx.params.get("density", 3)
    for r, c in MATRIX:
        t = 0.5 + 0.5 * math.sin(c * scale + r * 0.6 - ctx.t * sp * 2.2)
        out.append(blend(c1, c2, t))
    return out


@effect("rain", "Rain", "Random drops falling down the columns")
def fx_rain(ctx: Ctx):
    rnd = ctx.params.setdefault("_rain", _RainState(ctx.params))
    return rnd.step(ctx)


class _RainState:
    def __init__(self, params=None):
        self.drops = []            # [col, row_float, hue_color, intensity]
        self.last = 0.0

    def step(self, ctx):
        import random
        now = ctx.t
        dt = min(0.1, now - self.last) if self.last else 0.016
        self.last = now
        speed = 6.0 * (0.4 + 0.2 * ctx.params.get("speed", 3))
        density = 0.35 + 0.35 * ctx.params.get("density", 3) / 4.0
        c1 = ctx.params.get("color1", (120, 200, 255))
        if random.random() < density * 6 * (dt * 60 / 30.0):
            self.drops.append([random.randrange(0, MAX_COL + 1), 0.0,
                               list(c1), 1.0])
        out = [(0, 0, 0)] * C.LED_COUNT
        alive = []
        for d in self.drops:
            d[1] += speed * dt
            r = int(d[1])
            if r <= MAX_ROW + 3:
                alive.append(d)
                fade = max(0.0, 1.0 - max(0.0, d[1] - MAX_ROW))
                col = (int(d[2][0] * fade), int(d[2][1] * fade), int(d[2][2] * fade))
                # trail
                tr = max(0.0, 0.35 - 0.15 * (d[1] % 1.0))
                for rr in (r, r - 1):
                    if 0 <= rr <= MAX_ROW:
                        idx = rr + 6 * d[0]
                        if idx < C.LED_COUNT:
                            base = out[idx]
                            add = tuple(int(x * (fade if rr == r else tr)) for x in d[2])
                            out[idx] = (min(255, base[0] + add[0]),
                                        min(255, base[1] + add[1]),
                                        min(255, base[2] + add[2]))
        self.drops = alive
        return out


@effect("ripple", "Ripple", "Color rings expanding from the center")
def fx_ripple(ctx: Ctx):
    c1 = ctx.params.get("color1", (0, 220, 255))
    c2 = (5, 8, 20)
    sp = ctx.speed(0.8)
    out = []
    phase = (ctx.t * sp) % 1.6
    for r, c in MATRIX:
        d = math.hypot(r - _center_row, (c - _center_col) * 0.55) / RADIUS_MAX
        v = max(0.0, 1.0 - abs((d - phase * 0.62) * 6.0))
        out.append(blend(c2, c1, v))
    return out


@effect("snake", "Retro Snake", "The hidden onboard snake, but software-driven and faster")
def fx_snake(ctx: Ctx):
    st = ctx.params.setdefault("_snake", _SnakeState())
    return st.step(ctx)


class _SnakeState:
    def __init__(self):
        self.body = deque([(0, 0)])
        self.food = (3, 10)
        self.dir = (0, 1)
        self.last = 0.0
        self.grow = 8

    def step(self, ctx):
        now = ctx.t
        interval = 0.16 - 0.022 * ctx.params.get("speed", 3)
        while now - self.last >= interval:
            self.last += interval
            head = self.body[0]
            self.dir = self._turn(head)
            nh = ((head[0] + self.dir[0]) % C.LED_ROWS,
                  (head[1] + self.dir[1]) % (MAX_COL + 1))
            self.body.appendleft(nh)
            if nh == self.food:
                self.grow += 3
                self.food = self._spawn_food()
            if self.grow > 0:
                self.grow -= 1
            else:
                self.body.pop()
        color = ctx.params.get("color1", (80, 255, 120))
        out = [(0, 0, 0)] * C.LED_COUNT
        n = len(self.body)
        for i, (r, c) in enumerate(self.body):
            f = 1.0 - 0.75 * (i / max(1, n - 1))
            idx = r + 6 * c
            if idx < C.LED_COUNT:
                out[idx] = (int(color[0] * f), int(color[1] * f), int(color[2] * f))
        fi = self.food[0] + 6 * self.food[1]
        if fi < C.LED_COUNT:
            out[fi] = (255, 60, 60)
        return out

    def _turn(self, head):
        r, c = head
        fr, fc = self.food
        if abs(fr - r) >= abs(fc - c):
            return ((1 if fr > r else -1), 0)
        return (0, (1 if fc > c else -1))

    def _spawn_food(self):
        import random
        while True:
            pos = (random.randrange(C.LED_ROWS), random.randrange(MAX_COL + 1))
            if pos not in self.body:
                return pos


@effect("starfield", "Stars Twinkle", "Random stars fade in and out")
def fx_starfield(ctx: Ctx):
    import random
    rnd = ctx.params.setdefault("_stars", [0.0] * C.LED_COUNT)
    density = 2 + int(ctx.params.get("density", 3))
    c1 = ctx.params.get("color1", (255, 255, 255))
    for _ in range(density):
        rnd[random.randrange(C.LED_COUNT)] = 1.0
    out = []
    decay = 2.5 * (0.4 + 0.2 * ctx.params.get("speed", 3))
    dt = 1 / 30.0
    for v in rnd:
        v = max(0.0, v - decay * dt)
        out.append((int(c1[0] * v), int(c1[1] * v), int(c1[2] * v)))
    ctx.params["_stars"] = rnd
    return out


@effect("fire", "Fireplace", "Warm fire simulation with embers")
def fx_fire(ctx: Ctx):
    st = ctx.params.setdefault("_fire", _FireState())
    return st.step(ctx)


class _FireState:
    def __init__(self):
        self.heat = [0.0] * C.LED_COUNT
        self.last = 0.0

    def step(self, ctx):
        now = ctx.t
        dt = min(0.1, now - self.last) if self.last else 0.016
        self.last = now
        cool = 0.9 * (0.5 + 0.25 * ctx.params.get("speed", 3))
        # cool down
        self.heat = [max(0.0, h - cool * dt - 0.02) for h in self.heat]
        # ignite bottom row randomly
        import random
        for c in range(MAX_COL + 1):
            if random.random() < 0.30:
                idx = MAX_ROW + 6 * c
                if idx < C.LED_COUNT:
                    self.heat[idx] = min(1.0, self.heat[idx] + random.uniform(0.4, 1.0))
        # heat rises
        new = self.heat[:]
        for r, c in MATRIX:
            idx = r + 6 * c
            up = (r + 1) + 6 * c
            if up < C.LED_COUNT and r < MAX_ROW:
                new[idx] = max(self.heat[idx], self.heat[up] * 0.82)
        self.heat = new
        out = []
        for h in self.heat:
            out.append(blend((20, 0, 0), (255, 180, 40), h) if h < 0.55
                       else blend((255, 180, 40), (255, 240, 200), (h - 0.55) / 0.45))
        return out


@effect("matrix_rain", "Matrix Rain", "Green code rain, hacker style")
def fx_matrix(ctx: Ctx):
    st = ctx.params.setdefault("_mtx", _MatrixState())
    return st.step(ctx)


class _MatrixState(_RainState):
    def step(self, ctx):
        ctx.params.setdefault("color1", (40, 255, 90))
        return super().step(ctx)


@effect("aurora", "Aurora", "Soft northern-light bands")
def fx_aurora(ctx: Ctx):
    c1 = ctx.params.get("color1", (0, 255, 160))
    c2 = ctx.params.get("color2", (80, 60, 255))
    sp = ctx.speed(1.0)
    out = []
    for r, c in MATRIX:
        v = 0.5 + 0.5 * math.sin(c * 0.7 + ctx.t * sp * 1.4 + math.sin(r * 0.9 + ctx.t * sp * 0.7))
        w = 0.5 + 0.5 * math.sin(r * 1.3 - ctx.t * sp * 0.9)
        col = blend(c1, c2, w)
        out.append(tuple(int(x * (0.25 + 0.75 * v)) for x in col))
    return out


@effect("breathing", "Color Breathing", "Whole-board breathe between two colors")
def fx_breathing(ctx: Ctx):
    c1, c2 = ctx.params.get("color1", (0, 120, 255)), ctx.params.get("color2", (255, 0, 120))
    sp = ctx.speed(1.0)
    t = 0.5 + 0.5 * math.sin(ctx.t * sp * 2.0)
    col = blend(c1, c2, t)
    v = 0.25 + 0.75 * t
    return [tuple(int(x * v) for x in col)] * C.LED_COUNT


@effect("typewriter", "Reactive Typing", "Keys light up when pressed and fade away")
def fx_typewriter(ctx: Ctx):
    pressed = ctx.pressed or {}
    base = ctx.params.get("color1", (0, 200, 255))
    base2 = ctx.params.get("color2", (255, 60, 60))
    out = [(3, 5, 10)] * C.LED_COUNT
    fade = 1.2 - 0.16 * ctx.params.get("speed", 3)
    for idx, age in pressed.items():
        if idx >= C.LED_COUNT:
            continue
        v = max(0.0, 1.0 - age / max(0.2, fade))
        col = blend(base, base2, min(1.0, age * 1.5))
        cur = out[idx]
        out[idx] = (max(cur[0], int(col[0] * v)),
                    max(cur[1], int(col[1] * v)),
                    max(cur[2], int(col[2] * v)))
    return out


@effect("pulse", "Audio Pulse", "Whole board pulses with the music volume")
def fx_pulse(ctx: Ctx):
    a = ctx.audio
    level = a.level if a else 0.0
    c1 = ctx.params.get("color1", (0, 220, 255))
    c2 = ctx.params.get("color2", (255, 0, 90))
    v = min(1.0, level * 1.6)
    col = blend(c2, c1, v)
    return [tuple(int(x * (0.12 + 0.88 * v)) for x in col)] * C.LED_COUNT


@effect("spectrum", "Audio Spectrum", "Frequency bars rising over the columns")
def fx_spectrum(ctx: Ctx):
    a = ctx.audio
    bands = a.bands if a else [0.0] * 10
    c1 = ctx.params.get("color1", (0, 255, 200))
    c2 = ctx.params.get("color2", (255, 30, 30))
    nb = len(bands)
    out = [(0, 0, 0)] * C.LED_COUNT
    for i, (r, c) in enumerate(MATRIX):
        b = min(nb - 1, int(c / (MAX_COL + 1) * nb))
        h = bands[b]
        lit = h * (MAX_ROW + 1)
        v = max(0.0, 1.0 - max(0.0, (MAX_ROW - r) - lit))
        col = blend(c1, c2, r / MAX_ROW)
        out[i] = tuple(int(x * v) for x in col)
    return out


@effect("vu", "Audio VU Row", "Bottom row is a live volume meter")
def fx_vu(ctx: Ctx):
    a = ctx.audio
    level = a.level if a else 0.0
    lit = level * (MAX_COL + 1)
    out = [(0, 0, 0)] * C.LED_COUNT
    for r, c in MATRIX:
        idx = r + 6 * min(c, MAX_COL)
        if idx >= C.LED_COUNT:
            continue
        v = max(0.0, 1.0 - max(0.0, c - lit))
        col = blend((0, 255, 120), (255, 40, 0), min(1.0, c / (MAX_COL + 1)))
        out[idx] = tuple(int(x * v) for x in col)
    return out


# ----------------------------------------------------------------- engine

class EffectEngine(threading.Thread):
    """Runs the active software effect at the configured FPS and pushes
    frames through the device."""

    def __init__(self, device, fps=C.DEFAULT_FPS, channel="frame"):
        super().__init__(daemon=True)
        self.device = device
        self.fps = fps
        self.channel = channel
        self.params = {"color1": C.DEFAULT_COLOR, "color2": (255, 0, 80),
                       "speed": 3, "density": 3}
        self.audio = None            # set by MusicPanel (AudioAnalyzer)
        self.pressed = {}            # led_index -> age (input hook feeds this)
        self._effect_key = "rainbow_wave"
        self._stop_evt = threading.Event()
        self._pause = threading.Event()
        self._lock = threading.Lock()
        self._last_frame = None
        self.started_at = 0.0
        self.actual_fps = 0.0
        self.render_error = None
        self._frame_cb = None

    # ------------------------------------------------------------ control
    def set_effect(self, key):
        with self._lock:
            self._effect_key = key
            self.started_at = time.time()
            for k in list(self.params):
                if k.startswith("_"):
                    del self.params[k]
            self.pressed.clear()

    def effect_key(self):
        return self._effect_key

    def stop(self):
        self._stop_evt.set()

    def pause(self):
        self._pause.set()

    def resume(self):
        self.started_at = time.time()
        self._pause.clear()

    def paused(self):
        return self._pause.is_set()

    def on_frame(self, cb):
        """Optional callback (called from the engine thread - keep it cheap,
        no tkinter calls). UI should use last_frame() + polling instead."""
        self._frame_cb = cb

    def last_frame(self):
        with self._lock:
            return self._last_frame

    def note_press(self, led_index):
        if led_index is not None and led_index < C.LED_COUNT:
            with self._lock:
                self.pressed[led_index] = 0.0

    # -------------------------------------------------------------- thread
    def run(self):
        interval = 1.0 / max(5, self.fps)
        last_report = time.time()
        frames = 0
        while not self._stop_evt.is_set():
            t0 = time.time()
            try:
                frame = self.render_frame()
                with self._lock:
                    self._last_frame = frame
                if not self._pause.is_set():
                    self.device.stream_frame(frame, self.channel)
                if self._frame_cb:
                    self._frame_cb(frame)
            except Exception as e:                            # keep thread alive
                self.render_error = e
                import sys as _sys
                print("engine frame error:", repr(e), file=_sys.stderr)
            frames += 1
            now = time.time()
            if now - last_report >= 1.0:
                self.actual_fps = frames / (now - last_report)
                frames = 0
                last_report = now
            # plain sleep is GIL-friendly; Windows timer resolution is raised
            # to 1 ms at startup (timeBeginPeriod), Linux is ~1-4 ms anyway
            remaining = interval - (time.time() - t0)
            if remaining > 0:
                time.sleep(remaining)

    def render_frame(self):
        key = self._effect_key
        fx = REGISTRY.get(key)
        if fx is None:
            return [(0, 0, 0)] * C.LED_COUNT
        now = time.time()
        aged = {}
        with self._lock:
            for i, born in list(self.pressed.items()):
                aged[i] = now - born
                if aged[i] > 4.0:
                    del self.pressed[i]
        ctx = Ctx(now - self.started_at, self.params, self.audio, aged)
        return L.color_bytes(fx.fn(ctx))
