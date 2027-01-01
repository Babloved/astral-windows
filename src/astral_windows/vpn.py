"""Control the elevated VPN process over a single owned loopback connection."""
from __future__ import annotations

import ctypes
import hashlib
import json
from pathlib import Path
import socket
import struct
import sys
import threading
import time


def _peer_pid(sock: socket.socket) -> int:
    """Verify both TCP endpoints before sending any subscription data."""
    size = ctypes.c_uint32(0)
    query = ctypes.windll.iphlpapi.GetExtendedTcpTable
    for _ in range(5):
        buf = ctypes.create_string_buffer(size.value) if size.value else None
        rc = query(buf, ctypes.byref(size), False, socket.AF_INET, 5, 0)
        if rc == 122:  # ERROR_INSUFFICIENT_BUFFER
            continue
        if rc != 0:
            raise ctypes.WinError(rc)
        peer, local = sock.getpeername(), sock.getsockname()
        count = struct.unpack_from("<I", buf)[0]
        for i in range(count):
            _, src, sport, dst, dport, pid = struct.unpack_from("<I4sI4sII", buf, 4 + i * 24)
            if ((socket.inet_ntoa(src), socket.ntohs(sport & 65535)) == peer and
                    (socket.inet_ntoa(dst), socket.ntohs(dport & 65535)) == local):
                return pid
        break
    return 0


def _launch(port: int):
    import pythoncom
    import pywintypes
    from win32com.shell import shell, shellcon

    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    exe = root / "bin" / "mihomo.exe"
    guard = None
    if getattr(sys, "frozen", False):
        import win32file
        from _astral_core_hash import SHA256

        guard = win32file.CreateFile(str(exe), win32file.GENERIC_READ, win32file.FILE_SHARE_READ,
                                     None, win32file.OPEN_EXISTING, 0, None)
        digest = hashlib.sha256()
        with exe.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != SHA256:
            guard.Close()
            raise RuntimeError("Проверка ядра VPN не пройдена. Скачайте Астрал заново.")
    pythoncom.CoInitialize()
    try:
        try:
            result = shell.ShellExecuteEx(
                fMask=(shellcon.SEE_MASK_NOCLOSEPROCESS | shellcon.SEE_MASK_FLAG_DDEWAIT |
                       shellcon.SEE_MASK_FLAG_NO_UI),
                lpVerb="runas", lpFile=str(exe), lpDirectory=str(exe.parent),
                lpParameters=f"-astral-vpn {port}", nShow=0,
            )
        except pywintypes.error as exc:
            if exc.winerror == 1223:
                raise RuntimeError("Вы отменили запрос Windows. Для VPN нужны права администратора.") from exc
            raise RuntimeError(f"Windows не смогла запустить VPN ({exc.winerror})") from exc
        return result["hProcess"]
    finally:
        pythoncom.CoUninitialize()
        if guard is not None:
            guard.Close()


class VpnSession:
    def __init__(self):
        self.handle = self.channel = self.reader = None
        self.lock = threading.Lock()
        self.current = ""

    def is_running(self) -> bool:
        import win32event
        handle = self.handle
        return handle is not None and win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_TIMEOUT

    def start(self, request: dict) -> None:
        import win32process
        data = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
        if len(data) >= 8 << 20:
            raise ValueError("Профиль VPN слишком большой")
        self.current = request["proxies"][0]["name"]
        try:
            with socket.socket() as server:
                server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                server.bind(("127.0.0.1", 0))
                server.listen(4)
                server.settimeout(0.25)
                self.handle = _launch(server.getsockname()[1])
                pid = win32process.GetProcessId(self.handle)
                deadline = time.monotonic() + 12
                while self.is_running() and time.monotonic() < deadline:
                    try:
                        self.channel, _ = server.accept()
                    except socket.timeout:
                        continue
                    if pid and _peer_pid(self.channel) == pid:
                        break
                    self.channel.close()
                    self.channel = None
                else:
                    raise RuntimeError("Нет ответа от сетевого ядра VPN")
            self.channel.settimeout(30)
            self.reader = self.channel.makefile("rb")
            self.channel.sendall(data)
            status = self.reader.readline(1024).decode("utf-8", "replace").strip()
            if status != "READY":
                raise RuntimeError(status or "Не удалось запустить VPN. Проверьте драйвер Wintun.")
            self.channel.settimeout(9)
        except Exception:
            self.stop()
            raise

    def _command(self, action: str, name: str) -> int:
        with self.lock:
            if not self.channel:
                raise RuntimeError("VPN отключён")
            data = json.dumps({"action": action, "name": name}).encode() + b"\n"
            self.channel.sendall(data)
            return int(self.reader.readline(64))

    def delay(self, name: str) -> int:
        return self._command("delay", name)

    def select(self, group: str, name: str) -> None:
        if self._command("select", name) != 0:
            raise RuntimeError("Не удалось выбрать сервер VPN")
        self.current = name

    def group_now(self, group: str) -> str:
        return self.current

    def stop(self) -> None:
        import win32event
        if self.channel:
            try:
                self.channel.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.channel.close()
            if self.reader:
                self.reader.close()
            self.channel = self.reader = None
        if self.handle is not None:
            if win32event.WaitForSingleObject(self.handle, 12000) == win32event.WAIT_TIMEOUT:
                raise RuntimeError("Ядро VPN не завершилось. Проверьте адаптер AstralVPN.")
            self.handle.Close()
            self.handle = None
