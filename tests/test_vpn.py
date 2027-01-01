import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from astral_windows import runtime_config as runtime
from astral_windows.vpn import VpnSession, _peer_pid, _launch

PROFILE = """
proxies:
 - {name: first, type: socks5, server: 127.0.0.1, port: 11000, udp: true}
 - {name: second, type: http, server: 127.0.0.1, port: 12000}
 - {name: bypass, type: direct}
rules: ["MATCH,DIRECT"]
allow-lan: true
tun: {enable: false}
external-controller: 0.0.0.0:9000
proxy-providers: {unknown: {type: file, path: anything}}
"""

class VPNTest(unittest.TestCase):
    def test_isolated_config(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "profile.yaml"
            path.write_text(PROFILE, encoding="utf-8")
            settings = {"vpn": True, "allow_lan": True, "mode": "global", "geoip_enabled": True,
                        "active_profile": "a", "vpn_servers": {"a": "second"}}
            with patch.object(runtime.util, "runtime_config_path", side_effect=AssertionError):
                info = runtime.write_runtime_config(path, "file", settings)
            self.assertEqual(info.proxy_names(), ["second", "first"])
            self.assertEqual(set(info.vpn_request), {"proxies", "vk"})
            self.assertFalse(info.vpn_request["vk"])
            self.assertNotIn("127.0.0.1", repr(info))
            settings["vpn"] = False
            config, info = runtime.build_runtime_config(PROFILE, "file", settings)
            self.assertNotIn("tun", config)
            self.assertIsNone(info.vpn_request)

    def test_no_direct_fallback(self):
        for text in ("proxies: [{type: direct, name: test}]", "proxy-providers: {}",
                     "proxies: [{type: http, name: DIRECT}]"):
            with self.assertRaises(ValueError):
                runtime.vpn_info(text, "file", {})

    @unittest.skipUnless((ROOT / "bin/mihomo.exe").exists(), "compile core first")
    def test_native_config(self):
        for kind, profile in (("file", PROFILE), ("vk", runtime.build_vk_profile({}, ""))):
            req = runtime.vpn_info(profile, kind, {}).vpn_request
            result = subprocess.run([ROOT / "bin/mihomo.exe", "-check-vpn"],
                                    input=json.dumps(req).encode(), capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            tun = json.loads(result.stdout.splitlines()[-1])
            self.assertEqual(tun["device"], "AstralVPN")
            for key in ("enable", "auto-route", "strict-route", "auto-detect-interface"):
                self.assertTrue(tun[key])

    def test_launch_contract(self):
        import pywintypes
        from win32com.shell import shell
        with patch.object(shell, "ShellExecuteEx", side_effect=pywintypes.error(1223, "runas", "")) as call:
            with self.assertRaisesRegex(RuntimeError, "администратора"):
                _launch(32101)
            self.assertEqual(call.call_args.kwargs["lpVerb"], "runas")
            self.assertEqual(call.call_args.kwargs["lpParameters"], "-astral-vpn 32101")

    def test_local_session(self):
        import win32api
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            with socket.create_connection(listener.getsockname()) as sock, listener.accept()[0] as peer:
                self.assertEqual(_peer_pid(peer), os.getpid())

        def launch(port):
            code = """
import json,socket,sys
with socket.create_connection(('127.0.0.1',int(sys.argv[1])),timeout=4) as connection:
    stream = connection.makefile('rb')
    assert len(json.loads(stream.readline())['proxies'])==2
    connection.sendall(b'READY\\n')
    assert json.loads(stream.readline())['name']=='second'
    connection.sendall(b'0\\n')
    assert stream.readline()==b''
"""
            self.proc = subprocess.Popen([sys._base_executable, "-c", code, str(port)],
                                         creationflags=subprocess.CREATE_NO_WINDOW)
            return win32api.OpenProcess(0x101000, False, self.proc.pid)
        session = VpnSession()
        with patch("astral_windows.vpn._launch", launch):
            try:
                session.start(runtime.vpn_info(PROFILE, "file", {}).vpn_request)
                self.assertTrue(session.is_running())
                session.select(runtime.VPN_GROUP, "second")
                self.assertEqual(session.group_now(runtime.VPN_GROUP), "second")
            finally:
                session.stop()
                self.proc.wait(timeout=6)
        self.assertEqual(self.proc.returncode, 0)
        self.assertFalse(session.is_running())
