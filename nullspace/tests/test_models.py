"""Real models. Guards against the bug where detection failed on every frame unnoticed."""
import os
import time
import urllib.request

import cv2
import numpy as np
import pytest

from core.config import Settings
from core.database import DatabaseManager
from core.detector import CarDetector, model_file
from core.display import DisplayState
from core.engine import Engine
from core.parking_manager import ParkingManager

pytestmark = pytest.mark.models
PHOTO = "https://raw.githubusercontent.com/pjreddie/darknet/master/data/dog.jpg"


@pytest.fixture(scope="module")
def street():
    """A real photo with one vehicle in it, a pickup truck in the background."""
    path = os.path.join(os.path.dirname(model_file()), "photo.jpg")
    if not os.path.exists(path):
        urllib.request.urlretrieve(PHOTO, path)
    return cv2.imread(path)


def test_detector_finds_one_vehicle_once(street):
    found = [v for v in CarDetector("cpu").detect(street) if v.confidence > 0.5]
    assert len(found) == 1
    assert np.allclose(found[0].box, (468, 75, 691, 171), atol=15)


def test_asking_for_a_missing_gpu_is_an_error():
    import onnxruntime as ort
    if "CUDAExecutionProvider" not in ort.get_available_providers():
        with pytest.raises(RuntimeError, match="No usable NVIDIA GPU"):
            CarDetector("gpu")


def test_engine_runs_on_real_models(street, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    manager = ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    manager.add_spot([(0.61, 0.13), (0.9, 0.13), (0.9, 0.3), (0.61, 0.3)])
    video = str(tmp_path / "v.avi")
    h, w = street.shape[:2]
    out = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"MJPG"), 10, (w, h))
    for _ in range(20):
        out.write(street)
    out.release()
    engine = Engine(Settings(cameras={"1": video}, device="cpu", enter_seconds=1.0),
                    manager, db, DisplayState())
    try:
        end = time.monotonic() + 60
        while manager.get_stats().occupied == 0 and time.monotonic() < end:
            engine.step()
            time.sleep(0.05)
        assert engine.problem is None
        assert manager.get_stats().occupied == 1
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
