"""Numbers for the charts. Everything comes from the visits in the database."""
import csv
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
    filled, hours = {}, {}
    for day in days:
        start = midnight(day)
        row = filled.setdefault(day.weekday(), [0.0] * 24)
        seen = hours.setdefault(day.weekday(), [0.0] * 24)
        today = [(a, b) for a, b in visits if a < start + timedelta(hours=25) and b > start]
        for h in range(24):
            a = datetime.combine(day, time(h)).astimezone()
            b = min(a + timedelta(hours=1), now)
            if b <= a:
                continue
            seen[h] += (b - a).total_seconds()
            row[h] += sum(max(0.0, (min(b, y) - max(a, x)).total_seconds()) for x, y in today)
    return {d: [min(100.0, 100 * filled[d][h] / hours[d][h] / total) if hours[d][h] and total
                else None for h in range(24)] for d in filled}


def report(sessions, before, first, last, total, now):
    """The report for the days first to last. before: the visits of the same time before it."""
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    begin, end = midnight(first), midnight(last + timedelta(days=1))
    came = [s for s in sessions if begin <= moment(s["entered_at"]) < end]
    visits = spans(sessions, now)
    table = heat(visits, days, total, now)
    busiest = max(((v, d, h) for d, row in table.items() for h, v in enumerate(row) if v),
                  default=None)
    done = [(b - a).total_seconds() / 3600 for s, (a, b) in zip(came, spans(came, now))
            if s["left_at"]]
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
        "days": [{"day": day, "count": sum(moment(s["entered_at"]).date() == day for s in came)}
                 for day in days],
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
