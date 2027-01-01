"""Rows of spots: one shape with 4 corners that is split into equal spots."""
from dataclasses import dataclass, field

import cv2
import numpy as np

MOST = 200  # spots in one row


@dataclass
class Row:
    camera: str
    name: str
    quad: np.ndarray             # 4 x 2, the first spot lies between corner 1 and corner 4
    first: int                   # number on the ground of the first spot
    step: int = 1                # 1: the numbers go up, -1: they go down
    spots: list = field(default_factory=list)  # ids, in the order of the row


def order_points(points):
    """Sort corners around their centre, so that the click order does not matter."""
    pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
    centre = pts.mean(axis=0)
    pts = pts[np.argsort(np.arctan2(pts[:, 1] - centre[1], pts[:, 0] - centre[0]))]
    check_shape(pts)
    return pts


def check_shape(pts):
    if len(pts) != 4 or cv2.contourArea(pts) < 1e-5 or not cv2.isContourConvex(pts):
        raise ValueError("A space needs 4 corners that form a convex shape.")


def lay_along(points, aspect=16 / 9):
    """Order 4 corners so that the row runs along its longer side.

    aspect is width / height of the picture, as the points are fractions of it.
    """
    p = order_points(points)
    q = p * (aspect, 1)
    across = np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])
    down = np.linalg.norm(q[2] - q[1]) + np.linalg.norm(q[3] - q[0])
    return p if across >= down else p[[0, 3, 2, 1]]


def split(quad, count):
    """Split a row into spots, each 4 x 2. Spots far away become smaller, as in the picture."""
    quad = np.asarray(quad, dtype=np.float32).reshape(-1, 2)
    check_shape(quad)
    if not 1 <= count <= MOST:
        raise ValueError(f"A row can have 1 to {MOST} spaces.")
    square = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float32)
    warp = cv2.getPerspectiveTransform(square, quad)
    edge = np.linspace(0, 1, count + 1, dtype=np.float32)
    top, bottom = (cv2.perspectiveTransform(
        np.stack([edge, np.full_like(edge, y)], axis=1)[None], warp)[0] for y in (0, 1))
    return [np.array([top[i], top[i + 1], bottom[i + 1], bottom[i]], dtype=np.float32)
            for i in range(count)]


def next_name(names):
    """A, B, ... Z, AA: the first one that is free."""
    for n in range(1, 1000):
        text, rest = "", n
        while rest:
            rest, letter = divmod(rest - 1, 26)
            text = chr(65 + letter) + text
        if text not in names:
            return text
    raise ValueError("Too many rows.")
