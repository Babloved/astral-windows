"""Ярлык автозапуска текущего пользователя Windows."""

import subprocess
import sys
from pathlib import Path

import pythoncom
from win32com.shell import shell, shellcon


def shortcut_path() -> Path:
    directory = shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, None, 0)
    return Path(directory) / "Astral Windows.lnk"


def _link():
    return pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )


def _target():
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return exe, "--minimized"
    launcher = Path(__file__).parents[1] / "launcher.py"
    return exe.with_name("pythonw.exe"), subprocess.list2cmdline([str(launcher), "--minimized"])


def is_enabled(*, path: Path | None = None) -> bool:
    try:
        if path is None:
            path = shortcut_path()
        if not path.is_file():
            return False
        link = _link()
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        exe, args = _target()
        return Path(link.GetPath(0)[0]) == exe and link.GetArguments() == args
    # GetPath also converts WIN32_FIND_DATA timestamps through win32timezone.
    # A failed shortcut lookup must not prevent the main window from opening.
    except (OSError, pythoncom.com_error, ImportError, ValueError, OverflowError):
        return False


def sync(enabled: bool, *, path: Path | None = None) -> None:
    try:
        if path is None:
            path = shortcut_path()
        if not enabled:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        exe, args = _target()
        link = _link()
        link.SetPath(str(exe))
        link.SetWorkingDirectory(str(exe.parent))
        link.SetArguments(args)
        link.SetDescription("Запустить Астрал в трее")
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path), True)
    except pythoncom.com_error as exc:
        raise OSError(str(exc)) from exc
