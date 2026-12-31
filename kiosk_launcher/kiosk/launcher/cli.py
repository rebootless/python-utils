"""Command line of kiosk_launcher: run (under the supervisor), --check, --set-admin-password."""

import argparse
import getpass
import shlex
import shutil
import sys
from pathlib import Path

from kiosk import config, password
from kiosk.paths import CONFIG_FILE


def set_password():
    first = getpass.getpass("New admin password (empty removes it): ")
    if not first:
        password.remove()
        print("admin password removed")
        return 0
    if getpass.getpass("Repeat: ") != first:
        sys.exit("Error: the passwords do not match")
    password.save(first)
    print("admin password saved")
    return 0


def check(conf, apps, power, skipped, audio, wifi):
    for e in apps:
        print(f"ok    {e.name}: {shlex.join(e.argv)}")
    for e in power:
        print(f"ok    {e.name} (power): {shlex.join(e.argv)}")
    if audio:
        print("ok    audio: pactl")
    if wifi:
        print("ok    wifi: nmcli")
    kill = {str(n).lower() for n in conf["kill"]}
    print(f"ok    kill list: {len(kill)} programs")
    for e in apps:
        if Path(e.argv[0]).name.lower() in kill:
            print(f"warn  kill list: {Path(e.argv[0]).name} is also an application and is not terminated")
    if password.is_set():
        print("ok    admin password: set")
    else:
        print("warn  admin password: not set (run kiosk_launcher --set-admin-password)")
    for msg in skipped:
        print(f"skip  {msg}")
    return 0 if apps and not skipped else 1


def main():
    ap = argparse.ArgumentParser(prog="kiosk_launcher",
                                 description="Fullscreen application launcher for KDE kiosk users.")
    ap.add_argument("-c", "--config", type=Path, default=CONFIG_FILE,
                    help=f"config file (default: {CONFIG_FILE})")
    ap.add_argument("--check", action="store_true",
                    help="validate the config, print what would be shown and exit")
    ap.add_argument("--set-admin-password", action="store_true",
                    help="set or remove the admin panel password and exit")
    ap.add_argument("--run", action="store_true", help=argparse.SUPPRESS)  # without the supervisor
    args = ap.parse_args()

    if args.set_admin_password:
        return set_password()
    conf = config.load(args.config)
    apps, skipped = config.resolve_all(conf, "app")
    power, power_skipped = config.resolve_all(conf, "power")
    skipped += power_skipped
    audio = bool(conf["audio"])
    if audio and shutil.which("pactl") is None:
        skipped.append("audio: pactl not found")
        audio = False
    wifi = bool(conf["wifi"])
    if wifi and shutil.which("nmcli") is None:
        skipped.append("wifi: nmcli not found")
        wifi = False

    if args.check:
        return check(conf, apps, power, skipped, audio, wifi)
    for msg in skipped:
        print(f"skip: {msg}", file=sys.stderr)
    if not apps:
        sys.exit(f"Error: no launchable applications in {args.config}")
    if not args.run:
        from kiosk.launcher.supervisor import supervise
        return supervise(args.config)
    try:
        from kiosk.launcher import app
    except ImportError:
        sys.exit("Error: PyQt6 is not installed. Install it with: apt install python3-pyqt6")
    return app.run(conf, apps, power, audio, wifi, args.config)
