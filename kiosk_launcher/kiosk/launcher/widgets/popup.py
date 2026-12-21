"""Base class of the centered popup windows (power, admin panel)."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget


class Popup(QWidget):
    # A centered card above everything else, with a title and a close button.
    # Subclasses add their widgets to self.body and call super().present() to show it.
    def __init__(self, launcher, title):
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.launcher = launcher
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(launcher.theme.style)
        self.setWindowTitle(f"kiosk_launcher {title}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("card")
        outer.addWidget(card)
        self.body = QVBoxLayout(card)
        self.body.setContentsMargins(32, 24, 32, 28)
        self.body.setSpacing(18)
        head = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("title")
        close = QToolButton()
        close.setObjectName("close")
        close.setText("×")
        close.setFixedSize(30, 30)
        close.setToolTip("Close (Esc)")
        close.clicked.connect(self.hide)
        head.addWidget(label)
        head.addStretch(1)
        head.addWidget(close)
        self.body.addLayout(head)

    def present(self):
        self.adjustSize()
        self.move(QApplication.primaryScreen().geometry().center() - self.rect().center())
        self.show()
        self.raise_()
        self.activateWindow()
        self.launcher.x.activate(int(self.winId()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
