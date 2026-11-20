"""Form modules: saving and deleting records through /ui/submit and /ui/delete.

The reply tells app.js what to do next: {"root": tab to go back to (or None = stay),
"ui": changes to its ui state, "toast": [string key, args]}.
"""
import pytest

DAY = "2026-11-18"
UI = {"day": DAY}
LUNCH = {"title": "Lunch", "amount": "1234.5", "kind": "expense", "category": "Food",
         "date": DAY, "time": "12:30", "note": ""}


def submit(client, kind, draft, item_id=None):
    return client.post("/ui/submit", json={"kind": kind, "id": item_id, "draft": draft, "ui": UI})


def delete(client, kind, item_id, where):
    return client.post("/ui/delete", json={"kind": kind, "id": item_id, "where": where, "ui": UI})


def expenses(client):
    return client.get(f"/api/data?day={DAY}").get_json()["expenses"]


# ---------- expense ----------
def test_add_expense_goes_to_expense_tab_with_amount_toast(client):
    r = submit(client, "expense", LUNCH)
    assert r.status_code == 200, r.get_json()
    assert r.get_json() == {"root": "expense", "ui": {}, "toast": ["expense_added", {"amount": "1,234.5"}]}
    [saved] = expenses(client)
    assert saved["title"] == "Lunch" and saved["amount"] == 1234.5


def test_edit_expense_updates_it(client):
    item_id = submit(client, "expense", LUNCH) and expenses(client)[0]["id"]
    r = submit(client, "expense", {**LUNCH, "title": "Dinner"}, item_id)
    assert r.get_json() == {"root": "expense", "ui": {}, "toast": ["expense_updated", {}]}
    assert [e["title"] for e in expenses(client)] == ["Dinner"]


def test_income_saves_the_category_the_form_showed(client):
    # the form shows an income entry with an expense-only category as the first income category
    submit(client, "expense", {**LUNCH, "kind": "income", "category": "Food"})
    assert expenses(client)[0]["category"] == "Allowance"


def test_only_form_fields_are_saved(client):
    r = submit(client, "expense", {**LUNCH, "id": 999, "photoUrl": "x"})
    assert r.status_code == 200
    assert expenses(client)[0]["id"] != 999


def test_invalid_expense_is_rejected_with_the_db_message(client):
    r = submit(client, "expense", {**LUNCH, "amount": "0"})
    assert r.status_code == 400
    assert r.get_json() == {"error": "Amount must be greater than 0"}
    assert expenses(client) == []


def test_delete_expense_from_form_goes_back_to_expense_tab(client):
    submit(client, "expense", LUNCH)
    r = delete(client, "expense", expenses(client)[0]["id"], "form")
    assert r.get_json() == {"root": "expense", "ui": {}, "toast": ["deleted", {}]}
    assert expenses(client) == []


def test_delete_expense_row_stays_on_the_screen(client):
    submit(client, "expense", LUNCH)
    r = delete(client, "expense", expenses(client)[0]["id"], "row")
    assert r.get_json() == {"root": None, "ui": {}, "toast": ["deleted", {}]}
    assert expenses(client) == []


def test_missing_expense_is_404(client):
    for r in (submit(client, "expense", LUNCH, 999), delete(client, "expense", 999, "row")):
        assert r.status_code == 404
        assert r.get_json() == {"error": "That item no longer exists"}


# ---------- task ----------
STUDY = {"title": "Read chapter 3", "date": "2026-11-20", "start": "09:00", "end": "10:00",
         "category": "Study", "note": ""}


def tasks(client):
    return client.get(f"/api/data?day={DAY}").get_json()["tasks"]


def test_add_task_shows_its_day_on_the_check_list(client):
    r = submit(client, "task", STUDY)
    assert r.status_code == 200, r.get_json()
    assert r.get_json() == {"root": "tasks", "ui": {"cl": {"date": "2026-11-20"}}, "toast": ["task_added", {}]}
    [saved] = tasks(client)
    assert saved["title"] == "Read chapter 3" and saved["start"] == "09:00"


def test_edit_task_updates_it_and_keeps_it_done(client):
    submit(client, "task", STUDY)
    item_id = tasks(client)[0]["id"]
    client.post(f"/api/tasks/{item_id}/toggle")
    r = submit(client, "task", {**STUDY, "title": "Read chapter 4", "date": DAY}, item_id)
    assert r.get_json() == {"root": "tasks", "ui": {"cl": {"date": DAY}}, "toast": ["task_updated", {}]}
    [saved] = tasks(client)
    assert saved["title"] == "Read chapter 4" and saved["done"]


def test_invalid_task_is_rejected_with_the_db_message(client):
    r = submit(client, "task", {**STUDY, "end": "08:00"})
    assert r.status_code == 400
    assert r.get_json() == {"error": "End time must be after start time"}
    assert tasks(client) == []


@pytest.mark.parametrize("where, root", [("form", "tasks"), ("row", None)])
def test_delete_task(client, where, root):
    submit(client, "task", STUDY)
    r = delete(client, "task", tasks(client)[0]["id"], where)
    assert r.get_json() == {"root": root, "ui": {}, "toast": ["deleted", {}]}
    assert tasks(client) == []


def test_missing_task_is_404(client):
    for r in (submit(client, "task", STUDY, 999), delete(client, "task", 999, "form")):
        assert r.status_code == 404
        assert r.get_json() == {"error": "That item no longer exists"}


# ---------- bad requests ----------
@pytest.mark.parametrize("payload, error", [
    ({"kind": "nope", "id": None, "draft": {}}, "Unknown form"),
    ({"kind": "expense", "id": "1", "draft": {}}, "Invalid id"),
    ({"kind": "expense", "id": None, "draft": "x"}, "Invalid request"),
])
def test_bad_submit_is_rejected(client, payload, error):
    r = client.post("/ui/submit", json=payload)
    assert r.status_code == 400 and r.get_json() == {"error": error}


@pytest.mark.parametrize("payload, error", [
    ({"kind": "expense", "id": 1, "where": "elsewhere"}, "Invalid request"),
    ({"kind": "expense", "id": None, "where": "row"}, "Invalid id"),
])
def test_bad_delete_is_rejected(client, payload, error):
    r = client.post("/ui/delete", json=payload)
    assert r.status_code == 400 and r.get_json() == {"error": error}
