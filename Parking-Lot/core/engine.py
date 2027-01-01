"""Connects cameras, detector, parking logic and plates. Knows nothing about the GUI."""
import time

from core.camera import CameraSource
from core.config import Settings
from core.parking_manager import View
from core.tracker import Tracker


class Engine:
    def __init__(self, settings, manager, db, display=None, detector=None, plate_reader=None):
        self.settings, self.manager, self.db, self.display = settings, manager, db, display
        if detector is None:
            from core.detector import CarDetector
            detector = CarDetector(settings.device, settings.tiles)
        self.detector = detector
        self.problem = None          # text for the status line, None when all is well
        self.calibrate_next = False
        self.pictures = {}           # camera -> (frame, vehicles), for the GUI
        self._done, self._last = {}, None
        self._trackers = {name: Tracker() for name in settings.cameras}
        self.plates = self.gate = None
        if settings.plates_enabled:
            self._start_plates(plate_reader)
        self.cameras = {name: CameraSource(Settings.parse_source(source)).start()
                        for name, source in settings.cameras.items()}

    def _start_plates(self, reader):
        from core.plates import GateCamera, PlateReader, PlateWorker

        self.db.forget_old_plates(self.settings.plate_retention_days)
        self.plates = PlateWorker(reader or PlateReader())
        if self.settings.gate_source:
            self.gate = GateCamera(
                Settings.parse_source(self.settings.gate_source), reader or PlateReader(),
                lambda p: self.db.gate_event(p.text, p.confidence, p.needs_check))

    def step(self):
        """Process the newest picture of every camera. Returns the cameras that had one."""
        s = self.settings
        online = {name for name, camera in self.cameras.items() if camera.online}
        views, error = {}, None
        for name in sorted(online):
            seq, frame = self.cameras[name].read()
            if frame is None or seq == self._done.get(name):
                continue
            self._done[name] = seq
            try:
                vehicles = self._trackers[name].update(self.detector.detect(frame, conf=s.confidence))
            except Exception as e:
                # Never treat a failure as "no vehicles": a full lot would look empty.
                error = f"Detection is not working: {e}"
                online.discard(name)
                vehicles = []
            else:
                h, w = frame.shape[:2]
                views[name] = View(vehicles, (w, h), frame if s.reference_fallback else None)
                if self.plates:
                    self.plates.submit(name, frame, vehicles)
            self.pictures[name] = (frame, vehicles)
        if error:
            online -= set(self.cameras) - set(views)  # the others would fail as well
        now = time.monotonic()
        dt = now - self._last if self._last is not None else 0.0
        if views or not online:
            self._last = now
            self.manager.update(views, dt, online=online, min_overlap=s.min_overlap,
                                enter_seconds=s.enter_seconds, leave_seconds=s.leave_seconds)
        if self.calibrate_next and self.pictures:
            self.manager.calibrate({name: frame for name, (frame, _) in self.pictures.items()})
            self.calibrate_next = False
        if self.plates:
            self.manager.set_plates(self.plates.plate_of)
        self.problem = error or self._camera_problem() or self._plate_problem()
        if self.display:
            stats = self.manager.get_stats()
            if self.counts_valid:
                self.display.publish(stats.total, stats.free)
            else:
                self.display.clear()
        return set(views)

    def _camera_problem(self):
        down = [name for name, camera in self.cameras.items() if not camera.online]
        return f"Camera offline, reconnecting: {', '.join(down)}" if down else None

    def _plate_problem(self):
        if self.gate and not self.gate.camera.online:
            return "Gate camera is offline, reconnecting..."
        return (self.plates and self.plates.error) or (self.gate and self.gate.error) or None

    @property
    def counts_valid(self):
        """False while no spot at all can be judged."""
        stats = self.manager.get_stats()
        return stats.total > stats.unknown

    def close(self):
        for camera in self.cameras.values():
            camera.stop()
        if self.gate:
            self.gate.close()
        if self.plates:
            self.plates.close()
        if self.display:
            self.display.clear()
