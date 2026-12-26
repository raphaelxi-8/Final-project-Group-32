"""Trackly 資料層(SQLite)。
Trackly data layer (SQLite).

所有資料庫操作都集中在這個檔案,app.py 只負責網頁路由。只使用 Python 內建模組。
Every database operation lives in this file; app.py only handles the web routes.
It uses only modules built into Python (nothing to pip install).

約定 / Conventions:
- 每個寫入函式先檢查輸入,錯了就 raise ValueError(英文訊息)→ app.py 回 400,
  畫面上再由 i18n.translate_error 翻成中文。
  Every write function checks its input first and raises ValueError (English message)
  → app.py replies 400, and i18n.translate_error turns it into Chinese on screen.
- 找不到指定 id 的紀錄 → raise NotFoundError → app.py 回 404。
  No record with that id → NotFoundError → app.py replies 404.
- 日期一律是 "YYYY-MM-DD" 字串,時間是 "HH:MM" 字串(字串比較就等於時間先後)。
  Dates are always "YYYY-MM-DD" strings and times "HH:MM" strings, so comparing the
  strings gives the same order as comparing the dates/times.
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
import moods

# 檔案位置:可以用環境變數改(測試就是這樣用暫存資料夾,不會動到真的資料)
# File locations: environment variables can override them (tests use this to point at a
# temp folder, so they never touch the real data)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TRACKLY_DB", os.path.join(BASE_DIR, "trackly.db"))
PHOTO_DIR = os.environ.get("TRACKLY_PHOTOS", os.path.join(BASE_DIR, "photos"))

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_AMOUNT = 999_999_999          # 單筆金額上限(NT$),太大的數字多半是打錯 / max amount per entry; bigger is almost surely a typo
# 支援的圖片:MIME 類型 → (副檔名, 檢查檔頭的函式);檔頭不對就不是真的圖片
# Supported images: MIME type → (file extension, function that checks the first bytes).
# Every image format starts with known "magic" bytes; if they're wrong it isn't a real image.
PHOTO_TYPES = {
    "image/jpeg": (".jpg", lambda raw: raw.startswith(b"\xff\xd8")),
    "image/png": (".png", lambda raw: raw.startswith(b"\x89PNG")),
    "image/gif": (".gif", lambda raw: raw.startswith(b"GIF8")),
    "image/webp": (".webp", lambda raw: raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"),
}
PERIODS = ("day", "week", "month", "year")

# 設定可以選的值(每個設定的預設值與檢查方式見下面的 SETTINGS)
# Allowed values for settings (each setting's default and check are in SETTINGS below)
AVATARS = ("panda", "photo", "custom")
THEMES = ("light", "dark")
LANGUAGES = ("zh", "en")
FONT_SIZES = ("small", "standard", "large")
MAX_CUSTOM_CATEGORIES = 8
# 新手清單的五件事,照這個順序(見下面的 tick_step;畫面在 views/onboarding.py)
# The five things on the first-steps list, in this order (see tick_step below; the screens are in views/onboarding.py)
FIRST_STEPS = ("mood", "task", "expense", "journal", "look")


class NotFoundError(LookupError):
    """找不到指定的紀錄 / The requested record doesn't exist."""


# ---------- 連線與建表 / Connecting and creating tables ----------
# @contextmanager 讓這個函式可以用在 with 裡:
#     with connect() as conn:
#         ...用 conn 做事...
# yield 之前的程式在 with 開始時跑,yield 之後的在 with 結束時跑。
# @contextmanager lets this function be used in a "with" block:
#     with connect() as conn:
#         ...use conn...
# Code before "yield" runs when the block starts; code after it runs when the block ends.
@contextmanager
def connect():
    """開啟連線;成功時自動 commit,失敗時 rollback,最後一定關閉。
    Open a connection; commit (save) on success, roll back (undo) on error, always close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # 查詢結果可以用 row["欄位名"] 取值 / rows can be read as row["column"]
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def _write_transaction():
    """「先讀再寫」用的連線:一開始就拿到寫入權,別人要等我們寫完才能寫(讀到的值不會過時)。
    BEGIN IMMEDIATE = 現在就開始交易並鎖住寫入。
    A connection for "read, then write": it takes the write lock first, so nobody else can
    write until we're done (what we read can't go stale).
    BEGIN IMMEDIATE = start the transaction now and lock writing."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def today():
    """今天的日期字串 "YYYY-MM-DD" / Today's date as "YYYY-MM-DD"."""
    return date.today().isoformat()


def init_db():
    """建立資料表(已存在就略過),並幫舊的 trackly.db 補上後來新增的欄位。
    Create the tables (skipped if they exist) and add newer columns to an old trackly.db."""
    os.makedirs(PHOTO_DIR, exist_ok=True)
    with connect() as conn:
        # 一個表 = 一種資料;每一列 = 一筆紀錄。id 會自動編號。
        # One table per kind of data; one row per record. "id" numbers itself automatically.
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
            done INTEGER NOT NULL DEFAULT 0         -- 0 = 未完成 not done, 1 = 完成 done
        );
        CREATE TABLE IF NOT EXISTS journals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            mood TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            emoji TEXT NOT NULL DEFAULT '',          -- 沒有照片時顯示的封面表情 / cover emoji when there's no photo
            photo_path TEXT NOT NULL DEFAULT ''      -- 照片檔名(檔案放在 photos/)/ photo file name (file is in photos/)
        );
        CREATE TABLE IF NOT EXISTS kv (               -- 每天的心情與所有設定 / daily moods and all settings
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        -- 索引:依日期查詢時比較快 / indexes make lookups by date faster
        CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
        CREATE INDEX IF NOT EXISTS idx_tasks_date ON tasks(date);
        CREATE INDEX IF NOT EXISTS idx_journals_date ON journals(date);
        """)
        # 舊資料庫升級:補上後來新增的欄位(已存在就略過)
        # Upgrade old databases: add columns that were added later (skipped if present)
        _add_column(conn, "expenses", "time", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "journals", "tags", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "tasks", "remind", "INTEGER NOT NULL DEFAULT 0")
    _move_reminder_to_noon()
    _drop_practice()


def _drop_practice():
    """一次性:舊版教學會存「練習資料」,做到一半就關掉的會留下來(記在 kv 的 "practice"),在這裡刪掉。
    One-time: the old tutorial saved practice records. One that was closed halfway left them behind
    (noted in kv "practice"), so they are deleted here."""
    notes = _kv_get("practice")
    if notes is not None:
        _discard((table, record_id) for table, record_id, *_ in json.loads(notes))
        with connect() as conn:
            conn.execute("DELETE FROM kv WHERE key = 'practice'")


def _move_reminder_to_noon():
    """一次性:提醒時間的預設從 20:00 改成 12:00(中午提醒)。舊版會把整份設定存起來,
    所以存著 20:00 的手機也改成 12:00;之後使用者自己選的時間不再動。
    One-time: the reminder time's default moved from 20:00 to 12:00 (the midday nudge).
    The old app stored every setting, so a phone holding 20:00 moves to 12:00 too;
    after that, whatever time the user picks is left alone."""
    if _kv_get("notify_noon_migrated"):
        return
    with _write_transaction() as conn:
        saved = _saved_settings(conn)
        if saved.get("notify_time") == "20:00":
            saved["notify_time"] = "12:00"
            _kv_set("settings", json.dumps(saved, ensure_ascii=False), conn)
        _kv_set("notify_noon_migrated", "1", conn)


# ---------- 資料改變時通知 / Change hook ----------
# 任務或設定存好之後,會呼叫這裡的每個函式(參數是 "tasks" 或 "settings")。
# 手機 App 用它來重排提醒、更新桌面小工具;db.py 本身不知道 Android。
# After tasks or settings are saved, every function in this list is called with
# "tasks" or "settings". The phone app uses it to reschedule reminders and refresh
# the home-screen widget; db.py itself knows nothing about Android.
on_change = []


def _changed(kind):
    """通知所有監聽者;監聽者出錯只印出來,不影響存檔
    Tell every listener; a listener's error is only printed, it never breaks the save."""
    for listener in list(on_change):
        try:
            listener(kind)
        except Exception as e:      # noqa: BLE001 — 提醒壞了也不能擋住存檔 / a broken reminder must not block saving
            print(f"Trackly: on_change listener failed: {e!r}")


def _add_column(conn, table, column, definition):
    """表裡沒有這個欄位才加上 / Add the column only if the table doesn't have it yet."""
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


# ---------- 共用的列操作 / Shared row helpers ----------
# 函式名稱開頭的底線 _ 表示「只在這個檔案內部使用」
# A leading underscore in a name means "only used inside this file"
def _get_row(conn, table, row_id):
    """取一列;沒有就 NotFoundError / Fetch one row, or raise NotFoundError."""
    # ? 是佔位符號,sqlite 會安全地填入值(避免 SQL injection)
    # "?" is a placeholder that sqlite fills in safely (prevents SQL injection)
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"{table} #{row_id} not found")
    return row


def _must_change(cursor, table, row_id):
    """UPDATE / DELETE 一列都沒動到,代表沒有這個 id
    If an UPDATE / DELETE touched no rows, that id doesn't exist."""
    if cursor.rowcount == 0:
        raise NotFoundError(f"{table} #{row_id} not found")


def _delete(table, row_id):
    """刪除一列 / Delete one row."""
    with connect() as conn:
        _must_change(conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,)), table, row_id)


# ---------- 輸入驗證 / Input checks ----------
def _text(value, name, max_len, required=True):
    """去掉前後空白;required 時不能空白,也不能超過 max_len 個字
    Trim spaces; if required it can't be empty, and it can't be longer than max_len."""
    value = str(value if value is not None else "").strip()
    if required and not value:
        raise ValueError(f"{name} is required")
    if len(value) > max_len:
        raise ValueError(f"{name} is too long (max {max_len} characters)")
    return value


# App 能用的第一天和最後一天;太極端的年份會讓日曆和週曆算到不存在的日期
# The first and last day the app works with; with extreme years the calendar and the week strip
# would run into dates that don't exist
FIRST_DAY, LAST_DAY = "2000-01-01", "2100-12-31"


def last_record_day():
    """支出和日記最晚的日期:一年後(可以先記下個月的房租,但擋掉打錯的年份)
    The latest date for an expense or journal entry: a year from now (next month's rent is fine, a mistyped year isn't)."""
    return (date.today() + timedelta(days=365)).isoformat()


def _date(value):
    """一定要是真的日期,格式 YYYY-MM-DD(2026-02-30 不行),在 FIRST_DAY 到 LAST_DAY 之間
    Must be a real date in YYYY-MM-DD form (2026-02-30 is rejected), from FIRST_DAY to LAST_DAY."""
    value = str(value or "")
    try:
        # 先用正規表示式檢查格式,再用 strptime 檢查日期是否存在
        # First the regex checks the shape, then strptime checks the date really exists
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            datetime.strptime(value, "%Y-%m-%d")
            if FIRST_DAY <= value <= LAST_DAY:
                return value
    except ValueError:
        pass
    raise ValueError("Please enter a valid date")


def _record_date(value):
    """支出 / 日記的日期:最多一年後 / An expense's or journal entry's date: at most a year ahead."""
    value = _date(value)
    if value > last_record_day():
        raise ValueError("The date can be at most a year from now")
    return value


def _time(value):
    """可以空白;有填就統一成 HH:MM(例如 9:5 → 09:05),否則字串比較開始/結束時間會出錯
    May be empty; otherwise it's normalised to HH:MM (9:5 → 09:05) so comparing
    start/end times as strings works."""
    value = str(value or "").strip()
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Please enter a valid time")


# ---------- 記帳(支出 / 收入)/ Money (expenses / income) ----------
def _expense_fields(d):
    """檢查一筆收支,回傳要寫進資料庫的欄位(順序和 SQL 一樣)
    Check one income/expense entry and return the columns to store (same order as the SQL)."""
    kind = d.get("kind") or "expense"
    if kind not in ("expense", "income"):
        raise ValueError("Type must be expense or income")
    try:
        amount = float(d.get("amount"))
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number")
    # isfinite 擋掉「無限大」和 NaN(不是數字)/ isfinite rejects infinity and NaN ("not a number")
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("Amount must be greater than 0")
    if amount > MAX_AMOUNT:
        raise ValueError("Amount is too large (max 999,999,999)")
    # 金額只留兩位小數;0.001 會變成 $0,所以不收 / amounts keep 2 decimals; 0.001 would become $0, so it's refused
    amount = round(amount, 2)
    if not amount:
        raise ValueError("Amount must be at least 0.01")
    return (
        _text(d.get("title"), "Title", 60),
        amount,
        _text(d.get("category"), "Category", 30),
        kind,
        _record_date(d.get("date")),
        _text(d.get("note"), "Note", 200, required=False),
        _time(d.get("time")),
    )


def list_expenses():
    """新的在前(日期、時間由晚到早)/ Newest first (latest date and time first)."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM expenses ORDER BY date DESC, time DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def add_expense(d):
    """新增一筆,回傳存好的紀錄(含新的 id)/ Add one entry; returns the saved record with its new id."""
    fields = _expense_fields(d)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (title, amount, category, kind, date, note, time) "
            "VALUES (?,?,?,?,?,?,?)", fields)
        # lastrowid = 剛剛新增那一列的 id / the id of the row just inserted
        saved = dict(_get_row(conn, "expenses", cur.lastrowid))
    tick_step("expense", saved["id"])
    return saved


def update_expense(expense_id, d):
    """修改一筆 / Change one entry."""
    fields = _expense_fields(d)
    with connect() as conn:
        _must_change(conn.execute(
            "UPDATE expenses SET title=?, amount=?, category=?, kind=?, date=?, "
            "note=?, time=? WHERE id=?", fields + (expense_id,)), "expenses", expense_id)
        return dict(_get_row(conn, "expenses", expense_id))


def delete_expense(expense_id):
    _delete("expenses", expense_id)


# ---------- 統計(日 / 週 / 月 / 年)/ Totals (day / week / month / year) ----------
def get_range(period, ref_day=None):
    """ref_day 所在期間的 (起日, 迄日)。period: day / week(週一到週日) / month / year
    (first day, last day) of the period containing ref_day.
    period: day / week (Monday to Sunday) / month / year"""
    if isinstance(ref_day, date):       # summary 算「上一期」時用的,不用再檢查 / from summary's "previous period"; needs no check
        ref = ref_day
    else:
        ref = date.fromisoformat(_date(ref_day)) if ref_day else date.today()
    if period == "day":
        start = end = ref
    elif period == "week":
        # weekday():週一 = 0 … 週日 = 6,往回退幾天就是週一
        # weekday(): Monday = 0 … Sunday = 6, so going back that many days gives Monday
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
    elif period == "month":
        start = ref.replace(day=1)
        # monthrange(...)[1] = 這個月有幾天 / how many days this month has
        end = ref.replace(day=calendar.monthrange(ref.year, ref.month)[1])
    elif period == "year":
        start, end = ref.replace(month=1, day=1), ref.replace(month=12, day=31)
    else:
        raise ValueError("period must be day, week, month or year")
    return start.isoformat(), end.isoformat()


def _day_before(start):
    """期間開始的前一天,一定落在上一個同類期間裡(用來比較「比昨天 / 上週…」)
    The day before a period starts; it always falls in the previous period of the same
    kind (used for "compared with yesterday / last week…")."""
    return date.fromisoformat(start) - timedelta(days=1)


def _period_sums(conn, start, end):
    """這段期間的 (收入合計, 支出合計, {類別: 支出合計})
    For this period: (total income, total spending, {category: spending})."""
    # GROUP BY:同一種 kind + category 的金額加總成一列
    # GROUP BY: adds up the amounts for each kind + category pair into one row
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
    categories(各類別支出)與 prev_expense(上一期支出,用來算增減百分比)
    For the period: income, expense, total (balance = income - expense),
    categories (spending per category) and prev_expense (last period's spending,
    used for the up/down percentage)."""
    start, end = get_range(period, ref_day)
    prev_start, prev_end = get_range(period, _day_before(start))
    with connect() as conn:
        income, expense, by_category = _period_sums(conn, start, end)
        # _ 表示「這個值用不到」/ "_" means "we don't need this value"
        _, prev_expense, _ = _period_sums(conn, prev_start, prev_end)
    return {"start": start, "end": end, "income": income,
            "expense": expense, "total": income - expense,
            "categories": by_category, "prev_expense": prev_expense}


def summary_all(ref_day=None):
    """四種期間一次算好 / All four periods at once: {"day": ..., "week": ..., ...}"""
    return {p: summary(p, ref_day) for p in PERIODS}


# ---------- Check List(任務 / tasks) ----------
def _task_fields(d):
    """檢查一個任務;開始 / 結束時間可以空白,兩個都有時結束不能比開始早
    Check one task. Start / end time may be empty; if both are set, end can't be before start."""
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
        # 提醒要有開始時間才有意義 / a reminder needs a start time to mean anything
        int(bool(d.get("remind")) and bool(start)),
    )


def _task_dict(row):
    """資料庫欄位名 → API 用的名字(start_time → start,done 變成 true / false)
    Database column names → API names (start_time → start, done becomes true / false)."""
    return {"id": row["id"], "title": row["title"], "date": row["date"],
            "start": row["start_time"], "end": row["end_time"],
            "category": row["category"], "note": row["note"],
            "done": bool(row["done"]), "remind": bool(row["remind"])}


def list_tasks():
    """依日期排序 / Sorted by date."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY date, id").fetchall()
    return [_task_dict(r) for r in rows]


def add_task(d):
    """新增任務;新任務只能排今天或以後(編輯舊任務用 update_task,過去的日期也可以)
    Add a task. A new task can only be for today or later (update_task, for editing,
    still accepts past dates)."""
    fields = _task_fields(d)
    # 日期字串可以直接比大小(見檔案開頭)/ date strings compare in date order (see the top of this file)
    if fields[1] < today():
        raise ValueError("New tasks can't be in the past")
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, date, start_time, end_time, category, note, remind) "
            "VALUES (?,?,?,?,?,?,?)", fields)
        saved = _task_dict(_get_row(conn, "tasks", cur.lastrowid))
    _changed("tasks")
    tick_step("task", saved["id"])
    return saved


def update_task(task_id, d):
    fields = _task_fields(d)
    with connect() as conn:
        _must_change(conn.execute(
            "UPDATE tasks SET title=?, date=?, start_time=?, end_time=?, "
            "category=?, note=?, remind=? WHERE id=?", fields + (task_id,)), "tasks", task_id)
        saved = _task_dict(_get_row(conn, "tasks", task_id))
    _changed("tasks")
    return saved


def toggle_task(task_id):
    """勾選 / 取消勾選 / Tick or untick."""
    with connect() as conn:
        # 1 - done:0 變 1、1 變 0 / 1 - done turns 0 into 1 and 1 into 0
        _must_change(conn.execute("UPDATE tasks SET done = 1 - done WHERE id = ?", (task_id,)), "tasks", task_id)
        saved = _task_dict(_get_row(conn, "tasks", task_id))
    _changed("tasks")
    return saved


def complete_task(task_id):
    """標成完成(不是切換):桌面小工具連按兩下也不會變回未完成
    Mark as done (not a toggle), so a double tap on the widget can't undo it."""
    with connect() as conn:
        _must_change(conn.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,)), "tasks", task_id)
        saved = _task_dict(_get_row(conn, "tasks", task_id))
    _changed("tasks")
    return saved


def delete_task(task_id):
    _delete("tasks", task_id)
    _changed("tasks")


# ---------- 照片檔案(日記照片、頭像共用)/ Photo files (shared by journals and avatar) ----------
def _save_photo(data_url):
    """把瀏覽器傳來的 data URL 存成 photos/ 裡的檔案,回傳檔名
    Save a data URL sent by the browser as a file in photos/ and return the file name.
    A data URL looks like "data:image/png;base64,iVBORw0..." (the image as text)."""
    m = re.fullmatch(r"data:(image/[a-z+.\-]+);base64,(.+)", str(data_url), re.S)
    if not m or m.group(1) not in PHOTO_TYPES:
        raise ValueError("Unsupported image type (use JPG, PNG, GIF or WEBP)")
    extension, header_ok = PHOTO_TYPES[m.group(1)]
    try:
        # base64 文字 → 原本的圖片位元組 / base64 text → the original image bytes
        raw = base64.b64decode(m.group(2), validate=True)
    except ValueError:
        raise ValueError("Invalid image data")
    if len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("Photo is too large (max 8 MB)")
    if not header_ok(raw):
        raise ValueError("The file is not a valid image")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    name = uuid.uuid4().hex + extension          # 隨機檔名,不會撞名也猜不到 / random name: no clashes, can't be guessed
    with open(os.path.join(PHOTO_DIR, name), "wb") as f:
        f.write(raw)
    return name


def _delete_photo(name):
    """刪掉 photos/ 裡的一個檔案(沒有就算了)/ Delete one file in photos/ (fine if it's already gone)."""
    if name:
        path = os.path.join(PHOTO_DIR, os.path.basename(name))   # basename:不能刪到 photos/ 以外的檔案 / basename: can't delete outside photos/
        if os.path.isfile(path):
            os.remove(path)


@contextmanager
def _photo_swap(old, data_url=None, remove=False):
    """換照片:with _photo_swap(舊檔名, 新照片, 是否移除) as 檔名: 把檔名寫進資料庫

    給出要存的檔名(新照片 > 移除時的空字串 > 原本的)。
    區塊裡出錯 → 刪掉剛存的新檔;成功且換了 → 刪掉舊檔。

    Swap a photo: with _photo_swap(old name, new photo, remove?) as name: store name in the db

    Gives the file name to store (new photo > "" when removing > the old one).
    If the block fails → delete the new file we just saved; if it succeeds and the
    photo changed → delete the old file. So we never lose a photo or leave junk files."""
    new = _save_photo(data_url) if data_url else ("" if remove else old)
    try:
        yield new
    except Exception:
        if new != old:
            _delete_photo(new)
        raise
    if new != old:
        _delete_photo(old)


# ---------- Journal(日記:文字 + 照片 + 標籤 / text + photo + tags) ----------
def _tags(value):
    """標籤:最多 5 個,每個最多 20 字,重複的只留一個;存成以逗號分隔的字串
    Tags: at most 5, each up to 20 characters, duplicates removed; stored as one
    comma-separated string, e.g. "school,friends"."""
    if value in (None, ""):
        return ""
    if not isinstance(value, list):
        raise ValueError("Tags must be a list")
    tags = []
    for tag in value:
        tag = _text(tag, "Tag", 20).replace(",", " ")     # 逗號是分隔符號,不能出現在標籤裡 / commas separate tags, so none inside one
        if tag not in tags:
            tags.append(tag)
    if len(tags) > 5:
        raise ValueError("Too many tags (max 5)")
    return ",".join(tags)


def _journal_fields(d):
    """檢查一篇日記,回傳要存的欄位 / Check one journal entry and return the columns to store."""
    return (
        _record_date(d.get("date")),
        moods.check(d.get("mood")),
        _text(d.get("title"), "Title", 80),
        _text(d.get("body"), "Your thoughts", 5000),
        _text(d.get("photo"), "Cover emoji", 8, required=False),    # API 的 "photo" 是封面表情(歷史命名)/ the API's "photo" is the cover emoji (old name)
        _tags(d.get("tags")),
    )


def _journal_dict(row):
    """資料庫的一列 → API 用的格式 / A database row → the API's format."""
    return {"id": row["id"], "date": row["date"], "mood": row["mood"],
            "title": row["title"], "body": row["body"], "photo": row["emoji"],
            "tags": [t for t in row["tags"].split(",") if t],
            "photo_url": f"/photos/{row['photo_path']}" if row["photo_path"] else ""}


def list_journals():
    """新的在前 / Newest first."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM journals ORDER BY date DESC, id DESC").fetchall()
    return [_journal_dict(r) for r in rows]


def add_journal(d):
    """d["photo_data"](可選)是照片的 data URL
    d["photo_data"] (optional) is the photo as a data URL."""
    fields = _journal_fields(d)
    # 兩個 with 寫在一起:先存照片,再寫資料庫;資料庫失敗會把照片刪掉
    # Two "with"s in one line: save the photo, then write the db; if the db fails the photo is removed
    with _photo_swap("", d.get("photo_data")) as photo, connect() as conn:
        cur = conn.execute(
            "INSERT INTO journals (date, mood, title, body, emoji, tags, photo_path) "
            "VALUES (?,?,?,?,?,?,?)", fields + (photo,))
        saved = _journal_dict(_get_row(conn, "journals", cur.lastrowid))
    tick_step("journal", saved["id"])
    return saved


def update_journal(journal_id, d):
    """d["photo_data"] 換新照片;d["remove_photo"] 移除照片;都沒有就保留原本的
    d["photo_data"] = new photo; d["remove_photo"] = remove it; neither = keep the old one."""
    fields = _journal_fields(d)
    with connect() as conn:
        old_photo = _get_row(conn, "journals", journal_id)["photo_path"]
    # 先 commit 新的紀錄,成功後才刪舊照片(所以寫入用自己的連線,放在 _photo_swap 裡面)
    # Commit the new record first and only then delete the old photo (that's why the write
    # uses its own connection inside _photo_swap)
    with _photo_swap(old_photo, d.get("photo_data"), d.get("remove_photo")) as photo, connect() as conn:
        conn.execute(
            "UPDATE journals SET date=?, mood=?, title=?, body=?, emoji=?, "
            "tags=?, photo_path=? WHERE id=?", fields + (photo, journal_id))
        return _journal_dict(_get_row(conn, "journals", journal_id))


def delete_journal(journal_id):
    """刪掉日記,也刪掉它的照片檔 / Delete the entry and its photo file."""
    with connect() as conn:
        row = _get_row(conn, "journals", journal_id)
        conn.execute("DELETE FROM journals WHERE id = ?", (journal_id,))
    _delete_photo(row["photo_path"])


# ---------- 心情(kv 表裡的 "mood:YYYY-MM-DD")/ Mood (stored in kv as "mood:YYYY-MM-DD") ----------
# kv = key-value:一個名字對一個值,像 Python 的 dict
# kv = key-value: one name maps to one value, like a Python dict
# conn:已經在交易裡就把連線傳進來,沒傳就自己開一個
# conn: pass the connection when already inside a transaction; otherwise one is opened here
def _kv_get(key, default=None, conn=None):
    if conn is None:
        with connect() as conn:
            return _kv_get(key, default, conn)
    row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _kv_set(key, value, conn=None):
    if conn is None:
        with connect() as conn:
            return _kv_set(key, value, conn)
    # 沒有就新增,已經有就更新("upsert")/ insert if missing, otherwise update ("upsert")
    conn.execute(
        "INSERT INTO kv (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def get_mood(day):
    """還沒選就回傳空字串 / Empty string if no mood was picked that day."""
    return _kv_get(f"mood:{day}", "")


def set_mood(day, mood):
    _kv_set(f"mood:{_date(day)}", moods.check(mood))
    tick_step("mood")
    return mood


# ---------- 設定(kv 表裡的 "settings",存成 JSON)/ Settings (kv "settings", stored as JSON) ----------
def _saved_settings(conn=None):
    """資料庫裡真的存過的設定(沒有預設值);內容壞掉就當作沒存過
    Only the settings really stored in the db (no defaults); corrupt content counts as none."""
    try:
        saved = json.loads(_kv_get("settings", "{}", conn))
    except ValueError:
        saved = None
    return saved if isinstance(saved, dict) else {}


def _with_defaults(saved):
    """補上沒存過的設定的預設值 / Fill in the defaults for settings never saved."""
    return {key: saved.get(key, default) for key, (default, _) in SETTINGS.items()}


def get_settings():
    """存過的設定;沒存過的欄位用預設值
    The saved settings; anything never saved uses its default."""
    return _with_defaults(_saved_settings())


def _budget(value):
    """每月預算:空白 = 0(未設定);整數就存整數,否則留兩位小數
    Monthly budget: empty = 0 (not set); whole numbers stay whole, others keep 2 decimals."""
    try:
        value = float(value if value not in (None, "") else 0)
    except (TypeError, ValueError):
        raise ValueError("Budget must be a number")
    if not math.isfinite(value) or value < 0:
        raise ValueError("Budget can't be negative")
    if value > 100_000_000:
        raise ValueError("Budget is too large")
    # 0 = 沒有預算,所以小到會變成 0 的數字不收 / 0 means no budget, so a number that would round to 0 is refused
    if value and not round(value, 2):
        raise ValueError("Budget must be at least 0.01")
    return int(value) if value == int(value) else round(value, 2)


def _custom_categories(fixed):
    """做出自訂類別的檢查函式(支出和任務共用;fixed = 不能重複用的內建名字)
    Build the check for a custom category list (shared by expenses and tasks;
    fixed = built-in names that can't be reused)."""
    return lambda value: _categories(value, fixed)


def _categories(value, fixed=categories.EXPENSE_FIXED):
    """自訂類別:不能空白、不能和內建或彼此重複(不分大小寫),最多 8 個
    Custom categories: not empty, no repeats of built-in names or each other
    (ignoring upper/lower case), at most 8."""
    if not isinstance(value, list):
        raise ValueError("Categories must be a list")
    taken = {c.lower() for c in fixed}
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


def _category_looks(value):
    """自訂類別的圖示和顏色:{哪個清單: {名字: {"icon", "color"}}}
    Icon and colour of the user's own categories: {which list: {name: {"icon", "color"}}}."""
    result = {}
    if not isinstance(value, dict) or not set(value) <= set(CATEGORY_SETTINGS):
        raise ValueError("Invalid request")
    for key, looks in value.items():
        if not isinstance(looks, dict) or len(looks) > MAX_CUSTOM_CATEGORIES:
            raise ValueError("Invalid request")
        result[key] = {_text(name, "Category", 20): _look(look) for name, look in looks.items()}
    return result


def _look(look):
    """檢查一個類別的外觀 / Check one category's look."""
    look = look if isinstance(look, dict) else {}
    icon, color = look.get("icon"), look.get("color")
    if icon not in categories.ICONS:
        raise ValueError("Please choose an icon")
    if color not in list(categories.COLORS):
        raise ValueError("Please choose a color")
    return {"icon": icon, "color": color}


def _first_steps(value):
    """新手清單:None = 還沒開;不然是 {做好的事: 那筆紀錄的 id}(心情和外觀沒有紀錄,記 0)
    The first-steps list: None = not open, else {thing done: its record's id} (the mood and the
    look have no record, so theirs is 0)."""
    # type(n) is int:True 在 Python 也算整數,用 isinstance 會放行 / True counts as an int in Python, so isinstance would let it through
    if value is not None and not (isinstance(value, dict) and set(value) <= set(FIRST_STEPS)
                                  and all(type(n) is int and n >= 0 for n in value.values())):
        raise ValueError("Invalid request")
    return value


# 下面兩個函式「做出」檢查函式:先給條件,回傳一個只檢查那個條件的小函式
# The next two functions *build* check functions: give them a rule and they return a
# small function that checks just that rule
def _flag(key):
    """檢查函式:只接受 true / false / Check function: only true / false allowed."""
    def check(value):
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        return value
    return check


def _one_of(options, message):
    """檢查函式:只接受 options 裡的值 / Check function: only values in options allowed."""
    def check(value):
        if value not in options:
            raise ValueError(message)
        return value
    return check


def _notify_time(value):
    """提醒時間不能空白 / The reminder time can't be empty."""
    value = _time(value)
    if not value:
        raise ValueError("Please enter a valid time")
    return value


# 每個設定:(預設值, 檢查函式)。介面可只送要改的欄位;檢查函式是 None 的不能直接設定。
# Each setting: (default value, check function). The app may send only the fields it
# changes; a setting whose check is None can't be set directly.
SETTINGS = {
    "notifications": (True, _flag("notifications")),
    "notify_time": ("12:00", _notify_time),
    "name": ("", lambda value: _text(value, "Nickname", 20)),     # 第一次開啟 App 時由使用者自己輸入 / typed in on first launch
    "avatar": ("panda", _one_of(AVATARS, "Unknown avatar")),     # panda / photo / custom(使用者上傳的照片 / uploaded photo)
    "avatar_photo": ("", None),                                  # 上傳的頭像檔名(放在 photos/);只能用 avatar_data 設定 / file name of the uploaded avatar; set only via avatar_data
    "theme": ("light", _one_of(THEMES, "Unknown theme")),
    "language": ("zh", _one_of(LANGUAGES, "Unknown language")),
    "tutorial_done": (False, _flag("tutorial_done")),            # 新手清單做完了,或被收起來 / the first-steps list is finished or put away
    "first_steps": (None, _first_steps),                         # 新手清單上的勾,見 tick_step / the ticks on the first-steps list, see tick_step
    "font_size": ("standard", _one_of(FONT_SIZES, "Unknown font size")),
    "monthly_budget": (0, _budget),                              # 每月預算(NT$),0 = 未設定 / monthly budget, 0 = not set
    "expense_categories": ([], _custom_categories(categories.EXPENSE_FIXED)),  # 使用者自己新增的支出類別 / the user's own expense categories
    "task_categories": ([], _custom_categories(categories.TASK)),     # 使用者自己新增的任務類別 / the user's own task categories
    "category_looks": ({}, _category_looks),                     # 這些類別的圖示和顏色 / the icon and colour of those categories
}


def _update_settings(changes_for, avatar_data=None):
    """所有改設定的動作都走這裡:讀出 → 檢查 → 寫回是同一個交易,兩支手機同時改也不會互相蓋掉。
    changes_for(目前的設定) 回傳要改的欄位。只存「以前存過的 + 這次送來的」,沒碰過的不存預設值。
    Every settings change goes through here: read → check → write is one transaction, so two
    phones changing settings at the same time can't overwrite each other.
    changes_for(current settings) returns the fields to change. Only what was saved before plus
    what was sent is stored; defaults of untouched settings are not."""
    with _write_transaction() as conn:
        saved = _saved_settings(conn)
        for key, value in changes_for(_with_defaults(saved)).items():
            # 找這個設定的檢查函式;不認得的設定就是錯誤
            # Look up this setting's check function; an unknown setting is an error
            check = SETTINGS.get(key, (None, None))[1]
            if check is None:
                raise ValueError(f"Unknown setting: {key}")
            saved[key] = check(value)
        if avatar_data:
            saved["avatar"] = "custom"
        s = _with_defaults(saved)
        old_photo = s["avatar_photo"]
        if s["avatar"] == "custom" and not avatar_data and not old_photo:
            raise ValueError("Please choose a photo")
        # 換回熊貓 / 照片時,刪掉上傳的頭像
        # When switching back to the panda / photo avatar, delete the uploaded one
        with _photo_swap(old_photo, avatar_data, remove=s["avatar"] != "custom") as photo:
            if photo != old_photo:
                saved["avatar_photo"] = photo
            # ensure_ascii=False:中文直接存,不會變成 \u4e2d 這種樣子
            # ensure_ascii=False: Chinese is stored as-is instead of \u4e2d escapes
            _kv_set("settings", json.dumps(saved, ensure_ascii=False), conn)
            # 在這裡就 commit:_photo_swap 結束時會刪舊照片,那時新設定一定要已經存好
            # Commit right here: _photo_swap deletes the old photo when it ends, and by then
            # the new settings must already be saved
            conn.commit()
    _changed("settings")
    return _with_defaults(saved)


def set_settings(d):
    """只更新有送來的欄位,回傳全部設定。
    頭像照片用 avatar_data(圖片的 data URL)上傳,會自動把 avatar 設成 custom。
    Only the fields that were sent are updated; returns all settings.
    An avatar photo is uploaded as avatar_data (a data URL), which sets avatar to "custom"."""
    d = dict(d)
    avatar_data = d.pop("avatar_data", None)
    # 換主題或字體大小 = 做了新手清單的「外觀」/ a new theme or text size does "the look" on the first-steps list
    look = not {"theme", "font_size"}.isdisjoint(d)
    return _update_settings(lambda current: {**(_ticked(current, "look") if look else {}), **d}, avatar_data)


# 使用者可以自己加類別的設定 / the settings that hold the user's own categories
CATEGORY_SETTINGS = ("expense_categories", "task_categories")


def _category_args(key, name):
    """檢查加 / 刪類別的參數,回傳去掉前後空白的名字
    Check the arguments for adding / removing a category; returns the trimmed name."""
    if key not in CATEGORY_SETTINGS or not isinstance(name, str):
        raise ValueError("Invalid request")
    return name.strip()


def _with_look(current, key, names, name=None, look=None):
    """category_looks 的新內容:只留還在清單(names)裡的,並把 name 的外觀換成 look
    The new category_looks: keeps only names still on the list, and gives name this look."""
    looks = {n: v for n, v in current["category_looks"].get(key, {}).items() if n in names and n != name}
    if look:
        looks[name] = look
    return {**current["category_looks"], key: looks}


def add_category(key, name, icon=None, color=None):
    """加一個自訂類別(key 見 CATEGORY_SETTINGS),回傳全部設定;檢查規則見 _categories。
    icon / color 可以不給(就沒有圖示,畫面用第一個字代替)
    Add one custom category (key: see CATEGORY_SETTINGS); returns all settings. The rules are in
    _categories. icon / color are optional (without them the screens show the first letter)."""
    name = _category_args(key, name)
    look = {"icon": icon, "color": color} if icon is not None or color is not None else None

    def changes(current):
        names = current[key] + [name]
        return {key: names, "category_looks": _with_look(current, key, names, name, look)}
    return _update_settings(changes)


def change_category(key, name, icon, color):
    """換一個自訂類別的圖示和顏色,回傳全部設定
    Change one custom category's icon and colour; returns all settings."""
    name = _category_args(key, name)

    def changes(current):
        if name not in current[key]:
            raise NotFoundError("That item no longer exists")
        return {"category_looks": _with_look(current, key, current[key], name, {"icon": icon, "color": color})}
    return _update_settings(changes)


def remove_category(key, name):
    """刪一個自訂類別,回傳全部設定;已經不在了也不算錯誤
    Remove one custom category; returns all settings. It's fine if it's already gone."""
    name = _category_args(key, name)

    def changes(current):
        names = [c for c in current[key] if c != name]
        return {key: names, "category_looks": _with_look(current, key, names)}
    return _update_settings(changes)


# ---------- 新手清單 / The first-steps list ----------
# 教學是一張清單:五件事(FIRST_STEPS),真的做了才打勾。新增任務、支出、日記,選心情,換外觀的函式
# 存好後都會來打勾,所以跟著導覽做、自己逛的時候做都算。勾的旁邊記下那筆紀錄的 id:導覽要亮它,
# 完成畫面要列出它(id 不會重複使用,不會認錯別筆)。
# The tutorial is a list of five things (FIRST_STEPS), and each is ticked only when it's really done. The
# functions that add a task, expense or journal entry, set the mood or change the look all tick it after
# saving, so it counts on the guided tour and when the user finds it alone. Next to the tick is that
# record's id: the tour lights it up and the finished screen lists it (ids are never reused, so it can't
# be mistaken for another record).
def _ticked(settings, step, record_id=0):
    """做了這件事之後要存的 first_steps;清單沒開或早就打勾了 = 空的 {}(不用存)
    The first_steps to store once this thing is done; {} (nothing to store) if the list isn't open or
    it was ticked before."""
    steps = settings["first_steps"]
    if settings["tutorial_done"] or steps is None or step in steps:
        return {}
    return {"first_steps": {**steps, step: record_id}}


def tick_step(step, record_id=0):
    """在新手清單上打勾 / Tick a thing on the first-steps list."""
    if _ticked(get_settings(), step):          # 清單大多時候沒開,先看一眼就好 / the list is rarely open, so look first
        _update_settings(lambda current: _ticked(current, step, record_id))


def start_first_steps():
    """開一張新的清單(第一次使用,或在 Settings 重新播放)
    Open a fresh list (first use, or replayed from Settings)."""
    return _update_settings(lambda current: {"tutorial_done": False, "first_steps": {}})


def close_first_steps(remove=False):
    """收起清單;remove = 為了清單新增的任務、支出、日記也一起刪掉
    Put the list away; remove = also delete the task, expense and journal entry added for it."""
    if remove:
        steps = get_settings()["first_steps"] or {}
        _discard((table, steps[step]) for step, table in
                 (("task", "tasks"), ("expense", "expenses"), ("journal", "journals")) if step in steps)
    return _update_settings(lambda current: {"tutorial_done": True, "first_steps": None})


def _discard(records):
    """刪掉這些 (表名, id);已經不在的就略過 / Delete these (table, id) records, skipping any already gone."""
    delete = {"tasks": delete_task, "expenses": delete_expense, "journals": delete_journal}
    for table, record_id in records:
        try:
            delete[table](record_id)
        except NotFoundError:
            pass


# ---------- 整包資料 / 重設 / All data / reset ----------
def get_all(day=None):
    """GET /api/data:畫面需要的所有資料(day 預設今天,影響心情與統計)
    GET /api/data: everything the screens need (day defaults to today; it picks the mood
    and the totals)."""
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
    """刪掉所有資料與照片(設定也會回到預設值)
    Delete all data and photos (settings go back to their defaults too)."""
    with _write_transaction() as conn:
        avatar_photo = _with_defaults(_saved_settings(conn))["avatar_photo"]
        photos = [r["photo_path"] for r in conn.execute(
            "SELECT photo_path FROM journals WHERE photo_path != ''")]
        for table in ("expenses", "tasks", "journals", "kv"):
            conn.execute(f"DELETE FROM {table}")
        # 重設後的資料庫不是舊版的:留著記號,下次啟動才不會把使用者自己選的 20:00 改掉
        # A reset database isn't an old one: keep the flag, or the next start would change a
        # 20:00 the user picked themselves (see _move_reminder_to_noon)
        _kv_set("notify_noon_migrated", "1", conn)
    # 資料庫清完後才刪檔案 / delete the files only after the database is cleared
    for name in photos + [avatar_photo]:
        _delete_photo(name)
    _changed("tasks")
    _changed("settings")
