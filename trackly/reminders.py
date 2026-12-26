"""提醒與桌面小工具的規則(純 Python,電腦上也能測試,不碰 Android)。
Rules for reminders and the home-screen widget (plain Python: testable on a PC, no Android).

- 任務提醒:有開「提醒我」又有開始時間、還沒完成的任務,開始前 30 分鐘通知;
  太晚才存(不到 30 分鐘)就在開始時通知;已經開始就不通知。
  Task pings: tasks with "Remind me" on, a start time and not done ping 30 min before the
  start; saved later than that → at the start; already started → no ping.
- 中午提醒:每天設定的時間(預設 12:00),今天還有沒做完的任務才通知。
  Midday nudge: at the set time (default 12:00), only if today still has unfinished tasks.
- 午夜:讓桌面小工具換成新的一天。/ Midnight: the widget switches to the new day.
- 設定裡關掉通知 = 任務提醒和中午提醒都不發。
  Notifications off in Settings = no task pings and no nudge.

Android 那一邊(trackly/alarms.py)只要照 next_events 排鬧鐘、照 due_now 發通知。
The Android side (trackly/alarms.py) only sets alarms from next_events and shows what
due_now returns.
"""
import math
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

import categories
from i18n import Translator

LEAD = timedelta(minutes=30)        # 任務開始前多久提醒 / how long before a task starts it pings
WAKE_UP = timedelta(minutes=1)      # 鬧鐘叫醒 App 要一點時間,這麼久以內還算「現在開始」/ waking the app takes a moment; within this it still "starts now"
LATE_OK = timedelta(minutes=15)     # 中午提醒最多晚多久還發 / how late the nudge may still show

# 小工具每一列左邊小圓點的顏色(比 App 的類別膠囊深一點,在淺色卡片上才看得到)
# The colour of the small dot on each widget row (a bit deeper than the app's category pills,
# so it shows on the light row cards)
TASK_DOT = {"Study": "#8D7BC4", "Life": "#E89BBE", "Health": "#7EA6DB", categories.OTHERS: "#E6C35C"}
# 沒選過顏色的自訂類別依序用的顏色,和 views/ui.py 的 CUSTOM_COLORS 一樣(選過的用 categories.COLORS)
# Used in order for custom categories without a picked colour, the same as CUSTOM_COLORS in
# views/ui.py (picked colours are in categories.COLORS)
CUSTOM_DOT = ("#CBB8F0", "#B8E0D2", "#F7C9B6", "#BCD3F5", "#F2D0E8", "#D8E7B4", "#F3E1A6", "#C6C1E6")


class Event(NamedTuple):
    """一個要排的鬧鐘 / One alarm to set. kind: "task" / "nudge" / "midnight"."""
    when: datetime
    kind: str
    task_id: int | None


class Notice(NamedTuple):
    """一則要顯示的通知;key 用來避免同一則發兩次
    One notification to show; key stops the same one from showing twice."""
    key: str
    title: str
    text: str
    day: str


def _at(day, hhmm):
    """"2026-11-28" + "09:00" → datetime"""
    return datetime.combine(date.fromisoformat(day), time.fromisoformat(hhmm))


def _pingable(task):
    """會提醒的任務:有開提醒、有開始時間、還沒完成
    A task that can ping: reminder on, has a start time, not done."""
    return task.get("remind") and task.get("start") and not task.get("done")


def ping_time(task, now):
    """這個任務該在什麼時候提醒(以 now 來看);不會提醒就回傳 None
    When this task should ping, seen from now; None if it won't."""
    if not _pingable(task):
        return None
    start = _at(task["date"], task["start"])
    if start - LEAD > now:
        return start - LEAD
    return start if start > now else None


def _unfinished_today(tasks, day):
    return [x for x in tasks if x["date"] == day and not x["done"]]


def next_events(tasks, settings, now):
    """接下來要排的鬧鐘,依時間排好,全部都在 now 之後(最少有下一個午夜)
    The upcoming alarms, sorted, all after now (always at least the next midnight)."""
    midnight = datetime.combine(now.date() + timedelta(days=1), time())
    events = [Event(midnight, "midnight", None)]
    if settings.get("notifications"):
        for x in tasks:
            when = ping_time(x, now)
            if when:
                events.append(Event(when, "task", x["id"]))
        for day in (now.date(), now.date() + timedelta(days=1)):
            nudge = _at(day.isoformat(), settings["notify_time"])
            if nudge > now:
                events.append(Event(nudge, "nudge", None))
    return sorted(events)


def due_now(tasks, settings, now, shown):
    """鬧鐘響了:現在要顯示哪些通知(shown 裡已經發過的 key 不再發)
    An alarm went off: which notifications to show now (keys in shown are skipped)."""
    if not settings.get("notifications"):
        return []
    t = Translator(settings.get("language", "zh"))
    notices = []
    for x in tasks:
        if not _pingable(x):
            continue
        start = _at(x["date"], x["start"])
        # 開始前 30 分鐘到剛開始之間都可以發(鬧鐘晚了一點也沒關係)
        # Anywhere from 30 min before until just after the start (fine if the alarm was a bit late)
        if start - LEAD <= now < start + WAKE_UP:
            # 無條件進位:08:30:00.1 還是「30 分鐘」/ round up: 08:30:00.1 still says "30 min"
            mins = math.ceil((start - now).total_seconds() / 60)
            notices.append(Notice(f"task:{x['id']}:{x['date']}T{x['start']}", x["title"],
                                  t("ping_text", x["start"], mins), x["date"]))
    today = now.date().isoformat()
    nudge = _at(today, settings["notify_time"])
    left = _unfinished_today(tasks, today)
    if nudge <= now <= nudge + LATE_OK and left:
        notices.append(Notice(f"nudge:{today}", t("nudge_title"), t("nudge_text", len(left)), today))
    return [n for n in notices if n.key not in shown]


def argb(hex_color):
    """"#RRGGBB" → Android 的顏色數字(不透明)。Java 的 int 有正負號,
    所以超過 2^31 的要換成負數,RemoteViews.setInt 才收得下。
    "#RRGGBB" → an Android colour number (opaque). Java's int is signed,
    so values past 2^31 become negative, which is what RemoteViews.setInt accepts."""
    value = 0xFF000000 | int(hex_color.lstrip("#"), 16)
    return value - (1 << 32) if value >= 1 << 31 else value


def task_color(category, custom=(), looks=None):
    """任務類別的顏色("#RRGGBB"):內建的有自己的顏色,自訂的用使用者選的(looks),沒選過就照順序挑,
    不認得的算 Others
    A task category's colour ("#RRGGBB"): built-in ones have their own, custom ones use the one the
    user picked (looks) or else go by position, unknown ones count as Others."""
    key = categories.task_key(category, custom)
    if key in TASK_DOT:
        return TASK_DOT[key]
    if looks and key in looks:
        return categories.COLORS[looks[key]["color"]]
    # % len(...):自訂類別比顏色多時從頭再用 / "%" wraps around when there are more categories than colours
    return CUSTOM_DOT[list(custom).index(key) % len(CUSTOM_DOT)]


def widget_rows(tasks, day, custom=(), looks=None):
    """桌面小工具的列:這天還沒完成的任務,有時間的照時間排,沒時間的放最後;
    color 是左邊小圓點的顏色(Android 的顏色數字);custom = 使用者自訂的任務類別,looks = 它們的圖示和顏色
    The widget's rows: that day's unfinished tasks, timed ones by time, untimed ones last;
    color is the row dot's colour (an Android colour number); custom = the user's own task categories,
    looks = their icons and colours."""
    rows = _unfinished_today(tasks, day)
    rows.sort(key=lambda x: (not x["start"], x["start"], x["id"]))
    return [{"id": x["id"], "title": x["title"], "start": x["start"],
             "color": argb(task_color(x.get("category", ""), custom, looks))} for x in rows]


def widget_header(tasks, day, lang):
    """小工具上方的文字和進度:標題、日期、做完幾件 / 共幾件、還剩幾件、進度(0–100)
    The widget's header texts and progress: title, date, done / total, how many are left,
    and progress (0–100)."""
    t = Translator(lang)
    today = [x for x in tasks if x["date"] == day]
    done = sum(1 for x in today if x["done"])
    total = len(today)
    return {"title": "Check List",          # 和底部分頁一樣,兩種語言都用英文 / English in both languages, like the bottom tab
            "date": t("widget_date", date.fromisoformat(day)),
            "done": str(done), "total": f" / {total}", "label": t("tasks"),
            "left": t("widget_left", total - done),
            "progress": done * 100 // total if total else 0}


def widget_empty_text(tasks, day, lang):
    """小工具沒有列時顯示的話:全部完成,或今天沒有任務
    The widget's line when it has no rows: all done, or no tasks today."""
    t = Translator(lang)
    any_today = any(x["date"] == day for x in tasks)
    return t("widget_all_done") if any_today else t("widget_no_tasks")
