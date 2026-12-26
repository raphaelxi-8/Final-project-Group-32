"""Expense 分頁:支出列表、統計、預算、自訂類別、記帳表單。
Expense tab: the money list, statistics, budget, custom categories and the entry form."""

import categories as cats
import db

from . import panda
from .icons import cat_badge, cat_glyph
from .onboarding import ideas
from .ui import (CAT_COLOR, EX_ROWS, IMG, NARROW, NBSP, PERIODS, TRASH_ICON, Form, cat_parts, date_limits, dollars, donut,
    esc, fluid, fmt_date, fmt_short, form, money, money_fit, more_button, next_step, nl, period_label, pressed,
    primary, screen, smart, title_row)

# 最窄畫面(NARROW)時各個位置有多寬(px),給 money_fit 決定數字要不要用簡短寫法
# How wide each spot is on the narrowest screen (NARROW), so money_fit can decide on the short form
# 總支出卡片左欄(總金額 + 趨勢):最窄畫面時卡片內寬 = 畫面 - 邊距 36 - 外框內距與邊框 26
# - 卡片內距與邊框 34,再扣掉右邊的甜甜圈 84 和間隔 14
# Total card's left column (total + trend): on the narrowest screen the card's inside = screen
# - side padding 36 - outer box padding and border 26 - card padding and border 34,
# minus the donut 84 on the right and the 14 gap
TOTAL_LEFT = NARROW - 36 - 26 - 34 - 84 - 14


# ================================================================= EXPENSE
def period_on(c, k):
    """期間按鈕 k 要不要亮著:正在看別天時,"Today" 不亮
    Should period button k look selected? While looking at another day, "Today" doesn't."""
    return c.ex_period == k and (k != "day" or c.ex_now)


def period_tabs(c, act):
    """Today / Week / Month / Year 切換按鈕 / The Today / Week / Month / Year switch buttons."""
    buttons = "".join(
        f'<button data-act="{act}" data-arg="{k}" data-period="{k}" aria-pressed="{pressed(period_on(c, k))}">'
        f'{esc(period_label(c.t, k))}</button>' for k in PERIODS)
    return f'<div class="periods">{buttons}</div>'


def trend(c, s):
    """比上一期多 / 少幾 %;上一期沒有花費時顯示 New。
    看今天時寫「比昨天」,看別天時寫「比前一天」
    How many % more / less than the previous period; shows "New" if nothing was spent then.
    For today it says "than yesterday", for another day "than the day before"."""
    than, nothing = ("than_prev", "nothing_prev") if c.ex_now else ("than_before", "nothing_before")
    if not s["prev_expense"]:
        if not s["expense"]:
            return ""
        return (f'<div class="trend"><span style="font-size:18px">↑</span><span><b>{esc(c.t("new_label"))}</b>'
                f'<small>{esc(c.t(nothing)[c.ex_period])}</small></span></div>')
    # 變化百分比 = (這期 - 上期) / 上期 × 100 / change % = (this - last) / last × 100
    pct = round((s["expense"] - s["prev_expense"]) / s["prev_expense"] * 100)
    arrow = "↓" if pct <= 0 else "↑"
    return (f'<div class="trend"><span style="font-size:20px">{arrow}</span><span><b>{abs(pct)}%</b>'
            f'<small>{esc(c.t(than)[c.ex_period])}</small></span></div>')


def period_entries(c):
    """目前期間(與類別篩選)內的收支紀錄,依時間排序
    The entries in the current period (and category filter), sorted by time."""
    s = c.ex_summary[c.ex_period]
    rows = [e for e in c.data["expenses"] if s["start"] <= e["date"] <= s["end"]]
    if c.ex_cat != cats.ALL:
        rows = [e for e in rows if e["kind"] == "expense"
                and cats.filter_value(c.cats.group(e["category"])) == c.ex_cat]
    # 排序依「日期+時間」;沒填時間的當成 99:99,排在那天最後
    # Sort by "date + time"; entries without a time count as 99:99 so they go last that day
    rows.sort(key=lambda e: e["date"] + (e["time"] or "99:99"), reverse=not c.ex_asc)
    return rows


def period_heading(c):
    """清單標題:(期間名稱, 日期範圍),例如 ("Week", "11 / 16 – 11 / 22")
    The list heading: (period name, date range), e.g. ("Week", "11 / 16 – 11 / 22")."""
    s = c.ex_summary[c.ex_period]
    label = period_label(c.t, c.ex_period, c.ex_now)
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
    """每月預算卡片:未設定時是虛線提示,設定後顯示本月還能花多少
    Monthly budget card: a dashed "set a budget" button when unset, otherwise how much is left."""
    t = c.t
    budget = c.settings.get("monthly_budget") or 0
    if not budget:
        return (f'<button class="budget-card empty" data-act="go" data-arg="budget"><span class="plus">＋</span>'
                f'<span style="flex:1"><b>{esc(t("budget_cta"))}</b><small>{esc(t("budget_cta_sub"))}</small></span>'
                f'<span class="chev">›</span></button>')
    spent = c.ex_summary["month"]["expense"]
    left = budget - spent                         # 負的 = 超支 / negative = over budget
    pct = min(100, spent / budget * 100)          # 進度條最多 100% / the bar stops at 100%
    lang = t.lang
    status = t("budget_left", smart(left, lang)) if left >= 0 else t("budget_over", smart(-left, lang))
    return (f'<button class="budget-card {"over" if left < 0 else ""}" data-act="go" data-arg="budget">'
            f'<span style="flex:1;min-width:0"><b>{esc(t("budget_status", smart(spent, lang), smart(budget, lang)))}</b>'
            f'<small>{esc(status)}</small><span class="bar"><i style="width:{pct:.0f}%"></i></span></span>'
            f'<span class="chev">›</span></button>')


@screen("budget", tab="expense")
def budget(c, p):
    """設定每月預算 / Set the monthly budget."""
    t = c.t
    value = c.settings.get("monthly_budget") or ""
    clear = (f'<button class="btn soft" data-act="clearBudget">{esc(t("budget_clear"))}</button>' if value else "")
    return f"""<div class="screen"><div class="form-card">{title_row(t("budget_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 0">{esc(t("budget_sub"))}</p>
      <label class="field-label">{esc(t("amount"))}</label>
      <label class="row-input"><span style="color:var(--muted)">$</span><input id="budget-input" type="number" inputmode="decimal" min="0" step="any" value="{esc(value)}" placeholder="{esc(t("budget_ph"))}"></label>
      <div class="form-actions">{primary(t("budget_save"), "saveBudget", extra_class="center")}{clear}</div></div></div>"""


@screen("categories", tab="expense")
def categories(c, p):
    """管理自訂支出類別 / Manage custom expense categories."""
    t = c.t
    custom = c.cats.custom
    rows = "".join(
        f'<div class="list-row"><button class="row-main" data-act="editCat" data-arg="{esc(name)}">{c.exp_icon_html(name)}'
        f'<span style="flex:1">{esc(name)}</span><span class="chev">›</span></button>'
        f'<button class="trash" data-act="removeCategory" data-arg="{esc(name)}" aria-label="{esc(t("remove"))}">{TRASH_ICON}</button></div>'
        for name in custom) or f'<p class="empty-msg">{esc(t("no_custom"))}</p>'
    builtin = "".join(f'<span class="pill" style="background:{CAT_COLOR[k]};color:#39305f">{esc(c.cat(k))}</span>' for k in cats.EXPENSE_FIXED)
    return f"""<div class="screen"><div class="form-card">{title_row(t("categories_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 10px">{nl(t("categories_sub"))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">{builtin}</div>
      <div class="list-card">{rows}</div>
      <div class="form-actions" style="margin-top:20px">{primary("＋ " + t("new_category"), "newCat", extra_class="center")}</div></div></div>"""


@screen("expense", tab="expense")
def expense_screen(c, p):
    """Expense 分頁:總支出卡片、預算、類別篩選、收支清單
    Expense tab: total spending card, budget, category filter, list of entries."""
    t = c.t
    s = c.ex_summary[c.ex_period]                 # 目前期間的統計 / totals for the current period
    # 甜甜圈的各類別;詳細清單在 Statistics 頁(點卡片打開)
    # The donut's categories; the full list is on the Statistics page (tap the card)
    shown_parts = cat_parts(c, s["categories"])
    # 類別篩選:All、內建三類、自訂類別,最後是「＋ 新增」(Others 不放在這裡,讓「新增」看得到)
    # Category filter: All, the 3 built-in, custom ones, then "+ Add" (no Others chip, so "+ Add" stays in view)
    # 每格 = (篩選值, 顯示的文字, 圖示);「全部」是固定文字,其他是類別名稱
    # Each chip = (filter value, text, icon); "All" is a fixed text, the others are category names
    chip_icons = [(cats.ALL, t("all"), f'<img class="ico" src="{IMG}icon-all.svg" alt="">')]
    chip_icons += [(k, c.cat(k), cat_glyph(k)) for k in cats.EXPENSE_BUILTIN]
    chip_icons += [(cats.filter_value(name), c.cat(name), c.own_chip_icon("expense", name)) for name in c.cats.custom]
    chips = "".join(f'<button class="chip5" data-act="exCat" data-arg="{esc(k)}" aria-pressed="{pressed(c.ex_cat == k)}">'
                    f'{icon}<span class="lbl">{esc(label)}</span></button>' for k, label, icon in chip_icons)
    # 「＋ 新增」固定在這一列的最右邊(不跟著捲動),窄的手機也一定看得到
    # "+ Add" is pinned at the right end of the row (it doesn't scroll), so even narrow phones show it
    add_chip = (f'<button class="chip5 add" data-act="go" data-arg="categories"><span class="plus">＋</span>'
                f'<span class="lbl">{esc(t("add_category"))}</span></button>')

    # 每筆收支一列;收入前面是 +,支出前面是 $
    # One row per entry; income shows "+", spending shows "$"
    # 最多畫 ex_limit 列(上千筆一次畫完會很慢);總額和甜甜圈另外計算,還是包含全部
    # Draws at most ex_limit rows (thousands at once would be slow); the totals and the donut are
    # worked out separately and still cover everything
    entries = period_entries(c)
    left = len(entries) - c.ex_limit
    rows = []
    for e in entries[:c.ex_limit]:
        note = f' &nbsp;•&nbsp; {esc(e["note"])}' if e["note"] else ""
        when = f' · {fmt_short(e["date"])}' if c.ex_period != "day" else ""
        sign = "+" if e["kind"] == "income" else "$"
        # 列表永遠顯示完整金額,只縮小字體:最多用這一列(row-main)寬度的 36%,類別名稱才有地方
        # The list always shows the full amount and only shrinks the font: it may use at most 36%
        # of the row (row-main), so the category name still has room
        amt = sign + NBSP + money(e["amount"])
        icon = (cat_badge("Others") if e["kind"] == "income"
                else c.exp_icon_html(e["category"]))
        rows.append(f"""
      <div class="list-row exp-row">
        <button class="row-main" data-act="editExpense" data-arg="{e["id"]}">{icon}
          <span class="row-text"><span class="t">{esc(c.cat(e["category"]))}</span>
          <span class="s">{esc(e["title"])}{note}{when}</span></span>
          <span class="amt-col"><span class="amt {e["kind"]}" style="font-size:{fluid(amt, 20, share=0.36)}">{amt.replace(NBSP, "&nbsp;")}</span>
          <span class="tm">{esc(e["time"])}</span></span></button>
        <button class="trash" data-act="deleteExpenseRow" data-arg="{e["id"]}" aria-label="{esc(t("delete"))}">{TRASH_ICON}</button>
      </div>""")
    # 沒有紀錄時 "".join(...) 是空字串,or 會改用「還沒有紀錄」
    # With no entries "".join(...) is "", so "or" falls back to the "no entries" message
    listing = "".join(rows) or f'<p class="empty-msg">{esc(t("no_expenses"))}</p>'
    if left > 0:
        listing += more_button("exMore", c.ex_limit, EX_ROWS, t("more_entries", left))
    label, rng = period_heading(c)
    income = (f'<div class="note" style="margin-top:6px">'
              f'{esc(t("income_balance", "$" + smart(s["income"], t.lang), ("-$" if s["total"] < 0 else "$") + smart(abs(s["total"]), t.lang)))}</div>'
              if s["income"] else "")
    # 甜甜圈中間的洞大約 50px 寬 / the hole in the donut is about 50px wide
    mid = money_fit(s["expense"], t.lang, base=18, box=50, low=10, prefix="")
    center = (f'<b style="font:700 {mid.px}px var(--font)">{mid.text}</b>'
              f'<small style="font-size:10px;color:var(--muted)">{esc(t("total"))}</small>')
    big = money_fit(s["expense"], t.lang, base=42, box=TOTAL_LEFT, low=18).text
    # 排序方向:由舊到新時把排序圖示上下翻轉 / oldest-first flips the sort icon upside down
    flip = "transform:scaleY(-1)" if c.ex_asc else ""

    return f"""<div class="screen tight"><section class="exp-wrap">
      <div class="period-bar">{period_tabs(c, "exPeriod")}
        <button class="icon-btn" data-act="openCalendar" data-arg="expense" aria-label="{esc(t("calendar_btn"))}"><img class="ico" src="{IMG}icon-expense-calendar.svg" alt=""></button></div>
      <button class="total-card" data-act="openStats">
        <div class="total-left fitbox"><div class="hand">{esc(t("total_expense"))}</div>
          <div class="amt" title="{dollars(s["expense"])}" style="font-size:{fluid(big, 42)}">{big}</div>{trend(c, s)}{income}</div>
        {donut(84, 14, shown_parts, center)}
      </button>
      {budget_card(c)}
      <div class="chips-row"><div class="chips-scroll">{chips}</div>{add_chip}</div>
      <div class="list-card">
        <div class="exp-list-head"><span class="hand">{esc(label)}</span><span style="font:400 12px var(--font)">{esc(rng)}</span>
          <button style="margin-left:auto" data-act="exSort" aria-label="{esc(t("sort_time"))}"><img class="ico" src="{IMG}icon-sort.svg" alt="" style="width:22px;height:22px;{flip}"></button></div>
        {listing}
      </div>
      <button class="btn primary big add-sticky" style="margin-top:20px" data-act="newExpense">＋&nbsp; {esc(t("add_expense"))}</button>
    </section></div>"""


@screen("stats", tab="expense")
def stats(c, p):
    """Statistics 頁:目前期間的總支出與各類別明細
    Statistics page: total spending for the current period and the per-category breakdown."""
    t = c.t
    s = c.ex_summary[c.ex_period]
    parts = cat_parts(c, s["categories"])
    label, rng = period_heading(c)
    # 看別天時標題直接寫日期,才知道是哪一天 / for another day the heading is the date itself, so you can tell which day it is
    if c.ex_period == "day" and not c.ex_now:
        label = rng
    chips = "".join(
        f'<button class="option" style="justify-content:center;padding:0 4px;{"background:var(--soft-2)" if period_on(c, k) else ""}" '
        f'data-act="exPeriod" data-arg="{k}">{esc(period_label(t, k))}</button>' for k in PERIODS)
    # 卡片內寬 = 畫面 - 邊距 48 - 卡片內距 36;每列的金額最多用 110px,完整顯示
    # Card inside = screen - padding 48 - card padding 36; each row's amount gets up to 110px, in full
    rows = ""
    for x in parts:
        amt = money_fit(x["value"], t.lang, base=15, box=110, low=11, prefix="")
        rows += (f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:12px;height:12px"></i>'
                 f'<span class="n">{esc(c.cat(x["key"]))}</span><b style="font-size:{amt.px}px">{amt.text}</b></div>')
    # 大數字:卡片內寬 = 畫面 - 邊距 48 - 卡片內距 36 / the big number: card inside = screen - padding 48 - card padding 36
    big = money_fit(s["expense"], t.lang, base=34, box=NARROW - 48 - 36, low=16, prefix="").text
    return f"""<div class="screen">{title_row(t("statistics"))}
      <p class="subtitle">{esc(t("stats_sub"))}</p>
      <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px">{chips}</div>
      <div class="stats-card">
        <div class="head">{esc(label)} · {esc(t("total_expense"))}</div>
        <div class="big" style="font-size:{fluid(big, 34)}">{big}</div><div class="cur">{esc(t("ntd"))}</div>
        <div style="display:flex;justify-content:center;margin:18px 0 22px">{donut(144, 24, parts)}</div>
        <b style="font:700 16px var(--font-tc)">{esc(t("by_category"))}</b>
        <div class="stats-list" style="margin-top:10px">{rows}</div>
      </div></div>"""


@screen("expenseForm", tab="expense", form=True)
def expense_form(c, p):
    """新增 / 編輯收支的表單 / The add / edit entry form."""
    t, d = c.t, c.cats.normalize(c.draft)      # 切換收入 / 支出後,類別要在對應的清單裡 / after income↔expense the category must be in the right list
    # 已刪除的類別,編輯舊紀錄時會保留(見 normalize)/ an old record keeps its category even if it was deleted (see normalize)
    kind = d.get("kind", "expense")
    delete = (f'<button class="btn danger" data-act="deleteExpense">{esc(t("delete_expense"))}</button>'
              if p.get("id") else "")
    return f"""<div class="screen"><div class="form-card">
      {title_row(t("edit_expense") if p.get("id") else t("add_expense"))}
      <p class="note" style="margin:6px 0 0">{esc(t("expense_form_note"))}</p>
      <label class="field-label">{esc(t("type"))}</label>
      <div class="seg"><button data-act="exKind" data-arg="expense" aria-pressed="{pressed(kind == "expense")}">{esc(t("type_expense"))}</button>
        <button data-act="exKind" data-arg="income" aria-pressed="{pressed(kind == "income")}">{esc(t("type_income"))}</button></div>
      <div class="tut-fields"><label class="field-label">{esc(t("income_name") if kind == "income" else t("expense_name"))}</label>
        <label class="row-input"><input data-bind="title" maxlength="60" value="{esc(d.get("title"))}" placeholder="{esc(t("expense_name_ph"))}"><span class="chev">›</span></label>
        <label class="field-label">{esc(t("amount"))}</label>
        <label class="row-input"><input data-bind="amount" type="number" inputmode="decimal" min="0" step="any" value="{esc(d.get("amount"))}"><span class="chev">›</span></label>{ideas(c, "expense", p) if kind == "expense" else ""}</div>
      <label class="field-label">{esc(t("date_time"))}</label>
      <div class="row-input"><input type="date" data-bind="date" {date_limits()} value="{esc(d.get("date"))}"><input type="time" data-bind="time" value="{esc(d.get("time"))}" style="flex:0 0 96px"><span class="chev">›</span></div>
      <label class="field-label">{esc(t("category"))}</label>
      <button class="row-input" data-act="pick" data-arg="expenseCategory">{c.exp_icon_html(d.get("category", ""), 22)}{esc(c.cat(d.get("category", "")))}<span class="chev" style="margin-left:auto">›</span></button>
      <label class="field-label">{esc(t("note"))}</label>
      <label class="row-input"><input data-bind="note" maxlength="200" value="{esc(d.get("note"))}"></label>
      <div class="form-actions">{primary(t("save_expense"), "saveExpense", extra_class="center")}{delete}</div></div></div>"""


@form
class ExpenseForm(Form):
    """收支表單:草稿、存檔、存完回到 Expense 分頁並顯示金額
    Entry form: draft, save, then back to the Expense tab with the amount in a toast."""
    kind, tab, records = "expense", "expense", "expenses"
    fields = ("title", "amount", "kind", "category", "date", "time", "note")

    def draft(self, c, record):
        """表單一開始的內容 / Starting form values."""
        if record:
            # saved = 這筆紀錄原本的類別,讓表單能保留已刪除的類別(不會存進資料庫)
            # saved = the record's own category, so the form can keep a deleted one (never stored in the database)
            return {**{k: record[k] for k in self.fields},
                    "saved": {"kind": record["kind"], "category": record["category"]}}
        # 新收支:預設 Expense 正在看的那天;是今天才自動帶入現在時間
        # New entry: defaults to the day Expense is showing; the current time is filled in only for today
        now = str(c.ui.get("now") or "") if c.ex_ref == c.day else ""
        return {"title": "", "amount": "", "kind": "expense", "category": "Food", "date": c.ex_ref,
                "time": now, "note": ""}

    def payload(self, c, draft):
        # 和表單畫面一樣的類別規則(見 categories.py 的 normalize)
        # The same category rule as the form screen (see normalize in categories.py).
        # super().payload(...) = 呼叫父類別 Form 的 payload / call the parent class Form's payload
        return super().payload(c, c.cats.normalize(dict(draft)))

    def save(self, item_id, payload):
        """有 id 就更新,沒有就新增 / Update if there's an id, otherwise add."""
        return db.update_expense(item_id, payload) if item_id else db.add_expense(payload)

    def delete(self, item_id):
        db.delete_expense(item_id)

    def after_save(self, c, item_id, saved):
        """回到 Expense 並顯示提示。畫面上的期間或類別篩選看不到這一筆的話,就換到看得到的地方
        Back to Expense with a toast. If the period or category filter on screen would hide
        this entry, switch to where it can be seen."""
        cheer, show = panda.cheer(c, "expense"), {}
        start, end = db.get_range(c.ex_period, c.ex_ref)
        if not start <= saved["date"] <= end:
            show["refDay"] = saved["date"]
        group = cats.filter_value(c.cats.group(saved["category"]))
        if c.ex_cat != cats.ALL and (saved["kind"] != "expense" or group != c.ex_cat):
            show["cat"] = cats.ALL
        ui = {"ex": show} if show else None
        if item_id:
            return next_step(self.tab, "expense_updated", ui=ui, cheer=cheer)
        return next_step(self.tab, "expense_added", {"amount": money(saved["amount"])}, ui=ui, cheer=cheer)
