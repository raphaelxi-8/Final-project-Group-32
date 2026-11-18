"""Trackly 畫面:用 Python 產生每個畫面的 HTML(依照 Figma 設計稿)。

流程:手機上的 app.js 送出「要看哪個畫面 + 目前的篩選/草稿」到 /ui/render,
這裡讀資料庫、計算統計,回傳畫好的 HTML。按鈕上的 data-act="..." 由 app.js 處理。
"""
import calendar
from datetime import date, datetime, timedelta
from html import escape

import db
from i18n import Translator, translate_error

IMG = "/static/img/"
TASK_CATS = ["Study", "Life", "Health", "Others"]
EXP_CATS = ["Food", "Transport", "Shopping", "Others"]
INCOME_CATS = ["Allowance", "Salary", "Others"]
CAT_COLOR = {"Food": "var(--cat-food)", "Transport": "var(--cat-transport)",
             "Shopping": "var(--cat-shopping)", "Others": "var(--cat-others)"}
PRESET_TAGS = ["Study", "Coffee", "Exercise"]
PERIODS = ["day", "week", "month", "year"]

# 每個畫面屬於底部導覽的哪一個分頁
TAB_OF = {
    "home": "home", "welcome": "home", "nameSetup": "home",
    "tasks": "tasks", "taskForm": "tasks", "taskSaved": "tasks",
    "expense": "expense", "expenseForm": "expense", "expenseSaved": "expense", "stats": "expense",
    "journal": "journal", "journalForm": "journal", "journalSaved": "journal",
    "journalDetail": "journal", "photos": "journal", "search": "journal",
    "settings": "settings", "profile": "settings", "avatars": "settings", "language": "settings",
    "theme": "settings", "notif": "settings", "about": "settings",
}
# 有「尚未儲存」問題的表單畫面
FORMS = ["taskForm", "expenseForm", "journalForm", "profile"]


# ---------------------------------------------------------------- helpers
def esc(value):
    return escape(str(value if value is not None else ""), quote=True)


def nl(value):
    """escape 後把換行變成 <br>"""
    return esc(value).replace("\n", "<br>")


def money(n):
    n = float(n)
    return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}".rstrip("0").rstrip(".")


def parse(iso):
    return datetime.strptime(iso, "%Y-%m-%d").date()


def add_days(iso, n):
    return (parse(iso) + timedelta(days=n)).isoformat()


def fmt_date(iso):
    y, m, d = iso.split("-")
    return f"{y} / {m} / {d}"


def fmt_short(iso):
    return f"{int(iso[5:7])} / {int(iso[8:10])}"


def month_name(ym):
    return calendar.month_name[int(ym[5:7])]


def pressed(flag):
    return "true" if flag else "false"


def task_icon(cat):
    return f"{IMG}task-{(cat if cat in TASK_CATS else 'Others').lower()}.png"


def exp_group(cat):
    return cat if cat in EXP_CATS else "Others"


def exp_icon(cat):
    return f"{IMG}cat-{exp_group(cat).lower()}.png"


def avatar_src(avatar):
    return IMG + ("sample-photo.png" if avatar == "photo" else "panda-small.png")


def valid_day(value, fallback):
    try:
        return parse(value).isoformat()
    except (TypeError, ValueError):
        return fallback


class Ctx:
    """一次畫面需要的東西:翻譯、資料、介面狀態與表單草稿。"""

    def __init__(self, ui, draft):
        ui = ui if isinstance(ui, dict) else {}
        self.day = valid_day(ui.get("day"), date.today().isoformat())
        self.data = db.get_all(self.day)
        self.settings = self.data["settings"]
        self.t = Translator(self.settings["language"])
        self.ui = ui
        self.draft = draft if isinstance(draft, dict) else {}
        cl, ex, jr, cal = (ui.get(k) or {} for k in ("cl", "ex", "jr", "cal"))
        self.cl_date = valid_day(cl.get("date"), self.day)
        self.cl_cat = cl.get("cat", "all")
        self.ex_period = ex.get("period") if ex.get("period") in PERIODS else "day"
        self.ex_ref = valid_day(ex.get("refDay"), self.day)
        self.ex_cat = ex.get("cat", "all")
        self.ex_asc = bool(ex.get("asc"))
        self.home_period = ui.get("homePeriod") if ui.get("homePeriod") in PERIODS else "day"
        self.jr_day = valid_day(jr.get("day"), self.day)
        self.cal_sel = valid_day(cal.get("sel"), self.day)
        month = str(cal.get("month") or self.cal_sel[:7])
        self.cal_month = month if len(month) == 7 and valid_day(month + "-01", None) else self.cal_sel[:7]
        self.search = str(ui.get("search") or "")
        self._ex_summary = None

    def wd(self, iso):
        return self.t("weekdays")[(parse(iso).weekday() + 1) % 7]

    def cat(self, name):
        return self.t(name)

    @property
    def ex_summary(self):
        """Expense 畫面用的統計(可能是別天,例如從日曆選的日期)"""
        if self._ex_summary is None:
            self._ex_summary = (self.data["summary"] if self.ex_ref == self.day
                                else db.summary_all(self.ex_ref))
        return self._ex_summary


# ---------------------------------------------------------------- shared pieces
def title_row(title, tc=False):
    return (f'<div class="title-row"><button class="back" data-act="back" aria-label="Back">‹</button>'
            f'<h1 class="{"tc" if tc else ""}">{esc(title)}</h1></div>')


def donut(size, stroke, parts, center=""):
    """各類別比例的甜甜圈圖(SVG)"""
    r = (size - stroke) / 2
    circ = 2 * 3.141592653589793 * r
    total = sum(p["value"] for p in parts)
    rings, offset = [], 0.0
    half = size / 2
    if total > 0:
        for p in parts:
            if p["value"] <= 0:
                continue
            length = p["value"] / total * circ
            rings.append(f'<circle r="{r}" cx="{half}" cy="{half}" fill="none" stroke="{p["color"]}" '
                         f'stroke-width="{stroke}" stroke-dasharray="{length:.3f} {circ - length:.3f}" '
                         f'stroke-dashoffset="{-offset:.3f}"/>')
            offset += length
    else:
        rings.append(f'<circle r="{r}" cx="{half}" cy="{half}" fill="none" stroke="var(--soft)" '
                     f'stroke-width="{stroke}"/>')
    return (f'<div class="donut" style="width:{size}px;height:{size}px">'
            f'<svg width="{size}" height="{size}">{"".join(rings)}</svg>'
            f'<div class="center">{center}</div></div>')


def cat_parts(categories):
    """把支出類別併成設計稿的四類:Food / Transport / Shopping / Others"""
    sums = dict.fromkeys(EXP_CATS, 0.0)
    for name, value in (categories or {}).items():
        sums[exp_group(name)] += value
    return [{"key": k, "value": sums[k], "color": CAT_COLOR[k]} for k in EXP_CATS]


def check_box(done, small=False):
    mark = f'<img class="ico" src="{IMG}icon-check.svg" alt="">' if done else ""
    return f'<span class="check {"small" if small else ""}">{mark}</span>'


def state_screen(title, text, buttons, img="panda-small.png"):
    return (f'<div class="screen state"><img class="panda" src="{IMG}{img}" alt="">'
            f'<h2>{esc(title)}</h2><p>{nl(text)}</p>{buttons}</div>')


def primary(label, act, arg=None, extra_class="", style=""):
    arg_attr = f' data-arg="{esc(arg)}"' if arg is not None else ""
    return (f'<button class="btn primary {extra_class}" style="{style}" data-act="{act}"{arg_attr}>'
            f'{esc(label)}</button>')


# ================================================================= HOME
def home(c, p):
    t, data, day = c.t, c.data, c.day
    moods = "".join(
        f'<button class="mood-btn" data-act="mood" data-arg="{m}" aria-pressed="{pressed(data["mood"] == m)}" '
        f'aria-label="{esc(t("moods")[m])}"><img class="ico" src="{IMG}mood-{m}.svg" alt=""></button>'
        for m in db.MOODS)

    journal = next((j for j in data["journals"] if j["date"] == day), None) or \
        (data["journals"][0] if data["journals"] else None)
    if journal and journal["photo_url"]:
        photo = (f'<img src="{esc(journal["photo_url"])}" alt="">'
                 f'<span class="sticky-note">{esc(journal["title"])}</span>')
    else:
        photo = f'<img src="{IMG}home-photo.png" alt="">'
    photo_act = f'data-act="openJournal" data-arg="{journal["id"]}"' if journal else 'data-act="newJournal"'

    tasks = [x for x in data["tasks"] if x["date"] == day]
    if tasks:
        task_rows = "".join(
            f'<div class="mini-task {"done" if x["done"] else ""}">'
            f'<button data-act="toggleTask" data-arg="{x["id"]}" aria-label="{esc(t("done"))}">'
            f'{check_box(x["done"], True)}</button><span class="t">{esc(x["title"])}</span></div>'
            for x in tasks)
    else:
        task_rows = f'<p class="note" style="margin:8px 0">{esc(t("no_tasks_today"))}</p>'

    period = c.home_period
    s = data["summary"][period]
    parts = cat_parts(s["categories"])
    legend = "".join(
        f'<div class="r"><img src="{exp_icon(x["key"])}" alt="">'
        f'<i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'<span class="n">{esc(t(x["key"]))}</span><b>$</b>'
        f'<b style="min-width:34px;text-align:right">{money(x["value"])}</b></div>' for x in parts)
    badge = t("today") if period == "day" else t(period)
    total_label = t("todays_total") if period == "day" else t("period_total", t(period))
    center = (f'<b style="font:700 11px var(--font)">{money(s["expense"])}</b>'
              f'<small style="font-size:8px;color:var(--muted)">{esc(t("total"))}</small>')

    return f"""<div class="screen tight">
      <section class="card home-card">
        <button class="date-pill" data-act="openCalendar" data-arg="journal">
          <img class="ico" src="{IMG}icon-calendar.svg" alt="">{fmt_date(day)}&nbsp;&nbsp;&nbsp;{c.wd(day)}</button>
        <div class="mood-row"><span class="label"><img class="ico" src="{IMG}icon-mood.svg" alt="">{esc(t("today_mood"))}</span>{moods}</div>
        <button class="photo-card" {photo_act}>{photo}</button>
      </section>
      <div class="home-grid">
        <div class="card mini-card" data-act="tab" data-arg="tasks" role="link" tabindex="0">
          <div class="mini-head"><img class="ico" src="{IMG}icon-checklist.svg" alt=""><span class="hand">Check List</span><span class="badge">{esc(t("to_do"))}</span></div>
          <div class="mini-tasks">{task_rows}</div>
          <div class="mini-foot"><img src="{IMG}paw.png" alt=""><img src="{IMG}leaves.png" alt=""></div>
        </div>
        <div class="card mini-card" data-act="tab" data-arg="expense" role="link" tabindex="0">
          <div class="mini-head"><img class="ico" src="{IMG}icon-expense.svg" alt=""><span class="hand">Expense</span>
            <button class="badge" data-act="homePeriod">{esc(badge)}⌄</button></div>
          <div class="note" style="font:400 11px var(--font);margin-top:4px">{esc(total_label)}</div>
          <div class="mini-total"><b style="font:700 27px var(--font)">${money(s["expense"])}</b>{donut(59, 10, parts, center)}</div>
          <div class="mini-legend">{legend}</div>
        </div>
      </div></div>"""


# ================================================================= CHECK LIST
def tasks_screen(c, p):
    t, date_, cat = c.t, c.cl_date, c.cl_cat
    day_tasks = [x for x in c.data["tasks"] if x["date"] == date_]
    done = sum(1 for x in day_tasks if x["done"])
    shown = [x for x in day_tasks if cat == "all" or x["category"] == cat
             or (cat == "Others" and x["category"] not in TASK_CATS)]
    if not day_tasks:
        enc = t("encourage_empty")
    elif done == len(day_tasks):
        enc = t("encourage_done")
    else:
        enc = t("encourage")

    chips = "".join(
        f'<button class="chip5" data-act="clCat" data-arg="{k}" aria-pressed="{pressed(cat == k)}">'
        f'<img class="ico" src="{IMG}{icon}" alt="">{esc(t(k))}</button>'
        for k, icon in [("all", "icon-all.svg"), ("Study", "icon-study.svg"), ("Life", "icon-life.svg"),
                        ("Health", "icon-health.svg"), ("Others", "icon-others.svg")])

    def pill(category):
        return f"var(--pill-{(category if category in TASK_CATS else 'Others').lower()})"

    rows = "".join(f"""
      <div class="list-row task-row">
        <button data-act="toggleTask" data-arg="{x["id"]}" aria-label="{esc(t("done"))}">{check_box(x["done"])}</button>
        <img class="cat-ico" src="{task_icon(x["category"])}" alt="">
        <div style="flex:1;min-width:0"><div class="t">{esc(x["title"])}</div>
          <div class="s">{esc(x["start"]) + " · " if x["start"] else ""}{esc(c.cat(x["category"]))}</div></div>
        <span class="pill" style="background:{pill(x["category"])}">{esc(c.cat(x["category"]))}</span>
        <button class="kebab" data-act="editTask" data-arg="{x["id"]}" aria-label="{esc(t("edit"))}">⋯</button>
      </div>""" for x in shown)

    if not day_tasks:
        body = f"""<div class="state" style="padding-top:20px">
          <img class="panda" style="margin-bottom:16px" src="{IMG}panda-small.png" alt="">
          <h2 style="font-size:22px;margin-bottom:10px">{esc(t("empty_tasks_title"))}</h2>
          <p style="margin-bottom:24px">{esc(t("empty_tasks_text"))}</p>
          <button class="btn primary" data-act="newTask">＋ {esc(t("add_first_task"))}</button></div>"""
    else:
        listing = rows or f'<p class="empty-msg">{esc(t("no_tasks_in_cat"))}</p>'
        body = (f'<div class="chips5">{chips}</div><div class="list-card">{listing}</div>'
                f'<button class="btn primary big" style="margin-top:22px" data-act="newTask">'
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


def task_form(c, p):
    t, d = c.t, c.draft
    delete = (f'<button class="btn danger" data-act="deleteTask">{esc(t("delete_task"))}</button>'
              if p.get("id") else "")
    return f"""<div class="screen">
      {title_row(t("edit_task_title") if p.get("id") else t("new_task_title"))}
      <label class="field-label">{esc(t("task_name"))}</label>
      <label class="row-input"><input data-bind="title" maxlength="80" value="{esc(d.get("title"))}" placeholder="{esc(t("task_name_ph"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("date"))}</label>
      <label class="row-input"><input type="date" data-bind="date" value="{esc(d.get("date"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("time"))}</label>
      <label class="row-input"><input type="time" data-bind="start" value="{esc(d.get("start"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("category"))}</label>
      <button class="row-input" data-act="pick" data-arg="taskCategory">{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="300" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_task"), "saveTask")}{delete}</div></div>"""


def task_saved(c, p):
    return state_screen(c.t("task_saved"), c.t("task_saved_text"), primary(c.t("continue"), "tab", "tasks"))


PICKERS = {
    "taskCategory": ("category", "task_category_title", lambda d: TASK_CATS),
    "expenseCategory": ("category", "expense_category_title",
                        lambda d: INCOME_CATS if d.get("kind") == "income" else EXP_CATS),
}


def pick(c, p):
    """選項清單(設計稿:任務類別 / 支出類別)"""
    field, title, options = PICKERS.get(p.get("kind"), PICKERS["taskCategory"])
    current = c.draft.get(field)
    items = "".join(
        f'<button class="option" data-act="pickValue" data-arg="{esc(o)}" aria-pressed="{pressed(o == current)}">'
        f'{esc(c.cat(o))}</button>' for o in options(c.draft))
    return (f'<div class="screen">{title_row(c.t(title), c.t.lang == "zh")}'
            f'<p class="note" style="margin-top:28px">{esc(c.t("pick_one"))}</p>'
            f'<div class="options">{items}</div></div>')


# ================================================================= EXPENSE
def period_tabs(c, act):
    buttons = "".join(
        f'<button data-act="{act}" data-arg="{k}" data-period="{k}" aria-pressed="{pressed(c.ex_period == k)}">'
        f'{esc(c.t("today" if k == "day" else k))}</button>' for k in PERIODS)
    return f'<div class="periods">{buttons}</div>'


def trend(c, s):
    """比上一期多 / 少幾 %"""
    if not s["prev_expense"]:
        return ""
    pct = round((s["expense"] - s["prev_expense"]) / s["prev_expense"] * 100)
    arrow = "↓" if pct <= 0 else "↑"
    return (f'<div class="trend"><span style="font-size:20px">{arrow}</span><span><b>{abs(pct)}%</b>'
            f'<small>{esc(c.t("than_prev")[c.ex_period])}</small></span></div>')


def period_entries(c):
    s = c.ex_summary[c.ex_period]
    rows = [e for e in c.data["expenses"] if s["start"] <= e["date"] <= s["end"]]
    if c.ex_cat != "all":
        rows = [e for e in rows if e["kind"] == "expense" and exp_group(e["category"]) == c.ex_cat]
    rows.sort(key=lambda e: e["date"] + (e["time"] or "99:99"), reverse=not c.ex_asc)
    return rows


def period_heading(c):
    s = c.ex_summary[c.ex_period]
    label = c.t("today" if c.ex_period == "day" else c.ex_period)
    if c.ex_period == "day":
        rng = f'{fmt_date(s["start"])} ({c.wd(s["start"])})'
    elif c.ex_period == "week":
        rng = f'{fmt_short(s["start"])} – {fmt_short(s["end"])}'
    elif c.ex_period == "month":
        rng = s["start"][:7].replace("-", " / ")
    else:
        rng = s["start"][:4]
    return label, rng


def expense_screen(c, p):
    t = c.t
    s = c.ex_summary[c.ex_period]
    parts = cat_parts(s["categories"])
    legend = "".join(
        f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'{esc(t(x["key"]))}<b>$&nbsp;&nbsp;{money(x["value"])}</b></div>' for x in parts)
    chip_icons = [("all", f'<img class="ico" src="{IMG}icon-all.svg" alt="">'),
                  ("Food", f'<img src="{IMG}glyph-food.png" alt="">'),
                  ("Transport", f'<img src="{IMG}glyph-transport.png" alt="">'),
                  ("Shopping", f'<img src="{IMG}glyph-shopping.png" alt="">'),
                  ("Others", f'<img class="ico" src="{IMG}icon-others.svg" alt="">')]
    chips = "".join(f'<button class="chip5" data-act="exCat" data-arg="{k}" aria-pressed="{pressed(c.ex_cat == k)}">'
                    f'{icon}{esc(t(k))}</button>' for k, icon in chip_icons)

    rows = []
    for e in period_entries(c):
        note = f' &nbsp;•&nbsp; {esc(e["note"])}' if e["note"] else ""
        when = f' · {fmt_short(e["date"])}' if c.ex_period != "day" else ""
        sign = "+" if e["kind"] == "income" else "$"
        rows.append(f"""
      <div class="list-row exp-row">
        <img class="cat-ico" src="{exp_icon("Others" if e["kind"] == "income" else e["category"])}" alt="">
        <div style="flex:1;min-width:0"><div class="t">{esc(c.cat(e["category"]))}</div>
          <div class="s">{esc(e["title"])}{note}{when}</div></div>
        <span class="tm">{esc(e["time"])}</span>
        <span class="amt {e["kind"]}">{sign}&nbsp;{money(e["amount"])}</span>
        <button class="kebab" data-act="editExpense" data-arg="{e["id"]}" aria-label="{esc(t("edit"))}">⋮</button>
      </div>""")
    listing = "".join(rows) or f'<p class="empty-msg">{esc(t("no_expenses"))}</p>'
    label, rng = period_heading(c)
    income = (f'<div class="note" style="margin-top:6px">'
              f'{esc(t("income_balance", money(s["income"]), money(s["total"])))}</div>' if s["income"] else "")
    center = (f'<b style="font:700 19px var(--font)">{money(s["expense"])}</b>'
              f'<small style="font-size:10px;color:var(--muted)">{esc(t("total"))}</small>')
    flip = "transform:scaleY(-1)" if c.ex_asc else ""

    return f"""<div class="screen tight"><section class="exp-wrap">
      <div class="period-bar">{period_tabs(c, "exPeriod")}
        <button class="icon-btn" data-act="openCalendar" data-arg="expense" aria-label="{esc(t("calendar_btn"))}"><img class="ico" src="{IMG}icon-expense-calendar.svg" alt=""></button></div>
      <button class="total-card" data-act="openStats">
        <div style="flex:1;min-width:0"><div class="hand">{esc(t("total_expense"))}</div>
          <div class="amt">${money(s["expense"])}</div>{trend(c, s)}{income}</div>
        {donut(96, 16, parts, center)}
        <div class="legend-sm" style="width:76px">{legend}</div>
      </button>
      <div class="chips5">{chips}</div>
      <div class="list-card">
        <div class="exp-list-head"><span class="hand">{esc(label)}</span><span style="font:400 12px var(--font)">{esc(rng)}</span>
          <button style="margin-left:auto" data-act="exSort" aria-label="{esc(t("sort_time"))}"><img class="ico" src="{IMG}icon-sort.svg" alt="" style="width:22px;height:22px;{flip}"></button></div>
        {listing}
      </div>
      <button class="btn primary big" style="margin-top:20px" data-act="newExpense">＋&nbsp; {esc(t("add_expense"))}</button>
    </section></div>"""


def stats(c, p):
    t = c.t
    s = c.ex_summary[c.ex_period]
    parts = cat_parts(s["categories"])
    label, _ = period_heading(c)
    chips = "".join(
        f'<button class="option" style="justify-content:center;{"background:var(--soft-2)" if c.ex_period == k else ""}" '
        f'data-act="exPeriod" data-arg="{k}">{esc(t("today" if k == "day" else k))}</button>' for k in PERIODS)
    rows = "".join(
        f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:12px;height:12px"></i>'
        f'{esc(t(x["key"]))}<b>{money(x["value"])}</b></div>' for x in parts)
    return f"""<div class="screen">{title_row(t("statistics"))}
      <p class="subtitle">{esc(t("stats_sub"))}</p>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px">{chips}</div>
      <div class="stats-card">
        <div class="head">{esc(label)} · {esc(t("total_expense"))}</div>
        <div class="big">{money(s["expense"])}</div><div class="cur">{esc(t("ntd"))}</div>
        <div style="display:flex;justify-content:center;margin:18px 0 22px">{donut(144, 24, parts)}</div>
        <b style="font:700 16px var(--font-tc)">{esc(t("by_category"))}</b>
        <div class="stats-list" style="margin-top:10px">{rows}</div>
      </div></div>"""


def expense_form(c, p):
    t, d = c.t, c.draft
    kind = d.get("kind", "expense")
    delete = (f'<button class="btn danger" data-act="deleteExpense">{esc(t("delete_expense"))}</button>'
              if p.get("id") else "")
    return f"""<div class="screen">
      {title_row(t("edit_expense") if p.get("id") else t("add_expense"))}
      <p class="note" style="margin:16px 0 0">{esc(t("expense_form_note"))}</p>
      <label class="field-label">{esc(t("type"))}</label>
      <div class="seg"><button data-act="exKind" data-arg="expense" aria-pressed="{pressed(kind == "expense")}">{esc(t("type_expense"))}</button>
        <button data-act="exKind" data-arg="income" aria-pressed="{pressed(kind == "income")}">{esc(t("type_income"))}</button></div>
      <label class="field-label">{esc(t("income_name") if kind == "income" else t("expense_name"))}</label>
      <label class="row-input"><input data-bind="title" maxlength="60" value="{esc(d.get("title"))}" placeholder="{esc(t("expense_name_ph"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("amount"))}</label>
      <label class="row-input"><input data-bind="amount" type="number" inputmode="decimal" min="0" step="any" value="{esc(d.get("amount"))}"><span class="chev">›</span></label>
      <label class="field-label">{esc(t("date_time"))}</label>
      <div class="row-input"><input type="date" data-bind="date" value="{esc(d.get("date"))}"><input type="time" data-bind="time" value="{esc(d.get("time"))}" style="flex:0 0 96px"><span class="chev">›</span></div>
      <label class="field-label">{esc(t("category"))}</label>
      <button class="row-input" data-act="pick" data-arg="expenseCategory">{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="200" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_expense"), "saveExpense")}{delete}</div></div>"""


def expense_saved(c, p):
    return state_screen(c.t("expense_saved"), c.t("expense_saved_text"), primary(c.t("continue"), "tab", "expense"))


def calendar_screen(c, p):
    """月曆(設計稿:Calendar / Expense calendar),有紀錄的日子下方有小圓點"""
    t = c.t
    is_exp = p.get("kind") == "expense"
    ym = c.cal_month
    year, month = int(ym[:4]), int(ym[5:7])
    first_weekday = (date(year, month, 1).weekday() + 1) % 7      # 0 = Sunday
    days_in = calendar.monthrange(year, month)[1]
    counts = {}
    for item in c.data["expenses"] if is_exp else c.data["journals"]:
        if item["date"].startswith(ym):
            counts[item["date"]] = counts.get(item["date"], 0) + 1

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


# ================================================================= JOURNAL
def journal_card(c, j):
    photo = f'<img class="ph" src="{esc(j["photo_url"])}" alt="">' if j["photo_url"] else ""
    body = j["body"] if len(j["body"]) <= 80 else j["body"][:80] + "…"
    tags = (f'<div class="tags">{" &nbsp;·&nbsp; ".join(esc(x) for x in j["tags"])}</div>' if j["tags"] else "")
    mood = c.t("moods").get(j["mood"], j["mood"])
    return (f'<button class="j-card" data-act="openJournal" data-arg="{j["id"]}">{photo}'
            f'<div class="meta">{fmt_short(j["date"])} {c.wd(j["date"])} &nbsp;•&nbsp; {esc(mood)}</div>'
            f'<h3>{esc(j["title"])}</h3><p>{nl(body)}</p>{tags}</button>')


def journal_screen(c, p):
    t, day = c.t, c.jr_day
    start = add_days(day, -((parse(day).weekday() + 1) % 7))     # this week's Sunday
    has = {j["date"] for j in c.data["journals"]}
    week = []
    for i in range(7):
        ds = add_days(start, i)
        dot = '<i class="dot"></i>' if ds in has else ""
        week.append(f'<button data-act="jrDay" data-arg="{ds}" aria-pressed="{pressed(ds == day)}">'
                    f'<small>{t("week_letters")[i]}</small><b>{int(ds[8:])}</b>{dot}</button>')
    entries = [j for j in c.data["journals"] if j["date"] == day]
    if entries:
        body = ("".join(journal_card(c, j) for j in entries) +
                f'<button class="btn primary big j-write" data-act="newJournal">＋&nbsp; {esc(t("write_memory"))}</button>')
    else:
        body = f"""<div style="text-align:center;padding-top:20px">
          <h2 style="font:700 26px var(--font);margin:16px 0 22px">{esc(t("fresh_page"))}</h2>
          <img src="{IMG}sample-photo.png" alt="" style="width:141px;height:125px;object-fit:cover;border-radius:16px;margin:0 auto 26px">
          <h3 style="font:700 21px var(--font-tc);margin:0 0 18px">{esc(t("no_journal_day"))}</h3>
          <p class="note" style="margin:0 0 40px">{esc(t("no_journal_text"))}</p>
          <button class="btn soft center" data-act="newJournal">＋ {esc(t("start_writing"))}</button>
          <button class="btn soft center" data-act="openCalendar" data-arg="journal">{esc(t("back_to_calendar"))}</button></div>"""
    return f"""<div class="screen">
      <div class="j-head"><div><h1 class="page-title">Journal</h1><p class="subtitle" style="margin:0">{esc(t("journal_sub"))}</p></div>
        <div class="actions"><button data-act="go" data-arg="search">{esc(t("search"))}</button><button data-act="openCalendar" data-arg="journal">{esc(t("calendar"))}</button></div></div>
      <div class="month-label">{month_name(day[:7]).upper()} {day[:4]}</div>
      <div class="week">{"".join(week)}</div>{body}</div>"""


def draft_photo(d):
    """表單上要顯示的照片:新選的預覽 > 原本的照片(除非要移除)"""
    if d.get("preview"):
        return d["preview"]
    if d.get("photoUrl") and not d.get("removePhoto"):
        return d["photoUrl"]
    return ""


def journal_form(c, p):
    t, d = c.t, c.draft
    chosen = list(d.get("tags") or [])
    all_tags = PRESET_TAGS + [x for x in chosen if x not in PRESET_TAGS]
    moods = "".join(f'<button data-act="jMood" data-arg="{m}" aria-pressed="{pressed(d.get("mood") == m)}">'
                    f'{esc(t("moods")[m])}</button>' for m in db.MOODS)
    tags = "".join(f'<button data-act="jTag" data-arg="{esc(x)}" aria-pressed="{pressed(x in chosen)}">{esc(x)}</button>'
                   for x in all_tags)
    thumb = draft_photo(d)
    thumb_html = f'<img class="thumb" src="{esc(thumb)}" alt="">' if thumb else ""
    return f"""<div class="screen">{title_row(t("journal_editor"))}
      <label class="row-input" style="background:var(--soft);margin-top:16px"><input type="date" data-bind="date" value="{esc(d.get("date"))}"></label>
      <label class="field-label">{esc(t("todays_mood"))}</label>
      <div class="seg">{moods}</div>
      <input class="box" style="margin-top:16px" data-bind="title" maxlength="80" value="{esc(d.get("title"))}" placeholder="{esc(t("journal_title_ph"))}">
      <textarea class="box" style="margin-top:16px" data-bind="body" maxlength="5000" placeholder="{esc(t("journal_body_ph"))}">{esc(d.get("body"))}</textarea>
      <button class="photo-row" data-act="go" data-arg="photos">＋ {esc(t("choose_photo"))}{thumb_html}</button>
      <div class="tag-grid">{tags}</div>
      <div class="tag-custom"><input class="box" id="tag-input" maxlength="20" placeholder="{esc(t("tag_ph"))}"><button data-act="jAddTag">{esc(t("add"))}</button></div>
      <p class="note" style="margin:8px 0 0">{" · ".join(esc(x) for x in chosen)}</p>
      <div class="form-actions" style="margin-top:20px">{primary(t("save_journal"), "saveJournal")}</div></div>"""


def photos(c, p):
    t = c.t
    src = draft_photo(c.draft)
    preview = f'<img class="photo-big" src="{esc(src)}" alt="">' if src else '<div class="photo-big"></div>'
    return f"""<div class="screen">{title_row(t("photos"))}
      <p class="note" style="margin-top:28px">{esc(t("photos_sub"))}</p>{preview}
      <label class="btn soft" style="position:relative">{esc(t("pick_photo"))}
        <input type="file" accept="image/jpeg,image/png,image/gif,image/webp" data-change="photoFile" style="position:absolute;inset:0;opacity:0"></label>
      {primary(t("use_photo"), "back")}
      <button class="btn soft" data-act="removePhoto">{esc(t("remove_photo"))}</button></div>"""


def journal_saved(c, p):
    return state_screen(c.t("journal_saved"), c.t("journal_saved_text"), primary(c.t("continue"), "tab", "journal"))


def journal_detail(c, p):
    t = c.t
    j = next((x for x in c.data["journals"] if x["id"] == p.get("id")), None)
    if j is None:
        return state_screen(t("no_journal_day"), "", primary(t("continue"), "tab", "journal"))
    photo = f'<img class="detail-photo" src="{esc(j["photo_url"])}" alt="">' if j["photo_url"] else ""
    return f"""<div class="screen">{title_row(t("journal_detail"))}
      <p class="note" style="margin:14px 0 4px;font-family:var(--font)">{fmt_date(j["date"])}</p>
      <h2 style="font:700 24px var(--font-tc);margin:0">{esc(j["title"])}</h2>{photo}
      <div class="detail-body">{esc(j["body"])}</div>
      <div class="detail-meta"><span>{esc(t("moods").get(j["mood"], j["mood"]))}</span><span>{" · ".join(esc(x) for x in j["tags"])}</span></div>
      <div class="two-btn"><button class="btn soft" data-act="editJournal" data-arg="{j["id"]}">{esc(t("edit_journal"))}</button>
        <button class="btn danger" data-act="deleteJournal" data-arg="{j["id"]}">{esc(t("delete"))}</button></div></div>"""


def search_results(c, p=None):
    query = c.search.strip().lower()
    if not query:
        return ""
    moods = c.t("moods")
    hits = [j for j in c.data["journals"]
            if query in " ".join([j["title"], j["body"], " ".join(j["tags"]), moods.get(j["mood"], "")]).lower()]
    if not hits:
        return f'<p class="empty-msg">{esc(c.t("no_results"))}</p>'
    return "".join(journal_card(c, j) for j in hits)


def search(c, p):
    t = c.t
    return (f'<div class="screen">{title_row(t("search_title"), t.lang == "zh")}'
            f'<input class="box" style="margin-top:20px;background:var(--soft)" id="search-input" '
            f'placeholder="⌕ {esc(t("search_ph"))}" value="{esc(c.search)}">'
            f'<div id="search-results">{search_results(c)}</div></div>')


# ================================================================= SETTINGS
def settings_screen(c, p):
    t, s = c.t, c.settings

    def row(act, icon, label):
        return (f'<button class="set-row" data-act="{act}">{icon}&nbsp; {esc(label)}'
                f'<span class="chev">›</span></button>')

    return f"""<div class="screen">
      <h1 class="page-title">{esc(t("settings"))}</h1><p class="subtitle">{esc(t("settings_sub"))}</p>
      <button class="profile-card" data-act="go" data-arg="profile"><img class="avatar" src="{avatar_src(s["avatar"])}" alt="">
        <span><b>{esc(s["name"])}</b><small>{esc(t("edit_profile"))}</small></span></button>
      <div class="set-list">
        {row("openTheme", "◐", t("theme"))}
        {row("openLanguage", "文", t("language"))}
        {row("openNotif", "◉", t("notifications"))}
        {row("openAbout", "♡", t("about"))}
        {row("replayTutorial", "▷", t("replay_tutorial"))}
        <button class="set-row danger" data-act="deleteAll">✕&nbsp; {esc(t("delete_all"))}</button>
      </div>
      <p class="foot-note">{esc(t("version"))}</p></div>"""


def profile(c, p):
    t, d = c.t, c.draft
    return f"""<div class="screen">{title_row(t("profile"))}
      <img class="avatar big" src="{avatar_src(d.get("avatar"))}" alt="">
      <button class="btn soft" data-act="go" data-arg="avatars">{esc(t("change_avatar"))}</button>
      <label class="field-label" style="margin-top:36px">{esc(t("nickname"))}</label>
      <input class="box" data-bind="name" maxlength="20" value="{esc(d.get("name"))}">
      <p class="note" style="margin:18px 0 60px">{esc(t("profile_note"))}</p>
      {primary(t("save_changes"), "saveProfile")}</div>"""


def avatars(c, p):
    t = c.t
    items = "".join(f'<button data-act="pickAvatar" data-arg="{a}" aria-pressed="{pressed(c.draft.get("avatar") == a)}">'
                    f'<img src="{avatar_src(a)}" alt="{a}"></button>' for a in db.AVATARS)
    return (f'<div class="screen">{title_row(t("choose_avatar"), t.lang == "zh")}'
            f'<p class="note" style="margin-top:20px">{esc(t("choose_avatar_sub"))}</p>'
            f'<div class="avatar-grid">{items}</div></div>')


def _option_screen(c, title, sub, act, current, options, note):
    items = "".join(f'<button class="option white" data-act="{act}" data-arg="{value}" '
                    f'aria-pressed="{pressed(current == value)}">{esc(label)}</button>' for value, label in options)
    return (f'<div class="screen">{title_row(title)}'
            f'<p style="font:400 16px var(--font-tc);margin:40px 0 0">{esc(sub)}</p>'
            f'<div class="options" style="margin-top:28px">{items}</div>'
            f'<p class="note" style="margin-top:50px">{nl(note)}</p></div>')


def language(c, p):
    t = c.t
    return _option_screen(c, t("language_title"), t("language_sub"), "setLang", c.settings["language"],
                          [("zh", "繁體中文"), ("en", "English")], t("language_note"))


def theme(c, p):
    t = c.t
    return _option_screen(c, t("theme_title"), t("theme_sub"), "setTheme", c.settings["theme"],
                          [("light", "🌞 " + t("light")), ("dark", "◐ " + t("dark"))], t("theme_note"))


def notif(c, p):
    t, s = c.t, c.settings
    status = t("notif_on", s["notify_time"]) if s["notifications"] else t("notif_off")
    return f"""<div class="screen">{title_row(t("notif_title"))}
      <h2 style="font:700 22px var(--font-tc);margin:40px 0 14px">{esc(t("notif_head"))}</h2>
      <p class="note" style="margin:0">{esc(t("notif_sub"))}</p>
      <div class="status-card">{esc(status)}</div>
      <label class="option" style="margin-bottom:20px">{esc(t("turn_on"))} &nbsp;·&nbsp;
        <input type="time" value="{esc(s["notify_time"])}" data-change="notifTime" style="border:0;background:none;font:inherit;outline:none"></label>
      <button class="option" data-act="notifOff">{esc(t("turn_off"))}</button></div>"""


def about(c, p):
    t = c.t
    return f"""<div class="screen">{title_row(t("about_title"))}
      <div style="text-align:center"><img src="{IMG}panda-small.png" alt="" style="width:100px;height:60px;object-fit:cover;margin:60px auto 50px;border-radius:6px">
        <h2 style="font:700 34px var(--font);margin:0 0 12px">Trackly</h2>
        <p style="font:400 17px var(--font);margin:0 0 40px">{esc(t("tagline"))}</p></div>
      <p class="note">{esc(t("about_text"))}</p><p class="note" style="margin-bottom:40px">{nl(t("about_more"))}</p>
      <button class="btn soft" style="font-weight:700;font-family:var(--font)" data-act="previewLoading">{esc(t("preview_loading"))}</button></div>"""


# ================================================================= FIRST LAUNCH / WELCOME / ERROR
def name_setup(c, p):
    """第一次開啟:輸入自己的名字、選頭像(樣式沿用設計稿的 Profile 畫面)"""
    t, d = c.t, c.draft
    avatars_html = "".join(
        f'<button data-act="setupAvatar" data-arg="{a}" aria-pressed="{pressed(d.get("avatar") == a)}">'
        f'<img src="{avatar_src(a)}" alt="{a}"></button>' for a in db.AVATARS)
    return f"""<div class="screen name-setup">
      <img class="avatar big" src="{avatar_src(d.get("avatar"))}" alt="">
      <h1>{esc(t("name_title"))}</h1>
      <p class="note">{esc(t("name_sub"))}</p>
      <input class="box" data-bind="name" maxlength="20" autocomplete="nickname" value="{esc(d.get("name"))}" placeholder="{esc(t("name_ph"))}">
      <label class="field-label">{esc(t("name_avatar"))}</label>
      <div class="avatar-grid">{avatars_html}</div>
      <div class="form-actions">{primary(t("continue"), "saveName")}</div>
      <p class="note" style="text-align:center;margin-top:16px">{esc(t("name_hint"))}</p></div>"""


def welcome(c, p):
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


def error(c, p):
    message = translate_error(p.get("message", ""), c.t.lang)
    return state_screen(c.t("check_again"), message, primary(c.t("error_back"), "back"))


SCREENS = {
    "home": home, "tasks": tasks_screen, "taskForm": task_form, "taskSaved": task_saved, "pick": pick,
    "expense": expense_screen, "stats": stats, "expenseForm": expense_form, "expenseSaved": expense_saved,
    "calendar": calendar_screen, "journal": journal_screen, "journalForm": journal_form, "photos": photos,
    "journalSaved": journal_saved, "journalDetail": journal_detail, "search": search,
    "searchResults": search_results, "settings": settings_screen, "profile": profile, "avatars": avatars,
    "language": language, "theme": theme, "notif": notif, "about": about, "welcome": welcome, "error": error,
    "nameSetup": name_setup,
}


# ================================================================= MODAL / TUTORIAL
MODALS = {
    "deleteTask": ("delete_task_q", "delete_task_text", "confirm_delete"),
    "deleteExpense": ("delete_expense_q", "delete_expense_text", "confirm_delete"),
    "deleteJournal": ("delete_journal_q", "delete_journal_text", "confirm_delete"),
    "deleteAll": ("delete_all_q", "delete_all_text", "confirm_delete"),
    "leave": ("leave_q", "leave_text", "leave"),
}


def modal(t, kind):
    """確認視窗(設計稿:刪除這個任務? / 離開編輯畫面?)"""
    title, text, ok = MODALS[kind]
    return (f'<div class="modal-wrap"><div class="modal" role="dialog" aria-modal="true">'
            f'<h2>{esc(t(title))}</h2><p>{nl(t(text))}</p>'
            f'<button class="btn danger" data-m="ok">{esc(t(ok))}</button>'
            f'<button class="btn soft" data-m="cancel">{esc(t("cancel_keep_editing"))}</button></div></div>')


TUTORIAL_STEPS = 5


def tutorial_card(t, step):
    """新手教學卡片(設計稿:Tutorial 01–05)"""
    title, text = t("tut")[step]
    last = step == TUTORIAL_STEPS - 1
    return (f'<div class="h"><b>{step + 1:02d} / {TUTORIAL_STEPS:02d} &nbsp;{esc(title)}</b>'
            f'<img src="{IMG}panda-small.png" alt=""></div><p>{nl(text)}</p>'
            f'<div class="bar"><i style="width:{(step + 1) / TUTORIAL_STEPS * 100:.0f}%"></i></div>'
            f'<div class="acts"><button data-tut="back">{esc(t("tut_back"))}</button>'
            f'<button data-tut="hint">{esc(t("tut_hint"))}</button>'
            f'<button data-tut="skip">{esc(t("tut_skip"))}</button>'
            f'<button class="next" data-tut="next">{esc(t("tut_done") if last else t("tut_next"))}</button></div>')


# ================================================================= FORM DRAFTS
def initial_draft(kind, item_id=None, ui=None):
    """表單一開始的內容:新增時用預設值,編輯時從資料庫讀出來"""
    c = Ctx(ui, None)
    now = str((ui or {}).get("now") or "")
    if kind == "task":
        if item_id:
            task = _find(c.data["tasks"], item_id)
            return {k: task[k] for k in ("title", "date", "start", "end", "category", "note")}
        return {"title": "", "date": c.cl_date, "start": "", "end": "", "category": "Study", "note": ""}
    if kind == "expense":
        if item_id:
            e = _find(c.data["expenses"], item_id)
            return {k: e[k] for k in ("title", "amount", "kind", "category", "date", "time", "note")}
        same_day = c.ex_ref == c.day
        return {"title": "", "amount": "", "kind": "expense", "category": "Food", "date": c.ex_ref,
                "time": now if same_day else "", "note": ""}
    if kind == "journal":
        if item_id:
            j = _find(c.data["journals"], item_id)
            return {"date": j["date"], "mood": j["mood"] if j["mood"] in db.MOODS else "happy",
                    "title": j["title"], "body": j["body"], "tags": list(j["tags"]), "photo": j["photo"],
                    "photoUrl": j["photo_url"], "preview": "", "removePhoto": False}
        from_journal_tab = (ui or {}).get("from") == "journal"
        return {"date": c.jr_day if from_journal_tab else c.day, "mood": c.data["mood"] or "happy",
                "title": "", "body": "", "tags": [], "photo": "", "photoUrl": "", "preview": "",
                "removePhoto": False}
    if kind == "profile":
        return {"name": c.settings["name"], "avatar": c.settings["avatar"]}
    raise ValueError("Unknown form")


def _find(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    raise db.NotFoundError(item_id)


# 換成收入 / 支出時,類別要換成對應清單裡的
def fix_category(draft):
    options = INCOME_CATS if draft.get("kind") == "income" else EXP_CATS
    if draft.get("category") not in options:
        draft["category"] = options[0]
    return draft


# ================================================================= ENTRY POINTS
# app.js 需要的少量提示文字(其餘都在畫面 HTML 裡)
CLIENT_STRINGS = ("saved", "deleted", "photo_too_large", "conn_error")


def render(screen, params=None, ui=None, draft=None):
    """畫出一個畫面,回傳 app.js 需要的全部資訊"""
    if screen not in SCREENS and screen not in ("modal", "tutorial"):
        raise ValueError("Unknown screen")
    params = params if isinstance(params, dict) else {}
    c = Ctx(ui, draft)
    if screen == "modal":
        if params.get("kind") not in MODALS:
            raise ValueError("Unknown dialog")
        html = modal(c.t, params["kind"])
    elif screen == "tutorial":
        step = params.get("step")
        if not isinstance(step, int) or not 0 <= step < TUTORIAL_STEPS:
            raise ValueError("Unknown tutorial step")
        html = tutorial_card(c.t, step)
    else:
        if screen == "expenseForm":
            fix_category(c.draft)
        html = SCREENS[screen](c, params)
    return {
        "html": html,
        "tab": TAB_OF.get(screen),
        "form": screen in FORMS,
        "theme": c.settings["theme"],
        "lang": c.t.lang,
        "tutorial_done": c.settings["tutorial_done"],
        "needs_name": not c.settings["name"],
        "mood": c.data["mood"],
        "strings": {k: c.t(k) for k in CLIENT_STRINGS},
    }


def shell():
    """整個 App 的外框(index 頁)。畫面內容之後由 /ui/render 填入。"""
    t = Translator(db.get_settings()["language"])
    theme_name = db.get_settings()["theme"]
    tabs = "".join(
        f'<button data-tab="{tab}"><span class="glyph">{glyph}</span>{label}</button>'
        for tab, glyph, label in [("tasks", "☑", "Check List"), ("expense", "$", "Expense"), ("home", "⌂", "Home"),
                                  ("journal", "▤", "Journal"), ("settings", "⚙", "Set")])
    fonts = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700&family=Noto+Sans+TC:wght@400;500;700"
             "&family=Nunito:wght@400;600;700;800&display=swap")
    return f"""<!doctype html>
<html lang="{"en" if t.lang == "en" else "zh-Hant"}" data-theme="{theme_name}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#f4f1fc">
  <title>Trackly</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="{fonts}" rel="stylesheet">
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <div id="loading"><div class="box">
    <div class="msg"><span class="hand">{esc(t("tagline"))}</span><small>{esc(t("loading_text"))}</small></div>
    <div class="track"><i></i></div></div></div>
  <div id="app">
    <header class="brand-header"><img src="{IMG}brand-header.png" alt="Trackly — Small steps, big growth."></header>
    <main id="view"></main>
  </div>
  <nav class="tabs" id="tabs">{tabs}</nav>
  <div id="modal-root"></div>
  <div id="tutorial" hidden></div>
  <div id="toast" role="status" hidden></div>
  <script src="/static/api.js"></script>
  <script src="/static/app.js"></script>
</body>
</html>"""
