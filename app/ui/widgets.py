"""Reusable glass-themed widgets (sliders, color picker, effect cards)."""
from __future__ import annotations

import warnings

import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox

from . import theme as T

try:
    import customtkinter as ctk
except Exception:                                            # pragma: no cover
    ctk = None

# StripeButton deliberately uses a plain tk.PhotoImage (no PIL needed in
# the EXE); customtkinter warns about that on every creation.
warnings.filterwarnings("ignore", message=r".*Given image is not CTkImage.*")


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


def chip_title(parent, text, font=None, color=None, small=False):
    """Spaced small-caps section title on a deliberate dark chip."""
    return ctk.CTkLabel(parent, text="  " + text + "  ",
                        font=font or (T.F_CARD_SM if small else T.F_CARD),
                        fg_color="transparent", corner_radius=0,
                        text_color=color or T.TEXT_SOFT)




# ---------------------------------------------------- theme restyle registry
# Every CTk widget records the colour kwargs it was created with, so a theme
# switch can restyle the WHOLE app in place (one configure pass, no rebuild).
RECORDED = []                       # [(weakref, {prop: value}), ...]
RECORD_ACTIVE = True

_COLOR_PROPS = ("fg_color", "hover_color", "text_color", "text_color_disabled", "bg_color",
                "border_color", "button_color", "button_hover_color",
                "progress_color", "selected_color", "selected_hover_color",
                "unselected_color", "unselected_hover_color",
                "dropdown_fg_color", "dropdown_hover_color",
                "dropdown_text_color", "scrollbar_button_color",
                "scrollbar_button_hover_color")


def _install_recorder():
    """Wrap the __init__ of every CTk widget class so each instance records
    the colour kwargs it was created with (weakrefs + periodic cleanup)."""
    import weakref
    import customtkinter as _ctk

    classes = [_ctk.CTkButton, _ctk.CTkLabel, _ctk.CTkFrame, _ctk.CTkSwitch,
               _ctk.CTkSlider, _ctk.CTkSegmentedButton, _ctk.CTkEntry,
               _ctk.CTkOptionMenu, _ctk.CTkComboBox, _ctk.CTkCheckBox,
               _ctk.CTkRadioButton, _ctk.CTkTextbox, _ctk.CTkProgressBar,
               _ctk.CTkScrollableFrame, _ctk.CTkScrollbar, _ctk.CTkTabview,
               _ctk.CTk, _ctk.CTkToplevel]

    def patch(cls):
        orig = cls.__init__

        def patched(inner_self, *args, **kwargs):
            if RECORD_ACTIVE:
                props = {}
                for prop in _COLOR_PROPS:
                    if prop in kwargs:
                        v = kwargs[prop]
                        if isinstance(v, str) and v.startswith("#"):
                            props[prop] = v
                if props:
                    RECORDED.append((weakref.ref(inner_self), props))
            orig(inner_self, *args, **kwargs)

        cls.__init__ = patched

    for cls in classes:
        try:
            patch(cls)
        except Exception:
            pass


_install_recorder()


def secondary_button(master, **kwargs):
    """Keep neutral actions legible when switching between light and dark."""
    kwargs.setdefault("border_width", 1)
    kwargs.setdefault("border_color", T.BORDER)
    return ctk.CTkButton(master, fg_color=T.GLASS_2, hover_color=T.GLASS_HOVER,
                         text_color=T.TEXT_SOFT, text_color_disabled=T.DISABLED,
                         **kwargs)


class MiniScrollbar(tk.Canvas):
    """Featherweight theme-coloured scrollbar: one rectangle on a canvas,
    redrawn by moving it - thousands of times cheaper than CTkScrollbar,
    whose full rounded-rect redraw (~120 ms) caused the theme-switch freeze."""

    def __init__(self, master, command=None, width=10, **kw):
        super().__init__(master, width=width, highlightthickness=0, bd=0,
                         bg=kw.get("trough", T.PAGE))
        self.command = command
        self._width = width
        self._frac = (0.0, 1.0)
        self._drag_start = None
        self.thumb = self.create_rectangle(0, 0, width, 10, width=0,
                                           fill=kw.get("thumb", T.BORDER_HI))
        self.bind("<Configure>", lambda _e: self.set(*self._frac))
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag_start", None))

    def set(self, first, last):
        first, last = max(0.0, float(first)), min(1.0, float(last))
        if (first, last) == self._frac:
            return
        self._frac = (first, last)
        h = self.winfo_height()
        if h < 8:
            return
        top = first * h
        bottom = max(last * h, top + 26)
        self.coords(self.thumb, 0, top, self._width, min(bottom, h))

    def _press(self, event):
        h = max(self.winfo_height(), 1)
        f0, f1 = self._frac
        span = max(f1 - f0, 0.01)
        if not (f0 * h <= event.y <= f1 * h):      # jump to the clicked spot
            self._moveto(event.y / h - span / 2)
        self._drag_start = event.y - f0 * h

    def _drag(self, event):
        if self._drag_start is None:
            return
        h = max(self.winfo_height(), 1)
        self._moveto((event.y - self._drag_start) / h)

    def _moveto(self, frac):
        frac = max(0.0, min(1.0 - (self._frac[1] - self._frac[0]), frac))
        if self.command:
            self.command(frac)


class GlassCard(ctk.CTkFrame):
    """Quiet, rounded surface with an optional accent edge."""
    def __init__(self, master, accent=False, **kw):
        kw.setdefault("fg_color", T.GLASS)
        kw.setdefault("bg_color", T.PAGE)
        kw.setdefault("border_width", 1 if accent else 0)
        kw.setdefault("border_color", T.ACCENT_DIM if accent else T.BORDER)
        kw.setdefault("corner_radius", 12)
        super().__init__(master, **kw)


class ProfileCard(tk.Canvas):
    """A compact, selectable profile summary with colour swatches.

    The canvas keeps the card itself out of the CTk colour recorder. Its
    selected/hovered colours are rendered from the active theme instead, so a
    theme switch cannot leave a selected card with stale colours.
    """
    def __init__(self, parent, name, title, subtitle, colors=(), command=None):
        self.scale = parent._get_widget_scaling()
        super().__init__(parent, width=1, height=round(78*self.scale),
                         highlightthickness=0, bd=0, bg=T.PAGE,
                         cursor="hand2", takefocus=True)
        self.name, self.title, self.subtitle = name, title, subtitle
        self.colors = list(colors)[:6]
        self.command = command
        self.selected = self.hovered = self.focused = False
        self.photo = None
        self.job = None
        self.bind("<Configure>", self.refresh)
        self.bind("<Enter>", lambda e: self.state_change("hovered", True))
        self.bind("<Leave>", lambda e: self.state_change("hovered", False))
        self.bind("<FocusIn>", lambda e: self.state_change("focused", True))
        self.bind("<FocusOut>", lambda e: self.state_change("focused", False))
        self.bind("<ButtonRelease-1>", self.click)
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self.command and self.command(self.name))
        T.add_listener(self.refresh)

    def refresh(self, event=None):
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except Exception:
                pass
        self.job = self.after(20, self.render)

    @staticmethod
    def _fit_text(text, font, width):
        text = str(text)
        if font.measure(text) <= width:
            return text
        while text and font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…" if text else "…"

    def render(self):
        self.job = None
        if not self.winfo_exists():
            return
        from PIL import Image, ImageDraw, ImageColor, ImageTk
        from tkinter.font import Font
        s = self.master._get_widget_scaling()
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 40:
            return
        fill = T.SEL if self.selected else (T.GLASS_HOVER if self.hovered else T.GLASS_2)
        edge = T.ACCENT if self.selected or self.focused else (
            T.BORDER_HI if self.hovered else T.BORDER)
        image = Image.new("RGB", (w, h), T.PAGE)
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (0, 0, w-1, h-1), radius=round(12*s), fill=ImageColor.getrgb(fill),
            outline=ImageColor.getrgb(edge), width=max(1, round((2 if self.selected else 1)*s)))

        swatch_w, swatch_gap = round(18*s), round(5*s)
        swatches_width = len(self.colors) * swatch_w + max(0, len(self.colors)-1) * swatch_gap
        text_right = w - round(16*s)
        if self.colors:
            x0 = text_right - swatches_width
            y0 = (h-swatch_w)//2
            for i, color in enumerate(self.colors):
                rgb = ImageColor.getrgb(color) if isinstance(color, str) else tuple(color)
                x = x0 + i * (swatch_w + swatch_gap)
                draw.rounded_rectangle((x, y0, x+swatch_w, y0+swatch_w),
                                       radius=round(4*s), fill=rgb)
            text_right = x0 - round(12*s)
        text_width = max(40, text_right - round(16*s))
        title_font = Font(self, family=T.F_CARD_SM[0],
                          size=-round(12*s), weight="bold")
        subtitle_font = Font(self, family=T.F_SMALL[0], size=-round(11*s))
        title = self._fit_text(self.title, title_font, text_width)
        subtitle = self._fit_text(self.subtitle, subtitle_font, text_width)
        self.photo = ImageTk.PhotoImage(image, master=self)
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self.photo)
        self.create_text(round(16*s), round(h*.28), anchor="w", text=title,
                         font=title_font, fill=T.ACCENT if self.selected else T.TEXT_SOFT)
        self.create_text(round(16*s), round(h*.65), anchor="w", text=subtitle,
                         font=subtitle_font, fill=T.TEXT_DIM)

    def state_change(self, field, value):
        if getattr(self, field) != value:
            setattr(self, field, value)
            self.refresh()

    def set_selected(self, value):
        self.state_change("selected", value)

    def click(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.focus_set()
            if self.command:
                self.command(self.name)


class ProfileList(ctk.CTkFrame):
    """Vertical card list with the small listbox-style selection API."""
    def __init__(self, master, on_select=None, **kw):
        kw.setdefault("fg_color", "transparent")
        super().__init__(master, **kw)
        self.cards = []
        self.selected_name = None
        self.on_select = on_select

    def set_profiles(self, entries):
        previous = self.selected_name
        for child in self.winfo_children():
            child.destroy()
        self.cards = []
        names = []
        for entry in entries:
            card = ProfileCard(self, entry["name"], entry["title"], entry["subtitle"],
                               entry.get("colors", ()), command=self._select)
            card.pack(fill="x", pady=4)
            self.cards.append(card)
            names.append(entry["name"])
        self.selected_name = previous if previous in names else (names[0] if names else None)
        for card in self.cards:
            card.set_selected(card.name == self.selected_name)
        if not entries:
            ctk.CTkLabel(self, text="No profiles yet. Save the current lighting setup to create one.",
                         font=T.F_SMALL, text_color=T.TEXT_DIM, justify="left",
                         anchor="w").pack(fill="x", padx=12, pady=12)

    def _select(self, name):
        self.selected_name = name
        for card in self.cards:
            card.set_selected(card.name == name)
        if self.on_select:
            self.on_select(name)

    def curselection(self):
        for i, card in enumerate(self.cards):
            if card.name == self.selected_name:
                return (i,)
        return ()

    def get(self, index):
        return self.cards[index].name

    def refresh_theme(self):
        for card in self.cards:
            card.refresh()


class ModeSurface(tk.Canvas):
    """One background shared by the selector and its translucent buttons."""

    def __init__(self, parent):
        self.scale = parent._get_widget_scaling()
        super().__init__(parent, width=1, height=round(222*self.scale),
                         highlightthickness=0, bd=0, bg=T.PAGE)
        self.buttons = []
        self.sheet = None
        self.job = None
        self.bind("<Configure>", self.refresh)
        T.add_listener(self.refresh)

    def refresh(self, event=None):
        if self.job is not None:
            self.after_cancel(self.job)
        self.job = self.after(45, self.render)

    def render(self):
        from PIL import Image, ImageTk, ImageDraw
        from .artwork import right_wallpaper
        self.job = None
        s = self.master._get_widget_scaling()
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 60:
            return
        cols = 3 if w >= 525*s else 2
        rows = (len(self.buttons)+cols-1)//cols
        target = round((42+rows*45)*s)
        if h != target:
            self.configure(height=target)
        self.scale = s
        bg = Image.new("RGB", (w,h), T.GLASS)
        # Paint through the controls, with no requested width for the artwork.
        pw = min(round(w*.48), round(h*1.04))
        ph = round(pw*1.72)
        art = right_wallpaper(pw, ph, T.GLASS, T.is_dark())
        bg.paste(Image.blend(Image.new("RGB",art.size,T.GLASS), art,
                             .86 if T.is_dark() else .52), (w-pw, -round(ph*.075)))
        mask = Image.new("L", (w,h))
        ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius=round(13*s),fill=255)
        self.sheet = Image.composite(bg, Image.new("RGB",bg.size,T.PAGE),mask)
        self.photo = ImageTk.PhotoImage(self.sheet, master=self)
        self.delete("all")
        self.create_image(0,0,anchor="nw",image=self.photo)
        self.create_text(round(16*s),round(21*s),anchor="w",text="Light modes",
                         font=(T.F_CARD[0],-round(15*s),"bold"),fill=T.TEXT_SOFT)
        pad, gap = round(14*s), round(7*s)
        step = (w-2*pad+gap)/cols
        for i, b in enumerate(self.buttons):
            r,c = divmod(i,cols)
            x, y = pad+round(c*step), round((37+45*r)*s)
            bw = round((c+1)*step)-round(c*step)-gap
            bh = round(37*s)
            b.place(x=x,y=y,width=bw,height=bh)
            b.tile = self.sheet.crop((x,y,x+bw,y+bh))
            b.paint()


class ModeButton(tk.Canvas):
    """Focusable button with a composited slice of the mode wallpaper."""
    def __init__(self, parent, text, dot, command):
        super().__init__(parent,highlightthickness=0,bd=0,takefocus=True,
                         cursor="hand2",width=1,height=1,bg=T.GLASS)
        self.title, self.dot, self.command = text, dot, command
        self.hovered = self.focused = self.active = False
        self.tile = None
        parent.buttons.append(self)
        self.bind("<Enter>",lambda e:self.state_change("hovered",True))
        self.bind("<Leave>",lambda e:self.state_change("hovered",False))
        self.bind("<FocusIn>",lambda e:self.state_change("focused",True))
        self.bind("<FocusOut>",lambda e:self.state_change("focused",False))
        self.bind("<ButtonRelease-1>",self.click)
        for key in ("<Return>","<space>"):
            self.bind(key,lambda e:self.command())

    def click(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.focus_set()
            self.command()

    def cget(self, key):
        return self.title if key == "text" else super().cget(key)

    def state_change(self, field, value):
        if getattr(self,field) != value:
            setattr(self,field,value)
            self.paint()

    def paint(self):
        if self.tile is None:
            return
        from PIL import Image, ImageDraw, ImageTk
        from tkinter.font import Font
        s = self.master.scale
        w,h = self.tile.size
        fill = (T.SEL_HOVER if self.hovered else T.SEL) if self.active else (
                T.GLASS_HOVER if self.hovered else T.GLASS_2)
        ink = T.ACCENT if self.active else T.TEXT_SOFT
        edge = T.ACCENT if self.focused or self.active else T.BORDER_HI
        result = self.tile.copy()
        draw = ImageDraw.Draw(result,"RGBA")
        from PIL import ImageColor
        draw.rounded_rectangle((0,0,w-1,h-1), radius=round(9*s),
            fill=ImageColor.getrgb(fill)+(195 if self.active or self.hovered else 158,),
            outline=ImageColor.getrgb(edge)+(245 if self.focused or self.active else 140,),
            width=max(1,round(s)))
        self.photo = ImageTk.PhotoImage(result,master=self)
        self.delete("all")
        self.create_image(0,0,anchor="nw",image=self.photo)
        label = self.title.replace("  [NEW]", "")
        size = round(12*s)
        self.face = Font(self, family=T.F_BUTTON[0],size=-size,weight="bold")
        while self.face.measure(label) > w-32*s and size > 9*s:
            size -= 1
            self.face.configure(size=-size)
        x = (w-self.face.measure(label)-15*s)/2
        self.create_oval(x,h/2-4*s,x+8*s,h/2+4*s,fill=self.dot,outline="")
        self.create_text(x+15*s,h/2,anchor="w",text=label,font=self.face,fill=ink)


class _AuroraMixin:
    """Baked aurora image as the page background, below the cards."""

    def _aurora_init(self, canvas_getter, size_getter):
        self._aurora_canvas = canvas_getter
        self._aurora_size = size_getter
        self._aphoto = None
        self._aid = None
        self._ajob = None
        self._asize = None
        self._aurora_canvas().bind("<Configure>", self._a_on_resize, add="+")
        self.after(10, self._a_render)

    def refresh_bg(self):
        """Re-render after the page content changed its size."""
        if self.winfo_exists():
            self._a_on_resize(None)

    def _theme_refresh(self):
        self._asize = None
        self.refresh_bg()

    def _a_on_resize(self, _event):
        if self._ajob is not None:
            self.after_cancel(self._ajob)
        self._ajob = self.after(90, self._a_render)

    def _a_render(self):
        self._ajob = None
        if not self.winfo_exists():
            return
        canvas = self._aurora_canvas()
        w, h = self._aurora_size()
        if w < 120 or h < 80:
            if self._aid is None and self._asize is None:
                self._ajob = self.after(120, self._a_render)   # retry once sized
            return
        key = (w, h, T.active_name())
        if self._asize == key and self._aid is not None:
            return
        self._asize = key
        self._aphoto = T.aurora_photo(w, h)
        if self._aid is None:
            self._aid = canvas.create_image(0, 0, anchor="nw",
                                            image=self._aphoto)
        else:
            canvas.itemconfig(self._aid, image=self._aphoto)
            canvas.tag_raise(self._aid)


class AuroraScroll(ctk.CTkScrollableFrame, _AuroraMixin):
    """Scrollable page whose content sits on the aurora background.

    The background is a label child of the content frame (created first, so
    every card is stacked above it); it follows the scrolled content size.
    """

    def __init__(self, master, **kw):
        kw.setdefault("fg_color", T.PAGE)
        super().__init__(master, **kw)
        self._bglabel = tk.Label(self, bg=T.PAGE, borderwidth=0,
                                 highlightthickness=0)
        self._bglabel.place(x=0, y=0, anchor="nw")
        self._swap_scrollbar()
        # Keep the embedded frame as wide as the actual viewport at every DPI.
        self._parent_canvas.bind("<Configure>", self._fit_content, add="+")
        self._aurora_init(lambda: self._parent_canvas, self._content_size)
        T.add_listener(self._theme_refresh)

    def _fit_content(self, event):
        if event.width > 1:
            self._parent_canvas.itemconfigure(self._create_window_id, width=event.width)

    def _swap_scrollbar(self):
        """Replace CTkScrollbar (120 ms full redraw per set() call) with the
        featherweight MiniScrollbar - this is what made theme switches freeze."""
        try:
            self._scrollbar.destroy()
        except Exception:
            pass
        self._scrollbar = MiniScrollbar(
            self._parent_frame, command=self._parent_canvas.yview,
            width=10, trough=T.PAGE, thumb=T.BORDER_HI)
        self._parent_canvas.configure(yscrollcommand=self._scrollbar.set)
        self._scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 2), pady=2)

    def _content_size(self):
        w = min(self._parent_canvas.winfo_width(), 4096)
        h = min(max(self._parent_canvas.winfo_height(),
                    self.winfo_reqheight()), 3000)
        return w, h

    def _a_render(self):
        # The CTkScrollableFrame content is a real Tk window above the canvas.
        # Mirror the canvas wallpaper on its background label on every render.
        super()._a_render()
        if self._aphoto is not None and self._bglabel.winfo_exists():
            self._bglabel.configure(image=self._aphoto, bg=T.PAGE)
            self._bglabel.lower()


class AuroraPanel(ctk.CTkFrame, _AuroraMixin):
    """Non-scrolling page on the aurora background (image canvas item)."""

    _aid = None                         # set in __init__; _draw may run earlier

    def __init__(self, master, **kw):
        kw.setdefault("fg_color", T.PAGE)
        kw.setdefault("bg_color", T.PAGE)
        super().__init__(master, **kw)
        self._aurora_init(lambda: self._canvas,
                          lambda: (self.winfo_width(), self.winfo_height()))
        T.add_listener(self._theme_refresh)

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if self._aid is not None:
            try:
                self._canvas.tag_raise(self._aid)
            except Exception:
                pass


class StripeButton(ctk.CTkButton if ctk else object):
    """Palette button made of colour stripes: the colours of the keyboard's
    zones from left to right (Three color: 3 zones, stored layout: 2 or 4)."""

    STRIPE = 15

    def __init__(self, master, colors, command=None, **kw):
        self._img = tk.PhotoImage(width=self.STRIPE * len(colors), height=24)
        for col, rgb in enumerate(colors):
            self._img.put(rgb_to_hex(rgb), (col * self.STRIPE, 0,
                                            (col + 1) * self.STRIPE, 24))
        kw.setdefault("width", self.STRIPE * len(colors) + 4)
        kw.setdefault("height", 30)
        kw.setdefault("corner_radius", 8)
        kw.setdefault("fg_color", T.GLASS_2)
        kw.setdefault("hover_color", T.GLASS_HOVER)
        kw.setdefault("border_width", 2)
        kw.setdefault("border_color", T.BORDER_HI)
        super().__init__(master, text="", image=self._img, command=command, **kw)


class ColorButton(ctk.CTkButton if ctk else object):
    """Button showing the chosen color; opens a native color dialog."""

    def __init__(self, master, color=(0, 200, 255), title="Pick a color",
                 command=None, **kw):
        self._color = tuple(color)
        self._title = title
        self._command = command
        kw.setdefault("width", 34)
        kw.setdefault("height", 34)
        kw.setdefault("corner_radius", 8)
        kw.setdefault("border_width", 2)
        kw.setdefault("border_color", T.BORDER_HI)
        kw.setdefault("hover_color", None)
        super().__init__(master, text="", fg_color=rgb_to_hex(color), **kw)
        self.configure(command=self._ask)

    def _ask(self):
        rgb, hexv = colorchooser.askcolor(color=rgb_to_hex(self._color),
                                          title=self._title)
        if rgb:
            self.set_color(tuple(int(v) for v in rgb))
            if self._command:
                self._command(self._color)

    def set_color(self, color):
        self._color = tuple(color)
        self.configure(fg_color=rgb_to_hex(color))

    def get(self):
        return self._color


class ColorPairRow(ctk.CTkFrame if ctk else object):
    """Two color buttons + swap button for dual-color effects."""

    def __init__(self, master, c1=(0, 200, 255), c2=(255, 0, 80), on_change=None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.on_change = on_change
        self.btn1 = ColorButton(self, c1, "Color 1", self._changed)
        self.btn2 = ColorButton(self, c2, "Color 2", self._changed)
        swap = secondary_button(self, text="<->", width=34, height=34,
                             border_width=1, border_color=T.BORDER_HI,
                             command=self._swap)
        self.btn1.pack(side="left", padx=(0, 6))
        self.btn2.pack(side="left", padx=6)
        swap.pack(side="left")

    def _changed(self, _c):
        if self.on_change:
            self.on_change(self.get())

    def _swap(self):
        c1, c2 = self.btn1.get(), self.btn2.get()
        self.btn1.set_color(c2)
        self.btn2.set_color(c1)
        self._changed(None)

    def get(self):
        return self.btn1.get(), self.btn2.get()

    def set(self, c1, c2):
        self.btn1.set_color(c1)
        self.btn2.set_color(c2)


class SliderRow(ctk.CTkFrame if ctk else object):
    def __init__(self, master, label, frm, to, value, fmt="{:.0f}",
                 on_change=None, names=None, label_width=92, value_width=38, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.fmt = fmt
        self.names = names or {}            # {value: text} shown instead of the number
        self.on_change = on_change
        self.lbl = ctk.CTkLabel(self, text=label, width=label_width, anchor="w")
        self.lbl.pack(side="left")
        self.val = ctk.CTkLabel(self, text=self._text(value), width=value_width)
        self.val.pack(side="right")
        self.slider = ctk.CTkSlider(self, from_=frm, to=to, number_of_steps=to - frm,
                                    command=self._chg, width=90,
                                    fg_color=T.BORDER_HI, progress_color=T.ACCENT,
                                    button_color="#eaf2ff",
                                    button_hover_color="#ffffff")
        self.slider.set(value)
        self.slider.pack(side="right", padx=6, fill="x", expand=True)

    def _text(self, v):
        v = int(v) if float(v).is_integer() else v
        return self.names.get(v, self.fmt.format(v))

    def _chg(self, v):
        self.val.configure(text=self._text(v))
        if self.on_change:
            self.on_change(int(v) if float(v).is_integer() else v)

    def set(self, v):
        self.slider.set(v)
        self.val.configure(text=self._text(v))

    def set_enabled(self, enabled: bool):
        """Grey the row out for modes that have no such option in the firmware."""
        self.slider.configure(state="normal" if enabled else "disabled")
        color = T.TEXT_SOFT if enabled else T.DISABLED
        self.lbl.configure(text_color=color)
        self.val.configure(text_color=color)

    def get(self):
        return self.slider.get()


def info_box(title, msg):
    messagebox.showinfo(title, msg)


def error_box(title, msg):
    messagebox.showerror(title, msg)


def ask_save_file(default="profile.json"):
    return filedialog.asksaveasfilename(defaultextension=".json",
                                        initialfile=default,
                                        filetypes=[("Profile JSON", "*.json")])
