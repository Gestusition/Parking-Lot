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


@dataclass
class Spot:
    id: int
    points: np.ndarray           # 4 x 2, as fractions of the frame (0..1)
    occupied: bool = False
    level: float = 0.0           # 0 = surely free, 1 = surely occupied
    plate: Optional[str] = None
    plate_needs_check: bool = False
    track_id: Optional[int] = None
    reference: Optional[np.ndarray] = field(default=None, repr=False)


def order_points(points):
    """Sort corners around their centre, so that the click order does not matter."""
    pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
    centre = pts.mean(axis=0)
    return pts[np.argsort(np.arctan2(pts[:, 1] - centre[1], pts[:, 0] - centre[0]))]


def _overlap(spot_px, box):
    """Share of the spot that the lower part of the vehicle's box covers.

    The top of a box is the roof, which hides the spots behind it. The lower
    60 % is closer to where the vehicle stands on the ground.
    """
    x1, y1, x2, y2 = box
    y1 = y2 - 0.6 * (y2 - y1)
    lower = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)
    area = cv2.contourArea(spot_px)
    if area <= 0:
        return 0.0
    return float(cv2.intersectConvexConvex(spot_px, lower)[0]) / area


class ParkingManager:
    def __init__(self, database=None, spots_path="parking_spots.json",
                 reference_path="empty_reference.npz"):
        self.db = database
        self.spots_path = spots_path
        self.reference_path = reference_path
        self._lock = threading.RLock()
        self._spots = []
        self._empty_scene = None     # small picture of the whole empty scene

    # --- spots -----------------------------------------------------------

    def add_spot(self, points):
        """Add a spot. Points are fractions of the frame. Returns its id."""
        pts = order_points(points)
        if len(pts) != 4 or cv2.contourArea(pts) < 1e-5 or not cv2.isContourConvex(pts):
            raise ValueError("A spot needs 4 corners that form a convex shape.")
        with self._lock:
            used = [s.id for s in self._spots]
            if self.db:
                used += self.db.open_sessions()
            spot = Spot(max(used, default=0) + 1, pts)
            self._spots.append(spot)
            return spot.id

    def delete_spot(self, spot_id):
        with self._lock:
            self._spots = [s for s in self._spots if s.id != spot_id]
            if self.db:
                self.db.leave(spot_id)

    def spot_at(self, x, y):
        with self._lock:
            for s in self._spots:
                if cv2.pointPolygonTest(s.points, (float(x), float(y)), False) >= 0:
                    return s.id
        return None

    def view(self):
        """Copy of what the GUI needs: (id, points, occupied, plate text)."""
        with self._lock:
            return [(s.id, s.points.copy(), s.occupied,
                     (s.plate or "") + ("?" if s.plate and s.plate_needs_check else ""))
                    for s in self._spots]

    def get_stats(self):
        with self._lock:
            total = len(self._spots)
            occupied = sum(s.occupied for s in self._spots)
        return total, occupied, total - occupied

    def save(self):
        with self._lock:
            data = {"version": 2, "spots": [
                {"id": s.id, "points": [[round(float(v), 6) for v in p] for p in s.points]}
                for s in self._spots]}
        write_json(self.spots_path, data)

    def load(self):
        """Load spots, old files included, and resume the open sessions."""
        if not os.path.exists(self.spots_path):
            return
        with open(self.spots_path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            rows = [(i + 1, np.array(p, dtype=np.float32) / OLD_FRAME)
                    for i, p in enumerate(data)]
        else:
            rows = [(s["id"], s["points"]) for s in data["spots"]]
        parked = self.db.open_sessions() if self.db else {}
        with self._lock:
            self._spots = [Spot(i, order_points(p)) for i, p in rows]
            for s in self._spots:
                if s.id in parked:
                    s.occupied, s.level = True, 1.0
                    s.plate, s.plate_needs_check = parked[s.id]
            self._load_references()

    # --- occupancy -------------------------------------------------------

    def assign(self, vehicles, frame_size, min_overlap=0.25):
        """Return {spot_id: vehicle}. A vehicle counts for its best spot only."""
        taken = {}
        with self._lock:
            pixels = [(s.id, (s.points * frame_size).astype(np.float32)) for s in self._spots]
        for v in vehicles:
            score, spot_id = max(
                ((_overlap(px, v.box), sid) for sid, px in pixels), default=(0.0, None))
            if score >= min_overlap and score > taken.get(spot_id, (0.0, None))[0]:
                taken[spot_id] = (score, v)
        return {sid: v for sid, (_, v) in taken.items()}

    def update(self, vehicles, frame_size, dt, *, min_overlap=0.25, enter_seconds=4.0,
               leave_seconds=4.0, frame=None):
        """Feed one processed frame. dt is the time in seconds since the last one.

        Pass `frame` only to use the reference picture for spots without a vehicle.
        """
        seen = self.assign(vehicles, frame_size, min_overlap)
        dt = min(max(dt, 0.0), 1.0)  # a stall must not decide a spot in one step
        with self._lock:
            changed = self._changed_spots(frame) if frame is not None else set()
            for s in self._spots:
                vehicle = seen.get(s.id)
                if vehicle or s.id in changed:
                    s.level = min(1.0, s.level + dt / max(enter_seconds, 1e-3))
                else:
                    s.level = max(0.0, s.level - dt / max(leave_seconds, 1e-3))
                if vehicle:
                    s.track_id = vehicle.track_id
                if not s.occupied and s.level >= 1.0 - 1e-6:
                    s.occupied = True
                    if self.db:
                        self.db.enter(s.id)
                elif s.occupied and s.level <= 1e-6:
                    s.occupied, s.plate, s.track_id = False, None, None
                    if self.db:
                        self.db.leave(s.id)

    def set_plates(self, plate_of_track):
        """Attach plates to parked vehicles. plate_of_track maps a track id to a Plate."""
        with self._lock:
            for s in self._spots:
                plate = plate_of_track(s.track_id) if s.occupied and s.track_id else None
                if plate and plate.text != s.plate:
                    s.plate, s.plate_needs_check = plate.text, plate.needs_check
                    if self.db:
                        self.db.set_plate(s.id, plate.text, plate.needs_check)

    # --- optional reference picture ----------------------------------------

    def calibrate(self, frame):
        """Remember how every spot looks when it is empty."""
        grey = _prepare(frame)
        with self._lock:
            for s in self._spots:
                s.reference = _crop(grey, s.points)
            self._empty_scene = _shrink(grey)
            np.savez_compressed(
                self.reference_path, scene=self._empty_scene,
                **{str(s.id): s.reference for s in self._spots})

    def _load_references(self):
        if os.path.exists(self.reference_path):
            with np.load(self.reference_path) as data:
                self._empty_scene = data["scene"]
                for s in self._spots:
                    if str(s.id) in data:
                        s.reference = data[str(s.id)]

    def _changed_spots(self, frame):
        grey = _prepare(frame)
        now = {s.id: _crop(grey, s.points) for s in self._spots if s.reference is not None}
        if not now:
            return set()
        refs = {s.id: s.reference for s in self._spots if s.id in now}
        # The scene as a whole tells how the light changed, so that dusk is not a car.
        gain = float(np.median(_shrink(grey) / np.maximum(self._empty_scene, 1.0)))
        return {i for i in now
                if np.abs(now[i] - np.clip(refs[i] * gain, 0, 255)).mean() > 18 * gain}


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
