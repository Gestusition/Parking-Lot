"""The entrance sign as a driver sees it, in a real browser."""
import re

import pytest
from playwright.sync_api import expect

from core.display import DisplayServer, DisplayState

pytestmark = pytest.mark.e2e


@pytest.fixture
def sign():
    state = DisplayState(expires_after=3)
    server = DisplayServer(state, port=0)
    state.url = f"http://127.0.0.1:{server.port}/"
    yield state
    server.close()


def test_shows_free_spots_and_updates(page, sign):
    sign.publish(total=10, free=3)
    page.goto(sign.url)
    expect(page.get_by_text("BOŞ YER")).to_be_visible()
    expect(page.locator("#n")).to_have_text("3")
    sign.publish(total=10, free=2)
    expect(page.locator("#n")).to_have_text("2")


def test_full_car_park(page, sign):
    sign.publish(total=10, free=0)
    page.goto(sign.url)
    expect(page.locator("#n")).to_have_text("0")
    expect(page.locator("#n")).to_have_class("full")
    expect(page.get_by_text("DOLU")).to_be_visible()


def test_never_shows_an_old_number(page, sign):
    sign.publish(total=10, free=3)
    page.goto(sign.url)
    expect(page.locator("#n")).to_have_text("3")
    # Nothing is published any more, as when the camera or the detector stops.
    expect(page.locator("#n")).to_have_text("--", timeout=8000)
    expect(page.get_by_text("Bilgi alınamıyor")).to_be_visible()


def test_server_that_stops_is_noticed(page):
    state = DisplayState()
    server = DisplayServer(state, port=0)
    state.publish(total=10, free=3)
    page.goto(f"http://127.0.0.1:{server.port}/")
    expect(page.locator("#n")).to_have_text("3")
    server.close()
    expect(page.locator("#n")).to_have_text("--", timeout=8000)


@pytest.mark.parametrize("size", [(390, 844), (1920, 1080)])
def test_fits_phone_and_screen(page, sign, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    sign.publish(total=1500, free=1234)
    page.goto(sign.url)
    expect(page.locator("#n")).to_have_text("1234")
    fits = "document.documentElement.scrollWidth <= innerWidth && " \
           "document.documentElement.scrollHeight <= innerHeight"
    assert page.evaluate(fits)


def test_no_plates_leave_the_program(page, sign):
    sign.publish(total=10, free=3)
    body = page.request.get(sign.url + "api/status").json()
    assert set(body) == {"ok", "total", "free"}
    assert page.request.get(sign.url + "parking.db").status == 404
    page.goto(sign.url)
    assert not re.search(r"\d{2}\s?[A-Z]{1,3}\s?\d{2,5}", page.inner_text("body"))
