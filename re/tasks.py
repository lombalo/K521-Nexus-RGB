"""List task-posting sites in the Ghidra dump: show the constant assigned before FUN_004103e0/FUN_00410390.
Usage: python -I tasks.py <dump.c>"""
import re, sys
data = open(sys.argv[1], encoding="utf-8", errors="replace").read().split("\n")
cur = "?"
for i, line in enumerate(data):
    m = re.match(r"// ===== FUNCTION (\S+) @ ([0-9a-f]+)", line)
    if m:
        cur = "%s@%s" % (m.group(1), m.group(2))
        continue
    if "FUN_004103e0(" in line or "FUN_00410390(" in line:
        # look back up to 6 lines for an assignment of a constant to the pushed var
        var = re.search(r"FUN_004103[39]0\([^,]*,\s*[^,]*,\s*&(\w+)\)|FUN_00410390\([^,]*,&(\w+)\)", line)
        name = (var.group(1) or var.group(2)) if var else None
        val = "?"
        if name:
            for j in range(i - 1, max(0, i - 8), -1):
                mm = re.search(r"\b%s = (.+);" % re.escape(name), data[j])
                if mm:
                    val = mm.group(1)
                    break
        print("line %6d  %-22s  task=%-18s  %s" % (i + 1, cur, val, line.strip()[:110]))
