"""類別的圖示(任務和支出),和 Figma 設計稿一樣:彩色圓底 + 線條圖。

線條圖只有形狀、背景透明:內建類別是 static/img/cat-<名稱>.png,使用者自己的類別從
static/img/pick-<名稱>.png 選一個(清單是 categories.ICONS)。顏色由 style.css 決定
(CSS mask:圖片當作「模板」,顏色從模板的洞透出來),所以深色模式可以用淺色線條。

Category icons (tasks and expenses), as in the Figma design: a coloured circle + a line drawing.
The drawings are only a shape on a transparent background: static/img/cat-<name>.png for the built-in
categories, and one of static/img/pick-<name>.png (listed in categories.ICONS) for the user's own.
The colour comes from style.css (a CSS mask: the picture is a stencil and the colour shows through
it), so dark mode can use light lines.
"""

# 有自己圖示的內建類別 / the built-in categories, which have their own icon
NAMES = ("Study", "Life", "Health", "Food", "Transport", "Shopping", "Others")


def _glyph(file):
    return f'<i class="cat-glyph" style="--glyph:url(/static/img/{file}.png)" aria-hidden="true"></i>'


def cat_glyph(cat):
    """內建類別的線條圖,沒有底色(篩選列的小按鈕用)
    A built-in category's drawing without the circle (for the small filter buttons)."""
    if cat not in NAMES:
        raise ValueError(f"No icon for {cat}")
    return _glyph(f"cat-{cat.lower()}")


def pick_glyph(icon):
    """使用者可以選的線條圖(icon 見 categories.ICONS)/ A drawing the user can pick (icon: see categories.ICONS)."""
    return _glyph(f"pick-{icon}")


def badge(glyph, background, size=32):
    """圓形彩色底 + 線條圖 / A coloured circle + a drawing."""
    return f'<span class="cat-ico" style="width:{size}px;height:{size}px;background:{background}">{glyph}</span>'


def cat_badge(cat, size=32):
    """內建類別的圓形圖示(清單、圖例、表單用)/ A built-in category's round icon (lists, legends and forms)."""
    return badge(cat_glyph(cat), f"var(--badge-{cat.lower()})", size)


def pick_badge(look, size=32):
    """使用者自己的類別的圓形圖示,look = {"icon", "color"}
    The round icon of a user's own category; look = {"icon", "color"}."""
    return badge(pick_glyph(look["icon"]), f"var(--pick-{look['color']})", size)
