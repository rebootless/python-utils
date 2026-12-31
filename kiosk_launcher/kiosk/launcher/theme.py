"""Colors, and the stylesheet built from theme.qss. Override any color in the [theme] table of config.toml."""

from pathlib import Path
from string import Template

from kiosk import paths

STYLE_FILE = Path(__file__).with_name("theme.qss")
USER_STYLE_FILE = paths.CONFIG_DIR / "theme.qss"

PALETTE = {
    "text": "#eef0f6",
    "muted": "#98a1b8",
    "accent": "#7aa2ff",       # selection, focus, sliders
    "danger": "#c23a3f",       # quit and confirm buttons
    "danger_hover": "#e5484d",
    "running": "#5ad28a",      # the dot on a running application
    "card": "#181b2e",         # popup windows
    "card_border": "#343a5c",
    "keycap": "#2a2f4d",       # key names in the notes
    "bg_from": "#0e1124",      # background gradient (used when there is no wallpaper)
    "bg_to": "#221244",
}


class Theme:
    # The palette with the user's overrides, and the stylesheet built from it
    def __init__(self, overrides=None):
        self.colors = {**PALETTE, **{k: str(v) for k, v in (overrides or {}).items() if k in PALETTE}}
        r, g, b = (int(self.colors["accent"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        names = {**self.colors, "accent_rgb": f"{r},{g},{b}"}
        self.style = Template(STYLE_FILE.read_text()).substitute(names)
        if USER_STYLE_FILE.is_file():  # the user's rules come last, so they win
            self.style += "\n" + Template(USER_STYLE_FILE.read_text()).safe_substitute(names)

    def __getitem__(self, name):
        return self.colors[name]
