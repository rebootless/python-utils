"""Admin panel: password step (when a password is set), then maintenance actions."""

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QStackedLayout, QVBoxLayout, QWidget

from kiosk import password
from kiosk.launcher.widgets.popup import Popup
from kiosk.shortcuts import control

RESTART = 75  # exit code that makes the supervisor start the launcher again


class AdminPanel(Popup):
    def __init__(self, launcher):
        super().__init__(launcher, "Admin panel")
        self.stack = QStackedLayout()
        self.body.addLayout(self.stack)
        lock = QWidget()
        box = QVBoxLayout(lock)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Admin password")
        self.password.setMinimumWidth(340)
        self.error = QLabel()
        self.error.setObjectName("warn")
        unlock = QPushButton("Unlock")
        unlock.clicked.connect(self.unlock)
        self.password.returnPressed.connect(self.unlock)
        for w in (self.password, self.error, unlock):
            box.addWidget(w)
        self.stack.addWidget(lock)
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        col.addWidget(self.status)
        self.block_btn = QPushButton()
        self.block_btn.clicked.connect(self.toggle_shortcuts)
        restart = QPushButton("Restart launcher (reload config)")
        restart.clicked.connect(lambda: QApplication.exit(RESTART))
        quit_btn = QPushButton("Quit launcher and release shortcuts")
        quit_btn.setObjectName("danger")
        quit_btn.clicked.connect(self.quit)
        for w in (self.block_btn, restart, quit_btn):
            col.addWidget(w)
        self.stack.addWidget(page)

    def present(self):
        locked = password.is_set()
        self.password.clear()
        self.error.clear()
        self.stack.setCurrentIndex(0 if locked else 1)
        self.refresh()
        super().present()
        (self.password if locked else self.block_btn).setFocus()

    def unlock(self):
        if password.verify(self.password.text()):
            self.stack.setCurrentIndex(1)
            self.refresh()
        else:
            self.password.clear()
            self.error.setText("Wrong password")
            self.password.setEnabled(False)
            QTimer.singleShot(1000, lambda: (self.password.setEnabled(True), self.password.setFocus()))

    def refresh(self):
        pw = "set" if password.is_set() else "NOT set (run kiosk_launcher --set-admin-password)"
        blocked = bool(control.running())
        self.status.setText(f"Config: {self.launcher.config_path}\n"
                            f"Shortcuts: {'blocked' if blocked else 'released'}\nAdmin password: {pw}")
        self.block_btn.setText("Release shortcuts" if blocked else "Block shortcuts")
        self.adjustSize()

    def toggle_shortcuts(self):
        control.run("--restore" if control.running() else "--block")
        self.refresh()

    def quit(self):
        control.run("--restore")
        QApplication.exit(0)
