"""Масштабируемая иллюстрация на панели подключения."""

import math
import random

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PyQt5.QtWidgets import QFrame


def gradient(brush, *stops):
    for pos, color in stops:
        brush.setColorAt(pos, QColor(color))
    return brush


def glow(p, x, y, radius, color):
    p.setPen(Qt.NoPen)
    p.setBrush(gradient(QRadialGradient(x, y, radius), (0, color), (1, "#00000000")))
    p.drawEllipse(QPointF(x, y), radius, radius)


def star(p, x, y, r):
    glow(p, x, y, r * 2.7, "#905296ff")
    path = QPainterPath(QPointF(x, y - r))
    for angle in (0, 90, 180, 270):
        a = math.radians(angle)
        path.quadTo(x, y, x + r * math.cos(a), y + r * math.sin(a))
    p.fillPath(path, QColor("#e8faff"))


class Sky(QFrame):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(232)
        self._scene = None
        self.online = False

    def set_online(self, online):
        if self.online != online:
            self.online = online
            self._scene = None
            self.update()

    def paintEvent(self, event):
        dpr = self.devicePixelRatioF()
        if (self._scene is None or self._scene.size() != self.size() * dpr
                or self._scene.devicePixelRatioF() != dpr):
            self._scene = QPixmap(self.size() * dpr)
            self._scene.setDevicePixelRatio(dpr)
            self._scene.fill(Qt.transparent)
            p = QPainter(self._scene)
            self._draw(p)
            p.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._scene)

    def _draw(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(.5, .5, w - 1, h - 1), 21, 21)
        p.setClipPath(clip)
        p.fillPath(clip, gradient(QLinearGradient(0, 0, w, h),
                                 (0, "#19284c"), (.6, "#152657"), (1, "#131939")))
        light = "#59f6d2" if self.online else "#75ceff"
        mid = "#19afa9" if self.online else "#487aff"
        back = "#185790" if self.online else "#5345c8"
        glow(p, w * .8, h * 1.08, h * 1.45, back)
        glow(p, w * .69, h * .42, h * .98, "#802b76fc")
        rng = random.Random(32)
        for _ in range(int(w * h / 425)):
            x, y = rng.random() * w, rng.random() * h
            r = rng.choice((.38, .42, .62, .78, 1.05))
            p.setBrush(QColor(193, 221, 255, rng.randint(55, 215)))
            p.drawEllipse(QPointF(x, y), r, r)
        for x, y, radius in ((.49,.22,4),(.58,.68,5),(.86,.12,3),(.94,.48,5),(.41,.82,3)):
            star(p, w * x, h * y, radius)

        # Орбиты уходят за планету и выходят на передний план.
        p.save()
        p.translate(w * .765, h * .53)
        scale = min(h / 240, w / 720)
        p.scale(scale, scale)
        p.rotate(-19)
        p.setBrush(Qt.NoBrush)
        for a, b in ((296, 83), (222, 56), (189, 40)):
            p.setPen(QPen(QColor("#42b2ceff"), .9))
            p.drawEllipse(QPointF(), a, b)
        p.setPen(Qt.NoPen)
        glow(p, -26, -48, 135, mid)
        glow(p, 0, 0, 115, light)
        p.setBrush(gradient(QRadialGradient(0, 0, 104),
                            (0, "#00ffffff"), (.72, light), (.82, mid), (1, "#003876ff")))
        p.drawEllipse(QPointF(), 104, 104)
        p.setBrush(gradient(QRadialGradient(26, 38, 129),
                            (0, "#080d23"), (.49, "#0b1030"), (.68, "#172965"),
                            (.79, "#244eac"), (.91, mid), (.97, light), (1, "#f5ffff")))
        p.drawEllipse(QPointF(), 80, 80)
        # Тонкие слои атмосферы на освещённой стороне.
        p.setBrush(Qt.NoBrush)
        for radius, color, thickness in ((80, "#7bd1ff", 1.5), (79, "#e4ffff", 2),
                                         (78, light, 1), (76, "#8879c3ff", 1)):
            p.setPen(QPen(QColor(color), thickness))
            p.drawArc(QRectF(-radius, -radius, 2 * radius, 2 * radius), 55*16, 105*16)
        p.setPen(Qt.NoPen)
        glow(p, -43, -66, 36, "#c8e8ffff")
        star(p, -43, -66, 9)
        p.setBrush(Qt.NoBrush)
        for b, width, opacity in ((40, 12, 35), (40, 5, 65), (40, 1.5, 235),
                                  (45, .8, 131), (56, .8, 110)):
            a = 222 if b == 56 else 189
            p.setPen(QPen(QColor(177, 209, 255, opacity), width))
            p.drawArc(QRectF(-a, -b, a * 2, b * 2), 180*16, 180*16)
        for x, y, r in ((-148, 25, 5), (123, -46.6, 9), (168, 36, 3.5)):
            glow(p, x, y, r * 2.3, "#994890ff")
            p.setBrush(gradient(QLinearGradient(x-r, y-r, x+r, y+r),
                                (.12, "#efffff"), (.44, light), (1, "#1c388e")))
            p.drawEllipse(QPointF(x, y), r, r)
        p.restore()
        p.fillPath(clip, gradient(QLinearGradient(0, 0, w, 0), (0, "#19274a"),
                                  (.34, "#eb172646"), (.64, "#00142242")))
        p.setPen(QPen(QColor("#443c74d3"), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(clip)
