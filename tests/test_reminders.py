"""Tests for trackly/reminders.py: when pings and the midday nudge are due, their texts,
and the rows the home-screen widget shows. Plain Python, no Android needed."""
from datetime import datetime
from pathlib import Path

from trackly import reminders

DAY = "2026-11-28"
NOW = datetime(2026, 11, 28, 8, 0)
ON = {"notifications": True, "notify_time": "12:00", "language": "zh"}
OFF = {**ON, "notifications": False}


def task(id_, start="09:00", remind=True, done=False, date=DAY, title=None, category="Study"):
    return {"id": id_, "title": title or f"Task {id_}", "date": date, "start": start,
            "end": "", "category": category, "note": "", "done": done, "remind": remind}


def kinds(events):
    return [(e.when, e.kind, e.task_id) for e in events]


def test_ping_30_min_before():
    events = reminders.next_events([task(1)], ON, NOW)
    assert (datetime(2026, 11, 28, 8, 30), "task", 1) in kinds(events)


def test_ping_at_start_when_saved_late():
    events = reminders.next_events([task(1)], ON, datetime(2026, 11, 28, 8, 45))
    assert (datetime(2026, 11, 28, 9, 0), "task", 1) in kinds(events)


def test_no_ping_after_start_or_without_remind_or_done():
    tasks = [task(1, start="07:00"), task(2, remind=False), task(3, done=True), task(4, start="")]
    assert not [e for e in reminders.next_events(tasks, ON, NOW) if e.kind == "task"]


def test_notifications_off_silences_everything():
    assert [e.kind for e in reminders.next_events([task(1)], OFF, NOW)] == ["midnight"]


def test_events_sorted_and_in_future():
    events = reminders.next_events([task(1, start="13:00"), task(2)], ON, NOW)
    assert [e.when for e in events] == sorted(e.when for e in events)
    assert all(e.when > NOW for e in events)
    assert kinds(events)[:3] == [(datetime(2026, 11, 28, 8, 30), "task", 2),
                                 (datetime(2026, 11, 28, 12, 0), "nudge", None),
                                 (datetime(2026, 11, 28, 12, 30), "task", 1)]


def test_next_events_includes_midnight_tick():
    events = reminders.next_events([task(1, start="23:50")], ON, datetime(2026, 11, 28, 22, 0))
    assert (datetime(2026, 11, 28, 23, 20), "task", 1) in kinds(events)
    assert (datetime(2026, 11, 29, 0, 0), "midnight", None) in kinds(events)


def test_nudge_tomorrow_after_todays_has_passed():
    events = reminders.next_events([], ON, datetime(2026, 11, 28, 13, 0))
    assert (datetime(2026, 11, 29, 12, 0), "nudge", None) in kinds(events)


def test_nudge_only_with_unfinished_tasks():
    noon = datetime(2026, 11, 28, 12, 0)
    tasks = [task(1, start=""), task(2, start="18:00", remind=False), task(3, done=True)]
    notices = reminders.due_now(tasks, ON, noon, set())
    assert [(n.key, n.text) for n in notices] == [("nudge:2026-11-28", "今天還有 2 件事要做 💪")]
    assert reminders.due_now([task(3, done=True)], ON, noon, set()) == []
    assert reminders.due_now([], ON, noon, set()) == []


def test_ping_text_and_key():
    [notice] = reminders.due_now([task(1, title="上課：資料結構")], ON, datetime(2026, 11, 28, 8, 30), set())
    assert notice.key == "task:1:2026-11-28T09:00"
    assert notice.title == "上課：資料結構"
    assert notice.text == "09:00 開始（還有 30 分鐘）"
    assert notice.day == DAY
    en = reminders.due_now([task(1)], {**ON, "language": "en"}, datetime(2026, 11, 28, 8, 50), set())
    assert en[0].text == "Starts at 09:00 (in 10 min)"


def test_due_now_tolerates_lateness_once():
    late = datetime(2026, 11, 28, 8, 40)
    [notice] = reminders.due_now([task(1)], ON, late, set())
    assert reminders.due_now([task(1)], ON, late, {notice.key}) == []
    assert reminders.due_now([task(1)], ON, datetime(2026, 11, 28, 9, 1), set()) == []    # already started


def test_ping_at_start_says_now():
    [notice] = reminders.due_now([task(1)], ON, datetime(2026, 11, 28, 9, 0), set())
    assert notice.text == "09:00 現在開始"


def test_ping_at_start_survives_a_slow_wake_up():
    """Android 叫醒 App 要一點時間,所以鬧鐘響時總是已經過了開始時間一下下
    Waking the app takes Android a moment, so the alarm always lands just after the start."""
    for late in (datetime(2026, 11, 28, 9, 0, 1, 500000), datetime(2026, 11, 28, 9, 0, 59)):
        [notice] = reminders.due_now([task(1)], ON, late, set())
        assert notice.text == "09:00 現在開始"
        assert reminders.due_now([task(1)], ON, late, {notice.key}) == []


def test_the_app_may_set_exact_alarms():
    """Android 13+ 要 USE_EXACT_ALARM 才會自動允許準時鬧鐘,不然提醒最多會晚 10 分鐘
    Android 13+ only allows exact alarms by itself with USE_EXACT_ALARM; without it reminders can be 10 minutes late."""
    manifest = (Path(reminders.__file__).parents[1] / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
    assert '"android.permission.USE_EXACT_ALARM"' in manifest
    assert '"android.permission.SCHEDULE_EXACT_ALARM"' in manifest


def test_one_thing_left_is_singular_in_english():
    [notice] = reminders.due_now([task(1, start="")], {**ON, "language": "en"}, datetime(2026, 11, 28, 12, 0), set())
    assert "1 thing " in notice.text


def test_late_nudge_within_15_min_only():
    tasks = [task(1, start="")]
    assert len(reminders.due_now(tasks, ON, datetime(2026, 11, 28, 12, 14), set())) == 1
    assert reminders.due_now(tasks, ON, datetime(2026, 11, 28, 12, 16), set()) == []


def test_due_now_respects_notifications_off():
    assert reminders.due_now([task(1)], OFF, datetime(2026, 11, 28, 8, 30), set()) == []
    assert reminders.due_now([task(1)], OFF, datetime(2026, 11, 28, 12, 0), set()) == []


def test_rescheduling_uses_current_tasks():
    moved = task(1, start="10:00")
    first = [e for e in reminders.next_events([moved], ON, NOW) if e.kind == "task"][0]
    assert first.when == datetime(2026, 11, 28, 9, 30)


def test_widget_rows_unfinished_sorted():
    tasks = [task(1, start="18:00"), task(2, start=""), task(3, start="09:00", done=True),
             task(4, start="07:00"), task(5, date="2026-11-29")]
    rows = reminders.widget_rows(tasks, DAY)
    assert [r["id"] for r in rows] == [4, 1, 2]
    assert rows[0] == {"id": 4, "title": "Task 4", "start": "07:00", "color": reminders.argb("#8D7BC4")}


def test_widget_empty_texts():
    assert reminders.widget_empty_text([], DAY, "zh") == "今天還沒有任務"
    assert reminders.widget_empty_text([task(1, done=True)], DAY, "zh") == "今天都完成了 🎉"
    assert reminders.widget_empty_text([], DAY, "en") == "No tasks today"
    assert reminders.widget_empty_text([task(1, done=True)], DAY, "en") == "All done today 🎉"


def test_minutes_round_up_when_alarm_is_a_bit_late():
    [notice] = reminders.due_now([task(1)], ON, datetime(2026, 11, 28, 8, 30, 0, 135000), set())
    assert notice.text == "09:00 開始（還有 30 分鐘）"


def test_argb_fits_a_java_int():
    assert reminders.argb("#8D7BC4") == 0xFF8D7BC4 - (1 << 32)
    assert reminders.argb("#000000") == -(1 << 24)
    assert all(-(1 << 31) <= reminders.argb(c) < (1 << 31) for c in ("#FFFFFF", "#000000", "#5E54C4"))


def test_task_colors_builtin_custom_and_unknown():
    custom = ["Club", "Work"]
    assert reminders.task_color("Study") == "#8D7BC4"
    assert reminders.task_color("Health", custom) == "#7EA6DB"
    assert reminders.task_color("Club", custom) == reminders.CUSTOM_DOT[0]
    assert reminders.task_color("Work", custom) == reminders.CUSTOM_DOT[1]
    # 被刪掉的自訂類別算 Others / a deleted custom category counts as Others
    assert reminders.task_color("Gone", custom) == reminders.TASK_DOT["Others"]
    many = [f"C{i}" for i in range(10)]
    assert reminders.task_color("C9", many) == reminders.CUSTOM_DOT[1]


def test_widget_rows_carry_category_color():
    rows = reminders.widget_rows([task(1, category="Club"), task(2, category="Life")], DAY, ["Club"])
    assert [r["color"] for r in rows] == [reminders.argb(reminders.CUSTOM_DOT[0]), reminders.argb("#E89BBE")]


def test_widget_header_counts_and_progress():
    tasks = [task(1, done=True), task(2), task(3, done=True), task(4, date="2026-11-29")]
    zh = reminders.widget_header(tasks, DAY, "zh")
    assert zh == {"title": "Check List", "date": "11月28日 週六", "done": "2", "total": " / 3",
                  "label": "Tasks", "left": "還有 1 件", "progress": 66}
    en = reminders.widget_header(tasks, DAY, "en")
    assert (en["date"], en["left"]) == ("Sat, Nov 28", "1 left")


def test_widget_header_without_tasks():
    head = reminders.widget_header([], DAY, "en")
    assert (head["done"], head["total"], head["left"], head["progress"]) == ("0", " / 0", "0 left", 0)
