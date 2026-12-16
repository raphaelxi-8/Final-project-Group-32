"""金額怎麼顯示:先縮小字體顯示完整數字,真的放不下才用簡短寫法,數字不會被切掉。
How amounts are shown: shrink the font and show the full number first, use the short form only
when it really can't fit, and never cut a number off."""
import re

import pytest

import views.expense as expense
import views.home as home
from views.ui import NARROW, fluid, money_fit, text_em

DAY = "2026-11-18"
UI = {"day": DAY}


def spend(client, amount, category="Food"):
    """在 DAY 記一筆支出 / Add one expense on DAY."""
    r = client.post("/api/expenses", json={"title": "x", "amount": amount, "category": category,
                                           "kind": "expense", "date": DAY, "time": "", "note": ""})
    assert r.status_code == 201, r.get_json()


def render(client, screen, ui=None, params=None, draft=None):
    r = client.post("/ui/render", json={"screen": screen, "params": params or {}, "ui": ui or UI, "draft": draft})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["html"]


# ---------- money_fit / fluid ----------
# 各個位置在最窄畫面時的寬度和最小字體,跟 views/ 裡用的一樣
# Each spot's width on the narrowest screen and its smallest font, as used in views/
HOME_TOTAL = dict(base=27, box=home.CARD_IN - 59 - 4, low=12)
HOME_DONUT = dict(base=11, box=34, low=8, prefix="")
EXP_TOTAL = dict(base=42, box=expense.TOTAL_LEFT, low=18)


@pytest.mark.parametrize("amount, text", [(688, "$688"), (12345, "$12,345")])
def test_small_and_medium_amounts_are_shown_in_full(amount, text):
    assert money_fit(amount, "zh", **HOME_TOTAL).text == text
    assert money_fit(amount, "zh", **EXP_TOTAL).text == text


def test_a_million_is_full_where_the_box_allows_and_short_in_the_tiny_donut():
    assert money_fit(1234567, "zh", **EXP_TOTAL).text == "$1,234,567"
    assert money_fit(1234567, "zh", **HOME_DONUT).text == "123萬"
    assert money_fit(1234567, "en", **HOME_DONUT).text == "1.23M"


@pytest.mark.parametrize("amount", [0, 5, 688, 12345, 999999, 1234567, 98765432.1, 123456789012])
@pytest.mark.parametrize("spot", [HOME_TOTAL, HOME_DONUT, EXP_TOTAL])
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_never_below_the_minimum_and_always_fits(amount, spot, lang):
    a = money_fit(amount, lang, **spot)
    assert spot["low"] <= a.px <= spot["base"]
    assert text_em(a.text) * a.px <= spot["box"]          # fits the box: nothing is cut off
    # 完整數字放得下(字體不小於最小值)就一定用完整數字 / the full number is used whenever it fits
    full = spot.get("prefix", "$") + f"{amount:,.0f}" if amount == int(amount) else None
    if full and spot["box"] / text_em(full) >= spot["low"]:
        assert a.text == full


def test_negative_amounts_keep_the_sign_in_front():
    assert money_fit(-12345, "zh", **EXP_TOTAL).text == "-$12,345"
    assert money_fit(-123456789, "en", **EXP_TOTAL).text == "-$123M"


def test_fluid_font_follows_the_box_width():
    css = fluid("$1,234,567", 42)
    size = float(re.fullmatch(r"min\(42px, ([\d.]+)cqi\)", css).group(1))
    # 在最窄的盒子裡,這個字體寬度剛好不超過盒子 / in the narrowest box the text is no wider than the box
    assert size / 100 * expense.TOTAL_LEFT * text_em("$1,234,567") <= expense.TOTAL_LEFT
    # share = 只用盒子的一部分 / share = use only part of the box
    part = float(re.search(r"([\d.]+)cqi", fluid("$1,234,567", 20, share=0.36)).group(1))
    assert part == pytest.approx(size * 0.36, abs=0.01)


def test_narrow_width_covers_a_360_phone_with_the_large_font():
    assert NARROW <= 360 / 1.12


# ---------- 畫面 / screens ----------
def test_home_card_shows_688_and_12345_in_full(client):
    spend(client, 688)
    assert ">$688</b>" in render(client, "home")
    spend(client, 12345 - 688)
    html = render(client, "home")
    assert ">$12,345</b>" in html and ">12,345</b><small" in html      # total + donut centre


def test_a_million_on_home_is_short_in_the_donut(client):
    spend(client, 1234567)
    html = render(client, "home")
    assert ">123萬</b><small" in html                                 # tiny donut centre: short
    assert 'title="$1,234,567"' in html                                 # the full number is still there to read


def test_expense_tab_shows_a_million_in_full(client):
    spend(client, 1234567, "Transport")
    html = render(client, "expense")
    assert re.search(r'class="amt" title="\$1,234,567" style="font-size:min\(42px, [\d.]+cqi\)">\$1,234,567</div>', html)
    assert '<div class="total-left fitbox">' in html                     # the box the font follows
    assert ">$&nbsp;1,234,567</span>" in html                            # the list row: full number
    stats = render(client, "stats")
    assert ">1,234,567</div>" in stats


def test_legend_names_can_shorten_but_amounts_are_whole(client):
    spend(client, 12345, "Transport")
    html = render(client, "stats")
    assert '<span class="n">Transport</span><b style="font-size:15px">12,345</b>' in html


def test_list_rows_put_the_time_under_the_amount(client):
    client.post("/api/expenses", json={"title": "Taxi", "amount": 98765432, "category": "Transport",
                                       "kind": "expense", "date": DAY, "time": "08:30", "note": ""})
    html = render(client, "expense")
    assert re.search(r'<span class="amt-col"><span class="amt expense" style="font-size:min\(20px, [\d.]+cqi\)">'
                     r'\$&nbsp;98,765,432</span>\s*<span class="tm">08:30</span></span>', html)


# ---------- 新增類別看得到 / adding a category is easy to find ----------
def test_add_chip_is_pinned_outside_the_scrolling_chips(client):
    html = render(client, "expense")
    row = re.search(r'<div class="chips-row"><div class="chips-scroll">(.*?)</div>(.*?)</div>', html, re.S)
    assert row and 'data-arg="categories"' not in row.group(1)
    assert 'class="chip5 add" data-act="go" data-arg="categories"' in row.group(2)


def test_picker_add_row_is_the_last_item_of_the_list(client):
    html = render(client, "pick", params={"kind": "expenseCategory"}, draft={"kind": "expense", "category": "Food"})
    options = html[html.index('<div class="options">'):]
    assert options.index('data-arg="Others"') < options.index('class="add-option"')
    assert 'id="category-input"' in options and 'data-act="addCategory" data-arg="pick"' in options
    assert "＋" in options
