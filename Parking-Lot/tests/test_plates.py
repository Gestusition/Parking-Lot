import time

import numpy as np
import pytest

from core.detector import Vehicle
from core.plates import GateLog, PlateVote, PlateWorker, Reading, as_turkish, owner


@pytest.mark.parametrize("text, expected", [
    ("34 ABC 123", "34ABC123"), ("06A1234", "06A1234"), ("35 ab 1234", "35AB1234"),
    ("34ABC12", "34ABC12"), ("81AA123", "81AA123"),
    ("3AABC123", None), ("82ABC123", None), ("00ABC123", None), ("34QAB123", None),
    ("5AU5341", None), ("", None),
    ("34ABC1Z3", "34ABC123"), ("34A8C123", "34ABC123"), ("O6A1234", "06A1234"),
])
def test_turkish_format(text, expected):
    assert as_turkish(text) == expected


def vote(*texts):
    v = PlateVote()
    for t in texts:
        v.add(t, 0.9)
    return v.result()


def test_majority_wins_over_misreads():
    assert vote("34ABC123", "34ABC128", "34ABC123", "34ABC123").text == "34ABC123"


def test_no_answer_without_agreement():
    assert vote("34ABC123", "34ABC123") is None
    assert vote(*["34ABC123", "34ABC128"] * 3) is None


def test_foreign_plate_is_kept_but_marked():
    plate = vote(*["5AU5341"] * 3)
    assert plate.text == "5AU5341" and plate.needs_check


def test_gate_reports_each_vehicle_once():
    seen = []
    log = GateLog(lambda p: seen.append(p.text))
    for i in range(20):
        log.reading("34ABC123" if i % 5 else "34ABC128", 0.9, i * 0.1)
    for i in range(20):
        log.reading("06KL4567", 0.9, 2 + i * 0.1)
    for i in range(5):
        log.reading("34ABC123", 0.9, 60 + i * 0.1)
    assert seen == ["34ABC123", "06KL4567", "34ABC123"]


def wait_for(check, timeout=3):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return False


def test_worker_does_not_block_and_survives_errors():
    class Reader:
        calls = 0

        def read(self, image):
            self.calls += 1
            time.sleep(0.05)
            if self.calls == 1:
                raise RuntimeError("boom")
            return [Reading("34ABC123", 0.9)]

    worker = PlateWorker(Reader(), interval=0)
    frame, car = np.zeros((100, 100, 3), np.uint8), Vehicle((0, 0, 90, 90), 0.9, 7)
    started = time.monotonic()
    worker.submit("1", frame, [car])
    assert time.monotonic() - started < 0.04
    assert wait_for(lambda: worker.submit("1", frame, [car]) or worker.plate_of(("1", 7)))
    assert worker.plate_of(("1", 7)).text == "34ABC123"
    worker.close()


def test_plate_goes_to_the_vehicle_it_is_on():
    cars = {"a": (0, 0, 100, 100), "b": (60, 0, 160, 100)}
    assert owner((40, 70, 75, 80), cars) == "a"    # also inside the box of b
    assert owner((90, 70, 125, 80), cars) == "b"
    behind = {"front": (0, 50, 100, 150), "back": (10, 0, 90, 70)}
    assert owner((40, 52, 60, 60), behind) == "back"
    assert owner((200, 200, 210, 210), cars) is None


def test_neighbour_with_a_hidden_plate_gets_none():
    class Reader:
        def read(self, image):
            # One plate, at x 45 to 75 of the whole picture.
            left = 0 if image.shape[1] == 100 else 40
            return [Reading("34ABC123", 0.9, (45 - left, 80, 75 - left, 90))]

    worker = PlateWorker(Reader(), interval=0)
    frame = np.zeros((100, 200, 3), np.uint8)
    cars = [Vehicle((0, 0, 100, 100), 0.9, 1), Vehicle((40, 0, 190, 100), 0.9, 2)]
    assert wait_for(lambda: worker.submit("1", frame, cars) or worker.plate_of(("1", 1)))
    for _ in range(20):
        worker.submit("1", frame, cars)
        time.sleep(0.01)
    assert worker.plate_of(("1", 2)) is None
    worker.close()


def test_every_car_gets_its_turn():
    class Reader:
        def read(self, image):
            time.sleep(0.005)
            seen[image.shape[1]] = seen.get(image.shape[1], 0) + 1
            return []

    seen = {}
    worker = PlateWorker(Reader(), interval=0)
    frame = np.zeros((100, 200, 3), np.uint8)
    cars = [Vehicle((0, 0, 50 + i, 90), 0.9, i) for i in range(30)]
    assert wait_for(lambda: worker.submit("1", frame, cars) or len(seen) == 30)
    worker.close()


def test_gate_logs_a_waiting_car_once_and_a_similar_plate_too():
    seen = []
    log = GateLog(lambda p: seen.append(p.text))
    for start in (0, 4, 9):  # cannot be read for some seconds in between
        for i in range(5):
            log.reading("06KL4567", 0.9, start + i * 0.1, (500, 300, 600, 330))
    for i in range(5):       # the next car is further away
        log.reading("06KL4568", 0.9, 10 + i * 0.1, (100, 50, 150, 65))
    assert seen == ["06KL4567", "06KL4568"]
