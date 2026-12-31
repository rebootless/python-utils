"""Wi-Fi panel: on/off switch and the list of visible networks (NetworkManager, through nmcli)."""

from PyQt6.QtCore import QProcess, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QStackedLayout,
                             QVBoxLayout, QWidget)

from kiosk.launcher import nmcli
from kiosk.launcher.icons import symbol
from kiosk.launcher.widgets.popover import Popover


class Wifi(Popover):
    changed = pyqtSignal(bool, int)  # Wi-Fi on or off, lit arcs of the connected network (0 when none)

    def __init__(self, launcher):
        super().__init__(launcher, "Wi-Fi", 400)
        self.shown, self.job, self.target, self.note = None, None, "", ""  # note: result of the last connect
        self.toggle = QPushButton("Off")
        self.toggle.setObjectName("toggle")
        self.toggle.setCheckable(True)
        self.toggle.clicked.connect(self.switch)
        self.head.addWidget(self.toggle)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)

        self.stack = QStackedLayout()
        self.body.addLayout(self.stack)
        self.rows = QVBoxLayout()
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(2)
        inner = QWidget()
        inner.setLayout(self.rows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        self.scroll = scroll
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack.addWidget(scroll)

        ask = QWidget()
        col = QVBoxLayout(ask)
        col.setContentsMargins(0, 0, 0, 0)
        self.ask_label = QLabel()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Password")
        self.password.returnPressed.connect(self.submit)
        row = QHBoxLayout()
        cancel, join = QPushButton("Cancel"), QPushButton("Connect")
        cancel.clicked.connect(self.cancel)
        join.clicked.connect(self.submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(join)
        for w in (self.ask_label, self.password):
            col.addWidget(w)
        col.addLayout(row)
        col.addStretch(1)
        self.stack.addWidget(ask)

        self.timer = QTimer(self, interval=5000, timeout=self.tick)
        self.timer.start()
        self.refresh()

    # --- Data

    def opened(self):
        self.note = ""
        self.stack.setCurrentIndex(0)
        self.refresh()
        if nmcli.enabled():
            nmcli.rescan()

    def tick(self):
        if self.job is None and self.stack.currentIndex() == 0:
            self.refresh()

    def refresh(self):
        if not nmcli.available():
            return self.show_state(False, [], "NetworkManager (nmcli) is not installed.")
        if not nmcli.has_adapter():
            return self.show_state(False, [], "No Wi-Fi adapter found.")
        if not nmcli.enabled():
            return self.show_state(False, [], "Wi-Fi is off.")
        nets = nmcli.networks()
        self.show_state(True, nets, "" if nets else "Scanning for networks...")

    def show_state(self, on, nets, message):
        active = next((n for n in nets if n["active"]), None)
        self.changed.emit(on, nmcli.level(active["signal"]) if active else 0)
        usable = nmcli.available() and nmcli.has_adapter()
        self.toggle.setEnabled(usable)
        self.toggle.setChecked(on)
        self.toggle.setText("On" if on else "Off")
        if self.job is None:
            text = self.note or message
            self.status.setText(text)
            self.status.setVisible(bool(text))
        signature = [(n["ssid"], n["signal"], n["active"]) for n in nets]
        if signature == self.shown:
            return
        self.shown = signature
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        saved = nmcli.saved() if nets else set()
        for n in nets:
            b = QPushButton(n["ssid"] + ("   (connected)" if n["active"] else ""))
            b.setObjectName("net")
            b.setProperty("active", n["active"])
            b.setIcon(symbol("wifi", self.launcher.theme["text"], 40, nmcli.level(n["signal"]), n["secure"]))
            b.setIconSize(QSize(22, 22))
            b.clicked.connect(lambda _, n=n, known=n["ssid"] in saved: self.pick(n, known))
            self.rows.addWidget(b)
        self.rows.addStretch(1)
        self.scroll.setFixedHeight(min(264, max(48, len(nets) * 42 + 4)))
        self.adjustSize()

    # --- Actions

    def switch(self, on):
        nmcli.set_enabled(on)
        self.note = ""
        self.status.setText("Scanning for networks..." if on else "")
        self.shown = None
        QTimer.singleShot(1200, self.refresh)

    def pick(self, net, known):
        if net["active"]:
            return
        if net["secure"] and not known:
            self.target = net["ssid"]
            self.ask_label.setText(f"Password for {net['ssid']}")
            self.password.clear()
            self.stack.setCurrentIndex(1)
            self.password.setFocus()
        else:
            self.connect(net["ssid"], None)

    def cancel(self):
        self.stack.setCurrentIndex(0)

    def submit(self):
        secret = self.password.text()
        self.password.clear()
        self.stack.setCurrentIndex(0)
        if secret:
            self.connect(self.target, secret)

    def connect(self, ssid, secret):
        # A saved or open network is joined directly; a new secured one gets its password on stdin
        if self.job is not None:
            return
        job = QProcess(self)
        args = ["--ask", "device", "wifi", "connect", ssid] if secret else ["device", "wifi", "connect", ssid]
        job.finished.connect(lambda code, _status, s=ssid: self.joined(s, code))
        self.job = job
        self.note = ""
        self.status.setText(f"Connecting to {ssid}...")
        self.status.setVisible(True)
        if secret:
            job.started.connect(lambda: (job.write((secret + "\n").encode()), job.closeWriteChannel()))
        job.start("nmcli", args)

    def joined(self, ssid, code):
        job, self.job = self.job, None
        if code == 0:
            result = f"Connected to {ssid}."
        else:
            lines = bytes(job.readAllStandardError()).decode(errors="replace").strip().splitlines()
            lines = lines or bytes(job.readAllStandardOutput()).decode(errors="replace").strip().splitlines()
            result = (lines[-1] if lines else "Could not connect.").removeprefix("Error: ")
        job.deleteLater()
        self.note, self.shown = result, None
        self.refresh()
