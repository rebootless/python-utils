"""Output and input rows: device picker, volume slider, current value."""

from PyQt6.QtCore import Qt, QTimer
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
        self.rows, self.seen = {}, {}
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
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2500)

    def refresh(self):
        # Re-read the devices; headphones and microphones can be plugged in at any time
        for kind, (combo, slider, value) in self.rows.items():
            if combo.view().isVisible() or slider.isSliderDown():
                continue  # the user is using it right now
            found = pactl.choices(kind)
            signature = [(c["device"], c["port"], c["label"], c["active"], pactl.percent(c["dev"]))
                         for c in found if c["active"]] + [c["label"] for c in found]
            if signature == self.seen.get(kind):
                continue
            self.seen[kind] = signature
            combo.blockSignals(True)
            slider.blockSignals(True)
            combo.clear()
            for c in found:
                combo.addItem(c["label"], (c["device"], c["port"]))
            at = next((i for i, c in enumerate(found) if c["active"]), 0)
            current = found[at] if found else None
            if current:
                combo.setCurrentIndex(at)
                slider.setValue(min(100, pactl.percent(current["dev"])))
                value.setText(f"{pactl.percent(current['dev'])}%")
            combo.blockSignals(False)
            slider.blockSignals(False)
            combo.setEnabled(bool(found))
            slider.setEnabled(bool(found))

    def pick(self, kind):
        device, port = self.rows[kind][0].currentData()
        pactl.set_default(kind, device, port)
        self.seen.pop(kind, None)
        self.refresh()

    def volume(self, kind, v):
        data = self.rows[kind][0].currentData()
        if data:
            pactl.set_volume(kind, data[0], v)
            self.seen.pop(kind, None)
        self.rows[kind][2].setText(f"{v}%")
