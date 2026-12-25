"""新手教學:步驟表、小卡片、外框裡給 app.js 的步驟 JSON;以及標題圖與 App 圖示。
Tests for the tutorial: the step list, the small card, and the steps JSON in the shell;
plus the banner and the app icon."""
import html
import json
import re

import pytest

import db
import views
from i18n import LANGS
from test_views import UI, render, seed
from views.onboarding import TUTORIAL, TUTORIAL_PARTS, TUTORIAL_STEPS

TABS = ["tasks", "expense", "home", "journal", "settings"]


def card(client, params):
    return client.post("/ui/render", json={"screen": "tutorial", "params": params, "ui": UI})


def test_step_list():
    assert TUTORIAL_STEPS == len(TUTORIAL) and TUTORIAL_PARTS == 5
    for step in TUTORIAL:
        assert step["screen"] in views.SCREENS and step["done"] in ("next", "tap", "try")
        assert bool(step.get("form")) == step["screen"].endswith("Form")
    parts = [s["part"] for s in TUTORIAL]
    assert parts == sorted(parts) and set(parts) == set(range(TUTORIAL_PARTS))
    # 每個按鈕都真的能按,只有最後一步是用看的 / every button can really be pressed; only the last step is just read
    assert [s["done"] for s in TUTORIAL].index("next") == TUTORIAL_STEPS - 1


def test_a_new_screen_is_only_reached_by_pressing_something():
    """畫面不會自己跳:下一步在別的畫面時,這一步一定要使用者自己按
    Screens never change by themselves: when the next step is elsewhere, the user has to press something."""
    for step, after in zip(TUTORIAL, TUTORIAL[1:]):
        if step["target"].startswith("#tabs"):
            assert step["target"] == f"#tabs [data-tab={after['screen']}]" and after["screen"] in TABS
        elif step["screen"] != after["screen"]:
            assert step["done"] == "tap" and "data-act=" in step["target"]


@pytest.mark.parametrize("lang, limit", [("zh", 45), ("en", 100)])
def test_every_step_has_a_title_and_one_short_text(lang, limit):
    texts = LANGS[lang]["tut"]
    assert len(texts) == TUTORIAL_STEPS
    assert all(title and 0 < len(text) <= limit and "\n" not in text for title, text in texts)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_card_has_exactly_one_way_forward(client, lang):
    client.put("/api/settings", json={"language": lang})
    for i, step in enumerate(TUTORIAL):
        out = card(client, {"step": i}).get_json()["html"]
        title, text = LANGS[lang]["tut"][i]
        assert html.escape(title) in out and html.escape(text) in out
        assert ('data-tut="next"' in out) == (step["done"] != "tap")
        assert ("tap-hint" in out) == (step["done"] == "tap")
        lost = card(client, {"step": i, "lost": True}).get_json()["html"]
        assert 'data-tut="next"' in lost and "tap-hint" not in lost            # 找不到目標也不會卡住 / never stuck if the target is gone
        assert ('data-tut="back"' in out) == (i > 0)                           # 第一步沒有「返回」/ no Back on the first step
        assert ('data-tut="skip"' in out) == (i < TUTORIAL_STEPS - 1)          # 最後一步不用「略過」/ no Skip on the last step
        assert out.count("<i") == TUTORIAL_PARTS and out.count("class=on") == 1


def test_bad_steps_are_rejected(client):
    for params in [{"step": TUTORIAL_STEPS}, {"step": -1}, {"step": "1"}, {"step": True}, {}]:
        assert card(client, params).status_code == 400, params


def test_shell_carries_the_steps(client):
    page = client.get("/").get_data(as_text=True)
    m = re.search(r'<div id="tutorial" hidden data-steps="([^"]*)"></div>', page)
    assert m and json.loads(html.unescape(m.group(1))) == TUTORIAL


TOUR = {**UI, "tour": "t1", "cl": {"date": db.today()}, "ex": {"period": "day", "refDay": UI["day"]}, "jr": {"day": UI["day"]}}


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("with_data", [False, True])
def test_the_whole_tour_can_be_done(client, with_data, lang):
    """照著步驟走一遍:每個目標都在畫面上,範例直接按儲存就會成功,最後練習的東西都不見、原本的都還在
    Walk through every step: each target is on its screen, the examples can be saved as they are, and in
    the end the practice records are gone while the user's own are all still there."""
    if with_data:
        seed(client)
    client.put("/api/settings", json={"language": lang})
    before = [db.list_tasks(), db.list_expenses(), db.list_journals()]
    page = client.get("/").get_data(as_text=True)
    draft, last = None, None
    for step in TUTORIAL:
        kind = step["screen"].removesuffix("Form")
        if step.get("form") and draft is None:
            draft = client.post("/ui/draft", json={"kind": kind, "ui": {**TOUR, "from": kind}}).get_json()
        out = render(client, step["screen"], ui=TOUR, draft=draft if step.get("form") else None)["html"]
        target = step["target"].replace("{id}", str(last))
        attrs = re.findall(r"\[([\w-]+)='?([\w-]+)'?\]", target)
        where = page if target.startswith("#tabs") else out
        if attrs:
            assert " ".join(f'{k}="{v}"' for k, v in attrs) in where, step
        else:
            assert re.search(rf'class="[^"]*{target.split(".")[-1]}[ "]', where), step
        if "data-act=save" in target:
            r = client.post("/ui/submit", json={"kind": kind, "id": None, "draft": draft, "ui": TOUR})
            assert r.status_code == 200 and r.get_json()["practice"], r.get_json()
            last, draft = r.get_json()["practice"], None
        elif "toggleTask" in target:
            assert client.post("/ui/toggle", json={"id": last, "ui": TOUR}).get_json()["cheer"]
    assert [len(x) for x in (db.list_tasks(), db.list_expenses(), db.list_journals())] == [len(x) + 1 for x in before]
    assert client.post("/ui/practice", json={"tour": "t1"}).get_json() == {"deleted": 3}
    assert [db.list_tasks(), db.list_expenses(), db.list_journals()] == before


def practice_task(client, tour):
    draft = client.post("/ui/draft", json={"kind": "task", "ui": {**TOUR, "tour": tour}}).get_json()
    return client.post("/ui/submit", json={"kind": "task", "draft": draft, "ui": {**TOUR, "tour": tour}}).get_json()


def test_practice_is_only_deleted_by_its_own_tour_or_when_old(client, monkeypatch):
    practice_task(client, "mine")
    practice_task(client, "other")
    assert client.post("/ui/practice", json={"tour": "mine"}).get_json() == {"deleted": 1}
    client.get("/")                                              # 還很新:可能有人正在教學 / still new: someone may be mid-tour
    assert len(db.list_tasks()) == 1
    later = db.time.time() + db.PRACTICE_SECONDS + 1
    monkeypatch.setattr(db.time, "time", lambda: later)
    client.get("/")                                              # 舊的:打開 App 時清掉 / old: cleared when the app opens
    assert db.list_tasks() == []


def test_outside_the_tour_nothing_is_practice(client):
    plain = {k: v for k, v in TOUR.items() if k != "tour"}
    draft = client.post("/ui/draft", json={"kind": "task", "ui": plain}).get_json()
    assert draft["title"] == ""
    r = client.post("/ui/submit", json={"kind": "task", "draft": {**draft, "title": "Real"}, "ui": plain}).get_json()
    assert "practice" not in r
    assert client.post("/ui/practice", json={}).get_json() == {"deleted": 0} and len(db.list_tasks()) == 1


# ---------- 標題圖與圖示 / banner and icon ----------
def test_banner_and_icon(client):
    """標題圖淺色 / 深色各一張,形狀一樣;圖示放在分頁標籤和「關於」
    One banner for light and one for dark, in the same shape; the icon is on the browser tab and in About."""
    page = client.get("/").get_data(as_text=True)
    css = client.get("/static/style.css").get_data(as_text=True)
    assert 'class="brand-header"' in page and "/static/img/app-icon.png" in page
    assert "app-icon.png" in render(client, "about")["html"]
    ratio = []
    for name in ("brand-header.png", "brand-header-dark.png"):
        assert f"img/{name}" in css
        data = client.get(f"/static/img/{name}").data
        ratio.append(int.from_bytes(data[16:20], "big") / int.from_bytes(data[20:24], "big"))   # PNG 的寬 / 高 / a PNG's width / height
    assert ratio[0] == pytest.approx(ratio[1], rel=0.01)
