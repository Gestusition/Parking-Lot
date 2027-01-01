"""Vehicle detection with YOLOX (Apache-2.0) on ONNX Runtime (MIT)."""
import hashlib
import os
import shutil
import urllib.request
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

VEHICLE_CLASSES = [2, 3, 5, 7]  # car, motorcycle, bus, truck in COCO
MODEL_URL = ("https://github.com/Megvii-BaseDetection/YOLOX/releases/download/"
             "0.1.1rc0/yolox_s.onnx")
MODEL_SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
SIZE = 640  # input size of the model


@dataclass(frozen=True)
class Vehicle:
    box: tuple                 # x1, y1, x2, y2 in frame pixels
    confidence: float
    track_id: Optional[int] = None


def model_file(folder="models"):
    """Return the path of the model. Downloads it on first use and checks it."""
    path = os.path.join(folder, "yolox_s.onnx")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        print("Downloading the vehicle model (36 MB)...", flush=True)
        part = path + ".part"
        with urllib.request.urlopen(MODEL_URL, timeout=30) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f)
        with open(part, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if digest != MODEL_SHA256:
            os.remove(part)
            raise RuntimeError("The downloaded vehicle model is damaged. Try again.")
        os.replace(part, path)
    return path


def choose_providers(device="auto"):
    """Return where ONNX Runtime should run a model. device is auto, cpu or gpu."""
    import onnxruntime as ort

    if device not in ("auto", "cpu", "gpu"):
        raise ValueError(f"Unknown device '{device}'. Use auto, cpu or gpu.")
    providers = ["CPUExecutionProvider"]
    if device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
        ort.preload_dlls()  # finds the CUDA files that pip installed
        providers.insert(0, "CUDAExecutionProvider")
    return providers


def device_of(sessions, device="auto"):
    """Return gpu or cpu: where these models really run. gpu that does not work is an error.

    ONNX Runtime falls back to the CPU quietly when CUDA does not load.
    """
    gpu = all(s.get_providers()[0] == "CUDAExecutionProvider" for s in sessions)
    if device == "gpu" and not gpu:
        raise RuntimeError("No usable NVIDIA GPU. Install requirements-gpu.txt in a fresh "
                           "environment, or set the device to auto.")
    return "gpu" if gpu else "cpu"


def open_session(path, device="auto"):
    import onnxruntime as ort

    return ort.InferenceSession(path, providers=choose_providers(device))


class CarDetector:
    """Looks at the whole picture, and with tiles=2 also at 2x2 enlarged parts of it.

    The parts make small, distant cars large enough to be recognised.
    """

    def __init__(self, device="auto", tiles=2, path=None):
        self.tiles = tiles
        self._session = open_session(path or model_file(), device)
        self.device = device_of([self._session], device)
        cells, strides = [], []
        for stride in (8, 16, 32):
            n = SIZE // stride
            y, x = np.mgrid[:n, :n]
            cells.append(np.stack([x, y], axis=2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), stride))
        self._cells, self._strides = np.concatenate(cells), np.concatenate(strides)

    def detect(self, frame, conf=0.10):
        """Return the vehicles in the frame, without track ids."""
        found = [self._run(frame, conf)]
        h, w = frame.shape[:2]
        for x1, y1, x2, y2 in _parts(w, h, self.tiles):
            part = self._run(frame[y1:y2, x1:x2], conf)
            # A box cut by an inner edge belongs to a vehicle that another part shows whole.
            edge = 6
            whole = ((part[:, 0] > edge) | (x1 == 0)) & ((part[:, 1] > edge) | (y1 == 0))
            whole &= (part[:, 2] < x2 - x1 - edge) | (x2 == w)
            whole &= (part[:, 3] < y2 - y1 - edge) | (y2 == h)
            found.append(part[whole] + (x1, y1, x1, y1, 0))
        boxes = np.concatenate(found)
        if not len(boxes):
            return []
        sizes = boxes[:, 2:4] - boxes[:, :2]
        keep = cv2.dnn.NMSBoxes(np.hstack([boxes[:, :2], sizes]).tolist(),
                                boxes[:, 4].tolist(), conf, 0.5)
        return [Vehicle(tuple(map(float, boxes[i, :4])), float(boxes[i, 4]))
                for i in np.asarray(keep).reshape(-1)]

    def _run(self, image, conf):
        """Return rows of x1, y1, x2, y2, confidence."""
        h, w = image.shape[:2]
        scale = min(SIZE / h, SIZE / w)
        small = cv2.resize(image, (max(1, round(w * scale)), max(1, round(h * scale))))
        padded = np.full((SIZE, SIZE, 3), 114, np.uint8)
        padded[:small.shape[0], :small.shape[1]] = small
        data = padded.transpose(2, 0, 1)[None].astype(np.float32)
        out = self._session.run(None, {self._session.get_inputs()[0].name: data})[0][0]
        score = out[:, 4] * out[:, 5:][:, VEHICLE_CLASSES].max(axis=1)
        good = score > conf
        centre = (out[good, :2] + self._cells[good]) * self._strides[good]
        half = np.exp(out[good, 2:4]) * self._strides[good] / 2
        return np.hstack([(centre - half) / scale, (centre + half) / scale, score[good, None]])


def _parts(w, h, tiles, overlap=0.2):
    if tiles < 2:
        return []
    pw, ph = (int(side / (tiles - (tiles - 1) * overlap)) for side in (w, h))
    xs = [round(i * (w - pw) / (tiles - 1)) for i in range(tiles)]
    ys = [round(i * (h - ph) / (tiles - 1)) for i in range(tiles)]
    return [(x, y, x + pw, y + ph) for y in ys for x in xs]
