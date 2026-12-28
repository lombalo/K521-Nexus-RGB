"""Offline updater tests: no network, execution, or real file replacement."""
from __future__ import annotations
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core import updater as U

BINARY = b"MZ" + b"fixture bytes, not an executable" * 20


def data(tag="v1.12.0", payload=BINARY):
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": [{
        "name": U.ASSET_NAME, "state": "uploaded", "size": len(payload),
        "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
        "browser_download_url": f"https://github.com/{U.REPO}/releases/download/{tag}/{U.ASSET_NAME}",
    }]}


class UpdaterTests(unittest.TestCase):
    def test_version_order(self):
        self.assertTrue(U.parse_release(data("v1.12.0"), "1.11.0").installable)
        self.assertFalse(U.parse_release(data("v1.9.0"), "1.11.0").newer)
        self.assertFalse(U.parse_release(data("v1.11.0"), "1.11.0").newer)
        with self.assertRaises(U.UpdateError):
            U.version_tuple("v1.12.0-rc1")

    def test_requires_stable_release(self):
        for key in ("draft", "prerelease"):
            obj = data()
            obj[key] = True
            with self.assertRaises(U.UpdateError):
                U.parse_release(obj, "1.11.0")

    def test_wait_for_asset(self):
        obj = data()
        obj["assets"] = []
        info = U.parse_release(obj, "1.11.0")
        self.assertTrue(info.newer)
        self.assertFalse(info.installable)

    def test_reject_bad_metadata(self):
        for key, value in (
            ("digest", None), ("digest", "sha256:bad"),
            ("browser_download_url", "https://evil.example/update.exe"),
            ("size", True), ("size", U.MAX_ASSET_BYTES + 1),
            ("state", "new"), ("name", "wrong.exe"),
        ):
            obj = data()
            obj["assets"][0][key] = value
            self.assertFalse(U.parse_release(obj, "1.11.0").installable, key)

    def test_url_restrictions(self):
        self.assertTrue(U._allowed_https("https://release-assets.githubusercontent.com/file", U._DOWNLOAD_HOSTS))
        for url in ("http://github.com/file", "https://github.com.evil.example/file",
                    "https://user@github.com/file", "https://github.com:8080/file"):
            self.assertFalse(U._allowed_https(url, U._DOWNLOAD_HOSTS))

    def test_verified_download_never_replaces_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "app.exe"
            target.write_bytes(b"original")
            progress = []
            with patch.object(U, "_open", return_value=io.BytesIO(BINARY)):
                staged = U.download_verified(U.parse_release(data(), "1.11.0"), target, progress.append)
            self.assertEqual(staged.read_bytes(), BINARY)
            self.assertEqual(staged.suffix, ".pending")
            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(progress[-1], 100)

    def test_bad_digest_size_and_file_format_clean_up(self):
        for payload, metadata in ((b"XX" + BINARY[2:], data()),
                                  (BINARY[:-1], data()),
                                  (BINARY + b"x", data()),
                                  (b"not an exe", data(payload=b"not an exe"))):
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "app.exe"
                target.write_bytes(b"original")
                with patch.object(U, "_open", return_value=io.BytesIO(payload)):
                    with self.assertRaises(U.UpdateError):
                        U.download_verified(U.parse_release(metadata, "1.11.0"), target)
                self.assertEqual(list(Path(tmp).iterdir()), [target])
                self.assertEqual(target.read_bytes(), b"original")

    def test_no_install_from_source(self):
        with patch.object(U, "can_install", return_value=False):
            with self.assertRaises(U.UpdateError):
                U.launch_installer(Path("no-file.pending"), U.parse_release(data(), "1.11.0"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
