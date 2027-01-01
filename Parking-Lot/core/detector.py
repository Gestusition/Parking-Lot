"""Vehicle detection and tracking with YOLO."""
from dataclasses import dataclass
from typing import Optional

VEHICLE_CLASSES = [2, 3, 5, 7]  # car, motorcycle, bus, truck in COCO


@dataclass(frozen=True)
class Vehicle:
    box: tuple                 # x1, y1, x2, y2 in frame pixels
    confidence: float
    track_id: Optional[int] = None


def choose_device(wanted="auto"):
    """Return the device to use. A GPU asked for by name must exist."""
    import torch

    if wanted == "auto":
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    if wanted != "cpu" and not torch.cuda.is_available():
        raise RuntimeError(
            f"Device '{wanted}' was requested, but PyTorch sees no CUDA GPU. "
            "Install the CUDA build of PyTorch or set the device to auto."
        )
    return f"cuda:{wanted}" if str(wanted).isdigit() else wanted


class CarDetector:
    def __init__(self, model_path="yolov8n.pt", device="auto", image_size=960):
        from ultralytics import YOLO

        self.device = choose_device(device)
        self.image_size = image_size
        self.model = YOLO(model_path)

    def detect(self, frame, conf=0.25):
        """Return the vehicles in the frame, with ids that persist between frames."""
        result = self.model.track(
            frame, persist=True, tracker="bytetrack.yaml", classes=VEHICLE_CLASSES,
            conf=conf, imgsz=self.image_size, device=self.device,
            agnostic_nms=True,  # one vehicle must not appear as both car and truck
            verbose=False,
        )[0]
        boxes = result.boxes
        ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
        return [
            Vehicle(tuple(box), float(score), track)
            for box, score, track in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), ids)
        ]
