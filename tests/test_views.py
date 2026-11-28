"""Tests for the Python-rendered screens (views.py, /ui/render, /ui/draft)."""
import re

import pytest

import views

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
    ids["task"] = client.post("/api/tasks", json={"title": "上課：資料結構", "date": DAY, "start": "09:00",
                                                  "end": "", "category": "Study", "note": ""}).get_json()["id"]
    client.post("/api/tasks", json={"title": "運動 30 分鐘", "date": DAY, "start": "18:00", "end": "",
                                    "category": "Health", "note": ""})
    client.post(f"/api/tasks/{ids['task']}/toggle")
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
    "error": [{"message": "Amount must be greater than 0"}],
    "pick": [{"kind": "taskCategory"}, {"kind": "expenseCategory"}],
    "modal": [{"kind": "deleteTask"}],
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
    assert '<main id="view">' in html and "/static/app.js" in html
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
    client.post("/api/tasks", json={"title": evil, "date": DAY, "category": evil, "start": "", "end": "", "note": ""})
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
    ui = {**UI, "now": "14:05", "cl": {"date": "2026-11-20"}, "ex": {"refDay": DAY}}
    task = client.post("/ui/draft", json={"kind": "task", "ui": ui}).get_json()
    assert task["date"] == "2026-11-20" and task["category"] == "Study"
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


def test_tutorial_cards(client):
    assert "01 / 08 &nbsp;心情小站" in render(client, "tutorial", {"step": 0})["html"]
    last = render(client, "tutorial", {"step": 7})["html"]
    assert "08 / 08" in last and "完成 ♡" in last
    r = client.post("/ui/render", json={"screen": "tutorial", "params": {"step": 8}, "ui": UI})
    assert r.status_code == 400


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
    client.post("/api/reset")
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
    tid = client.post("/api/tasks", json={"title": "x", "date": DAY, "category": "Life",
                                          "start": "", "end": "", "note": ""}).get_json()["id"]
    client.post(f"/api/tasks/{tid}/toggle")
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
    assert "New" in html and "nothing yesterday" in html


def test_custom_categories_everywhere(client):
    client.put("/api/settings", json={"expense_categories": ["Coffee"]})
    client.post("/api/expenses", json={"title": "latte", "amount": 90, "category": "Coffee", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "gift", "amount": 10, "category": "Gifts", "kind": "expense",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    assert 'data-act="exCat" data-arg="Coffee"' in html and 'data-act="go" data-arg="categories"' in html
    assert "Coffee<b>$&nbsp;90</b>" in html                        # own slice in the legend
    assert "Others<b>$&nbsp;10</b>" in html                        # unknown category -> Others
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
    assert "教學完成！" in html and html.count("<li>") == 8 and 'data-act="finishTutorialDone"' in html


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
    assert v.short(999999) == "100萬" and v.short(999999, "en") == "1M"
    assert v.short(999999999, "en") == "1B" and v.short(-39191666) == "-3919萬"
    assert v.dollars(-39191666.43) == "-$39,191,666.43"
    assert v.smart(4500000) == "4,500,000" and v.smart(123456789) == "1.23億"
    assert v.fit("$320", 42, 132) == 42 and v.fit("$123,456,789", 20, 104) < 20


def test_big_amounts_are_shortened_where_space_is_tight(client):
    for title, amount, cat in [("Laptop", 123456789, "Shopping"), ("Taxi", 4500000, "Transport")]:
        client.post("/api/expenses", json={"title": title, "amount": amount, "category": cat, "kind": "expense",
                                           "date": DAY, "time": "", "note": ""})
    client.post("/api/expenses", json={"title": "Pay", "amount": 88888888, "category": "Salary", "kind": "income",
                                       "date": DAY, "time": "", "note": ""})
    html = render(client, "expense")["html"]
    assert re.search(r'class="amt" title="\$127,956,789"[^>]*>\$1.28億</div>', html)   # big total, shortened
    assert "1.28億</b><small" in html                                               # donut center
    assert "Shopping<b>$&nbsp;1.23億</b>" in html                                   # legend
    assert "收入 $8889萬 · 結餘 -$3907萬" in html                                     # negative balance reads -$
    assert ">+&nbsp;88,888,888</span>" in html and ">$&nbsp;123,456,789</span>" in html  # list keeps full numbers
    home = render(client, "home")["html"]
    assert ">$1.28億</b>" in home
    client.put("/api/settings", json={"language": "en"})
    assert "$128M" in render(client, "expense")["html"]


# ---------- journal moods / inline errors / adding a category from the picker ----------
def test_journal_form_moods_are_faces_only(client):
    draft = client.post("/ui/draft", json={"kind": "journal", "ui": UI}).get_json()
    html = render(client, "journalForm", draft=draft)["html"]
    moods = re.search(r'<div class="mood-pick">(.*?)</div>', html).group(1)
    assert moods.count("mood-btn") == 4 and "mood-happy.svg" in moods
    assert text_of(moods).strip() == ""                     # no words, only the faces
    assert 'aria-label="開心"' in moods                     # the word stays for screen readers


def test_error_is_a_small_inline_line(client):
    html = render(client, "error", {"message": "Amount must be greater than 0"})["html"]
    assert html.startswith('<p class="form-error"') and "無效：金額必須大於 0。" in html
    client.put("/api/settings", json={"language": "en"})
    assert "Invalid: Amount must be greater than 0" in render(client, "error", {"message": "Amount must be greater than 0"})["html"]


def test_expense_picker_can_add_a_category(client):
    html = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "expense", "category": "Others"})["html"]
    assert 'id="category-input"' in html and 'data-act="addCategory" data-arg="pick"' in html
    income = render(client, "pick", {"kind": "expenseCategory"}, draft={"kind": "income", "category": "Salary"})["html"]
    assert "category-input" not in income                   # income has a fixed list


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
    client.post("/api/tasks", json={"title": "報告", "date": DAY, "start": "", "end": "", "category": "Work", "note": ""})
    html = render(client, "tasks", ui={"day": DAY, "cl": {"date": DAY, "cat": "Work"}})["html"]
    chips = re.findall(r'data-act="(clCat|openCats)" data-arg="([^"]+)"', html)
    assert [arg for _, arg in chips] == ["all", "Study", "Life", "Health", "Work", "task"]
    assert "報告" in html                                  # the Work filter shows the Work task


def test_task_picker_offers_custom_and_add(client):
    client.put("/api/settings", json={"task_categories": ["Work"]})
    html = render(client, "pick", {"kind": "taskCategory"}, draft={"category": "Study"})["html"]
    assert 'data-arg="Work"' in html and 'id="category-input"' in html


def test_task_categories_screen(client):
    client.put("/api/settings", json={"task_categories": ["Work"]})
    html = render(client, "taskCategories")["html"]
    assert "Work" in html and "任務類別" in html and 'data-act="removeCategory"' in html
