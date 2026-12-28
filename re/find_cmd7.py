"""Find immediate constants that look like 8-byte HID packets with report id 0x07.
Scans .text for: C7 /0 [disp] imm32  and  66 C7 /0 [disp] imm16  where the first immediate byte is 0x07.
Usage: python -I find_cmd7.py <pe>"""
import sys, struct
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

pe = pefile.PE(sys.argv[1], fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
sec = [s for s in pe.sections if s.Name.startswith(b".text")][0]
va = base + sec.VirtualAddress
data = sec.get_data()
md = Cs(CS_ARCH_X86, CS_MODE_32)
seen = {}
for off in range(len(data) - 8):
    # dword: C7 45 disp8 imm32 | C7 85 disp32 imm32 | C7 00/01.. imm32
    if data[off] == 0xC7:
        modrm = data[off + 1]
        if (modrm & 0xC7) == 0x45:
            imm = off + 3
        elif (modrm & 0xC7) == 0x85:
            imm = off + 6
        elif (modrm & 0xC7) in (0x00, 0x01, 0x02, 0x03, 0x06, 0x07):
            imm = off + 2
        else:
            continue
        if imm + 4 <= len(data) and data[imm] == 0x07 and data[imm + 1] != 0 and data[imm+1] < 0x30 or (imm + 4 <= len(data) and data[imm] == 0x07 and 0xf0 <= data[imm+1]):
            b = data[imm:imm + 4]
            key = ("d", b)
            seen.setdefault(key, []).append(va + off)
    if data[off] == 0x66 and data[off + 1] == 0xC7:
        modrm = data[off + 2]
        if (modrm & 0xC7) == 0x45:
            imm = off + 4
        elif (modrm & 0xC7) == 0x85:
            imm = off + 7
        else:
            continue
        if imm + 2 <= len(data) and data[imm] == 0x07 and data[imm + 1] != 0:
            b = data[imm:imm + 2]
            key = ("w", b)
            seen.setdefault(key, []).append(va + off)
for (kind, b), addrs in sorted(seen.items()):
    print("%s  %-12s x%d  at %s" % (kind, b.hex(" "), len(addrs), " ".join("%08x" % a for a in addrs[:6])))
