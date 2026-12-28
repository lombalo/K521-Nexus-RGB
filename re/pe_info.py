"""Quick PE overview: sections, imports, image base. Usage: python -I pe_info.py <pe> [import-filter-regex]"""
import re, sys
import pefile

path = sys.argv[1]
flt = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None
pe = pefile.PE(path, fast_load=True)
pe.parse_data_directories(directories=[
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT'],
])
print("machine %#x  imagebase %#x  entry %#x  subsystem %d" % (
    pe.FILE_HEADER.Machine, pe.OPTIONAL_HEADER.ImageBase, pe.OPTIONAL_HEADER.AddressOfEntryPoint,
    pe.OPTIONAL_HEADER.Subsystem))
for s in pe.sections:
    print("  %-8s va=%#08x vsize=%#08x raw=%#08x rawptr=%#08x flags=%#x" % (
        s.Name.rstrip(b"\0").decode(), s.VirtualAddress, s.Misc_VirtualSize,
        s.SizeOfRawData, s.PointerToRawData, s.Characteristics))
print("imports:")
for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
    names = [imp.name.decode() if imp.name else "#%d" % imp.ordinal for imp in entry.imports]
    if flt and not flt.search(entry.dll.decode()):
        print("  %-22s (%d funcs)" % (entry.dll.decode(), len(names)))
        continue
    print("  %-22s (%d funcs)" % (entry.dll.decode(), len(names)))
    for imp, n in zip(entry.imports, names):
        print("      IAT@%#08x  %s" % (imp.address, n))
