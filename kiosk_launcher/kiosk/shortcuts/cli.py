"""Command line of kiosk_shortcuts: --block, --restore (and the hidden --serve)."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys

from kiosk import config
from kiosk.paths import CONFIG_FILE, module_command
from kiosk.shortcuts import bindings, control, kwin


def die(msg):
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def start():
    pid = control.running()
    if pid:
        print(f"already running: pid {pid}")
        return
    argv, env = module_command("kiosk.shortcuts", "--serve")
    p = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True, text=True)
    line = p.stdout.readline()
    if not line:
        die(f"the key grab daemon did not start: {p.stderr.read().strip()}")
    info = json.loads(line)
    print(f"started: pid {info['pid']}, {info['grabbed']} of {info['total']} key combinations grabbed")
    if info["failed"]:
        print("warning: not grabbed, taken by another program: " + ", ".join(info["failed"]), file=sys.stderr)
    p.stdout.close()
    p.stderr.close()


def stop():
    pid = control.running()
    if pid:
        os.kill(pid, signal.SIGTERM)
        print(f"stopped: pid {pid}")


def main():
    ap = argparse.ArgumentParser(
        prog="kiosk_shortcuts",
        description="Block or restore the Win key, Win+letters, Alt+Tab, Alt+F2, Alt+F3, Alt+F4, Alt+Space, Ctrl+Alt+T, Ctrl+Alt+Del, Ctrl+Esc and the admin shortcut."
                    "Run it as the kiosk user, without sudo.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--block", action="store_true", help="block the shortcuts")
    mode.add_argument("--restore", action="store_true", help="restore the stock shortcuts")
    mode.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")
    if args.serve:
        from kiosk.shortcuts import daemon
        return daemon.serve()
    tool = shutil.which("kwriteconfig6")
    if tool is None:
        die("kwriteconfig6 is not installed. Install it with: apt install libkf6config-bin")
    print("")
    print("==> Blocking shortcuts..." if args.block else "==> Restoring shortcuts...")
    if args.block:
        kwin.set_win_key(tool, kwin.BLOCKED, args.dry_run)
        if args.dry_run:
            total = len(bindings.all_bindings(config.read_quietly(CONFIG_FILE)))
            print(f"would start: key grab daemon ({total} key combinations)")
        else:
            start()
    else:
        if args.dry_run:
            pid = control.running()
            print(f"would stop: key grab daemon (pid {pid})" if pid else "no key grab daemon running")
        else:
            stop()
        kwin.set_win_key(tool, kwin.STOCK, args.dry_run)
    print("")
    print("==> Dry run: nothing was changed" if args.dry_run else "==> Done")
    return 0
