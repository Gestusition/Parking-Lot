"""Application settings, stored as JSON next to the program."""
import json
import os
import re
from dataclasses import asdict, dataclass, field, fields, MISSING


@dataclass
class Settings:
    # name -> camera index, file path or RTSP/HTTP URL
    cameras: dict = field(default_factory=lambda: {"1": "0"})
    gate_source: str = ""          # optional camera at the entrance, for plates only
    device: str = "auto"           # auto, cpu or gpu
    tiles: int = 2                 # 2 = also look at 2x2 enlarged parts of the picture
    confidence: float = 0.10       # this and min_overlap: see tools/benchmark_cnrpark.py
    process_fps: float = 5.0
    min_overlap: float = 0.35      # how much of a spot a vehicle must cover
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
        if "source" in data and "cameras" not in data:  # file from a one-camera version
            data["cameras"] = {"1": data["source"]}
        values = {}
        for f in fields(cls):
            if f.name in data:
                # A hand-edited file may say 4 instead of 4.0, or 0 instead of "0".
                kind = type(f.default_factory() if f.default is MISSING else f.default)
                values[f.name] = kind(data[f.name])
        return cls(**values)

    @staticmethod
    def parse_cameras(text):
        """Read one camera per line: `name = source`, or only the source."""
        cameras = {}
        for line in filter(None, map(str.strip, text.splitlines())):
            named = re.fullmatch(r"([\w -]+?)\s*=\s*(.+)", line)
            name, source = named.groups() if named else (str(len(cameras) + 1), line)
            if name in cameras:
                raise ValueError(f"Two cameras are called '{name}'.")
            cameras[name] = source
        if not cameras:
            raise ValueError("Enter at least one camera.")
        return cameras

    @staticmethod
    def format_cameras(cameras):
        return "\n".join(f"{name} = {source}" for name, source in cameras.items())

    def save(self, path):
        write_json(path, asdict(self))


def write_json(path, data):
    """Write through a temporary file so that a crash cannot leave half a file."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
