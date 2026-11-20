"""Trackly 畫面:用 Python 產生每個畫面的 HTML(依照 Figma 設計稿)。

流程:手機上的 app.js 送出「要看哪個畫面 + 目前的篩選/草稿」到 /ui/render,
這裡讀資料庫、計算統計,回傳畫好的 HTML。按鈕上的 data-act="..." 由 app.js 處理。

每個分頁一個模組;畫面用 @screen(...) 註冊(見 ui.py)。"""

import db
from i18n import Translator

# 匯入各分頁模組,它們的 @screen 才會註冊
from . import checklist, expense, home, journal, onboarding, pickers, settings  # noqa: F401
from .ui import FORMS, Ctx, IMG, SCREENS, esc, find
from .ui import dollars, fit, short, smart  # noqa: F401  (測試直接使用)


# ================================================================= FORMS
def form_module(kind):
    """依表單種類找到表單模組(支出 → ExpenseForm…)"""
    if kind not in FORMS:
        raise ValueError("Unknown form")
    return FORMS[kind]


def submit(kind, item_id, draft, ui=None):
    """/ui/submit:存檔,回傳 app.js 接下來要做的事(見 ui.next_step)"""
    if not isinstance(draft, dict):
        raise ValueError("Invalid request")
    return form_module(kind).submit(Ctx(ui, draft), item_id)


def delete(kind, item_id, where):
    """/ui/delete:刪除;where = "form"(從表單刪)或 "row"(從列表那一列刪)"""
    if where not in ("form", "row"):
        raise ValueError("Invalid request")
    return form_module(kind).remove(item_id, where)


def initial_draft(kind, item_id=None, ui=None):
    """表單一開始的內容:新增時用預設值,編輯時從資料庫讀出來"""
    c = Ctx(ui, None)
    if kind in FORMS:
        return FORMS[kind].initial(c, item_id)
    if kind == "task":                     # 新任務:預設是 Check List 正在看的那天
        if item_id:
            task = find(c.data["tasks"], item_id)
            return {k: task[k] for k in ("title", "date", "start", "end", "category", "note")}
        return {"title": "", "date": c.cl_date, "start": "", "end": "", "category": "Study", "note": ""}
    if kind == "journal":                  # 新日記:從 Journal 分頁開的用那天,其他地方開的用今天
        if item_id:
            j = find(c.data["journals"], item_id)
            return {"date": j["date"], "mood": j["mood"] if j["mood"] in db.MOODS else "happy",
                    "title": j["title"], "body": j["body"], "tags": list(j["tags"]), "photo": j["photo"],
                    "photoUrl": j["photo_url"], "preview": "", "removePhoto": False}
        from_journal_tab = (ui or {}).get("from") == "journal"
        return {"date": c.jr_day if from_journal_tab else c.day, "mood": c.mood or "happy",
                "title": "", "body": "", "tags": [], "photo": "", "photoUrl": "", "preview": "",
                "removePhoto": False}
    if kind == "profile":                  # 個人資料:目前的名字與頭像
        return {"name": c.settings["name"], "avatar": c.settings["avatar"], "preview": ""}
    raise ValueError("Unknown form")


# ================================================================= ENTRY POINTS
CLIENT_STRINGS = ("saved", "deleted", "photo_too_large", "conn_error", "task_added", "task_updated",
                  "expense_added", "expense_updated", "journal_saved_toast")


def render(screen, params=None, ui=None, draft=None):
    """畫出一個畫面,回傳 app.js 需要的全部資訊"""
    entry = SCREENS.get(screen)
    if entry is None:
        raise ValueError("Unknown screen")
    c = Ctx(ui, draft)
    html = entry.fn(c, params if isinstance(params, dict) else {})
    return {
        "html": html,
        "tab": entry.tab,
        "form": entry.form,
        "theme": c.settings["theme"],
        "font": c.settings["font_size"],
        "lang": c.t.lang,
        "tutorial_done": c.settings["tutorial_done"],
        "needs_name": not c.settings["name"],
        "mood": c.mood,
        "strings": {k: c.t(k) for k in CLIENT_STRINGS},
    }


def shell():
    """整個 App 的外框(index 頁)。畫面內容之後由 /ui/render 填入。"""
    saved = db.get_settings()
    t = Translator(saved["language"])
    theme_name, font = saved["theme"], saved["font_size"]
    tabs = "".join(
        f'<button data-tab="{tab}"><span class="glyph">{glyph}</span>{label}</button>'
        for tab, glyph, label in [("tasks", "☑", "Check List"), ("expense", "$", "Expense"), ("home", "⌂", "Home"),
                                  ("journal", "▤", "Journal"), ("settings", "⚙", "Settings")])
    fonts = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700&family=Noto+Sans+TC:wght@400;500;700"
             "&family=Nunito:wght@400;600;700;800&display=swap")
    return f"""<!doctype html>
<html lang="{"en" if t.lang == "en" else "zh-Hant"}" data-theme="{theme_name}" data-font="{font}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#f4f1fc">
  <title>Trackly</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="{fonts}" rel="stylesheet">
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <div id="app">
    <div id="scroller">
      <header class="brand-header"><img src="{IMG}brand-header.png" alt="Trackly — Small steps, big growth."></header>
      <main id="view"></main>
    </div>
    <nav class="tabs" id="tabs">{tabs}</nav>
    <div id="modal-root"></div>
    <div id="tutorial" hidden></div>
    <div id="toast" role="status" hidden></div>
    <div id="loading"><div class="box">
      <div class="msg"><span class="hand">{esc(t("tagline"))}</span><small>{esc(t("loading_text"))}</small></div>
      <div class="track"><i></i></div></div></div>
  </div>
  <script src="/static/api.js"></script>
  <script src="/static/app.js"></script>
</body>
</html>"""
