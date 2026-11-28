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

from i18n import Translator

LEAD = timedelta(minutes=30)        # 任務開始前多久提醒 / how long before a task starts it pings
LATE_OK = timedelta(minutes=15)     # 中午提醒最多晚多久還發 / how late the nudge may still show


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
        # 開始前 30 分鐘到開始之間都可以發(鬧鐘晚了一點也沒關係)
        # Anywhere from 30 min before up to the start (fine if the alarm was a bit late)
        if start - LEAD <= now <= start:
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


def widget_rows(tasks, day):
    """桌面小工具的列:這天還沒完成的任務,有時間的照時間排,沒時間的放最後
    The widget's rows: that day's unfinished tasks, timed ones by time, untimed ones last."""
    rows = _unfinished_today(tasks, day)
    rows.sort(key=lambda x: (not x["start"], x["start"], x["id"]))
    return [{"id": x["id"], "title": x["title"], "start": x["start"]} for x in rows]


def widget_empty_text(tasks, day, lang):
    """小工具沒有列時顯示的話:全部完成,或今天沒有任務
    The widget's line when it has no rows: all done, or no tasks today."""
    t = Translator(lang)
    any_today = any(x["date"] == day for x in tasks)
    return t("widget_all_done") if any_today else t("widget_no_tasks")
