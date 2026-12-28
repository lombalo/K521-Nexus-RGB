"""Linear disassembly of a VA range of a PE with IAT symbol annotation.
Usage: python -I disasm.py <pe> <start-va-hex> <end-va-hex>"""
import sys
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
pe = pefile.PE(path, fast_load=True)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
base = pe.OPTIONAL_HEADER.ImageBase
iat = {}
for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
    for imp in entry.imports:
        iat[imp.address] = "%s!%s" % (entry.dll.decode().split(".")[0], imp.name.decode() if imp.name else "#%d" % imp.ordinal)
data = pe.get_memory_mapped_image()
md = Cs(CS_ARCH_X86, CS_MODE_32)
for i in md.disasm(data[start - base:end - base], start):
    note = ""
    for word in ("dword ptr [0x", "word ptr [0x", "byte ptr [0x"):
        if word in i.op_str:
            try:
                a = int(i.op_str.split(word)[1].split("]")[0], 16)
                if a in iat:
                    note = "   ; " + iat[a]
            except Exception:
                pass
    if i.mnemonic == "call" or i.mnemonic.startswith("j"):
        try:
            t = int(i.op_str, 16)
            if not (base + 0x1000 <= t < base + 0x141000):
                note += "   ; [data %#x]" % t
        except Exception:
            pass
    print("%08x  %-22s %s %s%s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str, note))
