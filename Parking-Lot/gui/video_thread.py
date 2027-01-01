import time

from PySide6.QtCore import QThread, Signal


class VideoThread(QThread):
    frame_ready = Signal(object, object)  # frame, vehicles of the selected camera
    device = Signal(str)                  # where the models run
    status = Signal(str)                  # problem, or an empty text
    failed = Signal(str)

    def __init__(self, settings, manager, db, display, camera):
        super().__init__()
        self._args = (settings, manager, db, display)
        self._pause = 1.0 / max(settings.process_fps, 0.1)
        self._running = True
        self.engine = None
        self.camera = camera              # the one to show; may change at any time

    def run(self):
        try:
            # Loading the models takes seconds, so it happens here and not in the GUI.
            self.engine = engine = self._create_engine()
        except Exception as e:
            self.failed.emit(f"Could not start: {e}")
            return
        self.device.emit(engine.device)
        shown = None
        try:
            while self._running:
                started = time.monotonic()
                new = engine.step()
                camera = self.camera
                down = camera in engine.down
                if camera in engine.pictures and (camera in new or (camera, down) != shown):
                    frame, vehicles = engine.pictures[camera]
                    # An old picture must not look like a live one.
                    self.frame_ready.emit(*((frame // 3, []) if down else (frame, vehicles)))
                    shown = camera, down
                self.status.emit(engine.problem or "")
                time.sleep(max(self._pause - (time.monotonic() - started), 0.005))
        except Exception as e:
            self.failed.emit(f"Stopped: {e}")
        finally:
            engine.close()

    def _create_engine(self):
        from core.engine import Engine
        return Engine(*self._args)

    def calibrate(self):
        if self.engine:
            self.engine.calibrate_next = True

    def ask_to_stop(self):
        """The signal `finished` follows when the cameras are closed."""
        self._running = False
