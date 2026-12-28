"""Profile persistence: JSON files.

Schema (one lighting setting = mode + sliders + colour index):
    {"mode": 1, "brightness": 4, "speed": 3, "direction": 2, "palette": 0,
     "name": "..."}
direction: 2 = right to left, 1 = left to right.  Older files with the v1.1.0
keys "custom_rgb" / "use_custom_rgb" still load (those keys are ignored - the
firmware of the K521 only knows its palette colours).

Stored in a writable per-user directory:
  Windows:  %APPDATA%/K521_NexusRGB/profiles
  Others:   ~/.config/K521_NexusRGB/profiles
Falls back to the bundled `profiles/` folder.  On the first run the bundled
sample profiles are copied into the (still empty) user folder.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

from .. import config as C


def _bundled_dir() -> str:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, C.PROFILES_DIR_NAME)


def _seed_samples(target: str):
    """First run: copy the bundled sample profiles into the empty user folder."""
    try:
        src = _bundled_dir()
        if not os.path.isdir(src) or os.path.normpath(src) == os.path.normpath(target):
            return
        if any(f.endswith(".json") for f in os.listdir(target)):
            return
        for f in os.listdir(src):
            if f.endswith(".json"):
                shutil.copy2(os.path.join(src, f), os.path.join(target, f))
    except OSError:
        pass


def _writable_dir() -> str:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(base, "K521_NexusRGB", C.PROFILES_DIR_NAME)
    try:
        os.makedirs(path, exist_ok=True)
        # verify writability
        probe = os.path.join(path, ".wtest")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        _seed_samples(path)
        return path
    except OSError:
        pass
    local = _bundled_dir()
    os.makedirs(local, exist_ok=True)
    return local


PROFILES_DIR = _writable_dir()


def list_profiles():
    return sorted(f for f in os.listdir(PROFILES_DIR) if f.endswith(".json"))


def save_profile(name, data):
    data = dict(data)
    data["name"] = name
    data["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = os.path.join(PROFILES_DIR, f"{_safe(name)}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return path


def load_profile(name):
    path = os.path.join(PROFILES_DIR, f"{_safe(name)}.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def delete_profile(name):
    path = os.path.join(PROFILES_DIR, f"{_safe(name)}.json")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def export_profile(name, dest_path):
    data = load_profile(name)
    with open(dest_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return dest_path


def import_profile(src_path):
    with open(src_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    name = data.get("name") or os.path.splitext(os.path.basename(src_path))[0]
    return save_profile(name, data)


def _safe(name):
    return "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in name).strip() or "profile"
