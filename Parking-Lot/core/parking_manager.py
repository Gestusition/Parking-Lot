"""Decides which spots are taken. No GUI, camera or model code lives here."""
import json
import os
import threading
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from core.config import write_json

OLD_FRAME = (800, 450)  # files from the first version hold pixels of this size
OLD_CAMERA = "1"        # older files know one camera only
BLOCKED = 0.85          # a vehicle that hides this much of a second spot blocks it too


@dataclass
class Spot:
    id: int
    views: dict                  # camera -> 4 x 2 corners, as fractions of the frame
    occupied: bool = False
    level: float = 0.0           # 0 = surely free, 1 = surely occupied
    watched: float = 0.0         # seconds since a camera has been looking at it
    known: bool = False          # watched for long enough to say anything
    plate: Optional[str] = None
    plate_needs_check: bool = False
    track: Optional[tuple] = None                 # (camera, track id)
    seen: dict = field(default_factory=dict)      # camera -> a vehicle was there
    references: dict = field(default_factory=dict, repr=False)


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


def order_points(points):
    """Sort corners around their centre, so that the click order does not matter."""
    pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
    centre = pts.mean(axis=0)
    pts = pts[np.argsort(np.arctan2(pts[:, 1] - centre[1], pts[:, 0] - centre[0]))]
    if len(pts) != 4 or cv2.contourArea(pts) < 1e-5 or not cv2.isContourConvex(pts):
        raise ValueError("A spot needs 4 corners that form a convex shape.")
    return pts


def covered(spot_px, box):
    """Share of the spot that the vehicle's box covers."""
    x1, y1, x2, y2 = box
    corners = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)
    return float(cv2.intersectConvexConvex(spot_px, corners)[0]) / cv2.contourArea(spot_px)


def assign(spots_px, vehicles, min_overlap=0.35):
    """Return {spot id: vehicle}. spots_px maps a spot id to its corners in pixels.

    A vehicle takes the spot it covers most. It takes more spots only when it
    hides them almost completely, like a lorry or a car parked across the line.
    """
    taken = {}
    for v in vehicles:
        scores = {spot: covered(px, v.box) for spot, px in spots_px.items()}
        best = max(scores, key=scores.get, default=None)
        for spot, score in scores.items():
            takes = score >= (min_overlap if spot == best else BLOCKED)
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
        self._empty_scenes = {}      # camera -> small picture of the empty scene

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
            used = [s.id for s in self._spots]
            if self.db:
                used += self.db.open_sessions()
            spot = Spot(max(used, default=0) + 1, {camera: pts})
            self._spots.append(spot)
            return spot.id

    def delete_spot(self, spot_id, camera=None):
        """Remove a spot from one camera. Without any camera left it is gone."""
        with self._lock:
            spot = next(s for s in self._spots if s.id == spot_id)
            for store in (spot.views, spot.seen, spot.references):
                if camera is None:
                    store.clear()
                else:
                    store.pop(camera, None)
            if not spot.views:
                self._spots.remove(spot)
                if self.db:
                    self.db.leave(spot_id)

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

    def get_stats(self):
        """A spot that nobody can see now is unknown, and never counted as free."""
        with self._lock:
            known = [s.occupied for s in self._spots if s.known]
            total = len(self._spots)
        return Stats(total, sum(known), len(known) - sum(known), total - len(known))

    def save(self):
        with self._lock:
            data = {"version": 3, "spots": [
                {"id": s.id, "views": {
                    camera: [[round(float(v), 6) for v in p] for p in pts]
                    for camera, pts in s.views.items()}}
                for s in self._spots]}
        write_json(self.spots_path, data)

    def load(self):
        """Load spots, old files included, and resume the open sessions."""
        if not os.path.exists(self.spots_path):
            return
        with open(self.spots_path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            rows = [(i + 1, {OLD_CAMERA: np.array(p, dtype=np.float32) / OLD_FRAME})
                    for i, p in enumerate(data)]
        else:
            rows = [(s["id"], s.get("views") or {OLD_CAMERA: s["points"]})
                    for s in data["spots"]]
        parked = self.db.open_sessions() if self.db else {}
        with self._lock:
            self._spots = [Spot(i, {c: order_points(p) for c, p in views.items()})
                           for i, views in rows]
            for s in self._spots:
                if s.id in parked:
                    s.occupied, s.level = True, 1.0
                    s.plate, s.plate_needs_check = parked[s.id]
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
        # One look must never decide a spot, also when a look takes long.
        dt = min(max(dt, 0.0), min(enter_seconds, leave_seconds) / 2)
        with self._lock:
            for camera, view in views.items():
                self._look(camera, view, min_overlap)
            for s in self._spots:
                seen = [s.seen[c] for c in s.views if c in online and c in s.seen]
                if not seen:
                    s.known, s.watched = False, 0.0
                    continue
                s.watched += dt
                s.known = s.known or s.watched >= enter_seconds - 1e-6
                if any(seen):
                    s.level = min(1.0, s.level + dt / enter_seconds)
                else:
                    s.level = max(0.0, s.level - dt / leave_seconds)
                if not s.occupied and s.level >= 1.0 - 1e-6:
                    s.occupied = True
                    if self.db:
                        self.db.enter(s.id)
                elif s.occupied and s.level <= 1e-6:
                    s.occupied, s.plate, s.track = False, None, None
                    if self.db:
                        self.db.leave(s.id)

    def _look(self, camera, view, min_overlap):
        here = {s.id: s for s in self._spots if camera in s.views}
        pixels = {i: (s.views[camera] * view.frame_size).astype(np.float32)
                  for i, s in here.items()}
        taken = assign(pixels, view.vehicles, min_overlap)
        changed = self._changed_spots(camera, view.frame) if view.frame is not None else set()
        for i, s in here.items():
            s.seen[camera] = i in taken or i in changed
            # Stay with the camera that already follows this vehicle.
            if i in taken and (s.track is None or s.track[0] == camera or not s.seen.get(s.track[0])):
                s.track = (camera, taken[i].track_id)

    def set_plates(self, plate_of_track):
        """Attach plates to parked vehicles. plate_of_track maps a track to a Plate."""
        with self._lock:
            for s in self._spots:
                plate = plate_of_track(s.track) if s.occupied and s.track else None
                if plate and plate.text != s.plate:
                    s.plate, s.plate_needs_check = plate.text, plate.needs_check
                    if self.db:
                        self.db.set_plate(s.id, plate.text, plate.needs_check)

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
