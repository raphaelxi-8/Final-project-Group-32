"""Trackly 後端:用 Flask 提供介面(由 views.py 產生畫面)與資料 API。
執行方式:python app.py   然後用瀏覽器開啟 http://127.0.0.1:5050
"""
from flask import Flask, jsonify, request, send_from_directory

import db
import views

# static/ 裡的 api.js、app.js、圖示等檔案會在 /static/... 提供
app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024   # 上傳上限 16 MB
db.init_db()


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Invalid request")
    return data


# ---------- 錯誤處理:一律回傳 JSON,畫面上會用提示訊息顯示 ----------
@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(db.NotFoundError)
def not_found(e):
    return jsonify(error="That item no longer exists"), 404


@app.errorhandler(413)
def too_large(e):
    return jsonify(error="Upload is too large"), 413


# ---------- 頁面與照片 ----------
@app.get("/")
def index():
    return views.shell()


@app.post("/ui/render")
def ui_render():
    """app.js 要求畫某個畫面:回傳 HTML 與目前的主題、語言等資訊"""
    data = body()
    return jsonify(views.render(data.get("screen"), data.get("params"),
                                data.get("ui"), data.get("draft")))


@app.post("/ui/draft")
def ui_draft():
    """新增 / 編輯表單一開始的內容"""
    data = body()
    item_id = data.get("id")
    if item_id is not None and not isinstance(item_id, int):
        raise ValueError("Invalid id")
    return jsonify(views.initial_draft(data.get("kind"), item_id, data.get("ui")))


@app.get("/photos/<path:name>")
def photo(name):
    return send_from_directory(db.PHOTO_DIR, name)


# ---------- API ----------
@app.get("/api/data")
def api_data():
    """一次回傳畫面需要的所有資料(含日/週/月統計)"""
    return jsonify(db.get_all(request.args.get("day")))


@app.get("/api/summary")
def api_summary():
    return jsonify(db.summary_all(request.args.get("day")))


# 記帳(收入 / 支出)
@app.post("/api/expenses")
def create_expense():
    return jsonify(db.add_expense(body())), 201


@app.put("/api/expenses/<int:expense_id>")
def edit_expense(expense_id):
    return jsonify(db.update_expense(expense_id, body()))


@app.delete("/api/expenses/<int:expense_id>")
def remove_expense(expense_id):
    db.delete_expense(expense_id)
    return jsonify(ok=True)


# Check List
@app.post("/api/tasks")
def create_task():
    return jsonify(db.add_task(body())), 201


@app.put("/api/tasks/<int:task_id>")
def edit_task(task_id):
    return jsonify(db.update_task(task_id, body()))


@app.post("/api/tasks/<int:task_id>/toggle")
def flip_task(task_id):
    return jsonify(db.toggle_task(task_id))


@app.delete("/api/tasks/<int:task_id>")
def remove_task(task_id):
    db.delete_task(task_id)
    return jsonify(ok=True)


# Journal
@app.post("/api/journals")
def create_journal():
    return jsonify(db.add_journal(body())), 201


@app.put("/api/journals/<int:journal_id>")
def edit_journal(journal_id):
    return jsonify(db.update_journal(journal_id, body()))


@app.delete("/api/journals/<int:journal_id>")
def remove_journal(journal_id):
    db.delete_journal(journal_id)
    return jsonify(ok=True)


# 心情、設定、重設
@app.post("/api/mood")
def api_mood():
    data = body()
    return jsonify(mood=db.set_mood(data.get("date"), data.get("mood")))


@app.put("/api/settings")
def api_settings():
    return jsonify(db.set_settings(body()))


@app.post("/api/reset")
def api_reset():
    db.reset_all()
    return jsonify(ok=True)


if __name__ == "__main__":
    print("Trackly is running -> http://127.0.0.1:5050  (Ctrl+C to stop)")
    app.run(host="127.0.0.1", port=5050, debug=False)
