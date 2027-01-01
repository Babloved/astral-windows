"""Автозапуск текущего пользователя Windows без прав администратора."""

import subprocess
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "AstralWindows"


def launch_command() -> str:
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        args = [str(exe)]
    else:
        args = [str(exe.with_name("pythonw.exe")), str(Path(__file__).parents[1] / "launcher.py")]
    return subprocess.list2cmdline([*args, "--minimized"])


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, VALUE)[0] == launch_command()
    except OSError:
        return False


def sync(enabled: bool) -> None:
    if enabled:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, launch_command())
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE)
        except FileNotFoundError:
            pass
