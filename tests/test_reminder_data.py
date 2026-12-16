"""Tests for the reminder data in db.py: the per-task "remind" flag, ticking from the widget,
the change hook and the one-time move of the reminder time to 12:00."""
import json
import sqlite3

import pytest

import db


def task(**kw):
    d = {"title": "Study", "date": "2099-11-28", "start": "09:00", "end": "",
         "category": "Study", "note": ""}
    d.update(kw)
    return d


def test_remind_saved_only_with_start(client):
    assert client.post("/api/tasks", json=task(remind=True)).get_json()["remind"] is True
    assert client.post("/api/tasks", json=task(remind=True, start="")).get_json()["remind"] is False
    assert client.post("/api/tasks", json=task()).get_json()["remind"] is False


def test_update_keeps_remind(client):
    t = client.post("/api/tasks", json=task(remind=True)).get_json()
    assert client.put(f"/api/tasks/{t['id']}", json=task(remind=False)).get_json()["remind"] is False


def test_complete_task_is_idempotent(client):
    t = client.post("/api/tasks", json=task()).get_json()
    assert db.complete_task(t["id"])["done"] is True
    assert db.complete_task(t["id"])["done"] is True


def test_complete_missing_task(client):
    with pytest.raises(db.NotFoundError):
        db.complete_task(9999)


@pytest.fixture
def recorder(monkeypatch):
    seen = []
    monkeypatch.setattr(db, "on_change", [seen.append])
    return seen


def test_on_change_called_for_task_and_settings_writes(client, recorder):
    t = client.post("/api/tasks", json=task()).get_json()
    client.post(f"/api/tasks/{t['id']}/toggle", json={})
    client.delete(f"/api/tasks/{t['id']}")
    client.put("/api/settings", json={"notify_time": "13:00"})
    assert recorder == ["tasks", "tasks", "tasks", "settings"]


def test_on_change_not_called_when_write_fails(client, recorder):
    client.post("/api/tasks", json=task(title=""))
    assert recorder == []


def test_listener_error_does_not_break_save(client, monkeypatch):
    def boom(kind):
        raise RuntimeError("listener broke")
    monkeypatch.setattr(db, "on_change", [boom])
    assert client.post("/api/tasks", json=task()).status_code == 201


def test_notify_time_defaults_to_noon(client):
    assert db.get_settings()["notify_time"] == "12:00"


def test_notify_time_moves_to_noon_once(client):
    # 舊版會把整份設定(含 20:00)存起來 / the old app stored every setting, including 20:00
    db._kv_set("settings", json.dumps({**db.get_settings(), "notify_time": "20:00"}))
    with sqlite3.connect(db.DB_PATH) as conn:        # 舊手機還沒有這個記號 / an old phone has no flag yet
        conn.execute("DELETE FROM kv WHERE key = 'notify_noon_migrated'")
    db.init_db()
    assert db.get_settings()["notify_time"] == "12:00"
    db.set_settings({"notify_time": "20:00"})          # 使用者自己選 20:00 / the user picks 20:00 themselves
    db.init_db()
    assert db.get_settings()["notify_time"] == "20:00"


def test_old_database_gets_remind_column(client):
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("DROP TABLE tasks")
        conn.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
                     "date TEXT NOT NULL, start_time TEXT NOT NULL DEFAULT '', end_time TEXT NOT NULL DEFAULT '', "
                     "category TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0)")
        conn.execute("INSERT INTO tasks (title, date, category) VALUES ('Old', '2026-11-28', 'Life')")
    db.init_db()
    assert db.list_tasks()[0]["remind"] is False


def test_reset_all_tells_listeners(client, recorder):
    db.reset_all()
    assert recorder == ["tasks", "settings"]
