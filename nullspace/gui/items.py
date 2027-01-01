"""Items that draw pictures: the view of a camera, and photos with round corners."""
import os

from PySide6.QtCore import Property, QObject, QPointF, QRectF, Qt, QUrl, Signal, Slot
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter,
                           QPainterPath, QPen, QPolygonF)
from PySide6.QtQuick import QQuickPaintedItem

FREE, FREE_LINE = QColor(34, 197, 94, 72), QColor(74, 222, 128)
WHITE, INK = QColor(255, 255, 255), QColor(17, 17, 20)


class Frames(QObject):
    """The newest picture of every camera, and the spots that are drawn on it."""

    changed = Signal(str)

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self._manager = manager
        self.images, self.boxes, self.live, self.spots = {}, {}, {}, {}

    def put(self, camera, image, boxes, live):
        self.images[camera], self.boxes[camera], self.live[camera] = image, boxes, live
        self.read_spots(camera)

    def read_spots(self, camera):
        self.spots[camera] = self._manager.describe(camera)
        self.changed.emit(camera)

    def drop(self, keep):
        for store in (self.images, self.boxes, self.live, self.spots):
            for name in [n for n in store if n not in keep]:
                del store[name]

    @Slot(str, int, result="QVariant")
    def spotRect(self, camera, spot_id):
        """Where a spot is, as fractions of the picture. Empty without such a spot."""
        for s in self.spots.get(camera, []):
            if s["id"] == spot_id:
                (x1, y1), (x2, y2) = s["points"].min(axis=0), s["points"].max(axis=0)
                return {"x": float(x1), "y": float(y1), "w": float(x2 - x1), "h": float(y2 - y1)}
        return {}


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def round_polygon(points, radius):
    """A polygon with soft corners."""
    path, n = QPainterPath(), len(points)
    for i, p in enumerate(points):
        before, after = points[i - 1], points[(i + 1) % n]
        ends = []
        for other in (before, after):
            d = other - p
            length = max((d.x() ** 2 + d.y() ** 2) ** 0.5, 1e-6)
            ends.append(p + d * min(radius / length, 0.45))
        path.lineTo(ends[0]) if i else path.moveTo(ends[0])
        path.quadTo(p, ends[1])
    path.closeSubpath()
    return path


def shrink(points, share=0.9):
    centre = sum(points, QPointF()) / len(points)
    return [centre + (p - centre) * share for p in points]


class PictureItem(QQuickPaintedItem):
    """Draws an image with round corners. The size on the screen is prepared only once."""

    radiusChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAntialiasing(True)
        self._radius, self._ready, self._ready_for = 10.0, None, None

    def _get_radius(self):
        return self._radius

    def _set_radius(self, value):
        if value != self._radius:
            self._radius = value
            self.radiusChanged.emit()
            self.update()

    radius = Property(float, _get_radius, _set_radius, notify=radiusChanged)

    def draw(self, painter, image, rect, crop):
        ratio = self.window().effectiveDevicePixelRatio() if self.window() else 1.0
        key = image.cacheKey(), rect.width(), rect.height(), ratio, crop
        if key != self._ready_for:
            size = (rect.size() * ratio).toSize()
            mode = (Qt.AspectRatioMode.KeepAspectRatioByExpanding if crop
                    else Qt.AspectRatioMode.IgnoreAspectRatio)
            small = image.scaled(size, mode, Qt.TransformationMode.SmoothTransformation)
            if crop:
                small = small.copy((small.width() - size.width()) // 2,
                                   (small.height() - size.height()) // 2,
                                   size.width(), size.height())
            self._ready, self._ready_for = small, key
        brush = QBrush(self._ready)
        brush.setTransform(brush.transform().translate(rect.x(), rect.y()).scale(1 / ratio, 1 / ratio))
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillPath(rounded(rect, self._radius), brush)


class Photo(PictureItem):
    """A picture from a file, cut to fill the item."""

    sourceChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source, self._image = QUrl(), QImage()

    def _get_source(self):
        return self._source

    def _set_source(self, url):
        if url == self._source:
            return
        self._source, self._image = url, QImage()
        path = url.toLocalFile()
        if path and os.path.exists(path):
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            self._image = reader.read()
        self.sourceChanged.emit()
        self.update()

    source = Property(QUrl, _get_source, _set_source, notify=sourceChanged)
    found = Property(bool, lambda self: not self._image.isNull(), notify=sourceChanged)

    def paint(self, painter):
        if not self._image.isNull() and self.width() >= 1 and self.height() >= 1:
            self.draw(painter, self._image, QRectF(0, 0, self.width(), self.height()), True)


class CameraView(PictureItem):
    """The picture of a camera. Free spots are green, everything else stays as it is."""

    framesChanged = Signal()
    cameraChanged = Signal()
    pictureChanged = Signal()
    lookChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._frames = self._editor = None
        self._camera, self._selected, self._names, self._ratio = "", 0, True, 0.0
        self._fill = False
        self._area = QRectF()        # the whole picture; a part is outside when it fills the item

    # --- what to show ----------------------------------------------------

    def _get_frames(self):
        return self._frames

    def _set_frames(self, frames):
        if frames is not self._frames:
            self._frames = frames
            if frames:
                frames.changed.connect(self._new_picture)
            self.framesChanged.emit()
            self._new_picture(self._camera)

    frames = Property(QObject, _get_frames, _set_frames, notify=framesChanged)

    def _get_camera(self):
        return self._camera

    def _set_camera(self, name):
        if name != self._camera:
            self._camera = name
            self.cameraChanged.emit()
            self._new_picture(name)

    camera = Property(str, _get_camera, _set_camera, notify=cameraChanged)

    def _get_editor(self):
        return self._editor

    def _set_editor(self, editor):
        if editor is not self._editor:
            self._editor = editor
            if editor:
                editor.changed.connect(self.update)
            self.lookChanged.emit()
            self.update()

    editor = Property(QObject, _get_editor, _set_editor, notify=lookChanged)

    def _look(name):
        def read(self):
            return getattr(self, name)

        def write(self, value):
            if value != getattr(self, name):
                setattr(self, name, value)
                self.lookChanged.emit()
                self.update()
        return read, write

    selected = Property(int, *_look("_selected"), notify=lookChanged)
    names = Property(bool, *_look("_names"), notify=lookChanged)
    fill = Property(bool, *_look("_fill"), notify=lookChanged)  # cut the edges instead of a border

    def _image(self):
        return self._frames.images.get(self._camera) if self._frames else None

    ratio = Property(float, lambda self: self._ratio, notify=pictureChanged)
    live = Property(bool, lambda self: bool(self._frames and self._frames.live.get(self._camera)),
                    notify=pictureChanged)

    def _new_picture(self, camera):
        if camera == self._camera:
            image = self._image()
            self._ratio = image.width() / image.height() if image else 0.0
            self.pictureChanged.emit()
            self.update()

    # --- drawing ---------------------------------------------------------

    def paint(self, painter):
        image = self._image()
        if not image or self.width() < 1 or self.height() < 1:
            return
        rect = QRectF(0, 0, self.width(), self.height())
        self.draw(painter, image, rect, self._fill)
        self._area = QRectF(rect)
        if self._fill:
            scale = max(rect.width() / image.width(), rect.height() / image.height())
            self._area.setSize(image.size().toSizeF() * scale)
            self._area.moveCenter(rect.center())
        painter.setClipPath(rounded(rect, self._radius))
        if self._editor:
            self._paint_editor(painter, rect)
            return
        if not self.live:  # an old picture must not look like a live one
            painter.fillRect(rect, QColor(12, 12, 14, 170))
            return
        if self.width() < 80:    # the small one in the list of cameras
            return
        scale = self.width() / 870
        for s in self._frames.spots.get(self._camera, []):
            points = self._pixels(s["points"])
            if s["id"] == self._selected:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(WHITE, max(2.0, 2.4 * scale)))
                painter.drawPath(round_polygon(shrink(points), 4 * scale))
            elif s["taken"] is False:
                painter.setBrush(FREE)
                painter.setPen(QPen(FREE_LINE, max(1.0, 1.2 * scale)))
                painter.drawPath(round_polygon(shrink(points), 4 * scale))
            if s["taken"] is False and self._names:
                self._label(painter, points, s["label"], scale)

    def _pixels(self, points):
        a = self._area
        return [QPointF(a.x() + float(x) * a.width(), a.y() + float(y) * a.height())
                for x, y in points]

    def _label(self, painter, points, text, scale):
        xs, ys = [p.x() for p in points], [p.y() for p in points]
        room = min(max(xs) - min(xs), max(ys) - min(ys)) * 0.9
        font = QFont(painter.font())
        font.setPixelSize(max(9, round(11 * max(scale, 0.9))))
        font.setWeight(QFont.Weight.DemiBold)
        wide = QFontMetricsF(font).horizontalAdvance(text)
        if wide > room:
            return
        path, centre = QPainterPath(), sum(points, QPointF()) / 4
        path.addText(centre.x() - wide / 2, centre.y() + font.pixelSize() * 0.36, font, text)
        painter.strokePath(path, QPen(QColor(10, 61, 31, 170), 2.4, Qt.PenStyle.SolidLine,
                                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.fillPath(path, WHITE)

    def _paint_editor(self, painter, rect):
        shapes = self._editor.shapes()
        chosen = next((s for s in shapes if s["selected"]), None)
        shade = QPainterPath()
        shade.addRect(rect)
        if chosen:
            hole = QPainterPath()
            hole.addPolygon(QPolygonF(self._pixels(chosen["quad"])))
            hole.closeSubpath()
            shade = shade.subtracted(hole)
        painter.fillPath(shade, QColor(11, 11, 14, 110))
        for shape in shapes:
            if shape is not chosen:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(255, 255, 255, 150), 1.2))
                for polygon in shape["polygons"]:
                    painter.drawPath(round_polygon(shrink(self._pixels(polygon), 0.94), 3))
        if chosen:
            painter.setBrush(QColor(255, 255, 255, 18))
            painter.setPen(QPen(WHITE, 1.4))
            for polygon in chosen["polygons"]:
                painter.drawPolygon(QPolygonF(self._pixels(polygon)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(WHITE, 2.2))
            painter.drawPolygon(QPolygonF(self._pixels(chosen["quad"])))
            self._badges(painter, [self._pixels(p) for p in chosen["polygons"]], chosen["labels"])
        points = self._pixels(self._editor.points)
        painter.setPen(QPen(WHITE, 2))
        for a, b in zip(points, points[1:]):
            painter.drawLine(a, b)

    def _badges(self, painter, spots, labels):
        """The numbers of a row: all of them, or the first and the last when there is no room."""
        font = QFont(painter.font())
        font.setPixelSize(10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        size = QFontMetricsF(font)
        fits = all(size.horizontalAdvance(text) + 10 <= max(p.x() for p in points)
                   - min(p.x() for p in points) + 2 for points, text in zip(spots, labels))
        for i, (points, text) in enumerate(zip(spots, labels)):
            if not fits and i not in (0, len(spots) - 1):
                continue
            wide = size.horizontalAdvance(text) + 10
            centre = sum(points, QPointF()) / 4
            centre += ((points[2] + points[3]) / 2 - centre) * 0.62  # not on the roof of the car
            box = QRectF(centre.x() - wide / 2, centre.y() - 8, wide, 16)
            painter.fillPath(rounded(box, 4.5), QColor(17, 17, 20, 215))
            painter.setPen(WHITE)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
