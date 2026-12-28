"""Minimal HID report-descriptor parser (pure Python, no dependencies).

Used by the Diagnostics page to show what the keyboard's HID collections can
really do: which report IDs exist and how long the input / output / feature
reports are.  That is the evidence for "the K521 control collection only has
8-byte reports" - the reason the 65-byte per-key frames cannot be sent.

`parse(descriptor)` -> list of top-level collections:
    {"usage_page": int, "usage": int,
     "reports": {report_id: {"input": bits, "output": bits, "feature": bits}}}
`describe(descriptor)` -> multi-line text for the log / report file.
"""
from __future__ import annotations

MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE = 0x80, 0x90, 0xB0
MAIN_COLLECTION, MAIN_END_COLLECTION = 0xA0, 0xC0

# global item tags (item prefix with the size bits cleared)
GLOBAL_TAGS = {0x04: "usage_page", 0x14: "logical_minimum", 0x24: "logical_maximum",
               0x34: "physical_minimum", 0x44: "physical_maximum",
               0x54: "unit_exponent", 0x64: "unit", 0x74: "report_size",
               0x84: "report_id", 0x94: "report_count", 0xA4: "push", 0xB4: "pop"}

USAGE_PAGES = {0x01: "Generic Desktop", 0x07: "Keyboard", 0x0C: "Consumer",
               0x80: "System Control"}


def _signed(value: int, size: int) -> int:
    bits = size * 8
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def parse(descriptor: bytes) -> list:
    data = bytes(bytearray(descriptor))
    globals_ = {"usage_page": 0, "report_size": 0, "report_count": 0,
                "report_id": 0, "logical_minimum": 0, "logical_maximum": 0}
    stack = []
    local_usage = 0
    depth = 0
    collections = []
    current = None
    i = 0
    n = len(data)
    while i < n:
        prefix = data[i]
        i += 1
        if prefix == 0xFE:                            # long item, skip
            if i + 2 > n:
                break
            length = data[i]
            i += 3 + length
            continue
        size = (0, 1, 2, 4)[prefix & 0x03]
        value = int.from_bytes(data[i:i + size], "little") if size else 0
        i += size
        kind = (prefix >> 2) & 0x03
        tag = prefix & 0xFC
        if kind == 1:                                 # global item
            name = GLOBAL_TAGS.get(tag)
            if name == "push":
                stack.append(dict(globals_))
            elif name == "pop":
                globals_ = stack.pop() if stack else globals_
            elif name:
                if name in ("logical_minimum", "logical_maximum") and size:
                    value = _signed(value, size)
                globals_[name] = value
            continue
        if kind == 2:                                 # local item
            if tag == 0x08:                           # Usage
                local_usage = value
            continue
        # main items
        if tag == MAIN_COLLECTION:
            if depth == 0:
                current = {"usage_page": globals_["usage_page"],
                           "usage": local_usage,
                           "reports": {}}
                collections.append(current)
            depth += 1
            local_usage = 0
        elif tag == MAIN_END_COLLECTION:
            depth = max(0, depth - 1)
            local_usage = 0
        elif tag in (MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE):
            if current is None:
                current = {"usage_page": globals_["usage_page"],
                           "usage": local_usage, "reports": {}}
                collections.append(current)
            key = {MAIN_INPUT: "input", MAIN_OUTPUT: "output",
                   MAIN_FEATURE: "feature"}[tag]
            rid = globals_["report_id"]
            entry = current["reports"].setdefault(
                rid, {"input": 0, "output": 0, "feature": 0})
            entry[key] += globals_["report_size"] * globals_["report_count"]
            local_usage = 0
    return collections


def _max_bytes(reports: dict, kind: str) -> int:
    """HidP_GetCaps <kind>ReportByteLength: the largest report plus the
    report id byte (Windows reserves that byte even for devices that use no
    report ids - a write to such a collection starts with 00)."""
    bits = max((r[kind] for r in reports.values()), default=0)
    return (bits + 7) // 8 + 1 if bits else 0


def lengths(descriptor: bytes) -> dict:
    """Report buffer sizes Windows reports for a descriptor (HidP_GetCaps
    style): {"input": n, "output": n, "feature": n}."""
    out = {"input": 0, "output": 0, "feature": 0}
    for c in parse(descriptor):
        for kind in out:
            out[kind] = max(out[kind], _max_bytes(c["reports"], kind))
    return out


def describe(descriptor: bytes, title: str = "") -> str:
    """Human readable summary of a report descriptor."""
    lines = []
    if title:
        lines.append(title)
    cols = parse(descriptor)
    if not cols:
        lines.append("  (no top-level collection found)")
        return "\n".join(lines)
    for c in cols:
        up, us = c["usage_page"], c["usage"]
        name = USAGE_PAGES.get(up, "Vendor Defined" if up >= 0xFF00 else "")
        lines.append(f"  collection usage {up:04X}:{us:02X} ({name})")
        for rid in sorted(c["reports"]):
            r = c["reports"][rid]
            parts = []
            for kind in ("input", "output", "feature"):
                if r[kind]:
                    parts.append(f"{kind} {(r[kind] + 7) // 8} B")
            lines.append(f"    report id {rid:#04x}: " + ", ".join(parts))
        for kind in ("input", "output", "feature"):
            n = _max_bytes(c["reports"], kind)
            if n:
                lines.append(f"    -> HidP_GetCaps {kind}ReportByteLength = {n}")
    return "\n".join(lines)
