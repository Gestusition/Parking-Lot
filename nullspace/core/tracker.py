"""Gives a vehicle the same id in every frame, by comparing boxes."""
import time
from dataclasses import replace


def overlap(a, b):
    """Intersection over union of two boxes."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    both = w * h
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


class Tracker:
    """One per camera. Good enough for a car park, where vehicles move slowly."""

    def __init__(self, min_overlap=0.3, max_gap=2.0):
        self.min_overlap = min_overlap
        self.max_gap = max_gap   # seconds; counting frames would take minutes on a slow PC
        self._next = 1
        self._tracks = {}  # id -> [box, time when last seen]

    def update(self, vehicles, now=None):
        """Return the vehicles with their track ids, in the same order."""
        now = time.monotonic() if now is None else now
        pairs = sorted(
            ((overlap(box, v.box), track, i) for track, (box, _) in self._tracks.items()
             for i, v in enumerate(vehicles)), reverse=True)
        ids, used = {}, set()
        for score, track, i in pairs:
            if score < self.min_overlap:
                break
            if i not in ids and track not in used:
                ids[i] = track
                used.add(track)
        for i, v in enumerate(vehicles):
            if i not in ids:
                ids[i] = self._next
                self._next += 1
            self._tracks[ids[i]] = [v.box, now]
        # Checked after matching, so a vehicle seen in two looks in a row keeps its id
        # even when one look takes longer than max_gap.
        self._tracks = {t: e for t, e in self._tracks.items() if now - e[1] <= self.max_gap}
        return [replace(v, track_id=ids[i]) for i, v in enumerate(vehicles)]
