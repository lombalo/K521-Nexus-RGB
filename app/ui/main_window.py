"""K521 Nexus RGB - main application window.

What the K521 hardware can do (all of it is exposed here):
  * Lighting page  - the 5 official firmware modes with brightness, speed and
                     the palette of every mode, exactly the control reports
                     (07 F7) the official software sends.
  * Workshop       - one-click experiments to find out what else the firmware
                     accepts (other mode numbers, colour encodings, ...).
  * Profiles       - save / load lighting settings.
  * Diagnostics    - device / HID details, guided probe, full packet log.

This GUI is English-only per request. Branding: unofficial Redragon K521 tool (GitHub: lombalo).
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
import webbrowser

import customtkinter as ctk

from .. import config as C
from ..core import protocol as P
from ..core import profiles as PR
from ..core.device import (K521Device, MockDevice, DeviceError, backend_info,
                           PATH_TEXT, diagnose_keyboard)
from ..core import hiddesc, updater as U
from .widgets import (SliderRow, StripeButton, rgb_to_hex, error_box,
                      GlassCard, AuroraScroll, AuroraPanel, ArtworkPanel, chip_title,
                      RECORDED)
from . import theme as T
from .theme import (banner_glow, underline_glow, separator_glow, caps,
                    apply_window_chrome, dot_image)


COLOR_NAMES = {(255, 0, 0): "Red", (255, 255, 0): "Yellow", (0, 0, 255): "Blue",
               (0, 255, 255): "Light blue", (0, 255, 0): "Green",
               (255, 0, 255): "Magenta", (255, 255, 255): "White",
               (255, 105, 180): "Pink"}

# Modes the official software does not offer for the K521 (found on hardware).
NEW_MODES = (7, 8, 9, 10)
# small colour dot per mode button (quick visual identification)
MODE_DOT = {"1": "#f59e0b", "2": "#22d3ee", "3": "#34d399", "4": "#60a5fa",
            "5": "#a78bfa", "6": "#e879f9", "7": "#22d3ee",
            "rainbow_static": "#fbbf24", "8": "#fb7185", "9": "#f472b6",
            "10": "#94a3b8"}
# direction options of a mode without its own list ((byte, label), ...)
DIRECTION_MODE = ((2, "Right to left"), (1, "Left to right"))


def dir_options(m: dict):
    """((byte, label), ...) of a mode's direction switch; empty when the
    firmware mode has no direction option."""
    return tuple(m.get("direction_bytes") or ())


def mode_key(m: dict) -> str:
    """Button key of a mode entry (mode 7 has two: moving and static)."""
    return str(m.get("key") or m["mode"])


def color_name(rgb) -> str:
    if rgb is None:
        return "Colorful"
    if isinstance(rgb, str):                  # named variant with an unknown look
        return rgb
    if is_stripes(rgb):
        return " | ".join(color_name(c) for c in rgb) + "  (left to right)"
    return COLOR_NAMES.get(tuple(rgb), rgb_to_hex(rgb))


def is_stripes(colour) -> bool:
    """A palette entry that is a picture: one RGB tuple per zone, left to right
    (Three color orders, the stored layouts of mode 9)."""
    return bool(colour) and isinstance(colour[0], (tuple, list))


def mode_info(key) -> dict:
    """The mode entry of a button key ("7", "rainbow_static") or a mode number."""
    key = str(key)
    for m in C.MODES:
        if mode_key(m) == key:
            return m
    for m in C.MODES:
        if key.isdigit() and m["mode"] == int(key):
            return m
    return {"mode": int(key) if key.isdigit() else 1, "name": f"mode {key}",
            "attr": 0x3, "palette": None}


def palette_entries(m: dict) -> list:
    """[(index, colour)] of a mode's palette.

    colour = RGB tuple, None ("Colorful"), a string (a named variant whose
    look is unknown) or a tuple of RGB tuples (the zones of a picture, left
    to right).  The official groups end with a second red button (index 7)
    which is not shown.
    """
    if m.get("rotations"):
        return list(enumerate(m["rotations"]))
    pal = m.get("palette") or []
    entries = list(enumerate(pal))
    if len(entries) == 8 and pal[7] is not None and pal[7] == pal[0]:
        entries = entries[:7]
    return entries


def asset_path(name: str) -> str:
    """Bundled asset (app/assets/...), works from source and from the EXE."""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "app", "assets", name)


class App(ctk.CTk):
    def __init__(self, mock=False):
        super().__init__()
        T.init_fonts(self)
        self.mock = mock
        self.title(f"Redragon K521 - Unofficial Lighting App  (v{C.APP_VERSION})")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1440, max(980, sw - 40))}x{min(800, max(600, sh - 65))}")
        self.minsize(min(1200, max(980, sw - 40)), min(680, max(600, sh - 65)))
        self.configure(fg_color=T.ROOT_BG)
        self._init_dpi()
        try:
            ico = asset_path("k521.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
                self.after(250, lambda: self.iconbitmap(ico))   # customtkinter resets it once
        except Exception:
            pass

        # ------------------------------------------------ state
        self.device = None
        self.device_mode = None            # 'wired' | 'wireless' | 'mock'
        self.mode = C.DEFAULT_MODE         # mode number (packet + profiles)
        self.mode_key = "1"                # button key (mode 7 has two buttons)
        self.brightness = C.DEFAULT_BRIGHTNESS
        self.speed = C.DEFAULT_SPEED
        self.direction = C.DEFAULT_DIRECTION   # byte 4: 1 = left to right, 2 = right to left
        self.palette = 0                   # index into the mode's palette (0..7)
        # Pause state: the mode that was frozen and its settings, so the
        # brightness slider can re-apply it (the freeze packet alone ignores
        # the brightness byte - measured, probe 5 candidate A/B).
        self._paused_from = None           # button key of the frozen mode
        self._paused_state = None          # {"palette", "speed", "direction"}
        self._pause_fresh = False          # the pause click itself = plain freeze
        self.auto_apply = True
        self._apply_lock = threading.Lock()   # serialises the packet sequences
        self._cancel = threading.Event()
        self._busy = False
        self._apply_job = None
        self._log_lines = []               # mirror of the packet log (for files)
        self._logq = queue.Queue()         # log lines from any thread
        self._resultq = queue.Queue()      # (callback, result) from worker threads
        self._update_info = None
        self._update_phase = "idle"
        self._update_message = "Check for newer releases on GitHub."
        self._update_progress = 0
        self._staged_update = None
        self._update_widgets = None
        self._closing_for_update = False

        # lazily-built page widgets (Diagnostics page builds its logbox)
        self.logbox = None
        self.diag_info = None
        self._glow_labels = []             # (label, image factory) for themes

        # ------------------------------------------------ layout skeleton
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_sidebar()
        self._build_main_area()
        self._build_wallpaper()
        self._build_statusbar()

        self.pages = {}
        self.diag_info = None
        self._current_page = "lighting"
        self._PAGE_BUILDERS = {"lighting": self._page_lighting,
                               "workshop": self._page_workshop,
                               "profiles": self._page_profiles,
                               "diag": self._page_diag,
                               "about": self._page_about}
        self.show_page("lighting")         # other pages build lazily

        apply_window_chrome(self)

        T.prebake_themes()               # background: bake all theme art

        self.after(100, self._poll_log)
        self.after(300, self.connect_device)
        if not self.mock:
            self.after(1200, self._check_updates)  # metadata only; no silent installation

    # ------------------------------------------------------------------ DPI
    def _init_dpi(self):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # windows
        except Exception:
            pass
        self.scaling = 1.0

    # -------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        side = ctk.CTkFrame(self, width=216, corner_radius=18, fg_color=T.GLASS,
                            border_width=1, border_color=T.BORDER)
        side.grid(row=0, column=0, rowspan=3, sticky="nsw",
                  padx=(10, 2), pady=(10, 6))
        side.grid_rowconfigure(20, weight=1)
        side.pack_propagate(False)

        glow = ctk.CTkLabel(side, text="", image=banner_glow(),
                            bg_color=T.GLASS)
        glow.place(x=-40, y=-34, relwidth=1.35, relheight=0.22)
        self._glow_labels.append((glow, banner_glow))

        logo = ctk.CTkLabel(side, text="K521", font=T.F_LOGO, text_color=T.ACCENT)
        logo.pack(pady=(20, 0))
        sub = ctk.CTkLabel(side, text="UNOFFICIAL  REDRAGON  APP", font=T.F_BRAND,
                           text_color=T.TEXT_SOFT)
        sub.pack()
        sep = ctk.CTkLabel(side, text="", image=separator_glow())
        sep.pack(fill="x", padx=20)
        self._glow_labels.append((sep, separator_glow))
        ctk.CTkLabel(side, text="", height=8, fg_color="transparent").pack()

        self.nav_buttons = {}
        for key, label in [("lighting", "⚡  Lighting"),
                           ("workshop", "✦  Workshop"),
                           ("profiles", "☰  Profiles"),
                           ("diag", "⚙  Diagnostics"),
                           ("about", "ⓘ  About")]:
            b = ctk.CTkButton(side, text=label, anchor="w", height=40,
                              fg_color="transparent", corner_radius=10,
                              font=T.F_BUTTON, text_color=T.TEXT_SOFT,
                              hover_color=T.GLASS_2,
                              command=lambda k=key: self.show_page(k))
            b.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[key] = b

        self.cancel_btn = ctk.CTkButton(
            side, text="Stop running test", height=34,
            fg_color=T.DANGER, hover_color=T.DANGER_HOVER,
            text_color=T.DANGER_TEXT, corner_radius=10,
            command=self.cancel_test, state="disabled")
        self.cancel_btn.pack(fill="x", padx=10, pady=(6, 4))

        self.conn_label = ctk.CTkLabel(side, text="Device: scanning...",
                                       font=T.F_SMALL, text_color=T.WARN,
                                       justify="left")
        self.conn_label.pack(side="bottom", pady=(0, 10), padx=14, anchor="w")
        self.theme_menu = ctk.CTkOptionMenu(
            side, values=T.theme_names(), command=self.change_theme,
            width=186, height=32, corner_radius=8, font=T.F_SMALL,
            fg_color=T.GLASS_2, button_color=T.GLASS_2,
            button_hover_color=T.GLASS_HOVER,
            dropdown_fg_color=T.GLASS, dropdown_hover_color=T.GLASS_HOVER,
            dropdown_text_color=T.TEXT_SOFT, text_color=T.TEXT_SOFT,
            dynamic_resizing=False)
        self.theme_menu.set(T.active_name())
        self.theme_menu.pack(side="bottom", pady=(0, 8), padx=12, anchor="w")
        self._set_nav_active("lighting")

    def _build_wallpaper(self):
        # Separate full-height wallpaper surface; the controls retain their
        # original width. On especially small displays the art yields space
        # rather than forcing controls offscreen.
        self.artwork_panel = ArtworkPanel(self)
        self.artwork_panel.grid(row=0, column=2, rowspan=3, sticky="nsew",
                                 padx=(0, 8), pady=(6, 6))
        self._wallpaper_width = None
        self.bind("<Configure>", self._resize_wallpaper, add="+")
        self.after_idle(self._resize_wallpaper)

    def _resize_wallpaper(self, event=None):
        if event is not None and event.widget is not self:
            return
        width = self.winfo_width()
        if width < 900:
            return
        target = min(330, max(0, width - 1000))
        target = target if target >= 80 else 0
        if target == self._wallpaper_width:
            return
        self._wallpaper_width = target
        if target:
            self.grid_columnconfigure(2, minsize=target + 8)
            self.artwork_panel.configure(width=target)
            self.artwork_panel.grid()
            self.artwork_panel.refresh()
        else:
            self.grid_columnconfigure(2, minsize=0)
            self.artwork_panel.grid_remove()

    def _set_nav_active(self, key):
        for k, b in self.nav_buttons.items():
            active = k == key
            b.configure(fg_color=T.SEL if active else "transparent",
                        hover_color=T.SEL_HOVER if active else T.GLASS_2,
                        text_color=T.ACCENT if active else T.TEXT_SOFT)

    # ------------------------------------------------------------ main area
    def _build_main_area(self):
        header = ctk.CTkFrame(self, height=62, corner_radius=0,
                              fg_color="transparent")
        header.grid(row=0, column=1, sticky="new")
        header.grid_columnconfigure(0, weight=1)
        self.page_title = ctk.CTkLabel(header, text="Lighting",
                                       font=T.F_PAGE, text_color=T.TEXT_SOFT)
        self.page_title.grid(row=0, column=0, padx=20, pady=(12, 2), sticky="w")
        self.last_pkt = ctk.CTkLabel(header, text="", font=T.F_MONO,
                                     text_color=T.TEXT_DIM)
        self.last_pkt.grid(row=0, column=1, padx=16, pady=(12, 2), sticky="e")
        glow = ctk.CTkLabel(header, text="", image=underline_glow(),
                            fg_color="transparent")
        glow.grid(row=1, column=0, columnspan=2, sticky="w", padx=20)
        self._glow_labels.append((glow, underline_glow))

        self.content = ctk.CTkFrame(self, fg_color=T.PAGE)
        self.content.grid(row=1, column=1, sticky="nsew", padx=(6, 8), pady=(4, 0))
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

    def _build_statusbar(self):
        self.status = ctk.CTkLabel(
            self, text=f"Unofficial lighting app for the Redragon K521  -  v{C.APP_VERSION}",
            anchor="w", font=T.F_SMALL, text_color=T.TEXT_DIM)
        self.status.grid(row=2, column=1, sticky="ew", padx=16, pady=(3, 5))

    def set_status(self, text):
        self.status.configure(text=text)

    # ---------------------------------------------------------------- theme
    def change_theme(self, name):
        """Switch the whole app to another glass theme IN PLACE: the glass
        art re-renders through the theme listeners and every recorded widget
        colour is remapped old-theme-hex -> new-theme-hex.  No rebuild, so
        the switch is instant instead of freezing the window."""
        prev = T.active_name()
        if name == prev:
            return
        mapping = T.color_map_between(prev, name)
        T.set_theme(name, notify=True)     # glass sheets + aurora re-render
        self.theme_menu.set(name)
        self._restyle(mapping)
        apply_window_chrome(self)

    def _restyle(self, mapping):
        """Re-colour every recorded CTk widget: props whose recorded hex
        belongs to the old theme get the new theme's value."""
        live = []
        for ref, props in RECORDED:
            widget = ref()
            if widget is None:
                continue
            live.append((ref, props))
            updates = {}
            for prop, val in props.items():
                nv = mapping.get(val, val)
                if nv != val:
                    updates[prop] = nv
                    props[prop] = nv          # keep the registry current
            if updates:
                try:
                    widget.configure(**updates)
                except Exception:
                    pass
        RECORDED[:] = live
        self._restyle_extras()
        self._refresh_lighting()
        self._set_nav_active(self._current_page)
        self._refresh_color_row()

    def _restyle_extras(self):
        """Colour the non-CTk bits the recorder cannot see."""
        try:
            self.configure(fg_color=T.ROOT_BG)
        except Exception:
            pass
        for lbl, factory in list(self._glow_labels):
            try:
                if lbl.winfo_exists():
                    lbl.configure(image=factory())
            except Exception:
                pass
        for page in self.pages.values():
            sb = getattr(page, "_scrollbar", None)
            if type(sb).__name__ == "MiniScrollbar":
                try:
                    sb.configure(bg=T.PAGE)
                    sb.itemconfigure(sb.thumb, fill=T.BORDER_HI)
                except Exception:
                    pass
            bgl = getattr(page, "_bglabel", None)
            if bgl is not None:
                try:
                    bgl.configure(bg=T.PAGE)
                except Exception:
                    pass
        if self.logbox is not None and self.logbox.winfo_exists():
            self.logbox.configure(bg=T.LOG_BG, fg=T.LOG_FG,
                                  insertbackground=T.LOG_FG)
        plist = getattr(self, "profile_list", None)
        if plist is not None and plist.winfo_exists():
            plist.configure(bg=T.LOG_BG, fg=T.TEXT_SOFT,
                            selectbackground=T.LIST_SELECT)

    # ---------------------------------------------------------------- pages
    def show_page(self, key):
        self._set_nav_active(key)
        if key not in self.pages:          # lazy page build (fast theme switch)
            self._PAGE_BUILDERS[key]()
        for k, page in self.pages.items():
            page.grid_remove()          # remove (not forget): guaranteed unmap
        self._current_page = key
        self.pages[key].grid(row=0, column=0, sticky="nsew")
        titles = {"lighting": "Lighting", "workshop": "Protocol Workshop",
                  "profiles": "Profiles", "diag": "Diagnostics",
                  "about": "About"}
        self.page_title.configure(text=titles[key])
        page_bg = getattr(self.pages[key], "refresh_bg", None)
        if page_bg:
            self.after(30, page_bg)

    # =====================================================================
    # LIGHTING PAGE
    # =====================================================================
    def _page_lighting(self):
        page = AuroraScroll(self.content,
                            scrollbar_button_color=T.BORDER_HI,
                            scrollbar_button_hover_color=T.ACCENT_DIM)
        self.pages["lighting"] = page
        page.grid_columnconfigure(0, weight=1)

        hw = GlassCard(page, accent=True)
        hw.grid(row=0, column=0, padx=10, pady=10, sticky="we")
        chip_title(hw, caps("Light modes")).pack(anchor="w", padx=16, pady=(14, 4))
        hw_desc = ctk.CTkLabel(hw, text="Rendered by the keyboard firmware itself. "
                              "Click a mode to switch to it - one 07 F7 control report "
                              "is sent. Modes marked NEW are not offered by the official "
                              "software; they were found on a real K521.",
                               text_color=T.TEXT_DIM, justify="left")
        hw_desc.pack(anchor="w", padx=16)
        self._auto_wrap(hw, hw_desc)
        self.mode_buttons = {}
        grid = ctk.CTkFrame(hw, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=10)
        for i, m in enumerate(C.MODES):
            text = m["name"] + ("  [NEW]" if m["mode"] in NEW_MODES and m["mode"] != 10 else "")
            b = ctk.CTkButton(grid, text=text, height=44, anchor="center",
                              fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER,
                              text_color=T.TEXT_SOFT, corner_radius=10,
                              border_width=1, border_color=T.BORDER_HI,
                              font=T.F_BUTTON,
                              image=dot_image(MODE_DOT.get(mode_key(m), "#8fa0bd")),
                              compound="left",
                              command=lambda key=mode_key(m): self.select_mode(key))
            b.grid(row=i // 3, column=i % 3, padx=4, pady=5, sticky="we")
            grid.grid_columnconfigure(i % 3, weight=1)
            self.mode_buttons[mode_key(m)] = b

        ctl = GlassCard(page)
        ctl.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(ctl, caps("Mode settings")).pack(anchor="w", padx=16, pady=(14, 4))
        self.mode_caption = ctk.CTkLabel(ctl, text="", text_color=T.TEXT_DIM,
                                         font=T.F_BODY, justify="left")
        self.mode_caption.pack(anchor="w", padx=16)

        row = ctk.CTkFrame(ctl, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(6, 2))
        self.bright_slider = SliderRow(row, "Brightness", C.BRIGHTNESS_MIN,
                                       C.BRIGHTNESS_MAX, self.brightness,
                                       on_change=self._brightness_changed,
                                       names=C.BRIGHTNESS_NAMES, label_width=100,
                                       value_width=66)
        self.bright_slider.pack(side="left", padx=(0, 24))
        self.speed_slider = SliderRow(row, "Speed", C.SPEED_MIN, C.SPEED_MAX,
                                      self.speed, on_change=self._speed_changed)
        self.speed_slider.pack(side="left", padx=(0, 24))

        drow = ctk.CTkFrame(ctl, fg_color="transparent")
        drow.pack(fill="x", padx=14, pady=(4, 2))
        self.dir_label = ctk.CTkLabel(drow, text="Direction", width=100, anchor="w")
        self.dir_label.pack(side="left")
        self.dir_switch = ctk.CTkSegmentedButton(
            drow, values=[label for _b, label in DIRECTION_MODE], height=32, width=320,
            font=T.F_BODY, command=self._direction_changed,
            fg_color=T.GLASS_2, selected_color=T.ACCENT_DIM,
            selected_hover_color=T.PRIMARY_HOVER,
            unselected_color=T.GLASS_2, unselected_hover_color=T.GLASS_HOVER,
            text_color=T.TEXT_SOFT)
        self.dir_switch.set(DIRECTION_MODE[0][1])
        self.dir_switch.pack(side="left")
        ctk.CTkLabel(drow, text="which way the effect moves  (verified on a real K521)",
                     text_color=T.TEXT_DIM, font=T.F_SMALL).pack(side="left", padx=(16, 0))

        self.color_box = ctk.CTkFrame(ctl, fg_color="transparent")
        self.color_box.pack(fill="x", padx=14, pady=(8, 2))
        self._build_color_row()

        bottom = ctk.CTkFrame(ctl, fg_color="transparent")
        bottom.pack(fill="x", padx=14, pady=(8, 12))
        self.apply_btn = ctk.CTkButton(bottom, text="⚡  Apply to keyboard", width=190,
                                       height=36, corner_radius=10,
                                       font=T.F_BUTTON, fg_color=T.PRIMARY,
                                       hover_color=T.PRIMARY_HOVER,
                                       command=self.apply_now)
        self.apply_btn.pack(side="left")
        self.off_btn = ctk.CTkButton(bottom, text="Off (lights dark)", width=150,
                                     height=36, corner_radius=10, font=T.F_BUTTON,
                                     fg_color=T.DANGER, hover_color=T.DANGER_HOVER,
                                     text_color=T.DANGER_TEXT,
                                     command=self._off_now)
        self.off_btn.pack(side="left", padx=(12, 0))
        self.auto_var = tk.BooleanVar(value=True)
        ctk.CTkSwitch(bottom, text="Auto apply on change", variable=self.auto_var,
                      command=self._auto_changed, progress_color=T.ACCENT,
                      button_color="#eaf2ff", button_hover_color="#ffffff",
                      text_color=T.TEXT_SOFT, font=T.F_BODY).pack(side="left", padx=18)
        self.pkt_label = ctk.CTkLabel(bottom, text="", font=T.F_MONO,
                                      text_color=T.ACCENT)
        self.pkt_label.pack(side="left", padx=18)

        note = GlassCard(page)
        note.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(note, caps("About this keyboard's lighting"), small=True).pack(anchor="w", padx=16, pady=(12, 2))
        note_lbl = ctk.CTkLabel(note, text=(
            "The firmware knows exactly the ten modes above, and a colour is always one "
            "of the firmware's palette colours. Sweet Colors picks one of eight pictures "
            "stored inside the keyboard. Action key always shows a different colour on "
            "every press. Three color always shows red, blue and green - only their order "
            "can be picked. Rainbow only moves right to left. Free RGB values, per-key "
            "painting and live streamed effects are not possible on the K521: its control "
            "channel has 8-byte reports only and the keyboard has no other output channel "
            "(measured). Brightness 1 switches the LEDs off (the firmware's fifth level, "
            "byte 4, is just the Horse racing cycle at max - not offered)."),
            text_color=T.TEXT_DIM, justify="left")
        note_lbl.pack(anchor="w", padx=16, pady=(0, 12))
        self._auto_wrap(note, note_lbl)

        self._refresh_lighting()
        page.refresh_bg()

    def _build_color_row(self):
        for w in self.color_box.winfo_children():
            w.destroy()
        m = mode_info(self.mode_key)
        entries = palette_entries(m)
        self.palette_buttons = []
        if not entries:
            self.palette = 0                 # nothing to pick: send index 0
            note_lbl = ctk.CTkLabel(self.color_box, text=m.get("note", "This mode has no colour option."),
                                    text_color=T.TEXT_DIM, justify="left")
            note_lbl.pack(side="left")
            self._auto_wrap(self.color_box, note_lbl)
            self.color_hint = None
            return
        if self.palette not in [i for i, _rgb in entries]:
            self.palette = 0
        m = mode_info(self.mode_key)
        # the colour hint gets its own line when the buttons are wide or the
        # palette is experimental, so it is never cut off at the right edge
        wide = sum(15 * len(rgb) + 4 if is_stripes(rgb)
                   else 84 if isinstance(rgb, str) else 40 for _i, rgb in entries)
        hint_row = self.color_box
        if m.get("untested") or wide > 400:
            hint_row = ctk.CTkFrame(self.color_box, fg_color="transparent")
            hint_row.pack(side="bottom", fill="x", pady=(4, 0))
        for i, rgb in entries:
            if is_stripes(rgb):
                b = StripeButton(self.color_box, rgb,
                                 command=lambda idx=i: self.select_palette(idx))
            else:
                if isinstance(rgb, str):          # named variant, look unknown
                    text, fg, width = rgb, "#2a3550", 84
                elif rgb is None:
                    text, fg, width = "Colorful", "#2a3550", 40
                else:
                    text, fg, width = "", rgb_to_hex(rgb), 40
                b = ctk.CTkButton(self.color_box, text=text, width=width, height=30,
                                  fg_color=fg, hover_color=fg, corner_radius=8,
                                  border_width=2, border_color=T.BORDER_HI,
                                  command=lambda idx=i: self.select_palette(idx))
            b.pack(side="left", padx=3)
            self.palette_buttons.append((i, b))
        self.color_title = ctk.CTkLabel(hint_row, text="colour:", text_color=T.TEXT_DIM)
        self.color_title.pack(side="left", padx=(14, 0))
        self.color_hint = ctk.CTkLabel(hint_row, text="", text_color=T.TEXT_DIM, justify="left")
        self.color_hint.pack(side="left", padx=(8, 0))
        if hint_row is not self.color_box:
            hint_row.bind("<Configure>", self._wrap_hint)
        self._refresh_color_row()

    def _wrap_hint(self, event):
        """The experimental hint sits on its own line: wrap it to the row width
        (CTkLabel scales wraplength by the widget scaling)."""
        room = min(event.width - self.color_title.winfo_width() - 30, 1150)
        self.color_hint.configure(
            wraplength=max(200, room / self.color_hint._get_widget_scaling()))

    def _auto_wrap(self, card, label, padx=16):
        """Keep a label's text inside its card: the wraplength follows the
        card width, so long descriptions never run past the glass edge."""
        last = {"wl": None}
        def upd(_e=None):
            try:
                if not card.winfo_exists():
                    return
                # cap: a wrapped label's reqwidth feeds back into the card
                # width (grid propagation) - an uncapped wraplength makes the
                # card chase its own width across hundreds of resizes
                room = min(card.winfo_width() - padx * 2 - 10, 1150)
            except Exception:
                return
            if room > 140:
                wl = int(max(180, room / label._get_widget_scaling()))
                if wl != last["wl"]:
                    last["wl"] = wl
                    try:
                        label.configure(wraplength=wl)
                    except Exception:
                        pass
        card.bind("<Configure>", upd)
        self.after(30, lambda: upd())

    def _refresh_color_row(self):
        for i, b in getattr(self, "palette_buttons", []):
            sel = i == self.palette
            b.configure(border_width=3 if sel else 2,
                        border_color=T.ACCENT if sel else T.BORDER_HI)
        if getattr(self, "color_hint", None) is not None:
            m = mode_info(self.mode_key)
            pal = dict(palette_entries(m))
            text = f"{color_name(pal.get(self.palette))}  (palette index {self.palette})"
            if m.get("untested"):
                text += ("  - EXPERIMENTAL: only index 0 was measured on a real K521. "
                         "Try the other buttons and report what lights up.")
            self.color_hint.configure(text=text)

    def _refresh_lighting(self):
        for key, b in self.mode_buttons.items():
            sel = key == self.mode_key
            b.configure(fg_color=T.SEL if sel else T.GLASS_2,
                        hover_color=T.SEL_HOVER if sel else T.GLASS_HOVER,
                        text_color=T.ACCENT if sel else T.TEXT_SOFT,
                        border_color=T.ACCENT_DIM if sel else T.BORDER_HI)
        m = mode_info(self.mode_key)
        bits = []
        if m["attr"] & 1:
            bits.append("brightness")
        if m["attr"] & 2:
            bits.append("speed")
        if dir_options(m):
            bits.append("direction / movement")
        if m.get("palette"):
            bits.append("colour palette")
        if m.get("rotations"):
            bits.append("colour order")
        if m.get("untested"):
            bits.append(", ".join(m["untested"])
                        + " (EXPERIMENTAL - not tested on a real K521 yet)")
        if m.get("sequence"):
            bits.append("frozen by mode " + " + mode ".join(str(x) for x in m["sequence"]))
        # options the firmware mode does not have are shown greyed out -
        # their value is not part of the packet
        has_bright = bool(m["attr"] & 1)
        has_speed = bool(m["attr"] & 2)
        has_dir = bool(dir_options(m))
        self.bright_slider.set_enabled(has_bright)
        self.speed_slider.set_enabled(has_speed)
        self.dir_switch.configure(state="normal" if has_dir else "disabled")
        self.dir_label.configure(text_color=T.TEXT_SOFT if has_dir else T.DISABLED)
        options = dir_options(m) or DIRECTION_MODE
        labels = [label for _byte, label in options]
        if list(self.dir_switch.cget("values")) != labels:
            self.dir_switch.configure(values=labels)
        self.dir_switch.set(next((label for byte, label in options
                                  if byte == self.direction), options[0][1]))
        where = "found on a real K521" if m["mode"] in NEW_MODES else "official mode"
        self.mode_caption.configure(
            text=f"{m['name']}  -  mode {m['mode']} ({where}), "
                 f"options: {', '.join(bits) or 'none'}")

    # --------------------------------------------------------- lighting ops
    def _current_packet(self) -> bytes:
        return self._current_packets()[0]

    def _current_packets(self) -> list:
        """Every packet of the current selection.

        Modes without a colour palette send index 0, modes without a direction
        option send their measured default byte, modes without a speed option
        send their measured fixed value - so every default packet is one that
        was verified on a real K521.  A mode with a "sequence" (Static rainbow
        = Rainbow + Off) sends more than one report.

        While paused, the brightness travels with a re-send of the frozen mode
        (probe 5: the mode 10 packet alone ignores the brightness byte, the
        mode 7 packet of the frozen rainbow does not).
        """
        if self.mode_key == "10" and self._paused_from and not self._pause_fresh:
            fm = mode_info(self._paused_from)
            st = self._paused_state or {}
            fpal = st.get("palette", 0) if (fm.get("palette") or fm.get("rotations")) else 0
            fopts = dir_options(fm)
            if fopts:
                fdir = st.get("direction", fm.get("direction_default", 0))
            else:
                fdir = int(fm.get("direction_default", 0))
            fspeed = st.get("speed", self.speed) if (fm["attr"] & 2) \
                else int(fm.get("speed", self.speed))
            return P.sequence_packets(fm, fpal, self.brightness, fspeed, fdir) + \
                [P.feat_apply_mode(10, 0, 0, self.speed, self.brightness)]
        m = mode_info(self.mode_key)
        palette = self.palette if (m.get("palette") or m.get("rotations")) else 0
        options = dir_options(m)
        if options:
            direction = self.direction if self.direction in [b for b, _ in options] \
                else options[0][0]
        else:
            direction = int(m.get("direction_default", 0))
        speed = self.speed if (m["attr"] & 2) else int(m.get("speed", self.speed))
        return P.sequence_packets(m, palette, self.brightness, speed, direction)

    def _schedule_apply(self):
        if not self.auto_var.get():
            self._show_packet()
            return
        if self._apply_job is not None:
            self.after_cancel(self._apply_job)
        self._apply_job = self.after(180, self.apply_now)

    def _show_packet(self):
        text = "  +  ".join(pkt.hex(" ").upper() for pkt in self._current_packets())
        self.pkt_label.configure(text=text)

    def apply_now(self):
        """Send the 07 F7 report for the current selection (official flow)."""
        self._apply_job = None
        self._show_packet()
        if not self.device:
            self.set_status("No device - connect the keyboard first")
            return
        if self._busy:
            self.set_status("A test is running - the selection is re-applied when it ends")
            return
        m = mode_info(self.mode_key)
        what = [f"brightness {self.brightness}" + (" (off)" if self.brightness == 1 else "")]
        if m["attr"] & 2:
            what.append(f"speed {self.speed}")
        options = dict(dir_options(m))
        if options:
            what.append(options.get(self.direction, f"direction byte {self.direction}"))
        elif m.get("direction"):
            what.append("right to left" if self.direction == C.DIRECTION_RIGHT_TO_LEFT
                        else "left to right")
        if m.get("palette") or m.get("rotations"):
            pal = dict(palette_entries(m))
            what.append(color_name(pal.get(self.palette, self.palette)))
        if m.get("sequence"):
            what.append("frozen by mode " + " + mode ".join(str(x) for x in m["sequence"]))
        pkts = self._current_packets()
        self._pause_fresh = False   # the next apply re-applies the frozen mode

        def work():
            with self._apply_lock:            # two applies must not interleave
                for i, pkt in enumerate(pkts):
                    if i:
                        time.sleep(0.5)       # the freeze must catch a frame
                                              # rendered with the new brightness
                    self.device.send_feature(pkt)
            return len(pkts)
        self._run(work, on_done=lambda _r: self.set_status(
            f"{m['name']} applied - " + ", ".join(what)))

    def _off_now(self):
        """Off like the official software: brightness byte 0 - the LEDs go dark
        while the current mode keeps running underneath (slider position 1).
        Moving the brightness slider back brings the light up again."""
        if self._apply_job is not None:      # drop a pending debounced apply
            self.after_cancel(self._apply_job)
            self._apply_job = None
        self.bright_slider.set(1)
        self.brightness = 1
        self._pause_fresh = False            # Off is a brightness change: while
        self.apply_now()                     # paused it re-applies the frozen mode

    def select_mode(self, key: str):
        m = mode_info(key)
        key = mode_key(m)
        if key == "10":
            if self.mode_key != "10":
                # remember what is being frozen: the brightness slider then
                # re-sends this mode with the new brightness + freezes again
                self._paused_from = self.mode_key
                self._paused_state = {"palette": self.palette, "speed": self.speed,
                                      "direction": self.direction}
            self._pause_fresh = True     # clicking Pause = plain freeze
        else:
            self._paused_from = None
            self._paused_state = None
        self.mode_key = key
        self.mode = m["mode"]
        self.palette = 0                 # every mode starts with its measured default
        self.direction = int(m.get("direction_default", C.DEFAULT_DIRECTION))
        self._refresh_lighting()
        self._build_color_row()
        self._schedule_apply()

    def select_palette(self, idx: int):
        self.palette = idx
        self._refresh_color_row()
        self._schedule_apply()

    def _brightness_changed(self, v):
        self.brightness = int(v)
        if self.mode_key == "10" and self._paused_from:
            self._pause_fresh = False    # brightness on the frozen state
        self._schedule_apply()

    def _speed_changed(self, v):
        self.speed = int(v)
        self._schedule_apply()

    def _direction_changed(self, value: str):
        options = dict(dir_options(mode_info(self.mode_key)) or DIRECTION_MODE)
        self.direction = next((byte for byte, label in options.items()
                               if label == value), C.DEFAULT_DIRECTION)
        self._schedule_apply()

    def _set_direction(self, direction: int):
        self.direction = int(direction)
        options = dict(dir_options(mode_info(self.mode_key)) or DIRECTION_MODE)
        self.dir_switch.set(next((label for byte, label in options.items()
                                  if byte == self.direction), next(iter(options.values()))))

    def _auto_changed(self):
        self.auto_apply = bool(self.auto_var.get())
        if self.auto_apply:
            self.apply_now()

    # =====================================================================
    # WORKSHOP PAGE
    # =====================================================================
    def _page_workshop(self):
        page = AuroraScroll(self.content,
                            scrollbar_button_color=T.BORDER_HI,
                            scrollbar_button_hover_color=T.ACCENT_DIM)
        self.pages["workshop"] = page
        page.grid_columnconfigure(0, weight=1)
        self.workshop_log = []            # (label, packet) pairs of the last sweep

        intro = GlassCard(page)
        intro.grid(row=0, column=0, padx=10, pady=10, sticky="we")
        chip_title(intro, caps("Protocol Workshop")).pack(anchor="w", padx=14, pady=(12, 2))
        intro_lbl = ctk.CTkLabel(intro, text=(
            "One test per button. WATCH THE KEYBOARD while a test runs and read every "
            "packet in the log (Diagnostics page). Tests only send the control reports "
            "the official software uses - nothing is written to the keyboard memory."),
            text_color=T.TEXT_DIM, justify="left")
        intro_lbl.pack(anchor="w", padx=16, pady=(0, 10))
        self._auto_wrap(intro, intro_lbl)

        q = GlassCard(page)
        q.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(q, caps("Read from the keyboard"), small=True).pack(anchor="w", padx=14, pady=(10, 2))
        self._button_grid(q, [
            ("Firmware version (07 FD)", self._wk_version),
            ("Macro slot table (07 FB 01)", self._wk_slots),
            ("Answer path test", self._wk_answer_path),
            ("Re-send handshake (07 F0 AA)", self._wk_handshake),
            ("65-byte output report test", self._wk_output_test)])
        self.query_result = ctk.CTkLabel(q, text="(results appear here)",
                                         font=T.F_MONO,
                                         justify="left", anchor="w",
                                         text_color=T.TEXT_DIM)
        self.query_result.pack(fill="x", padx=14, pady=(0, 10))

        t = GlassCard(page)
        t.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(t, caps("Parameter tests"), small=True).pack(anchor="w", padx=14, pady=(10, 2))
        t_desc = ctk.CTkLabel(t, text="Each test applies a setting for a moment, one "
                              "value after the other, so you can see what the firmware "
                              "does.", text_color=T.TEXT_DIM, justify="left")
        t_desc.pack(anchor="w", padx=16)
        self._auto_wrap(t, t_desc)
        self._button_grid(t, [
            ("Brightness 1-4 (static red)", self._wk_bright_test),
            ("Speed 1-4 (Horse racing)", self._wk_speed_test),
            ("Direction 0-3 (Horse racing)", self._wk_dir_test),
            ("Static colours by index", self._wk_palette_test),
            ("Index 7 = free colour?", self._wk_index7_test),
            ("Breathing colours", self._wk_breath_test),
            ("Frozen rainbow brightness", self._wk_frozen_bright_test),
            ("Frozen rainbow palettes 1-4 (+5-8)", self._wk_rainbow_freeze_test)])

        s = GlassCard(page)
        s.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(s, caps("Mode sweep"), small=True).pack(anchor="w", padx=14, pady=(10, 2))
        s_desc = ctk.CTkLabel(s, text="Sweep every mode of the Lighting page, or every "
                              "mode number 1-12 (above 10 the firmware wraps around). "
                              "Note WHICH mode numbers change the keyboard and what they "
                              "show.", text_color=T.TEXT_DIM, justify="left")
        s_desc.pack(anchor="w", padx=16)
        self._auto_wrap(s, s_desc)
        row = ctk.CTkFrame(s, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(6, 10))
        ctk.CTkButton(row, text="▶  Sweep the 10 light modes", width=210, height=34,
                      fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER,
                      command=self._wk_sweep_official).pack(side="left", padx=4, pady=2)
        ctk.CTkButton(row, text=f"▶  Sweep mode numbers 1-{C.SWEEP_LAST_MODE}", width=240, height=34,
                      fg_color=T.DANGER, hover_color=T.DANGER_HOVER,
                      text_color=T.DANGER_TEXT,
                      command=self._wk_sweep_all).pack(side="left", padx=4, pady=2)

        r = GlassCard(page)
        r.grid(row=4, column=0, padx=10, pady=(0, 10), sticky="we")
        chip_title(r, caps("Raw control packet"), small=True).pack(anchor="w", padx=14, pady=(10, 2))
        r_desc = ctk.CTkLabel(r, text="7 payload bytes in hex (the report id 07 is "
                              "added automatically). Byte 1 is the command "
                              "(F0, F7, FB, FD ...).", text_color=T.TEXT_DIM,
                              justify="left")
        r_desc.pack(anchor="w", padx=16)
        self._auto_wrap(r, r_desc)
        row = ctk.CTkFrame(r, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(6, 12))
        self.raw_entries = []
        defaults = ["F7", "00", "00", "00", "02", "03", "00"]
        for i, d in enumerate(defaults):
            e = ctk.CTkEntry(row, width=46, justify="center",
                             font=T.F_MONO, fg_color=T.GLASS_2, corner_radius=8,
                             border_color=T.BORDER_HI, text_color=T.TEXT_SOFT)
            e.insert(0, d)
            e.pack(side="left", padx=2)
            self.raw_entries.append(e)
        ctk.CTkButton(row, text="➤  Send", width=94, height=34, fg_color=T.PRIMARY,
                      hover_color=T.PRIMARY_HOVER, command=self._wk_raw).pack(
                          side="left", padx=(12, 4))

    @staticmethod
    def _button_grid(parent, items, per_row=3):
        """Buttons laid out in a wrapping grid (3 per row)."""
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=(4, 8))
        for col in range(per_row):
            grid.grid_columnconfigure(col, weight=1, uniform="wbtn")
        for i, (label, cmd) in enumerate(items):
            ctk.CTkButton(grid, text=label, height=34, fg_color=T.GLASS_2,
                          hover_color=T.GLASS_HOVER, corner_radius=10, command=cmd).grid(
                              row=i // per_row, column=i % per_row, padx=4, pady=3,
                              sticky="we")
        return grid

    def _require_device(self) -> bool:
        if not self.device:
            self.set_status("No device - connect the keyboard first")
            return False
        return True

    def _show_query_result(self, text: str):
        self.query_result.configure(text=text, text_color=T.TEXT_SOFT)

    def _begin(self, label: str) -> bool:
        if self._busy:
            self.set_status("A test is already running - press 'Stop running test' first")
            return False
        if not self._require_device():
            return False
        self._busy = True
        self._cancel.clear()
        self.cancel_btn.configure(state="normal")
        self.set_status(label)
        return True

    def _end(self, text: str = ""):
        self._busy = False
        self.cancel_btn.configure(state="disabled")
        if text:
            self.set_status(text)

    def cancel_test(self):
        self._cancel.set()

    def _run(self, fn, on_done=None):
        """Run a device operation off the UI thread.

        The result is handed back through a queue that the UI poller drains,
        so no Tcl call is ever made from the worker thread.
        """
        def worker():
            try:
                result = fn()
            except Exception as e:
                self._resultq.put((self._fail, e))
                return
            if on_done:
                self._resultq.put((on_done, result))
        threading.Thread(target=worker, daemon=True).start()

    def _fail(self, exc):
        self._end()
        self._log(f"ERROR: {exc}")
        self.set_status(f"Failed: {exc}")

    def _sleep(self, seconds: float) -> bool:
        """Pause inside a running test. Returns False when cancelled."""
        return not self._cancel.wait(seconds)

    # ------------------------------------------------------ workshop: reads
    def _wk_version(self):
        if not self._require_device():
            return

        def done(res):
            self._show_query_result(
                "firmware version: "
                f"{P.version_text(res['version'])}   raw: "
                + " | ".join(r.hex(' ').upper() for r in res["raw"])
                + f"\nanswer read via: {PATH_TEXT[self.device.answer_path]}")
        self._run(self.device.query_version, done)

    def _wk_slots(self):
        if not self._require_device():
            return

        def done(res):
            used = [f"slot {i + 1}=0x{v:02X}" for i, v in enumerate(res["slots"]) if v]
            self._show_query_result(
                "macro slot table (28 bytes):\n  " + res["slots"].hex(" ").upper()
                + ("\n  in use: " + ", ".join(used) if used else "\n  (empty)")
                + f"\nanswer read via: {PATH_TEXT[self.device.answer_path]}")
            self._log("SLOTS  " + res["slots"].hex(" ").upper())
        self._run(self.device.query_slots, done)

    def _wk_answer_path(self):
        """Which read path delivers real answers: GET_FEATURE (official),
        GET_INPUT_REPORT or the interrupt pipe?"""
        if not self._require_device():
            return

        def done(rows):
            lines = ["answer path test (07 FD sent once per path):"]
            for r in rows:
                if "data" in r:
                    how = ("ECHO of the request" if r["echo"] else
                           f"version {P.version_text(r['version'])}")
                    lines.append(f"  {r['path']:<8} {r['data'].hex(' ').upper()}   {how}")
                    self._log(f"ANSWERPATH {r['path']:<8} {r['data'].hex(' ').upper()}"
                              + ("  (echo)" if r["echo"] else ""))
                else:
                    lines.append(f"  {r['path']:<8} no answer ({r['error']})")
                    self._log(f"ANSWERPATH {r['path']:<8} no answer ({r['error']})")
            self._show_query_result("\n".join(lines))
        self._run(self.device.probe_answer_paths, done)

    def _wk_handshake(self):
        if not self._require_device():
            return
        self._run(self.device.handshake,
                  lambda _r: self.set_status("Handshake 07 F0 AA sent - keyboard is in "
                                             "software control"))

    def _wk_output_test(self):
        if not self._require_device():
            return

        def done(res):
            if res["ok"]:
                self._show_query_result(
                    f"65-byte output report ACCEPTED (result {res['result']}). "
                    "This unit can take per-key frames!")
            else:
                self._show_query_result(
                    "65-byte output report REJECTED - this is expected for a K521:\n  "
                    + res["error"])
        self._run(self.device.test_output_report, done)

    # --------------------------------------------------- workshop: sweeps
    def _sweep(self, steps, pause: float, title: str, final=None):
        """Apply a list of (label, packet) sequentially in a worker thread."""
        if not self._begin(title):
            return
        dev = self.device

        def worker():
            sent = 0
            for label, pkt in steps:
                if self._cancel.is_set():
                    break
                self._log(f"TEST   {label:<40} {pkt.hex(' ').upper()}")
                dev.send_feature(pkt)
                sent += 1
                if not self._sleep(pause):
                    break
            return sent

        def done(sent):
            if final:
                final()
            else:
                self._end(f"{title} - finished ({sent} packets)")
        self._run(worker, done)

    def _section_steps(self, section: str):
        """(label, packet) of one Workshop test section - the same packets the
        console probe sends (protocol.test_steps)."""
        return [(label, pkt) for _sec, label, pkt, _q in P.test_steps(
            (section,), brightness=self.brightness, speed=self.speed,
            direction=self.direction)]

    def _sweep_done(self, name):
        def final():
            self._end(f"{name} - finished. See the log for every packet.")
            self.apply_now()
        return final

    def _run_section(self, section, pause, title, name):
        self._sweep(self._section_steps(section), pause, title, self._sweep_done(name))

    def _wk_bright_test(self):
        self._run_section("brightness", 1.5, "Brightness test running", "Brightness test")

    def _wk_speed_test(self):
        self._run_section("speed", 2.2, "Speed test running", "Speed test")

    def _wk_dir_test(self):
        """Byte 4 = direction. Measured on a real K521: 0 / 2 right to left,
        1 / 3 left to right (not offered by the official software)."""
        self._run_section("direction", 2.5, "Direction test running", "Direction test")

    def _wk_palette_test(self):
        """What the Lighting page sends: the colour index with the official
        default colour bytes FF 00 00 (never a green byte)."""
        self._run_section("static_index", 1.4, "Static colour test running",
                          "Static colour test")

    def _wk_index7_test(self):
        """Is palette index 7 a free colour slot?  If the keyboard shows green /
        blue / orange, index 7 takes the RGB bytes and a colour picker is possible."""
        self._run_section("index7", 1.8, "Index 7 test running", "Index 7 test")

    def _wk_breath_test(self):
        self._run_section("breathing", 1.6, "Breathing colour test running",
                          "Breathing test")

    def _wk_frozen_bright_test(self):
        """Which packet re-applies the brightness to a FROZEN rainbow (Pause /
        Static rainbow)?  The tester reported (2026-12-26) that the frozen
        rainbow ignores the brightness slider - this finds the way in."""
        self._run_section("frozen_bright", 1.6, "Frozen rainbow brightness test running",
                          "Frozen rainbow brightness test")

    def _wk_rainbow_freeze_test(self):
        """The four Static rainbow buttons: the speed byte of the mode 7 packet
        picks which part of the colour wheel the freeze captures (tester,
        2026-12-28).  Also probes speed bytes 4..7 for more frozen palettes."""
        self._run_section("rainbow_freeze", 1.8, "Frozen rainbow palette test running",
                          "Frozen rainbow palette test")

    def _wk_sweep_official(self):
        self._run_section("modes", 2.0, "Mode sweep running", "Mode sweep")

    def _wk_sweep_all(self):
        self._run_section("mode_numbers", 2.0,
                          f"Mode number sweep running (1..{C.SWEEP_LAST_MODE})",
                          "Mode number sweep")

    def _wk_raw(self):
        if not self._require_device():
            return
        try:
            payload = [int(e.get().strip() or "0", 16) & 0xFF for e in self.raw_entries]
        except ValueError:
            self.set_status("Raw packet: bytes must be hex (00..FF)")
            return
        pkt = P.feat_raw(payload)
        self._run(lambda: (self.device.raw_feature(payload), None)[1],
                  lambda _r: self.set_status(f"Sent {pkt.hex(' ').upper()}"))

    # =====================================================================
    # PROFILES PAGE
    # =====================================================================
    def _page_profiles(self):
        page = AuroraPanel(self.content)
        self.pages["profiles"] = page
        card = GlassCard(page)
        card.pack(fill="both", expand=True, padx=10, pady=10)
        chip_title(card, caps("Profiles")).pack(
            anchor="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(card, text="A profile stores the mode, brightness, speed and colour.",
                     text_color=T.TEXT_DIM).pack(anchor="w", padx=14)

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=8)
        ctk.CTkButton(btns, text="Save current as...", width=140, fg_color=T.PRIMARY,
                      hover_color=T.PRIMARY_HOVER, command=self._profile_save).pack(
                          side="left", padx=4)
        ctk.CTkButton(btns, text="Load selected", width=120, fg_color=T.GLASS_2,
                      hover_color=T.GLASS_HOVER, command=self._profile_load).pack(
                          side="left", padx=4)
        ctk.CTkButton(btns, text="Delete selected", width=120, fg_color=T.DANGER,
                      hover_color=T.DANGER_HOVER, text_color=T.DANGER_TEXT, command=self._profile_delete).pack(
                          side="left", padx=4)
        ctk.CTkButton(btns, text="Export...", width=100, fg_color=T.GLASS_2,
                      hover_color=T.GLASS_HOVER, command=self._profile_export).pack(
                          side="left", padx=4)
        ctk.CTkButton(btns, text="Import...", width=100, fg_color=T.GLASS_2,
                      hover_color=T.GLASS_HOVER, command=self._profile_import).pack(
                          side="left", padx=4)

        self.profile_list = tk.Listbox(card, bg=T.LOG_BG, fg=T.TEXT_SOFT,
                                       selectbackground=T.LIST_SELECT, relief="flat",
                                       highlightthickness=0, borderwidth=0,
                                       height=12, font=T.F_SMALL)
        self.profile_list.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self._refresh_profiles()
        page.refresh_bg()

    def _refresh_profiles(self):
        self.profile_list.delete(0, "end")
        for f in PR.list_profiles():
            self.profile_list.insert("end", f[:-5])

    def _current_state(self):
        return {
            "mode": self.mode,
            "brightness": self.brightness,
            "speed": self.speed,
            "direction": self.direction,
            "palette": self.palette,
        }

    def _apply_state(self, data):
        self.mode = int(data.get("mode", C.DEFAULT_MODE))
        self.brightness = max(C.BRIGHTNESS_MIN, min(C.BRIGHTNESS_MAX,
                                                    int(data.get("brightness", C.DEFAULT_BRIGHTNESS))))
        self.speed = max(C.SPEED_MIN, min(C.SPEED_MAX,
                                          int(data.get("speed", C.DEFAULT_SPEED))))
        direction = int(data.get("direction", C.DEFAULT_DIRECTION))
        self.direction = direction          # byte 4 as stored (0 = static rainbow)
        self.palette = int(data.get("palette", 0)) & 7
        # mode 7 has two buttons (moving / static): take the one of this direction
        entries = [m for m in C.MODES if m["mode"] == self.mode]
        pick = next((m for m in entries if self.direction in [b for b, _ in dir_options(m)]),
                    entries[0] if entries else None)
        self.mode_key = mode_key(pick) if pick else str(self.mode)
        self._paused_from = None         # a profile load is not a pause
        self._paused_state = None
        self._pause_fresh = False
        self.bright_slider.set(self.brightness)
        self.speed_slider.set(self.speed)
        self._set_direction(self.direction)
        self._refresh_lighting()
        self._build_color_row()
        self._show_packet()

    def _profile_save(self):
        from tkinter import simpledialog
        name = simpledialog.askstring("Save profile", "Profile name:", parent=self)
        if not name:
            return
        PR.save_profile(name, self._current_state())
        self._refresh_profiles()
        self.set_status(f"Profile '{name}' saved")

    def _profile_load(self):
        sel = self.profile_list.curselection()
        if not sel:
            return
        name = self.profile_list.get(sel[0])
        try:
            data = PR.load_profile(name)
        except Exception as e:
            error_box("Profiles", f"Could not load: {e}")
            return
        self._apply_state(data)
        self.set_status(f"Profile '{name}' loaded")
        self.apply_now()

    def _profile_delete(self):
        sel = self.profile_list.curselection()
        if not sel:
            return
        PR.delete_profile(self.profile_list.get(sel[0]))
        self._refresh_profiles()

    def _profile_export(self):
        sel = self.profile_list.curselection()
        if not sel:
            return
        name = self.profile_list.get(sel[0])
        from tkinter import filedialog
        dest = filedialog.asksaveasfilename(
            defaultextension=".json", initialfile=f"{name}.json",
            filetypes=[("Profile JSON", "*.json")])
        if dest:
            PR.export_profile(name, dest)
            self.set_status(f"Exported to {dest}")

    def _profile_import(self):
        from tkinter import filedialog
        src = filedialog.askopenfilename(filetypes=[("Profile JSON", "*.json")])
        if src:
            PR.import_profile(src)
            self._refresh_profiles()

    # =====================================================================
    # DIAGNOSTICS PAGE
    # =====================================================================
    def _page_diag(self):
        page = AuroraPanel(self.content)
        self.pages["diag"] = page

        card = GlassCard(page)
        card.pack(fill="x", padx=10, pady=10)
        chip_title(card, caps("Device")).pack(
            anchor="w", padx=14, pady=(12, 4))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(row, text="⟳  Reconnect", width=118, command=self.connect_device,
                      fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, corner_radius=10).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Deep scan HID", width=130, command=self._deep_scan,
                      fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER, corner_radius=10).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Save HID info", width=130, command=self._save_hid_info,
                      fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER, corner_radius=10).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Recover connection", width=140, command=self._recover,
                      fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER, corner_radius=10).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Run guided probe", width=150, command=self._run_probe,
                      fg_color=T.DANGER, hover_color=T.DANGER_HOVER, text_color=T.DANGER_TEXT,
                      corner_radius=10).pack(side="left", padx=4)

        bi = backend_info()
        if bi["ok"]:
            ver = f" {bi['version']}" if bi["version"] else ""
            ctk.CTkLabel(card, text=f"HID backend: {bi['name']}{ver} - OK",
                         font=T.F_MONO, text_color=T.OK).pack(
                             anchor="w", padx=14, pady=(4, 0))
        else:
            ctk.CTkLabel(card, text=f"HID backend: MISSING ({bi['error'][:150]})",
                         font=T.F_MONO, text_color=T.ERR).pack(
                             anchor="w", padx=14, pady=(4, 0))

        self.diag_info = ctk.CTkLabel(card, text="", font=T.F_MONO,
                                      justify="left", anchor="w")
        self.diag_info.pack(fill="x", padx=14, pady=(6, 12))

        card2 = GlassCard(page)
        card2.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        head = ctk.CTkFrame(card2, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(10, 2))
        chip_title(head, caps("Packet log") + "   (newest first)", small=True).pack(side="left")
        ctk.CTkButton(head, text="Save log", width=90, fg_color=T.GLASS_2,
                      hover_color=T.GLASS_HOVER, command=self._save_log).pack(side="right")
        ctk.CTkButton(head, text="Clear", width=80, fg_color=T.GLASS_2,
                      hover_color=T.GLASS_HOVER, command=self._clear_log).pack(side="right", padx=6)
        self.logbox = tk.Text(card2, bg=T.LOG_BG, fg=T.LOG_FG,
                              insertbackground=T.LOG_FG, relief="flat",
                              font=T.F_MONO_SM, height=12, state="disabled",
                              wrap="word")
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        if self._log_lines:                 # replay history into the new box
            self.logbox.configure(state="normal")
            for line in reversed(self._log_lines[-300:]):
                self.logbox.insert("1.0", line + "\n")
            self.logbox.configure(state="disabled")
        page.refresh_bg()

    def _recover(self):
        """Try every collection and every route of the keyboard (feature /
        output / reads) and log what answers - tells a dead keyboard from a
        broken collection."""
        self._log("recover: trying every collection and route of the keyboard")

        def done(rows):
            for r in rows:
                self._log(r)
            self.set_status("Recovery finished - see the packet log")
        self._run(diagnose_keyboard, done)

    def _deep_scan(self):
        """Passive scan of every HID collection of the keyboard + the report
        sizes of the collections of the connected device."""
        try:
            found = K521Device.scan_devices()
        except DeviceError as e:
            self._log(f"scan error: {e}")
            self.set_status(f"Deep scan failed: {e}")
            return
        if self.device is not None:
            self._log_collections(self.device)
        rows = [r for r in found if r["vendor"] or r["lighting"]]
        if not rows:
            if self.diag_info is not None and self.diag_info.winfo_exists():
                self.diag_info.configure(
                    text="Deep scan: no Redragon HID interface found on this PC.\n"
                         "Replug the keyboard and retry.")
            self.set_status("Deep scan: 0 matching HID interfaces")
            return
        lines = [f"Deep scan - {len(rows)} HID collection(s):"]
        for r in rows:
            line = (f"{r['vid']}:{r['pid']} iface {r['iface']} usage "
                    f"{r['usage_page']:04X}:{r['usage']:02X}"
                    f"{' [mi_01]' if r['lighting'] else ''}"
                    f"{' vendor' if r['vendor'] else ''}")
            lines.append(line)
            self._log("SCAN " + line)
        if self.diag_info is not None and self.diag_info.winfo_exists():
            self.diag_info.configure(text="\n".join(lines[:16]))
        self.set_status(f"Deep scan: {len(rows)} HID collection(s) logged")

    def _save_hid_info(self):
        if not self._require_device():
            return

        def work():
            dev = self.device
            out = [f"Redragon K521 unofficial lighting app v{C.APP_VERSION} - HID info  ({time.strftime('%Y-%m-%d %H:%M:%S')})",
                   f"open: {dev.describe_open()}",
                   f"path: {dev.path}",
                   f"answers: {PATH_TEXT[dev.answer_path]}"]
            try:
                rows = dev.describe_vendor_collections()
            except Exception as e:
                rows = []
                out.append(f"vendor collections: not available ({e})")
            out.append(f"vendor collections: {len(rows)}")
            for i, r in enumerate(rows):
                sizes = r["lengths"]
                how = (f"input {sizes['input']} B / output {sizes['output']} B / "
                       f"feature {sizes['feature']} B" if sizes
                       else f"unknown ({r['error']})")
                out.append(f"\n[{i}] {'control collection' if r['control'] else 'other collection'}:"
                           f" iface {r['iface']} usage {r['usage_page']:04X}:{r['usage']:02X}")
                out.append(f"path: {r['path']}")
                out.append(f"report buffer sizes: {how}")
                if r["descriptor"]:
                    out.append("descriptor: " + r["descriptor"].hex(" "))
                    out.append(hiddesc.describe(r["descriptor"], "parsed:"))
            return "\n".join(out)

        def done(text):
            path = self._save_text("hid_info.txt", text)
            self._log("HID info written to " + (path or "(cancelled)"))
        self._run(work, done)

    def _save_log(self):
        path = self._save_text("k521_packet_log.txt", "\n".join(reversed(self._log_lines)))
        if path:
            self.set_status(f"Log saved to {path}")

    def _clear_log(self):
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.configure(state="disabled")
        self._log_lines = []

    def _save_text(self, filename: str, text: str):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile=filename,
            filetypes=[("Text", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return path

    def _run_probe(self):
        """Guided probe: runs the important tests and writes probe_report.txt."""
        if not self._begin("Guided probe running - watch the keyboard"):
            return
        lines = []
        dev = self.device

        def step(label, fn):
            lines.append(f"--- {label}")
            try:
                r = fn()
                lines.append(f"    ok: {r}")
                return True
            except DeviceError as e:
                lines.append(f"    FAILED: {e}")
                return False

        def worker():
            lines.append(f"Redragon K521 unofficial lighting app v{C.APP_VERSION} - probe report "
                         f"({time.strftime('%Y-%m-%d %H:%M:%S')})")
            lines.append(f"device: {dev.describe_open()}")
            lines.append(f"path:   {dev.path}")
            step("handshake 07 F0 AA", dev.handshake)
            step("firmware version 07 FD", lambda: P.version_text(dev.query_version()["version"]))
            step("macro slot table 07 FB 01",
                 lambda: dev.query_slots()["slots"].hex(" "))
            lines.append(f"    answers were read via: {PATH_TEXT[dev.answer_path]}")
            step("answer path test (07 FD per read path)", dev.probe_answer_paths)
            step("65-byte output report test", lambda: dev.test_output_report())
            titles = {
                "modes": "the light modes (what the Lighting page sends)",
                "brightness": "brightness 1-4, static red  (1 = off on this firmware)",
                "speed": "speed 1-4, Horse racing",
                "direction": "direction byte 0-3, Horse racing",
                "static_index": "static colours by index (green byte is never sent)",
                "index7": "is index 7 a free colour slot?  green/blue/orange = yes",
                "breathing": "breathing colours by index",
                "mode_numbers": f"mode numbers 1..{C.SWEEP_LAST_MODE} (above 10 they wrap)",
            }
            last = None
            for section, label, pkt, question in P.test_steps():
                if self._cancel.is_set():
                    return
                if section != last:
                    lines.append(f"--- {titles.get(section, section)}")
                    self._log(f"PROBE  --- {titles.get(section, section)}")
                    last = section
                dev.send_feature(pkt)
                self._log(f"PROBE  {label:<44} {pkt.hex(' ').upper()}")
                lines.append(f"    {label:<48} {pkt.hex(' ').upper()}")
                lines.append(f"        {question}   your observation:")
                if not self._sleep(2.2 if section == "mode_numbers" else 2.6):
                    return
            lines.append("--- done")
            return True

        def done(_r):
            self._end("Guided probe finished - save the report file")
            self.apply_now()
            path = self._save_text(
                "probe_report.txt",
                "\n".join(lines) + "\n\n--- packet log (oldest first)\n"
                + "\n".join(reversed(self._log_lines)))
            if path:
                self.set_status(f"Probe report saved to {path}")
        self._run(worker, done)

    # ---------------------------------------------------------------- log
    def _log(self, line):
        """Thread-safe: queue the line, the UI poller renders it."""
        self._logq.put((time.strftime("%H:%M:%S"), line))

    def _poll_log(self):
        """Drain the log / result queues on the UI thread (no cross-thread Tk)."""
        try:
            while True:
                stamp, line = self._logq.get_nowait()
                text = f"{stamp}  {line}"
                if self.logbox is not None and self.logbox.winfo_exists():
                    self.logbox.configure(state="normal")
                    self.logbox.insert("1.0", text + "\n")
                    self.logbox.configure(state="disabled")
                self._log_lines.append(text)
                if "FEAT-> " in line:
                    self.last_pkt.configure(text=line.split("FEAT-> ", 1)[1].split("  (")[0])
        except queue.Empty:
            pass
        try:
            while True:
                callback, arg = self._resultq.get_nowait()
                try:
                    callback(arg)
                except Exception as e:                      # pragma: no cover
                    self._log(f"ERROR: {e}")
        except queue.Empty:
            pass
        self.after(80, self._poll_log)

    def _log_packet(self, direction, hexstr, note=""):
        """Device packet logger hook - full hex, called from any thread."""
        line = f"{direction} {hexstr.upper()}"
        if note:
            line += f"  ({note})"
        self._log(line)

    # =====================================================================
    # DEVICE management
    # =====================================================================
    def connect_device(self):
        if self._busy:
            self.cancel_test()
        try:
            if self.mock:
                dev = MockDevice.find()
                self._device_connected(dev, "OFFLINE TEST (MockDevice)")
                return
            dev = K521Device.find()
            if dev is None:
                dev = K521Device.find(wireless=True)
                if dev is None:
                    self.conn_label.configure(
                        text="Device: not found\nConnect the K521 (1A2C:473F)",
                        text_color=T.WARN)
                    self.device = None
                    self.set_status("Keyboard not found - close the official Redragon "
                                    "software, replug the keyboard, then Reconnect")
                    return
            self._device_connected(dev, "wired K521" if dev.pid == C.PID_WIRED
                                   else "2.4G wireless (untested)")
        except DeviceError as e:
            self.conn_label.configure(text=f"Device error: {e}", text_color=T.ERR)
            self._log(f"ERROR: {e}")

    def _device_connected(self, dev, label):
        if self.device is not None:
            try:
                self.device.close()
            except Exception:
                pass
        self.device = dev
        dev.log_fn = self._log_packet
        try:
            dev.open()
        except DeviceError as e:
            self.device = None
            self.conn_label.configure(text=f"Device error: {e}", text_color=T.ERR)
            self._log(f"ERROR: {e}")
            return
        self._log(f"HID opened {dev.vid:04X}:{dev.pid:04X} - {dev.describe_open()}; "
                  f"{len(dev.candidates())} vendor collection(s)")
        try:
            self.device_mode = dev.handshake()
        except DeviceError as e:
            # the keyboard enumerates but refuses commands (seen on a real
            # K521 once: Windows error 0x1F, every packet rejected)
            try:
                dev.close()
            except Exception:
                pass
            self.device = None
            self._log(f"ERROR: {e}")
            self.conn_label.configure(
                text="Device: NOT RESPONDING\nKeyboard found, but it refuses commands\n"
                     "unplug and replug it, then Reconnect",
                text_color=T.ERR)
            self.set_status("Keyboard found but not responding - unplug and replug the "
                            "keyboard (or switch it to wired mode), close the official "
                            "software, then press Reconnect")
            self._recover()
            return
        self._log(f"handshake OK ({label}) - keyboard in software control"
                  + (f", {dev.output_fallbacks} packet(s) needed the output report"
                     if dev.output_fallbacks else ""))
        try:
            ver = dev.query_version()
            self._log("firmware version: " + P.version_text(ver["version"])
                      + "   raw: " + " | ".join(r.hex(" ").upper() for r in ver["raw"]))
            if self.diag_info is not None and self.diag_info.winfo_exists():
                self.diag_info.configure(
                    text=f"Connected: {label}\nFirmware version: {P.version_text(ver['version'])}"
                         f"\nOpen: {dev.describe_open()}\nAnswers: {PATH_TEXT[dev.answer_path]}")
        except DeviceError as e:
            self._log(f"version query failed: {e}")
            if self.diag_info is not None and self.diag_info.winfo_exists():
                self.diag_info.configure(text=f"Connected: {label}\nOpen: {dev.describe_open()}"
                                         f"\nAnswers: {PATH_TEXT[dev.answer_path]}")
        try:
            slots = dev.query_slots()
            used = ", ".join(f"slot {i + 1}=0x{v:02X}" for i, v in enumerate(slots["slots"]) if v)
            self._log("macro slot table: " + slots["slots"].hex(" ").upper()
                      + (f"  ({used})" if used else "  (empty)"))
        except DeviceError as e:
            self._log(f"slot query failed: {e}")
        self.conn_label.configure(text=f"Device: CONNECTED\n{label} (1A2C:{dev.pid:04X})",
                                  text_color=T.OK)
        self.set_status("Connected - choose a light mode on the Lighting page")

    def _log_collections(self, dev):
        """Passive, on demand: the report buffer sizes of every vendor
        collection of the keyboard (Deep scan / Save HID info / probe)."""
        try:
            rows = dev.describe_vendor_collections()
        except Exception as e:
            self._log(f"vendor collections: sizes unavailable ({e})")
            return []
        for r in rows:
            sizes = r["lengths"]
            how = (f"in {sizes['input']} B / out {sizes['output']} B / "
                   f"feature {sizes['feature']} B" if sizes
                   else f"report sizes unknown ({r['error'][:90]})")
            self._log(f"collection usage {r['usage_page']:04X}:{r['usage']:02X} "
                      f"iface {r['iface']}{' [control]' if r['control'] else ''} - {how}")
        return rows

    # =====================================================================
    # ABOUT PAGE
    # =====================================================================
    def _page_about(self):
        page = AuroraScroll(self.content,
                            scrollbar_button_color=T.BORDER_HI,
                            scrollbar_button_hover_color=T.ACCENT_DIM)
        self.pages["about"] = page

        card = GlassCard(page, accent=True)
        card.pack(fill="x", padx=10, pady=10)
        chip_title(card, caps("About this app")).pack(anchor="w", padx=16,
                                                      pady=(14, 6))
        about_lbl = ctk.CTkLabel(
            card, justify="left", text_color=T.TEXT_SOFT, text=(
                "This is an UNOFFICIAL lighting app for the Redragon K521 "
                "keyboard. It is not made by, affiliated with, or endorsed by "
                "Redragon.\n\n"
                "Everything it sends was found by reverse-engineering the HID "
                "protocol of the official driver and verified packet-by-packet "
                "on a real K521. The keyboard firmware keeps full control - the "
                "app only sends the control reports the official software "
                "itself uses.\n\n"
                "Version " + C.APP_VERSION))
        about_lbl.pack(anchor="w", padx=16, pady=(0, 14))
        self._auto_wrap(card, about_lbl)

        updates = GlassCard(page)
        updates.pack(fill="x", padx=10, pady=(0, 10))
        chip_title(updates, caps("Software updates")).pack(anchor="w", padx=16, pady=(14, 6))
        current = ctk.CTkLabel(updates, text="", text_color=T.ACCENT, font=T.F_BODY)
        current.pack(anchor="w", padx=16)
        update_status = ctk.CTkLabel(updates, text="", justify="left", text_color=T.TEXT_SOFT)
        update_status.pack(anchor="w", padx=16, pady=(4, 6))
        self._auto_wrap(updates, update_status)
        progress = ctk.CTkProgressBar(updates, progress_color=T.ACCENT, fg_color=T.GLASS_2,
                                      height=7)
        progress.pack(fill="x", padx=16, pady=(2, 8))
        actions = ctk.CTkFrame(updates, fg_color="transparent")
        actions.pack(fill="x", padx=16, pady=(0, 14))
        check = ctk.CTkButton(actions, text="Check for updates", command=self._check_updates,
                               fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER, height=34)
        check.pack(side="left")
        install = ctk.CTkButton(actions, text="View releases", command=self._update_click,
                                 fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, height=34)
        install.pack(side="left", padx=(8, 0))
        self._update_widgets = (update_status, current, progress, check, install)
        self._refresh_update_ui()

        card2 = GlassCard(page)
        card2.pack(fill="x", padx=10, pady=(0, 10))
        chip_title(card2, caps("GitHub & contact")).pack(anchor="w", padx=16,
                                                         pady=(14, 6))
        gh_rows = []
        if getattr(C, "GITHUB_REPO", ""):
            gh_rows.append("Repository:  " + C.GITHUB_REPO)
        else:
            gh_rows.append("Repository:  (add your GitHub repo URL in "
                           "app/config.py - GITHUB_REPO)")
        if getattr(C, "GITHUB_USER", ""):
            gh_rows.append("Developer:  " + C.GITHUB_USER)
        gh_lbl = ctk.CTkLabel(card2, justify="left", text_color=T.TEXT_SOFT,
                              text="\n".join(gh_rows))
        gh_lbl.pack(anchor="w", padx=16, pady=(0, 6))
        self._auto_wrap(card2, gh_lbl)
        ctk.CTkButton(card2, text="Visit project website", command=lambda: webbrowser.open(C.WEBSITE_URL),
                      fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER, height=32).pack(
                          anchor="w", padx=16, pady=(4, 14))

        card3 = GlassCard(page)
        card3.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        chip_title(card3, caps("Disclaimer"), small=True).pack(anchor="w",
                                                               padx=16, pady=(14, 6))
        d_lbl = ctk.CTkLabel(
            card3, justify="left", text_color=T.TEXT_DIM, text=(
                "Use at your own risk. The lighting commands this app sends are "
                "the ones the official software also sends; no firmware memory "
                "is ever written. Redragon and K521 are trademarks of their "
                "respective owners."))
        d_lbl.pack(anchor="w", padx=16, pady=(0, 14))
        self._auto_wrap(card3, d_lbl)
        page.refresh_bg()

    # --------------------------------------------------------- release updater
    def _set_update_status(self, message, phase=None):
        self._update_message = message
        if phase is not None:
            self._update_phase = phase
        self._refresh_update_ui()

    def _refresh_update_ui(self):
        info = self._update_info
        newer = bool(info and info.newer)
        if "about" in self.nav_buttons:
            self.nav_buttons["about"].configure(text="ⓘ  About  • Update" if newer else "ⓘ  About")
        if self._update_widgets is None:
            return
        status, current, progress, check, install = self._update_widgets
        status.configure(text=self._update_message)
        current.configure(text=f"Installed: v{C.APP_VERSION}   ·   Latest: {info.tag if info else '—'}")
        progress.set(self._update_progress / 100)
        busy = self._update_phase in ("checking", "downloading", "installing")
        check.configure(state="disabled" if busy else "normal",
                        text="Checking..." if self._update_phase == "checking" else "Check for updates")
        if self._staged_update is not None:
            title = "Install & restart"
        elif self._update_phase == "downloading":
            title = "Downloading..."
        elif newer and info.installable and U.can_install() and not self.mock:
            title = "Download & install"
        else:
            title = "View releases"
        install.configure(text=title, state="disabled" if busy else "normal")

    def _check_updates(self):
        if self._update_phase in ("checking", "downloading", "installing") or self._staged_update:
            return
        self._update_progress = 0
        self._set_update_status("Checking GitHub Releases…", "checking")

        def worker():
            try:
                result = U.check_latest(C.APP_VERSION)
                self._resultq.put((self._update_checked, result))
            except Exception as exc:
                self._resultq.put((self._update_failed, str(exc)))
        threading.Thread(target=worker, daemon=True, name="nexus-update-check").start()

    def _update_checked(self, info):
        self._update_info = info
        if not info.newer:
            self._set_update_status("You are running the latest version.", "idle")
        elif not info.installable:
            self._set_update_status(f"{info.tag} is available. The verified Windows asset is not ready; check again later.", "idle")
            self.set_status(f"Update available: {info.tag} — Open About")
        else:
            self._set_update_status(f"New version {info.tag} is available. Install only when you are ready.", "idle")
            self.set_status(f"Update available: {info.tag} — Open About")

    def _update_failed(self, message):
        self._set_update_status(f"Update could not be completed: {message}", "idle")

    def _update_click(self):
        if self._update_phase in ("checking", "downloading", "installing"):
            return
        if self._staged_update is not None:
            self._install_staged()
            return
        info = self._update_info
        if not (info and info.installable and U.can_install() and not self.mock):
            webbrowser.open(U.RELEASES_URL)
            return
        if self._busy:
            self._set_update_status("Stop the running keyboard test before installing an update.")
            return
        if not messagebox.askyesno("Install Nexus update",
                f"Download {info.tag}, verify it, then restart K521 Nexus RGB?\n\n"
                "Your lighting profiles and settings will be kept.", parent=self):
            return
        self._update_progress = 0
        self._set_update_status(f"Downloading {info.tag}…", "downloading")

        def on_progress(percent):
            self._resultq.put((self._update_download_progress, percent))

        def worker():
            try:
                stage = U.download_verified(info, Path(sys.executable), on_progress)
                self._resultq.put((self._update_downloaded, (stage, info)))
            except Exception as exc:
                self._resultq.put((self._update_failed, str(exc)))
        threading.Thread(target=worker, daemon=True, name="nexus-update-download").start()

    def _update_download_progress(self, percent):
        self._update_progress = percent
        self._set_update_status(f"Downloading verified release… {percent}%")

    def _update_downloaded(self, payload):
        self._staged_update = payload
        self._update_progress = 100
        self._set_update_status("Download verified. Ready to install and restart.", "idle")
        self._install_staged()

    def _install_staged(self):
        if not self._staged_update:
            return
        if self._busy:
            self._set_update_status("Update verified. Stop the running keyboard test, then press Install & restart.", "idle")
            return
        stage, info = self._staged_update
        try:
            U.launch_installer(stage, info)
        except Exception as exc:
            self._update_failed(str(exc))
            return
        self._closing_for_update = True
        self._set_update_status("Restarting with the verified new version…", "installing")
        self.after(50, self.destroy)

    # ----------------------------------------------------------------- exit
    def destroy(self):
        try:
            if self._staged_update and not self._closing_for_update:
                self._staged_update[0].unlink(missing_ok=True)
        except OSError:
            pass
        try:
            self._cancel.set()
            if self.device:
                self.device.close()
        except Exception:
            pass
        try:
            super().destroy()
        except Exception:
            pass
