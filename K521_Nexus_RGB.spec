# -*- mode: python ; coding: utf-8 -*-
"""K521 Nexus RGB - GUI build (PyInstaller 6).

    pyinstaller --noconfirm --clean K521_Nexus_RGB.spec   ->  dist\K521_Nexus_RGB.exe

Single file, no console window.  Run it with --mock for the offline test mode.
The console probe is built from K521_Probe.spec.
"""
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.dirname(os.path.abspath(SPEC))

datas = [(os.path.join(ROOT, 'app', 'assets'), 'app/assets'),
         (os.path.join(ROOT, 'profiles'), 'profiles')]      # sample profiles
binaries = []
hiddenimports = ['hid']
for pkg in ('customtkinter', 'hid'):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h


a = Analysis(
    ['run.py'],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[os.path.join(ROOT, 'hooks')],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'mss', 'soundcard', 'pynput', 'scipy', 'matplotlib'],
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
    name='K521_Nexus_RGB',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(ROOT, 'app', 'assets', 'k521.ico')],
)
