"""Icons for buttons: a theme icon name or a path to an image."""

import os

from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap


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
