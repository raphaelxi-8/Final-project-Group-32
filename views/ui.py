"""Trackly 畫面共用的東西:格式化、Ctx(一次畫面需要的資料與狀態)、畫面註冊、共用小元件。
Shared pieces for Trackly screens: number/date formatting, Ctx (the data and state one
screen needs), the screen registry, form modules and small reusable HTML parts."""

import calendar
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from html import escape
from typing import Callable, Optional

import categories as cats
import db
import moods
from i18n import Translator

from .icons import cat_badge, pick_badge, pick_glyph


IMG = "/static/img/"
# 類別顏色用 CSS 變數,深色模式時 style.css 會換成另一組顏色
# Category colours are CSS variables, so style.css can swap them in dark mode
CAT_COLOR = {"Food": "var(--cat-food)", "Transport": "var(--cat-transport)",
             "Shopping": "var(--cat-shopping)", "Others": "var(--cat-others)"}
# 使用者自訂類別依序使用的顏色(柔和色,和設計稿的四色搭配)
# Colours used in order for the user's own categories (soft colours that suit the design's four)
CUSTOM_COLORS = ["#cbb8f0", "#b8e0d2", "#f7c9b6", "#bcd3f5", "#f2d0e8", "#d8e7b4", "#f3e1a6", "#c6c1e6"]
# 小圖示直接寫成 SVG(向量圖)文字 / small icons written directly as SVG (vector image) text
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

# 畫面名稱 → Screen;由下面的 @screen 填入
# Screen name → Screen; filled in by @screen below
SCREENS = {}


# @dataclass:自動幫 class 產生 __init__ 等;frozen=True 表示建立後不能修改
# @dataclass writes __init__ etc. for us; frozen=True means it can't be changed after creation
@dataclass(frozen=True)
class Screen:
    """一個畫面:畫 HTML 的函式、底部要亮哪個分頁、是不是有「尚未儲存」問題的表單
    One screen: the function that draws its HTML, which bottom tab to highlight, and
    whether it's a form (so leaving it asks about unsaved changes)."""
    fn: Callable
    # 分頁名稱,或「參數 → 分頁名稱」的函式 / a tab name, or a function params → tab name
    tab: Optional[str | Callable] = None
    form: bool = False


def screen(name, tab=None, form=False):
    """註冊畫面:@screen("expenseForm", tab="expense", form=True)
    Register a screen: put @screen("expenseForm", tab="expense", form=True) above its function.
    A decorator is a function that receives the function below it; here we just store it
    in SCREENS and give it back unchanged."""
    def register(fn):
        SCREENS[name] = Screen(fn, tab, form)
        return fn
    return register


# ---------------------------------------------------------------- form modules(表單模組)
# 表單種類 → 表單物件,例如 "expense" → ExpenseForm()
# Form kind → form object, e.g. "expense" → ExpenseForm()
FORMS = {}


def form(cls):
    """註冊表單模組:@form 放在 class ExpenseForm(Form) 上面
    Register a form module: put @form above class ExpenseForm(Form)."""
    FORMS[cls.kind] = cls()
    return cls


def find(items, item_id):
    """在清單裡找指定 id 的項目;沒有就 NotFoundError(→ 404)
    Find the item with this id in a list; NotFoundError (→ 404) if it isn't there."""
    for item in items:
        if item["id"] == item_id:
            return item
    raise db.NotFoundError(item_id)


def next_step(root, toast, args=None, ui=None, cheer=None):
    """存檔 / 刪除後要 app.js 做的事:回到哪個分頁(None = 留在原畫面)、ui 要改什麼、顯示哪個提示,
    以及熊貓的加油話(cheer,見 panda.py;刪除時是 None)
    What app.js should do after a save / delete: which tab to go back to (None = stay),
    what to change in ui, which toast to show, and the panda's cheer (see panda.py;
    None after a delete)."""
    return {"root": root, "ui": ui or {}, "toast": [toast, args or {}], "cheer": cheer}


class Form:
    """一種紀錄(支出、任務、日記)的表單模組:草稿 → 存檔 → 接下來去哪裡,都在這裡。
    app.js 只負責收集輸入,再把草稿送到 /ui/submit、/ui/delete。

    子類別要設定 kind(表單種類)、tab(存完回到的分頁)、records(Ctx.data 裡的清單名稱)、
    fields(要存的欄位),並寫 draft / save / delete / after_save。

    The form module for one kind of record (expense, task, journal): draft → save →
    where to go next all live here. app.js only collects the input and sends the draft
    to /ui/submit or /ui/delete.

    A subclass sets kind (form name), tab (tab to return to after saving), records (the
    list's name in Ctx.data) and fields (what gets saved), and writes draft / save /
    delete / after_save. The base class below does the shared steps."""
    kind = tab = records = None
    fields = ()

    def initial(self, c, item_id=None):
        """表單一開始的內容:編輯時從資料庫讀出那筆紀錄
        Starting form values: when editing, load that record from the database."""
        if item_id:
            return self.draft(c, find(c.data[self.records], item_id))
        return self.draft(c, None)

    def submit(self, c, item_id):
        """存檔(有 id 就是編輯),回傳接下來要做的事
        Save (an id means editing an existing record) and return what to do next."""
        saved = self.save(item_id, self.payload(c, c.draft))
        return self.after_save(c, item_id, saved)

    def remove(self, item_id, where):
        """刪除:從那筆紀錄自己的頁面(表單、日記內容)刪就回到分頁;從列表那一列刪就留在原畫面
        Delete: from the record's own page (form, journal detail) go back to the tab;
        from a list row stay where you are."""
        self.delete(item_id)
        return next_step(self.tab if where == "page" else None, "deleted")

    def payload(self, c, draft) -> dict:
        """要存進資料庫的欄位(草稿裡其他只給畫面用的東西不存)
        The fields to store (anything else in the draft is only for the screen)."""
        return {k: draft.get(k) for k in self.fields}

    # 下面四個由子類別實作;沒實作就呼叫會出錯
    # The four below must be written by each subclass; calling them here raises an error
    def draft(self, c, record):
        raise NotImplementedError

    def save(self, item_id, payload):
        raise NotImplementedError

    def delete(self, item_id):
        raise NotImplementedError

    def after_save(self, c, item_id, saved):
        raise NotImplementedError


# ---------------------------------------------------------------- helpers(小工具 / helpers)
def esc(value):
    """放進 HTML 前先跳脫特殊字元(None 變成空字串)
    Escape special characters before putting text into HTML (None becomes "").
    This stops text like "<script>" typed by a user from running as code."""
    return escape(str(value if value is not None else ""), quote=True)


def nl(value):
    """escape 後把換行變成 <br> / Escape, then turn line breaks into <br>."""
    return esc(value).replace("\n", "<br>")


def money(n):
    """1234.5 → 1,234.5;整數不顯示小數點
    1234.5 → "1,234.5"; whole numbers show no decimal point."""
    n = float(n)
    # :,.0f = 加千分位逗號、0 位小數 / add thousands commas, 0 decimals
    return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}".rstrip("0").rstrip(".")


def dollars(n):
    """-$1,234 而不是 $-1,234 / "-$1,234" rather than "$-1,234"."""
    return ("-" if float(n) < 0 else "") + "$" + money(abs(float(n)))


def _three_digits(x):
    """大約留 3 位數字,去掉多餘的 0:1.28、12.3、128。
    多的位數直接捨去(不四捨五入),所以不會比實際的數字大(99.99 → 99.9,不是 100)
    Keep about 3 digits and drop trailing zeros: 1.28, 12.3, 128.
    Extra digits are cut off (never rounded up), so it never shows more than the real value
    (99.99 → 99.9, not 100)."""
    decimals = 0 if x >= 100 else 2 if x < 10 else 1
    # 加一點點 1e-9:避免 2.3 存成 2.2999999 被捨成 2.29 / the tiny 1e-9 stops 2.3 (stored as 2.2999999) becoming 2.29
    cut = math.floor(x * 10 ** decimals + 1e-9) / 10 ** decimals
    return f"{cut:.{decimals}f}".rstrip("0").rstrip(".") if decimals else f"{cut:.0f}"


def short(n, lang="zh"):
    """窄的地方用的簡短金額:中文 1.28億 / 12.3萬,英文 128.1M / 12.3K(9,999 以下照常顯示)
    Short amounts for narrow spots: Chinese 1.28億 / 12.3萬, English 128.1M / 12.3K
    (9,999 and below are shown normally)."""
    n = float(n)
    a, sign = abs(n), "-" if n < 0 else ""
    # (從多少開始用, 除以多少, 單位) / (use from this size, divide by, unit)
    # 數字只捨去不進位,所以 999,999 → 99.9萬 / 999K,不會變成比實際大的 100萬 / 1M
    # Digits are only cut, never rounded up, so 999,999 → 99.9萬 / 999K, never the bigger 100萬 / 1M
    units = ([(1e8, 1e8, "億"), (1e4, 1e4, "萬")] if lang == "zh"
             else [(1e9, 1e9, "B"), (1e6, 1e6, "M"), (1e4, 1e3, "K")])
    for start, size, unit in units:
        if a >= start:
            return f"{sign}{_three_digits(a / size)}{unit}"
    return sign + money(a)


def smart(n, lang="zh", limit=9):
    """數字不長就完整顯示,太長(超過 limit 個字)才用簡短寫法
    Show the full number if it's short; use the short form only when it's longer than limit."""
    full = money(abs(float(n)))
    return (("-" if float(n) < 0 else "") + full) if len(full) <= limit else short(n, lang)


def text_em(text):
    """一串字大約有幾個「字體大小」寬(1 = 和字體大小一樣寬)
    About how many font-sizes wide a piece of text is (1 = as wide as the font size)."""
    # 數字約 0.62 個字寬,逗號 / 小數點 / 空白較窄,大寫字母(K、M、B)較寬,中文字(萬、億)是一整個字寬
    # Digits are about 0.62 of the font size wide, commas / dots / spaces narrower,
    # capitals (K, M, B) wider, Chinese characters a full width
    def one(ch):
        if ch in ",.:  ":
            return 0.3
        if ord(ch) > 0x2E80:
            return 1.0
        return 0.8 if ch.isupper() else 0.62
    return sum(one(ch) for ch in str(text)) or 1


def fit(text, base, box, low=10):
    """讓一串數字塞得進 box 寬度(px)的字體大小;最大 base,最小 low
    A font size that makes the text fit in box pixels wide; at most base, at least low."""
    return max(low, min(base, int(box / text_em(text))))


# 畫面最窄要顧到多寬(px):360 寬的手機 + 「大」字體(放大 1.12 倍)≈ 320
# The narrowest screen we plan for (px): a 360-wide phone with the "large" font (zoomed 1.12×) ≈ 320
NARROW = 320


@dataclass(frozen=True)
class Amount:
    """要顯示的金額:文字和字體大小(px)/ An amount to show: its text and font size (px)."""
    text: str
    px: int

    @property
    def html(self):
        """放進 HTML 的寫法(不換行空白寫成 &nbsp;)/ The text for HTML (no-break spaces as &nbsp;)."""
        return self.text.replace(NBSP, "&nbsp;")


# 不換行的空白:"$ 120" 的 $ 和數字不會被拆到兩行 / a no-break space: "$ 120" never splits over two lines
NBSP = " "

def money_fit(n, lang="zh", base=20, box=100, low=10, prefix="$"):
    """在 box 寬(px)的地方顯示金額:先縮小字體顯示完整數字;
    要縮到比 low 還小才放得下時,才改用簡短寫法(1.23億 / 1.23M)。數字永遠不會被切掉。
    Show an amount in a box px wide: shrink the font first and show the full number;
    only when it would need a font smaller than low does it switch to the short form
    (1.23億 / 1.23M). The number is never cut off.

    box = 最窄的畫面(NARROW)時那個位置有多寬 / how wide that spot is on the narrowest screen (NARROW)
    prefix = 數字前面的符號,例如 "$" 或 "+ " / what goes before the number, e.g. "$" or "+ "."""
    n = float(n)
    sign = "-" if n < 0 else ""
    full = sign + prefix + money(abs(n))
    if box / text_em(full) >= low:
        return Amount(full, min(base, int(box / text_em(full))))
    brief = sign + prefix + short(abs(n), lang)
    # 簡短寫法最多 6、7 個字,一定放得下;萬一還是太寬也只縮小,不會超出
    # The short form is at most 6–7 characters so it fits; if not, it only shrinks, never spills
    return Amount(brief, max(1, min(base, int(box / text_em(brief)))))


def fluid(text, base, share=1.0):
    """隨盒子寬度變大小的字體(CSS):盒子要有 container-type(見 style.css 的 .fitbox),
    字最大 base px,盒子窄的時候縮小到剛好塞得下。手機越寬字越大,窄的時候也不會被切掉。
    share = 文字最多用盒子寬度的幾成(1.0 = 全部)。
    A font size (CSS) that follows the box's width: the box needs container-type (see .fitbox
    in style.css); at most base px, smaller when the box is narrow so the text just fits.
    Wider phones get bigger text, and narrow ones never cut it off.
    share = how much of the box's width the text may use (1.0 = all of it).
    cqi = 盒子寬度的 1% / 1% of the box's width."""
    return f"min({base}px, {96 * share / text_em(text):.2f}cqi)"


def parse(iso):
    """YYYY-MM-DD 字串 → date / "YYYY-MM-DD" string → date object."""
    return datetime.strptime(iso, "%Y-%m-%d").date()


def add_days(iso, n):
    """日期往後 / 往前 n 天 / Move a date n days forward (or back if n is negative)."""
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


def period_label(t, period, now=True):
    """日 / 週 / 月 / 年 的標籤("day" 顯示成 Today;now=False = 正在看別天,顯示成 Day)
    Label for day / week / month / year ("day" shows as "Today", or as "Day" when
    now=False, i.e. when looking at another day)."""
    if period == "day":
        return t("today" if now else "one_day")
    return t(period)


def pressed(flag):
    """aria-pressed 屬性的值(讓螢幕閱讀器和 CSS 知道按鈕有沒有被選)
    Value for aria-pressed (tells screen readers and the CSS whether a button is selected)."""
    return "true" if flag else "false"


def avatar_src(avatar, photo_file="", preview=""):
    """頭像圖片:剛選的預覽 > 上傳的照片 > 內建的熊貓 / 生活照
    Avatar image, in priority order: just-picked preview > uploaded photo > built-in panda / photo."""
    if preview:
        return preview
    if avatar == "custom" and photo_file:
        return f"/photos/{photo_file}"
    return IMG + ("sample-photo.png" if avatar == "photo" else "panda-small.png")


def avatar_choices(c, act):
    """選頭像的格子:熊貓、生活照,再加一格「上傳自己的照片」
    The avatar picker grid: panda, photo, plus an "upload your own" tile."""
    d = c.draft
    current = d.get("avatar")
    tiles = "".join(
        f'<button data-act="{act}" data-arg="{a}" aria-pressed="{pressed(current == a)}">'
        f'<img src="{avatar_src(a)}" alt="{a}"></button>' for a in ("panda", "photo"))
    own = avatar_src("custom", c.settings["avatar_photo"], d.get("preview", ""))
    # 已經有自己的照片(存好的或剛選的預覽)就顯示它,否則顯示「上傳」提示
    # Show the user's own photo if there is one (saved or just-picked preview), else an "upload" hint
    has_own = own.startswith(("/photos/", "blob:"))
    inner = (f'<img src="{esc(own)}" alt="">' if has_own
             else f'<span class="upload-hint">📷<br>{esc(c.t("upload_photo"))}</span>')
    # <label> 包住隱藏的 <input type="file">,點格子就會開啟選檔案
    # A <label> wraps a hidden <input type="file">, so tapping the tile opens the file picker
    tiles += (f'<label class="upload-tile" aria-pressed="{pressed(current == "custom")}">{inner}'
              f'<input type="file" accept="image/jpeg,image/png,image/gif,image/webp" data-change="avatarFile" '
              f'aria-label="{esc(c.t("upload_photo"))}"></label>')
    return f'<div class="avatar-grid three">{tiles}</div>'


def draft_avatar(c):
    """表單上目前要顯示的頭像 / The avatar the form should show right now."""
    d = c.draft
    return avatar_src(d.get("avatar"), c.settings["avatar_photo"], d.get("preview", ""))


def valid_day(value, fallback):
    """是正確的日期(而且在 App 能用的範圍內)就回傳它,否則回傳 fallback
    Return value if it's a valid date the app works with, otherwise fallback."""
    try:
        day = parse(value).isoformat()
    except (TypeError, ValueError):
        return fallback
    return day if db.FIRST_DAY <= day <= db.LAST_DAY else fallback


def date_limits():
    """支出 / 日記日期框的 min / max / min and max for the expense and journal date boxes."""
    return f'min="{db.FIRST_DAY}" max="{db.last_record_day()}"'


# 長清單一次最多畫幾列;「顯示更多」每按一次再多這麼多列
# The most rows a long list draws at once; each tap on "Show more" adds this many again
EX_ROWS = 100
SEARCH_ROWS = 50
MAX_ROWS = 100_000


def row_limit(value, step):
    """畫面送來的列數上限:要是 step 到 MAX_ROWS 的整數,不然就用 step
    The row limit sent by the screen: a whole number from step to MAX_ROWS, otherwise step."""
    # True 在 Python 也算整數,所以另外排除 / True counts as an int in Python, so it's ruled out separately
    ok = isinstance(value, int) and not isinstance(value, bool) and step <= value <= MAX_ROWS
    return value if ok else step


def more_button(act, limit, step, label):
    """清單最後的「顯示更多」按鈕;data-arg = 下一次的上限
    The "Show more" button at the end of a list; data-arg = the next limit."""
    return f'<button class="more-btn" data-act="{act}" data-arg="{limit + step}">{esc(label)}</button>'


class Ctx:
    """一次畫面需要的東西:翻譯、資料、介面狀態與表單草稿。
    Everything one screen needs: translations, data, UI state and the form draft.
    Every screen function receives one of these as "c"."""

    def __init__(self, ui, draft):
        # ui 是 app.js 送來的介面狀態;每個值都先檢查,不對就用預設值
        # ui is the UI state sent by app.js; every value is checked and replaced by a default if bad
        ui = ui if isinstance(ui, dict) else {}
        self.day = valid_day(ui.get("day"), date.today().isoformat())
        self.ui = ui
        self.draft = draft if isinstance(draft, dict) else {}
        # cl = Check List、ex = Expense、jr = Journal、cal = 日曆 / calendar
        cl, ex, jr, cal = (ui.get(k) or {} for k in ("cl", "ex", "jr", "cal"))
        self.cl_date = valid_day(cl.get("date"), self.day)
        self.cl_show_done = cl.get("showDone", True) is not False
        self.ex_period = ex.get("period") if ex.get("period") in PERIODS else "day"
        self.ex_ref = valid_day(ex.get("refDay"), self.day)
        self.ex_limit = row_limit(ex.get("limit"), EX_ROWS)
        self.ex_asc = bool(ex.get("asc"))
        self.home_period = ui.get("homePeriod") if ui.get("homePeriod") in PERIODS else "day"
        self.jr_day = valid_day(jr.get("day"), self.day)
        self.cal_sel = valid_day(cal.get("sel"), self.day)
        month = str(cal.get("month") or self.cal_sel[:7])
        self.cal_month = month if len(month) == 7 and valid_day(month + "-01", None) else self.cal_sel[:7]
        self.search = str(ui.get("search") or "")
        self.search_limit = row_limit(ui.get("searchLimit"), SEARCH_ROWS)
        self._cl_cat, self._ex_cat = cl.get("cat"), ex.get("cat")     # 還沒檢查,見 cl_cat / ex_cat / unchecked, see cl_cat / ex_cat

    # ---- 資料庫只在畫面真的用到時才讀(確認視窗、教學卡片只需要設定)
    # ---- The database is read only when a screen actually needs it (pop-ups and
    #      tutorial cards only need the settings).
    # @cached_property:第一次用到時才計算,之後直接用存好的結果
    # @cached_property: worked out the first time it's used, then the saved result is reused
    @cached_property
    def settings(self):
        return db.get_settings()

    @property
    def first_steps(self):
        """新手清單上的勾 {做好的事: 紀錄的 id};清單沒開就是 None(見 db.tick_step)
        The ticks on the first-steps list {thing done: its record's id}; None if it isn't open (see db.tick_step)."""
        return None if self.settings["tutorial_done"] else self.settings["first_steps"]

    @cached_property
    def mood(self):
        return db.get_mood(self.day)

    @cached_property
    def data(self):
        """所有任務、支出、日記與統計(和 db.get_all 一樣,但設定與心情沿用上面已讀的)
        All tasks, expenses, journals and totals (like db.get_all, but reusing the settings
        and mood already loaded above)."""
        return {"expenses": db.list_expenses(), "tasks": db.list_tasks(), "journals": db.list_journals(),
                "settings": self.settings, "mood": self.mood, "summary": db.summary_all(self.day)}

    @cached_property
    def t(self):
        """翻譯函式:c.t("key") / The translate function: c.t("key")."""
        return Translator(self.settings["language"])

    @cached_property
    def cats(self):
        """這位使用者的支出類別 / This user's expense categories."""
        return cats.ExpenseCategories(self.settings.get("expense_categories"))

    @cached_property
    def task_custom(self):
        """這位使用者自己新增的任務類別 / This user's own task categories."""
        return list(self.settings.get("task_categories") or [])

    @cached_property
    def cl_cat(self):
        """Check List 目前的類別篩選 / The Check List's current category filter."""
        return cats.filter_choice(self._cl_cat, cats.task_options(self.task_custom))

    @cached_property
    def ex_cat(self):
        """Expense 目前的類別篩選 / Expense's current category filter."""
        return cats.filter_choice(self._ex_cat, self.cats.all)

    def wd(self, iso):
        """星期幾的縮寫 / Short weekday name.
        Python's weekday() starts on Monday = 0, but the "weekdays" list starts on Sunday,
        so we shift by one."""
        return self.t("weekdays")[(parse(iso).weekday() + 1) % 7]

    def cat(self, name):
        """要顯示的類別名稱:內建的才翻譯,使用者取的名字原樣顯示。
        不要直接用 t(類別):叫 "date" 的類別會變成「日期 *」,叫 "hello" 的會讓畫面出錯。
        The category name to show: only built-in ones are translated; the user's own names
        stay as they are. Never use t(category) directly: a category called "date" would
        show as "Date *", and one called "hello" would crash the screen."""
        return self.t(name) if cats.is_builtin(name) else name

    # ---- 支出類別(內建 + 使用者自訂),規則在 categories.py
    # ---- Expense categories (built-in + custom); the rules are in categories.py
    def cat_color(self, cat):
        """類別的顏色 / A category's colour."""
        if cat in CAT_COLOR:
            return CAT_COLOR[cat]
        look = self.look("expense", cat)
        if look:
            return cats.COLORS[look["color"]]
        i = self.cats.custom_index(cat)
        # % len(...):超過顏色數量就從頭再用一次 / "%" wraps around if there are more categories than colours
        return CUSTOM_COLORS[i % len(CUSTOM_COLORS)] if i is not None else CAT_COLOR[cats.OTHERS]

    def exp_icon_html(self, cat, size=32):
        """支出類別的圓形小圖示 / An expense category's round icon."""
        group = self.cats.group(cat)
        if self.cats.is_fixed(group):
            return cat_badge(group, size)
        return self._own_icon("expense", group, self.cat_color(group), size)

    def task_icon_html(self, cat, size=32):
        """任務類別的圓形小圖示(不認得的類別用 Others)
        A task category's round icon (unknown → Others)."""
        key = cats.task_key(cat, self.task_custom)
        if key in cats.TASK:
            return cat_badge(key, size)
        return self._own_icon("task", key, CUSTOM_COLORS[self.task_custom.index(key) % len(CUSTOM_COLORS)], size)

    def look(self, kind, name):
        """使用者替自己的類別選的 {"icon", "color"};沒選過就是 None。kind = "task" / "expense"
        The {"icon", "color"} the user picked for their own category; None if they never did."""
        return self.settings["category_looks"].get(cats.SETTING[kind], {}).get(name)

    def _own_icon(self, kind, name, color, size):
        """使用者自己的類別:選過的圖示,沒選過就用彩色圓 + 第一個字
        A user's own category: the icon they picked, or a coloured circle with its first letter."""
        look = self.look(kind, name)
        if look:
            return pick_badge(look, size)
        return (f'<span class="cat-ico letter" style="width:{size}px;height:{size}px;background:{color}">'
                f'{esc(name[:1].upper())}</span>')

    def own_chip_icon(self, kind, name):
        """篩選列上自己的類別的圖示(沒選過就是標籤圖)
        The filter button's icon for a user's own category (a tag if they never picked one)."""
        look = self.look(kind, name)
        return pick_glyph(look["icon"]) if look else TAG_ICON

    @property
    def ex_now(self):
        """Expense 看的期間包含今天嗎?(從日曆選別天時是 False)
        Does the period Expense shows include today? (False after picking another day on the calendar)"""
        s = self.ex_summary[self.ex_period]
        return s["start"] <= self.day <= s["end"]

    @cached_property
    def ex_summary(self):
        """Expense 畫面用的統計(可能是別天,例如從日曆選的日期)
        Totals for the Expense screen (may be another day, e.g. one picked on the calendar)."""
        return self.data["summary"] if self.ex_ref == self.day else db.summary_all(self.ex_ref)


# ---------------------------------------------------------------- shared pieces(共用元件 / shared pieces)
def mood_buttons(c, chosen, act, kind):
    """心情按鈕:四個內建表情 + 「＋」(選了自己的 emoji 後就顯示那個 emoji,再點可以換)。
    Mood buttons: the four built-in faces + "＋" (which shows the user's own emoji once one is
    picked; tap it again to change).
    act = 點表情時的動作 / the action when a face is tapped; kind = "home" / "journal" → moodPick 畫面 / screen
    只顯示表情,文字放在 aria-label 給讀屏軟體 / faces only; the word goes in aria-label for screen readers."""
    names = c.t("moods")
    faces = "".join(
        f'<button class="mood-btn" data-act="{act}" data-arg="{m}" aria-pressed="{pressed(chosen == m)}" '
        f'aria-label="{esc(names[m])}">{face}</button>' for m, face in moods.FACES.items())
    own = chosen if chosen and chosen not in moods.BASE else ""
    # .faces:導覽只亮這四個表情,不含「＋」/ .faces: the guided tour lights only the four faces, not the "＋"
    return (f'<span class="faces">{faces}</span><button class="mood-btn mood-more" data-act="moreMoods" data-arg="{kind}" '
            f'aria-pressed="{pressed(bool(own))}" aria-label="{esc(c.t("more_moods"))} {esc(own)}">{esc(own) or "＋"}</button>')


def mood_text(c, mood):
    """日記上的心情:內建的 = emoji + 名稱,自己選的就是那個 emoji
    A mood as text in the journal: emoji + name for a built-in one, else just the user's emoji."""
    return f'{moods.FACES[mood]} {c.t("moods")[mood]}' if mood in moods.FACES else mood


def title_row(title, tc=False):
    """子畫面頂端的「‹ 返回 + 標題」;tc=True 用中文字體
    The "‹ back + title" row at the top of sub-screens; tc=True uses the Chinese font."""
    return (f'<div class="title-row"><button class="back" data-act="back" aria-label="Back">‹</button>'
            f'<h1 class="{"tc" if tc else ""}">{esc(title)}</h1></div>')


def donut(size, stroke, parts, center=""):
    """各類別比例的甜甜圈圖(SVG)
    A donut chart of the categories' shares (SVG).

    原理:每個類別畫一個圓圈,但用 stroke-dasharray 只畫出「自己那一段」的長度,
    再用 stroke-dashoffset 把它往後挪到上一段結束的地方,拼起來就是一整圈。
    How it works: each category draws a full circle, but stroke-dasharray makes only its
    own slice visible, and stroke-dashoffset moves that slice to where the previous one
    ended, so together they make one full ring."""
    r = (size - stroke) / 2
    circ = 2 * 3.141592653589793 * r          # 圓周長 / circumference
    total = sum(p["value"] for p in parts)
    rings, offset = [], 0.0
    half = size / 2
    if total > 0:
        for p in parts:
            if p["value"] <= 0:
                continue
            length = p["value"] / total * circ    # 這一段的長度 / this slice's length
            rings.append(f'<circle r="{r}" cx="{half}" cy="{half}" fill="none" stroke="{p["color"]}" '
                         f'stroke-width="{stroke}" stroke-dasharray="{length:.3f} {circ - length:.3f}" '
                         f'stroke-dashoffset="{-offset:.3f}"/>')
            offset += length
    else:
        # 沒有資料:畫一圈淡色 / no data: draw one pale ring
        rings.append(f'<circle r="{r}" cx="{half}" cy="{half}" fill="none" stroke="var(--soft)" '
                     f'stroke-width="{stroke}"/>')
    return (f'<div class="donut" style="width:{size}px;height:{size}px">'
            f'<svg width="{size}" height="{size}">{"".join(rings)}</svg>'
            f'<div class="center">{center}</div></div>')


def cat_parts(c, totals):
    """各類別的支出合計,給甜甜圈圖與圖例用。
    內建類別和 Others 一定列出;自訂類別有花費才列出。
    Spending per category for the donut chart and its legend.
    Built-in categories and Others are always listed; custom ones only if money was spent."""
    sums = dict.fromkeys(c.cats.all, 0.0)
    for name, value in (totals or {}).items():
        sums[c.cats.group(name)] += value
    return [{"key": k, "value": v, "color": c.cat_color(k)} for k, v in sums.items()
            if c.cats.is_fixed(k) or v]


def check_box(done, small=False):
    """任務前面的圓形勾選框 / The round tick box in front of a task."""
    mark = f'<img class="ico" src="{IMG}icon-check.svg" alt="">' if done else ""
    return f'<span class="check {"small" if small else ""}">{mark}</span>'


def panda_img(file="panda-small.png", style=""):
    """熊貓圖片;class="panda" 讓 app.js 點一下就彈跳(樣式在 style.css 的 .boing)
    A panda picture; class="panda" lets app.js make it bounce when tapped (look: .boing in style.css).
    裝飾用(alt=""),所以不加 tabindex / decorative (alt=""), so it gets no tabindex."""
    style_attr = f' style="{esc(style)}"' if style else ""
    return f'<img class="panda" src="{IMG}{file}" alt=""{style_attr}>'


def state_screen(title, text, buttons, img="panda-small.png"):
    """置中的熊貓 + 標題 + 說明 + 按鈕(錯誤、找不到等狀態畫面)
    Centred panda + title + text + buttons (for error, not-found and similar screens)."""
    return (f'<div class="screen state">{panda_img(img)}'
            f'<h2>{esc(title)}</h2><p>{nl(text)}</p>{buttons}</div>')


def primary(label, act, arg=None, extra_class="", style=""):
    """主要按鈕(紫色)/ The main (purple) button.
    act = the ACTIONS name in app.js to run on click; arg = the value passed to it."""
    arg_attr = f' data-arg="{esc(arg)}"' if arg is not None else ""
    return (f'<button class="btn primary {extra_class}" style="{style}" data-act="{act}"{arg_attr}>'
            f'{esc(label)}</button>')
