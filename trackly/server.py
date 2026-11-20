"""在 App 裡的背景執行緒跑 Flask;只聽 127.0.0.1,同一個 Wi-Fi 的其他裝置連不到。"""
import os
import threading
from pathlib import Path


def start(data_dir):
    """把資料庫與照片放在 data_dir,啟動 Flask,回傳 (server, 網址)。

    port 用 0 = 讓系統挑一個沒人用的 port。"""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    # db.py 在 import 時讀這兩個環境變數(必須在 import app 之前設定)
    os.environ["TRACKLY_DB"] = str(data_dir / "trackly.db")
    os.environ["TRACKLY_PHOTOS"] = str(data_dir / "photos")

    import app as web          # 原本的 Flask app(import 時會建立資料表)
    import db
    # 保險:如果 db 之前已經被 import 過,路徑也要換成 App 的資料夾
    db.DB_PATH, db.PHOTO_DIR = os.environ["TRACKLY_DB"], os.environ["TRACKLY_PHOTOS"]
    db.init_db()

    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", 0, web.app, threaded=True)
    threading.Thread(target=server.serve_forever, name="trackly-server", daemon=True).start()
    return server, f"http://127.0.0.1:{server.port}/"
