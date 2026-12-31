"""Base class of the small panels that drop down from the buttons in the top right corner."""

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class Popover(QFrame):
    # A card inside the launcher window (not a separate window), anchored under a button.
    # Subclasses add their widgets to self.body; self.head takes extra widgets next to the title.
    def __init__(self, launcher, title, width):
        super().__init__(launcher)
        self.launcher = launcher
        self.setObjectName("popover")
        self.setFixedWidth(width)
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 16, 20, 18)
        col.setSpacing(12)
        self.head = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("title")
        self.head.addWidget(label)
        self.head.addStretch(1)
        col.addLayout(self.head)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        col.addLayout(self.body)
        self.hide()

    def opened(self):
        # Called right before the panel is shown; subclasses refresh their data here
        pass

    def open_under(self, button):
        self.opened()
        self.adjustSize()
        corner = button.mapTo(self.launcher, QPoint(button.width(), button.height()))
        self.move(max(8, corner.x() - self.width()), corner.y() + 10)
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        event.accept()  # a click on the panel must not reach the launcher, which closes panels
