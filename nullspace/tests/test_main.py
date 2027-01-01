"""Starts the program itself."""
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
RUN = """
import sys
import main
import core.engine

class Engine:
    device, problem, counts_valid = "test", None, False
    def __init__(self, *args): pass
    def step(self): raise KeyboardInterrupt
    def close(self): print("closed")

core.engine.Engine = Engine
sys.argv = ["main.py", "--headless"]
sys.exit(main.main())
"""


def test_program_starts_with_damaged_files_and_a_taken_port(tmp_path):
    for name in ("core", "gui", "main.py"):
        copy = shutil.copytree if (ROOT / name).is_dir() else shutil.copy
        copy(ROOT / name, tmp_path / name)
    (tmp_path / "parking_spots.json").write_text("{")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        (tmp_path / "settings.json").write_text(f'{{"display_port": {s.getsockname()[1]}}}')
        done = subprocess.run([sys.executable, "-c", RUN], cwd=tmp_path, capture_output=True,
                              text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "parking_spots.json is damaged" in done.stdout
    assert "sign does not work" in done.stdout and "closed" in done.stdout


def test_no_data_of_a_user_is_part_of_the_program():
    """An update would overwrite it."""
    done = subprocess.run(["git", "ls-files", "*.json", "*.db"], cwd=ROOT, capture_output=True, text=True)
    assert done.stdout == ""


def test_data_comes_along_from_the_folder_with_the_old_name(tmp_path):
    from main import bring_old_data

    old, new = tmp_path / "Parking-Lot", tmp_path / "nullspace"
    for folder in (old / "photos", old / "venv", new):
        folder.mkdir(parents=True)
    for name in ("settings.json", "parking.db", "parking.db-wal", "photos/a.jpg", "venv/x"):
        (old / name).write_text("old")
    (old / "main.py").write_text("")
    assert bring_old_data(str(old), str(new)) == []          # the old program is still there
    (old / "main.py").unlink()
    assert len(bring_old_data(str(old), str(new))) == 4
    assert (new / "photos" / "a.jpg").read_text() == "old" and (old / "venv" / "x").exists()
    (old / "settings.json").write_text("older")
    assert bring_old_data(str(old), str(new)) == []          # never over newer data
    assert (new / "settings.json").read_text() == "old"
    assert bring_old_data(str(tmp_path / "missing"), str(new)) == []
