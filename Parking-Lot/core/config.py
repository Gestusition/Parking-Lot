"""Application settings, stored as JSON next to the program."""
import json
import os
from dataclasses import asdict, dataclass, fields


@dataclass
class Settings:
    source: str = "0"              # camera index, file path or RTSP/HTTP URL
    gate_source: str = ""          # optional camera at the entrance, for plates only
    device: str = "auto"           # auto, cpu, 0, cuda:0 ...
    model_path: str = "yolov8n.pt"
    image_size: int = 960
    confidence: float = 0.25
    process_fps: float = 5.0
    min_overlap: float = 0.25      # how much of a spot a vehicle must cover
    enter_seconds: float = 4.0     # seen this long -> occupied
    leave_seconds: float = 4.0     # missing this long -> free
    plates_enabled: bool = True
    plate_retention_days: int = 30
    reference_fallback: bool = False  # compare with an "empty" picture (toy setups)
    display_host: str = "127.0.0.1"   # 0.0.0.0 to let other devices open the sign
    display_port: int = 8090

    @staticmethod
    def parse_source(text):
        text = str(text).strip()
        return int(text) if text.isdigit() else text

    @classmethod
    def load(cls, path):
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        # A hand-edited file may say 4 instead of 4.0, or 0 instead of "0".
        return cls(**{f.name: type(f.default)(data[f.name])
                      for f in fields(cls) if f.name in data})

    def save(self, path):
        write_json(path, asdict(self))


def write_json(path, data):
    """Write through a temporary file so that a crash cannot leave half a file."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
