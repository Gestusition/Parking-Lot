import cv2
import numpy as np

from core.config import Settings
from core.detector import Vehicle
from measure import compare, pictures


def test_comparison_counts_both_kinds_of_mistake():
    box = lambda x: np.array([(x, .2), (x + .2, .2), (x + .2, .6), (x, .6)], np.float32)
    spots = {1: box(.1), 2: box(.4), 3: box(.7)}

    class Detector:
        def detect(self, frame, conf):
            return [Vehicle((10, 20, 30, 60), .9), Vehicle((40, 20, 60, 60), .9)]

    frame = np.zeros((100, 100, 3), np.uint8)
    score = compare([(0, frame), (5, frame)], spots, {"0": [1, 3]}, Detector(), Settings())
    assert (score.taken_right, score.taken_as_free, score.free_as_taken) == (1, 1, 1)
    assert "33.3 % (1 of 3)" in score.report()


def test_pictures_are_spread_over_the_video(tmp_path):
    path = str(tmp_path / "v.avi")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for _ in range(21):
        out.write(np.zeros((48, 64, 3), np.uint8))
    out.release()
    assert [n for n, _ in pictures(path, 3)] == [0, 10, 20]
