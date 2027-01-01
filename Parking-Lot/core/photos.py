"""Small pictures of parked vehicles. They are personal data and go together with the plates."""
import os
import time
import uuid

import cv2

LARGEST = 720      # pixels of the longer side
CLOSE_UP = "-plate"


class Photos:
    def __init__(self, folder="photos"):
        self.folder = folder

    def path(self, name):
        return os.path.join(self.folder, name) if name else ""

    def close_up(self, name):
        """The path of the picture of the plate alone, or an empty text."""
        path = self.path(name.replace(".jpg", f"{CLOSE_UP}.jpg")) if name else ""
        return path if path and os.path.exists(path) else ""

    def save(self, frame, box, margin=0.2, plate=None):
        """Store what is around the box. Returns the name of the file, or None.

        plate is the box of the number plate, which gets a picture of its own.
        """
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.jpg"
        if not self._write(name, cut(frame, box, margin)):
            return None
        if plate:
            self._write(name.replace(".jpg", f"{CLOSE_UP}.jpg"), cut(frame, plate, 0.25))
        return name

    def _write(self, name, image):
        if image.size == 0:
            return False
        scale = LARGEST / max(image.shape[:2])
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        try:
            os.makedirs(self.folder, exist_ok=True)
            ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 82])
            if ok:
                with open(self.path(name), "wb") as f:  # cv2.imwrite fails on a folder like C:\Kıraç
                    f.write(data)
            return ok
        except OSError as e:  # disk full: the cameras go on without pictures
            print(f"A picture could not be stored: {e.strerror}", flush=True)
            return False

    def forget(self, keep, older_than=3600.0):
        """Delete every picture that the history does not know. New ones may not be in it yet."""
        if not os.path.isdir(self.folder):
            return
        keep = {name.rsplit(".", 1)[0] for name in keep}
        limit = time.time() - older_than
        for entry in os.scandir(self.folder):
            stem = entry.name.rsplit(".", 1)[0].removesuffix(CLOSE_UP)
            if stem not in keep and entry.name.endswith(".jpg") and entry.stat().st_mtime < limit:
                try:
                    os.remove(entry.path)
                except OSError:  # open in the window right now: the next round takes it
                    pass


def widen(box, shape=1.4):
    """A box that is not narrower than the pictures in the window, with the same centre."""
    x1, y1, x2, y2 = box
    more = max(0.0, (y2 - y1) * shape - (x2 - x1)) / 2
    return x1 - more, y1, x2 + more, y2


def cut(frame, box, margin):
    """The part of the picture in the box, with some of what is around it."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    dx, dy = (x2 - x1) * margin, (y2 - y1) * margin
    return frame[max(0, int(y1 - dy)):min(h, int(y2 + dy)), max(0, int(x1 - dx)):min(w, int(x2 + dx))]
