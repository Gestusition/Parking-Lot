"""Application settings, stored as JSON next to the program."""
import json
import os
import re
import shutil
import time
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
    photos_enabled: bool = True    # a picture of every parked vehicle, deleted with its plate
    reference_fallback: bool = False  # compare with an "empty" picture (toy setups)
    alert_stay_hours: float = 8.0  # tell me when a vehicle stays longer; 0 = never
    alert_full_percent: int = 95   # tell me when a camera's spaces are this full; 0 = never
    theme: str = "light"           # light, dark or system
    display_host: str = "127.0.0.1"   # 0.0.0.0 to let other devices open the sign
    display_port: int = 8090

    @staticmethod
    def parse_source(text):
        text = str(text).strip()
        return int(text) if text.isdigit() else text

    @classmethod
    def load(cls, path, notices=None):
        """Read the settings. Problems go to the list `notices`, and never stop the program."""
        notices = [] if notices is None else notices
        data = read_json(path, lambda d: isinstance(d, dict), notices)
        if data is None:
            return cls()
        if "source" in data and "cameras" not in data:  # file from a one-camera version
            data["cameras"] = {"1": data["source"]}
        values = {}
        for f in fields(cls):
            if f.name in data:
                # A hand-edited file may say 4 instead of 4.0, or 0 instead of "0".
                kind = type(f.default_factory() if f.default is MISSING else f.default)
                try:
                    values[f.name] = _convert(data[f.name], kind)
                except (TypeError, ValueError):
                    notices.append(f"{path}: '{f.name}' is not valid, using the default.")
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


def _convert(value, kind):
    if kind is bool and not isinstance(value, bool):
        # bool("false") would be True
        value = {"true": True, "false": False, "1": True, "0": False}.get(str(value).lower())
        if value is None:
            raise ValueError
    if kind is dict and not (isinstance(value, dict) and value):
        raise ValueError
    if value is None:
        raise ValueError
    return kind(value)


def read_json(path, valid, notices):
    """Return the content of a file, or None without one.

    A damaged file is kept under another name, and the copy from before the last
    save is used instead.
    """
    for source in (path, f"{path}.bak"):
        if not os.path.exists(source):
            if source == path:
                return None
            continue
        try:
            with open(source, encoding="utf-8") as f:
                data = json.load(f)
            if not valid(data):
                raise ValueError
        except ValueError:  # includes damaged JSON and damaged UTF-8
            if source == path:
                aside = f"{path}.broken-{time.strftime('%Y%m%d-%H%M%S')}"
                os.replace(path, aside)
                notices.append(f"{path} is damaged. It is kept as {aside}.")
            continue
        if source != path:
            shutil.copyfile(source, path)
            notices.append(f"{path} was restored from the copy before the last save.")
        return data
    return None


def write_json(path, data):
    """Write through a temporary file so that a crash cannot leave half a file.

    The previous version stays as a .bak file.
    """
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        shutil.copyfile(path, f"{path}.bak")
    os.replace(tmp, path)
