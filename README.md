# Parking-Lot

Finds free parking spots with an ordinary camera, shows the number on a sign at
the entrance, and can read number plates. No sensors in the ground or ceiling.

## Setup (Windows, NVIDIA GPU)

```bat
cd Parking-Lot
python -m venv venv
venv\Scripts\activate
```

Install the CUDA build of PyTorch with the command that
<https://pytorch.org/get-started/locally/> gives for your system, then:

```bat
pip install -r requirements.txt
python -c "import torch; print(torch.cuda.is_available())"
run.bat
```

The second command must print `True`, otherwise the program runs on the CPU.
Plate models download on first use.

## Use

1. **Settings**: enter the camera number, a video file or an RTSP URL.
2. **Start**, then **Add spot**: click the 4 corners of every spot, in any order.
   Spots are saved at once.
3. Open `http://localhost:8090/` on the screen at the entrance. To open it from
   another device, set `display_host` to `0.0.0.0` in `settings.json` (written
   when you first save the settings). The page has no login; it shows counts only.

`python main.py --headless` runs without a window.

**Toy cars on a table:** YOLO may not know them. Turn on "Also compare with the
empty picture" in Settings, empty the table and press **Save empty picture**.
This mode reacts to any object, so do not use it in a real car park.

## Plates

Plates are read from the vehicles in the picture, and optionally by a second
camera at the entrance (`Gate camera`), which works far better. A plate should be
at least 60 pixels wide, better 120. One is stored after several readings agree.
A `?` means that it does not look like a normal Turkish plate. Readings can still
be wrong, so do not charge anyone by plate alone.

Plates are personal data (KVKK). They are deleted after 30 days by default; turn
plate reading off when you only need free spots.

## How it works

| File | Job |
|---|---|
| `core/camera.py` | newest frame, reconnects |
| `core/detector.py` | YOLO and ByteTrack |
| `core/parking_manager.py` | which spot is taken |
| `core/plates.py` | plate reading, Turkish format, voting |
| `core/engine.py` | connects the parts |
| `core/database.py` | SQLite: `sessions`, `gate_events` |
| `core/display.py` | sign at the entrance |

## Tests

```bat
pip install -r requirements-test.txt
pytest                  :: fast tests
playwright install chromium
pytest tests/e2e -m e2e :: the entrance sign in a real browser
pytest tests/test_models.py -m models   :: the real models, needs requirements.txt
```

CI runs all three on every pull request. Pushing a tag such as `v0.0.2` tests,
packages and publishes a release.

## Limits

- One camera for spots. A vehicle counts for one spot, also when it blocks two.
- Spots hidden behind pillars or other vehicles cannot be seen.
- Accuracy in a real car park has not been measured yet.
- Ultralytics YOLO is AGPL-3.0. A closed commercial product needs their paid
  licence or another detector.
