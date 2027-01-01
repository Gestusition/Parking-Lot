import json
import time
import urllib.request

import cv2
import numpy as np
import pytest

from core.camera import CameraSource
from core.config import Settings
from core.database import DatabaseManager
from core.detector import Vehicle
from core.display import DisplayServer, DisplayState
from core.engine import Engine
from core.parking_manager import ParkingManager, Stats


class FakeCamera:
    def __init__(self):
        self.seq, self.online = 0, True

    def read(self):
        self.seq += 1
        return self.seq, np.zeros((450, 800, 3), np.uint8)

    def stop(self):
        pass


class FakeDetector:
    broken = False

    def detect(self, frame, conf):
        if self.broken:
            raise TypeError("unexpected keyword argument")
        return [Vehicle((105, 110, 195, 290), 0.9, 1)]


@pytest.fixture
def setup(tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    manager = ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    for x in (100, 200):
        manager.add_spot([(x / 800, .22), ((x + 100) / 800, .22),
                          ((x + 100) / 800, .67), (x / 800, .67)])
    display = DisplayState()
    settings = Settings(cameras={"1": "missing.mp4"}, plates_enabled=False,
                        enter_seconds=0.1, leave_seconds=0.1)
    engine = Engine(settings, manager, db, display, detector=FakeDetector())
    engine.cameras["1"].stop()
    engine.cameras["1"] = FakeCamera()
    yield engine, manager, display
    engine.close()


def steps(engine, seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        engine.step()
        time.sleep(0.01)


def test_counts_appear_only_after_watching(setup):
    engine, manager, display = setup
    engine.step()
    assert display.status() == {"ok": False}
    steps(engine)
    assert display.status() == {"ok": True, "total": 2, "free": 1}


def test_broken_detector_is_reported_and_never_frees_spots(setup):
    engine, manager, display = setup
    steps(engine)
    engine.detector.broken = True
    steps(engine)
    assert "not working" in engine.problem
    assert manager.get_stats() == Stats(2, 0, 0, 2)
    assert manager._spots[0].occupied  # kept, to go on when it works again
    assert display.status() == {"ok": False}


def test_lost_camera_hides_the_number_and_recovers(setup):
    engine, manager, display = setup
    steps(engine)
    engine.cameras["1"].online = False
    engine.step()
    assert "offline" in engine.problem and display.status() == {"ok": False}
    engine.cameras["1"].online = True
    steps(engine)
    assert engine.problem is None and display.status()["free"] == 1


def test_camera_reconnects(tmp_path):
    path = str(tmp_path / "late.avi")
    camera = CameraSource(path, retry_delay=0.05).start()
    time.sleep(0.2)
    assert not camera.online
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 25, (160, 120))
    for _ in range(10):
        out.write(np.zeros((120, 160, 3), np.uint8))
    out.release()
    end = time.monotonic() + 5
    while camera.read()[0] < 15 and time.monotonic() < end:  # more than one pass
        time.sleep(0.05)
    assert camera.online and camera.read()[0] >= 15
    camera.stop()


def test_sign_expires():
    state = DisplayState(expires_after=0.1)
    state.publish(10, 3)
    time.sleep(0.3)
    assert state.status() == {"ok": False}


def test_sign_is_served():
    state = DisplayState(expires_after=60)
    server = DisplayServer(state, port=0)
    url = f"http://127.0.0.1:{server.port}"
    state.publish(10, 3)
    with urllib.request.urlopen(url + "/api/status") as r:
        assert json.load(r) == {"ok": True, "total": 10, "free": 3}
    with urllib.request.urlopen(url) as r:
        assert "BOŞ YER" in r.read().decode()
    server.close()


def test_one_of_two_cameras_fails(setup):
    engine, manager, display = setup
    manager.add_spot([(.8, .1), (.9, .1), (.9, .2), (.8, .2)], "2")
    from core.tracker import Tracker
    engine.cameras["2"], engine._trackers["2"] = FakeCamera(), Tracker()
    steps(engine)
    assert display.status() == {"ok": True, "total": 3, "free": 2}
    engine.cameras["2"].online = False
    steps(engine)
    assert display.status() == {"ok": True, "total": 3, "free": 1}
    assert engine.problem == "Camera offline, reconnecting: 2"
