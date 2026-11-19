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
# 使用者自訂類別依序使用的顏色(柔和色,和設計稿的四色搭配)
CUSTOM_COLORS = ["#cbb8f0", "#b8e0d2", "#f7c9b6", "#bcd3f5", "#f2d0e8", "#d8e7b4", "#f3e1a6", "#c6c1e6"]
TAG_ICON = ('<svg class="ico" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#51407B" '
            'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12V4a1 1 0 0 1 1-1h8'
            'l9 9-9 9-9-9z"/><circle cx="7.5" cy="7.5" r="1.3"/></svg>')
TRASH_ICON = ('<svg class="ico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#51407B" '
              'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 11v6M14 11v6'
              'M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>')
CHECK_MARK = ('<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" '
              'stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5L20 7"/></svg>')


PRESET_TAGS = ["Study", "Coffee", "Exercise"]
PERIODS = ["day", "week", "month", "year"]

TAB_OF = {
    "home": "home", "welcome": "home", "nameSetup": "home", "tutorialDone": "home",
    "tasks": "tasks", "taskForm": "tasks",
    "expense": "expense", "expenseForm": "expense", "stats": "expense", "budget": "expense",
    "categories": "expense",
    "journal": "journal", "journalForm": "journal", "journalDetail": "journal", "photos": "journal",
    "search": "journal",
    "settings": "settings", "profile": "settings", "avatars": "settings", "language": "settings",
    "theme": "settings", "notif": "settings", "about": "settings", "fontSize": "settings", "data": "settings",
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


def dollars(n):
    """-$1,234 而不是 $-1,234"""
    return ("-" if float(n) < 0 else "") + "$" + money(abs(float(n)))


def short(n, lang="zh"):
    """窄的地方用的簡短金額:中文 1.28億 / 12.3萬,英文 128.1M / 12.3K(9,999 以下照常顯示)"""
    n = float(n)
    a, sign = abs(n), "-" if n < 0 else ""
    # (從多少開始用, 除以多少, 單位)
    # 快要進位時直接用下一個單位(999,999,999 → 1B,而不是 1000M)
    units = ([(9999.5e4, 1e8, "億"), (1e4, 1e4, "萬")] if lang == "zh"
             else [(999.5e6, 1e9, "B"), (999.5e3, 1e6, "M"), (1e4, 1e3, "K")])
    for start, size, unit in units:
        if a >= start:
            x = a / size
            text = f"{x:.0f}" if x >= 100 else f"{x:.2f}".rstrip("0").rstrip(".") if x < 10 else f"{x:.1f}".rstrip("0").rstrip(".")
            return f"{sign}{text}{unit}"
    return sign + money(a)


def smart(n, lang="zh", limit=9):
    """數字不長就完整顯示,太長(超過 limit 個字)才用簡短寫法"""
    full = money(abs(float(n)))
    return (("-" if float(n) < 0 else "") + full) if len(full) <= limit else short(n, lang)


def fit(text, base, box):
    """讓一串數字塞得進 box 寬度(px)的字體大小;最大 base,最小 10px"""
    # 數字約 0.62 個字寬,逗號 / 小數點較窄,中文字(萬、億)是一整個字寬
    width = sum(0.3 if ch in ",. " else 1.0 if ord(ch) > 0x2E80 else 0.62 for ch in str(text)) or 1
    return max(10, min(base, int(box / width)))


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


def exp_group(cat, known=EXP_CATS):
    """不在已知類別清單裡的,都算 Others"""
    return cat if cat in known else "Others"


def exp_icon(cat):
    return f"{IMG}cat-{exp_group(cat).lower()}.png"


def avatar_src(avatar, photo_file="", preview=""):
    """頭像圖片:剛選的預覽 > 上傳的照片 > 內建的熊貓 / 生活照"""
    if preview:
        return preview
    if avatar == "custom" and photo_file:
        return f"/photos/{photo_file}"
    return IMG + ("sample-photo.png" if avatar == "photo" else "panda-small.png")


def avatar_choices(c, act):
    """選頭像的格子:熊貓、生活照,再加一格「上傳自己的照片」"""
    d = c.draft
    current = d.get("avatar")
    tiles = "".join(
        f'<button data-act="{act}" data-arg="{a}" aria-pressed="{pressed(current == a)}">'
        f'<img src="{avatar_src(a)}" alt="{a}"></button>' for a in ("panda", "photo"))
    own = avatar_src("custom", c.settings["avatar_photo"], d.get("preview", ""))
    has_own = own.startswith(("/photos/", "blob:"))
    inner = (f'<img src="{esc(own)}" alt="">' if has_own
             else f'<span class="upload-hint">📷<br>{esc(c.t("upload_photo"))}</span>')
    tiles += (f'<label class="upload-tile" aria-pressed="{pressed(current == "custom")}">{inner}'
              f'<input type="file" accept="image/jpeg,image/png,image/gif,image/webp" data-change="avatarFile" '
              f'aria-label="{esc(c.t("upload_photo"))}"></label>')
    return f'<div class="avatar-grid three">{tiles}</div>'


def draft_avatar(c):
    d = c.draft
    return avatar_src(d.get("avatar"), c.settings["avatar_photo"], d.get("preview", ""))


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
        self.cl_show_done = cl.get("showDone", True) is not False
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

    # ---- 支出類別(內建 + 使用者自訂)
    @property
    def custom_cats(self):
        return list(self.settings.get("expense_categories") or [])

    @property
    def exp_cats(self):
        """Food, Transport, Shopping, 自訂…, Others"""
        return EXP_CATS[:3] + self.custom_cats + ["Others"]

    def exp_group(self, cat):
        return exp_group(cat, self.exp_cats)

    def cat_color(self, cat):
        if cat in CAT_COLOR:
            return CAT_COLOR[cat]
        custom = self.custom_cats
        return CUSTOM_COLORS[custom.index(cat) % len(CUSTOM_COLORS)] if cat in custom else CAT_COLOR["Others"]

    def exp_icon_html(self, cat, size=32):
        """類別的圓形小圖示;自訂類別用彩色圓 + 第一個字"""
        group = self.exp_group(cat)
        if group in EXP_CATS:
            return f'<img class="cat-ico" style="width:{size}px;height:{size}px" src="{exp_icon(group)}" alt="">'
        return (f'<span class="cat-ico letter" style="width:{size}px;height:{size}px;background:{self.cat_color(group)}">'
                f'{esc(group[:1].upper())}</span>')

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


def cat_parts(c, categories):
    """各類別的支出合計(內建三類 + 自訂類別 + Others),給甜甜圈圖與圖例用"""
    keys = c.exp_cats
    sums = dict.fromkeys(keys, 0.0)
    for name, value in (categories or {}).items():
        sums[c.exp_group(name)] += value
    return [{"key": k, "value": sums[k], "color": c.cat_color(k)} for k in keys]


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
    change = (f'<button class="photo-chip" data-act="changePhoto" data-arg="{journal["id"] if journal else ""}">'
              f'📷 {esc(t("change_photo"))}</button>')
    if journal and journal["photo_url"]:
        photo = (f'<img src="{esc(journal["photo_url"])}" alt="">'
                 f'<span class="sticky-note"><span class="txt">{esc(journal["title"])}</span>'
                 f'<span class="more">{esc(t("read_journal"))}</span></span>')
    else:
        photo = f'<img src="{IMG}home-photo.png" alt="">'
    photo_act = f'data-act="openJournal" data-arg="{journal["id"]}"' if journal else 'data-act="newJournal"'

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

    period = c.home_period
    s = data["summary"][period]
    parts = [x for x in cat_parts(c, s["categories"]) if x["key"] in EXP_CATS or x["value"]][:4]
    legend = "".join(
        f'<div class="r">{c.exp_icon_html(x["key"], 18)}'
        f'<i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'<span class="n">{esc(c.cat(x["key"]))}</span><b>$</b>'
        f'<b style="min-width:34px;text-align:right">{short(x["value"], t.lang)}</b></div>' for x in parts)
    badge = t("today") if period == "day" else t(period)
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


# ================================================================= CHECK LIST
def tasks_screen(c, p):
    t, date_, cat = c.t, c.cl_date, c.cl_cat
    day_tasks = [x for x in c.data["tasks"] if x["date"] == date_]
    done = sum(1 for x in day_tasks if x["done"])
    left = len(day_tasks) - done

    def in_cat(x, k):
        return k == "all" or x["category"] == k or (k == "Others" and x["category"] not in TASK_CATS)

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
        return f"var(--pill-{(category if category in TASK_CATS else 'Others').lower()})"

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


def task_form(c, p):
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


PICKERS = {
    "taskCategory": ("category", "task_category_title", lambda c: TASK_CATS),
    "expenseCategory": ("category", "expense_category_title",
                        lambda c: INCOME_CATS if c.draft.get("kind") == "income" else c.exp_cats),
}


def pick(c, p):
    """選項清單(設計稿:任務類別 / 支出類別)"""
    field, title, options = PICKERS.get(p.get("kind"), PICKERS["taskCategory"])
    current = c.draft.get(field)
    items = "".join(
        f'<button class="option" data-act="pickValue" data-arg="{esc(o)}" aria-pressed="{pressed(o == current)}">'
        f'{esc(c.cat(o))}</button>' for o in options(c))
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
    """比上一期多 / 少幾 %;上一期沒有花費時顯示 New"""
    if not s["prev_expense"]:
        if not s["expense"]:
            return ""
        return (f'<div class="trend"><span style="font-size:18px">↑</span><span><b>{esc(c.t("new_label"))}</b>'
                f'<small>{esc(c.t("nothing_prev")[c.ex_period])}</small></span></div>')
    pct = round((s["expense"] - s["prev_expense"]) / s["prev_expense"] * 100)
    arrow = "↓" if pct <= 0 else "↑"
    return (f'<div class="trend"><span style="font-size:20px">{arrow}</span><span><b>{abs(pct)}%</b>'
            f'<small>{esc(c.t("than_prev")[c.ex_period])}</small></span></div>')


def period_entries(c):
    s = c.ex_summary[c.ex_period]
    rows = [e for e in c.data["expenses"] if s["start"] <= e["date"] <= s["end"]]
    if c.ex_cat != "all":
        rows = [e for e in rows if e["kind"] == "expense" and c.exp_group(e["category"]) == c.ex_cat]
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


def budget_card(c):
    """每月預算卡片:未設定時是虛線提示,設定後顯示本月還能花多少"""
    t = c.t
    budget = c.settings.get("monthly_budget") or 0
    if not budget:
        return (f'<button class="budget-card empty" data-act="go" data-arg="budget"><span class="plus">＋</span>'
                f'<span style="flex:1"><b>{esc(t("budget_cta"))}</b><small>{esc(t("budget_cta_sub"))}</small></span>'
                f'<span class="chev">›</span></button>')
    spent = c.ex_summary["month"]["expense"]
    left = budget - spent
    pct = min(100, spent / budget * 100)
    lang = t.lang
    status = t("budget_left", smart(left, lang)) if left >= 0 else t("budget_over", smart(-left, lang))
    return (f'<button class="budget-card {"over" if left < 0 else ""}" data-act="go" data-arg="budget">'
            f'<span style="flex:1;min-width:0"><b>{esc(t("budget_status", smart(spent, lang), smart(budget, lang)))}</b>'
            f'<small>{esc(status)}</small><span class="bar"><i style="width:{pct:.0f}%"></i></span></span>'
            f'<span class="chev">›</span></button>')


def budget(c, p):
    """設定每月預算"""
    t = c.t
    value = c.settings.get("monthly_budget") or ""
    clear = (f'<button class="btn soft" data-act="clearBudget">{esc(t("budget_clear"))}</button>' if value else "")
    return f"""<div class="screen"><div class="form-card">{title_row(t("budget_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 0">{esc(t("budget_sub"))}</p>
      <label class="field-label">{esc(t("amount"))}</label>
      <label class="row-input"><span style="color:var(--muted)">$</span><input id="budget-input" type="number" inputmode="decimal" min="0" step="any" value="{esc(value)}" placeholder="{esc(t("budget_ph"))}"></label>
      <div class="form-actions">{primary(t("budget_save"), "saveBudget", extra_class="center")}{clear}</div></div></div>"""


def categories(c, p):
    """管理自訂支出類別"""
    t = c.t
    custom = c.custom_cats
    rows = "".join(
        f'<div class="list-row">{c.exp_icon_html(name)}<span style="flex:1">{esc(name)}</span>'
        f'<button class="trash" data-act="removeCategory" data-arg="{esc(name)}" aria-label="{esc(t("remove"))}">{TRASH_ICON}</button></div>'
        for name in custom) or f'<p class="empty-msg">{esc(t("no_custom"))}</p>'
    builtin = "".join(f'<span class="pill" style="background:{CAT_COLOR[k]};color:#39305f">{esc(t(k))}</span>' for k in EXP_CATS)
    return f"""<div class="screen"><div class="form-card">{title_row(t("categories_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 10px">{nl(t("categories_sub"))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">{builtin}</div>
      <div class="list-card">{rows}</div>
      <div class="tag-custom" style="margin-top:16px"><input class="box" id="category-input" maxlength="20" placeholder="{esc(t("category_ph"))}">
        <button data-act="addCategory">{esc(t("add_category"))}</button></div></div></div>"""


def expense_screen(c, p):
    t = c.t
    s = c.ex_summary[c.ex_period]
    parts = cat_parts(c, s["categories"])
    shown_parts = [x for x in parts if x["key"] in EXP_CATS or x["value"]]
    legend = "".join(
        f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'{esc(c.cat(x["key"]))}<b>$&nbsp;{short(x["value"], t.lang)}</b></div>' for x in shown_parts[:6])
    chip_icons = [("all", f'<img class="ico" src="{IMG}icon-all.svg" alt="">'),
                  ("Food", f'<img src="{IMG}glyph-food.png" alt="">'),
                  ("Transport", f'<img src="{IMG}glyph-transport.png" alt="">'),
                  ("Shopping", f'<img src="{IMG}glyph-shopping.png" alt="">')]
    chip_icons += [(name, TAG_ICON) for name in c.custom_cats]
    chip_icons += [("Others", f'<img class="ico" src="{IMG}icon-others.svg" alt="">')]
    chips = "".join(f'<button class="chip5" data-act="exCat" data-arg="{esc(k)}" aria-pressed="{pressed(c.ex_cat == k)}">'
                    f'{icon}<span class="lbl">{esc(t(k))}</span></button>' for k, icon in chip_icons)
    chips += (f'<button class="chip5 add" data-act="go" data-arg="categories"><span class="plus">＋</span>'
              f'<span class="lbl">{esc(t("add_category"))}</span></button>')

    rows = []
    for e in period_entries(c):
        note = f' &nbsp;•&nbsp; {esc(e["note"])}' if e["note"] else ""
        when = f' · {fmt_short(e["date"])}' if c.ex_period != "day" else ""
        sign = "+" if e["kind"] == "income" else "$"
        icon = (f'<img class="cat-ico" src="{exp_icon("Others")}" alt="">' if e["kind"] == "income"
                else c.exp_icon_html(e["category"]))
        rows.append(f"""
      <div class="list-row exp-row">
        <button class="row-main" data-act="editExpense" data-arg="{e["id"]}">{icon}
          <span class="row-text"><span class="t">{esc(c.cat(e["category"]))}</span>
          <span class="s">{esc(e["title"])}{note}{when}</span></span>
          <span class="tm">{esc(e["time"])}</span>
          <span class="amt {e["kind"]}" style="font-size:{fit(sign + money(e["amount"]), 20, 104)}px">{sign}&nbsp;{money(e["amount"])}</span></button>
        <button class="trash" data-act="deleteExpenseRow" data-arg="{e["id"]}" aria-label="{esc(t("delete"))}">{TRASH_ICON}</button>
      </div>""")
    listing = "".join(rows) or f'<p class="empty-msg">{esc(t("no_expenses"))}</p>'
    label, rng = period_heading(c)
    income = (f'<div class="note" style="margin-top:6px">'
              f'{esc(t("income_balance", "$" + smart(s["income"], t.lang), ("-$" if s["total"] < 0 else "$") + smart(abs(s["total"]), t.lang)))}</div>'
              if s["income"] else "")
    center_num = short(s["expense"], t.lang)
    center = (f'<b style="font:700 {fit(center_num, 18, 50)}px var(--font)">{center_num}</b>'
              f'<small style="font-size:10px;color:var(--muted)">{esc(t("total"))}</small>')
    big = "$" + smart(s["expense"], t.lang, limit=7)
    flip = "transform:scaleY(-1)" if c.ex_asc else ""

    return f"""<div class="screen tight"><section class="exp-wrap">
      <div class="period-bar">{period_tabs(c, "exPeriod")}
        <button class="icon-btn" data-act="openCalendar" data-arg="expense" aria-label="{esc(t("calendar_btn"))}"><img class="ico" src="{IMG}icon-expense-calendar.svg" alt=""></button></div>
      <button class="total-card" data-act="openStats">
        <div style="flex:1;min-width:0"><div class="hand">{esc(t("total_expense"))}</div>
          <div class="amt" title="{dollars(s["expense"])}" style="font-size:{fit(big, 42, 100)}px">{big}</div>{trend(c, s)}{income}</div>
        {donut(84, 14, shown_parts, center)}
        <div class="legend-sm" style="width:88px">{legend}</div>
      </button>
      {budget_card(c)}
      <div class="chips-scroll">{chips}</div>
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
    parts = [x for x in cat_parts(c, s["categories"]) if x["key"] in EXP_CATS or x["value"]]
    label, _ = period_heading(c)
    chips = "".join(
        f'<button class="option" style="justify-content:center;{"background:var(--soft-2)" if c.ex_period == k else ""}" '
        f'data-act="exPeriod" data-arg="{k}">{esc(t("today" if k == "day" else k))}</button>' for k in PERIODS)
    rows = "".join(
        f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:12px;height:12px"></i>'
        f'{esc(c.cat(x["key"]))}<b>{money(x["value"])}</b></div>' for x in parts)
    return f"""<div class="screen">{title_row(t("statistics"))}
      <p class="subtitle">{esc(t("stats_sub"))}</p>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px">{chips}</div>
      <div class="stats-card">
        <div class="head">{esc(label)} · {esc(t("total_expense"))}</div>
        <div class="big" style="font-size:{fit(money(s["expense"]), 34, 290)}px">{money(s["expense"])}</div><div class="cur">{esc(t("ntd"))}</div>
        <div style="display:flex;justify-content:center;margin:18px 0 22px">{donut(144, 24, parts)}</div>
        <b style="font:700 16px var(--font-tc)">{esc(t("by_category"))}</b>
        <div class="stats-list" style="margin-top:10px">{rows}</div>
      </div></div>"""


def expense_form(c, p):
    t, d = c.t, c.draft
    kind = d.get("kind", "expense")
    delete = (f'<button class="btn danger" data-act="deleteExpense">{esc(t("delete_expense"))}</button>'
              if p.get("id") else "")
    return f"""<div class="screen"><div class="form-card">
      {title_row(t("edit_expense") if p.get("id") else t("add_expense"))}
      <p class="note" style="margin:6px 0 0">{esc(t("expense_form_note"))}</p>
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
      <button class="row-input" data-act="pick" data-arg="expenseCategory">{c.exp_icon_html(d.get("category", ""), 22)}{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="200" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_expense"), "saveExpense", extra_class="center")}{delete}</div></div></div>"""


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

    def row(act, icon, label, value=""):
        val = f'<span class="val">{esc(value)}</span>' if value else ""
        return (f'<button class="set-row" data-act="{act}"><span class="ic">{icon}</span>{esc(label)}'
                f'{val}<span class="chev">›</span></button>')

    dark = s["theme"] == "dark"
    theme_row = (f'<div class="set-row theme-row"><span class="ic">◐</span>{esc(t("theme"))}'
                 f'<span class="val">{"Dark" if dark else "Light"}</span>'
                 f'<button class="switch" role="switch" aria-checked="{pressed(dark)}" data-act="toggleTheme" '
                 f'aria-label="{esc(t("theme"))}"><i></i></button></div>')
    font_label = t("font_" + s["font_size"])
    lang_label = "繁體中文" if s["language"] == "zh" else "English"
    notif_label = s["notify_time"] if s["notifications"] else t("off")
    budget_label = "$" + smart(s["monthly_budget"], t.lang) if s["monthly_budget"] else t("not_set")
    return f"""<div class="screen">
      <h1 class="page-title">{esc(t("settings"))}</h1><p class="subtitle">{esc(t("settings_sub"))}</p>
      <button class="profile-card" data-act="go" data-arg="profile"><img class="avatar" src="{avatar_src(s["avatar"], s["avatar_photo"])}" alt="">
        <span><b>{esc(s["name"])}</b><small>{esc(t("edit_profile"))}</small></span></button>
      <h3 class="group">{esc(t("group_prefs"))}</h3>
      <div class="set-list">
        {theme_row}
        {row("openFont", "✎", t("font_size"), font_label)}
        {row("openLanguage", "文", t("language"), lang_label)}
        {row("openNotif", "◉", t("notifications"), notif_label)}
      </div>
      <h3 class="group">{esc(t("group_money"))}</h3>
      <div class="set-list">
        {row("go", "$", t("budget_title"), budget_label).replace('data-act="go"', 'data-act="go" data-arg="budget"')}
        {row("go", "＃", t("categories_title"), t("n_custom", len(c.custom_cats))).replace('data-act="go"', 'data-act="go" data-arg="categories"')}
      </div>
      <h3 class="group">{esc(t("group_data"))}</h3>
      <div class="set-list">{row("go", "⤓", t("data_row")).replace('data-act="go"', 'data-act="go" data-arg="data"')}</div>
      <h3 class="group">{esc(t("group_other"))}</h3>
      <div class="set-list">
        {row("openAbout", "♡", t("about"))}
        {row("replayTutorial", "↻", t("replay_tutorial"))}
      </div>
      <p class="foot-note">{esc(t("version"))}</p></div>"""


def font_size(c, p):
    t = c.t
    return _option_screen(c, t("font_title"), t("font_sub"), "setFont", c.settings["font_size"],
                          [(k, t("font_" + k)) for k in db.FONT_SIZES], "")


def data_screen(c, p):
    t, d = c.t, c.data
    counts = t("data_counts", len(d["tasks"]), len(d["expenses"]), len(d["journals"]))
    return f"""<div class="screen">{title_row(t("data_title"))}
      <p class="note" style="margin:24px 0 12px">{esc(t("data_sub"))}</p>
      <div class="status-card" style="margin:12px 0 30px">{esc(counts)}</div>
      <button class="btn danger" data-act="deleteAll">✕&nbsp; {esc(t("delete_all"))}</button></div>"""


def profile(c, p):
    t, d = c.t, c.draft
    return f"""<div class="screen">{title_row(t("profile"))}
      <img class="avatar big" src="{esc(draft_avatar(c))}" alt="">
      <button class="btn soft" data-act="go" data-arg="avatars">{esc(t("change_avatar"))}</button>
      <label class="field-label" style="margin-top:36px">{esc(t("nickname"))}</label>
      <input class="box" data-bind="name" maxlength="20" value="{esc(d.get("name"))}">
      <p class="note" style="margin:18px 0 60px">{esc(t("profile_note"))}</p>
      {primary(t("save_changes"), "saveProfile")}</div>"""


def avatars(c, p):
    t = c.t
    return (f'<div class="screen">{title_row(t("choose_avatar"), t.lang == "zh")}'
            f'<p class="note" style="margin-top:20px">{esc(t("choose_avatar_sub"))}</p>'
            f'{avatar_choices(c, "pickAvatar")}</div>')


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
    return state_screen(c.t("check_again"), message, primary(c.t("error_back"), "back", extra_class="center"))


def tutorial_done(c, p):
    """教學完成畫面"""
    t = c.t
    items = "".join(f'<li>{CHECK_MARK}<span>{esc(x)}</span></li>' for x in t("tut_done_items"))
    return f"""<div class="screen tut-done">
      <div class="confetti">🎉 ✨ 🌷 ✨ 🎉</div>
      <img class="panda" src="{IMG}panda-leaves.png" alt="">
      <h1>{esc(t("tut_done_title"))}</h1><p class="note">{esc(t("tut_done_sub"))}</p>
      <ul>{items}</ul>
      {primary(t("start_my_day"), "finishTutorialDone", extra_class="center")}
      <button class="btn soft center" data-act="replayTutorial">{esc(t("watch_again"))}</button></div>"""


SCREENS = {
    "home": home, "tasks": tasks_screen, "taskForm": task_form, "pick": pick,
    "expense": expense_screen, "stats": stats, "expenseForm": expense_form, "budget": budget,
    "categories": categories, "calendar": calendar_screen, "journal": journal_screen,
    "journalForm": journal_form, "photos": photos, "journalDetail": journal_detail, "search": search,
    "searchResults": search_results, "settings": settings_screen, "profile": profile, "avatars": avatars,
    "language": language, "theme": theme, "notif": notif, "about": about, "fontSize": font_size,
    "data": data_screen, "welcome": welcome, "error": error, "nameSetup": name_setup,
    "tutorialDone": tutorial_done,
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


TUTORIAL_STEPS = 8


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
        return {"name": c.settings["name"], "avatar": c.settings["avatar"], "preview": ""}
    raise ValueError("Unknown form")


def _find(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    raise db.NotFoundError(item_id)


# 換成收入 / 支出時,類別要換成對應清單裡的
def fix_category(draft, expense_options=EXP_CATS):
    options = INCOME_CATS if draft.get("kind") == "income" else expense_options
    if draft.get("category") not in options:
        draft["category"] = options[0]
    return draft


# ================================================================= ENTRY POINTS
CLIENT_STRINGS = ("saved", "deleted", "photo_too_large", "conn_error", "task_added", "task_updated",
                  "expense_added", "expense_updated", "journal_saved_toast")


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
            fix_category(c.draft, c.exp_cats)
        html = SCREENS[screen](c, params)
    return {
        "html": html,
        "tab": TAB_OF.get(screen),
        "form": screen in FORMS,
        "theme": c.settings["theme"],
        "font": c.settings["font_size"],
        "lang": c.t.lang,
        "tutorial_done": c.settings["tutorial_done"],
        "needs_name": not c.settings["name"],
        "mood": c.data["mood"],
        "strings": {k: c.t(k) for k in CLIENT_STRINGS},
    }


def shell():
    """整個 App 的外框(index 頁)。畫面內容之後由 /ui/render 填入。"""
    t = Translator(db.get_settings()["language"])
    settings = db.get_settings()
    theme_name, font = settings["theme"], settings["font_size"]
    tabs = "".join(
        f'<button data-tab="{tab}"><span class="glyph">{glyph}</span>{label}</button>'
        for tab, glyph, label in [("tasks", "☑", "Check List"), ("expense", "$", "Expense"), ("home", "⌂", "Home"),
                                  ("journal", "▤", "Journal"), ("settings", "⚙", "Settings")])
    fonts = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700&family=Noto+Sans+TC:wght@400;500;700"
             "&family=Nunito:wght@400;600;700;800&display=swap")
    return f"""<!doctype html>
<html lang="{"en" if t.lang == "en" else "zh-Hant"}" data-theme="{theme_name}" data-font="{font}">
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
  <div id="app">
    <div id="scroller">
      <header class="brand-header"><img src="{IMG}brand-header.png" alt="Trackly — Small steps, big growth."></header>
      <main id="view"></main>
    </div>
    <nav class="tabs" id="tabs">{tabs}</nav>
    <div id="modal-root"></div>
    <div id="tutorial" hidden></div>
    <div id="toast" role="status" hidden></div>
    <div id="loading"><div class="box">
      <div class="msg"><span class="hand">{esc(t("tagline"))}</span><small>{esc(t("loading_text"))}</small></div>
      <div class="track"><i></i></div></div></div>
  </div>
  <script src="/static/api.js"></script>
  <script src="/static/app.js"></script>
</body>
</html>"""
