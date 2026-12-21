"""Start, stop and query the key grab daemon from other processes (no X needed)."""

import subprocess
import sys
from pathlib import Path

from kiosk.paths import SHORTCUTS_PIDFILE, module_command


def running():
    # PID of the running grab daemon, or None
    try:
        pid = int(SHORTCUTS_PIDFILE.read_text())
        if "kiosk.shortcuts" not in Path(f"/proc/{pid}/cmdline").read_text().replace("\0", " "):
            return None
    except (OSError, ValueError):
        return None
    return pid


def run(mode):
    # Run "python -m kiosk.shortcuts <mode>" (--block or --restore) and wait for it
    argv, env = module_command("kiosk.shortcuts", mode)
    try:
        subprocess.run(argv, env=env, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as ex:
        print(f"error: kiosk.shortcuts {mode}: {ex}", file=sys.stderr)
