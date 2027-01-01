import time

from PySide6.QtCore import QThread, Signal


class VideoThread(QThread):
    frame_ready = Signal(object, object)  # frame, vehicles of the selected camera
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
        shown = None
        try:
            while self._running:
                started = time.monotonic()
                new = engine.step()
                camera = self.camera
                if camera in engine.pictures and (camera in new or camera != shown):
                    self.frame_ready.emit(*engine.pictures[camera])
                    shown = camera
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

    def stop(self):
        self._running = False
        self.wait()
