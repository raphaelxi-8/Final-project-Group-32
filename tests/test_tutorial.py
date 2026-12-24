"""新手教學:步驟表、小卡片、外框裡給 app.js 的步驟 JSON;以及標題圖與 App 圖示。
Tests for the tutorial: the step list, the small card, and the steps JSON in the shell;
plus the banner and the app icon."""
import html
import json
import re

import pytest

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
        assert step["screen"] in views.SCREENS and step["done"] in ("next", "tap")
    parts = [s["part"] for s in TUTORIAL]
    assert parts == sorted(parts) and set(parts) == set(range(TUTORIAL_PARTS))
    assert [s["target"] for s in TUTORIAL if s.get("live")] == [".mood-row"]      # 只有心情會真的存 / only the mood is really saved


def test_a_new_screen_is_only_reached_by_tapping_its_tab():
    """畫面不會自己跳:下一步在別的畫面時,這一步一定是「點那個分頁」
    Screens never change by themselves: when the next step is elsewhere, this step is "tap that tab"."""
    for step, after in zip(TUTORIAL, TUTORIAL[1:]):
        if step["done"] == "tap":
            assert step["target"] == f"#tabs [data-tab={after['screen']}]" and after["screen"] in TABS
        else:
            assert step["screen"] == after["screen"]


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
        assert ('data-tut="next"' in out) == (step["done"] == "next")
        assert ("tap-hint" in out) == (step["done"] == "tap")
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


@pytest.mark.parametrize("with_data", [False, True])
def test_targets_exist_on_their_screens(client, with_data):
    """每一步的目標在它的畫面上找得到(有資料、沒資料都一樣)
    Every step's target is on its screen, with and without data."""
    if with_data:
        seed(client)
    ui = {**UI, "cl": {"date": UI["day"]}, "ex": {"period": "day", "refDay": UI["day"]}, "jr": {"day": UI["day"]}}
    page = client.get("/").get_data(as_text=True)
    for step in TUTORIAL:
        out = render(client, step["screen"], ui=ui)["html"]
        tab = re.fullmatch(r"#tabs \[data-tab=(\w+)\]", step["target"])
        act = re.fullmatch(r"#view \[data-act=(\w+)\]", step["target"])
        if tab:
            assert f'data-tab="{tab.group(1)}"' in page
        elif act:
            assert f'data-act="{act.group(1)}"' in out, step
        else:
            assert step["target"] == ".mood-row" and 'class="mood-row"' in out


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
