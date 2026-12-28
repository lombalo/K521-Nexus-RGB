"""List PE exports matching a regex. Usage: python -I exports.py <pe> <regex>"""
import re, sys
import pefile
pe = pefile.PE(sys.argv[1], fast_load=True)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
rx = re.compile(sys.argv[2], re.I)
for e in pe.DIRECTORY_ENTRY_EXPORT.symbols:
    n = e.name.decode() if e.name else "#%d" % e.ordinal
    if rx.search(n):
        print("%08x  %s" % (pe.OPTIONAL_HEADER.ImageBase + e.address, n))
