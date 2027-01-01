"""Проверка и загрузка обновлений в фоновом потоке."""

import sys
import threading
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QLabel, QMessageBox

from .. import __version__, updates
from .widgets import Card, Switch, action, label


class UpdatePanel(Card):
    finished = pyqtSignal(object, str)

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.layout.addWidget(label("Обновления", "h2"))
        self.auto = Switch("Проверять при запуске и каждые 12 часов")
        self.auto.setChecked(window.c.settings.get("auto_update", True))
        self.status = QLabel(f"Установлена версия {__version__}")
        self.status.setWordWrap(True)
        self.button = action("Проверить обновления", "download")
        self.button.clicked.connect(self._manual)
        self.finished.connect(self._done)
        self.layout.addWidget(self.auto)
        self.layout.addWidget(self.status)
        self.layout.addWidget(self.button, 0, Qt.AlignLeft)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.automatic)
        self.timer.start(12 * 60 * 60 * 1000)
        self.release = None
        self.downloading = False

    def automatic(self):
        if self.window.c.settings.get("auto_update", True) and self.button.isEnabled():
            self._run(updates.check)

    def _manual(self):
        if self.release:
            self._offer()
        else:
            self._run(updates.check)

    def _run(self, fn):
        self.button.setEnabled(False)
        self.status.setText("Загрузка и проверка файла…" if self.downloading else "Проверка обновлений…")

        def work():
            try:
                result, error = fn(), ""
            except Exception as exc:
                result, error = None, str(exc) or "Ошибка проверки"
            try:
                self.finished.emit(result, error)
            except RuntimeError:
                pass  # окно уже закрыто

        threading.Thread(target=work, daemon=True).start()

    def _done(self, result, error):
        self.button.setEnabled(True)
        if self.downloading:
            self.downloading = False
            if not error:
                try:
                    updates.restart(Path(sys.executable), result, self.release)
                except (OSError, ValueError) as exc:
                    error = str(exc)
                else:
                    self.window._quit()
                    return
        if error:
            self.status.setText(f"Не удалось обновить Астрал. {error}")
            self.window._append_log("app", self.status.text())
            return
        self.release = result
        if result is None:
            self.status.setText(f"Установлена последняя версия {__version__}")
            self.button.setText("Проверить обновления")
            return
        self.status.setText(f"Установлена версия {__version__}. Доступна {result.version}.")
        self.button.setText("Установить обновление")
        if self.window.isVisible():
            self._offer()
        elif self.window._tray:
            self.window._tray.showMessage("Астрал", self.status.text() + " Откройте настройки.")

    def _offer(self):
        if not getattr(sys, "frozen", False):
            self.status.setText("Автоустановка доступна в собранном EXE.")
            return
        box = QMessageBox(self.window)
        box.setWindowTitle("Обновление Астрала")
        box.setText(f"Доступна версия {self.release.version} ({self.release.size / 1048576:.1f} МБ).")
        box.setInformativeText("После загрузки Астрал перезапустится. Текущее подключение прервётся.")
        install = box.addButton("Скачать и установить", QMessageBox.AcceptRole)
        box.addButton("Позже", QMessageBox.RejectRole)
        box.exec_()
        if box.clickedButton() is install:
            self.downloading = True
            self._run(lambda: updates.download(self.release, Path(sys.executable).parent))
