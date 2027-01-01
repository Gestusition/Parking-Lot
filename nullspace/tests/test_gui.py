"""The window, used with a real mouse and keyboard. No cameras and no models."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

import numpy as np  # noqa: E402
import shiboken6  # noqa: E402
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402,F401
from PySide6.QtTest import QTest  # noqa: E402

import core.engine  # noqa: E402
from core.config import Settings  # noqa: E402
from core.database import DatabaseManager  # noqa: E402
from core.detector import Vehicle  # noqa: E402
from core.display import DisplayState  # noqa: E402
from core.parking_manager import ParkingManager, View  # noqa: E402

SIZE = (800, 500)
ROW = {"kind": "row", "name": "A", "quad": [(.1, .1), (.9, .1), (.9, .4), (.1, .4)], "count": 4,
       "first": 10, "step": 1, "spots": []}
CAR = Vehicle((.1 * 800, .1 * 500, .3 * 800, .4 * 500), .9, 1)


class FakeEngine:
    device = "vehicles on cpu"
    gate = None

    def __init__(self, settings, manager, db, display):
        self.manager, self.problem, self.down, self.closed = manager, None, [], False
        self.calibrate_next = False
        frame = np.full((SIZE[1], SIZE[0], 3), 200, np.uint8)
        self.pictures = {name: (frame, [CAR]) for name in settings.cameras}

    def step(self):
        up = [n for n in self.pictures if n not in self.down]
        self.manager.update({n: View([CAR], SIZE) for n in up}, 5, online=up)
        return set(up)

    def close(self):
        time.sleep(0.3)
        self.closed = True


class Ui:
    """A window with what is around it."""

    def __init__(self, app, folder, settings, saved=True):
        from gui.app import open_window
        from gui.backend import Backend

        self.app, self.folder = app, folder
        self.db = DatabaseManager(str(folder / "p.db"))
        self.manager = ParkingManager(self.db, str(folder / "s.json"), str(folder / "r.npz"))
        self.path = str(folder / "settings.json")
        if saved:
            settings.save(self.path)
        self.backend = Backend(settings, self.path, self.manager, self.db, DisplayState(),
                               ["a notice"], "http://localhost:8090/")
        self.warnings = []
        self.engine, self.window = open_window(self.backend)
        self.engine.warnings.connect(lambda found: self.warnings.extend(w.toString() for w in found))
        self.window.show()

    def until(self, check, seconds=5):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        return check()

    def start(self, camera="1"):
        self.backend.start()
        assert self.until(lambda: self.backend.totals["known"] or not self.manager.get_stats().total)
        assert self.until(lambda: camera in self.backend.frames.images)

    def page(self, name):
        self.window.setProperty("page", name)
        self.settle()
        return self.window.property("shown")

    def settle(self):
        for _ in range(6):
            self.app.processEvents()
            time.sleep(0.005)
        self.window.grabWindow()

    def items(self, **wanted):
        """Visible items whose properties have these values."""
        def walk(item):
            if item.isVisible():
                if all(item.property(k) == v for k, v in wanted.items()):
                    found.append(item)
                for child in item.childItems():
                    walk(child)
        found = []
        walk(self.window.contentItem())
        return found

    def at(self, item, x=0.5, y=0.5):
        return item.mapToScene(QPointF(item.width() * x, item.height() * y)).toPoint()

    def click(self, where, x=0.5, y=0.5):
        """where is an item, a place, or the text of a button."""
        if isinstance(where, str):
            where = self.items(text=where)[-1]
        if not isinstance(where, QPoint):
            where = self.at(where, x, y)
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, where)
        self.settle()

    def key(self, key, modifier=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(self.window, key, modifier)
        self.settle()

    def type(self, text):
        for letter in text:
            QTest.keyClick(self.window, letter)
        self.settle()

    def picture(self):
        """The large picture of the page."""
        views = [v for v in self.window.findChildren(QObject) if type(v).__name__ == "CameraView"]
        return max((v for v in views if v.isVisible()), key=lambda v: v.width())

    def close(self):
        self.window.hide()
        self.backend.close()
        shiboken6.delete(self.engine)
        self.db.close()


@pytest.fixture(scope="module")
def app():
    from gui.app import prepare
    return prepare()


@pytest.fixture
def make(app, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(core.engine, "Engine", FakeEngine)
    opened = []

    def build(**settings):
        saved = settings.pop("saved", True)
        ui = Ui(app, tmp_path, Settings(**{"cameras": {"1": "0", "2": "1"}, **settings}), saved)
        opened.append(ui)
        return ui
    yield build
    for ui in opened:
        ui.close()
        assert ui.warnings == []     # every mistake in the QML files ends up here


@pytest.fixture
def ui(make):
    ui = make()
    ui.manager.apply_layout("1", [ROW])
    return ui


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1440, 900), (1080, 680)])
def test_every_page_opens(make, theme, size):
    ui = make(theme=theme)
    ui.window.resize(*size)
    for running in (False, True):    # also without any spot, picture or visit
        for page in ("live", "vehicles", "plan", "reports", "alerts", "settings"):
            assert ui.page(page) is not None, page
        for camera in ("1", ""):
            ui.window.setProperty("camera", camera)
            ui.page("live")
        ui.backend.editor.open("1")
        ui.page("edit")
        if not running:
            ui.manager.apply_layout("1", [ROW])
            ui.start()
    assert (ui.window.grabWindow().pixelColor(2, 2).lightness() < 60) == (theme == "dark")


def test_drawing_stays_in_the_thread_of_the_window(app):
    """Another thread would wait for Python while Python waits for it. That froze the window."""
    assert os.environ["QSG_RENDER_LOOP"] == "basic"


def test_first_start_asks_for_a_camera_and_opens_none(make):
    ui = make(saved=False)
    assert ui.window.property("page") == "settings" and not ui.backend.running
    ui.click("Save and start")
    assert os.path.exists(ui.path) and ui.backend.running
    assert ui.window.property("page") == "live"


def test_numbers_picture_and_device_are_shown(ui):
    ui.window.setProperty("camera", "1")
    assert ui.items(text="-")        # nothing is known yet, which is not the same as 0
    ui.start()
    ui.settle()
    assert ui.backend.totals["free"] == 3 and ui.items(text="3 free")
    assert "vehicles on cpu" in ui.backend.device
    image = ui.window.grabWindow()
    assert image.pixelColor(ui.at(ui.picture(), 0.5, 0.9)).red() == 200


def test_old_picture_turns_dark_and_its_spots_are_not_free(ui):
    ui.window.setProperty("camera", "1")
    ui.start()
    ui.backend._worker.engine.down = ["1", "2"]
    assert ui.until(lambda: not ui.picture().property("live"))
    assert ui.until(lambda: not ui.backend.totals["known"])
    ui.settle()
    assert ui.window.grabWindow().pixelColor(ui.at(ui.picture(), 0.5, 0.9)).red() < 100
    assert ui.items(text="Offline") and ui.items(text="-")


def test_stop_does_not_freeze_the_window(ui):
    ui.start()
    engine, started = ui.backend._worker.engine, time.monotonic()
    ui.backend.pause()
    assert time.monotonic() - started < 0.2 and ui.backend.busy
    assert ui.until(lambda: not ui.backend.busy) and engine.closed and not ui.backend.running


def test_a_model_that_does_not_load_is_told(ui, monkeypatch):
    def broken(*args):
        raise RuntimeError("No usable NVIDIA GPU")
    monkeypatch.setattr(core.engine, "Engine", broken)
    ui.backend.start()
    assert ui.until(lambda: "NVIDIA" in ui.backend.status) and not ui.backend.running
    ui.settle()
    assert ui.items(text="a notice\nCould not start: No usable NVIDIA GPU")


def test_click_on_a_spot_opens_its_card(ui):
    ui.window.setProperty("camera", "1")
    ui.start()
    ui.settle()
    ui.click(ui.picture(), 0.4, 0.25)
    assert ui.items(text="Space 11") and ui.items(text="Free")
    ui.key(Qt.Key.Key_Escape)
    assert not ui.items(text="Space 11")


# --- drawing ---------------------------------------------------------------

def draw(ui, corners):
    for x, y in corners:
        ui.click(ui.picture(), x, y)


def test_a_row_is_drawn_changed_and_saved(make):
    ui = make()
    ui.start()
    ui.window.setProperty("camera", "1")
    ui.page("live")
    ui.click("Draw spaces")
    editor = ui.backend.editor
    draw(ui, [(.9, .4), (.1, .1), (.9, .1), (.1, .4)])   # in any order
    assert editor.item["kind"] == "row"
    editor.change("count", 5)
    editor.change("first", 100)
    editor.change("step", -1)
    assert editor.check == "With this drawing, 4 of 5 spaces are free now."
    assert ui.manager.get_stats().total == 0             # nothing counts before it is saved
    ui.key(Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert [s["label"] for s in ui.manager.describe("1")] == ["100", "99", "98", "97", "96"]
    assert os.path.exists(ui.manager.spots_path) and ui.window.property("page") == "live"


def test_corners_can_be_dragged_and_undone(ui):
    ui.start()
    ui.window.findChild(QObject)
    editor = ui.backend.editor
    editor.open("1")
    ui.page("edit")
    picture = ui.picture()
    start, end = ui.at(picture, .9, .4), ui.at(picture, .8, .6)
    QTest.mousePress(ui.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for share in (.3, .6, 1):
        QTest.mouseMove(ui.window, start + (end - start) * share)
        ui.settle()
    QTest.mouseRelease(ui.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    corner = editor.corners[2]
    assert abs(corner["x"] - .8) < .01 and abs(corner["y"] - .6) < .01
    ui.key(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert abs(editor.corners[2]["x"] - .9) < .001 and not editor.canUndo  # one drag is one step
    editor.redo()
    assert abs(editor.corners[2]["x"] - .8) < .01
    ui.click("Cancel")
    ui.click("Leave")
    assert abs(float(ui.manager.layout("1")[0]["quad"][2][0]) - .9) < .001


def test_single_space_and_a_second_camera(ui):
    ui.start()
    editor = ui.backend.editor
    editor.open("2")
    ui.page("edit")
    ui.click("Single space")
    draw(ui, [(.2, .5), (.4, .5), (.4, .9), (.2, .9)])
    assert editor.item["name"] == "1" and len(editor.item["others"]) == 4
    editor.sameAs(editor.item["others"][2]["id"])
    assert editor.item["shared"] and editor.item["name"] == "12"
    assert editor.save() and ui.manager.get_stats().total == 4
    assert ui.manager.get_stats("2").total == 1


def test_mistakes_in_a_drawing_are_told(ui):
    editor = ui.backend.editor
    editor.open("1")
    editor.setTool("row")
    for x, y in [(.1, .6), (.9, .6), (.9, .9), (.1, .9)]:
        editor.click(x, y, 1.6)
    assert editor.item["first"] == 14                    # goes on after the last number
    editor.change("first", 12)
    assert not editor.save() and "number 12" in editor.problem
    editor.setTool("single")
    for x, y in [(.1, .1), (.2, .1), (.3, .1), (.4, .1)]:
        editor.click(x, y, 1.6)
    assert "convex" in editor.problem and len(editor.list) == 2
    editor.choose(1)
    editor.remove()
    assert editor.save() and not editor.dirty


# --- settings ------------------------------------------------------------------

def test_settings_keep_every_value(make):
    settings = dict(cameras={"Upper deck": "rtsp://x?a=b", "2": "0"}, leave_seconds=30.0,
                    plates_enabled=False, alert_stay_hours=0.0, tiles=1, gate_source="1")
    ui = make(**settings)
    ui.page("settings")
    assert ui.backend.saveSettings(ui.backend.settings()) == ""
    assert Settings.load(ui.path) == Settings(**settings)


def test_theme_does_not_restart_the_cameras(ui):
    ui.start()
    worker = ui.backend._worker
    ui.page("settings")
    assert ui.backend.saveSettings({**ui.backend.settings(), "theme": "dark"}) == ""
    assert ui.backend.dark and ui.backend._worker is worker


@pytest.mark.parametrize("cameras, problem", [
    ([], "at least one"), ([{"name": "a", "source": ""}], "needs a name"),
    ([{"name": "a", "source": "0"}, {"name": "a", "source": "1"}], "Two cameras"),
    ([{"name": "", "source": "0"}], "needs a name"), ([{"name": "a=b", "source": "0"}], "needs a name"),
    ([{"name": "Entrance", "source": "0"}], "plate camera")])
def test_wrong_cameras_are_refused(ui, cameras, problem):
    before = Settings.load(ui.path)
    assert problem in ui.backend.saveSettings({**ui.backend.settings(), "cameras": cameras})
    assert Settings.load(ui.path) == before


@pytest.mark.parametrize("button, left", [("Move them to front", {"front": 4}),
                                          ("Delete these spaces", {}), ("Keep them for later", {"1": 4})])
def test_spots_of_a_renamed_camera_are_asked_about(ui, button, left):
    ui.start()
    before = ui.backend._worker
    new = {**ui.backend.settings(), "cameras": [{"name": "front", "source": "0"}]}
    assert ui.backend.saveSettings(new) == ""
    assert ui.until(lambda: ui.backend._worker not in (None, before))
    ui.settle()
    assert ui.until(lambda: ui.items(text=button))
    ui.click(button)
    assert ui.manager.cameras_of_spots() == left and ui.window.property("camera") == "front"


def test_empty_picture_reaches_the_engine(make):
    ui = make(reference_fallback=True)
    ui.start()
    ui.backend.calibrate()
    assert ui.backend._worker.engine.calibrate_next


# --- visits and alerts ------------------------------------------------------------

def test_plate_is_corrected_in_the_window(ui):
    ui.start()
    assert ui.until(lambda: ui.backend.inside == 1)
    ui.page("vehicles")
    ui.click("Enter plate")
    ui.type("99 abc 123")
    ui.key(Qt.Key.Key_Return)
    assert ui.db.sessions()[0]["plate"] == "99ABC123"
    assert ui.manager.describe("1")[0]["plate"] == "99ABC123"
    assert ui.items(text="99 ABC 123") and "4 to 10" in ui.backend.correctPlate(1, "1")


def test_search_leads_to_the_camera(ui):
    ui.start()
    assert ui.until(lambda: ui.backend.inside == 1)
    ui.backend.correctPlate(1, "99ABC123")
    ui.window.setProperty("camera", "")
    ui.key(Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
    ui.type("bc 1")
    ui.key(Qt.Key.Key_Return)
    assert ui.window.property("camera") == "1"
    assert ui.until(lambda: ui.items(text="Space 10"))


def test_unsure_plate_is_confirmed_with_the_keyboard(ui):
    ui.db.gate_event("99SRV461", .72, others=[("99SRY461", .21)])
    ui.db.gate_event("99ABC123", .99)
    ui.backend.refresh()
    assert len(ui.backend.openAlerts) == 1
    ui.page("alerts")
    ui.key(Qt.Key.Key_2)
    ui.key(Qt.Key.Key_Return)
    assert ui.backend.openAlerts == [] and ui.db.gate_events()[1]["plate"] == "99SRY461"


def test_unsure_plate_can_be_typed(ui):
    ui.db.gate_event("99SRV461", .72)
    ui.backend.refresh()
    ui.page("alerts")
    ui.key(Qt.Key.Key_2)             # the only guess is 1, so 2 is another plate
    ui.type("99 xyz 77")
    ui.key(Qt.Key.Key_Return)
    assert ui.db.gate_events()[0]["plate"] == "99XYZ77"


def test_alert_can_be_left_as_it_is(ui):
    ui.db.gate_event("99SRV461", .72)
    ui.db.start_alert("camera", "1")
    ui.backend.refresh()
    for a in list(ui.backend.openAlerts):
        assert ui.backend.alert(a["kind"], a["item"])
        ui.backend.dismiss(a["kind"], a["item"])
    assert ui.backend.openAlerts == [] and ui.db.gate_events()[0]["plate"] == "99SRV461"


def test_exports(ui, tmp_path):
    ui.db.enter(1, "10")
    ui.db.set_plate(1, "99ABC123")
    for name, problem in (
            ("a.csv", ui.backend.exportVehicles(QUrl.fromLocalFile(str(tmp_path / "a.csv")), "all", "1", "")),
            ("b.csv", ui.backend.exportReport(QUrl.fromLocalFile(str(tmp_path / "b.csv")), "week", 0, ""))):
        assert problem == "" and "99 ABC 123,10" in (tmp_path / name).read_text(encoding="utf-8-sig")
    missing = QUrl.fromLocalFile(str(tmp_path / "no folder" / "c.csv"))
    assert "could not be written" in ui.backend.exportVehicles(missing, "all", "", "")


def test_reports_go_back_in_time(ui):
    for kind in ("day", "week", "month"):
        now, before = ui.backend.report(kind, 0, ""), ui.backend.report(kind, -1, "1")
        assert now["future"] and not before["future"] and now["title"] != before["title"]
        assert len(now["cards"]) == 4 and before["empty"]
