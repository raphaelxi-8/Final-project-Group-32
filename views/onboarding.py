"""第一次開啟、歡迎、教學、錯誤畫面與確認視窗。
First launch, welcome, tutorial, the error screen and confirm pop-ups."""

from i18n import translate_error

from .ui import IMG, avatar_choices, draft_avatar, esc, nl, panda_img, primary, screen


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
    return f"""<div class="screen tut-done">
      <div class="confetti">🎉 ✨ 🌷 ✨ 🎉</div>
      {panda_img("panda-leaves.png")}
      <h1>{esc(t("tut_done_title"))}</h1><p class="note">{esc(t("tut_done_sub"))}</p>
      {primary(t("start_my_day"), "finishTutorialDone", extra_class="center")}</div>"""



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


# 新手教學:像一般 App 的導覽,一次只亮一個地方,旁邊一張小卡片指著它,說一句話。
# 亮著的按鈕都是真的,使用者自己按按看;存的東西只是練習,結束時會刪掉(db.clear_practice)。
#   screen = 在哪個畫面;target = 亮哪裡(CSS 選擇器;{id} = 剛剛練習時存的那筆)
#   done = "tap" :按亮著的按鈕,做完就到下一步(卡片上沒有「下一步」)
#          "try" :可以隨便試(打字、開關),試完按「下一步」
#          "next":看完按「下一步」;點亮著的地方也可以
#   form = 在表單裡;要先打開那個表單才到得了 / once = 做過就不用再做(按「返回」時跳過)
#   part = 屬於哪一站(卡片下面的小圓點)
# shell() 把這張表放在 #tutorial 的 data-steps 上,app.js 照著跑。
# The tutorial works like the tour in any other app: one thing lights up at a time and a small card
# points at it with one short sentence. Whatever is lit is the real button and the user presses it
# themselves; what they save is only practice and is deleted at the end (db.clear_practice).
#   screen = which screen; target = what lights up (a CSS selector; {id} = the record just saved)
#   done = "tap":  press the lit button; once it's done, on to the next step (no Next on the card)
#          "try":  play with it (type, flip the switch), then press Next
#          "next": read it, then press Next (tapping the lit thing works too)
#   form = inside a form, which has to be opened first / once = no need to do it twice (Back skips it)
#   part = which stop it belongs to (the dots on the card)
# shell() puts this list on #tutorial's data-steps and app.js follows it.
TUTORIAL = [
    {"screen": "home", "target": ".mood-row", "done": "tap", "part": 0},
    {"screen": "home", "target": "#tabs [data-tab=tasks]", "done": "tap", "part": 1},
    {"screen": "tasks", "target": "#view [data-act=newTask]", "done": "tap", "part": 1},
    {"screen": "taskForm", "target": "#view .tut-name", "done": "try", "form": True, "part": 1},
    {"screen": "taskForm", "target": "#view [data-act=saveTask]", "done": "tap", "form": True, "part": 1},
    {"screen": "tasks", "target": "#view [data-act=toggleTask][data-arg='{id}']", "done": "tap", "once": True, "part": 1},
    {"screen": "tasks", "target": "#tabs [data-tab=expense]", "done": "tap", "part": 2},
    {"screen": "expense", "target": "#view [data-act=newExpense]", "done": "tap", "part": 2},
    {"screen": "expenseForm", "target": "#view .tut-amount", "done": "try", "form": True, "part": 2},
    {"screen": "expenseForm", "target": "#view [data-act=saveExpense]", "done": "tap", "form": True, "part": 2},
    {"screen": "expense", "target": "#tabs [data-tab=journal]", "done": "tap", "part": 3},
    {"screen": "journal", "target": "#view [data-act=newJournal]", "done": "tap", "part": 3},
    {"screen": "journalForm", "target": "#view [data-bind=body]", "done": "try", "form": True, "part": 3},
    {"screen": "journalForm", "target": "#view [data-act=saveJournal]", "done": "tap", "form": True, "part": 3},
    {"screen": "journal", "target": "#tabs [data-tab=settings]", "done": "tap", "part": 4},
    {"screen": "settings", "target": "#view .theme-row", "done": "try", "part": 4},
    {"screen": "settings", "target": "#view [data-act=replayTutorial]", "done": "next", "part": 4},
]
TUTORIAL_STEPS = len(TUTORIAL)
TUTORIAL_PARTS = TUTORIAL[-1]["part"] + 1

@screen("tutorial")
def tutorial_card(c, p):
    """教學的小卡片:標題、一句話、小圓點、返回 / 下一步(要自己按的步驟改成「點這裡」的提示)。
    lost = 畫面上找不到目標(例如被另一支手機刪掉了),給「下一步」才不會卡住
    The tour's small card: title, one sentence, dots, Back / Next (on a "tap" step a "Tap it" hint
    replaces Next, so there is always exactly one way forward). lost = the target isn't on the
    screen (e.g. another phone deleted it): show Next so nobody gets stuck."""
    i = p.get("step")
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < TUTORIAL_STEPS:
        raise ValueError("Unknown tutorial step")
    t, step, last = c.t, TUTORIAL[i], i == TUTORIAL_STEPS - 1
    title, text = t("tut")[i]
    skip = "" if last else f'<button class="skip" data-tut="skip">{esc(t("tut_skip"))}</button>'
    back = f'<button class="prev" data-tut="back">{esc(t("tut_back"))}</button>' if i else ""
    if step["done"] == "tap" and p.get("lost") is not True:
        forward = f'<span class="tap-hint">👇 {esc(t("tut_tap"))}</span>'
    else:
        forward = f'<button class="next" data-tut="next">{esc(t("tut_done") if last else t("tut_next"))}</button>'
    dots = "".join(f'<i{" class=on" if n == step["part"] else ""}></i>' for n in range(TUTORIAL_PARTS))
    return (f'<div class="h"><b>{esc(title)}</b>{skip}</div><p>{nl(text)}</p>'
            f'<div class="acts"><span class="dots" aria-hidden="true">{dots}</span>{back}{forward}</div>')
