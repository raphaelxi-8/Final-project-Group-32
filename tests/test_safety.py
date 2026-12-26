"""資料安全:別的網站不能偷偷改資料;同時改設定不會互相蓋掉;加 / 刪自訂類別(/ui/category)。
Data safety: other websites can't change data behind the user's back; settings changed at the
same time don't overwrite each other; adding / removing custom categories (/ui/category)."""
import datetime
import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

import app as app_module
import db

DAY = datetime.date.today().isoformat()
PNG_URL = "data:image/png;base64,iVBORw0KGgo="      # 只有 PNG 檔頭就夠了 / the PNG header is all that's checked
TASK = {"title": "Read", "date": DAY, "start": "", "end": "", "category": "Study", "note": ""}
EXPENSE = {"title": "Lunch", "amount": 120, "category": "Food", "kind": "expense", "date": DAY, "note": ""}
JOURNAL = {"date": DAY, "mood": "happy", "title": "Good day", "body": "Hiking", "photo": "", "tags": []}


# ---------- 別的網站送來的請求 / requests sent by another website ----------
# 每個 POST / PUT 路由一份「用 JSON 送就會成功」的內容,這樣才能證明擋下來的原因是格式
# For every POST / PUT route, a body that works when sent as JSON; this proves that a blocked
# request was blocked because of its content type and not because of bad data
BODIES = {
    "/ui/render": {"screen": "home"},
    "/ui/draft": {"kind": "task"},
    "/ui/submit": {"kind": "task", "draft": TASK},
    "/ui/delete": {"kind": "task", "id": 1, "where": "row"},
    "/ui/toggle": {"id": 1},
    "/ui/mood": {"date": DAY, "mood": "happy"},
    "/ui/settings": {"settings": {"theme": "dark"}},
    "/ui/category": {"key": "task_categories", "add": "Club"},
    "/ui/steps": {"do": "start"},
    "/api/expenses": EXPENSE,
    "/api/expenses/<int:expense_id>": {**EXPENSE, "title": "Dinner"},
    "/api/tasks": TASK,
    "/api/tasks/<int:task_id>": {**TASK, "title": "Write"},
    "/api/tasks/<int:task_id>/toggle": {},
    "/api/journals": JOURNAL,
    "/api/journals/<int:journal_id>": {**JOURNAL, "title": "Bad day"},
    "/api/mood": {"date": DAY, "mood": "sad"},
    "/api/settings": {"theme": "dark"},
    "/api/reset": {"confirm": True},
}


def routes(*methods):
    """從 App 的網址表取出 (方法, 網址),新加的路由會自動被測到
    (method, rule) pairs from the app's own URL map, so a new route is tested automatically."""
    return sorted((m, rule.rule) for rule in app_module.app.url_map.iter_rules()
                  for m in rule.methods & set(methods))


WRITE_ROUTES = routes("POST", "PUT", "PATCH")


def as_fields(body):
    """JSON 內容改成表單欄位 / the JSON body as plain form fields."""
    return {k: v if isinstance(v, str) else json.dumps(v) for k, v in body.items()} or {"x": "1"}


# 網頁不用先問(CORS preflight)就能送到別的網站的所有格式
# Every format a web page can send to another site without asking first (no CORS preflight)
SIMPLE = {
    "no body": lambda b: {},
    "text/plain": lambda b: {"data": json.dumps(b), "content_type": "text/plain"},
    "text/plain naming json": lambda b: {"data": json.dumps(b), "content_type": "text/plain; application/json"},
    "no content type": lambda b: {"data": json.dumps(b)},
    "urlencoded json": lambda b: {"data": json.dumps(b), "content_type": "application/x-www-form-urlencoded"},
    "urlencoded fields": lambda b: {"data": as_fields(b), "content_type": "application/x-www-form-urlencoded"},
    "multipart": lambda b: {"data": as_fields(b), "content_type": "multipart/form-data"},
}


def send(client, method, rule, **kwargs):
    """把網址裡的 <int:..._id> 換成 1 再送出 / Send the request with 1 in place of <int:..._id>."""
    url = "/".join("1" if part.startswith("<") else part for part in rule.split("/"))
    return client.open(url, method=method, headers={"Origin": "http://evil.example"}, **kwargs)


def everything():
    """整個資料庫 + 照片檔名,用來確認什麼都沒變 / the whole database + photo names, to prove nothing changed."""
    with sqlite3.connect(db.DB_PATH) as conn:
        dump = list(conn.iterdump())
    conn.close()
    return dump, sorted(os.listdir(db.PHOTO_DIR))


@pytest.fixture
def full(client):
    """每種資料各一筆(id 都是 1)/ One record of every kind (each has id 1)."""
    db.add_task(TASK)
    db.add_expense(EXPENSE)
    db.add_journal({**JOURNAL, "photo_data": PNG_URL})
    db.set_mood(DAY, "calm")
    db.set_settings({"name": "Amy", "avatar_data": PNG_URL})
    return client


@pytest.mark.parametrize("method, rule", WRITE_ROUTES)
def test_simple_cross_site_requests_change_nothing(full, method, rule):
    before = everything()
    for kind, request_args in SIMPLE.items():
        r = send(full, method, rule, **request_args(BODIES.get(rule, {})))
        assert r.status_code == 400 and r.get_json() == {"error": "Invalid request"}, kind
        assert everything() == before, kind


@pytest.mark.parametrize("method, rule", WRITE_ROUTES)
def test_the_same_body_works_as_json(full, method, rule):
    assert rule in BODIES, f"new route: add a working JSON body for {rule} to BODIES"
    assert send(full, method, rule, json=BODIES[rule]).status_code in (200, 201)


@pytest.mark.parametrize("method, rule", routes("GET"))
def test_get_changes_nothing(full, method, rule):
    before = everything()
    send(full, method, rule)
    assert everything() == before


@pytest.mark.parametrize("method, rule", routes("GET", "POST", "PUT", "PATCH", "DELETE"))
def test_no_route_lets_other_sites_in(full, method, rule):
    # 瀏覽器會先用 OPTIONS 問「可以嗎?」;沒有 Access-Control-Allow-* 就是不行
    # The browser first asks "may I?" with OPTIONS; no Access-Control-Allow-* means no
    asked = send(full, "OPTIONS", rule)
    real = send(full, method, rule)
    for r in (asked, real):
        assert not [h for h in r.headers.keys() if h.lower().startswith("access-control-")]


@pytest.mark.parametrize("body", [{}, {"confirm": False}, {"confirm": 1}, {"confirm": "true"}, [True], None])
def test_reset_needs_a_real_confirm(full, body):
    before = everything()
    r = full.post("/api/reset", json=body)
    assert r.status_code == 400 and r.get_json() == {"error": "Invalid request"}
    assert everything() == before


# ---------- 同時改設定 / settings changed at the same time ----------
@pytest.fixture
def slow_checks(client, monkeypatch):
    """檢查每個設定時都停一下(在「讀」和「寫」中間),沒有鎖的話一定會互相蓋掉
    Every setting's check pauses (between the read and the write), so without a lock the
    changes are sure to overwrite each other."""
    def slow(check):
        def slow_check(value):
            time.sleep(0.05)
            return check(value)
        return slow_check
    for key, (default, check) in list(db.SETTINGS.items()):
        if check:
            monkeypatch.setitem(db.SETTINGS, key, (default, slow(check)))


def at_once(action, items):
    """每個 item 一條執行緒,同時開始 / One thread per item, all starting together."""
    barrier = threading.Barrier(len(items))

    def run(item):
        barrier.wait(timeout=10)
        return action(item)
    with ThreadPoolExecutor(len(items)) as pool:
        return list(pool.map(run, items))


def test_settings_changed_at_once_are_all_kept(client, slow_checks):
    changes = {"theme": "dark", "language": "en", "font_size": "large", "name": "Amy", "notifications": False,
               "tutorial_done": True, "monthly_budget": 5000, "notify_time": "08:30"}
    at_once(lambda item: db.set_settings(dict([item])), list(changes.items()))
    saved = db.get_settings()
    assert {key: saved[key] for key in changes} == changes


def test_first_steps_ticked_at_once_are_all_kept(client, slow_checks):
    db.start_first_steps()
    at_once(db.tick_step, db.FIRST_STEPS)
    assert set(db.get_settings()["first_steps"]) == set(db.FIRST_STEPS)


@pytest.mark.parametrize("key", ["expense_categories", "task_categories"])
def test_categories_added_at_once_are_all_kept(client, slow_checks, key):
    names = [f"Cat {i}" for i in range(db.MAX_CUSTOM_CATEGORIES)]
    codes = at_once(lambda name: client.application.test_client().post(
        "/ui/category", json={"key": key, "add": name}).status_code, names)
    assert codes == [200] * len(names)
    assert sorted(db.get_settings()[key]) == names


def test_avatars_uploaded_at_once_leave_one_photo(client, slow_checks):
    at_once(lambda name: db.set_settings({"name": name, "avatar_data": PNG_URL}), ["A", "B", "C", "D"])
    assert os.listdir(db.PHOTO_DIR) == [db.get_settings()["avatar_photo"]]


def test_old_avatar_is_deleted_after_the_new_one_is_saved(client, monkeypatch):
    old = db.set_settings({"avatar_data": PNG_URL})["avatar_photo"]
    seen = []
    # 刪檔案的當下,用另一個連線看資料庫存的是哪一張
    # At the moment the file is deleted, look at what another connection sees in the database
    monkeypatch.setattr(db, "_delete_photo", lambda name: seen.append((name, db.get_settings()["avatar_photo"])))
    new = db.set_settings({"avatar_data": PNG_URL})["avatar_photo"]
    assert seen == [(old, new)]


# ---------- 只存碰過的設定 / only touched settings are stored ----------
def stored():
    return json.loads(db._kv_get("settings", "{}"))


def test_only_sent_settings_are_stored(client):
    s = db.set_settings({"theme": "dark"})
    assert set(s) == set(db.SETTINGS)                  # 回傳還是全部 / the reply still has them all
    db.set_settings({"name": "Amy"})
    assert stored() == {"theme": "dark", "name": "Amy"}


def test_rejected_change_stores_nothing(client):
    db.set_settings({"theme": "dark"})
    with pytest.raises(ValueError):
        db.set_settings({"name": "Amy", "language": "fr"})
    assert stored() == {"theme": "dark"}


@pytest.mark.parametrize("broken", ["{oops", "[]", "null", '"text"'])
def test_corrupt_settings_fall_back_to_defaults(client, broken):
    db._kv_set("settings", broken)
    assert db.get_settings()["theme"] == "light"
    assert db.set_settings({"name": "Amy"})["theme"] == "light"
    assert stored() == {"name": "Amy"}


def test_reminder_time_picked_after_a_reset_survives_a_restart(client):
    db.reset_all()
    db.set_settings({"notify_time": "20:00"})
    db.init_db()                                       # 重新啟動 / a restart
    assert db.get_settings()["notify_time"] == "20:00"


# ---------- /ui/category ----------
def category(client, **body):
    return client.post("/ui/category", json=body)


@pytest.mark.parametrize("key", ["expense_categories", "task_categories"])
def test_add_and_remove_a_category(client, key):
    assert category(client, key=key, add=" Pets ").get_json()["settings"][key] == ["Pets"]
    r = category(client, key=key, add="Books")
    assert r.get_json() == {"settings": db.get_settings()} and db.get_settings()[key] == ["Pets", "Books"]
    assert category(client, key=key, remove="Pets").get_json()["settings"][key] == ["Books"]


def test_removing_a_missing_category_is_fine(client):
    category(client, key="task_categories", add="Club")
    r = category(client, key="task_categories", remove="Gone")
    assert r.status_code == 200 and r.get_json()["settings"]["task_categories"] == ["Club"]


@pytest.mark.parametrize("name, message", [
    ("pets", "That category already exists"),
    ("FOOD", "That category already exists"),
    ("  ", "Category is required"),
    ("x" * 21, "Category is too long (max 20 characters)"),
])
def test_bad_category_names_are_rejected(client, name, message):
    category(client, key="expense_categories", add="Pets")
    r = category(client, key="expense_categories", add=name)
    assert r.status_code == 400 and r.get_json() == {"error": message}
    assert db.get_settings()["expense_categories"] == ["Pets"]


def test_at_most_eight_categories(client):
    for i in range(8):
        assert category(client, key="task_categories", add=f"c{i}").status_code == 200
    r = category(client, key="task_categories", add="one more")
    assert r.status_code == 400 and r.get_json() == {"error": "Too many categories (max 8)"}
    assert len(db.get_settings()["task_categories"]) == 8


@pytest.mark.parametrize("body", [
    {},
    {"key": "expense_categories"},                                   # 沒說要做什麼 / nothing to do
    {"key": "expense_categories", "add": "A", "remove": "B"},        # 兩件事 / two things at once
    {"add": "A"},                                                    # 沒有 key / no key
    {"key": "theme", "add": "A"},                                    # 不是類別設定 / not a category setting
    {"key": "theme", "remove": "A"},
    {"key": ["expense_categories"], "add": "A"},
    {"key": "expense_categories", "add": None},                      # 名字不是文字 / the name isn't text
    {"key": "expense_categories", "add": 5},
    {"key": "expense_categories", "remove": ["A"]},
    {"key": "expense_categories", "add": "A", "screen": "nope"},     # 不認得的畫面 / unknown screen
    {"key": "expense_categories", "add": "A", "screen": ["home"]},
    ["expense_categories", "A"],
])
def test_bad_category_requests_change_nothing(full, body):
    before = everything()
    r = full.post("/ui/category", json=body)
    assert r.status_code == 400 and "error" in r.get_json()
    assert everything() == before


def test_category_with_screen_includes_the_redrawn_screen(client):
    more = {"screen": "categories", "params": {}, "ui": {"day": DAY}, "draft": None}
    data = category(client, key="expense_categories", add="Pets", **more).get_json()
    assert data["settings"]["expense_categories"] == ["Pets"] and "Pets" in data["view"]["html"]
    data = category(client, key="expense_categories", remove="Pets", **more).get_json()
    assert data["settings"]["expense_categories"] == [] and "Pets" not in data["view"]["html"]
