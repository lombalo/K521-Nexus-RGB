"""Map addresses to containing functions using a func_index.txt from func.py --list.
Usage: python -I whichfn.py <func_index.txt> <addr-hex>[,<addr-hex>...]"""
import sys
idx = []
for line in open(sys.argv[1]):
    p = line.split()
    if len(p) >= 3:
        idx.append((int(p[0], 16), int(p[1]), p[2]))
idx.sort()
for t in sys.argv[2].split(","):
    a = int(t, 16)
    hit = None
    for s, sz, n in idx:
        if s <= a < s + sz:
            hit = (s, sz, n)
    print("%08x -> %s" % (a, ("FUN@%08x %s size=%d (+0x%x)" % (hit[0], hit[2], hit[1], a - hit[0])) if hit else "none"))
