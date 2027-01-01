"""Connects cameras, detector, parking logic and plates. Knows nothing about the GUI."""
import time

from core.alerts import AlertWatch
from core.camera import CameraSource
from core.config import Settings
from core.parking_manager import View
from core.photos import Photos, widen
from core.tracker import Tracker

ENTRANCE = "Entrance"   # how the camera for plates is called in the window and in alerts
FORGET_EVERY = 3600.0  # seconds between two rounds of deleting old plates


class Engine:
    def __init__(self, settings, manager, db, display=None, detector=None, plate_reader=None,
                 photos=None):
        self.settings, self.manager, self.db, self.display = settings, manager, db, display
        if detector is None:
            from core.detector import CarDetector
            detector = CarDetector(settings.device, settings.tiles)
        self.detector = detector
        self.problem = None          # text for the status line, None when all is well
        self.calibrate_next = False
        self.pictures = {}           # camera -> (frame, vehicles), for the GUI
        self._done, self._last = {}, None
        self.photos = photos or Photos()
        self._failed = {}            # camera -> why its last picture could not be examined
        manager.cameras = set(settings.cameras)
        # A track ends before its spot can become free, so that the next car in the
        # spot is never taken for the one before.
        gap = min(2.0, settings.leave_seconds / 2)
        self._trackers = {name: Tracker(max_gap=gap) for name in settings.cameras}
        self._forgot = None
        self._forget_old_plates()
        self._watch = AlertWatch(db, settings) if db else None
        self.plates = self.gate = None
        devices = [f"vehicles on {getattr(detector, 'device', '?')}"]
        if settings.plates_enabled:
            devices.append(f"plates on {self._start_plates(plate_reader)}")
        self.device = ", ".join(devices)
        if settings.device == "auto" and "cpu" in self.device and _cuda_installed():
            self.device += " (the graphics card could not be used)"
        self.cameras = {name: CameraSource(Settings.parse_source(source)).start()
                        for name, source in settings.cameras.items()}

    def _start_plates(self, reader):
        """Returns the device that reads the plates."""
        from core.plates import GateCamera, PlateReader, PlateWorker

        device = self.settings.device
        plate_reader = reader or PlateReader(device=device)
        self.plates = PlateWorker(plate_reader)
        if self.settings.gate_source:
            self.gate = GateCamera(
                Settings.parse_source(self.settings.gate_source),
                reader or PlateReader(device=device),
                self._passed)
        return getattr(plate_reader, "device", "?")

    def _passed(self, plate):
        """A vehicle drove through the entrance."""
        photo, seen = None, self.gate.seen if self.gate else None
        if seen and seen[1] and self.settings.photos_enabled:
            frame, (x1, y1, x2, y2) = seen
            w = x2 - x1
            photo = self.photos.save(frame, (x1 - 2 * w, y1 - 3 * w, x2 + 2 * w, y2 + w / 2), 0,
                                     plate=seen[1])
        self.db.gate_event(plate.text, plate.confidence, plate.needs_check, photo, plate.others)

    def _take_photos(self, camera, frame, vehicles):
        """One picture of every vehicle, when it has parked."""
        wanted = self.manager.without_photo(camera)
        for v in vehicles:
            if v.track_id in wanted:
                self.manager.set_photo(wanted[v.track_id], self.photos.save(frame, widen(v.box)))

    def _forget_old_plates(self):
        """Also without plate reading: plates from before it was turned off must go too."""
        now = time.monotonic()
        if self.db and (self._forgot is None or now - self._forgot >= FORGET_EVERY):
            self._forgot = now
            self.db.forget_old_plates(self.settings.plate_retention_days)
            if not self.db.error:
                self.photos.forget(self.db.photos())

    def step(self):
        """Process the newest picture of every camera. Returns the cameras that had one."""
        s = self.settings
        self._forget_old_plates()
        if self.db:
            self.db.retry()
        new = set()
        for name in sorted(self.cameras):
            if not self.cameras[name].online:
                continue
            seq, frame = self.cameras[name].read()
            if frame is None or seq == self._done.get(name):
                continue
            self._done[name] = seq
            try:
                vehicles = self._trackers[name].update(self.detector.detect(frame, conf=s.confidence))
            except Exception as e:
                # Never treat a failure as "no vehicles": a full lot would look empty.
                self._failed[name] = f"Detection is not working: {e}"
                vehicles = []
            else:
                h, w = frame.shape[:2]
                self._failed.pop(name, None)
                new.add(name)
                # At once and not after the last camera: with many cameras on a slow
                # computer one round takes longer than the sign waits for a number.
                self._update({name: View(vehicles, (w, h),
                                         frame if s.reference_fallback else None)})
                if s.photos_enabled and self.db:
                    self._take_photos(name, frame, vehicles)
                if self.plates:
                    self.plates.submit(name, frame, vehicles)
            self.pictures[name] = (frame, vehicles)
        if not new:
            self._update({})
        if self.calibrate_next and self.pictures:
            self.manager.calibrate({name: frame for name, (frame, _) in self.pictures.items()})
            self.calibrate_next = False
        if self.plates:
            self.manager.set_plates(self.plates.plate_of)
        if self._watch:
            dead = self.down + ([ENTRANCE] if self.gate and not self.gate.camera.online else [])
            self._watch.update(dead, {name: self.manager.get_stats(name) for name in self.cameras})
        error = next(iter(self._failed.values()), None)
        problems = [error or self._camera_problem() or self._plate_problem(),
                    self.db and self.db.error]
        self.problem = " | ".join(filter(None, problems)) or None
        return new

    def _update(self, views):
        s, now = self.settings, time.monotonic()
        dt = now - self._last if self._last is not None else 0.0
        self._last = now
        online = {name for name, camera in self.cameras.items() if camera.online}
        self.manager.update(views, dt, online=online - set(self._failed), min_overlap=s.min_overlap,
                            enter_seconds=s.enter_seconds, leave_seconds=s.leave_seconds)
        if self.display:
            stats = self.manager.get_stats()
            if self.counts_valid:
                self.display.publish(stats.total, stats.free)
            else:
                self.display.clear()

    @property
    def down(self):
        """Names of the cameras that do not work now."""
        return [name for name, camera in self.cameras.items() if not camera.online]

    def _camera_problem(self):
        down = self.down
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
        # First ask all of them, then wait. One after the other takes 5 seconds each.
        for camera in self.cameras.values():
            camera.stop(wait=False)
        if self.gate:
            self.gate.ask_to_stop()
        for camera in self.cameras.values():
            camera.stop()
        if self.gate:
            self.gate.close()
        if self.plates:
            self.plates.close()
        if self._watch:
            self._watch.close()
        if self.display:
            self.display.clear()


def _cuda_installed():
    """True when the packages for NVIDIA are installed, whether they work or not."""
    import onnxruntime as ort

    return "CUDAExecutionProvider" in ort.get_available_providers()
