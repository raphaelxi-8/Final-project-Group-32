"""六個在「把 App 弄壞」測試(2026-12-26)找到的問題,修好後不能再壞
Six problems found while trying to break the app (2026-12-26); they must stay fixed."""
from datetime import date, timedelta

import pytest

import db
from i18n import translate_error

TODAY = date.today()


def iso(days=0):
    return (TODAY + timedelta(days=days)).isoformat()


def expense(**changes):
    return {"title": "Lunch", "amount": "77", "kind": "expense", "category": "Food",
            "date": iso(), "time": "", "note": "", **changes}


def entry(**changes):
    return {"title": "Day", "body": "Text", "mood": "happy", "date": iso(), "tags": [], "photo": "", **changes}


def submit(client, kind, draft, item_id=None, **ui):
    return client.post("/ui/submit", json={"kind": kind, "id": item_id, "draft": draft, "ui": {"day": iso(), **ui}})


def render(client, name, **ui):
    return client.post("/ui/render", json={"screen": name, "params": {}, "ui": {"day": iso(), **ui}, "draft": None})


# ---------- 1. 預算打錯字 / a typo in the budget ----------
@pytest.mark.parametrize("typo", ["300-", "?", "0.001"])
def test_a_budget_typo_keeps_the_old_budget(client, typo):
    db.set_settings({"monthly_budget": 5000})
    assert client.put("/api/settings", json={"monthly_budget": typo}).status_code == 400
    assert db.get_settings()["monthly_budget"] == 5000


def test_the_budget_box_reports_text_that_is_not_a_number(client):
    """數字框打了「300-」時,瀏覽器給的 value 是空字串(和沒填一樣),要看 badInput 才分得出來
    For "300-" in a number box the browser's value is "" (same as empty); only badInput tells them apart."""
    js = client.get("/static/app.js").get_data(as_text=True)
    assert "badInput" in js[js.index("    saveBudget: "):js.index("    clearBudget: ")]


# ---------- 2. 別天的支出 / an expense for another day ----------
def test_an_expense_for_another_day_opens_that_day(client):
    reply = submit(client, "expense", expense(date=iso(-1)), ex={"period": "day", "refDay": iso()}).get_json()
    assert reply["ui"] == {"ex": {"refDay": iso(-1)}}
    assert "Lunch" in render(client, "expense", ex={"period": "day", **reply["ui"]["ex"]}).get_json()["html"]


def test_an_expense_in_the_period_on_screen_stays_there(client):
    ui = {"ex": {"period": "year", "refDay": f"{TODAY.year}-12-31"}}
    assert submit(client, "expense", expense(date=f"{TODAY.year}-01-02"), **ui).get_json()["ui"] == {}


def test_moving_an_expense_to_another_day_opens_that_day(client):
    item_id = db.add_expense(expense())["id"]
    assert submit(client, "expense", expense(date=iso(-3)), item_id).get_json()["ui"] == {"ex": {"refDay": iso(-3)}}


def test_a_category_filter_does_not_hide_the_new_expense(client):
    ui = {"ex": {"period": "day", "refDay": iso(), "cat": "Transport"}}
    assert submit(client, "expense", expense(category="Transport"), **ui).get_json()["ui"] == {}
    assert submit(client, "expense", expense(), **ui).get_json()["ui"] == {"ex": {"cat": "all"}}


# ---------- 3. 0 元的支出 / an expense of $0 ----------
@pytest.mark.parametrize("amount", ["0.001", "0.0049", "1e-9"])
def test_an_amount_that_shows_as_zero_is_refused(client, amount):
    assert submit(client, "expense", expense(amount=amount)).status_code == 400
    assert db.list_expenses() == []


def test_amounts_keep_two_decimals():
    assert db._expense_fields(expense(amount="12.345"))[1] == pytest.approx(12.35, abs=0.011)
    assert db._expense_fields(expense(amount="0.01"))[1] == 0.01


# ---------- 4. 很遠的日期 / far-off dates ----------
@pytest.mark.parametrize("day", ["0001-01-01", "1999-12-31", "2101-01-01", "9999-12-31"])
def test_far_off_dates_never_break_a_tab(client, day):
    """就算以前存過、畫面還停在那天,每個分頁也畫得出來
    Even if one was saved before and the screen still points at it, every tab can be drawn."""
    ui = {"cl": {"date": day}, "ex": {"refDay": day}, "jr": {"day": day}, "cal": {"sel": day, "month": day[:7]}}
    for name in ("home", "tasks", "expense", "stats", "journal", "calendar"):
        assert render(client, name, **ui).status_code == 200, name
    assert client.get(f"/api/data?day={day}").status_code == 400


@pytest.mark.parametrize("day", ["2000-01-01", "2100-12-31"])
def test_the_first_and_last_day_work(client, day):
    ui = {"cl": {"date": day}, "ex": {"refDay": day}, "jr": {"day": day}, "cal": {"sel": day, "month": day[:7]}}
    for name in ("home", "tasks", "expense", "stats", "journal", "calendar"):
        assert render(client, name, **ui).status_code == 200, name


# ---------- 5. 不合理的日期 / dates that make no sense ----------
@pytest.mark.parametrize("kind, draft", [("expense", expense), ("journal", entry)])
def test_records_take_dates_up_to_a_year_ahead(client, kind, draft):
    for day in ("0001-01-01", "1999-12-31", iso(367), "9999-12-31"):
        reply = submit(client, kind, draft(date=day))
        assert reply.status_code == 400, day
        message = reply.get_json()["error"]
        assert translate_error(message, "zh") != message
    for day in ("2000-01-01", iso(-400), iso(), iso(30), iso(365)):
        assert submit(client, kind, draft(date=day)).status_code == 200, day


def test_tasks_can_still_be_planned_far_ahead(client):
    task = {"title": "x", "start": "", "end": "", "category": "Study", "note": ""}
    assert submit(client, "task", {**task, "date": iso(800)}).status_code == 200
    assert submit(client, "task", {**task, "date": "9999-12-31"}).status_code == 400


# ---------- 6. 瀏覽器的上一頁 / the browser's Back ----------
def test_the_browsers_back_is_handled(client):
    js = client.get("/static/app.js").get_data(as_text=True)
    assert 'addEventListener("popstate"' in js and "history.pushState" in js
    assert 'addEventListener("beforeunload"' in js


# ---------- 7. 編輯時,那筆在別的地方被刪掉了 / the record being edited was deleted elsewhere ----------
def test_an_edit_of_a_deleted_record_can_be_saved_as_a_new_one(client):
    """app.js 收到 404 後把表單變成「新增」(拿掉 id),再按一次儲存就存得進去
    After the 404 app.js turns the form into a new entry (drops the id), so Save works the second time."""
    item_id = db.add_expense(expense())["id"]
    db.delete_expense(item_id)
    assert submit(client, "expense", expense(), item_id).status_code == 404
    assert submit(client, "expense", expense()).status_code == 200
    js = client.get("/static/app.js").get_data(as_text=True)
    saving = js[js.index("  const submit = "):js.index("  const DELETE_MODAL")]
    assert "e.status !== 404" in saving and 'warn("gone_save_again")' in saving


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_the_page_has_the_text_for_a_deleted_record(client, lang):
    db.set_settings({"language": lang})
    text = render(client, "home").get_json()["strings"]["gone_save_again"]
    assert text != "gone_save_again"
