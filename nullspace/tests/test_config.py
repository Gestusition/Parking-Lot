import pytest

from core.config import Settings


def test_round_trip_and_hand_edited_file(tmp_path):
    path = tmp_path / "settings.json"
    Settings(cameras={"a": "rtsp://cam/1?x=2"}, enter_seconds=3).save(str(path))
    assert Settings.load(str(path)).cameras == {"a": "rtsp://cam/1?x=2"}
    path.write_text('{"source": 0, "enter_seconds": 4, "unknown": 1}')
    loaded = Settings.load(str(path))
    assert loaded.cameras == {"1": 0} and isinstance(loaded.enter_seconds, float)
    assert Settings.parse_source(loaded.cameras["1"]) == 0


def test_camera_list():
    text = "0\nback side = rtsp://u:p@10.0.0.2/s?a=b\n\nrtsp://10.0.0.3/s?a=b"
    cameras = Settings.parse_cameras(text)
    assert cameras == {"1": "0", "back side": "rtsp://u:p@10.0.0.2/s?a=b",
                       "3": "rtsp://10.0.0.3/s?a=b"}
    assert Settings.parse_cameras(Settings.format_cameras(cameras)) == cameras
    for bad in ("", "a = 0\na = 1"):
        with pytest.raises(ValueError):
            Settings.parse_cameras(bad)


@pytest.mark.parametrize("damage", ["", '{"cameras": {"a"', "[]"])
def test_damaged_settings_do_not_stop_the_program(tmp_path, damage):
    path, notices = tmp_path / "settings.json", []
    Settings(cameras={"a": "0"}).save(str(path))
    Settings(cameras={"b": "0"}).save(str(path))
    path.write_text(damage)
    assert Settings.load(str(path), notices).cameras == {"a": "0"}  # from before the last save
    assert len(notices) == 2 and len(list(tmp_path.glob("settings.json.broken-*"))) == 1
    assert Settings.load(str(path)).cameras == {"a": "0"}


def test_one_bad_value_does_not_reset_the_others(tmp_path):
    path, notices = tmp_path / "settings.json", []
    path.write_text('{"cameras": {"a": "0"}, "process_fps": null, "tiles": "x", '
                    '"reference_fallback": "false"}')
    loaded = Settings.load(str(path), notices)
    assert loaded == Settings(cameras={"a": "0"}) and len(notices) == 2
