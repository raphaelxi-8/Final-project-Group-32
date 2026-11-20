"""Trackly 資料層(SQLite)。

所有資料庫操作都集中在這個檔案,app.py 只負責網頁路由。只使用 Python 內建模組。

約定:
- 每個寫入函式先檢查輸入,錯了就 raise ValueError(英文訊息)→ app.py 回 400,
  畫面上再由 i18n.translate_error 翻成中文。
- 找不到指定 id 的紀錄 → raise NotFoundError → app.py 回 404。
- 日期一律是 "YYYY-MM-DD" 字串,時間是 "HH:MM" 字串(字串比較就等於時間先後)。
"""
import base64
import calendar
import json
import math
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import categories

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TRACKLY_DB", os.path.join(BASE_DIR, "trackly.db"))
PHOTO_DIR = os.environ.get("TRACKLY_PHOTOS", os.path.join(BASE_DIR, "photos"))

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_AMOUNT = 999_999_999          # 單筆金額上限(NT$),太大的數字多半是打錯
# 支援的圖片:MIME 類型 → (副檔名, 檢查檔頭的函式);檔頭不對就不是真的圖片
PHOTO_TYPES = {
    "image/jpeg": (".jpg", lambda raw: raw.startswith(b"\xff\xd8")),
    "image/png": (".png", lambda raw: raw.startswith(b"\x89PNG")),
    "image/gif": (".gif", lambda raw: raw.startswith(b"GIF8")),
    "image/webp": (".webp", lambda raw: raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"),
}
# 心情:開心 / 平靜 / 疲倦 / 難過(介面上顯示成表情或文字)
MOODS = ["happy", "calm", "tired", "sad"]
PERIODS = ("day", "week", "month", "year")

# 設定可以選的值(每個設定的預設值與檢查方式見下面的 SETTINGS)
AVATARS = ("panda", "photo", "custom")
THEMES = ("light", "dark")
LANGUAGES = ("zh", "en")
FONT_SIZES = ("small", "standard", "large")
MAX_CUSTOM_CATEGORIES = 8


class NotFoundError(LookupError):
    """找不到指定的紀錄"""


# ---------- 連線與建表 ----------
@contextmanager
def connect():
    """開啟連線;成功時自動 commit,失敗時 rollback,最後一定關閉。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # 查詢結果可以用 row["欄位名"] 取值
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def today():
    return date.today().isoformat()


def init_db():
    """建立資料表(已存在就略過),並幫舊的 trackly.db 補上後來新增的欄位。"""
    os.makedirs(PHOTO_DIR, exist_ok=True)
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'expense',   -- expense(支出) / income(收入)
            date TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL DEFAULT '',
            end_time TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            done INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS journals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            mood TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            emoji TEXT NOT NULL DEFAULT '',          -- 沒有照片時顯示的封面表情
            photo_path TEXT NOT NULL DEFAULT ''      -- 照片檔名(檔案放在 photos/)
        );
        CREATE TABLE IF NOT EXISTS kv (               -- 每天的心情與所有設定
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
        CREATE INDEX IF NOT EXISTS idx_tasks_date ON tasks(date);
        CREATE INDEX IF NOT EXISTS idx_journals_date ON journals(date);
        """)
        # 舊資料庫升級:補上後來新增的欄位(已存在就略過)
        _add_column(conn, "expenses", "time", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "journals", "tags", "TEXT NOT NULL DEFAULT ''")


def _add_column(conn, table, column, definition):
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


# ---------- 共用的列操作 ----------
def _get_row(conn, table, row_id):
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"{table} #{row_id} not found")
    return row


def _must_change(cursor, table, row_id):
    """UPDATE / DELETE 一列都沒動到,代表沒有這個 id"""
    if cursor.rowcount == 0:
        raise NotFoundError(f"{table} #{row_id} not found")


def _delete(table, row_id):
    with connect() as conn:
        _must_change(conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,)), table, row_id)


# ---------- 輸入驗證 ----------
def _text(value, name, max_len, required=True):
    """去掉前後空白;required 時不能空白,也不能超過 max_len 個字"""
    value = str(value if value is not None else "").strip()
    if required and not value:
        raise ValueError(f"{name} is required")
    if len(value) > max_len:
        raise ValueError(f"{name} is too long (max {max_len} characters)")
    return value


def _date(value):
    """一定要是真的日期,格式 YYYY-MM-DD(2026-02-30 不行)"""
    value = str(value or "")
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            datetime.strptime(value, "%Y-%m-%d")
            return value
    except ValueError:
        pass
    raise ValueError("Please enter a valid date")


def _time(value):
    """可以空白;有填就統一成 HH:MM(例如 9:5 → 09:05),否則字串比較開始/結束時間會出錯"""
    value = str(value or "").strip()
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Please enter a valid time")


# ---------- 記帳(支出 / 收入) ----------
def _expense_fields(d):
    """檢查一筆收支,回傳要寫進資料庫的欄位(順序和 SQL 一樣)"""
    kind = d.get("kind") or "expense"
    if kind not in ("expense", "income"):
        raise ValueError("Type must be expense or income")
    try:
        amount = float(d.get("amount"))
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number")
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("Amount must be greater than 0")
    if amount > MAX_AMOUNT:
        raise ValueError("Amount is too large (max 999,999,999)")
    return (
        _text(d.get("title"), "Title", 60),
        amount,
        _text(d.get("category"), "Category", 30),
        kind,
        _date(d.get("date")),
        _text(d.get("note"), "Note", 200, required=False),
        _time(d.get("time")),
    )


def list_expenses():
    """新的在前(日期、時間由晚到早)"""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM expenses ORDER BY date DESC, time DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def add_expense(d):
    fields = _expense_fields(d)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (title, amount, category, kind, date, note, time) "
            "VALUES (?,?,?,?,?,?,?)", fields)
        return dict(_get_row(conn, "expenses", cur.lastrowid))


def update_expense(expense_id, d):
    fields = _expense_fields(d)
    with connect() as conn:
        _must_change(conn.execute(
            "UPDATE expenses SET title=?, amount=?, category=?, kind=?, date=?, "
            "note=?, time=? WHERE id=?", fields + (expense_id,)), "expenses", expense_id)
        return dict(_get_row(conn, "expenses", expense_id))


def delete_expense(expense_id):
    _delete("expenses", expense_id)


# ---------- 統計(日 / 週 / 月 / 年) ----------
def get_range(period, ref_day=None):
    """ref_day 所在期間的 (起日, 迄日)。period: day / week(週一到週日) / month / year"""
    ref = date.fromisoformat(_date(ref_day)) if ref_day else date.today()
    if period == "day":
        start = end = ref
    elif period == "week":
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
    elif period == "month":
        start = ref.replace(day=1)
        end = ref.replace(day=calendar.monthrange(ref.year, ref.month)[1])
    elif period == "year":
        start, end = ref.replace(month=1, day=1), ref.replace(month=12, day=31)
    else:
        raise ValueError("period must be day, week, month or year")
    return start.isoformat(), end.isoformat()


def _day_before(start):
    """期間開始的前一天,一定落在上一個同類期間裡(用來比較「比昨天 / 上週…」)"""
    return (date.fromisoformat(start) - timedelta(days=1)).isoformat()


def _period_sums(conn, start, end):
    """這段期間的 (收入合計, 支出合計, {類別: 支出合計})"""
    rows = conn.execute(
        "SELECT kind, category, SUM(amount) AS s FROM expenses "
        "WHERE date BETWEEN ? AND ? GROUP BY kind, category", (start, end)).fetchall()
    income = expense = 0.0
    by_category = {}
    for r in rows:
        if r["kind"] == "income":
            income += r["s"]
        else:
            expense += r["s"]
            by_category[r["category"]] = by_category.get(r["category"], 0.0) + r["s"]
    return income, expense, by_category


def summary(period, ref_day=None):
    """該期間的 income(收入)、expense(支出)、total(結餘 = 收入 - 支出)、
    categories(各類別支出)與 prev_expense(上一期支出,用來算增減百分比)"""
    start, end = get_range(period, ref_day)
    prev_start, prev_end = get_range(period, _day_before(start))
    with connect() as conn:
        income, expense, by_category = _period_sums(conn, start, end)
        _, prev_expense, _ = _period_sums(conn, prev_start, prev_end)
    return {"start": start, "end": end, "income": income,
            "expense": expense, "total": income - expense,
            "categories": by_category, "prev_expense": prev_expense}


def summary_all(ref_day=None):
    return {p: summary(p, ref_day) for p in PERIODS}


# ---------- Check List(任務) ----------
def _task_fields(d):
    """檢查一個任務;開始 / 結束時間可以空白,兩個都有時結束不能比開始早"""
    start = _time(d.get("start"))
    end = _time(d.get("end"))
    if start and end and end < start:
        raise ValueError("End time must be after start time")
    return (
        _text(d.get("title"), "Task name", 80),
        _date(d.get("date")),
        start,
        end,
        _text(d.get("category"), "Category", 30),
        _text(d.get("note"), "Note", 300, required=False),
    )


def _task_dict(row):
    """資料庫欄位名 → API 用的名字(start_time → start,done 變成 true / false)"""
    return {"id": row["id"], "title": row["title"], "date": row["date"],
            "start": row["start_time"], "end": row["end_time"],
            "category": row["category"], "note": row["note"],
            "done": bool(row["done"])}


def list_tasks():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY date, id").fetchall()
    return [_task_dict(r) for r in rows]


def add_task(d):
    fields = _task_fields(d)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, date, start_time, end_time, category, note) "
            "VALUES (?,?,?,?,?,?)", fields)
        return _task_dict(_get_row(conn, "tasks", cur.lastrowid))


def update_task(task_id, d):
    fields = _task_fields(d)
    with connect() as conn:
        _must_change(conn.execute(
            "UPDATE tasks SET title=?, date=?, start_time=?, end_time=?, "
            "category=?, note=? WHERE id=?", fields + (task_id,)), "tasks", task_id)
        return _task_dict(_get_row(conn, "tasks", task_id))


def toggle_task(task_id):
    """勾選 / 取消勾選"""
    with connect() as conn:
        _must_change(conn.execute("UPDATE tasks SET done = 1 - done WHERE id = ?", (task_id,)), "tasks", task_id)
        return _task_dict(_get_row(conn, "tasks", task_id))


def delete_task(task_id):
    _delete("tasks", task_id)


# ---------- 照片檔案(日記照片、頭像共用) ----------
def _save_photo(data_url):
    """把瀏覽器傳來的 data URL 存成 photos/ 裡的檔案,回傳檔名"""
    m = re.fullmatch(r"data:(image/[a-z+.\-]+);base64,(.+)", str(data_url), re.S)
    if not m or m.group(1) not in PHOTO_TYPES:
        raise ValueError("Unsupported image type (use JPG, PNG, GIF or WEBP)")
    extension, header_ok = PHOTO_TYPES[m.group(1)]
    try:
        raw = base64.b64decode(m.group(2), validate=True)
    except ValueError:
        raise ValueError("Invalid image data")
    if len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("Photo is too large (max 8 MB)")
    if not header_ok(raw):
        raise ValueError("The file is not a valid image")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    name = uuid.uuid4().hex + extension          # 隨機檔名,不會撞名也猜不到
    with open(os.path.join(PHOTO_DIR, name), "wb") as f:
        f.write(raw)
    return name


def _delete_photo(name):
    if name:
        path = os.path.join(PHOTO_DIR, os.path.basename(name))   # basename:不能刪到 photos/ 以外的檔案
        if os.path.isfile(path):
            os.remove(path)


@contextmanager
def _photo_swap(old, data_url=None, remove=False):
    """換照片:with _photo_swap(舊檔名, 新照片, 是否移除) as 檔名: 把檔名寫進資料庫

    給出要存的檔名(新照片 > 移除時的空字串 > 原本的)。
    區塊裡出錯 → 刪掉剛存的新檔;成功且換了 → 刪掉舊檔。"""
    new = _save_photo(data_url) if data_url else ("" if remove else old)
    try:
        yield new
    except Exception:
        if new != old:
            _delete_photo(new)
        raise
    if new != old:
        _delete_photo(old)


# ---------- Journal(日記:文字 + 照片 + 標籤) ----------
def _mood(value):
    if value not in MOODS:
        raise ValueError("Please choose a mood")
    return value


def _tags(value):
    """標籤:最多 5 個,每個最多 20 字,重複的只留一個;存成以逗號分隔的字串"""
    if value in (None, ""):
        return ""
    if not isinstance(value, list):
        raise ValueError("Tags must be a list")
    tags = []
    for tag in value:
        tag = _text(tag, "Tag", 20).replace(",", " ")     # 逗號是分隔符號,不能出現在標籤裡
        if tag not in tags:
            tags.append(tag)
    if len(tags) > 5:
        raise ValueError("Too many tags (max 5)")
    return ",".join(tags)


def _journal_fields(d):
    return (
        _date(d.get("date")),
        _mood(d.get("mood")),
        _text(d.get("title"), "Title", 80),
        _text(d.get("body"), "Your thoughts", 5000),
        _text(d.get("photo"), "Cover emoji", 8, required=False),    # API 的 "photo" 是封面表情(歷史命名)
        _tags(d.get("tags")),
    )


def _journal_dict(row):
    return {"id": row["id"], "date": row["date"], "mood": row["mood"],
            "title": row["title"], "body": row["body"], "photo": row["emoji"],
            "tags": [t for t in row["tags"].split(",") if t],
            "photo_url": f"/photos/{row['photo_path']}" if row["photo_path"] else ""}


def list_journals():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM journals ORDER BY date DESC, id DESC").fetchall()
    return [_journal_dict(r) for r in rows]


def add_journal(d):
    """d["photo_data"](可選)是照片的 data URL"""
    fields = _journal_fields(d)
    with _photo_swap("", d.get("photo_data")) as photo, connect() as conn:
        cur = conn.execute(
            "INSERT INTO journals (date, mood, title, body, emoji, tags, photo_path) "
            "VALUES (?,?,?,?,?,?,?)", fields + (photo,))
        return _journal_dict(_get_row(conn, "journals", cur.lastrowid))


def update_journal(journal_id, d):
    """d["photo_data"] 換新照片;d["remove_photo"] 移除照片;都沒有就保留原本的"""
    fields = _journal_fields(d)
    with connect() as conn:
        old_photo = _get_row(conn, "journals", journal_id)["photo_path"]
    # 先 commit 新的紀錄,成功後才刪舊照片(所以寫入用自己的連線,放在 _photo_swap 裡面)
    with _photo_swap(old_photo, d.get("photo_data"), d.get("remove_photo")) as photo, connect() as conn:
        conn.execute(
            "UPDATE journals SET date=?, mood=?, title=?, body=?, emoji=?, "
            "tags=?, photo_path=? WHERE id=?", fields + (photo, journal_id))
        return _journal_dict(_get_row(conn, "journals", journal_id))


def delete_journal(journal_id):
    with connect() as conn:
        row = _get_row(conn, "journals", journal_id)
        conn.execute("DELETE FROM journals WHERE id = ?", (journal_id,))
    _delete_photo(row["photo_path"])


# ---------- 心情(kv 表裡的 "mood:YYYY-MM-DD") ----------
def _kv_get(key, default=None):
    with connect() as conn:
        row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _kv_set(key, value):
    with connect() as conn:
        conn.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def get_mood(day):
    """還沒選就回傳空字串"""
    return _kv_get(f"mood:{day}", "")


def set_mood(day, mood):
    _kv_set(f"mood:{_date(day)}", _mood(mood))
    return mood


# ---------- 設定(kv 表裡的 "settings",存成 JSON) ----------
def get_settings():
    """存過的設定;沒存過的欄位用預設值"""
    try:
        saved = json.loads(_kv_get("settings", "{}"))
    except ValueError:
        saved = {}
    return {key: saved.get(key, default) for key, (default, _) in SETTINGS.items()}


def _budget(value):
    """每月預算:空白 = 0(未設定);整數就存整數,否則留兩位小數"""
    try:
        value = float(value if value not in (None, "") else 0)
    except (TypeError, ValueError):
        raise ValueError("Budget must be a number")
    if not math.isfinite(value) or value < 0:
        raise ValueError("Budget can't be negative")
    if value > 100_000_000:
        raise ValueError("Budget is too large")
    return int(value) if value == int(value) else round(value, 2)


def _categories(value):
    """自訂支出類別:不能空白、不能和內建或彼此重複(不分大小寫),最多 8 個"""
    if not isinstance(value, list):
        raise ValueError("Categories must be a list")
    taken = {c.lower() for c in categories.EXPENSE_FIXED}
    result = []
    for name in value:
        name = _text(name, "Category", 20)
        if name.lower() in taken:
            raise ValueError("That category already exists")
        taken.add(name.lower())
        result.append(name)
    if len(result) > MAX_CUSTOM_CATEGORIES:
        raise ValueError(f"Too many categories (max {MAX_CUSTOM_CATEGORIES})")
    return result


def _flag(key):
    """檢查函式:只接受 true / false"""
    def check(value):
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        return value
    return check


def _one_of(options, message):
    """檢查函式:只接受 options 裡的值"""
    def check(value):
        if value not in options:
            raise ValueError(message)
        return value
    return check


def _notify_time(value):
    value = _time(value)
    if not value:
        raise ValueError("Please enter a valid time")
    return value


# 每個設定:(預設值, 檢查函式)。介面可只送要改的欄位;檢查函式是 None 的不能直接設定。
SETTINGS = {
    "notifications": (True, _flag("notifications")),
    "notify_time": ("20:00", _notify_time),
    "name": ("", lambda value: _text(value, "Nickname", 20)),     # 第一次開啟 App 時由使用者自己輸入
    "avatar": ("panda", _one_of(AVATARS, "Unknown avatar")),     # panda / photo / custom(使用者上傳的照片)
    "avatar_photo": ("", None),                                  # 上傳的頭像檔名(放在 photos/);只能用 avatar_data 設定
    "theme": ("light", _one_of(THEMES, "Unknown theme")),
    "language": ("zh", _one_of(LANGUAGES, "Unknown language")),
    "tutorial_done": (False, _flag("tutorial_done")),
    "font_size": ("standard", _one_of(FONT_SIZES, "Unknown font size")),
    "monthly_budget": (0, _budget),                              # 每月預算(NT$),0 = 未設定
    "expense_categories": ([], _categories),                     # 使用者自己新增的支出類別
}


def set_settings(d):
    """只更新有送來的欄位。
    頭像照片用 avatar_data(圖片的 data URL)上傳,會自動把 avatar 設成 custom。"""
    s = get_settings()
    d = dict(d)
    avatar_data = d.pop("avatar_data", None)
    for key, value in d.items():
        check = SETTINGS.get(key, (None, None))[1]
        if check is None:
            raise ValueError(f"Unknown setting: {key}")
        s[key] = check(value)

    if avatar_data:
        s["avatar"] = "custom"
    elif s["avatar"] == "custom" and not s["avatar_photo"]:
        raise ValueError("Please choose a photo")
    # 換回熊貓 / 照片時,刪掉上傳的頭像
    with _photo_swap(s["avatar_photo"], avatar_data, remove=s["avatar"] != "custom") as photo:
        s["avatar_photo"] = photo
        _kv_set("settings", json.dumps(s, ensure_ascii=False))
    return s


# ---------- 整包資料 / 重設 ----------
def get_all(day=None):
    """GET /api/data:畫面需要的所有資料(day 預設今天,影響心情與統計)"""
    day = _date(day) if day else today()
    return {
        "expenses": list_expenses(),
        "tasks": list_tasks(),
        "journals": list_journals(),
        "settings": get_settings(),
        "mood": get_mood(day),
        "summary": summary_all(day),
    }


def reset_all():
    """刪掉所有資料與照片(設定也會回到預設值)"""
    avatar_photo = get_settings()["avatar_photo"]
    with connect() as conn:
        photos = [r["photo_path"] for r in conn.execute(
            "SELECT photo_path FROM journals WHERE photo_path != ''")]
        for table in ("expenses", "tasks", "journals", "kv"):
            conn.execute(f"DELETE FROM {table}")
    for name in photos + [avatar_photo]:
        _delete_photo(name)
