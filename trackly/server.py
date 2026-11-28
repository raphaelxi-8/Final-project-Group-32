"""在 App 裡的背景執行緒跑 Flask;只聽 127.0.0.1,同一個 Wi-Fi 的其他裝置連不到。
Run Flask on a background thread inside the app. It only listens on 127.0.0.1, so other
devices on the same Wi-Fi can't reach it."""
import os
import threading
from pathlib import Path


def use_data_dir(data_dir):
    """讓 db.py 用 data_dir 裡的 trackly.db 與 photos/(並建立資料表)。
    App 本身和關著時跑的提醒 / 桌面小工具都用這個,所以大家開的是同一個資料庫。
    Point db.py at trackly.db and photos/ inside data_dir (and create the tables).
    Both the app and the reminders / widget that run while it's closed use this,
    so they all open the same database."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    # db.py 在 import 時讀這兩個環境變數(必須在 import db 之前設定)
    # db.py reads these two environment variables when imported (so set them before importing it)
    os.environ["TRACKLY_DB"] = str(data_dir / "trackly.db")
    os.environ["TRACKLY_PHOTOS"] = str(data_dir / "photos")
    import db
    # 保險:如果 db 之前已經被 import 過,路徑也要換成 App 的資料夾
    # Just in case db was imported earlier: point its paths at the app's folder too
    db.DB_PATH, db.PHOTO_DIR = os.environ["TRACKLY_DB"], os.environ["TRACKLY_PHOTOS"]
    db.init_db()


def start(data_dir):
    """把資料庫與照片放在 data_dir,啟動 Flask,回傳 (server, 網址)。

    port 用 0 = 讓系統挑一個沒人用的 port。

    Put the database and photos in data_dir, start Flask, return (server, url).
    Port 0 means "let the system pick a free port"."""
    use_data_dir(data_dir)
    import app as web          # 原本的 Flask app / the normal Flask app

    from werkzeug.serving import make_server
    # threaded=True:可以同時處理好幾個請求 / can handle several requests at once
    server = make_server("127.0.0.1", 0, web.app, threaded=True)
    # daemon=True:App 關掉時這個執行緒也跟著結束 / the thread stops when the app closes
    threading.Thread(target=server.serve_forever, name="trackly-server", daemon=True).start()
    return server, f"http://127.0.0.1:{server.port}/"
