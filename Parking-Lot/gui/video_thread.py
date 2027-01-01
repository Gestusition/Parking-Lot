import time

from PyQt6.QtCore import QThread, pyqtSignal


class VideoThread(QThread):
    frame_ready = pyqtSignal(object, object)  # frame, vehicles
    status = pyqtSignal(bool, str)            # counts are valid, message
    failed = pyqtSignal(str)

    def __init__(self, settings, manager, db, display):
        super().__init__()
        self._args = (settings, manager, db, display)
        self._pause = 1.0 / max(settings.process_fps, 0.1)
        self._running = True
        self.engine = None

    def run(self):
        try:
            # Loading the models takes seconds, so it happens here and not in the GUI.
            self.engine = engine = self._create_engine()
        except Exception as e:
            self.failed.emit(f"Could not start: {e}")
            return
        try:
            while self._running:
                started = time.monotonic()
                frame = engine.step()
                if frame is not None:
                    self.frame_ready.emit(frame, list(engine.vehicles))
                self.status.emit(engine.counts_valid, engine.problem or "")
                left = self._pause - (time.monotonic() - started)
                time.sleep(max(left, 0.005))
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
