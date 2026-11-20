"""Journal 分頁:週曆、日記卡片、日記表單、照片、搜尋。"""

import db

from .ui import (IMG, PRESET_TAGS, Form, add_days, esc, fmt_date, fmt_short, form, month_name, next_step, nl,
    parse, pressed, primary, screen, state_screen, title_row)


# ================================================================= JOURNAL
def journal_card(c, j):
    """日記清單裡的一張卡片(照片、日期心情、標題、前 80 字、標籤)"""
    photo = f'<img class="ph" src="{esc(j["photo_url"])}" alt="">' if j["photo_url"] else ""
    body = j["body"] if len(j["body"]) <= 80 else j["body"][:80] + "…"
    tags = (f'<div class="tags">{" &nbsp;·&nbsp; ".join(esc(x) for x in j["tags"])}</div>' if j["tags"] else "")
    mood = c.t("moods").get(j["mood"], j["mood"])
    return (f'<button class="j-card" data-act="openJournal" data-arg="{j["id"]}">{photo}'
            f'<div class="meta">{fmt_short(j["date"])} {c.wd(j["date"])} &nbsp;•&nbsp; {esc(mood)}</div>'
            f'<h3>{esc(j["title"])}</h3><p>{nl(body)}</p>{tags}</button>')


@screen("journal", tab="journal")
def journal_screen(c, p):
    """Journal 分頁:這一週的日期列,選到那天的日記"""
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


@screen("journalForm", tab="journal", form=True)
def journal_form(c, p):
    """寫 / 編輯日記的表單(日期、心情、標題、內容、照片、標籤)"""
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


@form
class JournalForm(Form):
    """日記表單:草稿、照片(新照片 / 移除 / 保留)、存檔、存完回到 Journal 分頁的那一天。
    草稿裡 photoUrl / preview / removePhoto 是給畫面用的;新選的照片由 app.js 在存檔時放進 photo_data。
    注意:"photo" 是封面表情(資料庫的歷史命名),不是照片。"""
    kind, tab, records = "journal", "journal", "journals"
    fields = ("date", "mood", "title", "body", "tags", "photo")

    def draft(self, c, record):
        if record:
            return {"date": record["date"], "mood": record["mood"] if record["mood"] in db.MOODS else "happy",
                    "title": record["title"], "body": record["body"], "tags": list(record["tags"]),
                    "photo": record["photo"], "photoUrl": record["photo_url"], "preview": "", "removePhoto": False}
        # 新日記:從 Journal 分頁開的用那天,其他地方開的用今天
        day = c.jr_day if c.ui.get("from") == "journal" else c.day
        return {"date": day, "mood": c.mood or "happy", "title": "", "body": "", "tags": [], "photo": "",
                "photoUrl": "", "preview": "", "removePhoto": False}

    def payload(self, c, draft):
        data = super().payload(c, {**draft, "photo": draft.get("photo") or ""})
        if draft.get("photo_data"):              # 新選的照片(優先)
            data["photo_data"] = draft["photo_data"]
        elif draft.get("removePhoto"):           # 按了「移除照片」
            data["remove_photo"] = True
        return data                              # 都沒有:保留原本的照片

    def save(self, item_id, payload):
        return db.update_journal(item_id, payload) if item_id else db.add_journal(payload)

    def delete(self, item_id):
        db.delete_journal(item_id)

    def after_save(self, c, item_id, saved):
        return next_step(self.tab, "journal_saved_toast", ui={"jr": {"day": saved["date"]}})


@screen("photos", tab="journal")
def photos(c, p):
    """幫日記選照片的畫面"""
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
    """一篇日記的完整內容"""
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


@screen("searchResults")
def search_results(c, p=None):
    """搜尋結果(打字時只更新這一塊);比對標題、內容、標籤與心情"""
    query = c.search.strip().lower()
    if not query:
        return ""
    moods = c.t("moods")
    hits = [j for j in c.data["journals"]
            if query in " ".join([j["title"], j["body"], " ".join(j["tags"]), moods.get(j["mood"], "")]).lower()]
    if not hits:
        return f'<p class="empty-msg">{esc(c.t("no_results"))}</p>'
    return "".join(journal_card(c, j) for j in hits)


@screen("search", tab="journal")
def search(c, p):
    """日記搜尋畫面"""
    t = c.t
    return (f'<div class="screen">{title_row(t("search_title"), t.lang == "zh")}'
            f'<input class="box" style="margin-top:20px;background:var(--soft)" id="search-input" '
            f'placeholder="⌕ {esc(t("search_ph"))}" value="{esc(c.search)}">'
            f'<div id="search-results">{search_results(c)}</div></div>')
