"""新手清單(五件事,真的做了才打勾)、帶著做的導覽、歡迎和完成畫面;以及標題圖與 App 圖示。
The first-steps list (five things, ticked only when they're really done), its guided tour, the welcome
and finished screens; plus the banner and the app icon."""
import html
import json
import re
from pathlib import Path

import pytest

import db
import views
from i18n import LANGS
from test_views import render, seed
from views.onboarding import TUTORIAL

TODAY = db.today()
UI = {"day": TODAY, "cl": {"date": TODAY}, "ex": {"period": "day", "refDay": TODAY}, "jr": {"day": TODAY}}
FORMS = {"task": "taskForm", "expense": "expenseForm", "journal": "journalForm"}


def task(title="Water"):
    return db.add_task({"title": title, "date": TODAY, "start": "", "end": "", "category": "Study", "note": ""})["id"]


def expense(title="Bus"):
    return db.add_expense({"title": title, "amount": 15, "kind": "expense", "category": "Transport", "date": TODAY})["id"]


def entry(title="Hello"):
    return db.add_journal({"date": TODAY, "mood": "happy", "title": title, "body": "One line."})["id"]


def ticks():
    return db.get_settings()["first_steps"]


# ---------- 清單自己打勾 / the list ticks itself ----------
def test_each_thing_is_ticked_when_it_is_really_done(client):
    db.start_first_steps()
    assert ticks() == {}
    db.set_mood(TODAY, "happy")
    assert ticks() == {"mood": 0}
    ids = {"task": task(), "expense": expense(), "journal": entry()}
    assert ticks() == {"mood": 0, **ids}
    db.set_settings({"theme": "dark"})
    assert ticks() == {"mood": 0, **ids, "look": 0}
    assert tuple(ticks()) == db.FIRST_STEPS


def test_text_size_counts_as_the_look_too(client):
    db.start_first_steps()
    db.set_settings({"font_size": "large"})
    assert ticks() == {"look": 0}


def test_other_settings_and_edits_tick_nothing(client):
    item = task()
    db.start_first_steps()
    db.set_settings({"language": "en", "name": "Amy"})
    db.update_task(item, {"title": "Tea", "date": TODAY, "start": "", "end": "", "category": "Study", "note": ""})
    db.toggle_task(item)
    assert ticks() == {}


def test_only_the_first_record_is_noted(client):
    db.start_first_steps()
    first = task()
    task("Another one")
    assert ticks() == {"task": first}


def test_nothing_is_ticked_while_the_list_is_not_open(client):
    task()
    assert ticks() is None                     # 還沒開過 / never opened
    db.start_first_steps()
    db.close_first_steps()
    db.set_mood(TODAY, "calm")
    assert ticks() is None and db.get_settings()["tutorial_done"] is True


def test_opening_the_list_again_starts_from_zero(client):
    db.start_first_steps()
    task()
    db.close_first_steps()
    db.start_first_steps()
    assert ticks() == {} and db.get_settings()["tutorial_done"] is False


def test_removing_deletes_only_what_the_list_added(client):
    mine = task("Mine")
    db.start_first_steps()
    task(), expense(), entry()
    later = task("Later")                      # 第二個任務不是清單記下的那個 / the second task isn't the one on the list
    db.close_first_steps(remove=True)
    assert [t["id"] for t in db.list_tasks()] == [mine, later]
    assert db.list_expenses() == [] and db.list_journals() == []
    assert ticks() is None


def test_removing_skips_what_is_already_gone(client):
    db.start_first_steps()
    db.delete_task(task())
    expense()
    db.close_first_steps(remove=True)
    assert db.list_expenses() == [] and ticks() is None


@pytest.mark.parametrize("bad", [[], "x", 1, {"nap": 0}, {"task": "1"}, {"task": True}, {"task": -1}, {"task": None}])
def test_a_broken_list_is_not_saved(client, bad):
    with pytest.raises(ValueError):
        db.set_settings({"first_steps": bad})
    assert ticks() is None


def test_leftovers_of_the_old_tutorial_are_deleted_once(client):
    """舊版教學沒做完就關掉的練習資料:更新後打開 App 時刪掉,自己的資料不動
    Practice records left by the old tutorial go away on the first start after the update; the user's own stay."""
    mine, practice, spent = task("Mine"), task("Practice"), expense()
    db._kv_set("practice", db.json.dumps([["tasks", practice, "code", 1.0], ["expenses", spent, "code", 1.0]]))
    db.init_db()
    assert [t["id"] for t in db.list_tasks()] == [mine] and db.list_expenses() == []
    assert db._kv_get("practice") is None
    db.init_db()
    assert [t["id"] for t in db.list_tasks()] == [mine]


# ---------- /ui/steps ----------
def steps(client, do, **more):
    return client.post("/ui/steps", json={"do": do, **more})


def test_the_buttons_for_the_list(client):
    assert steps(client, "start").get_json() == {"first_steps": {}}
    assert steps(client, "look").get_json() == {"first_steps": {"look": 0}}     # 外觀這樣就好 / happy with the look as it is
    task()
    assert steps(client, "close").get_json() == {"first_steps": None}
    assert len(db.list_tasks()) == 1
    steps(client, "start")
    task()
    assert steps(client, "remove").get_json() == {"first_steps": None}
    assert len(db.list_tasks()) == 1


def test_the_list_and_the_screen_in_one_trip(client):
    reply = steps(client, "start", screen="home", params={}, ui=UI).get_json()
    assert "steps-card" in reply["view"]["html"] and reply["view"]["first_steps"] == {}


@pytest.mark.parametrize("bad", [None, "", "nap", 1, [], {}])
def test_unknown_buttons_are_rejected(client, bad):
    assert steps(client, bad).status_code == 400
    assert ticks() is None


# ---------- 誰會看到歡迎畫面 / who sees the welcome screen ----------
def test_the_welcome_screen_is_for_new_users_only(client):
    def asks():
        r = render(client, "home")
        return r["needs_welcome"], r["first_steps"]
    assert asks() == (True, None)
    db.start_first_steps()
    assert asks() == (False, {})
    db.close_first_steps()
    assert asks() == (False, None)


def test_someone_who_did_the_old_tutorial_sees_no_change(client):
    client.put("/api/settings", json={"tutorial_done": True})
    r = render(client, "home")
    assert (r["needs_welcome"], r["first_steps"]) == (False, None) and "steps-card" not in r["html"]


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_welcome_shows_what_is_coming(client, lang):
    client.put("/api/settings", json={"language": lang, "name": "Amy"})
    out, words = render(client, "welcome")["html"], LANGS[lang]
    places = [out.index(html.escape(words["steps"][step])) for step in db.FIRST_STEPS]
    assert places == sorted(places)
    assert re.findall(r'data-act="(\w+)"', out) == ["startSteps", "lookAround"]
    assert "Amy" in out and html.escape(words["welcome_note"].split("\n")[0]) in out


# ---------- Home 上的清單 / the list on Home ----------
def to_do(out):
    return re.findall(r'data-act="firstStep" data-arg="(\w+)"', out)


def test_home_shows_what_is_left(client):
    assert "steps-card" not in render(client, "home", ui=UI)["html"]
    db.start_first_steps()
    out = render(client, "home", ui=UI)["html"]
    assert to_do(out) == list(db.FIRST_STEPS) and "0 / 5" in out
    db.set_mood(TODAY, "happy")
    expense()
    out = render(client, "home", ui=UI)["html"]
    assert to_do(out) == ["task", "journal", "look"] and "2 / 5" in out
    assert out.count('class="step next"') == 1 and out.index('class="step next"') < out.index('data-arg="task"')
    assert 'data-act="hideSteps"' in out and 'data-act="seeSteps"' not in out


def test_home_offers_the_last_screen_when_all_is_done(client):
    db.start_first_steps()
    db.set_mood(TODAY, "happy")
    task(), expense(), entry()
    db.set_settings({"theme": "dark"})
    out = render(client, "home", ui=UI)["html"]
    assert to_do(out) == [] and "5 / 5" in out and 'data-act="seeSteps"' in out
    db.close_first_steps()
    assert "steps-card" not in render(client, "home", ui=UI)["html"]


# ---------- 表單裡的點子 / ideas in the forms ----------
def ideas(client, kind, params=None):
    draft = client.post("/ui/draft", json={"kind": kind, "ui": UI, **(params or {})}).get_json()
    out = render(client, FORMS[kind], params, UI, draft)["html"]
    return draft, [json.loads(html.unescape(x)) for x in re.findall(r'data-act="idea" data-arg="([^"]*)"', out)]


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("kind", list(FORMS))
def test_every_idea_can_be_saved_as_it_is(client, kind, lang):
    client.put("/api/settings", json={"language": lang})
    db.start_first_steps()
    draft, found = ideas(client, kind)
    assert len(found) == 3
    for idea in found:
        r = client.post("/ui/submit", json={"kind": kind, "id": None, "draft": {**draft, **idea}, "ui": UI})
        assert r.status_code == 200, r.get_json()


@pytest.mark.parametrize("kind, add", [("task", task), ("expense", expense), ("journal", entry)])
def test_ideas_are_only_for_the_first_one(client, kind, add):
    assert ideas(client, kind)[1] == []                      # 清單沒開 / the list isn't open
    old = add()
    db.start_first_steps()
    assert ideas(client, kind)[1] and ideas(client, kind, {"id": old})[1] == []     # 編輯時沒有 / not when editing
    add()
    assert ideas(client, kind)[1] == []                      # 做過了 / it's done


@pytest.mark.parametrize("kind", FORMS)
def test_ideas_step_aside_for_the_users_own_text(client, kind):
    """自己打了字就不再顯示點子,才不會一點就把字蓋掉;剛點過的點子還可以換成別的
    With the user's own text in the form the ideas are gone, so a tap can't overwrite it; an idea that
    was just tapped can still be swapped for another."""
    db.start_first_steps()
    idea = LANGS["zh"]["ideas"][kind][0]
    empty = {"tags": [], "kind": "expense"}

    def shown(draft):
        return 'data-act="idea"' in render(client, FORMS[kind], ui=UI, draft={**empty, **draft})["html"]
    assert shown({"title": ""}) and shown({"title": "  "}) and shown(idea)
    assert not shown({"title": "自己寫的"}) and not shown({**idea, "title": idea["title"] + "!"})


def test_no_spending_ideas_for_income(client):
    db.start_first_steps()
    draft, _ = ideas(client, "expense")
    assert 'data-act="idea"' not in render(client, "expenseForm", {}, UI, {**draft, "kind": "income"})["html"]


# ---------- 導覽 / the guided tour ----------
def card(client, params):
    return client.post("/ui/render", json={"screen": "tutorial", "params": params, "ui": UI})


def test_each_thing_starts_at_its_tab(client):
    assert tuple(dict.fromkeys(s["item"] for s in TUTORIAL)) == db.FIRST_STEPS
    page = client.get("/").get_data(as_text=True)
    for step, before in zip(TUTORIAL, [{"item": None}] + TUTORIAL):
        assert (step["done"] == "tab") == (step["item"] != before["item"])
        if step["done"] == "tab":
            tab = re.fullmatch(r"#tabs \[data-tab=(\w+)\]", step["target"]).group(1)
            assert f'data-tab="{tab}"' in page and tab in views.SCREENS


def test_shell_carries_the_steps(client):
    page = client.get("/").get_data(as_text=True)
    m = re.search(r'<div id="tutorial" hidden data-steps="([^"]*)"></div>', page)
    assert m and json.loads(html.unescape(m.group(1))) == TUTORIAL


@pytest.mark.parametrize("lang, limit", [("zh", 40), ("en", 90)])
def test_every_step_has_a_title_and_one_short_text(lang, limit):
    texts = LANGS[lang]["tut"]
    assert len(texts) == len(TUTORIAL)
    assert all(title and 0 < len(text) <= limit and "\n" not in text for title, text in texts)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_a_card_always_shows_one_way_forward_and_later(client, lang):
    client.put("/api/settings", json={"language": lang})
    db.start_first_steps()
    for i, step in enumerate(TUTORIAL):
        out = card(client, {"step": i}).get_json()["html"]
        title, text = LANGS[lang]["tut"][i]
        assert html.escape(title) in out and html.escape(text) in out
        press = step["done"] in ("tab", "tap")
        assert ("tap-hint" in out) == press and ('data-tut="next"' in out) == (not press)
        assert 'data-tut="later"' in out
        assert ('data-tut="back"' in out) == ("data-act=save" in step["target"])     # 存檔前可以回去改 / before saving you can go back and edit
        lost = card(client, {"step": i, "lost": True}).get_json()["html"]
        assert 'data-tut="next"' in lost and "tap-hint" not in lost                   # 找不到目標也不會卡住 / never stuck if the target is gone


def test_the_card_shows_which_things_are_done(client):
    db.start_first_steps()
    db.set_mood(TODAY, "happy")
    task()
    i = next(i for i, s in enumerate(TUTORIAL) if s["item"] == "expense")
    out = card(client, {"step": i}).get_json()["html"]
    assert re.findall(r'<i class="([^"]*)"', out) == ["ok", "ok", "on", "", ""]


def test_only_the_very_last_step_says_done(client):
    look = len(TUTORIAL) - 1
    done = html.escape(LANGS["zh"]["tut_done"])
    db.start_first_steps()
    assert f">{done}</button>" not in card(client, {"step": look}).get_json()["html"]
    db.set_mood(TODAY, "happy")
    task(), expense(), entry()
    assert f">{done}</button>" in card(client, {"step": look}).get_json()["html"]


def test_bad_steps_are_rejected(client):
    for params in [{"step": len(TUTORIAL)}, {"step": -1}, {"step": "1"}, {"step": True}, {}]:
        assert card(client, params).status_code == 400, params


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("with_data", [False, True])
def test_the_whole_tour_can_be_done(client, with_data, lang):
    """照著步驟走一遍:每個目標都在畫面上而且只有一個,點一個點子就能存,最後五件事都打勾
    Walk through every step: each target is on its screen exactly once, one tapped idea is enough to
    save, and in the end all five things are ticked."""
    if with_data:
        seed(client)
    client.put("/api/settings", json={"language": lang})
    before = [len(x) for x in (db.list_tasks(), db.list_expenses(), db.list_journals())]
    steps(client, "start")
    screen, draft = "home", None
    for step in TUTORIAL:
        target, item = step["target"].replace("{id}", str(ticks().get("task"))), step["item"]
        if step["done"] == "tab":
            screen = re.search(r"data-tab=(\w+)", target).group(1)
            continue
        out = render(client, screen, ui=UI, draft=draft)["html"]
        attrs = re.findall(r"\[([\w-]+)='?(\w+)'?\]", target)
        wanted = " ".join(f'{k}="{v}"' for k, v in attrs) or re.search(r"\.([\w-]+)$", target).group(1)
        assert len(re.findall(rf'(?<![\w-]){wanted}(?![\w-])', out)) == 1, (step, wanted)
        if "data-act=new" in target:
            draft = client.post("/ui/draft", json={"kind": item, "ui": {**UI, "from": screen}}).get_json()
            screen = FORMS[item]
        elif step["done"] == "fill":
            draft.update(json.loads(html.unescape(re.search(r'data-act="idea" data-arg="([^"]*)"', out).group(1))))
        elif "data-act=save" in target:
            r = client.post("/ui/submit", json={"kind": item, "id": None, "draft": draft, "ui": UI})
            assert r.status_code == 200, r.get_json()
            screen, draft = r.get_json()["root"], None
        elif item == "mood":
            client.post("/ui/mood", json={"date": TODAY, "mood": "calm"})
        elif item == "look":
            steps(client, "look")
        assert (item in ticks()) == (step["done"] == "try" or "data-act=save" in target or item == "mood")
    assert set(ticks()) == set(db.FIRST_STEPS)
    assert [len(x) for x in (db.list_tasks(), db.list_expenses(), db.list_journals())] == [n + 1 for n in before]


def test_every_button_does_something(client):
    """按鈕的名字在 app.js 裡都有對應的動作,改名時才不會漏掉一邊
    Every button's name has its action in app.js, so renaming one side can't be forgotten."""
    js = client.get("/static/app.js").get_data(as_text=True)
    actions = js[js.index("const ACTIONS = {"):js.index("\n  };", js.index("const ACTIONS = {"))]
    db.start_first_steps()
    screens = [render(client, name, ui=UI, draft={"title": "", "tags": []})["html"]
               for name in ("welcome", "home", "settings", *FORMS.values())]
    db.set_mood(TODAY, "happy")
    task(), expense(), entry(), db.tick_step("look")
    screens += [render(client, name, ui=UI)["html"] for name in ("home", "tutorialDone")]
    for act in {act for out in screens for act in re.findall(r'data-act="(\w+)"', out)}:
        assert re.search(rf"^    {act}: ", actions, re.M), act
    for button in ("next", "back", "later"):
        assert re.search(rf"\b{button}: tut", js), button


def test_the_phones_back_key_uses_the_cards_buttons():
    """手機的返回鍵:先按卡片的「返回」,沒有就按「晚點再做」(導覽中畫面上的 ‹ 點不了)
    The phone's back key presses the card's Back, or else Later (the screen's ‹ can't be tapped during the tour)."""
    source = (Path(views.__file__).parents[1] / "trackly" / "android.py").read_text(encoding="utf-8")
    script = source.split("PRESS_BACK = (")[1].split("def __init__")[0]
    assert re.findall(r"data-(?:tut|act)=(\w+)", script) == ["back", "later", "back"]


def test_the_glow_holds_still_while_typing(client):
    """在手機上打字(卡片縮成一條)時光圈不閃:一直重畫會讓每個字慢好幾倍。要寫在會閃的那條後面才有用
    While typing on a phone (the card is one bar) the glow holds still: redrawing it all the time makes every
    letter several times slower. The rule only works if it comes after the one that makes the glow pulse."""
    css = client.get("/static/style.css").get_data(as_text=True)
    pulse = css.find("animation: tut-glow")
    still = css.find(":where(#app:has(#tutorial.mini)) #tut-spot::after { animation: none; }")
    assert 0 < pulse < still


def test_the_light_is_placed_with_the_text_size_in_mind(client):
    """文字大小會放大 #view,但沒更新的 Android WebView(Chrome 128 以前)說的位置沒有算進去,光圈就會照到旁邊。
    app.js 量位置都要用 rect()(它會乘回來),不能直接用 getBoundingClientRect
    The text size zooms #view, but an Android WebView that isn't updated (before Chrome 128) leaves that out of the
    positions it reports, so the light lands beside its target. app.js measures everything with rect(), which puts it back."""
    js = client.get("/static/app.js").get_data(as_text=True)
    before, _, rest = js.partition("const rect = (() => {")
    helper, _, after = rest.partition("\n  })();")
    assert "getComputedStyle(view).zoom" in helper
    assert "getBoundingClientRect" not in before + after


# ---------- 完成畫面 / the finished screen ----------
def test_the_last_screen_lists_what_was_made(client):
    db.start_first_steps()
    db.set_mood(TODAY, "sad")
    task("Water <b>"), expense("Bus"), entry("My day")
    db.set_settings({"theme": "dark"})
    out = render(client, "tutorialDone", ui=UI)["html"]
    for text in (views.ui.moods.FACES["sad"], "Water &lt;b&gt;", "Bus", "$15", "My day", "Dark"):
        assert text in out, text
    assert re.findall(r'data-act="(\w+)"', out) == ["finishSteps", "removeSteps"]


def test_the_last_screen_without_records(client):
    """新增的都刪掉了:不用再問要不要刪 / everything added is already gone: no need to offer removing it."""
    db.start_first_steps()
    db.delete_task(task())
    out = render(client, "tutorialDone", ui=UI)["html"]
    assert re.findall(r'data-act="(\w+)"', out) == ["finishSteps"]


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_removing_asks_first(client, lang):
    client.put("/api/settings", json={"language": lang})
    assert html.escape(LANGS[lang]["remove_steps_q"]) in render(client, "modal", {"kind": "removeSteps"})["html"]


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
