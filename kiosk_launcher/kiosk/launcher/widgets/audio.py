"""Output and input rows: device picker, volume slider, current value."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QFrame, QGridLayout, QLabel, QSlider

from kiosk.launcher import pactl


class Audio(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        grid = QGridLayout(self)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.rows = {}
        for r, (kind, label) in enumerate((("sink", "Output"), ("source", "Input"))):
            combo, slider, value = QComboBox(), QSlider(Qt.Orientation.Horizontal), QLabel()
            combo.setMinimumWidth(300)
            slider.setRange(0, 100)
            slider.setMinimumWidth(200)
            slider.setTracking(False)  # one pactl call per drag, on release
            value.setMinimumWidth(44)
            name = QLabel(label)
            name.setObjectName("muted")
            for c, widget in enumerate((name, combo, slider, value)):
                grid.addWidget(widget, r, c)
            combo.activated.connect(lambda _, k=kind: self.pick(k))
            slider.sliderMoved.connect(lambda v, label=value: label.setText(f"{v}%"))
            slider.valueChanged.connect(lambda v, k=kind: self.volume(k, v))
            self.rows[kind] = (combo, slider, value)
        self.refresh()

    def refresh(self):
        for kind, (combo, slider, value) in self.rows.items():
            devs = pactl.devices(kind)
            default = pactl.default(kind)
            combo.blockSignals(True)
            slider.blockSignals(True)
            combo.clear()
            for d in devs:
                combo.addItem(d.get("description") or d["name"], d["name"])
            current = next((d for d in devs if d["name"] == default), devs[0] if devs else None)
            if current:
                combo.setCurrentIndex(combo.findData(current["name"]))
                slider.setValue(min(100, pactl.percent(current)))
                value.setText(f"{pactl.percent(current)}%")
            combo.blockSignals(False)
            slider.blockSignals(False)
            combo.setEnabled(bool(devs))
            slider.setEnabled(bool(devs))

    def pick(self, kind):
        pactl.set_default(kind, self.rows[kind][0].currentData())
        self.refresh()

    def volume(self, kind, v):
        name = self.rows[kind][0].currentData()
        if name:
            pactl.set_volume(kind, name, v)
        self.rows[kind][2].setText(f"{v}%")
