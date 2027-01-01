import os

import cv2
import numpy as np

from core.database import DatabaseManager
from core.parking_manager import ParkingManager, View
from core.detector import Vehicle
from core.photos import Photos
from core.plates import Plate

FRAME = np.full((1000, 2000, 3), 90, np.uint8)


def test_pictures_are_small_and_close_up_is_apart(tmp_path):
    photos = Photos(str(tmp_path / "Kıraç" / "photos"))  # cv2.imwrite cannot do this on Windows
    name = photos.save(FRAME, (100, 100, 1700, 900), plate=(800, 700, 1000, 750))
    with open(photos.path(name), "rb") as f:
        image = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
    assert max(image.shape) == 720 and photos.close_up(name)
    assert photos.save(FRAME, (5000, 5000, 5100, 5100)) is None
    assert photos.path(None) == "" and photos.close_up(None) == ""


def test_only_unknown_old_pictures_are_deleted(tmp_path):
    photos = Photos(str(tmp_path))
    keep, old, new = (photos.save(FRAME, (0, 0, 200, 200), plate=(0, 0, 50, 50)) for _ in range(3))
    for name in (keep, old):
        for path in (photos.path(name), photos.close_up(name)):
            os.utime(path, (0, 0))
    photos.forget({keep})
    assert photos.close_up(keep) and os.path.exists(photos.path(new))
    assert sum(1 for _ in tmp_path.iterdir()) == 4


def test_plates_take_their_pictures_with_them(tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    db.enter(1)
    db.set_photo(1, "a.jpg")
    db.leave(1)
    assert db.photos() == {"a.jpg"}
    db._write("UPDATE sessions SET left_at = '2020-01-01T00:00:00+00:00'")
    db.forget_old_plates(30)
    assert db.photos() == set()
    db.close()


def parked(tmp_path):
    db = DatabaseManager(str(tmp_path / "p.db"))
    m = ParkingManager(db, str(tmp_path / "s.json"), str(tmp_path / "r.npz"))
    m.add_spot([(.1, .1), (.3, .1), (.3, .4), (.1, .4)])
    for _ in range(3):
        m.update({"1": View([Vehicle((.1 * 800, .1 * 450, .3 * 800, .4 * 450), .9, 5)], (800, 450))}, 4)
    return db, m


def test_every_visit_gets_one_picture(tmp_path):
    db, m = parked(tmp_path)
    assert m.without_photo("1") == {5: 1} and m.without_photo("2") == {}
    m.set_photo(1, "a.jpg")
    assert m.without_photo("1") == {} and db.sessions()[0]["photo"] == "a.jpg"
    for _ in range(3):
        m.update({"1": View([], (800, 450))}, 4)
    for _ in range(3):
        m.update({"1": View([Vehicle((.1 * 800, .1 * 450, .3 * 800, .4 * 450), .9, 9)], (800, 450))}, 4)
    assert m.without_photo("1") == {9: 1}
    db.close()


def test_a_plate_given_by_a_person_stays(tmp_path):
    db, m = parked(tmp_path)
    m.set_plates({("1", 5): Plate("34OZB802", 1.0)}.get)
    db.check_plate(db.sessions()[0]["id"], "06DZB802")
    m.correct_plate(1, "06DZB802")
    for text in ("34OZB802", "35XYZ99"):
        m.set_plates({("1", 5): Plate(text, 1.0)}.get)
        assert m.describe()[0]["plate"] == "06DZB802" and len(db.sessions()) == 1
    m.save()

    again = ParkingManager(db, m.spots_path, m.reference_path)
    again.load()
    for plate, visits in (("34OZB802", 1), ("35XYZ99", 2)):  # the same misreading, then another car
        again._spots[0].track, again._spots[0].resumed = ("1", 1), True
        again.set_plates({("1", 1): Plate(plate, 1.0)}.get)
        assert len(db.sessions()) == visits
    assert again.describe()[0]["plate"] == "35XYZ99"
    db.close()
