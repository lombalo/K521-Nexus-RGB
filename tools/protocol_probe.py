#!/usr/bin/env python3
"""K521 protocol probe - run this ON the machine with the keyboard attached.

    python run.py --probe                  interactive probe -> probe_report.txt
    python run.py --probe --auto           no questions, 2 s pause per step
    python run.py --probe --fast --auto    same steps, almost no waiting
    python run.py --probe --out C:\\k521_report.txt
    python run.py --probe --mock           dry run with MockDevice (no keyboard)
    python run.py --probe --full           EXHAUSTIVE discovery sweep (~19k packets)

--full walks every possible state of the 07 F7 report so anything new in the
firmware shows up: every mode byte 0..255, then on the 12 known modes every
value of the index / direction / speed / brightness / sel bytes (0..255 each),
then the mode 4 RGB quirk bytes, then a mode x brightness x speed grid, then
the freeze behaviour of every mode.  Watch the keyboard during the phases and
note what changes; every packet is in the report with its label.

What it sends is exactly what the official Redragon software sends: the
handshake (07 F0 AA), two read-only queries (07 FD, 07 FB 01) and 07 F7
mode reports - all 8-byte feature reports - plus ONE diagnostic 65-byte
write test.  Nothing is written to the keyboard memory.

Interactive mode (default) stops after every lighting step so you can type
what the keyboard shows; every note lands in the report next to its packet.
Send probe_report.txt back for analysis.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config as C                      # noqa: E402
from app.core import protocol as P               # noqa: E402
from app.core import hiddesc                     # noqa: E402
from app.core.device import (K521Device, MockDevice, DeviceError,  # noqa: E402
                             backend_info, PATH_TEXT, diagnose_keyboard)


class Reporter:
    """Prints every line and remembers it for the report file."""

    def __init__(self):
        self.lines = []
        self.failures = 0

    def __call__(self, line: str = ""):
        print(line, flush=True)
        self.lines.append(line)

    def packet(self, direction, hexstr, note=""):
        line = f"{time.strftime('%H:%M:%S')}  {direction} {hexstr.upper()}"
        if note:
            line += f"  ({note})"
        self(line)

    def step(self, label, fn):
        self(f"--- {label}")
        try:
            r = fn()
            self(f"    ok: {r}")
            return True
        except DeviceError as e:
            self.failures += 1
            self(f"    FAILED: {e}")
            return False

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")


SECTION_TITLES = {
    "modes": "4. the light modes - exactly what the Lighting page sends",
    "brightness": "5a. brightness 1-4, static red  (1 = off on this firmware)",
    "speed": "5b. speed 1-4, Horse racing",
    "direction": "5c. direction byte 0-3, Horse racing",
    "static_index": "5d. static colours by index (the green byte is never sent)",
    "index7": "5e. is index 7 a free colour slot?  green / blue / orange = yes",
    "breathing": "5f. breathing colours by index",
    "frozen_bright": "5g. frozen rainbow: which packet re-applies the brightness to the "
                     "frozen frame (Pause / Static rainbow)?",
    "rainbow_freeze": "5h. frozen rainbow palettes: the speed byte picks the frozen part "
                      "of the colour wheel (Static rainbow buttons 1-4, then 5-8)",
    "mode_numbers": f"6. mode numbers 1..{C.SWEEP_LAST_MODE} (above 10 they wrap around)",
}


FULL_MODES = 12          # modes swept byte-by-byte in phase 2 (1..12 = the wrap)
FULL_GRID = 10           # modes in the mode x brightness x speed grid


def run_full_sweep(rep: Reporter, dev, pause: float, interactive: bool):
    """Every possible state of the 07 F7 report, phase by phase (~19k packets).

    Phase 1 walks every mode byte 0..255; phase 2 walks every value of the
    index / dir / speed / bright / sel bytes on the 12 known modes; phase 3
    walks the mode 4 colour_value bytes (R, G, B); phase 4 is the mode x
    brightness x speed grid; phase 5 freezes every mode and then walks the
    brightness of the frozen frame; phase 6 freezes the rainbow once per
    speed byte 0..15 (the Static rainbow palettes).  Anything the firmware
    does that is not in the known facts shows up here.
    """
    sent = 0

    def send(pkt: bytes, label: str):
        nonlocal sent
        sent += 1
        try:
            dev.send_feature(pkt)
        except DeviceError as e:
            rep(f"    {label:<50} REJECTED: {e}")
            return
        rep(f"    {label:<50} {pkt.hex(' ').upper()}")
        if pause:
            time.sleep(pause)
        if sent % 1024 == 0:
            rep(f"    ... {sent} packets sent")

    def phase(title: str):
        rep(f"\n--- {title}")
        if interactive:
            try:
                seen = input("   ?? anything NEW on the keyboard? "
                             "(type it, Enter = nothing): ").strip()
                if seen:
                    rep(f"    observation: {seen}")
            except EOFError:
                pass

    rep("\nEvery packet: 07 F7 <mode-1> <index> <dir> <speed-1> <bright-1> <sel>")

    # 1. every mode byte 0..255 with the measured default parameters
    phase("FULL 1. every mode byte 0..255 (index 0, dir 2, speed 3, bright 4, sel 0)")
    for m in range(256):
        send(P.feat_apply_mode(m + 1, 0, 2, 3, 4), f"mode {m + 1:3d} (byte {m:02X})")

    # 2. every value of every parameter byte on the known modes
    for m in range(1, FULL_MODES + 1):
        phase(f"FULL 2.{m}. mode {m}: index / dir / speed / bright / sel bytes 0..255")
        for v in range(256):
            send(P.feat_apply_mode(m, v, 2, 3, 4), f"m{m:2d} index  {v:3d}")
        for v in range(256):
            send(P.feat_apply_mode(m, 0, v, 3, 4), f"m{m:2d} dir    {v:3d}")
        for v in range(256):
            send(P.feat_apply_mode(m, 0, 2, v + 1, 4), f"m{m:2d} speed  {v:3d}")
        for v in range(256):
            send(P.feat_apply_mode(m, 0, 2, 3, v + 1), f"m{m:2d} bright {v:3d}")
        for v in range(256):
            send(P.feat_apply_mode(m, 0, 2, 3, 4, color_sel=v), f"m{m:2d} sel    {v:3d}")

    # 3. the mode 4 colour_value bytes: R, G, B (a green byte of FF animates)
    phase("FULL 3. mode 4 RGB bytes R/G/B 0..255 (the official colour_value bytes)")
    for v in range(256):
        send(P.feat_apply_mode(4, 0, 0, 3, 4, rgb=(v, 0, 0)), f"m 4 R {v:3d}")
    for v in range(256):
        send(P.feat_apply_mode(4, 0, 0, 3, 4, rgb=(255, v, 0)), f"m 4 G {v:3d}")
    for v in range(256):
        send(P.feat_apply_mode(4, 0, 0, 3, 4, rgb=(255, 0, v)), f"m 4 B {v:3d}")

    # 4. mode x brightness x speed grid (bytes 0..15 each)
    phase("FULL 4. modes 1..10 x bright byte 0..15 x speed byte 0..15")
    for m in range(1, FULL_GRID + 1):
        for b in range(16):
            for s in range(16):
                send(P.feat_apply_mode(m, 0, 2, s + 1, b + 1),
                     f"m{m:2d} bright {b:2d} speed {s:2d}")

    # 5. the freeze of every mode, then the brightness of the frozen frame
    phase("FULL 5. freeze every mode (packet + mode 10), then bright byte 0..7 frozen")
    for m in range(1, 11):
        send(P.feat_apply_mode(m, 0, 2, 3, 4), f"m{m:2d} before freeze")
        send(P.feat_apply_mode(10, 0, 0, 3, 4), f"m{m:2d} freeze")
        for b in range(8):
            send(P.feat_apply_mode(10, 0, 0, 3, b + 1), f"m{m:2d} frozen bright {b}")

    # 6. the frozen rainbow palette per speed byte (Static rainbow buttons):
    #    speeds 1-4 are the four measured palettes; 5-16 may hide more.
    phase("FULL 6. frozen rainbow palette per speed byte 0..15 (rainbow + mode 10)")
    for s in range(1, 17):
        send(P.feat_apply_mode(7, 0, 2, s, 4), f"frozen palette: rainbow speed {s:2d}")
        send(P.feat_apply_mode(10, 0, 0, s, 4), f"frozen palette: freeze, speed {s:2d}")

    rep(f"\n--- FULL sweep done: {sent} packets")


def run_probe(rep: Reporter, auto: bool, pause: float, mock: bool,
              full: bool = False) -> int:
    interactive = not auto and sys.stdin is not None and sys.stdin.isatty()

    def note(prompt: str) -> str:
        """Ask what the keyboard shows (interactive) or just wait."""
        if interactive:
            try:
                return input(f"   ?? {prompt}  (type what you see, Enter = nothing): ").strip()
            except EOFError:
                return ""
        time.sleep(pause)
        return ""

    def apply(label: str, pkt: bytes, prompt: str):
        try:
            dev.send_feature(pkt)
        except DeviceError as e:
            rep.failures += 1
            rep(f"    {label:<46} REJECTED: {e}")
            return
        seen = note(prompt)
        rep(f"    {label:<46} {pkt.hex(' ').upper()}" + (f"   <- {seen}" if seen else ""))

    # ------------------------------------------------------------ backend
    bi = backend_info()
    rep("=" * 66)
    rep(f"{C.APP_NAME} v{C.APP_VERSION} - protocol probe  ({C.APP_AUTHOR})")
    rep("=" * 66)
    rep(f"HID backend: {bi['name']} {bi['version']} - "
        + ("OK" if bi["ok"] else f"MISSING ({bi['error']})"))

    if mock:
        dev = MockDevice.find()
    else:
        dev = K521Device.find()
        if dev is None:
            dev = K521Device.find(wireless=True)
    if dev is None:
        rep(f"\nKeyboard NOT found (looking for VID {C.VID:04X}: PID "
            f"{C.PID_WIRED:04X} wired / {C.PID_WIRELESS:04X} wireless).")
        rep("Hints:")
        rep(" * close the official Redragon software, replug the keyboard")
        rep(" * plug it into a USB port on the PC itself (not a hub)")
        rep(" * run the app once and press 'Deep scan HID' on the Diagnostics page")
        return 1
    wireless = dev.pid == C.PID_WIRELESS

    dev.log_fn = lambda d, h, n="": rep.packet(d, h, n)
    rep(f"\nKeyboard found: VID {dev.vid:04X} PID {dev.pid:04X}"
        + ("  (2.4G dongle - untested)" if wireless else ""))
    cands = dev.candidates()
    rep(f"HID collections (official control collection first): {len(cands)}")
    for i, (path, iface, upage, usage) in enumerate(cands):
        rep(f"  [{i}] iface {iface} usage {upage:04X}:{usage:02X}  {path[-70:]}")

    # ------------------------------------------------------------- open
    rep("\n--- 1. open the control collection")
    if not rep.step("open", lambda: (dev.open(), dev.describe_open())[1]):
        return 2

    def descriptor():
        desc = dev.report_descriptor()
        return "\n           ".join(
            ["descriptor " + desc.hex(" ")] + hiddesc.describe(desc).splitlines())
    rep.step("report descriptor", descriptor)

    rows = []

    def collections():
        rows.extend(dev.describe_vendor_collections())
        lines = []
        for r in rows:
            sizes = r["lengths"]
            how = (f"in {sizes['input']} B / out {sizes['output']} B / "
                   f"feature {sizes['feature']} B" if sizes
                   else f"report sizes unknown ({r['error']})")
            lines.append(f"[{'control' if r['control'] else 'other'}] iface {r['iface']} "
                         f"usage {r['usage_page']:04X}:{r['usage']:02X}: {how}")
        return "\n           ".join(lines) or "none"
    rep.step("report buffer sizes of every vendor collection (passive)", collections)

    # ---------------------------------------------------------- handshake
    rep("\n--- 2. handshake (07 F0 AA, enter software control)")
    if not rep.step("handshake", dev.handshake):
        # the keyboard refuses every command (Windows error 0x1F on a real
        # K521 once): try every collection and every route so the report
        # says whether the keyboard is dead or only the control collection
        rep("\n    the keyboard refuses commands - trying every collection and route")
        for line in diagnose_keyboard((dev.pid,)):
            rep("    " + line)
        rep("\nDone. The keyboard refused every control report (feature and "
            "output) - send probe_report.txt back.")
        dev.close()
        return 3

    # ------------------------------------------------------------ queries
    rep("\n--- 3. read from the keyboard")
    version = {"version": -1, "raw": []}

    def version_query():
        version.update(dev.query_version())
        return (f"{P.version_text(version['version'])}   raw: "
                + " | ".join(r.hex(" ").upper() for r in version["raw"]))
    rep.step("firmware version (07 FD)", version_query)
    rep.step("macro slot table (07 FB 01)",
             lambda: dev.query_slots()["slots"].hex(" ").upper() or "(empty)")
    rep(f"    answers were read via: {PATH_TEXT[dev.answer_path]}")

    def path_test():
        rows = []
        for r in dev.probe_answer_paths():
            if "data" in r:
                rows.append(f"{r['path']}={'ECHO' if r['echo'] else r['data'].hex(' ').upper()}")
            else:
                rows.append(f"{r['path']}=no answer")
        return "  ".join(rows)
    rep.step("answer path test (07 FD once per read path)", path_test)

    def out_test():
        r = dev.test_output_report()
        return ("ACCEPTED - this unit can take per-key frames" if r["ok"]
                else f"rejected (expected for a K521): {r['error']}")
    rep.step("65-byte output report test", out_test)

    # ------------------------------------------------------- lighting steps
    if full:
        run_full_sweep(rep, dev, pause, interactive)
    else:
        # the packets come from protocol.test_steps - the same list the Workshop
        # page and the guided probe of the GUI use
        rep("\nEvery lighting packet is 07 F7 <mode-1> <colour index> <dir> "
            "<speed-1> <bright-1> <sel>")
        last = None
        for section, label, pkt, question in P.test_steps():
            if section != last:
                rep(f"\n--- {SECTION_TITLES.get(section, section)}")
                last = section
            apply(label, pkt, question)

    # ------------------------------------------------------------- finish
    rep("\n--- 7. back to mode 1 with the default settings")
    try:
        dev.send_feature(P.mode_packet(C.MODES[0]))
    except DeviceError as e:
        rep(f"    FAILED: {e}")
    dev.close()
    rep("\nDone. Send the report file back - especially every line with '<- ...'")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    auto = "--auto" in argv or "--fast" in argv
    pause = 0.02 if "--fast" in argv else 2.0
    if "--full" in argv and "--pause" not in argv:
        pause = 0.05          # ~19k packets: 0.05 s each = about 16 minutes
    if "--pause" in argv:
        try:
            pause = float(argv[argv.index("--pause") + 1])
        except (ValueError, IndexError):
            print("--pause needs a number of seconds")
            return 2
    out_path = "probe_report.txt"
    if "--out" in argv:
        try:
            out_path = argv[argv.index("--out") + 1]
        except IndexError:
            print("--out needs a file path")
            return 2
    rep = Reporter()
    code = 2
    try:
        code = run_probe(rep, auto, pause, "--mock" in argv, "--full" in argv)
    except KeyboardInterrupt:
        rep("\n(interrupted by user)")
        code = 3
    except DeviceError as e:
        rep(f"\nDEVICE ERROR: {e}")
    finally:
        try:
            rep.save(out_path)
            print(f"\nReport saved to {os.path.abspath(out_path)}")
        except OSError as e:
            print(f"\nCould not write {out_path}: {e}")
            code = code or 4
    return code


if __name__ == "__main__":
    sys.exit(main())
