"""Form modules: saving and deleting records through /ui/submit and /ui/delete.

The reply tells app.js what to do next: {"root": tab to go back to (or None = stay),
"ui": changes to its ui state, "toast": [string key, args]}.
"""
import os

import pytest

from test_api import PNG_URL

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


def test_delete_expense_from_its_page_goes_back_to_expense_tab(client):
    submit(client, "expense", LUNCH)
    r = delete(client, "expense", expenses(client)[0]["id"], "page")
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


@pytest.mark.parametrize("where, root", [("page", "tasks"), ("row", None)])
def test_delete_task(client, where, root):
    submit(client, "task", STUDY)
    r = delete(client, "task", tasks(client)[0]["id"], where)
    assert r.get_json() == {"root": root, "ui": {}, "toast": ["deleted", {}]}
    assert tasks(client) == []


def test_missing_task_is_404(client):
    for r in (submit(client, "task", STUDY, 999), delete(client, "task", 999, "page")):
        assert r.status_code == 404
        assert r.get_json() == {"error": "That item no longer exists"}


# ---------- journal ----------
# the draft the journal form keeps (photoUrl / preview / removePhoto are only for the screen)
DIARY = {"date": "2026-11-17", "mood": "calm", "title": "Quiet day", "body": "Read a book.",
         "tags": ["Study"], "photo": "📚", "photoUrl": "", "preview": "blob:x", "removePhoto": False}


def journals(client):
    return client.get(f"/api/data?day={DAY}").get_json()["journals"]


def test_add_journal_shows_its_day_on_the_journal_tab(client):
    r = submit(client, "journal", DIARY)
    assert r.status_code == 200, r.get_json()
    assert r.get_json() == {"root": "journal", "ui": {"jr": {"day": "2026-11-17"}},
                            "toast": ["journal_saved_toast", {}]}
    [saved] = journals(client)
    assert (saved["title"], saved["mood"], saved["tags"], saved["photo"], saved["photo_url"]) == \
        ("Quiet day", "calm", ["Study"], "📚", "")


def test_journal_photo_is_added_kept_and_removed(client, photo_dir):
    submit(client, "journal", {**DIARY, "photo_data": PNG_URL})
    [saved] = journals(client)
    assert saved["photo_url"] and len(os.listdir(photo_dir)) == 1

    # editing without touching the photo keeps it
    submit(client, "journal", {**DIARY, "title": "Still quiet", "photoUrl": saved["photo_url"]}, saved["id"])
    assert journals(client)[0]["photo_url"] == saved["photo_url"]

    # "remove photo" on the form removes it (and the file)
    submit(client, "journal", {**DIARY, "photoUrl": saved["photo_url"], "removePhoto": True}, saved["id"])
    assert journals(client)[0]["photo_url"] == "" and os.listdir(photo_dir) == []


def test_new_photo_wins_over_remove_photo(client, photo_dir):
    submit(client, "journal", {**DIARY, "photo_data": PNG_URL})
    item_id = journals(client)[0]["id"]
    submit(client, "journal", {**DIARY, "removePhoto": True, "photo_data": PNG_URL}, item_id)
    assert journals(client)[0]["photo_url"] and len(os.listdir(photo_dir)) == 1


def test_invalid_journal_is_rejected_with_the_db_message(client):
    r = submit(client, "journal", {**DIARY, "mood": ""})
    assert r.status_code == 400
    assert r.get_json() == {"error": "Please choose a mood"}


def test_delete_journal_from_its_page_goes_back_to_journal_tab(client, photo_dir):
    submit(client, "journal", {**DIARY, "photo_data": PNG_URL})
    r = delete(client, "journal", journals(client)[0]["id"], "page")
    assert r.get_json() == {"root": "journal", "ui": {}, "toast": ["deleted", {}]}
    assert journals(client) == [] and os.listdir(photo_dir) == []


@pytest.mark.parametrize("ui, day", [({"day": DAY, "from": "journal", "jr": {"day": "2026-11-10"}}, "2026-11-10"),
                                     ({"day": DAY, "from": "home", "jr": {"day": "2026-11-10"}}, DAY)])
def test_new_journal_draft_date_depends_on_where_it_was_opened(client, ui, day):
    r = client.post("/ui/draft", json={"kind": "journal", "id": None, "ui": ui})
    assert r.get_json()["date"] == day


def test_edit_journal_draft_loads_the_saved_entry(client, photo_dir):
    submit(client, "journal", {**DIARY, "photo_data": PNG_URL})
    saved = journals(client)[0]
    draft = client.post("/ui/draft", json={"kind": "journal", "id": saved["id"], "ui": UI}).get_json()
    assert draft == {"date": "2026-11-17", "mood": "calm", "title": "Quiet day", "body": "Read a book.",
                     "tags": ["Study"], "photo": "📚", "photoUrl": saved["photo_url"], "preview": "",
                     "removePhoto": False}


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
    ({"kind": "expense", "id": 1, "where": "form"}, "Invalid request"),
    ({"kind": "expense", "id": None, "where": "row"}, "Invalid id"),
])
def test_bad_delete_is_rejected(client, payload, error):
    r = client.post("/ui/delete", json=payload)
    assert r.status_code == 400 and r.get_json() == {"error": error}


def test_task_form_saves_remind(client):
    draft = {"title": "上課", "date": "2026-11-18", "start": "09:00", "end": "", "category": "Study",
             "note": "", "remind": True}
    assert submit(client, "task", draft).status_code == 200
    assert client.get("/api/data?day=2026-11-18").get_json()["tasks"][0]["remind"] is True


def test_new_task_draft_has_remind_off(client):
    draft = client.post("/ui/draft", json={"kind": "task", "ui": UI}).get_json()
    assert draft["remind"] is False
