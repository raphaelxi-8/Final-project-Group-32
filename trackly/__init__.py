"""Trackly 手機 App 的外殼(BeeWare / Briefcase)。

手機上不需要電腦:App 自己在背景跑原本的 Flask(app.py + views/ + db.py),
只讓手機自己連得到(127.0.0.1),再用全螢幕的 WebView 顯示。
資料(trackly.db 與照片)存在 App 自己的私人資料夾裡。

The Trackly phone app shell (BeeWare / Briefcase).
No computer needed on the phone: the app runs the normal Flask server (app.py + views/ +
db.py) in the background, reachable only from the phone itself (127.0.0.1), and shows it
in a full-screen WebView (a built-in browser view). Data (trackly.db and photos) lives
in the app's own private folder.

- server.py   在背景啟動 Flask(不需要 Toga,電腦上的測試也會用到)
              starts Flask in the background (no Toga needed; the PC tests use it too)
- phone.py    Toga App:開視窗、放 WebView / the Toga app: opens a window with the WebView
- android.py  只在 Android 用:選照片、返回鍵、全螢幕
              Android only: photo picker, back key, full screen
"""
