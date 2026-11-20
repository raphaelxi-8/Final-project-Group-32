"""The phone app (trackly/) runs the normal Flask app in the background.
These tests check that part on the laptop; no phone or Toga needed."""
import json
import urllib.request

import pytest

import db
from trackly import server


@pytest.fixture
def phone(tmp_path, monkeypatch):
    # server.start changes these globally; monkeypatch puts them back afterwards
    monkeypatch.setenv("TRACKLY_DB", "")
    monkeypatch.setenv("TRACKLY_PHOTOS", "")
    monkeypatch.setattr(db, "DB_PATH", db.DB_PATH)
    monkeypatch.setattr(db, "PHOTO_DIR", db.PHOTO_DIR)
    data_dir = tmp_path / "app-data"
    srv, url = server.start(data_dir)
    yield data_dir, url
    srv.shutdown()


def test_data_goes_in_the_app_folder(phone):
    data_dir, _ = phone
    assert (data_dir / "trackly.db").is_file()
    assert (data_dir / "photos").is_dir()
    assert db.DB_PATH == str(data_dir / "trackly.db")


def test_only_this_phone_can_connect(phone):
    _, url = phone
    assert url.startswith("http://127.0.0.1:")


def test_pages_and_api_work(phone):
    _, url = phone
    assert urllib.request.urlopen(url).status == 200
    assert urllib.request.urlopen(url + "static/app.js").status == 200
    data = json.load(urllib.request.urlopen(url + "api/data"))
    assert isinstance(data, dict)
