"""Shortcut strings such as "Ctrl+Alt+Q" to modifiers and an X11 key name."""

MODS = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift",
        "super": "super", "meta": "super", "win": "super"}
KEYS = {"esc": "Escape", "del": "Delete", "pgup": "Prior", "pgdown": "Next", "return": "Return",
        "enter": "Return", "space": "space", "tab": "Tab", "backspace": "BackSpace"}


def parse(text):
    # (modifiers, key name), or None when the text is not a combination of modifiers and a key
    parts = [p.strip() for p in str(text).split("+") if p.strip()]
    if len(parts) < 2 or any(p.lower() not in MODS for p in parts[:-1]):
        return None
    key = parts[-1]
    return tuple(MODS[p.lower()] for p in parts[:-1]), KEYS.get(key.lower(), key.lower() if len(key) == 1 else key)


def label(mods, key):
    return "+".join([m.capitalize() for m in mods] + [key.upper() if len(key) == 1 else key[0].upper() + key[1:]])
