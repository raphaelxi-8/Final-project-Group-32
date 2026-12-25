"""只在 Android 用:桌面上的 Check List 小工具(Google Keep 清單小工具的樣子,配上 App 的紫色和熊貓)。
Android only: the Check List home-screen widget (shaped like Google Keep's checklist widget,
in the app's purple with the panda).

- 上方:標題、今天的日期、熊貓、做完幾件 / 共幾件、還剩幾件、進度條。
  On top: the title, today's date, the panda, done / total, how many are left, a progress bar.
- 下方一列一張柔和的小卡片,列出今天還沒完成的任務,左邊的小圓點是類別的顏色;
  點一列 = 完成,那一列就消失。
  Below, one soft card per row lists today's unfinished tasks, with a dot in the category's colour;
  tapping a row marks it done and it disappears.
- 文字、數字和顏色都由 reminders.py 算好(電腦上可以測),這裡只負責放進 RemoteViews。
  Texts, numbers and colours all come from reminders.py (testable on a PC); this file only puts
  them into RemoteViews.
- 右下角的圓形按鈕打開 App 的 Check List。/ The round button bottom-right opens the app's Check List.
- 不用打開 App 也會更新:勾掉之後、午夜(alarms.py 的鬧鐘)、App 裡改了任務(db.on_change)。
  It updates without the app open: after a tick, at midnight (the alarm in alarms.py), and when
  tasks change in the app (db.on_change).

列表的內容由 RowsService 的 factory 提供(Android 小工具的清單只能這樣做)。
ChecklistWidget / RowsService 是 static_proxy,所以 pyproject.toml 要列 "trackly.widget",
android/AndroidManifest.xml 要登記它們。
The list's rows come from RowsService's factory (the only way Android widgets show lists).
ChecklistWidget / RowsService are static proxies, so pyproject.toml lists "trackly.widget" and
android/AndroidManifest.xml registers them.
"""
from datetime import date

from android.app import PendingIntent
from android.appwidget import AppWidgetManager, AppWidgetProvider
from android.content import ComponentName, Context, Intent
from android.net import Uri
from android.os import Build
from android.widget import RemoteViews, RemoteViewsService
from java import Override, dynamic_proxy, jvoid, static_proxy

from . import alarms, reminders, server

PKG = alarms.PKG
ACTION_TICK = PKG + ".WIDGET_TICK"
PROVIDER = "trackly.widget.ChecklistWidget"     # Chaquopy 產生的 Java 類別名 / the Java class names Chaquopy generates
SERVICE = "trackly.widget.RowsService"


def _res(context, name, kind):
    """用名字找資源編號(不用 R 類別)/ Look up a resource id by name (no R class needed)."""
    return context.getResources().getIdentifier(name, kind, PKG)


def _cls(context, name):
    return context.getClassLoader().loadClass(name)


def _today_data(context):
    """打開 App 的資料庫,回傳 (任務, 設定) / Open the app's database, return (tasks, settings)."""
    server.use_data_dir(alarms.data_dir(context))
    import db
    return db.list_tasks(), db.get_settings()


def _draw(context, manager, ids):
    """畫卡片:清單、空的時候的那句話、打開 App 的按鈕、點一列就完成
    Draw the card: the list, the line shown when it's empty, the open-app button, tap-a-row-to-finish."""
    tasks, settings = _today_data(context)
    lang = settings["language"]
    today = date.today().isoformat()
    head = reminders.widget_header(tasks, today, lang)
    list_id, empty_id = _res(context, "widget_list", "id"), _res(context, "widget_empty", "id")
    for widget_id in ids:
        views = RemoteViews(PKG, _res(context, "widget_checklist", "layout"))
        # 上方的標題、日期、數字和進度條 / the header: title, date, counts and progress bar
        for key in ("title", "date", "done", "total", "label", "left"):
            views.setTextViewText(_res(context, "widget_" + key, "id"), head[key])
        views.setProgressBar(_res(context, "widget_progress", "id"), 100, head["progress"], False)
        # 清單的內容來自 RowsService;data 不同,Android 才不會把不同小工具的清單混在一起
        # The rows come from RowsService; a distinct data URI keeps each widget's list separate
        rows = Intent(context, _cls(context, SERVICE)).putExtra("widget_id", widget_id)
        rows.setData(Uri.parse(rows.toUri(Intent.URI_INTENT_SCHEME)))
        views.setRemoteAdapter(list_id, rows)
        views.setEmptyView(list_id, empty_id)
        views.setTextViewText(empty_id, reminders.widget_empty_text(tasks, today, lang))
        # 每一列被點時,用這個樣板送廣播回來(列會補上 task_id);樣板必須是可變的
        # Tapping a row sends a broadcast from this template (the row fills in task_id); it must be mutable
        mutable = PendingIntent.FLAG_MUTABLE if Build.VERSION.SDK_INT >= 31 else 0
        tick = Intent(context, _cls(context, PROVIDER)).setAction(ACTION_TICK)
        views.setPendingIntentTemplate(list_id, PendingIntent.getBroadcast(
            context, 1, tick, PendingIntent.FLAG_UPDATE_CURRENT | mutable))
        views.setOnClickPendingIntent(_res(context, "widget_open", "id"), alarms.open_app_intent(context, today, 2))
        manager.updateAppWidget(widget_id, views)
    manager.notifyAppWidgetViewDataChanged(ids, list_id)


def refresh(context):
    """重畫所有放在桌面上的這個小工具 / Redraw every copy of this widget on the home screen."""
    manager = AppWidgetManager.getInstance(context)
    ids = manager.getAppWidgetIds(ComponentName(context, _cls(context, PROVIDER)))
    if len(ids):
        _draw(context, manager, ids)


class ChecklistWidget(static_proxy(AppWidgetProvider)):
    """小工具本身:Android 要它更新、或使用者點了一列時會叫到這裡。
    Chaquopy 的 static_proxy 不能用 super() 呼叫 Java 父類別的 onReceive,
    所以「更新」類的廣播也在這裡自己處理:直接重畫所有的小工具。
    The widget itself: called when Android wants an update or a row was tapped.
    Chaquopy's static_proxy can't call the Java parent's onReceive through super(),
    so update-type broadcasts are handled here too: just redraw every copy."""

    @Override(jvoid, [Context, Intent])
    def onReceive(self, context, intent):
        # 任何錯誤都只印出來:接收器丟出例外會讓整個 App 當掉
        # Any error is only printed: an exception in a receiver crashes the whole app
        try:
            if intent.getAction() == ACTION_TICK:
                server.use_data_dir(alarms.data_dir(context))
                import db
                # complete_task 不是切換:連點兩下也不會變回未完成
                # complete_task isn't a toggle, so a double tap can't undo it
                # id 用字串傳:Python 的 int 傳給 Java 會變成 long,getIntExtra 就讀不到
                # The id travels as text: a Python int becomes a Java long, which getIntExtra can't read
                task_id = int(intent.getStringExtra("task_id") or -1)
                try:
                    db.complete_task(task_id)
                except db.NotFoundError:      # 任務剛好被刪掉了 / the task was deleted meanwhile
                    print(f"Trackly: widget tick for missing task {task_id}")
                refresh(context)
                alarms.schedule_next(context)      # 完成的任務不再提醒 / a finished task no longer pings
            else:
                refresh(context)              # 新增、改大小、系統要求更新 / added, resized, or the system asks
        except Exception as e:      # noqa: BLE001
            print(f"Trackly: widget failed: {e!r}")


class Rows(dynamic_proxy(RemoteViewsService.RemoteViewsFactory)):
    """提供清單的每一列 / Supplies each row of the list."""

    def __init__(self, context):
        super().__init__()
        self.context = context
        self.rows = []

    def onCreate(self):
        pass

    def onDataSetChanged(self):
        """每次 notifyAppWidgetViewDataChanged 都重新讀資料庫 / Re-read the database on every data change."""
        try:
            tasks, settings = _today_data(self.context)
            self.rows = reminders.widget_rows(tasks, date.today().isoformat(),
                                              settings.get("task_categories") or [],
                                              (settings.get("category_looks") or {}).get("task_categories"))
        except Exception as e:      # noqa: BLE001
            print(f"Trackly: widget rows failed: {e!r}")
            self.rows = []

    def onDestroy(self):
        self.rows = []

    def getCount(self):
        return len(self.rows)

    def getViewAt(self, position):
        context = self.context
        views = RemoteViews(PKG, _res(context, "widget_row", "layout"))
        if position >= len(self.rows):
            return views
        row = self.rows[position]
        views.setTextViewText(_res(context, "row_title", "id"), row["title"])
        views.setTextViewText(_res(context, "row_time", "id"), row["start"])
        # 白色圓點染成類別的顏色(color 已經是 Java int 範圍內的數字)
        # Tint the white dot with the category's colour (color already fits a Java int)
        views.setInt(_res(context, "row_dot", "id"), "setColorFilter", row["color"])
        # 點這一列 → 用樣板送出,補上是哪個任務 / tapping the row sends the template with this task's id
        views.setOnClickFillInIntent(_res(context, "row_root", "id"), Intent().putExtra("task_id", str(row["id"])))
        return views

    def getLoadingView(self):
        return None

    def getViewTypeCount(self):
        return 1

    def getItemId(self, position):
        return self.rows[position]["id"] if position < len(self.rows) else position

    def hasStableIds(self):
        return True


class RowsService(static_proxy(RemoteViewsService)):
    """Android 用這個服務拿清單的 factory / Android gets the list's factory from this service."""

    @Override(RemoteViewsService.RemoteViewsFactory, [Intent])
    def onGetViewFactory(self, intent):
        return Rows(self.getApplicationContext())
