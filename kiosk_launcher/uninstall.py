#!/usr/bin/env python3

# Remove Kiosk Launcher for the current user. Run without sudo.

import argparse
import os
import shutil
import sys
from pathlib import Path

BIN = Path.home() / ".local/bin/kiosk_launcher"
CONFIG_DIR = Path.home() / ".config/kiosk_launcher"
AUTOSTART = Path.home() / ".config/autostart/kiosk_launcher.desktop"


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
        description="Remove Kiosk Launcher for the current user: autostart entry and launcher, "
                    "optionally the app list. Run it as the kiosk user, without sudo.")
    ap.add_argument("--purge", action="store_true",
                    help="also delete ~/.config/kiosk_launcher (the app list)")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")

    targets = [(p, False) for p in (AUTOSTART, BIN) if p.exists() or p.is_symlink()]
    if args.purge and (CONFIG_DIR.exists() or CONFIG_DIR.is_symlink()):
        targets.append((CONFIG_DIR, True))
    if not targets:
        print("Nothing to remove.")
        return 0
    print("")
    print("==> Plan")
    for path, _ in targets:
        print(f"{'would remove' if args.dry_run else 'remove'}: {path}")
    if args.dry_run:
        print("")
        print("==> Dry run: nothing was changed")
        return 0
    if not args.yes:
        confirm()
    print("")
    print("==> Removing")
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
