"""Connects camera, detector, parking logic and plates. Knows nothing about the GUI."""
import time

from core.camera import CameraSource
from core.config import Settings


class Engine:
    def __init__(self, settings, manager, db, display=None, detector=None, plate_reader=None):
        self.settings, self.manager, self.db, self.display = settings, manager, db, display
        if detector is None:
            from core.detector import CarDetector
            detector = CarDetector(settings.model_path, settings.device, settings.image_size)
        self.detector = detector
        self.problem = None          # text for the status line, None when all is well
        self.calibrate_next = False
        self.vehicles = []
        self._seq, self._last = 0, None
        self._watched = 0.0          # seconds of good frames since the last problem
        self.plates = self.gate = None
        if settings.plates_enabled:
            self._start_plates(plate_reader)
        self.camera = CameraSource(Settings.parse_source(settings.source)).start()

    def _start_plates(self, reader):
        from core.plates import GateCamera, PlateReader, PlateWorker

        self.db.forget_old_plates(self.settings.plate_retention_days)
        self.plates = PlateWorker(reader or PlateReader())
        if self.settings.gate_source:
            self.gate = GateCamera(
                Settings.parse_source(self.settings.gate_source), reader or PlateReader(),
                lambda p: self.db.gate_event(p.text, p.confidence, p.needs_check))

    def step(self):
        """Process the newest frame. Returns it, or None when there is nothing new."""
        seq, frame = self.camera.read()
        if not self.camera.online:
            self._fail("Camera is offline, reconnecting...")
            return None
        if frame is None or seq == self._seq:
            return None
        self._seq = seq
        s = self.settings
        if self.calibrate_next:
            self.manager.calibrate(frame)
            self.calibrate_next = False
        try:
            self.vehicles = self.detector.detect(frame, conf=s.confidence)
        except Exception as e:
            # Never treat a failure as "no vehicles": that would show a full lot as empty.
            self._fail(f"Detection is not working: {e}")
            return frame
        now = time.monotonic()
        dt = now - self._last if self._last is not None else 0.0
        self._last = now
        self._watched += min(dt, 1.0)
        h, w = frame.shape[:2]
        self.manager.update(
            self.vehicles, (w, h), dt, min_overlap=s.min_overlap,
            enter_seconds=s.enter_seconds, leave_seconds=s.leave_seconds,
            frame=frame if s.reference_fallback else None)
        if self.plates:
            self.plates.submit(frame, self.vehicles)
            self.manager.set_plates(self.plates.plate_of)
        self.problem = self._plate_problem()
        if self.display and self.counts_valid:
            total, _, free = self.manager.get_stats()
            self.display.publish(total, free)
        return frame

    def _plate_problem(self):
        if self.gate and not self.gate.camera.online:
            return "Gate camera is offline, reconnecting..."
        return (self.plates and self.plates.error) or (self.gate and self.gate.error) or None

    def _fail(self, text):
        self.problem, self.vehicles, self._last = text, [], None
        self._watched = 0.0
        if self.display:
            self.display.clear()

    @property
    def counts_valid(self):
        """False while something is down, and until every spot was watched long enough."""
        return self._watched >= self.settings.enter_seconds

    def close(self):
        self.camera.stop()
        if self.gate:
            self.gate.close()
        if self.plates:
            self.plates.close()
        if self.display:
            self.display.clear()
