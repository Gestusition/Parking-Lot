"""Numbers for the charts. Everything comes from the visits in the database."""
import csv
from collections import Counter
from datetime import datetime, time, timedelta

from core.plates import pretty

STAYS = (("Under 30 min", 0.5), ("30 to 60 min", 1), ("1 to 2 hours", 2), ("2 to 4 hours", 4),
         ("4 to 8 hours", 8), ("Over 8 hours", float("inf")))


def moment(text):
    """A time from the database as local time."""
    return datetime.fromisoformat(text).astimezone() if text else None


def midnight(day):
    """The start of a day in local time. Also right on the day the clock changes."""
    return datetime.combine(day, time()).astimezone()


def spans(sessions, now):
    """(entered, left or now) of every visit."""
    return [(moment(s["entered_at"]), moment(s["left_at"]) or now) for s in sessions]


def curve(visits, start, end, minutes=15):
    """How many vehicles were inside, every few minutes: [(hours since start, count)]."""
    points, at = [], start
    while True:
        at = min(at, end)
        points.append(((at - start).total_seconds() / 3600,
                       sum(a <= at < b or (a <= at == b == end) for a, b in visits)))
        if at >= end:
            return points
        at += timedelta(minutes=minutes)


def heat(visits, days, total, now):
    """How full it was: {weekday: [percent or None for 24 hours]}, the average of the days."""
    begin, end = midnight(days[0]), min(now, midnight(days[-1] + timedelta(days=1)))
    table = {day.weekday(): [None] * 24 for day in days}
    open_for, filled = Counter(), Counter()     # (weekday, hour) -> seconds
    for store, spans_ in ((open_for, [(begin, end)]), (filled, visits)):
        for a, b in spans_:
            at, b = max(a, begin), min(b, end)
            while at < b:
                # As a length of time, so that the day the clock changes is right too.
                rest = 3600 - at.minute * 60 - at.second - at.microsecond / 1e6
                following = datetime.fromtimestamp(at.timestamp() + rest).astimezone()
                store[at.weekday(), at.hour] += (min(following, b) - at).total_seconds()
                at = following
    for (weekday, hour), seconds in open_for.items():
        if total:
            table[weekday][hour] = min(100.0, 100 * filled[weekday, hour] / seconds / total)
    return table


def report(sessions, before, first, last, total, now):
    """The report for the days first to last. before: the visits of the same time before it."""
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    begin, end = midnight(first), midnight(last + timedelta(days=1))
    visits = spans(sessions, now)
    here = [(s, a, b) for s, (a, b) in zip(sessions, visits) if begin <= a < end]
    came = [s for s, _, _ in here]
    per_day = Counter(a.date() for _, a, _ in here)
    table = heat(visits, days, total, now)
    busiest = max(((v, d, h) for d, row in table.items() for h, v in enumerate(row) if v),
                  default=None)
    done = [(b - a).total_seconds() / 3600 for s, a, b in here if s["left_at"]]
    stays = [0] * len(STAYS)
    for hours in done:
        stays[next(i for i, (_, limit) in enumerate(STAYS) if hours < limit)] += 1
    read = sum(bool(s["plate"]) for s in came)
    return {
        "vehicles": len(came),
        "before": len(before),
        "typical_minutes": round(sorted(done)[len(done) // 2] * 60) if done else None,
        "busiest": busiest and {"percent": round(busiest[0]), "weekday": busiest[1],
                                "hour": busiest[2]},
        "plates_read": round(100 * read / len(came)) if came else None,
        "unread": len(came) - read,
        "heat": [{"weekday": d, "values": table[d]} for d in sorted(table)],
        "days": [{"day": day, "count": per_day[day]} for day in days],
        "stays": [{"name": name, "percent": round(100 * n / len(done)) if done else 0}
                  for (name, _), n in zip(STAYS, stays)],
    }


def period(kind, day):
    """The first and last day of the day, week or month around a day."""
    if kind == "week":
        first = day - timedelta(days=day.weekday())
        return first, first + timedelta(days=6)
    if kind == "month":
        first = day.replace(day=1)
        return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return day, day


def write_csv(path, sessions, names, now):
    """names maps a spot id to its number on the ground."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # Excel needs the mark
        out = csv.writer(f)
        out.writerow(["Plate", "Space", "Entered", "Left", "Minutes"])
        for s, (a, b) in zip(sessions, spans(sessions, now)):
            out.writerow([pretty(s["plate"]), names.get(s["spot_id"]) or s["spot_name"] or s["spot_id"],
                          f"{a:%Y-%m-%d %H:%M}", f"{b:%Y-%m-%d %H:%M}" if s["left_at"] else "",
                          round((b - a).total_seconds() / 60)])
