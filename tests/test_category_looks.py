"""自己的類別可以選圖示和顏色(catEdit 畫面、/ui/category、category_looks 設定)。
Icons and colours for the user's own categories (the catEdit screen, /ui/category and the
category_looks setting)."""
import pytest

import categories as cats
import db
from i18n import LANGS
from test_views import DAY, UI, post_task, render
from trackly import reminders

TASK, EXP = "task_categories", "expense_categories"
DOG = {"icon": "dog", "color": "peach"}


def change(client, **body):
    return client.post("/ui/category", json=body)


@pytest.fixture
def pets(client):
    """同一個名字在兩個清單,外觀不同 / the same name on both lists, with different looks."""
    assert change(client, key=TASK, add="Pets", **DOG).status_code == 200
    assert change(client, key=EXP, add="Pets", icon="cat", color="mint").status_code == 200
    return client


def test_every_icon_has_a_picture_a_name_and_every_color_a_shade(client):
    css = client.get("/static/style.css").get_data(as_text=True)
    for icon in cats.ICONS:
        assert client.get(f"/static/img/pick-{icon}.png").status_code == 200
    for color in cats.COLORS:
        assert css.count(f"--pick-{color}:") == 2                 # 淺色和深色 / light and dark
    for lang in LANGS.values():
        assert set(lang["icon_names"]) == set(cats.ICONS) and set(lang["color_names"]) == set(cats.COLORS)


def test_look_is_saved_per_list_and_goes_with_the_category(pets):
    assert db.get_settings()["category_looks"] == {TASK: {"Pets": DOG}, EXP: {"Pets": {"icon": "cat", "color": "mint"}}}
    change(pets, key=TASK, remove="Pets")
    assert db.get_settings()["category_looks"] == {TASK: {}, EXP: {"Pets": {"icon": "cat", "color": "mint"}}}
    change(pets, key=TASK, add="Pets")                            # 重新加,不會帶回舊的 / added again: the old look is gone
    assert db.get_settings()["category_looks"][TASK] == {}


def test_change_only_touches_the_look(pets):
    r = change(pets, key=TASK, change="Pets", icon="star", color="blue")
    assert r.status_code == 200 and r.get_json()["settings"][TASK] == ["Pets"]
    assert db.get_settings()["category_looks"][TASK]["Pets"] == {"icon": "star", "color": "blue"}
    assert change(pets, key=TASK, change="Gone", **DOG).status_code == 404


@pytest.mark.parametrize("look", [{"icon": "nope", "color": "mint"}, {"icon": "dog", "color": "red"}, {"icon": "dog"},
                                  {"color": "mint"}, {"icon": ["dog"], "color": "mint"}, {"icon": "dog", "color": {}}])
def test_bad_looks_change_nothing(client, look):
    assert change(client, key=TASK, add="Pets", **look).status_code == 400
    s = db.get_settings()
    assert s[TASK] == [] and s["category_looks"] == {}


@pytest.mark.parametrize("value", [[], {"nope": {}}, {TASK: []}, {TASK: {"Pets": None}}, {TASK: {"": DOG}},
                                   {TASK: {f"c{i}": DOG for i in range(9)}}])
def test_bad_look_settings_are_rejected(client, value):
    assert client.put("/api/settings", json={"category_looks": value}).status_code == 400


def test_icons_show_on_every_screen(pets):
    post_task(pets, {"title": "Walk", "date": DAY, "start": "", "end": "", "category": "Pets", "note": ""})
    pets.post("/api/expenses", json={"title": "Food", "amount": 90, "category": "Pets", "kind": "expense", "date": DAY})
    ui = {**UI, "day": DAY, "cl": {"date": DAY}, "ex": {"refDay": DAY}}
    for screen, params, draft, icon in (
            ("tasks", {}, None, "dog"), ("taskCategories", {}, None, "dog"), ("pick", {"kind": "taskCategory"}, {}, "dog"),
            ("taskForm", {}, {"category": "Pets"}, "dog"), ("expense", {}, None, "cat"), ("categories", {}, None, "cat"),
            ("pick", {"kind": "expenseCategory"}, {"kind": "expense"}, "cat"), ("home", {}, None, "cat"),
            ("expenseForm", {}, {"kind": "expense", "category": "Pets"}, "cat")):
        html = render(pets, screen, params, ui, draft)["html"]
        assert f"pick-{icon}.png" in html, screen
    assert cats.COLORS["mint"] in render(pets, "stats", {}, ui)["html"]      # 甜甜圈也用選的顏色 / the donut uses the picked colour


def test_category_without_a_look_keeps_its_letter(client):
    change(client, key=TASK, add="work")
    html = render(client, "taskCategories")["html"]
    assert 'cat-ico letter' in html and ">W</span>" in html


def test_editor_keeps_unsaved_choices_and_escapes_the_name(client):
    ui = {**UI, "cat": {"name": "<b>x", "icon": "guitar", "color": "yellow"}}
    html = render(client, "catEdit", {"kind": "expense"}, ui)["html"]
    assert 'data-arg="guitar" aria-pressed="true"' in html and 'data-arg="yellow" aria-pressed="true"' in html
    assert "<b>x" not in html and 'value="&lt;b&gt;x"' in html
    # 亂送的值就用第一個 / bad values fall back to the first one
    html = render(client, "catEdit", {"kind": "task"}, {**UI, "cat": {"icon": ["x"], "color": {}}})["html"]
    assert 'data-arg="cup" aria-pressed="true"' in html and 'data-arg="lilac" aria-pressed="true"' in html
    assert client.post("/ui/render", json={"screen": "catEdit", "params": {"kind": "nope"}}).status_code == 400


def test_editing_shows_the_saved_look_and_no_name_box(pets):
    r = render(pets, "catEdit", {"kind": "expense", "edit": "Pets"})
    assert r["tab"] == "expense" and 'data-arg="cat" aria-pressed="true"' in r["html"] and 'id="cat-name"' not in r["html"]


def test_widget_dot_uses_the_picked_color():
    assert reminders.task_color("Pets", ["Pets"], {"Pets": DOG}) == cats.COLORS["peach"]
    assert reminders.task_color("Pets", ["Pets"], {}) == reminders.CUSTOM_DOT[0]
