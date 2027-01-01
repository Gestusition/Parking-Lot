"""Everything the window can ask for or do. The pages in gui/qml only show what this returns."""
import json
import os
import re
from dataclasses import fields, replace
from datetime import datetime, timedelta

from PySide6.QtCore import Property, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from core import alerts, reports
from core.config import Settings
from core.engine import ENTRANCE
from core.photos import Photos
from core.plan import plan
from core.plates import as_turkish, clean, pretty
from core.reports import moment
from gui.editor import Editor
from gui.items import Frames
from gui.worker import Worker

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Only the window uses these, so that changing them does not restart the cameras.
ONLY_WINDOW = {"theme"}


class Backend(QObject):
    changed = Signal()               # counts, states and messages: about once a second
    historyChanged = Signal()        # visits, plates or alerts are different now
    settingsChanged = Signal()
    layoutChanged = Signal()         # spots were added, moved or removed
    lostChanged = Signal()

    def __init__(self, settings, settings_path, manager, db, display, notices=(), sign_url=""):
        super().__init__()
        self._settings, self._path = settings, settings_path
        self.manager, self.db, self._display = manager, db, display
        self._notices, self._sign = "\n".join(notices), sign_url
        self._status, self._device = "", ""
        self._worker = None
        self._stopping = self._then = None   # a worker that closes its cameras, what follows
        self._photos = Photos()
        self._frames = Frames(manager, self)
        self._editor = Editor(manager, self._frames, lambda: self._settings, self)
        self._snapshot, self._history, self._seen = None, None, None
        self._timer = QTimer(self, interval=1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(lambda _: self.settingsChanged.emit())
        self.refresh()

    # --- running ----------------------------------------------------------

    @Slot()
    def start(self):
        if self._worker or self._stopping:
            return
        self._status = "Loading the models..."
        worker = self._worker = Worker(self._settings, self.manager, self.db, self._display)
        worker.picture.connect(self._picture)
        worker.status.connect(self._set_status)
        worker.failed.connect(self._failed)
        worker.device.connect(self._set_device)
        worker.start()
        self.refresh()

    def stop(self, then=None):
        """Stop without freezing the window. then() runs when the cameras are closed."""
        if self._worker:
            self._stopping, self._worker, self._then = self._worker, None, then
            self._stopping.finished.connect(self._stopped)
            self._stopping.ask_to_stop()
            if self._stopping.isFinished():  # ended before the line above
                self._stopped()
        elif self._stopping:
            self._then = then or self._then
        elif then:
            then()
        self._device = self._status = ""
        for name in self._frames.live:
            self._frames.live[name] = False
            self._frames.changed.emit(name)
        self.refresh()

    @Slot()
    def pause(self):
        self.stop()

    def _stopped(self):
        if not self._stopping:
            return
        self._stopping.wait()
        then, self._stopping, self._then = self._then, None, None
        self.refresh()
        if then:
            then()

    def close(self):
        """Call this when the window is hidden: closing the cameras can take seconds."""
        self._timer.stop()
        self.stop()
        if self._stopping:
            self._stopping.wait()
            self._stopping = None    # its signal still comes, and finds nothing to do

    def _picture(self, camera, image, boxes, live):
        if self._worker:
            self._frames.put(camera, image, boxes, live)

    def _set_status(self, text):
        if self._worker and text != self._status:
            self._status = text
            self.refresh()

    def _set_device(self, text):
        self._device = text
        self.refresh()

    def _failed(self, text):
        self.stop()
        self._status = text
        self.refresh()

    @Slot()
    def refresh(self):
        """Look at the numbers, and tell the window only when something is different."""
        now = datetime.now().astimezone()
        snapshot = {
            "clock": f"{now:%H:%M}", "running": self._worker is not None,
            "busy": self._stopping is not None, "status": self._status, "device": self._device,
            "notices": self._notices, "cameras": self._cameras(), "totals": self._stats()}
        if snapshot != self._snapshot:
            new_minute = not self._snapshot or snapshot["clock"] != self._snapshot["clock"]
            self._snapshot = snapshot
            self.changed.emit()
            if new_minute:          # every "1 h 20 min" in the window
                self._history = None
        version = self.db.version
        if self._history is None or version != self._seen:
            self._seen = version
            history = self._read_history(now)
            if history != self._history:
                self._history = history
                self.historyChanged.emit()

    def _stats(self, camera=None):
        s = self.manager.get_stats(camera)
        known = self._worker is not None and s.total > s.unknown
        return {"free": s.free, "taken": s.occupied, "total": s.total, "unknown": s.unknown,
                "known": known}

    def _cameras(self):
        found = []
        for name in self._settings.cameras:
            state = "off"
            if self._worker:
                state = {True: "live", False: "offline"}.get(self._frames.live.get(name), "waiting")
            found.append({"name": name, "gate": False, "state": state, **self._stats(name)})
        if self._settings.gate_source and self._settings.plates_enabled:
            live = self._frames.live.get(ENTRANCE)
            found.append({"name": ENTRANCE, "gate": True, "total": 0, "free": 0, "taken": 0,
                          "unknown": 0, "known": False,
                          "state": "off" if not self._worker else "live" if live else "waiting"
                          if live is None else "offline"})
        return found

    # --- properties --------------------------------------------------------

    clock = Property(str, lambda self: self._snapshot["clock"], notify=changed)
    running = Property(bool, lambda self: self._snapshot["running"], notify=changed)
    busy = Property(bool, lambda self: self._snapshot["busy"], notify=changed)
    status = Property(str, lambda self: self._snapshot["status"], notify=changed)
    device = Property(str, lambda self: self._snapshot["device"], notify=changed)
    notices = Property(str, lambda self: self._snapshot["notices"], notify=changed)
    cameras = Property("QVariant", lambda self: self._snapshot["cameras"], notify=changed)
    totals = Property("QVariant", lambda self: self._snapshot["totals"], notify=changed)
    latest = Property("QVariant", lambda self: self._history["latest"], notify=historyChanged)
    inside = Property(int, lambda self: self._history["inside"], notify=historyChanged)
    openAlerts = Property("QVariant", lambda self: self._history["open"], notify=historyChanged)
    doneAlerts = Property("QVariant", lambda self: self._history["done"], notify=historyChanged)
    frames = Property(QObject, lambda self: self._frames, constant=True)
    editor = Property(QObject, lambda self: self._editor, constant=True)
    signUrl = Property(str, lambda self: self._sign, constant=True)
    firstStart = Property(bool, lambda self: not os.path.exists(self._path), notify=settingsChanged)
    canCompare = Property(bool, lambda self: self._settings.reference_fallback, notify=settingsChanged)
    stayHours = Property(float, lambda self: self._settings.alert_stay_hours, notify=settingsChanged)

    theme = Property(str, lambda self: self._settings.theme, notify=settingsChanged)

    @Property(bool, notify=settingsChanged)
    def dark(self):
        if self._settings.theme == "system":
            return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        return self._settings.theme == "dark"

    @Slot()
    def hideNotices(self):
        self._notices = ""
        self.refresh()

    # --- visits -------------------------------------------------------------

    def _photo(self, name):
        path = self._photos.path(name)
        return QUrl.fromLocalFile(os.path.abspath(path)) if name else QUrl()

    def _labels(self):
        return {s["id"]: s for s in self.manager.describe()}

    def _space(self, visit, spots):
        """The number on the ground; also for a spot that does not exist any more."""
        spot = spots.get(visit["spot_id"])
        return spot["label"] if spot else visit["spot_name"] or str(visit["spot_id"])

    def _place(self, visit, spots):
        spot = spots.get(visit["spot_id"])
        many = len(self._settings.cameras) > 1
        area = f"{spot['cameras'][0]} " if spot and many else "Space "
        return area + self._space(visit, spots)

    def _visit(self, s, spots, now):
        came, left = moment(s["entered_at"]), moment(s["left_at"])
        minutes = ((left or now) - came).total_seconds() / 60
        limit = self._settings.alert_stay_hours * 60
        return {"id": s["id"], "spot": s["spot_id"], "space": self._space(s, spots),
                "place": self._place(s, spots), "plate": pretty(s["plate"]),
                "check": bool(s["needs_check"] and s["plate"]), "photo": self._photo(s["photo"]),
                "entered": _when(came, now), "left": _when(left, now) if left else "",
                "stay": alerts.length(minutes), "minutes": minutes, "inside": left is None,
                "long": bool(limit and left is None and minutes >= limit)}

    def _read_history(self, now):
        spots = self._labels()
        events = []
        for s in self.db.sessions(limit=40):
            events.append((moment(s["entered_at"]), "in", s))
        for s in self.db.sessions(inside=False, limit=40):
            events.append((moment(s["left_at"]), "out", s))
        for e in self.db.gate_events(limit=40, since=now - timedelta(days=1)):
            events.append((moment(e["seen_at"]), "gate", e))
        events.sort(key=lambda e: e[0], reverse=True)
        latest = []
        for at, kind, e in events[:40]:
            spot = spots.get(e.get("spot_id"))
            if kind == "gate":
                text = "Seen at the entrance"
            else:
                text = f"{'Parked' if kind == 'in' else 'Left'}, {_low(self._place(e, spots))}"
            latest.append({"kind": kind, "id": e["id"], "plate": pretty(e["plate"]), "text": text,
                           "camera": spot["cameras"][0] if spot else "", "time": _when(at, now), "photo": self._photo(e["photo"])})
        waiting, done = alerts.collect(self.db, self._settings, now,
                                       lambda s: self._place(s, spots))
        inside = self.db.sessions(inside=True)
        return {"latest": latest, "inside": len(inside),
                "open": [_alert(a, now) for a in waiting], "done": [_alert(a, now) for a in done],
                "key": [(s["id"], s["plate"], s["photo"]) for s in inside]}

    @Slot(str, str, str, result="QVariant")
    def vehicles(self, which, camera, plate):
        """which is inside, left or all."""
        now, spots = datetime.now().astimezone(), self._labels()
        ids = [i for i, s in spots.items() if camera in s["cameras"]] if camera else None
        found = self.db.sessions(inside={"inside": True, "left": False}.get(which), spots=ids,
                                 plate=clean(plate), limit=500)
        rows = [self._visit(s, spots, now) for s in found]
        return sorted(rows, key=lambda v: -v["minutes"]) if which == "inside" else rows

    @Slot(int, result="QVariant")
    def vehicle(self, session_id):
        """Everything about one visit."""
        s = self.db.session(session_id)
        if not s:
            return {}
        now, spots = datetime.now().astimezone(), self._labels()
        came, left = moment(s["entered_at"]), moment(s["left_at"])
        visits = self.db.visits(s["plate"]) if s["plate"] else 0
        story = []
        if s["plate"]:
            for e in self.db.gate_events(since=came - timedelta(minutes=30)):
                at = moment(e["seen_at"])
                if e["plate"] == s["plate"] and at <= came:
                    story.append({"time": _when(at, now), "text": "Plate read at the entrance"})
                    break
        story.append({"time": _when(came, now), "text": f"Parked in {_low(self._place(s, spots))}"})
        if s["checked_at"]:
            what = ("Plate corrected by hand" if s["misread"] != s["plate"]
                    else "Plate confirmed by hand")
            story.append({"time": _when(moment(s["checked_at"]), now), "text": what})
        story.append({"time": _when(left or now, now), "text": "Left" if left else "Still inside"})
        confidence = s["confidence"]
        return {**self._visit(s, spots, now), "story": story,
                "confidence": "Checked by hand" if s["checked_at"] else
                f"{round(confidence * 100)}%" if confidence is not None else "",
                "visits": f"{visits - 1} in the last 30 days" if visits > 1 else
                "First visit in 30 days" if visits else ""}

    @Slot(int, str, result=str)
    def correctPlate(self, session_id, text):
        """Returns what is wrong, or an empty text."""
        plate = as_turkish(text) if clean(text) == (as_turkish(text) or "") else clean(text)
        if not 4 <= len(plate) <= 10:
            return "A plate has 4 to 10 letters and digits."
        s = self.db.session(session_id)
        if not s:
            return "This visit does not exist any more."
        self.db.check_plate(session_id, plate)
        if not s["left_at"]:
            self.manager.correct_plate(s["spot_id"], plate)
        self._history = None
        self.refresh()
        return ""

    @Slot(str, result="QVariant")
    def search(self, text):
        plate = clean(text)
        if not plate:
            return []
        now, spots = datetime.now().astimezone(), self._labels()
        inside = self.db.sessions(inside=True, plate=plate, limit=5)
        left = self.db.sessions(inside=False, plate=plate, limit=4)
        return [self._visit(s, spots, now) for s in inside + left]

    # --- the live page ------------------------------------------------------

    @Slot(str, float, float, result=int)
    def spotAt(self, camera, x, y):
        return self.manager.spot_at(x, y, camera) or 0

    @Slot(int, result="QVariant")
    def spot(self, spot_id):
        """What is in a spot now, and how its day was."""
        now, spots = datetime.now().astimezone(), self._labels()
        s = spots.get(spot_id)
        if not s:
            return {}
        today = reports.midnight(now.date())
        visits = self.db.sessions(spots=[spot_id], since=today)
        day = []
        taken = 0.0
        for a, b in reports.spans(visits, now):
            a = max(a, today)
            taken += (b - a).total_seconds() / 60
            day.append({"from": (a - today).total_seconds() / 86400,
                        "to": (b - today).total_seconds() / 86400, "now": b == now})
        here = next((v for v in visits if not v["left_at"]), None)
        known = self._worker is not None and s["taken"] is not None
        return {"id": spot_id, "space": s["label"], "row": s["row"], "camera": s["cameras"][0],
                "state": "unknown" if not known else "taken" if s["taken"] else "free",
                "visit": self._visit(here, spots, now) if here and s["taken"] is not False else {},
                "day": day, "text": "Nobody parked here today." if not day else
                f"{len(day)} {'car' if len(day) == 1 else 'cars'} parked here today. "
                f"Taken for {alerts.length(taken)} in total."}

    @Slot(str, result="QVariant")
    def rows(self, camera):
        """Every row of a camera with its spots. Without a camera: one line for every camera."""
        found = {}
        for s in self.manager.describe(camera):
            found.setdefault(s["row"], []).append(s["taken"])
        known = self._worker is not None
        return [{"name": f"Row {name}" if name else "Other spaces" if len(found) > 1 else "Spaces",
                 "free": sum(t is False for t in spots) if known else 0, "known": known,
                 "spots": [("unknown" if t is None or not known else "taken" if t else "free")
                           for t in spots]}
                for name, spots in sorted(found.items(), key=lambda r: (not r[0], r[0]))]

    @Slot(str, result="QVariant")
    def today(self, camera):
        """How many cars were inside, today and yesterday. The hours count from midnight."""
        now = datetime.now().astimezone()
        today = reports.midnight(now.date())
        yesterday = reports.midnight(now.date() - timedelta(days=1))
        ids = [s["id"] for s in self.manager.describe(camera)] if camera else None
        visits = reports.spans(self.db.sessions(spots=ids, since=yesterday), now)
        line = reports.curve(visits, today, now, 30)
        before = reports.curve(visits, yesterday, today, 30)
        best = max(line, key=lambda p: p[1])
        at = today + timedelta(hours=best[0])
        # A few cars that stay overnight are no reason to show the whole night.
        some = max(n for _, n in line + before) * 0.5
        first = min([h for h, n in line + before if n > some], default=7)
        return {"today": [{"h": h, "n": n} for h, n in line],
                "yesterday": [{"h": h, "n": n} for h, n in before] if any(n for _, n in before) else [],
                "now": line[-1][1], "first": min(int(first), 7),
                "busiest": f"Busiest at {at:%H:%M} with {best[1]} car{'s' * (best[1] != 1)}"
                if best[1] else ""}

    @Slot(str, result="QVariant")
    def plan(self, camera):
        spots = self.manager.describe(camera)
        image = self._frames.images.get(camera)
        aspect = image.width() / image.height() if image else 16 / 9
        made = plan(spots, [i["spots"] for i in self.manager.layout(camera) if i["kind"] == "row"],
                    aspect)
        by_id = {s["id"]: s for s in spots}
        now = datetime.now().astimezone()
        since = {s["spot_id"]: (now - moment(s["entered_at"])).total_seconds() / 3600
                 for s in self.db.sessions(inside=True)}
        limit, known = self._settings.alert_stay_hours, self._worker is not None
        for bay in made["bays"]:
            s = by_id[bay["id"]]
            hours = since.get(s["id"], 0.0)
            bay.update(label=s["label"], hours=hours, long=bool(limit and hours >= limit),
                       state="unknown" if s["taken"] is None or not known
                       else "taken" if s["taken"] else "free")
        return made

    @Slot()
    def openSign(self):
        QDesktopServices.openUrl(QUrl(self._sign))

    @Slot()
    def calibrate(self):
        if self._worker:
            self._worker.calibrate()

    # --- alerts ---------------------------------------------------------------

    @Slot(str, int, result="QVariant")
    def alert(self, kind, item):
        """What a person needs to decide about one alert."""
        now = datetime.now().astimezone()
        if kind == "gate":
            e = next(iter(self.db.gate_events(event_id=item)), None)
            if not e:
                return {}
            guesses = [(e["plate"], e["confidence"]), *json.loads(e["others"] or "[]")]
            return {"where": ENTRANCE, "time": f"{moment(e['seen_at']):%H:%M:%S}",
                    "photo": self._photo(e["photo"]), "checked": bool(e["checked_at"]),
                    "close": _url(self._photos.close_up(e["photo"])),
                    "guesses": [{"plate": pretty(p), "sure": f"{round(c * 100)}% sure"}
                                for p, c in guesses]}
        if kind in ("plate", "stay"):
            v = self.vehicle(item)
            if kind == "plate" and v:
                v.update(where=v["place"], time=v["entered"], close=QUrl(), checked=not v["check"],
                         guesses=[{"plate": v["plate"], "sure": f"{v['confidence']} sure"
                                   if v["confidence"].endswith("%") else ""}])
            return v
        a = next((a for a in self._history["open"] + self._history["done"]
                  if a["kind"] == kind and a["item"] == item), {})
        return {**a, "clock": f"{now:%H:%M}"}

    @Slot(str, int, str, result=str)
    def confirmPlate(self, kind, item, text):
        if kind == "plate":
            return self.correctPlate(item, text)
        plate = clean(text)
        if not 4 <= len(plate) <= 10:
            return "A plate has 4 to 10 letters and digits."
        self.db.check_gate_event(item, plate)
        self._history = None
        self.refresh()
        return ""

    @Slot(str, int)
    def dismiss(self, kind, item):
        """Close an alert without changing anything."""
        if kind == "gate":
            self.db.check_gate_event(item)
        elif kind == "plate":
            s = self.db.session(item)
            if s and s["plate"]:
                self.correctPlate(item, s["plate"])
        elif kind == "stay":
            self.db.stay_seen(item)
        else:
            self.db.alert_seen(item)
        self._history = None
        self.refresh()

    # --- reports ----------------------------------------------------------------

    def _period(self, kind, steps):
        day = datetime.now().date()
        for _ in range(abs(steps)):
            first, last = reports.period(kind, day)
            day = first - timedelta(days=1) if steps < 0 else last + timedelta(days=1)
        return reports.period(kind, day)

    def _sessions(self, first, last, camera):
        ids = [s["id"] for s in self.manager.describe(camera)] if camera else None
        return self.db.sessions(spots=ids, since=reports.midnight(first),
                                until=reports.midnight(last + timedelta(days=1)))

    @Slot(str, int, str, result="QVariant")
    def report(self, kind, steps, camera):
        """kind is day, week or month. steps: 0 = the present one, -1 = the one before."""
        now = datetime.now().astimezone()
        first, last = self._period(kind, steps)
        old_first, old_last = self._period(kind, steps - 1)
        begin = reports.midnight(old_first)
        # An unfinished week is compared with the same part of the week before.
        part = min(now, reports.midnight(last + timedelta(days=1))) - reports.midnight(first)
        before = [s for s in self._sessions(old_first, old_last, camera)
                  if begin <= moment(s["entered_at"]) < begin + part]
        total = self.manager.get_stats(camera or None).total
        r = reports.report(self._sessions(first, last, camera), before, first, last, total, now)
        typical, busy = r["typical_minutes"], r["busiest"]
        change = (round(100 * (r["vehicles"] - r["before"]) / r["before"]) if r["before"] else None)
        period = {"day": "the day before", "week": "the week before", "month": "the month before"}[kind]
        forgotten = (now.date() - first).days > self._settings.plate_retention_days
        return {
            "title": _range(kind, first, last), "future": steps >= 0,
            "cards": [
                {"name": "Vehicles", "value": f"{r['vehicles']:,}",
                 "note": "" if change is None else f"Same as {period}" if not change else
                 f"{abs(change)}% {'more' if change > 0 else 'fewer'} than {period}"},
                {"name": "Typical stay", "value": alerts.length(typical) if typical is not None else "-",
                 "note": "Half stay longer, half leave sooner" if typical is not None else ""},
                {"name": "Busiest hour", "value": f"{WEEKDAYS[busy['weekday']]} {busy['hour']:02}:00"
                 if busy else "-", "note": f"{busy['percent']}% full" if busy else ""},
                {"name": "Plates read", "value": "-" if r["plates_read"] is None or forgotten
                 else f"{r['plates_read']}%", "note": "Older plates are deleted" if forgotten else
                 f"{r['unread']} without a plate" if r["vehicles"] else ""}],
            "heat": [{"name": WEEKDAYS[h["weekday"]], "values": [-1 if v is None else v
                                                                for v in h["values"]]}
                     for h in r["heat"]],
            "busyDay": busy["weekday"] if busy else -1, "busyHour": busy["hour"] if busy else -1,
            "days": [{"name": f"{d['day']:%a}" if kind != "month" else str(d["day"].day),
                      "count": d["count"]} for d in r["days"]],
            "stays": r["stays"], "empty": not r["vehicles"]}

    @Slot(QUrl, str, int, str, result=str)
    def exportReport(self, url, kind, steps, camera):
        first, last = self._period(kind, steps)
        return self._write_csv(url, self._sessions(first, last, camera))

    @Slot(QUrl, str, str, str, result=str)
    def exportVehicles(self, url, which, camera, plate):
        ids = [v["id"] for v in self.vehicles(which, camera, plate)]
        return self._write_csv(url, [self.db.session(i) for i in ids])

    def _write_csv(self, url, sessions):
        names = {i: s["label"] for i, s in self._labels().items()}
        try:
            reports.write_csv(url.toLocalFile(), sessions, names, datetime.now().astimezone())
        except OSError as e:
            return f"The file could not be written: {e.strerror}"
        return ""

    # --- settings ------------------------------------------------------------

    @Slot(result="QVariant")
    def settings(self):
        values = {f.name: getattr(self._settings, f.name) for f in fields(Settings)}
        values["cameras"] = [{"name": n, "source": str(s)} for n, s in self._settings.cameras.items()]
        return values

    @Slot("QVariant", result=str)
    def saveSettings(self, values):
        """Returns what is wrong, or an empty text. Restarts the cameras only when needed."""
        try:
            values = dict(values)
            lines = [(c["name"].strip(), c["source"].strip()) for c in values.pop("cameras")]
            if not all(re.fullmatch(r"[\w -]+", name) and source for name, source in lines):
                raise ValueError("A camera needs a name of letters and digits, and a source.")
            cameras = Settings.parse_cameras("\n".join(map(" = ".join, lines)))
            if ENTRANCE in cameras:
                raise ValueError(f"'{ENTRANCE}' is the name of the plate camera. Choose another one.")
            old = self._settings
            kinds = {f.name: type(getattr(old, f.name)) for f in fields(Settings)}
            new = replace(old, cameras=cameras, **{k: kinds[k](v) for k, v in values.items()
                                                   if k in kinds})
        except (ValueError, KeyError) as e:
            return str(e)
        first = self.firstStart
        new.save(self._path)
        quiet = not first and all(getattr(old, f.name) == getattr(new, f.name) for f in fields(Settings)
                    if f.name not in ONLY_WINDOW)
        if quiet:
            self._settings = new
            self.settingsChanged.emit()
            return ""

        def apply():
            self._settings = new
            self._frames.drop({*new.cameras, ENTRANCE})
            self._history = None
            self.start()
            self.settingsChanged.emit()
            self.lostChanged.emit()

        self.stop(then=apply)
        return ""

    @Slot(str)
    def setTheme(self, theme):
        self._settings = replace(self._settings, theme=theme)
        if os.path.exists(self._path):
            self._settings.save(self._path)
        self.settingsChanged.emit()

    @Property("QVariant", notify=lostChanged)
    def lost(self):
        """Cameras that are gone from the settings but still have spots."""
        return [{"name": n, "count": c} for n, c in self.manager.cameras_of_spots().items()
                if n not in self._settings.cameras]

    @Slot(str, str)
    def moveSpots(self, old, new):
        """new is a camera, or empty to delete the spots."""
        if new:
            self.manager.move_spots(old, new)
        else:
            self.manager.delete_spots_of(old)
        self.manager.save()
        self.lostChanged.emit()
        self.spotsChanged()

    @Slot()
    def spotsChanged(self):
        for camera in list(self._frames.images):
            self._frames.read_spots(camera)
        self._history = None
        self.refresh()
        self.layoutChanged.emit()


def _when(at, now):
    """14:31 today, otherwise with the day."""
    return f"{at:%H:%M}" if at.date() == now.date() else f"{at.day} {at:%b %H:%M}"


def _low(place):
    """"Space 5" in the middle of a sentence. Names of cameras keep their capitals."""
    return "space" + place[5:] if place.startswith("Space ") else place


def _url(path):
    return QUrl.fromLocalFile(os.path.abspath(path)) if path else QUrl()


def _alert(a, now):
    return {"kind": a["kind"], "item": a["item"], "title": a["title"], "text": a["text"],
            "time": _when(a["resolved"] or a["at"], now), "open": not a["resolved"],
            "subject": a.get("subject", "")}


def _range(kind, first, last):
    if kind == "day":
        return f"{first:%A}, {first.day} {first:%B}"
    if kind == "month":
        return f"{first:%B %Y}"
    start = f"{first.day}" if first.month == last.month else f"{first.day} {first:%B}"
    return f"{start} to {last.day} {last:%B}"
