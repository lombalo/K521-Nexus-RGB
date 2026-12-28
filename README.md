<div align="center">

<img src="docs/assets/banner.webp" width="100%" alt="K521 Nexus RGB — unlock hidden lighting modes">

# K521 Nexus RGB

**Unleash the lighting capabilities already inside your Redragon K521.**

An independent Windows lighting controller built from reverse-engineered HID behavior and verified on real hardware.

[![Latest release](https://img.shields.io/github/v/release/lombalo/K521-Nexus-RGB?style=flat-square&logo=github&color=7c3aed)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0284c7?style=flat-square&logo=windows&logoColor=white)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-2563eb?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MITNC--1.0-9333ea?style=flat-square)](LICENSE)

[![Download latest release](https://img.shields.io/badge/DOWNLOAD%20FOR%20WINDOWS-7c3aed?style=for-the-badge&logo=github&logoColor=white)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)

**English** · [فارسی](README_FA.md) · [Project website](https://lombalo.github.io/K521-Nexus-RGB/)

[Features](#features) · [Gallery](#gallery) · [Quick start](#quick-start) · [Under the hood](#under-the-hood)

</div>

---

## Features

Unlock modes and settings that the official application does not expose — without cloud services or a separate installer for Nexus itself.

<table>
<tr>
<td width="50%" valign="top">
<h3>🌈 Hidden lighting modes</h3>
Rainbow, four frozen rainbow palettes, Action key and eight Sweet Colors layouts stored in the firmware.
</td>
<td width="50%" valign="top">
<h3>🎛️ Precise controls</h3>
Brightness, speed, direction on supported modes, three-color order, Pause and Off.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<h3>🎨 Personalize your workspace</h3>
Six themes — four dark and two light — Nexus artwork behind the lighting controls, plus lighting profiles you can save, load, import and export.
</td>
<td width="50%" valign="top">
<h3>🔬 Protocol workshop</h3>
Raw HID packets, hardware diagnostics, guided probe, full packet logs and automatic connection recovery.
</td>
</tr>
</table>

<details>
<summary><b>Compare with the official Redragon software</b></summary>

| Feature | Official app | Nexus |
|---|:---:|:---:|
| Horse racing, Three color, Static, Breathing, Spectroscopy | ✅ | ✅ |
| Rainbow & static rainbow (four palettes) | — | ✅ |
| Action key & Sweet Colors | — | ✅ |
| Pause | — | ✅ |
| Dedicated Off button | Slider only | ✅ |
| Direction control (supported modes) | — | ✅ |
| Three-color order | 5 duplicate buttons | 3 real orders |
| Lighting profiles | Partial | ✅ |
| Protocol Workshop & diagnostics | — | ✅ |
| Themes | — | 6 themes |

</details>

> [!NOTE]
> No free RGB colors, per-key painting, live-streamed effects, Ambilight or audio-reactive lighting: these are hardware/firmware limitations confirmed on the K521. Nexus controls the firmware's own palette indices via an 8-byte HID feature report.

## Gallery

<div align="center">
<img src="docs/screenshots/lighting.png" width="100%" alt="K521 Nexus RGB — Lighting page">
<p><b>Lighting</b> · Your keyboard, effects and controls in one place.</p>
<p>Version 1.12.0 blends the character into the lighting controls and opens in a compact 1020 × 680 window on larger screens. About checks for updates automatically. You choose when to download and install an update; the EXE is verified against the SHA-256 digest published by GitHub before replacement. The screenshots below show the earlier UI layout.</p>
</div>

<table>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/workshop.png" width="100%" alt="Protocol Workshop"><br><b>Protocol Workshop</b></td>
<td width="50%" align="center"><img src="docs/screenshots/light-theme.png" width="100%" alt="Light theme"><br><b>Light theme</b></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/diagnostics.png" width="100%" alt="Diagnostics"><br><b>Diagnostics</b></td>
<td align="center"><img src="docs/screenshots/profiles.png" width="100%" alt="Profiles"><br><b>Profiles</b></td>
</tr>
</table>

## Quick start

1. **Install the official Redragon software once.** Its HID filter driver is required.
2. Plug in your K521 in **wired mode**, then completely close the official software.
3. Download and run `K521_Nexus_RGB.exe` from the [latest release](https://github.com/lombalo/K521-Nexus-RGB/releases/latest).
4. Wait for **CONNECTED** and choose a lighting mode.

| Release asset | Purpose |
|---|---|
| `K521_Nexus_RGB.exe` | Portable lighting controller |
| `K521_Probe.exe` | Console diagnostic and hardware probe |
| `K521-Nexus-RGB-vX.Y.Z-windows-x64.zip` | Both executables |

**Compatibility:** Windows 10 / 11 · Redragon K521 RGB (wired, `1A2C:473F`). The 2.4G dongle (`1A2C:7FFF`) is detected but has not been tested.

> [!IMPORTANT]
> The official app must be installed for its driver, but closed while Nexus is in use. The two applications cannot hold the same HID interface simultaneously.

## Under the hood

Every protocol fact was derived from the official driver and checked byte-by-byte on an actual K521. The full evidence, function addresses and hardware measurements are in [Protocol Notes](docs/PROTOCOL_NOTES.json).

<details>
<summary><b>Build from source, HID protocol, diagnostics & project layout</b></summary>

### Build from source

```bat
git clone https://github.com/lombalo/K521-Nexus-RGB.git
cd K521-Nexus-RGB
BUILD_WINDOWS.bat
```

The script finds or installs Python, creates a virtual environment, installs
`hidapi` + `customtkinter` + PyInstaller, runs the offline self-test
(116 checks) and builds both EXEs into `dist\`.

Prefer to run from source? Double-click `RUN_WINDOWS.bat`.

### HID protocol · firmware 1.00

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

### Diagnostics & probing

- **Workshop page** — one button per test: answer path, firmware version,
  macro table, brightness/speed/direction sweeps, palette sweeps,
  frozen-rainbow tests, and a raw packet field.
- **Diagnostics page** — deep HID scan, save HID info, guided probe,
  full packet log, and automatic connection recovery (feature → output →
  feature read → interrupt read on every collection).
- **Console probe** — `K521_Probe --auto` walks the same tests and writes
  `probe_report.txt`. The exhaustive discovery sweep `K521_Probe --full`
  sends ~19k packets covering every byte value of every parameter.

### Project layout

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

</details>

## Troubleshooting

| Symptom | Fix |
|---|---|
| **Device: not found** | Install the official Redragon software once (its driver is required), then close it and press **Reconnect**. |
| **NOT RESPONDING** / `SetFeature rejected (0x1F)` | The official app is still running, or the keyboard needs a replug. The app retries, falls back to output reports, and runs automatic recovery across all HID collections. |
| A colour is not what you picked | Only palette colours exist per mode — run *Static colours by index* in the Workshop and send the packet log. |
| Build fails with a broken `hid` module | The PyPI package `hid` is a different, pure-Python package that breaks the EXE. This project uses **`hidapi`**; the builder removes `hid` automatically. |

---

## Credits & license

Special thanks to **Erfan** for the original idea, testing on his own keyboard, debugging and field reports.

Released under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE): MIT-style freedom with the exclusions specified in the license.

This is an unofficial community tool and is not affiliated with or endorsed by Redragon. The official software is not distributed with this project; only protocol facts measured from it are included.

<div align="center">

[↑ Back to top](#k521-nexus-rgb) · [فارسی](README_FA.md) · [Report an issue](https://github.com/lombalo/K521-Nexus-RGB/issues)

</div>
