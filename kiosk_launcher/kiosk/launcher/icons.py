"""Icons for buttons: a theme icon name or a path to an image."""

import os

from PyQt6.QtGui import QIcon


def make_icon(icon):
    fallback = QIcon.fromTheme("application-x-executable")
    if not icon:
        return fallback
    if icon.startswith(("/", "~")):
        icon = os.path.expanduser(icon)
        return QIcon(icon) if os.path.isfile(icon) else fallback
    return QIcon.fromTheme(icon, fallback)
