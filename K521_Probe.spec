# -*- mode: python ; coding: utf-8 -*-
"""K521 Nexus RGB - console probe build (PyInstaller 6).

    pyinstaller --noconfirm --clean K521_Probe.spec   ->  dist\K521_Probe.exe

A small console program for the PC that has the keyboard: it sends the
official control reports, asks after every step what the keyboard shows and
writes probe_report.txt.  No GUI code is bundled, so it stays small.
"""
import os

ROOT = os.path.dirname(os.path.abspath(SPEC))


a = Analysis(
    [os.path.join(ROOT, 'tools', 'probe_entry.py')],
    pathex=[ROOT],
    binaries=[],
    datas=[],
    hiddenimports=['hid'],
    hookspath=[os.path.join(ROOT, 'hooks')],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['customtkinter', 'numpy', 'mss', 'soundcard', 'pynput',
              'PIL', 'matplotlib', 'scipy'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='K521_Probe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(ROOT, 'app', 'assets', 'k521.ico')],
)
