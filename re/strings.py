"""Print ASCII + UTF-16LE strings of a PE with virtual addresses.
Usage: python -I strings.py <pe> [min-len] [grep-regex]"""
import re, sys
import pefile

path = sys.argv[1]
minlen = int(sys.argv[2]) if len(sys.argv) > 2 else 5
flt = re.compile(sys.argv[3], re.I) if len(sys.argv) > 3 else None
data = open(path, "rb").read()
pe = pefile.PE(data=data, fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
secs = [(base + s.VirtualAddress, s.PointerToRawData, s.SizeOfRawData, s.Name.rstrip(b"\0").decode())
        for s in pe.sections]

def va_of(off):
    for v, p, n, nm in secs:
        if p <= off < p + n:
            return "%#x" % (v + off - p)
    return "?"

pat_a = re.compile(rb"[\x20-\x7e]{%d,}" % minlen)
pat_w = re.compile(rb"(?:[\x20-\x7e]\x00){%d,}" % minlen)
out = []
for m in pat_a.finditer(data):
    s = m.group().decode("ascii", "replace")
    if flt and not flt.search(s):
        continue
    out.append((m.start(), va_of(m.start()), "A", s))
for m in pat_w.finditer(data):
    s = m.group().decode("utf-16le", "replace")
    if flt and not flt.search(s):
        continue
    out.append((m.start(), va_of(m.start()), "W", s))
out.sort()
for off, va, kind, s in out:
    print("%s %s %s" % (va, kind, s))
