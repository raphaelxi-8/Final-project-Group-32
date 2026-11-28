"""Settings 分頁:個人資料、主題、字體、語言、提醒、資料管理。
Settings tab: profile, theme, font size, language, reminders, data."""

import db

from .ui import (IMG, avatar_choices, avatar_src, draft_avatar, esc, nl, pressed, primary, screen, smart,
    title_row)


# ================================================================= SETTINGS
@screen("settings", tab="settings")
def settings_screen(c, p):
    """Settings 分頁:個人資料、偏好設定、記帳設定、資料管理
    Settings tab: profile, preferences, money settings, data."""
    t, s = c.t, c.settings

    def row(act, icon, label, value="", arg=None):
        """設定清單的一列:圖示、名稱、目前的值、›
        One settings row: icon, name, current value, ›"""
        val = f'<span class="val">{esc(value)}</span>' if value else ""
        arg_attr = f' data-arg="{arg}"' if arg else ""
        return (f'<button class="set-row" data-act="{act}"{arg_attr}><span class="ic">{icon}</span>{esc(label)}'
                f'{val}<span class="chev">›</span></button>')

    # 主題那一列是一個開關,不是開新畫面 / the theme row is a switch instead of opening a screen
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
        {row("go", "$", t("budget_title"), budget_label, arg="budget")}
        {row("go", "＃", t("categories_title"), t("n_custom", len(c.cats.custom)), arg="categories")}
      </div>
      <h3 class="group">{esc(t("group_data"))}</h3>
      <div class="set-list">{row("go", "⤓", t("data_row"), arg="data")}</div>
      <h3 class="group">{esc(t("group_other"))}</h3>
      <div class="set-list">
        {row("openAbout", "♡", t("about"))}
        {row("replayTutorial", "↻", t("replay_tutorial"))}
      </div>
      <p class="foot-note">{esc(t("version"))}</p></div>"""


@screen("fontSize", tab="settings")
def font_size(c, p):
    """字體大小選擇 / Pick the font size."""
    t = c.t
    return _option_screen(c, t("font_title"), t("font_sub"), "setFont", c.settings["font_size"],
                          [(k, t("font_" + k)) for k in db.FONT_SIZES], "")


@screen("data", tab="settings")
def data_screen(c, p):
    """資料管理:目前有幾筆資料,刪除全部 / Data: how many records there are, delete everything."""
    t, d = c.t, c.data
    counts = t("data_counts", len(d["tasks"]), len(d["expenses"]), len(d["journals"]))
    return f"""<div class="screen">{title_row(t("data_title"))}
      <p class="note" style="margin:24px 0 12px">{esc(t("data_sub"))}</p>
      <div class="status-card" style="margin:12px 0 30px">{esc(counts)}</div>
      <button class="btn danger" data-act="deleteAll">✕&nbsp; {esc(t("delete_all"))}</button></div>"""


@screen("profile", tab="settings", form=True)
def profile(c, p):
    """編輯個人資料(頭像、暱稱)/ Edit the profile (avatar, nickname)."""
    t, d = c.t, c.draft
    return f"""<div class="screen">{title_row(t("profile"))}
      <img class="avatar big" src="{esc(draft_avatar(c))}" alt="">
      <button class="btn soft" data-act="go" data-arg="avatars">{esc(t("change_avatar"))}</button>
      <label class="field-label" style="margin-top:36px">{esc(t("nickname"))}</label>
      <input class="box" data-bind="name" maxlength="20" value="{esc(d.get("name"))}">
      <p class="note" style="margin:18px 0 60px">{esc(t("profile_note"))}</p>
      <div class="form-actions" style="margin-top:0">{primary(t("save_changes"), "saveProfile")}</div></div>"""


@screen("avatars", tab="settings")
def avatars(c, p):
    """選頭像 / Pick an avatar."""
    t = c.t
    return (f'<div class="screen">{title_row(t("choose_avatar"), t.lang == "zh")}'
            f'<p class="note" style="margin-top:20px">{esc(t("choose_avatar_sub"))}</p>'
            f'{avatar_choices(c, "pickAvatar")}</div>')


def _option_screen(c, title, sub, act, current, options, note):
    """「選一個」的設定畫面(字體、語言、主題共用)
    A "pick one" settings screen (shared by font size, language and theme).
    options is a list of (value, label); the current value shows as selected."""
    items = "".join(f'<button class="option white" data-act="{act}" data-arg="{value}" '
                    f'aria-pressed="{pressed(current == value)}">{esc(label)}</button>' for value, label in options)
    return (f'<div class="screen">{title_row(title)}'
            f'<p style="font:400 16px var(--font-tc);margin:40px 0 0">{esc(sub)}</p>'
            f'<div class="options" style="margin-top:28px">{items}</div>'
            f'<p class="note" style="margin-top:50px">{nl(note)}</p></div>')


@screen("language", tab="settings")
def language(c, p):
    """語言選擇 / Pick the language."""
    t = c.t
    return _option_screen(c, t("language_title"), t("language_sub"), "setLang", c.settings["language"],
                          [("zh", "繁體中文"), ("en", "English")], t("language_note"))


@screen("theme", tab="settings")
def theme(c, p):
    """淺色 / 深色主題選擇 / Pick light or dark theme."""
    t = c.t
    return _option_screen(c, t("theme_title"), t("theme_sub"), "setTheme", c.settings["theme"],
                          [("light", "🌞 " + t("light")), ("dark", "◐ " + t("dark"))], t("theme_note"))


# Android 會把這個換成「通知權限被拒絕了嗎?」;電腦上永遠是 False
# Android replaces this with "was the notification permission denied?"; on a PC it's always False
notifications_blocked = lambda: False  # noqa: E731


@screen("notif", tab="settings")
def notif(c, p):
    """提醒時間設定 / Set the reminder time."""
    t, s = c.t, c.settings
    status = t("notif_on", s["notify_time"]) if s["notifications"] else t("notif_off")
    blocked = (f'<p class="form-error">⚠ {esc(t("notif_blocked"))}</p>'
               if s["notifications"] and notifications_blocked() else "")
    return f"""<div class="screen">{title_row(t("notif_title"))}
      <h2 style="font:700 22px var(--font-tc);margin:40px 0 14px">{esc(t("notif_head"))}</h2>
      <p class="note" style="margin:0">{esc(t("notif_sub"))}</p>
      <div class="status-card">{esc(status)}</div>{blocked}
      <label class="option" style="margin-bottom:20px">{esc(t("turn_on"))} &nbsp;·&nbsp;
        <input type="time" value="{esc(s["notify_time"])}" data-change="notifTime" style="border:0;background:none;font:inherit;outline:none"></label>
      <button class="option" data-act="notifOff">{esc(t("turn_off"))}</button></div>"""


@screen("about", tab="settings")
def about(c, p):
    """關於 Trackly / About Trackly."""
    t = c.t
    return f"""<div class="screen">{title_row(t("about_title"))}
      <div style="text-align:center"><img src="{IMG}panda-small.png" alt="" style="width:100px;height:60px;object-fit:cover;margin:60px auto 50px;border-radius:6px">
        <h2 style="font:700 34px var(--font);margin:0 0 12px">Trackly</h2>
        <p style="font:400 17px var(--font);margin:0 0 40px">{esc(t("tagline"))}</p></div>
      <p class="note">{esc(t("about_text"))}</p><p class="note" style="margin-bottom:40px">{nl(t("about_more"))}</p>
      <button class="btn soft" style="font-weight:700;font-family:var(--font)" data-act="previewLoading">{esc(t("preview_loading"))}</button></div>"""
