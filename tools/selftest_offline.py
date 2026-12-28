#!/usr/bin/env python3
"""Offline self-test - runs the protocol layer with MockDevice (no hardware).

Golden vectors are the exact byte sequences the official DeviceDriver.exe
builds (verified in the Ghidra decompilation, see app/core/protocol.py and
docs/PROTOCOL_NOTES.json).  Run on ANY machine - no keyboard required:

    python run.py --selftest           protocol + parser + mock device
    python run.py --selftest --gui     additionally start the GUI (mock mode)
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config as C                      # noqa: E402
from app.core import protocol as P               # noqa: E402
from app.core import hiddesc as HD               # noqa: E402
from app.core.device import MockDevice, K521Device, DeviceError  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}" + (f"  ({detail})" if detail else ""))
    else:
        FAIL += 1
        print(f"  [FAIL] {name}  {detail}")


def hx(b) -> str:
    return bytes(b).hex(" ").upper()


def eq(name, got, want) -> bool:
    got, want = bytes(got), bytes(want)
    return check(name, got == want, f"got {hx(got)}  want {hx(want)}")


def test_control_packets():
    print("\n== control reports (golden vectors from DeviceDriver.exe) ==")
    eq("handshake 07 F0 AA", P.feat_enter_software(), [0x07, 0xF0, 0xAA, 0, 0, 0, 0, 0])
    eq("version query 07 FD", P.feat_version_query(), [0x07, 0xFD, 0, 0, 0, 0, 0, 0])
    eq("slot query 07 FB 01", P.feat_slot_query(), [0x07, 0xFB, 0x01, 0, 0, 0, 0, 0])
    eq("music feed", P.feat_music_level(2, 1, 200),
       [0x07, 0x45, 0x67, 0x23, 0x89, 2, 1, 0xC8])
    eq("family-A base activation (documentation only)", P.feat_activate_base(4, 4, 3, 0),
       [0x07, 0xFF, 0xFF, 0x03, 0x04, 0x03, 0x00, 0x00])
    for name, pkt in (("wireless handshake step 0", P.wireless_handshake(0)),
                      ("wireless handshake step 1", P.wireless_handshake(1))):
        check(name, len(pkt) == 65 and pkt[0] == 0xBB and pkt[1] == 0xAA, hx(pkt[:8]))
    eq("wireless step 0 head", P.wireless_handshake(0)[:8], [0xBB, 0xAA, 0x99, 0x88, 0xAA] * 1 + [0xAA] * 3)
    eq("wireless step 1 head", P.wireless_handshake(1)[:8], [0xBB, 0xAA, 0x99, 0x88, 0, 0, 0, 0])


def test_apply_mode():
    print("\n== 07 F7 apply-mode report (FUN_0040ead0) ==")
    # 07 F7 <mode-1> <colour index> <dir> <speed-1> <bright-1> <sel>; defaults 4 / 3
    eq("mode 1 Horse racing, defaults", P.feat_apply_mode(1),
       [0x07, 0xF7, 0x00, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 3 Three color, defaults", P.feat_apply_mode(3),
       [0x07, 0xF7, 0x02, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 5 Breathing, defaults", P.feat_apply_mode(5),
       [0x07, 0xF7, 0x04, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 6 Spectroscopy, defaults", P.feat_apply_mode(6),
       [0x07, 0xF7, 0x05, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 7 Rainbow", P.feat_apply_mode(7), [0x07, 0xF7, 0x06, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 8 Action key", P.feat_apply_mode(8), [0x07, 0xF7, 0x07, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 10 Off", P.feat_apply_mode(10), [0x07, 0xF7, 0x09, 0x00, 0x00, 0x02, 0x03, 0x00])
    eq("mode 2 (same effect as mode 1 on this firmware)", P.feat_apply_mode(2),
       [0x07, 0xF7, 0x01, 0x00, 0x00, 0x02, 0x03, 0x00])
    # static (mode-1 == 3): index, then the official default colour bytes FF 00 00
    eq("mode 4 Static red (index 0)", P.feat_apply_mode(4, rgb=(255, 0, 0)),
       [0x07, 0xF7, 0x03, 0x00, 0xFF, 0x00, 0x03, 0x00])
    eq("mode 4 Static without rgb -> official default FF 00 00", P.feat_apply_mode(4),
       [0x07, 0xF7, 0x03, 0x00, 0xFF, 0x00, 0x03, 0x00])
    eq("mode 4 Static index 2 (blue)", P.feat_apply_mode(4, palette=2),
       [0x07, 0xF7, 0x03, 0x02, 0xFF, 0x00, 0x03, 0x00])
    eq("mode 4 Static index 1 (yellow) never gets a green byte",
       P.feat_apply_mode(4, palette=1)[5], 0x00)
    # slider encoding: 1-based -> value-1, 0 stays 0   (measured: bright 0 = off)
    eq("brightness 1 / speed 1", P.feat_apply_mode(1, speed=1, brightness=1),
       [0x07, 0xF7, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    eq("brightness 4 / speed 4", P.feat_apply_mode(1, speed=4, brightness=4),
       [0x07, 0xF7, 0x00, 0x00, 0x00, 0x03, 0x03, 0x00])
    eq("direction 2 travels raw (measured: right to left)",
       P.feat_apply_mode(1, direction=2, speed=2, brightness=3),
       [0x07, 0xF7, 0x00, 0x00, 0x02, 0x01, 0x02, 0x00])
    # colour index byte
    eq("index 5", P.feat_apply_mode(5, palette=5), [0x07, 0xF7, 0x04, 0x05, 0x00, 0x02, 0x03, 0x00])
    eq("mode 9 generic form", P.feat_apply_mode(9, palette=1, direction=1, speed=3),
       [0x07, 0xF7, 0x08, 0x01, 0x01, 0x02, 0x03, 0x00])
    eq("mode 12", P.feat_apply_mode(12), [0x07, 0xF7, 0x0B, 0x00, 0x00, 0x02, 0x03, 0x00])
    # the packet v1.0.x sent (brightness 0 = off) must not come back
    old = bytes([0x07, 0xF7, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    check("defaults never produce the old all-zero packet",
          P.feat_apply_mode(1) != old, hx(P.feat_apply_mode(1)))
    try:
        P.feat_raw([1, 2, 3])
        check("raw packet needs 7 bytes", False)
    except ValueError:
        check("raw packet needs 7 bytes", True)


def test_mode_packets():
    """The packet each Lighting page button sends by default - compared with
    the packets that were measured on a real K521 (probe report 2026-12-26)."""
    print("\n== default packet of every light mode (measured on hardware) ==")
    measured = {
        "1": [0x07, 0xF7, 0x00, 0x00, 0x02, 0x02, 0x03, 0x00],   # right to left
        "3": [0x07, 0xF7, 0x02, 0x00, 0x00, 0x02, 0x03, 0x00],   # three color
        "4": [0x07, 0xF7, 0x03, 0x00, 0xFF, 0x00, 0x03, 0x00],   # static red
        "5": [0x07, 0xF7, 0x04, 0x00, 0x00, 0x02, 0x03, 0x00],   # breathing
        "7": [0x07, 0xF7, 0x06, 0x00, 0x02, 0x02, 0x03, 0x00],   # rainbow, moving
        "rainbow_static": [0x07, 0xF7, 0x06, 0x00, 0x02, 0x00, 0x03, 0x00],  # byte 4 = 2, speed byte 0 = palette 1 (v1.5.8)
        "8": [0x07, 0xF7, 0x07, 0x00, 0x00, 0x02, 0x03, 0x00],   # action key
        "9": [0x07, 0xF7, 0x08, 0x00, 0x00, 0x03, 0x03, 0x00],   # 10 blue / 90 red
        "10": [0x07, 0xF7, 0x09, 0x00, 0x00, 0x02, 0x03, 0x00],  # light off
    }
    for m in C.MODES:
        key = str(m.get("key") or m["mode"])
        pkt = P.mode_packet(m)
        want = measured.get(key)
        if want:
            eq(f"mode {m['mode']} {m['name']}: packet measured on hardware", pkt, want)
        elif m.get("direction_bytes"):
            check(f"mode {m['mode']} {m['name']}: direction byte = default",
                  pkt[4] == int(m.get("direction_default", 0)), hx(pkt))
        else:
            check(f"mode {m['mode']} {m['name']}: no direction option -> byte 4 = 0",
                  pkt[4] == 0, hx(pkt))
    # measured parameter packets
    steps = {(sec, lbl): pkt for sec, lbl, pkt, _q in P.test_steps()}
    eq("brightness 2 = low", steps[("brightness", "static red, brightness 2 (2 = low)")],
       [0x07, 0xF7, 0x03, 0x00, 0xFF, 0x00, 0x01, 0x00])
    eq("speed 4 = fastest", steps[("speed", "Horse racing, speed 4")][5], 0x03)
    eq("direction byte 1 = left to right",
       steps[("direction", "Horse racing, direction byte 1")],
       [0x07, 0xF7, 0x00, 0x00, 0x01, 0x02, 0x03, 0x00])
    eq("static index 1 (yellow) by index",
       steps[("static_index", "static, index 1 (yellow)")],
       [0x07, 0xF7, 0x03, 0x01, 0xFF, 0x00, 0x03, 0x00])
    eq("index 7 test carries green in the RGB bytes",
       steps[("index7", "static: index 7, RGB green")],
       [0x07, 0xF7, 0x03, 0x07, 0x00, 0xFF, 0x03, 0x00])
    eq("breathing index 2 (blue)", steps[("breathing", "breathing, index 2 (blue)")],
       [0x07, 0xF7, 0x04, 0x02, 0x00, 0x02, 0x03, 0x00])
    sweep = [pkt for sec, _l, pkt, _q in P.test_steps() if sec == "mode_numbers"]
    check(f"mode number sweep covers 1..{C.SWEEP_LAST_MODE}",
          len(sweep) == C.SWEEP_LAST_MODE and sweep[10][2] == 0x0A, str(len(sweep)))
    eq("mode 9 in the sweep keeps its measured packet", sweep[8], measured["9"])
    static = next(m for m in C.MODES if m.get("key") == "rainbow_static")
    eq("Static rainbow sends Rainbow (byte 4 = 2, speed byte = palette) then Off",
       b"".join(P.sequence_packets(static)),
       bytes.fromhex("07F7060002000300") + bytes.fromhex("07F7090000020300"))
    steps_modes = [(lbl, pkt) for sec, lbl, pkt, _q in P.test_steps() if sec == "modes"]
    check("the light mode sweep has one step per mode plus the freeze",
          len(steps_modes) == 11, str(len(steps_modes)))
    check("the sweep keeps the measured defaults (brightness 4, speed 3; "
          "static rainbow palette 1 = speed byte 0)",
          steps_modes[0][1] == bytes.fromhex("07F7000002020300")
          and steps_modes[5][1] == bytes.fromhex("07F7060002020300")
          and steps_modes[6][1] == bytes.fromhex("07F7060002000300"),
          " ".join(hx(p) for _l, p in steps_modes[:2] + steps_modes[5:7]))
    check("workshop sections are all known; resolved tests removed",
          set(sec for sec, *_ in P.test_steps()) <= set(P.TEST_SECTIONS)
          and not {"actionkey_color", "custom_index"} & set(P.TEST_SECTIONS))
    frozen = [(lbl, pkt) for sec, lbl, pkt, _q in P.test_steps() if sec == "frozen_bright"]
    check("frozen rainbow brightness test: baseline + A/B/C/D candidates (16 steps)",
          len(frozen) == 16
          and frozen[0][1] == bytes.fromhex("07F7060002020300")     # rainbow moving b4
          and frozen[1][1] == bytes.fromhex("07F7090000020300")     # freeze b4
          and any(lbl.startswith("A: freeze") and p[6] == 0x01 for lbl, p in frozen)
          and any(lbl.startswith("B: Rainbow") and p[6] == 0x01 for lbl, p in frozen)
          and any(lbl.startswith("C: static red first") for lbl, p in frozen)
          and any(lbl.startswith("D: Rainbow byte 4 = 0") and p[4] == 0x00 for lbl, p in frozen),
          f"{len(frozen)} steps")
    bright = [(lbl, pkt) for sec, lbl, pkt, _q in P.test_steps() if sec == "brightness"]
    check("brightness test: 4 levels of static red",
          len(bright) == 4 and [p[6] for _l, p in bright] == [0, 1, 2, 3],
          " ".join(hx(p) for _l, p in bright))
    freezing = [(lbl, pkt) for sec, lbl, pkt, _q in P.test_steps() if sec == "rainbow_freeze"]
    check("frozen rainbow palette test: 4 palettes x (rainbow + freeze) + 4 extra speed bytes",
          len(freezing) == 16
          and freezing[0][1] == bytes.fromhex("07F7060002000300")   # palette 1 = speed 1
          and freezing[1][1] == bytes.fromhex("07F7090000000300")   # its freeze
          and freezing[2][1] == bytes.fromhex("07F7060002010300")   # palette 2 = speed 2
          and freezing[4][1] == bytes.fromhex("07F7060002020300")   # palette 3 = speed 3
          and freezing[6][1] == bytes.fromhex("07F7060002030300")   # palette 4 = speed 4
          and freezing[8][1] == bytes.fromhex("07F7060002040300"),  # EXTRA speed 5
          f"{len(freezing)} steps")


def test_macro_slots():
    print("\n== macro slot download (FUN_0040e280 / FUN_0040e390) ==")
    eq("slot define", P.feat_slot_define(1, 5, 1),
       [0x07, 0xFA, 0x01, 0x01, 0x05, 0x01, 0x01, 0x01])
    pkts = P.slot_data_packets(1, 5, 1, bytes([0x11, 0x22]))
    check("28 reports per slot", len(pkts) == 28, str(len(pkts)))
    check("all reports 8 bytes", all(len(p) == 8 for p in pkts))
    eq("first report 07 F1 + header + payload", pkts[0], [0x07, 0xF1, 0x01, 0x01, 0x05, 0x01, 0x11, 0x22])
    eq("second report 07 00 + zeros", pkts[1], [0x07, 0, 0, 0, 0, 0, 0, 0])
    body = b"".join(p[2:] for p in pkts)
    check("168 data bytes, header first", len(body) == 168 and body[:6] == bytes([1, 1, 5, 1, 0x11, 0x22]))


def test_parsers():
    print("\n== parsers ==")
    check("version 1.04", P.parse_version([0x07, 0x01, 0x04, 0, 0, 0, 0, 0]) == 0x0104)
    check("version text", P.version_text(0x0104) == "1.04", P.version_text(0x0104))
    check("version invalid answer -> unknown", P.parse_version([0x00, 1, 2]) == -1
          and P.version_text(-1) == "unknown")
    resp = [bytes([0x07, 1, 2, 3, 4, 5, 6, 7]), bytes([0x07, 8, 9, 10, 0, 0, 0, 0]),
            bytes([0x07] + [0] * 7), bytes([0x07] + [0] * 7)]
    slots = P.parse_slots(resp)
    check("slot table = 28 payload bytes", slots == bytes([1, 2, 3, 4, 5, 6, 7, 8, 9, 10] + [0] * 18),
          slots.hex(" "))


def test_mock_device():
    print("\n== MockDevice flows ==")
    dev = MockDevice.find()
    check("mock candidates ranked: control collection first, then the second collection",
          len(dev.candidates()) == 2 and dev.candidates()[0][2] == C.CONTROL_USAGE_PAGE
          and dev.candidates()[1][2] == 0xFF00)
    dev.open()
    check("describe_open mentions feature reports", "8 B" in dev.describe_open(),
          dev.describe_open())
    dev.handshake()
    check("handshake sent 07 F0 AA", dev.last_feature() == P.feat_enter_software(), hx(dev.last_feature()))
    pkt = dev.apply_mode(4, palette=0, rgb=(255, 0, 0))
    eq("apply_mode -> static red", pkt, [0x07, 0xF7, 0x03, 0x00, 0xFF, 0x00, 0x03, 0x00])
    check("packet recorded", dev.features()[-1] == pkt)
    v = dev.query_version()
    check("version flow: 07 FD then GET_FEATURE", v["version"] == 0x0104
          and dev.features()[-1] == P.feat_version_query()
          and dev.answer_path == "feature", f"{v} path={dev.answer_path}")
    s = dev.query_slots()
    check("slot flow: 4 answers, 28 bytes", len(s["raw"]) == 4 and len(s["slots"]) == 28
          and s["slots"][0] == 5, s["slots"].hex(" "))
    dev.reject_feature_read = True            # unit where GET_FEATURE fails
    v = dev.query_version()
    check("fallback: answer via GET_INPUT_REPORT when GET_FEATURE fails",
          v["version"] == 0x0104 and dev.answer_path == "input", dev.answer_path)
    dev.reject_feature_read = False
    rows = dev.probe_answer_paths()
    check("answer path test: feature + input answer, interrupt pipe empty",
          rows[0]["version"] == 0x0104 and rows[1]["version"] == 0x0104
          and "error" in rows[2], str(rows)[:120])
    check("C.IOCTL constant is IOCTL_HID_GET_FEATURE", C.IOCTL_HID_GET_FEATURE == 0xB0192)
    # v1.4.1: a keyboard that refuses every feature report (Windows error 0x1F)
    dev.refuse_set_feature = True
    v = dev.query_version()
    check("control falls back to the output report when SetFeature is refused",
          v["version"] == 0x0104 and dev.output_fallbacks == 1
          and [p for k, p in dev.log if k == "OUT" and len(p) == 8][-1]
          == P.feat_version_query(), str(dev.output_fallbacks))
    dev.refuse_output = True                   # both routes refused
    try:
        dev.apply_mode(1)
        check("both routes refused -> DeviceError", False)
    except DeviceError as e:
        check("both routes refused -> DeviceError",
              "SetFeature rejected" in str(e) and "output report rejected" in str(e), str(e))
    dev.refuse_set_feature = False
    dev.refuse_output = False
    check("recovery: the feature path works again after the refusal",
          dev.apply_mode(4)[6] == 0x03)
    dev2 = MockDevice.find()                   # handshake retry (v1.4.1)
    dev2.open()
    dev2.HANDSHAKE_TRIES = 4
    state = {"n": 0}
    real_set = dev2._set_feature_report

    def flaky(packet):
        state["n"] += 1
        bad = state["n"] <= 2                  # refuse the first two packets
        dev2.refuse_set_feature = bad
        dev2.refuse_output = bad
        if bad:
            dev2._mock_err = dev2.REFUSED
            return False
        return real_set(packet)

    dev2._set_feature_report = flaky
    dev2.handshake()
    check("handshake retries a keyboard that refuses the first packets",
          state["n"] == 3 and not dev2.refuse_set_feature, str(state))
    dev2.close()
    from app.core.device import diagnose_keyboard
    lines = diagnose_keyboard((0x9999,))        # unused pid: no hardware touched
    check("diagnose_keyboard reports a missing pid",
          lines and "not present" in lines[0], str(lines))
    r = dev.test_output_report()
    check("65-byte output report rejected (mock)", r["ok"] is False and r["result"] == -1)
    desc = dev.report_descriptor()
    check("mock descriptor readable", len(desc) > 10)
    # second collection: input only, exactly like the real keyboard
    rows = dev.describe_vendor_collections()
    check("mock: control collection 8 B; second collection 2 B input, no output",
          len(rows) == 2 and rows[0]["lengths"] == {"input": 0, "output": 8, "feature": 8}
          and rows[1]["lengths"] == {"input": 2, "output": 0, "feature": 0}, str(rows))
    dev.close()
    check("closed", not dev.connected)


def test_probe_tool():
    """The console probe must run end to end against the mock device."""
    print("\n== console probe (tools/protocol_probe.py --mock) ==")
    import contextlib
    import io
    import tempfile
    from tools import protocol_probe
    out = os.path.join(tempfile.gettempdir(), "k521_selftest_probe_report.txt")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = protocol_probe.main(["--fast", "--mock", "--out", out])
        text = open(out, encoding="utf-8").read()
    finally:
        if os.path.exists(out):
            os.remove(out)
    check("probe exit code 0", code == 0, f"code {code}")
    check("probe report lists every light mode",
          all(m["name"] in text for m in C.MODES))
    check("probe report contains the measured Horse racing packet (right to left)",
          "07 F7 00 00 02 02 03 00" in text)
    check("probe report covers the mode sweep and the 65-byte test",
          f"mode {C.SWEEP_LAST_MODE:2d}" in text and "wraps to mode 2" in text
          and "65-byte output report test" in text
          and "answers were read via: feature report" in text)
    check("probe report has the static-by-index and index-7 sections",
          "static, index 1 (yellow)" in text and "index 7, RGB green" in text)
    check("probe report has the frozen-brightness section and the collection sizes",
          "B: Rainbow (mode 7), brightness 2" in text
          and "report buffer sizes of every vendor collection" in text
          and "out 0 B" in text)
    check("probe --out without path is rejected", protocol_probe.main(["--out"]) == 2)
    # v1.5.7: the exhaustive discovery sweep (--full)
    out_full = os.path.join(tempfile.gettempdir(), "k521_selftest_full.txt")
    buf2 = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf2):
            code_full = protocol_probe.main(["--full", "--mock", "--pause", "0",
                                             "--out", out_full])
        text_full = open(out_full, encoding="utf-8").read()
    finally:
        if os.path.exists(out_full):
            os.remove(out_full)
    check("full probe (--full --mock): all 6 phases ran, ~19k packets",
          code_full == 0
          and all(f"FULL {i}." in text_full for i in (1, 2, 3, 4, 5, 6))
          and "FULL 2.12." in text_full
          and "FULL 6." in text_full
          and text_full.count("07 F7") > 19000,
          f"code {code_full}, {text_full.count('07 F7')} packets")


def test_ranking():
    print("\n== collection ranking (official: FF01:01 on MI_01) ==")
    r_official = K521Device._rank(1, 0xFF01, 1, "\\\\?\\hid#vid_1a2c&pid_473f&mi_01&col03#")
    r_ff00 = K521Device._rank(1, 0xFF00, 1, "\\\\?\\hid#vid_1a2c&pid_473f&mi_01&col04#")
    r_other_iface = K521Device._rank(3, 0xFF01, 1, "\\\\?\\hid#vid_1a2c&pid_473f&mi_03&col01#")
    r_vendor_other = K521Device._rank(1, 0xFFA0, 2, "\\\\?\\hid#vid_1a2c&pid_473f&mi_01&col05#")
    check("FF01:01 on MI_01 ranks first, then FF01 elsewhere, then other vendor",
          r_official < r_other_iface < r_ff00 <= r_vendor_other,
          f"{r_official} {r_other_iface} {r_ff00} {r_vendor_other}")


def test_descriptor_parser():
    print("\n== HID report descriptor parser ==")
    desc = MockDevice().report_descriptor()          # the descriptor of a real K521
    cols = HD.parse(desc)
    check("one top-level collection", len(cols) == 1)
    c = cols[0]
    check("usage FF01:01", c["usage_page"] == 0xFF01 and c["usage"] == 1)
    r = c["reports"].get(7)
    check("real K521: report id 7 with 7-byte output + feature, NO input report",
          r is not None and r["output"] == r["feature"] == 56 and r["input"] == 0, str(r))
    text = HD.describe(desc)
    check("describe lists output / feature = 8 B", text.count("= 8") == 2, text)
    check("describe names the collection vendor defined", "FF01:01" in text, text)
    check("lengths(): real control collection 8 B output / 8 B feature / no input",
          HD.lengths(desc) == {"input": 0, "output": 8, "feature": 8}, str(HD.lengths(desc)))
    # a 64-byte report without a report id still gets the id byte reserved
    d2 = bytes([0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x75, 0x08, 0x95, 0x40, 0x09, 0x07,
                0x81, 0x02, 0x91, 0x02, 0xC0])
    c2 = HD.parse(d2)[0]
    check("64-byte unnumbered report -> 65-byte buffer",
          HD._max_bytes(c2["reports"], "output") == 65 and HD.lengths(d2)["output"] == 65,
          str(c2))


def test_config():
    print("\n== configuration facts ==")
    check("10 light buttons = 6 official + Rainbow, Static rainbow, Action key, "
          "Sweet Colors, Off",
          [str(m.get("key") or m["mode"]) for m in C.MODES]
          == ["1", "3", "4", "5", "6", "7", "rainbow_static", "8", "9", "10"])
    check("direction options per mode (rainbow: 2 moving / 1 no effect; static rainbow: no switch, byte 2)",
          C.MODES[0].get("direction_bytes") == C.DIRECTION_MODE
          and next(m for m in C.MODES if m["mode"] == 7 and "key" not in m
                   ).get("direction_bytes") == C.DIRECTION_RAINBOW
          and next(m for m in C.MODES if m.get("key") == "rainbow_static"
                   ).get("direction_bytes") is None
          and next(m for m in C.MODES if m.get("key") == "rainbow_static"
                   )["direction_default"] == 2)
    check("slider ranges: brightness 1..4, speed 1..4",
          (C.BRIGHTNESS_MIN, C.BRIGHTNESS_MAX, C.SPEED_MIN, C.SPEED_MAX) == (1, 4, 1, 4))
    check("brightness names cover 4 levels (byte 4 = Horse racing is not offered)",
          len(C.BRIGHTNESS_NAMES) == 4 and "high" in C.BRIGHTNESS_NAMES[4].lower())
    check("Pause (mode 10) carries the brightness option (attr 0x1)",
          next(m for m in C.MODES if m["mode"] == 10)["attr"] == 0x1)
    check("defaults brightness 4 / speed 3 / right to left",
          C.DEFAULT_BRIGHTNESS == 4 and C.DEFAULT_SPEED == 3
          and C.DEFAULT_DIRECTION == C.DIRECTION_RIGHT_TO_LEFT == 2
          and C.DIRECTION_LEFT_TO_RIGHT == 1)
    check("brightness 1 is labelled 'off'", "off" in C.BRIGHTNESS_NAMES[1])
    for name, pal in (("PALETTE_1", C.PALETTE_1), ("PALETTE_2", C.PALETTE_2), ("PALETTE_3", C.PALETTE_3)):
        check(f"{name} has 8 entries", len(pal) == 8)
    check("static palette: index 0 red, 2 blue, 4 green",
          C.PALETTE_2[0] == (255, 0, 0) and C.PALETTE_2[2] == (0, 0, 255) and C.PALETTE_2[4] == (0, 255, 0))
    check("official static colour bytes are red (color_value 0xFF)",
          C.DEFAULT_STATIC_RGB == (255, 0, 0))
    # v1.5.7: probe 5 measured all eight rainbow indices - they all move, so
    # the moving Rainbow has no colour buttons; v1.5.8: the Static rainbow
    # buttons are the four frozen palettes (the speed byte picks the wheel part)
    static_rainbow = next(m for m in C.MODES if m.get("key") == "rainbow_static")
    check("Rainbow: no colour buttons; Static rainbow: 4 frozen palettes = speed bytes",
          not C.MODES[5].get("palette")
          and len(static_rainbow["palette"]) == 4
          and static_rainbow["palette_is_speed"]
          and static_rainbow["attr"] == 0x1          # no speed slider any more
          and all(len(p) in (5, 6) for p in static_rainbow["palette"])
          and not C.MODES[5].get("untested"))
    check("Action key: no palette - the firmware ignores its colour index (measured)",
          not next(m for m in C.MODES if m["mode"] == 8).get("palette"))
    stored = C.STORED_LAYOUTS
    check("Sweet Colors (mode 9): 8 measured stored pictures, brightness only, fixed speed 4",
          len(stored) == 8 and stored[1] == stored[2]
          and all(isinstance(p, tuple) and 2 <= len(p) <= 4
                  and all(isinstance(c, tuple) and len(c) == 3 for c in p) for p in stored)
          and next(m for m in C.MODES if m["mode"] == 9)["palette"] is stored
          and next(m for m in C.MODES if m["mode"] == 9)["attr"] == 0x1
          and next(m for m in C.MODES if m["mode"] == 9)["speed"] == 4
          and next(m for m in C.MODES if m["mode"] == 9)["name"] == "Sweet Colors")
    check("device type 201 = family B", C.FAMILY_B_MIN <= C.DEVICE_TYPE <= C.FAMILY_B_MAX)
    try:
        from app.core import profiles
        _ = profiles.PROFILES_DIR
        check("profiles module imports", True)
    except Exception as e:
        check("profiles module imports", False, repr(e))


def gui_smoke():
    """Start the GUI in mock mode, pump events, click through the pages."""
    print("\n== GUI smoke test (mock mode) ==")
    from app.ui.main_window import App
    app = App(mock=True)
    app.update()
    for page in ("lighting", "workshop", "profiles", "diag", "lighting"):
        app.show_page(page)
        app.update()
    # connect happens after 300 ms
    deadline = time.time() + 5
    while time.time() < deadline and app.device is None:
        app.update()
        time.sleep(0.02)
    check("mock device connected", app.device is not None and app.device.connected)
    for _ in range(10):
        app.update()
        time.sleep(0.02)
    app.select_mode("4")
    app.update()
    app.apply_now()
    for _ in range(15):
        app.update()
        time.sleep(0.02)
    feats = app.device.features()
    check("GUI sent static apply after selecting mode 4",
          feats and feats[-1] == P.feat_apply_mode(4, 0, 0, 3, 4), hx(feats[-1]) if feats else "-")
    app.select_palette(2)
    app.update()
    app._brightness_changed(2)
    app._speed_changed(1)
    app.update()
    app.apply_now()
    for _ in range(15):
        app.update()
        time.sleep(0.02)
    check("GUI sent blue static by index (index 2, FF 00 00), brightness 2",
          app.device.features()[-1] == bytes.fromhex("07F70302FF000100"),
          hx(app.device.features()[-1]))
    check("static mode has no custom colour picker and no duplicate red",
          len(app.palette_buttons) == 7
          and not any(w.winfo_name().startswith("!colorbutton")
                      for w in app.color_box.winfo_children()))
    check("static mode: speed slider greyed, direction switch greyed",
          str(app.speed_slider.slider.cget("state")) == "disabled"
          and str(app.dir_switch.cget("state")) == "disabled")
    app.select_mode("1")
    app.update()
    check("Horse racing: direction switch enabled, default right to left",
          str(app.dir_switch.cget("state")) == "normal"
          and app.dir_switch.get() == "Right to left", app.dir_switch.get())
    app._direction_changed("Left to right")
    app.apply_now()
    for _ in range(15):
        app.update()
        time.sleep(0.02)
    check("direction switch -> byte 4 = 1 (left to right)",
          app.device.features()[-1] == bytes.fromhex("07F7000001000100"),
          hx(app.device.features()[-1]))
    app._set_direction(C.DIRECTION_RIGHT_TO_LEFT)
    app._brightness_changed(4)
    app._speed_changed(3)
    app.select_mode("9")
    app.update()
    app.apply_now()
    for _ in range(15):
        app.update()
        time.sleep(0.02)
    check("Sweet Colors sends the measured packet 07 F7 08 00 00 03 03 00",
          app.device.features()[-1] == bytes.fromhex("07F7080000030300"),
          hx(app.device.features()[-1]))
    app.select_mode("10")
    check("Pause: brightness slider enabled - the freeze packet carries it",
          str(app.bright_slider.slider.cget("state")) == "normal"
          and app._current_packet() == bytes.fromhex("07F7090000020300"))
    check("mode buttons: 10 modes (mode 7 has moving and static), new ones tagged",
          len(app.mode_buttons) == 10
          and "[NEW]" in app.mode_buttons["7"].cget("text")
          and "[NEW]" not in app.mode_buttons["10"].cget("text")
          and "Static rainbow" in app.mode_buttons["rainbow_static"].cget("text"))
    app._off_now()
    for _ in range(40):                  # paused: the frozen mode is re-sent first
        app.update()
        time.sleep(0.02)
    check("Off button while paused: frozen mode (Sweet Colors) at byte 0, then the freeze",
          app.brightness == 1
          and int(app.bright_slider.slider.get()) == 1
          and app.device.features()[-2:] == [bytes.fromhex("07F7080000030000"),
                                             bytes.fromhex("07F7090000020000")],
          " ".join(hx(p) for p in app.device.features()[-2:]))
    app._brightness_changed(3)
    app.update()
    check("Pause brightness: re-sends the frozen mode (Sweet Colors) then the freeze (probe 5 candidate B)",
          app._current_packets() == [bytes.fromhex("07F7080000030200"),
                                     bytes.fromhex("07F7090000020200")],
          " ".join(hx(p) for p in app._current_packets()))
    app._brightness_changed(2)
    app.select_mode("4")
    check("log has packets", len(app._log_lines) > 0, f"{len(app._log_lines)} lines")
    app._wk_version()
    for _ in range(25):
        app.update()
        time.sleep(0.02)
    txt = app.query_result.cget("text")
    check("workshop version query shown", "firmware version: 1.04" in txt
          and "official path" in txt, txt[:90])
    app._wk_slots()
    for _ in range(25):
        app.update()
        time.sleep(0.02)
    txt = app.query_result.cget("text")
    check("workshop slot table shown", "macro slot table" in txt and "slot 1=0x05" in txt,
          txt[:80])
    app._wk_answer_path()
    for _ in range(25):
        app.update()
        time.sleep(0.02)
    txt = app.query_result.cget("text")
    check("workshop answer path test shown",
          "feature" in txt and "input" in txt and "read" in txt, txt[:120])
    app._wk_bright_test()

    def pump(until, limit=12.0):
        deadline = time.time() + limit
        while time.time() < deadline:
            app.update()
            time.sleep(0.02)
            if until():
                return True
        return False

    check("sweep finished", pump(lambda: not app._busy, limit=20.0))
    for _ in range(10):
        app.update()
        time.sleep(0.02)
    check("brightness sweep sent 4 packets then re-applied selection",
          [p[6] for p in app.device.features()[-5:]] == [0, 1, 2, 3, 1],
          " ".join(hx(p) for p in app.device.features()[-5:]))
    check("busy flag cleared after sweep", app._busy is False)

    # ------------------------------------------------------------ v1.4.0
    from app.ui.widgets import StripeButton
    app._brightness_changed(4)
    app.select_mode("3")
    app.update()
    check("Three color: three order swatches instead of 8 colour buttons",
          len(app.palette_buttons) == 3
          and all(isinstance(b, StripeButton) for _i, b in app.palette_buttons),
          str([type(b).__name__ for _i, b in app.palette_buttons]))
    check("Three color: speed slider greyed, no direction switch",
          str(app.speed_slider.slider.cget("state")) == "disabled"
          and str(app.dir_switch.cget("state")) == "disabled")
    check("Three color default packet 07 F7 02 00 00 02 03 00",
          app._current_packet() == bytes.fromhex("07F7020000020300"), hx(app._current_packet()))
    app.select_palette(2)
    check("Three color order 3 -> index byte 02",
          app._current_packet() == bytes.fromhex("07F7020200020300"), hx(app._current_packet()))
    swatch = app.palette_buttons[0][1]._img
    check("swatch 1 shows red | blue | green stripes",
          [tuple(swatch.get(x, 12)[:3]) for x in (7, 22, 37)]
          == [(255, 0, 0), (0, 0, 255), (0, 255, 0)],
          str([swatch.get(x, 12) for x in (7, 22, 37)]))
    app.select_mode("7")
    app.update()
    check("Rainbow: movement switch (Right to left / No effect), no colour buttons (v1.5.7)",
          str(app.dir_switch.cget("state")) == "normal"
          and list(app.dir_switch.cget("values")) == ["Right to left", "No effect (byte 1)"]
          and not app.palette_buttons
          and "No colour option" in app.color_box.winfo_children()[0].cget("text"))
    check("Rainbow default packet 07 F7 06 00 02 02 03 00 (byte 4 = 2, moving)",
          app._current_packet() == bytes.fromhex("07F7060002020300"), hx(app._current_packet()))
    app._direction_changed("No effect (byte 1)")
    check("Rainbow switch to No effect -> byte 4 = 1",
          app._current_packet() == bytes.fromhex("07F7060001020300"), hx(app._current_packet()))
    app._direction_changed("Right to left")
    app._speed_changed(1)
    check("Rainbow at speed 1 -> 07 F7 06 00 02 00 03 00 (no colour buttons any more)",
          app._current_packet() == bytes.fromhex("07F7060002000300"), hx(app._current_packet()))
    app._speed_changed(3)
    app.select_mode("rainbow_static")
    app.update()
    check("Static rainbow: 4 frozen-palette buttons (speed byte = palette), no speed slider",
          app.mode == 7 and app.direction == 2
          and len(app.palette_buttons) == 4
          and all(isinstance(b, StripeButton) for _i, b in app.palette_buttons)
          and str(app.speed_slider.slider.cget("state")) == "disabled"
          and str(app.dir_switch.cget("state")) == "disabled"
          and app._current_packet() == bytes.fromhex("07F7060002000300"),
          hx(app._current_packet()))
    app.select_palette(1)
    check("Static rainbow palette 2 -> speed byte 1 (07 F7 06 01 02 01 03 00)",
          app._current_packet() == bytes.fromhex("07F7060102010300"),
          hx(app._current_packet()))
    app.select_palette(0)
    check("Static rainbow sends two reports: Rainbow (byte 4 = 2, palette speed) then Off",
          len(app._current_packets()) == 2
          and app._current_packets()[0] == bytes.fromhex("07F7060002000300")
          and app._current_packets()[1] == bytes.fromhex("07F7090000020300"),
          hx(app._current_packets()[-1]))
    if app._apply_job is not None:       # drop the debounced job of select_mode,
        app.after_cancel(app._apply_job) # so exactly one sequence is sent here
        app._apply_job = None
    app.apply_now()
    for _ in range(60):                  # the freeze packet follows after 0.5 s
        app.update()
        time.sleep(0.02)
    check("Static rainbow applied: mode 7 then mode 10 on the keyboard",
          app.device.features()[-2:] == app._current_packets(),
          " ".join(hx(p) for p in app.device.features()[-2:]))
    app.select_mode("8")
    app.update()
    check("Action key: no colour buttons (the firmware ignores the index)",
          not app.palette_buttons
          and app._current_packet() == bytes.fromhex("07F7070000020300")
          and "not possible" in app.color_box.winfo_children()[0].cget("text"))
    app.select_mode("9")
    app.update()
    check("Sweet Colors: 8 stored pictures as stripe buttons",
          len(app.palette_buttons) == 8
          and all(isinstance(b, StripeButton) for _i, b in app.palette_buttons))
    check("Sweet Colors default packet 07 F7 08 00 00 03 03 00",
          app._current_packet() == bytes.fromhex("07F7080000030300"), hx(app._current_packet()))
    app.select_palette(6)
    check("Sweet Colors picture 7 -> index byte 06",
          app._current_packet() == bytes.fromhex("07F7080600030300")
          and "White" in app.color_hint.cget("text"), app.color_hint.cget("text"))
    # layout: the colour hint must not be cut off at the right edge of the page
    for key in ("3", "9", "rainbow_static"):
        app.select_mode(key)
        app.update_idletasks()
        app.update()
        right = app.color_hint.winfo_rootx() + app.color_hint.winfo_width()
        edge = app.color_box.winfo_rootx() + app.color_box.winfo_width()
        check(f"mode {key}: colour hint inside the colour row ({right} <= {edge})",
              0 < app.color_hint.winfo_width() and right <= edge,
              app.color_hint.cget("text"))
    check("frozen rainbow brightness test has 16 steps",
          len(app._section_steps("frozen_bright")) == 16)
    check("frozen rainbow palette test has 16 steps (4 palettes + speeds 5-8)",
          len(app._section_steps("rainbow_freeze")) == 16)
    app._wk_frozen_bright_test()
    app.update()
    time.sleep(0.3)
    app.cancel_test()
    check("frozen rainbow brightness test runs and is cancelled",
          pump(lambda: not app._busy))
    app._wk_sweep_all()
    app.update()
    time.sleep(0.3)
    app.cancel_test()
    check("cancel stops a running sweep", pump(lambda: not app._busy))
    app.show_page("diag")
    app._deep_scan()
    app.update()
    check("deep scan (no hardware) handled", True)
    app._recover()
    for _ in range(30):
        app.update()
        time.sleep(0.02)
    check("recovery lists the keyboard collections",
          any("not present" in line or "iface" in line for line in app._log_lines),
          str(app._log_lines[-3:]))
    app.destroy()
    check("GUI closed cleanly", True)


def run_all() -> bool:
    """Entry point used by `run.py --selftest`."""
    return main(gui=False)


def main(gui=False):
    print(f"{C.APP_NAME} v{C.APP_VERSION} - offline self-test ({C.APP_AUTHOR})")
    test_control_packets()
    test_apply_mode()
    test_mode_packets()
    test_macro_slots()
    test_parsers()
    test_mock_device()
    test_probe_tool()
    test_ranking()
    test_descriptor_parser()
    test_config()
    if gui:
        gui_smoke()
    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    return FAIL == 0


if __name__ == "__main__":
    ok = main(gui="--gui" in sys.argv)
    sys.exit(0 if ok else 1)
