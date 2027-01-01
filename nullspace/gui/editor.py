"""The drawing of spots. Nothing reaches the program before save()."""
from copy import deepcopy

import numpy as np
from PySide6.QtCore import Property, QObject, Signal, Slot

from core.parking_manager import assign
from core.rows import check_shape, lay_along, next_name, order_points, split

TOOLS = ("select", "row", "single")


class Editor(QObject):
    changed = Signal()

    def __init__(self, manager, frames, settings, parent=None):
        """settings is a function, as the settings can be replaced while the program runs."""
        super().__init__(parent)
        self._manager, self._frames, self._settings = manager, frames, settings
        self._camera, self._tool, self._chosen = "", "select", -1
        self._items, self._points = [], []
        self._past, self._future, self._moving, self._saved = [], [], False, []
        self._problem = ""

    # --- what the window shows -------------------------------------------

    camera = Property(str, lambda self: self._camera, notify=changed)
    tool = Property(str, lambda self: self._tool, notify=changed)
    problem = Property(str, lambda self: self._problem, notify=changed)
    chosen = Property(int, lambda self: self._chosen, notify=changed)
    canUndo = Property(bool, lambda self: bool(self._past), notify=changed)
    canRedo = Property(bool, lambda self: bool(self._future), notify=changed)
    dirty = Property(bool, lambda self: _plain(self._items) != _plain(self._saved), notify=changed)
    clicks = Property(int, lambda self: len(self._points), notify=changed)

    @Property("QVariant", notify=changed)
    def corners(self):
        """The corners that can be dragged: of the chosen shape, or the ones clicked so far."""
        item = self._item()
        quad = self._points or (item["quad"] if item else [])
        return [{"x": float(x), "y": float(y)} for x, y in quad]

    @Property("QVariant", notify=changed)
    def item(self):
        item = self._item()
        if not item:
            return {}
        known = [s for s in self._manager.describe() if self._camera not in s["cameras"]]
        return {"kind": item["kind"], "name": item["name"], "count": item.get("count", 1),
                "first": item.get("first", 0), "step": item.get("step", 1),
                "shared": item["kind"] == "single" and any(s["id"] in item["spots"] for s in known),
                "others": [{"id": s["id"], "label": f"{s['label']} ({', '.join(s['cameras'])})"}
                           for s in known] if item["kind"] == "single" else []}

    @Property("QVariant", notify=changed)
    def list(self):
        return [{"index": i, "kind": item["kind"], "name": item["name"],
                 "numbers": f"{item['first']}-{item['first'] + item['step'] * (item['count'] - 1)}"
                 if item["kind"] == "row" else "", "count": item.get("count", 1)}
                for i, item in enumerate(self._items)]

    @Property(str, notify=changed)
    def check(self):
        """What the program would say with this drawing, before it is saved."""
        shapes = self.shapes()
        image = self._frames.images.get(self._camera)
        total = sum(len(s["polygons"]) for s in shapes)
        if not total or not image:
            return ""
        size = np.array([image.width(), image.height()])
        polygons = [p for s in shapes for p in s["polygons"]]
        spots = {i: (np.asarray(p) * size).astype(np.float32) for i, p in enumerate(polygons)}
        taken = assign(spots, [_Box(b, size) for b in self._frames.boxes.get(self._camera, [])],
                       self._settings().min_overlap)
        return f"With this drawing, {total - len(taken)} of {total} spaces are free now."

    @property
    def points(self):
        return self._points

    def shapes(self):
        found = []
        for i, item in enumerate(self._items):
            try:
                if item["kind"] == "row":
                    polygons = split(item["quad"], item["count"])
                    labels = [str(item["first"] + item["step"] * k) for k in range(item["count"])]
                else:
                    polygons, labels = [item["quad"]], [item["name"]]
            except ValueError:  # while a corner is being dragged across the others
                polygons, labels = [], []
            found.append({"quad": item["quad"], "polygons": polygons, "labels": labels,
                          "selected": i == self._chosen})
        return found

    def _item(self):
        return self._items[self._chosen] if 0 <= self._chosen < len(self._items) else None

    # --- changes ----------------------------------------------------------

    @Slot(str)
    def open(self, camera):
        self._camera, self._items = camera, self._manager.layout(camera)
        self._saved = deepcopy(self._items)
        self._past, self._future, self._points, self._problem = [], [], [], ""
        self._tool, self._chosen = ("select", 0) if self._items else ("row", -1)
        self.changed.emit()

    def _remember(self):
        self._past.append((deepcopy(self._items), self._chosen))
        del self._past[:-100]
        self._future, self._problem = [], ""

    @Slot()
    def undo(self):
        if self._points:             # first the corners that were just clicked
            self._points.pop()
        else:
            self._travel(self._past, self._future)
        self.changed.emit()

    @Slot()
    def redo(self):
        self._travel(self._future, self._past)
        self.changed.emit()

    def _travel(self, source, target):
        if source:
            target.append((self._items, self._chosen))
            self._items, self._chosen = source.pop()
            self._points, self._problem = [], ""

    @Slot(str)
    def setTool(self, tool):
        if tool in TOOLS:
            self._tool, self._points, self._problem = tool, [], ""
            self.changed.emit()

    @Slot(int)
    def choose(self, index):
        self._chosen, self._tool, self._points = index, "select", []
        self.changed.emit()

    @Slot(float, float, float)
    def click(self, x, y, aspect):
        """A click into the picture, as fractions of it. aspect is its width / height."""
        if self._tool == "select":
            self.choose(next((i for i, s in enumerate(self.shapes())
                              if any(_inside(p, x, y) for p in s["polygons"])), -1))
            return
        self._points.append((min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)))
        if len(self._points) == 4:
            points, self._points = self._points, []
            try:
                self._add(points, aspect)
            except ValueError as e:
                self._problem = str(e)
        self.changed.emit()

    def _add(self, points, aspect):
        numbers = [item["first"] + k * item["step"] for item in self._items if item["kind"] == "row"
                   for k in (0, item["count"] - 1)]
        numbers += [int(item["name"]) for item in self._items if item["name"].isdigit()]
        following = max(numbers, default=0) + 1
        if self._tool == "row":
            quad = lay_along(points, aspect)
            # Bays are about 2.3 times as long as wide, which is a fair first guess.
            long, deep = (np.linalg.norm((quad[b] - quad[a]) * (aspect, 1)) for a, b in ((0, 1), (1, 2)))
            item = {"kind": "row", "name": next_name({i["name"] for i in self._items}),
                    "quad": quad, "first": following, "step": 1,
                    "count": int(min(max(round(2.3 * long / max(deep, 1e-6)), 1), 60)), "spots": []}
        else:
            item = {"kind": "single", "name": str(following), "quad": order_points(points), "spots": []}
        self._remember()
        self._items.append(item)
        self._chosen = len(self._items) - 1
        if self._tool == "row":
            self._tool = "select"    # the row still needs its number of spaces

    @Slot(int, float, float)
    def moveCorner(self, corner, x, y):
        item = self._item()
        if not item or self._points:
            return
        quad = np.array(item["quad"], np.float32)
        quad[corner] = (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        try:
            check_shape(quad)
        except ValueError:
            return                   # the shape would fold over: the corner stays
        if not self._moving:
            self._remember()
            self._moving = True
        item["quad"] = quad
        self.changed.emit()

    @Slot()
    def dropCorner(self):
        self._moving = False

    @Slot(str, "QVariant")
    def change(self, key, value):
        item = self._item()
        if not item or key not in ("name", "count", "first", "step"):
            return
        if key != "name":
            value = int(value)
            if key == "count":
                value = min(max(value, 1), 200)
            elif key == "first":
                value = max(value, 0)
        else:
            value = str(value).strip()
        if item.get(key) != value:
            self._remember()
            item[key] = value
            self.changed.emit()

    @Slot(int)
    def sameAs(self, spot_id):
        """The chosen space is one that another camera shows already. 0: it is its own."""
        item = self._item()
        if not item or item["kind"] != "single":
            return
        self._remember()
        spot = next((s for s in self._manager.describe() if s["id"] == spot_id), None)
        item["spots"] = [spot_id] if spot else []
        if spot:
            item["name"] = spot["label"]
        self.changed.emit()

    @Slot()
    def remove(self):
        if self._item():
            self._remember()
            del self._items[self._chosen]
            self._chosen = -1
            self.changed.emit()

    @Slot(result=bool)
    def save(self):
        try:
            self._manager.apply_layout(self._camera, self._items)
        except ValueError as e:
            self._problem = str(e)
            self.changed.emit()
            return False
        self._manager.save()
        self._saved = deepcopy(self._items)
        for camera in list(self._frames.spots):
            self._frames.read_spots(camera)
        return True


class _Box:
    """A vehicle as assign() needs it."""

    track_id = None

    def __init__(self, box, size):
        self.box = (box[0] * size[0], box[1] * size[1], box[2] * size[0], box[3] * size[1])


def _plain(items):
    return [{**i, "quad": np.round(np.asarray(i["quad"], float), 5).tolist()} for i in items]


def _inside(polygon, x, y):
    import cv2
    return cv2.pointPolygonTest(np.asarray(polygon, np.float32), (x, y), False) >= 0
