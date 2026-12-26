"""Check List 分頁:任務清單與任務表單。
Check List tab: the task list and the task form.

每個畫面函式收到 c(Ctx:資料、翻譯、介面狀態)與 p(參數),回傳一段 HTML 字串。
Every screen function gets c (Ctx: data, translations, UI state) and p (params) and
returns a string of HTML."""

import categories as cats
import db

from . import panda
from .icons import cat_glyph
from .onboarding import ideas
from .ui import (CHECK_MARK, IMG, TRASH_ICON, Ctx, Form, check_box, esc, fmt_date, form, next_step, nl,
    panda_img, pressed, primary, screen, title_row)


# ================================================================= CHECK LIST
@screen("tasks", tab="tasks")
def tasks_screen(c, p):
    """Check List 分頁:日期切換、完成進度、類別篩選、未完成 / 已完成任務
    Check List tab: day switcher, progress, category filter, to-do / done tasks."""
    t, date_, cat = c.t, c.cl_date, c.cl_cat
    # 這天的任務、完成幾個、還剩幾個 / this day's tasks, how many are done, how many are left
    day_tasks = [x for x in c.data["tasks"] if x["date"] == date_]
    done = sum(1 for x in day_tasks if x["done"])
    left = len(day_tasks) - done

    def in_cat(x, k):
        """任務 x 是否符合篩選值 k(cats.ALL = 全部)/ Does task x match filter value k (cats.ALL = every task)?"""
        return k == cats.ALL or cats.filter_value(cats.task_key(x["category"], c.task_custom)) == k

    shown = [x for x in day_tasks if in_cat(x, cat)]
    # 進度卡上的鼓勵文字 / the encouraging text on the progress card
    if not day_tasks:
        enc = t("encourage_empty")
    elif not left:
        enc = t("encourage_done")
    else:
        enc = t("encourage_n", left)

    # 類別篩選按鈕,右上角的數字 = 這個類別還沒完成的任務數。
    # 內建三類 + 自訂類別,最後是「＋ 新增」(不放 Others,讓「新增」看得到)
    # Category filter chips; the little number = unfinished tasks in that category.
    # The 3 built-in + the user's own, then "+ Add" (no Others chip, so "+ Add" stays in view)
    chips = []
    # 每格 = (篩選值, 顯示的文字, 圖示);「全部」是固定文字,其他是類別名稱
    # Each chip = (filter value, text, icon); "All" is a fixed text, the others are category names
    chip_icons = [(cats.ALL, t("all"), f'<img class="ico" src="{IMG}icon-all.svg" alt="">')]
    chip_icons += [(k, c.cat(k), cat_glyph(k)) for k in cats.TASK[:-1]]
    chip_icons += [(cats.filter_value(name), c.cat(name), c.own_chip_icon("task", name)) for name in c.task_custom]
    for k, label, icon in chip_icons:
        n = sum(1 for x in day_tasks if not x["done"] and in_cat(x, k))
        count = f'<i class="count">{n}</i>' if n else ""
        chips.append(f'<button class="chip5" data-act="clCat" data-arg="{esc(k)}" aria-pressed="{pressed(cat == k)}">'
                     f'{count}{icon}<span class="lbl">{esc(label)}</span></button>')
    add_chip = (f'<button class="chip5 add" data-act="openCats" data-arg="task"><span class="plus">＋</span>'
                f'<span class="lbl">{esc(t("add_category"))}</span></button>')
    # 沒有自訂類別:剛好五格。有自訂類別:類別可以左右滑,「＋ 新增」固定在最右邊(和 Expense 一樣)
    # No custom ones: exactly five columns. With custom ones the chips scroll sideways and
    # "+ Add" is pinned at the right end (same as Expense)
    if c.task_custom:
        chip_html = f'<div class="chips-row"><div class="chips-scroll">{"".join(chips)}</div>{add_chip}</div>'
    else:
        chip_html = f'<div class="chips5">{"".join(chips)}{add_chip}</div>'

    def pill(category):
        """類別標籤的底色(CSS 變數)/ The category label's background colour (a CSS variable)."""
        look = c.look("task", category) if category in c.task_custom else None
        return f"var(--pick-{look['color']})" if look else f"var(--pill-{cats.task_key(category).lower()})"

    def row(x):
        """一個任務的一列:勾選框、名稱與時間、類別標籤、垃圾桶
        One task row: tick box, name and time, category label, bin button."""
        # 有開始時間才顯示時間,例如 "09:00–10:00";類別已經在右邊的標籤上,不再重複
        # Show a time only if there's a start time, e.g. "09:00–10:00"; the pill already shows the category
        when = x["start"] + ("–" + x["end"] if x["end"] else "") if x["start"] else ""
        sub = f'<span class="s">{esc(when)}</span>' if when else ""
        return f"""
      <div class="list-row task-row {"done" if x["done"] else ""}">
        <button data-act="toggleTask" data-arg="{x["id"]}" aria-label="{esc(t("done"))}">{check_box(x["done"])}</button>
        <button class="row-main" data-act="editTask" data-arg="{x["id"]}">
          {c.task_icon_html(x["category"])}
          <span class="row-text"><span class="t">{esc(x["title"])}</span>{sub}</span>
          <span class="pill" title="{esc(c.cat(x["category"]))}" style="background:{pill(x["category"])}">{esc(c.cat(x["category"]))}</span></button>
        <button class="trash" data-act="deleteTaskRow" data-arg="{x["id"]}" aria-label="{esc(t("delete"))}">{TRASH_ICON}</button>
      </div>"""

    # 未完成的放上面;已完成的放在可以收合的「已完成」卡片裡
    # Unfinished tasks go on top; done ones go in a "Done" card that can fold away
    todo_rows = "".join(row(x) for x in shown if not x["done"])
    done_rows = [x for x in shown if x["done"]]
    if done_rows:
        chev = "⌃" if c.cl_show_done else "⌄"
        done_html = (f'<div class="list-card done-card"><button class="done-head" data-act="clToggleDone">'
                     f'{CHECK_MARK} {esc(t("done_section", len(done_rows)))}<span class="chev">{chev}</span></button>'
                     f'{"".join(row(x) for x in done_rows) if c.cl_show_done else ""}</div>')
    else:
        done_html = ""
    banner = f'<div class="banner">{esc(t("all_done_banner"))}</div>' if day_tasks and not left else ""

    if not day_tasks:
        # 這天沒有任務:熊貓 + 「新增第一個任務」/ no tasks that day: panda + "Add your first task"
        body = f"""<div class="state" style="padding-top:20px">
          {panda_img(style="margin-bottom:16px")}
          <h2 style="font-size:22px;margin-bottom:10px">{esc(t("empty_tasks_title"))}</h2>
          <p style="margin-bottom:24px">{esc(t("empty_tasks_text"))}</p>
          <button class="btn primary center" data-act="newTask">＋ {esc(t("add_first_task"))}</button></div>"""
    else:
        todo_html = f'<div class="list-card">{todo_rows}</div>' if todo_rows else ""
        if not shown:
            todo_html = f'<div class="list-card"><p class="empty-msg">{esc(t("no_tasks_in_cat"))}</p></div>'
        body = (f'{chip_html}{banner}{todo_html}{done_html}'
                f'<button class="btn primary big add-sticky" style="margin-top:18px" data-act="newTask">'
                f'＋&nbsp; {esc(t("add_task"))}</button>')

    # 進度條寬度(%)/ progress bar width (%)
    width = done / len(day_tasks) * 100 if day_tasks else 0
    return f"""<div class="screen tight"><section class="cl-card">
      <div class="cl-head"><span class="sq"><img class="ico" src="{IMG}icon-checklist-title.svg" alt=""></span>
        <div><h1>Check List</h1><div class="subtitle" style="margin:0">{esc(t("checklist_sub"))}</div></div></div>
      <div class="date-nav">
        <button class="arrow" data-act="clDay" data-arg="-1" aria-label="{esc(t("prev_day"))}">‹</button>
        <label class="mid">{fmt_date(date_)}&nbsp;&nbsp;&nbsp;{c.wd(date_)}<input type="date" value="{date_}" data-change="clDate"></label>
        <button class="arrow" data-act="clDay" data-arg="1" aria-label="{esc(t("next_day"))}">›</button>
      </div>
      <div class="progress-card">
        <div class="num">{done}<span>/</span>{len(day_tasks)}</div>
        <div class="note" style="color:var(--muted);margin-top:4px">{esc(t("tasks"))}</div>
        <div class="enc">{nl(enc)}</div>
        {panda_img("panda-leaves.png")}
        <div class="bar"><i style="width:{width:.0f}%"></i></div>
      </div>
      <div class="cl-body">{body}</div>
    </section></div>"""


@screen("taskCategories", tab="tasks")
def task_categories(c, p):
    """管理自訂任務類別(和支出的一樣,只是內建類別與顏色不同)
    Manage custom task categories (like the expense one, with task built-ins and colours)."""
    t = c.t
    rows = "".join(
        f'<div class="list-row"><button class="row-main" data-act="editCat" data-arg="{esc(name)}">{c.task_icon_html(name)}'
        f'<span style="flex:1">{esc(name)}</span><span class="chev">›</span></button>'
        f'<button class="trash" data-act="removeCategory" data-arg="{esc(name)}" aria-label="{esc(t("remove"))}">{TRASH_ICON}</button></div>'
        for name in c.task_custom) or f'<p class="empty-msg">{esc(t("no_custom"))}</p>'
    builtin = "".join(f'<span class="pill" style="background:var(--pill-{k.lower()})">{esc(c.cat(k))}</span>' for k in cats.TASK)
    return f"""<div class="screen"><div class="form-card">{title_row(t("task_categories_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 10px">{nl(t("task_categories_sub"))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">{builtin}</div>
      <div class="list-card">{rows}</div>
      <div class="form-actions" style="margin-top:20px">{primary("＋ " + t("new_category"), "newCat", extra_class="center")}</div></div></div>"""


@screen("taskForm", tab="tasks", form=True)
def task_form(c, p):
    """新增 / 編輯任務的表單(有 id 就是編輯,多一個刪除按鈕)
    The add / edit task form (an id means editing, which adds a delete button).
    Inputs with data-bind="x" are copied into draft["x"] by app.js as you type."""
    t, d = c.t, c.draft
    delete = (f'<button class="btn danger" data-act="deleteTask">{esc(t("delete_task"))}</button>'
              if p.get("id") else "")
    # 「提醒我」只在有開始時間時出現(開始前 30 分鐘通知)
    # "Remind me" only shows once there's a start time (pings 30 min before it)
    remind = ""
    # 新任務只能選今天或以後;編輯舊任務不限制,過去的任務也能改
    # A new task can only pick today or later; editing has no limit, so past tasks stay editable
    min_date = "" if p.get("id") else f' min="{db.today()}"'
    if d.get("start"):
        remind = (f'<button class="row-input switch-row" data-act="tRemind">'
                  f'<span style="flex:1"><b>{esc(t("remind_me"))}</b><small>{esc(t("remind_hint"))}</small></span>'
                  f'<span class="switch" role="switch" aria-checked="{pressed(bool(d.get("remind")))}"><i></i></span></button>')
    return f"""<div class="screen"><div class="form-card">
      {title_row(t("edit_task_title") if p.get("id") else t("new_task_title"))}
      <p class="note" style="margin:6px 0 0">{esc(t("task_form_note"))}</p>
      <div class="tut-fields"><label class="field-label">{esc(t("task_name"))}</label>
        <label class="row-input"><input data-bind="title" maxlength="80" value="{esc(d.get("title"))}" placeholder="{esc(t("task_name_ph"))}"><span class="chev">›</span></label>{ideas(c, "task", p)}</div>
      <label class="field-label">{esc(t("date"))}</label>
      <label class="row-input"><input type="date" data-bind="date"{min_date} value="{esc(d.get("date"))}"><span class="chev">›</span></label>
      <div class="two-col">
        <div><label class="field-label">{esc(t("start_time"))}</label>
          <label class="row-input"><input type="time" data-bind="start" value="{esc(d.get("start"))}"></label></div>
        <div><label class="field-label">{esc(t("end_time"))}</label>
          <label class="row-input"><input type="time" data-bind="end" value="{esc(d.get("end"))}"></label></div>
      </div>
      {remind}
      <label class="field-label">{esc(t("category"))}</label>
      <button class="row-input" data-act="pick" data-arg="taskCategory">{c.task_icon_html(d.get("category", ""), 22)}{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="300" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_task"), "saveTask", extra_class="center")}{delete}</div></div></div>"""


@form
class TaskForm(Form):
    """任務表單:草稿、存檔、存完回到 Check List 並切到那個任務的日期
    Task form: draft, save, then go back to Check List on that task's date."""
    kind, tab, records = "task", "tasks", "tasks"
    fields = ("title", "date", "start", "end", "category", "note", "remind")

    def draft(self, c, record):
        """表單一開始的內容 / Starting form values."""
        if record:
            return {k: record[k] for k in self.fields}
        # 新任務:預設是 Check List 正在看的那天;那天已經過去就用今天
        # New task: defaults to the day Check List is showing, or today if that day is past
        return {"title": "", "date": max(c.cl_date, db.today()), "start": "", "end": "", "category": "Study", "note": "",
                "remind": False}

    def save(self, item_id, payload):
        """有 id 就更新,沒有就新增 / Update if there's an id, otherwise add."""
        return db.update_task(item_id, payload) if item_id else db.add_task(payload)

    def delete(self, item_id):
        db.delete_task(item_id)

    def after_save(self, c, item_id, saved):
        """回到 Check List,切到存好的那天,並顯示「已新增 / 已更新」
        Back to Check List on the saved day, with an "added / updated" toast."""
        return next_step(self.tab, "task_updated" if item_id else "task_added", ui={"cl": {"date": saved["date"]}},
                         cheer=panda.cheer(c, "task"))


def toggle_task(task_id, ui=None):
    """/ui/toggle:勾選 / 取消勾選任務。變成完成時熊貓會加油;
    那天的任務因此全部完成的話,就是大慶祝(big)。
    /ui/toggle: tick or untick a task. When it becomes done the panda cheers; if that
    makes every task on that day done, it's the big celebration."""
    saved = db.toggle_task(task_id)
    if not saved["done"]:
        return {"task": saved, "cheer": None, "toast": None}
    c = Ctx(ui, None)
    day_done = all(t["done"] for t in db.list_tasks() if t["date"] == saved["date"])
    return {"task": saved, "cheer": panda.cheer(c, "day_done" if day_done else "task_done", big=day_done),
            "toast": ["task_done", {}]}
