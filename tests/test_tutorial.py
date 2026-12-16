"""新手教學:步驟表、卡片的兩個階段、外框裡給 app.js 的步驟 JSON。
Tests for the tutorial: the step list, the card's two phases, and the steps JSON in the shell."""
import html
import json
import re

import pytest

import views
from i18n import LANGS
from test_views import UI, render, seed
from views.onboarding import TUTORIAL, TUTORIAL_BACK, TUTORIAL_STEPS

# 「打開」的步驟打開哪個畫面 / which screen each "open" step opens
OPENS = {"[data-act=newTask]": "taskForm", "[data-act=newExpense]": "expenseForm",
         ".total-card": "stats", "[data-act=newJournal]": "journalForm"}
FORM_KIND = {"taskForm": "task", "expenseForm": "expense", "journalForm": "journal"}


def card(client, params):
    return client.post("/ui/render", json={"screen": "tutorial", "params": params, "ui": UI})


def test_step_list():
    assert TUTORIAL_STEPS == len(TUTORIAL) == 8
    for step in TUTORIAL:
        assert step["screen"] in views.SCREENS and step["target"]
        assert step["done"] in ("tap", "open")
    assert [s["done"] for s in TUTORIAL].count("open") == 4
    assert {s["target"] for s in TUTORIAL if s["done"] == "open"} == set(OPENS)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_texts_have_an_inside_part_only_for_open_steps(lang):
    for step, parts in zip(TUTORIAL, LANGS[lang]["tut"]):
        assert len(parts) == (3 if step["done"] == "open" else 2)
    assert len(LANGS[lang]["tut_done_items"]) == TUTORIAL_STEPS


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_card_renders_every_step_and_phase(client, lang):
    client.put("/api/settings", json={"language": lang})
    for i, step in enumerate(TUTORIAL):
        parts = LANGS[lang]["tut"][i]
        phases = ["tap", "inside"] if step["done"] == "open" else ["tap"]
        for phase in phases:
            r = card(client, {"step": i, "phase": phase})
            assert r.status_code == 200, r.get_json()
            out = r.get_json()["html"]
            assert f"{i + 1:02d} / 08" in out and 'data-tut="next"' in out and 'data-tut="back"' in out
            first_line = (parts[2] if phase == "inside" else parts[1]).split("\n")[0]
            assert html.escape(first_line) in out
        # 不給 phase = 一般階段 / no phase = the tap phase
        assert card(client, {"step": i}).get_json()["html"] == card(client, {"step": i, "phase": "tap"}).get_json()["html"]


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_last_step_does_not_promise_tap_again(lang):
    """點開關就結束教學,所以最後一步不能說「再點一次換回來」,改說在設定隨時能換回來
    Tapping the switch ends the tour, so the last step must not say "tap again to switch back";
    it says it can be switched back in Settings any time."""
    text = LANGS[lang]["tut"][-1][1]
    assert "再點一次" not in text and "tap again" not in text.lower()
    assert ("設定" in text) if lang == "zh" else ("Settings" in text)


def test_bad_steps_and_phases_are_rejected(client):
    tap_steps = [i for i, s in enumerate(TUTORIAL) if s["done"] == "tap"]
    for params in [{"step": 8}, {"step": -1}, {"step": "1"}, {"step": True}, {},
                   {"step": 0, "phase": "nope"}] + [{"step": i, "phase": "inside"} for i in tap_steps]:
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
    marks = {".mood-row": 'class="mood-row"', "[data-act=newTask]": 'data-act="newTask"',
             ".progress-card": 'class="progress-card"', "[data-act=newExpense]": 'data-act="newExpense"',
             ".periods": 'class="periods"', ".total-card": 'class="total-card" data-act="openStats"',
             "[data-act=newJournal]": 'data-act="newJournal"', ".theme-row .switch": 'class="switch"'}
    for step in TUTORIAL:
        out = render(client, step["screen"], ui=ui)["html"]
        assert marks[step["target"]] in out, step


@pytest.mark.parametrize("target, screen", OPENS.items())
def test_opened_screens_have_a_back_button(client, target, screen):
    """「打開」的步驟打開的畫面都有 ‹(裡面階段的目標)/ every screen an open step opens has ‹ (the inside target)."""
    assert TUTORIAL_BACK == "[data-act=back]"
    draft = client.post("/ui/draft", json={"kind": FORM_KIND[screen], "ui": UI}).get_json() if screen in FORM_KIND else None
    assert 'data-act="back"' in render(client, screen, draft=draft)["html"]
