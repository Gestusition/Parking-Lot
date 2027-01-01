import json

import numpy as np
import pytest

from core.database import DatabaseManager
from core.detector import Vehicle
from core.parking_manager import ParkingManager, Stats, View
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
        m.update({"1": View(vehicles, SIZE, frame)}, 1 / fps)
    return [s.occupied for s in m._spots]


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
    m.update({"1": View([IN_A], SIZE)}, 60)
    assert m.get_stats().occupied == 0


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
        m.update({"1": View([big], (1920, 1080))}, 0.2)
    assert m.get_stats() == Stats(2, 1, 1, 0)


def test_restart_keeps_the_session(make, tmp_path):
    path = str(tmp_path / "p.db")
    db = DatabaseManager(path)
    m = make(A, db=db)
    m.save()
    run(m, [IN_A], 5)
    m.set_plates({("1", 1): Plate("34ABC123", 1.0)}.get)
    db.close()

    db = DatabaseManager(path)
    m = ParkingManager(db, m.spots_path, m.reference_path)
    m.load()
    assert m._spots[0].occupied and m.view()[0][2:] == (None, "34ABC123")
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
    m.calibrate({"1": scene()})
    assert run(m, [], 5, scene(brightness)) == [False, False]


@pytest.mark.parametrize("brightness", [0.6, 1.0, 1.3])
def test_reference_sees_an_object_yolo_misses(make, brightness):
    m = make(A, B)
    m.calibrate({"1": scene()})
    assert run(m, [], 5, scene(brightness, car=True)) == [True, False]


def test_reference_survives_restart_and_new_spots(make):
    m = make(A, B)
    m.calibrate({"1": scene()})
    m.add_spot(frac([(400, 100), (500, 100), (500, 300), (400, 300)]))
    m.save()
    again = ParkingManager(None, m.spots_path, m.reference_path)
    again.load()
    assert run(again, [], 5, scene(car=True)) == [True, False, False]


def test_lorry_across_two_spots_blocks_both(make):
    assert run(make(A, B), [Vehicle((95, 90, 305, 310), 0.9, 1)], 5) == [True, True]


def see(m, seconds, online, **vehicles):
    for _ in range(round(seconds * 5)):
        m.update({c[1:]: View(v, SIZE) for c, v in vehicles.items()}, 0.2, online=online)


def test_second_camera_sees_a_car_hidden_from_the_first(make):
    m = make(A)
    m.add_spot(frac(B), "2", same_as=1)
    see(m, 5, "12", _1=[], _2=[Vehicle((205, 110, 295, 290), 0.9, 1)])
    assert m.get_stats() == Stats(1, 1, 0, 0)
    see(m, 5, "12", _1=[], _2=[])
    assert m.get_stats() == Stats(1, 0, 1, 0)


def test_two_cameras_do_not_decide_twice_as_fast(make):
    m = make(A)
    m.add_spot(frac(A), "2", same_as=1)
    see(m, 3, "12", _1=[IN_A], _2=[IN_A])
    assert m.get_stats().occupied == 0


def test_spot_without_a_working_camera_is_unknown_not_free(make):
    m = make(A)
    m.add_spot(frac(A), "2")
    see(m, 5, "12", _1=[], _2=[])
    assert m.get_stats() == Stats(2, 0, 2, 0)
    see(m, 1, "1", _1=[])
    assert m.get_stats() == Stats(2, 0, 1, 1)
    see(m, 1, "12", _1=[], _2=[])
    assert m.get_stats().unknown == 1  # first watch it again for a while
    see(m, 4, "12", _1=[], _2=[])
    assert m.get_stats().unknown == 0


def test_spots_of_cameras_survive_a_restart_and_can_be_removed(make):
    m = make(A)
    m.add_spot(frac(B), "gate side", same_as=1)
    m.save()
    again = ParkingManager(None, m.spots_path, m.reference_path)
    again.load()
    assert again.spot_at(0.3, 0.4, "gate side") == 1 and again.spots_not_seen_by("x") == [1]
    again.delete_spot(1, "1")
    assert again.get_stats().total == 1
    again.delete_spot(1, "gate side")
    assert again.get_stats().total == 0


def test_version_2_file_still_loads(make, tmp_path):
    points = [list(p) for p in frac(A)]
    (tmp_path / "spots.json").write_text(
        json.dumps({"version": 2, "spots": [{"id": 7, "points": points}]}))
    m = make()
    m.load()
    assert m.spot_at(0.18, 0.4) == 7
