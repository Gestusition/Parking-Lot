# Parking-Lot

Finds free parking spots with an ordinary camera, shows the number on a sign at
the entrance, and can read number plates. No sensors in the ground or ceiling.

## Setup (Windows)

Install Python 3.12 or 3.13, open the `Parking-Lot` folder inside this one, and
start `run.bat`. The first time it runs `setup.bat`, which finds out whether there
is an NVIDIA graphics card and installs the exact package versions that are tested
together. The models download on first use.

- Something does not start after an update? Run `setup.bat` again. It builds the
  environment from scratch and keeps your spots and settings.
- `setup.bat cpu` or `setup.bat gpu` chooses by hand. The graphics card needs
  driver 580 or newer; CUDA does not have to be installed.
- To be sure that the graphics card is used, set the device to `gpu` in Settings.
  The program then stops with a message instead of changing to the slower CPU.

On Linux: `python -m venv venv`, then `venv/bin/pip install -r requirements.txt`
(or `requirements-gpu.txt`) and `venv/bin/python main.py`.

Without a graphics card, set "Enlarge parts" to 1 or use few cameras: one picture
took about 3 seconds on a 2-core test computer with the setting at 2, and 0.6 at 1.

## Use

1. **Settings**: enter one camera per line, as `name = source`. A source is a
   camera number, a video file or an RTSP URL.
2. **Start**, choose the camera, then **Add spot**: click 4 corners where a parked
   car appears in the picture, in any order. Mark the place of the car's body and
   not only the lines on the ground. Spots are saved at once.
   - Does a pillar or another car hide a spot? Show it to a second camera: choose
     that camera, then `same spot as ...` next to "Draw". The spot is taken when
     either camera sees a vehicle in it.
3. Open `http://localhost:8090/` on the screen at the entrance. To open it from
   another device, set `display_host` to `0.0.0.0` in `settings.json` (written
   when you first save the settings). The page has no login; it shows counts only.

`python main.py --headless` runs without a window.

**Toy cars on a table:** The detector may not know them. Turn on "Also compare with the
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

## Accuracy

**99.0 %** right on 250 photos of a real car park (CNR-EXT, 8626 spots, by day):

| Weather | Right | Taken shown as free | Free shown as taken |
|---|---|---|---|
| Sunny | 98.9 % | 1.5 % | 0.4 % |
| Overcast | 98.5 % | 2.7 % | 0.1 % |
| Rainy | 99.6 % | 0.4 % | 0.3 % |
| All | 99.0 % | 1.7 % | 0.3 % |

Every photo was judged alone. The settings were chosen on other cameras of the same
car park. Night and indoor car parks are not part of this data. To repeat it, see
`tools/benchmark_cnrpark.py`.

Plates: of 300 drawn plates, 93 % were read right, 2 % wrong and 5 % not at all.
Real plates have not been measured.

Your car park and camera angles are different. Measure them with your own video:

```bat
python measure.py VIDEO.mp4 --camera 1 --count 50
```

It shows 50 pictures, you click the spots that are taken, and it reports how often
the program was right.

## How it works

| File | Job |
|---|---|
| `core/camera.py` | newest frame, reconnects |
| `core/detector.py` | finds vehicles (YOLOX) |
| `core/tracker.py` | follows a vehicle from frame to frame |
| `core/parking_manager.py` | which spot is taken |
| `core/plates.py` | plate reading, Turkish format, voting |
| `core/engine.py` | connects the parts, for all cameras |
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

- A spot that no camera can see stays unknown. It is not counted as free.
- A parked vehicle that hides most of the spot behind it blocks that spot too.
  Place cameras high up, or use a second one.

## Licences

This program is under the MIT licence. It uses YOLOX (Apache-2.0), ONNX Runtime,
fast-alpr and its models (MIT), OpenCV (Apache-2.0), NumPy (BSD) and PySide6/Qt
(LGPL-3.0). A closed commercial product is possible with these, but it has to
follow the terms of each, above all the LGPL for Qt. This is not legal advice.
