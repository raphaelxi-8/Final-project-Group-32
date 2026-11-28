# Trackly APK: task reminders, midday nudge, Check List widget

Date: 2026-11-28 · Status: waiting for approval · Applies to the Android app only (BeeWare Briefcase)

## Why

On the phone, Trackly only does something while it's open. The user wants it to help during the
day without being opened:

- a ping for **the tasks they chose**, when the task starts,
- **one nudge halfway through the day** to get things done,
- a **home-screen Check List** they can tick off all day.

## Goals

1. **Task reminders (opt-in per task).** The task form gets a "Remind me 🔔" switch. It's off by
   default and only shown once the task has a start time. A task with the switch on gets a
   notification **30 minutes before** its start time, e.g. "上課：資料結構 · starts at 09:00 (in
   30 min)" (the user asked for "20–30 min before"). If a task is saved with less than 30 minutes
   to go, it pings at the start time instead; if the start has already passed, no ping. Done
   tasks never ping. Tapping it opens Trackly on the Check List for that day.
2. **Midday nudge.** Once a day, at the time set in Settings → Notifications, a notification goes
   out **only if today has unfinished tasks**: "You still have 3 things to do today 💪". It stays
   quiet if there's nothing planned or everything is done. The default time changes from 20:00 to
   **12:00**. Anyone who already saved a different time keeps theirs.
3. **Master switch.** Turning Notifications off in Settings silences everything: task pings and
   the nudge.
4. **Check List widget, Google Keep style** (the user's reference: Keep's single-note checklist
   widget). A resizable home-screen widget (the user drags it to the size they want): a soft
   rounded card in Trackly's lavender, no header, just rows of **today's unfinished tasks** with an
   empty checkbox each, plus a small round "open Trackly" button in the bottom-right corner.
   - Ticking a box marks the task done in the same database and **removes it from the widget**.
     (Unticking happens in the app.)
   - It **updates without the app being opened**: after a tick, when the day changes at
     midnight, and whenever tasks change in the app.
   - Tapping a task's name or the round button opens Trackly on the Check List.
   - When nothing is left: one friendly line ("今天都完成了 🎉" / no tasks: "今天還沒有任務").
   - Long lists scroll inside the widget.
5. **Language.** Notifications and the widget use the language saved in Settings (zh / en).

```
╭──────────────────────────────╮
│ ☐  運動 30 分鐘       18:00   │
│ ☐  買牛奶                     │
│ ☐  讀英文 20 分鐘     21:00   │
│                         (↗)  │
╰──────────────────────────────╯
```

## Non-goals

- Notifications on desktop, iOS or in the browser (the `python app.py` demo).
- Snooze, repeating tasks, choosing the reminder lead time per task, reminders for tasks without
  a start time.
- Widgets for Expense or Journal; adding or editing tasks from the widget.
- Push notifications from a server (everything stays on the phone).

## Anti-goals (a failure even if it technically works)

- Pings the user didn't ask for: a task without the switch on must never ping, and the nudge must
  never fire when nothing is left to do.
- A widget so slow to tick that it feels broken. If ticking from a fully closed app takes longer
  than about 3 s on the emulator, stop and bring it back to the user (fallback: Java, below).
- Losing the "≥ 50% Python" language-bar rule. All new logic is Python. The only non-Python files
  are Android XML resources, which GitHub doesn't count.

## Approaches considered

1. **Python through Chaquopy (chosen by the user).** Alarm receiver, widget provider and widget
   list service are Python classes built with `static_proxy`/`dynamic_proxy`, the same way
   `trackly/android.py` already works. They reuse `db.py`, so "today", the done flag and validation
   follow the same rules as the app. The cost: with the app fully closed, the first tick or ping
   has to start Python (likely 1–2 s).
2. **Native Java** (fallback only). Instant and standard, but about 300–400 lines of Java that read
   SQLite directly and duplicate the task rules. It also cuts into the Python share.
3. *Rejected:* a WebView-based widget. Android widgets can't host web content.

## Design

### Data (db.py)

- A new column `tasks.remind INTEGER NOT NULL DEFAULT 0`, added through `_add_column` so existing
  databases keep working.
- `remind` is part of task validation (bool). It's stored as 0 when the task has no start time.
- The `notify_time` default becomes `"12:00"`. Only people who never saved a time get the new
  default.
- **A change hook:** `db.on_change` is a list of callables, called after any task write
  (add / update / toggle / delete / reset) and any settings write. `db.py` stays free of Android
  code. The Android shell registers on it to reschedule alarms and refresh the widget.

### App screens (Python views, like everything else)

- Task form (`views/checklist.py`): a "Remind me 🔔" toggle under the time fields, only when
  `start` is set. `TaskForm.fields` gains `remind`. New strings go in `i18n.py`.
- Settings → Notifications: same screen. The text explains the midday nudge and that the switch
  covers task reminders too.
- The first time a reminder is switched on (or Notifications turned on) on Android 13+, ask for
  the `POST_NOTIFICATIONS` permission. JS calls an action the Android shell handles. If the user
  says no, the in-app switch still saves, and the Settings screen shows "notifications are blocked
  in Android settings".

### Pure logic, testable on a PC: `trackly/reminders.py`

- `next_events(tasks, settings, now)` → a sorted list of upcoming
  `(when, kind, payload)`:
  - task pings for tasks with `remind` and `start`, not done: at start − 30 min, or at the start
    if that moment has already passed, skipped if the start has passed;
  - the midday nudge for today/tomorrow (whether it actually notifies is decided when it fires,
    by counting unfinished tasks then);
  - a midnight "new day" tick for the widget.
- `due_now(tasks, settings, now)` → the notifications to show for an alarm that just fired. It
  allows a few minutes of lateness so a slightly late alarm isn't lost.
- `notification_text(...)` and `widget_rows(tasks, day)` build the text and rows using `i18n`;
  `widget_rows` returns only unfinished tasks, sorted by start time (no time last).
- Unit tests in `tests/test_reminders.py` (no Android needed).

### Android glue: `trackly/alarms.py` and `trackly/widget.py`

- **One alarm at a time.** `schedule_next(context)` reads the db, takes the first `next_events`
  entry and sets a single AlarmManager alarm with `setExactAndAllowWhileIdle`. Without
  exact-alarm permission it falls back to `setWindow`.
  - The receiver (a `static_proxy(BroadcastReceiver)`) shows whatever `due_now` returns, refreshes
    the widget on the midnight tick, then calls `schedule_next` again.
  - It also handles `BOOT_COMPLETED` and `MY_PACKAGE_REPLACED`, since alarms are lost on reboot
    and app update.
- **Notification channel** "Trackly reminders", default importance. The tap intent opens
  `MainActivity` with an extra `open=tasks:<date>`. `phone.py` passes it to the page as a start
  screen.
- **Widget:**
  - `static_proxy(AppWidgetProvider)` builds RemoteViews from `res/layout/widget_checklist.xml`:
    a header plus a ListView.
  - The list comes from a `static_proxy(RemoteViewsService)` whose factory (a `dynamic_proxy`)
    returns rows from `reminders.widget_rows`.
  - Each row: an empty-checkbox image + title + start time. Images work on every Android version
    (minSdk 24). The round "open" button is an ImageButton with the app-launch intent.
  - Taps use a pending-intent template with a fill-in `task_id`. The provider calls
    `db.toggle_task(task_id)` (only if it is still unfinished, so a double tap can't undo it),
    then `notifyAppWidgetViewDataChanged`, so the row disappears.
  - `res/xml/checklist_widget_info.xml`: `resizeMode="horizontal|vertical"`, a small minimum size,
    preview layout, `updatePeriodMillis="0"` (we refresh ourselves).
  - Light and dark colours through `values` / `values-night`.
- **The data path when the app isn't open:** receivers point `db.DB_PATH` / `PHOTO_DIR` at the same
  app-private folder `phone.py` uses (`toga paths.data`, i.e. the context's files dir), through
  the same `server` helper. That way the app and the receivers open the same `trackly.db`.
- **Wiring:**
  - `pyproject.toml` lists the new static proxies in `build_gradle_extra_content`.
  - It adds the manifest receiver/service entries and permissions (`POST_NOTIFICATIONS`,
    `RECEIVE_BOOT_COMPLETED`, `SCHEDULE_EXACT_ALARM`) through Briefcase's manifest extra-content
    / permission settings.
  - It adds `android/res` as an extra Gradle `res` folder, so no hand edits under `build/`
    survive or are needed.

### Order of work

1. **Spike (throwaway):** one Python `static_proxy` receiver plus a bare widget with one
   tickable row on the emulator, to confirm Chaquopy starts Python from a receiver with the app
   closed, and to measure tick latency. Past ~3 s → stop and report.
2. Data and logic (`db.py`, `reminders.py`) with tests.
3. App screens (task form toggle, Notifications text, permission prompt).
4. Alarms and notifications on Android.
5. Widget.
6. Emulator check of every goal above. Then rebuild the APK. A copy goes to
   `OneDrive\Desktop\Trackly.apk`.

## Calls I made (check these)

- Reminder lead time is 30 minutes (the user said "20–30 min"); saved later than that → ping at
  the start time.
- Ticked tasks leave the widget; unticking is done in the app.
- Widget checkboxes are images rather than native checkboxes (one code path for all Android
  versions).
- Pings only for tasks with a start time, at the start time exactly; tasks already done don't ping.
- The nudge reuses the existing Settings time, with the default moved to 12:00.
- Notification and widget taps open the Check List on that day.
- If the app is open in the background while you tick in the widget, it redraws the screen when you come back to it.

## Left to the builder

Widget styling details, icon images, channel/notification wording beyond the examples above, the
lateness allowance in `due_now`, and how `phone.py` passes the start screen to the page.
