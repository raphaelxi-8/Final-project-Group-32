"""Trackly 資料層(SQLite)。
所有資料庫操作都集中在這個檔案,app.py 只負責網頁路由。
只使用 Python 內建模組。
"""
import base64
import math
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TRACKLY_DB", os.path.join(BASE_DIR, "trackly.db"))
PHOTO_DIR = os.environ.get("TRACKLY_PHOTOS", os.path.join(BASE_DIR, "photos"))

MAX_PHOTO_BYTES = 8 * 1024 * 1024
PHOTO_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
MOODS = ["😄", "😊", "😌", "😔", "😴", "🥰", "🤔"]


class NotFoundError(LookupError):
    """找不到指定的紀錄"""


# ---------- 基本工具 ----------
@contextmanager
def connect():
    """開啟連線;成功時自動 commit,失敗時 rollback,最後一定關閉。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def today():
    return date.today().strftime("%Y-%m-%d")


def init_db():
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
        CREATE TABLE IF NOT EXISTS kv (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
        CREATE INDEX IF NOT EXISTS idx_tasks_date ON tasks(date);
        CREATE INDEX IF NOT EXISTS idx_journals_date ON journals(date);
        """)


# ---------- 輸入驗證 ----------
def _text(value, name, max_len, required=True):
    value = str(value if value is not None else "").strip()
    if required and not value:
        raise ValueError(f"{name} is required")
    if len(value) > max_len:
        raise ValueError(f"{name} is too long (max {max_len} characters)")
    return value


def _date(value):
    value = str(value or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Please enter a valid date")
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Please enter a valid date")
    return value


def _time(value):
    value = str(value or "").strip()
    if value:
        try:
            # 統一成 HH:MM(例如 9:5 -> 09:05),否則字串比較開始/結束時間會出錯
            value = datetime.strptime(value, "%H:%M").strftime("%H:%M")
        except ValueError:
            raise ValueError("Please enter a valid time")
    return value


# ---------- 記帳 ----------
def _expense_fields(d):
    kind = d.get("kind") or "expense"
    if kind not in ("expense", "income"):
        raise ValueError("Type must be expense or income")
    try:
        amount = float(d.get("amount"))
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number")
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("Amount must be greater than 0")
    return (
        _text(d.get("title"), "Title", 60),
        amount,
        _text(d.get("category"), "Category", 30),
        kind,
        _date(d.get("date")),
        _text(d.get("note"), "Note", 200, required=False),
    )


def _get_row(conn, table, row_id):
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"{table} #{row_id} not found")
    return row


def list_expenses():
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM expenses ORDER BY date DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def add_expense(d):
    fields = _expense_fields(d)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (title, amount, category, kind, date, note) "
            "VALUES (?,?,?,?,?,?)", fields)
        return dict(_get_row(conn, "expenses", cur.lastrowid))


def update_expense(expense_id, d):
    fields = _expense_fields(d)
    with connect() as conn:
        _get_row(conn, "expenses", expense_id)
        conn.execute(
            "UPDATE expenses SET title=?, amount=?, category=?, kind=?, date=?, "
            "note=? WHERE id=?", fields + (expense_id,))
        return dict(_get_row(conn, "expenses", expense_id))


def delete_expense(expense_id):
    with connect() as conn:
        _get_row(conn, "expenses", expense_id)
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))


def get_range(period, ref_day=None):
    """回傳 (起日, 迄日)。period: day / week(週一到週日) / month"""
    ref = datetime.strptime(_date(ref_day), "%Y-%m-%d").date() if ref_day else date.today()
    if period == "day":
        start = end = ref
    elif period == "week":
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
    elif period == "month":
        start = ref.replace(day=1)
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        end = next_month - timedelta(days=1)
    else:
        raise ValueError("period must be day, week or month")
    return start.isoformat(), end.isoformat()


def summary(period, ref_day=None):
    """該期間的 income(收入)、expense(支出)、total(結餘 = 收入 - 支出)"""
    start, end = get_range(period, ref_day)
    with connect() as conn:
        rows = conn.execute(
            "SELECT kind, SUM(amount) AS s FROM expenses "
            "WHERE date BETWEEN ? AND ? GROUP BY kind", (start, end)).fetchall()
    sums = {r["kind"]: r["s"] for r in rows}
    income = sums.get("income", 0.0)
    expense = sums.get("expense", 0.0)
    return {"start": start, "end": end, "income": income,
            "expense": expense, "total": income - expense}


def summary_all(ref_day=None):
    return {p: summary(p, ref_day) for p in ("day", "week", "month")}


# ---------- Check List ----------
def _task_fields(d):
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
        _get_row(conn, "tasks", task_id)
        conn.execute(
            "UPDATE tasks SET title=?, date=?, start_time=?, end_time=?, "
            "category=?, note=? WHERE id=?", fields + (task_id,))
        return _task_dict(_get_row(conn, "tasks", task_id))


def toggle_task(task_id):
    with connect() as conn:
        _get_row(conn, "tasks", task_id)
        conn.execute("UPDATE tasks SET done = 1 - done WHERE id = ?", (task_id,))
        return _task_dict(_get_row(conn, "tasks", task_id))


def delete_task(task_id):
    with connect() as conn:
        _get_row(conn, "tasks", task_id)
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


# ---------- Journal(文字 + 照片) ----------
def _photo_ok(raw, mime):
    """簡單檢查檔頭,避免把非圖片檔存進來"""
    if mime == "image/jpeg":
        return raw.startswith(b"\xff\xd8")
    if mime == "image/png":
        return raw.startswith(b"\x89PNG")
    if mime == "image/gif":
        return raw.startswith(b"GIF8")
    if mime == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def _save_photo(data_url):
    """把瀏覽器傳來的 data URL 存成 photos/ 裡的檔案,回傳檔名"""
    m = re.fullmatch(r"data:(image/[a-z+.\-]+);base64,(.+)", str(data_url), re.S)
    if not m or m.group(1) not in PHOTO_TYPES:
        raise ValueError("Unsupported image type (use JPG, PNG, GIF or WEBP)")
    try:
        raw = base64.b64decode(m.group(2), validate=True)
    except ValueError:
        raise ValueError("Invalid image data")
    if len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("Photo is too large (max 8 MB)")
    if not _photo_ok(raw, m.group(1)):
        raise ValueError("The file is not a valid image")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    name = uuid.uuid4().hex + PHOTO_TYPES[m.group(1)]
    with open(os.path.join(PHOTO_DIR, name), "wb") as f:
        f.write(raw)
    return name


def _delete_photo(name):
    if name:
        path = os.path.join(PHOTO_DIR, os.path.basename(name))
        if os.path.isfile(path):
            os.remove(path)


def _journal_fields(d):
    return (
        _date(d.get("date")),
        _text(d.get("mood"), "Mood", 8),
        _text(d.get("title"), "Title", 80),
        _text(d.get("body"), "Your thoughts", 5000),
        _text(d.get("photo"), "Cover emoji", 8, required=False),
    )


def _journal_dict(row):
    return {"id": row["id"], "date": row["date"], "mood": row["mood"],
            "title": row["title"], "body": row["body"], "photo": row["emoji"],
            "photo_url": f"/photos/{row['photo_path']}" if row["photo_path"] else ""}


def list_journals():
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM journals ORDER BY date DESC, id DESC").fetchall()
    return [_journal_dict(r) for r in rows]


def add_journal(d):
    fields = _journal_fields(d)
    photo_name = _save_photo(d["photo_data"]) if d.get("photo_data") else ""
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO journals (date, mood, title, body, emoji, photo_path) "
                "VALUES (?,?,?,?,?,?)", fields + (photo_name,))
            return _journal_dict(_get_row(conn, "journals", cur.lastrowid))
    except Exception:
        _delete_photo(photo_name)
        raise


def update_journal(journal_id, d):
    fields = _journal_fields(d)
    with connect() as conn:
        old = _get_row(conn, "journals", journal_id)
    old_photo = old["photo_path"]
    new_photo = old_photo
    if d.get("photo_data"):
        new_photo = _save_photo(d["photo_data"])
    elif d.get("remove_photo"):
        new_photo = ""
    try:
        with connect() as conn:
            conn.execute(
                "UPDATE journals SET date=?, mood=?, title=?, body=?, emoji=?, "
                "photo_path=? WHERE id=?", fields + (new_photo, journal_id))
            result = _journal_dict(_get_row(conn, "journals", journal_id))
    except Exception:
        if new_photo != old_photo:
            _delete_photo(new_photo)
        raise
    if new_photo != old_photo:
        _delete_photo(old_photo)
    return result


def delete_journal(journal_id):
    with connect() as conn:
        row = _get_row(conn, "journals", journal_id)
        conn.execute("DELETE FROM journals WHERE id = ?", (journal_id,))
    _delete_photo(row["photo_path"])


# ---------- 心情與設定 ----------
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
    return _kv_get(f"mood:{day}", "😊")


def set_mood(day, mood):
    day = _date(day)
    if mood not in MOODS:
        raise ValueError("Unknown mood")
    _kv_set(f"mood:{day}", mood)
    return mood


def get_settings():
    return {"notifications": _kv_get("notifications", "1") == "1"}


def set_settings(d):
    value = d.get("notifications")
    if not isinstance(value, bool):
        raise ValueError("notifications must be true or false")
    _kv_set("notifications", "1" if value else "0")
    return get_settings()


# ---------- 整包資料 / 重設 ----------
def get_all(day=None):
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
    with connect() as conn:
        photos = [r["photo_path"] for r in conn.execute(
            "SELECT photo_path FROM journals WHERE photo_path != ''")]
        for table in ("expenses", "tasks", "journals", "kv"):
            conn.execute(f"DELETE FROM {table}")
    for name in photos:
        _delete_photo(name)
