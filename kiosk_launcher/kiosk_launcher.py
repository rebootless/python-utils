#!/usr/bin/env python3

"""
Fullscreen application launcher for KDE kiosk users.

Shows the applications listed in a TOML file as tiles. The launcher stays
open; every click starts the application as a separate detached process, so
several applications can run at once.
"""

import argparse
import configparser
import os
import re
import shlex
import shutil
import sys
import tomllib
from pathlib import Path

try:
    from PyQt6.QtCore import QProcess, QSize, Qt
    from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
    from PyQt6.QtWidgets import QApplication, QGridLayout, QToolButton, QWidget
except ImportError:
    sys.exit("Error: PyQt6 is not installed. Install it with: apt install python3-pyqt6")

DEFAULT_CONFIG = Path.home() / ".config/kiosk_launcher/apps.toml"
DEFAULT_EXIT_SHORTCUT = "Ctrl+Alt+Q"
TILE = QSize(190, 170)
ICON = QSize(96, 96)

STYLE = """
QWidget { background: #14161a; }
QToolButton { color: #e6e6e6; background: #1e2127; border: 1px solid #2c313a;
              border-radius: 12px; font-size: 15px; padding: 8px; }
QToolButton:hover, QToolButton:focus { background: #2a3039; border-color: #4a90d9; }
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
    # Return (name, icon, argv) for one [[app]] table or raise ValueError.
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


def resolve_all(conf):
    apps, skipped = [], []
    for i, entry in enumerate(conf.get("app", []), 1):
        try:
            apps.append(resolve(entry))
        except (ValueError, KeyError, AttributeError, OSError) as ex:
            skipped.append(f"app #{i}: {ex}")
    return apps, skipped


def make_icon(icon):
    fallback = QIcon.fromTheme("application-x-executable")
    if not icon:
        return fallback
    if icon.startswith("/"):
        return QIcon(icon)
    return QIcon.fromTheme(icon, fallback)


class Launcher(QWidget):
    def __init__(self, apps, exit_shortcut):
        super().__init__()
        self.setWindowTitle("Kiosk Launcher")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(STYLE)
        grid = QGridLayout(self)
        grid.setSpacing(20)
        grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cols = max(1, QApplication.primaryScreen().size().width() // (TILE.width() + 40))
        for i, (name, icon, argv) in enumerate(apps):
            b = QToolButton()
            b.setText(name)
            b.setIcon(make_icon(icon))
            b.setIconSize(ICON)
            b.setFixedSize(TILE)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.clicked.connect(lambda _, a=argv: self.run(a))
            grid.addWidget(b, i // cols, i % cols)
        if exit_shortcut:
            QShortcut(QKeySequence(exit_shortcut), self, activated=QApplication.quit)

    def run(self, argv):
        started, _ = QProcess.startDetached(argv[0], argv[1:])
        if not started:
            print(f"error: failed to start {shlex.join(argv)}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="Fullscreen application launcher for KDE kiosk users.")
    ap.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG,
                    help=f"application list (default: {DEFAULT_CONFIG})")
    ap.add_argument("--check", action="store_true",
                    help="validate the config, print what would be shown and exit")
    args = ap.parse_args()

    conf = load_config(args.config)
    apps, skipped = resolve_all(conf)

    if args.check:
        for name, _, argv in apps:
            print(f"ok    {name}: {shlex.join(argv)}")
        for msg in skipped:
            print(f"skip  {msg}")
        return 0 if apps and not skipped else 1

    for msg in skipped:
        print(f"skip: {msg}", file=sys.stderr)
    if not apps:
        sys.exit(f"Error: no launchable applications in {args.config}")

    app = QApplication(sys.argv[:1])
    win = Launcher(apps, conf.get("exit_shortcut", DEFAULT_EXIT_SHORTCUT))
    win.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
