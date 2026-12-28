#!/usr/bin/env python3
"""K521 Nexus RGB - entry point.

Usage:
  python run.py                 normal GUI (real hardware)
  python run.py --mock          GUI with MockDevice (offline, no hardware)
  python run.py --selftest      offline protocol self test, then exit
  python run.py --selftest --gui  ... including a GUI smoke test
  python run.py --probe         console probe on the PC that has the keyboard
                                (--auto / --fast / --out FILE / --mock)
"""
import os
import sys


def main():
    args = sys.argv[1:]

    if "--selftest" in args:
        from tools.selftest_offline import main as selftest_main
        sys.exit(0 if selftest_main(gui="--gui" in args) else 1)

    if "--probe" in args:
        from tools.protocol_probe import main as probe_main
        sys.exit(probe_main(args))

    mock = "--mock" in args

    # make sure package imports work when launched from anywhere
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    from app.ui.main_window import App
    app = App(mock=mock)
    app.mainloop()


if __name__ == "__main__":
    main()
