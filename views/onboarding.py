"""第一次開啟、歡迎、新手清單與導覽、錯誤畫面與確認視窗。
First launch, welcome, the first-steps list and its guided tour, the error screen and confirm pop-ups."""

import json

import db
import moods
from i18n import translate_error

from .ui import (CHECK_MARK, IMG, avatar_choices, check_box, dollars, draft_avatar, esc, nl, panda_img, primary,
    screen)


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
    """歡迎畫面:先看到要做的五件事,再選「帶我做」或「先自己逛逛」(清單都會在 Home 等著)
    Welcome screen: shows the five things to come, then "guide me" or "look around first" (the list waits on
    Home either way)."""
    t = c.t
    rows = "".join(step_row(c, step) for step in db.FIRST_STEPS)
    return f"""<div class="screen welcome">
      <div class="tag">{esc(t("hello", c.settings["name"]) if c.settings["name"] else t("tagline"))}</div>
      <img class="ph" src="{IMG}sample-photo.png" alt="">
      <h1>{esc(t("welcome"))}</h1><p class="sub">{esc(t("welcome_sub"))}</p>
      <div class="five">{esc(t("steps_sub"))}<div class="steps">{rows}</div></div>
      {primary(t("start_steps"), "startSteps")}
      <button class="btn soft" data-act="lookAround">{esc(t("look_around"))}</button>
      <p class="small">{nl(t("welcome_note"))}</p></div>"""


@screen("error")
def error(c, p):
    """存檔失敗時,表單上的一行小字「無效:…」(不是新的一頁);中文介面會翻成中文。
    app.js 把它放在儲存按鈕上面。
    When a save fails: one small line "Invalid: …" on the form itself (not a new page),
    translated in the zh UI. app.js puts it just above the save button."""
    message = translate_error(p.get("message", ""), c.t.lang)
    return f'<p class="form-error" role="alert">⚠ {esc(c.t("invalid", message))}</p>'


# ================================================================= FIRST STEPS(新手清單 / the first-steps list)
# 教學是一張五件事的清單,真的做了才打勾(db.tick_step)。做的都是真的,會留下來。
# The tutorial is a list of five things that are ticked when they're really done (db.tick_step).
# What the user makes is real and is kept.
def step_row(c, step, done=False, start=None, made=""):
    """清單的一列:方框和這件事的名字。
    start = 可以按,開始做這件事:"next" 是下一件(有「開始」),"later" 是之後的;made = 做出來的東西
    One row of the list: a box and the thing's name.
    start = it can be pressed to begin: "next" is the next one (with a "Start"), "later" comes after it;
    made = what came out of it."""
    inside = f'{check_box(done, True)}<span class="name">{esc(c.t("steps")[step])}</span>'
    if start:
        go = f'<span class="go">{esc(c.t("steps_go"))} ›</span>' if start == "next" else '<span class="chev">›</span>'
        return f'<button class="step {start}" data-act="firstStep" data-arg="{step}">{inside}{go}</button>'
    return f'<div class="step{" done" if done else ""}">{inside}<span class="made">{esc(made)}</span></div>'


def steps_card(c):
    """Home 最上面的新手清單;沒開就什麼都沒有。按一列就帶著做那件事
    The first-steps list at the top of Home; nothing if it isn't open. Pressing a row guides the user through it."""
    done = c.first_steps
    if done is None:
        return ""
    t, total = c.t, len(db.FIRST_STEPS)
    left = [step for step in db.FIRST_STEPS if step not in done]
    rows = "".join(step_row(c, step, step in done, None if step in done else "next" if step == left[0] else "later")
                   for step in db.FIRST_STEPS)
    finish = "" if left else primary(t("steps_see"), "seeSteps", extra_class="center")
    return f"""<section class="card steps-card">
        <div class="steps-head"><b>{esc(t("first_steps"))}</b><span class="badge">{len(done)} / {total}</span>
          <button class="x" data-act="hideSteps" aria-label="{esc(t("steps_hide"))}">✕</button></div>
        <div class="bar"><i style="width:{len(done) / total * 100:.0f}%"></i></div>
        <div class="steps">{rows}</div>{finish}</section>"""


def ideas(c, kind, p):
    """新表單裡的點子,點一個就填好;清單開著、這件事還沒做過的時候才有。自己打了字就收起來,才不會一點就蓋掉
    Ideas in a new form: tapping one fills it in. Only while the list is open and this thing isn't done yet, and
    gone once the user has typed something, so a tap can't overwrite it."""
    options, chips = c.t("ideas")[kind], ""
    mine = {k: c.draft[k] for k in ("title", "amount", "body") if str(c.draft.get(k) or "").strip()}
    if p.get("id") or c.first_steps is None or kind in c.first_steps or (
            mine and not any(mine.items() <= idea.items() for idea in options)):
        return ""
    for idea in options:
        label = idea["title"] + (f' {dollars(idea["amount"])}' if "amount" in idea else "")
        chips += f'<button data-act="idea" data-arg="{esc(json.dumps(idea, ensure_ascii=False))}">{esc(label)}</button>'
    return f'<div class="ideas">{chips}</div>'


@screen("tutorialDone", tab="home")
def tutorial_done(c, p):
    """五件事都做完的畫面:列出做出來的東西;只是試試看的人可以一次刪掉
    The screen after all five things: lists what the user made; someone just trying it out can remove it at once."""
    t, done, data = c.t, c.first_steps or {}, c.data

    def record(step, records):
        """清單上這件事新增的那筆紀錄(已經刪掉就是 None)/ The record this step added (None if it's gone)."""
        return next((x for x in data[records] if x["id"] == done.get(step)), None)
    task, spent, entry = record("task", "tasks"), record("expense", "expenses"), record("journal", "journals")
    made = {"mood": moods.FACES.get(c.mood, c.mood or ""), "task": task["title"] if task else "",
            "expense": f'{spent["title"]} {dollars(spent["amount"])}' if spent else "",
            "journal": entry["title"] if entry else "", "look": c.settings["theme"].capitalize()}
    rows = "".join(step_row(c, step, True, made=made[step]) for step in db.FIRST_STEPS if step in done)
    remove = (f'<button class="undo" data-act="removeSteps">{esc(t("steps_remove"))}</button>'
              if task or spent or entry else "")
    return f"""<div class="screen tut-done">
      <div class="confetti">🎉 ✨ 🌷 ✨ 🎉</div>
      {panda_img("panda-leaves.png")}
      <h1>{esc(t("tut_done_title"))}</h1><p class="note">{esc(t("tut_done_sub"))}</p>
      <div class="card steps">{rows}</div>
      {primary(t("start_my_day"), "finishSteps")}{remove}</div>"""


# ================================================================= MODAL / TUTORIAL(確認視窗 / 教學)
# 確認視窗的種類 → (標題, 說明, 確認按鈕) 的翻譯 key
# Pop-up kind → translation keys for (title, text, confirm button)
MODALS = {
    "deleteTask": ("delete_task_q", "delete_task_text", "confirm_delete"),
    "deleteExpense": ("delete_expense_q", "delete_expense_text", "confirm_delete"),
    "deleteJournal": ("delete_journal_q", "delete_journal_text", "confirm_delete"),
    "deleteAll": ("delete_all_q", "delete_all_text", "confirm_delete"),
    "removeSteps": ("remove_steps_q", "remove_steps_text", "confirm_delete"),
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


# 帶著做的導覽:一次只亮一個地方,旁邊一張小卡片指著它,說一句話。亮著的都是真的,使用者自己按、自己填。
# 每件事 = (從哪個分頁開始, [(亮哪裡, 怎麼做), ...]);亮哪裡是 CSS 選擇器,{id} = 剛新增的那個任務
#   "tab" :點這個分頁(TUTORIAL 自動加在每件事的最前面;已經在那個分頁就跳過)
#   "tap" :按亮著的按鈕,成功了就到下一步
#   "fill":填好亮著的欄位,才能按「下一步」
#   "try" :隨便試,試完按「下一步」
# The guided tour: one thing lights up at a time and a small card points at it with one short sentence.
# Whatever is lit is real; the user presses it and fills it in themselves.
# Each thing = (the tab it starts on, [(what lights up, what to do), ...]); what lights up is a CSS selector,
# {id} = the task just added
#   "tab":  tap that tab (TUTORIAL puts this first for every thing; skipped if the user is already there)
#   "tap":  press the lit button; once it worked, on to the next step
#   "fill": fill in the lit fields; only then can Next be pressed
#   "try":  play with it, then press Next
FIELDS = ("#view .tut-fields", "fill")
TOURS = {
    "mood": ("home", [("#view .faces", "tap")]),
    "task": ("tasks", [("#view [data-act=newTask]", "tap"), FIELDS, ("#view [data-act=saveTask]", "tap"),
                       ("#view [data-act=toggleTask][data-arg='{id}']", "try")]),
    "expense": ("expense", [("#view [data-act=newExpense]", "tap"), FIELDS, ("#view [data-act=saveExpense]", "tap")]),
    "journal": ("journal", [("#view [data-act=newJournal]", "tap"), FIELDS, ("#view [data-act=saveJournal]", "tap")]),
    "look": ("settings", [("#view .theme-row", "try")]),
}
# 攤平成一張表,放在 #tutorial 的 data-steps 上給 app.js(見 shell)/ one flat list, on #tutorial's data-steps for app.js (see shell)
TUTORIAL = [{"item": item, "target": target, "done": done} for item, (tab, steps) in TOURS.items()
            for target, done in [(f"#tabs [data-tab={tab}]", "tab"), *steps]]


@screen("tutorial")
def tutorial_card(c, p):
    """導覽的小卡片:標題、一句話、五個勾、「下一步」(要自己按的步驟改成「點這裡」)。
    「晚點再做」隨時能按:燈關掉,人留在原地。lost = 畫面上找不到目標(例如被另一支手機刪掉),給「下一步」才不會卡住
    The tour's small card: title, one sentence, five ticks and Next (or "Tap it" when the user presses the lit
    thing itself). Later is always there: the light goes off and the user stays where they are. lost = the target
    isn't on the screen (e.g. another phone deleted it): show Next so nobody gets stuck."""
    i = p.get("step")
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(TUTORIAL):
        raise ValueError("Unknown tutorial step")
    t, step, done = c.t, TUTORIAL[i], c.first_steps or {}
    title, text = t("tut")[i]
    # 存檔前可以回到剛才的欄位去改 / before saving, Back returns to the fields for a change
    back = f'<button class="prev" data-tut="back">{esc(t("tut_back"))}</button>' if TUTORIAL[i - 1]["done"] == "fill" else ""
    if step["done"] in ("tab", "tap") and p.get("lost") is not True:
        forward = f'<span class="tap-hint"><span class="finger">👇</span> {esc(t("tut_tap"))}</span>'
    else:
        # 這件事的最後一步,而且其他四件都做好了 → 「完成」/ this thing's last step with the other four done → "Done"
        last = TUTORIAL[(i + 1) % len(TUTORIAL)]["item"] != step["item"] and {*done, step["item"]} == {*db.FIRST_STEPS}
        forward = f'<button class="next" data-tut="next">{esc(t("tut_done") if last else t("tut_next"))}</button>'
    ticks = "".join(f'<i class="{"ok" if x in done else "on" if x == step["item"] else ""}">{CHECK_MARK if x in done else ""}</i>'
                    for x in db.FIRST_STEPS)
    return (f'<div class="h"><b>{esc(title)}</b><button class="later" data-tut="later">{esc(t("tut_later"))}</button></div>'
            f'<p>{nl(text)}</p><div class="acts"><span class="ticks" aria-hidden="true">{ticks}</span>{back}{forward}</div>')
