"""
The key grab daemon: grabs every binding on the X11 root window and forwards the commands.

Runs as "python -m kiosk.shortcuts --serve", started by kiosk.shortcuts --block before KDE starts, so KWin's later grabs of the same keys fail. Exits when the X server goes away.
"""

import json
import os
import select
import signal
import sys

from kiosk import config, ipc
from kiosk.paths import CONFIG_FILE, SHORTCUTS_PIDFILE
from kiosk.shortcuts import bindings, control
from kiosk.shortcuts.keys import label


def die(msg):
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def serve():
    try:
        from Xlib import X, XK, display, error
    except ImportError:
        die("python-xlib is not installed. Install it with: apt install python3-xlib")
    if control.running():
        die("already running")
    masks = {"shift": X.ShiftMask, "ctrl": X.ControlMask, "alt": X.Mod1Mask, "super": X.Mod4Mask}
    locks = [0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask]  # Caps Lock and Num Lock variants
    relevant = X.ShiftMask | X.ControlMask | X.Mod1Mask | X.Mod4Mask
    try:
        d = display.Display()
    except Exception as ex:
        die(f"cannot open the X display: {ex}")
    root = d.screen().root

    def mask_of(b):
        return sum(masks[m] for m in b.mods)

    def code_of(b):
        return d.keysym_to_keycode(XK.string_to_keysym(b.key))

    def grab(b):
        # True when every lock variant of the combination was grabbed
        code = code_of(b)
        if not code:
            return False
        caught = error.CatchError(error.BadAccess)
        for lock in locks:
            root.grab_key(code, mask_of(b) | lock, True, X.GrabModeAsync, X.GrabModeAsync, onerror=caught)
        d.sync()
        return not caught.get_error()

    def ungrab(b):
        for lock in locks:
            root.ungrab_key(code_of(b), mask_of(b) | lock)
        d.sync()

    conf = config.read_quietly(CONFIG_FILE)
    active = bindings.all_bindings(conf)
    grabbed, failed = 0, []
    for b in active:
        if grab(b):
            grabbed += 1
        else:
            failed.append(label(b.mods, b.key))
    SHORTCUTS_PIDFILE.write_text(str(os.getpid()))
    try:
        print(json.dumps({"pid": os.getpid(), "grabbed": grabbed, "total": len(active), "failed": failed}),
              flush=True)
    except BrokenPipeError:
        pass
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    table = {(code_of(b), mask_of(b)): b for b in active}
    extra = {(code_of(b), mask_of(b)): b for b in bindings.SEQUENCE_BINDINGS}
    hold = masks[bindings.HOLD]
    sequence = False
    try:
        while True:
            while d.pending_events():
                ev = d.next_event()
                if ev.type != X.KeyPress:
                    continue
                key = (ev.detail, ev.state & relevant)
                b = table.get(key) or (extra.get(key) if sequence else None)
                if not b or not b.command:
                    continue
                if b.sequence and not sequence:
                    sequence = True
                    for e in bindings.SEQUENCE_BINDINGS:
                        grab(e)
                ipc.send(b.command)
            if sequence and not root.query_pointer().mask & hold:
                sequence = False  # the hold modifier was released: the switcher commits
                for e in bindings.SEQUENCE_BINDINGS:
                    ungrab(e)
                ipc.send(bindings.END_COMMAND)
            select.select([d.fileno()], [], [], 0.05 if sequence else None)
    except Exception:  # the X server is gone
        pass
    finally:
        SHORTCUTS_PIDFILE.unlink(missing_ok=True)
    return 0
