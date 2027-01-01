import json

import numpy as np
import pytest

from core.database import DatabaseManager
from core.detector import Vehicle
from core.parking_manager import ParkingManager, Stats, View
from core.plates import Plate
from core.tracker import Tracker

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


def test_hidden_car_is_not_free_when_its_camera_fails(make, tmp_path):
    """Camera 1 cannot see the car behind the pillar, camera 2 can, and then fails."""
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, db=db)
    m.add_spot(frac(B), "2", same_as=1)
    see(m, 5, "12", _1=[], _2=[Vehicle((205, 110, 295, 290), 0.9, 1)])
    see(m, 30, "1", _1=[])
    assert m.get_stats() == Stats(1, 0, 0, 1) and list(db.open_sessions()) == [1]
    see(m, 5, "12", _1=[], _2=[])
    assert m.get_stats() == Stats(1, 0, 1, 0) and db.open_sessions() == {}


def test_linked_spot_still_works_with_one_camera(make):
    m = make(A)
    m.add_spot(frac(B), "2", same_as=1)
    see(m, 5, "12", _1=[], _2=[])
    see(m, 5, "1", _1=[])
    assert m.get_stats() == Stats(1, 0, 1, 0)
    see(m, 5, "1", _1=[IN_A])
    assert m.get_stats() == Stats(1, 1, 0, 0)


def test_restart_waits_for_every_camera_before_freeing_a_spot(make, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, db=db)
    m.add_spot(frac(B), "2", same_as=1)
    m.save()
    db.enter(1)
    m.load()
    see(m, 10, "1", _1=[])  # camera 2 has not connected yet
    assert list(db.open_sessions()) == [1]


def test_one_picture_never_decides_while_another_camera_goes_on(make):
    m = make(A)
    m.add_spot(frac(B), "2")
    passing = [Vehicle((205, 110, 295, 290), 0.9, 1)]
    see(m, 5, "12", _1=[], _2=[])
    see(m, 0.2, "12", _1=[], _2=passing)
    see(m, 10, "12", _1=[])            # camera 2 hangs
    assert m.get_stats().occupied == 0
    see(m, 5, "12", _1=[], _2=passing)
    see(m, 0.2, "12", _1=[], _2=[])    # one missed detection, then it hangs again
    see(m, 10, "12", _1=[])
    assert m.get_stats().occupied == 1


PARKED = Vehicle((115, 120, 185, 290), 0.9)


@pytest.mark.parametrize("own_plate", [None, "34ABC123"])
@pytest.mark.parametrize("hidden", [False, True])
def test_plate_of_a_passing_car_is_not_written_for_the_parked_one(make, tmp_path, own_plate, hidden):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m, tracker, now = make(A, db=db), Tracker(), 0.0
    plates = {}

    def look(vehicles):
        nonlocal now
        now += 0.2
        found = tracker.update(vehicles, now)
        m.update({"1": View(found, SIZE)}, 0.2)
        m.set_plates(plates.get)
        return found

    for _ in range(30):
        parked = look([PARKED])[0]
    if own_plate:
        plates["1", parked.track_id] = Plate(own_plate, 1.0)
    look([PARKED])
    for x in range(-100, 500, 40):  # a van drives by, in front of the parked car
        van = Vehicle((x, 90, x + 150, 330), 0.9)
        found = look([van] if hidden and 0 < x < 250 else [van, PARKED])
        plates["1", found[0].track_id] = Plate("06XYZ99", 1.0)
        assert db._read("SELECT plate FROM sessions") == [(own_plate,)]
    for _ in range(30):
        look([PARKED])
    assert db._read("SELECT plate, left_at FROM sessions") == [(own_plate, None)]


@pytest.mark.parametrize("pause", [0.2, 1, 3])
def test_next_car_does_not_get_the_plate_of_the_one_before(make, tmp_path, pause):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m, tracker, now, plates = make(A, db=db), Tracker(), 0.0, {}
    for vehicles, plate in ([PARKED], "34ABC123"), ([], None), ([PARKED], "06XYZ99"):
        end = now + 20
        while now < end:
            now += pause
            found = tracker.update(vehicles, now)
            for v in found:
                plates.setdefault(("1", v.track_id), Plate(plate, 1.0))
            m.update({"1": View(found, SIZE)}, pause)
            m.set_plates(plates.get)
    assert db._read("SELECT plate FROM sessions ORDER BY id") == [("34ABC123",), ("06XYZ99",)]


def test_another_car_after_a_restart_is_a_new_visit(make, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, db=db)
    m.save()
    db.enter(1)
    db.set_plate(1, "34ABC123")
    m.load()
    run(m, [IN_A], 5)
    m.set_plates({("1", 1): Plate("06XYZ99", 1.0)}.get)
    assert db._read("SELECT plate, left_at IS NULL FROM sessions ORDER BY id") == [
        ("34ABC123", 0), ("06XYZ99", 1)]


@pytest.mark.parametrize("text, needs_check, kept", [
    ("34ABC128", False, "34ABC128"), ("34ABC", True, "34ABC123"), ("X4RBC", True, "34ABC123")])
def test_a_misread_is_not_another_car(make, tmp_path, text, needs_check, kept):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, db=db)
    run(m, [IN_A], 5)
    m.set_plates({("1", 1): Plate("34ABC123", 1.0)}.get)
    m.set_plates({("1", 1): Plate(text, 1.0, needs_check)}.get)
    assert db._read("SELECT plate FROM sessions") == [(kept,)]


def test_car_across_the_line_takes_both_spots_and_does_not_flicker(make, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, B, db=db)
    shake = np.random.default_rng(0)
    for i in range(1500):  # 5 minutes
        box = np.array((150, 105, 250, 295)) + shake.normal(0, 3, 4)
        m.update({"1": View([Vehicle(tuple(box), 0.9, 1)], SIZE)}, 0.2)
        assert i < 30 or m.get_stats().free == 0
    assert db._read("SELECT count(*) FROM sessions") == [(2,)]


def test_spot_numbers_are_not_used_again(make, tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = make(A, B, db=db)
    db.enter(2)
    m.delete_spot(2)
    assert m.add_spot(frac(B)) == 3
    m.delete_spot(3)  # never taken, so only the file knows it
    m.save()
    again = ParkingManager(db, m.spots_path, m.reference_path)
    again.load()
    assert again.add_spot(frac(B)) == 4


def test_spots_follow_a_renamed_camera(make):
    m = make(A, B)
    m.calibrate({"1": scene()})
    m.cameras = {"front"}
    assert m.cameras_of_spots() == {"1": 2}
    m.move_spots("1", "front")
    m.save()
    again = ParkingManager(None, m.spots_path, m.reference_path)
    again.load()
    assert again.cameras_of_spots() == {"front": 2} and again.spot_at(0.18, 0.4, "front") == 1
    for _ in range(25):  # the empty picture moved too
        again.update({"front": View([], SIZE, scene(car=True))}, 0.2)
    assert again.get_stats() == Stats(2, 1, 1, 0)
    again.delete_spots_of("front")
    assert again.get_stats().total == 0


@pytest.mark.parametrize("damage", ["", "[[[1,", '{"version": 3}', "5"])
def test_damaged_spot_file_is_kept_and_the_copy_is_used(make, tmp_path, damage):
    m = make(A)
    m.save()
    m.add_spot(frac(B))
    m.save()  # the copy still has one spot
    (tmp_path / "spots.json").write_text(damage)
    again, notices = ParkingManager(None, m.spots_path, m.reference_path), []
    again.load(notices)
    assert again.get_stats().total == 1 and len(notices) == 2
    assert [p.read_text() for p in tmp_path.glob("spots.json.broken-*")] == [damage]


def test_one_bad_spot_does_not_take_the_others_with_it(make, tmp_path):
    m = make(A, B)
    m.save()
    data = json.loads((tmp_path / "spots.json").read_text())
    data["spots"][0]["views"]["1"] = [[0, 0]]
    (tmp_path / "spots.json").write_text(json.dumps(data))
    notices = []
    m.load(notices)
    assert [s.id for s in m._spots] == [2] and "1 spots" in notices[0]
