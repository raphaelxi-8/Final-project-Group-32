"""The phone app (trackly/) runs the normal Flask app in the background.
These tests check that part on the laptop; no phone or Toga needed."""
import json
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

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


def test_use_data_dir_without_server(tmp_path, monkeypatch):
    """Reminders and the widget run with the app closed: they open the same database
    without starting Flask."""
    monkeypatch.setenv("TRACKLY_DB", "")
    monkeypatch.setenv("TRACKLY_PHOTOS", "")
    monkeypatch.setattr(db, "DB_PATH", db.DB_PATH)
    monkeypatch.setattr(db, "PHOTO_DIR", db.PHOTO_DIR)
    server.use_data_dir(tmp_path / "app-data")
    assert db.DB_PATH == str(tmp_path / "app-data" / "trackly.db")
    assert db.list_tasks() == []                       # tables exist


def test_notif_screen_warns_when_android_blocks(client, monkeypatch):
    import views.settings
    monkeypatch.setattr(views.settings, "notifications_blocked", lambda: True)
    r = client.post("/ui/render", json={"screen": "notif", "params": {}, "ui": {"day": "2026-11-28"}})
    assert "通知被 Android 擋住了" in r.get_json()["html"]


def test_the_phone_app_stays_upright():
    """手機橫放又打開鍵盤時,標題圖和分頁列之間放不下正在打字的欄位,所以手機 App 固定直放
    With the phone sideways and the keyboard open, the field being typed in doesn't fit between the banner and the
    tab bar, so the phone app always stays upright."""
    android = "{http://schemas.android.com/apk/res/android}"
    manifest = ElementTree.parse(Path(server.__file__).parents[1] / "android" / "AndroidManifest.xml")
    screens = {a.get(android + "name"): a for a in manifest.iter("activity")}
    assert screens["org.beeware.android.MainActivity"].get(android + "screenOrientation") == "portrait"
