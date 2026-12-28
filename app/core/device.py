"""HID device layer for the Redragon K521.

`K521Device`  - real hardware through hidapi (Windows/macOS/Linux).
`MockDevice`  - in-memory device for offline development / self-tests. It
                records every packet so tests can verify the protocol output
                WITHOUT any hardware attached.

How the official software talks to the keyboard (DeviceDriver.exe):
  * FUN_0043e840 enumerates the HID interfaces and keeps ONLY the collection
    with usage page 0xFF01 / usage 0x01 whose path contains the configured
    interface (config.xml: VID_1A2C&PID_473F&MI_01).  Every other collection
    is closed again.  The handle is opened read/write.
  * Control packets are 8-byte FEATURE reports (report id 0x07) written with
    HidD_SetFeature  (FUN_0043e410, 16 ms pause before every packet).
  * Answers are read with IOCTL_HID_GET_FEATURE (0xB0192, FUN_0043fcb0:
    DeviceIoControl(handle, 0xB0192, buf, 8, buf, 8) with buf[0] = 0x07) -
    the same call as hidapi's get_feature_report(report_id=7, 8).
    The real K521 collection has no input report at all (its descriptor
    declares only a 7-byte output and a 7-byte feature report), so
    GET_INPUT_REPORT and an interrupt read are just fallbacks.
  * The 65-byte output reports (00 88.., 00 8B.., 00 F1..) are family-A
    commands; on the K521 collection they are rejected by the HID stack.
    v1.0.x sent them anyway and logged "write failed (res=-1)".
"""
from __future__ import annotations

import sys
import threading
import time
from collections import deque

from . import protocol as P
from . import hiddesc
from .. import config as C

# Buffer lengths tried for the answer read.  The official code always asks
# for 8 bytes; the larger sizes are only fallbacks (v1.0.x needed them for
# SetFeature on some units).
INPUT_REPORT_LENGTHS = (8, 16, 33, 64)

# read paths in the order they are tried; the first is the official one
ANSWER_PATHS = ("feature", "input", "read")
PATH_LABEL = {"feature": "FEAT<-", "input": "IN<-", "read": "IN<-"}
PATH_TEXT = {"feature": "feature report (IOCTL_HID_GET_FEATURE, official path)",
             "input": "input report (IOCTL_HID_GET_INPUT_REPORT, fallback)",
             "read": "interrupt read (fallback)",
             "": "no answer read yet"}


class DeviceError(Exception):
    pass


# ----------------------------------------------------------------- backend
def _import_hid():
    """Import the real HID backend - the `hid` module of the `hidapi` wheel.

    NOTE: the PyPI distribution named `hid` is a DIFFERENT pure-Python
    package; the project must use `hidapi` (see BUILD_WINDOWS.bat).
    Returns (module, None) on success or (None, exception) - never raises.
    """
    try:
        import hid
        return hid, None
    except Exception as e:                                  # pragma: no cover
        return None, e


def _hid_backend_error(err) -> str:
    detail = f"{type(err).__name__}: {err}"
    if getattr(sys, "frozen", False):
        return ("HID backend (hidapi) is missing from this build. Rebuild "
                "with BUILD_WINDOWS.bat - detail: " + detail)
    return ("The 'hidapi' package is missing. Install it with: "
            "pip install hidapi   (never 'pip install hid' - that is a "
            "different, DLL-less package) - detail: " + detail)


def backend_info() -> dict:
    """HID backend status for the Diagnostics page."""
    hid, err = _import_hid()
    if hid is None:
        return {"ok": False, "name": "hidapi", "version": "", "error": str(err)}
    ver = getattr(hid, "__version__", "")
    if isinstance(ver, (tuple, list)):
        ver = ".".join(str(x) for x in ver)
    return {"ok": True, "name": "hidapi", "version": str(ver), "error": ""}


def _path_str(path) -> str:
    return path.decode(errors="ignore") if isinstance(path, bytes) else str(path or "")


# the harmless default light packet (mode 1), used to test a route
CONTROL_PROBE = [C.REPORT_ID, 0xF7, 0x00, 0x00, 0x00, 0x02, 0x03, 0x00]


def diagnose_keyboard(pid_list=(C.PID_WIRED, C.PID_WIRELESS)) -> list:
    """Try every HID collection of the keyboard and every route (feature
    report, output report, feature read, interrupt read) and return one log
    line per attempt.

    Used when the control reports are refused (Windows error 0x1F: "a device
    attached to the system is not functioning") - it tells whether the whole
    keyboard is refusing USB commands or only the control collection.
    """
    hid, err = _import_hid()
    if hid is None:
        raise DeviceError(_hid_backend_error(err))
    lines = []
    for pid in pid_list:
        try:
            infos = list(hid.enumerate(C.VID, pid))
        except Exception as e:
            lines.append(f"{C.VID:04X}:{pid:04X}: enumerate failed - "
                         f"{type(e).__name__}: {e}")
            continue
        if not infos:
            lines.append(f"{C.VID:04X}:{pid:04X}: not present")
            continue
        seen = set()
        for info in infos:
            path_s = _path_str(info.get("path"))
            if not path_s or path_s in seen:
                continue
            seen.add(path_s)
            row = (f"{C.VID:04X}:{pid:04X} iface {info.get('interface_number')} "
                   f"usage {(info.get('usage_page') or 0):04X}:"
                   f"{(info.get('usage') or 0):02X}")
            try:
                h = hid.device()
                h.open_path(path_s.encode())
                h.set_nonblocking(False)
            except Exception as e:
                lines.append(f"{row}: open failed - {type(e).__name__}: {e}")
                continue
            for name, fn in (("feature", lambda: h.send_feature_report(CONTROL_PROBE)),
                             ("output", lambda: h.write(CONTROL_PROBE)),
                             ("feature read", lambda: h.get_feature_report(C.REPORT_ID, 8)),
                             ("interrupt read", lambda: h.read(8, timeout_ms=50))):
                try:
                    res = fn()
                    ok = res is not None and res != -1 and res != b""
                    lines.append(f"{row} {name}: "
                                 + ("accepted" if ok
                                    else f"refused - {h.error() or 'no answer'}"))
                except Exception as e:
                    lines.append(f"{row} {name}: refused - {type(e).__name__}: {e}")
            try:
                h.close()
            except Exception:
                pass
    return lines


class K521Device:
    """Real hardware transport."""

    def __init__(self):
        self.handle = None
        self.path = None
        self.usage_page = None
        self.usage = None
        self.vid = self.pid = 0
        self.lock = threading.RLock()
        self.connected = False
        self._candidates = []          # [(path_s, iface, usage_page, usage)]
        self.iface_note = ""
        self.log_fn = None             # callable(direction, hex, note) or None
        self.firmware_version = None   # int from 07 FD (None = not queried)
        self.answer_path = ""          # read path of the last answer (see ANSWER_PATHS)
        self._last_err = ""            # last error text of the HID backend
        self.output_fallbacks = 0      # control reports that had to go as output reports

    # ------------------------------------------------------------- logging
    def _log(self, direction: str, data, note: str = ""):
        if self.log_fn is None or data is None:
            return
        try:
            hx = bytes(bytearray(data)).hex(" ")
            self.log_fn(direction, hx, note)
        except Exception:
            pass

    def _os_error(self) -> str:
        """Last error text of the HID backend (explains a rejected packet)."""
        try:
            with self.lock:
                err = self.handle.error() if self.handle else None
            return str(err) if err else "no error text from the HID backend"
        except Exception as e:
            return f"{type(e).__name__}: {e}"

    # ----------------------------------------------------------- enumerate
    @staticmethod
    def _rank(iface, upage, usage, path_s: str):
        """0 = exactly what the official driver opens, 4 = last resort."""
        on_mi = C.HID_INTERFACE_SUFFIX in path_s.lower()
        upage = upage or 0
        official = upage == C.CONTROL_USAGE_PAGE and (usage or 0) == C.CONTROL_USAGE
        vendor = C.VENDOR_USAGE_PAGE_MIN <= upage <= 0xFFFF
        if official:
            group = 0 if on_mi else 1
        elif vendor:
            group = 2 if on_mi else 3
        else:
            group = 4
        return (group, 0 if isinstance(iface, int) else 1,
                iface if isinstance(iface, int) else 99)

    @staticmethod
    def find(vid: int = None, pid: int = None, wireless: bool = False):
        """Return a K521Device if the keyboard is present, else None.

        Candidates are every HID collection of the keyboard; the official
        control collection (FF01:01 on MI_01) is tried first.
        """
        hid, err = _import_hid()
        if hid is None:                                     # pragma: no cover
            raise DeviceError(_hid_backend_error(err)) from err

        vid = vid or C.VID
        wanted_pid = pid or (C.PID_WIRELESS if wireless else C.PID_WIRED)
        infos = list(hid.enumerate(vid, wanted_pid))
        used_pid = wanted_pid
        if not infos and pid is None and not wireless:
            # some firmware revisions enumerate with a different PID
            groups: dict = {}
            for info in hid.enumerate(vid, 0):
                p = info.get("product_id") or 0
                if p in (C.PID_WIRED, C.PID_WIRELESS):
                    continue
                groups.setdefault(p, []).append(info)
            if groups:
                used_pid = max(groups, key=lambda p: len(groups[p]))
                infos = groups[used_pid]

        cands = []
        for info in infos:
            path_s = _path_str(info.get("path"))
            if not path_s:
                continue
            iface = info.get("interface_number")
            upage = info.get("usage_page") or 0
            usage = info.get("usage") or 0
            if upage < C.VENDOR_USAGE_PAGE_MIN:
                continue                    # keyboard / consumer / system TLCs
            cands.append((K521Device._rank(iface, upage, usage, path_s),
                          path_s, iface, upage, usage))
        cands.sort(key=lambda t: t[0])
        if not cands:
            return None

        dev = K521Device()
        dev.vid, dev.pid = vid, used_pid
        dev._candidates = [(c[1], c[2], c[3], c[4]) for c in cands]
        return dev

    @staticmethod
    def scan_devices():
        """Passive deep scan: every HID interface of the vendor. Sends nothing."""
        hid, err = _import_hid()
        if hid is None:                                     # pragma: no cover
            raise DeviceError(_hid_backend_error(err)) from err
        found, seen = [], set()
        for info in hid.enumerate(C.VID, 0):
            path_s = _path_str(info.get("path"))
            if not path_s or path_s in seen:
                continue
            seen.add(path_s)
            upage = info.get("usage_page") or 0
            found.append({
                "vid": f"{(info.get('vendor_id') or 0):04X}",
                "pid": f"{(info.get('product_id') or 0):04X}",
                "iface": info.get("interface_number"),
                "usage_page": upage,
                "usage": info.get("usage") or 0,
                "product": str(info.get("product") or "")[:40],
                "lighting": C.HID_INTERFACE_SUFFIX in path_s.lower(),
                "vendor": upage >= C.VENDOR_USAGE_PAGE_MIN,
                "path": path_s,
            })
        return found

    def candidates(self):
        return list(self._candidates)

    # ---------------------------------------------------------------- open
    def _open_handle(self, path_s: str):
        hid, err = _import_hid()
        if hid is None:                                     # pragma: no cover
            raise DeviceError(_hid_backend_error(err)) from err
        h = hid.device()
        h.open_path(path_s.encode())
        h.set_nonblocking(False)
        return h

    def open(self) -> bool:
        """Open the first candidate that accepts a read/write handle."""
        if self.handle:
            return True
        last_err = None
        for idx, (path_s, iface, upage, usage) in enumerate(self._candidates):
            try:
                handle = self._open_handle(path_s)
            except Exception as e:
                last_err = e
                continue
            self.handle = handle
            self._cand_idx = idx
            self.path = path_s
            self.usage_page, self.usage = upage, usage
            self.iface_note = (f"iface {iface}" if isinstance(iface, int)
                               else "iface ?")
            if C.HID_INTERFACE_SUFFIX in path_s.lower():
                self.iface_note += " (mi_01)"
            self.connected = True
            return True
        raise DeviceError(f"could not open any of {len(self._candidates)} HID "
                          f"collection(s): {last_err}")

    def close(self):
        with self.lock:
            if self.handle:
                try:
                    self.handle.close()
                except Exception:
                    pass
            self.handle = None
        self.connected = False

    def describe_open(self) -> str:
        up = f" usage {self.usage_page:04X}:{(self.usage or 0):02X}" \
            if self.usage_page else ""
        return f"{self.iface_note or 'iface ?'}{up}, feature reports 8 B"

    # ------------------------------------------------------------- raw HID
    FEATURE_DELAY = 0.016            # official: Sleep(16) before every packet
    HANDSHAKE_TRIES = 4             # handshake attempts when the keyboard refuses

    def _backend_error(self) -> str:
        return self._os_error()

    def _set_feature_report(self, packet: bytes) -> bool:
        """HidD_SetFeature(handle, packet, 8) - the official command path."""
        try:
            res = self.handle.send_feature_report(list(packet))
        except Exception as e:
            self._last_err = f"{type(e).__name__}: {e}"
            return False
        if res is None or res < 0:
            self._last_err = self._backend_error()
            return False
        return True

    def _write_output_report(self, packet: bytes) -> bool:
        """The same 8 bytes as an OUTPUT report (the collection declares one
        with the same report id) - the fallback when Windows or the keyboard
        rejects the feature report (error 0x1F seen on a real K521)."""
        try:
            res = self.handle.write(list(packet))
        except Exception as e:
            self._last_err = f"{type(e).__name__}: {e}"
            return False
        if res is None or res < 0:
            self._last_err = self._backend_error()
            return False
        return True

    def _send_control(self, packet: bytes) -> str:
        """Send one control report; returns the path that took it."""
        if self._set_feature_report(packet):
            return "feature"
        err = self._last_err
        if self._write_output_report(packet):
            self.output_fallbacks += 1
            return "output:" + err
        raise DeviceError(f"SetFeature rejected ({err}); output report rejected "
                          f"({self._last_err})")

    def send_feature(self, packet: bytes):
        """Send an 8-byte control report (07 ...): HidD_SetFeature first as the
        official software does, then - only when that is rejected - the same
        bytes as an output report."""
        packet = bytes(packet)
        if len(packet) != C.CONTROL_REPORT_SIZE:
            raise DeviceError(f"control packets are {C.CONTROL_REPORT_SIZE} "
                              f"bytes, got {len(packet)}")
        if not self.handle:
            raise DeviceError("Device not open")
        with self.lock:
            time.sleep(self.FEATURE_DELAY)
            try:
                path = self._send_control(packet)
            except DeviceError as e:
                self._log("FEAT->", packet, f"REJECTED by Windows/device - {e}")
                raise
        if path == "feature":
            self._log("FEAT->", packet, "")
        else:
            self._log("FEAT->", packet, "sent as OUTPUT report - SetFeature was "
                                        f"rejected ({path[7:]})")
        return len(packet)

    # ------------------------------------------------------------- answers
    def _read_feature(self, length: int) -> bytes:
        """IOCTL_HID_GET_FEATURE for report id 0x07 - the official read
        (FUN_0043fcb0 hands DeviceIoControl exactly 8 bytes)."""
        last = None
        for n in [length] + [n for n in INPUT_REPORT_LENGTHS if n != length]:
            try:
                data = self.handle.get_feature_report(C.REPORT_ID, n)
            except Exception as e:
                last = e
                continue
            if data:
                return bytes(bytearray(data))
        raise DeviceError(f"GET_FEATURE failed: {last or 'empty answer'}")

    def _read_input(self, length: int) -> bytes:
        """Fallback: IOCTL_HID_GET_INPUT_REPORT for report id 0x07."""
        last = None
        for n in [length] + [n for n in INPUT_REPORT_LENGTHS if n != length]:
            try:
                data = self.handle.get_input_report(C.REPORT_ID, n)
            except Exception as e:
                last = e
                continue
            if data:
                return bytes(bytearray(data))
        raise DeviceError(f"GET_INPUT_REPORT failed: {last or 'empty answer'}")

    def _read_read(self, length: int) -> bytes:
        """Fallback: next interrupt report (input pipe), 32 ms timeout."""
        data = self.handle.read(max(C.CONTROL_REPORT_SIZE, length), timeout_ms=32)
        return bytes(bytearray(data)) if data else b""

    def read_answer(self, length: int = C.CONTROL_REPORT_SIZE, request=None,
                    paths=None) -> bytes:
        """Read one answer of the open collection.

        The first path is the official one (GET_FEATURE, 8 bytes).  A path is
        skipped when it fails or only echoes the packet we just sent, so a
        unit that answers on the interrupt pipe still works.  The path that
        delivered the answer is logged and kept in `answer_path`.
        `paths` restricts the read to the given paths (Workshop tests).
        """
        if not self.handle:
            raise DeviceError("Device not open")
        paths = tuple(paths) if paths else ANSWER_PATHS
        last = None
        with self.lock:
            for path in paths:
                try:
                    data = getattr(self, "_read_" + path)(length)
                except Exception as e:
                    last = e
                    continue
                if not data:
                    continue
                data = bytes(bytearray(data))
                echo = request is not None and data[:8] == bytes(request)[:8]
                if echo and path != paths[-1]:
                    self._log(PATH_LABEL[path], data,
                              f"{path} - echoes the request, next read path")
                    continue
                self.answer_path = path
                self._log(PATH_LABEL[path], data, f"{path} answer"
                          + (" - echoes the request" if echo else ""))
                return data
        raise DeviceError(f"no answer from the keyboard "
                          f"({last or 'all read paths returned nothing'})")

    def probe_answer_paths(self) -> list:
        """Workshop: which read path delivers real answers on this unit?

        Sends the harmless 07 FD version query once per path and reads the
        answer through that path only.
        """
        out = []
        for path in ANSWER_PATHS:
            pkt = P.feat_version_query()
            self.send_feature(pkt)
            time.sleep(0.016)
            row = {"path": path}
            try:
                data = self.read_answer(C.CONTROL_REPORT_SIZE, request=pkt,
                                        paths=(path,))
                row["data"] = data
                row["echo"] = data[:8] == pkt
                row["version"] = P.parse_version(data)
            except DeviceError as e:
                row["error"] = str(e)
            out.append(row)
            time.sleep(0.1)
        return out

    def test_output_report(self) -> dict:
        """Diagnostic only: can this collection take a 65-byte output report?

        Family-A keyboards get their per-key frames this way.  On the K521 the
        HID stack rejects the write; the error text tells why.
        """
        if not self.handle:
            raise DeviceError("Device not open")
        packet = bytes([0x00, 0x8B, 0x00, 0x00, 0x00]) + bytes(60)
        with self.lock:
            try:
                res = self.handle.write(packet)
            except Exception as e:
                res = -1
                err = f"{type(e).__name__}: {e}"
            else:
                err = self._os_error() if (res is None or res < 0) else ""
        ok = res is not None and res >= 0
        self._log("OUT->", packet, "65-byte output report accepted"
                  if ok else f"65-byte output report REJECTED - {err}")
        return {"ok": ok, "result": res, "error": err}

    # ------------------------------------------------------ second channel
    def describe_vendor_collections(self) -> list:
        """Passive: every vendor collection of the keyboard with the report
        buffer sizes Windows reports for it (hiddesc.lengths).

        Each collection is opened for a moment to read its report descriptor
        (the open control collection is reused); nothing is sent.  A
        collection whose descriptor cannot be read keeps lengths = None.
        """
        rows = []
        for path_s, iface, upage, usage in self._candidates:
            row = {"path": path_s, "iface": iface, "usage_page": upage,
                   "usage": usage, "control": path_s == self.path,
                   "descriptor": b"", "lengths": None, "error": ""}
            handle, close_it = None, False
            try:
                if row["control"] and self.handle:
                    handle = self.handle
                else:
                    handle = self._open_handle(path_s)
                    close_it = True
                data = handle.get_report_descriptor()
                if not data:
                    raise DeviceError("no report descriptor returned by the HID backend")
                row["descriptor"] = bytes(bytearray(data))
                row["lengths"] = hiddesc.lengths(row["descriptor"])
            except Exception as e:
                row["error"] = f"{type(e).__name__}: {e}"
            finally:
                if close_it and handle is not None:
                    try:
                        handle.close()
                    except Exception:
                        pass
            rows.append(row)
        return rows

    def report_descriptor(self) -> bytes:
        """Raw HID report descriptor of the open collection (may be unsupported)."""
        if not self.handle:
            raise DeviceError("Device not open")
        with self.lock:
            data = self.handle.get_report_descriptor()
        out = bytes(bytearray(data))
        self._log("DESC<-", out, f"report descriptor ({len(out)} B)")
        return out

    # ------------------------------------------------------------ protocol
    def handshake(self, retries: int = None) -> str:
        """Enter software control: 07 F0 AA, then 100 ms (FUN_0040ecb0).

        A keyboard can refuse the first packets right after the handle is
        opened, so the handshake is repeated (0.3 s apart) before giving up.
        """
        tries = self.HANDSHAKE_TRIES if retries is None else retries
        for attempt in range(1, max(1, tries) + 1):
            try:
                self.send_feature(P.feat_enter_software())
                break
            except DeviceError:
                if attempt >= tries:
                    raise
                self._log("INFO  ", b"", f"handshake attempt {attempt} refused, retrying")
                time.sleep(0.3)
        time.sleep(0.1)
        return "wired"

    def apply_mode(self, mode: int, palette: int = 0, direction: int = 0,
                   speed: int = C.DEFAULT_SPEED,
                   brightness: int = C.DEFAULT_BRIGHTNESS,
                   rgb=None, color_sel: int = 0) -> bytes:
        """Switch the keyboard to `mode` with the given parameters (07 F7)."""
        pkt = P.feat_apply_mode(mode, palette, direction, speed, brightness,
                                rgb, color_sel)
        self.send_feature(pkt)
        time.sleep(0.1)                              # official: Sleep(100)
        return pkt

    def query_version(self) -> dict:
        """Firmware version via 07 FD (FUN_0043e6f0).

        SetFeature(07 FD), Sleep(16), GET_FEATURE(8); if the answer does not
        start with 0x07 the read is repeated once after another 16 ms.
        """
        pkt = P.feat_version_query()
        self.send_feature(pkt)
        raw = []
        version = -1
        for _attempt in (1, 2):
            time.sleep(0.016)
            try:
                resp = self.read_answer(C.CONTROL_REPORT_SIZE, request=pkt)
            except DeviceError:
                resp = b""
            raw.append(resp)
            if len(resp) >= 3 and resp[0] == C.REPORT_ID:
                version = P.parse_version(resp)
                break
        if version >= 0:
            self.firmware_version = version
        return {"version": version, "raw": raw}

    def query_slots(self) -> dict:
        """Macro slot table via 07 FB 01 (FUN_0043e530): 4 GET_FEATURE reads."""
        pkt = P.feat_slot_query()
        self.send_feature(pkt)
        raw = []
        for _ in range(4):
            time.sleep(0.016)
            try:
                raw.append(self.read_answer(C.CONTROL_REPORT_SIZE, request=pkt))
            except DeviceError:
                raw.append(b"")
        return {"slots": P.parse_slots(raw), "raw": raw}

    def raw_feature(self, payload7) -> bytes:
        """Workshop: send any 7 payload bytes as a control report."""
        pkt = P.feat_raw(payload7)
        self.send_feature(pkt)
        return pkt


class _MockHandle:
    """hidapi-like handle of the mock: records what the app sends."""

    def __init__(self, device):
        self.device = device

    def send_feature_report(self, data):
        dev = self.device
        if dev.refuse_set_feature:
            dev._mock_err = dev.REFUSED
            return -1
        dev.log.append(("FEAT", bytes(bytearray(data))))
        dev.feature_count += 1
        return len(data)

    def write(self, data):
        dev = self.device
        packet = bytes(bytearray(data))
        if len(packet) != C.CONTROL_REPORT_SIZE or dev.refuse_output:
            dev._mock_err = "WriteFile: (0x00000057) The parameter is incorrect."
            return -1
        dev.log.append(("OUT", packet))
        return len(packet)

    def error(self):
        return self.device._mock_err

    def close(self):
        pass


class MockDevice(K521Device):
    """Offline stand-in: no hardware, records all traffic for verification."""

    FEATURE_DELAY = 0                      # no real pauses in the offline stand-in
    HANDSHAKE_TRIES = 2
    # what Windows reported on a real K521 once (error 0x1F): the keyboard
    # refused every feature report right after the handle was opened
    REFUSED = ("HidD_SetFeature: (0x0000001F) A device attached to the system "
               "is not functioning.")

    # The second vendor collection of a real K521 (measured 2026-12-26):
    # Usage Page (FF00), Usage (01), one 1-byte INPUT report and nothing else
    # -> buffers in 2 B / out 0 B / feature 0 B
    SECOND_DESCRIPTOR = bytes([
        0x06, 0x00, 0xFF,
        0x09, 0x01,
        0xA1, 0x01,
        0x15, 0x00, 0x26, 0xFF, 0x00,
        0x75, 0x08, 0x95, 0x01,
        0x81, 0x02,
        0xC0])

    def __init__(self):
        super().__init__()
        self.log = deque(maxlen=20000)
        self.feature_count = 0
        self.writes = []              # 65-byte output report attempts
        self.reject_feature_read = False   # make GET_FEATURE fail (fallback test)
        self.refuse_set_feature = False    # keyboard refuses feature reports
        self.refuse_output = False         # ... and output reports as well
        self._mock_err = ""

    def _backend_error(self) -> str:
        return self._mock_err or "mock: no error text"

    @staticmethod
    def find(vid=None, pid=None, wireless=False):
        dev = MockDevice()
        dev.vid, dev.pid = C.VID, C.PID_WIRED
        dev.path = "mock"
        dev.usage_page, dev.usage = C.CONTROL_USAGE_PAGE, C.CONTROL_USAGE
        dev._candidates = [("mock", 1, C.CONTROL_USAGE_PAGE, C.CONTROL_USAGE),
                           ("mock-second", 1, 0xFF00, 0x01)]
        dev.iface_note = "iface 1 (mi_01)"
        return dev

    def open(self):
        self.handle = _MockHandle(self)
        self.connected = True
        return True

    def close(self):
        self.handle = None
        self.connected = False

    @staticmethod
    def _is_control(kind, packet) -> bool:
        return kind == "FEAT" or (kind == "OUT"
                                  and len(packet) == C.CONTROL_REPORT_SIZE)

    def _answer(self) -> bytes:
        """Canned answer to the last command (0xFD version, 0xFB slot table)."""
        cmd = 0
        answers = 0
        for kind, data in reversed(self.log):
            if self._is_control(kind, data):
                cmd = data[1]
                break
            answers += 1
        if cmd == 0xFD:                       # version 1.04
            return bytes([0x07, 0x01, 0x04, 0, 0, 0, 0, 0])
        if cmd == 0xFB:                       # slot table, macro 5 in slot 1
            return bytes([0x07, 5] + [0] * 6) if answers == 0 else bytes([0x07] + [0] * 7)
        return bytes([0x07, 0x01, 0, 0, 0, 0, 0, 0])

    def _read(self, resp: bytes, length: int) -> bytes:
        self.log.append(("IN", resp))
        return resp.ljust(length, b"\x00")[:length]

    def _read_feature(self, length):
        if self.reject_feature_read:
            raise OSError("mock: GET_FEATURE failed")
        return self._read(self._answer(), length)

    def _read_input(self, length):
        return self._read(self._answer(), length)

    def _read_read(self, length):
        return b""                         # nothing on the interrupt pipe

    def test_output_report(self) -> dict:
        packet = bytes([0x00, 0x8B, 0x00, 0x00, 0x00]) + bytes(60)
        self.writes.append(packet)
        self.log.append(("OUT", packet))
        self._log("OUT->", packet, "65-byte output report REJECTED (mock)")
        return {"ok": False, "result": -1,
                "error": "mock: K521 collection has no 65-byte output report"}

    def report_descriptor(self) -> bytes:
        # The descriptor of a real K521 (probe report 2026-12-26): Usage Page
        # (FF01), Usage (01), Collection (Application), Report ID 7, a 7-byte
        # Output and a 7-byte Feature report - there is NO input report, which
        # is why answers can only be read with GET_FEATURE.
        return bytes([
            0x06, 0x01, 0xFF,        # Usage Page (FF01)
            0x09, 0x01,              # Usage (01)
            0xA1, 0x01,              # Collection (Application)
            0x85, 0x07,              #   Report ID (07)
            0x09, 0x04,              #   Usage (04)
            0x15, 0x00, 0x26, 0x00, 0xFF,   # Logical min 0, max 255
            0x75, 0x08, 0x95, 0x07,  #   Report Size 8, Report Count 7
            0x91, 0x02,              #   Output (Data,Var,Abs)
            0x09, 0x03,              #   Usage (03)
            0x15, 0x00, 0x26, 0x00, 0xFF,
            0x75, 0x08, 0x95, 0x07,
            0xB1, 0x02,              #   Feature (Data,Var,Abs)
            0xC0])                   # End Collection

    def describe_vendor_collections(self):
        ctrl = self.report_descriptor()
        return [
            {"path": self.path, "iface": 1, "usage_page": C.CONTROL_USAGE_PAGE,
             "usage": C.CONTROL_USAGE, "control": True, "descriptor": ctrl,
             "lengths": hiddesc.lengths(ctrl), "error": ""},
            {"path": "mock-second", "iface": 1, "usage_page": 0xFF00, "usage": 0x01,
             "control": False, "descriptor": self.SECOND_DESCRIPTOR,
             "lengths": hiddesc.lengths(self.SECOND_DESCRIPTOR), "error": ""},
        ]

    def handshake(self) -> str:
        super().handshake()               # same retry logic as the real device
        return "mock"

    def apply_mode(self, mode, palette=0, direction=0, speed=C.DEFAULT_SPEED,
                   brightness=C.DEFAULT_BRIGHTNESS, rgb=None, color_sel=0):
        pkt = P.feat_apply_mode(mode, palette, direction, speed, brightness,
                                rgb, color_sel)
        self.send_feature(pkt)
        return pkt

    def features(self):
        """All control packets sent so far (feature or output fallback)."""
        return [p for kind, p in self.log if self._is_control(kind, p)]

    def last_feature(self) -> bytes:
        for kind, p in reversed(self.log):
            if self._is_control(kind, p):
                return p
        return b""
