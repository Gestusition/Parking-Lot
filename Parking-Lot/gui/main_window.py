import cv2
import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from gui.settings_dialog import SettingsDialog
from gui.video_thread import VideoThread

VIEW = (960, 540)
GREEN, RED, YELLOW, BLUE = (80, 200, 60), (60, 60, 230), (0, 255, 255), (230, 160, 60)
GREY = (160, 160, 160)
DELETE, KEEP = "Delete these spots", "Keep them for later"


class MainWindow(QMainWindow):
    def __init__(self, settings, settings_path, manager, db, display, notices=()):
        super().__init__()
        self.settings, self.settings_path = settings, settings_path
        self.manager, self.db, self.display = manager, db, display
        self.thread = None
        self._stopping = self._then = None  # a thread that closes its cameras, what follows
        self.mode = None              # None, "add" or "delete"
        self.points = []
        self.image_rect = None        # where the picture sits inside the label

        self.setWindowTitle("Smart Parking System")
        self.video = QLabel("Press Start")
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video.setStyleSheet("background:black;color:white")
        self.video.setFixedSize(*VIEW)
        self.video.installEventFilter(self)
        self.counts = QLabel()
        self.counts.setStyleSheet("font-size:20px;font-weight:bold;padding:6px")
        self.message = QLabel()
        self.message.setStyleSheet("color:#c0392b;padding:0 6px")
        self.message.setWordWrap(True)
        self.message.setText("\n".join(notices))
        self.device = QLabel()        # says when the models run on the slower CPU

        # Which camera to show, and which spot the next 4 clicks describe.
        self.camera_box, self.link_box = QComboBox(), QComboBox()
        self.link_box.setToolTip("Choose an existing spot to let a second camera watch it too")
        top = QHBoxLayout()
        for text, box in (("Camera:", self.camera_box), ("Draw:", self.link_box)):
            top.addWidget(QLabel(text))
            top.addWidget(box, 1)
        self.list_cameras()
        self.camera_box.currentTextChanged.connect(self.camera_changed)

        row = QHBoxLayout()
        self.buttons = {}
        for name, text, action in [
            ("start", "Start", self.start_video), ("stop", "Stop", self.stop_video),
            ("add", "Add spot", lambda: self.set_mode("add")),
            ("delete", "Delete spot", lambda: self.set_mode("delete")),
            ("calibrate", "Save empty picture", self.calibrate),
            ("settings", "Settings", self.open_settings),
        ]:
            self.buttons[name] = QPushButton(text)
            self.buttons[name].clicked.connect(lambda _=False, a=action: a())
            row.addWidget(self.buttons[name])

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addLayout(top)
        for w in (self.video, self.counts, self.message, self.device):
            layout.addWidget(w)
        layout.addLayout(row)
        self.setCentralWidget(body)
        self.set_running(False)
        self.show_counts(False)

    # --- cameras ---------------------------------------------------------

    @property
    def camera(self):
        return self.camera_box.currentText()

    def list_cameras(self):
        self.camera_box.blockSignals(True)
        self.camera_box.clear()
        self.camera_box.addItems(list(self.settings.cameras))
        self.camera_box.blockSignals(False)
        self.list_links()

    def list_links(self):
        self.link_box.clear()
        self.link_box.addItem("new spot", None)
        for spot in self.manager.spots_not_seen_by(self.camera):
            self.link_box.addItem(f"same spot as {spot}", spot)

    def camera_changed(self):
        self.points = []
        self.list_links()
        if self.thread:
            self.thread.camera = self.camera

    # --- running ---------------------------------------------------------

    def set_running(self, running):
        self.buttons["start"].setEnabled(not running and not self._stopping)
        for name in ("stop", "add", "delete"):
            self.buttons[name].setEnabled(running)
        self.buttons["calibrate"].setEnabled(running and self.settings.reference_fallback)

    def start_video(self):
        if self.thread or self._stopping:
            return
        self.message.setText("Loading the models...")
        self.thread = VideoThread(self.settings, self.manager, self.db, self.display,
                                  self.camera)
        self.thread.frame_ready.connect(self.show_frame)
        self.thread.status.connect(self.show_status)
        self.thread.failed.connect(self.on_failed)
        self.thread.device.connect(lambda text: self.device.setText(f"Running: {text}"))
        self.thread.start()
        self.set_running(True)

    def stop_video(self, then=None):
        """Stop without freezing the window. then() runs when the cameras are closed."""
        if self.thread:
            self._stopping, self.thread = self.thread, None
            self._then = then
            self._stopping.finished.connect(self.stopped)
            self._stopping.ask_to_stop()
            if self._stopping.isFinished():  # ended before the line above
                self.stopped()
        elif self._stopping:
            self._then = then or self._then
        elif then:
            then()
        self.device.clear()
        self.set_mode(None)
        self.set_running(False)
        self.show_counts(False)
        self.image_rect = None
        self.video.clear()
        self.video.setText("Stopping..." if self._stopping else "Stopped")

    def stopped(self):
        if not self._stopping:
            return
        self._stopping.wait()
        then, self._stopping, self._then = self._then, None, None
        self.set_running(False)
        self.video.setText("Stopped")
        if then:
            then()

    def on_failed(self, text):
        self.stop_video()
        self.message.setText(text)

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        if not dialog.exec():
            return
        was_running = self.thread is not None
        settings = dialog.result_settings()

        def apply():
            self.settings = settings
            self.settings.save(self.settings_path)
            self.place_lost_spots()
            self.list_cameras()
            if was_running:
                self.start_video()

        self.stop_video(then=apply)

    def place_lost_spots(self):
        """Spots of a renamed or removed camera cannot be seen or deleted. Ask about them."""
        for name, count in self.manager.cameras_of_spots().items():
            if name in self.settings.cameras:
                continue
            moves = {f"Move them to camera '{c}'": c for c in self.settings.cameras}
            answer, ok = QInputDialog.getItem(
                self, "Camera is gone", f"{count} spots are drawn on camera '{name}', which is "
                "no longer in the settings.", [*moves, DELETE, KEEP], 0, False)
            if not ok or answer == KEEP:
                continue
            if answer == DELETE:
                self.manager.delete_spots_of(name)
            else:
                self.manager.move_spots(name, moves[answer])
            self.manager.save()

    def calibrate(self):
        question = QMessageBox.question(
            self, "Save empty picture", "Are all spots empty right now?")
        if question == QMessageBox.StandardButton.Yes and self.thread:
            self.thread.calibrate()

    def closeEvent(self, event):
        self.hide()  # closing the cameras can take seconds
        self.stop_video()
        if self._stopping:
            self._stopping.wait()
        super().closeEvent(event)

    # --- drawing spots -----------------------------------------------------

    def set_mode(self, mode):
        self.mode = None if mode == self.mode else mode
        self.points = []
        self.buttons["add"].setText("Cancel" if self.mode == "add" else "Add spot")
        self.buttons["delete"].setText("Done" if self.mode == "delete" else "Delete spot")

    def eventFilter(self, source, event):
        if (source is self.video and event.type() == QEvent.Type.MouseButtonPress
                and self.mode and self.image_rect):
            left, top, width, height = self.image_rect
            x = (event.position().x() - left) / width
            y = (event.position().y() - top) / height
            if 0 <= x <= 1 and 0 <= y <= 1:
                self.clicked(x, y)
            return True
        return super().eventFilter(source, event)

    def clicked(self, x, y):
        if self.mode == "delete":
            spot = self.manager.spot_at(x, y, self.camera)
            if spot is not None:
                self.manager.delete_spot(spot, self.camera)
                self.manager.save()
                self.list_links()
            return
        self.points.append((x, y))
        if len(self.points) == 4:
            try:
                self.manager.add_spot(self.points, self.camera, self.link_box.currentData())
                self.manager.save()
                self.list_links()
                self.message.setText("")
            except ValueError as e:
                self.message.setText(str(e))
            self.points = []  # stay in this mode to add the next spot

    # --- picture -------------------------------------------------------------

    def show_status(self, text):
        if self.thread:
            self.message.setText(text)
            self.show_counts(True)

    def show_counts(self, running):
        s = self.manager.get_stats()
        known = running and s.total > s.unknown
        free, occupied = (s.free, s.occupied) if known else ("--", "--")
        text = f"Free: {free}    Occupied: {occupied}    Total: {s.total}"
        self.counts.setText(text + (f"    Unknown: {s.unknown}" if known and s.unknown else ""))

    def show_frame(self, frame, vehicles):
        if not self.thread:
            return
        h, w = frame.shape[:2]
        scale = min(VIEW[0] / w, VIEW[1] / h)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        self.image_rect = ((VIEW[0] - size[0]) / 2, (VIEW[1] - size[1]) / 2, *size)
        image = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        for v in vehicles:
            x1, y1, x2, y2 = (int(c * scale) for c in v.box)
            cv2.rectangle(image, (x1, y1), (x2, y2), BLUE, 1)
        for spot_id, points, occupied, plate in self.manager.view(self.camera):
            px = (points * size).astype(np.int32)
            colour = {True: RED, False: GREEN, None: GREY}[occupied]
            cv2.polylines(image, [px], True, colour, 2)
            x, y = px.mean(axis=0).astype(int)
            cv2.putText(image, f"{spot_id} {plate}".strip(), (int(x) - 20, int(y)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 2)
        for x, y in self.points:
            cv2.circle(image, (int(x * size[0]), int(y * size[1])), 4, YELLOW, -1)
        if self.mode:
            text = (f"Click corner {len(self.points) + 1} of 4" if self.mode == "add"
                    else "Click a spot to delete it")
            cv2.putText(image, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, YELLOW, 2)
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        # copy() because QImage does not keep the numpy buffer alive
        qt = QImage(rgb.data, size[0], size[1], 3 * size[0], QImage.Format.Format_RGB888).copy()
        self.video.setPixmap(QPixmap.fromImage(qt))
