"""K521 Nexus RGB - device constants and protocol facts.

Everything in this file was recovered from the official Redragon software
(DeviceDriver.exe v1.0.4.3, config.xml, layouts/kb-k600t.xml, language/1033.lan)
by decompiling the binary with Ghidra (see docs/PROTOCOL_NOTES.json for the
function addresses every fact comes from).

The short version:
  * K521 = device_type 201 = protocol family B (200..299).
  * Lighting control = an 8-byte HID report (report id 0x07) on the vendor
    collection (usage page 0xFF01, usage 0x01) of interface MI_01.
  * Lighting = handshake 07 F0 AA + one feature report 07 F7 per change.
  * The firmware knows the effects 1..10; a colour is always a palette INDEX
    (measured on real hardware: the RGB bytes of a packet are ignored).
  * Per-key / frame-streaming reports of family A devices (65 bytes) are
    rejected by that collection (measured), and the keyboard's only other
    vendor collection (FF00:01) has NO output report at all (measured) - so
    the stored pictures of mode 9 can only be picked, never painted.
"""
from __future__ import annotations

APP_NAME = "Redragon K521 Unofficial Lighting App"
APP_TAGLINE = "Unofficial lighting control for the Redragon K521 keyboard"
APP_AUTHOR = "lombalo"
# Shown on the About page; fill these in later (GitHub repo, contact, ...).
GITHUB_REPO = "https://github.com/lombalo/K521-Nexus-RGB"
GITHUB_USER = "lombalo"
WEBSITE_URL = "https://lombalo.github.io/K521-Nexus-RGB/"
APP_VERSION = "1.11.1"

# ---------------------------------------------------------------- device ids
VID = 0x1A2C                       # Redragon / SEM
PID_WIRED = 0x473F                 # K521 USB mode   (config.xml mode value="0")
PID_WIRELESS = 0x7FFF              # K521 2.4G dongle (config.xml mode value="2")
HID_INTERFACE_SUFFIX = "mi_01"     # config.xml hid_interface="VID_1A2C&PID_473F&MI_01"

# The official driver only ever opens collections with this usage page/usage
# (FUN_0043e840); every other collection of the keyboard is closed again.
CONTROL_USAGE_PAGE = 0xFF01
CONTROL_USAGE = 0x01
VENDOR_USAGE_PAGE_MIN = 0xFF00     # fallback candidates (other vendor collections)

DEVICE_TYPE = 201                  # config.xml device_type -> protocol family B
FAMILY_B_MIN, FAMILY_B_MAX = 200, 299

# ---------------------------------------------------------------- HID channel
REPORT_ID = 0x07                   # every control packet starts with 0x07
CONTROL_REPORT_SIZE = 8            # report id + 7 payload bytes
# IOCTL the official software reads answers with (FUN_0043fcb0):
# DeviceIoControl(0xB0192, buf, 8, buf, 8) = IOCTL_HID_GET_FEATURE
# (CTL_CODE(FILE_DEVICE_KEYBOARD, 100, METHOD_OUT_DIRECT, FILE_ANY_ACCESS)).
IOCTL_HID_GET_FEATURE = 0xB0192

# ---------------------------------------------------------------- light modes
# Official slider ranges (FUN_00429260: min 1, max 4 for both sliders;
# layouts/kb-k600t.xml hard-codes brightness_max="4" for the K521).
BRIGHTNESS_MIN, BRIGHTNESS_MAX = 1, 4
SPEED_MIN, SPEED_MAX = 1, 4
DEFAULT_BRIGHTNESS = 4             # layout: default_brightness="4"
DEFAULT_SPEED = 3                  # layout: default_speed="3"
# Measured on a real K521 (probe reports 5 and 6, 2026-12-26): byte 0 = off,
# 1 = low, 2 = mid, 3 = high.  The firmware's fifth level (byte 4) is the
# Horse racing colour cycle at max brightness on every mode - the tester found
# it useless in the app, so the slider offers the four levels only (v1.5.7).
BRIGHTNESS_NAMES = {1: "1 = off", 2: "2 = low", 3: "3 = mid", 4: "4 = high"}

# Byte 4 of 07 F7 = direction (FUN_0041eb90 writes 1 or 2 for family B).
# Measured: 1 and 3 -> left to right, 0 and 2 -> right to left.
DIRECTION_LEFT_TO_RIGHT = 1
DIRECTION_RIGHT_TO_LEFT = 2
DEFAULT_DIRECTION = DIRECTION_RIGHT_TO_LEFT

# Direction options of a mode: ((byte, label), ...).  Measured on a real K521:
#   Horse racing / Spectroscopy: 2 = right to left, 1 = left to right.
#   Rainbow: 2 = the moving rainbow (right to left); byte 0 behaves like 2
#   (probe 5: also the moving rainbow - the old "static rainbow" theory was
#   wrong, the still rainbow is the mode 10 freeze); byte 1 = no effect.
DIRECTION_MODE = ((2, "Right to left"), (1, "Left to right"))
DIRECTION_RAINBOW = ((2, "Right to left"), (1, "No effect (byte 1)"))

# Palette groups of the official UI (CColorButton::SetColor in FUN_00429260).
# The official software stores colours as COLORREF (0x00BBGGRR, XYUI passes
# them straight to SetBkColor); they are converted to (R, G, B) here.
# None = "colorful" bitmap button (rainbow variants of the firmware).
PALETTE_1 = (                      # IDC_LIGHT_STC_COLORS  - "Three color" (mode 3)
    None, None, None, (255, 0, 0), (255, 255, 0), (255, 0, 255), (0, 255, 255),
    (255, 255, 255))
PALETTE_2 = (                      # IDC_LIGHT_STC_COLORSS - "Often bright" (mode 4)
    (255, 0, 0), (255, 255, 0), (0, 0, 255), (0, 255, 255), (0, 255, 0),
    (255, 0, 255), (255, 255, 255), (255, 0, 0))
PALETTE_3 = (                      # IDC_LIGHT_STC_COLORSSS - "Breathing" (mode 5)
    None, (255, 255, 0), (0, 0, 255), (0, 255, 255), (0, 255, 0), (255, 0, 255),
    (255, 255, 255), (255, 0, 0))

# "Three color" (mode 3) measured on a real K521 (2026-12-26): the firmware
# has three FIXED colours - red, blue, green - in three zones; the index only
# rotates which colour is in which zone.  The official buttons 3..7 (red,
# yellow, magenta, cyan, white in PALETTE_1) show the same three colours, so
# the app offers the three rotations only.
THREE_COLOR_ROTATIONS = (
    ((255, 0, 0), (0, 0, 255), (0, 255, 0)),    # index 0: red | blue | green
    ((0, 0, 255), (0, 255, 0), (255, 0, 0)),    # index 1: blue | green | red
    ((0, 255, 0), (255, 0, 0), (0, 0, 255)),    # index 2: green | red | blue
)

# "Action key" (mode 8): measured - the colour index does NOTHING, every
# index shows a different colour on every key press.

# "Rainbow" (mode 7): the colour index does NOTHING - all eight indices show
# the same moving rainbow (measured, probe 5), so the mode has no colour
# buttons (v1.5.7 removed the Variant 1-7 buttons).  The still rainbow is the
# mode 10 freeze - see the "Static rainbow" button.
#
# "Static rainbow" (mode 7 + mode 10 freeze): the SPEED byte picks which part
# of the colour wheel gets frozen (tester, 2026-12-28 - moving the speed
# slider changed the frozen palette, deterministically per speed).  The four
# buttons of the mode are the four measured frozen palettes, left to right;
# button N sends speed byte N-1 in the mode 7 packet and then the freeze.
RAINBOW_FREEZE_PALETTES = (
    ((255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255),
     (255, 0, 255)),                                       # speed 1
    ((255, 0, 255), (0, 255, 0), (0, 255, 255), (0, 0, 255),
     (255, 0, 255), (255, 0, 0)),                          # speed 2
    ((0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255),
     (255, 0, 0)),                                         # speed 3
    ((0, 255, 255), (0, 0, 255), (255, 0, 255), (255, 0, 0),
     (255, 105, 180)),                                     # speed 4 (pink)
)

# "Sweet Colors" (mode 9, named "10Blue 90Red" by the firmware) = a picture
# stored in the keyboard; the colour index picks one of 8 stored pictures
# (probe report 2026-12-26, all measured).  Every entry lists the colours the
# tester saw, from left to right.
STORED_LAYOUTS = (
    ((0, 255, 255), (255, 0, 0)),                                # 0: light blue / red
    ((0, 0, 255), (255, 0, 0), (255, 255, 0), (255, 0, 0)),      # 1
    ((0, 0, 255), (255, 0, 0), (255, 255, 0), (255, 0, 0)),      # 2: same as 1
    ((0, 0, 255), (255, 0, 0), (0, 0, 255), (255, 0, 0)),        # 3
    ((0, 255, 255), (255, 0, 0), (0, 0, 255), (255, 0, 0)),      # 4
    ((0, 255, 255), (255, 0, 0), (255, 0, 255), (255, 0, 0)),    # 5
    ((0, 255, 255), (255, 0, 0), (255, 255, 255), (255, 0, 0)),  # 6
    ((0, 255, 255), (255, 0, 0), (255, 0, 0), (255, 0, 0)),      # 7
)

# Every effect the firmware of a real K521 has (probe report 2026-12-26).
# Modes 1, 3, 4, 5, 6 are enabled in layouts/kb-k600t.xml; 7, 8, 9, 10 were
# found with the mode sweep and are NOT offered by the official software.
#
# attr = what the page shows for the mode (XML "attribute" bits):
#   1 brightness  2 speed  0x40/0x80/0x1000 palette group 1/2/3
# palette    = colour buttons of the mode: index 0..7 -> byte 3 of 07 F7.
#              An entry is an RGB tuple, None ("colorful"), a string (a named
#              variant whose look is unknown) or a tuple of RGB tuples (the
#              colours of a stored picture, left to right)
# rotations  = Three color: the index picks one of the three colour orders
# direction_bytes = the direction switch of the mode ((byte, label), ...) and
#                   direction_default = the byte the Lighting page sends first
# key        = button key when two buttons use the same mode number
# speed      = fixed speed value for modes without a speed option, so the
#              packet is the one that was measured on the real keyboard
# untested   = options that were not measured on a real keyboard yet
# note       = text of the colour row when the mode has nothing to pick
MODES = [
    {"mode": 1, "name": "Horse racing", "attr": 0x3, "palette": None,
     "direction_bytes": DIRECTION_MODE, "direction_default": 2},
    {"mode": 3, "name": "Three color", "attr": 0x41, "rotations": THREE_COLOR_ROTATIONS,
     "note": "Three fixed colours (red, blue, green) in three zones. The buttons only "
             "turn the order round - the firmware cannot mix other colours into this mode."},
    {"mode": 4, "name": "Often bright (Static)", "attr": 0x81, "palette": PALETTE_2},
    {"mode": 5, "name": "Breathing", "attr": 0x1003, "palette": PALETTE_3},
    {"mode": 6, "name": "Spectroscopy", "attr": 0x3, "palette": None,
     "direction_bytes": DIRECTION_MODE, "direction_default": 2},
    {"mode": 7, "name": "Rainbow", "attr": 0x3, "palette": None,
     "direction_bytes": DIRECTION_RAINBOW, "direction_default": 2,
     "note": "No colour option: the firmware ignores the colour index of this mode "
             "(all indices show the same moving rainbow, measured). The brightness byte "
             "of the mode 7 packet is what the frozen rainbow takes - see the Static "
             "rainbow button."},
    {"mode": 7, "key": "rainbow_static", "name": "Static rainbow", "attr": 0x1,
     "palette": RAINBOW_FREEZE_PALETTES, "palette_is_speed": True,
     "direction_default": 2, "sequence": (10,),
     "note": "The rainbow that stays still: the app sends the moving rainbow (mode 7, "
             "byte 4 = 2) and then Off (mode 10) freezes it. Measured (probe 5): the "
             "frozen rainbow takes its brightness from the mode 7 packet, so the "
             "brightness slider re-sends the pair. Measured (tester, 2026-12-28): the "
             "SPEED byte picks which part of the colour wheel gets frozen - the four "
             "buttons are the four frozen palettes (speed 1-4), no speed slider."},
    {"mode": 8, "name": "Action key", "attr": 0x3, "palette": None,
     "note": "A key lights up in a different colour on every press. The firmware ignores "
             "the colour index of this mode (measured), so one fixed colour per press "
             "is not possible."},
    {"mode": 9, "name": "Sweet Colors", "attr": 0x1, "palette": STORED_LAYOUTS, "speed": 4,
     "note": "A picture stored inside the keyboard - the buttons pick one of the eight "
             "stored pictures. The eight pictures are fixed in the firmware (measured: "
             "the keyboard has no channel to store new ones), so no new patterns can be "
             "added - the four frozen rainbow palettes of Static rainbow are the new "
             "multi-colour patterns this firmware can show."},
    {"mode": 10, "name": "Pause", "attr": 0x1, "palette": None,
     "note": "Mode 10: freezes whatever is on the keyboard - after the moving rainbow it is the still rainbow (Static rainbow button). "
             "This is NOT the official software's Off: the official K521 layout hides mode 10 (commented out in kb-k600t.xml) and its "
             "'off' is just brightness byte 0 (slider position 1) - the LEDs go dark while the effect keeps running underneath. "
             "Mode 10 freezes the frame: the LEDs stay on with their colours. The freeze packet ignores the brightness byte "
             "(measured, probe 5) - moving the brightness slider while paused re-sends the frozen mode with the new brightness "
             "and freezes again."},
]
DEFAULT_MODE = 1

# The firmware picks the colour from the palette INDEX.  The official software
# never changes the RGB bytes of a palette click (FUN_0041ed40 writes
# colorindex only); they stay at the default colour_value 0xFF = red, and
# that is what this app sends too.
DEFAULT_STATIC_RGB = (255, 0, 0)

# Firmware facts that are NOT modes of their own (probe report 2026-12-26):
#   mode 2            shows the same effect as mode 1
#   modes above 10    wrap around (11 -> 1, 12 -> 2, ...)
SWEEP_LAST_MODE = 12
UNLISTED_MODES = {
    2: "same effect as Horse racing on this firmware",
    11: "wraps to mode 1",
    12: "wraps to mode 2",
}

PROFILES_DIR_NAME = "profiles"
