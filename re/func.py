"""Print one (or more) decompiled functions from a Ghidra DumpDecomp output by address.
Usage: python -I func.py <dump.c> <addr-hex>[,<addr-hex>...]   |  --list"""
import re, sys

path = sys.argv[1]
data = open(path, encoding="utf-8", errors="replace").read()
parts = re.split(r"\n// ===== FUNCTION ", data)
index = {}
for p in parts[1:]:
    m = re.match(r"(\S+) @ ([0-9a-f]+) size=(\d+)", p)
    if m:
        index[int(m.group(2), 16)] = (m.group(1), int(m.group(3)), "// ===== FUNCTION " + p)
if sys.argv[2] == "--list":
    for a in sorted(index):
        print("%08x %6d %s" % (a, index[a][1], index[a][0]))
else:
    for t in sys.argv[2].split(","):
        a = int(t, 16)
        if a not in index:
            near = min(index, key=lambda x: abs(x - a)) if index else None
            print("// no function at %#x; nearest %#x" % (a, near))
            continue
        print(index[a][2])
