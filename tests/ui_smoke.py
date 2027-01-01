"""Снимки интерфейса со шрифтами Windows без показа окна.

Запуск:  python tests/ui_smoke.py [папка_для_скриншотов]
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "windows")
HOME = tempfile.mkdtemp(prefix="astral-ui-")
os.environ["ASTRAL_HOME"] = HOME

from PyQt5.QtCore import Qt, QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication, QScrollArea  # noqa: E402

from astral_windows import util  # noqa: E402
from astral_windows.controller import Controller  # noqa: E402
from astral_windows.profiles import ProfileStore  # noqa: E402
from astral_windows.settings import Settings  # noqa: E402
from astral_windows.ui import theme  # noqa: E402
from astral_windows.ui.main_window import MainWindow  # noqa: E402

SAMPLE = """vless://11111111-2222-3333-4444-555555555555@example.com:443?security=reality&sni=example.com&pbk=abc&sid=01&type=tcp&flow=xtls-rprx-vision#VLESS-Reality
trojan://secret@example.com:443?sni=example.com&type=ws&path=%2Fws#Trojan
hysteria2://pass@example.com:443?sni=example.com&obfs=salamander&obfs-password=x#HY2
tuic://uuid:pass@example.com:443?sni=example.com&alpn=h3#TUIC
ss://YWVzLTI1Ni1nY206cGFzcw==@example.com:8388#SS
"""


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    util.ensure_dirs()
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(theme.QSS)
    settings = Settings()
    store = ProfileStore()
    store.add_text(SAMPLE, "Подписка (пример)")
    store.ensure_vk_profile()
    controller = Controller(settings, store)
    window = MainWindow(controller)
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.resize(1060, 710)
    window.show()
    app.processEvents()

    pages = ["home", "profiles", "vk", "settings", "logs"]
    for index, name in enumerate(pages):
        window._show_page(index)
        app.processEvents()
        app.processEvents()
        window.grab().save(str(out_dir / f"windows-{name}.png"))

    window._show_page(0)
    window.transport.button(1).click()
    app.processEvents()
    window.grab().save(str(out_dir / "windows-vpn.png"))
    window.transport.button(0).click()
    window.resize(760, 550)
    for index, name in enumerate(pages):
        window.nav_group.button(index).click()
        app.processEvents()
        app.processEvents()
        for scroll in window.pages[index].findChildren(QScrollArea):
            assert not scroll.horizontalScrollBar().maximum(), (name, scroll.horizontalScrollBar().maximum())
        window.grab().save(str(out_dir / f"windows-small-{name}.png"))
    window._show_page(0)
    controller.started_at = time.time() - 318
    controller._set_state("connected")
    app.processEvents()
    window.grab().save(str(out_dir / "windows-online.png"))
    for profile in list(store.all()):
        store.delete(profile.id)
    controller._set_state("idle")
    window.resize(1060, 710)
    app.processEvents()
    window.grab().save(str(out_dir / "windows-first-run.png"))
    print("screenshots saved to", out_dir)
    QTimer.singleShot(50, app.quit)
    app.exec_()
    controller.shutdown()
    shutil.rmtree(HOME, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
