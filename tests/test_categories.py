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


# ---------- 內建名字與篩選值 / built-in names and filter values ----------
def test_only_built_in_names_are_built_in():
    for name in cats.TASK + cats.EXPENSE_FIXED + cats.INCOME:
        assert cats.is_builtin(name)
    for name in ("hello", "date", "all", "food", "", None, 5, []):
        assert not cats.is_builtin(name)


def test_filter_choice_keeps_known_values_only():
    names = ["Food", "all"]
    assert cats.filter_choice("Food", names) == "Food"
    assert cats.filter_choice("all", names) == cats.ALL
    assert cats.filter_choice(cats.filter_value("all"), names) == cats.filter_value("all") != cats.ALL
    assert cats.filter_choice("Gone", names) == cats.filter_choice(None, names) == cats.ALL


def test_normalize_keeps_the_records_own_category():
    c = cats.ExpenseCategories([])
    saved = {"kind": "expense", "category": "Pets"}
    assert c.normalize({"kind": "expense", "category": "Pets", "saved": saved})["category"] == "Pets"
    assert c.normalize({"kind": "income", "category": "Pets", "saved": saved})["category"] == "Others"
    assert c.normalize({"kind": "expense", "category": "Gone", "saved": saved})["category"] == "Others"
    assert c.normalize({"kind": "expense", "category": "Gone"})["category"] == "Others"
    # 另一邊清單裡的 → 第一個 / on the other side's list → the first one
    assert c.normalize({"kind": "expense", "category": "Salary", "saved": saved})["category"] == "Food"
