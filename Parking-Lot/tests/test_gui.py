import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import numpy as np  # noqa: E402

from core.config import Settings  # noqa: E402
from core.display import DisplayState  # noqa: E402
from core.parking_manager import ParkingManager  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window(app, tmp_path):
    from gui.main_window import MainWindow

    manager = ParkingManager(None, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    w = MainWindow(Settings(), str(tmp_path / "set.json"), manager, None, DisplayState())
    w.thread = object()  # as if the video were running
    yield w
    w.thread = None


def test_settings_dialog_keeps_every_value(app):
    from gui.settings_dialog import SettingsDialog

    for settings in (Settings(), Settings(source="rtsp://x", leave_seconds=30, plates_enabled=False)):
        assert SettingsDialog(settings).result_settings() == settings


def test_spot_is_drawn_saved_and_deleted(window):
    window.show_frame(np.zeros((1080, 1920, 3), np.uint8), [])
    window.set_mode("add")
    for corner in [(.1, .1), (.3, .4), (.3, .1), (.1, .4)]:
        window.clicked(*corner)
    assert window.manager.get_stats()[0] == 1
    assert os.path.exists(window.manager.spots_path)
    window.set_mode("delete")
    window.clicked(.2, .2)
    assert window.manager.get_stats()[0] == 0


def test_counts_are_hidden_while_something_is_down(window):
    window.show_status(False, "Camera is offline")
    assert "--" in window.counts.text() and window.message.text() == "Camera is offline"
