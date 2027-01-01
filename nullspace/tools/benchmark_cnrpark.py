"""Measure accuracy on CNR-EXT: photos of a real car park with the truth for every spot.

    python tools/benchmark_cnrpark.py FOLDER --count 200

FOLDER holds these files, unpacked, from
https://github.com/fabiocarrara/deep-parking/releases/tag/archive
    CNR-EXT_FULL_IMAGE_1000x750.tar (1.1 GB)   CNRPark+EXT.csv

The settings of the program were chosen on cameras 1, 3, 5 and 7. By default only
the others are used, which the program has never been adjusted to.
Every photo is judged alone. In use, several seconds of video decide.
"""
import argparse
import csv
import os
import random
import re
import sys
from collections import defaultdict

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from core.accuracy import Score  # noqa: E402
from core.config import Settings  # noqa: E402
from core.detector import CarDetector, model_file  # noqa: E402
from core.parking_manager import assign, order_points  # noqa: E402

ORIGINAL = (2592, 1944)  # the spot files use the size of the original photos


def read_truth(folder):
    """Return {(weather, day, camera, time): {spot: taken}}."""
    truth = defaultdict(dict)
    pattern = re.compile(r"/(\w+)/([\d-]{10})/camera(\d)/\w_\S+?_(\d\d)\.(\d\d)_C")
    with open(os.path.join(folder, "CNRPark+EXT.csv"), newline="") as f:
        for row in csv.DictReader(f):
            if m := pattern.search(row["image_url"]):
                key = (m[1], m[2], int(m[3]), m[4] + m[5])
                truth[key][row["slot_id"]] = row["occupancy"] == "1"
    return truth


def read_spots(folder, camera, size):
    spots = {}
    with open(os.path.join(folder, f"camera{camera}.csv"), newline="") as f:
        for row in csv.DictReader(f):
            x, y, w, h = (float(row[k]) for k in "XYWH")
            box = np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)]) / ORIGINAL
            spots[row["SlotId"]] = (order_points(box) * size).astype(np.float32)
    return spots


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--cameras", type=int, nargs="+", default=[2, 4, 6, 8, 9])
    parser.add_argument("--tiles", type=int, default=Settings.tiles)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    truth = read_truth(args.folder)
    photos = sorted(k for k in truth if k[2] in args.cameras)
    random.Random(args.seed).shuffle(photos)
    model = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models")
    detector = CarDetector(args.device, args.tiles, model_file(model))
    score, by_weather, used = Score(), defaultdict(Score), 0
    for key in photos:
        weather, day, camera, clock = key
        frame = cv2.imread(os.path.join(args.folder, "FULL_IMAGE_1000x750", weather, day,
                                        f"camera{camera}", f"{day}_{clock}.jpg"))
        if frame is None:
            continue
        spots = read_spots(args.folder, camera, (frame.shape[1], frame.shape[0]))
        vehicles = detector.detect(frame, Settings.confidence)
        taken = assign(spots, vehicles, Settings.min_overlap)
        for spot, is_taken in truth[key].items():
            if spot in spots:
                score.add(is_taken, spot in taken)
                by_weather[weather].add(is_taken, spot in taken)
        used += 1
        if used == args.count:
            break
    print(f"{used} photos, cameras {args.cameras}, tiles {args.tiles}, {detector.device}")
    print(score.report())
    for weather, part in sorted(by_weather.items()):
        print(f"\n{weather}\n{part.report()}")


if __name__ == "__main__":
    main()
