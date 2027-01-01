<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/name-dark.svg">
    <img src="docs/name-light.svg" alt="NullSpace" width="260">
  </picture>
</h1>

Finds free parking spots with an ordinary camera, shows the number on a sign at
the entrance, and can read number plates. No sensors in the ground or ceiling.

The name: the null space is a term of linear algebra, and a free parking space is exactly that.

![The live view: free spaces are green, and a click on a car shows its plate and how long it is there](docs/live.webp)

| | |
|---|---|
| ![All cameras at once](docs/cameras.webp) **All cameras** with the free spaces of each | ![List of the cars inside](docs/vehicles.webp) **Vehicles** with picture, plate and stay |
| ![Plan from above](docs/plan.webp) **Plan** that makes itself from the spaces you draw | ![Reports](docs/reports.webp) **Reports** by day, week and month, also as CSV |
| ![Alerts](docs/alerts.webp) **Alerts** for unsure plates, long stays and dead cameras | ![Drawing a row](docs/edit.webp) **Drawing**: four corners make a whole row |
| ![Search in the dark theme](docs/search.webp) **Search** a plate from anywhere with Ctrl+K | Light and dark theme. A desktop program: no browser, no account, nothing leaves your computer. |

<sub>The pictures show the real program with stock photos. The cars in them were marked by hand,
and the plates, Turkish and foreign, are invented: they come from series or use letters that
were not in use when the pictures were made.</sub>

## Setup (Windows)

Install Python 3.12 or 3.13, open the `nullspace` folder inside this one, and
start `run.bat`. The first time it runs `setup.bat`, which finds out whether there
is an NVIDIA graphics card and installs the exact package versions that are tested
together. The models download on first use.

- Something does not start after an update? Run `setup.bat` again. It builds the
  environment from scratch and keeps your spots and settings.
- `setup.bat cpu` or `setup.bat gpu` chooses by hand. The graphics card needs
  driver 580 or newer; CUDA does not have to be installed.
- While it runs, Settings says where the models run, for example
  `Now: vehicles on gpu, plates on gpu`. To be sure that the graphics card is used,
  choose GPU there. The program then stops with a message instead of changing to the
  slower CPU.
- The project was called Parking-Lot before. After an update from that time, start
  `run.bat` in the new folder: it installs once more, and the program brings your spots,
  settings and history along. The old folder can be deleted afterwards.
- Your spots and settings are in `parking_spots.json` and `settings.json`. The version
  before the last save is kept as `.bak` and is used when a file is damaged.

On Linux: `python -m venv venv`, then `venv/bin/pip install -r requirements.txt`
(or `requirements-gpu.txt`) and `venv/bin/python main.py`.

Without a graphics card, set "Look closer" in Settings to 1 or use few cameras: one picture
took about 3 seconds on a 2-core test computer with the setting at 2, and 0.6 at 1.

## Use

1. The first time, the program asks for your cameras: a camera number, a video file or
   an RTSP URL. After that it starts them by itself.
2. Open a camera and choose **Edit spaces**, then **Draw row**: click the 4 corners of a
   whole row, in any order, and set how many spaces it has and the first number. Mark the
   place of the cars' bodies and not only the lines on the ground. Spaces that stand alone
   are drawn with **Single space**. Nothing changes before you save.
   - Does a pillar or another car hide a space? Draw it on a second camera too and choose
     it under "The same as on another camera". It is taken when either camera sees a
     vehicle in it.
3. Open **Guidance sign** (`http://localhost:8090/`) on the screen at the entrance. To
   open it from another device, set `display_host` to `0.0.0.0` in `settings.json`. The
   page has no login; it shows counts only.

| Key | |
|---|---|
| Ctrl+K | find a plate |
| Ctrl+1 to Ctrl+5 | Live, Vehicles, Plan, Reports, Alerts |
| 1, 2, 3 and Enter | choose and confirm a plate in Alerts |
| Ctrl+Z, Ctrl+Y, Del, Ctrl+S | while drawing |

`python main.py --headless` runs without a window.

**Toy cars on a table:** The detector may not know them. Turn on "Compare with the
empty picture" in Settings, empty the table and press **Save empty picture**.
This mode reacts to any object, so do not use it in a real car park.

## Plates

Plates are read from the vehicles in the picture, and optionally by a second
camera at the entrance, which works far better. A plate should be
at least 100 pixels wide, better 140: smaller ones are often misread, and a misread
plate can look perfectly normal. One is stored after several readings agree.
When the readings do not agree well, or the plate does not look like a Turkish one,
it waits under **Alerts** until a person has looked. Readings can still be wrong, so do
not charge anyone by plate alone.

Plates and the pictures of cars are personal data (KVKK). Both are deleted after 30 days
by default, while the program runs and every time it starts. Those of a car that is still
parked stay until the car leaves. Turn both off in Settings when you only need free spots.
A CSV file that you export is yours to delete.

## Accuracy

**99.1 %** right on 250 photos of a real car park (CNR-EXT, 8807 spots, by day):

| Weather | Right | Taken shown as free | Free shown as taken |
|---|---|---|---|
| Sunny | 98.6 % | 2.2 % | 0.2 % |
| Overcast | 99.2 % | 1.4 % | 0.2 % |
| Rainy | 99.7 % | 0.3 % | 0.2 % |
| All | 99.1 % | 1.5 % | 0.2 % |

Every photo was judged alone. The settings were chosen on other cameras of the same
car park. Night and indoor car parks are not part of this data. To repeat it, see
`tools/benchmark_cnrpark.py`.

This counts single spots. A photo shows many, so a completely full car park can still
show a free spot now and then. Plate reading has not been measured on real plates.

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
| `core/database.py` | SQLite: `sessions`, `gate_events`, `alerts` |
| `core/photos.py` | pictures of the cars |
| `core/rows.py`, `core/plan.py` | rows of spaces, and the plan from above |
| `core/alerts.py`, `core/reports.py` | what needs a person, and the numbers for the charts |
| `core/display.py` | sign at the entrance |
| `gui/backend.py`, `gui/editor.py` | everything the window can ask for or do |
| `gui/worker.py`, `gui/items.py` | cameras in the background, and the pictures on the screen |
| `gui/qml` | the window itself (Qt Quick) |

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

- A spot that no camera can see stays unknown. It is not counted as free. The same is
  true when the camera that saw the car fails, and the other one of that spot sees nothing.
- A camera that looks straight down misses many cars: on one such photo the program found
  14 of 21. Place cameras on a pole or a wall and let them look at an angle.
- In the dark, cars are missed and shown as free. Light the car park at night.
- A parked vehicle that hides most of the spot behind it blocks that spot too.
  Place cameras high up, or use a second one.

## Licence

NullSpace is **not open source**. The code is public to read, under the
[PolyForm Strict License 1.0.0](LICENSE). In short, and the full text is what counts:

- You may run it for noncommercial purposes: privately, to learn, at a school, in a charity.
- You may not use it commercially, pass it on, change it or build something new from it.

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) allows the changes
that a pull request needs, and says what you agree to with it.

For anything else, a commercial licence included, ask the author first:
[kiracpolatkan.com](https://kiracpolatkan.com). Versions up to January 1, 2027 were
published under the MIT licence, and copies of those keep it.

It uses YOLOX (Apache-2.0), ONNX Runtime, fast-alpr and its models (MIT), OpenCV
(Apache-2.0), NumPy (BSD) and PySide6/Qt (LGPL-3.0). `setup.bat` downloads them, and
they keep their own licences. The window uses the typeface Geist (OFL-1.1) and icons
from Lucide (ISC). The photos in the pictures above are from Unsplash and Pexels.
