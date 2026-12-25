"""Tests for the Python-rendered screens (views.py, /ui/render, /ui/draft)."""
import re

import pytest

import views
from i18n import Translator
from test_api import post_task

DAY = "2026-11-18"          # a Wednesday
UI = {"day": DAY}


def render(client, screen, params=None, ui=None, draft=None):
    r = client.post("/ui/render", json={"screen": screen, "params": params or {},
                                        "ui": ui or UI, "draft": draft})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def seed(client):
    """Some realistic data for the screens to show."""
    ids = {}
    # DAY 已經過去了,post_task 先排今天再改成 DAY / DAY is in the past, so post_task adds it for today, then edits it
    ids["task"] = post_task(client, {"title": "上課：資料結構", "date": DAY, "start": "09:00",
                                     "end": "", "category": "Study", "note": ""})["id"]
    post_task(client, {"title": "運動 30 分鐘", "date": DAY, "start": "18:00", "end": "",
                       "category": "Health", "note": ""})
    client.post(f"/api/tasks/{ids['task']}/toggle", json={})
    ids["expense"] = client.post("/api/expenses", json={"title": "Lunch", "amount": 120, "category": "Food",
                                                        "kind": "expense", "date": DAY, "time": "12:30",
                                                        "note": "NTU Cafeteria"}).get_json()["id"]
    client.post("/api/expenses", json={"title": "MRT", "amount": 80, "category": "Transport", "kind": "expense",
                                       "date": DAY, "time": "09:15", "note": ""})
    client.post("/api/expenses", json={"title": "Pocket money", "amount": 500, "category": "Allowance",
                                       "kind": "income", "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "Coffee", "amount": 50, "category": "Food", "kind": "expense",
                                       "date": "2026-11-17", "time": "", "note": ""})
    ids["journal"] = client.post("/api/journals", json={"date": DAY, "mood": "happy", "title": "今天的小確幸",
                                                        "body": "完成了作業", "tags": ["Study", "Coffee"]}).get_json()["id"]
    return ids


def text_of(html):
    return re.sub(r"<[^>]+>", " ", html)


# ---------- every screen renders, in both languages ----------
# Every registered screen is tested automatically; list params only for screens that need them.
PARAMS = {
    "calendar": [{"kind": "journal"}, {"kind": "expense"}],
    "catEdit": [{"kind": "task"}, {"kind": "expense", "from": "pick"}, {"kind": "task", "edit": "Work"}],
    "error": [{"message": "Amount must be greater than 0"}],
    "pick": [{"kind": "taskCategory"}, {"kind": "expenseCategory"}],
    "modal": [{"kind": "deleteTask"}],
    "moodPick": [{"kind": "home"}, {"kind": "journal"}],
    "tutorial": [{"step": 0}],
}
FRAGMENTS = {"searchResults"}      # returns "" until there is a query (covered by the search tests)
SCREEN_PARAMS = [(name, params) for name in views.SCREENS if name not in FRAGMENTS
                 for params in PARAMS.get(name, [{}])]


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("screen, params", SCREEN_PARAMS)
def test_every_screen_renders(client, lang, screen, params):
    seed(client)
    client.put("/api/settings", json={"language": lang})
    r = render(client, screen, params)
    assert r["html"].strip().startswith("<")
    assert r["lang"] == lang
    assert "None" not in text_of(r["html"])


@pytest.mark.parametrize("screen, kind", [("taskForm", "task"), ("expenseForm", "expense"),
                                          ("journalForm", "journal"), ("profile", "profile")])
def test_form_screens_render_with_their_draft(client, screen, kind):
    draft = client.post("/ui/draft", json={"kind": kind, "ui": UI}).get_json()
    r = render(client, screen, draft=draft)
    assert r["form"] is True
    assert "data-bind=" in r["html"]


def test_unknown_screen_is_rejected(client):
    r = client.post("/ui/render", json={"screen": "nope", "ui": UI})
    assert r.status_code == 400 and r.get_json()["error"] == "Unknown screen"


def test_shell_page(client):
    html = client.get("/").get_data(as_text=True)
    assert '<main id="view" data-strings="' in html and "/static/app.js" in html
    assert "Check List" in html and "Set" in html


# ---------- what the screens show ----------
def test_home_shows_today(client):
    seed(client)
    client.post("/api/mood", json={"date": DAY, "mood": "calm"})
    html = render(client, "home")["html"]
    assert "2026 / 11 / 18" in html and "Wed" in html
    assert 'data-arg="calm" aria-pressed="true"' in html
    assert "上課：資料結構" in html and "運動 30 分鐘" in html
    assert "$200" in html                      # today's expenses: 120 + 80 (income not counted)
    assert 'data-act="openJournal"' in html     # today's journal opens from the photo


def test_home_expense_period_switch(client):
    seed(client)
    html = render(client, "home", ui={**UI, "homePeriod": "week"})["html"]
    assert "$250" in html and "Week Total" in html


def test_checklist_progress_and_filter(client):
    seed(client)
    html = render(client, "tasks", ui={**UI, "cl": {"date": DAY, "cat": "all"}})["html"]
    assert re.search(r'class="num">1<span>/</span>2<', html)
    assert "上課：資料結構" in html and "運動 30 分鐘" in html
    html = render(client, "tasks", ui={**UI, "cl": {"date": DAY, "cat": "Health"}})["html"]
    assert "運動 30 分鐘" in html and "上課：資料結構" not in html


def test_checklist_empty_day(client):
    html = render(client, "tasks", ui={**UI, "cl": {"date": "2026-11-20"}})["html"]
    assert "今天留一點空白" in html and "新增第一個任務" in html


def test_pandas_are_tappable(client):
    """每隻熊貓都有 class="panda",app.js 才能讓牠彈跳 / every panda has class="panda" so app.js can bounce it."""
    tasks = render(client, "tasks", ui={**UI, "cl": {"date": "2026-11-20"}})["html"]
    assert tasks.count('<img class="panda" src="/static/img/panda-') == 2  # 空白狀態 + 進度卡 / empty state + progress card
    assert '<img class="panda"' in render(client, "tutorialDone")["html"]


def test_expense_screen_totals_trend_and_list(client):
    seed(client)
    html = render(client, "expense", ui={**UI, "ex": {"period": "day", "refDay": DAY, "cat": "all"}})["html"]
    assert re.search(r'class="amt"[^>]*>\$200</div>', html)
    assert "300%" in html and "than yesterday" in html        # 200 vs 50 yesterday
    assert "收入 $500 · 結餘 $300" in html
    assert html.index("Lunch") < html.index("MRT")           # newest time first
    html = render(client, "expense", ui={**UI, "ex": {"period": "day", "refDay": DAY, "cat": "Transport"}})["html"]
    assert "MRT" in html and "Lunch" not in html


def test_expense_screen_for_another_day(client):
    seed(client)
    html = render(client, "expense", ui={**UI, "ex": {"period": "day", "refDay": "2026-11-17"}})["html"]
    assert re.search(r'class="amt"[^>]*>\$50</div>', html) and "2026 / 11 / 17" in html


def test_stats_year(client):
    seed(client)
    html = render(client, "stats", ui={**UI, "ex": {"period": "year", "refDay": DAY}})["html"]
    assert "Year · Total Expense" in html and ">250<" in html


def test_calendar_marks_days(client):
    seed(client)
    html = render(client, "calendar", {"kind": "expense"},
                  ui={**UI, "cal": {"month": "2026-11", "sel": DAY}})["html"]
    assert "November 2026" in html
    assert re.search(r'data-arg="2026-11-18">18<span class="dot">', html)
    assert re.search(r'data-arg="2026-11-17">17<span class="dot">', html)
    assert not re.search(r'data-arg="2026-11-19">19<span class="dot">', html)
    assert "18 日有 3 筆紀錄" in html
    # November 2026 starts on a Sunday: no blank cells before the 1st
    assert '<div class="dow">Sat</div><button class="cal-day' in html


def test_journal_week_strip_and_cards(client):
    seed(client)
    html = render(client, "journal", ui={**UI, "jr": {"day": DAY}})["html"]
    assert "NOVEMBER 2026" in html
    assert 'data-arg="2026-11-15"' in html and 'data-arg="2026-11-21"' in html   # Sun..Sat
    assert "今天的小確幸" in html and "開心" in html and "Study &nbsp;·&nbsp; Coffee" in html
    html = render(client, "journal", ui={**UI, "jr": {"day": "2026-11-19"}})["html"]
    assert "A fresh little page" in html


def test_journal_detail_and_missing(client):
    ids = seed(client)
    html = render(client, "journalDetail", {"id": ids["journal"]})["html"]
    assert "今天的小確幸" in html and "完成了作業" in html
    html = render(client, "journalDetail", {"id": 9999})["html"]
    assert "這天還沒有日記" in html


def test_search(client):
    seed(client)
    assert "今天的小確幸" in render(client, "searchResults", ui={**UI, "search": "coffee"})["html"]
    assert "今天的小確幸" in render(client, "searchResults", ui={**UI, "search": "開心"})["html"]
    assert "沒有符合的日記" in render(client, "searchResults", ui={**UI, "search": "zzz"})["html"]
    assert render(client, "searchResults", ui={**UI, "search": "  "})["html"] == ""


def test_settings_reflect_profile_theme_language(client):
    client.put("/api/settings", json={"name": "阿明", "avatar": "photo", "theme": "dark", "language": "en"})
    r = render(client, "settings")
    assert "阿明" in r["html"] and "sample-photo.png" in r["html"]
    assert r["theme"] == "dark" and r["lang"] == "en"
    assert "Replay tutorial" in r["html"]


def test_notifications_status(client):
    client.put("/api/settings", json={"notifications": True, "notify_time": "21:15"})
    assert "已開啟 · 每天 21:15" in render(client, "notif")["html"]
    client.put("/api/settings", json={"notifications": False})
    assert "已關閉" in render(client, "notif")["html"]


# ---------- user text is always escaped ----------
def test_user_text_is_escaped(client):
    evil = '<img src=x onerror="alert(1)">'
    post_task(client, {"title": evil, "date": DAY, "category": evil, "start": "", "end": "", "note": ""})
    client.post("/api/expenses", json={"title": evil, "amount": 1, "category": "Food", "kind": "expense",
                                       "date": DAY, "time": "", "note": evil})
    client.post("/api/journals", json={"date": DAY, "mood": "sad", "title": evil, "body": evil, "tags": ["<b>x</b>"]})
    client.put("/api/settings", json={"name": "<script>x</script>"})
    for screen in ("home", "tasks", "expense", "journal", "settings"):
        html = render(client, screen, ui={**UI, "search": evil})["html"]
        assert "<img src=x" not in html and "<script>" not in html and "<b>x</b>" not in html
    assert "<img src=x" not in render(client, "searchResults", ui={**UI, "search": "img"})["html"]
    assert "<img src=x" not in render(client, "error", {"message": evil})["html"]


# ---------- drafts ----------
def test_new_drafts_use_current_screen_state(client):
    # Check List 看的是未來的一天(過去的日子會改成今天,見 test_forms)
    # Check List shows a future day (a past day becomes today, see test_forms)
    ui = {**UI, "now": "14:05", "cl": {"date": "2099-11-20"}, "ex": {"refDay": DAY}}
    task = client.post("/ui/draft", json={"kind": "task", "ui": ui}).get_json()
    assert task["date"] == "2099-11-20" and task["category"] == "Study"
    exp = client.post("/ui/draft", json={"kind": "expense", "ui": ui}).get_json()
    assert exp["date"] == DAY and exp["time"] == "14:05" and exp["kind"] == "expense"
    exp = client.post("/ui/draft", json={"kind": "expense", "ui": {**ui, "ex": {"refDay": "2026-11-01"}}}).get_json()
    assert exp["time"] == ""          # not today: no automatic time


def test_edit_drafts_load_saved_values(client):
    ids = seed(client)
    task = client.post("/ui/draft", json={"kind": "task", "id": ids["task"], "ui": UI}).get_json()
    assert task["title"] == "上課：資料結構" and task["start"] == "09:00"
    exp = client.post("/ui/draft", json={"kind": "expense", "id": ids["expense"], "ui": UI}).get_json()
    assert exp["amount"] == 120 and exp["time"] == "12:30"
    j = client.post("/ui/draft", json={"kind": "journal", "id": ids["journal"], "ui": UI}).get_json()
    assert j["tags"] == ["Study", "Coffee"] and j["mood"] == "happy"
    r = client.post("/ui/draft", json={"kind": "task", "id": 9999, "ui": UI})
    assert r.status_code == 404


def test_switching_to_income_fixes_category(client):
    draft = {"kind": "income", "category": "Food", "title": "", "amount": "", "date": DAY, "time": "", "note": ""}
    html = render(client, "expenseForm", draft=draft)["html"]
    assert re.search(r'data-arg="expenseCategory">.*?Allowance<', html)
    assert "收入名稱 *" in html


def test_picker_options_follow_kind(client):
    html = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "income", "category": "Salary"})["html"]
    assert 'data-arg="Salary" aria-pressed="true"' in html and 'data-arg="Food"' not in html


# ---------- modal & tutorial ----------
@pytest.mark.parametrize("kind, text", [("deleteTask", "刪除這個任務？"), ("deleteExpense", "刪除這筆支出？"),
                                        ("deleteJournal", "刪除這篇日記？"), ("deleteAll", "刪除所有資料？"),
                                        ("leave", "離開編輯畫面？")])
def test_modals(client, kind, text):
    assert text in render(client, "modal", {"kind": kind})["html"]


def test_welcome_flag(client):
    assert render(client, "home")["tutorial_done"] is False
    client.put("/api/settings", json={"tutorial_done": True})
    assert render(client, "home")["tutorial_done"] is True


@pytest.mark.parametrize("message, zh", [
    ("Task name is required", "任務名稱不能空白。"),
    ("Amount must be greater than 0", "金額必須大於 0。"),
    ("Title is too long (max 60 characters)", "標題太長了（最多 60 字）。"),
    ("Something unexpected", "Something unexpected"),
])
def test_error_messages_are_translated(client, message, zh):
    assert zh in render(client, "error", {"message": message})["html"]
    client.put("/api/settings", json={"language": "en"})
    assert message in render(client, "error", {"message": message})["html"]


# ---------- first launch: pick your own name ----------
def test_new_user_must_pick_a_name(client):
    r = render(client, "home")
    assert r["needs_name"] is True
    draft = client.post("/ui/draft", json={"kind": "profile", "ui": UI}).get_json()
    assert draft == {"name": "", "avatar": "panda", "preview": ""}
    html = render(client, "nameSetup", draft=draft)["html"]
    assert "嗨！該怎麼稱呼你？" in html and 'data-bind="name"' in html
    assert 'data-act="setupAvatar" data-arg="panda" aria-pressed="true"' in html
    assert 'data-act="saveName"' in html


def test_after_picking_a_name(client):
    client.put("/api/settings", json={"name": "阿明", "avatar": "photo"})
    r = render(client, "welcome")
    assert r["needs_name"] is False
    assert "嗨，阿明！" in r["html"]
    assert "阿明" in render(client, "settings")["html"]
    client.put("/api/settings", json={"language": "en"})
    assert "Hi, 阿明!" in render(client, "welcome")["html"]


def test_empty_name_error_is_translated(client):
    assert "暱稱不能空白。" in render(client, "error", {"message": "Nickname is required"})["html"]


def test_reset_asks_for_name_again(client):
    client.put("/api/settings", json={"name": "阿明"})
    client.post("/api/reset", json={"confirm": True})
    assert render(client, "home")["needs_name"] is True


# ---------- v2: features from the teammate version ----------
def test_checklist_done_section_counts_and_trash(client):
    seed(client)       # 2 tasks today, the first one done
    html = render(client, "tasks", ui={**UI, "cl": {"date": DAY}})["html"]
    assert "已完成（1）" in html
    assert html.count('data-act="deleteTaskRow"') == 2
    assert re.search(r'data-arg="all"[^>]*><i class="count">1</i>', html)       # 1 left to do
    assert "再完成 1 件小事" in html
    collapsed = render(client, "tasks", ui={**UI, "cl": {"date": DAY, "showDone": False}})["html"]
    assert "已完成（1）" in collapsed and collapsed.count('data-act="deleteTaskRow"') == 1


def test_checklist_all_done_banner(client):
    tid = post_task(client, {"title": "x", "date": DAY, "category": "Life",
                             "start": "", "end": "", "note": ""})["id"]
    client.post(f"/api/tasks/{tid}/toggle", json={})
    html = render(client, "tasks", ui={**UI, "cl": {"date": DAY}})["html"]
    assert "這天的任務都完成了，好棒" in html and "全部完成了" in html


def test_task_form_has_start_and_end(client):
    draft = client.post("/ui/draft", json={"kind": "task", "ui": UI}).get_json()
    html = render(client, "taskForm", draft={**draft, "start": "09:00", "end": "10:30"})["html"]
    assert 'data-bind="start" value="09:00"' in html and 'data-bind="end" value="10:30"' in html


def test_expense_budget_card(client):
    seed(client)                                   # 200 spent today, 50 yesterday -> 250 this month
    html = render(client, "expense")["html"]
    assert "設定每月預算" in html
    client.put("/api/settings", json={"monthly_budget": 1000})
    html = render(client, "expense")["html"]
    assert "本月已花 $250 / $1,000" in html and "還能花 $750" in html
    client.put("/api/settings", json={"monthly_budget": 100})
    html = render(client, "expense")["html"]
    assert "超出預算 $150" in html and "budget-card over" in html
    assert 'value="100"' in render(client, "budget")["html"]


def test_trend_new_when_nothing_before(client):
    client.post("/api/expenses", json={"title": "x", "amount": 10, "category": "Food", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    assert "新紀錄" in html and "昨天沒有支出" in html


def test_custom_categories_everywhere(client):
    client.put("/api/settings", json={"expense_categories": ["Coffee"]})
    client.post("/api/expenses", json={"title": "latte", "amount": 90, "category": "Coffee", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "gift", "amount": 10, "category": "Gifts", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    assert 'data-act="exCat" data-arg="Coffee"' in html and 'data-act="go" data-arg="categories"' in html
    stats = render(client, "stats")["html"]
    assert '<span class="n">Coffee</span><b style="font-size:15px">90</b>' in stats   # own row in Statistics
    assert '<span class="n">Others</span><b style="font-size:15px">10</b>' in stats   # unknown category -> Others
    only = render(client, "expense", ui={**UI, "ex": {"cat": "Coffee"}})["html"]
    assert "latte" in only and "gift" not in only
    picker = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "expense", "category": "Coffee"})["html"]
    assert 'data-arg="Coffee" aria-pressed="true"' in picker
    form = render(client, "expenseForm", draft={"kind": "expense", "category": "Coffee", "title": "", "amount": "",
                                                "date": DAY, "time": "", "note": ""})["html"]
    assert "Coffee" in form and "Food" not in form.split('data-arg="expenseCategory"')[1][:300]
    cats = render(client, "categories")["html"]
    assert 'data-act="removeCategory" data-arg="Coffee"' in cats


def test_settings_groups_and_values(client):
    client.put("/api/settings", json={"name": "阿明", "monthly_budget": 5000, "font_size": "large",
                                      "notifications": False, "expense_categories": ["Coffee"]})
    html = render(client, "settings")["html"]
    for text in ("偏好設定", "記帳", "資料", "其他", "$5,000", "1 個自訂", "繁體中文", "關閉", ">大<"):
        assert text in html, text
    assert 'role="switch" aria-checked="false" data-act="toggleTheme"' in html
    client.put("/api/settings", json={"theme": "dark"})
    assert 'aria-checked="true" data-act="toggleTheme"' in render(client, "settings")["html"]
    assert render(client, "settings")["font"] == "large"


def test_data_screen_counts(client):
    seed(client)
    assert "2 個任務 · 4 筆收支 · 1 篇日記" in render(client, "data")["html"]


def test_home_change_photo_and_todo_badge(client):
    ids = seed(client)
    html = render(client, "home")["html"]
    assert f'data-act="changePhoto" data-arg="{ids["journal"]}"' in html
    assert "To do 1" in html


def test_toast_strings_sent_to_app(client):
    s = render(client, "home")["strings"]
    assert s["task_added"] == "已新增任務" and "{amount}" in s["expense_added"]


def test_tutorial_done_screen(client):
    html = render(client, "tutorialDone")["html"]
    assert "準備好了！" in html and html.count("<button") == 1 and 'data-act="finishTutorialDone"' in html


def test_avatar_choices_include_upload(client):
    draft = client.post("/ui/draft", json={"kind": "profile", "ui": UI}).get_json()
    for screen in ("nameSetup", "avatars"):
        html = render(client, screen, draft=draft)["html"]
        assert 'data-change="avatarFile"' in html and "上傳自己的照片" in html
    # a freshly picked photo shows as a preview before saving
    html = render(client, "profile", draft={**draft, "avatar": "custom", "preview": "blob:http://x/1"})["html"]
    assert 'src="blob:http://x/1"' in html


def test_uploaded_avatar_is_shown(client):
    from tests.test_api import PNG_URL
    s = client.put("/api/settings", json={"name": "阿明", "avatar_data": PNG_URL}).get_json()
    url = f"/photos/{s['avatar_photo']}"
    assert url in render(client, "settings")["html"]
    draft = client.post("/ui/draft", json={"kind": "profile", "ui": UI}).get_json()
    html = render(client, "avatars", draft=draft)["html"]
    assert f'<label class="upload-tile" aria-pressed="true"><img src="{url}"' in html


# ---------- big numbers stay readable ----------
def test_number_helpers():
    import views as v
    assert v.short(320) == "320" and v.short(9999) == "9,999"
    assert v.short(25000) == "2.5萬" and v.short(25000, "en") == "25K"
    assert v.short(128080554.43) == "1.28億" and v.short(128080554.43, "en") == "128M"
    assert v.short(999999) == "99.9萬" and v.short(999999, "en") == "999K"
    assert v.short(999999999, "en") == "999M" and v.short(-39191666) == "-3919萬"
    assert v.short(1000000) == "100萬" and v.short(1000000, "en") == "1M"
    assert v.dollars(-39191666.43) == "-$39,191,666.43"
    assert v.smart(4500000) == "4,500,000" and v.smart(123456789) == "1.23億"
    assert v.fit("$320", 42, 132) == 42 and v.fit("$123,456,789", 20, 104) < 20


def test_short_never_rounds_up_past_the_real_value():
    """簡短寫法只捨去:顯示的數字乘回單位,永遠不會比實際金額大
    The short form only cuts digits: the shown number times its unit is never more than the real amount."""
    import views as v
    units = {"萬": 1e4, "億": 1e8, "K": 1e3, "M": 1e6, "B": 1e9}
    for n in [10000, 19999, 99999, 999999, 1999999, 9999999, 99999999, 999999999, 1234567891, 23000, 115000000]:
        for lang in ("zh", "en"):
            text = v.short(n, lang)
            shown = float(text[:-1].replace(",", "")) * units[text[-1]]
            assert shown <= n, (n, lang, text)
            # 也不能少太多:前 3 位數字是對的 / and not much less either: the first 3 digits are right
            assert shown > n * 0.98, (n, lang, text)


def test_big_amounts_are_shortened_where_space_is_tight(client):
    for title, amount, cat in [("Laptop", 123456789, "Shopping"), ("Taxi", 4500000, "Transport")]:
        client.post("/api/expenses", json={"title": title, "amount": amount, "category": cat, "kind": "expense",
                                           "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "Pay", "amount": 88888888, "category": "Salary", "kind": "income",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    # 簡短寫法只捨去不進位:127,956,789 → 1.27億 / the short form cuts, never rounds up: 127,956,789 → 1.27億
    # 總支出卡片的左欄夠寬(圖例拿掉了),九位數還是完整顯示 / the total card's left column is wide enough now
    # (no legend), so nine digits still show in full
    assert re.search(r'class="amt" title="\$127,956,789"[^>]*>\$127,956,789</div>', html)
    assert "1.27億</b><small" in html                                               # donut center
    assert "Shopping</span><b" in render(client, "stats")["html"]                        # Statistics list
    assert "收入 $8888萬 · 結餘 -$3906萬" in html                                     # negative balance reads -$
    assert ">+&nbsp;88,888,888</span>" in html and ">$&nbsp;123,456,789</span>" in html  # list keeps full numbers
    home = render(client, "home")["html"]
    assert ">$1.27億</b>" in home
    client.put("/api/settings", json={"language": "en"})
    assert "$127M" in render(client, "home")["html"]                                # English short form


# ---------- journal moods / inline errors / adding a category from the picker ----------
def test_journal_form_moods_are_faces_only(client):
    draft = client.post("/ui/draft", json={"kind": "journal", "ui": UI}).get_json()
    html = render(client, "journalForm", draft=draft)["html"]
    moods = re.search(r'<div class="mood-pick">(.*?)</div>', html).group(1)
    assert moods.count('class="mood-btn') == 5 and "😊" in moods             # 4 faces + "more"
    assert re.sub(r"\s", "", text_of(moods)) == "😊😌😴😢＋"    # no words, only the faces
    assert 'aria-label="開心"' in moods                     # the word stays for screen readers


def test_error_is_a_small_inline_line(client):
    html = render(client, "error", {"message": "Amount must be greater than 0"})["html"]
    assert html.startswith('<p class="form-error"') and "無效：金額必須大於 0。" in html
    client.put("/api/settings", json={"language": "en"})
    assert "Invalid: Amount must be greater than 0" in render(client, "error", {"message": "Amount must be greater than 0"})["html"]


def test_expense_picker_can_add_a_category(client):
    html = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "expense", "category": "Others"})["html"]
    assert 'data-act="newCat" data-arg="pick"' in html
    income = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "income", "category": "Salary"})["html"]
    assert "newCat" not in income                   # income has a fixed list


# ---------- task reminders ----------
def task_draft(**kw):
    d = {"title": "上課", "date": DAY, "start": "", "end": "", "category": "Study", "note": "", "remind": False}
    d.update(kw)
    return d


def test_task_form_remind_switch_needs_start(client):
    assert "tRemind" not in render(client, "taskForm", draft=task_draft())["html"]
    html = render(client, "taskForm", draft=task_draft(start="09:00", remind=True))["html"]
    assert 'data-act="tRemind"' in html and 'aria-checked="true"' in html
    assert "提醒我 🔔" in html and "開始前 30 分鐘通知你" in html


def test_notif_screen_mentions_nudge(client):
    assert "如果還有沒做完的任務就提醒你" in render(client, "notif")["html"]


def test_expense_chips_have_add_instead_of_others(client):
    client.put("/api/settings", json={"expense_categories": ["Coffee"]})
    html = render(client, "expense")["html"]
    chips = re.findall(r'data-act="(exCat|go)" data-arg="([^"]+)"', html)
    assert ("exCat", "Others") not in chips
    keys = [arg for act, arg in chips if act == "exCat" or arg == "categories"]
    assert keys == ["all", "Food", "Transport", "Shopping", "Coffee", "categories"]


def test_checklist_chips_have_add_instead_of_others(client):
    client.put("/api/settings", json={"task_categories": ["Work"]})
    post_task(client, {"title": "報告", "date": DAY, "start": "", "end": "", "category": "Work", "note": ""})
    html = render(client, "tasks", ui={"day": DAY, "cl": {"date": DAY, "cat": "Work"}})["html"]
    chips = re.findall(r'data-act="(clCat|openCats)" data-arg="([^"]+)"', html)
    assert [arg for _, arg in chips] == ["all", "Study", "Life", "Health", "Work", "task"]
    assert "報告" in html                                  # the Work filter shows the Work task


def test_task_picker_offers_custom_and_add(client):
    client.put("/api/settings", json={"task_categories": ["Work"]})
    html = render(client, "pick", {"kind": "taskCategory"}, draft={"category": "Study"})["html"]
    assert 'data-arg="Work"' in html and 'data-act="newCat"' in html


def test_task_categories_screen(client):
    client.put("/api/settings", json={"task_categories": ["Work"]})
    html = render(client, "taskCategories")["html"]
    assert "Work" in html and "任務類別" in html and 'data-act="removeCategory"' in html


def test_custom_task_category_end_to_end(client):
    # 1. 在設定加一個自己的類別
    # 1. add your own category in settings
    assert client.put("/api/settings", json={"task_categories": ["Work"]}).status_code == 200
    assert "Work" in render(client, "taskCategories")["html"]
    # 2. 任務表單的類別清單裡有它 / 2. the task form's category picker offers it
    pick = render(client, "pick", {"kind": "taskCategory"}, draft={"category": "Study"})["html"]
    assert 'data-act="pickValue" data-arg="Work"' in pick
    # 3. 選了它的表單會顯示它,也能存檔 / 3. a form with it picked shows it and saves it
    draft = client.post("/ui/draft", json={"kind": "task", "ui": UI}).get_json()
    draft.update(title="週報", category="Work")
    assert ">Work<" in render(client, "taskForm", draft=draft)["html"]
    r = client.post("/ui/submit", json={"kind": "task", "id": None, "draft": draft, "ui": UI})
    assert r.status_code == 200, r.get_json()
    [saved] = client.get("/api/data").get_json()["tasks"]
    assert saved["category"] == "Work"
    # 4. Check List 有它的篩選按鈕,數字是 1,篩選後看得到任務
    # 4. Check List has its filter chip with a count of 1, and the filter shows the task
    html = render(client, "tasks", ui={**UI, "cl": {"date": saved["date"], "cat": "Work"}})["html"]
    assert re.search(r'data-act="clCat" data-arg="Work" aria-pressed="true"><i class="count">1</i>', html)
    assert "週報" in html


def test_task_row_subtitle_is_only_the_time(client):
    # 類別只在右邊的標籤顯示一次 / the category shows once, on the pill
    post_task(client, {"title": "上課", "date": DAY, "start": "09:00", "end": "10:00", "category": "Study", "note": ""})
    post_task(client, {"title": "散步", "date": DAY, "start": "", "end": "", "category": "Health", "note": ""})
    html = render(client, "tasks", ui={**UI, "cl": {"date": DAY}})["html"]
    assert '<span class="s">09:00–10:00</span>' in html
    assert html.count('class="s"') == 1                     # no time, no subtitle
    rows = re.findall(r'<span class="row-text">(.*?)</span></span>', html)
    assert rows and not any("Study" in r or "Health" in r for r in rows)   # not under the title...
    assert '">Study</span></button>' in html and '">Health</span></button>' in html   # ...only on the pill


def test_task_form_date_min_only_for_new_tasks(client):
    import db
    draft = client.post("/ui/draft", json={"kind": "task", "ui": UI}).get_json()
    new = render(client, "taskForm", draft=draft)["html"]
    assert f'data-bind="date" min="{db.today()}"' in new
    tid = post_task(client, {"title": "舊的", "date": DAY, "start": "", "end": "", "category": "Study", "note": ""})["id"]
    draft = client.post("/ui/draft", json={"kind": "task", "id": tid, "ui": UI}).get_json()
    edit = render(client, "taskForm", {"id": tid}, draft=draft)["html"]
    assert "min=" not in edit and f'value="{DAY}"' in edit


# ---------- 測試者回報的修正 / fixes from the tester's report ----------
def test_checklist_add_chip_is_pinned_once_custom_categories_exist(client):
    post_task(client, {"title": "報告", "date": DAY, "start": "", "end": "", "category": "Study", "note": ""})
    # 沒有自訂類別:五格,「＋ 新增」是最後一格 / no custom ones: five columns, "+ Add" is the last
    html = render(client, "tasks", ui={"day": DAY, "cl": {"date": DAY}})["html"]
    assert re.search(r'<div class="chips5">.*data-act="openCats" data-arg="task".*?</div>', html, re.S)
    # 有自訂類別:類別在可捲動的那一格,「＋ 新增」固定在外面(和 Expense 一樣)
    # With custom ones: the chips scroll, "+ Add" is pinned outside the scroller (same as Expense)
    client.put("/api/settings", json={"task_categories": ["Work", "Reading", "Gym"]})
    html = render(client, "tasks", ui={"day": DAY, "cl": {"date": DAY}})["html"]
    row = re.search(r'<div class="chips-row"><div class="chips-scroll">(.*?)</div>(.*?)</div>', html, re.S)
    assert row and 'data-act="openCats"' not in row.group(1) and 'data-arg="Gym"' in row.group(1)
    assert 'class="chip5 add" data-act="openCats" data-arg="task"' in row.group(2)


def test_home_expense_card_shows_the_full_total_when_it_fits(client):
    client.post("/api/expenses", json={"title": "Big", "amount": 999999, "category": "Food", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "home")["html"]
    total = re.search(r'<div class="mini-total">(.*?)</div>', html, re.S).group(1)
    assert ">$999,999</b>" in total                          # the big total in full, not "$100萬"
    # 甜甜圈中間不用小於 10px 的字:改用簡短寫法(只捨去,不會變成 100萬)
    # The donut centre never uses tiny text: it shortens instead (cut down, never "100萬")
    assert re.search(r'font:700 (\d+)px var\(--font\)">99\.9萬</b>', total)
    assert all(int(px) >= 10 for px in re.findall(r'font:700 (\d+)px', total))


def test_expense_total_card_has_no_category_list(client):
    """總支出卡片只留總金額、趨勢和甜甜圈;類別清單在 Statistics 頁
    The total card keeps only the total, the trend and the donut; the category list is on Statistics."""
    for amount, cat in [(999999, "Food"), (12345, "Transport"), (88, "Shopping")]:
        client.post("/api/expenses", json={"title": "x", "amount": amount, "category": cat, "kind": "expense",
                                           "date": DAY, "time": "", "note": ""})
    for lang in ("zh", "en"):
        client.put("/api/settings", json={"language": lang})
        html = render(client, "expense")["html"]
        card = re.search(r'<button class="total-card" data-act="openStats">(.*?)</button>', html, re.S).group(1)
        assert "legend" not in card and 'class="n"' not in card
        assert 'class="amt"' in card and 'class="trend"' in card and 'class="donut"' in card
        stats = render(client, "stats")["html"]
        assert stats.count('<div class="r">') >= 4                    # Food, Transport, Shopping, Others


def home_legend(html):
    """首頁 Expense 小卡的圖例部分 / the legend part of the Home Expense mini card."""
    return re.search(r'<div class="mini-legend">(.*?)</div>\s*</div>\s*</div></div>$', html, re.S).group(1)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_home_expense_card_lists_only_spent_categories(client, lang):
    client.put("/api/settings", json={"language": lang})
    client.post("/api/expenses", json={"title": "x", "amount": 120, "category": "Food", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "y", "amount": 30, "category": "Shopping", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "home")["html"]
    legend = home_legend(html)
    names = re.findall(r'<span class="n">(.*?)</span>', legend)
    t = Translator(lang)
    assert names == [t("Food"), t("Shopping")]                       # $0 Transport / Others are not listed
    assert t("Transport") not in legend and t("no_spending_yet") not in html


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_home_expense_card_says_so_when_nothing_was_spent(client, lang):
    client.put("/api/settings", json={"language": lang})
    # 前一天有花費,但今天沒有 / money was spent the day before, but not today
    client.post("/api/expenses", json={"title": "x", "amount": 50, "category": "Food", "kind": "expense",
                                       "date": "2026-11-17", "time": "", "note": ""})
    html = render(client, "home")["html"]
    t = Translator(lang)
    legend = home_legend(html)
    assert legend == f'<p class="mini-empty">{t("no_spending_yet")}</p>'
    assert ">$0</b>" in html                                         # the total is still shown
    assert 'class="donut"' in html                                   # and the (pale) donut
    # 換成本月就看得到那筆 / switching to the month shows it
    month = render(client, "home", ui={**UI, "homePeriod": "month"})["html"]
    assert t("no_spending_yet") not in month and t("Food") in home_legend(month)


def test_zh_expense_texts_are_chinese_and_use_lei_bie(client):
    client.post("/api/expenses", json={"title": "x", "amount": 50, "category": "Food", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    assert "新紀錄" in html and "昨天沒有支出" in html and "nothing yesterday" not in html
    assert "支出類別" in render(client, "categories")["html"]
    assert "支出類型" not in render(client, "settings")["html"]
    client.put("/api/settings", json={"language": "en"})
    html = render(client, "expense")["html"]
    assert ">New<" in html and "nothing yesterday" in html


def test_row_delete_modal_says_plain_cancel(client):
    # 從列表刪除:只寫「取消」 / deleting from a list: just "Cancel"
    html = render(client, "modal", {"kind": "deleteTask"})["html"]
    assert '<button class="btn soft" data-m="cancel">取消</button>' in html
    # 從編輯表單刪除、或離開表單:「取消，繼續編輯」 / from an edit form, or leaving one: "Cancel, keep editing"
    assert "取消，繼續編輯" in render(client, "modal", {"kind": "deleteTask", "editing": True})["html"]
    assert "取消，繼續編輯" in render(client, "modal", {"kind": "leave"})["html"]
    client.put("/api/settings", json={"language": "en"})
    assert 'data-m="cancel">Cancel</button>' in render(client, "modal", {"kind": "deleteExpense"})["html"]


def test_category_picker_lights_up_its_forms_tab(client):
    assert render(client, "pick", {"kind": "taskCategory"}, draft={"category": "Study"})["tab"] == "tasks"
    assert render(client, "pick", {"kind": "expenseCategory"},
                  draft={"kind": "expense", "category": "Food"})["tab"] == "expense"


# ---------- category icons (from the Figma design) ----------
def test_category_icons_exist_and_show_in_the_pickers(client):
    from views.icons import NAMES
    for name in NAMES:
        assert client.get(f"/static/img/cat-{name.lower()}.png").status_code == 200
        assert f"--badge-{name.lower()}:" in client.get("/static/style.css").get_data(as_text=True)
    client.post("/ui/category", json={"key": "expense_categories", "add": "Pets"})
    for kind, form, icons in (("taskCategory", "task", ("study", "life", "health", "others")),
                              ("expenseCategory", "expense", ("food", "transport", "shopping", "others"))):
        draft = client.post("/ui/draft", json={"kind": form, "ui": UI}).get_json()
        out = render(client, "pick", {"kind": kind}, draft=draft)["html"]
        assert all(f"cat-{i}.png" in out for i in icons)
    income = render(client, "pick", {"kind": "expenseCategory"}, draft={**draft, "kind": "income"})["html"]
    assert "cat-glyph" not in income                       # income categories have no icons


def test_journal_shows_the_mood_as_an_emoji(client):
    j = client.post("/api/journals", json={"date": DAY, "mood": "tired", "title": "T", "body": "b"}).get_json()
    assert "😴 疲倦" in render(client, "journalDetail", {"id": j["id"]})["html"]
    assert "😴 疲倦" in render(client, "journal", ui={**UI, "jr": {"day": DAY}})["html"]
