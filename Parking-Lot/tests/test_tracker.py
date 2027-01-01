from core.detector import Vehicle, _parts
from core.tracker import Tracker


def car(x, y=100):
    return Vehicle((x, y, x + 100, y + 80), 0.9)


def ids(vehicles):
    return [v.track_id for v in vehicles]


def test_ids_follow_moving_cars_and_survive_a_gap():
    t = Tracker(max_missed=3)
    assert ids(t.update([car(0), car(300)])) == [1, 2]
    assert ids(t.update([car(320), car(20)])) == [2, 1]
    t.update([car(40)])
    assert ids(t.update([car(60), car(320)])) == [1, 2]


def test_a_new_car_gets_a_new_id():
    t = Tracker(max_missed=1)
    t.update([car(0)])
    for _ in range(3):
        t.update([])
    assert ids(t.update([car(0)])) == [2]


def test_parts_cover_the_whole_picture_and_overlap():
    parts = _parts(1000, 750, 2)
    assert len(parts) == 4 and _parts(1000, 750, 1) == []
    assert min(p[0] for p in parts) == 0 and max(p[2] for p in parts) == 1000
    assert parts[0][2] > parts[1][0] and max(p[3] for p in parts) == 750
