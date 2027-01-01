import argparse
import glob
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))


OLD_FOLDER = os.path.join(os.path.dirname(ROOT), "Parking-Lot")  # the name until January 2027
DATA = ("settings.json*", "parking_spots.json*", "parking.db*", "empty_reference.npz", "photos",
        "measure", "models")


def bring_old_data(old=OLD_FOLDER, new=ROOT):
    """Move the files of the user out of the folder with the old name. Returns what was moved."""
    def found(folder):
        return [path for pattern in DATA for path in glob.glob(os.path.join(glob.escape(folder), pattern))]

    if os.path.exists(os.path.join(old, "main.py")) or any(
            os.path.basename(p).startswith(("settings", "parking")) for p in found(new)):
        return []        # the old program is still in use, or there is newer data here
    moved = []
    for path in found(old):
        target = os.path.join(new, os.path.basename(path))
        if not os.path.exists(target):
            shutil.move(path, target)
            moved.append(os.path.basename(path))
    return moved


def main():
    parser = argparse.ArgumentParser(description="Smart Parking System")
    parser.add_argument("--headless", action="store_true", help="run without a window")
    args = parser.parse_args()
    os.chdir(ROOT)  # all data files live next to the program

    from core.config import Settings
    from core.database import DatabaseManager
    from core.display import DisplayServer, DisplayState
    from core.parking_manager import ParkingManager

    notices = []
    try:
        if bring_old_data():
            notices.append("Your spots, settings and history were moved here from the folder Parking-Lot.")
    except OSError as e:  # for example while the old program is running
        notices.append(f"The data in the folder Parking-Lot could not be moved ({e.strerror}). "
                       "Close the old program and start this one again.")
    settings = Settings.load("settings.json", notices)
    db = DatabaseManager("parking.db")
    manager = ParkingManager(db)
    manager.load(notices)
    display = DisplayState()
    try:
        server = DisplayServer(display, settings.display_host, settings.display_port)
        print(f"Entrance sign: http://localhost:{server.port}/")
    except OSError as e:
        server = None
        notices.append(f"The entrance sign does not work, port {settings.display_port} "
                       f"cannot be used ({e.strerror}). Is the program open twice?")
    for notice in notices:
        print(notice, flush=True)
    try:
        if args.headless:
            return run_headless(settings, manager, db, display)
        from gui.app import run

        sign = f"http://localhost:{server.port}/" if server else ""
        return run(settings, "settings.json", manager, db, display, notices, sign)
    finally:
        if server:
            server.close()
        db.close()


def run_headless(settings, manager, db, display):
    from core.engine import Engine

    engine = Engine(settings, manager, db, display)
    print(f"Running: {engine.device}. Press Ctrl+C to stop.")
    shown = None
    try:
        while True:
            engine.step()
            stats = manager.get_stats()
            line = (f"{stats.free} of {stats.total} spots are free" if engine.counts_valid
                    else "No counts yet")
            line += f", {stats.unknown} unknown" if stats.unknown else ""
            line += f" | {engine.problem}" if engine.problem else ""
            if line != shown:
                print(time.strftime("%H:%M:%S"), line, flush=True)
                shown = line
            time.sleep(1.0 / max(settings.process_fps, 0.1))
    except KeyboardInterrupt:
        return 0
    finally:
        engine.close()


if __name__ == "__main__":
    sys.exit(main())
