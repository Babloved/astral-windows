"""Проверка EXE, двух протоколов, одного экземпляра, замены и перезапуска."""

import ctypes
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

tempfile.tempdir = str(Path(__file__).resolve().parents[1] / "build")
from e2e_core import ROOT, HOME, start_local_http, http_via_proxy, socks5_http
from astral_windows import updates, util
from astral_windows.core import MihomoApi, ApiError
from astral_windows.profiles import ProfileStore
from astral_windows.settings import Settings


def until(fn, timeout=40):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if result := fn():
            return result
        time.sleep(0.25)
    raise TimeoutError(fn.__name__)


def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def close_test_window(pid):
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(handle, _):
        hwnd = ctypes.c_void_p(handle)
        owner = ctypes.c_ulong()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(hwnd, title, 256)
            if title.value.startswith("Астрал "):
                user.PostMessageW(hwnd, 0x10, 0, 0)
        return True
    user.EnumWindows(visit, 0)


def main():
    util.ensure_dirs()
    server, target = start_local_http()
    mixed, control = available_port(), available_port()
    settings = Settings()
    settings.data.update(mixed_port=mixed, controller_port=control, minimize_to_tray=False,
                         auto_connect=True, auto_update=False)
    settings.save()
    ProfileStore().add_text("proxies:\n  - {name: test, type: socks5, server: 127.0.0.1, port: 1}\nrules:\n  - MATCH,DIRECT\n", "Локальный тест")
    api = MihomoApi(control, settings.get("controller_secret"))

    def ready():
        try:
            if lock.exists() and api.version().get("version"):
                return int(lock.read_bytes().splitlines()[0])
        except (OSError, ApiError, IndexError, ValueError):
            return False

    def exercise():
        assert http_via_proxy(mixed, f"http://127.0.0.1:{target}/") == b"astral-ok"
        assert b"astral-ok" in socks5_http(mixed, "127.0.0.1", target)
        assert (portable / "data" / "mihomo" / "geoip.metadb").stat().st_size > 1000000
        print("EXE + GeoIP + HTTP + SOCKS5 OK", flush=True)

    def start(*args, **kwargs):
        proc = launch(*args, **kwargs)
        children.append(proc)
        return proc

    launch = subprocess.Popen
    children = []
    with tempfile.TemporaryDirectory(prefix="Астрал тест ", dir=ROOT / "build") as tmp:
        current = Path(tmp) / updates.ASSET
        new_build = ROOT / "dist" / updates.ASSET
        previous = Path(sys.argv[1]) if len(sys.argv) > 1 else new_build
        shutil.copyfile(previous, current)
        portable = Path(tmp) / "AstralData"
        shutil.copytree(HOME, portable)
        lock = portable / "config" / "astral.lock"
        os.environ.pop("ASTRAL_HOME", None)
        try:
            first = start([str(current)], cwd=tmp)
            def running():
                if first.poll() is not None:
                    raise RuntimeError(f"EXE exited with {first.returncode}")
                return ready()
            pid = until(running)
            exercise()
            assert subprocess.run([str(current)], cwd=tmp, timeout=30).returncode == 0
            assert ready() == pid
            print("Single instance OK", flush=True)
            staged = current.with_suffix(".tmp")
            shutil.copyfile(new_build, staged)
            release = updates.Release("test", "", staged.stat().st_size, hashlib.sha256(staged.read_bytes()).hexdigest())
            with patch.object(subprocess, "Popen", start):
                updates.restart(current, staged, release)
            close_test_window(pid)
            assert first.wait(timeout=30) == 0
            new_pid = until(ready)
            assert new_pid != pid
            assert hashlib.sha256(current.read_bytes()).hexdigest() == release.sha256
            exercise()
            close_test_window(new_pid)
            assert children[-1].wait(timeout=30) == 0
            assert not lock.exists()
            print("Replacement + restart + exit OK")
        finally:
            if lock.exists():
                close_test_window(int(lock.read_bytes().splitlines()[0]))
            for child in children:
                child.wait(timeout=15)
            server.shutdown()
            server.server_close()
            shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    main()
