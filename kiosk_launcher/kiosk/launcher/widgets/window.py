"""The main fullscreen window: clock, application tiles, audio, notes. Owns the popups."""

import os
import shlex
import signal
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QProcess, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QKeySequence, QLinearGradient, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QToolButton, QVBoxLayout,
                             QWidget)

from kiosk import paths
from kiosk.launcher.icons import symbol
from kiosk.launcher.watchdog import Watchdog
from kiosk.launcher.widgets.admin_panel import AdminPanel
from kiosk.launcher.widgets.audio import Audio
from kiosk.launcher.widgets.notes import notes_box
from kiosk.launcher.widgets.power_panel import PowerPanel
from kiosk.launcher.widgets.switcher import Switcher
from kiosk.launcher.widgets.tile import TILE, Tile
from kiosk.launcher.widgets.wifi import Wifi
from kiosk.launcher.xwin import X
from kiosk.shortcuts import control


class Launcher(QWidget):
    def __init__(self, conf, apps, power, audio, wifi, theme, config_path):
        super().__init__()
        self.audio, self.wifi, self.theme = None, None, theme
        self.popovers = []
        self.power, self.config_path = power, config_path
        self.x = X()
        self.setWindowTitle("Kiosk Launcher")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(theme.style)
        self.wallpaper = QPixmap(os.path.expanduser(conf["wallpaper"]))
        self.scaled = (None, None)

        root = QVBoxLayout(self)
        root.setContentsMargins(64, 40, 64, 36)
        top = QHBoxLayout()
        stamp = QVBoxLayout()
        stamp.setSpacing(0)
        self.clock, self.date = QLabel(), QLabel()
        self.clock.setObjectName("clock")
        self.date.setObjectName("date")
        stamp.addWidget(self.clock)
        stamp.addWidget(self.date)
        top.addLayout(stamp)
        top.addStretch(1)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        top.addLayout(buttons, 0)
        top.setAlignment(buttons, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(24)
        grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cols = max(1, (QApplication.primaryScreen().size().width() - 200) // (TILE.width() + 24))
        self.tiles = [Tile(self, e) for e in apps]
        for i, tile in enumerate(self.tiles):
            grid.addWidget(tile, i // cols, i % cols)
        root.addLayout(grid, 1)
        self.round_button(buttons, "windows", "Windows (Alt+Tab)", self.toggle_switcher)
        if audio:
            self.audio = Audio(self)
            self.speaker = self.bar_button(buttons, self.audio, "Sound")
            self.speaker.setIcon(symbol("speaker", theme["text"]))
        if wifi:
            self.wifi = Wifi(self)
            self.wifi_button = self.bar_button(buttons, self.wifi, "Wi-Fi")
            self.wifi.changed.connect(self.show_wifi)
            self.wifi.refresh()
        if power:
            self.round_button(buttons, "power", "Power (Ctrl+Alt+Del)", self.open_power)
        bar = QHBoxLayout()
        bar.addStretch(1)
        notes = [str(n) for n in conf["notes"]]
        if notes:
            bar.addLayout(notes_box(notes, theme))
        root.addLayout(bar)

        self.switcher, self.power_panel, self.admin_panel = Switcher(self), PowerPanel(self), AdminPanel(self)
        if conf["admin_shortcut"]:  # works while the launcher has focus; kiosk.shortcuts grabs it globally
            QShortcut(QKeySequence(conf["admin_shortcut"]), self, activated=self.admin_panel.present)
        keep = {Path(e.argv[0]).name for e in apps}
        self.watchdog = Watchdog([str(n) for n in conf["kill"]], keep)
        self.timers = [QTimer(self, interval=1000, timeout=self.tick),
                       QTimer(self, interval=1500, timeout=self.watchdog.scan)]
        for t in self.timers:
            t.start()
        self.tick()

    # --- Top right buttons and their panels

    def round_button(self, row, icon, tip, action):
        # A round button that runs an action (opens a window); icon is a name from icons.symbol
        button = QToolButton()
        button.setObjectName("barbtn")
        button.setFixedSize(48, 48)
        button.setIconSize(QSize(26, 26))
        button.setIcon(symbol(icon, self.theme["text"]))
        button.setToolTip(tip)
        if action:
            button.clicked.connect(action)
        row.addWidget(button)
        return button

    def toggle_switcher(self):
        was_open = self.switcher.active
        self.close_panels()
        if not was_open:
            self.switcher.toggle()

    def open_power(self):
        self.close_panels()
        self.power_panel.present()

    def bar_button(self, row, panel, tip):
        # A round button that opens a card under itself
        button = self.round_button(row, "speaker", tip, None)
        button.clicked.connect(lambda: self.toggle_panel(panel, button))
        self.popovers.append((panel, button))
        return button

    def toggle_panel(self, panel, button):
        was_open = panel.isVisible()
        self.close_panels()
        if not was_open:
            panel.open_under(button)
            button.setProperty("open", True)
            self.restyle(button)

    def close_panels(self):
        self.switcher.finish()
        for panel, button in self.popovers:
            panel.hide()
            button.setProperty("open", False)
            self.restyle(button)

    @staticmethod
    def restyle(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def show_wifi(self, on, level):
        self.wifi_button.setIcon(symbol("wifi", self.theme["text"] if on else self.theme["muted"],
                                        level=level or 3, slash=not on))

    def mousePressEvent(self, event):
        self.close_panels()  # a click on the bare background closes the open panel

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_panels()
        else:
            super().keyPressEvent(event)

    def home(self):
        # Win key: back to the launcher
        self.switcher.finish()
        self.close_panels()
        for w in (self.power_panel, self.admin_panel):
            w.hide()
        self.show()
        self.raise_()
        self.activateWindow()
        self.x.activate(int(self.winId()))

    # --- Applications

    def start_app(self, tile):
        e = tile.entry
        self.close_panels()
        if e.confirm:
            yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
            if QMessageBox.question(self, e.name, f"{e.name}?", yes | no, no) != yes:
                return
        pid = self.start(e)
        if pid:
            tile.pids.add(pid)

    def start(self, entry):
        # Run an entry as a detached process; returns its pid, 0 on failure
        started, pid = QProcess.startDetached(entry.argv[0], entry.argv[1:])
        if not started:
            print(f"error: failed to start {shlex.join(entry.argv)}", file=sys.stderr)
            return 0
        return pid

    def run_power(self, entry):
        # A power button: output goes to ~/.config/kiosk_launcher/MM-DD-YYYY_HH-MM-SS.log,
        # which is removed again when the command printed nothing
        log = paths.new_log_path()
        script = '"$@" >>"$0" 2>&1; [ -s "$0" ] || rm -f "$0"'
        started, _ = QProcess.startDetached("sh", ["-c", script, str(log), *entry.argv])
        if not started:
            print(f"error: failed to start {shlex.join(entry.argv)}", file=sys.stderr)
            return
        if entry.release:
            # KDE waits for every window to close while logging out, so the launcher steps aside first
            control.run("--restore")
            QTimer.singleShot(300, lambda: QApplication.exit(0))

    def windows_of(self, tile, clients):
        return [w for w in clients if w.cls & tile.entry.match or w.pid in tile.pids]

    def stop_app(self, tile):
        found = self.windows_of(tile, self.x.clients())
        for w in found:
            self.x.close(w.id)
        if not found:  # started, but no window to close yet
            for pid in tile.pids:
                Watchdog.signal(pid, signal.SIGTERM)

    def tick(self):
        self.clock.setText(time.strftime("%H:%M"))
        self.date.setText(time.strftime("%A, %d %B"))
        clients = self.x.clients()
        for tile in self.tiles:
            tile.pids = {p for p in tile.pids if Path(f"/proc/{p}").exists()}
            tile.set_running(bool(self.windows_of(tile, clients)) or bool(tile.pids))

    # --- Window behavior

    def closeEvent(self, event):
        event.ignore()  # the launcher is closed only from the admin panel

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and not self.isFullScreen():
            QTimer.singleShot(0, self.showFullScreen)
        # Pick up volume and device changes made while another application was in front
        if self.audio and event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.audio.refresh()
        super().changeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        if not self.wallpaper.isNull():
            if self.scaled[0] != self.size():
                s = self.wallpaper.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                          Qt.TransformationMode.SmoothTransformation)
                self.scaled = (self.size(), s)
            s = self.scaled[1]
            p.drawPixmap((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s)
            p.fillRect(self.rect(), QColor(8, 10, 22, 150))
        else:
            g = QLinearGradient(0, 0, self.width(), self.height())
            g.setColorAt(0, QColor(self.theme["bg_from"]))
            g.setColorAt(1, QColor(self.theme["bg_to"]))
            p.fillRect(self.rect(), g)
