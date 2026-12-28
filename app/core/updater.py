"""Manual-install updates from this project's public GitHub Releases.

Checking does not download or run programs. Only a user-initiated install
downloads the exact Windows asset and verifies the release API's SHA-256 and
size before staging. A separate native Windows process waits for this EXE to
exit, replaces it atomically and rolls back on failure.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

REPO = "lombalo/K521-Nexus-RGB"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
ASSET_NAME = "K521_Nexus_RGB.exe"
MAX_ASSET_BYTES = 150 * 1024 * 1024
MAX_API_BYTES = 2 * 1024 * 1024
_DOWNLOAD_HOSTS = frozenset({"github.com", "release-assets.githubusercontent.com",
                             "objects.githubusercontent.com",
                             "github-releases.githubusercontent.com"})


class UpdateError(RuntimeError):
    pass


def version_tuple(version: str):
    """Return a comparable stable release triple; no prerelease or suffix."""
    match = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})", str(version))
    if not match:
        raise UpdateError("Unexpected release version format.")
    return tuple(int(part) for part in match.groups())


def _allowed_https(url: str, hosts) -> bool:
    try:
        u = urlsplit(url)
        return (u.scheme == "https" and u.hostname in hosts and
                u.port in (None, 443) and u.username is None and
                u.password is None and not u.fragment)
    except (ValueError, TypeError):
        return False


class _RestrictedRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed_https(newurl, self.hosts):
            raise UpdateError("GitHub redirected to an untrusted destination.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, hosts, accept, timeout=20):
    if not _allowed_https(url, hosts):
        raise UpdateError("Refusing a non-GitHub or non-HTTPS update URL.")
    req = Request(url, headers={"User-Agent": "K521-Nexus-RGB-Updater",
                                "Accept": accept})
    response = build_opener(_RestrictedRedirect(hosts)).open(req, timeout=timeout)
    if not _allowed_https(response.geturl(), hosts):
        response.close()
        raise UpdateError("Untrusted response URL.")
    return response


@dataclass(frozen=True)
class ReleaseInfo:
    tag: str
    newer: bool
    asset_url: str | None = None
    size: int = 0
    sha256: str | None = None

    @property
    def installable(self):
        return self.newer and bool(self.asset_url and self.sha256 and self.size)


def parse_release(data, current_version: str) -> ReleaseInfo:
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        raise UpdateError("No published stable release is available.")
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise UpdateError("Unexpected release tag.")
    newer = version_tuple(tag) > version_tuple(current_version)
    expected = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET_NAME}"
    assets = data.get("assets")
    if not isinstance(assets, list):
        assets = []
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("name") != ASSET_NAME:
            continue
        size = asset.get("size")
        digest = asset.get("digest")
        if (asset.get("state") == "uploaded" and asset.get("browser_download_url") == expected
                and type(size) is int and 0 < size <= MAX_ASSET_BYTES
                and isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest)):
            return ReleaseInfo(tag, newer, expected, size, digest.split(":", 1)[1].lower())
    return ReleaseInfo(tag, newer)  # tag exists but CI assets may still be pending


def check_latest(current_version: str) -> ReleaseInfo:
    with _open(API_URL, {"api.github.com"}, "application/vnd.github+json") as response:
        payload = response.read(MAX_API_BYTES + 1)
    if len(payload) > MAX_API_BYTES:
        raise UpdateError("Release metadata exceeded the expected size.")
    try:
        return parse_release(json.loads(payload), current_version)
    except (ValueError, TypeError) as exc:
        raise UpdateError("GitHub returned invalid release metadata.") from exc


def can_install() -> bool:
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def download_verified(info: ReleaseInfo, target: Path, progress=None) -> Path:
    """Download a release only to an adjacent safe staging file; never execute it."""
    if not info.installable:
        raise UpdateError("A verified Windows executable is not available yet.")
    version_tuple(info.tag)
    expected = f"https://github.com/{REPO}/releases/download/{info.tag}/{ASSET_NAME}"
    if (info.asset_url != expected or not isinstance(info.sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", info.sha256)
            or type(info.size) is not int or not 0 < info.size <= MAX_ASSET_BYTES):
        raise UpdateError("Invalid release asset.")
    target = Path(target).resolve()
    if not target.is_file():
        raise UpdateError("Cannot find the running executable.")
    try:
        fd, name = tempfile.mkstemp(prefix=".nexus-update-", suffix=".pending",
                                    dir=target.parent)
    except OSError as exc:
        raise UpdateError("The app folder is not writable. Move the portable EXE to a writable folder.") from exc
    stage = Path(name)
    try:
        digest = hashlib.sha256()
        count, last = 0, -1
        with os.fdopen(fd, "wb") as out, _open(info.asset_url, _DOWNLOAD_HOSTS, "application/octet-stream") as response:
            while True:
                block = response.read(128 * 1024)
                if not block:
                    break
                count += len(block)
                if count > info.size:
                    raise UpdateError("The downloaded size does not match GitHub.")
                out.write(block)
                digest.update(block)
                percent = min(100, count * 100 // info.size)
                if progress and percent != last:
                    last = percent
                    progress(percent)
            out.flush()
            os.fsync(out.fileno())
        if count != info.size or digest.hexdigest() != info.sha256:
            raise UpdateError("Update integrity verification failed. The current EXE was not changed.")
        with stage.open("rb") as f:
            if f.read(2) != b"MZ":
                raise UpdateError("Downloaded asset is not a Windows executable.")
        return stage
    except BaseException:
        stage.unlink(missing_ok=True)
        raise


# Constant code, no release content interpolated into PowerShell source.
_INSTALL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$target = $env:NEXUS_UPDATE_TARGET
$stage = $env:NEXUS_UPDATE_STAGE
$expected = $env:NEXUS_UPDATE_SHA
$oldPid = [int]$env:NEXUS_UPDATE_PID
$backup = "$stage.rollback"
$log = "$stage.log"
$failed = "$stage.failed"
function Report([string] $message) {
  try { [IO.File]::WriteAllText($log, $message) } catch {}
  try { Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($message, 'K521 Nexus RGB update') } catch {}
}
$replaced = $false
try {
  if (Get-Process -Id $oldPid -ErrorAction SilentlyContinue) { Wait-Process -Id $oldPid -Timeout 30 -ErrorAction Stop }
  if ((Get-FileHash -LiteralPath $stage -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
    throw 'Staged update digest changed.'
  }
  for ($i = 0; $i -lt 45; $i++) {
    try {
      [IO.File]::Replace($stage, $target, $backup, $true)
      $replaced = $true
      break
    } catch {
      if ($i -eq 44) { throw }
      Start-Sleep -Seconds 1
    }
  }
  $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
  $newApp = Start-Process -FilePath $target -WorkingDirectory ([IO.Path]::GetDirectoryName($target)) -PassThru
  Start-Sleep -Seconds 4
  if ($newApp.HasExited) { throw 'The new executable stopped during startup.' }
  Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
} catch {
  $why = $_.Exception.Message
  if ($replaced -and (Test-Path -LiteralPath $backup)) {
    try {
      [IO.File]::Replace($backup, $target, $failed, $true)
      $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
      Start-Process -FilePath $target -WorkingDirectory ([IO.Path]::GetDirectoryName($target))
      $why += " The previous version was restored."
      Remove-Item -LiteralPath $failed -Force -ErrorAction SilentlyContinue
    } catch { $why += " Recovery backup: $backup" }
  } else { $why += ' The existing executable was not replaced.' }
  Report ("Update could not be installed: " + $why)
}
"""


def launch_installer(stage: Path, info: ReleaseInfo, target: Path | None = None):
    """Start the Windows-native helper, then caller should close the current GUI."""
    if not can_install():
        raise UpdateError("Self-installation is supported by the Windows portable EXE only.")
    target = Path(target or sys.executable).resolve()
    stage = Path(stage).resolve()
    if (stage.parent != target.parent or not stage.name.startswith(".nexus-update-")
            or stage.suffix != ".pending" or not stage.is_file() or not info.installable
            or not isinstance(info.sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", info.sha256)):
        raise UpdateError("Invalid staged update.")
    # Verify again before the helper is started. The helper repeats this check.
    with stage.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if stage.stat().st_size != info.size or actual != info.sha256:
        raise UpdateError("The staged executable has changed.")
    root = os.environ.get("SystemRoot", r"C:\Windows")
    shell = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not shell.is_file():
        raise UpdateError("Windows PowerShell is not available.")
    env = os.environ.copy()
    env.update(NEXUS_UPDATE_TARGET=str(target), NEXUS_UPDATE_STAGE=str(stage),
               NEXUS_UPDATE_SHA=info.sha256, NEXUS_UPDATE_PID=str(os.getpid()))
    from ctypes import windll
    # Let the native Windows process resolve its own DLLs rather than the
    # PyInstaller bundle's extraction directory.
    windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen([str(shell), "-NoLogo", "-NoProfile", "-NonInteractive",
                          "-Command", _INSTALL_SCRIPT],
                         env=env, cwd=str(target.parent), close_fds=True,
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    finally:
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            windll.kernel32.SetDllDirectoryW(str(bundle))
