"""Rows of spots, their numbers, and the plan that is made from them."""
import numpy as np
import pytest

from core.database import DatabaseManager
from core.detector import Vehicle
from core.parking_manager import ParkingManager, View
from core.plan import plan
from core.rows import lay_along, next_name, split

WIDE = [(.1, .1), (.9, .1), (.9, .4), (.1, .4)]
LOW = [(.1, .5), (.9, .5), (.9, .8), (.1, .8)]


def row(quad=WIDE, count=4, first=10, step=1, name="A", spots=()):
    return {"kind": "row", "name": name, "quad": quad, "count": count, "first": first, "step": step,
            "spots": list(spots)}


@pytest.fixture
def manager(tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    yield ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    db.close()


def labels(m, camera="1"):
    return [s["label"] for s in m.describe(camera)]


def test_a_row_is_split_into_equal_parts():
    parts = split(WIDE, 4)
    assert [round(float(p[0][0]), 3) for p in parts] == [.1, .3, .5, .7]
    assert np.allclose(parts[1], [(.3, .1), (.5, .1), (.5, .4), (.3, .4)], atol=1e-5)


def test_spots_that_are_far_away_are_smaller():
    parts = split([(.1, .1), (.9, .3), (.9, .5), (.1, .9)], 5)  # the right side is far away
    widths = [float(p[1][0] - p[0][0]) for p in parts]
    assert widths == sorted(widths, reverse=True) and widths[0] > 1.5 * widths[-1]


@pytest.mark.parametrize("quad, count", [(WIDE, 0), (WIDE, 1000), ([(0, 0)] * 4, 3)])
def test_impossible_rows_are_refused(quad, count):
    with pytest.raises(ValueError):
        split(quad, count)


def test_a_row_runs_along_its_longer_side_for_any_order_of_clicks():
    tall = lay_along([(.5, .9), (.4, .1), (.5, .1), (.4, .9)])
    assert np.allclose(tall, [(.4, .1), (.4, .9), (.5, .9), (.5, .1)])
    assert np.allclose(lay_along([WIDE[i] for i in (2, 0, 3, 1)]), WIDE)


def test_names_of_rows():
    assert next_name({"A", "C"}) == "B"
    assert next_name({chr(65 + i) for i in range(26)}) == "AA"


def test_numbers_go_up_or_down_and_survive_a_restart(manager):
    manager.apply_layout("1", [row(first=644, step=-1)])
    assert labels(manager) == ["644", "643", "642", "641"]
    manager.save()
    again = ParkingManager(manager.db, manager.spots_path, manager.reference_path)
    again.load()
    assert labels(again) == labels(manager)
    (a,), (b,) = manager.layout("1"), again.layout("1")
    assert np.allclose(a.pop("quad"), b.pop("quad")) and a == b


def test_spots_of_a_changed_row_keep_their_history(manager):
    manager.apply_layout("1", [row()])
    ids = [s["id"] for s in manager.describe("1")]
    item = {**manager.layout("1")[0], "count": 6, "quad": LOW}
    manager.apply_layout("1", [item])
    assert [s["id"] for s in manager.describe("1")][:4] == ids and len(labels(manager)) == 6
    manager.apply_layout("1", [{**manager.layout("1")[0], "count": 2}])
    assert [s["id"] for s in manager.describe("1")] == ids[:2]
    manager.apply_layout("1", [])
    assert manager.get_stats().total == 0 and manager.layout("1") == []


def test_two_equal_numbers_change_nothing(manager):
    manager.apply_layout("1", [row()])
    with pytest.raises(ValueError, match="number 12"):
        manager.apply_layout("1", [row(), row(LOW, first=12, name="B")])
    with pytest.raises(ValueError, match="below 0"):
        manager.apply_layout("1", [row(first=2, step=-1)])
    assert labels(manager) == ["10", "11", "12", "13"]


def test_a_second_camera_shows_the_same_spot(manager):
    manager.apply_layout("1", [row()])
    spot = manager.describe("1")[2]
    manager.apply_layout("2", [{"kind": "single", "name": spot["label"], "quad": WIDE,
                                "spots": [spot["id"]]}])
    assert manager.get_stats().total == 4 and manager.get_stats("2").total == 1
    manager.apply_layout("2", [])
    assert labels(manager) == ["10", "11", "12", "13"]  # only the second view is gone


def test_a_spot_deleted_alone_leaves_its_row(manager):
    manager.apply_layout("1", [row()])
    manager.delete_spot(manager.describe("1")[0]["id"])
    assert manager.layout("1")[0]["count"] == 3
    manager.move_spots("1", "front")
    assert manager.layout("1") == [] and manager.layout("front")[0]["name"] == "A"


def test_vehicles_are_found_in_a_row_drawn_in_any_direction(manager):
    """OpenCV needs to cope with corners that run the other way round."""
    for quad in (WIDE, [WIDE[i] for i in (1, 0, 3, 2)], [WIDE[i] for i in (0, 3, 2, 1)]):
        manager.apply_layout("1", [row(quad, count=1)])
        box = (.1 * 800, .1 * 450, .9 * 800, .4 * 450)
        for _ in range(3):
            manager.update({"1": View([Vehicle(box, .9, 1)], (800, 450))}, 4)
        assert manager.get_stats().occupied == 1
        manager.apply_layout("1", [])


def spots(*rows):
    found = []
    for quad, count in rows:
        found += [{"id": len(found) + i, "points": p} for i, p in enumerate(split(quad, count))]
    return found


def test_plan_puts_back_to_back_rows_together_and_a_road_between_others():
    made = plan(spots((WIDE, 4), ([(.1, .5), (.9, .5), (.9, .7), (.1, .7)], 4),
                      ([(.1, .7), (.9, .7), (.9, .9), (.1, .9)], 4)),
                [range(4), range(4, 8), range(8, 12)])
    rows = sorted({b["y"] for b in made["bays"]})
    assert len(rows) == 3 and len(made["roads"]) == 1
    assert rows[2] - rows[1] == 2.5 and rows[1] - rows[0] > 4
    assert [b["x"] for b in made["bays"]][:4] == [0, 1, 2, 3]


def test_plan_of_single_spots_without_rows_and_of_columns():
    flat = plan(spots((WIDE, 8), (LOW, 6)))
    assert len({b["y"] for b in flat["bays"]}) == 2
    column = plan(spots((lay_along([(.4, .1), (.5, .1), (.5, .9), (.4, .9)]), 5)))
    assert len({b["y"] for b in column["bays"]}) == 1 and column["width"] == 5
    assert plan([])["bays"] == []
