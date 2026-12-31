"""
Alt+Tab: a window list in the middle of the screen, replacing KDE's switcher (which can close windows and can be left open). It never takes focus; the launcher drives it from the "tab", "backtab", "alt_up", "close" and "cancel" commands of kiosk.shortcuts, and from the mouse.
"""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QFrame, QGridLayout, QLabel, QToolButton, QVBoxLayout, QWidget

SHOW_DELAY = 120  # ms; a quick Alt+Tab switches without flashing the window
COLUMNS = 6


class Card(QFrame):
    # One window in the list: icon, title and a close button
    def __init__(self, switcher, index, win):
        super().__init__()
        self.setObjectName("win")
        self.setFixedSize(150, 142)
        self.switcher, self.index = switcher, index
        col = QVBoxLayout(self)
        col.setContentsMargins(8, 18, 8, 10)
        icon = QLabel()
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix = QPixmap.fromImage(win.image) if win.image else QPixmap()
        if pix.isNull():
            theme = next((QIcon.fromTheme(c) for c in sorted(win.cls) if QIcon.hasThemeIcon(c)), None)
            pix = (theme or QIcon.fromTheme("application-x-executable")).pixmap(64, 64)
        if not pix.isNull():
            icon.setPixmap(pix.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        label = QLabel(self.fontMetrics().elidedText(win.title, Qt.TextElideMode.ElideRight, 132))
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(icon, 1)
        col.addWidget(label)
        stop = QToolButton(self)
        stop.setObjectName("stop")
        stop.setText("×")
        stop.setToolTip("Close window")
        stop.setFixedSize(30, 30)
        stop.move(self.width() - 36, 6)
        stop.clicked.connect(lambda: switcher.close_window(self.index))

    def mousePressEvent(self, event):
        self.switcher.select(self.index)
        self.switcher.commit()


class Switcher(QWidget):
    def __init__(self, launcher):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.launcher = launcher
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(launcher.theme.style)
        self.setWindowTitle("kiosk_launcher switcher")
        self.wins, self.index, self.active, self.cards = [], 0, False, []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("card")
        outer.addWidget(card)
        col = QVBoxLayout(card)
        col.setContentsMargins(26, 24, 26, 22)
        col.setSpacing(16)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        col.addLayout(self.grid)
        self.caption = QLabel()
        self.caption.setObjectName("title")
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.caption)
        self.poll = QTimer(self, interval=40, timeout=self.check_alt)
        self.delay = QTimer(self, interval=SHOW_DELAY, singleShot=True, timeout=self.display)

    def step(self, delta):
        # Alt+Tab (delta 1) or Alt+Shift+Tab (-1): start a sequence or move the selection
        if not self.active:
            self.wins = self.launcher.x.clients(icons=True)
            if not self.wins:
                return
            self.active, self.index = True, 0
            self.delay.start()
            self.poll.start()
        self.select((self.index + delta) % len(self.wins))

    def toggle(self):
        # The top right button: the same list as Alt+Tab, kept open until a window is picked
        if self.active:
            return self.finish()
        self.wins = self.launcher.x.clients(icons=True)
        if self.wins:
            self.active, self.index = True, 0
            self.display()

    def select(self, index):
        self.index = index
        for i, card in enumerate(self.cards):
            card.setProperty("sel", i == index)
            card.style().unpolish(card)
            card.style().polish(card)
        if self.wins:
            self.caption.setText(self.wins[index].title)

    def display(self):
        if not self.active:
            return
        for card in self.cards:
            card.setParent(None)
            card.deleteLater()
        self.cards = [Card(self, i, w) for i, w in enumerate(self.wins)]
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // COLUMNS, i % COLUMNS)
        self.select(self.index)
        self.adjustSize()
        self.move(QApplication.primaryScreen().geometry().center() - self.rect().center())
        self.show()
        # The KDE on-screen-display window type is drawn above fullscreen windows
        self.launcher.x.set_type(int(self.winId()), "_KDE_NET_WM_WINDOW_TYPE_ON_SCREEN_DISPLAY")
        self.raise_()

    def check_alt(self):
        if self.active and not self.launcher.x.alt_held():
            self.commit()

    def commit(self):
        if self.active and self.wins:
            self.launcher.x.activate(self.wins[self.index].id)
        self.finish()

    def finish(self):
        self.active = False
        self.poll.stop()
        self.delay.stop()
        self.hide()
        self.wins = []

    def close_window(self, index):
        self.launcher.x.close(self.wins[index].id)
        del self.wins[index]
        if not self.wins:
            return self.finish()
        self.index = min(self.index, len(self.wins) - 1)
        self.display()

    def close_selected(self):
        if self.active and self.wins:
            self.close_window(self.index)
