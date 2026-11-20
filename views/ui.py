"""Trackly 畫面共用的東西:格式化、Ctx(一次畫面需要的資料與狀態)、畫面註冊、共用小元件。"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from html import escape
from typing import Callable, Optional

import categories as cats
import db
from i18n import Translator

from .icons import exp_badge


IMG = "/static/img/"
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

SCREENS = {}


@dataclass(frozen=True)
class Screen:
    """一個畫面:畫 HTML 的函式、底部要亮哪個分頁、是不是有「尚未儲存」問題的表單"""
    fn: Callable
    tab: Optional[str] = None
    form: bool = False


def screen(name, tab=None, form=False):
    """註冊畫面:@screen("expenseForm", tab="expense", form=True)"""
    def register(fn):
        SCREENS[name] = Screen(fn, tab, form)
        return fn
    return register


# ---------------------------------------------------------------- form modules
FORMS = {}


def form(cls):
    """註冊表單模組:@form 放在 class ExpenseForm(Form) 上面"""
    FORMS[cls.kind] = cls()
    return cls


def find(items, item_id):
    """在清單裡找指定 id 的項目;沒有就 NotFoundError(→ 404)"""
    for item in items:
        if item["id"] == item_id:
            return item
    raise db.NotFoundError(item_id)


def next_step(root, toast, args=None, ui=None):
    """存檔 / 刪除後要 app.js 做的事:回到哪個分頁(None = 留在原畫面)、ui 要改什麼、顯示哪個提示"""
    return {"root": root, "ui": ui or {}, "toast": [toast, args or {}]}


class Form:
    """一種紀錄(支出、任務、日記)的表單模組:草稿 → 存檔 → 接下來去哪裡,都在這裡。
    app.js 只負責收集輸入,再把草稿送到 /ui/submit、/ui/delete。

    子類別要設定 kind(表單種類)、tab(存完回到的分頁)、records(Ctx.data 裡的清單名稱)、
    fields(要存的欄位),並寫 draft / save / delete / after_save。"""
    kind = tab = records = None
    fields = ()

    def initial(self, c, item_id=None):
        """表單一開始的內容:編輯時從資料庫讀出那筆紀錄"""
        return self.draft(c, find(c.data[self.records], item_id) if item_id else None)

    def submit(self, c, item_id):
        """存檔(有 id 就是編輯),回傳接下來要做的事"""
        saved = self.save(item_id, self.payload(c, c.draft))
        return self.after_save(c, item_id, saved)

    def remove(self, item_id, where):
        """刪除:從那筆紀錄自己的頁面(表單、日記內容)刪就回到分頁;從列表那一列刪就留在原畫面"""
        self.delete(item_id)
        return next_step(self.tab if where == "page" else None, "deleted")

    def payload(self, c, draft) -> dict:
        """要存進資料庫的欄位(草稿裡其他只給畫面用的東西不存)"""
        return {k: draft.get(k) for k in self.fields}

    def draft(self, c, record):
        raise NotImplementedError

    def save(self, item_id, payload):
        raise NotImplementedError

    def delete(self, item_id):
        raise NotImplementedError

    def after_save(self, c, item_id, saved):
        raise NotImplementedError


# ---------------------------------------------------------------- helpers
def esc(value):
    """放進 HTML 前先跳脫特殊字元(None 變成空字串)"""
    return escape(str(value if value is not None else ""), quote=True)


def nl(value):
    """escape 後把換行變成 <br>"""
    return esc(value).replace("\n", "<br>")


def money(n):
    """1234.5 → 1,234.5;整數不顯示小數點"""
    n = float(n)
    return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}".rstrip("0").rstrip(".")


def dollars(n):
    """-$1,234 而不是 $-1,234"""
    return ("-" if float(n) < 0 else "") + "$" + money(abs(float(n)))


def _three_digits(x):
    """大約留 3 位數字,去掉多餘的 0:1.28、12.3、128"""
    if x >= 100:
        return f"{x:.0f}"
    decimals = 2 if x < 10 else 1
    return f"{x:.{decimals}f}".rstrip("0").rstrip(".")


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
            return f"{sign}{_three_digits(a / size)}{unit}"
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
    """YYYY-MM-DD 字串 → date"""
    return datetime.strptime(iso, "%Y-%m-%d").date()


def add_days(iso, n):
    """日期往後 / 往前 n 天"""
    return (parse(iso) + timedelta(days=n)).isoformat()


def fmt_date(iso):
    """2026-11-18 → 2026 / 11 / 18"""
    y, m, d = iso.split("-")
    return f"{y} / {m} / {d}"


def fmt_short(iso):
    """2026-11-18 → 11 / 18"""
    return f"{int(iso[5:7])} / {int(iso[8:10])}"


def month_name(ym):
    """2026-11 → November"""
    return calendar.month_name[int(ym[5:7])]


def period_label(t, period):
    """日 / 週 / 月 / 年 的標籤("day" 顯示成 Today)"""
    return t("today" if period == "day" else period)


def pressed(flag):
    """aria-pressed 屬性的值"""
    return "true" if flag else "false"


def task_icon(cat):
    """任務類別的圖示(不認得的類別用 Others)"""
    return f"{IMG}task-{cats.task_key(cat).lower()}.png"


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
    """表單上目前要顯示的頭像"""
    d = c.draft
    return avatar_src(d.get("avatar"), c.settings["avatar_photo"], d.get("preview", ""))


def valid_day(value, fallback):
    """是正確的日期就回傳它,否則回傳 fallback"""
    try:
        return parse(value).isoformat()
    except (TypeError, ValueError):
        return fallback


class Ctx:
    """一次畫面需要的東西:翻譯、資料、介面狀態與表單草稿。"""

    def __init__(self, ui, draft):
        ui = ui if isinstance(ui, dict) else {}
        self.day = valid_day(ui.get("day"), date.today().isoformat())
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

    # ---- 資料庫只在畫面真的用到時才讀(確認視窗、教學卡片只需要設定)
    @cached_property
    def settings(self):
        return db.get_settings()

    @cached_property
    def mood(self):
        return db.get_mood(self.day)

    @cached_property
    def data(self):
        """所有任務、支出、日記與統計(和 db.get_all 一樣,但設定與心情沿用上面已讀的)"""
        return {"expenses": db.list_expenses(), "tasks": db.list_tasks(), "journals": db.list_journals(),
                "settings": self.settings, "mood": self.mood, "summary": db.summary_all(self.day)}

    @cached_property
    def t(self):
        return Translator(self.settings["language"])

    @cached_property
    def cats(self):
        return cats.ExpenseCategories(self.settings.get("expense_categories"))

    def wd(self, iso):
        return self.t("weekdays")[(parse(iso).weekday() + 1) % 7]

    def cat(self, name):
        return self.t(name)

    # ---- 支出類別(內建 + 使用者自訂),規則在 categories.py
    def cat_color(self, cat):
        if cat in CAT_COLOR:
            return CAT_COLOR[cat]
        i = self.cats.custom_index(cat)
        return CUSTOM_COLORS[i % len(CUSTOM_COLORS)] if i is not None else CAT_COLOR[cats.OTHERS]

    def exp_icon_html(self, cat, size=32):
        """類別的圓形小圖示;自訂類別用彩色圓 + 第一個字"""
        group = self.cats.group(cat)
        if self.cats.is_fixed(group):
            return exp_badge(group, size)
        return (f'<span class="cat-ico letter" style="width:{size}px;height:{size}px;background:{self.cat_color(group)}">'
                f'{esc(group[:1].upper())}</span>')

    @cached_property
    def ex_summary(self):
        """Expense 畫面用的統計(可能是別天,例如從日曆選的日期)"""
        return self.data["summary"] if self.ex_ref == self.day else db.summary_all(self.ex_ref)


# ---------------------------------------------------------------- shared pieces
def title_row(title, tc=False):
    """子畫面頂端的「‹ 返回 + 標題」;tc=True 用中文字體"""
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


def cat_parts(c, totals):
    """各類別的支出合計,給甜甜圈圖與圖例用。
    內建類別和 Others 一定列出;自訂類別有花費才列出。"""
    sums = dict.fromkeys(c.cats.all, 0.0)
    for name, value in (totals or {}).items():
        sums[c.cats.group(name)] += value
    return [{"key": k, "value": v, "color": c.cat_color(k)} for k, v in sums.items()
            if c.cats.is_fixed(k) or v]


def check_box(done, small=False):
    """任務前面的圓形勾選框"""
    mark = f'<img class="ico" src="{IMG}icon-check.svg" alt="">' if done else ""
    return f'<span class="check {"small" if small else ""}">{mark}</span>'


def state_screen(title, text, buttons, img="panda-small.png"):
    """置中的熊貓 + 標題 + 說明 + 按鈕(錯誤、找不到等狀態畫面)"""
    return (f'<div class="screen state"><img class="panda" src="{IMG}{img}" alt="">'
            f'<h2>{esc(title)}</h2><p>{nl(text)}</p>{buttons}</div>')


def primary(label, act, arg=None, extra_class="", style=""):
    """主要按鈕(紫色)"""
    arg_attr = f' data-arg="{esc(arg)}"' if arg is not None else ""
    return (f'<button class="btn primary {extra_class}" style="{style}" data-act="{act}"{arg_attr}>'
            f'{esc(label)}</button>')
