"""Trackly 畫面:用 Python 產生每個畫面的 HTML(依照 Figma 設計稿)。
Trackly screens: Python builds the HTML for every screen (following the Figma design).

流程:手機上的 app.js 送出「要看哪個畫面 + 目前的篩選/草稿」到 /ui/render,
這裡讀資料庫、計算統計,回傳畫好的 HTML。按鈕上的 data-act="..." 由 app.js 處理。
How it works: app.js on the phone sends "which screen + current filters / draft" to
/ui/render; this package reads the database, works out the totals and sends back the
finished HTML. Buttons carry data-act="..." and app.js handles the clicks.

每個分頁一個模組;畫面用 @screen(...) 註冊(見 ui.py)。
One module per tab; each screen registers itself with @screen(...) (see ui.py)."""

import json

import db
from i18n import Translator

# 匯入各分頁模組,它們的 @screen 才會註冊
# Import every tab module so their @screen decorators run and register the screens
from . import checklist, expense, home, journal, onboarding, panda, pickers, settings  # noqa: F401
from .checklist import toggle_task  # noqa: F401  (/ui/toggle 使用 / used by /ui/toggle)
from .ui import FORMS, Ctx, IMG, SCREENS, esc
from .ui import dollars, fit, short, smart  # noqa: F401  (測試直接使用 / used directly by the tests)


# ================================================================= FORMS(表單 / forms)
def form_module(kind):
    """依表單種類找到表單模組(支出 → ExpenseForm…)
    Find the form module for a form kind ("expense" → ExpenseForm, …)."""
    if kind not in FORMS:
        raise ValueError("Unknown form")
    return FORMS[kind]


def submit(kind, item_id, draft, ui=None):
    """/ui/submit:存檔,回傳 app.js 接下來要做的事(見 ui.next_step)
    /ui/submit: save, and reply with what app.js should do next (see ui.next_step)."""
    if not isinstance(draft, dict):
        raise ValueError("Invalid request")
    return form_module(kind).submit(Ctx(ui, draft), item_id)


def delete(kind, item_id, where):
    """/ui/delete:刪除;where = "page"(從表單 / 日記內容頁刪)或 "row"(從列表那一列刪)
    /ui/delete: delete; where = "page" (from the form / journal detail) or "row" (from a list row)."""
    if where not in ("page", "row"):
        raise ValueError("Invalid request")
    return form_module(kind).remove(item_id, where)


def initial_draft(kind, item_id=None, ui=None):
    """表單一開始的內容:新增時用預設值,編輯時從資料庫讀出來(紀錄的表單由表單模組決定)
    A form's starting values: defaults when adding, the saved record when editing
    (record forms let their form module decide)."""
    c = Ctx(ui, None)
    if kind in FORMS:
        return FORMS[kind].initial(c, item_id)
    if kind == "profile":                  # 個人資料:目前的名字與頭像(不是紀錄,沒有表單模組)/ profile: current name and avatar (not a record, no form module)
        return {"name": c.settings["name"], "avatar": c.settings["avatar"], "preview": ""}
    raise ValueError("Unknown form")


# ================================================================= ENTRY POINTS(入口 / entry points)
# app.js 自己要顯示的提示文字(依目前語言一起送過去)
# Toast texts that app.js shows by itself (sent along in the current language)
CLIENT_STRINGS = ("saved", "deleted", "photo_too_large", "conn_error", "conn_hint", "server_error",
                  "server_error_hint", "offline_toast", "item_gone", "gone_save_again", "task_added", "task_updated",
                  "expense_added", "expense_updated", "journal_saved_toast", "task_done", "steps_later", "steps_hidden")


def client_strings(t):
    """{key: 文字},用 t 的語言 / {key: text} in t's language."""
    return {k: t(k) for k in CLIENT_STRINGS}


def render(screen, params=None, ui=None, draft=None):
    """畫出一個畫面,回傳 app.js 需要的全部資訊
    Draw one screen and return everything app.js needs."""
    entry = SCREENS.get(screen)
    if entry is None:
        raise ValueError("Unknown screen")
    c = Ctx(ui, draft)
    # entry.fn 就是用 @screen 註冊的那個函式,它回傳 HTML 字串
    # entry.fn is the function registered with @screen; it returns an HTML string
    params = params if isinstance(params, dict) else {}
    html = entry.fn(c, params)
    # tab 也可以是函式:看參數決定(例如類別清單跟著它的表單亮)
    # tab may also be a function of the params (e.g. the category list lights up its form's tab)
    tab = entry.tab(params) if callable(entry.tab) else entry.tab
    return {
        "html": html,
        "tab": tab,                             # 底部要亮哪個分頁 / which bottom tab to highlight
        "form": entry.form,                     # 有沒有「尚未儲存」提醒 / does it need the unsaved-changes guard
        "theme": c.settings["theme"],
        "font": c.settings["font_size"],
        "lang": c.t.lang,
        # 新的使用者:還沒回答過歡迎畫面 / a new user, who hasn't answered the welcome screen yet
        "needs_welcome": not c.settings["tutorial_done"] and c.first_steps is None,
        "first_steps": c.first_steps,           # 新手清單上的勾;沒開 = None / the ticks on the first-steps list; not open = None
        "needs_name": not c.settings["name"],   # 還沒輸入名字 → 顯示輸入名字畫面 / no name yet → show the name screen
        "mood": c.mood,
        "panda": panda.pet_config(c),           # 摸熊貓的反應(見 panda.py)/ how the panda reacts to petting (see panda.py)
        "strings": client_strings(c.t),
    }


def shell():
    """整個 App 的外框(index 頁)。畫面內容之後由 /ui/render 填入。
    The outer frame of the app (the index page). Screen content is filled in later by /ui/render."""
    saved = db.get_settings()
    t = Translator(saved["language"])
    theme_name, font = saved["theme"], saved["font_size"]
    # 底部的五個分頁按鈕 / the five bottom tab buttons
    tabs = "".join(
        f'<button data-tab="{tab}"><span class="glyph">{glyph}</span>{label}</button>'
        for tab, glyph, label in [("tasks", "☑", "Check List"), ("expense", "$", "Expense"), ("home", "⌂", "Home"),
                                  ("journal", "▤", "Journal"), ("settings", "⚙", "Settings")])
    fonts = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700&family=Noto+Sans+TC:wght@400;500;700"
             "&family=Nunito:wght@400;600;700;800&display=swap")
    # Google 字型不擋住第一次畫面:先 preload,載好才變成 stylesheet(沒網路的熱點也不會卡住);
    # 載好之前用系統字型(display=swap)
    # Google Fonts don't block the first paint: preload it and switch it to a stylesheet once it
    # arrives (a hotspot without internet no longer stalls); system fonts show until then (display=swap)
    # f"""...""":多行字串,{...} 裡的東西會被換成變數的值
    # f"""...""": a multi-line string where anything in {...} is replaced by its value
    # #view = 畫面放這裡;#modal-root = 彈出視窗;#tutorial = 教學卡片;#toast = 提示;#loading = 載入畫面
    # #view = where screens go; #modal-root = pop-ups; #tutorial = tutorial cards; #toast = toasts; #loading = loading screen
    # #panda-fx = 熊貓的愛心與對話泡泡(蓋在最上層)/ the panda's hearts and speech bubble (an overlay on top)
    # #tutorial 的 data-steps = 教學每一步的畫面與目標(onboarding.TUTORIAL,JSON),app.js 讀它
    # #tutorial's data-steps = each tutorial step's screen and target (onboarding.TUTORIAL as JSON), read by app.js
    # #view 的 data-strings = app.js 一開始就要有的文字(JSON),連第一個畫面都載不到時也能說明原因
    # #view's data-strings = texts app.js needs from the start (JSON), so it can explain the problem
    # even when the very first screen can't be loaded
    return f"""<!doctype html>
<html lang="{"en" if t.lang == "en" else "zh-Hant"}" data-theme="{theme_name}" data-font="{font}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#f4f1fc">
  <title>Trackly</title>
  <link rel="icon" type="image/png" href="{IMG}app-icon.png">
  <link rel="apple-touch-icon" href="{IMG}app-icon.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="preload" as="style" href="{fonts}" onload="this.onload=null;this.rel='stylesheet'">
  <noscript><link rel="stylesheet" href="{fonts}"></noscript>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <div id="app">
    <div id="scroller">
      <header class="brand-header" role="img" aria-label="Trackly"></header>
      <main id="view" data-strings="{esc(json.dumps(client_strings(t)))}"></main>
    </div>
    <nav class="tabs" id="tabs">{tabs}</nav>
    <div id="modal-root"></div>
    <div id="tut-spot" hidden></div>
    <div id="tutorial" hidden data-steps="{esc(json.dumps(onboarding.TUTORIAL))}"></div>
    <div id="toast" role="status" hidden></div>
    <div id="panda-fx" aria-hidden="true"></div>
    <div id="loading"><div class="box">
      <div class="msg"><span class="hand">{esc(t("tagline"))}</span><small>{esc(t("loading_text"))}</small></div>
      <div class="track"><i></i></div></div></div>
  </div>
  <script src="/static/api.js"></script>
  <script src="/static/app.js"></script>
</body>
</html>"""
