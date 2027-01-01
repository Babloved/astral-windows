"""Точка входа: python3 -m astral_windows."""

from __future__ import annotations

import ctypes
import signal
import sys

from PyQt5.QtCore import QLockFile, Qt, QTimer
from PyQt5.QtWidgets import QApplication

from . import APP_ID, APP_NAME, __version__, util
from .controller import Controller
from .profiles import ProfileStore
from .settings import Settings
from .ui import theme
from .ui.main_window import MainWindow, make_icon


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    if "--version" in args[1:]:
        print(f"{APP_NAME} {__version__} (Windows)")
        return 0
    if args[1:] == ["--self-test-autostart"]:
        # Exercise the frozen COM bindings without touching Windows Startup.
        import tempfile
        from pathlib import Path
        from . import autostart

        with tempfile.TemporaryDirectory() as tmp:
            shortcut = Path(tmp) / "Астрал.lnk"
            autostart.sync(True, path=shortcut)
            return 0 if autostart.is_enabled(path=shortcut) else 1
    util.ensure_dirs()
    lock = QLockFile(str(util.config_dir() / "astral.lock"))
    lock.setStaleLockTime(0)
    wake = util.config_dir() / "show-window"
    if not lock.tryLock(5000 if "--updated" in args else 150):
        if lock.error() != QLockFile.LockFailedError:
            raise OSError("Не удаётся открыть папку настроек Астрала")
        if "--minimized" not in args:
            wake.touch()
        return 0
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Babloved.Astral.Windows")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(make_icon())
    app.setStyleSheet(theme.QSS)

    settings = Settings()
    store = ProfileStore()
    controller = Controller(settings, store)
    window = MainWindow(controller)
    app.aboutToQuit.connect(controller.shutdown)

    def _quit(*_args) -> None:
        app.quit()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _quit)
        except (OSError, ValueError):
            pass
    def show_if_requested():
        if wake.exists():
            wake.unlink(missing_ok=True)
            window._show_from_tray()

    heartbeat = QTimer()
    heartbeat.start(400)
    heartbeat.timeout.connect(show_if_requested)

    if "--minimized" not in args or window._tray is None:
        window.show()
    if settings.get("auto_connect", False):
        QTimer.singleShot(600, controller.connect)
    if settings.get("auto_update", True) and "--updated" not in args:
        QTimer.singleShot(3500, window.updates.automatic)
    return int(app.exec_())


if __name__ == "__main__":
    sys.exit(main())
