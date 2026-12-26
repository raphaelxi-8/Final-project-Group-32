"""只在 Android 用:任務提醒與中午提醒的鬧鐘和通知。
Android only: the alarms and notifications for task pings and the midday nudge.

做法:手機上永遠只排「下一個」鬧鐘(trackly/reminders.next_events 的第一個)。
鬧鐘響了 → AlarmReceiver 顯示該發的通知(reminders.due_now)、更新桌面小工具,
再排下一個。任務或設定一改(db.on_change),也立刻重排。
App 關著時,Android 會自己啟動 Python(PyApplication)來跑 AlarmReceiver。

How it works: the phone only ever holds the *next* alarm (the first of
trackly/reminders.next_events). When it goes off, AlarmReceiver shows what's due
(reminders.due_now), refreshes the home-screen widget and sets the next one. Any task or
settings change (db.on_change) reschedules straight away too. If the app is closed,
Android starts Python by itself (PyApplication) to run AlarmReceiver.

AlarmReceiver 是 static_proxy(繼承 Java 類別),所以 pyproject.toml 要列出 "trackly.alarms",
AndroidManifest.xml(android/ 資料夾)也要登記它。
AlarmReceiver is a static_proxy (it extends a Java class), so pyproject.toml lists
"trackly.alarms" and android/AndroidManifest.xml registers it.
"""
import json
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

from android.app import AlarmManager, Notification, NotificationChannel, NotificationManager, PendingIntent
from android.content import BroadcastReceiver, Context, Intent
from android.content.pm import PackageManager
from android.os import Build
from java import Override, jvoid, static_proxy

from . import reminders, server

PKG = "tw.edu.nthu.group32.trackly"
ACTION_ALARM = PKG + ".ALARM"
CHANNEL = "reminders"
RECEIVER = "trackly.alarms.AlarmReceiver"     # Chaquopy 產生的 Java 類別名 / the Java class Chaquopy generates
FLAGS = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE


def data_dir(context):
    """和 Toga 的 paths.data 一樣的資料夾 / The same folder as Toga's paths.data."""
    return Path(context.getFilesDir().getPath()) / "data"


def _load(context):
    """打開 App 的資料庫,回傳 (任務, 設定) / Open the app's database, return (tasks, settings)."""
    server.use_data_dir(data_dir(context))
    import db
    return db.list_tasks(), db.get_settings()


def _receiver_intent(context):
    cls = context.getClassLoader().loadClass(RECEIVER)
    return Intent(context, cls).setAction(ACTION_ALARM)


def schedule_next(context):
    """排下一個鬧鐘(同一個 PendingIntent,所以會取代舊的)
    Set the next alarm (same PendingIntent, so it replaces the old one)."""
    tasks, settings = _load(context)
    event = reminders.next_events(tasks, settings, datetime.now())[0]
    alarm = context.getSystemService(Context.ALARM_SERVICE)
    pending = PendingIntent.getBroadcast(context, 0, _receiver_intent(context), FLAGS)
    millis = int(event.when.timestamp() * 1000)
    # 準時鬧鐘要權限(Android 12+,見 AndroidManifest.xml);萬一沒有就用 10 分鐘內的時間窗
    # Exact alarms need permission on Android 12+ (see AndroidManifest.xml); just in case it's missing, use a 10-minute window
    if Build.VERSION.SDK_INT < 31 or alarm.canScheduleExactAlarms():
        alarm.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, pending)
    else:
        alarm.setWindow(AlarmManager.RTC_WAKEUP, millis, 10 * 60 * 1000, pending)
    print(f"Trackly: next alarm {event.kind} at {event.when:%Y-%m-%d %H:%M}")


# ---------- 通知 / notifications ----------
def ensure_channel(context, settings):
    """Android 8+ 的通知要放在「頻道」裡 / Android 8+ puts notifications in a "channel"."""
    if Build.VERSION.SDK_INT >= 26:
        from i18n import Translator
        name = Translator(settings.get("language", "zh"))("channel_name")
        channel = NotificationChannel(CHANNEL, name, NotificationManager.IMPORTANCE_DEFAULT)
        context.getSystemService(NotificationManager).createNotificationChannel(channel)


def open_app_intent(context, day, code):
    """點通知 → 打開 App 的那天 Check List / Tapping it opens the app on that day's Check List."""
    intent = context.getPackageManager().getLaunchIntentForPackage(PKG)
    intent.putExtra("open", f"tasks:{day}")
    # CLEAR_TASK:不然 Android 會叫回舊的工作,用原本的啟動 intent,看不到 "open"
    # CLEAR_TASK: otherwise Android brings back the old task with its original intent and "open" is lost
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
    return PendingIntent.getActivity(context, code, intent, FLAGS)


def show(context, settings, notice):
    """顯示一則通知 / Show one notification."""
    ensure_channel(context, settings)
    code = zlib.crc32(notice.key.encode()) & 0x7FFFFFFF      # 固定的編號(hash() 每次都不同)/ a stable id (hash() changes per run)
    builder = Notification.Builder(context, CHANNEL) if Build.VERSION.SDK_INT >= 26 else Notification.Builder(context)
    icon = context.getResources().getIdentifier("ic_notify", "drawable", PKG)
    builder.setSmallIcon(icon).setContentTitle(notice.title).setContentText(notice.text)
    builder.setAutoCancel(True).setContentIntent(open_app_intent(context, notice.day, code))
    context.getSystemService(NotificationManager).notify(code, builder.build())


def _shown_file(context):
    return data_dir(context) / "shown.json"


def _read_shown(context):
    """已經發過的通知 {key: 日期};只留最近兩天 / Notices already shown {key: date}; keeps the last two days."""
    try:
        shown = json.loads(_shown_file(context).read_text())
    except (OSError, ValueError):
        shown = {}
    keep_from = (date.today() - timedelta(days=2)).isoformat()
    return {k: d for k, d in shown.items() if d >= keep_from}


def fire(context):
    """鬧鐘響了:發該發的通知、更新小工具、排下一個
    The alarm went off: show what's due, refresh the widget, set the next one."""
    tasks, settings = _load(context)
    shown = _read_shown(context)
    for notice in reminders.due_now(tasks, settings, datetime.now(), set(shown)):
        show(context, settings, notice)
        shown[notice.key] = notice.day
    _shown_file(context).write_text(json.dumps(shown))
    refresh_widget(context)
    schedule_next(context)


def refresh_widget(context):
    """更新桌面小工具 / Refresh the home-screen widget."""
    try:
        from . import widget
        widget.refresh(context)
    except Exception as e:     # noqa: BLE001 — 小工具壞了也要繼續排鬧鐘 / a broken widget must not stop the alarms
        print(f"Trackly: widget refresh failed: {e!r}")


class AlarmReceiver(static_proxy(BroadcastReceiver)):
    """鬧鐘、開機、App 更新後都會叫到這裡 / Called for our alarm, after boot and after an app update."""

    @Override(jvoid, [Context, Intent])
    def onReceive(self, context, intent):
        try:
            if intent.getAction() == ACTION_ALARM:
                fire(context)
            else:
                # 開機 / App 更新後鬧鐘會不見;改時間 / 時區後「今天」也可能變了
                # Alarms are lost on boot / update; after a clock / time-zone change "today" may differ too
                refresh_widget(context)
                schedule_next(context)
        except Exception as e:         # noqa: BLE001 — 不能讓 App 當掉 / must never crash the app
            print(f"Trackly: alarm receiver failed: {e!r}")


# ---------- App 開著時 / while the app is open ----------
def _blocked(context):
    """Android 13+ 有沒有拒絕通知權限 / Has Android 13+ refused the notification permission?"""
    return (Build.VERSION.SDK_INT >= 33 and
            context.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)


def ensure_permission(app):
    """需要時跳出「允許 Trackly 傳送通知?」(只在 Android 13+,而且要在主執行緒)
    Ask "Allow Trackly to send notifications?" when needed (Android 13+ only, on the main thread)."""
    activity = app._impl.native
    # 每次開 App 最多問一次,不然被拒絕時每存一次就跳一次
    # Ask at most once per app run, otherwise a refusal would re-prompt on every save
    if getattr(app, "asked_notifications", False) or not _blocked(activity):
        return
    app.asked_notifications = True
    from .android import Later
    app.ask_later = Later(lambda: activity.requestPermissions(["android.permission.POST_NOTIFICATIONS"], 7301))
    activity.getWindow().getDecorView().post(app.ask_later)


def install(app):
    """App 開啟時呼叫:任務 / 設定一改就重排鬧鐘、更新小工具、需要時要通知權限
    Called when the app opens: whenever tasks / settings change, reschedule, refresh the
    widget, and ask for the notification permission if needed."""
    import db
    import views.settings
    context = app._impl.native.getApplicationContext()
    views.settings.notifications_blocked = lambda: _blocked(context)

    def changed(kind):
        schedule_next(context)
        refresh_widget(context)
        settings = db.get_settings()
        wants = settings["notifications"] and (kind == "settings" or any(x["remind"] for x in db.list_tasks()))
        if wants:
            ensure_permission(app)

    # 畫面重開時 install 會再跑一次:先拿掉上一次的監聽者
    # install runs again when the screen is recreated: remove the previous listener first
    db.on_change[:] = [f for f in db.on_change if getattr(f, "__name__", "") != "trackly_alarms"]
    changed.__name__ = "trackly_alarms"
    db.on_change.append(changed)
    schedule_next(context)
    if db.get_settings()["notifications"]:
        ensure_permission(app)
