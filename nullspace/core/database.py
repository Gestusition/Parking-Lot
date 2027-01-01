"""SQLite storage: one row per parking session, one row per gate reading."""
import json
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    spot_id INTEGER NOT NULL,
    plate TEXT,
    needs_check INTEGER NOT NULL DEFAULT 0,
    entered_at TEXT NOT NULL,
    left_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_session ON sessions(spot_id) WHERE left_at IS NULL;
CREATE INDEX IF NOT EXISTS sessions_plate ON sessions(plate);
CREATE TABLE IF NOT EXISTS gate_events (
    id INTEGER PRIMARY KEY,
    plate TEXT NOT NULL,
    confidence REAL NOT NULL,
    needs_check INTEGER NOT NULL DEFAULT 0,
    seen_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    seen_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_alert ON alerts(kind, subject) WHERE ended_at IS NULL;
CREATE INDEX IF NOT EXISTS sessions_entered ON sessions(entered_at);
CREATE INDEX IF NOT EXISTS sessions_left ON sessions(left_at);
CREATE INDEX IF NOT EXISTS gate_events_seen ON gate_events(seen_at);
"""
# Columns that came later. A database from an older version gets them when it is opened.
NEW_COLUMNS = {
    "sessions": {"spot_name": "TEXT",    # the number on the ground, when it is not spot_id
                 "photo": "TEXT",
                 "confidence": "REAL",
                 "misread": "TEXT",      # what was read before a person gave the right plate
                 "checked_at": "TEXT",   # when a person confirmed or corrected the plate
                 "stay_seen_at": "TEXT"},  # when a person closed the alert about a long stay
    "gate_events": {"photo": "TEXT",
                    "others": "TEXT",    # JSON: other plates that it may have been
                    "checked_at": "TEXT"},
}
SESSION = ("id", "spot_id", "spot_name", "plate", "needs_check", "confidence", "photo",
           "entered_at", "left_at", "misread", "checked_at", "stay_seen_at")
GATE = ("id", "plate", "confidence", "needs_check", "photo", "others", "seen_at", "checked_at")


def _text(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _now():
    return _text(datetime.now(timezone.utc))


class DatabaseManager:
    def __init__(self, path="parking.db"):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        with self._lock, self._db:
            self._db.executescript(SCHEMA)
            for table, columns in NEW_COLUMNS.items():
                there = {row[1] for row in self._db.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in there:
                        self._db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        # From here on a write that does not work waits in memory, and the cameras go on.
        self._db.execute("PRAGMA busy_timeout=300")
        self._waiting = deque(maxlen=10_000)
        self._next_try = 0.0
        self.error = None            # text for the status line, None when all is well

    def _write(self, sql, args=()):
        with self._lock:
            self._waiting.append((sql, args))
            if self.error is None:
                self._save_waiting()

    def retry(self, pause=2.0):
        """Try again to store what is waiting. Call this often."""
        with self._lock:
            if self._waiting and time.monotonic() >= self._next_try:
                self._save_waiting()
                self._next_try = time.monotonic() + pause

    def _save_waiting(self):
        """Store the waiting writes in their order. The times in them are the original ones."""
        while self._waiting:
            try:
                with self._db:
                    self._db.execute(*self._waiting[0])
            except (sqlite3.IntegrityError, sqlite3.ProgrammingError):
                self._waiting.popleft()  # would fail every time
                raise
            except sqlite3.DatabaseError as e:  # locked, disk full, read only, damaged
                self.error = f"The database cannot be written ({e}), {len(self._waiting)} entries wait"
                return
            self._waiting.popleft()
        self.error = None

    @property
    def version(self):
        """Another number after every change, to know cheaply whether anything is new."""
        return self._db.total_changes

    def _read(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def open_sessions(self):
        """Return {spot_id: (plate or None, needs_check)} for vehicles still parked."""
        rows = self._read(
            "SELECT spot_id, plate, needs_check FROM sessions WHERE left_at IS NULL")
        return {spot: (plate, bool(check)) for spot, plate, check in rows}

    def open_details(self):
        """Return {spot_id: (has a photo, misread or None when nobody checked the plate)}."""
        rows = self._read("SELECT spot_id, photo, checked_at, misread FROM sessions "
                          "WHERE left_at IS NULL")
        return {spot: (bool(photo), (misread or "") if checked else None)
                for spot, photo, checked, misread in rows}

    def last_spot_id(self):
        """The highest spot number that the history knows."""
        return self._read("SELECT max(spot_id) FROM sessions")[0][0] or 0

    def enter(self, spot_id, name=None):
        self._write(
            "INSERT OR IGNORE INTO sessions(spot_id, spot_name, entered_at) VALUES (?, ?, ?)",
            (spot_id, name, _now()),
        )

    def leave(self, spot_id):
        self._write(
            "UPDATE sessions SET left_at = ? WHERE spot_id = ? AND left_at IS NULL",
            (_now(), spot_id),
        )

    def set_plate(self, spot_id, plate, needs_check=False, confidence=None):
        self._write(
            "UPDATE sessions SET plate = ?, needs_check = ?, confidence = ? "
            "WHERE spot_id = ? AND left_at IS NULL",
            (plate, int(needs_check), confidence, spot_id),
        )

    def set_photo(self, spot_id, name):
        self._write("UPDATE sessions SET photo = ? WHERE spot_id = ? AND left_at IS NULL",
                    (name, spot_id))

    def check_plate(self, session_id, plate):
        """A person says what the plate is. The reading from before stays in `misread`."""
        self._write(
            "UPDATE sessions SET misread = CASE WHEN checked_at IS NULL THEN plate ELSE misread END, "
            "plate = ?, needs_check = 0, confidence = NULL, checked_at = ? WHERE id = ?",
            (plate, _now(), session_id))

    def gate_event(self, plate, confidence, needs_check=False, photo=None, others=()):
        self._write(
            "INSERT INTO gate_events(plate, confidence, needs_check, photo, others, seen_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (plate, confidence, int(needs_check), photo, json.dumps(others), _now()),
        )

    def check_gate_event(self, event_id, plate=None):
        """A person looked at a reading of the entrance. Without a plate it stays as it is."""
        self._write("UPDATE gate_events SET plate = coalesce(?, plate), checked_at = ? WHERE id = ?",
                    (plate, _now(), event_id))

    def stay_seen(self, session_id):
        self._write("UPDATE sessions SET stay_seen_at = ? WHERE id = ?", (_now(), session_id))

    # --- alerts that begin and end: a camera is offline, an area is full ---

    def start_alert(self, kind, subject, since=None):
        self._write("INSERT OR IGNORE INTO alerts(kind, subject, started_at) VALUES (?, ?, ?)",
                    (kind, subject, _text(since) if since else _now()))

    def end_alert(self, kind, subject):
        self._write("UPDATE alerts SET ended_at = ? WHERE kind = ? AND subject = ? "
                    "AND ended_at IS NULL", (_now(), kind, subject))

    def end_all_alerts(self):
        self._write("UPDATE alerts SET ended_at = ? WHERE ended_at IS NULL", (_now(),))

    def alert_seen(self, alert_id):
        self._write("UPDATE alerts SET seen_at = ? WHERE id = ?", (_now(), alert_id))

    # --- questions of the window -----------------------------------------

    def _rows(self, names, table, where="1", args=(), order="", limit=-1):
        rows = self._read(f"SELECT {', '.join(names)} FROM {table} WHERE {where} "
                          f"{'ORDER BY ' + order if order else ''} LIMIT ?", (*args, limit))
        return [dict(zip(names, row)) for row in rows]

    def sessions(self, inside=None, plate="", spots=None, since=None, until=None, limit=-1):
        """Visits, the newest first. inside: True = still parked, False = left, None = both.

        since and until choose the visits that touch this time.
        """
        where, args = ["1"], []
        if inside is not None:
            where.append(f"left_at IS {'' if inside else 'NOT '}NULL")
        if plate:
            where.append("plate LIKE ?")
            args.append(f"%{plate}%")
        if spots is not None:
            where.append(f"spot_id IN ({', '.join('?' * len(spots))})")
            args.extend(spots)
        if since:
            where.append("(left_at IS NULL OR left_at >= ?)")
            args.append(_text(since))
        if until:
            where.append("entered_at < ?")
            args.append(_text(until))
        order = "left_at DESC, id DESC" if inside is False else "entered_at DESC, id DESC"
        return self._rows(SESSION, "sessions", " AND ".join(where), args, order, limit)

    def session(self, session_id):
        return next(iter(self._rows(SESSION, "sessions", "id = ?", (session_id,))), None)

    def visits(self, plate, days=30):
        """How often this plate was here in the last days, the present visit included."""
        since = _text(datetime.now(timezone.utc) - timedelta(days=days))
        return self._read("SELECT count(*) FROM sessions WHERE plate = ? AND entered_at >= ?",
                          (plate, since))[0][0]

    def gate_events(self, since=None, limit=-1, event_id=None):
        if event_id is not None:
            return self._rows(GATE, "gate_events", "id = ?", (event_id,))
        return self._rows(GATE, "gate_events", "seen_at >= ?", (_text(since) if since else "",),
                          "seen_at DESC, id DESC", limit)

    def alerts(self, since):
        """Alerts that are open, or ended after this time."""
        return self._rows(("id", "kind", "subject", "started_at", "ended_at", "seen_at"), "alerts",
                          "ended_at IS NULL OR ended_at >= ?", (_text(since),), "started_at DESC")

    def photos(self):
        """The names of all pictures that the history uses."""
        return {name for name, in self._read(
            "SELECT photo FROM sessions WHERE photo IS NOT NULL "
            "UNION SELECT photo FROM gate_events WHERE photo IS NOT NULL")}

    def find_plate(self, plate):
        """Return the spot where this plate is parked now, or None."""
        rows = self._read(
            "SELECT spot_id FROM sessions WHERE plate = ? AND left_at IS NULL", (plate,))
        return rows[0][0] if rows else None

    def forget_old_plates(self, days):
        """Remove plates and pictures older than this many days. Parking times are kept."""
        limit = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        self._write("UPDATE sessions SET plate = NULL, misread = NULL, photo = NULL WHERE left_at < ?", (limit,))
        self._write("DELETE FROM gate_events WHERE seen_at < ?", (limit,))

    def close(self):
        with self._lock:
            self._save_waiting()
            if self.error:
                print(f"Warning, not stored: {self.error}", flush=True)
            self._db.close()
