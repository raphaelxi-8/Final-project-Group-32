# Trackly(Flask + SQLite)

## 執行方式
1. 安裝 Python 3.9 以上
2. `pip install -r requirements.txt`
3. `python app.py`
4. 瀏覽器開啟 http://127.0.0.1:5050(建議按 F12 切換成手機尺寸檢視)

第一次執行會自動建立 `trackly.db`(資料)與 `photos/`(日記照片)。

## 檔案說明
- `app.py`:Flask 路由(網頁 + API),只處理請求與回應
- `db.py`:資料庫操作與輸入驗證(負責資料的人主要改這裡)
- `static/index.html`:UI 負責人的 Trackly 介面(只在最底部加了連接後端的程式)

## 資料表
- `expenses`:記帳(title、amount、category、kind=expense/income、date、note)
- `tasks`:Check List(title、date、start_time、end_time、category、note、done)
- `journals`:Journal(date、mood、title、body、emoji、photo_path)
- `kv`:每日心情、通知開關

## 相對於原本 UI 檔案的修改
1. `today()` 改用本地日期(原本用 UTC,台灣凌晨 0~8 點會變成前一天)
2. 移除範例資料,改由資料庫載入
3. Expense:表單新增 Type(Expense / Income)、新增 Income 篩選、新增日/週/月的 Income・Expense・Total 卡片
4. Journal:可上傳照片(原本只能選表情),列表與 Home 會顯示照片
5. Set:Data & Privacy 的說明改成資料存在 trackly.db,並加入「Delete all data」
