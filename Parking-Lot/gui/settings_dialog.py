from dataclasses import replace

from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                             QFormLayout, QLineEdit, QSpinBox, QVBoxLayout)

FIELDS = [
    ("source", "Camera (number, file or RTSP URL)", None),
    ("gate_source", "Gate camera for plates (optional)", None),
    ("device", "Device (auto, cpu, 0)", None),
    ("confidence", "Detection confidence", (0.05, 0.95, 0.05)),
    ("min_overlap", "Minimum overlap with a spot", (0.05, 0.95, 0.05)),
    ("enter_seconds", "Seconds until occupied", (0.5, 60, 0.5)),
    ("leave_seconds", "Seconds until free", (0.5, 60, 0.5)),
    ("process_fps", "Processed frames per second", (1, 30, 1)),
    ("plates_enabled", "Read plates", None),
    ("plate_retention_days", "Delete plates after (days)", (1, 365)),
    ("reference_fallback", "Also compare with the empty picture (toy setups)", None),
]


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._settings = settings
        self._inputs = {}
        form = QFormLayout()
        for name, label, limits in FIELDS:
            value = getattr(settings, name)
            if isinstance(value, bool):
                box = QCheckBox()
                box.setChecked(value)
            elif limits and len(limits) == 2:
                box = QSpinBox()
                box.setRange(*limits)
                box.setValue(value)
            elif limits:
                box = QDoubleSpinBox()
                box.setRange(*limits[:2])
                box.setSingleStep(limits[2])
                box.setValue(value)
            else:
                box = QLineEdit(value)
            self._inputs[name] = box
            form.addRow(label, box)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def result_settings(self):
        values = {}
        for name, box in self._inputs.items():
            if isinstance(box, QCheckBox):
                values[name] = box.isChecked()
            elif isinstance(box, QLineEdit):
                values[name] = box.text().strip()
            else:
                values[name] = box.value()
        return replace(self._settings, **values)
