"""Output and input rows: device picker, volume slider, current value."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout

from kiosk.launcher import pactl
from kiosk.launcher.widgets.popover import Popover


class Audio(Popover):
    def __init__(self, launcher):
        super().__init__(launcher, "Sound", 400)
        self.rows, self.seen = {}, {}
        for kind, label in (("sink", "Output"), ("source", "Input")):
            combo, slider, value = QComboBox(), QSlider(Qt.Orientation.Horizontal), QLabel()
            slider.setRange(0, 100)
            slider.setTracking(False)  # one pactl call per drag, on release
            value.setMinimumWidth(44)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            name = QLabel(label)
            name.setObjectName("muted")
            level = QHBoxLayout()
            level.addWidget(slider, 1)
            level.addWidget(value)
            box = QVBoxLayout()
            box.setSpacing(6)
            box.addWidget(name)
            box.addWidget(combo)
            box.addLayout(level)
            self.body.addLayout(box)
            combo.activated.connect(lambda _, k=kind: self.pick(k))
            slider.sliderMoved.connect(lambda v, label=value: label.setText(f"{v}%"))
            slider.valueChanged.connect(lambda v, k=kind: self.volume(k, v))
            self.rows[kind] = (combo, slider, value)
        self.timer = QTimer(self, interval=2500, timeout=self.tick)
        self.timer.start()

    def opened(self):
        self.refresh()

    def tick(self):
        if self.isVisible():
            self.refresh()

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
