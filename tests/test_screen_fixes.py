"""畫面修正的測試:自訂類別名稱、已刪除的類別、看別天的標題、長清單、起始文字。
Tests for the screen fixes: custom category names, deleted categories, headings for
another day, long lists and the start-up texts."""
import html as html_lib
import json
import re
from datetime import date, timedelta

import pytest

import categories as cats
import db
from i18n import LANGS, Translator
from test_views import DAY, UI, render

YESTERDAY = "2026-11-17"
# 所有文字的 key(使用者可能剛好取這種名字);類別名稱最多 20 字,內建的不能用
# Every text key (a user might pick one as a name); category names have at most 20
# characters and can't be a built-in name
# 表單一次只能顯示一個名字,所以只試函式和幾個常見的字
# A form shows one name at a time, so it's tried only with the function texts and a few common words
FORM_KEYS = {k for k, v in LANGS["zh"].items() if callable(v)} | {"date", "time", "note", "search", "all", "moods"}
KEYS = sorted(k for k in set(LANGS["zh"]) | set(LANGS["en"]) if len(k) <= 20 and not cats.is_builtin(k))


def add_rows(names, day=DAY, kind="expense"):
    """直接寫進資料庫(比一筆一筆呼叫 API 快)/ Write straight to the database (faster than one API call each)."""
    with db.connect() as conn:
        conn.executemany("INSERT INTO tasks (title, date, start_time, end_time, category, note, remind) "
                         "VALUES ('T', ?, '', '', ?, '', 0)", [(day, n) for n in names])
        conn.executemany("INSERT INTO expenses (title, amount, category, kind, date, note, time) "
                         "VALUES ('E', 5, ?, ?, ?, '', '')", [(n, kind, day) for n in names])


def add_expenses(count, day=DAY):
    """count 筆支出,金額都是 1,名稱 item0、item1… / count expenses of $1 called item0, item1, …"""
    with db.connect() as conn:
        conn.executemany("INSERT INTO expenses (title, amount, category, kind, date, note, time) "
                         "VALUES (?, 1, 'Food', 'expense', ?, '', '')", [(f"item{i}", day) for i in range(count)])


def add_journals(count):
    """count 篇標題是 "memo" 的日記 / count journals titled "memo"."""
    for _ in range(count):
        db.add_journal({"date": DAY, "mood": "happy", "title": "memo", "body": "x", "tags": [], "photo": ""})


def ex_ui(**ex):
    return {**UI, "ex": {"period": "day", "refDay": DAY, "cat": "all", **ex}}


# ---------- 類別名稱原樣顯示 / category names are shown as they are ----------
def test_there_are_function_texts_to_test_with():
    # "hello"、"invalid" 是函式,以前會讓畫面 500 / "hello" and "invalid" are functions; they used to cause a 500
    assert callable(LANGS["zh"]["hello"]) and {"hello", "invalid", "date", "time", "note", "search", "all"} <= set(KEYS)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_custom_category_names_are_never_translated(client, lang):
    for n, start in enumerate(range(0, len(KEYS), 4)):              # 首頁圖例最多 4 個 / Home's legend shows at most 4
        names = KEYS[start:start + 4]
        day = (date(2026, 1, 1) + timedelta(days=n)).isoformat()
        ui = {"day": day}
        r = client.put("/api/settings", json={"language": lang, "task_categories": names, "expense_categories": names})
        assert r.status_code == 200, r.get_json()
        add_rows(names, day)

        tasks, expense = render(client, "tasks", ui=ui)["html"], render(client, "expense", ui=ui)["html"]
        home, stats = render(client, "home", ui=ui)["html"], render(client, "stats", ui=ui)["html"]
        pick_task = render(client, "pick", {"kind": "taskCategory"}, ui, {"category": "Study"})["html"]
        pick_exp = render(client, "pick", {"kind": "expenseCategory"}, ui, {"kind": "expense"})["html"]
        manage = [render(client, s, ui=ui)["html"] for s in ("taskCategories", "categories")]
        for name in names:
            assert f'<span class="lbl">{name}</span>' in tasks and f'">{name}</span></button>' in tasks
            assert f'<span class="lbl">{name}</span>' in expense and f'<span class="t">{name}</span>' in expense
            assert f'<span class="n">{name}</span>' in home and f'<span class="n">{name}</span>' in stats
            for html in (pick_task, pick_exp):
                assert re.search(rf'data-arg="{name}"[^>]*><span class="cat-ico.*?</span>{name}</button>', html)
            assert all(f'<span style="flex:1">{name}</span>' in html for html in manage)
            if name in FORM_KEYS:
                for form, draft in (("taskForm", {"category": name}), ("expenseForm", {"kind": "expense", "category": name})):
                    assert f'{name}<span class="chev"' in render(client, form, draft=draft)["html"]

        # 類別刪掉後,舊紀錄還是顯示原本的名字 / once deleted, old records still show the name
        client.put("/api/settings", json={"task_categories": [], "expense_categories": []})
        tasks, expense = render(client, "tasks", ui=ui)["html"], render(client, "expense", ui=ui)["html"]
        for s in ("home", "stats"):
            assert '<span class="n">Others</span>' in render(client, s, ui=ui)["html"]
        for name in names:
            assert f'">{name}</span></button>' in tasks and f'<span class="t">{name}</span>' in expense
            if name in FORM_KEYS:
                kept = {"kind": "expense", "category": name, "saved": {"kind": "expense", "category": name}}
                for form, draft in (("taskForm", {"category": name}), ("expenseForm", kept)):
                    assert f'{name}<span class="chev"' in render(client, form, draft=draft)["html"]


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_a_category_called_all_is_not_the_all_filter(client, lang):
    client.put("/api/settings", json={"language": lang, "task_categories": ["all"], "expense_categories": ["all"]})
    add_rows(["all", "Others"])
    for screen, act, key in (("tasks", "clCat", "cl"), ("expense", "exCat", "ex")):
        chips = re.findall(rf'data-act="{act}" data-arg="([^"]*)" aria-pressed="(\w+)">.*?class="lbl">(.*?)<',
                           render(client, screen)["html"])
        everything, own = chips[0], chips[-1]
        assert everything == ("all", "true", "All")
        assert own[1:] == ("false", "all") and own[0] != "all"
        html = render(client, screen, ui={**UI, key: {"cat": own[0]}})["html"]
        assert html.count('class="trash"') == 1                     # 只有那一類 / only that category
        assert render(client, screen)["html"].count('class="trash"') == 2


def test_filter_on_a_deleted_category_goes_back_to_all(client):
    add_rows(["Gone", "Food"])
    for screen, key in (("tasks", "cl"), ("expense", "ex")):
        for junk in ("Gone", None, 5, ["x"], {"a": 1}):
            html = render(client, screen, ui={**UI, key: {"cat": junk}})["html"]
            assert html.count('class="trash"') == 2 and 'data-arg="all" aria-pressed="true"' in html


# ---------- 編輯類別已刪除的支出 / editing an expense whose category was deleted ----------
def deleted_category_expense(client, name="Pets"):
    client.put("/api/settings", json={"expense_categories": [name]})
    item = client.post("/api/expenses", json={"title": "cat food", "amount": 90, "category": name, "kind": "expense",
                                              "date": DAY, "time": "", "note": ""}).get_json()["id"]
    client.put("/api/settings", json={"expense_categories": []})
    return item, client.post("/ui/draft", json={"kind": "expense", "id": item, "ui": UI}).get_json()


def form_category(client, draft):
    html = render(client, "expenseForm", draft=draft)["html"]
    return re.search(r'data-arg="expenseCategory">.*?</(?:span|svg)>([^<]*)<span class="chev"', html, re.S).group(1)


def save(client, item, draft):
    r = client.post("/ui/submit", json={"kind": "expense", "id": item, "draft": draft, "ui": UI})
    assert r.status_code == 200, r.get_json()
    return next(e for e in db.list_expenses() if e["id"] == item)


def test_editing_the_title_keeps_a_deleted_category(client):
    item, draft = deleted_category_expense(client)
    assert draft["saved"] == {"kind": "expense", "category": "Pets"}
    assert form_category(client, draft) == "Pets"
    saved = save(client, item, {**draft, "title": "treats"})
    assert (saved["title"], saved["category"], saved["kind"]) == ("treats", "Pets", "expense")
    assert "saved" not in saved


def test_switching_kind_and_back_keeps_a_deleted_category(client):
    item, draft = deleted_category_expense(client)
    # app.js 只改 kind,類別留著 / app.js changes only kind and leaves the category
    income = {**draft, "kind": "income"}
    assert form_category(client, income) == "Others"
    back = {**income, "kind": "expense"}
    assert form_category(client, back) == "Pets"
    assert save(client, item, back)["category"] == "Pets"
    assert save(client, item, income)["category"] == "Others"


@pytest.mark.parametrize("saved", [None, 5, "x", [], ["kind"], {}, {"kind": []}, {"category": {"a": 1}},
                                   {"kind": "income", "category": "Pets"}, {"kind": "expense", "category": "Food"}])
def test_garbage_saved_is_ignored(client, saved):
    item, draft = deleted_category_expense(client)
    draft["saved"] = saved
    assert form_category(client, draft) == "Others"                # 不是 Food / not Food
    assert save(client, item, draft)["category"] == "Others"


def test_garbage_category_becomes_others(client):
    for bad in (None, "", "  ", 5, [], {"a": 1}):
        draft = {"kind": "expense", "category": bad, "saved": {"kind": "expense", "category": bad}}
        assert form_category(client, draft) == "Others"


# ---------- 看別天時不寫 Today / no "Today" while looking at another day ----------
@pytest.mark.parametrize("lang, trend, new", [("zh", "than the day before", "前一天沒有支出"),
                                              ("en", "than the day before", "nothing the day before")])
def test_another_day_is_not_called_today(client, lang, trend, new):
    client.put("/api/settings", json={"language": lang})
    add_expenses(2, "2026-11-16")
    add_expenses(3, YESTERDAY)
    ui = ex_ui(refDay=YESTERDAY)
    html = render(client, "expense", ui=ui)["html"]
    assert '<span class="hand">Day</span>' in html and "2026 / 11 / 17 (Tue)" in html
    assert re.findall(r'data-period="(\w+)" aria-pressed="true"', html) == []
    assert trend in html and "yesterday" not in html
    stats = render(client, "stats", ui=ui)["html"]
    assert '<div class="head">2026 / 11 / 17 (Tue) · Total Expense</div>' in stats
    assert "background:var(--soft-2)" not in stats
    # 前一天沒有支出 / nothing was spent the day before
    html = render(client, "expense", ui=ex_ui(refDay="2026-11-16"))["html"]
    assert new in html and "昨天" not in html and "yesterday" not in html


def test_today_still_says_today(client):
    add_expenses(1)
    html = render(client, "expense", ui=ex_ui())["html"]
    assert '<span class="hand">Today</span>' in html and "昨天沒有支出" in html
    assert re.findall(r'data-period="(\w+)" aria-pressed="true"', html) == ["day"]
    stats = render(client, "stats", ui=ex_ui())["html"]
    assert "Today · Total Expense" in stats and stats.count("background:var(--soft-2)") == 1


def test_other_weeks_compare_with_the_week_before(client):
    add_expenses(1, "2026-11-04")
    add_expenses(1, "2026-10-28")
    html = render(client, "expense", ui=ex_ui(period="week", refDay="2026-11-04"))["html"]
    assert "than the week before" in html
    assert re.findall(r'data-period="(\w+)" aria-pressed="true"', html) == ["week"]


# ---------- 長清單 / long lists ----------
def rows_in(html):
    return re.findall(r'data-act="editExpense" data-arg="(\d+)"', html)


@pytest.mark.parametrize("lang, text", [("zh", "顯示更多（還有 900 筆）"), ("en", "Show more (900 left)")])
def test_a_thousand_entries_draw_100_rows(client, lang, text):
    client.put("/api/settings", json={"language": lang})
    add_expenses(1000)
    html = render(client, "expense", ui=ex_ui(period="year"))["html"]
    assert len(rows_in(html)) == 100
    assert len(html) < 200_000                                     # 以前是 1.3 MB / it used to be 1.3 MB
    assert f'data-act="exMore" data-arg="200">{text}</button>' in html
    # 總額、甜甜圈和清單無關,包含全部 / the total and the donut cover everything, not just the rows
    assert 'title="$1,000"' in html and ">1,000</b>" in html
    assert 'data-act="newExpense"' in html and html.count('data-act="newExpense"') == 1


def test_show_more_reaches_every_entry(client):
    add_expenses(250)
    limit, seen = 100, []
    for expected in (100, 200, 250):
        html = render(client, "expense", ui=ex_ui(period="year", limit=limit))["html"]
        seen = rows_in(html)
        assert len(seen) == expected
        more = re.search(r'data-act="exMore" data-arg="(\d+)"', html)
        limit = int(more.group(1)) if more else None
    assert limit is None and len(set(seen)) == 250


def test_exactly_100_entries_need_no_button(client):
    add_expenses(100)
    html = render(client, "expense", ui=ex_ui())["html"]
    assert len(rows_in(html)) == 100 and "exMore" not in html


JUNK = ["200", "x", "", -1, 0, 1, 99.5, 200.0, True, False, None, [], {}, 10 ** 30, float("inf"), float("nan")]


def test_junk_limits_fall_back(client):
    add_expenses(130)
    add_journals(60)
    for junk in JUNK:
        assert len(rows_in(render(client, "expense", ui=ex_ui(limit=junk))["html"])) == 100, junk
        html = render(client, "searchResults", ui={**UI, "search": "memo", "searchLimit": junk})["html"]
        assert html.count('class="j-card"') == 50, junk


@pytest.mark.parametrize("lang, text", [("zh", "顯示更多（還有 70 篇）"), ("en", "Show more (70 left)")])
def test_journal_search_draws_50_at_a_time(client, lang, text):
    client.put("/api/settings", json={"language": lang})
    add_journals(120)
    ui = {**UI, "search": "memo"}
    html = render(client, "searchResults", ui=ui)["html"]
    assert html.count('class="j-card"') == 50 and f'data-act="searchMore" data-arg="100">{text}</button>' in html
    page = render(client, "search", ui=ui)["html"]                 # 按鈕在 #search-results 裡 / the button is inside #search-results
    assert "searchMore" in page.split('id="search-results"')[1]
    html = render(client, "searchResults", ui={**ui, "searchLimit": 150})["html"]
    assert html.count('class="j-card"') == 120 and "searchMore" not in html


def test_add_buttons_are_sticky(client):
    add_rows(["Study"])
    for screen, act in (("expense", "newExpense"), ("tasks", "newTask")):
        html = render(client, screen)["html"]
        assert re.search(rf'<button class="btn primary big add-sticky"[^>]*data-act="{act}"', html)
        assert html.count(f'data-act="{act}"') == 1                # 教學的目標只能有一個 / the tutorial needs exactly one


# ---------- 任務列 / task rows ----------
def test_task_label_has_the_full_name_as_title(client):
    add_rows(['Long "name" of 20 ch'])
    html = render(client, "tasks")["html"]
    assert 'class="pill" title="Long &quot;name&quot; of 20 ch"' in html


# ---------- 起始文字 / start-up texts ----------
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_shell_carries_the_client_texts(client, lang):
    client.put("/api/settings", json={"language": lang})
    page = client.get("/").get_data(as_text=True)
    strings = json.loads(html_lib.unescape(re.search(r'<main id="view" data-strings="([^"]*)"></main>', page).group(1)))
    assert strings == render(client, "home")["strings"]
    for key in ("conn_error", "conn_hint", "server_error", "server_error_hint", "offline_toast", "item_gone"):
        assert strings[key] == Translator(lang)(key) != key
    assert "python app.py" in strings["conn_hint"] and "Wi-Fi" in strings["conn_hint"]


def test_new_texts_are_translated():
    for key in ("conn_hint", "server_error", "server_error_hint", "offline_toast", "item_gone"):
        assert LANGS["zh"][key] != LANGS["en"][key]
