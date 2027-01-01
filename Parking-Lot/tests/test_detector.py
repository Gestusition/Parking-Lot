"""Choosing the device and downloading the model, with a fake ONNX Runtime."""
import io
import sys
from types import SimpleNamespace

import pytest

from core import detector

CPU, CUDA = "CPUExecutionProvider", "CUDAExecutionProvider"


@pytest.fixture
def runtime(monkeypatch):
    fake = SimpleNamespace(available=[CUDA, CPU], loaded=[])
    fake.get_available_providers = lambda: fake.available
    fake.preload_dlls = lambda: fake.loaded.append(1)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    return fake


def session(*providers):
    return SimpleNamespace(get_providers=lambda: list(providers))


def test_graphics_card_is_used_when_there_is_one(runtime):
    assert detector.choose_providers("auto") == [CUDA, CPU] and runtime.loaded
    assert detector.choose_providers("cpu") == [CPU]
    runtime.available = [CPU]
    assert detector.choose_providers("auto") == [CPU]
    with pytest.raises(ValueError):
        detector.choose_providers("cuda")


def test_device_says_where_every_model_runs():
    assert detector.device_of([session(CUDA, CPU), session(CUDA, CPU)], "gpu") == "gpu"
    assert detector.device_of([session(CUDA, CPU), session(CPU)], "auto") == "cpu"
    with pytest.raises(RuntimeError, match="No usable NVIDIA GPU"):
        detector.device_of([session(CUDA, CPU), session(CPU)], "gpu")


def test_damaged_download_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(detector.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"half"))
    with pytest.raises(RuntimeError, match="damaged"):
        detector.model_file(str(tmp_path))
    assert list(tmp_path.iterdir()) == []
