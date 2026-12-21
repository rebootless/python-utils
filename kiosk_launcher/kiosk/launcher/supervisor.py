"""
Keeps the launcher running: starts it again when it exits with anything but 0.

Exit code 0 is only produced by "Quit launcher" in the admin panel, or by a second launcher that
finds the first one running. The admin panel's "Restart launcher" exits with 75.
"""

import signal
import subprocess
import sys
import time

from kiosk.paths import module_command


def supervise(config):
    stop, child = False, None

    def handler(*_):
        nonlocal stop
        stop = True
        if child and child.poll() is None:
            child.terminate()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, handler)
    quick = 0
    while not stop:
        began = time.monotonic()
        argv, env = module_command("kiosk.launcher", "--run", "-c", str(config))
        child = subprocess.Popen(argv, env=env)
        code = child.wait()
        if stop or code == 0:
            break
        quick = quick + 1 if time.monotonic() - began < 3 else 0
        print(f"launcher exited with {code}, restarting", file=sys.stderr)
        time.sleep(5 if quick >= 5 else 0.3)
    return 0
