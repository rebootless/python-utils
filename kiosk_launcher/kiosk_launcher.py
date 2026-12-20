#!/usr/bin/env python3

"""
Fullscreen application launcher for KDE kiosk users.

Shows the applications listed in a TOML file as tiles. The launcher stays
open; every click starts the application as a separate detached process, so
several applications can run at once. A bottom bar adds optional power
buttons and audio controls (volume sliders and device pickers), and shows
notes about the shortcuts that still work.
"""

import argparse
import configparser
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

try:
    from PyQt6.QtCore import QEvent, QProcess, QSize, Qt
    from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
    from PyQt6.QtWidgets import (QApplication, QComboBox, QGridLayout, QHBoxLayout, QLabel,
                                 QMessageBox, QSlider, QToolButton, QVBoxLayout, QWidget)
except ImportError:
    sys.exit("Error: PyQt6 is not installed. Install it with: apt install python3-pyqt6")

DEFAULT_CONFIG = Path.home() / ".config/kiosk_launcher/apps.toml"
DEFAULT_EXIT_SHORTCUT = "Ctrl+Alt+Q"
DEFAULT_NOTES = ["Alt+Tab: switch windows", "Ctrl+Alt+Del: power management"]
TILE = QSize(190, 170)
ICON = QSize(96, 96)
POWER_TILE = QSize(110, 84)
POWER_ICON = QSize(32, 32)
# pactl names per device kind: (list of streams, command that moves a stream)
STREAMS = {"sink": ("sink-inputs", "move-sink-input"),
           "source": ("source-outputs", "move-source-output")}

STYLE = """
QWidget { background: #14161a; color: #e6e6e6; }
QToolButton { color: #e6e6e6; background: #1e2127; border: 1px solid #2c313a;
              border-radius: 12px; font-size: 15px; padding: 8px; }
QToolButton#power { font-size: 13px; padding: 4px; }
QLabel#note { color: #8b93a1; font-size: 13px; }
QToolButton:hover, QToolButton:focus { background: #2a3039; border-color: #4a90d9; }
QComboBox, QPushButton { color: #e6e6e6; background: #1e2127; border: 1px solid #2c313a;
                         border-radius: 8px; padding: 6px 12px; }
QComboBox QAbstractItemView { background: #1e2127; selection-background-color: #2a3039; }
QSlider::groove:horizontal { height: 6px; background: #2c313a; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #4a90d9; border-radius: 3px; }
QSlider::handle:horizontal { width: 18px; margin: -6px 0; background: #e6e6e6; border-radius: 9px; }
"""


def app_dirs():
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    data_dirs = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    flatpak = [Path.home() / ".local/share/flatpak/exports/share",
               Path("/var/lib/flatpak/exports/share")]
    dirs = [data_home, *(Path(d) for d in data_dirs if d), *flatpak]
    return [d / "applications" for d in dirs]


def find_desktop(ref):
    path = Path(ref).expanduser()
    if path.is_absolute():
        return path
    for d in app_dirs():
        try:
            if (d / ref).is_file():
                return d / ref
        except OSError:  # unreadable directory in XDG_DATA_DIRS
            continue
    return path


def resolve(entry):
    # Return (name, icon, argv) for one [[app]] or [[power]] table or raise ValueError.
    name, icon, cmd = entry.get("name"), entry.get("icon"), entry.get("exec")
    if "desktop" in entry:
        path = find_desktop(entry["desktop"])
        if not path.is_file():
            raise ValueError(f"desktop file not found: {entry['desktop']}")
        cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        cp.optionxform = str
        cp.read(path, encoding="utf-8")
        if not cp.has_section("Desktop Entry"):
            raise ValueError(f"not a desktop entry: {path}")
        d = cp["Desktop Entry"]
        name = name or d.get("Name")
        icon = icon or d.get("Icon")
        cmd = cmd or d.get("Exec")
    if not cmd:
        raise ValueError(f"no command in entry: {dict(entry)}")
    # Drop field codes (%U, %f, ...) and Flatpak's @@u / @@ markers
    cmd = re.sub(r"%(.)", lambda m: "%" if m.group(1) == "%" else "", cmd)
    argv = [a for a in shlex.split(cmd) if not a.startswith("@@")]
    if not argv:
        raise ValueError(f"empty command in entry: {dict(entry)}")
    argv[0] = os.path.expanduser(argv[0])
    if shutil.which(argv[0]) is None:
        raise ValueError(f"command not found: {argv[0]}")
    return name or Path(argv[0]).name, icon, argv


def load_config(path):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except OSError as ex:
        sys.exit(f"Error: cannot read {path}: {ex}")
    except tomllib.TOMLDecodeError as ex:
        sys.exit(f"Error: invalid config {path}: {ex}")


def resolve_all(conf, section):
    # Return ([(name, icon, argv, confirm)], [skipped messages]) for [[app]] or [[power]].
    items, skipped = [], []
    for i, entry in enumerate(conf.get(section, []), 1):
        try:
            items.append((*resolve(entry), bool(entry.get("confirm", False))))
        except (ValueError, KeyError, AttributeError, OSError) as ex:
            skipped.append(f"{section} #{i}: {ex}")
    return items, skipped


def make_icon(icon):
    fallback = QIcon.fromTheme("application-x-executable")
    if not icon:
        return fallback
    if icon.startswith(("/", "~")):
        icon = os.path.expanduser(icon)
        return QIcon(icon) if os.path.isfile(icon) else fallback
    return QIcon.fromTheme(icon, fallback)


def pactl(*args):
    # Run pactl, return its output ("" on any failure).
    try:
        r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def devices(kind):
    # Real devices of one kind ("sink" or "source"), monitors excluded.
    try:
        found = json.loads(pactl("--format=json", "list", kind + "s") or "[]")
    except ValueError:
        return []
    return [d for d in found if not d["name"].endswith(".monitor")]


def percent(dev):
    # Volume of the first channel, in percent.
    for channel in (dev.get("volume") or {}).values():
        return int(channel["value_percent"].rstrip("%"))
    return 0


class Audio(QWidget):
    # Output and input rows: device picker, volume slider, current value.
    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.rows = {}
        for r, (kind, label) in enumerate((("sink", "Output"), ("source", "Input"))):
            combo, slider, value = QComboBox(), QSlider(Qt.Orientation.Horizontal), QLabel()
            combo.setMinimumWidth(320)
            slider.setRange(0, 100)
            slider.setMinimumWidth(220)
            slider.setTracking(False)  # one pactl call per drag, on release
            value.setMinimumWidth(44)
            for c, widget in enumerate((QLabel(label), combo, slider, value)):
                grid.addWidget(widget, r, c)
            combo.activated.connect(lambda _, k=kind: self.pick(k))
            slider.sliderMoved.connect(lambda v, label=value: label.setText(f"{v}%"))
            slider.valueChanged.connect(lambda v, k=kind: self.volume(k, v))
            self.rows[kind] = (combo, slider, value)
        self.refresh()

    def refresh(self):
        for kind, (combo, slider, value) in self.rows.items():
            devs = devices(kind)
            default = pactl(f"get-default-{kind}").strip()
            combo.blockSignals(True)
            slider.blockSignals(True)
            combo.clear()
            for d in devs:
                combo.addItem(d.get("description") or d["name"], d["name"])
            current = next((d for d in devs if d["name"] == default), devs[0] if devs else None)
            if current:
                combo.setCurrentIndex(combo.findData(current["name"]))
                slider.setValue(min(100, percent(current)))
                value.setText(f"{percent(current)}%")
            combo.blockSignals(False)
            slider.blockSignals(False)
            combo.setEnabled(bool(devs))
            slider.setEnabled(bool(devs))

    def pick(self, kind):
        name = self.rows[kind][0].currentData()
        pactl(f"set-default-{kind}", name)
        listing, move = STREAMS[kind]
        for line in pactl("list", "short", listing).splitlines():
            pactl(move, line.split()[0], name)
        self.refresh()

    def volume(self, kind, v):
        name = self.rows[kind][0].currentData()
        if name:
            pactl(f"set-{kind}-volume", name, f"{v}%")
        self.rows[kind][2].setText(f"{v}%")


class Launcher(QWidget):
    def __init__(self, apps, power, audio, notes, exit_shortcut):
        super().__init__()
        self.audio = None
        self.setWindowTitle("Kiosk Launcher")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(STYLE)
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 40, 40, 30)
        grid = QGridLayout()
        grid.setSpacing(20)
        grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cols = max(1, QApplication.primaryScreen().size().width() // (TILE.width() + 40))
        for i, entry in enumerate(apps):
            grid.addWidget(self.button(*entry, TILE, ICON), i // cols, i % cols)
        root.addLayout(grid, 1)
        bar = QHBoxLayout()
        bar.setSpacing(12)
        if audio:
            self.audio = Audio()
            bar.addWidget(self.audio)
        bar.addStretch(1)
        for entry in power:
            b = self.button(*entry, POWER_TILE, POWER_ICON)
            b.setObjectName("power")
            bar.addWidget(b)
        if notes:
            box = QVBoxLayout()
            box.setSpacing(4)
            for text in notes:
                label = QLabel(text)
                label.setObjectName("note")
                label.setAlignment(Qt.AlignmentFlag.AlignRight)
                box.addWidget(label)
            bar.addLayout(box)
        root.addLayout(bar)
        if exit_shortcut:
            QShortcut(QKeySequence(exit_shortcut), self, activated=QApplication.quit)

    def button(self, name, icon, argv, confirm, size, icon_size):
        b = QToolButton()
        b.setText(name)
        b.setIcon(make_icon(icon))
        b.setIconSize(icon_size)
        b.setFixedSize(size)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        b.clicked.connect(lambda _, n=name, a=argv, c=confirm: self.run(n, a, c))
        return b

    def run(self, name, argv, confirm):
        if confirm:
            yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
            if QMessageBox.question(self, name, f"{name}?", yes | no, no) != yes:
                return
        started, _ = QProcess.startDetached(argv[0], argv[1:])
        if not started:
            print(f"error: failed to start {shlex.join(argv)}", file=sys.stderr)

    def changeEvent(self, event):
        # Pick up volume and device changes made while another application was in front
        if self.audio and event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.audio.refresh()
        super().changeEvent(event)


def main():
    ap = argparse.ArgumentParser(description="Fullscreen application launcher for KDE kiosk users.")
    ap.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG,
                    help=f"application list (default: {DEFAULT_CONFIG})")
    ap.add_argument("--check", action="store_true",
                    help="validate the config, print what would be shown and exit")
    args = ap.parse_args()

    conf = load_config(args.config)
    apps, skipped = resolve_all(conf, "app")
    power, power_skipped = resolve_all(conf, "power")
    skipped += power_skipped
    audio = bool(conf.get("audio", True))
    if audio and shutil.which("pactl") is None:
        skipped.append("audio: pactl not found")
        audio = False

    if args.check:
        for name, _, argv, _ in apps:
            print(f"ok    {name}: {shlex.join(argv)}")
        for name, _, argv, _ in power:
            print(f"ok    {name} (power): {shlex.join(argv)}")
        if audio:
            print("ok    audio: pactl")
        for msg in skipped:
            print(f"skip  {msg}")
        return 0 if apps and not skipped else 1

    for msg in skipped:
        print(f"skip: {msg}", file=sys.stderr)
    if not apps:
        sys.exit(f"Error: no launchable applications in {args.config}")

    app = QApplication(sys.argv[:1])
    notes = [str(n) for n in conf.get("notes", DEFAULT_NOTES)]
    win = Launcher(apps, power, audio, notes, conf.get("exit_shortcut", DEFAULT_EXIT_SHORTCUT))
    win.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
