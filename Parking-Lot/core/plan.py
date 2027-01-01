"""Turns the spots of a camera into a tidy plan from above, without any extra drawing work."""
import numpy as np

BAY = 1.0       # width of a bay in the plan
DEPTH = 2.5     # length of a bay
ROAD = 2.2      # a road between two rows


def plan(spots, rows=(), aspect=16 / 9):
    """Return {"width", "height", "bays": [...], "roads": [...]} in units of one bay.

    spots: dicts with "id" and "points" (4 x 2, fractions of the picture). rows: lists of
    spot ids that belong together. Spots without a row are grouped by their place.
    """
    shapes = {s["id"]: np.asarray(s["points"], float) * (aspect, 1) for s in spots}
    if not shapes:
        return {"width": 0, "height": 0, "bays": [], "roads": []}
    groups = [[i for i in row if i in shapes] for row in rows]
    groups = [g for g in groups if g]
    single = [i for i in shapes if not any(i in g for g in groups)]
    along = _direction(shapes, groups)
    across = np.array([-along[1], along[0]])
    place = {i: (float(p.mean(axis=0) @ along), float(p.mean(axis=0) @ across))
             for i, p in shapes.items()}
    size = {i: float(np.ptp(p @ across)) for i, p in shapes.items()}
    groups += _cluster(single, place, size)

    # Groups at about the same height share a line, such as two blocks with a path between.
    lines = []
    for group in sorted(groups, key=lambda g: np.mean([place[i][1] for i in g])):
        y = np.mean([place[i][1] for i in group])
        deep = np.median([size[i] for i in group])
        last = lines[-1] if lines else None
        if last and y - last["y"] < 0.5 * min(deep, last["deep"]):
            last["ids"] += group
        else:
            lines.append({"y": y, "deep": deep, "ids": list(group)})

    bays, roads, top, before = [], [], 0.0, None
    for line in lines:
        ids = sorted(line["ids"], key=lambda i: place[i][0])
        touching = before is not None and line["y"] - before["y"] < 0.6 * (line["deep"] + before["deep"])
        if before and not touching:
            roads.append({"y": top + ROAD / 2})
            top += ROAD
        xs = [place[i][0] for i in ids]
        step = np.median(np.diff(xs)) if len(xs) > 1 else 1.0
        x, last_x = 0.0, None
        for i, at in zip(ids, xs):
            # A gap in the picture, such as an island, stays a gap in the plan.
            x += 0.0 if last_x is None else max(BAY, round((at - last_x) / max(step, 1e-6)) * BAY)
            last_x = at
            bays.append({"id": i, "x": x, "y": top, "line": line, "start": xs[0]})
        line["first"], line["step"] = xs[0], step
        # Where the cars cannot leave: at the top, or in the middle of two touching rows.
        line["up"] = True
        if touching and before["up"]:
            before["up"] = False
        top += DEPTH
        before = line
    _align(bays, lines)
    return {"width": max(b["x"] for b in bays) + BAY, "height": top,
            "bays": [{"id": b["id"], "x": b["x"], "y": b["y"], "up": b["line"]["up"]} for b in bays],
            "roads": roads}


def _direction(shapes, groups):
    """The direction in which most spots stand side by side, as seen in the picture."""
    ways = []
    for group in groups:
        if len(group) > 1:
            ways.append(shapes[group[-1]].mean(axis=0) - shapes[group[0]].mean(axis=0))
    if not ways:
        centres = np.array([p.mean(axis=0) for p in shapes.values()])
        for c in centres:
            away = centres - c
            far = np.hypot(*away.T)
            far[far < 1e-9] = np.inf
            if np.isfinite(far).any():
                ways.append(away[int(np.argmin(far))])
    if not ways:
        return np.array([1.0, 0.0])
    # Opposite directions are the same row, so the angles are doubled for the average.
    angles = np.array([np.arctan2(w[1], w[0]) for w in ways])
    weight = np.array([np.hypot(*w) for w in ways])
    half = np.arctan2((weight * np.sin(2 * angles)).sum(), (weight * np.cos(2 * angles)).sum()) / 2
    way = np.array([np.cos(half), np.sin(half)])
    return way if way[0] > 1e-6 or (abs(way[0]) <= 1e-6 and way[1] > 0) else -way


def _cluster(ids, place, size):
    groups = []
    for i in sorted(ids, key=lambda i: place[i][1]):
        if groups and place[i][1] - np.mean([place[j][1] for j in groups[-1]]) < 0.5 * size[i]:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def _align(bays, lines):
    """Move every line sideways to where it begins in the picture."""
    start = min(line["first"] for line in lines)
    step = float(np.median([line["step"] for line in lines if len(line["ids"]) > 1] or [1.0]))
    for b in bays:
        b["x"] += round((b["start"] - start) / max(step, 1e-6)) * BAY
