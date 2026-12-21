"""An application tile: a big button, a green dot and a close button while the application is open."""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QLabel, QToolButton, QWidget

from kiosk.launcher.icons import make_icon

TILE = QSize(204, 188)
ICON = QSize(88, 88)


class Tile(QWidget):
    def __init__(self, launcher, entry):
        super().__init__()
        self.entry, self.pids, self.running = entry, set(), False
        self.setFixedSize(TILE)
        self.main = QToolButton(self)
        self.main.setObjectName("tile")
        self.main.setText(entry.name)
        self.main.setIcon(make_icon(entry.icon))
        self.main.setIconSize(ICON)
        self.main.setGeometry(0, 0, TILE.width(), TILE.height())
        self.main.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.main.clicked.connect(lambda: launcher.start_app(self))
        self.dot = QLabel(self)
        self.dot.setObjectName("dot")
        self.dot.setGeometry(18, 18, 10, 10)
        self.dot.hide()
        self.stop = QToolButton(self)
        self.stop.setObjectName("stop")
        self.stop.setText("×")
        self.stop.setToolTip("Close the application")
        self.stop.setGeometry(TILE.width() - 42, 10, 30, 30)
        self.stop.clicked.connect(lambda: launcher.stop_app(self))
        self.stop.hide()

    def set_running(self, running):
        self.running = running
        self.dot.setVisible(running)
        self.stop.setVisible(running)
