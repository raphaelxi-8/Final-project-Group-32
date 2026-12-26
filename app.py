"""Trackly 後端:用 Flask 提供介面(由 views/ 產生畫面)與資料 API。
Trackly backend: Flask serves the screens (built by views/) and the data API.

執行方式:python app.py   然後用瀏覽器開啟 http://127.0.0.1:5050
How to run: python app.py   then open http://127.0.0.1:5050 in a browser.

網址一覽(每個路由只轉手給 views 或 db,真正的工作不在這裡):
URL map (each route just hands off to views or db; the real work happens there):
    GET  /                 整個 App 的外框 / the outer app page        → views.shell
    POST /ui/render        畫一個畫面(回傳 HTML)/ draw one screen     → views.render
    POST /ui/draft         表單一開始的內容 / starting form values     → views.initial_draft
    POST /ui/submit        表單存檔,回傳下一步 / save a form           → views.submit(表單模組 / form module, e.g. ExpenseForm)
    POST /ui/delete        刪除一筆紀錄 / delete one record           → views.delete
    POST /ui/toggle        勾選任務 + 熊貓加油 / tick a task + cheer  → views.toggle_task
    POST /ui/mood          存今天心情 / save the day's mood            → db.set_mood
    POST /ui/settings      改設定 / change settings                    → db.set_settings
    POST /ui/category      加 / 改 / 刪一個自訂類別 / add, change or remove one custom category → db.*_category
    POST /ui/steps         新手清單:開、收起 / the first-steps list: open, put away → db.*_first_steps
      (上面五個 toggle / mood / settings / category / steps 可以順便帶 screen,回覆就附上重畫好的畫面 "view",手機少跑一趟)
      (the five toggle / mood / settings / category / steps may also send a screen; the reply then carries the redrawn screen
       as "view", saving the phone a second round trip)
    GET  /photos/<檔名>     日記照片、頭像 / journal photos and avatar
    /api/...               資料的讀寫,一律 JSON / data read-write, always JSON → db.py(詳細欄位見 / fields in API.md)

安全:每個 POST / PUT 都要先呼叫 body(),只收 JSON,別的網站才不能偷偷送出請求(原因見 body())。
Safety: every POST / PUT calls body() first and takes only JSON, so another website can't
send requests behind the user's back (see body() for why).

錯誤處理:db.py 檢查輸入,錯了 raise ValueError → 400;找不到紀錄 NotFoundError → 404。
回應都是 {"error": "訊息"},手機端會顯示成提示。
Errors: db.py checks the input and raises ValueError → 400; a missing record raises
NotFoundError → 404. The reply is always {"error": "message"}, shown as a toast on the phone.
"""
from flask import Flask, jsonify, request, send_from_directory

import db
import views

# static/ 裡的 api.js、app.js、圖示等檔案會在 /static/... 提供
# Files in static/ (api.js, app.js, icons...) are served at /static/...
app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024   # 上傳上限 16 MB / upload limit 16 MB
# 啟動時建立資料表(已經有的話就沿用,並補上新欄位)
# Create the database tables on start-up (existing ones are kept and get any new columns)
db.init_db()


def body():
    """請求的 JSON 內容;一定要是物件 {...},不然就是 400
    The request's JSON body; it must be an object {...}, otherwise it's a 400 error.

    每個 POST / PUT 路由都要呼叫(不需要資料的也要):別的網站可以叫瀏覽器送表單或純文字過來,
    但不能送 Content-Type: application/json(瀏覽器會先問我們,而我們不會答應)。
    Every POST / PUT route must call this, even one that needs no data: another website can make
    the browser send us a form or plain text, but not Content-Type: application/json (the
    browser asks us for permission first, and we never give it)."""
    # silent=True:不是 JSON 或格式錯誤時回傳 None,而不是直接丟出錯誤
    # silent=True: return None when it isn't JSON or is malformed, instead of raising straight away
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Invalid request")
    return data


# ---------- 錯誤處理:一律回傳 JSON,畫面上會用提示訊息顯示 ----------
# ---------- Error handlers: always reply with JSON; the app shows it as a toast ----------
# @app.errorhandler(X):程式任何地方丟出 X 時,Flask 會改呼叫這個函式來回應
# @app.errorhandler(X): whenever X is raised anywhere, Flask calls this function to build the reply
@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(db.NotFoundError)
def not_found(e):
    return jsonify(error="That item no longer exists"), 404


@app.errorhandler(413)
def too_large(e):
    # 413 = 上傳超過 MAX_CONTENT_LENGTH / upload bigger than MAX_CONTENT_LENGTH
    return jsonify(error="Upload is too large"), 413


# ---------- 頁面與照片 / Pages and photos ----------
# @app.get("/x") 的意思:瀏覽器 GET /x 時執行下面的函式,回傳值就是回應內容
# @app.get("/x") means: when the browser does GET /x, run this function; its return value is the reply
@app.get("/")
def index():
    return views.shell()


@app.post("/ui/render")
def ui_render():
    """app.js 要求畫某個畫面:回傳 HTML 與目前的主題、語言等資訊
    app.js asks for a screen: reply with its HTML plus the current theme, language, etc."""
    data = body()
    return jsonify(views.render(data.get("screen"), data.get("params"),
                                data.get("ui"), data.get("draft")))


def record_id(data, required=False):
    """請求裡的紀錄 id:整數,或(不是必填時)null = 新增
    The record id in a request: an integer, or (when not required) null meaning "new record"."""
    item_id = data.get("id")
    if not (isinstance(item_id, int) or (item_id is None and not required)):
        raise ValueError("Invalid id")
    return item_id


@app.post("/ui/draft")
def ui_draft():
    """新增 / 編輯表單一開始的內容
    The starting values for an add / edit form."""
    data = body()
    return jsonify(views.initial_draft(data.get("kind"), record_id(data), data.get("ui")))


@app.post("/ui/submit")
def ui_submit():
    """表單按「儲存」:存檔並回傳接下來要做的事(回到哪個分頁、顯示哪個提示)
    "Save" on a form: store it and reply with what happens next (which tab, which toast)."""
    data = body()
    return jsonify(views.submit(data.get("kind"), record_id(data), data.get("draft"), data.get("ui")))


@app.post("/ui/delete")
def ui_delete():
    """刪除一筆紀錄(表單上的刪除鈕或列表那一列的垃圾桶)
    Delete one record (the form's delete button, or the bin icon on a list row)."""
    data = body()
    return jsonify(views.delete(data.get("kind"), record_id(data, required=True), data.get("where")))


def with_view(data, action):
    """先做事(action),請求有帶 screen 的話,再把重畫好的畫面(和 /ui/render 一樣)放進回覆的 "view"。
    這樣手機「做事 + 重畫」只要一趟網路來回。畫面名稱先檢查,錯了就什麼都不做。
    Do the action; if the request names a screen, also add that screen redrawn (same as
    /ui/render) to the reply as "view", so the phone's "do it + redraw" takes one network round
    trip instead of two. The screen name is checked first, so a bad one changes nothing."""
    screen = data.get("screen")
    if screen is not None and not (isinstance(screen, str) and screen in views.SCREENS):
        raise ValueError("Unknown screen")
    reply = action()
    if screen is not None:
        reply["view"] = views.render(screen, data.get("params"), data.get("ui"), data.get("draft"))
    return jsonify(reply)


@app.post("/ui/toggle")
def ui_toggle():
    """勾選 / 取消勾選任務;完成時回傳熊貓的加油話(那天全部完成就是大慶祝)
    Tick or untick a task; when it becomes done, reply with the panda's cheer
    (a big celebration if that finishes the whole day)."""
    data = body()
    return with_view(data, lambda: views.toggle_task(record_id(data, required=True), data.get("ui")))


@app.post("/ui/mood")
def ui_mood():
    """存某天的心情(和 /api/mood 一樣),可順便重畫畫面
    Save a day's mood (like /api/mood), optionally redrawing a screen too."""
    data = body()
    return with_view(data, lambda: {"mood": db.set_mood(data.get("date"), data.get("mood"))})


@app.post("/ui/settings")
def ui_settings():
    """改設定(和 PUT /api/settings 一樣,欄位放在 "settings" 裡),可順便重畫畫面
    Change settings (like PUT /api/settings, with the fields inside "settings"),
    optionally redrawing a screen too."""
    data = body()
    if not isinstance(data.get("settings"), dict):
        raise ValueError("Invalid request")
    return with_view(data, lambda: {"settings": db.set_settings(data["settings"])})


@app.post("/ui/category")
def ui_category():
    """加、改或刪一個自訂類別,可順便重畫畫面。key = 哪個清單
    Add, change or remove one custom category, optionally redrawing a screen too. key = which list
    {"key", "add": 名字 / name, "icon", "color"}      icon / color 可以不給 / are optional
    {"key", "change": 名字 / name, "icon", "color"}   換圖示和顏色 / a new icon and colour
    {"key", "remove": 名字 / name}"""
    data = body()
    # 一次只能做一件事 / exactly one of the three
    if sum(word in data for word in ("add", "change", "remove")) != 1:
        raise ValueError("Invalid request")
    look = data.get("icon"), data.get("color")
    if "add" in data:
        return with_view(data, lambda: {"settings": db.add_category(data.get("key"), data["add"], *look)})
    if "change" in data:
        return with_view(data, lambda: {"settings": db.change_category(data.get("key"), data["change"], *look)})
    return with_view(data, lambda: {"settings": db.remove_category(data.get("key"), data["remove"])})


# 新手清單的按鈕 → 要做的事 / the first-steps list's buttons → what they do
STEP_ACTIONS = {
    "start": db.start_first_steps,                               # 開一張新的 / open a fresh list
    "look": lambda: db.tick_step("look"),                        # 外觀這樣就好,不用改 / happy with the look as it is
    "close": db.close_first_steps,                               # 收起來 / put it away
    "remove": lambda: db.close_first_steps(remove=True),         # 收起來,為它新增的也刪掉 / put it away and delete what was added for it
}


@app.post("/ui/steps")
def ui_steps():
    """新手清單:{"do": 上面其中一個},可順便重畫畫面
    The first-steps list: {"do": one of the above}, optionally redrawing a screen too."""
    data = body()
    do = data.get("do")
    if not isinstance(do, str) or do not in STEP_ACTIONS:
        raise ValueError("Invalid request")

    def action():
        STEP_ACTIONS[do]()
        return {"first_steps": db.get_settings()["first_steps"]}
    return with_view(data, action)


@app.get("/photos/<path:name>")
def photo(name):
    # send_from_directory 只會給 PHOTO_DIR 裡的檔案,不能用 ../ 跑到別的資料夾
    # send_from_directory only serves files inside PHOTO_DIR; "../" can't escape it
    return send_from_directory(db.PHOTO_DIR, name)


# ---------- API(每個都只是呼叫 db.py)/ API (each one just calls db.py) ----------
@app.get("/api/data")
def api_data():
    """一次回傳畫面需要的所有資料(含日/週/月統計)
    Everything the screens need in one reply (including day/week/month totals)."""
    return jsonify(db.get_all(request.args.get("day")))


@app.get("/api/summary")
def api_summary():
    """只有統計數字 / Just the totals."""
    return jsonify(db.summary_all(request.args.get("day")))


# 記帳(收入 / 支出)/ Money (income / expenses)
# 201 = 「已建立」的狀態碼 / 201 is the "created" status code
@app.post("/api/expenses")
def create_expense():
    return jsonify(db.add_expense(body())), 201


# <int:expense_id>:網址的這一段必須是整數,會當作參數傳進函式
# <int:expense_id>: this part of the URL must be a whole number and is passed into the function
@app.put("/api/expenses/<int:expense_id>")
def edit_expense(expense_id):
    return jsonify(db.update_expense(expense_id, body()))


@app.delete("/api/expenses/<int:expense_id>")
def remove_expense(expense_id):
    db.delete_expense(expense_id)
    return jsonify(ok=True)


# Check List(待辦事項 / to-do items)
@app.post("/api/tasks")
def create_task():
    return jsonify(db.add_task(body())), 201


@app.put("/api/tasks/<int:task_id>")
def edit_task(task_id):
    return jsonify(db.update_task(task_id, body()))


@app.post("/api/tasks/<int:task_id>/toggle")
def flip_task(task_id):
    """打勾 / 取消打勾(內容送 {} 就好)/ Tick or untick a task (an empty {} body is enough)."""
    body()      # 只收 JSON / JSON only
    return jsonify(db.toggle_task(task_id))


@app.delete("/api/tasks/<int:task_id>")
def remove_task(task_id):
    db.delete_task(task_id)
    return jsonify(ok=True)


# Journal(日記)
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


# 心情、設定、重設 / Mood, settings, reset
@app.post("/api/mood")
def api_mood():
    data = body()
    return jsonify(mood=db.set_mood(data.get("date"), data.get("mood")))


@app.get("/api/settings")
def api_get_settings():
    """只讀設定(比 /api/data 輕很多)/ Just the settings (much lighter than /api/data)."""
    return jsonify(db.get_settings())


@app.put("/api/settings")
def api_settings():
    return jsonify(db.set_settings(body()))


@app.post("/api/reset")
def api_reset():
    """刪掉所有資料,回到剛安裝的樣子;一定要送 {"confirm": true}
    Wipe all data, back to a fresh install; needs {"confirm": true}."""
    if body().get("confirm") is not True:
        raise ValueError("Invalid request")
    db.reset_all()
    return jsonify(ok=True)


# 只有直接執行 python app.py 時才會跑這段(被 import 時不會,例如測試或手機 App)
# This only runs for "python app.py" directly (not when imported, e.g. by tests or the phone app)
if __name__ == "__main__":
    print("Trackly is running -> http://127.0.0.1:5050  (Ctrl+C to stop)")
    # host="0.0.0.0":讓同一個 Wi-Fi / 熱點上的手機也連得到
    # host="0.0.0.0": lets phones on the same Wi-Fi / hotspot connect too
    app.run(host="0.0.0.0", port=5050, debug=False)
