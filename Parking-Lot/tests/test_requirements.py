"""The package files must fit together, also after an update."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
FILES = ["requirements.txt", "requirements-gpu.txt", "requirements-test.txt"]


def read(name):
    lines = [line.split("#")[0].strip() for line in (ROOT / name).read_text().splitlines()]
    return [line for line in lines if line]


def versions(name):
    found = {}
    for line in read(name):
        package, version = re.match(r"([\w.-]+)(?:\[[\w,-]+\])?==([\w.]+)", line).groups()
        found[package.lower()] = version
    return found


@pytest.mark.parametrize("name", FILES)
def test_every_version_is_fixed(name):
    for line in read(name):
        assert re.match(r"[\w.-]+(\[[\w,-]+\])?==[\w.]+( ; .+)?$", line), line


def test_files_agree_on_shared_packages():
    cpu, gpu, test = map(versions, FILES)
    for other in (gpu, test):
        for package in cpu.keys() & other.keys():
            assert cpu[package] == other[package], package
    assert cpu["onnxruntime"] == gpu["onnxruntime-gpu"]


def test_packages_that_overwrite_each_other_are_not_together():
    for name in FILES:
        packages = versions(name)
        assert not {"onnxruntime", "onnxruntime-gpu"} <= packages.keys()
        assert "opencv-python" not in packages  # fast-alpr brings the headless one
