"""第一次開啟、歡迎、教學、錯誤畫面與確認視窗。
First launch, welcome, tutorial, the error screen and confirm pop-ups."""

from i18n import translate_error

from .ui import CHECK_MARK, IMG, avatar_choices, draft_avatar, esc, nl, primary, screen, state_screen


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
    """「再檢查一下吧」畫面:顯示後端的錯誤訊息(中文介面會翻成中文)
    The "Let's check again" screen: shows the backend's error message (translated in the zh UI)."""
    message = translate_error(p.get("message", ""), c.t.lang)
    return state_screen(c.t("check_again"), message, primary(c.t("error_back"), "back", extra_class="center"))


@screen("tutorialDone", tab="home")
def tutorial_done(c, p):
    """教學完成畫面 / The "tutorial complete" screen."""
    t = c.t
    items = "".join(f'<li>{CHECK_MARK}<span>{esc(x)}</span></li>' for x in t("tut_done_items"))
    return f"""<div class="screen tut-done">
      <div class="confetti">🎉 ✨ 🌷 ✨ 🎉</div>
      <img class="panda" src="{IMG}panda-leaves.png" alt="">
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
    The buttons use data-m="ok" / "cancel"; app.js waits for one of them to be tapped."""
    if p.get("kind") not in MODALS:
        raise ValueError("Unknown dialog")
    t = c.t
    title, text, ok = MODALS[p["kind"]]
    return (f'<div class="modal-wrap"><div class="modal" role="dialog" aria-modal="true">'
            f'<h2>{esc(t(title))}</h2><p>{nl(t(text))}</p>'
            f'<button class="btn danger" data-m="ok">{esc(t(ok))}</button>'
            f'<button class="btn soft" data-m="cancel">{esc(t("cancel_keep_editing"))}</button></div></div>')


# 教學有幾步;每一步要點哪裡寫在 app.js 的 TUT / number of tutorial steps; what to tap in each is in TUT in app.js
TUTORIAL_STEPS = 8


@screen("tutorial")
def tutorial_card(c, p):
    """新手教學卡片(設計稿:Tutorial 01–05)
    A tutorial card (in the design: Tutorial 01–05): step number, text, progress bar, buttons."""
    step = p.get("step")
    if not isinstance(step, int) or not 0 <= step < TUTORIAL_STEPS:
        raise ValueError("Unknown tutorial step")
    t = c.t
    title, text = t("tut")[step]
    last = step == TUTORIAL_STEPS - 1
    # {step + 1:02d}:補 0 成兩位數,例如 01 / pads to two digits, e.g. 01
    return (f'<div class="h"><b>{step + 1:02d} / {TUTORIAL_STEPS:02d} &nbsp;{esc(title)}</b>'
            f'<img src="{IMG}panda-small.png" alt=""></div><p>{nl(text)}</p>'
            f'<div class="bar"><i style="width:{(step + 1) / TUTORIAL_STEPS * 100:.0f}%"></i></div>'
            f'<div class="acts"><button data-tut="back">{esc(t("tut_back"))}</button>'
            f'<button data-tut="hint">{esc(t("tut_hint"))}</button>'
            f'<button data-tut="skip">{esc(t("tut_skip"))}</button>'
            f'<button class="next" data-tut="next">{esc(t("tut_done") if last else t("tut_next"))}</button></div>')
