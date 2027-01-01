"""SQLite storage: one row per parking session, one row per gate reading."""
import sqlite3
import threading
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
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseManager:
    def __init__(self, path="parking.db"):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        with self._lock, self._db:
            self._db.executescript(SCHEMA)

    def _write(self, sql, args=()):
        with self._lock, self._db:
            return self._db.execute(sql, args).rowcount

    def _read(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def open_sessions(self):
        """Return {spot_id: (plate or None, needs_check)} for vehicles still parked."""
        rows = self._read(
            "SELECT spot_id, plate, needs_check FROM sessions WHERE left_at IS NULL")
        return {spot: (plate, bool(check)) for spot, plate, check in rows}

    def enter(self, spot_id):
        self._write(
            "INSERT OR IGNORE INTO sessions(spot_id, entered_at) VALUES (?, ?)",
            (spot_id, _now()),
        )

    def leave(self, spot_id):
        self._write(
            "UPDATE sessions SET left_at = ? WHERE spot_id = ? AND left_at IS NULL",
            (_now(), spot_id),
        )

    def set_plate(self, spot_id, plate, needs_check=False):
        self._write(
            "UPDATE sessions SET plate = ?, needs_check = ? "
            "WHERE spot_id = ? AND left_at IS NULL",
            (plate, int(needs_check), spot_id),
        )

    def gate_event(self, plate, confidence, needs_check=False):
        self._write(
            "INSERT INTO gate_events(plate, confidence, needs_check, seen_at) "
            "VALUES (?, ?, ?, ?)",
            (plate, confidence, int(needs_check), _now()),
        )

    def find_plate(self, plate):
        """Return the spot where this plate is parked now, or None."""
        rows = self._read(
            "SELECT spot_id FROM sessions WHERE plate = ? AND left_at IS NULL", (plate,))
        return rows[0][0] if rows else None

    def forget_old_plates(self, days):
        """Remove plates older than this many days. Parking times are kept."""
        limit = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        self._write("UPDATE sessions SET plate = NULL WHERE left_at < ?", (limit,))
        self._write("DELETE FROM gate_events WHERE seen_at < ?", (limit,))

    def close(self):
        with self._lock:
            self._db.close()
