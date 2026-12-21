"""The launcher's end of the socket: runs the command that kiosk.shortcuts sends (one per line)."""

import sys

from PyQt6.QtCore import QObject
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from kiosk.paths import SOCKET


class CommandServer(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands = {}
        self.server = None

    def register(self, name, action):
        # name is what kiosk/shortcuts/bindings.py sends; action is called with no arguments
        self.commands[name] = action

    def listen(self):
        # False when another launcher already owns the socket
        probe = QLocalSocket()
        probe.connectToServer(str(SOCKET))
        if probe.waitForConnected(300):
            return False
        QLocalServer.removeServer(str(SOCKET))
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.accept)
        return self.server.listen(str(SOCKET))

    def accept(self):
        while (conn := self.server.nextPendingConnection()):
            conn.readyRead.connect(lambda c=conn: self.read(c))
            conn.disconnected.connect(lambda c=conn: (self.read(c), c.deleteLater()))
            self.read(conn)

    def read(self, conn):
        while conn.canReadLine():
            self.run(bytes(conn.readLine()).decode(errors="replace").strip())

    def run(self, name):
        try:
            self.commands.get(name, lambda: None)()
        except Exception as ex:
            print(f"error: command {name}: {ex}", file=sys.stderr)
