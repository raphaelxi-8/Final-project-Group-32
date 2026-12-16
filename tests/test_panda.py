"""The interactive panda: petting reactions by mood (in /ui/render), cheers after
saving a record (/ui/submit) and after ticking a task (/ui/toggle)."""
import re

import pytest

from test_api import FUTURE, post_task
from views import panda

DAY = "2026-11-18"
UI = {"day": DAY}
SMALL, LEAVES = "/static/img/panda-small.png", "/static/img/panda-leaves.png"
REACTS = {"happy": "roll", "calm": "giggle", "tired": "sway", "sad": "hug", "": "giggle"}
CJK = re.compile(r"[一-鿿]")


def render(client, ui=UI):
    r = client.post("/ui/render", json={"screen": "home", "params": {}, "ui": ui, "draft": None})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def add_task(client, title="Read", day=DAY):
    return post_task(client, {"title": title, "date": day, "start": "", "end": "",
                              "category": "Study", "note": ""})["id"]


def toggle(client, task_id, ui=UI):
    return client.post("/ui/toggle", json={"id": task_id, "ui": ui})


def assert_cheer(cheer, big=False):
    assert isinstance(cheer["line"], str) and cheer["line"]
    assert cheer["img"] == (LEAVES if big else SMALL)
    assert cheer["big"] is big


# ---------- petting: /ui/render "panda" ----------
@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("mood", ["happy", "calm", "tired", "sad", ""])
def test_pet_config_for_every_mood_and_language(client, lang, mood):
    client.put("/api/settings", json={"language": lang})
    if mood:
        client.post("/api/mood", json={"date": DAY, "mood": mood})
    p = render(client)["panda"]
    assert set(p) == {"mood", "steps", "react", "mid", "max"}
    assert p["mood"] == mood and p["react"] == REACTS[mood]
    assert p["steps"] == panda.PET_STEPS and p["steps"][0] < p["steps"][1]
    for key in ("mid", "max"):
        assert len(p[key]) >= 3 and all(isinstance(x, str) and x for x in p[key])
        # the lines are in the current language
        assert all(bool(CJK.search(x)) == (lang == "zh") for x in p[key])


def test_tired_panda_says_it_is_okay_to_rest(client):
    client.post("/api/mood", json={"date": DAY, "mood": "tired"})
    assert "休息一下也沒關係" in render(client)["panda"]["mid"]
    client.put("/api/settings", json={"language": "en"})
    assert "It's okay to rest a little." in render(client)["panda"]["mid"]


def test_panda_follows_the_mood_of_the_shown_day(client):
    client.post("/api/mood", json={"date": DAY, "mood": "sad"})
    assert render(client)["panda"]["react"] == "hug"
    assert render(client, {"day": "2026-11-19"})["panda"]["mood"] == ""


def test_shell_has_the_panda_fx_layer(client):
    html = client.get("/").get_data(as_text=True)
    assert '<div id="toast" role="status" hidden></div>\n    <div id="panda-fx" aria-hidden="true"></div>' in html


def test_task_done_toast_is_sent_to_app(client):
    assert render(client)["strings"]["task_done"] == "已完成任務"
    client.put("/api/settings", json={"language": "en"})
    assert render(client)["strings"]["task_done"] == "Task done"


# ---------- cheers after a save ----------
SAVES = {
    "expense": {"title": "Lunch", "amount": "120", "kind": "expense", "category": "Food",
                "date": DAY, "time": "12:30", "note": ""},
    # 新任務不能排在過去 / a new task can't be in the past
    "task": {"title": "Read", "date": FUTURE, "start": "", "end": "", "category": "Study", "note": "",
             "remind": False},
    "journal": {"date": DAY, "mood": "calm", "title": "Quiet day", "body": "Read a book.", "tags": [],
                "photo": "", "photoUrl": "", "preview": "", "removePhoto": False},
}


@pytest.mark.parametrize("kind", SAVES)
@pytest.mark.parametrize("mood", ["", "happy", "sad"])
def test_saving_a_record_cheers(client, kind, mood):
    if mood:
        client.post("/api/mood", json={"date": DAY, "mood": mood})
    r = client.post("/ui/submit", json={"kind": kind, "id": None, "draft": SAVES[kind], "ui": UI})
    assert r.status_code == 200, r.get_json()
    assert_cheer(r.get_json()["cheer"])


@pytest.mark.parametrize("kind", SAVES)
def test_editing_a_record_cheers_too(client, kind):
    client.post("/ui/submit", json={"kind": kind, "id": None, "draft": SAVES[kind], "ui": UI})
    records = {"expense": "expenses", "task": "tasks", "journal": "journals"}[kind]
    item_id = client.get(f"/api/data?day={DAY}").get_json()[records][0]["id"]
    r = client.post("/ui/submit", json={"kind": kind, "id": item_id, "draft": SAVES[kind], "ui": UI})
    assert_cheer(r.get_json()["cheer"])


@pytest.mark.parametrize("kind", SAVES)
def test_deleting_has_no_cheer(client, kind):
    client.post("/ui/submit", json={"kind": kind, "id": None, "draft": SAVES[kind], "ui": UI})
    records = {"expense": "expenses", "task": "tasks", "journal": "journals"}[kind]
    item_id = client.get(f"/api/data?day={DAY}").get_json()[records][0]["id"]
    r = client.post("/ui/delete", json={"kind": kind, "id": item_id, "where": "row", "ui": UI})
    assert r.get_json()["cheer"] is None


def test_cheer_lines_come_from_the_mood_tone(client):
    # gentle lines when tired or sad, normal lines otherwise (English so the lists are easy to read)
    from i18n import EN
    client.put("/api/settings", json={"language": "en"})
    for mood, tone in (("happy", "normal"), ("tired", "gentle")):
        client.post("/api/mood", json={"date": DAY, "mood": mood})
        for _ in range(5):
            r = client.post("/ui/submit", json={"kind": "expense", "id": None, "draft": SAVES["expense"], "ui": UI})
            assert r.get_json()["cheer"]["line"] in EN["cheer_expense"][tone]


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("kind", panda.CHEER_KINDS)
def test_every_cheer_kind_has_lines_in_both_tones(lang, kind):
    from i18n import LANGS
    for tone in ("normal", "gentle"):
        lines = LANGS[lang]["cheer_" + kind][tone]
        assert len(lines) >= 3 and all(lines)


# ---------- /ui/toggle ----------
def test_ticking_a_task_cheers_and_unticking_does_not(client):
    first, _ = add_task(client, "A"), add_task(client, "B")
    r = toggle(client, first)
    assert r.status_code == 200
    data = r.get_json()
    assert data["task"]["id"] == first and data["task"]["done"] is True
    assert data["toast"] == ["task_done", {}]
    assert_cheer(data["cheer"], big=False)

    data = toggle(client, first).get_json()
    assert data == {"task": {**data["task"], "done": False}, "cheer": None, "toast": None}


def test_last_task_of_the_day_is_a_big_celebration(client):
    first, last = add_task(client, "A"), add_task(client, "B")
    add_task(client, "Other day", "2026-11-19")      # a task on another day doesn't count
    assert toggle(client, first).get_json()["cheer"]["big"] is False
    data = toggle(client, last).get_json()
    assert_cheer(data["cheer"], big=True)
    assert data["toast"] == ["task_done", {}]


def test_only_task_of_the_day_is_also_big(client):
    assert_cheer(toggle(client, add_task(client)).get_json()["cheer"], big=True)


def test_day_done_lines(client):
    from i18n import ZH
    data = toggle(client, add_task(client)).get_json()
    assert data["cheer"]["line"] in ZH["cheer_day_done"]["normal"]


@pytest.mark.parametrize("body, status", [({"id": 999}, 404), ({"id": "x"}, 400), ({}, 400)])
def test_toggle_bad_id(client, body, status):
    r = client.post("/ui/toggle", json=body)
    assert r.status_code == status
    assert "error" in r.get_json()


def test_old_toggle_route_still_works(client):
    task_id = add_task(client)
    assert client.post(f"/api/tasks/{task_id}/toggle", json={}).get_json()["done"] is True
