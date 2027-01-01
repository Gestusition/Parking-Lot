"""Camera reader that keeps only the newest frame and reconnects by itself."""
import os
import threading
import time

import cv2


class CameraSource:
    def __init__(self, source, stale_after=5.0, retry_delay=2.0):
        self.source = source
        self.stale_after = stale_after
        self.retry_delay = retry_delay
        self.is_file = isinstance(source, str) and os.path.isfile(source)
        self._lock = threading.Lock()
        self._frame = None
        self._seq = 0
        self._last_time = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="camera")
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def read(self):
        """Return (sequence number, frame). The frame is None before the first one."""
        with self._lock:
            return self._seq, self._frame

    @property
    def online(self):
        with self._lock:
            last = self._last_time
        return last is not None and time.monotonic() - last < self.stale_after

    def _open(self):
        if isinstance(self.source, str) and "://" in self.source:
            return cv2.VideoCapture(
                self.source, cv2.CAP_FFMPEG,
                [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000],
            )
        return cv2.VideoCapture(self.source)

    def _run(self):
        while not self._stop.is_set():
            cap = self._open()
            if cap.isOpened():
                self._read_until_failure(cap)
            cap.release()
            # A file that ended starts again at once; a camera gets a pause.
            self._stop.wait(0.05 if self.is_file else self.retry_delay)

    def _read_until_failure(self, cap):
        fps = cap.get(cv2.CAP_PROP_FPS) if self.is_file else 0
        frame_time = 1.0 / fps if 1 <= fps <= 240 else (1 / 25 if self.is_file else 0)
        while not self._stop.is_set():
            started = time.monotonic()
            ok, frame = cap.read()
            if not ok or frame is None:
                return
            with self._lock:
                self._frame = frame
                self._seq += 1
                self._last_time = time.monotonic()
            if frame_time:
                self._stop.wait(max(0.0, frame_time - (time.monotonic() - started)))
