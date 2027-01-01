"""What a person should look at: unsure plates, long stays, full areas, dead cameras."""
import time
from datetime import timedelta

from core.plates import SURE, pretty
from core.reports import midnight, moment

OFFLINE_AFTER = 60.0   # seconds; a short break is no news
EVERY = 1.0


class AlertWatch:
    """Runs with the engine, and writes down when a camera fails or an area fills up."""

    def __init__(self, db, settings):
        self.db, self.settings = db, settings
        self._down, self._open, self._next = {}, set(), 0.0
        db.end_all_alerts()      # left over when the program was not closed properly

    def update(self, down, stats, now=None):
        """down: names of dead cameras. stats: camera -> Stats."""
        now = time.monotonic() if now is None else now
        if now < self._next:
            return
        self._next = now + EVERY
        for name in down:
            if now - self._down.setdefault(name, now) >= OFFLINE_AFTER:
                self._start("camera", name)
        for name in [n for n in self._down if n not in down]:
            del self._down[name]
            self._end("camera", name)
        limit = self.settings.alert_full_percent
        for name, s in stats.items():
            seen = s.occupied + s.free
            if not limit or not seen or s.unknown:
                continue
            percent = 100 * s.occupied / seen
            if percent >= limit:
                self._start("full", name)
            elif percent < limit - 5:  # not at once, or one car would switch it on and off
                self._end("full", name)

    def _start(self, kind, name):
        if (kind, name) not in self._open:
            self._open.add((kind, name))
            self.db.start_alert(kind, name)

    def _end(self, kind, name):
        if (kind, name) in self._open:
            self._open.discard((kind, name))
            self.db.end_alert(kind, name)

    def close(self):
        for kind, name in list(self._open):
            self._end(kind, name)


def length(minutes):
    minutes = int(minutes)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60} min"


def unsure(event):
    return bool(event["needs_check"]) or event["confidence"] < SURE


def collect(db, settings, now, place):
    """Return (open alerts, alerts resolved today), the newest first.

    place turns a visit into words such as "Upper deck 611".
    """
    today = midnight(now.date())
    found = []

    def add(kind, item, title, text, at, resolved=None, **more):
        found.append({"kind": kind, "item": item, "title": title, "text": text, "at": at,
                      "resolved": resolved, **more})

    for e in db.gate_events(since=now - timedelta(days=1)):
        checked = moment(e["checked_at"])
        if checked and checked >= today:
            add("gate", e["id"], "Plate checked", pretty(e["plate"]), moment(e["seen_at"]), checked)
        elif not checked and unsure(e):
            add("gate", e["id"], "Check this plate",
                f"Entrance read {pretty(e['plate'])}, {round(e['confidence'] * 100)}% sure",
                moment(e["seen_at"]))
    limit = settings.alert_stay_hours
    for s in db.sessions(since=today):
        came, left, checked = (moment(s[k]) for k in ("entered_at", "left_at", "checked_at"))
        if checked and checked >= today:
            text = pretty(s["plate"])
            if s["misread"] and s["misread"] != s["plate"]:
                text += f", corrected from {pretty(s['misread'])}"
            add("plate", s["id"], "Plate checked", text, came, checked)
        elif s["plate"] and s["needs_check"] and not checked and not left:
            add("plate", s["id"], "Check this plate",
                f"{place(s)} read {pretty(s['plate'])}", came)
        hours = ((left or now) - came).total_seconds() / 3600
        if limit and hours >= limit:
            who = f"{pretty(s['plate']) or 'A vehicle'} in {place(s)}"
            seen, since = moment(s["stay_seen_at"]), came + timedelta(hours=limit)
            add("stay", s["id"], f"Over {limit:g} hours" if not left else "Left after a long stay",
                who if not left else f"{who}, {length(hours * 60)}", since, seen or left)
    for a in db.alerts(today):
        began, ended = moment(a["started_at"]), moment(a["ended_at"])
        seen = moment(a["seen_at"])
        took = length(((ended or now) - began).total_seconds() / 60)
        if a["kind"] == "camera":
            title = f"{a['subject']} camera {'was' if ended else 'is'} offline"
            text = f"Back after {took}" if ended else f"For {took}, trying again"
        else:
            title = f"{a['subject']} {'was' if ended else 'is'} nearly full"
            text = f"For {took}"
        add(a["kind"], a["id"], title, text, began, ended or seen, subject=a["subject"])
    waiting = sorted((a for a in found if not a["resolved"]), key=lambda a: a["at"], reverse=True)
    done = sorted((a for a in found if a["resolved"]), key=lambda a: a["resolved"], reverse=True)
    return waiting, done
