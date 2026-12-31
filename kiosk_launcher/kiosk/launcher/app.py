"""Assembles the launcher: Qt application, main window, and the commands that kiosk.shortcuts can send."""

import sys

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from kiosk.launcher.server import CommandServer
from kiosk.launcher.theme import Theme
from kiosk.launcher.widgets.window import Launcher


def register_commands(server, win):
    # The only place that says what each command from kiosk/shortcuts/bindings.py does
    server.register("tab", lambda: win.switcher.step(1))
    server.register("backtab", lambda: win.switcher.step(-1))
    server.register("alt_up", win.switcher.commit)
    server.register("cancel", win.switcher.finish)
    server.register("close", win.switcher.close_selected)
    server.register("power", win.power_panel.present)
    server.register("admin", win.admin_panel.present)
    server.register("home", win.home)


def run(conf, apps, power, audio, wifi, config_path):
    # Show the launcher and run until it is quit; returns the process exit code
    app = QApplication(sys.argv[:1])
    app.setApplicationName("kiosk_launcher")
    app.setQuitOnLastWindowClosed(False)
    if conf["icon_theme"]:
        QIcon.setThemeName(str(conf["icon_theme"]))
    win = Launcher(conf, apps, power, audio, wifi, Theme(conf["theme"]), config_path)
    server = CommandServer(win)
    if not server.listen():
        print("kiosk_launcher is already running", file=sys.stderr)
        return 0
    register_commands(server, win)
    win.showFullScreen()
    return app.exec()
