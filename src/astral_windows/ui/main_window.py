"""Главное окно Астрала для Windows."""

from __future__ import annotations

from collections import deque
import time
from pathlib import Path

from PyQt5.QtCore import QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QButtonGroup,
    QSizePolicy,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__, autostart, util
from ..runtime_config import vpn_info
from ..profiles import VK_PROFILE_ID, Profile
from ..settings import clamp_port
from . import theme
from .update_panel import UpdatePanel
from .widgets import Card, Select, Switch, action, divider, icon, label
from .sky import Sky


def make_icon() -> QIcon:
    """Иконка приложения из ресурсов или нарисованная запасная."""
    for name in ("astral.png", "astral-96.png", "icon.png"):
        path = util.resource_dir() / name
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(theme.ACCENT))
    painter.drawEllipse(4, 4, 120, 120)
    painter.setPen(QColor("white"))
    font = QFont()
    font.setBold(True)
    font.setPixelSize(76)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "А")
    painter.end()
    return QIcon(pixmap)


class MainWindow(QMainWindow):
    NAV_TITLES = ("Главная", "Профили", "VK-туннель", "Настройки", "Журнал")

    def __init__(self, controller) -> None:
        super().__init__()
        self.c = controller
        self._probe_results: dict[str, int] = {}
        self._tray: QSystemTrayIcon | None = None
        self._tray_toggle: QAction | None = None
        self._force_quit = False

        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(make_icon())
        self.resize(1060, 710)
        self.setMinimumSize(760, 500)

        self._build_ui()
        self._build_tray()
        self._wire()
        self._load_settings_into_form()
        self._on_state()

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self.c.check_vpn)
        self._clock.timeout.connect(self._tick)
        self._clock.start()

    # ================================================================== #
    # Построение интерфейса
    # ================================================================== #
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.rail = QWidget()
        self.rail.setObjectName("rail")
        root.addWidget(self.rail)
        nav = QVBoxLayout(self.rail)
        nav.setSpacing(6)
        nav.setContentsMargins(15, 25, 15, 20)
        brand = QHBoxLayout()
        brand.setContentsMargins(9, 0, 0, 0)
        brand.setSpacing(11)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(40, 40))
        brand.addWidget(mark)
        brand.addWidget(label(APP_NAME, "brand"), 1)
        nav.addLayout(brand)
        nav.addSpacing(27)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, glyph in enumerate(("home", "layers", "video", "settings", "log")):
            if index == 3:
                nav.addSpacing(10)
                nav.addWidget(divider())
                nav.addSpacing(10)
            button = action("  " + self.NAV_TITLES[index], glyph, "nav")
            button.setIconSize(QSize(21, 21))
            button.setCheckable(True)
            self.nav_group.addButton(button, index)
            nav.addWidget(button)
            button.clicked.connect(lambda _checked=False, i=index: self._show_page(i))
        nav.addStretch(1)
        self.version_button = action(f"  Версия {__version__}", "download", "version")
        self.version_button.setToolTip("Перейти к обновлениям")
        self.version_button.clicked.connect(self._open_updates)
        nav.addWidget(self.version_button)
        self.nav_group.button(0).setChecked(True)
        self.rail.setFixedWidth(212)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.pages = [
            self._build_home_page(),
            self._build_profiles_page(),
            self._build_vk_page(),
            self._build_settings_page(),
            self._build_logs_page(),
        ]
        for page in self.pages:
            self.stack.addWidget(page)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "rail"):
            self.rail.setFixedWidth(180 if self.width() < 920 else 212)

    def _open_updates(self):
        self._show_page(3)
        scroll = self.pages[3].findChild(QScrollArea)
        QTimer.singleShot(0, lambda: scroll.ensureWidgetVisible(self.updates, 0, 16))

    def _show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        button = self.nav_group.button(index)
        if button is not None:
            button.setChecked(True)

    @staticmethod
    def _scroll_page() -> tuple[QWidget, QVBoxLayout]:
        """Страница с вертикальной прокруткой; возвращает (page, layout контента)."""
        page = QWidget()
        page.setObjectName("page")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        holder.setObjectName("page")
        inner = QHBoxLayout(holder)
        inner.setContentsMargins(29, 25, 29, 25)
        content = QWidget()
        content.setMaximumWidth(990)
        box = QVBoxLayout(content)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(18)
        inner.addWidget(content)
        scroll.setWidget(holder)
        outer.addWidget(scroll)
        return page, box

    # ------------------------------------------------------------------ #
    def _build_home_page(self) -> QWidget:
        page, box = self._scroll_page()

        heading = QHBoxLayout()
        heading.addWidget(label("Подключение", "h1"))
        heading.addStretch()
        self.transport = QButtonGroup(self)
        heading.setSpacing(5)
        for i, name in enumerate(("Прокси", "VPN")):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setObjectName("transport")
            button.setCursor(Qt.PointingHandCursor)
            self.transport.addButton(button, i)
            heading.addWidget(button)
        self.transport.buttonClicked[int].connect(self._change_transport)
        box.addLayout(heading)

        self.sky = Sky()
        hero = QVBoxLayout(self.sky)
        hero.setContentsMargins(32, 24, 12, 24)
        hero.setSpacing(8)
        hero.addStretch()
        duration = QHBoxLayout()
        clock = QLabel()
        clock.setPixmap(icon("time").pixmap(16, 16))
        duration.addWidget(clock)
        self.timer_label = label("00:00:00", "timer")
        duration.addWidget(self.timer_label)
        duration.addStretch()
        hero.addLayout(duration)
        self.status_title = label("", "statusTitle")
        hero.addWidget(self.status_title)
        self.status_sub = label("", "sub", True)
        hero.addWidget(self.status_sub)
        hero.addSpacing(13)
        self.power = action("Подключить", "power", "connect")
        self.power.setIconSize(QSize(20, 20))
        hero.addWidget(self.power, 0, Qt.AlignLeft)
        hero.addStretch()
        box.addWidget(self.sky)
        self.error_info = label("", "error", True)
        self.error_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.error_info.setStyleSheet(f"color: {theme.RED};")
        box.addWidget(self.error_info)

        route = Card()
        self.profile_combo = Select()
        self.server_combo = Select()
        self.add_home_btn = action("Добавить", "plus")
        self.add_home_btn.setToolTip("Добавить профиль")
        self.probe_btn = action("Проверить", "pulse")
        for glyph, title, select, button in (
            ("layers", "Профиль", self.profile_combo, self.add_home_btn),
            ("server", "Сервер", self.server_combo, self.probe_btn),
        ):
            if glyph == "server":
                route.layout.addWidget(divider())
            row = QHBoxLayout()
            row.setSpacing(13)
            mark = QLabel()
            mark.setPixmap(icon(glyph, "#85aaff").pixmap(22, 22))
            row.addWidget(mark)
            caption = label(title)
            caption.setFixedWidth(82)
            row.addWidget(caption)
            select.setAccessibleName(title)
            select.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            row.addWidget(select, 1)
            button.setFixedWidth(139)
            row.addWidget(button)
            route.layout.addLayout(row)
        self.probe_label = label("", "small", True)
        route.layout.addWidget(self.probe_label)
        self.probe_label.hide()
        box.addWidget(route)

        self.endpoint = endpoint = Card()
        heading = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("globe", "#85aaff").pixmap(22, 22))
        heading.addWidget(mark)
        self.endpoint_title = label("Локальный прокси", "h2")
        heading.addWidget(self.endpoint_title)
        heading.addStretch()
        self.mode_button = action("", "routes", "mode")
        self.mode_button.setToolTip("Изменить правила прокси в настройках")
        self.mode_button.clicked.connect(lambda: self._show_page(3))
        heading.addWidget(self.mode_button)
        self.scope = label("", "scope")
        heading.addWidget(self.scope)
        endpoint.layout.addLayout(heading)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.endpoint_label = label("", "endpoint")
        self.endpoint_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.endpoint_label)
        for name in ("HTTP", "SOCKS5"):
            row.addWidget(label(name, "pill"), 0, Qt.AlignVCenter)
        row.addStretch()
        self.copy_btn = action("Копировать", "copy")
        self.copy_btn.setFixedWidth(139)
        row.addWidget(self.copy_btn)
        endpoint.layout.addLayout(row)
        self.endpoint_hint = label("", "small", True)
        endpoint.layout.addWidget(self.endpoint_hint)
        box.addWidget(endpoint)
        self.vpn_card = Card()
        heading = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("globe", "#85aaff").pixmap(22, 22))
        heading.addWidget(mark)
        heading.addWidget(label("VPN для всего ПК", "h2"))
        heading.addStretch()
        heading.addWidget(label("TUN  ·  Wintun", "scope"))
        self.vpn_card.layout.addLayout(heading)
        self.vpn_hint = label("", "small", True)
        self.vpn_card.layout.addWidget(self.vpn_hint)
        self.vpn_card.layout.addWidget(label(
            "Исключения прокси отключены. Если сервер не поддерживает UDP, этот трафик блокируется.",
            "small", True))
        box.addWidget(self.vpn_card)
        box.addStretch(1)
        return page

    def _build_profiles_page(self) -> QWidget:
        page, box = self._scroll_page()
        header = QHBoxLayout()
        title = QLabel("Профили")
        title.setObjectName("h1")
        header.addWidget(title)
        header.addStretch(1)
        self.add_profile_btn = action("Добавить", "plus", "primary")
        header.addWidget(self.add_profile_btn)
        box.addLayout(header)
        box.addWidget(label("Добавьте ссылку на подписку, файл Clash или профиль VK.", "muted", True))
        self.profiles_box = QVBoxLayout()
        self.profiles_box.setSpacing(10)
        box.addLayout(self.profiles_box)
        box.addStretch(1)
        return page

    # ------------------------------------------------------------------ #
    def _build_vk_page(self) -> QWidget:
        page, box = self._scroll_page()
        title = QLabel("VK-туннель")
        title.setObjectName("h1")
        box.addWidget(title)
        box.addWidget(label("Трафик прокси будет проходить через звонок VK.", "muted", True))
        cookies_card = Card()
        ctitle = QLabel("Аккаунт VK")
        ctitle.setObjectName("h2")
        cookies_card.layout.addWidget(ctitle)
        self.vk_cookies_label = QLabel("Cookies VK: не заданы")
        self.vk_cookies_label.setWordWrap(True)
        cookies_card.layout.addWidget(self.vk_cookies_label)
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.vk_open_btn = action("Открыть VK", "video")
        self.vk_paste_btn = action("Вставить cookies…", "copy")
        row1.addWidget(self.vk_open_btn)
        row1.addWidget(self.vk_paste_btn)
        row1.addStretch(1)
        cookies_card.layout.addLayout(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.vk_check_btn = QPushButton("Проверить cookies")
        self.vk_clear_btn = QPushButton("Удалить cookies")
        self.vk_clear_btn.setObjectName("danger")
        row2.addWidget(self.vk_check_btn)
        row2.addWidget(self.vk_clear_btn)
        row2.addStretch(1)
        cookies_card.layout.addLayout(row2)
        vk_hint = QLabel(
            "Вставьте cookies своего аккаунта VK в формате Header String или JSON. "
            "Астрал сохранит их с защитой Windows для текущего пользователя."
        )
        vk_hint.setObjectName("small")
        vk_hint.setWordWrap(True)
        cookies_card.layout.addWidget(vk_hint)
        box.addWidget(cookies_card)

        link_card = Card()
        ltitle = QLabel("Звонок")
        ltitle.setObjectName("h2")
        link_card.layout.addWidget(ltitle)
        self.vk_manual_check = Switch("Указать ссылку на звонок вручную")
        link_card.layout.addWidget(self.vk_manual_check)
        self.vk_manual_edit = QLineEdit()
        self.vk_manual_edit.setPlaceholderText("https://vk.ru/call/join/…")
        link_card.layout.addWidget(self.vk_manual_edit)
        self.link_hint = label("", "small", True)
        link_card.layout.addWidget(self.link_hint)
        box.addWidget(link_card)

        connect_row = QHBoxLayout()
        self.vk_connect_btn = QPushButton("Подключить VK-туннель")
        self.vk_connect_btn.setObjectName("primary")
        self.vk_connect_btn.setMinimumHeight(40)
        connect_row.addWidget(self.vk_connect_btn)
        connect_row.addStretch(1)
        box.addLayout(connect_row)
        self.vk_status_label = QLabel("Туннель отключён")
        self.vk_status_label.setObjectName("muted")
        self.vk_status_label.setWordWrap(True)
        box.addWidget(self.vk_status_label)
        box.addStretch(1)
        return page

    # ------------------------------------------------------------------ #
    def _build_settings_page(self) -> QWidget:
        page, box = self._scroll_page()
        header = QHBoxLayout()
        header.setContentsMargins(29, 23, 29, 0)
        header.addWidget(label("Настройки", "h1"))
        header.addStretch()
        self.settings_save_btn = action("Сохранить", "check", "primary")
        header.addWidget(self.settings_save_btn)
        page.layout().insertLayout(0, header)

        card = Card()
        card.layout.addWidget(label("Настройки прокси", "h2"))
        self.proxy_settings = card
        self.vpn_notice = label("В режиме VPN весь интернет-трафик идёт через выбранный сервер. "
                                "Для настройки прокси смените режим на главной.", "small", True)
        box.addWidget(self.vpn_notice)
        form = QFormLayout()
        form.setHorizontalSpacing(30)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignLeft)

        self.mixed_spin = QSpinBox()
        self.mixed_spin.setRange(1024, 65535)
        form.addRow(self._form_label("Порт прокси"), self.mixed_spin)

        self.controller_spin = QSpinBox()
        self.controller_spin.setRange(1024, 65535)
        form.addRow(self._form_label("Порт управления"), self.controller_spin)

        self.mode_combo = Select()
        self.mode_combo.addItem("По правилам", "rule")
        self.mode_combo.addItem("Через выбранный сервер", "global")
        form.addRow(self._form_label("Режим"), self.mode_combo)

        self.log_combo = Select()
        for level in ("info", "debug", "warning", "error", "silent"):
            self.log_combo.addItem(level, level)
        form.addRow(self._form_label("Уровень журнала"), self.log_combo)

        self.exclude_edit = QLineEdit()
        form.addRow(self._form_label("Исключения"), self.exclude_edit)

        card.layout.addLayout(form)
        self.geoip_check = Switch("Российские IP-адреса напрямую")
        card.layout.addWidget(self.geoip_check)
        self.allow_lan_check = Switch("Разрешить доступ из локальной сети")
        card.layout.addWidget(self.allow_lan_check)
        self.allow_lan_hint = label(
            "Прокси станет доступен без пароля на всех сетевых интерфейсах. "
            "Включайте только в доверенной сети.", "small", True)
        self.allow_lan_check.toggled.connect(self.allow_lan_hint.setVisible)
        self.allow_lan_hint.hide()
        card.layout.addWidget(self.allow_lan_hint)
        box.addWidget(card)

        startup = Card()
        startup.layout.addWidget(label("Запуск и работа в фоне", "h2"))
        self.tray_check = Switch("Сворачивать в трей при закрытии окна")
        self.autostart_check = Switch("Запускать при входе в Windows")
        self.auto_connect_check = Switch("Подключаться при запуске Астрала")
        for switch in (self.tray_check, self.autostart_check, self.auto_connect_check):
            startup.layout.addWidget(switch)
        box.addWidget(startup)
        self.updates = UpdatePanel(self)
        box.addWidget(self.updates)

        files = Card()
        files.layout.addWidget(label("Файлы приложения", "h2"))
        row = QHBoxLayout()
        for title, directory in (("Настройки", util.config_dir()), ("Профили", util.profiles_dir()),
                                 ("Ядро", util.mihomo_home())):
            button = QPushButton(title)
            button.setToolTip(str(directory))
            button.clicked.connect(lambda _, path=directory: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
            row.addWidget(button)
        files.layout.addLayout(row)
        box.addWidget(files)
        box.addStretch(1)
        return page

    @staticmethod
    def _form_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("muted")
        return label

    # ------------------------------------------------------------------ #
    def _build_logs_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(29, 25, 29, 25)
        outer.setSpacing(18)
        header = QHBoxLayout()
        header.addWidget(label("Журнал", "h1"))
        header.addStretch()
        self.clear_log_btn = action("Очистить", "trash")
        header.addWidget(self.clear_log_btn)
        outer.addLayout(header)
        self.log_search = QLineEdit()
        self.log_search.setPlaceholderText("Поиск по журналу")
        self.log_search.setClearButtonEnabled(True)
        self.log_search.textChanged.connect(self._filter_log)
        outer.addWidget(self.log_search)
        self.log_lines = deque(maxlen=2500)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("log")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(self.log_lines.maxlen)
        self.log_view.setPlaceholderText("Здесь появятся события подключения и сообщения ядра.")
        outer.addWidget(self.log_view, 1)
        return page

    # ================================================================== #
    # Сигналы
    # ================================================================== #
    def _wire(self) -> None:
        self.power.clicked.connect(self._on_power)
        self.copy_btn.clicked.connect(self._copy_endpoint)
        self.probe_btn.clicked.connect(self._on_probe_clicked)
        self.server_combo.activated.connect(self._on_server_chosen)
        self.add_home_btn.clicked.connect(self._open_add_menu)
        self.profile_combo.activated.connect(
            lambda i: self._choose_profile(self.profile_combo.itemData(i))
        )
        self.add_profile_btn.clicked.connect(self._open_add_menu)
        self.settings_save_btn.clicked.connect(self._save_settings)
        self.autostart_check.clicked.connect(self._on_autostart_toggled)
        self.clear_log_btn.clicked.connect(self._clear_log)

        self.vk_open_btn.clicked.connect(self._vk_open)
        self.vk_paste_btn.clicked.connect(self._vk_paste)
        self.vk_check_btn.clicked.connect(self.c.check_cookies_async)
        self.vk_clear_btn.clicked.connect(self.c.clear_cookies)
        self.vk_connect_btn.clicked.connect(self._vk_connect)
        self.vk_manual_check.toggled.connect(self._vk_manual_toggled)
        self.vk_manual_edit.editingFinished.connect(self._vk_manual_saved)

        self.c.stateChanged.connect(self._profiles_changed)
        self.c.profilesChanged.connect(self._profiles_changed)
        self.c.logMessage.connect(self._append_log)
        self.c.joinerStatus.connect(self._on_joiner_status)
        self.c.vkCookiesChanged.connect(self._on_vk_cookies)
        self.c.captchaUrl.connect(self._on_captcha)
        self.c.probeFinished.connect(self._on_probe_finished)
        self.c.proxiesUpdated.connect(self._server_updated)

    # ================================================================== #
    # Трей
    # ================================================================== #
    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(make_icon(), self)
        tray.setToolTip("Астрал")
        menu = QMenu(self)
        show_action = QAction("Показать окно", self)
        show_action.triggered.connect(self._show_from_tray)
        menu.addAction(show_action)
        self._tray_toggle = QAction("Подключить", self)
        self._tray_toggle.triggered.connect(self.c.toggle)
        menu.addAction(self._tray_toggle)
        menu.addSeparator()
        quit_action = QAction("Выход", self)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._show_from_tray()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit(self) -> None:
        self._force_quit = True
        self.c.shutdown()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if (
            not self._force_quit
            and self._tray is not None
            and self.c.settings.get("minimize_to_tray", True)
        ):
            self.hide()
            event.ignore()
            return
        self.c.shutdown()
        event.accept()

    # ================================================================== #
    # Обновление состояния
    # ================================================================== #
    def _change_transport(self, index: int) -> None:
        if self.c.state in ("idle", "error"):
            self.c.settings.set("vpn", bool(index))
            self.c.settings.save()
            if self.c.state == "error":
                self.c._set_state("idle")
        self._on_state()

    def _on_state(self) -> None:
        state = self.c.state
        port = self.c.settings.get("mixed_port")
        online = state == "connected"
        busy = state in ("connecting", "disconnecting")
        profile = self.c.store.get(self.c.active_id)
        self.sky.set_online(online)
        vpn = bool(self.c.settings.get("vpn"))
        self.transport.button(int(vpn)).setChecked(True)
        for button in self.transport.buttons():
            button.setEnabled(not busy and not online)
            button.setToolTip("Для смены режима отключитесь" if busy or online else "")
        self.endpoint.setVisible(not vpn)
        self.vpn_card.setVisible(vpn)
        self.proxy_settings.setEnabled(not vpn)
        self.vpn_notice.setVisible(vpn)
        self.vpn_hint.setText(
            "Интернет-трафик всех приложений проходит через адаптер AstralVPN. "
            "После отключения Windows вернётся к обычному соединению." if online else
            "Выберите сервер и подтвердите запрос Windows на права администратора. "
            "Настраивать прокси в приложениях не нужно.")
        self.mode_button.setText("  " + ("По правилам" if self.c.settings.get("mode") == "rule" else "Глобальный режим"))
        title, subtitle, text = {
            "idle": ("Отключено", "Прокси готов к запуску" if profile else "Добавьте профиль, чтобы начать",
                     "Подключить" if profile else "Добавить профиль"),
            "connected": ("Подключено", "Прокси работает", "Отключить"),
            "connecting": ("Подключение", self.c.phase or "Пожалуйста, подождите…", "Подключение…"),
            "disconnecting": ("Отключение", "Останавливаем прокси…", "Отключение…"),
            "error": ("Ошибка", "Не удалось подключиться", "Повторить" if profile else "Добавить профиль"),
        }[state]
        if vpn:
            if state == "idle" and profile:
                subtitle, text = "Для всех приложений Windows", "Подключить VPN"
            elif state == "connected":
                subtitle = self.c.phase or "VPN для всех приложений"
            elif state == "disconnecting":
                subtitle = "Отключаем VPN…"
        self.status_title.setText(title)
        self.status_sub.setText(subtitle)
        self.error_info.setVisible(state == "error")
        self.error_info.setText(self.c.error or "Неизвестная ошибка")
        self.error_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.add_home_btn.setVisible(bool(profile))
        self.power.setEnabled(not busy)
        self.power.setText("  " + text)
        self.power.setIcon(icon("power" if profile or busy or online else "plus", "#ffffff"))
        self.power.setProperty("online", online)
        self.power.style().unpolish(self.power)
        self.power.style().polish(self.power)
        self.status_title.setStyleSheet(f"color: {theme.GREEN if online else theme.RED if state == 'error' else theme.TEXT};")
        allow_lan = self.c.settings.get("allow_lan", False)
        self.endpoint_label.setText(f"{self._proxy_host()}:{port}")
        self.scope.setText("Локальная сеть" if allow_lan else "Только этот ПК")
        self.endpoint_hint.setText(
            "Доступ без пароля со всех сетевых интерфейсов." if allow_lan else
            "Укажите этот адрес в настройках прокси браузера или приложения."
        )
        self._tick()
        if not online:
            self._probe_results.clear()
            self.probe_label.hide()
        self._refresh_server_combo()
        self._refresh_profiles_combo()
        self._rebuild_profiles()
        self._refresh_vk_labels()
        if self._tray_toggle is not None:
            self._tray_toggle.setText("Отключить" if online else "Подключить")
            self._tray_toggle.setEnabled(not busy and bool(profile))
        if self._tray is not None:
            self._tray.setToolTip(f"Астрал — {title}")

    def _tick(self) -> None:
        if self.c.state == "connected" and self.c.started_at:
            total = max(0, int(time.time() - self.c.started_at))
            hours, rest = divmod(total, 3600)
            minutes, seconds = divmod(rest, 60)
            self.timer_label.setText(f"{hours:02d}:{minutes:02d}:{seconds:02d}")
        else:
            self.timer_label.setText("00:00:00")

    # ================================================================== #
    # Главная: кнопка, серверы, копирование
    # ================================================================== #
    def _on_power(self) -> None:
        state = self.c.state
        if state == "connected":
            self.c.disconnect()
        elif state in ("idle", "error"):
            if self.c.store.get(self.c.active_id):
                self.c.connect()
            else:
                self._open_add_menu()

    def _proxy_host(self) -> str:
        if self.c.settings.get("allow_lan", False):
            return util.local_ip()
        return util.LOCAL_HOST

    def _copy_endpoint(self) -> None:
        port = self.c.settings.get("mixed_port")
        text = f"{self._proxy_host()}:{port}"
        QApplication.clipboard().setText(text)
        self.copy_btn.setText(" Скопировано")
        self.copy_btn.setIcon(icon("check", theme.GREEN))
        QTimer.singleShot(1600, self._reset_copy)
        self._append_log("app", f"Адрес прокси скопирован: {text}")

    def _reset_copy(self):
        self.copy_btn.setText(" Копировать")
        self.copy_btn.setIcon(icon("copy"))

    def _refresh_server_combo(self) -> None:
        info = self.c.runtime_info
        self.server_combo.blockSignals(True)
        self.server_combo.clear()
        enabled = self.c.state == "connected" and info is not None and bool(info.main_group)
        self.probe_btn.setEnabled(enabled)
        if self.c.settings.get("vpn") and self.c.state in ("idle", "error"):
            profile = self.c.store.get(self.c.active_id)
            if profile and profile.kind != "vk":
                try:
                    info = vpn_info(Path(profile.path).read_text("utf-8"), profile.kind, self.c.settings)
                    enabled = True
                except (ValueError, OSError):
                    pass
        self.server_combo.setEnabled(enabled)
        if enabled and info is not None:
            group = next((g for g in info.groups if g.get("name") == info.main_group), None)
            members = group.get("proxies", []) if group else []
            group_names = {g.get("name") for g in info.groups}
            current = self.c.selected_proxy
            if not current and self.c.api is not None and info.main_group:
                try:
                    current = self.c.api.group_now(info.main_group)
                except Exception:
                    current = ""
            for member in members:
                member = str(member)
                if member in ("DIRECT", "REJECT", "PASS"):
                    continue
                label = "Авто (AUTO)" if member in group_names else member
                self.server_combo.addItem(label, member)
                delay = self._probe_results.get(member)
                if delay is not None:
                    self.server_combo.setItemText(
                        self.server_combo.count() - 1,
                        f"{label} — {'недоступен' if delay <= 0 else str(delay) + ' мс'}",
                    )
            index = self.server_combo.findData(current)
            if index >= 0:
                self.server_combo.setCurrentIndex(index)
        if not self.server_combo.count():
            self.server_combo.addItem("Из профиля" if self.c.state == "connected" else "После подключения")
            self.server_combo.setEnabled(False)
            self.probe_btn.setEnabled(False)
        self.server_combo.setToolTip(self.server_combo.currentText())
        self.server_combo.blockSignals(False)

    def _server_updated(self):
        self._refresh_server_combo()
        if self.probe_label.text() == "Выбираю сервер…":
            self.probe_label.hide()

    def _on_server_chosen(self, index: int) -> None:
        name = self.server_combo.itemData(index)
        if name:
            if self.c.settings.get("vpn") and self.c.state in ("idle", "error"):
                self.c.remember_server(str(name))
                self.server_combo.setToolTip(str(name))
                return
            self.probe_label.show()
            self.probe_label.setText("Выбираю сервер…")
            QTimer.singleShot(8000, self._server_updated)
            self.c.select_proxy(str(name))

    def _on_probe_clicked(self) -> None:
        if self.c.state != "connected":
            return
        self.probe_label.show()
        self.probe_btn.setEnabled(False)
        self.probe_label.setText("Проверяю серверы…")
        self.c.probe_proxies()

    def _on_probe_finished(self, results: dict) -> None:
        if self.c.state != "connected":
            return
        self._probe_results = dict(results or {})
        self._refresh_server_combo()
        available = [d for d in self._probe_results.values() if d > 0]
        self.probe_label.setText(
            f"Доступно серверов — {len(available)} из {len(results)}. Лучшая задержка — {min(available)} мс."
            if available else "Нет доступных серверов."
        )

    # ================================================================== #
    # Профили
    # ================================================================== #
    def _rebuild_profiles(self) -> None:
        while self.profiles_box.count():
            item = self.profiles_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        profiles = self.c.store.all()
        if not profiles:
            empty = QLabel("Профилей пока нет. Нажмите «Добавить».")
            empty.setObjectName("muted")
            self.profiles_box.addWidget(empty)
            return
        for profile in profiles:
            self.profiles_box.addWidget(self._profile_card(profile))

    def _profile_card(self, profile: Profile) -> QWidget:
        card = Card()
        top = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("video" if profile.kind == "vk" else "layers", "#90b4ff").pixmap(21, 21))
        top.addWidget(mark)
        name = label(profile.name, "h2", True)
        name.setToolTip(profile.name)
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        top.addWidget(name, 1)
        if profile.id == self.c.active_id:
            top.addWidget(label("Подключён" if self.c.state == "connected" else "Выбран", "pill"),
                          0, Qt.AlignVCenter)
        card.layout.addLayout(top)
        if profile.kind == "vk":
            meta_text = "Звонок VK"
        else:
            types = ", ".join(t.upper() for t in profile.proxy_types)
            meta_text = f"{profile.kind_title.capitalize()}   ·   Серверов — {profile.proxies_count}"
            if types:
                meta_text += "   ·   " + types
        card.layout.addWidget(label(meta_text, "small", True))

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        active_connected = self.c.state == "connected" and self.c.active_id == profile.id
        connect_btn = QPushButton(
            "Отключить" if active_connected else ("Подключить" if profile.kind != "vk" else "Подключить VK")
        )
        if not active_connected:
            connect_btn.setObjectName("primary")
        connect_btn.clicked.connect(lambda _=False, p=profile: self._profile_connect(p))
        buttons.addWidget(connect_btn)

        if profile.kind != "vk":
            update_btn = QPushButton("Обновить")
            update_btn.clicked.connect(lambda _=False, p=profile: self._profile_update(p))
            buttons.addWidget(update_btn)
        buttons.addStretch(1)
        delete_btn = QPushButton("Удалить")
        delete_btn.setObjectName("danger")
        delete_btn.clicked.connect(lambda _=False, p=profile: self._profile_delete(p))
        buttons.addWidget(delete_btn)
        for button in (delete_btn, connect_btn):
            button.setEnabled(self.c.state not in ("connecting", "disconnecting"))
        card.layout.addLayout(buttons)
        return card

    def _profile_connect(self, profile: Profile) -> None:
        if self.c.state == "connected" and self.c.active_id == profile.id:
            self.c.disconnect()
        else:
            self.c.connect(profile.id)

    def _profile_update(self, profile: Profile) -> None:
        self._append_log("app", f"Обновляю профиль «{profile.name}»…")

        def done(_result) -> None:
            self._append_log("app", f"Профиль «{profile.name}» обновлён")
            self._rebuild_profiles()
            self._refresh_profiles_combo()
            if self.c.state == "connected" and self.c.active_id == profile.id:
                self._append_log("app", "Переподключите профиль, чтобы применить изменения")

        def failed(message: str) -> None:
            self._append_log("app", f"Не удалось обновить «{profile.name}»: {message}")
            QMessageBox.warning(self, "Астрал", f"Не удалось обновить профиль:\n{message}")

        self.c._run_task(lambda: self.c.store.update(profile.id), done, failed)

    def _profile_delete(self, profile: Profile) -> None:
        answer = QMessageBox.question(
            self,
            "Удалить профиль?",
            f"Удалить профиль «{profile.name}»?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        if self.c.state == "connected" and self.c.active_id == profile.id:
            self.c.disconnect()
        self.c.store.delete(profile.id)
        if self.c.settings.get("active_profile") == profile.id:
            self.c.settings.set("active_profile", "")
            self.c.settings.save()
            self.c.active_id = ""
        self.c.profilesChanged.emit()

    def _open_add_menu(self) -> None:
        menu = QMenu()
        sub_action = menu.addAction("Подписка по ссылке…")
        file_action = menu.addAction("Из файла…")
        vk_action = menu.addAction("VK-туннель")
        source = self.sender()
        if not isinstance(source, QPushButton):
            source = self.add_profile_btn
        chosen = menu.exec_(source.mapToGlobal(source.rect().bottomLeft()))
        if chosen is None:
            return
        if chosen == sub_action:
            self._add_subscription()
        elif chosen == file_action:
            self._add_file()
        elif chosen == vk_action:
            self.c.store.ensure_vk_profile()
            self.c.profilesChanged.emit()
            self._show_page(2)

    def _add_subscription(self) -> None:
        url, ok = QInputDialog.getText(
            self, "Новая подписка", "Ссылка на подписку (3x-ui /sub или /clash):"
        )
        url = url.strip()
        if not ok or not url:
            return
        name, ok = QInputDialog.getText(
            self, "Новая подписка", "Название профиля:", text="Подписка"
        )
        if not ok:
            return
        name = name.strip() or "Подписка"
        self._append_log("app", f"Загружаю подписку «{name}»…")

        def done(profile: Profile) -> None:
            self._append_log(
                "app", f"Подписка «{profile.name}» добавлена: серверов {profile.proxies_count}"
            )
            self.c.profilesChanged.emit()

        def failed(message: str) -> None:
            self._append_log("app", f"Подписка не добавлена: {message}")
            QMessageBox.warning(self, "Астрал", f"Не удалось добавить подписку:\n{message}")

        self.c._run_task(lambda: self.c.store.add_subscription(name, url), done, failed)

    def _add_file(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Выберите файл профиля", str(Path.home()), "Clash/подписка (*.yaml *.yml *.txt);;Все файлы (*)"
        )
        if not path:
            return
        self._append_log("app", f"Читаю профиль из файла {path}…")

        def done(profile: Profile) -> None:
            self._append_log("app", f"Профиль «{profile.name}» добавлен: серверов {profile.proxies_count}")
            self.c.profilesChanged.emit()

        def failed(message: str) -> None:
            self._append_log("app", f"Файл не добавлен: {message}")
            QMessageBox.warning(self, "Астрал", f"Не удалось добавить профиль:\n{message}")

        self.c._run_task(lambda: self.c.store.add_file(path), done, failed)

    def _profiles_changed(self):
        profiles = self.c.store.all()
        if profiles and not self.c.store.get(self.c.active_id) and self.c.state in ("idle", "error"):
            self.c.active_id = profiles[0].id
            self.c.settings.set("active_profile", self.c.active_id)
            self.c.settings.save()
        self._on_state()

    def _refresh_profiles_combo(self):
        combo = self.profile_combo
        combo.clear()
        for profile in self.c.store.all():
            combo.addItem(profile.name, profile.id)
        combo.setEnabled(bool(combo.count()) and self.c.state not in ("connecting", "disconnecting"))
        if not combo.count():
            combo.addItem("Нет профилей")
        combo.setCurrentIndex(max(0, combo.findData(self.c.active_id)))
        combo.setToolTip(combo.currentText())

    def _choose_profile(self, profile_id: str) -> None:
        if self.c.state == "connected":
            if self.c.active_id != profile_id:
                self.c.connect(profile_id)
            else:
                self._refresh_profiles_combo()
            return
        if self.c.state in ("connecting", "disconnecting"):
            self._refresh_profiles_combo()
            return
        self.c.active_id = profile_id
        self.c.settings.set("active_profile", profile_id)
        self.c.settings.save()
        self._on_state()

    # ================================================================== #
    # VK-туннель
    # ================================================================== #
    def _vk_open(self) -> None:
        QDesktopServices.openUrl(QUrl(util.VK_LOGIN_URL))
        self._append_log(
            "app", "Открыт vk.ru в браузере. Войдите в аккаунт VK."
        )

    def _vk_paste(self) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self,
            "Cookies VK",
            "Вставьте cookies (Header String или JSON из Cookie-Editor):",
            "",
        )
        if ok and text.strip():
            self.c.set_cookies_text(text)

    def _vk_connect(self) -> None:
        profile = self.c.store.ensure_vk_profile()
        if self.c.state == "connected" and self.c.active_id == profile.id:
            self.c.disconnect()
        else:
            self.c.connect(profile.id)

    def _vk_manual_toggled(self, checked: bool) -> None:
        self.c.settings.set("vk_use_manual_link", bool(checked))
        self.c.settings.save()
        self._show_manual_link(checked)

    def _show_manual_link(self, checked):
        self.vk_manual_edit.setVisible(checked)
        self.link_hint.setText(
            "Вставьте ссылку на звонок из чата с ботом." if checked else
            "При подключении Астрал подпишет ваш аккаунт на сообщество lazar и отправит боту /connect."
        )

    def _vk_manual_saved(self) -> None:
        self.c.settings.set("vk_manual_link", self.vk_manual_edit.text().strip())
        self.c.settings.save()

    def _refresh_vk_labels(self) -> None:
        has_cookies = bool(str(self.c.settings.get("vk_cookies", "") or "").strip())
        if has_cookies:
            self.vk_cookies_label.setText("Cookies VK: получены ✓")
            self.vk_cookies_label.setStyleSheet(f"color: {theme.GREEN};")
        else:
            self.vk_cookies_label.setText("Cookies VK: не заданы")
            self.vk_cookies_label.setStyleSheet(f"color: {theme.MUTED};")
        self.vk_clear_btn.setEnabled(has_cookies)
        self.vk_check_btn.setEnabled(has_cookies)

        active_vk = self.c.state == "connected" and self.c.active_id == VK_PROFILE_ID
        self.vk_connect_btn.setText("Отключить VK-туннель" if active_vk else "Подключить VK-туннель")
        self.vk_connect_btn.setEnabled(self.c.state not in ("connecting", "disconnecting"))

    def _on_vk_cookies(self, ok: bool, message: str) -> None:
        self._refresh_vk_labels()
        self._append_log("app", f"Cookies VK: {message}")
        if not ok and message:
            QMessageBox.warning(self, "Астрал", message)

    def _on_joiner_status(self, status: str, detail: str) -> None:
        text = {
            "READY": "Джойнер готов",
            "CONNECTING": "Подключаюсь к звонку…",
            "TUNNEL_CONNECTED": "Туннель подключён ✓",
            "TUNNEL_LOST": "Туннель потерян, переподключаюсь…",
            "CAPTCHA": f"Нужна капча VK: {detail}",
            "ERROR": f"Ошибка джойнера: {detail}",
        }.get(status, f"{status} {detail}".strip())
        self.vk_status_label.setText(text)
        color = {
            "TUNNEL_CONNECTED": theme.GREEN,
            "ERROR": theme.RED,
            "CAPTCHA": theme.AMBER,
        }.get(status, theme.MUTED)
        self.vk_status_label.setStyleSheet(f"color: {color};")

    def _on_captcha(self, url: str) -> None:
        if url.startswith("http"):
            QDesktopServices.openUrl(QUrl(url))
        self._append_log("app", f"Откройте капчу VK: {url}")

    # ================================================================== #
    # Настройки
    # ================================================================== #
    def _load_proxy_settings(self, s) -> None:
        self.mixed_spin.setValue(clamp_port(s.get("mixed_port"), util.DEFAULT_MIXED_PORT))
        self.controller_spin.setValue(
            clamp_port(s.get("controller_port"), util.DEFAULT_CONTROLLER_PORT)
        )
        mode_index = self.mode_combo.findData(s.get("mode", "rule"))
        self.mode_combo.setCurrentIndex(max(0, mode_index))
        level_index = self.log_combo.findData(s.get("log_level", "info"))
        self.log_combo.setCurrentIndex(max(0, level_index))
        self.exclude_edit.setText(str(s.get("exclude_patterns", "")))
        self.exclude_edit.setCursorPosition(0)
        self.geoip_check.setChecked(bool(s.get("geoip_enabled", True)))
        self.allow_lan_check.setChecked(bool(s.get("allow_lan", False)))

    def _load_settings_into_form(self) -> None:
        s = self.c.settings
        self._load_proxy_settings(s)
        self.tray_check.setChecked(bool(s.get("minimize_to_tray", True)))
        self.autostart_check.setChecked(autostart.is_enabled())
        self.auto_connect_check.setChecked(bool(s.get("auto_connect", False)))
        self.vk_manual_check.setChecked(bool(s.get("vk_use_manual_link", False)))
        self.vk_manual_edit.setText(str(s.get("vk_manual_link", "") or ""))
        self._show_manual_link(self.vk_manual_check.isChecked())

    def _on_autostart_toggled(self, checked: bool) -> None:
        if checked:
            self.auto_connect_check.setChecked(True)

    def _save_settings(self) -> None:
        s = self.c.settings
        mixed = clamp_port(self.mixed_spin.value(), util.DEFAULT_MIXED_PORT)
        controller = clamp_port(self.controller_spin.value(), util.DEFAULT_CONTROLLER_PORT)
        if s.get("vpn"):
            self._load_proxy_settings(s)
            mixed = self.mixed_spin.value()
            controller = self.controller_spin.value()
        if mixed == controller:
            QMessageBox.warning(
                self, "Астрал", "Порты локального прокси и API управления должны различаться."
            )
            return
        allow_lan = self.allow_lan_check.isChecked()
        if allow_lan and not bool(s.get("allow_lan", False)):
            answer = QMessageBox.warning(
                self,
                "Астрал",
                "Прокси станет доступен всем устройствам в локальной сети без пароля — "
                "любой в сети сможет использовать ваше подключение.\n\nВключить?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                self.allow_lan_check.setChecked(False)
                allow_lan = False
        s.set("mixed_port", mixed)
        s.set("controller_port", controller)
        s.set("mode", self.mode_combo.currentData() or "rule")
        s.set("log_level", self.log_combo.currentData() or "info")
        s.set("exclude_patterns", self.exclude_edit.text().strip())
        s.set("geoip_enabled", self.geoip_check.isChecked())
        s.set("minimize_to_tray", self.tray_check.isChecked())
        s.set("auto_connect", self.auto_connect_check.isChecked())
        s.set("auto_update", self.updates.auto.isChecked())
        s.set("allow_lan", allow_lan)
        want_autostart = self.autostart_check.isChecked()
        try:
            autostart.sync(want_autostart)
        except OSError as exc:
            QMessageBox.warning(self, "Астрал", f"Не удалось изменить автозапуск:\n{exc}")
            want_autostart = autostart.is_enabled()
            self.autostart_check.setChecked(want_autostart)
        s.set("autostart", want_autostart)
        s.save()
        self.settings_save_btn.setText(" Сохранено")
        QTimer.singleShot(1700, lambda: self.settings_save_btn.setText(" Сохранить"))
        self._append_log("app", "Настройки сохранены")
        self._on_state()
        if self.c.state == "connected" and not s.get("vpn"):
            self._append_log("app", "Перезапускаю ядро с новыми настройками…")
            self.c.apply_settings()

    # ================================================================== #
    # Логи
    # ================================================================== #
    def _append_log(self, source: str, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        for line in str(text).splitlines() or [""]:
            entry = f"[{stamp}] {source}: {line}"
            self.log_lines.append(entry)
            if self.log_search.text().casefold() in entry.casefold():
                self.log_view.appendPlainText(entry)

    def _clear_log(self):
        self.log_lines.clear()
        self.log_view.clear()

    def _filter_log(self, text):
        query = text.casefold()
        self.log_view.setPlainText("\n".join(line for line in self.log_lines if query in line.casefold()))
        self.log_view.setPlaceholderText("Совпадений нет" if query else "Здесь появятся события подключения и сообщения ядра.")
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())
