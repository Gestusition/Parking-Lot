import os
import time
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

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
    w = MainWindow(Settings(cameras={"1": "0", "2": "1"}), str(tmp_path / "set.json"), manager, None, DisplayState())
    w.thread = SimpleNamespace(camera="1")  # as if the video were running
    yield w
    w.thread = None


def test_settings_dialog_keeps_every_value(app):
    from gui.settings_dialog import SettingsDialog

    for settings in (Settings(cameras={"1": "0", "2": "1"}), Settings(cameras={"1": "rtsp://x"}, leave_seconds=30, plates_enabled=False)):
        assert SettingsDialog(settings).result_settings() == settings


def test_spot_is_drawn_saved_and_deleted(window):
    window.show_frame(np.zeros((1080, 1920, 3), np.uint8), [])
    window.set_mode("add")
    for corner in [(.1, .1), (.3, .4), (.3, .1), (.1, .4)]:
        window.clicked(*corner)
    assert window.manager.get_stats().total == 1
    assert os.path.exists(window.manager.spots_path)
    window.set_mode("delete")
    window.clicked(.2, .2)
    assert window.manager.get_stats().total == 0


def test_counts_are_hidden_while_something_is_down(window):
    window.manager.add_spot([(.1, .1), (.3, .1), (.3, .4), (.1, .4)])
    window.show_status("Camera is offline")
    assert "--" in window.counts.text() and window.message.text() == "Camera is offline"


def test_same_spot_on_a_second_camera(window):
    window.show_frame(np.zeros((1080, 1920, 3), np.uint8), [])
    corners = [(.1, .1), (.3, .1), (.3, .4), (.1, .4)]
    window.set_mode("add")
    for corner in corners:
        window.clicked(*corner)
    window.camera_box.setCurrentText("2")
    assert window.thread.camera == "2"
    window.link_box.setCurrentText("same spot as 1")
    for corner in corners:
        window.clicked(*corner)
    assert window.manager.get_stats().total == 1
    assert window.manager.spots_not_seen_by("2") == []


class FakeEngine:
    device = "vehicles on cpu"
    problem = None

    def __init__(self, *args):
        self.pictures = {"1": (np.full((90, 160, 3), 200, np.uint8), [])}
        self.down, self.calibrate_next, self.closed = [], False, False

    def step(self):
        return {"1"} if not self.down else set()

    def close(self):
        time.sleep(0.5)
        self.closed = True


def until(app, check, seconds=5):
    end = time.monotonic() + seconds
    while not check() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    return check()


@pytest.fixture
def running(app, window, monkeypatch):
    import core.engine

    monkeypatch.setattr(core.engine, "Engine", FakeEngine)
    window.thread = None
    window.start_video()
    assert until(app, lambda: window.video.pixmap() and not window.video.pixmap().isNull())
    yield window
    window.close()


def brightness(window):
    return window.video.pixmap().toImage().pixelColor(480, 270).red()


def test_video_and_device_are_shown(running):
    assert "vehicles on cpu" in running.device.text()
    assert brightness(running) == 200


def test_old_picture_turns_dark_when_the_camera_fails(app, running):
    running.thread.engine.down = ["1"]
    assert until(app, lambda: brightness(running) < 100)


def test_stop_does_not_freeze_the_window(app, running):
    engine, started = running.thread.engine, time.monotonic()
    running.stop_video()
    assert time.monotonic() - started < 0.3 and not running.buttons["start"].isEnabled()
    assert until(app, lambda: running.buttons["start"].isEnabled())
    assert engine.closed


def test_empty_picture_button_reaches_the_engine(running, monkeypatch):
    from gui import main_window

    yes = main_window.QMessageBox.StandardButton.Yes
    monkeypatch.setattr(main_window.QMessageBox, "question", lambda *a: yes)
    running.calibrate()
    assert running.thread.engine.calibrate_next


@pytest.mark.parametrize("answer, left", [
    ("Move them to camera 'front'", {"front": 1}), ("Delete these spots", {}),
    ("Keep them for later", {"1": 1})])
def test_new_settings_are_saved_and_lost_spots_are_asked_about(app, running, monkeypatch, answer, left):
    from gui import main_window

    class Dialog:
        def __init__(self, *args):
            pass

        def exec(self):
            return True

        def result_settings(self):
            return Settings(cameras={"front": "0"})

    monkeypatch.setattr(main_window, "SettingsDialog", Dialog)
    monkeypatch.setattr(main_window.QInputDialog, "getItem", lambda *a: (answer, True))
    running.manager.add_spot([(.1, .1), (.3, .1), (.3, .4), (.1, .4)], "1")
    before = running.thread
    running.open_settings()
    assert until(app, lambda: running.thread not in (None, before))
    assert Settings.load(running.settings_path).cameras == {"front": "0"}
    assert running.manager.cameras_of_spots() == left and running.camera == "front"
