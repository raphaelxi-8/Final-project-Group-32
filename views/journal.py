"""Journal 分頁:週曆、日記卡片、日記表單、照片、搜尋。
Journal tab: week strip, journal cards, the journal form, photos and search."""

import db

from . import panda
from .ui import (IMG, PRESET_TAGS, SEARCH_ROWS, Form, add_days, esc, fmt_date, fmt_short, form, month_name,
    more_button, next_step, nl, parse, pressed, primary, screen, state_screen, title_row)


# ================================================================= JOURNAL
def journal_card(c, j):
    """日記清單裡的一張卡片(照片、日期心情、標題、前 80 字、標籤)
    One card in the journal list (photo, date and mood, title, first 80 characters, tags)."""
    photo = f'<img class="ph" src="{esc(j["photo_url"])}" alt="">' if j["photo_url"] else ""
    # 太長就只顯示前 80 字再加 … / if it's long, show only the first 80 characters plus "…"
    body = j["body"] if len(j["body"]) <= 80 else j["body"][:80] + "…"
    tags = (f'<div class="tags">{" &nbsp;·&nbsp; ".join(esc(x) for x in j["tags"])}</div>' if j["tags"] else "")
    mood = c.t("moods").get(j["mood"], j["mood"])
    return (f'<button class="j-card" data-act="openJournal" data-arg="{j["id"]}">{photo}'
            f'<div class="meta">{fmt_short(j["date"])} {c.wd(j["date"])} &nbsp;•&nbsp; {esc(mood)}</div>'
            f'<h3>{esc(j["title"])}</h3><p>{nl(body)}</p>{tags}</button>')


@screen("journal", tab="journal")
def journal_screen(c, p):
    """Journal 分頁:這一週的日期列,選到那天的日記
    Journal tab: this week's row of dates, and the entries for the selected day."""
    t, day = c.t, c.jr_day
    start = add_days(day, -((parse(day).weekday() + 1) % 7))     # 這週的星期日 / this week's Sunday
    # 有日記的日期(set 查詢很快),有的話日期下面加一個小圓點
    # Dates that have an entry (a set is fast to check); those get a little dot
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
        # 這天沒有日記:顯示「開始寫日記」/ no entry that day: show "Start writing"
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
    """表單上要顯示的照片:新選的預覽 > 原本的照片(除非要移除)
    The photo the form shows: a just-picked preview > the saved photo (unless it's being removed)."""
    if d.get("preview"):
        return d["preview"]
    if d.get("photoUrl") and not d.get("removePhoto"):
        return d["photoUrl"]
    return ""


@screen("journalForm", tab="journal", form=True)
def journal_form(c, p):
    """寫 / 編輯日記的表單(日期、心情、標題、內容、照片、標籤)
    The write / edit journal form (date, mood, title, text, photo, tags)."""
    t, d = c.t, c.draft
    chosen = list(d.get("tags") or [])
    # 預設標籤 + 使用者自己加的(不重複)/ preset tags + the user's own (no repeats)
    all_tags = PRESET_TAGS + [x for x in chosen if x not in PRESET_TAGS]
    # 心情只顯示表情(和首頁一樣),文字放在 aria-label 給讀屏軟體
    # Moods show only the faces (like Home); the word goes in aria-label for screen readers
    moods = "".join(f'<button class="mood-btn" data-act="jMood" data-arg="{m}" aria-pressed="{pressed(d.get("mood") == m)}" '
                    f'aria-label="{esc(t("moods")[m])}"><img class="ico" src="{IMG}mood-{m}.svg" alt=""></button>'
                    for m in db.MOODS)
    tags = "".join(f'<button data-act="jTag" data-arg="{esc(x)}" aria-pressed="{pressed(x in chosen)}">{esc(x)}</button>'
                   for x in all_tags)
    thumb = draft_photo(d)
    thumb_html = f'<img class="thumb" src="{esc(thumb)}" alt="">' if thumb else ""
    return f"""<div class="screen">{title_row(t("journal_editor"))}
      <label class="row-input j-date" style="background:var(--soft);margin-top:16px"><input type="date" data-bind="date" value="{esc(d.get("date"))}"></label>
      <label class="field-label">{esc(t("todays_mood"))}</label>
      <div class="mood-pick">{moods}</div>
      <input class="box" style="margin-top:16px" data-bind="title" maxlength="80" value="{esc(d.get("title"))}" placeholder="{esc(t("journal_title_ph"))}">
      <textarea class="box" style="margin-top:16px" data-bind="body" maxlength="5000" placeholder="{esc(t("journal_body_ph"))}">{esc(d.get("body"))}</textarea>
      <button class="photo-row" data-act="go" data-arg="photos">＋ {esc(t("choose_photo"))}{thumb_html}</button>
      <div class="tag-grid">{tags}</div>
      <div class="tag-custom"><input class="box" id="tag-input" maxlength="20" placeholder="{esc(t("tag_ph"))}"><button data-act="jAddTag">{esc(t("add"))}</button></div>
      <p class="note" style="margin:8px 0 0">{" · ".join(esc(x) for x in chosen)}</p>
      <div class="form-actions" style="margin-top:20px">{primary(t("save_journal"), "saveJournal")}</div></div>"""


@form
class JournalForm(Form):
    """日記表單:草稿、照片(新照片 / 移除 / 保留)、存檔、存完回到 Journal 分頁的那一天。
    草稿裡 photoUrl / preview / removePhoto 是給畫面用的;新選的照片由 app.js 在存檔時放進 photo_data。
    注意:"photo" 是封面表情(資料庫的歷史命名),不是照片。

    Journal form: draft, photo (new / remove / keep), save, then back to that day in Journal.
    In the draft, photoUrl / preview / removePhoto are only for the screen; a newly picked
    photo is added as photo_data by app.js when saving.
    Careful: "photo" is the cover emoji (an old database name), not the photo."""
    kind, tab, records = "journal", "journal", "journals"
    fields = ("date", "mood", "title", "body", "tags", "photo")

    def draft(self, c, record):
        """表單一開始的內容 / Starting form values."""
        if record:
            return {"date": record["date"], "mood": record["mood"] if record["mood"] in db.MOODS else "happy",
                    "title": record["title"], "body": record["body"], "tags": list(record["tags"]),
                    "photo": record["photo"], "photoUrl": record["photo_url"], "preview": "", "removePhoto": False}
        # 新日記:從 Journal 分頁開的用那天,其他地方開的用今天
        # New entry: opened from the Journal tab → that day; from anywhere else → today
        day = c.jr_day if c.ui.get("from") == "journal" else c.day
        return {"date": day, "mood": c.mood or "happy", "title": "", "body": "", "tags": [], "photo": "",
                "photoUrl": "", "preview": "", "removePhoto": False}

    def payload(self, c, draft):
        """要存的欄位,再加上照片要怎麼處理 / The fields to save, plus what to do with the photo."""
        # {**draft, "photo": ...} = 複製 draft,但把 "photo" 換掉 / copy draft but replace "photo"
        data = super().payload(c, {**draft, "photo": draft.get("photo") or ""})
        if draft.get("photo_data"):              # 新選的照片(優先)/ a newly picked photo (wins)
            data["photo_data"] = draft["photo_data"]
        elif draft.get("removePhoto"):           # 按了「移除照片」/ "Remove photo" was pressed
            data["remove_photo"] = True
        return data                              # 都沒有:保留原本的照片 / neither: keep the old photo

    def save(self, item_id, payload):
        """有 id 就更新,沒有就新增 / Update if there's an id, otherwise add."""
        return db.update_journal(item_id, payload) if item_id else db.add_journal(payload)

    def delete(self, item_id):
        db.delete_journal(item_id)

    def after_save(self, c, item_id, saved):
        """回到 Journal 分頁的那一天 / Back to that day on the Journal tab."""
        return next_step(self.tab, "journal_saved_toast", ui={"jr": {"day": saved["date"]}},
                         cheer=panda.cheer(c, "journal"))


@screen("photos", tab="journal")
def photos(c, p):
    """幫日記選照片的畫面 / The screen for picking a journal photo.
    The real <input type="file"> is invisible (opacity:0) and stretched over the button,
    so tapping the button opens the phone's photo picker."""
    t = c.t
    src = draft_photo(c.draft)
    preview = f'<img class="photo-big" src="{esc(src)}" alt="">' if src else '<div class="photo-big"></div>'
    return f"""<div class="screen">{title_row(t("photos"))}
      <p class="note" style="margin-top:28px">{esc(t("photos_sub"))}</p>{preview}
      <label class="btn soft" style="position:relative">{esc(t("pick_photo"))}
        <input type="file" accept="image/jpeg,image/png,image/gif,image/webp" data-change="photoFile" style="position:absolute;inset:0;opacity:0"></label>
      {primary(t("use_photo"), "back")}
      <button class="btn soft" data-act="removePhoto">{esc(t("remove_photo"))}</button></div>"""


@screen("journalDetail", tab="journal")
def journal_detail(c, p):
    """一篇日記的完整內容 / One journal entry in full."""
    t = c.t
    # next(..., None):找第一個符合的,沒有就 None / next(..., None): the first match, or None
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


@screen("searchResults")
def search_results(c, p=None):
    """搜尋結果(打字時只更新這一塊);比對標題、內容、標籤與心情
    Search results (only this part refreshes while typing); matches title, text, tags and mood.
    Everything is lower-cased so the search ignores upper/lower case.
    最多先畫 search_limit 篇,其他按「顯示更多」/ Draws at most search_limit entries; "Show more" gives the rest."""
    query = c.search.strip().lower()
    if not query:
        return ""
    moods = c.t("moods")
    hits = [j for j in c.data["journals"]
            if query in " ".join([j["title"], j["body"], " ".join(j["tags"]), moods.get(j["mood"], "")]).lower()]
    if not hits:
        return f'<p class="empty-msg">{esc(c.t("no_results"))}</p>'
    left = len(hits) - c.search_limit
    more = more_button("searchMore", c.search_limit, SEARCH_ROWS, c.t("more_journals", left)) if left > 0 else ""
    return "".join(journal_card(c, j) for j in hits[:c.search_limit]) + more


@screen("search", tab="journal")
def search(c, p):
    """日記搜尋畫面 / The journal search screen."""
    t = c.t
    return (f'<div class="screen">{title_row(t("search_title"), t.lang == "zh")}'
            f'<input class="box" style="margin-top:20px;background:var(--soft)" id="search-input" '
            f'placeholder="⌕ {esc(t("search_ph"))}" value="{esc(c.search)}">'
            f'<div id="search-results">{search_results(c)}</div></div>')
