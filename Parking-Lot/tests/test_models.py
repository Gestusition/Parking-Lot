"""Real models. Guards against the bug where YOLO failed on every frame unnoticed."""
import cv2
import numpy as np
import pytest

from core.config import Settings
from core.database import DatabaseManager
from core.display import DisplayState
from core.engine import Engine
from core.parking_manager import ParkingManager

pytestmark = pytest.mark.models


@pytest.fixture(scope="module")
def street():
    from ultralytics.utils import ASSETS
    return cv2.imread(str(ASSETS / "bus.jpg"))


def test_yolo_finds_one_vehicle_once(street):
    from core.detector import CarDetector

    found = CarDetector("yolov8n.pt", "cpu").detect(street, conf=0.25)
    assert len(found) == 1 and found[0].confidence > 0.5


def test_engine_runs_on_real_models(street, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    manager = ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    manager.add_spot([(0.05, 0.4), (0.95, 0.4), (0.95, 0.7), (0.05, 0.7)])
    video = str(tmp_path / "v.avi")
    h, w = street.shape[:2]
    out = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"MJPG"), 10, (w, h))
    for _ in range(20):
        out.write(street)
    out.release()
    engine = Engine(Settings(source=video, device="cpu", enter_seconds=1.0),
                    manager, db, DisplayState())
    try:
        import time
        end = time.monotonic() + 60
        while manager.get_stats()[1] == 0 and time.monotonic() < end:
            engine.step()
            time.sleep(0.05)
        assert engine.problem is None
        assert manager.get_stats() == (1, 1, 0)
    finally:
        engine.close()


def test_plate_models_read_a_drawn_plate():
    from core.plates import PlateReader, as_turkish

    picture = np.full((360, 640, 3), (120, 70, 40), np.uint8)
    cv2.rectangle(picture, (200, 180), (440, 234), (255, 255, 255), -1)
    cv2.rectangle(picture, (200, 180), (440, 234), (0, 0, 0), 2)
    cv2.rectangle(picture, (202, 182), (220, 232), (160, 60, 0), -1)
    cv2.putText(picture, "34 ABC 123", (232, 220), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 3)
    readings = PlateReader().read(picture)
    assert readings and as_turkish(readings[0][0]) == "34ABC123"
