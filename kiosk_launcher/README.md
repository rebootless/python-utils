# Kiosk-Launcher

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Debian](https://img.shields.io/badge/Debian-13-A81D33?logo=debian&logoColor=white)](https://www.debian.org/)
[![KDE Plasma](https://img.shields.io/badge/KDE_Plasma-6-1D99F3?logo=kde&logoColor=white)](https://kde.org/plasma-desktop/)
[![X11](https://img.shields.io/badge/Session-X11-F28834)](https://www.x.org/)

[![python3-pyqt6](https://img.shields.io/badge/python3--pyqt6-41CD52?logo=qt&logoColor=white)](https://packages.debian.org/trixie/python3-pyqt6)
[![python3-xlib](https://img.shields.io/badge/python3--xlib-3776AB?logo=python&logoColor=white)](https://packages.debian.org/trixie/python3-xlib)
[![libkf6config-bin](https://img.shields.io/badge/libkf6config--bin-1D99F3?logo=kde&logoColor=white)](https://packages.debian.org/trixie/libkf6config-bin)
[![pulseaudio-utils](https://img.shields.io/badge/pulseaudio--utils-A81D33?logo=debian&logoColor=white)](https://packages.debian.org/trixie/pulseaudio-utils)
[![network-manager](https://img.shields.io/badge/network--manager-4E9A06?logo=debian&logoColor=white)](https://packages.debian.org/trixie/network-manager)

Fullscreen application launcher for a single KDE Plasma user.
The kiosk user sees tiles for the applications you list.
Applications are given as a `.desktop` file from the standard application menu or as a path to an executable.

| Feature | How it works |
|---------|--------------|
| Tiles | one click starts an application; a running one shows a green dot and a close button |
| Alt+Tab | own window switcher in the middle of the screen: pick a window or close it |
| Ctrl+Alt+Del | power window (Restart, Shut Down, Lock, Log Out, Switch User) |
| Win | back to the launcher |
| Admin shortcut | admin panel with an optional password: restart, quit, release the shortcuts |
| Kill list | terminals, file managers and similar programs are terminated as soon as they start |
| Self-healing | closing or killing the launcher starts it again |
| Sound | speaker button in the top right corner: output and input device pickers and volume sliders |
| Wi-Fi | Wi-Fi button next to it: on/off switch and a list of networks to join |
| Windows, Power | two more buttons in the corner open the Alt+Tab window list and the power window with the mouse |

> [!IMPORTANT]
> The launcher does not replace the desktop, it only covers it. Before using it as a kiosk:
> - **Remove the KDE panel** (right click, Edit Mode, Remove Panel).
> - **Disable the screen edges and hot corners.** Moving the cursor to the top left corner opens KDE's window overview, an alternative to Alt+Tab. In System Settings, Workspace Behavior, Screen Edges, set every edge and corner to "No Action".
> - **Set an admin password**: `kiosk_launcher --set-admin-password`. Without it anyone who knows the admin shortcut can quit the launcher.

## Requirements

- Debian 13, KDE Plasma 6, X11 session
- Python 3.11+
- `python3-pyqt6`
- `python3-xlib`
- `libkf6config-bin` (`kwriteconfig6`)
- `pulseaudio-utils` (`pactl`)
- `network-manager` (`nmcli`, for the Wi-Fi button; already there on a KDE desktop)

```bash
sudo apt install python3-pyqt6 python3-xlib libkf6config-bin pulseaudio-utils  # once, as an administrator
```

## Install

Run as the kiosk user:

```bash
python3 install.py
```

Installed files (all under the current user's home):

| Path | Purpose |
|------|---------|
| `~/.local/share/kiosk_launcher/kiosk/` | the code (the `kiosk` package) |
| `~/.local/bin/kiosk_launcher` | the launcher command |
| `~/.local/bin/kiosk_shortcuts` | blocks or restores the shortcuts (starts a small background key grabber) |
| `~/.config/kiosk_launcher/config.toml` | configuration (created only if missing, or replaced with `--overwrite`) |
| `~/.config/autostart/kiosk_launcher.desktop` | starts the launcher at login |
| `~/.config/plasma-workspace/env/kiosk_shortcuts.sh` | blocks the shortcuts at every login, before Plasma starts |

### Options

| Option | Description |
|--------|-------------|
| `--config FILE` | config to install instead of `config.example.toml` |
| `--overwrite` | replace the existing config too; the old one is saved as `config.toml.bak` |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

### Examples

```bash
# Install with the example config
python3 install.py

# Start from your own config
python3 install.py --config my_config.toml

# Reinstall and replace the config (old one saved as config.toml.bak)
python3 install.py --overwrite

# Preview only
python3 install.py --dry-run

# Non-interactive
python3 install.py --yes
```

> [!NOTE]
> Re-running the installer is safe: unchanged files are left alone, code files that no longer exist are removed, and an existing `config.toml` is kept unless you pass `--overwrite`. An old `apps.toml` is renamed to `config.toml`.

## Configuration

Edit `~/.config/kiosk_launcher/config.toml`. `config.example.toml` is the commented reference.

### Applications

```toml
# APT
[[app]]
desktop = "firefox-esr.desktop"

# Flathub: the .desktop file name is the app ID plus ".desktop"
[[app]]
desktop = "com.valvesoftware.Steam.desktop"

# AppImage: skipped until the file exists and is executable
[[app]]
exec = "~/Applications/PolyMC-Linux-amd64-8.1.AppImage"
name = "PolyMC"
icon = "~/Applications/PolyMC.png"
```

| Key | Description |
|-----|-------------|
| `desktop` | file name or full path of a `.desktop` file. A bare name is looked up in `$XDG_DATA_HOME/applications` and `$XDG_DATA_DIRS` (covers `/usr/share/applications`); Flatpak exports (user and system) are always searched too. Name, icon and command come from the file; `%U`, `%f` and similar codes are dropped |
| `exec` | command line, split like a shell would; a leading `~` is expanded |
| `name`, `icon` | override the label and the icon for any `[[app]]` or `[[power]]`; `icon` is a theme icon name or a path to an image (`~` is expanded; a missing file falls back to the default icon) |
| `confirm` | `true` asks Yes/No before running the entry |
| `wm_class` | window class(es) of the application, for the close button of its tile (see below) |

Entries whose program is missing are skipped.

To find a `.desktop` file:

```bash
grep -il firefox /usr/share/applications/*.desktop

# Flatpak: the app ID plus ".desktop"
flatpak list --app --columns=application
ls ~/.local/share/flatpak/exports/share/applications/ /var/lib/flatpak/exports/share/applications/
```

**Running applications.** The launcher recognizes an open application by its window: the window class is compared with the `.desktop` file name, its `StartupWMClass`, the command and the name, and the process the launcher started is matched by pid. While it is open the tile shows a green dot and a close button, which asks the window to close. If a tile never shows the dot, find the class with `xprop WM_CLASS` (click the window) and set it:

```toml
[[app]]
exec = "~/Applications/Game.AppImage"
wm_class = "Game"
```

### Top-Level Keys

They must stay above the first `[[app]]`.

| Key | Default | Description |
|-----|---------|-------------|
| `admin_shortcut` | `"Ctrl+Alt+Q"` | opens the admin panel; `""` disables it. Grabbed at login, so a change needs a new login |
| `audio` | `true` | `false` hides the speaker button |
| `wifi` | `true` | `false` hides the Wi-Fi button |
| `notes` | Alt+Tab, Ctrl+Alt+Del | hints in the bottom right corner, one line each; `[]` hides them |
| `kill` | terminals, file managers, ... | programs terminated when they start (see Kill List) |
| `wallpaper` | none | background image; without it a dark gradient is drawn |
| `icon_theme` | system theme | icon theme for the tiles, for example `"Papirus-Dark"` from `apt install papirus-icon-theme` |

### Theme

Colors can be changed in a `[theme]` table (keep it above the first `[[app]]`):

```toml
[theme]
accent = "#ff8a4c"
bg_from = "#101010"
bg_to = "#2a1a10"
```

All color names and their defaults are at the top of `kiosk/launcher/theme.py`.

The look itself (sizes, radii, fonts, hover states) is the stylesheet `kiosk/launcher/theme.qss`, written in Qt Style Sheets, a subset of CSS. Colors in it are `$name` placeholders filled from the palette. To change the look without touching the code, put your own rules into `~/.config/kiosk_launcher/theme.qss`; the file is added after the built-in one, so its rules win, and the same `$name` placeholders work in it:

```css
QLabel#clock { font-size: 64px; }
QToolButton#tile { border-radius: 28px; }
* { font-family: "Inter"; }
```

The launcher reads it at start; restart the launcher from the admin panel to apply a change.

### Validation

```bash
~/.local/bin/kiosk_launcher --check
```

```
ok    Steam: flatpak run --branch=stable --arch=x86_64 --command=steam com.valvesoftware.Steam
ok    audio: pactl
ok    wifi: nmcli
ok    kill list: 27 programs
warn  admin password: not set (run kiosk_launcher --set-admin-password)
skip  app #6: command not found: /home/kiosk/Applications/PolyMC-Linux-amd64-8.1.AppImage
```

The exit code is `0` only when every entry is usable.

## Power Window

Ctrl+Alt+Del opens a window in the middle of the screen with the `[[power]]` buttons. Restart, Shut Down, Lock, Log Out and Switch User are on by default; Sleep and Hibernate are commented out in `config.example.toml`. A button uses the same keys as an `[[app]]` (`name`, `exec`, `icon`, `confirm`) and one more, `release = true`: the launcher quits right after starting the command. Log Out needs it, because KDE waits for every window to close while logging out. Whatever a button's command prints goes to `~/.config/kiosk_launcher/MM-DD-YYYY_HH-MM-SS.log`; the file is removed again when the command printed nothing.

| Button | Command | Confirm |
|--------|---------|---------|
| Sleep (off) | `systemctl suspend` | |
| Hibernate (off) | `systemctl hibernate` | |
| Restart | `systemctl reboot` | yes |
| Shut Down | `systemctl poweroff` | yes |
| Lock | `loginctl lock-session` | |
| Log Out | KDE `org.kde.Shutdown` over D-Bus, with `release = true` | yes |
| Switch User | locks the session, then asks SDDM for the greeter (`org.freedesktop.DisplayManager`) | |

## Window Switcher

Alt+Tab shows every open window (the launcher and its own windows are not listed) with its icon and title:

| Keys | Action |
|------|--------|
| Alt+Tab, Alt+Shift+Tab | next, previous window; release Alt to switch |
| Alt+Delete | close the selected window |
| Alt+Esc | leave without switching |
| mouse | click a window to switch to it, click its × to close it |

A quick Alt+Tab switches at once without showing the list. The Win key brings the launcher to the front.

## Admin Panel

The admin shortcut (default Ctrl+Alt+Q) opens a panel with the config path, the shortcut state and three actions: release or block the shortcuts, restart the launcher (re-reads the config), quit the launcher and release the shortcuts.

```bash
~/.local/bin/kiosk_launcher --set-admin-password  # set, or remove with an empty password
```

The password is stored as a salted PBKDF2 hash in `~/.config/kiosk_launcher/admin_password` (mode 600). Without it the panel opens without asking.

## Kill List

The `kill` key lists programs that are terminated as soon as they start: SIGTERM first, SIGKILL after 3 seconds, checked every 1.5 seconds, only the kiosk user's own processes. The default list is every terminal, file manager and similar program that can open a terminal: `konsole`, `dolphin`, `kate`, `kwrite`, `krunner`, `xterm`, `alacritty`, `kitty`, `nautilus`, `thunar` and others (see `config.example.toml`). Names are process names. A program that is also an `[[app]]` is never terminated.

```toml
kill = ["konsole", "dolphin", "kate", "code"]
```

## Top Right Buttons

Four round buttons sit in the top right corner: **Windows**, **Sound**, **Wi-Fi** and **Power**.

**Windows** opens the Alt+Tab list (the launcher itself is not in it) and keeps it open until you pick a window, close one with its ×, click the background or press Esc. **Power** opens the Ctrl+Alt+Del window and is hidden when no `[[power]]` entry is usable. Sound and Wi-Fi open a card under their button; a click on the background, on a tile or Esc closes it, and the button opens only one card at a time.

**Speaker** (`audio = true`, needs `pactl`):

- **Output**: device picker and volume slider for the headphones or speakers.
- **Input**: device picker and volume slider for the microphone.

Every usable port is listed on its own ("Headphones", "HDMI", ...), unplugged ports are not. Picking one makes it the default and moves the running streams to it. Monitor sources are not listed. The list is re-read every 2.5 seconds while the card is open.

**Wi-Fi** (`wifi = true`, needs `nmcli`):

- The switch in the header turns Wi-Fi on and off.
- The list shows the visible networks, strongest first, with the connected one on top. A lock marks a protected network.
- A click joins a network. A saved or open network connects at once; a new protected one asks for the password first, which is handed to `nmcli` on stdin (it never appears on a command line). Errors from NetworkManager are shown under the header.
- The button's icon shows the signal of the connected network and is crossed out while Wi-Fi is off.

Only Wi-Fi is handled; other kinds of connections are not touched.

## Blocked Shortcuts

`kiosk_shortcuts` blocks these shortcuts for the kiosk user:

| Shortcut | What happens |
|----------|--------------|
| Win (alone, left and right) | brings the launcher to the front |
| Win+letter, also with any mix of Shift, Ctrl and Alt | blocked |
| Alt+F2, Alt+F3, Alt+F4, Alt+Space | blocked |
| Ctrl+Alt+T, Ctrl+Esc | blocked |
| Alt+Tab, Alt+Shift+Tab | the launcher's window switcher |
| Ctrl+Alt+Del | the launcher's power window |
| `admin_shortcut` | the launcher's admin panel |

While the Win key is held, every other key is swallowed too (X11 keeps the grab until Win is released), so all Win+key combinations are dead, not only Win+letters.

A small background process grabs the combinations on the X11 root window, so neither KWin nor KDE's shortcut daemon sees them. This works for any KDE action bound to those keys, without knowing the action names, and with Caps Lock and Num Lock on. The Win key on its own is also cleared in `kwinrc` (`[ModifierOnlyShortcuts] Meta`).

`install.py` adds a login hook that starts it before Plasma starts, at every login. It must start first: a combination already taken by KDE cannot be grabbed, and is reported as a warning. The process exits when the X session ends. When the launcher is not running, the keys that need it (Alt+Tab, Ctrl+Alt+Del, Win, the admin shortcut) do nothing.

```bash
~/.local/bin/kiosk_shortcuts --block --dry-run  # show what would be done
~/.local/bin/kiosk_shortcuts --block            # apply by hand
~/.local/bin/kiosk_shortcuts --restore          # stop the grabber, restore the Win key
```

`--block` by hand in a running Plasma session blocks only the combinations KDE has not grabbed; log in again to get all of them. `--restore` takes effect at once.

```bash
pgrep -af kiosk.shortcuts  # the grabber is running
```

## Architecture

```
kiosk_launcher/
├── install.py, uninstall.py     installer and uninstaller (no sudo, no root)
├── config.example.toml          the commented reference config
└── kiosk/                       the Python package that gets installed
    ├── paths.py                 every directory, file and socket in one place
    ├── config.py                config.toml: defaults, [[app]] / [[power]] to Entry objects
    ├── password.py              admin password hashing
    ├── ipc.py                   sends a command to the launcher (client side of the socket)
    ├── launcher/                kiosk_launcher
    │   ├── cli.py               command line: run, --check, --set-admin-password
    │   ├── supervisor.py        restarts the launcher when it exits
    │   ├── app.py               builds the Qt application; maps commands to actions
    │   ├── server.py            the launcher's end of the socket (command registry)
    │   ├── theme.py             colors; builds the stylesheet from theme.qss
    │   ├── theme.qss            the stylesheet (Qt Style Sheets)
    │   ├── xwin.py              list, activate and close windows (EWMH)
    │   ├── watchdog.py          the kill list
    │   ├── pactl.py             audio through pactl
    │   ├── nmcli.py             Wi-Fi through nmcli
    │   ├── icons.py             theme icon or image file
    │   └── widgets/             one file per window or building block
    │       ├── window.py        main window: clock, top right buttons, tiles, notes
    │       ├── tile.py          application tile
    │       ├── switcher.py      Alt+Tab window list
    │       ├── popup.py         base class of centered windows
    │       ├── power_panel.py   Ctrl+Alt+Del window
    │       ├── admin_panel.py   admin panel
    │       ├── popover.py       base class of the cards under the top right buttons
    │       ├── audio.py         sound card: device pickers and sliders
    │       ├── wifi.py          Wi-Fi card: switch and network list
    │       └── notes.py         key hints
    └── shortcuts/               kiosk_shortcuts
        ├── cli.py               command line: --block, --restore
        ├── bindings.py          the table: which key does what
        ├── keys.py              "Ctrl+Alt+Q" to modifiers and a key name
        ├── daemon.py            grabs the keys, forwards commands
        ├── control.py           start, stop and query the daemon
        └── kwin.py              the Win key in kwinrc
```

The two programs only talk through a Unix socket (`$XDG_RUNTIME_DIR/kiosk_launcher-UID.sock`, one command per line). `kiosk.shortcuts` never imports Qt and the launcher never grabs keys, so either can be changed or replaced on its own. Dependencies point one way: `widgets` use `launcher/*` helpers, which use the top-level modules (`config`, `paths`, `password`, `ipc`).

### Where To Change What

| I want to | Change |
|-----------|--------|
| block another shortcut | add a `Binding` to `BINDINGS` in `kiosk/shortcuts/bindings.py` |
| make a key do something in the launcher | give its `Binding` a command, then add `server.register("name", action)` in `kiosk/launcher/app.py` |
| add a new window (panel) | subclass `Popup` in a new file in `kiosk/launcher/widgets/`, create it in `window.py`, register a command for it |
| change colors | `[theme]` in `config.toml`, or `PALETTE` in `kiosk/launcher/theme.py` |
| change fonts, sizes, shapes | `kiosk/launcher/theme.qss`, or your own rules in `~/.config/kiosk_launcher/theme.qss` |
| change the tile look or size | `kiosk/launcher/widgets/tile.py` |
| add a top-level config key | its default in `DEFAULTS` in `kiosk/config.py`, then read `conf["key"]` where it is needed |
| change how windows are matched to tiles | `windows_of` in `kiosk/launcher/widgets/window.py`, `resolve` in `kiosk/config.py` |
| change the default kill list | `DEFAULTS["kill"]` in `kiosk/config.py` and `config.example.toml` |

### Running From A Checkout

```bash
python3 -m kiosk.launcher --check -c config.example.toml   # from the repository root
python3 -m kiosk.launcher -c config.example.toml
python3 -m kiosk.shortcuts --block --dry-run
```

## Uninstall

Run as the kiosk user:

```bash
python3 uninstall.py
```

| Option | Description |
|--------|-------------|
| `--purge` | also delete `~/.config/kiosk_launcher` (the config and the admin password) |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

```bash
python3 uninstall.py --dry-run      # preview
python3 uninstall.py --yes          # restore shortcuts, remove code and hooks, keep the config
python3 uninstall.py --purge --yes  # remove everything
```

The uninstaller stops the key grabber and resets the Win key first; the shortcuts work again immediately.

## Notes

- The launcher stays open as a fullscreen window. Each click starts the application as a separate detached process, so several can run at once (Steam and Discord, for example). Applications open on top of the launcher; get back with the Win key. Closing the launcher window does nothing, and if the launcher process is killed it starts again within a second. Closing it stops no application.
- A second click on a tile starts another instance. Single-instance applications such as Steam and Discord normally just raise the running window.
- This is not a security boundary. Other restrictions (KDE Kiosk in the user's `kdeglobals`) are a separate step. An application from the list that can open a terminal or run commands defeats the restriction, and the kill list only covers the programs it names.
- The popups are drawn above fullscreen windows with a KDE window type; this was tested against a minimal window manager, so check Alt+Tab and Ctrl+Alt+Del over a fullscreen application on your system.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
