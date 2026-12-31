"""Icons for buttons: a theme icon name or a path to an image."""

import os

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def make_icon(icon):
    fallback = QIcon.fromTheme("application-x-executable")
    if not icon:
        return fallback
    if icon.startswith(("/", "~")):
        icon = os.path.expanduser(icon)
        return QIcon(icon) if os.path.isfile(icon) else fallback
    return QIcon.fromTheme(icon, fallback)


def tint(icon, color, size=64):
    # Repaint every opaque pixel of an icon with one color (makes dark symbolic icons light)
    pix = icon.pixmap(size, size)
    if pix.isNull():
        return icon
    out = QPixmap(pix.size())
    out.fill(QColor(0, 0, 0, 0))
    painter = QPainter(out)
    painter.drawPixmap(0, 0, pix)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(out.rect(), QColor(color))
    painter.end()
    return QIcon(out)


def symbol(kind, color, size=48, level=3, lock=False, slash=False):
    # Drawn icons that need no icon theme: "speaker", "wifi" (level = lit arcs, 0-3), "windows", "power"
    pix = QPixmap(size, size)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    pen = QPen(c, size * 0.075)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    if kind == "speaker":
        body = QPainterPath()
        for i, (x, y) in enumerate(((.16, .40), (.30, .40), (.48, .24), (.48, .76), (.30, .60), (.16, .60))):
            (body.moveTo if i == 0 else body.lineTo)(QPointF(x * size, y * size))
        body.closeSubpath()
        p.setBrush(c)
        p.drawPath(body)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for r in (.17, .31):
            p.drawArc(QRectF((.48 - r * .35) * size, (.5 - r) * size, r * 2 * .9 * size, r * 2 * size),
                      -50 * 16, 100 * 16)
    elif kind == "windows":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(size * .16, size * .16, size * .50, size * .42), size * .08, size * .08)
        p.drawRoundedRect(QRectF(size * .34, size * .42, size * .50, size * .42), size * .08, size * .08)
    elif kind == "power":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(size * .22, size * .24, size * .56, size * .56), 120 * 16, 300 * 16)
        p.drawLine(QPointF(size * .5, size * .14), QPointF(size * .5, size * .48))
    else:
        cx, cy = size * .5, size * .78
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), size * .055, size * .055)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, r in enumerate((.20, .36, .52)):
            faded = QColor(c)
            faded.setAlphaF(1.0 if i < level else 0.28)
            p.setPen(QPen(faded, size * .075, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(cx - r * size, cy - r * size, 2 * r * size, 2 * r * size), 45 * 16, 90 * 16)
        if lock:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(size * .64, size * .62, size * .28, size * .22), 2, 2)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(c, size * .05))
            p.drawArc(QRectF(size * .69, size * .48, size * .18, size * .2), 0, 180 * 16)
    if slash:
        p.setPen(QPen(c, size * .085, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(size * .2, size * .84), QPointF(size * .82, size * .16))
    p.end()
    return QIcon(pix)
