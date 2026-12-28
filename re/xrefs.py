"""List direct CALL/JMP (E8/E9 rel32) references to target VAs inside the code section.
Usage: python -I xrefs.py <pe> <target-va-hex>[,<target-va-hex>...]"""
import sys, struct
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

path = sys.argv[1]
targets = set(int(t, 16) for t in sys.argv[2].split(","))
pe = pefile.PE(path, fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
sec = [s for s in pe.sections if s.Name.startswith(b".text")][0]
va = base + sec.VirtualAddress
data = sec.get_data()
md = Cs(CS_ARCH_X86, CS_MODE_32)
found = {}
# brute force: every position could be the start of an E8/E9 opcode
for i in range(len(data) - 5):
    if data[i] in (0xE8, 0xE9):
        rel = struct.unpack_from("<i", data, i + 1)[0]
        tgt = va + i + 5 + rel
        if tgt in targets:
            found.setdefault(tgt, []).append((va + i, data[i]))
for t in sorted(targets):
    print("== target %#x: %d xrefs" % (t, len(found.get(t, []))))
    for a, op in found.get(t, []):
        # sanity: disassemble a window before to see context
        print("   %08x  %s" % (a, "call" if op == 0xE8 else "jmp "))
