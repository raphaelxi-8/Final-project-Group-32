"""Check List 分頁:任務清單與任務表單。"""

import categories as cats
import db

from .ui import (CHECK_MARK, IMG, TRASH_ICON, Form, check_box, esc, fmt_date, form, next_step, nl, pressed,
    primary, screen, task_icon, title_row)


# ================================================================= CHECK LIST
@screen("tasks", tab="tasks")
def tasks_screen(c, p):
    """Check List 分頁:日期切換、完成進度、類別篩選、未完成 / 已完成任務"""
    t, date_, cat = c.t, c.cl_date, c.cl_cat
    day_tasks = [x for x in c.data["tasks"] if x["date"] == date_]
    done = sum(1 for x in day_tasks if x["done"])
    left = len(day_tasks) - done

    def in_cat(x, k):
        return k == "all" or x["category"] == k or cats.task_key(x["category"]) == k

    shown = [x for x in day_tasks if in_cat(x, cat)]
    if not day_tasks:
        enc = t("encourage_empty")
    elif not left:
        enc = t("encourage_done")
    else:
        enc = t("encourage_n", left)

    chips = []
    for k, icon in [("all", "icon-all.svg"), ("Study", "icon-study.svg"), ("Life", "icon-life.svg"),
                    ("Health", "icon-health.svg"), ("Others", "icon-others.svg")]:
        n = sum(1 for x in day_tasks if not x["done"] and in_cat(x, k))
        count = f'<i class="count">{n}</i>' if n else ""
        chips.append(f'<button class="chip5" data-act="clCat" data-arg="{k}" aria-pressed="{pressed(cat == k)}">'
                     f'{count}<img class="ico" src="{IMG}{icon}" alt="">{esc(t(k))}</button>')

    def pill(category):
        return f"var(--pill-{cats.task_key(category).lower()})"

    def row(x):
        when = x["start"] + ("–" + x["end"] if x["end"] else "") if x["start"] else ""
        sub = f"{esc(when)} · {esc(c.cat(x['category']))}" if when else esc(c.cat(x["category"]))
        return f"""
      <div class="list-row task-row {"done" if x["done"] else ""}">
        <button data-act="toggleTask" data-arg="{x["id"]}" aria-label="{esc(t("done"))}">{check_box(x["done"])}</button>
        <button class="row-main" data-act="editTask" data-arg="{x["id"]}">
          <img class="cat-ico" src="{task_icon(x["category"])}" alt="">
          <span class="row-text"><span class="t">{esc(x["title"])}</span><span class="s">{sub}</span></span>
          <span class="pill" style="background:{pill(x["category"])}">{esc(c.cat(x["category"]))}</span></button>
        <button class="trash" data-act="deleteTaskRow" data-arg="{x["id"]}" aria-label="{esc(t("delete"))}">{TRASH_ICON}</button>
      </div>"""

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
        body = f"""<div class="state" style="padding-top:20px">
          <img class="panda" style="margin-bottom:16px" src="{IMG}panda-small.png" alt="">
          <h2 style="font-size:22px;margin-bottom:10px">{esc(t("empty_tasks_title"))}</h2>
          <p style="margin-bottom:24px">{esc(t("empty_tasks_text"))}</p>
          <button class="btn primary center" data-act="newTask">＋ {esc(t("add_first_task"))}</button></div>"""
    else:
        todo_html = f'<div class="list-card">{todo_rows}</div>' if todo_rows else ""
        if not shown:
            todo_html = f'<div class="list-card"><p class="empty-msg">{esc(t("no_tasks_in_cat"))}</p></div>'
        body = (f'<div class="chips5">{"".join(chips)}</div>{banner}{todo_html}{done_html}'
                f'<button class="btn primary big" style="margin-top:18px" data-act="newTask">'
                f'＋&nbsp; {esc(t("add_task"))}</button>')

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
        <img class="panda" src="{IMG}panda-leaves.png" alt="">
        <div class="bar"><i style="width:{width:.0f}%"></i></div>
      </div>
      <div class="cl-body">{body}</div>
    </section></div>"""


@screen("taskForm", tab="tasks", form=True)
def task_form(c, p):
    """新增 / 編輯任務的表單(有 id 就是編輯,多一個刪除按鈕)"""
    t, d = c.t, c.draft
    delete = (f'<button class="btn danger" data-act="deleteTask">{esc(t("delete_task"))}</button>'
              if p.get("id") else "")
    return f"""<div class="screen"><div class="form-card">
      {title_row(t("edit_task_title") if p.get("id") else t("new_task_title"))}
      <p class="note" style="margin:6px 0 0">{esc(t("task_form_note"))}</p>
      <label class="field-label">{esc(t("task_name"))}</label>
      <label class="row-input tut-name"><input data-bind="title" maxlength="80" value="{esc(d.get("title"))}" placeholder="{esc(t("task_name_ph"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("date"))}</label>
      <label class="row-input"><input type="date" data-bind="date" value="{esc(d.get("date"))}"><span class="chev">›</span></label>
      <div class="two-col">
        <div><label class="field-label">{esc(t("start_time"))}</label>
          <label class="row-input"><input type="time" data-bind="start" value="{esc(d.get("start"))}"></label></div>
        <div><label class="field-label">{esc(t("end_time"))}</label>
          <label class="row-input"><input type="time" data-bind="end" value="{esc(d.get("end"))}"></label></div>
      </div>
      <label class="field-label">{esc(t("category"))}</label>
      <button class="row-input" data-act="pick" data-arg="taskCategory"><img class="cat-ico" style="width:22px;height:22px" src="{task_icon(d.get("category", ""))}" alt="">{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="300" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_task"), "saveTask", extra_class="center")}{delete}</div></div></div>"""


@form
class TaskForm(Form):
    """任務表單:草稿、存檔、存完回到 Check List 並切到那個任務的日期"""
    kind, tab, records = "task", "tasks", "tasks"
    fields = ("title", "date", "start", "end", "category", "note")

    def draft(self, c, record):
        if record:
            return {k: record[k] for k in self.fields}
        # 新任務:預設是 Check List 正在看的那天
        return {"title": "", "date": c.cl_date, "start": "", "end": "", "category": "Study", "note": ""}

    def save(self, item_id, payload):
        return db.update_task(item_id, payload) if item_id else db.add_task(payload)

    def delete(self, item_id):
        db.delete_task(item_id)

    def after_save(self, c, item_id, saved):
        return next_step(self.tab, "task_updated" if item_id else "task_added", ui={"cl": {"date": saved["date"]}})
