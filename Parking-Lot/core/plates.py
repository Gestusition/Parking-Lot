"""Number plates: reading, the Turkish format, and voting over several frames."""
import queue
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import NamedTuple, Optional

_L = "[A-PR-VYZ]"  # Turkish plates have no Q, W or X
TURKISH = re.compile(
    rf"(0[1-9]|[1-7]\d|8[01])({_L}\d{{4,5}}|{_L}{{2}}\d{{3,4}}|{_L}{{3}}\d{{2,3}})")
TO_DIGIT = {"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"}
SURE = 0.8  # below this share of the votes a person should look at the plate
TO_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}


@dataclass(frozen=True)
class Plate:
    text: str
    confidence: float
    needs_check: bool = False  # does not look like a normal Turkish plate
    others: tuple = field(default=(), compare=False)  # (text, share) of the next best readings


class Reading(NamedTuple):
    text: str
    confidence: float
    box: Optional[tuple] = None  # x1, y1, x2, y2 in the picture that was read


def clean(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def pretty(text):
    """34ABC123 -> 34 ABC 123. A plate in another format stays as it is."""
    parts = re.fullmatch(r"(\d{2})([A-Z]{1,3})(\d{2,5})", text or "")
    return " ".join(parts.groups()) if parts and TURKISH.fullmatch(text) else text or ""


def as_turkish(text):
    """Return the plate in the Turkish format, or None.

    One look-alike mistake is repaired (34O... read as 340...), but only when
    there is a single way to do so.
    """
    text = clean(text)
    if TURKISH.fullmatch(text):
        return text
    repaired = set()
    for letters in (1, 2, 3):
        out = [TO_LETTER.get(c, c) if 2 <= i < 2 + letters else TO_DIGIT.get(c, c)
               for i, c in enumerate(text)]
        candidate = "".join(out)
        changes = sum(a != b for a, b in zip(text, candidate))
        if changes == 1 and TURKISH.fullmatch(candidate):
            repaired.add(candidate)
    return repaired.pop() if len(repaired) == 1 else None


class PlateVote:
    """Collects readings of one vehicle and answers once they agree."""

    def __init__(self, min_votes=3, min_share=0.6):
        self.min_votes = min_votes
        self.min_share = min_share
        self._weight = defaultdict(float)
        self._count = defaultdict(int)

    def add(self, text, confidence):
        turkish = as_turkish(text)
        key = turkish or clean(text)
        if len(key) >= 4:
            # A reading in the expected format is worth more than one that is not.
            self._weight[key] += confidence * (1.0 if turkish else 0.5)
            self._count[key] += 1

    def result(self):
        if not self._weight:
            return None
        best = max(self._weight, key=self._weight.get)
        total = sum(self._weight.values())
        share = self._weight[best] / total
        if self._count[best] < self.min_votes or share < self.min_share:
            return None
        others = sorted(((w, text) for text, w in self._weight.items() if text != best), reverse=True)
        return Plate(best, round(share, 3), not TURKISH.fullmatch(best),
                     tuple((text, round(w / total, 3)) for w, text in others[:2]))


class PlateReader:
    """Finds plates in a picture and reads them (models download on first use)."""

    def __init__(self, min_width=60, min_confidence=0.6, device="auto"):
        from fast_alpr import ALPR

        from core.detector import choose_providers, device_of

        self.min_width = min_width
        self.min_confidence = min_confidence
        providers = choose_providers(device)
        self._alpr = ALPR(detector_providers=providers, ocr_providers=providers)
        self.device = device_of(
            [self._alpr.detector.detector.model, self._alpr.ocr.ocr_model.model], device)

    def read(self, image):
        """Return a list of Reading, the largest plate first."""
        found = []
        for r in self._alpr.predict(image):
            box, ocr = r.detection.bounding_box, r.ocr
            width = box.x2 - box.x1
            if ocr is None or not ocr.text or width < self.min_width:
                continue
            conf = ocr.confidence
            if isinstance(conf, (list, tuple)):
                conf = min(conf[:len(ocr.text)], default=0.0)
            if conf >= self.min_confidence:
                found.append(Reading(ocr.text, float(conf), (box.x1, box.y1, box.x2, box.y2)))
        return sorted(found, key=lambda r: r.box[2] - r.box[0], reverse=True)


def owner(plate_box, vehicles):
    """Return the key of the vehicle that a plate belongs to. vehicles maps a key to a box.

    Boxes of neighbours overlap, so a plate can lie in several. A plate sits low
    and in the middle of its own vehicle.
    """
    x, y = (plate_box[0] + plate_box[2]) / 2, (plate_box[1] + plate_box[3]) / 2
    fits = {}
    for key, (x1, y1, x2, y2) in vehicles.items():
        if x1 <= x <= x2 and y1 <= y <= y2:
            fits[key] = abs(x - (x1 + x2) / 2) / (x2 - x1) + (y2 - y) / (y2 - y1)
    return min(fits, key=fits.get, default=None)


class PlateWorker:
    """Reads plates of tracked vehicles in the background, so the video never waits."""

    def __init__(self, reader, interval=0.4, forget_after=300.0):
        self.reader = reader
        self.interval = interval
        self.forget_after = forget_after
        self.error = None
        self._jobs = queue.Queue(maxsize=8)
        self._lock = threading.Lock()
        self._votes, self._plates, self._last = {}, {}, {}
        threading.Thread(target=self._run, daemon=True, name="plates").start()

    def submit(self, camera, frame, vehicles):
        now = time.monotonic()
        h, w = frame.shape[:2]
        boxes = {(camera, v.track_id): v.box for v in vehicles if v.track_id is not None}
        with self._lock:
            # Whoever waits longest comes first, as the queue may not have room for all.
            for track in sorted(boxes, key=lambda t: self._last.get(t, -1e9)):
                if track in self._plates:
                    self._last[track] = now
                elif now - self._last.get(track, -1e9) >= self.interval:
                    x1, y1, x2, y2 = (int(c) for c in boxes[track])
                    x1, y1 = max(0, x1), max(0, y1)
                    crop = frame[y1:min(h, y2), x1:min(w, x2)]
                    if crop.size == 0 or self._jobs.full():
                        continue
                    self._jobs.put_nowait((track, crop.copy(), (x1, y1), boxes))
                    self._last[track] = now
            for track in [t for t, seen in self._last.items() if now - seen > self.forget_after]:
                for store in (self._votes, self._plates, self._last):
                    store.pop(track, None)

    def plate_of(self, track):
        """track is (camera, track id)."""
        with self._lock:
            return self._plates.get(track)

    def close(self):
        try:
            while True:
                self._jobs.get_nowait()
        except queue.Empty:
            self._jobs.put(None)

    def _run(self):
        while (job := self._jobs.get()) is not None:
            track, crop, corner, boxes = job
            try:
                readings = [r for r in self.reader.read(crop)
                            if r.box is None or owner(_shift(r.box, corner), boxes) == track]
                self.error = None
            except Exception as e:  # shown in the status line; occupancy goes on
                self.error = f"Plate reading failed: {e}"
                continue
            if readings:
                with self._lock:
                    vote = self._votes.setdefault(track, PlateVote())
                    vote.add(readings[0].text, readings[0].confidence)
                    if plate := vote.result():
                        self._plates[track] = plate


def _shift(box, corner):
    return (box[0] + corner[0], box[1] + corner[1], box[2] + corner[0], box[3] + corner[1])


def distance(a, b):
    """Edit distance, to tell a misread plate from another vehicle."""
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


class GateLog:
    """Turns readings at the entrance into one event per passing vehicle."""

    def __init__(self, on_plate, gap=3.0, same_gap=30.0):
        self.on_plate = on_plate
        self.gap = gap
        self.same_gap = same_gap     # a waiting vehicle can be unreadable for this long
        self._vote, self._last_text, self._last_time, self._last_box = None, "", -1e9, None
        self._reported = False
        self._logged, self._logged_time = None, -1e9

    def reading(self, text, confidence, now, box=None):
        text = as_turkish(text) or clean(text)
        new = (now - self._last_time > self.gap or distance(text, self._last_text) > 2
               or (text != self._last_text and _jumped(self._last_box, box)))
        if new:
            self._vote, self._reported = PlateVote(), False
        self._last_text, self._last_time, self._last_box = text, now, box
        self._vote.add(text, confidence)
        if not self._reported and (plate := self._vote.result()):
            self._reported = True
            if plate.text != self._logged or now - self._logged_time > self.same_gap:
                self._logged = plate.text
                self.on_plate(plate)
        if text == self._logged:
            self._logged_time = now


def _jumped(a, b, widths=3):
    """True when a plate is suddenly somewhere else: another vehicle with a similar plate."""
    if a is None or b is None:
        return False
    far = widths * max(a[2] - a[0], b[2] - b[0])
    return max(abs(a[0] + a[2] - b[0] - b[2]), abs(a[1] + a[3] - b[1] - b[3])) / 2 > far


class GateCamera:
    """Reads plates from a camera that looks at the entrance."""

    def __init__(self, source, reader, on_plate, fps=8.0):
        from core.camera import CameraSource

        self.camera = CameraSource(source).start()
        self.error = None
        self.seen = None             # (frame, box of the plate) of the newest reading
        self._reader, self._log, self._pause = reader, GateLog(on_plate), 1.0 / fps
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="gate")
        self._thread.start()

    def _run(self):
        done = 0
        while not self._stop.wait(self._pause):
            seq, frame = self.camera.read()
            if frame is None or seq == done:
                continue
            done = seq
            try:
                for r in self._reader.read(frame)[:1]:
                    self.seen = frame, r.box
                    self._log.reading(r.text, r.confidence, time.monotonic(), r.box)
                self.error = None
            except Exception as e:
                self.error = f"Gate camera failed: {e}"

    def ask_to_stop(self):
        self._stop.set()
        self.camera.stop(wait=False)

    def close(self):
        self.ask_to_stop()
        self._thread.join(timeout=5)
        self.camera.stop()
