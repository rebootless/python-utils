#!/usr/bin/env python3

# Remove Kiosk Launcher for the current user. Run without sudo.

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BIN = Path.home() / ".local/bin/kiosk_launcher"
SHARE = Path.home() / ".local/share/kiosk_launcher"
CONFIG_DIR = Path.home() / ".config/kiosk_launcher"
AUTOSTART = Path.home() / ".config/autostart/kiosk_launcher.desktop"
SHORTCUTS_BIN = Path.home() / ".local/bin/kiosk_shortcuts"
ENV_SCRIPT = Path.home() / ".config/plasma-workspace/env/kiosk_shortcuts.sh"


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


def main():
    ap = argparse.ArgumentParser(
        description="Remove Kiosk Launcher for the current user: restore the blocked shortcuts, remove the login hook, autostart entry, commands and code, optionally the config. "
                    "Run it as the kiosk user, without sudo.")
    ap.add_argument("--purge", action="store_true",
                    help="also delete ~/.config/kiosk_launcher (the config)")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")

    targets = [(p, False) for p in (AUTOSTART, ENV_SCRIPT, BIN, SHORTCUTS_BIN) if p.exists() or p.is_symlink()]
    if SHARE.exists() or SHARE.is_symlink():
        targets.append((SHARE, True))
    restore = SHORTCUTS_BIN.is_file()
    if args.purge and (CONFIG_DIR.exists() or CONFIG_DIR.is_symlink()):
        targets.append((CONFIG_DIR, True))
    if not targets:
        print("Nothing to remove.")
        return 0
    print("")
    print("==> Plan")
    if restore:
        print(f"{'would run' if args.dry_run else 'run'}: {SHORTCUTS_BIN} --restore")
    for path, _ in targets:
        print(f"{'would remove' if args.dry_run else 'remove'}: {path}")
    if args.dry_run:
        print("")
        print("==> Dry run: nothing was changed")
        return 0
    if not args.yes:
        confirm()
    print("")
    print("==> Removing...")
    if restore:
        if subprocess.run([str(SHORTCUTS_BIN), "--restore"], stdout=subprocess.DEVNULL).returncode != 0:
            die("could not restore the shortcuts; nothing was removed")
        print("restored: key grabs released, Win key reset")
    for path, is_dir in targets:
        if is_dir and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
        print(f"removed: {path}")
    print("")
    print("==> Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
