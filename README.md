<div align="center">

<img src="app/assets/icon.png" width="112" alt="K521 Nexus RGB">

# K521 Nexus RGB

### Unofficial lighting control for the Redragon K521 RGB keyboard

The official software hides half of what this keyboard's firmware can do.
This app unlocks it — **Rainbow, static rainbow, Action key, Sweet Colors,
direction control** — after decompiling the official driver and verifying
every packet byte-by-byte on a real K521. No guesswork, no cloud, no installer.

[![Release](https://img.shields.io/github/v/release/lombalo/K521-Nexus-RGB?style=for-the-badge&logo=github&color=0d7fa0)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d7?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red?style=for-the-badge)](LICENSE)

</div>

---

## 📸 Screenshots

<p align="center">
  <img src="docs/screenshots/lighting.png" alt="Lighting page" width="880">
</p>

<p align="center">
  <img src="docs/screenshots/workshop.png" alt="Protocol Workshop" width="432">
  <img src="docs/screenshots/light-theme.png" alt="Light theme" width="432">
</p>

<p align="center">
  <img src="docs/screenshots/diagnostics.png" alt="Diagnostics" width="432">
  <img src="docs/screenshots/profiles.png" alt="Profiles" width="432">
</p>

## ⚡ What you get

| Feature | Official app | K521 Nexus RGB |
|---|:---:|:---:|
| Horse racing · Three color · Static · Breathing · Spectroscopy | ✅ | ✅ |
| **Rainbow** — the rainbow of the higher-end Redragon models | ❌ | ✅ |
| **Static rainbow** — four frozen palettes (measured: the speed byte picks the palette) | ❌ | ✅ |
| **Action key** — a key lights up when you press it | ❌ | ✅ |
| **Sweet Colors** — pick from the 8 pictures stored in the keyboard | ❌ | ✅ |
| **Pause** — freeze the current effect, brightness still adjustable | ❌ | ✅ |
| **Off** button — LEDs dark while the mode keeps running | slider only | ✅ |
| **Direction control** (left → right / right → left) | ❌ | ✅ |
| **Three color: choose the colour order** | 5 duplicate buttons | 3 real orders |
| Profiles — save / load / export / import | partial | ✅ |
| Protocol Workshop, diagnostics, full packet log | ❌ | ✅ |
| Glass UI — 4 dark + 2 light themes, instant switching | ❌ | ✅ |

> **What is impossible on this firmware** (measured, and not offered by the
> official app either): free RGB colours, per-key painting, live streamed
> effects, Ambilight, audio-reactive lighting. The keyboard picks every colour
> from its palette **index**, and its control channel is a single 8-byte HID
> report.

## 📥 Download & requirements

Grab the latest build from [**Releases**](https://github.com/lombalo/K521-Nexus-RGB/releases/latest):

- `K521_Nexus_RGB.exe` — the app (single file, runs anywhere)
- `K521_Probe.exe` — console diagnostic probe for the PC with the keyboard
- `K521-Nexus-RGB-vX.Y.Z-windows-x64.zip` — both in one archive

**Requirements**

- Windows 10 or 11
- Redragon K521 RGB in wired mode (`1A2C:473F`; the 2.4G dongle `1A2C:7FFF` is detected but untested)
- **The official Redragon software must be installed.** This app talks to the
  keyboard through the HID filter driver that the official software installs —
  without that driver the control collection does not exist.
- **Close the official software while using this app.** Both programs cannot
  hold the HID interface at the same time.

**Quick start:** plug in the keyboard → close the official app → run
`K521_Nexus_RGB.exe` → the sidebar shows **CONNECTED** → pick a mode on the
Lighting page. Every change sends exactly one `07 F7` report.

## 🧰 Build from source

```bat
git clone https://github.com/lombalo/K521-Nexus-RGB.git
cd K521-Nexus-RGB
BUILD_WINDOWS.bat
```

The script finds or installs Python, creates a virtual environment, installs
`hidapi` + `customtkinter` + PyInstaller, runs the offline self-test
(116 checks) and builds both EXEs into `dist\`.

Prefer to run from source? Double-click `RUN_WINDOWS.bat`.

## 🔬 The protocol (measured on a real K521, firmware 1.00)

Everything is one HID **feature report of 8 bytes, report id `0x07`**, on the
vendor collection `FF01:01` of interface `MI_01`. Every fact — with the function
address in `DeviceDriver.exe` it came from — lives in
[`docs/PROTOCOL_NOTES.json`](docs/PROTOCOL_NOTES.json).

| Packet | Meaning |
|---|---|
| `07 F0 AA 00 00 00 00 00` | handshake — enter software control |
| `07 F7 <mode-1> <colour> <dir> <speed-1> <bright-1> <sel>` | apply a light mode |
| `07 FD 00 00 00 00 00 00` | firmware version query → `07 vH vL …` |
| `07 FB 01 00 00 00 00 00` | macro slot table query → 4 answers of 7 bytes |

- **Modes:** 1 Horse racing · 3 Three color · 4 Static · 5 Breathing ·
  6 Spectroscopy · 7 Rainbow · 8 Action key · 9 Sweet Colors · 10 Off/Pause.
  Mode 2 duplicates Horse racing; numbers above 10 wrap around.
- **Brightness:** `0` off, `1` low, `2` mid, `3` high. Byte `4` is the Horse
  racing colour cycle at maximum — the keyboard's fifth mechanical level.
- **Speed:** `0` slowest … `3` fastest.
- **Direction:** works on Horse racing and Spectroscopy; ignored by Rainbow.
- **Colours** are palette indices per mode; the RGB bytes of a packet are
  ignored by the firmware.

> **Fun discovery:** a *static rainbow* is simply "Rainbow, then Off 500 ms
> later" — the firmware freezes the current frame and the LEDs stay lit. The
> speed byte of the Rainbow packet decides which slice of the wheel gets
> frozen, which gives the four measured palettes.

## 🩺 Diagnostics & probing

- **Workshop page** — one button per test: answer path, firmware version,
  macro table, brightness/speed/direction sweeps, palette sweeps,
  frozen-rainbow tests, and a raw packet field.
- **Diagnostics page** — deep HID scan, save HID info, guided probe,
  full packet log, and automatic connection recovery (feature → output →
  feature read → interrupt read on every collection).
- **Console probe** — `K521_Probe --auto` walks the same tests and writes
  `probe_report.txt`. The exhaustive discovery sweep `K521_Probe --full`
  sends ~19k packets covering every byte value of every parameter.

## 🗂 Project layout

```
run.py                      entry point (--mock / --selftest / --probe)
BUILD_WINDOWS.bat           one-click EXE builder
K521_Nexus_RGB.spec         GUI build       K521_Probe.spec  probe build
app/
  config.py                 device constants, modes, palettes
  core/protocol.py          packet builders and parsers (pure, unit-tested)
  core/device.py            HID transport (hidapi) + MockDevice
  core/profiles.py          JSON profiles (%APPDATA%\K521_NexusRGB\profiles)
  ui/main_window.py         Lighting / Workshop / Profiles / Diagnostics / About
tools/                      offline self-test + console probe
re/                         Ghidra-assisted analysis scripts for DeviceDriver.exe
docs/PROTOCOL_NOTES.json    every protocol fact and hardware measurement
profiles/                   sample lighting profiles
```

## 🧯 Troubleshooting

| Symptom | Fix |
|---|---|
| **Device: not found** | Install the official Redragon software once (its driver is required), then close it and press **Reconnect**. |
| **NOT RESPONDING** / `SetFeature rejected (0x1F)` | The official app is still running, or the keyboard needs a replug. The app retries, falls back to output reports, and runs automatic recovery across all HID collections. |
| A colour is not what you picked | Only palette colours exist per mode — run *Static colours by index* in the Workshop and send the packet log. |
| Build fails with a broken `hid` module | The PyPI package `hid` is a different, pure-Python package that breaks the EXE. This project uses **`hidapi`**; the builder removes `hid` automatically. |

## 🙏 Acknowledgements

Thanks to my friend **Erfan** — he tested the app on his own keyboard,
debugged it, sent the field reports, and the idea started with him.

## ⚖️ License & disclaimer

Released under the [**MIT + NO CLAUDE License (MITNC-1.0)**](LICENSE):
MIT-style freedom for everyone, except Anthropic, PBC and its AI pipelines —
no Claude training on this code.

This is an **unofficial community tool**. It is not affiliated with, endorsed
by, or connected to Redragon. Redragon and product names belong to their
respective owners, and the official software is **not** included in this
repository — only facts measured from it.
