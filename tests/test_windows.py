"""Проверки Windows без изменения автозапуска пользователя и без сети."""

import hashlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from astral_windows import autostart, runtime_config, updates, util
from astral_windows.settings import Settings


class WindowsTest(unittest.TestCase):
    def test_autostart(self):
        with mock.patch.object(autostart, "winreg") as reg, \
             mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.object(sys, "executable", r"C:\Астрал тест\Astral.exe"):
            command = autostart.launch_command()
            self.assertEqual(command, r'"C:\Астрал тест\Astral.exe" --minimized')
            autostart.sync(True)
            reg.SetValueEx.assert_called_once_with(mock.ANY, autostart.VALUE, 0, reg.REG_SZ, command)
            reg.QueryValueEx.return_value = (command, reg.REG_SZ)
            self.assertTrue(autostart.is_enabled())
            autostart.sync(False)
            reg.DeleteValue.assert_called_once_with(mock.ANY, autostart.VALUE)

    def test_local_app_data(self):
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Тест", "ASTRAL_HOME": ""}):
            self.assertEqual(util.config_dir(), Path(r"C:\Тест\Astral\config"))

    def test_dpapi(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings = Settings(path)
            settings.set("vk_cookies", "test=example-only")
            settings.save()
            self.assertNotIn("example-only", path.read_text("utf-8"))
            self.assertEqual(Settings(path).get("vk_cookies"), "test=example-only")

    def test_extra_listeners(self):
        data, _ = runtime_config.build_runtime_config(
            "proxies: []\ntun: {enable: true}\ndns: {listen: '0.0.0.0:53'}\n"
            "external-controller-pipe: pipe\nlisteners: [{}]\ntunnels: [{}]", "file", {})
        for key in ("tun", "external-controller-pipe", "listeners", "tunnels"):
            self.assertNotIn(key, data)
        self.assertNotIn("listen", data["dns"])


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.payload = b"test file"
        self.asset = dict(name=updates.ASSET, size=len(self.payload),
                          digest="sha256:" + hashlib.sha256(self.payload).hexdigest(),
                          browser_download_url=f"https://github.com/{updates.REPO}/releases/download/v0.10.0/{updates.ASSET}")
        self.data = dict(tag_name="v0.10.0", assets=[self.asset])
        self.release = updates.parse_release(self.data, "0.9.9")

    def test_version(self):
        self.assertEqual(self.release.version, "0.10.0")
        for installed in ("0.10.0", "1.0.0"):
            self.assertIsNone(updates.parse_release(self.data, installed))
        for flag in ("prerelease", "draft"):
            self.assertIsNone(updates.parse_release({**self.data, flag: True}, "0.1.0"))

    def test_untrusted(self):
        for key, value in [("digest", ""), ("browser_download_url", "https://example.org/a.exe"),
                           ("name", "other.exe"), ("size", updates.MAX_SIZE + 1)]:
            data = dict(self.data, assets=[{**self.asset, key: value}])
            with self.assertRaises(ValueError):
                updates.parse_release(data, "0.1.0")

    def test_reject_partial_or_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            for body in (b"partial", b"test FILE", b"too much data"):
                with mock.patch.object(updates, "_open", return_value=io.BytesIO(body)):
                    with self.assertRaises(ValueError):
                        updates.download(self.release, Path(tmp))
                    self.assertFalse(list(Path(tmp).iterdir()))

    def test_install_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            current = Path(tmp) / "Астрал.exe"
            current.write_bytes(b"old")
            for failure in (True, False):
                with mock.patch.object(updates, "_open", return_value=io.BytesIO(self.payload)):
                    staged = updates.download(self.release, Path(tmp))
                with mock.patch.object(updates.subprocess, "Popen") as run:
                    if failure:
                        run.side_effect = OSError("test")
                        with self.assertRaises(OSError):
                            updates.restart(current, staged, self.release)
                        self.assertEqual(current.read_bytes(), b"old")
                    else:
                        updates.restart(current, staged, self.release)
                        self.assertEqual(current.read_bytes(), self.payload)
                        self.assertEqual(current.with_suffix(".previous.exe").read_bytes(), b"old")
                    self.assertFalse(staged.exists())
