"""Home 分頁。
Home tab."""

import db

from .ui import (IMG, NARROW, cat_parts, check_box, dollars, donut, esc, fluid, fmt_date, money_fit, period_label,
    pressed, screen)

# Expense 小卡在最窄畫面(NARROW)時的寬度(px):(畫面 - 左右邊距 36 - 兩張卡中間 13) / 2 - 卡片邊框與內距 20
# The Expense mini card's inner width on the narrowest screen (px):
# (screen - side padding 36 - 13 gap between the cards) / 2 - card border and padding 20
CARD_IN = (NARROW - 36 - 13) // 2 - 20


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

    # Expense 小卡:目前期間的總花費 + 有花錢的類別(最多四個)
    # Expense mini card: period total + the categories with spending (at most 4)
    period = c.home_period
    s = data["summary"][period]
    # 只留這段時間有花錢的類別($0 的內建類別不列出)
    # Keep only categories with spending in this period (a $0 built-in one is left out)
    parts = [x for x in cat_parts(c, s["categories"]) if x["value"] > 0]
    # 圖例:類別名稱太長就用 …,金額先縮小字體、真的放不下才用簡短寫法
    # Legend: a long category name gets "…"; the amount shrinks first and is shortened only if it can't fit
    legend = ""
    for x in parts[:4]:
        # 金額的位置:卡片寬 - 圖示 18 - 圓點 5 - 三個間隔 18 - 留給名稱至少 30
        # Room for the amount: card width - icon 18 - dot 5 - three gaps 18 - at least 30 for the name
        amt = money_fit(x["value"], t.lang, base=12, box=CARD_IN - 18 - 5 - 18 - 30, low=9)
        legend += (f'<div class="r">{c.exp_icon_html(x["key"], 18)}'
                   f'<i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
                   f'<span class="n">{esc(c.cat(x["key"]))}</span>'
                   f'<b style="font-size:{amt.px}px">{amt.text}</b></div>')
    # 這段時間完全沒花錢:改成一句簡短的提示 / nothing spent in this period: one short friendly line instead
    if not parts:
        legend = f'<p class="mini-empty">{esc(t("no_spending_yet"))}</p>'
    badge = period_label(t, period)
    total_label = t("todays_total") if period == "day" else t("period_total", t(period))
    # 總金額:放在甜甜圈(59)左邊,間隔 4;字體跟著卡片寬度變(fluid)。
    # 最窄的畫面縮到 10px 還放得下就顯示完整數字,放不下才用簡短寫法
    # The total: left of the donut (59) with a 4px gap; its font follows the card's width (fluid).
    # The full number is shown whenever it fits at 10px on the narrowest screen, otherwise the short form
    total = money_fit(s["expense"], t.lang, base=27, box=CARD_IN - 59 - 4, low=10)
    # 甜甜圈中間的洞大約 34px 寬;旁邊已經有完整金額,所以這裡不用很小的字,放不下就用簡短寫法
    # The hole in the donut is about 34px wide; the full amount is already right next to it,
    # so no tiny text here: if it doesn't fit at 10px it uses the short form
    mid = money_fit(s["expense"], t.lang, base=11, box=34, low=10, prefix="")
    center = (f'<b style="font:700 {mid.px}px var(--font)">{mid.text}</b>'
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
          <div class="mini-total"><span class="fitbox"><b class="num" title="{dollars(s["expense"])}" style="font-weight:700;font-size:{fluid(total.text, 27)}">{total.text}</b></span>{donut(59, 10, parts, center)}</div>
          <div class="mini-legend">{legend}</div>
        </div>
      </div></div>"""
