from core.config import Settings


def test_round_trip_and_hand_edited_file(tmp_path):
    path = tmp_path / "settings.json"
    Settings(source="rtsp://cam/1", enter_seconds=3).save(str(path))
    assert Settings.load(str(path)).source == "rtsp://cam/1"
    path.write_text('{"source": 0, "enter_seconds": 4, "unknown": 1}')
    loaded = Settings.load(str(path))
    assert loaded.source == "0" and isinstance(loaded.enter_seconds, float)
    assert Settings.parse_source(loaded.source) == 0
