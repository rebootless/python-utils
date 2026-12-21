"""
Client side of the socket between kiosk.shortcuts and the launcher (no Qt needed).

One command per line, for example "tab", "power" or "home". The launcher registers what each command does (kiosk/launcher/app.py); kiosk/shortcuts/bindings.py says which key sends which.
"""

import socket

from kiosk.paths import SOCKET


def send(command):
    # Send one command to the running launcher; False when it is not running
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            s.connect(str(SOCKET))
            s.sendall(command.encode() + b"\n")
        return True
    except OSError:
        return False
