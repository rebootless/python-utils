"""Ctrl+Alt+Del window: every [[power]] button, with a Yes/Cancel step for confirm = true."""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedLayout,
                             QToolButton, QVBoxLayout, QWidget)

from kiosk.launcher.icons import make_icon, tint
from kiosk.launcher.widgets.popup import Popup


class PowerPanel(Popup):
    def __init__(self, launcher):
        super().__init__(launcher, "Power")
        self.stack = QStackedLayout()
        self.body.addLayout(self.stack)
        page = QWidget()
        self.grid = QGridLayout(page)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        self.stack.addWidget(page)
        ask = QWidget()
        box = QVBoxLayout(ask)
        self.question = QLabel()
        self.question.setObjectName("title")
        self.question.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row = QHBoxLayout()
        self.yes, no = QPushButton("Yes"), QPushButton("Cancel")
        self.yes.setObjectName("danger")
        no.clicked.connect(self.hide)
        row.addStretch(1)
        row.addWidget(no)
        row.addWidget(self.yes)
        row.addStretch(1)
        box.addSpacing(20)
        box.addWidget(self.question)
        box.addSpacing(20)
        box.addLayout(row)
        self.stack.addWidget(ask)
        self.yes.clicked.connect(self.confirmed)
        self.pending = None

    def present(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            w.setParent(None)
            w.deleteLater()
        for i, entry in enumerate(self.launcher.power):
            b = QToolButton()
            b.setObjectName("round")
            b.setIcon(tint(make_icon(entry.icon), self.launcher.theme["text"]))
            b.setIconSize(QSize(38, 38))
            b.setFixedSize(82, 82)
            b.setToolTip(entry.name)
            b.clicked.connect(lambda _, e=entry: self.choose(e))
            label = QLabel(entry.name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell = QVBoxLayout()
            cell.setSpacing(8)
            cell.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            cell.addWidget(label)
            holder = QWidget()
            holder.setFixedWidth(120)
            holder.setLayout(cell)
            self.grid.addWidget(holder, i // 3, i % 3)
        if not self.launcher.power:
            note = QLabel("No power buttons are configured.")
            note.setObjectName("muted")
            self.grid.addWidget(note, 0, 0)
        self.stack.setCurrentIndex(0)
        super().present()

    def choose(self, entry):
        if entry.confirm:
            self.pending = entry
            self.question.setText(f"{entry.name}?")
            self.stack.setCurrentIndex(1)
            self.yes.setFocus()
        else:
            self.hide()
            self.launcher.run_power(entry)

    def confirmed(self):
        self.hide()
        self.launcher.run_power(self.pending)
