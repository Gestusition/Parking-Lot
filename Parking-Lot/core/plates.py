"""Number plates: reading, the Turkish format, and voting over several frames."""
import queue
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass

_L = "[A-PR-VYZ]"  # Turkish plates have no Q, W or X
TURKISH = re.compile(
    rf"(0[1-9]|[1-7]\d|8[01])({_L}\d{{4,5}}|{_L}{{2}}\d{{3,4}}|{_L}{{3}}\d{{2,3}})")
TO_DIGIT = {"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"}
TO_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}


@dataclass(frozen=True)
class Plate:
    text: str
    confidence: float
    needs_check: bool = False  # does not look like a normal Turkish plate


def clean(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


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
        share = self._weight[best] / sum(self._weight.values())
        if self._count[best] < self.min_votes or share < self.min_share:
            return None
        return Plate(best, round(share, 3), not TURKISH.fullmatch(best))


class PlateReader:
    """Finds plates in a picture and reads them (models download on first use)."""

    def __init__(self, min_width=60, min_confidence=0.6):
        from fast_alpr import ALPR

        self.min_width = min_width
        self.min_confidence = min_confidence
        self._alpr = ALPR()

    def read(self, image):
        """Return [(text, confidence)], the largest plate first."""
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
                found.append((width, ocr.text, float(conf)))
        return [(text, conf) for _, text, conf in sorted(found, reverse=True)]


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
        with self._lock:
            for v in vehicles:
                if v.track_id is None:
                    continue
                track = (camera, v.track_id)
                if track in self._plates:
                    self._last[track] = now
                elif now - self._last.get(track, -1e9) >= self.interval:
                    x1, y1, x2, y2 = (int(c) for c in v.box)
                    crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
                    if crop.size == 0:
                        continue
                    try:
                        self._jobs.put_nowait((track, crop.copy()))
                    except queue.Full:
                        break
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
            track, crop = job
            try:
                readings = self.reader.read(crop)
                self.error = None
            except Exception as e:  # shown in the status line; occupancy goes on
                self.error = f"Plate reading failed: {e}"
                continue
            if readings:
                with self._lock:
                    vote = self._votes.setdefault(track, PlateVote())
                    vote.add(*readings[0])
                    if plate := vote.result():
                        self._plates[track] = plate


def _distance(a, b):
    """Edit distance, to tell a misread plate from another vehicle."""
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


class GateLog:
    """Turns readings at the entrance into one event per passing vehicle."""

    def __init__(self, on_plate, gap=3.0):
        self.on_plate = on_plate
        self.gap = gap
        self._vote, self._last_text, self._last_time, self._reported = None, "", -1e9, False

    def reading(self, text, confidence, now):
        text = as_turkish(text) or clean(text)
        new = now - self._last_time > self.gap or _distance(text, self._last_text) > 2
        if new:
            self._vote, self._reported = PlateVote(), False
        self._last_text, self._last_time = text, now
        self._vote.add(text, confidence)
        if not self._reported and (plate := self._vote.result()):
            self._reported = True
            self.on_plate(plate)


class GateCamera:
    """Reads plates from a camera that looks at the entrance."""

    def __init__(self, source, reader, on_plate, fps=8.0):
        from core.camera import CameraSource

        self.camera = CameraSource(source).start()
        self.error = None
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
                for text, conf in self._reader.read(frame)[:1]:
                    self._log.reading(text, conf, time.monotonic())
                self.error = None
            except Exception as e:
                self.error = f"Gate camera failed: {e}"

    def close(self):
        self._stop.set()
        self._thread.join(timeout=5)
        self.camera.stop()
