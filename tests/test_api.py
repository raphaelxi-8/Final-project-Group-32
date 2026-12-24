"""End-to-end tests of the Trackly API (the same calls the UI will make).
Run with:  python -m pytest
"""
import base64
import os

import pytest

import db
import i18n

# Smallest valid images for upload tests
PNG = base64.b64encode(
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01"
    b"\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82").decode()
PNG_URL = "data:image/png;base64," + PNG


def expense(**kw):
    d = {"title": "Lunch", "amount": 120, "category": "Food",
         "kind": "expense", "date": "2026-11-18", "note": ""}
    d.update(kw)
    return d


# 新任務只能排今天或以後,所以預設用未來的日期 / new tasks can't be in the past, so default to a future day
FUTURE = "2099-11-18"


def task(**kw):
    d = {"title": "Study", "date": FUTURE, "start": "09:00", "end": "10:00",
         "category": "School", "note": ""}
    d.update(kw)
    return d


def post_task(client, data):
    """建立一個任務,日期可以是過去:先排今天,再用編輯改成想要的日期
    Create a task on any day, past ones included: add it for today, then edit it to the
    wanted date (editing still accepts past dates). Returns the saved task."""
    saved = client.post("/api/tasks", json={**data, "date": db.today()}).get_json()
    if data["date"] != saved["date"]:
        saved = client.put(f"/api/tasks/{saved['id']}", json=data).get_json()
    return saved


def journal(**kw):
    d = {"date": "2026-11-18", "mood": "happy", "title": "Good day",
         "body": "Went hiking", "photo": "🌄", "tags": ["Study", "Coffee"]}
    d.update(kw)
    return d


# ---------- general ----------
def test_empty_data(client):
    r = client.get("/api/data?day=2026-11-18")
    assert r.status_code == 200
    data = r.get_json()
    assert data["expenses"] == [] and data["tasks"] == [] and data["journals"] == []
    assert data["mood"] == ""
    assert data["settings"]["notifications"] is True
    assert data["settings"]["language"] == "zh" and data["settings"]["theme"] == "light"
    assert set(data["summary"]) == {"day", "week", "month", "year"}
    assert data["summary"]["day"] == {"start": "2026-11-18", "end": "2026-11-18",
                                      "income": 0, "expense": 0, "total": 0,
                                      "categories": {}, "prev_expense": 0}


def test_bad_day_param(client):
    r = client.get("/api/data?day=18-11-2026")
    assert r.status_code == 400
    assert r.get_json()["error"] == "Please enter a valid date"


def test_non_json_body_rejected(client):
    r = client.post("/api/expenses", data="hello", content_type="text/plain")
    assert r.status_code == 400
    assert r.get_json()["error"] == "Invalid request"


def test_ui_files_served(client):
    assert client.get("/").status_code == 200
    for name in ("api.js", "app.js"):
        r = client.get(f"/static/{name}")
        assert r.status_code == 200
        r.close()


# ---------- expenses ----------
def test_expense_crud(client):
    r = client.post("/api/expenses", json=expense())
    assert r.status_code == 201
    e = r.get_json()
    assert e["title"] == "Lunch" and e["amount"] == 120 and e["kind"] == "expense"

    r = client.put(f"/api/expenses/{e['id']}", json=expense(title="Dinner", amount=200))
    assert r.status_code == 200
    assert r.get_json()["title"] == "Dinner"

    assert client.delete(f"/api/expenses/{e['id']}").get_json() == {"ok": True}
    assert client.get("/api/data").get_json()["expenses"] == []


def test_expenses_sorted_newest_first(client):
    client.post("/api/expenses", json=expense(title="old", date="2026-11-01"))
    client.post("/api/expenses", json=expense(title="new", date="2026-11-18"))
    titles = [e["title"] for e in client.get("/api/data").get_json()["expenses"]]
    assert titles == ["new", "old"]


@pytest.mark.parametrize("bad, message", [
    ({"amount": 0}, "Amount must be greater than 0"),
    ({"amount": -5}, "Amount must be greater than 0"),
    ({"amount": "abc"}, "Amount must be a number"),
    ({"amount": "nan"}, "Amount must be greater than 0"),
    ({"title": "  "}, "Title is required"),
    ({"title": "x" * 61}, "Title is too long (max 60 characters)"),
    ({"category": ""}, "Category is required"),
    ({"kind": "gift"}, "Type must be expense or income"),
    ({"date": "2026-02-30"}, "Please enter a valid date"),
    ({"note": "x" * 201}, "Note is too long (max 200 characters)"),
    ({"amount": 1_000_000_000}, "Amount is too large (max 999,999,999)"),
])
def test_expense_validation(client, bad, message):
    r = client.post("/api/expenses", json=expense(**bad))
    assert r.status_code == 400
    assert r.get_json()["error"] == message


def test_missing_expense_is_404(client):
    assert client.put("/api/expenses/999", json=expense()).status_code == 404
    r = client.delete("/api/expenses/999")
    assert r.status_code == 404
    assert r.get_json()["error"] == "That item no longer exists"


def test_summary_day_week_month(client):
    # 2026-11-18 is a Wednesday -> week is Mon 16 .. Sun 22
    client.post("/api/expenses", json=expense(amount=100, date="2026-11-18"))
    client.post("/api/expenses", json=expense(amount=500, kind="income", date="2026-11-18"))
    client.post("/api/expenses", json=expense(amount=50, date="2026-11-16"))   # same week
    client.post("/api/expenses", json=expense(amount=30, date="2026-11-23"))   # next week
    client.post("/api/expenses", json=expense(amount=7, date="2026-10-31"))    # last month

    s = client.get("/api/summary?day=2026-11-18").get_json()
    assert s["day"] == {"start": "2026-11-18", "end": "2026-11-18",
                        "income": 500, "expense": 100, "total": 400,
                        "categories": {"Food": 100}, "prev_expense": 0}
    assert (s["week"]["start"], s["week"]["end"]) == ("2026-11-16", "2026-11-22")
    assert s["week"]["expense"] == 150 and s["week"]["total"] == 350
    assert (s["month"]["start"], s["month"]["end"]) == ("2026-11-01", "2026-11-30")
    assert s["month"]["expense"] == 180 and s["month"]["total"] == 320


def test_year_categories_and_previous(client):
    client.post("/api/expenses", json=expense(amount=100, category="Food", date="2026-11-18"))
    client.post("/api/expenses", json=expense(amount=40, category="Transport", date="2026-11-18"))
    client.post("/api/expenses", json=expense(amount=60, category="Food", date="2026-11-17"))  # yesterday
    client.post("/api/expenses", json=expense(amount=9, category="Food", date="2025-12-31"))  # last year
    client.post("/api/expenses", json=expense(amount=500, kind="income", date="2026-11-18"))
    s = client.get("/api/summary?day=2026-11-18").get_json()
    assert s["day"]["categories"] == {"Food": 100, "Transport": 40}   # income not counted
    assert s["day"]["prev_expense"] == 60
    assert (s["year"]["start"], s["year"]["end"]) == ("2026-01-01", "2026-12-31")
    assert s["year"]["expense"] == 200 and s["year"]["prev_expense"] == 9


def test_expense_time(client):
    e = client.post("/api/expenses", json=expense(time="9:15")).get_json()
    assert e["time"] == "09:15"
    client.post("/api/expenses", json=expense(title="later", time="12:30"))
    titles = [x["title"] for x in client.get("/api/data").get_json()["expenses"]]
    assert titles == ["later", "Lunch"]          # same day: latest time first
    r = client.post("/api/expenses", json=expense(time="25:00"))
    assert r.get_json()["error"] == "Please enter a valid time"


def test_month_end_february(client):
    s = client.get("/api/summary?day=2028-02-10").get_json()   # leap year
    assert s["month"]["end"] == "2028-02-29"


# ---------- tasks ----------
def test_task_crud_and_toggle(client):
    r = client.post("/api/tasks", json=task())
    assert r.status_code == 201
    t = r.get_json()
    assert t["done"] is False and t["start"] == "09:00" and t["end"] == "10:00"

    t = client.post(f"/api/tasks/{t['id']}/toggle", json={}).get_json()
    assert t["done"] is True
    # editing keeps the done flag
    t = client.put(f"/api/tasks/{t['id']}", json=task(title="Study more")).get_json()
    assert t["title"] == "Study more" and t["done"] is True
    t = client.post(f"/api/tasks/{t['id']}/toggle", json={}).get_json()
    assert t["done"] is False

    assert client.delete(f"/api/tasks/{t['id']}").get_json() == {"ok": True}
    assert client.get("/api/data").get_json()["tasks"] == []


def test_task_times_optional(client):
    r = client.post("/api/tasks", json=task(start="", end=""))
    assert r.status_code == 201
    assert r.get_json()["start"] == ""


def test_task_short_time_format(client):
    # "9:00" -> "10:00" must be accepted and stored as 09:00
    r = client.post("/api/tasks", json=task(start="9:00", end="10:00"))
    assert r.status_code == 201
    assert r.get_json()["start"] == "09:00"


@pytest.mark.parametrize("bad, message", [
    ({"start": "11:00", "end": "10:00"}, "End time must be after start time"),
    ({"start": "25:00"}, "Please enter a valid time"),
    ({"title": ""}, "Task name is required"),
    ({"category": ""}, "Category is required"),
    ({"date": ""}, "Please enter a valid date"),
])
def test_task_validation(client, bad, message):
    r = client.post("/api/tasks", json=task(**bad))
    assert r.status_code == 400
    assert r.get_json()["error"] == message


def test_new_task_in_the_past_is_rejected(client):
    r = client.post("/api/tasks", json=task(date="2020-01-01"))
    assert r.status_code == 400
    assert r.get_json()["error"] == "New tasks can't be in the past"
    assert client.get("/api/data").get_json()["tasks"] == []
    # 中文介面看到的是翻好的訊息 / the Chinese UI shows the translated message
    assert i18n.translate_error("New tasks can't be in the past", "zh") == "新任務只能排在今天或以後。"
    # 今天可以 / today is fine
    r = client.post("/api/tasks", json=task(date=db.today()))
    assert r.status_code == 201


def test_editing_a_past_task_still_works(client):
    t = post_task(client, task(date="2020-01-01"))
    assert t["date"] == "2020-01-01"
    r = client.put(f"/api/tasks/{t['id']}", json=task(date="2020-01-01", title="Renamed"))
    assert r.status_code == 200
    assert r.get_json()["title"] == "Renamed" and r.get_json()["date"] == "2020-01-01"


def test_toggle_missing_task_is_404(client):
    assert client.post("/api/tasks/999/toggle", json={}).status_code == 404


# ---------- journals ----------
def test_journal_without_photo(client):
    r = client.post("/api/journals", json=journal())
    assert r.status_code == 201
    j = r.get_json()
    assert j["photo"] == "🌄" and j["photo_url"] == ""
    assert j["mood"] == "happy" and j["tags"] == ["Study", "Coffee"]


@pytest.mark.parametrize("bad, message", [
    ({"mood": ""}, "Please choose a mood"),
    ({"mood": "great"}, "Please use just one emoji"),
    ({"tags": "Study"}, "Tags must be a list"),
    ({"tags": ["a", "b", "c", "d", "e", "f"]}, "Too many tags (max 5)"),
    ({"tags": ["x" * 21]}, "Tag is too long (max 20 characters)"),
])
def test_journal_mood_and_tags_validation(client, bad, message):
    r = client.post("/api/journals", json=journal(**bad))
    assert r.status_code == 400 and r.get_json()["error"] == message


def test_journal_tags_optional(client):
    j = client.post("/api/journals", json=journal(tags=[])).get_json()
    assert j["tags"] == []


def test_journal_photo_lifecycle(client, photo_dir):
    j = client.post("/api/journals", json=journal(photo_data=PNG_URL)).get_json()
    assert j["photo_url"].startswith("/photos/") and j["photo_url"].endswith(".png")
    first = j["photo_url"]
    assert client.get(first).status_code == 200
    assert len(os.listdir(photo_dir)) == 1

    # edit without photo_data keeps the picture
    j = client.put(f"/api/journals/{j['id']}", json=journal(title="Edited")).get_json()
    assert j["photo_url"] == first

    # replacing deletes the old file
    j = client.put(f"/api/journals/{j['id']}", json=journal(photo_data=PNG_URL)).get_json()
    assert j["photo_url"] != first
    assert len(os.listdir(photo_dir)) == 1

    # remove_photo clears it
    j = client.put(f"/api/journals/{j['id']}", json=journal(remove_photo=True)).get_json()
    assert j["photo_url"] == ""
    assert os.listdir(photo_dir) == []


def test_journal_delete_removes_photo(client, photo_dir):
    j = client.post("/api/journals", json=journal(photo_data=PNG_URL)).get_json()
    assert client.delete(f"/api/journals/{j['id']}").get_json() == {"ok": True}
    assert os.listdir(photo_dir) == []


@pytest.mark.parametrize("photo_data, message", [
    ("data:image/bmp;base64," + PNG, "Unsupported image type (use JPG, PNG, GIF or WEBP)"),
    ("data:image/jpeg;base64," + PNG, "The file is not a valid image"),
    ("data:image/png;base64,!!!", "Invalid image data"),
    ("not a data url", "Unsupported image type (use JPG, PNG, GIF or WEBP)"),
])
def test_journal_bad_photo(client, photo_dir, photo_data, message):
    r = client.post("/api/journals", json=journal(photo_data=photo_data))
    assert r.status_code == 400
    assert r.get_json()["error"] == message
    assert not os.path.exists(photo_dir) or os.listdir(photo_dir) == []


def test_journal_invalid_fields_do_not_leave_photo(client, photo_dir):
    r = client.post("/api/journals", json=journal(title="", photo_data=PNG_URL))
    assert r.status_code == 400
    assert r.get_json()["error"] == "Title is required"
    assert os.listdir(photo_dir) == []


def test_journal_body_required(client):
    r = client.post("/api/journals", json=journal(body=""))
    assert r.status_code == 400
    assert r.get_json()["error"] == "Your thoughts is required"


def test_photo_path_traversal_blocked(client):
    assert client.get("/photos/../db.py").status_code == 404


# ---------- mood, settings, reset ----------
def test_mood(client):
    assert client.post("/api/mood", json={"date": "2026-11-18", "mood": "calm"}).get_json() == {"mood": "calm"}
    assert client.get("/api/data?day=2026-11-18").get_json()["mood"] == "calm"
    assert client.get("/api/data?day=2026-11-17").get_json()["mood"] == ""   # not chosen yet
    r = client.post("/api/mood", json={"date": "2026-11-18", "mood": "😄"})
    assert r.get_json() == {"mood": "😄"}                                   # any one emoji works too
    r = client.post("/api/mood", json={"date": "2026-11-18", "mood": "😄😄"})
    assert r.status_code == 400 and r.get_json()["error"] == "Please use just one emoji"


def test_settings_partial_update(client):
    s = client.put("/api/settings", json={"notifications": False}).get_json()
    assert s["notifications"] is False and s["name"] == ""      # no name until the user picks one
    s = client.put("/api/settings", json={"name": " 阿明 ", "theme": "dark", "language": "en",
                                          "avatar": "photo", "notify_time": "8:30",
                                          "tutorial_done": True}).get_json()
    assert s["notifications"] is False and s["notify_time"] == "08:30" and s["name"] == "阿明"
    assert s["avatar"] == "photo" and s["theme"] == "dark" and s["language"] == "en" and s["tutorial_done"] is True
    assert client.get("/api/data").get_json()["settings"] == s


@pytest.mark.parametrize("bad, message", [
    ({"notifications": "no"}, "notifications must be true or false"),
    ({"theme": "pink"}, "Unknown theme"),
    ({"language": "fr"}, "Unknown language"),
    ({"avatar": "cat"}, "Unknown avatar"),
    ({"name": ""}, "Nickname is required"),
    ({"name": "   "}, "Nickname is required"),
    ({"name": "x" * 21}, "Nickname is too long (max 20 characters)"),
    ({"notify_time": ""}, "Please enter a valid time"),
    ({"color": "red"}, "Unknown setting: color"),
    ({"font_size": "huge"}, "Unknown font size"),
    ({"monthly_budget": "lots"}, "Budget must be a number"),
    ({"monthly_budget": -1}, "Budget can't be negative"),
    ({"expense_categories": "Coffee"}, "Categories must be a list"),
    ({"expense_categories": ["food"]}, "That category already exists"),
    ({"expense_categories": ["Coffee", "coffee"]}, "That category already exists"),
    ({"expense_categories": [" "]}, "Category is required"),
    ({"expense_categories": [f"c{i}" for i in range(9)]}, "Too many categories (max 8)"),
])
def test_settings_validation(client, bad, message):
    r = client.put("/api/settings", json=bad)
    assert r.status_code == 400 and r.get_json()["error"] == message


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    import sqlite3
    import db
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            amount REAL NOT NULL, category TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'expense',
            date TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
        INSERT INTO expenses (title, amount, category, date) VALUES ('Old', 5, 'Food', '2026-01-01');
        CREATE TABLE journals (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,
            mood TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
            emoji TEXT NOT NULL DEFAULT '', photo_path TEXT NOT NULL DEFAULT '');
        INSERT INTO journals (date, mood, title, body) VALUES ('2026-01-01', '😊', 'Old', 'b');
    """)
    conn.commit(); conn.close()
    monkeypatch.setattr(db, "DB_PATH", str(path))
    monkeypatch.setattr(db, "PHOTO_DIR", str(tmp_path / "photos"))
    db.init_db()
    assert db.list_expenses()[0]["time"] == ""
    assert db.list_journals()[0]["tags"] == []


def test_reset_all(client, photo_dir):
    client.post("/api/expenses", json=expense())
    client.post("/api/tasks", json=task())
    client.post("/api/journals", json=journal(photo_data=PNG_URL))
    client.post("/api/mood", json={"date": "2026-11-18", "mood": "sad"})
    client.put("/api/settings", json={"notifications": False, "name": "X"})

    assert client.post("/api/reset", json={"confirm": True}).get_json() == {"ok": True}
    data = client.get("/api/data?day=2026-11-18").get_json()
    assert data["expenses"] == [] and data["tasks"] == [] and data["journals"] == []
    assert data["mood"] == "" and data["settings"]["notifications"] is True
    assert data["settings"]["name"] == ""                      # asked again after a reset
    assert os.listdir(photo_dir) == []


def test_budget_font_and_categories_settings(client):
    s = client.put("/api/settings", json={"monthly_budget": "5000", "font_size": "large",
                                          "expense_categories": [" Coffee ", "Books"]}).get_json()
    assert s["monthly_budget"] == 5000 and s["font_size"] == "large"
    assert s["expense_categories"] == ["Coffee", "Books"]
    assert client.put("/api/settings", json={"monthly_budget": 0}).get_json()["monthly_budget"] == 0
    assert client.put("/api/settings", json={"monthly_budget": 99.5}).get_json()["monthly_budget"] == 99.5


# ---------- profile photo ----------
def test_upload_profile_photo(client, photo_dir):
    s = client.put("/api/settings", json={"name": "阿明", "avatar_data": PNG_URL}).get_json()
    assert s["avatar"] == "custom" and s["avatar_photo"].endswith(".png")
    assert os.listdir(photo_dir) == [s["avatar_photo"]]
    assert client.get(f"/photos/{s['avatar_photo']}").status_code == 200
    # saving the profile again without a new photo keeps it
    same = client.put("/api/settings", json={"name": "阿明", "avatar": "custom"}).get_json()
    assert same["avatar_photo"] == s["avatar_photo"]


def test_replace_and_remove_profile_photo(client, photo_dir):
    first = client.put("/api/settings", json={"avatar_data": PNG_URL}).get_json()["avatar_photo"]
    second = client.put("/api/settings", json={"avatar_data": PNG_URL}).get_json()["avatar_photo"]
    assert first != second and os.listdir(photo_dir) == [second]      # old one deleted
    s = client.put("/api/settings", json={"avatar": "panda"}).get_json()
    assert s["avatar"] == "panda" and s["avatar_photo"] == "" and os.listdir(photo_dir) == []


@pytest.mark.parametrize("bad, message", [
    ({"avatar_data": "data:image/png;base64,!!!"}, "Invalid image data"),
    ({"avatar_data": "data:image/bmp;base64," + PNG}, "Unsupported image type (use JPG, PNG, GIF or WEBP)"),
    ({"avatar": "custom"}, "Please choose a photo"),
    ({"avatar_photo": "../db.py"}, "Unknown setting: avatar_photo"),
])
def test_profile_photo_validation(client, photo_dir, bad, message):
    r = client.put("/api/settings", json=bad)
    assert r.status_code == 400 and r.get_json()["error"] == message
    assert not os.path.exists(photo_dir) or os.listdir(photo_dir) == []


def test_invalid_name_does_not_leave_photo(client, photo_dir):
    r = client.put("/api/settings", json={"name": "", "avatar_data": PNG_URL})
    assert r.status_code == 400 and os.listdir(photo_dir) == []


def test_reset_deletes_profile_photo(client, photo_dir):
    client.put("/api/settings", json={"avatar_data": PNG_URL})
    client.post("/api/reset", json={"confirm": True})
    assert os.listdir(photo_dir) == []
    assert client.get("/api/data").get_json()["settings"]["avatar"] == "panda"


# ---------- a failed database write never leaves a stray photo or loses the old one ----------
def _fail(*args, **kwargs):
    """Stands in for a database write that crashes."""
    raise RuntimeError("disk full")


def test_failed_journal_write_keeps_old_photo(client, photo_dir, monkeypatch):
    import db
    j = client.post("/api/journals", json=journal(photo_data=PNG_URL)).get_json()
    old = os.listdir(photo_dir)
    with monkeypatch.context() as m:
        m.setattr(db, "_journal_dict", _fail)                  # fails inside the write, before commit
        with pytest.raises(RuntimeError):
            db.update_journal(j["id"], journal(title="New", photo_data=PNG_URL))
        with pytest.raises(RuntimeError):
            db.add_journal(journal(photo_data=PNG_URL))
    assert os.listdir(photo_dir) == old                        # new files removed, old one kept
    assert db.list_journals()[0]["photo_url"] == j["photo_url"] and len(db.list_journals()) == 1


def test_failed_settings_write_keeps_old_avatar(client, photo_dir, monkeypatch):
    import db
    first = client.put("/api/settings", json={"avatar_data": PNG_URL}).get_json()["avatar_photo"]
    with monkeypatch.context() as m:
        m.setattr(db, "_kv_set", _fail)
        with pytest.raises(RuntimeError):
            db.set_settings({"avatar_data": PNG_URL})
        with pytest.raises(RuntimeError):
            db.set_settings({"avatar": "panda"})
    assert os.listdir(photo_dir) == [first]
    assert db.get_settings()["avatar_photo"] == first
