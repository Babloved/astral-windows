"""Общие элементы интерфейса и векторные значки."""

from __future__ import annotations

from PyQt5.QtCore import QByteArray, QRectF, Qt, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QLabel, QListView, QPushButton, QVBoxLayout,
    QStyle, QStyleOptionComboBox, QStylePainter,
)
from . import theme

# Координаты в сетке 24 × 24. Значки рисуем в двойном разрешении.
_PATHS = {
    "home": "M3 10L12 3 21 10V19Q21 21 19 21H15V14H9V21H5Q3 21 3 19Z",
    "layers": "M2 7L12 2 22 7 12 12Z M2 12L12 17 22 12 M2 17L12 22 22 17",
    "video": "M5 5H13Q16 5 16 8V16Q16 19 13 19H5Q2 19 2 16V8Q2 5 5 5Z M16 10L22 6V18L16 14",
    "settings": "M3 6H7M11 6H21M3 18H13M17 18H21 M7 6A2 2 0 1 0 11 6A2 2 0 1 0 7 6 M13 18A2 2 0 1 0 17 18A2 2 0 1 0 13 18 M3 12H12M16 12H21M12 12A2 2 0 1 0 16 12A2 2 0 1 0 12 12",
    "log": "M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3Z M7 8L10 11 7 14 M12 15H17",
    "download": "M12 3V15M7 10L12 15 17 10 M4 16V19Q4 21 6 21H18Q20 21 20 19V16",
    "server": "M5 3H19Q21 3 21 5V8Q21 10 19 10H5Q3 10 3 8V5Q3 3 5 3Z M5 14H19Q21 14 21 16V19Q21 21 19 21H5Q3 21 3 19V16Q3 14 5 14Z M7 6.5H8M7 17.5H8",
    "globe": "M2 12A10 10 0 1 0 22 12A10 10 0 1 0 2 12 M2 12H22M12 2C6 7 6 17 12 22C18 17 18 7 12 2Z",
    "power": "M12 2V12 M6 5.6A9 9 0 1 0 18 5.6",
    "copy": "M11 8H19Q21 8 21 10V19Q21 21 19 21H11Q9 21 9 19V10Q9 8 11 8Z M5 16Q3 16 3 14V5Q3 3 5 3H14Q16 3 16 5",
    "check": "M4 13L9 18 20 6",
    "plus": "M12 5V19 M5 12H19",
    "pulse": "M2 12H6L10 3 14 21 18 12H22",
    "down": "M6 9L12 15 18 9",
    "routes": "M3 6H16M13 3L16 6 13 9 M21 18H8M11 15L8 18 11 21",
    "trash": "M3 6H21M9 6V3H15V6 M6 6L7 21H17L18 6 M10 10V17M14 10V17",
    "time": "M2 12A10 10 0 1 0 22 12A10 10 0 1 0 2 12 M12 6V12L16 14",
}


def icon(name: str, color: str = "#b5c7e9") -> QIcon:
    result = QIcon()
    for shade, state in ((color, QIcon.Off), ("#91b6ff", QIcon.On)):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
               f'<path fill="none" stroke="{shade}" stroke-width="1.85" '
               f'stroke-linejoin="round" stroke-linecap="round" d="{_PATHS[name]}"/></svg>')
        pix = QPixmap(48, 48)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        QSvgRenderer(QByteArray(svg.encode())).render(painter)
        painter.end()
        pix.setDevicePixelRatio(2)
        result.addPixmap(pix, QIcon.Normal, state)
    return result


def label(text: str, role: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def action(text: str, glyph: str, role: str = "") -> QPushButton:
    button = QPushButton(" " + text)
    button.setObjectName(role)
    button.setCursor(Qt.PointingHandCursor)
    button.setIcon(icon(glyph, "#ffffff" if role in ("primary", "connect") else "#acbfde"))
    button.setIconSize(QSize(18, 18))
    return button


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    return line


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(21, 19, 21, 19)
        self.layout.setSpacing(13)


class Select(QComboBox):
    def __init__(self):
        super().__init__()
        self.setView(QListView())
        self.setSizeAdjustPolicy(self.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(4)
        self.setCursor(Qt.PointingHandCursor)
        self.arrow = icon("down")
        self.currentTextChanged.connect(self.setToolTip)

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.fontMetrics().elidedText(
            self.currentText(), Qt.ElideRight, max(0, self.width() - 49)
        )
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)
        self.arrow.paint(painter, self.width() - 29, (self.height() - 16) // 2, 16, 16)

    def wheelEvent(self, event):
        # Прокрутка страницы не должна менять профиль.
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


class Switch(QCheckBox):
    """Переключатель со штатным вводом с клавиатуры и сигналами QCheckBox."""

    def __init__(self, text):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(hint.width() + 26, max(28, hint.height()))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, (self.height() - 20) / 2, 36, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.ACCENT if self.isChecked() else "#37455e"))
        p.drawRoundedRect(r, 10, 10)
        p.setBrush(QColor("#ffffff" if self.isChecked() else "#bbc8de"))
        p.drawEllipse(r.adjusted(19 if self.isChecked() else 3, 3,
                                 -3 if self.isChecked() else -19, -3))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor("#a8c9ff"))
            p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 12, 12)
        p.setPen(QColor(theme.TEXT if self.isEnabled() else theme.MUTED))
        p.drawText(self.rect().adjusted(49, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())

    def hitButton(self, pos):
        return self.rect().contains(pos)
