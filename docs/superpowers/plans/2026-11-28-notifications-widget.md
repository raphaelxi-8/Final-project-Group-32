# Task reminders, midday nudge and Check List widget — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Trackly APK pings opted-in tasks 30 min before they start, nudges once at midday if
tasks are left, and has a Keep-style home-screen widget that ticks off today's tasks with the app
closed.

**Architecture:** The rules live in plain Python that runs on a PC too: `db.py` (data plus a change
hook) and `trackly/reminders.py` (what's due, texts, widget rows). Thin Chaquopy glue in
`trackly/alarms.py` and `trackly/widget.py` covers AlarmManager, notifications and the widget.
Python starts in the background through Chaquopy's `PyApplication`. Android XML lives in
`android/`, and Gradle merges it in, so nothing under `build/` is hand-edited.

**Tech Stack:** Python 3.13, Flask, SQLite, BeeWare Briefcase 0.3.x / Toga 0.5 Android, Chaquopy
17.2, Android minSdk 24 / target 36.

**Spec:** `docs/superpowers/specs/2026-11-28-notifications-widget-design.md`

## Global Constraints

- The repo stays ≥ 50% Python. All logic is Python; only Android XML resources are not.
- Pings: only tasks with `remind` on and a start time, not done. Fire at start − 30 min; if saved
  later than that, fire at the start; if the start has passed, never.
- Midday nudge: at `notify_time`, default `"12:00"`, and only if today has unfinished tasks.
- `notifications == False` silences pings and the nudge.
- Widget: today's **unfinished** tasks only. A tick marks the task done and removes the row. No
  header. A round open-app button bottom-right. Empty texts: "今天都完成了 🎉" (all done) /
  "今天還沒有任務" (no tasks), with English versions in `i18n.EN`.
- The widget refreshes with no app open: after a tick, at midnight, and on any task change in the
  app.
- Texts follow the saved language (`i18n.Translator(settings["language"])`).
- Bilingual comments (繁中 line, then English) in every new .py file, matching the repo.
- Commit on `ui-integration` only; do not push.

## Review Focus

1. A task is edited (time changed, remind off, deleted, or ticked) after its alarm was set → the
   old ping must not fire. `schedule_next` always recomputes from the db (Task 2 test
   `test_rescheduling_uses_current_tasks`).
2. An alarm fires a few minutes late (Doze) → the ping still shows once and never twice (Task 2
   `test_due_now_tolerates_lateness_once`).
3. A widget double tap, or a tick on a task already done in the app → it must not flip back to
   undone (Task 1 `test_complete_task_is_idempotent`).
4. A phone that already saved `notify_time` "20:00" → moved to "12:00" once, and never again after
   the user picks a time (Task 1 `test_notify_time_moves_to_noon_once`).
5. Midnight: the widget must show the new day's tasks, and a 23:50 task's 23:20 ping must still
   work (Task 2 `test_next_events_includes_midnight_tick`).

---

### Task 0: Spike — background Python, receiver and a one-row widget (throwaway)

**Files (scratch branch `spike/widget`, never merged):** `trackly/spike.py`,
`android/AndroidManifest.xml`, `android/res/layout/spike_widget.xml`,
`android/res/xml/spike_widget_info.xml`, `pyproject.toml` (`build_gradle_extra_content`).

- [ ] **Step 1:** In `build_gradle_extra_content`, add the following. The debug/release manifests
  merge with Briefcase's main manifest.
  - `android.sourceSets.main.res.srcDirs += [file("../../../../../android/res")]`
  - `android.sourceSets.debug.manifest.srcFile file("../../../../../android/AndroidManifest.xml")`,
    plus the same for `release`
  - `staticProxy(... "trackly.spike")`

  Check the relative path from `build/trackly/android/gradle/app` first.
- [ ] **Step 2:** In `android/AndroidManifest.xml`, add:
  - `<application android:name="com.chaquo.python.android.PyApplication" tools:replace="android:name">`
  - a `<receiver>` for `tw.edu.nthu.group32.trackly.SpikeWidget` with the `APPWIDGET_UPDATE`
    filter and widget meta-data.

  Chaquopy generates static-proxy Java under the Python class's package. Check the generated name
  in `app/build/generated/` after the first build and fix the manifest.
- [ ] **Step 3:** In `trackly/spike.py`, `SpikeWidget(static_proxy(AppWidgetProvider))` draws one
  row "tick me (n)". Tapping it sends a broadcast to itself that increments a counter in a file
  under `context.getFilesDir()` and redraws.
- [ ] **Step 4:** Build and install:
  `briefcase build android` + `adb install -r`. Add the widget on the emulator:
  `adb shell cmd appwidget grantbind ...` or long-press the home screen.
- [ ] **Step 5:** Force-stop the app (`adb shell am force-stop tw.edu.nthu.group32.trackly`), tap
  the row, and time it until the number changes (screenrecord or a logcat timestamp). Record the
  cold and warm times.
- [ ] **Step 6: Decide.** Cold tick ≤ ~3 s → continue with Task 1. Otherwise stop and report to the
  user (fallback: Java). Delete the spike branch either way and keep only the notes (gradle path,
  generated class names, latency) in this plan's "Spike notes" section below.

### Task 1: db — `remind` column, idempotent complete, change hook, noon migration

**Files:** Modify `db.py` (task fields / `_task_fields` / `_task_dict` / `init_db` / `SETTINGS`);
modify `i18n.py` (`ERRORS_ZH` if a new message); Test `tests/test_api.py`,
`tests/test_reminder_data.py` (new).

**Interfaces — Produces:**
- `tasks.remind INTEGER NOT NULL DEFAULT 0`. Task dicts gain `"remind": bool`. Saved as False when
  `start` is empty.
- `db.complete_task(task_id: int) -> dict`: sets `done = 1` (no toggle), raises `NotFoundError`.
- `db.on_change: list[Callable[[str], None]]`: called with `"tasks"` or `"settings"` after every
  successful write (add/update/toggle/complete/delete task, `set_settings`, `reset_all`).
  Exceptions in a listener are caught and printed, never raised into the request.
- `SETTINGS["notify_time"]` default `"12:00"`.

- [ ] **Step 1: Write failing tests**
  - `test_remind_saved_only_with_start`: POST a task with `remind: true, start: "09:00"` →
    `remind is True`; with `start: ""` → `remind is False`; omitted → `False`.
  - `test_complete_task_is_idempotent`: `complete_task` twice → `done is True` both times.
  - `test_on_change_called_for_task_and_settings_writes`: append a recorder; add/toggle/delete a
    task and PUT settings → the recorder saw `["tasks", "tasks", "tasks", "settings"]`.
  - `test_listener_error_does_not_break_save`: a listener that raises → POST still returns 201.
  - `test_notify_time_moves_to_noon_once`: store settings with `notify_time "20:00"` the old way,
    run `init_db()` → `"12:00"`. Then set `"20:00"` via `set_settings` and run `init_db()` again →
    stays `"20:00"` (kv flag `notify_noon_migrated`).
  - `test_old_database_gets_remind_column`: create a tasks table without `remind`, run `init_db()`
    → listing works and `remind is False`.
- [ ] **Step 2:** `python -m pytest tests/test_reminder_data.py tests/test_api.py -q` → the new
  tests FAIL.
- [ ] **Step 3:** Implement the interfaces above in `db.py`. Migrate through `_add_column`. The
  noon migration lives in `init_db` and is guarded by the kv flag.
- [ ] **Step 4:** `python -m pytest -q` → all pass.
- [ ] **Step 5:** Commit `Tasks can ask for a reminder; db change hook; reminder time moves to 12:00`.

### Task 2: `trackly/reminders.py` — what's due, texts, widget rows (pure Python)

**Files:** Create `trackly/reminders.py`, `tests/test_reminders.py`; modify `i18n.py` (new keys).

**Interfaces:**
- Consumes: task dicts (`id, title, date, start, done, remind`), settings dicts (Task 1).
- Produces:
  - `LEAD = timedelta(minutes=30)`, `LATE_OK = timedelta(minutes=15)`.
  - `Event = NamedTuple("Event", [("when", datetime), ("kind", str), ("task_id", int | None)])`.
    `kind` is one of `"task"`, `"nudge"`, `"midnight"`.
  - `ping_time(task: dict, saved_at: datetime) -> datetime | None`.
  - `next_events(tasks, settings, now: datetime) -> list[Event]`: sorted, strictly after `now`.
    Always includes the next midnight. Includes nudges for today (if still ahead) and tomorrow
    only if `settings["notifications"]`. Includes task events only if notifications are on.
  - `due_now(tasks, settings, now, fired_at: datetime, shown: set[str]) -> list[Notice]`:
    events with `now - LATE_OK <= when <= now`. A nudge is included only if today has an
    unfinished task. Skips keys already in `shown`.
  - `Notice = NamedTuple("Notice", [("key", str), ("title", str), ("text", str), ("day", str)])`.
    Key: `"task:<id>:<date>T<start>"` or `"nudge:<date>"`.
  - `widget_rows(tasks, day: str) -> list[dict]`: today's not-done tasks as
    `{"id", "title", "start"}`, sorted by start, empty start last.
  - `widget_empty_text(tasks, day, lang) -> str`.

  **Ping time** = `start − LEAD`, or `start` if `start − LEAD` is earlier than when the alarm is
  computed and `start` is still ahead. That is decided by `next_events` against `now`; there is no
  stored `saved_at`. So `ping_time(task, now)` returns `start - LEAD` if that is after `now`, else
  `start` if `start` is after `now`, else `None`.
- New i18n keys (ZH, then EN overrides):
  - `ping_title` = lambda title: title
  - `ping_text` = lambda start, mins: zh `f"{start} 開始（還有 {mins} 分鐘）"` / en
    `f"Starts at {start} (in {mins} min)"`
  - `nudge_title`: zh `"下午也加油！"` / en `"Halfway through the day"`
  - `nudge_text` = lambda n: zh `f"今天還有 {n} 件事要做 💪"` / en
    `f"You still have {n} things to do today 💪"`
  - `widget_all_done`: zh `"今天都完成了 🎉"` / en `"All done today 🎉"`
  - `widget_no_tasks`: zh `"今天還沒有任務"` / en `"No tasks today"`
  - `remind_me`: zh `"提醒我 🔔"` / en `"Remind me 🔔"`
  - `remind_hint`: zh `"開始前 30 分鐘通知你"` / en `"Pings you 30 min before it starts"`
  - `channel_name`: zh `"Trackly 提醒"` / en `"Trackly reminders"`
  - `notif_sub` updated: zh `"每天這個時間，如果還有沒做完的任務就提醒你；也控制任務提醒。"` / en
    `"At this time each day, if tasks are left, Trackly nudges you. Also turns task reminders on or off."`

- [ ] **Step 1: Write failing tests** (fixed `now = datetime(2026, 11, 28, 8, 0)`):
  - `test_ping_30_min_before`: a task at 09:00 with remind on → an event at 08:30, kind `"task"`.
  - `test_ping_at_start_when_saved_late`: now 08:45, task at 09:00 → an event at 09:00.
  - `test_no_ping_after_start_or_without_remind_or_done`: three tasks → no task events.
  - `test_notifications_off_silences_everything`: → only the `"midnight"` event.
  - `test_next_events_includes_midnight_tick`: the last event is `2026-11-29 00:00` midnight; a
    23:50 task gets 23:20.
  - `test_nudge_only_with_unfinished_tasks`: `due_now` at 12:00 → 1 notice with text
    `"今天還有 2 件事要做 💪"`; all done → `[]`.
  - `test_due_now_tolerates_lateness_once`: an alarm for 08:30 handled at 08:40 → 1 notice. The
    same again with its key in `shown` → `[]`. Handled at 08:50 → `[]`.
  - `test_rescheduling_uses_current_tasks`: a task's start moves 09:00 → 10:00 → the next event is
    09:30, not 08:30.
  - `test_widget_rows_unfinished_sorted`: tasks at 18:00, none, 09:00 (done), 07:00 → ids in order
    07:00, 18:00, none.
  - `test_widget_empty_texts`: no tasks → `"今天還沒有任務"`; all done → `"今天都完成了 🎉"`; en
    versions.
- [ ] **Step 2:** `python -m pytest tests/test_reminders.py -q` → FAIL (module missing).
- [ ] **Step 3:** Implement per the Interfaces. It must import with no Android (no `android` /
  `java` imports).
- [ ] **Step 4:** `python -m pytest -q` → all pass.
- [ ] **Step 5:** Commit `Reminder and widget rules in trackly/reminders.py`.

### Task 3: App screens — Remind-me switch, Notifications text, open-on-Check-List, refresh on return

**Files:** Modify `views/checklist.py` (task form, `TaskForm.fields`/`draft`), `views/settings.py`
(`notif`), `static/app.js`, `static/style.css`, `tests/test_views.py`, `tests/test_forms.py`.

**Interfaces:**
- Consumes: `remind` (Task 1), i18n keys `remind_me`, `remind_hint`, `notif_sub` (Task 2).
- Produces:
  - Task form: `<button class="switch-row" data-act="tRemind" aria-pressed="…">`, only when
    `draft.start` is non-empty. The `ACTIONS.tRemind` toggle sets `draft.remind` and `dirty`.
  - The page reads `?open=tasks:YYYY-MM-DD` on start → `ui.cl.date = that; setRoot("tasks")`.
  - On `visibilitychange` → visible, if not in a form, call `render()`.

- [ ] **Step 1: Failing tests**
  - `test_task_form_remind_switch_needs_start`: draft with `start ""` → no `tRemind`; with
    `start "09:00"` → `tRemind` and `"提醒我 🔔"`.
  - `test_task_form_saves_remind`: `/ui/submit` kind task with `remind: true, start: "09:00"` →
    the stored task has `remind is True`.
  - `test_notif_screen_mentions_nudge`: the notif html contains the new `notif_sub`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Style `.switch-row` like `.option` with the existing `.switch` look
  from Settings.
- [ ] **Step 4:** `python -m pytest -q` → pass. Then a Playwright check on :5051: open a new task,
  set start, the switch shows, toggle it, save, reopen → still on.
- [ ] **Step 5:** Commit `Task form: Remind me switch; open on Check List from a notification`.

### Task 4: Android — alarms, notifications, permission, background Python

**Files:** Create `trackly/alarms.py`, `android/AndroidManifest.xml`,
`android/res/drawable/ic_notify.xml`; modify `trackly/phone.py`, `trackly/server.py` (an
`open_db(data_dir)` helper shared with receivers), `pyproject.toml`.

**Interfaces:**
- Consumes: `reminders.next_events`, `reminders.due_now`, `db.on_change`, `db.list_tasks`,
  `db.get_settings`.
- Produces:
  - `server.use_data_dir(data_dir: Path) -> None`: points `db` at `trackly.db` / `photos` (used by
    `start()` and the receivers).
  - `alarms.schedule_next(context) -> None`
  - `alarms.AlarmReceiver(static_proxy(BroadcastReceiver))`: actions `…ALARM`, `BOOT_COMPLETED`,
    `MY_PACKAGE_REPLACED`.
  - `alarms.ensure_permission(activity) -> None`
  - `alarms.install(app) -> None`: registers on `db.on_change`. On `"tasks"`/`"settings"` it calls
    `schedule_next`, calls `widget.refresh(context)` (Task 5, guarded by `try` until it exists),
    and calls `ensure_permission` when notifications are on and any task has `remind`.
  - Intent extra `"open"` = `"tasks:<date>"`. `phone.py` appends `?open=…` to the start URL.
  - Shown keys are stored in `<filesDir>/shown.json` (pruned to the last 2 days) for `due_now`.
- Manifest (merged): `PyApplication`, the receiver (exported for BOOT only), permissions
  `POST_NOTIFICATIONS`, `RECEIVE_BOOT_COMPLETED`, `SCHEDULE_EXACT_ALARM`.
- Exact alarm when `AlarmManager.canScheduleExactAlarms()` (or API < 31), else
  `setWindow(when, 10 min)`.

- [ ] **Step 1:** Implement. Python-side unit coverage is Task 2. This task is verified on the
  emulator.
- [ ] **Step 2: Emulator check A.** Create a task 31 min ahead with Remind me on, then
  `adb shell dumpsys alarm | grep trackly` → one alarm about 1 min ahead. Wait → the notification
  shows (`adb shell dumpsys notification | grep -A3 trackly` + screenshot). Tap → the app opens on
  Check List for that day.
- [ ] **Step 3: Emulator check B.** Settings time set to now + 1 min with one unfinished task →
  the nudge shows. Tick everything, repeat → no nudge.
- [ ] **Step 4: Emulator check C.** Force-stop the app, then `adb reboot` → `dumpsys alarm` still
  lists the next Trackly alarm.
- [ ] **Step 5:** Notifications off → `dumpsys alarm` shows only the midnight alarm.
- [ ] **Step 6:** `python -m pytest -q` still passes on the PC (no Android imports leak into
  tested modules). Commit `Android: task reminders and midday nudge`.

### Task 5: Android — Keep-style Check List widget

**Files:** Create `trackly/widget.py`, `android/res/layout/widget_checklist.xml`,
`android/res/layout/widget_row.xml`, `android/res/xml/checklist_widget_info.xml`,
`android/res/drawable/widget_bg.xml`, `android/res/drawable/ic_box.xml`,
`android/res/drawable/ic_open.xml`, `android/res/values/widget_colors.xml`,
`android/res/values-night/widget_colors.xml`; modify `android/AndroidManifest.xml`,
`pyproject.toml`.

**Interfaces:**
- Consumes: `reminders.widget_rows`, `reminders.widget_empty_text`, `db.complete_task`,
  `server.use_data_dir`.
- Produces:
  - `widget.refresh(context) -> None`: updates all widget ids and calls
    `notifyAppWidgetViewDataChanged`.
  - `widget.ChecklistWidget(static_proxy(AppWidgetProvider))`: `onUpdate`; `onReceive` handles
    `…WIDGET_TICK` with extra `task_id` → `complete_task` → `refresh`.
  - `widget.RowsService(static_proxy(RemoteViewsService))` + a factory `dynamic_proxy` serving
    `widget_rows` for today. The factory re-reads the db in `onDataSetChanged`.
- Look:
  - Card: rounded 24dp, `#E8E4FA` light / `#2A2540` dark.
  - Rows: 48dp high, a 22dp empty box outline in `#39305F` / `#ECE8FF`, title 15sp, start time
    13sp muted.
  - Round 40dp button in accent `#5B53C3` with a white open icon, bottom-right, 12dp margin.
  - `checklist_widget_info`: `minWidth 110dp`, `minHeight 110dp`, `minResizeWidth 110dp`,
    `minResizeHeight 60dp`, `resizeMode horizontal|vertical`, `targetCellWidth 3`,
    `targetCellHeight 2`, `widgetCategory home_screen`, `updatePeriodMillis 0`.
  - The midnight alarm (Task 4) calls `widget.refresh`.

- [ ] **Step 1:** Implement.
- [ ] **Step 2: Emulator check D.** Add the widget and resize it small and large → screenshots
  match the sketch. Tick a row with the app force-stopped → the row disappears and the app shows
  the task done.
- [ ] **Step 3: Emulator check E.** Add a task in the app → the widget shows it without
  reopening. Tick the last one → "今天都完成了 🎉". Change the emulator date to tomorrow
  (`adb shell date`), then send the midnight broadcast → tomorrow's tasks.
- [ ] **Step 4:** Dark mode (`adb shell cmd uimode night yes`) → dark card readable. Screenshot.
- [ ] **Step 5:** Commit `Android: Check List home-screen widget`.

### Task 6: Ship

- [ ] **Step 1:** `python -m pytest -q` → all pass. Check the language bar locally:
  `git ls-files '*.py' | xargs wc -c` vs `*.js *.css *.html` bytes → Python ≥ 50%.
- [ ] **Step 2:** `briefcase build android` → copy the APK to `OneDrive\Desktop\Trackly.apk`.
  Install it on the emulator fresh (`adb uninstall` then install) and repeat checks A and D once.
- [ ] **Step 3:** Update `CLAUDE.md`: one paragraph on `android/`, `trackly/reminders.py`,
  `alarms.py`, `widget.py`, `db.on_change`, and the need to delete `build/trackly/android` and
  run `briefcase create` again after manifest/res changes if `update` doesn't pick them up.
- [ ] **Step 4:** Commit. Tell the user it's ready to push and how to add the widget.

## Spike notes

Task 0 ran on 2026-11-28 (emulator `trackly-test`, Android 35, swiftshader).
- **Gradle wiring works.** Lines added to `build_gradle_extra_content`, with paths relative to
  `build/trackly/android/gradle/app`:
  - `android.sourceSets.main.res.srcDirs += [file("../../../../../android/res")]`
  - `android.sourceSets.debug.manifest.srcFile file("../../../../../android/AndroidManifest.xml")`,
    plus the same for `release`
  - static proxy modules appended to the existing `staticProxy(...)` call.

  Manifest/gradle changes need `rm -rf build/trackly/android` + `briefcase create android`. Later
  `res`/manifest edits under `android/` only need `briefcase build android`.
- **The merged manifest** gets `android:name="com.chaquo.python.android.PyApplication"` (with
  `tools:replace`). MainActivity's `Python.isStarted()` check means the app still launches fine.
- **Generated Java class name = the Python module path + the class name.** For example,
  `trackly.spike.SpikeWidget` goes in the manifest as `android:name="trackly.spike.SpikeWidget"`
  (no package prefix).
- **Latency.** Cold (process dead, not force-stopped): about 2.7 s wall including about 0.7 s of
  adb overhead, with 0.076 s of Python work. Warm: 0.8 s wall, 0.005 s of work. → Python path
  kept.
- **Gotchas:**
  - After `am force-stop` the package is `stopped=true` and gets NO broadcasts until it is
    launched again (normal Android). To test "closed app", use launch → HOME → `am kill`.
  - `adb shell am broadcast` to a non-exported receiver is silently dropped ("not exported from
    uid"). Real widget/alarm PendingIntents come from our own uid, so receivers stay
    `exported="false"`, except the BOOT receiver. For adb tests, broadcast via a
    PendingIntent-free path: use `am broadcast` only on exported receivers, or check through the
    real widget/alarm.
  - Python `print` shows in logcat under the tag `python.stdout`.
  - Load resources with `context.getResources().getIdentifier(name, type, pkg)`, so the R class
    isn't needed.
