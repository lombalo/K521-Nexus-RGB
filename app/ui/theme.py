"""Theme engine of the K521 app - selectable glass themes, dark and light.

Every colour is looked up dynamically (module __getattr__, PEP 562) from the
ACTIVE theme, so `T.ACCENT` etc. always return the value of the selected
theme.  Six built-in themes: four dark (Abyss, Violet Night, Emerald, Carbon)
and two light (Light Glass, Light Warm).  The choice is stored per user in
app_settings.json and restored on the next start.

Decorative art (aurora page background, glass card sheets, glow banners,
mode dots) is baked once per theme+size with Pillow and cached.
"""
from __future__ import annotations

import json
import os
import weakref

import customtkinter as ctk

# ------------------------------------------------------------ themes
# keys: mode, ROOT_BG, PAGE, GLASS, GLASS_2, GLASS_HOVER, BORDER, BORDER_HI,
#       ACCENT, ACCENT_DIM, PRIMARY, PRIMARY_HOVER, SEL, SEL_HOVER,
#       DANGER, DANGER_HOVER, DANGER_TEXT, TEXT, TEXT_SOFT, TEXT_DIM,
#       DISABLED, OK, WARN, ERR, LOG_BG, LOG_FG, LIST_SELECT, CHIP, ON_ACCENT,
#       GLOWS, AURORA_STOPS, AURORA_BLOOMS, VIGNETTE, CARD_TOP, CARD_BOT,
#       CARD_RING, CARD_GLOSS

THEMES = {
    "Abyss": {
        "mode": "dark",
        "ROOT_BG": "#05070d", "PAGE": "#070b14",
        "GLASS": "#0c1322", "GLASS_2": "#131c30", "GLASS_HOVER": "#1b2540",
        "BORDER": "#202b46", "BORDER_HI": "#314063",
        "ACCENT": "#22d3ee", "ACCENT_DIM": "#0d5d78",
        "PRIMARY": "#0d7fa0", "PRIMARY_HOVER": "#1295b8",
        "SEL": "#0c3550", "SEL_HOVER": "#104663",
        "DANGER": "#3c1626", "DANGER_HOVER": "#5a2340",
        "DANGER_TEXT": "#ffb3c6",
        "TEXT": "#eef3fb", "TEXT_SOFT": "#d7e1f5", "TEXT_DIM": "#8fa0bd",
        "DISABLED": "#5d6880", "ON_ACCENT": "#041018",
        "LOG_BG": "#0a0f1c", "LOG_FG": "#9fd8ff", "LIST_SELECT": "#0e5468",
        "CHIP": "#060a14",
        "OK": "#34d399", "WARN": "#fbbf24", "ERR": "#fb7185",
        "GLOWS": [(34, 211, 238), (124, 92, 255), (236, 72, 153)],
        "AURORA_STOPS": [(9, 13, 26), (7, 10, 20), (5, 7, 14)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (16, 150, 190), 0.34), (0.90, 0.10, (110, 70, 220), 0.34),
            (0.82, 0.72, (190, 60, 160), 0.26), (0.12, 0.80, (20, 130, 110), 0.22),
            (0.50, 0.42, (60, 90, 210), 0.24)],
        "VIGNETTE": ((3, 4, 9), 0.45),
        "CARD_TOP": (26, 36, 60), "CARD_BOT": (10, 15, 27),
        "CARD_RING": (64, 80, 122), "CARD_GLOSS": (150, 180, 240),
    },
    "Violet Night": {
        "mode": "dark",
        "ROOT_BG": "#070510", "PAGE": "#0a0716",
        "GLASS": "#120c22", "GLASS_2": "#1a1332", "GLASS_HOVER": "#241a45",
        "BORDER": "#2c2150", "BORDER_HI": "#3f2f6e",
        "ACCENT": "#a78bfa", "ACCENT_DIM": "#5b3fa8",
        "PRIMARY": "#6d3fd4", "PRIMARY_HOVER": "#8452e8",
        "SEL": "#2a1f4d", "SEL_HOVER": "#362963",
        "DANGER": "#3c1626", "DANGER_HOVER": "#5a2340",
        "DANGER_TEXT": "#ffb3c6",
        "TEXT": "#f0eefb", "TEXT_SOFT": "#ddd6f3", "TEXT_DIM": "#9a8fc0",
        "DISABLED": "#645a85", "ON_ACCENT": "#12081f",
        "LOG_BG": "#0c0819", "LOG_FG": "#c4b5fd", "LIST_SELECT": "#4c3a8c",
        "CHIP": "#080512",
        "OK": "#34d399", "WARN": "#fbbf24", "ERR": "#fb7185",
        "GLOWS": [(167, 139, 250), (236, 72, 153), (34, 211, 238)],
        "AURORA_STOPS": [(10, 7, 20), (8, 6, 16), (6, 4, 12)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (110, 70, 220), 0.38), (0.90, 0.10, (190, 60, 160), 0.30),
            (0.82, 0.72, (90, 60, 200), 0.28), (0.12, 0.80, (30, 80, 160), 0.20),
            (0.50, 0.42, (140, 70, 210), 0.24)],
        "VIGNETTE": ((4, 2, 10), 0.45),
        "CARD_TOP": (38, 28, 66), "CARD_BOT": (13, 9, 26),
        "CARD_RING": (94, 72, 150), "CARD_GLOSS": (190, 170, 255),
    },
    "Emerald": {
        "mode": "dark",
        "ROOT_BG": "#040806", "PAGE": "#060c09",
        "GLASS": "#0a1511", "GLASS_2": "#11221b", "GLASS_HOVER": "#1a3328",
        "BORDER": "#1d3a2e", "BORDER_HI": "#2c5242",
        "ACCENT": "#34d399", "ACCENT_DIM": "#0d6e4d",
        "PRIMARY": "#0c8a5f", "PRIMARY_HOVER": "#12a974",
        "SEL": "#0c3d2e", "SEL_HOVER": "#11503c",
        "DANGER": "#3c1626", "DANGER_HOVER": "#5a2340",
        "DANGER_TEXT": "#ffb3c6",
        "TEXT": "#eaf7f0", "TEXT_SOFT": "#d3ecdf", "TEXT_DIM": "#86ab98",
        "DISABLED": "#587a68", "ON_ACCENT": "#03140c",
        "LOG_BG": "#081109", "LOG_FG": "#6ee7b7", "LIST_SELECT": "#116e56",
        "CHIP": "#050a07",
        "OK": "#fbbf24", "WARN": "#fb923c", "ERR": "#fb7185",
        "GLOWS": [(52, 211, 153), (34, 211, 238), (124, 92, 255)],
        "AURORA_STOPS": [(6, 12, 9), (5, 9, 7), (4, 7, 6)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (16, 170, 120), 0.34), (0.90, 0.10, (20, 120, 150), 0.30),
            (0.82, 0.72, (100, 200, 140), 0.22), (0.12, 0.80, (16, 150, 190), 0.22),
            (0.50, 0.42, (30, 130, 110), 0.26)],
        "VIGNETTE": ((2, 6, 4), 0.45),
        "CARD_TOP": (20, 44, 36), "CARD_BOT": (8, 15, 12),
        "CARD_RING": (60, 110, 90), "CARD_GLOSS": (150, 230, 200),
    },
    "Carbon": {
        "mode": "dark",
        "ROOT_BG": "#0a0b0d", "PAGE": "#0d0f12",
        "GLASS": "#15181d", "GLASS_2": "#1d2127", "GLASS_HOVER": "#272c34",
        "BORDER": "#2a2f38", "BORDER_HI": "#3c434e",
        "ACCENT": "#4cc2ff", "ACCENT_DIM": "#1a5f85",
        "PRIMARY": "#2a6f96", "PRIMARY_HOVER": "#3385b3",
        "SEL": "#1d3242", "SEL_HOVER": "#26425a",
        "DANGER": "#331a1a", "DANGER_HOVER": "#4c2626",
        "DANGER_TEXT": "#ffb3b3",
        "TEXT": "#eef1f5", "TEXT_SOFT": "#d5dbe4", "TEXT_DIM": "#8f98a6",
        "DISABLED": "#5d6570", "ON_ACCENT": "#04121c",
        "LOG_BG": "#0f1216", "LOG_FG": "#9fd0ff", "LIST_SELECT": "#26506b",
        "CHIP": "#0b0d10",
        "OK": "#34d399", "WARN": "#fbbf24", "ERR": "#fb7185",
        "GLOWS": [(120, 150, 190), (76, 194, 255), (90, 110, 150)],
        "AURORA_STOPS": [(12, 13, 16), (10, 11, 13), (8, 9, 11)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (40, 90, 140), 0.30), (0.90, 0.10, (70, 80, 130), 0.28),
            (0.82, 0.72, (90, 90, 110), 0.20), (0.12, 0.80, (30, 110, 140), 0.20),
            (0.50, 0.42, (50, 70, 110), 0.22)],
        "VIGNETTE": ((5, 5, 6), 0.45),
        "CARD_TOP": (38, 44, 54), "CARD_BOT": (16, 18, 22),
        "CARD_RING": (74, 82, 96), "CARD_GLOSS": (170, 190, 220),
    },
    "Light Glass": {
        "mode": "light",
        "ROOT_BG": "#eef2f9", "PAGE": "#f2f5fb",
        "GLASS": "#ffffff", "GLASS_2": "#e9eef7", "GLASS_HOVER": "#dbe6f4",
        "BORDER": "#c9d5e8", "BORDER_HI": "#aec2dd",
        "ACCENT": "#0891b2", "ACCENT_DIM": "#67b8cd",
        "PRIMARY": "#0369a1", "PRIMARY_HOVER": "#0284c7",
        "SEL": "#cfe9f5", "SEL_HOVER": "#bce2f2",
        "DANGER": "#fce7ef", "DANGER_HOVER": "#f9cfdd",
        "DANGER_TEXT": "#be123c",
        "TEXT": "#0d1524", "TEXT_SOFT": "#1e2a40", "TEXT_DIM": "#5a6b8a",
        "DISABLED": "#9aa8c0", "ON_ACCENT": "#ffffff",
        "LOG_BG": "#f6f9fd", "LOG_FG": "#0b4a6f", "LIST_SELECT": "#bfe0f0",
        "CHIP": "#dde6f2",
        "OK": "#0a8a5f", "WARN": "#b45309", "ERR": "#dc2626",
        "GLOWS": [(14, 165, 200), (140, 110, 240), (230, 110, 180)],
        "AURORA_STOPS": [(242, 246, 252), (236, 241, 250), (229, 236, 247)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (90, 190, 230), 0.20), (0.90, 0.10, (150, 120, 240), 0.18),
            (0.82, 0.72, (240, 140, 200), 0.14), (0.12, 0.80, (110, 210, 170), 0.12),
            (0.50, 0.42, (120, 150, 240), 0.14)],
        "VIGNETTE": ((216, 226, 240), 0.40),
        "CARD_TOP": (255, 255, 255), "CARD_BOT": (240, 245, 252),
        "CARD_RING": (176, 195, 222), "CARD_GLOSS": (255, 255, 255),
    },
    "Light Warm": {
        "mode": "light",
        "ROOT_BG": "#f7f3ec", "PAGE": "#f9f6f0",
        "GLASS": "#ffffff", "GLASS_2": "#f1ebdf", "GLASS_HOVER": "#e8dfcd",
        "BORDER": "#ded2bc", "BORDER_HI": "#c8b899",
        "ACCENT": "#d97706", "ACCENT_DIM": "#e2a75a",
        "PRIMARY": "#b45309", "PRIMARY_HOVER": "#d97706",
        "SEL": "#fbe8cc", "SEL_HOVER": "#f8dcb2",
        "DANGER": "#fce7ef", "DANGER_HOVER": "#f9cfdd",
        "DANGER_TEXT": "#be123c",
        "TEXT": "#221a0e", "TEXT_SOFT": "#3a2d18", "TEXT_DIM": "#7a6a50",
        "DISABLED": "#b0a48c", "ON_ACCENT": "#ffffff",
        "LOG_BG": "#faf7f1", "LOG_FG": "#7c4a03", "LIST_SELECT": "#f2d9ac",
        "CHIP": "#ece2cf",
        "OK": "#0a8a5f", "WARN": "#b45309", "ERR": "#dc2626",
        "GLOWS": [(234, 160, 60), (230, 110, 120), (200, 130, 240)],
        "AURORA_STOPS": [(250, 247, 240), (247, 242, 232), (243, 236, 224)],
        "AURORA_BLOOMS": [
            (0.14, 0.12, (240, 180, 90), 0.20), (0.90, 0.10, (230, 130, 140), 0.16),
            (0.82, 0.72, (210, 140, 240), 0.13), (0.12, 0.80, (150, 210, 170), 0.12),
            (0.50, 0.42, (240, 170, 110), 0.14)],
        "VIGNETTE": ((233, 224, 206), 0.40),
        "CARD_TOP": (255, 255, 255), "CARD_BOT": (248, 243, 233),
        "CARD_RING": (205, 188, 158), "CARD_GLOSS": (255, 255, 255),
    },
}
DEFAULT_THEME = "Abyss"

_active_name = DEFAULT_THEME
_active = THEMES[DEFAULT_THEME]
_artwork_enabled = True
_listeners = []          # callables run after a theme switch


def active_name():
    return _active_name


def theme_names():
    return list(THEMES.keys())


def is_dark():
    return _active["mode"] == "dark"


def __getattr__(name):
    """PEP 562: unknown attributes resolve to the active theme's colours,
    so `T.ACCENT` always reflects the currently selected theme."""
    try:
        return _active[name]
    except KeyError:
        raise AttributeError(f"theme has no colour '{name}'") from None


def _settings_path():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "K521_NexusRGB", "app_settings.json")


def _read_settings():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def load_choice():
    global _active_name, _active, _artwork_enabled
    data = _read_settings()
    name = data.get("theme")
    if isinstance(name, str) and name in THEMES:
        _active_name, _active = name, THEMES[name]
    _artwork_enabled = data.get("character_artwork", True) is not False


def save_choice(name):
    try:
        path = _settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = _read_settings()
        data.update(theme=name, character_artwork=_artwork_enabled)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass


def artwork_enabled():
    return _artwork_enabled


def set_artwork_enabled(enabled):
    global _artwork_enabled
    _artwork_enabled = bool(enabled)
    save_choice(_active_name)


def color_map_between(old_name, new_name):
    """Map every colour hex of the old theme to its counterpart in the new
    theme, so recorded widgets can be restyled in place (no rebuild)."""
    old, new = THEMES[old_name], THEMES[new_name]
    mapping = {}
    for key, val in old.items():
        if isinstance(val, str) and val.startswith("#"):
            mapping[val] = new.get(key, val)
    return mapping


def add_listener(fn):
    """fn() runs after every theme switch (rebuild / re-render hooks).
    Stored as a WeakMethod, so destroyed widgets drop out automatically."""
    try:
        ref = weakref.WeakMethod(fn)
    except TypeError:
        return
    if not any(r() is fn for r in _listeners if r() is not None):
        _listeners.append(ref)


def set_theme(name, notify=True):
    """Select a theme, re-bake the art and re-render everything."""
    global _active_name, _active
    if name not in THEMES:
        return
    _active_name, _active = name, THEMES[name]
    save_choice(name)          # photo caches are theme-keyed: keep them warm
    apply_appearance()
    if notify:
        for ref in list(_listeners):
            fn = ref()
            if fn is None:
                try:
                    _listeners.remove(ref)
                except ValueError:
                    pass
                continue
            try:
                fn()
            except Exception:
                pass


def apply_appearance():
    ctk.set_appearance_mode(_active["mode"])


def apply_window_chrome(win):
    """Native title bar in the theme's colours (Win10 1809+/Win11)."""
    import ctypes
    try:
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
    except Exception:
        return

    def colorref(hexs):
        h = hexs.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return r | (g << 8) | (b << 16)

    def set32(attr, val):
        v = ctypes.c_uint(val)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(v), 4)
        except Exception:
            pass

    dark = is_dark()
    set32(20, 1 if dark else 0)                                # dark mode
    set32(35, colorref("#0a0f1a" if dark else "#eef2f9"))      # caption
    set32(36, colorref("#d7e1f5" if dark else "#1e2a40"))      # caption text
    border = "#202b46" if dark else "#c9d5e8"
    try:
        v = ctypes.c_uint(colorref(border))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(v), 4)
        v3 = ctypes.c_uint(0xFF000000 | colorref(border))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(v3), 4)
    except Exception:
        pass


# ------------------------------------------------------------ fonts
# Defaults; init_fonts() upgrades them to the best family installed
# (Segoe UI Variable on Win11, Bahnschrift + Cascadia Mono as fallbacks).
F_LOGO      = ("Segoe UI", 34, "bold")
F_BRAND     = ("Segoe UI", 12, "bold")
F_PAGE      = ("Segoe UI", 20, "bold")
F_CARD      = ("Segoe UI", 15, "bold")
F_CARD_SM   = ("Segoe UI", 13, "bold")
F_BODY      = ("Segoe UI", 12)
F_SMALL     = ("Segoe UI", 11)
F_BUTTON    = ("Segoe UI", 13, "bold")
F_MONO      = ("Consolas", 11)
F_MONO_SM   = ("Consolas", 10)


def init_fonts(root):
    """Pick the nicest font family actually installed on this PC."""
    global F_LOGO, F_BRAND, F_PAGE, F_CARD, F_CARD_SM, F_BODY, F_SMALL
    global F_BUTTON, F_MONO, F_MONO_SM
    try:
        from tkinter import font as tkfont
        fams = set(tkfont.families(root))
    except Exception:
        return

    def fam(*candidates):
        for c in candidates:
            if c in fams:
                return c
        return "Segoe UI"

    display = fam("Segoe UI Variable Display", "Bahnschrift", "Segoe UI")
    text = fam("Segoe UI Variable Text", "Segoe UI")
    mono = fam("Cascadia Mono", "Cascadia Code", "Consolas")
    F_LOGO = (display, 34, "bold")
    F_BRAND = (text, 12, "bold")
    F_PAGE = (display, 21, "bold")
    F_CARD = (display, 14, "bold")
    F_CARD_SM = (display, 12, "bold")
    F_BODY = (text, 12)
    F_SMALL = (text, 11)
    F_BUTTON = (text, 12, "bold")
    F_MONO = (mono, 11)
    F_MONO_SM = (mono, 10)


# ------------------------------------------------------------ glow art
_GLOW_CACHE = {}


def caps(text):
    """'Light modes' -> 'L I G H T   M O D E S' (spaced small caps title)."""
    return "   ".join(" ".join(word) for word in text.upper().split())


def glow_image(key, w, h, colors, peak=200, top_fade=True, edge_fade=True):
    """Small RGBA aurora gradient (Pillow), cached by key+theme."""
    key = (_active_name, key, w, h, peak, top_fade)
    if key in _GLOW_CACHE:
        return _GLOW_CACHE[key]
    from PIL import Image
    w = max(2, int(w))
    h = max(2, int(h))
    img = Image.new("RGBA", (w, h))
    px = img.load()
    n = len(colors) - 1
    for x in range(w):
        t = x / (w - 1) * n
        i = min(int(t), n - 1)
        f = t - i
        r = int(colors[i][0] + (colors[i + 1][0] - colors[i][0]) * f)
        g = int(colors[i][1] + (colors[i + 1][1] - colors[i][1]) * f)
        b = int(colors[i][2] + (colors[i + 1][2] - colors[i][2]) * f)
        ax = 1.0
        if edge_fade:
            edge = min(x, w - 1 - x) / (w * 0.22)
            ax = min(1.0, edge)
        for y in range(h):
            ay = (1.0 - y / h) ** 1.8 if top_fade else (
                1.0 - abs(2.0 * y / h - 1.0)) ** 1.2
            a = int(peak * ay * ax)
            if a > 2:
                px[x, y] = (r, g, b, a)
    ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
    _GLOW_CACHE[key] = ctk_img
    return ctk_img


def banner_glow(width=220, height=130):
    return glow_image("banner", width, height, _active["GLOWS"], peak=120)


def underline_glow(width=900, height=3):
    return glow_image("underline", width, height, _active["GLOWS"],
                      peak=230, top_fade=False)


def separator_glow(width=176, height=2):
    return glow_image("sep", width, height, _active["GLOWS"],
                      peak=110, top_fade=False)


# ------------------------------------------------- baked photo backgrounds
_PHOTO_CACHE = {}


def _accent_rgb(theme=None):
    hexv = (theme or _active)["ACCENT"].lstrip("#")
    return tuple(int(hexv[i:i + 2], 16) for i in (0, 2, 4))


def _aurora_master(name=None):
    """Full-colour aurora: base gradient + blurred colour blooms + vignette.
    Blurring happens at quarter resolution (visually identical, ~16x faster);
    the result is cached per theme so switching back is instant."""
    name = name or _active_name
    key = (name, "_aurora_master")
    img = _PHOTO_CACHE.get(key)
    if img is not None:
        return img
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    theme = THEMES[name]
    w, h = 1280, 900
    qw, qh = w // 4, h // 4
    stops = theme["AURORA_STOPS"]
    base = Image.new("RGB", (qw, qh))
    for y in range(qh):
        t = y / (qh - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        f = t - i
        row = tuple(int(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f)
                    for k in range(3))
        ImageDraw.Draw(base).line([(0, y), (qw, y)], fill=row)
    for fx, fy, color, strength in theme["AURORA_BLOOMS"]:
        r = int(min(qw, qh) * 0.52)
        mask = Image.new("L", (qw, qh), 0)
        d = ImageDraw.Draw(mask)
        cx, cy = int(qw * fx), int(qh * fy)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(int(r * 0.42)))
        tint = Image.new("RGB", (qw, qh), color)
        base = Image.composite(Image.blend(base, tint, strength), base, mask)
    vin = Image.new("L", (qw, qh), 0)
    d = ImageDraw.Draw(vin)
    d.ellipse([-qw * 0.28, -qh * 0.28, qw * 1.28, qh * 1.28], fill=255)
    vin = vin.filter(ImageFilter.GaussianBlur(40))
    edge = Image.new("RGB", (qw, qh), theme["VIGNETTE"][0])
    base = Image.composite(Image.blend(base, edge, theme["VIGNETTE"][1]),
                           base, ImageOps.invert(vin))
    img = base.resize((w, h), Image.BILINEAR)
    _PHOTO_CACHE[key] = img
    return img


def _card_master(accent, name=None):
    """Supersampled glass OVERLAY: hairline ring, gloss line, edge shading.
    The interior stays fully transparent - the card fill is the frame's own
    GLASS colour, so child labels (which resolve to it) never show boxes."""
    name = name or _active_name
    key = (name, f"_card_master_{accent}")
    img = _PHOTO_CACHE.get(key)
    if img is not None:
        return img
    from PIL import Image, ImageDraw
    theme = THEMES[name]
    s = 2
    w, h = 1000 * s, 640 * s
    r = 16 * s
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ring_col = (_accent_rgb(theme) if accent else theme["CARD_RING"])
    gloss_col = theme["CARD_GLOSS"]
    if accent:
        band = 14 * s
        for y in range(band):
            a = int(150 * (1 - y / band) ** 1.4)
            d.line([(r, y + s), (w - r, y + s)],
                   fill=_accent_rgb(theme) + (a,))
    else:
        band = 9 * s
        for y in range(band):
            a = int(70 * (1 - y / band) ** 1.4)
            d.line([(r, y + s), (w - r, y + s)], fill=gloss_col + (a,))
    band = 10 * s
    for y in range(band):
        a = int(80 * (y / band) ** 1.4)
        d.line([(r, h - 1 - y), (w - r, h - 1 - y)], fill=(0, 0, 0, a))
    d.line([(r + 4 * s, s + 2), (w - r - 4 * s, s + 2)],
           fill=gloss_col + (90,), width=1)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=r,
                        outline=ring_col + (255,), width=s)
    img = img.resize((1000, 640), Image.LANCZOS)
    _PHOTO_CACHE[key] = img
    return img


def aurora_photo(w, h):
    from PIL import Image as PILImage
    from PIL import ImageTk
    from .artwork import wallpaper_image
    w = max(64, int(w))
    h = max(64, int(h))
    key = (_active_name, "aurora", _artwork_enabled, w, h)
    if key in _PHOTO_CACHE:
        return _PHOTO_CACHE[key]
    base = _aurora_master().resize((w, h), PILImage.BILINEAR)
    if _artwork_enabled:
        base = wallpaper_image(base, is_dark())
    photo = ImageTk.PhotoImage(base)
    _PHOTO_CACHE[key] = photo
    # Size and theme changes can otherwise retain every large Tk image.
    # Live widgets hold their own PhotoImage refs, so retiring old cache keys
    # cannot make an already displayed background disappear.
    keys = [k for k in list(_PHOTO_CACHE) if len(k) > 1 and k[1] == "aurora"]
    for old in keys[:-12]:
        _PHOTO_CACHE.pop(old, None)
    return photo


def card_photo(w, h, accent=False):
    from PIL import Image as PILImage
    from PIL import ImageTk
    # bucket sizes to 8 px: near-identical renders reuse the cached photo
    # (the glass sheet is a soft gradient - a few px of stretch are invisible)
    w = max(48, (int(w) + 4) // 8 * 8)
    h = max(32, (int(h) + 4) // 8 * 8)
    key = (_active_name, "card", accent, w, h)
    if key in _PHOTO_CACHE:
        return _PHOTO_CACHE[key]
    photo = ImageTk.PhotoImage(_card_master(accent).resize((w, h), PILImage.BILINEAR))
    _PHOTO_CACHE[key] = photo
    return photo


_DOT_CACHE = {}


def dot_image(color, size=12):
    """Small anti-aliased colour dot (CTkImage) for list/mode buttons."""
    key = (_active_name, color, size)
    if key in _DOT_CACHE:
        return _DOT_CACHE[key]
    from PIL import Image, ImageDraw
    s = 4
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16)
                for i in (0, 2, 4)) if isinstance(color, str) else tuple(color)
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([1 * s, 1 * s, (size - 1) * s, (size - 1) * s],
              fill=rgb + (255,))
    img = img.resize((size, size), Image.LANCZOS)
    ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    _DOT_CACHE[key] = ctk_img
    return ctk_img


def prebake_themes():
    """Bake every theme's art in a background thread (pure Pillow work, no
    Tk), so the FIRST switch to any theme is instant."""
    import threading

    def work():
        for name in THEMES:
            try:
                _aurora_master(name)
                _card_master(False, name)
                _card_master(True, name)
            except Exception:
                pass

    threading.Thread(target=work, daemon=True).start()


load_choice()
apply_appearance()
