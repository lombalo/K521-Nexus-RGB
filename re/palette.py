"""Parse the palette button setup blocks out of an init-function disassembly (disasm.py output).
Usage: python -I palette.py <disassembly.txt> <pe> <first-va-hex> <last-va-hex>"""
import sys, re
import pefile
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().split("\n")
pe = pefile.PE(sys.argv[2], fast_load=True)
img = pe.get_memory_mapped_image(); base = pe.OPTIONAL_HEADER.ImageBase
def wstr(va):
    off = va - base
    s = img[off:off + 120].decode("utf-16le", "replace").split("\0")[0]
    return s
lo, hi = int(sys.argv[3], 16), int(sys.argv[4], 16)
rows = []; cur = None
for l in lines:
    m = re.match(r"([0-9a-f]{8})\s+([0-9a-f]+)\s+(\S+)\s*(.*)", l)
    if not m:
        continue
    va = int(m.group(1), 16)
    if not (lo <= va <= hi):
        continue
    mn, ops = m.group(3), m.group(4)
    if mn == "push" and ops == "0x558794":
        cur = {"va": va}
        rows.append(cur)
        continue
    if cur is None:
        continue
    if mn == "push" and cur.get("id") is None and re.fullmatch(r"0x5[0-9a-f]", ops):
        cur["id"] = int(ops, 16)
    if mn == "push" and "btn_colorful" in cur.get("img", "") is None and ops.startswith("0x55") :
        pass
    if mn == "push" and ops.startswith("0x5") and int(ops, 16) >= 0x558000:
        cur["_laststr"] = int(ops, 16)
    if mn == "push" and ops in ("0xff", "-1", "0xff00", "0xff0000", "0xffff", "0xffff00", "0xff00ff", "0xffffff", "0xe10000", "0xe1e1", "0xffe100"):
        cur["color"] = ops
    if "SetGroupName@CColorButton" in l:
        cur["group"] = wstr(cur.get("_laststr", 0))
    if "[edx + 0xa0]" in l or "call eax" in l:
        cur.setdefault("img", wstr(cur.get("_laststr", 0)) if cur.get("_laststr") else "?")
    if "SetColor@CColorButton" in l:
        cur["color"] = cur.get("color", "?")
    m2 = re.search(r"mov dword ptr \[(\w+) \+ (0x3[0-9a-f]{2}|900|0x40[0-9a-f])\], esi", l)
    if m2:
        cur["slot"] = m2.group(2)
for r in rows:
    print("id=%s slot=%s group=%-28s img=%-22s color=%s" % (
        ("0x%x" % r["id"]) if r.get("id") is not None else "?", r.get("slot", "?"), r.get("group", "?"), r.get("img", "?"), r.get("color", "default")))
