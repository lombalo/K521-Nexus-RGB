"""Entry point of the console build (K521_Probe.exe).

Double-click it on the PC that has the keyboard: the probe asks after every
step what the keyboard shows and writes probe_report.txt into the folder the
EXE was started from.  Options when started from a terminal:

    K521_Probe --auto          no questions, 2 s pause per step
    K521_Probe --fast --auto   same steps, almost no waiting
    K521_Probe --out FILE      write the report somewhere else
"""
import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.protocol_probe import main                    # noqa: E402

if __name__ == "__main__":
    code = main(sys.argv[1:])
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("\nPress Enter to close this window...")
    except EOFError:
        pass
    sys.exit(code)
