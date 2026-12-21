"""
Which keys are grabbed, and what happens to each.

A binding with a command forwards it to the launcher over the socket (the launcher decides what it does, see kiosk/launcher/app.py); a binding without one only swallows the key. To block another shortcut, add a Binding here.
"""

import itertools
import string
from dataclasses import dataclass

from kiosk.shortcuts.keys import parse


@dataclass(frozen=True)
class Binding:
    mods: tuple             # "shift", "ctrl", "alt", "super"
    key: str                # X11 key name: F2, space, Tab, Escape, Delete, a, ...
    command: str = None     # sent to the launcher; None means the key is just swallowed
    sequence: bool = False  # starts a sequence (Alt+Tab): SEQUENCE bindings are grabbed until HOLD is released


HOLD = "alt"          # the modifier that is held during a sequence
END_COMMAND = "alt_up"  # sent to the launcher when HOLD is released

EXTRA_MODS = ("shift", "ctrl", "alt")


def with_extras(base, key, command=None):
    # The same key with every mix of Shift, Ctrl and Alt added to the base modifiers
    return [Binding(tuple(base) + extra, key, command)
            for n in range(len(EXTRA_MODS) + 1) for extra in itertools.combinations(EXTRA_MODS, n)]


BINDINGS = [
    Binding(("alt",), "F2"),
    Binding(("alt",), "F3"),
    Binding(("alt",), "F4"),
    Binding(("alt",), "space"),
    Binding(("alt",), "Tab", "tab", sequence=True),
    Binding(("alt", "shift"), "Tab", "backtab", sequence=True),
    Binding(("ctrl", "alt"), "t"),
    Binding(("ctrl", "alt"), "Delete", "power"),
    Binding(("ctrl",), "Escape"),
]
# The Win key itself, alone and with any mix of Shift, Ctrl and Alt held: back to the launcher
for _key in ("Super_L", "Super_R"):
    BINDINGS += with_extras((), _key, "home")
# Win+letter, alone and with any mix of Shift, Ctrl and Alt
for _letter in string.ascii_lowercase:
    BINDINGS += with_extras(("super",), _letter)

# Grabbed only while a sequence is in progress
SEQUENCE_BINDINGS = [
    Binding(("alt",), "Escape", "cancel"),  # leave the switcher without switching
    Binding(("alt",), "Delete", "close"),   # close the selected window
]


def all_bindings(conf):
    # BINDINGS plus the admin shortcut from config.toml (opens the admin panel)
    found = parse(conf["admin_shortcut"]) if conf["admin_shortcut"] else None
    if conf["admin_shortcut"] and not found:
        print(f"warning: ignoring admin_shortcut {conf['admin_shortcut']!r}: "
              "use modifiers and a key, such as Ctrl+Alt+Q", flush=True)
    return BINDINGS + ([Binding(found[0], found[1], "admin")] if found else [])
