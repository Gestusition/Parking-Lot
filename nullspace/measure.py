"""Measure how often the program is right in your own car park.

    python measure.py VIDEO --camera 1 --count 50

Draw the spots in the program first. This takes pictures at even distances from the
video, asks you which spots are taken, and compares your answers with the program.
It does not show what the program thinks, so that you are not influenced. Your
answers are kept in measure/, so you can stop and go on later.
"""
import argparse
import hashlib
import json
import os
import sys

import cv2
import numpy as np

from core.accuracy import Score
from core.config import Settings, write_json
from core.parking_manager import ParkingManager, assign


def pictures(video, count):
    """Yield (number, picture) at even distances."""
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total < 1:
        raise SystemExit(f"Cannot read {video}")
    for i in np.unique(np.linspace(0, total - 1, min(count, total)).astype(int)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, frame = cap.read()
        if ok:
            yield int(i), frame
    cap.release()


def ask(frames, spots, answers, save):
    """Let the person click on the taken spots of every picture without an answer."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPixmap
    from PySide6.QtWidgets import QApplication, QLabel

    class Window(QLabel):
        def __init__(self):
            super().__init__()
            self.todo = [f for f in frames if str(f[0]) not in answers]
            self.taken = set()
            self.show_picture()

        def show_picture(self):
            _, frame = self.todo[0]
            self.scale = min(1200 / frame.shape[1], 750 / frame.shape[0])
            image = cv2.resize(frame, None, fx=self.scale, fy=self.scale)
            self.polygons = {i: (p * (image.shape[1], image.shape[0])).astype(np.int32)
                             for i, p in spots.items()}
            for i, polygon in self.polygons.items():
                colour = (60, 60, 230) if i in self.taken else (80, 200, 60)
                cv2.polylines(image, [polygon], True, colour, 3 if i in self.taken else 1)
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            self.setPixmap(QPixmap.fromImage(
                QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()))
            self.setFixedSize(w, h)
            self.setWindowTitle(f"{len(self.todo)} left. Click every TAKEN spot, then press Enter")

        def mousePressEvent(self, event):
            at = (float(event.position().x()), float(event.position().y()))
            for i, polygon in self.polygons.items():
                if cv2.pointPolygonTest(polygon, at, False) >= 0:
                    self.taken ^= {i}
                    self.show_picture()
                    break

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                # The choice stays for the next picture, as most cars stay too.
                answers[str(self.todo.pop(0)[0])] = sorted(self.taken)
                save()
                if self.todo:
                    self.show_picture()
                else:
                    self.close()
            elif event.key() == Qt.Key.Key_Escape:
                self.close()

    app = QApplication.instance() or QApplication(sys.argv[:1])
    if any(str(n) not in answers for n, _ in frames):
        window = Window()
        window.show()
        app.exec()


def compare(frames, spots, answers, detector, settings):
    score = Score()
    for number, frame in frames:
        if str(number) in answers:
            size = (frame.shape[1], frame.shape[0])
            pixels = {i: (p * size).astype(np.float32) for i, p in spots.items()}
            vehicles = detector.detect(frame, settings.confidence)
            taken = assign(pixels, vehicles, settings.min_overlap)
            for i in spots:
                score.add(i in answers[str(number)], i in taken)
    return score


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--camera", default="1", help="name of the camera in the settings")
    parser.add_argument("--count", type=int, default=50, help="number of pictures")
    args = parser.parse_args()
    video = os.path.abspath(args.video)
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    settings = Settings.load("settings.json")
    manager = ParkingManager()
    manager.load()
    spots = {i: points for i, points, _, _ in manager.view(args.camera)}
    if not spots:
        raise SystemExit(f"No spots are drawn for camera '{args.camera}'.")
    frames = list(pictures(video, args.count))
    os.makedirs("measure", exist_ok=True)
    # Answers belong to one video and one set of spots.
    drawn = json.dumps([video, args.camera, {i: p.tolist() for i, p in spots.items()}])
    path = os.path.join("measure", hashlib.sha256(drawn.encode()).hexdigest()[:12] + ".json")
    answers = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            answers = json.load(f)
    ask(frames, spots, answers, lambda: write_json(path, answers))

    from core.detector import CarDetector
    print(f"Comparing {sum(str(n) in answers for n, _ in frames)} pictures...")
    print(compare(frames, spots, answers, CarDetector(settings.device, settings.tiles),
                  settings).report())


if __name__ == "__main__":
    main()
