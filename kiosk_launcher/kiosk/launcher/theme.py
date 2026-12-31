"""Colors and the Qt stylesheet. Override any color in the [theme] table of config.toml."""

from string import Template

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

STYLE = Template("""
* { color: $text; font-size: 15px; }
QToolTip { background: $card; color: $text; border: 1px solid $card_border; padding: 4px; }
QLabel { background: transparent; }
QLabel#clock { font-size: 52px; font-weight: 300; }
QLabel#date { font-size: 17px; color: $muted; }
QLabel#note { font-size: 14px; color: $muted; }
QLabel#title { font-size: 20px; font-weight: 600; }
QLabel#muted { color: $muted; }
QLabel#warn { color: #f0b86e; }
QLabel#dot { background: $running; border-radius: 5px; }
QFrame#panel { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.10);
               border-radius: 16px; }
QFrame#popover { background: $card; border: 1px solid $card_border; border-radius: 18px; }
QToolButton#barbtn { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.16);
                     border-radius: 24px; }
QToolButton#barbtn:hover, QToolButton#barbtn:focus { border-color: $accent; }
QToolButton#barbtn[open="true"] { background: rgba($accent_rgb,0.25); border-color: $accent; }
QPushButton#toggle { padding: 4px 14px; border-radius: 12px; }
QPushButton#toggle:checked { background: $accent; border-color: $accent; color: $bg_from; }
QPushButton#net { text-align: left; background: transparent; border: 1px solid transparent;
                  border-radius: 10px; padding: 8px 10px; }
QPushButton#net:hover, QPushButton#net:focus { background: rgba(255,255,255,0.09); }
QPushButton#net[active="true"] { border-color: $accent; background: rgba($accent_rgb,0.16); }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.25); border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QFrame#card { background: $card; border: 1px solid $card_border; border-radius: 22px; }
QToolButton#tile { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.10);
                   border-radius: 20px; font-size: 16px; padding: 10px; }
QToolButton#tile:hover, QToolButton#tile:focus { background: rgba($accent_rgb,0.20);
                                                 border-color: $accent; }
QToolButton#tile:pressed { background: rgba($accent_rgb,0.32); }
QToolButton#stop { background: rgba(20,22,36,0.85); border: 1px solid rgba(255,255,255,0.25);
                   border-radius: 15px; font-size: 20px; padding: 0; }
QToolButton#stop:hover { background: $danger_hover; border-color: $danger_hover; }
QToolButton#round { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.16);
                    border-radius: 41px; }
QToolButton#round:hover, QToolButton#round:focus { background: rgba($accent_rgb,0.25);
                                                   border-color: $accent; }
QToolButton#round:pressed { background: rgba($accent_rgb,0.40); }
QToolButton#close { background: transparent; border: none; border-radius: 15px; font-size: 24px; }
QToolButton#close:hover { background: $danger_hover; }
QFrame#win { background: rgba(255,255,255,0.06); border: 2px solid transparent; border-radius: 16px; }
QFrame#win[sel="true"] { background: rgba($accent_rgb,0.22); border-color: $accent; }
QPushButton { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.12);
              border-radius: 10px; padding: 8px 18px; }
QPushButton:hover, QPushButton:focus { border-color: $accent; }
QPushButton#danger { background: $danger; border-color: $danger; }
QPushButton#danger:hover { background: $danger_hover; }
QComboBox, QLineEdit { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.12);
                       border-radius: 10px; padding: 6px 12px; }
QComboBox QAbstractItemView { background: $card; selection-background-color: $card_border; }
QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,0.18); border-radius: 3px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 3px; }
QSlider::handle:horizontal { width: 18px; margin: -6px 0; background: $text; border-radius: 9px; }
""")


class Theme:
    # The palette with the user's overrides, and the stylesheet built from it
    def __init__(self, overrides=None):
        self.colors = {**PALETTE, **{k: str(v) for k, v in (overrides or {}).items() if k in PALETTE}}
        r, g, b = (int(self.colors["accent"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        self.style = STYLE.substitute(self.colors, accent_rgb=f"{r},{g},{b}")

    def __getitem__(self, name):
        return self.colors[name]
