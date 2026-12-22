"""Every file, directory and socket the project touches, in one place."""

import os
import sys
from pathlib import Path

import kiosk

HOME = Path.home()
CONFIG_DIR = HOME / ".config/kiosk_launcher"
CONFIG_FILE = CONFIG_DIR / "config.toml"
PASSWORD_FILE = CONFIG_DIR / "admin_password"

RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
SOCKET = RUNTIME_DIR / f"kiosk_launcher-{os.getuid()}.sock"  # kiosk.shortcuts -> launcher
SHORTCUTS_PIDFILE = RUNTIME_DIR / f"kiosk_shortcuts-{os.getuid()}.pid"

# Where the code lives: the repository when run from a checkout, ~/.local/share/kiosk_launcher once installed
CODE_ROOT = Path(kiosk.__file__).resolve().parent.parent


def module_command(module, *args):
    # (argv, env) that run a project module as a separate process, from any working directory
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(CODE_ROOT), os.environ.get("PYTHONPATH")]))}
    return [sys.executable, "-m", module, *args], env


def new_log_path():
    # ~/.config/kiosk_launcher/MM-DD-YYYY_HH-MM-SS.log
    import time
    return CONFIG_DIR / time.strftime("%m-%d-%Y_%H-%M-%S.log")
