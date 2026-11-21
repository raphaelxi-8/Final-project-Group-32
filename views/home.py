"""Home 分頁。
Home tab."""

import db

from .ui import (IMG, cat_parts, check_box, dollars, donut, esc, fit, fmt_date, period_label, pressed, screen,
    short)


# ================================================================= HOME
@screen("home", tab="home")
def home(c, p):
    """Home 分頁:日期、今日心情、日記照片、今天的任務、花費小卡
    Home tab: date, today's mood, journal photo, today's tasks, spending card."""
    t, data, day = c.t, c.data, c.day
    # 四個心情按鈕 / the four mood buttons
    moods = "".join(
        f'<button class="mood-btn" data-act="mood" data-arg="{m}" aria-pressed="{pressed(c.mood == m)}" '
        f'aria-label="{esc(t("moods")[m])}"><img class="ico" src="{IMG}mood-{m}.svg" alt=""></button>'
        for m in db.MOODS)

    # 照片卡片:今天的日記;今天沒有就用最新的一篇
    # Photo card: today's journal entry; if there's none today, the newest one
    journal = next((j for j in data["journals"] if j["date"] == day), None) or \
        (data["journals"][0] if data["journals"] else None)
    change = (f'<button class="photo-chip" data-act="changePhoto" data-arg="{journal["id"] if journal else ""}">'
              f'📷 {esc(t("change_photo"))}</button>')
    if journal and journal["photo_url"]:
        photo = (f'<img src="{esc(journal["photo_url"])}" alt="">'
                 f'<span class="sticky-note"><span class="txt">{esc(journal["title"])}</span>'
                 f'<span class="more">{esc(t("read_journal"))}</span></span>')
    else:
        photo = f'<img src="{IMG}home-photo.png" alt="">'
    photo_act = f'data-act="openJournal" data-arg="{journal["id"]}"' if journal else 'data-act="newJournal"'

    # Check List 小卡:今天的任務與還沒完成的數量
    # Check List mini card: today's tasks and how many are still to do
    tasks = [x for x in data["tasks"] if x["date"] == day]
    todo = sum(1 for x in tasks if not x["done"])
    if tasks:
        task_rows = "".join(
            f'<div class="mini-task {"done" if x["done"] else ""}">'
            f'<button data-act="toggleTask" data-arg="{x["id"]}" aria-label="{esc(t("done"))}">'
            f'{check_box(x["done"], True)}</button><span class="t">{esc(x["title"])}</span></div>'
            for x in tasks)
    else:
        task_rows = f'<p class="note" style="margin:8px 0">{esc(t("no_tasks_today"))}</p>'

    # Expense 小卡:目前期間的總花費 + 前四個類別 / Expense mini card: period total + first 4 categories
    period = c.home_period
    s = data["summary"][period]
    parts = cat_parts(c, s["categories"])[:4]
    legend = "".join(
        f'<div class="r">{c.exp_icon_html(x["key"], 18)}'
        f'<i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'<span class="n">{esc(c.cat(x["key"]))}</span><b>$</b>'
        f'<b style="min-width:34px;text-align:right">{short(x["value"], t.lang)}</b></div>' for x in parts)
    badge = period_label(t, period)
    total_label = t("todays_total") if period == "day" else t("period_total", t(period))
    mini_total = "$" + short(s["expense"], t.lang)
    center_num = short(s["expense"], t.lang)
    center = (f'<b style="font:700 {fit(center_num, 11, 34)}px var(--font)">{center_num}</b>'
              f'<small style="font-size:8px;color:var(--muted)">{esc(t("total"))}</small>')

    return f"""<div class="screen tight">
      <section class="card home-card">
        <button class="date-pill" data-act="openCalendar" data-arg="journal">
          <img class="ico" src="{IMG}icon-calendar.svg" alt="">{fmt_date(day)}&nbsp;&nbsp;&nbsp;{c.wd(day)}</button>
        <div class="mood-row"><span class="label"><img class="ico" src="{IMG}icon-mood.svg" alt="">{esc(t("today_mood"))}</span>{moods}</div>
        <div class="photo-card" role="link" tabindex="0" {photo_act}>{photo}{change}</div>
      </section>
      <div class="home-grid">
        <div class="card mini-card" data-act="tab" data-arg="tasks" role="link" tabindex="0">
          <div class="mini-head"><img class="ico" src="{IMG}icon-checklist.svg" alt=""><span class="hand">Check List</span><span class="badge">{esc(t("to_do"))} {todo}</span></div>
          <div class="mini-tasks">{task_rows}</div>
          <div class="mini-foot"><img src="{IMG}paw.png" alt=""><img src="{IMG}leaves.png" alt=""></div>
        </div>
        <div class="card mini-card" data-act="tab" data-arg="expense" role="link" tabindex="0">
          <div class="mini-head"><img class="ico" src="{IMG}icon-expense.svg" alt=""><span class="hand">Expense</span>
            <button class="badge" data-act="homePeriod">{esc(badge)}⌄</button></div>
          <div class="note" style="font:400 11px var(--font);margin-top:4px">{esc(total_label)}</div>
          <div class="mini-total"><b class="num" title="{dollars(s["expense"])}" style="font:700 {fit(mini_total, 27, 78)}px var(--font)">{mini_total}</b>{donut(59, 10, parts, center)}</div>
          <div class="mini-legend">{legend}</div>
        </div>
      </div></div>"""
