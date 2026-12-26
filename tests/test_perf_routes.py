"""少跑幾趟網路的路由:GET /api/settings,以及 /ui/toggle、/ui/mood、/ui/settings 順便回傳重畫好的畫面;
外框頁不再被 Google 字型擋住。
Routes that save network round trips: GET /api/settings, and /ui/toggle, /ui/mood,
/ui/settings also returning the redrawn screen; the shell page no longer waits for Google Fonts."""
import datetime
import re

import pytest

import db

# 今天(新任務不能在過去)/ today (new tasks can't be in the past)
DAY = datetime.date.today().isoformat()
UI = {"day": DAY, "cl": {"date": DAY, "cat": "all", "showDone": True}}
# /ui/render 回覆一定有的欄位 / fields every /ui/render reply has
VIEW_KEYS = {"html", "tab", "form", "theme", "font", "lang", "needs_welcome", "first_steps", "needs_name", "mood", "panda", "strings"}


def add_task(client, title="Read"):
    r = client.post("/api/tasks", json={"title": title, "date": DAY, "start": "", "end": "",
                                        "category": "Study", "note": ""})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def screen(name, **extra):
    """請求裡「順便重畫」的欄位 / the "redraw this too" fields of a request."""
    return {"screen": name, "params": {}, "ui": UI, "draft": None, **extra}


# ---------- GET /api/settings ----------
def test_get_settings_matches_api_data(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    assert r.get_json() == db.get_settings() == client.get("/api/data").get_json()["settings"]


def test_get_settings_sees_saved_changes(client):
    client.put("/api/settings", json={"theme": "dark", "expense_categories": ["Pets"]})
    s = client.get("/api/settings").get_json()
    assert s["theme"] == "dark" and s["expense_categories"] == ["Pets"]


# ---------- /ui/toggle ----------
def test_toggle_without_screen_keeps_the_old_reply(client):
    task_id = add_task(client)
    data = client.post("/ui/toggle", json={"id": task_id, "ui": UI}).get_json()
    assert set(data) == {"task", "cheer", "toast"}
    assert data["task"]["done"] is True and data["toast"] == ["task_done", {}]


def test_toggle_with_screen_includes_the_redrawn_screen(client):
    task_id = add_task(client, "Water the plants")
    data = client.post("/ui/toggle", json=screen("tasks", id=task_id)).get_json()
    assert data["task"]["done"] is True and data["toast"] == ["task_done", {}] and data["cheer"]
    view = data["view"]
    assert VIEW_KEYS <= set(view) and view["tab"] == "tasks"
    assert "Water the plants" in view["html"]
    # 和另外呼叫 /ui/render 畫出來的一樣 / the same as a separate /ui/render call
    assert view["html"] == client.post("/ui/render", json=screen("tasks")).get_json()["html"]
    # 取消勾選也會重畫 / unticking redraws too
    again = client.post("/ui/toggle", json=screen("tasks", id=task_id)).get_json()
    assert again["task"]["done"] is False and again["toast"] is None and "html" in again["view"]


def test_toggle_with_unknown_screen_changes_nothing(client):
    task_id = add_task(client)
    r = client.post("/ui/toggle", json=screen("nope", id=task_id))
    assert r.status_code == 400 and "error" in r.get_json()
    assert not [t for t in db.list_tasks() if t["done"]]


def test_toggle_with_screen_still_checks_the_id(client):
    assert client.post("/ui/toggle", json=screen("tasks", id="x")).status_code == 400
    assert client.post("/ui/toggle", json=screen("tasks", id=999)).status_code == 404


# ---------- /ui/mood ----------
def test_mood_saves_and_redraws(client):
    data = client.post("/ui/mood", json=screen("home", date=DAY, mood="tired")).get_json()
    assert data["mood"] == "tired"
    assert data["view"]["mood"] == "tired" and data["view"]["panda"]["mood"] == "tired"
    assert client.get(f"/api/data?day={DAY}").get_json()["mood"] == "tired"


def test_mood_without_screen_has_no_view(client):
    r = client.post("/ui/mood", json={"date": DAY, "mood": "happy"})
    assert r.status_code == 200 and r.get_json() == {"mood": "happy"}


@pytest.mark.parametrize("body", [{"date": DAY, "mood": "angry"}, {"date": "x", "mood": "happy"}])
def test_mood_rejects_bad_input(client, body):
    r = client.post("/ui/mood", json={**body, **screen("home")})
    assert r.status_code == 400 and "error" in r.get_json()


def test_old_mood_route_unchanged(client):
    r = client.post("/api/mood", json={"date": DAY, "mood": "calm"})
    assert r.get_json() == {"mood": "calm"}


# ---------- /ui/settings ----------
@pytest.mark.parametrize("change, field, value", [
    ({"theme": "dark"}, "theme", "dark"),
    ({"language": "en"}, "lang", "en"),
    ({"font_size": "large"}, "font", "large"),
])
def test_settings_save_and_redraw_with_the_new_look(client, change, field, value):
    data = client.post("/ui/settings", json=screen("settings", settings=change)).get_json()
    key = next(iter(change))
    assert data["settings"][key] == change[key] == db.get_settings()[key]
    assert data["view"][field] == value and data["view"]["tab"] == "settings"


def test_settings_new_category_shows_on_the_redrawn_screen(client):
    data = client.post("/ui/settings", json=screen("categories", settings={"expense_categories": ["Pets"]})).get_json()
    assert data["settings"]["expense_categories"] == ["Pets"]
    assert "Pets" in data["view"]["html"]


def test_settings_without_screen_has_no_view(client):
    data = client.post("/ui/settings", json={"settings": {"notifications": False}}).get_json()
    assert set(data) == {"settings"} and data["settings"]["notifications"] is False


@pytest.mark.parametrize("body", [
    {"settings": {"theme": "purple"}},       # 不合法的值 / invalid value
    {"settings": {"nope": 1}},               # 不認得的設定 / unknown setting
    {"settings": "dark"},                    # 不是物件 / not an object
    {},                                      # 沒有 settings / no settings
])
def test_settings_rejects_bad_input(client, body):
    r = client.post("/ui/settings", json={**body, **screen("settings")})
    assert r.status_code == 400 and "error" in r.get_json()


def test_settings_with_unknown_screen_changes_nothing(client):
    r = client.post("/ui/settings", json=screen("nope", settings={"theme": "dark"}))
    assert r.status_code == 400
    assert db.get_settings()["theme"] == "light"


# ---------- 外框頁 / the shell page ----------
def test_shell_fonts_do_not_block_the_first_paint(client):
    html = client.get("/").get_data(as_text=True)
    links = re.findall(r"<link\b[^>]*>", html.split("<noscript>")[0] + html.split("</noscript>")[-1])
    fonts = [link for link in links if "fonts.googleapis.com/css2" in link]
    # 只剩 preload(載好才變成 stylesheet),外面沒有會擋住畫面的字型 stylesheet
    # Only a preload (it becomes a stylesheet once loaded); no blocking fonts stylesheet outside <noscript>
    assert fonts and all('rel="preload"' in f and 'as="style"' in f and "onload=" in f for f in fonts)
    assert not any('rel="stylesheet"' in f for f in fonts)
    # 沒有 JavaScript 時的備用 / the fallback without JavaScript
    assert re.search(r"<noscript><link rel=\"stylesheet\" href=\"https://fonts\.googleapis\.com/css2", html)
    # 預先連線和自己的 style.css 都還在 / the preconnects and our own style.css are still there
    assert 'rel="preconnect" href="https://fonts.googleapis.com"' in html
    assert '<link rel="stylesheet" href="/static/style.css">' in html
