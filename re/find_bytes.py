"""Find byte patterns inside the code section and disassemble around each hit.
Usage: python -I find_bytes.py <pe> <hex-pattern, '..' = wildcard> [bytes-before] [bytes-after] [section]"""
import sys
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

path, pat = sys.argv[1], sys.argv[2].lower()
before = int(sys.argv[3]) if len(sys.argv) > 3 else 48
after = int(sys.argv[4]) if len(sys.argv) > 4 else 80
secname = sys.argv[5] if len(sys.argv) > 5 else ".text"
pe = pefile.PE(path, fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
sec = [s for s in pe.sections if s.Name.rstrip(b"\0").decode() == secname][0]
va = base + sec.VirtualAddress
data = sec.get_data()

toks = pat.split()
pat_b = bytes(0 if t in ("..", "?") else int(t, 16) for t in toks)
mask = bytes(0 if t in ("..", "?") else 0xFF for t in toks)
hits = []
n = len(toks)
for off in range(0, len(data) - n):
    if (data[off] & mask[0]) != pat_b[0]:
        continue
    if all((data[off + i] & mask[i]) == pat_b[i] for i in range(n)):
        hits.append(off)
print("hits: %d  -> %s" % (len(hits), " ".join("%#x" % (va + h) for h in hits[:40])))
md = Cs(CS_ARCH_X86, CS_MODE_32)
for off in hits[:60]:
    start = max(0, off - before)
    code = data[start: off + n + after]
    print("\n---- hit @ va=%#x ----" % (va + off))
    for i in md.disasm(code, va + start):
        mark = "   <==" if i.address <= va + off < i.address + i.size else ""
        print("  %08x  %-20s %s %s%s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str, mark))
