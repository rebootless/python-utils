#!/usr/bin/env python3

# Install Kiosk Launcher for the current user (KDE Plasma, X11). Run without sudo.

import argparse
import importlib.util
import os
import sys
import tomllib
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BIN = Path.home() / ".local/bin/kiosk_launcher"
CONFIG = Path.home() / ".config/kiosk_launcher/apps.toml"
AUTOSTART = Path.home() / ".config/autostart/kiosk_launcher.desktop"

AUTOSTART_ENTRY = f"""[Desktop Entry]
Type=Application
Name=Kiosk Launcher
Exec={BIN}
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
        description="Install Kiosk Launcher for the current user: launcher in ~/.local/bin, "
                    "app list and autostart entry in ~/.config. Run it as the kiosk user, without sudo.")
    ap.add_argument("--apps", type=Path,
                    help="initial app list (default: apps.example.toml); never overwrites an existing one")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")
    if importlib.util.find_spec("PyQt6") is None:
        die("PyQt6 is not installed. Install it with: apt install python3-pyqt6")

    launcher = SCRIPT_DIR / "kiosk_launcher.py"
    if not launcher.is_file():
        die(f"missing file: {launcher}")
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
    print(f"app list:  {CONFIG} (created only if missing)")
    print(f"autostart: {AUTOSTART}")
    if not args.dry_run and not args.yes:
        confirm()
    print("")
    print("==> Installing")
    put(BIN, launcher.read_bytes(), 0o755, args.dry_run)
    if CONFIG.exists():
        print(f"kept:      {CONFIG}")
    else:
        put(CONFIG, apps_src.read_bytes(), 0o644, args.dry_run)
    put(AUTOSTART, AUTOSTART_ENTRY.encode(), 0o644, args.dry_run)

    if args.dry_run:
        print("")
        print("==> Dry run: nothing was changed")
        return 0
    print("")
    print("==> Done")
    print(f"Edit the app list: {CONFIG}")
    print(f"Check it:          {BIN} --check")
    print("The launcher starts at the next login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
