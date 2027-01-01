import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))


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
        from PySide6.QtWidgets import QApplication

        from gui.main_window import MainWindow

        app = QApplication(sys.argv[:1])
        window = MainWindow(settings, "settings.json", manager, db, display, notices)
        window.show()
        return app.exec()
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
