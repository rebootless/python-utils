"""Reading config.toml: defaults for every key, and turning [[app]] / [[power]] tables into entries."""

import configparser
import os
import re
import shlex
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Defaults for the top-level keys; config.toml overrides them (see config.example.toml)
DEFAULTS = {
    "admin_shortcut": "Ctrl+Alt+Q",
    "audio": True,
    "wifi": True,
    "notes": ["Alt+Tab: switch windows", "Ctrl+Alt+Del: power management"],
    "wallpaper": "",
    "icon_theme": "",
    # Programs that can open a terminal or run commands; terminated when detected
    "kill": [
        "konsole", "yakuake", "xterm", "uxterm", "gnome-terminal", "xfce4-terminal", "mate-terminal",
        "lxterminal", "qterminal", "alacritty", "kitty", "foot", "wezterm", "terminator", "tilix",
        "dolphin", "kate", "kwrite", "krusader", "pcmanfm", "nautilus", "thunar", "nemo",
        "krunner", "plasma-systemmonitor", "systemsettings", "plasma-discover",
    ],
    "theme": {},  # colors, see kiosk/launcher/theme.py
}

# Last parts of desktop file names that say nothing about the window class
GENERIC = {"desktop", "app", "client", "launcher"}
# Commands that only start another program, so their name says nothing about the window class
WRAPPERS = {"flatpak", "env", "sh", "bash", "python", "python3", "java", "wine"}


@dataclass
class Entry:
    # One button: an [[app]] tile or a [[power]] button
    name: str
    icon: str | None
    argv: list
    confirm: bool = False
    match: set = field(default_factory=set)  # window classes that belong to this application
    release: bool = False  # [[power]] only: the launcher quits before running it (needed for a clean log out)


def load(path):
    # config.toml merged over DEFAULTS; exits with a message when it cannot be read
    try:
        with open(path, "rb") as f:
            conf = tomllib.load(f)
    except OSError as ex:
        sys.exit(f"Error: cannot read {path}: {ex}")
    except tomllib.TOMLDecodeError as ex:
        sys.exit(f"Error: invalid config {path}: {ex}")
    return {**DEFAULTS, **conf}


def read_quietly(path):
    # Same as load(), but returns the defaults when the file is missing or broken (for kiosk.shortcuts)
    try:
        with open(path, "rb") as f:
            return {**DEFAULTS, **tomllib.load(f)}
    except (OSError, tomllib.TOMLDecodeError):
        return dict(DEFAULTS)


def app_dirs():
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    data_dirs = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    flatpak = [Path.home() / ".local/share/flatpak/exports/share", Path("/var/lib/flatpak/exports/share")]
    dirs = [data_home, *(Path(d) for d in data_dirs if d), *flatpak]
    return [d / "applications" for d in dirs]


def find_desktop(ref):
    path = Path(ref).expanduser()
    if path.is_absolute():
        return path
    for d in app_dirs():
        try:
            if (d / ref).is_file():
                return d / ref
        except OSError:  # unreadable directory in XDG_DATA_DIRS
            continue
    return path


def resolve(table):
    # One [[app]] or [[power]] table to an Entry, or ValueError
    name, icon, cmd = table.get("name"), table.get("icon"), table.get("exec")
    match = set()
    wm = table.get("wm_class", [])
    match.update(c.lower() for c in ([wm] if isinstance(wm, str) else wm))
    if "desktop" in table:
        path = find_desktop(table["desktop"])
        if not path.is_file():
            raise ValueError(f"desktop file not found: {table['desktop']}")
        cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        cp.optionxform = str
        cp.read(path, encoding="utf-8")
        if not cp.has_section("Desktop Entry"):
            raise ValueError(f"not a desktop entry: {path}")
        d = cp["Desktop Entry"]
        name = name or d.get("Name")
        icon = icon or d.get("Icon")
        cmd = cmd or d.get("Exec")
        stem = path.name.removesuffix(".desktop").lower()
        match.add(stem)
        if stem.rsplit(".", 1)[-1] not in GENERIC:
            match.add(stem.rsplit(".", 1)[-1])
        if d.get("StartupWMClass"):
            match.add(d["StartupWMClass"].lower())
    if not cmd:
        raise ValueError(f"no command in entry: {dict(table)}")
    # Drop field codes (%U, %f, ...) and Flatpak's @@u / @@ markers
    cmd = re.sub(r"%(.)", lambda m: "%" if m.group(1) == "%" else "", cmd)
    argv = [a for a in shlex.split(cmd) if not a.startswith("@@")]
    if not argv:
        raise ValueError(f"empty command in entry: {dict(table)}")
    argv[0] = os.path.expanduser(argv[0])
    if shutil.which(argv[0]) is None:
        raise ValueError(f"command not found: {argv[0]}")
    base = Path(argv[0]).name.lower().removesuffix(".appimage")
    if base not in WRAPPERS:
        match.add(base)
    match.update(a.split("=", 1)[1].lower() for a in argv if a.startswith("--command="))
    name = name or Path(argv[0]).name
    match.add(name.lower())
    return Entry(name, icon, argv, bool(table.get("confirm", False)), match, bool(table.get("release", False)))


def resolve_all(conf, section):
    # ([Entry], [skipped messages]) for "app" or "power"
    entries, skipped = [], []
    for i, table in enumerate(conf.get(section, []), 1):
        try:
            entries.append(resolve(table))
        except (ValueError, KeyError, AttributeError, TypeError, OSError) as ex:
            skipped.append(f"{section} #{i}: {ex}")
    return entries, skipped
