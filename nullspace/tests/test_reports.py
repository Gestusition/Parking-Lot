import csv
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from core import alerts, reports
from core.config import Settings
from core.database import DatabaseManager
from core.parking_manager import Stats

NOON = datetime(2026, 12, 18, 12, 0).astimezone()  # a Friday


def visit(hours_ago, stayed=None, plate="34ABC123", **more):
    came = NOON - timedelta(hours=hours_ago)
    left = came + timedelta(hours=stayed) if stayed is not None else None
    return {"id": 1, "spot_id": 1, "spot_name": None, "plate": plate, "entered_at": came.isoformat(),
            "left_at": left and left.isoformat(), **more}


@pytest.fixture
def db(tmp_path):
    d = DatabaseManager(str(tmp_path / "p.db"))
    yield d
    d.close()


def insert(db, hours_ago, stayed=None, spot=1, now=None, **more):
    now = now or datetime.now().astimezone()
    came = now - timedelta(hours=hours_ago)
    row = {"spot_id": spot, "entered_at": reports.datetime.isoformat(came), **more}
    if stayed is not None:
        row["left_at"] = (came + timedelta(hours=stayed)).isoformat()
    db._write(f"INSERT INTO sessions({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
              tuple(row.values()))


def test_curve_counts_who_is_inside():
    visits = reports.spans([visit(4, 2), visit(1)], NOON)
    points = dict(reports.curve(visits, NOON - timedelta(hours=5), NOON, 60))
    assert points == {0: 0, 1: 1, 2: 1, 3: 0, 4: 1, 5: 1}


def test_report_of_a_day():
    sessions = [visit(3, 1), visit(2, 1), visit(1, None, plate=None), visit(30, 1)]
    day = NOON.date()
    r = reports.report(sessions, [1, 2], day, day, 4, NOON)
    assert (r["vehicles"], r["before"], r["plates_read"], r["unread"]) == (3, 2, 67, 1)
    assert r["typical_minutes"] == 60 and r["days"] == [{"day": day, "count": 3}]
    hours = r["heat"][0]["values"]
    assert hours[9:12] == [25, 25, 25] and hours[8] == 0 and hours[12:] == [None] * 12
    assert sum(s["percent"] for s in r["stays"]) == 100
    empty = reports.report([], [], day, day, 0, NOON)
    assert empty["busiest"] is None and empty["typical_minutes"] is None


def test_periods():
    assert reports.period("week", date(2026, 12, 18)) == (date(2026, 12, 14), date(2026, 12, 20))
    assert reports.period("month", date(2026, 12, 18)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert reports.period("month", date(2026, 2, 5))[1] == date(2026, 2, 28)


def test_csv_opens_in_excel(tmp_path):
    path = tmp_path / "x.csv"
    reports.write_csv(path, [visit(2, 1), visit(1, None, plate=None)], {1: "641"}, NOON)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[1] == ["34 ABC 123", "641", "2026-12-18 10:00", "2026-12-18 11:00", "60"]
    assert rows[2][0] == "" and rows[2][3] == ""


def test_old_database_gets_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript("""CREATE TABLE sessions (id INTEGER PRIMARY KEY, spot_id INTEGER NOT NULL,
        plate TEXT, needs_check INTEGER NOT NULL DEFAULT 0, entered_at TEXT NOT NULL, left_at TEXT);
        INSERT INTO sessions(spot_id, plate, entered_at) VALUES (7, '34ABC123', '2026-12-18T09:00:00+00:00')""")
    old.close()
    for _ in range(2):  # the second time nothing is left to do
        db = DatabaseManager(path)
        assert db.sessions(inside=True)[0]["plate"] == "34ABC123"
        assert db.open_details() == {7: (False, None)}
        db.close()


def test_search_and_visits(db):
    insert(db, 2, plate="34ABC123")
    insert(db, 9, 1, plate="34ABC123")
    insert(db, 3, 1, spot=2, plate="06XYZ99")
    assert [s["plate"] for s in db.sessions(plate="ABC")] == ["34ABC123"] * 2
    assert len(db.sessions(inside=False)) == 2 and len(db.sessions(spots=[2])) == 1
    assert db.visits("34ABC123") == 2


def place(s):
    return f"space {s['spot_id']}"


def collect(db, **settings):
    return alerts.collect(db, Settings(**settings), datetime.now().astimezone(), place)


def test_unsure_plate_waits_until_a_person_looked(db):
    db.gate_event("34SRV461", .72, others=[("34SRY461", .21)])
    db.gate_event("34ABC123", .95)
    (a,), done = collect(db)
    assert a["kind"] == "gate" and "72% sure" in a["text"] and not done
    assert db.gate_events(event_id=a["item"])[0]["others"] == '[["34SRY461", 0.21]]'
    db.check_gate_event(a["item"], "34SRY461")
    waiting, (b,) = collect(db)
    assert not waiting and b["text"] == "34 SRY 461"


def test_corrected_plate_is_told(db):
    db.enter(1)
    db.set_plate(1, "34OZB802", needs_check=True)
    (a,), _ = collect(db)
    assert a["kind"] == "plate"
    db.check_plate(a["item"], "34DZB802")
    assert "corrected from" in collect(db)[1][0]["text"]
    assert db.open_details()[1] == (False, "34OZB802")


def test_long_stay(db):
    insert(db, 9, plate="34ABC123")
    (a,), _ = collect(db)
    assert a["kind"] == "stay" and "Over 8 hours" == a["title"]
    assert collect(db, alert_stay_hours=0.0) == ([], [])
    db.stay_seen(a["item"])
    assert collect(db)[0] == [] and len(collect(db)[1]) == 1


def test_camera_and_full_area(db):
    watch = alerts.AlertWatch(db, Settings())
    full, empty = {"1": Stats(20, 20, 0, 0)}, {"1": Stats(20, 5, 15, 0)}
    watch.update(["1"], full, now=100)
    watch.update(["1"], full, now=130)
    assert [a["kind"] for a in collect(db)[0]] == ["full"]  # a short break is no news
    watch.update(["1"], {"1": Stats(20, 20, 0, 20)}, now=161)
    assert {a["kind"] for a in collect(db)[0]} == {"full", "camera"}
    watch.update([], empty, now=170)
    waiting, done = collect(db)
    assert not waiting and {a["kind"] for a in done} == {"full", "camera"}


def test_alerts_of_a_crash_do_not_stay_open(db):
    db.start_alert("camera", "1")
    alerts.AlertWatch(db, Settings())
    assert collect(db)[0] == []
