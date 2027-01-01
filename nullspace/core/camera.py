"""Camera reader that keeps only the newest frame and reconnects by itself."""
import os
import socket
import threading
import time
from urllib.parse import urlsplit

import cv2

PORTS = {"rtsp": 554, "rtsps": 322, "http": 80, "https": 443, "rtmp": 1935}


def reachable(url, timeout=3.0):
    """False when nothing answers at the address of the camera.

    OpenCV opens one stream after the other, and waits 5 seconds for a dead one.
    This check runs for all cameras at once, so that dead ones do not hold up the rest.
    """
    parts = urlsplit(url)
    if parts.scheme not in PORTS or not parts.hostname:
        return True
    address = (parts.hostname, parts.port or PORTS[parts.scheme])
    try:
        with socket.create_connection(address, timeout) as s:
            if parts.scheme != "rtsp":
                return True
            # A camera that hangs still accepts connections. Every RTSP server answers this.
            host = f"[{address[0]}]" if ":" in address[0] else address[0]
            s.sendall(f"OPTIONS rtsp://{host}:{address[1]}/ RTSP/1.0\r\nCSeq: 1\r\n\r\n".encode())
            return bool(s.recv(1))
    except OSError:
        return False


class CameraSource:
    def __init__(self, source, stale_after=5.0, retry_delay=2.0, max_delay=30.0):
        self.source = source
        self.stale_after = stale_after
        self.retry_delay = retry_delay
        self.max_delay = max_delay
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

    def stop(self, wait=True):
        """wait=False only asks the thread to end, to stop many cameras at once."""
        self._stop.set()
        if wait and self._thread:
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
        cap = cv2.VideoCapture(self.source)
        if isinstance(self.source, int):
            # Webcams start at 640 x 480, too little for plates. They take the nearest they can.
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        return cap

    def _run(self):
        delay = self.retry_delay
        while not self._stop.is_set():
            before = self._seq
            try:
                if not isinstance(self.source, str) or reachable(self.source):
                    self._read_stream()
                    if self._seq > before or "://" not in str(self.source):
                        delay = self.retry_delay
                    else:  # answers but sends no picture, and holds up the others each time
                        delay = min(delay * 2, self.max_delay)
            except Exception as e:  # a broken stream must not end this thread
                print(f"Camera error, trying again: {type(e).__name__}", flush=True)
            # A file that ended starts again at once; a camera gets a pause.
            self._stop.wait(0.05 if self.is_file else delay)

    def _read_stream(self):
        cap = self._open()
        try:
            if cap.isOpened():
                self._read_until_failure(cap)
        finally:
            cap.release()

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
