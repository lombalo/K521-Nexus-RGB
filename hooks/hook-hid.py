"""PyInstaller hook: force the real HID backend into the bundle.

The app depends on the `hidapi` distribution, which provides the importable
module `hid`:
  - hidapi <= 0.15  -> a package folder  (hid/__init__.py + compiled ext)
  - hidapi >= 0.16  -> a bare compiled extension module (hid.*.pyd / .so)

Either way it is a compiled extension and PyInstaller bundles it as a binary
as soon as it appears in the module graph (the static `import hid` in
app/core/device.py). This hook is extra insurance: it also collects any
package data / extra binaries / metadata of the backend.

The PyPI distribution named `hid` (pure Python, needs an external hidapi.dll)
is NOT supported by this app and must not be installed - BUILD_WINDOWS.bat
removes it before building.
"""
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []

for name in ("hid", "hidapi"):
    try:
        d, b, h = collect_all(name)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        # `name` not installed under that importable name - skip silently.
        pass
