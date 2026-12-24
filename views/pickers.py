"""共用的選擇畫面:類別清單、月曆(任務 / 支出 / 日記都會用到)。
Shared picker screens: the category list and the month calendar (used by tasks,
expenses and journals)."""

import calendar
from datetime import date

import categories as cats
import moods

from .ui import esc, fmt_date, month_name, pressed, screen, title_row


# 選擇清單的種類 → (草稿裡要填的欄位, 標題, 產生選項的函式)
# Picker kind → (draft field it fills, title key, function that returns the options)
PICKERS = {
    "taskCategory": ("category", "task_category_title", lambda c: cats.task_options(c.task_custom)),
    "expenseCategory": ("category", "expense_category_title", lambda c: c.cats.options(c.draft.get("kind"))),
}


# 類別清單亮它的表單所在的分頁 / the category list lights up the tab of the form it came from
@screen("pick", tab=lambda p: "expense" if p.get("kind") == "expenseCategory" else "tasks")
def pick(c, p):
    """選項清單(設計稿:任務類別 / 支出類別)
    A list of options (in the design: task category / expense category).
    Tapping one runs "pickValue" in app.js, which writes it into the draft and goes back."""
    field, title, options = PICKERS.get(p.get("kind"), PICKERS["taskCategory"])
    current = c.draft.get(field)
    items = "".join(
        f'<button class="option" data-act="pickValue" data-arg="{esc(o)}" aria-pressed="{pressed(o == current)}">'
        f'{esc(c.cat(o))}</button>' for o in options(c))
    # 支出 / 任務類別:清單下面可以直接新增自己的類別(把 Others 再分細),新增後馬上選它
    # Expense / task categories: add your own right under the list (to split up Others); it's picked right away
    # 新增那一列就像清單的最後一項(虛線框 + ＋),一眼就看得到
    # The add row looks like the list's last item (dashed box + "＋"), so it's easy to spot
    add = ""
    if (p.get("kind") == "taskCategory" or
            (p.get("kind") == "expenseCategory" and c.draft.get("kind") != "income")):
        add = (f'<div class="add-option"><label class="add-label" for="category-input">'
               f'<span class="plus">＋</span>{esc(c.t("new_category"))}</label>'
               f'<div class="add-row"><input id="category-input" maxlength="20" '
               f'placeholder="{esc(c.t("task_category_ph" if p.get("kind") == "taskCategory" else "category_ph"))}"><button data-act="addCategory" data-arg="pick">'
               f'{esc(c.t("add"))}</button></div></div>')
    return (f'<div class="screen">{title_row(c.t(title), c.t.lang == "zh")}'
            f'<p class="note" style="margin-top:28px">{esc(c.t("pick_one"))}</p>'
            f'<div class="options">{items}{add}</div></div>')


# 從日記表單打開就亮 Journal,從首頁打開就亮 Home / lights up Journal from the journal form, Home from Home
@screen("moodPick", tab=lambda p: "journal" if p.get("kind") == "journal" else "home")
def mood_pick(c, p):
    """更多心情:四組 emoji,或自己用鍵盤打一個。typed = app.js 請 Python 檢查的 emoji(不行就 ValueError)
    More moods: four groups of emojis, or type your own with the keyboard.
    typed = an emoji app.js wants Python to check (ValueError if it can't be used)."""
    if p.get("typed") is not None:
        moods.check(p["typed"])
    t = c.t
    current = c.draft.get("mood") if p.get("kind") == "journal" else c.mood
    # 自己打的 emoji(不在下面的清單裡)先填進輸入框 / an emoji typed earlier (not on the list) is filled in
    listed = [e for emojis in moods.GROUPS.values() for e in emojis]
    own = current if current and current not in listed and current not in moods.BASE else ""
    groups = "".join(
        f'<h2 class="mood-group">{esc(t("mood_groups")[name])}</h2><div class="mood-grid">' + "".join(
            f'<button data-act="setMood" data-arg="{e}" aria-pressed="{pressed(e == current)}">{e}</button>'
            for e in emojis) + "</div>" for name, emojis in moods.GROUPS.items())
    return f"""<div class="screen">{title_row(t("more_moods"), t.lang == "zh")}
      <label class="field-label" for="mood-input">{esc(t("mood_own"))}</label>
      <div class="tag-custom" style="margin-top:0"><input class="box" id="mood-input" maxlength="{moods.MAX_CHARS}" autocomplete="off"
        value="{esc(own)}" placeholder="{esc(t("mood_own_ph"))}"><button data-act="typedMood">{esc(t("mood_use"))}</button></div>
      {groups}</div>"""


@screen("calendar")
def calendar_screen(c, p):
    """月曆(設計稿:Calendar / Expense calendar),有紀錄的日子下方有小圓點
    Month calendar (in the design: Calendar / Expense calendar); days with records get a dot."""
    t = c.t
    is_exp = p.get("kind") == "expense"
    ym = c.cal_month                                               # "YYYY-MM"
    year, month = int(ym[:4]), int(ym[5:7])
    first_weekday = (date(year, month, 1).weekday() + 1) % 7      # 1 號是星期幾,0 = 星期日 / weekday of the 1st, 0 = Sunday
    days_in = calendar.monthrange(year, month)[1]                 # 這個月幾天 / days in this month
    # 每天有幾筆紀錄 / how many records each day has
    counts = {}
    for item in c.data["expenses"] if is_exp else c.data["journals"]:
        if item["date"].startswith(ym):
            counts[item["date"]] = counts.get(item["date"], 0) + 1

    # 格子:第一列是星期,再補空格讓 1 號對到正確的星期,最後是每一天
    # Grid cells: weekday names first, then blanks so the 1st lands on the right weekday, then each day
    cells = ["".join(f'<div class="dow">{w}</div>' for w in t("weekdays"))]
    cells += ["<div></div>"] * first_weekday
    for d in range(1, days_in + 1):
        ds = f"{ym}-{d:02d}"
        cls = " ".join(x for x in ("sel" if ds == c.cal_sel else "", "today" if ds == c.day else "") if x)
        dot = '<span class="dot"></span>' if ds in counts else ""
        cells.append(f'<button class="cal-day {cls}" data-act="calPick" data-arg="{ds}">{d}{dot}</button>')

    sel = c.cal_sel
    n = counts.get(sel, 0) if sel.startswith(ym) else 0
    info = t("expense_on_day", int(sel[8:]), n) if is_exp else t("journal_on_day", int(sel[8:]), n)
    hint = t("expense_on_day_hint") if is_exp else t("journal_on_day_hint")
    return f"""<div class="screen">{title_row(t("expense_calendar") if is_exp else t("calendar_title"))}
      <div class="cal-title"><button data-act="calMonth" data-arg="-1" aria-label="{esc(t("prev_month"))}">‹</button>{month_name(ym)} {year}<button data-act="calMonth" data-arg="1" aria-label="{esc(t("next_month"))}">›</button></div>
      <p class="note" style="text-align:center;margin:0">{esc(t("expense_cal_sub") if is_exp else t("calendar_sub"))}</p>
      <div class="cal-grid">{"".join(cells)}</div>
      <div class="cal-info"><b>{esc(info)}</b><div class="note">{esc(hint)}</div>
        <button class="btn primary" style="margin-top:12px" data-act="calOpen" data-arg="{"expense" if is_exp else "journal"}">{fmt_date(sel)} →</button></div></div>"""
