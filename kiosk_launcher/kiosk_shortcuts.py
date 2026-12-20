#!/usr/bin/env python3

# Block the keyboard shortcuts that let a kiosk user leave the launcher.
# Run as the kiosk user, without sudo.
#
# Alt+Tab and Alt+Shift+Tab are grabbed too and handled here: the daemon activates the next or
# previous window itself (EWMH _NET_ACTIVE_WINDOW), so KDE's switcher, which can close windows,
# never appears.
#
# The combinations are grabbed on the X11 root window before KDE starts, so KWin and the
# shortcut daemon never see them. The Win key on its own is cleared in kwinrc.

import argparse
import itertools
import json
import os
import select
import shlex
import shutil
import signal
import string
import subprocess
import sys
from pathlib import Path

PIDFILE = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / f"kiosk_shortcuts-{os.getuid()}.pid"

# Win key on its own (also grabbed below, this is the second layer): kwinrc [ModifierOnlyShortcuts] Meta
WIN_KEY_BLOCKED = ""
WIN_KEY_STOCK = "org.kde.plasmashell,/PlasmaShell,org.kde.PlasmaShell,activateLauncherMenu"

# Grabbed combinations: (modifiers, X11 key name)
GRABS = [
    (("alt",), "F2"),
    (("alt",), "F3"),
    (("alt",), "F4"),
    (("alt",), "space"),
    (("alt",), "Tab"),
    (("alt", "shift"), "Tab"),
    (("ctrl", "alt"), "t"),
    (("ctrl",), "Escape"),
]
# The Win key itself, alone and with any mix of Shift, Ctrl and Alt held
GRABS += [(extra, key)
          for key in ("Super_L", "Super_R")
          for n in range(4)
          for extra in itertools.combinations(("shift", "ctrl", "alt"), n)]
# Win+letter, alone and with any mix of Shift, Ctrl and Alt
GRABS += [(("super", *extra), letter)
          for letter in string.ascii_lowercase
          for n in range(4)
          for extra in itertools.combinations(("shift", "ctrl", "alt"), n)]


def die(msg):
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def name(mods, key):
    return "+".join([m.capitalize() for m in mods] + [key.upper() if len(key) == 1 else key[0].upper() + key[1:]])


def running():
    # PID of the running grab daemon, or None
    try:
        pid = int(PIDFILE.read_text())
        if "kiosk_shortcuts" not in Path(f"/proc/{pid}/cmdline").read_text():
            return None
    except (OSError, ValueError):
        return None
    return pid


def switchable(d, win):
    # Windows Alt+Tab may go to: normal clients that are not on skip-taskbar and are not docks
    try:
        state = win.get_full_property(d.intern_atom("_NET_WM_STATE"), 0)
        kinds = win.get_full_property(d.intern_atom("_NET_WM_WINDOW_TYPE"), 0)
    except Exception:
        return False
    if state and d.intern_atom("_NET_WM_STATE_SKIP_TASKBAR") in state.value:
        return False
    bad = {d.intern_atom("_NET_WM_WINDOW_TYPE_DOCK"), d.intern_atom("_NET_WM_WINDOW_TYPE_DESKTOP")}
    return not (kinds and bad & set(kinds.value))


def windows_by_recency(d, root):
    # Most recently used first, from the window manager's stacking order
    prop = root.get_full_property(d.intern_atom("_NET_CLIENT_LIST_STACKING"), 0)
    if not prop:
        return []
    found = [d.create_resource_object("window", w) for w in reversed(list(prop.value))]
    return [w for w in found if switchable(d, w)]


def activate(d, root, win):
    from Xlib import X, protocol
    event = protocol.event.ClientMessage(
        window=win, client_type=d.intern_atom("_NET_ACTIVE_WINDOW"), data=(32, [2, X.CurrentTime, 0, 0, 0]))
    root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    d.flush()


def serve():
    # Hold the grabs until the X server goes away or the daemon is stopped
    try:
        from Xlib import X, XK, display, error
    except ImportError:
        die("python-xlib is not installed. Install it with: apt install python3-xlib")
    if running():
        die("already running")
    masks = {"shift": X.ShiftMask, "ctrl": X.ControlMask, "alt": X.Mod1Mask, "super": X.Mod4Mask}
    locks = [0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask]  # Caps Lock and Num Lock variants
    try:
        d = display.Display()
    except Exception as ex:
        die(f"cannot open the X display: {ex}")
    root = d.screen().root
    grabbed, failed = 0, []
    for mods, key in GRABS:
        code = d.keysym_to_keycode(XK.string_to_keysym(key))
        if code == 0:
            failed.append(name(mods, key))
            continue
        caught = error.CatchError(error.BadAccess)
        for lock in locks:
            root.grab_key(code, sum(masks[m] for m in mods) | lock, True,
                          X.GrabModeAsync, X.GrabModeAsync, onerror=caught)
        d.sync()
        if caught.get_error():
            failed.append(name(mods, key))
        else:
            grabbed += 1
    PIDFILE.write_text(str(os.getpid()))
    try:
        print(json.dumps({"pid": os.getpid(), "grabbed": grabbed, "failed": failed}), flush=True)
    except BrokenPipeError:
        pass
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    tab = d.keysym_to_keycode(XK.string_to_keysym("Tab"))
    order, index = [], 0  # the window order and position of the Alt+Tab sequence in progress
    try:
        while True:
            while d.pending_events():
                ev = d.next_event()
                if ev.type != X.KeyPress or ev.detail != tab:
                    continue  # the other grabbed keys are dropped
                if not order:
                    order, index = windows_by_recency(d, root), 0
                if len(order) > 1:
                    step = -1 if ev.state & X.ShiftMask else 1
                    index = (index + step) % len(order)
                    activate(d, root, order[index])
            if order and not root.query_pointer().mask & X.Mod1Mask:
                order = []  # Alt was released: the next Alt+Tab starts a new sequence
            select.select([d.fileno()], [], [], 0.05 if order else None)
    except Exception:  # the X server is gone
        pass
    finally:
        PIDFILE.unlink(missing_ok=True)
    return 0


def start():
    pid = running()
    if pid:
        print(f"already running: pid {pid}")
        return
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         start_new_session=True, text=True)
    line = p.stdout.readline()
    if not line:
        die(f"the key grab daemon did not start: {p.stderr.read().strip()}")
    info = json.loads(line)
    print(f"started: pid {info['pid']}, {info['grabbed']} of {len(GRABS)} key combinations grabbed")
    if info["failed"]:
        print("warning: not grabbed, taken by another program: " + ", ".join(info["failed"]), file=sys.stderr)
    p.stdout.close()
    p.stderr.close()


def stop():
    pid = running()
    if pid:
        os.kill(pid, signal.SIGTERM)
        print(f"stopped: pid {pid}")


def win_key(tool, value, dry_run):
    cmd = [tool, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta", value]
    print(f"{'would run' if dry_run else 'run'}: {shlex.join(cmd)}")
    if not dry_run and subprocess.run(cmd).returncode != 0:
        die(f"command failed: {shlex.join(cmd)}")


def main():
    ap = argparse.ArgumentParser(
        description="Block or restore the Win key, Win+letters, Alt+F2, Alt+F3, Alt+F4, Alt+Space, "
                    "Ctrl+Alt+T and Ctrl+Esc. Run it as the kiosk user, without sudo.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--block", action="store_true", help="block the shortcuts")
    mode.add_argument("--restore", action="store_true", help="restore the stock shortcuts")
    mode.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--dry-run", action="store_true", help="show what would be done, change nothing")
    args = ap.parse_args()

    if os.geteuid() == 0:
        die("do not run as root; run as the kiosk user")
    if args.serve:
        return serve()
    tool = shutil.which("kwriteconfig6")
    if tool is None:
        die("kwriteconfig6 is not installed. Install it with: apt install libkf6config-bin")
    print("")
    print("==> Blocking shortcuts..." if args.block else "==> Restoring shortcuts...")
    if args.block:
        win_key(tool, WIN_KEY_BLOCKED, args.dry_run)
        if args.dry_run:
            print(f"would start: key grab daemon ({len(GRABS)} key combinations)")
        else:
            start()
    else:
        if args.dry_run:
            print(f"would stop: key grab daemon (pid {running()})" if running() else "no key grab daemon running")
        else:
            stop()
        win_key(tool, WIN_KEY_STOCK, args.dry_run)
    print("")
    print("==> Dry run: nothing was changed" if args.dry_run else "==> Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
