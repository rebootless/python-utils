# Kiosk-Launcher

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![python3-pyqt6](https://img.shields.io/badge/apt-python3--pyqt6-41CD52?logo=qt&logoColor=white)](https://packages.debian.org/trixie/python3-pyqt6)
[![python3-xlib](https://img.shields.io/badge/apt-python3--xlib-3776AB?logo=python&logoColor=white)](https://packages.debian.org/trixie/python3-xlib)
[![libkf6config-bin](https://img.shields.io/badge/apt-libkf6config--bin-1D99F3?logo=kde&logoColor=white)](https://packages.debian.org/trixie/libkf6config-bin)
[![pulseaudio-utils](https://img.shields.io/badge/apt-pulseaudio--utils-A81D33?logo=debian&logoColor=white)](https://packages.debian.org/trixie/pulseaudio-utils)
[![Debian](https://img.shields.io/badge/Debian-13-A81D33?logo=debian&logoColor=white)](https://www.debian.org/)
[![KDE Plasma](https://img.shields.io/badge/KDE_Plasma-6-1D99F3?logo=kde&logoColor=white)](https://kde.org/plasma-desktop/)
[![X11](https://img.shields.io/badge/X11-session-F28834)](https://www.x.org/)

Fullscreen application launcher for a single KDE Plasma user. 
The kiosk user sees tiles for the applications you list. 
Applications are given as a `.desktop` file from the standard application menu or as a path to an executable.

> [!IMPORTANT]
> The launcher does not replace the desktop, it only covers it. Before using it as a kiosk:
> - **Remove the KDE panel** (right click, Edit Mode, Remove Panel).
> - **Disable the screen edges and hot corners.** Moving the cursor to the top left corner opens KDE's window overview, an alternative to Alt+Tab. In System Settings, Workspace Behavior, Screen Edges, set every edge and corner to "No Action".
> - Alt+Tab is handled by `kiosk_shortcuts`, not by KDE: KDE's own switcher can close windows, including the launcher. See Blocked Shortcuts.

## Requirements

- Debian 13, KDE Plasma 6, X11 session
- Python 3.11+
- `python3-pyqt6`
- `python3-xlib`
- `libkf6config-bin` (`kwriteconfig6`)
- `pulseaudio-utils` (`pactl`)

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
| `~/.local/bin/kiosk_launcher` | the launcher |
| `~/.config/kiosk_launcher/apps.toml` | app list (created only if missing, or replaced with `--overwrite`) |
| `~/.config/autostart/kiosk_launcher.desktop` | starts the launcher at login |
| `~/.local/bin/kiosk_shortcuts` | blocks or restores the shortcuts (starts a small background key grabber) |
| `~/.config/plasma-workspace/env/kiosk_shortcuts.sh` | runs it at every login, before Plasma starts |

### Options

| Option | Description |
|--------|-------------|
| `--apps FILE` | app list to install instead of `apps.example.toml` |
| `--overwrite` | replace the existing app list too; the old one is saved as `apps.toml.bak` |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

### Examples

```bash
# Install with the example app list
python3 install.py

# Start from your own app list
python3 install.py --apps my_apps.toml

# Reinstall and replace the app list (old one saved as apps.toml.bak)
python3 install.py --overwrite

# Preview only
python3 install.py --dry-run

# Non-interactive
python3 install.py --yes
```

> [!NOTE]
> Re-running the installer is safe: unchanged files are left alone and an existing `apps.toml` is kept unless you pass `--overwrite`. Every other installed file is always refreshed.

## Configuring Applications

Edit `~/.config/kiosk_launcher/apps.toml`:

```toml
exit_shortcut = "Ctrl+Alt+Q"
audio = true
notes = ["Alt+Tab: switch windows", "Ctrl+Alt+Del: power management"]

# APT
[[app]]
desktop = "firefox-esr.desktop"

# Flathub: the .desktop file name is the app ID plus ".desktop"
[[app]]
desktop = "com.valvesoftware.Steam.desktop"

[[app]]
desktop = "com.discordapp.Discord.desktop"

[[app]]
desktop = "org.telegram.desktop.desktop"

[[app]]
desktop = "org.vinegarhq.Sober.desktop"

[[app]]
desktop = "org.vinegarhq.Vinegar.desktop"

# AppImage (placeholder): skipped until the file exists and is executable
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
| `confirm` | `true` asks Yes/No before running the entry (works for `[[app]]` and `[[power]]`) |
| `exit_shortcut` | closes the launcher; `""` disables it |
| `audio` | `false` hides the audio controls |
| `notes` | hints in the bottom right corner, one line each; `[]` hides them |

> [!NOTE]
> `exit_shortcut`, `audio` and `notes` are top-level keys: keep them above the first `[[app]]`.
> Entries whose program is missing are skipped.

To find a `.desktop` file:

```bash
grep -il firefox /usr/share/applications/*.desktop

# Flatpak: the app ID plus ".desktop"
flatpak list --app --columns=application
ls ~/.local/share/flatpak/exports/share/applications/ /var/lib/flatpak/exports/share/applications/
```

### Validation

```bash
~/.local/bin/kiosk_launcher --check
```

```
ok    Firefox ESR: firefox-esr
ok    audio: pactl
skip  app #6: command not found: /home/kiosk/Applications/PolyMC-Linux-amd64-8.1.AppImage
```

The exit code is `0` only when every entry is usable.

## Audio

With `audio = true` (and `pactl` installed) the bottom bar has two rows:

- **Output**: device picker and volume slider for the headphones or speakers.
- **Input**: device picker and volume slider for the microphone.

Picking a device makes it the default and moves the running streams to it. Monitor sources are not listed. The values are re-read whenever the launcher gets focus, so changes made elsewhere show up after Alt+Tab.

## Blocked Shortcuts

`kiosk_shortcuts` blocks these shortcuts for the kiosk user:

| Shortcut | Blocked by |
|----------|------------|
| Win (alone, left and right) | X11 key grab, plus `kwinrc` `[ModifierOnlyShortcuts] Meta` emptied |
| Alt+F2, Alt+F3, Alt+F4, Alt+Space | X11 key grab |
| Ctrl+Alt+T, Ctrl+Esc | X11 key grab |
| Win+letter, also with any mix of Shift, Ctrl and Alt | X11 key grab |
| Alt+Tab, Alt+Shift+Tab | X11 key grab, replaced by a built-in switcher (see below) |

Not blocked: Ctrl+Alt+Del. While the Win key is held, every other key is swallowed too (X11 keeps the grab until Win is released), so all Win+key combinations are dead, not only Win+letters.

**Alt+Tab.** KDE's switcher can close windows, so it is replaced. The same process activates the next window (Alt+Shift+Tab: the previous one) in most-recently-used order through the window manager's standard `_NET_ACTIVE_WINDOW` request. There is no popup: the window changes at once, and while Alt is held, repeated Tab walks further back in the list. Docks and windows hidden from the taskbar are skipped.

A small background process grabs the combinations on the X11 root window and drops them, so neither KWin nor KDE's shortcut daemon sees them. This works for any KDE action bound to those keys, without knowing the action names. It also works with Caps Lock and Num Lock on.

`install.py` adds a login hook that starts it before Plasma starts, at every login. It must start first: a combination already taken by KDE cannot be grabbed, and is reported as a warning. The process exits when the X session ends.

```bash
~/.local/bin/kiosk_shortcuts --block --dry-run  # show what would be done
~/.local/bin/kiosk_shortcuts --block            # apply by hand
~/.local/bin/kiosk_shortcuts --restore          # stop the grabber, restore the Win key
```

`--block` by hand in a running Plasma session blocks only the combinations KDE has not grabbed; log in again to get all of them. `--restore` takes effect at once.

To block more combinations, add a line to the `GRABS` table at the top of the script. Names are X11 key names (`F2`, `space`, `Escape`, `t`).

To check:

```bash
pgrep -af kiosk_shortcuts  # the grabber is running
```

## Running

```bash
~/.local/bin/kiosk_launcher                 # uses ~/.config/kiosk_launcher/apps.toml
~/.local/bin/kiosk_launcher -c ./apps.toml  # another app list
~/.local/bin/kiosk_launcher --check -c ./apps.toml
```

## Uninstall

Run as the kiosk user:

```bash
python3 uninstall.py
```

| Option | Description |
|--------|-------------|
| `--purge` | also delete `~/.config/kiosk_launcher` (the app list) |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

```bash
python3 uninstall.py --dry-run      # preview
python3 uninstall.py --yes          # restore shortcuts, remove launcher and hooks, keep the app list
python3 uninstall.py --purge --yes  # remove everything
```

The uninstaller stops the key grabber and resets the Win key first; the shortcuts work again immediately.

## Notes

- The launcher stays open as a fullscreen window and never hides. Each click starts the application as a separate detached process, so several can run at once (Steam and Discord, for example). Applications open on top of the launcher; switch back to it with Alt+Tab or by closing the application window. Closing the launcher does not stop the applications it started.
- A second click on a tile starts another instance. Single-instance applications such as Steam and Discord normally just raise the running window.
- The Plasma panel and desktop are still there; remove the panel yourself. Other restrictions (KDE Kiosk in the user's `kdeglobals`) are a separate step. Neither is a security boundary: an application from the list that can open a terminal or run commands defeats the restriction.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
