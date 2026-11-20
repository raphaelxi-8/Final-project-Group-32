"""Expense 分頁:支出列表、統計、預算、自訂類別、記帳表單。"""

import categories as cats
import db

from .icons import exp_badge, exp_glyph
from .ui import (CAT_COLOR, IMG, PERIODS, TAG_ICON, TRASH_ICON, Form, cat_parts, dollars, donut, esc, fit,
    fmt_date, fmt_short, form, money, next_step, nl, period_label, pressed, primary, screen, short, smart,
    title_row)


# ================================================================= EXPENSE
def period_tabs(c, act):
    """Today / Week / Month / Year 切換按鈕"""
    buttons = "".join(
        f'<button data-act="{act}" data-arg="{k}" data-period="{k}" aria-pressed="{pressed(c.ex_period == k)}">'
        f'{esc(period_label(c.t, k))}</button>' for k in PERIODS)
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
    """目前期間(與類別篩選)內的收支紀錄,依時間排序"""
    s = c.ex_summary[c.ex_period]
    rows = [e for e in c.data["expenses"] if s["start"] <= e["date"] <= s["end"]]
    if c.ex_cat != "all":
        rows = [e for e in rows if e["kind"] == "expense" and c.cats.group(e["category"]) == c.ex_cat]
    rows.sort(key=lambda e: e["date"] + (e["time"] or "99:99"), reverse=not c.ex_asc)
    return rows


def period_heading(c):
    """清單標題:(期間名稱, 日期範圍),例如 ("Week", "11 / 16 – 11 / 22")"""
    s = c.ex_summary[c.ex_period]
    label = period_label(c.t, c.ex_period)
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


@screen("budget", tab="expense")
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


@screen("categories", tab="expense")
def categories(c, p):
    """管理自訂支出類別"""
    t = c.t
    custom = c.cats.custom
    rows = "".join(
        f'<div class="list-row">{c.exp_icon_html(name)}<span style="flex:1">{esc(name)}</span>'
        f'<button class="trash" data-act="removeCategory" data-arg="{esc(name)}" aria-label="{esc(t("remove"))}">{TRASH_ICON}</button></div>'
        for name in custom) or f'<p class="empty-msg">{esc(t("no_custom"))}</p>'
    builtin = "".join(f'<span class="pill" style="background:{CAT_COLOR[k]};color:#39305f">{esc(t(k))}</span>' for k in cats.EXPENSE_FIXED)
    return f"""<div class="screen"><div class="form-card">{title_row(t("categories_title"), t.lang == "zh")}
      <p class="note" style="margin:16px 0 10px">{nl(t("categories_sub"))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">{builtin}</div>
      <div class="list-card">{rows}</div>
      <div class="tag-custom" style="margin-top:16px"><input class="box" id="category-input" maxlength="20" placeholder="{esc(t("category_ph"))}">
        <button data-act="addCategory">{esc(t("add_category"))}</button></div></div></div>"""


@screen("expense", tab="expense")
def expense_screen(c, p):
    """Expense 分頁:總支出卡片、預算、類別篩選、收支清單"""
    t = c.t
    s = c.ex_summary[c.ex_period]
    shown_parts = cat_parts(c, s["categories"])
    legend = "".join(
        f'<div class="r"><i class="legend-dot" style="background:{x["color"]};width:5px;height:5px"></i>'
        f'{esc(c.cat(x["key"]))}<b>$&nbsp;{short(x["value"], t.lang)}</b></div>' for x in shown_parts[:6])
    chip_icons = [("all", f'<img class="ico" src="{IMG}icon-all.svg" alt="">'),
                  ("Food", exp_glyph("Food")),
                  ("Transport", exp_glyph("Transport")),
                  ("Shopping", exp_glyph("Shopping"))]
    chip_icons += [(name, TAG_ICON) for name in c.cats.custom]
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
        icon = (exp_badge("Others") if e["kind"] == "income"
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


@screen("stats", tab="expense")
def stats(c, p):
    """Statistics 頁:目前期間的總支出與各類別明細"""
    t = c.t
    s = c.ex_summary[c.ex_period]
    parts = cat_parts(c, s["categories"])
    label, _ = period_heading(c)
    chips = "".join(
        f'<button class="option" style="justify-content:center;{"background:var(--soft-2)" if c.ex_period == k else ""}" '
        f'data-act="exPeriod" data-arg="{k}">{esc(period_label(t, k))}</button>' for k in PERIODS)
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


@screen("expenseForm", tab="expense", form=True)
def expense_form(c, p):
    """新增 / 編輯收支的表單"""
    t, d = c.t, c.cats.normalize(c.draft)      # 切換收入 / 支出後,類別要在對應的清單裡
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


@form
class ExpenseForm(Form):
    """收支表單:草稿、存檔、存完回到 Expense 分頁並顯示金額"""
    kind, tab, records = "expense", "expense", "expenses"
    fields = ("title", "amount", "kind", "category", "date", "time", "note")

    def draft(self, c, record):
        if record:
            return {k: record[k] for k in self.fields}
        # 新收支:預設 Expense 正在看的那天;是今天才自動帶入現在時間
        now = str(c.ui.get("now") or "") if c.ex_ref == c.day else ""
        return {"title": "", "amount": "", "kind": "expense", "category": "Food", "date": c.ex_ref,
                "time": now, "note": ""}

    def payload(self, c, draft):
        # 和表單畫面一樣:類別不在收入 / 支出的清單裡就換成第一個
        return super().payload(c, c.cats.normalize(dict(draft)))

    def save(self, item_id, payload):
        return db.update_expense(item_id, payload) if item_id else db.add_expense(payload)

    def delete(self, item_id):
        db.delete_expense(item_id)

    def after_save(self, c, item_id, saved):
        if item_id:
            return next_step(self.tab, "expense_updated")
        return next_step(self.tab, "expense_added", {"amount": money(saved["amount"])})
