"""The Win key on its own is bound in kwinrc; this clears it and puts the stock value back."""

import shlex
import subprocess
import sys

BLOCKED = ""
STOCK = "org.kde.plasmashell,/PlasmaShell,org.kde.PlasmaShell,activateLauncherMenu"


def set_win_key(tool, value, dry_run):
    cmd = [tool, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta", value]
    print(f"{'would run' if dry_run else 'run'}: {shlex.join(cmd)}")
    if not dry_run and subprocess.run(cmd).returncode != 0:
        sys.exit(f"Error: command failed: {shlex.join(cmd)}")
