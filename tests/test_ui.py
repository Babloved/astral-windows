"""Проверки интерактивного интерфейса с изолированным хранилищем."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
# Нативные метрики шрифтов Windows необходимы для проверки размеров элементов.
os.environ.setdefault("QT_QPA_PLATFORM", "windows")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QScrollArea
from astral_windows.controller import Controller
from astral_windows.profiles import ProfileStore
from astral_windows.settings import Settings
from astral_windows.ui import theme
from astral_windows.ui.main_window import MainWindow


class InterfaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(theme.QSS)

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = patch.dict(os.environ, {"ASTRAL_HOME": self.home.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.controller = Controller(Settings(), ProfileStore())
        with patch.object(MainWindow, "_build_tray"):
            self.window = MainWindow(self.controller)
        self.window.setAttribute(Qt.WA_DontShowOnScreen)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_first_profile_and_switch(self):
        w = self.window
        self.assertIn("Добавить", w.power.text())
        with patch.object(w, "_open_add_menu") as menu:
            w.power.click()
            menu.assert_called_once()
        first = self.controller.store.add_text("proxies: []\nrules: [DIRECT]", "Тест")
        second = self.controller.store.ensure_vk_profile()
        self.controller.profilesChanged.emit()
        self.assertEqual(self.controller.active_id, first.id)
        self.assertEqual(w.profile_combo.currentData(), first.id)
        w.profile_combo.activated.emit(1)
        self.assertEqual(self.controller.active_id, second.id)
        with patch.object(self.controller, "connect") as connect:
            w.power.click()
            connect.assert_called_once()

    def test_navigation_and_updates(self):
        w = self.window
        w.resize(760, 500)
        for index, page in enumerate(w.pages):
            w.nav_group.button(index).click()
            self.app.processEvents()
            self.assertEqual(w.stack.currentWidget(), page)
            for area in page.findChildren(QScrollArea):
                self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        w.version_button.click()
        self.app.processEvents()
        self.assertEqual(w.stack.currentIndex(), 3)
        self.assertFalse(w.updates.visibleRegion().isEmpty())

    def test_log_search(self):
        w = self.window
        w._append_log("app", "Первое событие")
        w.log_search.setText("ВТОРОЕ")
        w._append_log("app", "Второе событие")
        self.assertNotIn("Первое", w.log_view.toPlainText())
        self.assertIn("Второе", w.log_view.toPlainText())
        w.log_search.clear()
        self.assertIn("Первое", w.log_view.toPlainText())
        w.clear_log_btn.click()
        self.assertFalse(w.log_lines)
        self.assertFalse(w.log_view.toPlainText())

    def test_settings(self):
        w = self.window
        w.mode_combo.setCurrentIndex(1)
        w.updates.auto.click()
        w.autostart_check.setChecked(False)
        with patch("astral_windows.autostart.sync"):
            w.settings_save_btn.click()
        settings = Settings()
        self.assertEqual(settings.get("mode"), "global")
        self.assertFalse(settings.get("auto_update"))
        self.assertIn("Глобальный", w.mode_button.text())

    def test_vpn(self):
        w = self.window
        self.controller.store.add_text("proxies:\n - {name: a, type: socks5, server: localhost, port: 1}"
                                       "\n - {name: b, type: http, server: localhost, port: 2}\nrules: []", "VPN")
        self.controller.profilesChanged.emit()
        w.transport.button(1).click()
        self.assertTrue(Settings().get("vpn"))
        self.assertTrue(w.endpoint.isHidden())
        self.assertFalse(w.proxy_settings.isEnabled())
        self.assertIn("VPN", w.power.text())
        w.server_combo.activated.emit(1)
        w._on_state()
        self.assertEqual(w.server_combo.currentData(), "b")
        self.controller._set_state("connecting")
        self.assertFalse(w.transport.button(0).isEnabled())
        self.controller._set_state("connected")
        self.assertIn("VPN", w.status_sub.text())
        self.controller._set_state("idle")
        w.transport.button(0).click()
        self.assertFalse(Settings().get("vpn"))
        self.assertTrue(w.proxy_settings.isEnabled())

    def test_status(self):
        w = self.window
        self.controller._set_state("connecting")
        self.assertFalse(w.power.isEnabled())
        self.controller._set_state("connected")
        self.assertTrue(w.sky.online)
        with patch.object(self.controller, "disconnect") as disconnect:
            w.power.click()
            disconnect.assert_called_once()
        self.controller._set_state("error", error="Порт занят")
        self.assertFalse(w.sky.online)
        self.assertEqual(w.error_info.text(), "Порт занят")
