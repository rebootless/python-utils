#!/usr/bin/env python3

# Install Kiosk Launcher for the current user (KDE Plasma, X11). Run without sudo.

import argparse
import importlib.util
import os
import shutil
import sys
import tomllib
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BIN = Path.home() / ".local/bin/kiosk_launcher"
CONFIG = Path.home() / ".config/kiosk_launcher/apps.toml"
AUTOSTART = Path.home() / ".config/autostart/kiosk_launcher.desktop"
SHORTCUTS_BIN = Path.home() / ".local/bin/kiosk_shortcuts"
ENV_SCRIPT = Path.home() / ".config/plasma-workspace/env/kiosk_shortcuts.sh"

AUTOSTART_ENTRY = f"""[Desktop Entry]
Type=Application
Name=Kiosk Launcher
Exec={BIN}
"""

# Plasma sources this before it starts KWin and the shortcut daemon
ENV_ENTRY = f"""#!/bin/sh
{SHORTCUTS_BIN} --block
"""


def die(msg):
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def confirm():
    try:
        answer = input("Proceed? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        die("aborted")


def put(path, data, mode, dry_run):
    if path.is_symlink():
        die(f"refusing to write through a symlink: {path}")
    if path.is_file() and path.read_bytes() == data:
        print(f"unchanged: {path}")
        return
    print(f"{'would write' if dry_run else 'write'}: {path}")
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, mode)


def main():
    ap = argparse.ArgumentParser(
        description="Install Kiosk Launcher for the current user: launcher and shortcut blocker in "
                    "~/.local/bin, app list, autostart entry and login hook in ~/.config. "
                    "Run it as the kiosk user, without sudo.")
    ap.add_argument("--apps", type=Path,
                    help="app list to install (default: apps.example.toml); an existing one is kept unless --overwrite is given")
    ap.add_argument("--overwrite", action="store_true",
                    help="replace the existing app list too (the old one is saved as apps.toml.bak)")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")
    if importlib.util.find_spec("PyQt6") is None:
        die("PyQt6 is not installed. Install it with: apt install python3-pyqt6")
    if importlib.util.find_spec("Xlib") is None:
        die("python-xlib is not installed. Install it with: apt install python3-xlib")
    if shutil.which("kwriteconfig6") is None:
        die("kwriteconfig6 is not installed. Install it with: apt install libkf6config-bin")

    launcher = SCRIPT_DIR / "kiosk_launcher.py"
    shortcuts = SCRIPT_DIR / "kiosk_shortcuts.py"
    for f in (launcher, shortcuts):
        if not f.is_file():
            die(f"missing file: {f}")
    apps_src = (args.apps or SCRIPT_DIR / "apps.example.toml").resolve()
    if not apps_src.is_file():
        die(f"app list not found: {apps_src}")
    try:
        tomllib.loads(apps_src.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as ex:
        die(f"invalid app list {apps_src}: {ex}")
    print("")
    print("==> Plan")
    print(f"launcher:  {BIN}")
    print(f"app list:  {CONFIG} ({'replaced, old one saved as apps.toml.bak' if args.overwrite else 'created only if missing'})")
    print(f"autostart: {AUTOSTART}")
    print(f"shortcuts: {SHORTCUTS_BIN}")
    print(f"hook:      {ENV_SCRIPT}")
    if not args.dry_run and not args.yes:
        confirm()
    print("")
    print("==> Installing...")
    put(BIN, launcher.read_bytes(), 0o755, args.dry_run)
    if CONFIG.exists() and not args.overwrite:
        print(f"kept:      {CONFIG}")
    else:
        if CONFIG.exists() and CONFIG.read_bytes() != apps_src.read_bytes():
            put(CONFIG.with_name(CONFIG.name + ".bak"), CONFIG.read_bytes(), 0o644, args.dry_run)
        put(CONFIG, apps_src.read_bytes(), 0o644, args.dry_run)
    put(AUTOSTART, AUTOSTART_ENTRY.encode(), 0o644, args.dry_run)
    put(SHORTCUTS_BIN, shortcuts.read_bytes(), 0o755, args.dry_run)
    put(ENV_SCRIPT, ENV_ENTRY.encode(), 0o755, args.dry_run)

    if args.dry_run:
        print("")
        print("==> Dry run: nothing was changed")
        return 0
    print("")
    print("==> Done")
    print(f"Edit the app list: {CONFIG}")
    print(f"Check it:          {BIN} --check")
    print("The launcher starts and the shortcuts are blocked at the next login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
