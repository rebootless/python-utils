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
SHARE = Path.home() / ".local/share/kiosk_launcher"  # the kiosk package is installed here
CONFIG = Path.home() / ".config/kiosk_launcher/config.toml"
OLD_CONFIG = CONFIG.with_name("apps.toml")  # the name used before config.toml
AUTOSTART = Path.home() / ".config/autostart/kiosk_launcher.desktop"
SHORTCUTS_BIN = Path.home() / ".local/bin/kiosk_shortcuts"
ENV_SCRIPT = Path.home() / ".config/plasma-workspace/env/kiosk_shortcuts.sh"

# The commands in ~/.local/bin only start the installed package
WRAPPER = """#!/usr/bin/env python3
import sys

sys.path.insert(0, "{share}")
from {module} import main

sys.exit(main())
"""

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


def sources():
    # Every .py and .qss file of the kiosk package, relative to the repository
    return sorted(p for p in (SCRIPT_DIR / "kiosk").rglob("*") if p.suffix in (".py", ".qss") and "__pycache__" not in p.parts)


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
        description="Install Kiosk Launcher for the current user: the code in ~/.local/share/kiosk_launcher, the launcher and shortcut blocker commands in ~/.local/bin, config, autostart entry and login hook in ~/.config."
                    "Run it as the kiosk user, without sudo.")
    ap.add_argument("--config", type=Path,
                    help="config to install (default: config.example.toml); an existing one is kept unless --overwrite is given")
    ap.add_argument("--overwrite", action="store_true",
                    help="replace the existing config too (the old one is saved as config.toml.bak)")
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

    code = sources()
    if not code:
        die(f"the kiosk package is missing: {SCRIPT_DIR / 'kiosk'}")
    conf_src = (args.config or SCRIPT_DIR / "config.example.toml").resolve()
    if not conf_src.is_file():
        die(f"config not found: {conf_src}")
    try:
        tomllib.loads(conf_src.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as ex:
        die(f"invalid config {conf_src}: {ex}")
    migrate = OLD_CONFIG.is_file() and not CONFIG.exists() and not args.overwrite
    print("")
    print("==> Plan")
    print(f"code:      {SHARE / 'kiosk'} ({len(code)} files)")
    print(f"launcher:  {BIN}")
    if migrate:
        state = f"renamed from {OLD_CONFIG.name}"
    else:
        state = "replaced, old one saved as config.toml.bak" if args.overwrite else "created only if missing"
    print(f"config:    {CONFIG} ({state})")
    print(f"autostart: {AUTOSTART}")
    print(f"shortcuts: {SHORTCUTS_BIN}")
    print(f"hook:      {ENV_SCRIPT}")
    if not args.dry_run and not args.yes:
        confirm()
    print("")
    print("==> Installing...")
    wanted = set()
    for src in code:
        dest = SHARE / src.relative_to(SCRIPT_DIR)
        wanted.add(dest)
        put(dest, src.read_bytes(), 0o644, args.dry_run)
    for stale in sorted(p for p in (SHARE / "kiosk").rglob("*") if p.suffix in (".py", ".qss") and p not in wanted):
        print(f"{'would remove' if args.dry_run else 'remove'}: {stale}")
        if not args.dry_run:
            stale.unlink()
    put(BIN, WRAPPER.format(share=SHARE, module="kiosk.launcher.cli").encode(), 0o755, args.dry_run)
    if migrate:
        print(f"{'would rename' if args.dry_run else 'rename'}: {OLD_CONFIG} -> {CONFIG}")
        if not args.dry_run:
            OLD_CONFIG.rename(CONFIG)
    elif CONFIG.exists() and not args.overwrite:
        print(f"kept:      {CONFIG}")
    else:
        if CONFIG.exists() and CONFIG.read_bytes() != conf_src.read_bytes():
            put(CONFIG.with_name(CONFIG.name + ".bak"), CONFIG.read_bytes(), 0o644, args.dry_run)
        put(CONFIG, conf_src.read_bytes(), 0o644, args.dry_run)
    put(AUTOSTART, AUTOSTART_ENTRY.encode(), 0o644, args.dry_run)
    put(SHORTCUTS_BIN, WRAPPER.format(share=SHARE, module="kiosk.shortcuts.cli").encode(), 0o755, args.dry_run)
    put(ENV_SCRIPT, ENV_ENTRY.encode(), 0o755, args.dry_run)

    if args.dry_run:
        print("")
        print("==> Dry run: nothing was changed")
        return 0
    print("")
    print("==> Done")
    print(f"Edit the config:   {CONFIG}")
    print(f"Check it:          {BIN} --check")
    print(f"Admin password:    {BIN} --set-admin-password")
    print("The launcher starts and the shortcuts are blocked at the next login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
