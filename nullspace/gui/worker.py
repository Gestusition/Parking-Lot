"""Runs the cameras and models in the background, and sends pictures to the window."""
import time

import cv2
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

WIDEST = 1600  # pixels; more is not visible in the window


class Worker(QThread):
    picture = Signal(str, QImage, object, bool)  # camera, picture, vehicle boxes, is it live
    device = Signal(str)                         # where the models run
    status = Signal(str)                         # problem, or an empty text
    failed = Signal(str)

    def __init__(self, settings, manager, db, display):
        super().__init__()
        self._args = (settings, manager, db, display)
        self._pause = 1.0 / max(settings.process_fps, 0.1)
        self._running = True
        self.engine = None

    def run(self):
        try:
            # Loading the models takes seconds, so it happens here and not in the window.
            self.engine = engine = self._create_engine()
        except Exception as e:
            self.failed.emit(f"Could not start: {e}")
            return
        self.device.emit(engine.device)
        shown = {}
        try:
            while self._running:
                started = time.monotonic()
                new = engine.step()
                for name, (frame, vehicles) in list(engine.pictures.items()):
                    live = name not in engine.down
                    if name in new or shown.get(name) != live:
                        h, w = frame.shape[:2]
                        boxes = [(v.box[0] / w, v.box[1] / h, v.box[2] / w, v.box[3] / h)
                                 for v in vehicles]
                        self.picture.emit(name, to_image(frame), boxes, live)
                        shown[name] = live
                self._show_gate(engine, shown)
                self.status.emit(engine.problem or "")
                time.sleep(max(self._pause - (time.monotonic() - started), 0.005))
        except Exception as e:
            self.failed.emit(f"Stopped: {e}")
        finally:
            engine.close()

    def _show_gate(self, engine, shown):
        from core.engine import ENTRANCE

        if gate := getattr(engine, "gate", None):
            seq, frame = gate.camera.read()
            state = seq, gate.camera.online
            if frame is not None and shown.get("gate") != state:
                self.picture.emit(ENTRANCE, to_image(frame), [], state[1])
                shown["gate"] = state

    def _create_engine(self):
        from core.engine import Engine
        return Engine(*self._args)

    def calibrate(self):
        if self.engine:
            self.engine.calibrate_next = True

    def ask_to_stop(self):
        """The signal `finished` follows when the cameras are closed."""
        self._running = False


def to_image(frame):
    h, w = frame.shape[:2]
    if w > WIDEST:
        frame = cv2.resize(frame, (WIDEST, round(h * WIDEST / w)), interpolation=cv2.INTER_AREA)
        h, w = frame.shape[:2]
    # copy() because QImage does not keep the numpy buffer alive
    return QImage(frame.data, w, h, frame.strides[0], QImage.Format.Format_BGR888).copy()
