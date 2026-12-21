"""
Window control through the window manager (EWMH over python-xlib): list, activate, close.

Does nothing when X11 or python-xlib is not available, so the launcher still starts.
"""

import os
import sys
from array import array
from types import SimpleNamespace

from PyQt6.QtGui import QImage


class X:
    def __init__(self):
        self.d = self.root = None
        self.atoms = {}
        try:
            from Xlib import display
            self.d = display.Display()
            self.root = self.d.screen().root
        except Exception as ex:
            print(f"warning: window control is disabled: {ex}", file=sys.stderr)

    def atom(self, name):
        if name not in self.atoms:
            self.atoms[name] = self.d.intern_atom(name)
        return self.atoms[name]

    def prop(self, win, name):
        p = win.get_full_property(self.atom(name), 0)
        return list(p.value) if p else []

    def info(self, wid, icons):
        # One client window as a namespace, or None for windows that must not be listed
        win = self.d.create_resource_object("window", wid)
        state, kinds = self.prop(win, "_NET_WM_STATE"), self.prop(win, "_NET_WM_WINDOW_TYPE")
        if self.atom("_NET_WM_STATE_SKIP_TASKBAR") in state:
            return None
        ok = {self.atom("_NET_WM_WINDOW_TYPE_NORMAL"), self.atom("_NET_WM_WINDOW_TYPE_DIALOG")}
        if kinds and not ok & set(kinds):
            return None
        pid = (self.prop(win, "_NET_WM_PID") or [0])[0]
        cls = win.get_wm_class() or ()
        if pid == os.getpid() or any("kiosk_launcher" in c.lower() for c in cls):
            return None  # the launcher and its own windows
        raw = win.get_full_property(self.atom("_NET_WM_NAME"), 0)
        title = raw.value.decode("utf-8", "replace") if raw else (win.get_wm_name() or "")
        w = SimpleNamespace(id=wid, pid=pid, title=title or (cls[-1] if cls else "?"),
                            cls={c.lower() for c in cls}, image=None)
        if icons:
            w.image = self.image(win)
        return w

    def image(self, win):
        # Largest icon from _NET_WM_ICON, or None
        data, best, i = self.prop(win, "_NET_WM_ICON"), None, 0
        while i + 2 <= len(data):
            w, h = data[i], data[i + 1]
            if w <= 0 or h <= 0 or i + 2 + w * h > len(data):
                break
            if best is None or w > best[0]:
                best = (w, h, data[i + 2:i + 2 + w * h])
            i += 2 + w * h
        if not best:
            return None
        raw = array("I", best[2]).tobytes()
        return QImage(raw, best[0], best[1], best[0] * 4, QImage.Format.Format_ARGB32).copy()

    def clients(self, icons=False):
        # Windows from the top of the stacking order down; the launcher's own windows are left out
        if not self.d:
            return []
        try:
            found = self.root.get_full_property(self.atom("_NET_CLIENT_LIST_STACKING"), 0)
            result = [self.info(wid, icons) for wid in reversed(list(found.value))] if found else []
            return [w for w in result if w]
        except Exception:
            return []

    def send(self, wid, name, data):
        from Xlib import X as xc, protocol
        win = self.d.create_resource_object("window", wid)
        event = protocol.event.ClientMessage(window=win, client_type=self.atom(name), data=(32, data))
        self.root.send_event(event, event_mask=xc.SubstructureRedirectMask | xc.SubstructureNotifyMask)
        self.d.flush()

    def activate(self, wid):
        if self.d:
            try:
                self.send(wid, "_NET_ACTIVE_WINDOW", [2, 0, 0, 0, 0])
            except Exception:
                pass

    def close(self, wid):
        if self.d:
            try:
                self.send(wid, "_NET_CLOSE_WINDOW", [0, 2, 0, 0, 0])
            except Exception:
                pass

    def alt_held(self):
        try:
            from Xlib import X as xc
            return bool(self.root.query_pointer().mask & xc.Mod1Mask)
        except Exception:
            return False

    def set_type(self, wid, name):
        # Window type such as the KDE on-screen-display type, which is drawn above fullscreen windows
        if self.d:
            try:
                from Xlib import Xatom
                win = self.d.create_resource_object("window", wid)
                win.change_property(self.atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32, [self.atom(name)])
                self.d.flush()
            except Exception:
                pass
