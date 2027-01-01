import json

import numpy as np
import pytest

from core.database import DatabaseManager
from core.detector import Vehicle
from core.parking_manager import ParkingManager
from core.plates import Plate

SIZE = (800, 450)
A = [(100, 100), (200, 100), (200, 300), (100, 300)]
B = [(200, 100), (300, 100), (300, 300), (200, 300)]
IN_A = Vehicle((105, 110, 195, 290), 0.9, 1)


def frac(points):
    return [(x / SIZE[0], y / SIZE[1]) for x, y in points]


@pytest.fixture
def make(tmp_path):
    def build(*spots, db=None):
        m = ParkingManager(db, str(tmp_path / "spots.json"), str(tmp_path / "ref.npz"))
        for s in spots:
            m.add_spot(frac(s))
        return m
    return build


def run(m, vehicles, seconds, frame=None, fps=5):
    for _ in range(round(seconds * fps)):
        m.update(vehicles, SIZE, 1 / fps, frame=frame)
    return [occupied for _, _, occupied, _ in m.view()]


def scene(brightness=1.0, car=False):
    frame = np.clip(np.random.default_rng(0).normal(110, 4, (450, 800, 3)), 0, 255)
    if car:
        frame[120:280, 115:185] = (30, 30, 200)
        frame[160:200, 125:175] = 230
    return np.clip(frame * brightness, 0, 255).astype(np.uint8)


def test_parked_car_takes_its_spot(make):
    assert run(make(A, B), [IN_A], 5) == [True, False]


def test_car_over_the_line_takes_one_spot(make):
    assert run(make(A, B), [Vehicle((110, 110, 220, 290), 0.9, 1)], 5) == [True, False]


def test_two_cars_side_by_side(make):
    other = Vehicle((205, 110, 295, 290), 0.9, 2)
    assert run(make(A, B), [IN_A, other], 5) == [True, True]


def test_passing_car_is_ignored(make):
    assert run(make(A, B), [IN_A], 1) == [False, False]


def test_short_gap_in_detection_does_not_free_the_spot(make):
    m = make(A)
    run(m, [IN_A], 5)
    assert run(m, [], 2) == [True]
    assert run(m, [], 3) == [False]


def test_a_stall_does_not_decide_a_spot(make):
    m = make(A)
    m.update([IN_A], SIZE, 60)
    assert m.get_stats() == (1, 0, 1)


def test_click_order_does_not_matter(make):
    crossed = [(100, 100), (200, 300), (200, 100), (100, 300)]
    assert run(make(crossed), [IN_A], 5) == [True]


def test_useless_spot_is_refused(make):
    with pytest.raises(ValueError):
        make([(100, 100), (200, 100), (300, 100), (400, 100)])


def test_old_spot_file_still_loads(make, tmp_path):
    (tmp_path / "spots.json").write_text(json.dumps([A, B]))
    m = make()
    m.load()
    assert run(m, [IN_A], 5) == [True, False]


def test_works_at_another_resolution(make):
    m = make(A, B)
    big = Vehicle(tuple(c * 2.4 for c in IN_A.box), 0.9, 1)
    for _ in range(25):
        m.update([big], (1920, 1080), 0.2)
    assert m.get_stats() == (2, 1, 1)


def test_restart_keeps_the_session(make, tmp_path):
    path = str(tmp_path / "p.db")
    db = DatabaseManager(path)
    m = make(A, db=db)
    m.save()
    run(m, [IN_A], 5)
    m.set_plates({1: Plate("34ABC123", 1.0)}.get)
    db.close()

    db = DatabaseManager(path)
    m = ParkingManager(db, m.spots_path, m.reference_path)
    m.load()
    assert m.view()[0][2:] == (True, "34ABC123")
    run(m, [IN_A], 5)
    assert db._read("SELECT count(*) FROM sessions") == [(1,)]
    assert db.find_plate("34ABC123") == 1
    run(m, [], 5)
    assert db.open_sessions() == {} and db.find_plate("34ABC123") is None


def test_old_plates_are_forgotten_but_times_stay(tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    db.enter(1)
    db.set_plate(1, "34ABC123")
    db.gate_event("34ABC123", 1.0)
    db._write("UPDATE sessions SET left_at = '2020-01-01T00:00:00+00:00'")
    db._write("UPDATE gate_events SET seen_at = '2020-01-01T00:00:00+00:00'")
    db.forget_old_plates(30)
    assert db._read("SELECT plate FROM sessions") == [(None,)]
    assert db._read("SELECT * FROM gate_events") == []


@pytest.mark.parametrize("brightness", [0.4, 0.6, 1.3, 1.6])
def test_light_change_is_not_a_car(make, brightness):
    m = make(A, B)
    m.calibrate(scene())
    assert run(m, [], 5, scene(brightness)) == [False, False]


@pytest.mark.parametrize("brightness", [0.6, 1.0, 1.3])
def test_reference_sees_an_object_yolo_misses(make, brightness):
    m = make(A, B)
    m.calibrate(scene())
    assert run(m, [], 5, scene(brightness, car=True)) == [True, False]


def test_reference_survives_restart_and_new_spots(make):
    m = make(A, B)
    m.calibrate(scene())
    m.add_spot(frac([(400, 100), (500, 100), (500, 300), (400, 300)]))
    m.save()
    again = ParkingManager(None, m.spots_path, m.reference_path)
    again.load()
    assert run(again, [], 5, scene(car=True)) == [True, False, False]
