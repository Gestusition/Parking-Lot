"""Decides which spots are taken. No GUI, camera or model code lives here."""
import os
import shutil
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from core.config import read_json, write_json
from core.plates import distance
from core.rows import Row, check_shape, order_points, split

OLD_FRAME = (800, 450)  # files from the first version hold pixels of this size
OLD_CAMERA = "1"        # older files know one camera only
BLOCKED = 0.85          # a vehicle that hides this much of a second spot blocks it too
# A car on the line covers two spots about equally and takes both. Measured on CNR-EXT:
# 0.8 costs 0.01 to 0.05 points of accuracy, 0.6 costs up to 0.3.
ON_THE_LINE = 0.8
STAYS_ON_THE_LINE = 0.7  # the limit for a vehicle that has the second spot already


@dataclass
class Spot:
    id: int
    views: dict                  # camera -> 4 x 2 corners, as fractions of the frame
    name: str = ""               # the number on the ground, when it is not the id
    occupied: bool = False
    level: float = 0.0           # 0 = surely free, 1 = surely occupied
    watched: float = 0.0         # seconds since a camera has been looking at it
    known: bool = False          # watched for long enough to say anything
    plate: Optional[str] = None
    plate_needs_check: bool = False
    misread: Optional[str] = None                 # not None: a person gave the plate, this was read
    photo: bool = False                           # this visit has a picture
    looked: Optional[float] = None                # when a picture last showed this spot
    resumed: bool = False        # parked before the program started; maybe gone since
    track: Optional[tuple] = None                 # (camera, track id) of the parked vehicle
    candidate: Optional[tuple] = None             # a track that may replace it
    candidate_for: float = 0.0                    # seconds that the candidate is there
    here: dict = field(default_factory=dict, repr=False)  # camera -> track ids, best first
    seen: dict = field(default_factory=dict)      # camera -> a vehicle was there
    references: dict = field(default_factory=dict, repr=False)

    @property
    def label(self):
        return self.name or str(self.id)


@dataclass
class View:
    """What one camera sees at this moment."""
    vehicles: list
    frame_size: tuple            # width, height
    frame: Optional[np.ndarray] = None  # only to compare with the empty picture


@dataclass(frozen=True)
class Stats:
    total: int
    occupied: int
    free: int
    unknown: int


def covered(spot_px, box):
    """Share of the spot that the vehicle's box covers."""
    x1, y1, x2, y2 = box
    corners = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)
    return float(cv2.intersectConvexConvex(spot_px, corners)[0]) / cv2.contourArea(spot_px)


def same_plate(a, b):
    """True when two readings may come from one vehicle: a misread or a part of it."""
    return distance(a, b) <= 2 or a in b or b in a


def assign(spots_px, vehicles, min_overlap=0.35, held=None):
    """Return {spot id: vehicle}. spots_px maps a spot id to its corners in pixels.

    A vehicle takes the spot it covers most. It takes more spots only when it
    hides them almost completely, like a lorry, or covers them about as much as the
    first one, like a car parked across the line. held maps a spot to the track id
    that had it before, so that a shaking box does not switch spots on and off.
    """
    taken, held = {}, held or {}
    for v in vehicles:
        scores = {spot: covered(px, v.box) for spot, px in spots_px.items()}
        best = max(scores, key=scores.get, default=None)
        for spot, score in scores.items():
            stays = v.track_id is not None and held.get(spot) == v.track_id
            share = STAYS_ON_THE_LINE if stays else ON_THE_LINE
            takes = score >= (min_overlap if spot == best else
                              min(BLOCKED, max(min_overlap, share * scores[best])))
            if takes and score > taken.get(spot, (0.0, None))[0]:
                taken[spot] = (score, v)
    return {spot: v for spot, (_, v) in taken.items()}


class ParkingManager:
    def __init__(self, database=None, spots_path="parking_spots.json",
                 reference_path="empty_reference.npz"):
        self.db = database
        self.spots_path = spots_path
        self.reference_path = reference_path
        self._lock = threading.RLock()
        self._spots = []
        self._rows = []
        self._empty_scenes = {}      # camera -> small picture of the empty scene
        self._clock = 0.0            # seconds of watching, the sum of every dt
        self._next_id = 1            # numbers are never used twice: the history knows them
        self.cameras = None          # names in the settings; None = every camera counts

    # --- spots -----------------------------------------------------------

    def add_spot(self, points, camera=OLD_CAMERA, same_as=None):
        """Add a spot, or with same_as show an existing spot to one more camera.

        Points are fractions of the frame. Returns the id of the spot.
        """
        pts = order_points(points)
        with self._lock:
            if same_as is not None:
                spot = next(s for s in self._spots if s.id == same_as)
                spot.views[camera] = pts
                return spot.id
            used = [s.id for s in self._spots] + [self._next_id - 1]
            if self.db:
                used.append(self.db.last_spot_id())
            spot = Spot(max(used) + 1, {camera: pts})
            self._next_id = spot.id + 1
            self._spots.append(spot)
            return spot.id

    def delete_spot(self, spot_id, camera=None):
        """Remove a spot from one camera. Without any camera left it is gone."""
        with self._lock:
            spot = next(s for s in self._spots if s.id == spot_id)
            for store in (spot.views, spot.seen, spot.here, spot.references):
                if camera is None:
                    store.clear()
                else:
                    store.pop(camera, None)
            for row in self._rows:
                if spot_id in row.spots and camera in (None, row.camera):
                    row.spots.remove(spot_id)
            self._rows = [row for row in self._rows if row.spots]
            if not spot.views:
                self._spots.remove(spot)
                if self.db:
                    self.db.leave(spot_id)

    def cameras_of_spots(self):
        """Return {camera: number of spots that are drawn on it}."""
        with self._lock:
            names = [camera for s in self._spots for camera in s.views]
        return {name: names.count(name) for name in dict.fromkeys(names)}

    def move_spots(self, old, new):
        """Give the spots of one camera to another, for example after renaming it."""
        with self._lock:
            for s in self._spots:
                for store in (s.views, s.seen, s.here, s.references):
                    if old in store:
                        value = store.pop(old)
                        store.setdefault(new, value)
                s.track = s.candidate = None
            for row in self._rows:
                if row.camera == old:
                    row.camera = new
            if old in self._empty_scenes:
                self._empty_scenes.setdefault(new, self._empty_scenes.pop(old))
                self._save_references()

    def delete_spots_of(self, camera):
        with self._lock:
            for spot_id in [s.id for s in self._spots if camera in s.views]:
                self.delete_spot(spot_id, camera)

    def spot_at(self, x, y, camera=OLD_CAMERA):
        with self._lock:
            for s in self._spots:
                pts = s.views.get(camera)
                if pts is not None and cv2.pointPolygonTest(pts, (float(x), float(y)), False) >= 0:
                    return s.id
        return None

    def spots_not_seen_by(self, camera):
        with self._lock:
            return [s.id for s in self._spots if camera not in s.views]

    def view(self, camera=OLD_CAMERA):
        """What the GUI draws: (id, points, True/False/None for unknown, plate text)."""
        with self._lock:
            return [(s.id, s.views[camera].copy(), s.occupied if s.known else None,
                     (s.plate or "") + ("?" if s.plate and s.plate_needs_check else ""))
                    for s in self._spots if camera in s.views]

    def describe(self, camera=None):
        """Everything the window shows about the spots, of one camera or of all."""
        with self._lock:
            row_of = {i: row.name for row in self._rows for i in row.spots
                      if camera in (None, row.camera)}
            return [{"id": s.id, "label": s.label, "row": row_of.get(s.id, ""),
                     "points": s.views[camera].copy() if camera else None,
                     "cameras": list(s.views), "taken": s.occupied if s.known else None,
                     "plate": s.plate or "", "check": bool(s.plate and s.plate_needs_check)}
                    for s in self._spots if camera is None or camera in s.views]

    def get_stats(self, camera=None):
        """A spot that nobody can see now is unknown, and never counted as free."""
        with self._lock:
            spots = [s for s in self._spots if camera is None or camera in s.views]
            known = [s.occupied for s in spots if s.known]
        return Stats(len(spots), sum(known), len(known) - sum(known), len(spots) - len(known))

    # --- rows and single spots, as the editor of the window sees them --------

    def layout(self, camera):
        """What is drawn on a camera: a list for apply_layout()."""
        with self._lock:
            items = [{"kind": "row", "name": row.name, "quad": row.quad.copy(), "first": row.first,
                      "step": row.step, "count": len(row.spots), "spots": list(row.spots)}
                     for row in self._rows if row.camera == camera]
            in_rows = {i for item in items for i in item["spots"]}
            items += [{"kind": "single", "name": s.label, "quad": s.views[camera].copy(),
                       "spots": [s.id]}
                      for s in self._spots if camera in s.views and s.id not in in_rows]
        return items

    def apply_layout(self, camera, items):
        """Make the spots of a camera what the list says. Spots that stay keep their history.

        An item of kind "single" can show a spot of another camera: then "spots" holds its id.
        Nothing changes when something in the list is not valid.
        """
        wanted, used = [], set()     # (item, [(id or None, name or None, points)])
        for item in items:
            if item["kind"] == "row":
                polygons = split(item["quad"], item["count"])
                names = [str(item["first"] + item["step"] * i) for i in range(item["count"])]
                if item["first"] < 0 or item["first"] + item["step"] * (item["count"] - 1) < 0:
                    raise ValueError(f"The numbers of row {item['name']} would go below 0.")
            else:
                polygons, names = [order_points(item["quad"])], [str(item["name"]).strip()]
            for points in polygons:
                check_shape(points)
            ids = (list(item["spots"]) + [None] * len(polygons))[:len(polygons)]
            for name in filter(None, names):
                if name in used:
                    raise ValueError(f"Two spaces on this camera have the number {name}.")
                used.add(name)
            wanted.append((item, list(zip(ids, names, polygons))))
        with self._lock:
            stay = {i for _, spots in wanted for i, _, _ in spots if i is not None}
            for s in [s for s in self._spots if camera in s.views and s.id not in stay]:
                self.delete_spot(s.id, camera)
            self._rows = [row for row in self._rows if row.camera != camera]
            known = {s.id: s for s in self._spots}
            for item, spots in wanted:
                ids = []
                for i, name, points in spots:
                    spot = known.get(i)
                    if spot is None:
                        i = self.add_spot(points, camera)
                        spot = next(s for s in self._spots if s.id == i)
                    self._place(spot, camera, points)
                    spot.name = "" if name == str(spot.id) else name
                    ids.append(spot.id)
                if item["kind"] == "row":
                    self._rows.append(Row(camera, item["name"], np.array(item["quad"], np.float32),
                                          item["first"], item["step"], ids))

    def _place(self, spot, camera, points):
        before = spot.views.get(camera)
        if before is None or not np.allclose(before, points, atol=1e-5):
            # What was seen there belongs to another place now.
            for store in (spot.seen, spot.here, spot.references):
                store.pop(camera, None)
            spot.views[camera] = points

    # --- pictures and plates given by a person ---------------------------

    def without_photo(self, camera):
        """Return {track id: spot id} of parked vehicles that have no picture yet."""
        with self._lock:
            return {s.track[1]: s.id for s in self._spots
                    if s.occupied and s.track and s.track[0] == camera and not s.photo}

    def set_photo(self, spot_id, name):
        with self._lock:
            for s in self._spots:
                if s.id == spot_id and s.occupied:
                    s.photo = True
                    if self.db and name:
                        self.db.set_photo(spot_id, name)

    def correct_plate(self, spot_id, plate):
        """A person says what the plate is. Readings of the same vehicle do not change it again."""
        with self._lock:
            for s in self._spots:
                if s.id == spot_id and s.occupied:
                    s.misread = s.misread if s.misread is not None else s.plate or ""
                    s.plate, s.plate_needs_check = plate, False

    def save(self):
        with self._lock:
            data = {"version": 3, "next_id": self._next_id, "spots": [
                {"id": s.id, **({"name": s.name} if s.name else {}),
                 "views": {camera: _rounded(pts) for camera, pts in s.views.items()}}
                for s in self._spots], "rows": [
                {"camera": r.camera, "name": r.name, "quad": _rounded(r.quad), "first": r.first,
                 "step": r.step, "spots": r.spots} for r in self._rows]}
        write_json(self.spots_path, data)

    def load(self, notices=None):
        """Load spots, old files included, and resume the open sessions.

        Problems go to the list `notices`. A spot that is not valid is left out.
        """
        notices = [] if notices is None else notices
        data = read_json(self.spots_path, lambda d: isinstance(d, list) or (
            isinstance(d, dict) and isinstance(d.get("spots"), list)), notices)
        if data is None:
            return
        old = isinstance(data, list)
        spots, bad = [], 0
        for i, row in enumerate(data if old else data["spots"]):
            try:
                if old:
                    spot = Spot(i + 1, {OLD_CAMERA: order_points(
                        np.array(row, dtype=np.float32) / OLD_FRAME)})
                else:
                    views = row.get("views") or {OLD_CAMERA: row["points"]}
                    spot = Spot(int(row["id"]), {c: _corners(p) for c, p in views.items()},
                                str(row.get("name") or ""))
                spots.append(spot)
            except (AttributeError, KeyError, TypeError, ValueError):
                bad += 1
        if bad:
            aside = f"{self.spots_path}.broken-{time.strftime('%Y%m%d-%H%M%S')}"
            shutil.copyfile(self.spots_path, aside)
            notices.append(f"{bad} spots are not valid and were left out. "
                           f"The whole file is kept as {aside}.")
        parked = self.db.open_sessions() if self.db else {}
        details = self.db.open_details() if self.db else {}
        with self._lock:
            self._spots = spots
            self._rows = [] if old else _read_rows(data.get("rows"), {s.id for s in spots})
            given = 1 if old else data.get("next_id", 1)
            self._next_id = max([given if isinstance(given, int) else 1]
                                + [s.id + 1 for s in spots])
            for s in self._spots:
                if s.id in parked:
                    s.occupied, s.level, s.resumed = True, 1.0, True
                    s.plate, s.plate_needs_check = parked[s.id]
                    s.photo, s.misread = details[s.id]
            self._load_references()

    # --- occupancy -------------------------------------------------------

    def update(self, views, dt, *, online=None, min_overlap=0.35, enter_seconds=4.0,
               leave_seconds=4.0):
        """Feed what the cameras see now. dt is the time in seconds since the last call.

        views maps a camera to its View. online names the cameras that work; one
        that has no new picture yet keeps its last answer. A spot is taken when
        any of its cameras sees a vehicle there, because a hidden car is common
        and a car seen in an empty spot is rare.
        """
        online = set(views) if online is None else set(online)
        dt = max(dt, 0.0)
        self._clock += dt
        # One look must never decide a spot, also when a look takes long.
        longest = min(enter_seconds, leave_seconds) / 2
        with self._lock:
            for camera, view in views.items():
                self._look(camera, view, min_overlap)
            for s in self._spots:
                cameras = [c for c in s.views if self.cameras is None or c in self.cameras]
                seen = {c: s.seen[c] for c in cameras if c in online and c in s.seen}
                # Another camera saw the vehicle and is down now: nobody knows if it left.
                blind = s.occupied and not any(seen.values()) and any(
                    s.seen.get(c, True) for c in cameras if c not in seen)
                if not seen or blind:
                    s.known, s.watched, s.looked = False, 0.0, None
                    continue
                if not any(c in views for c in seen):
                    continue  # no new picture of this spot, so nothing was learned
                step = min(dt if s.looked is None else self._clock - s.looked, longest)
                s.looked = self._clock
                s.watched += step
                s.known = s.known or s.watched >= enter_seconds - 1e-6
                self._follow(s, seen, step, enter_seconds)
                if any(seen.values()):
                    s.level = min(1.0, s.level + step / enter_seconds)
                else:
                    s.level = max(0.0, s.level - step / leave_seconds)
                if not s.occupied and s.level >= 1.0 - 1e-6:
                    s.occupied = True
                    self._begin(s)
                elif s.occupied and s.level <= 1e-6:
                    s.occupied, s.plate, s.track, s.resumed = False, None, None, False
                    s.misread, s.photo = None, False
                    if self.db:
                        self.db.leave(s.id)

    def _begin(self, s):
        """A new visit starts."""
        s.misread, s.photo = None, False
        if self.db:
            self.db.enter(s.id, s.label)

    def _follow(self, s, seen, step, enter_seconds):
        """Keep s.track on the parked vehicle.

        A vehicle that passes in front can hide the parked one, and its plate must
        not be written down for this spot. So another track only takes over when the
        old one is gone and the new one stays as long as a car that parks.
        """
        tracks = [(c, t) for c in seen for t in s.here.get(c, [])]
        if s.track in tracks or not tracks:
            s.candidate, s.candidate_for = None, 0.0
            return
        if s.candidate not in tracks:
            s.candidate, s.candidate_for = tracks[0], 0.0
        s.candidate_for += step
        if s.candidate_for >= enter_seconds - 1e-6:
            s.track, s.candidate = s.candidate, None

    def _look(self, camera, view, min_overlap):
        here = {s.id: s for s in self._spots if camera in s.views}
        pixels = {i: (s.views[camera] * view.frame_size).astype(np.float32)
                  for i, s in here.items()}
        taken = assign(pixels, view.vehicles, min_overlap,
                       {i: s.here[camera][0] for i, s in here.items() if s.here.get(camera)})
        changed = self._changed_spots(camera, view.frame) if view.frame is not None else set()
        for i, s in here.items():
            s.seen[camera] = i in taken or i in changed
            # The one that takes the spot, then the others that cover it too.
            others = [v.track_id for v in view.vehicles
                      if covered(pixels[i], v.box) >= min_overlap] if i in taken else []
            s.here[camera] = list(dict.fromkeys(
                t for t in [taken[i].track_id, *others] if t is not None)) if i in taken else []

    def set_plates(self, plate_of_track):
        """Attach plates to parked vehicles. plate_of_track maps a track to a Plate."""
        with self._lock:
            for s in self._spots:
                plate = plate_of_track(s.track) if s.occupied and s.track else None
                if not plate:
                    continue
                before, resumed, s.resumed = s.plate, s.resumed, False
                if plate.text == before:
                    continue
                if s.misread is not None and not (
                        resumed and not same_plate(plate.text, before)
                        and not (s.misread and same_plate(plate.text, s.misread))):
                    continue  # a person knows better, unless the car changed while this was off
                worse = before and plate.needs_check and not s.plate_needs_check
                other = before and not same_plate(plate.text, before)
                if worse and not (other and resumed):
                    continue  # a part of the plate, or dirt: keep the good reading
                if other:
                    # Another car took the spot unnoticed, for example while the program
                    # was off. The visit of the first one stays in the history.
                    if self.db:
                        self.db.leave(s.id)
                    self._begin(s)
                s.plate, s.plate_needs_check = plate.text, plate.needs_check
                if self.db:
                    self.db.set_plate(s.id, plate.text, plate.needs_check, plate.confidence)

    # --- optional reference picture ----------------------------------------

    def calibrate(self, frames):
        """Remember how every spot looks when it is empty. frames maps camera to picture."""
        with self._lock:
            for camera, frame in frames.items():
                grey = _prepare(frame)
                self._empty_scenes[camera] = _shrink(grey)
                for s in self._spots:
                    if camera in s.views:
                        s.references[camera] = _crop(grey, s.views[camera])
            self._save_references()

    def _save_references(self):
        data = {f"scene@{c}": scene for c, scene in self._empty_scenes.items()}
        for s in self._spots:
            data.update({f"{s.id}@{c}": ref for c, ref in s.references.items()})
        np.savez_compressed(self.reference_path, **data)

    def _load_references(self):
        if os.path.exists(self.reference_path):
            spots = {str(s.id): s for s in self._spots}
            with np.load(self.reference_path) as data:
                for key in data.files:
                    what, _, camera = key.partition("@")
                    if what == "scene" and camera:
                        self._empty_scenes[camera] = data[key]
                    elif what in spots and camera:
                        spots[what].references[camera] = data[key]

    def _changed_spots(self, camera, frame):
        refs = {s.id: (s.references[camera], s.views[camera])
                for s in self._spots if camera in s.references and camera in s.views}
        if not refs:
            return set()
        grey = _prepare(frame)
        # The scene as a whole tells how the light changed, so that dusk is not a car.
        gain = float(np.median(_shrink(grey) / np.maximum(self._empty_scenes[camera], 1.0)))
        return {i for i, (ref, points) in refs.items()
                if np.abs(_crop(grey, points) - np.clip(ref * gain, 0, 255)).mean() > 18 * gain}


def _rounded(points):
    return [[round(float(v), 6) for v in p] for p in points]


def _corners(points):
    """Spots of a row keep the order of their corners; others may come in any order."""
    pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
    try:
        check_shape(pts)
        return pts
    except ValueError:
        return order_points(points)


def _read_rows(data, ids):
    """A row that is not valid is left out. Its spots stay, as single ones."""
    rows = []
    for row in data if isinstance(data, list) else []:
        try:
            quad = np.array(row["quad"], dtype=np.float32).reshape(4, 2)
            check_shape(quad)
            spots = [i for i in map(int, row["spots"]) if i in ids]
            if spots:
                rows.append(Row(str(row["camera"]), str(row["name"]), quad, int(row["first"]),
                                -1 if int(row["step"]) < 0 else 1, spots))
        except (KeyError, TypeError, ValueError):
            pass
    return rows


def _prepare(frame):
    return cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (9, 9), 0)


def _shrink(grey):
    return cv2.resize(grey, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)


def _crop(grey, points, size=64):
    """Warp a spot to a small square, which is the same at any camera resolution."""
    h, w = grey.shape
    src = (points * (w, h)).astype(np.float32)
    dst = np.array([[0, 0], [size, 0], [size, size], [0, size]], dtype=np.float32)
    return cv2.warpPerspective(
        grey, cv2.getPerspectiveTransform(src, dst), (size, size)).astype(np.float32)
