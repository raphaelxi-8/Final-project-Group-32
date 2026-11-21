"""支出類別的圖示,用 SVG 畫(取代以前的 PNG)。

以前的 PNG 很小,而且四個角是白色的(沒有透明背景),深色模式下會看到白色方塊。
SVG 在任何大小都清楚,背景是透明的;顏色用 style.css 裡的 CSS 變數,深色模式可以另外調整。

Expense category icons, drawn as SVG (replacing the old PNGs).
The old PNGs were tiny and had white corners (no transparent background), so dark mode
showed white squares. SVG is sharp at any size and transparent; colours come from CSS
variables in style.css, so dark mode can change them.
"""

# 每個類別的線條圖(24x24 的座標,線條顏色由外面決定)
# Each category's line drawing (24x24 coordinates; the line colour is set by the caller)
GLYPHS = {
    "Food": (                                    # 漢堡 / burger
        '<path d="M4 10.5a8 6.5 0 0 1 16 0z"/>'
        '<path d="M3.5 13.5c1.4-1 2.8 1 4.2 0s2.8 1 4.2 0 2.8 1 4.2 0 2.8 1 4.2 0"/>'
        '<path d="M4.5 16.5h15v.8a2.7 2.7 0 0 1-2.7 2.7H7.2a2.7 2.7 0 0 1-2.7-2.7z"/>'),
    "Transport": (                               # 公車 / bus
        '<rect x="5" y="3" width="14" height="15" rx="3"/>'
        '<path d="M5 11.5h14M9.5 6h5M8 18v2.5M16 18v2.5"/>'
        '<circle cx="8.6" cy="14.8" r=".6"/><circle cx="15.4" cy="14.8" r=".6"/>'),
    "Shopping": (                                # 購物袋 / shopping bag
        '<path d="M5.5 8h13l-.9 11.2a1 1 0 0 1-1 .8H7.4a1 1 0 0 1-1-.8z"/>'
        '<path d="M9 10.5V7a3 3 0 0 1 6 0v3.5"/>'),
    "Others": (                                  # 杯子 / cup
        '<path d="M5 8.5h11v5.5a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4z"/>'
        '<path d="M16 10h1.3a2.5 2.5 0 0 1 0 5H16M8.5 3.5v2.5M12.5 3.5v2.5"/>'),
}

# 所有線條圖共用的樣式:不填色、圓角線頭 / shared line style: no fill, rounded line ends
_LINE = 'fill="none" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"'


def exp_badge(cat, size=32):
    """圓形彩色底 + 線條圖(清單、圖例、選類別時用)
    Coloured circle + line drawing (used in lists, legends and the category picker).
    The drawing is shrunk to 80% and moved in so it sits in the middle of the circle."""
    key = cat.lower()
    return (f'<svg class="cat-ico" style="width:{size}px;height:{size}px" viewBox="0 0 32 32" aria-hidden="true">'
            f'<circle cx="16" cy="16" r="16" style="fill:var(--badge-{key})"/>'
            f'<g transform="translate(6.4 6.4) scale(.8)" {_LINE} style="stroke:var(--badge-ink)">'
            f'{GLYPHS[cat]}</g></svg>')


def exp_glyph(cat, size=22):
    """只有線條、沒有底色(篩選列的小按鈕用);class="ico" 讓深色模式自動變亮
    Lines only, no background (for the small filter buttons); class="ico" lets dark mode
    brighten it automatically."""
    return (f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" {_LINE} '
            f'stroke="#51407B" aria-hidden="true">{GLYPHS[cat]}</svg>')
