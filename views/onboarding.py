"""第一次開啟、歡迎、教學、錯誤畫面與確認視窗。
First launch, welcome, tutorial, the error screen and confirm pop-ups."""

from i18n import translate_error

from .ui import CHECK_MARK, IMG, avatar_choices, draft_avatar, esc, nl, panda_img, primary, screen


# ================================================================= FIRST LAUNCH / WELCOME / ERROR
@screen("nameSetup", tab="home")
def name_setup(c, p):
    """第一次開啟:輸入自己的名字、選頭像(樣式沿用設計稿的 Profile 畫面)
    First launch: type your name and pick an avatar (styled like the design's Profile screen)."""
    t, d = c.t, c.draft
    avatars_html = avatar_choices(c, "setupAvatar")
    return f"""<div class="screen name-setup">
      <img class="avatar big" src="{esc(draft_avatar(c))}" alt="">
      <h1>{esc(t("name_title"))}</h1>
      <p class="note">{esc(t("name_sub"))}</p>
      <input class="box" data-bind="name" maxlength="20" autocomplete="nickname" value="{esc(d.get("name"))}" placeholder="{esc(t("name_ph"))}">
      <label class="field-label">{esc(t("name_avatar"))}</label>
      {avatars_html}
      <div class="form-actions">{primary(t("continue"), "saveName")}</div>
      <p class="note" style="text-align:center;margin-top:16px">{esc(t("name_hint"))}</p></div>"""


@screen("welcome", tab="home")
def welcome(c, p):
    """歡迎畫面:開始教學或略過 / Welcome screen: start the tutorial or skip it."""
    t = c.t
    hello = f'<div class="tag">{esc(t("hello", c.settings["name"]))}</div>' if c.settings["name"] else ""
    return f"""<div class="screen welcome">{hello}
      <div class="tag">{esc(t("tagline"))}</div>
      <img class="ph" src="{IMG}sample-photo.png" alt="">
      <h1>{esc(t("welcome"))}</h1><p class="sub">{esc(t("welcome_sub"))}</p>
      <div class="five">{esc(t("five_steps"))}</div>
      {primary(t("start_tutorial"), "startTutorial")}
      <button class="btn soft" data-act="skipTutorial">{esc(t("skip"))}</button>
      <p class="small">{nl(t("welcome_note"))}</p></div>"""


@screen("error")
def error(c, p):
    """存檔失敗時,表單上的一行小字「無效:…」(不是新的一頁);中文介面會翻成中文。
    app.js 把它放在儲存按鈕上面。
    When a save fails: one small line "Invalid: …" on the form itself (not a new page),
    translated in the zh UI. app.js puts it just above the save button."""
    message = translate_error(p.get("message", ""), c.t.lang)
    return f'<p class="form-error" role="alert">⚠ {esc(c.t("invalid", message))}</p>'


@screen("tutorialDone", tab="home")
def tutorial_done(c, p):
    """教學完成畫面 / The "tutorial complete" screen."""
    t = c.t
    items = "".join(f'<li>{CHECK_MARK}<span>{esc(x)}</span></li>' for x in t("tut_done_items"))
    return f"""<div class="screen tut-done">
      <div class="confetti">🎉 ✨ 🌷 ✨ 🎉</div>
      {panda_img("panda-leaves.png")}
      <h1>{esc(t("tut_done_title"))}</h1><p class="note">{esc(t("tut_done_sub"))}</p>
      <ul>{items}</ul>
      {primary(t("start_my_day"), "finishTutorialDone", extra_class="center")}
      <button class="btn soft center" data-act="replayTutorial">{esc(t("watch_again"))}</button></div>"""



# ================================================================= MODAL / TUTORIAL(確認視窗 / 教學)
# 確認視窗的種類 → (標題, 說明, 確認按鈕) 的翻譯 key
# Pop-up kind → translation keys for (title, text, confirm button)
MODALS = {
    "deleteTask": ("delete_task_q", "delete_task_text", "confirm_delete"),
    "deleteExpense": ("delete_expense_q", "delete_expense_text", "confirm_delete"),
    "deleteJournal": ("delete_journal_q", "delete_journal_text", "confirm_delete"),
    "deleteAll": ("delete_all_q", "delete_all_text", "confirm_delete"),
    "leave": ("leave_q", "leave_text", "leave"),
}


@screen("modal")
def modal(c, p):
    """確認視窗(設計稿:刪除這個任務? / 離開編輯畫面?)
    Confirm pop-up (in the design: "Delete this task?" / "Leave this screen?").
    The buttons use data-m="ok" / "cancel"; app.js waits for one of them to be tapped.
    editing = 從編輯表單打開的(取消鍵寫「取消，繼續編輯」);從列表刪除時只寫「取消」
    editing = opened from an edit form (cancel says "Cancel, keep editing"); from a list it's just "Cancel"."""
    if p.get("kind") not in MODALS:
        raise ValueError("Unknown dialog")
    t = c.t
    title, text, ok = MODALS[p["kind"]]
    cancel = "cancel_keep_editing" if p["kind"] == "leave" or p.get("editing") is True else "cancel"
    return (f'<div class="modal-wrap"><div class="modal" role="dialog" aria-modal="true">'
            f'<h2>{esc(t(title))}</h2><p>{nl(t(text))}</p>'
            f'<button class="btn danger" data-m="ok">{esc(t(ok))}</button>'
            f'<button class="btn soft" data-m="cancel">{esc(t(cancel))}</button></div></div>')


# 新手教學的 8 步:每一步在哪個畫面(screen)、要點哪裡(target,#view 裡的 CSS 選擇器)、怎樣算做完(done)。
#   "tap"  = 點目標(有按鈕就真的執行)就到下一步
#   "open" = 目標會打開另一個畫面(表單 / 統計);打開後同一步進入「裡面」階段,改成點左上角的 ‹ 回來
#            (教學什麼都不存),回來就到下一步
# shell() 把這張表放在 #tutorial 的 data-steps 上,app.js 照著跑。
# The 8 tutorial steps: which screen, what to tap (target = a CSS selector inside #view) and when
# the step counts as done.
#   "tap"  = tapping the target (running its button for real) moves on
#   "open" = the target opens another screen (a form / Statistics); then the same step's "inside"
#            phase asks you to tap ‹ to come back (the tutorial saves nothing), which moves on
# shell() puts this list on #tutorial's data-steps and app.js follows it.
TUTORIAL = [
    {"screen": "home", "target": ".mood-row", "done": "tap"},
    {"screen": "tasks", "target": "[data-act=newTask]", "done": "open"},
    {"screen": "tasks", "target": ".progress-card", "done": "tap"},
    {"screen": "expense", "target": "[data-act=newExpense]", "done": "open"},
    {"screen": "expense", "target": ".periods", "done": "tap"},
    {"screen": "expense", "target": ".total-card", "done": "open"},
    {"screen": "journal", "target": "[data-act=newJournal]", "done": "open"},
    {"screen": "settings", "target": ".theme-row .switch", "done": "tap"},
]
TUTORIAL_STEPS = len(TUTORIAL)
# 「裡面」階段要點的目標:畫面左上角的 ‹ / the inside phase's target: the screen's ‹ (top left)
TUTORIAL_BACK = "[data-act=back]"


@screen("tutorial")
def tutorial_card(c, p):
    """新手教學卡片(設計稿:Tutorial 01–05);phase = "tap"(點目標)或 "inside"(打開的畫面裡,點 ‹ 回來)
    A tutorial card (in the design: Tutorial 01–05): step number, text, progress bar, buttons.
    phase = "tap" (tap the target) or "inside" (in the screen it opened: tap ‹ to come back)."""
    step = p.get("step")
    if not isinstance(step, int) or isinstance(step, bool) or not 0 <= step < TUTORIAL_STEPS:
        raise ValueError("Unknown tutorial step")
    phase = p.get("phase", "tap")
    if phase not in ("tap", "inside") or (phase == "inside" and TUTORIAL[step]["done"] != "open"):
        raise ValueError("Unknown tutorial step")
    t = c.t
    # 文字:(標題, 說明) 或 (標題, 說明, 打開後的說明) / texts: (title, text) or (title, text, inside text)
    parts = t("tut")[step]
    title, text = parts[0], parts[2] if phase == "inside" else parts[1]
    last = step == TUTORIAL_STEPS - 1
    # {step + 1:02d}:補 0 成兩位數,例如 01 / pads to two digits, e.g. 01
    return (f'<div class="h"><b>{step + 1:02d} / {TUTORIAL_STEPS:02d} &nbsp;{esc(title)}</b>'
            f'{panda_img()}</div><p>{nl(text)}</p>'
            f'<div class="bar"><i style="width:{(step + 1) / TUTORIAL_STEPS * 100:.0f}%"></i></div>'
            f'<div class="acts"><button data-tut="back">{esc(t("tut_back"))}</button>'
            f'<button data-tut="skip">{esc(t("tut_skip"))}</button>'
            f'<button class="next" data-tut="next">{esc(t("tut_done") if last else t("tut_next"))}</button></div>')
