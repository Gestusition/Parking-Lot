import json
import socket
import sqlite3
import threading
import time
import urllib.request

import cv2
import numpy as np
import pytest

from core.camera import CameraSource, reachable
from core.config import Settings
from core.database import DatabaseManager
from core.detector import Vehicle
from core.display import DisplayServer, DisplayState
from core.engine import Engine
from core.parking_manager import ParkingManager, Stats
from core.plates import Reading


class FakeCamera:
    def __init__(self):
        self.seq, self.online = 0, True

    def read(self):
        self.seq += 1
        return self.seq, np.zeros((450, 800, 3), np.uint8)

    def stop(self, wait=True):
        pass


class FakeDetector:
    broken = False

    def detect(self, frame, conf):
        if self.broken:
            raise TypeError("unexpected keyword argument")
        return [Vehicle((105, 110, 195, 290), 0.9)]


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
    manager.cameras.add("2")
    engine.cameras["2"], engine._trackers["2"] = FakeCamera(), Tracker()
    steps(engine)
    assert display.status() == {"ok": True, "total": 3, "free": 2}
    engine.cameras["2"].online = False
    steps(engine)
    assert display.status() == {"ok": True, "total": 3, "free": 1}
    assert engine.problem == "Camera offline, reconnecting: 2"


class FakeReader:
    device = "gpu"

    def read(self, image):
        return [Reading("34ABC123", 0.9)]


def build(tmp_path, cameras=("1",), detector=None, **settings):
    """An engine with fake cameras, and a spot where FakeDetector sees a car."""
    db = DatabaseManager(str(tmp_path / "p.db"))
    manager = ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    manager.add_spot([(.125, .22), (.25, .22), (.25, .67), (.125, .67)], cameras[0])
    values = {"enter_seconds": 0.1, "leave_seconds": 0.1, "plates_enabled": False, **settings}
    engine = Engine(Settings(cameras={c: "missing.mp4" for c in cameras}, **values), manager, db,
                    DisplayState(), detector=detector or FakeDetector(), plate_reader=FakeReader())
    for name in cameras:
        engine.cameras[name].stop()
        engine.cameras[name] = FakeCamera()
    return engine, manager, db


def test_plate_of_a_parked_car_reaches_the_database(tmp_path):
    engine, manager, db = build(tmp_path, plates_enabled=True)
    engine.plates.interval = 0
    steps(engine, 0.6)
    assert db.find_plate("34ABC123") == 1
    engine.close()


@pytest.mark.parametrize("plates_enabled", [True, False])
def test_old_plates_go_while_the_program_keeps_running(tmp_path, plates_enabled):
    import core.engine

    def age():
        db._write("INSERT INTO sessions(spot_id, plate, entered_at, left_at) VALUES "
                  "(9, '34ABC123', '2020-01-01', '2020-01-01')")
        db._write("INSERT INTO gate_events(plate, confidence, seen_at) VALUES ('x', 1, '2020-01-01')")

    def left():
        return (db._read("SELECT count(*) FROM sessions WHERE plate = '34ABC123' AND spot_id = 9")[0][0]
                + db._read("SELECT count(*) FROM gate_events")[0][0])

    engine, _, db = build(tmp_path, plates_enabled=plates_enabled)
    age()
    engine.step()
    assert left() == 2
    engine._forgot -= core.engine.FORGET_EVERY
    engine.step()
    assert left() == 0
    age()
    engine.close()
    db.close()
    engine, _, db = build(tmp_path, plates_enabled=plates_enabled)
    assert left() == 0
    engine.close()


def test_locked_database_does_not_stop_the_cameras_or_lose_a_visit(tmp_path):
    engine, manager, db = build(tmp_path)
    other = sqlite3.connect(str(tmp_path / "p.db"), isolation_level=None)
    other.execute("BEGIN EXCLUSIVE")
    steps(engine, 0.6)
    assert manager.get_stats().occupied == 1 and "database" in engine.problem
    other.execute("COMMIT")
    db._next_try = 0
    engine.step()
    assert db._read("SELECT spot_id FROM sessions") == [(1,)] and engine.problem is None
    engine.close()


def test_sign_stays_on_when_a_round_takes_longer_than_it_waits(tmp_path):
    class Slow(FakeDetector):
        def detect(self, frame, conf):
            time.sleep(0.15)
            shown.append(engine.display.status()["ok"])
            return super().detect(frame, conf)

    shown = []
    engine, _, _ = build(tmp_path, ("1", "2", "3", "4"), Slow())
    engine.display._expires = 0.4  # one round takes 0.6
    steps(engine, 2)
    assert all(shown[12:])
    engine.close()


def test_device_is_named_and_a_silent_fallback_is_told(tmp_path, monkeypatch):
    import core.engine

    monkeypatch.setattr(core.engine, "_cuda_installed", lambda: True)
    monkeypatch.setattr(FakeReader, "device", "cpu")
    detector = FakeDetector()
    detector.device = "gpu"
    engine, _, _ = build(tmp_path, plates_enabled=True, detector=detector)
    assert engine.device == "vehicles on gpu, plates on cpu (the graphics card could not be used)"
    engine.close()


def test_gate_readings_are_stored(tmp_path):
    from core.plates import GateCamera

    db = DatabaseManager(str(tmp_path / "p.db"))
    gate = GateCamera("missing.mp4", FakeReader(),
                      lambda p: db.gate_event(p.text, p.confidence, p.needs_check), fps=100)
    gate.camera.stop()
    gate.camera = FakeCamera()
    end = time.monotonic() + 3
    while not (rows := db._read("SELECT plate FROM gate_events")) and time.monotonic() < end:
        time.sleep(0.02)
    gate.close()
    assert rows == [("34ABC123",)]


def test_empty_picture_is_saved_when_asked(tmp_path):
    engine, manager, _ = build(tmp_path)
    engine.calibrate_next = True
    engine.step()
    assert "1" in manager._spots[0].references and not engine.calibrate_next
    engine.close()


def test_camera_without_new_pictures_goes_offline():
    camera = CameraSource("missing.mp4", stale_after=0.1)
    camera._last_time = time.monotonic()
    assert camera.online
    time.sleep(0.2)
    assert not camera.online


def test_camera_survives_an_error_of_opencv(monkeypatch):
    opened = []

    class Broken:
        def isOpened(self):
            return True

        def get(self, _):
            return 0

        def read(self):
            opened.append(1)
            raise cv2.error("Unknown C++ exception")

        def release(self):
            pass

    camera = CameraSource("missing.mp4", retry_delay=0.01)
    monkeypatch.setattr(camera, "_open", Broken)
    camera.start()
    time.sleep(0.3)
    camera.stop()
    assert len(opened) > 2


def test_dead_address_is_found_without_opencv():
    def answer():
        with s.accept()[0] as c:
            asked.append(c.recv(1000))
            c.sendall(b"RTSP/1.0 401 Unauthorized\r\n\r\n")

    asked = []
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        url = f"rtsp://user:secret@127.0.0.1:{s.getsockname()[1]}/a"
        assert not reachable(url)
        s.listen()
        assert not reachable(url, 0.2)  # accepts, but hangs
        s.accept()[0].close()
        threading.Thread(target=answer, daemon=True).start()
        assert reachable(url)
    assert b"secret" not in asked[0]
    assert reachable("udp://239.0.0.1:1234")  # cannot be checked, so OpenCV has to try


def test_cameras_are_asked_to_stop_together(tmp_path):
    engine, _, _ = build(tmp_path, ("1", "2", "3"))

    class Slow(FakeCamera):
        def __init__(self):
            super().__init__()
            self.asked = threading.Event()

        def stop(self, wait=True):
            self.asked.set()
            if wait:
                assert all(c.asked.is_set() for c in engine.cameras.values())

    engine.cameras = {name: Slow() for name in engine.cameras}
    engine.close()


def test_sign_is_closed_to_the_network_by_default():
    assert Settings().display_host == "127.0.0.1"
