"""Pure packet builders for the K521 protocol (reverse engineered).

Every function returns immutable `bytes`, so they are trivially unit-testable.

All control traffic of the K521 is a single HID report of 8 bytes with
report id 0x07, sent as a FEATURE report (HidD_SetFeature) on the vendor
collection (usage page 0xFF01, usage 0x01) of interface MI_01.  Answers are
read back with IOCTL_HID_GET_FEATURE (0xB0192, always 8 bytes).  Facts and
the DeviceDriver.exe functions they come from:

  FUN_0040ecb0  handshake (wired)
      07 F0 AA 00 00 00 00 00          -> SetFeature, Sleep(100)

  FUN_0040ead0  apply a light mode (family B, 200..299)
      07 F7 <mode-1> <palette> <dir> <speed-1> <bright-1> <sel>
      mode 4 ("Often bright", mode-1 == 3) carries the colour_value instead:
      07 F7 03 <palette> FF 00 <bright-1> 00
      The colour comes from <palette> (index into the mode's palette group).
      Measured on a real K521 (probe report 2026-12-26):
        <bright-1> 0 = off, 1 = low, 2 = mid, 3 = high
        <dir>      0 / 2 = right to left, 1 / 3 = left to right
        <speed-1>  0 = slowest ... 3 = fastest
        modes above 10 wrap around (11 -> 1)
      -> SetFeature, Sleep(100)

  FUN_0043e6f0  firmware version
      07 FD 00 00 00 00 00 00          -> SetFeature, Sleep(16),
      GET_FEATURE(8); repeated once when resp[0] != 07
      version = (resp[1] << 8) | resp[2]

  FUN_0043e530  macro slot table
      07 FB 01 00 00 00 00 00          -> SetFeature, then 4 x
      [Sleep(16) + GET_FEATURE(8)], payload bytes 1..7 of each answer

  FUN_0040e280 / FUN_0040e390  macro slot define + download (onboard macros)
      07 FA 01 <slot> <macro> 01 <count> 01
      07 F1 <6 bytes>  then 27 x  07 00 <6 bytes>   (168 bytes per slot)

  FUN_0040ede0  live music feed (keyboards with a music mode)
      07 45 67 23 89 <fore> <back> <brightness>

  FUN_0041fd80  base activation - family A ONLY (device_type < 200)
      07 FF FF <mode-1> <bright> <speed> 00 <dirsel>
"""
from __future__ import annotations

from .. import config as C


def _dec(value: int) -> int:
    """1-based slider values travel as value-1; 0 stays 0 (official encoding)."""
    value = int(value)
    return (value - 1) & 0xFF if value else 0


def _b(value: int) -> int:
    return int(value) & 0xFF


def _feature(payload7) -> bytes:
    """Wrap 7 payload bytes into the 8-byte control report (id 0x07)."""
    if len(payload7) != 7:
        raise ValueError("control packets carry exactly 7 payload bytes")
    return bytes([C.REPORT_ID]) + bytes(_b(x) for x in payload7)


# ------------------------------------------------------------ control reports
def feat_enter_software() -> bytes:
    """Handshake: 07 F0 AA 00 00 00 00 00 (FUN_0040ecb0, wired)."""
    return _feature([0xF0, 0xAA, 0, 0, 0, 0, 0])


def feat_apply_mode(mode: int, palette: int = 0, direction: int = 0,
                    speed: int = C.DEFAULT_SPEED,
                    brightness: int = C.DEFAULT_BRIGHTNESS,
                    rgb=None, color_sel: int = 0) -> bytes:
    """Apply a light mode: 07 F7 <mode-1> <palette> <dir> <speed-1> <bright-1> <sel>.

    FUN_0040ead0.  For mode 4 ("Often bright", mode-1 == 3) the official
    builder replaces <dir>, <speed-1> and <sel> with the colour_value bytes
    R, G, B (COLORREF, low byte first).  The firmware of a real K521 ignores
    those bytes and takes the colour from the palette index; a G byte of 0xFF
    even starts an animated effect.  Palette clicks in the official software
    never touch colour_value, so the packet carries its default FF 00 00 -
    `rgb` defaults to exactly that and only Workshop tests pass another value.
    """
    m = _dec(mode)
    pkt = [C.REPORT_ID, 0xF7, m, _b(palette), _b(direction), _dec(speed),
           _dec(brightness), _b(color_sel)]
    if m == 3:
        r, g, b = (int(v) & 0xFF for v in (rgb or C.DEFAULT_STATIC_RGB))
        pkt[4], pkt[5], pkt[7] = r, g, b
    return bytes(pkt)


def feat_version_query() -> bytes:
    """Firmware version query 07 FD 00 ... (FUN_0043e6f0)."""
    return _feature([0xFD, 0, 0, 0, 0, 0, 0])


def feat_slot_query() -> bytes:
    """Macro slot table query 07 FB 01 ... (FUN_0043e530)."""
    return _feature([0xFB, 0x01, 0, 0, 0, 0, 0])


def feat_slot_define(slot: int, macro_id: int = 0, count: int = 1) -> bytes:
    """Define an onboard macro slot: 07 FA 01 <slot> <macro> 01 <count> 01."""
    return _feature([0xFA, 0x01, _b(slot), _b(macro_id), 0x01, _b(count), 0x01])


def slot_data_packets(slot: int, macro_id: int, count: int,
                      payload: bytes = b"") -> list:
    """Download one macro slot: 28 feature reports = 168 bytes (FUN_0040e390).

    data = [1, slot, macro_id, count] + payload (zero padded / truncated)
    report 0:  07 F1 d0 d1 d2 d3 d4 d5
    report n:  07 00 d0 d1 d2 d3 d4 d5
    """
    data = bytes([1, _b(slot), _b(macro_id), _b(count)]) + bytes(payload or b"")
    data = data[:168].ljust(168, b"\x00")
    out = []
    for i in range(28):
        out.append(_feature([0xF1 if i == 0 else 0x00] + list(data[i * 6:i * 6 + 6])))
    return out


def feat_music_level(fore: int, back: int, brightness: int) -> bytes:
    """Live music feed 07 45 67 23 89 <fore> <back> <bright> (FUN_0040ede0)."""
    return _feature([0x45, 0x67, 0x23, 0x89, _b(fore), _b(back), _b(brightness)])


def feat_activate_base(mode: int, brightness: int = 4, speed: int = 3,
                       dir_sel: int = 0) -> bytes:
    """07 FF FF <mode-1> <bright> <speed> 00 <dirsel> - family A devices only.

    Kept for documentation / experiments; the K521 (type 201) never gets it
    from the official software (FUN_0041fd80 requires device_type < 200).
    """
    return _feature([0xFF, 0xFF, _dec(mode), _b(brightness), _b(speed), 0,
                     _b(dir_sel)])


def feat_raw(payload7) -> bytes:
    """Workshop helper: any 7 payload bytes as a control report."""
    return _feature(payload7)


# ---------------------------------------------------------- workshop tests
# Every test of the Workshop page and of the console probe comes from here,
# so both always send the same packets.  One step =
# (section, label, packet, question for the person watching the keyboard).
TEST_SECTIONS = ("modes", "brightness", "speed", "direction", "static_index",
                 "index7", "breathing", "frozen_bright", "rainbow_freeze",
                 "mode_numbers")


def mode_packet(m: dict, palette: int = 0, brightness: int = C.DEFAULT_BRIGHTNESS,
                speed: int = C.DEFAULT_SPEED, direction=None) -> bytes:
    """07 F7 for a mode of C.MODES the way the Lighting page sends it.

    Byte 4 (direction): the mode's default byte when it has a direction
    switch, 0 when it has none.  Modes without a speed option send their
    measured fixed value, so the packet is the one that was verified on a
    real K521.  A mode with "palette_is_speed" (Static rainbow) sends the
    palette index + 1 as the speed byte: the speed byte is what picks the
    frozen part of the colour wheel (tester, 2026-12-28).
    """
    if direction is None:
        direction = int(m.get("direction_default",
                              C.DEFAULT_DIRECTION if m.get("direction_bytes") else 0))
    if m.get("palette_is_speed"):
        s = int(palette) + 1
    elif m["attr"] & 2:
        s = speed
    else:
        s = int(m.get("speed", speed))
    return feat_apply_mode(m["mode"], palette, direction, s, brightness)


def sequence_packets(m: dict, palette: int = 0, brightness: int = C.DEFAULT_BRIGHTNESS,
                     speed: int = C.DEFAULT_SPEED, direction=None) -> list:
    """The packets of one Lighting page selection.

    A mode with a "sequence" sends more than one report: "Static rainbow" is
    the moving rainbow (mode 7) followed by Off (mode 10), which freezes the
    rainbow so the LEDs stay on with their colours (found by the tester).
    """
    out = [mode_packet(m, palette=palette, brightness=brightness, speed=speed,
                       direction=direction)]
    for mode in m.get("sequence", ()):
        entry = next((e for e in C.MODES if e["mode"] == mode), {})
        s = speed if (entry.get("attr", 0) & 2) else int(entry.get("speed", speed))
        out.append(feat_apply_mode(mode, palette, 0, s, brightness))
    return out


def test_steps(sections=None, brightness: int = C.DEFAULT_BRIGHTNESS,
               speed: int = C.DEFAULT_SPEED,
               direction: int = C.DEFAULT_DIRECTION) -> list:
    sections = tuple(sections) if sections else TEST_SECTIONS
    out = []
    if "modes" in sections:
        for m in C.MODES:
            for i, pkt in enumerate(sequence_packets(m, brightness=brightness,
                                                     speed=speed)):
                label = f"{m['name']} (mode {m['mode']})" if i == 0 else \
                        f"{m['name']} + mode {m['sequence'][i - 1]}"
                out.append(("modes", label, pkt,
                            f"{m['name']}: what does the keyboard show?"))
    if "brightness" in sections:
        for b in range(1, C.BRIGHTNESS_MAX + 1):
            out.append(("brightness", f"static red, brightness {b} ({C.BRIGHTNESS_NAMES[b]})",
                        feat_apply_mode(4, 0, 0, speed, b),
                        f"brightness {b}: off / low / mid / high?"))
    if "speed" in sections:
        for s in (1, 2, 3, 4):
            out.append(("speed", f"Horse racing, speed {s}",
                        mode_packet(C.MODES[0], speed=s, brightness=brightness, direction=direction),
                        f"speed {s}: how fast does Horse racing run?"))
    if "direction" in sections:
        for d in (0, 1, 2, 3):
            out.append(("direction", f"Horse racing, direction byte {d}",
                        feat_apply_mode(1, 0, d, speed, brightness),
                        f"direction byte {d}: right to left or left to right?"))
    if "static_index" in sections:
        for i, rgb in enumerate(C.PALETTE_2):
            out.append(("static_index", f"static, index {i} ({_name(rgb)})",
                        feat_apply_mode(4, i, 0, speed, brightness),
                        f"static index {i}: which colour?  (green byte is never sent)"))
    if "index7" in sections:
        for tag, rgb in (("green", (0, 255, 0)), ("blue", (0, 0, 255)),
                         ("orange", (255, 128, 0))):
            out.append(("index7", f"static: index 7, RGB {tag}",
                        feat_apply_mode(4, 7, 0, speed, brightness, rgb),
                        f"index 7 + RGB {tag}: {tag} = free colour slot, "
                        f"red / other = index 7 is just red"))
    if "breathing" in sections:
        for i, rgb in enumerate(C.PALETTE_3):
            out.append(("breathing", f"breathing, index {i} ({_name(rgb)})",
                        feat_apply_mode(5, i, 0, speed, brightness),
                        f"breathing index {i}: which colour?"))
    if "frozen_bright" in sections:
        # The frozen rainbow (Static rainbow / Pause) does not change brightness
        # with the normal re-send (tester, 2026-12-26).  Three candidate ways to
        # re-apply the brightness to the frozen frame, low then high each time:
        #   A: the freeze packet (mode 10) alone carries the new brightness
        #   B: re-send the moving rainbow (mode 7) with the new brightness, then freeze
        #   C: switch to another mode first (static red), then rainbow + freeze
        b_low, b_high = 2, 4
        out.append(("frozen_bright", "baseline: Rainbow moving, brightness 4",
                    feat_apply_mode(7, 0, 2, speed, b_high),
                    "baseline: moving rainbow at brightness 4"))
        out.append(("frozen_bright", "baseline: freeze (mode 10), brightness 4",
                    feat_apply_mode(10, 0, 0, speed, b_high),
                    "baseline: the rainbow is frozen at brightness 4 - starting point"))
        for tag, first in (("A", None), ("B", 7), ("C", 4)):
            for b in (b_low, b_high):
                if first is not None:
                    if first == 4:
                        out.append(("frozen_bright", f"{tag}: static red first, brightness {b}",
                                    feat_apply_mode(4, 0, 0, speed, b),
                                    f"{tag}: static red flashes at brightness {b} - a mode switch forces a fresh rainbow"))
                    out.append(("frozen_bright", f"{tag}: Rainbow (mode 7), brightness {b}",
                                feat_apply_mode(7, 0, 2, speed, b),
                                f"{tag}: the rainbow runs again at brightness {b}?"))
                out.append(("frozen_bright", f"{tag}: freeze (mode 10), brightness {b}",
                            feat_apply_mode(10, 0, 0, speed, b),
                            f"{tag}: did the FROZEN rainbow change brightness ({C.BRIGHTNESS_NAMES[b]})?"))
        # D: byte 4 = 0 - probe 5 shows it also moves the rainbow (the old
        # "static rainbow" theory was wrong); does it take the brightness like
        # byte 2 does?  (v1.5.5 sends byte 2; this checks whether 0 works too.)
        out.append(("frozen_bright", "D: Rainbow byte 4 = 0, brightness 2",
                    feat_apply_mode(7, 0, 0, speed, b_low),
                    "D: the rainbow runs (byte 4 = 0) at brightness 2?"))
        out.append(("frozen_bright", "D: freeze (mode 10), brightness 2",
                    feat_apply_mode(10, 0, 0, speed, b_low),
                    "D: did the FROZEN rainbow change brightness with byte 4 = 0?"))
    if "rainbow_freeze" in sections:
        # Static rainbow buttons (v1.5.8): the SPEED byte of the mode 7 packet
        # picks which part of the colour wheel the freeze captures (tester,
        # 2026-12-28).  Verify the four measured palettes, then probe speed
        # bytes 4..7 for more frozen palettes (the keyboard has no 5th..8th
        # speed level in the app, but the byte itself is not limited to 0..3).
        for n, pal in enumerate(C.RAINBOW_FREEZE_PALETTES, 1):
            cols = " | ".join(_name(c) for c in pal)
            out.append(("rainbow_freeze", f"frozen palette {n} (speed byte {n - 1})",
                        feat_apply_mode(7, 0, 2, n, brightness),
                        f"rainbow at speed {n} running, then frozen - which colours?"))
            out.append(("rainbow_freeze", f"frozen palette {n}: freeze (mode 10)",
                        feat_apply_mode(10, 0, 0, n, brightness),
                        f"expected frozen palette {n}: {cols} (left to right)"))
        for s in range(5, 9):
            out.append(("rainbow_freeze", f"EXTRA: freeze at speed byte {s - 1} (speed {s})",
                        feat_apply_mode(7, 0, 2, s, brightness),
                        f"rainbow at speed {s} running"))
            out.append(("rainbow_freeze", f"EXTRA: freeze (mode 10), speed byte {s - 1}",
                        feat_apply_mode(10, 0, 0, s, brightness),
                        f"speed {s}: is the frozen palette DIFFERENT from palettes 1-4?"))
    if "mode_numbers" in sections:
        known = {}
        for m in C.MODES:
            known.setdefault(m["mode"], m)     # mode 7 has two buttons
        for mode in range(1, C.SWEEP_LAST_MODE + 1):
            if mode in known:                      # the packet of the Lighting page
                pkt = mode_packet(known[mode], brightness=brightness)
                label = f"mode {mode:2d}: {known[mode]['name']}"
            else:
                pkt = feat_apply_mode(mode, 0, 0, C.DEFAULT_SPEED, brightness)
                label = f"mode {mode:2d}: {C.UNLISTED_MODES.get(mode, f'mode {mode}')}"
            out.append(("mode_numbers", label, pkt,
                        f"mode {mode}: what does the keyboard show?"))
    return out


_COLOUR_NAMES = {(255, 0, 0): "red", (255, 255, 0): "yellow", (0, 0, 255): "blue",
                 (0, 255, 255): "cyan", (0, 255, 0): "green", (255, 0, 255): "magenta",
                 (255, 255, 255): "white"}


def _name(rgb) -> str:
    if rgb is None:
        return "colorful"
    rgb = tuple(int(v) for v in rgb)
    return _COLOUR_NAMES.get(rgb, "#%02X%02X%02X" % rgb)


def wireless_handshake(step: int) -> bytes:
    """2.4G dongle handshake (65-byte output reports, FUN_0043e610).

    step 0: BB AA 99 88 AA AA AA AA  (then Sleep 1600 ms)
    step 1: BB AA 99 88 00 00 00 00
    """
    if step == 0:
        head = [0xBB, 0xAA, 0x99, 0x88, 0xAA, 0xAA, 0xAA, 0xAA]
    else:
        head = [0xBB, 0xAA, 0x99, 0x88, 0, 0, 0, 0]
    return bytes(head + [0] * (65 - len(head)))


# ------------------------------------------------------------------ parsers
def parse_version(resp) -> int:
    """Version out of the answer of a 07 FD query: (b1 << 8) | b2."""
    r = bytes(resp)
    if len(r) < 3 or r[0] != C.REPORT_ID:
        return -1
    return ((r[1] << 8) | r[2]) & 0xFFFF


def parse_slots(responses) -> bytes:
    """Payload bytes 1..7 of the four slot-table answers -> 28 slot bytes.

    [0..12]   = 13 macro/layer slots, [13..27] = 10 further slots; a non-zero
    entry is the macro id stored in that slot.
    """
    out = bytearray()
    for resp in responses[:4]:
        r = bytes(resp)
        if len(r) >= 8:
            out += r[1:8]
    return bytes(out)


def version_text(version: int) -> str:
    if version < 0:
        return "unknown"
    return f"{version >> 8}.{version & 0xFF:02d}"
