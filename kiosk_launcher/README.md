# Kiosk-Launcher

Fullscreen application launcher for a single KDE Plasma user. 
The kiosk user sees tiles for the applications you list. 
Applications are given as a `.desktop` file from the standard application menu or as a path to an executable.

## Requirements

- Debian 13 with KDE Plasma 6, X11 session
- Python 3.11+
- `python3-pyqt6`

```bash
sudo apt install python3-pyqt6  # once, as an administrator
```

## Install

Run as the kiosk user:

```bash
./install.py
```

Installed files (all under the current user's home):

| Path | Purpose |
|------|---------|
| `~/.local/bin/kiosk_launcher` | the launcher |
| `~/.config/kiosk_launcher/apps.toml` | app list (created only if missing) |
| `~/.config/autostart/kiosk_launcher.desktop` | starts the launcher at login |

### Options

| Option | Description |
|--------|-------------|
| `--apps FILE` | initial app list instead of `apps.example.toml` |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

### Examples

```bash
# Install with the example app list
./install.py

# Start from your own app list
./install.py --apps my_apps.toml

# Preview only
./install.py --dry-run

# Non-interactive
./install.py --yes
```

> [!NOTE]
> Re-running the installer is safe: unchanged files are left alone and an existing `apps.toml` is never overwritten.

## Configuring Applications

Edit `~/.config/kiosk_launcher/apps.toml`:

```toml
exit_shortcut = "Ctrl+Alt+Q"

# From the application menu: file name or full path of the .desktop file
[[app]]
desktop = "firefox-esr.desktop"

[[app]]
desktop = "/usr/share/applications/org.kde.dolphin.desktop"

# Flatpak applications (Flathub): the .desktop file name of the app ID
[[app]]
desktop = "com.valvesoftware.Steam.desktop"

[[app]]
desktop = "com.discordapp.Discord.desktop"

# Same, with a custom label
[[app]]
desktop = "org.kde.kate.desktop"
name = "Editor"

# A path to an executable, with arguments; name and icon are optional
[[app]]
exec = "/usr/bin/vlc --fullscreen"
name = "Video"
icon = "vlc"
```

- `desktop`: a bare file name is looked up in `$XDG_DATA_HOME/applications` and `$XDG_DATA_DIRS`, which covers `/usr/share/applications`; Flatpak exports (user and system) are always searched too. Name, icon and command come from the file; `%U`, `%f` and similar codes are dropped.
- `exec`: command line, split like a shell would.
- `name`, `icon`: override the label and the icon. `icon` is a theme icon name or an image path.
- `exit_shortcut`: closes the launcher; `""` disables it. Keep it above the first `[[app]]`.
- Entries whose program is missing are skipped.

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
ok    Video: /usr/bin/vlc --fullscreen
skip  app #3: command not found: kate
```

The exit code is `0` only when every entry is usable.

## Running

```bash
~/.local/bin/kiosk_launcher                 # uses ~/.config/kiosk_launcher/apps.toml
~/.local/bin/kiosk_launcher -c ./apps.toml  # another app list
~/.local/bin/kiosk_launcher --check -c ./apps.toml
```

## Uninstall

Run as the kiosk user:

```bash
./uninstall.py
```

| Option | Description |
|--------|-------------|
| `--purge` | also delete `~/.config/kiosk_launcher` (the app list) |
| `--yes` | do not ask for confirmation |
| `--dry-run` | show what would be done, change nothing |
| `-h`, `--help` | show help |

```bash
./uninstall.py --dry-run      # preview
./uninstall.py --yes          # remove launcher and autostart, keep the app list
./uninstall.py --purge --yes  # remove everything
```

## Notes

- The launcher stays open as a fullscreen window and never hides. Each click starts the application as a separate detached process, so several can run at once (Steam and Discord, for example). Applications open on top of the launcher; switch back to it with Alt+Tab or by closing the application window. Closing the launcher does not stop the applications it started.
- A second click on a tile starts another instance. Single-instance applications such as Steam and Discord normally just raise the running window.
- This installs only the launcher. The Plasma panel and desktop are still there; restricting them is a separate step (KDE Kiosk restrictions in the user's `kdeglobals`). Neither is a security boundary: an application from the list that can open a terminal or run commands defeats the restriction.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
