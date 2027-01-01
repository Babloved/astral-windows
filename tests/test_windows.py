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
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Мой Астрал.exe"
            exe.touch()
            shortcut = Path(tmp) / "Астрал.lnk"
            with mock.patch.object(autostart, "shortcut_path", return_value=shortcut), \
                 mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "executable", str(exe)):
                autostart.sync(True)
                self.assertTrue(autostart.is_enabled())
                link = autostart._link()
                link.QueryInterface(autostart.pythoncom.IID_IPersistFile).Load(str(shortcut))
                self.assertEqual(Path(link.GetWorkingDirectory()), exe.parent)
                self.assertEqual(link.GetArguments(), "--minimized")
                autostart.sync(False)
                self.assertFalse(shortcut.exists())

    def test_shortcut_dependency_failure_does_not_block_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Астрал.lnk"
            path.touch()
            with mock.patch.object(autostart, "_link") as link:
                link.return_value.GetPath.side_effect = ModuleNotFoundError("win32timezone")
                self.assertFalse(autostart.is_enabled(path=path))
                link.return_value.GetPath.assert_called_once_with(0)
            self.assertTrue(path.exists())

    def test_move_profiles(self):
        from astral_windows.profiles import ProfileStore
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "profiles"
            old = ProfileStore(directory).ensure_vk_profile()
            moved = directory.rename(Path(tmp) / "перенос")
            new = ProfileStore(moved).get(old.id)
            self.assertEqual(new.file.parent, moved)
            self.assertTrue(new.file.exists())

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
