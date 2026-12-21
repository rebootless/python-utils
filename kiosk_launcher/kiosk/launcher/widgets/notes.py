"""The hints in the bottom right corner: "Alt+Tab: switch windows" with the keys drawn as a keycap."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout


def keycap(note, color):
    keys, _, text = note.partition(": ")
    if not text:
        return note.replace("&", "&amp;").replace("<", "&lt;")
    return f'<span style="background-color:{color};">&nbsp;{keys}&nbsp;</span>&nbsp; {text}'


def notes_box(notes, theme):
    # A vertical box with one label per note
    box = QVBoxLayout()
    box.setSpacing(6)
    for text in notes:
        label = QLabel(keycap(text, theme["keycap"]))
        label.setObjectName("note")
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setAlignment(Qt.AlignmentFlag.AlignRight)
        box.addWidget(label)
    return box
