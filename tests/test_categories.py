"""Tests for the category rules (categories.py): no HTML, no database."""
import categories as cats


def test_unknown_task_category_counts_as_others():
    assert cats.task_key("Study") == "Study"
    assert cats.task_key("Others") == "Others"
    assert cats.task_key("Gaming") == "Others"
    assert cats.task_key("") == "Others"


def test_expense_list_is_builtins_then_custom_then_others():
    c = cats.ExpenseCategories(["Pets", "Gifts"])
    assert c.all == ["Food", "Transport", "Shopping", "Pets", "Gifts", "Others"]
    assert cats.ExpenseCategories(None).all == ["Food", "Transport", "Shopping", "Others"]


def test_unknown_or_removed_expense_category_groups_into_others():
    c = cats.ExpenseCategories(["Pets"])
    assert c.group("Food") == "Food"
    assert c.group("Pets") == "Pets"
    assert c.group("Gifts") == "Others"           # e.g. a custom category that was removed


def test_fixed_categories_are_builtins_and_others_only():
    c = cats.ExpenseCategories(["Pets"])
    assert all(c.is_fixed(k) for k in ("Food", "Transport", "Shopping", "Others"))
    assert not c.is_fixed("Pets")


def test_custom_index_picks_the_colour_slot():
    c = cats.ExpenseCategories(["Pets", "Gifts"])
    assert c.custom_index("Gifts") == 1
    assert c.custom_index("Food") is None


def test_income_and_expense_have_their_own_options():
    c = cats.ExpenseCategories(["Pets"])
    assert c.options("income") == ["Allowance", "Salary", "Others"]
    assert c.options("expense") == c.all
    assert c.options(None) == c.all


def test_normalize_swaps_category_when_kind_changes():
    c = cats.ExpenseCategories(["Pets"])
    assert c.normalize({"kind": "income", "category": "Food"})["category"] == "Allowance"
    assert c.normalize({"kind": "expense", "category": "Salary"})["category"] == "Food"
    assert c.normalize({"kind": "expense", "category": "Pets"})["category"] == "Pets"
    assert c.normalize({"kind": "income", "category": "Others"})["category"] == "Others"


def test_custom_category_cannot_reuse_a_builtin_name(client):
    for name in ("food", "Others"):
        r = client.put("/api/settings", json={"expense_categories": [name]})
        assert r.status_code == 400 and r.get_json()["error"] == "That category already exists"


# ---------- custom task categories ----------
def test_task_categories_setting(client):
    r = client.put("/api/settings", json={"task_categories": ["Work"]})
    assert r.status_code == 200 and r.get_json()["task_categories"] == ["Work"]
    r = client.put("/api/settings", json={"task_categories": ["study"]})
    assert r.status_code == 400 and r.get_json()["error"] == "That category already exists"


def test_task_key_knows_custom():
    assert cats.task_key("Work", ["Work"]) == "Work"
    assert cats.task_key("Work") == "Others"
    assert cats.task_options(["Work"]) == ["Study", "Life", "Health", "Work", "Others"]
