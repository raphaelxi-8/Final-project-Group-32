# Trackly 🐼

**Small steps, big goals.** 一個結合 **待辦清單、記帳、日記** 的手機 App(期末專題)。
後端用 Python(Flask + SQLite),畫面也由 Python 產生,外觀依照我們的 Figma 設計稿「Trackly 設計圖」。

[English version below](#english)

---

## 功能

| 分頁 | 可以做什麼 |
|---|---|
| **Home** | 今天的日期、選今日心情(四個表情,或任何一個 emoji)、最新日記照片、今天的待辦、今天的花費(可切換 日 / 週 / 月 / 年) |
| **Check List** | 依日期新增 / 編輯 / 刪除任務(含開始、結束時間),勾選完成,已完成的收進「已完成」區,依類別篩選(顯示未完成數量),**自訂任務類別**,完成進度條 |
| **Expense** | 記錄支出與收入(含時間),Today / Week / Month / Year 統計、甜甜圈圖、和上一期比較、**每月預算**、**自訂支出類別**(自己選圖示和顏色)、月曆、Statistics 頁 |
| **Journal** | 寫日記(心情、標題、內容、照片、標籤),週曆、月曆、搜尋、日記詳細頁 |
| **Settings** | 個人資料(名字、頭像)、淺色 / 深色主題開關、字體大小、繁體中文 / English、提醒時間、每月預算、支出類別、資料管理、重新播放教學 |

第一次開啟時會先請使用者 **輸入自己的名字、選頭像**,接著是歡迎畫面與 **新手清單**:五件小事(選心情、新增任務、記一筆花費、寫日記、換外觀),真的做了才會打勾。
可以讓 App 一步一步帶著做(一次亮起一個地方,旁邊的小卡片用一句話說明),也可以先自己逛逛,清單會留在 Home。
今天的熊貓會跟著心情變化,可以摸摸牠;完成任務或記帳時牠會幫你加油。
裝成 **Android App** 時還有任務提醒通知和 **桌面小工具**(見[做成手機 App](#phone-app))。
儲存後畫面上方會跳出提示泡泡(例如「✓ 已新增任務」)。在電腦上開啟時,App 會顯示成一支手機的樣子。

---

## 在電腦上執行

1. 安裝 **[Python](https://www.python.org/downloads/) 3.9 以上**(我們用 3.13 測試)。
2. 下載專案:在 GitHub 頁面按 **Code → Download ZIP**,下載後 **解壓縮**(在 ZIP 上按右鍵 →「解壓縮全部」)。會用 Git 的話:
   ```
   git clone https://github.com/raphaelxi-8/Final-project-Group-32.git
   ```
3. 打開有 `app.py` 的那個資料夾,在空白處按右鍵 →「在終端機中開啟」,安裝套件(只需要做一次):
   ```
   python -m pip install -r requirements.txt
   ```
4. 啟動:
   ```
   python app.py
   ```
5. 看到 `Trackly is running` 之後,**不要關掉終端機**,在 **同一台電腦** 的瀏覽器開啟 **http://127.0.0.1:5050**。按 `F12` → 切換成手機尺寸,看起來就像手機。
6. 要停止就在終端機按 `Ctrl + C`。

**打不開的話:**

| 看到 | 怎麼辦 |
|---|---|
| 瀏覽器顯示「拒絕連線」(`ERR_CONNECTION_REFUSED`) | Trackly 沒有在這台電腦上執行:重做第 4 步,終端機要一直開著。網址是 `http`(不是 `https`),最後要有 `:5050` |
| 找不到 `python` | 把 `python` 換成 `py`(Mac 用 `python3`);還是不行就先安裝 Python,再開一個新的終端機 |
| 找不到 `requirements.txt` 或 `app.py` | 終端機開錯資料夾:重做第 3 步 |
| `No module named 'flask'` | 套件還沒裝好:重做第 3 步 |

第一次執行會自動建立 `trackly.db`(所有資料)和 `photos/`(日記照片)。

> 字體從 Google Fonts 載入,電腦需要連網才會是設計稿的字體;沒網路也能用,只是字體不同。

## 在手機上用瀏覽器開

資料存在電腦上,手機用瀏覽器連到電腦:

1. 電腦執行 `python app.py`(`app.py` 已設定 `host="0.0.0.0"`,同一個網路的手機都連得到)。Windows 若詢問網路權限,選 **私人網路**。
2. 電腦執行 `ipconfig`,找到 **IPv4 位址**,例如 `192.168.1.23`。
3. 手機連 **同一個 Wi-Fi**,瀏覽器開 `http://192.168.1.23:5050`(換成你的位址)。
4. 想要像 App 一樣:瀏覽器選單 →「加入主畫面」。

> 學校 / 公共 Wi-Fi 常常不讓裝置互連。連不上時,改用手機熱點,讓電腦連手機的熱點。

<a id="phone-app"></a>
## 做成手機 App(Android)

同一份 Python 程式用 [BeeWare Briefcase](https://briefcase.readthedocs.io/) 包成 Android App。資料只存在手機裡,不需要電腦;沒網路也能用(只是字體不同)。

**安裝:** 把 `Trackly.apk` 傳到手機、點開,允許安裝就好。更新時直接裝在舊的上面,**不要先解除安裝**,不然手機裡的資料會被刪掉。
APK 檔案很大,所以不放在 GitHub 上,請向組員拿,或自己做一個:

```
pip install briefcase==0.3.26
briefcase create android         # 第一次才需要,會下載 Android 工具
briefcase build android -u       # 改了 Python 之後也是用這行
```

做好的檔案在 `build/trackly/android/gradle/app/build/outputs/apk/debug/app-debug.apk`。

App 比瀏覽器版多了:
- **提醒通知**:有開始時間、也打開「提醒我」的任務,在開始前 30 分鐘通知(不到 30 分鐘才新增的,就在開始時通知);每天中午(時間可改)如果還有沒做完的任務,也會提醒。
- **桌面小工具**:在手機桌面看今天的任務,點一下就勾選完成。
- 手機的返回鍵和畫面上的 `‹` 一樣;畫面固定直向。

---

## 程式怎麼運作

```
 手機 / 瀏覽器                          電腦(python app.py)
 ┌──────────────────┐  「給我 Expense    ┌──────────────────────────────┐
 │ static/app.js    │ ──  畫面」 ──▶    │ app.py    收到請求            │
 │ (點擊、輸入)      │                   │   ↓                          │
 │                  │                   │ views/    用 Python 產生畫面  │
 │ static/style.css │ ◀── 畫好的 HTML ── │   ↓ 需要資料                  │
 │ (顏色、版面)      │                   │ db.py     讀寫 trackly.db     │
 └──────────────────┘                   └──────────────────────────────┘
```

| 檔案 | 白話說明 |
|---|---|
| `app.py` | **櫃台**:接收每個請求(存一筆支出、顯示某個畫面),交給對的人處理 |
| `db.py` | **檔案櫃**:所有資料的讀寫與檢查(例如「金額要大於 0」) |
| `views/` | **畫家**:每個分頁一個檔案(`home.py`、`checklist.py`、`expense.py`…),每個畫面一個 Python 函式,回傳該畫面的 HTML;共用的小工具在 `views/ui.py` |
| `categories.py` | **類別規則**:任務 / 支出 / 收入類別,不認得的類別一律算 Others |
| `moods.py` | **心情規則**:四個內建 emoji(😊 😌 😴 😢)、可以選的 emoji、檢查「剛好一個 emoji」 |
| `i18n.py` | **字典**:所有介面文字,中文 `ZH`、英文 `EN`,還有錯誤訊息的中文版 |
| `trackly/`、`android/` | **手機 App 的外殼**:把上面這些包成 Android App,加上提醒通知和桌面小工具 |
| `pyproject.toml` | 打包手機 App 的設定 |
| `static/style.css` | **外觀**:設計稿的顏色、大小、間距(最上面的 `--accent` 就是主色紫色) |
| `static/app.js` | **手機端小幫手**:記得目前在哪個畫面、把點擊送給 Python、處理選照片 |
| `static/api.js` | 呼叫後端 API 的函式清單 |
| `static/img/` | 從 Figma 匯出的圖片(熊貓、圖示、照片) |
| `tests/` | **自動測試**(七百多個),確認功能都正常 |
| `API.md` | 後端 API 的詳細說明 |

## 想改東西時

| 想改… | 去改… | 改完要… |
|---|---|---|
| 某段文字 / 翻譯 | `i18n.py` | 重開 `python app.py`,重新整理 |
| 某個畫面顯示的內容 | `views/` 裡那個分頁檔案中的畫面函式 | 重開 `python app.py`,重新整理 |
| 顏色、大小、間距 | `static/style.css` | 直接重新整理 |
| 資料規則(例如名字長度上限) | `db.py` | 重開 `python app.py` |

改完之後執行測試,確認沒有弄壞東西:
```
pip install -r requirements-dev.txt
python -m pytest
```

## 資料

- 全部存在 **`trackly.db`**(SQLite 檔案),照片在 **`photos/`**。這兩個 **不會** 上傳到 GitHub(寫在 `.gitignore`),每個人電腦上的資料各自獨立。
- 想清空:App 裡 Settings →「刪除所有資料」,或直接刪掉 `trackly.db` 和 `photos/`。
- 資料表:
  - `expenses`:title、amount、category、kind(expense / income)、date、time、note
  - `tasks`:title、date、start_time、end_time、category、note、done
  - `journals`:date、mood(happy / calm / tired / sad,或一個 emoji)、title、body、emoji、tags、photo_path
  - `kv`:每日心情與所有設定(名字、頭像、主題、語言、提醒)
- 輸入的規則:金額最少 0.01、留兩位小數;日期在 2000 到 2100 年之間,支出和日記最多到一年後。
- 舊版的 `trackly.db` 開啟時會自動升級,資料不會不見。

## Git 小抄

```
git branch                       # 看自己在哪個分支(有 * 的那個)
git switch ui-integration        # 切換分支
git status                       # 看改了哪些檔案
git add -A                       # 把改動加入這次的存檔
git commit -m "說明這次改了什麼"   # 存檔(commit)
git push -u origin ui-integration  # 上傳分支到 GitHub
```

---

<a id="english"></a>
## English

**Trackly** is a mobile-first app that combines a **to-do list, expense tracker and journal**.
Python (Flask + SQLite) runs the backend *and* draws every screen; the look follows our Figma design.

### What it does

| Tab | What you can do |
|---|---|
| **Home** | Today's date, pick a mood (four faces or any emoji), latest journal photo, today's tasks and spending (day / week / month / year) |
| **Check List** | Tasks per day with start and end times, tick them off, filter by category, your own categories, progress bar |
| **Expense** | Spending and income, day / week / month / year totals, donut chart, comparison with the period before, monthly budget, your own categories with an icon and colour, calendar, Statistics |
| **Journal** | Entries with mood, text, photo and tags; week strip, calendar and search |
| **Settings** | Name and picture, light / dark, text size, 繁體中文 / English, reminder time, budget, categories, delete all data, replay the tutorial |

New users get a **first-steps list**: five small things that tick themselves when really done, with an optional guide that lights up where to press.
The panda reacts to your mood and cheers you on. The Android app adds reminders and a home-screen widget.

### Run it on a computer

1. Install **[Python](https://www.python.org/downloads/) 3.9+** (tested on 3.13).
2. Download the project: on the GitHub page press **Code → Download ZIP**, then **unzip it** (right-click → Extract All). With Git: `git clone https://github.com/raphaelxi-8/Final-project-Group-32.git`
3. Open the folder that has `app.py` in it, right-click an empty spot → **Open in Terminal**, and install what it needs (only once): `python -m pip install -r requirements.txt`
4. Start it: `python app.py`
5. When it says `Trackly is running`, **keep the terminal open** and open **http://127.0.0.1:5050** in a browser on the **same computer** (press `F12` and switch to a phone-sized view).
6. Stop with `Ctrl + C`.

**If it doesn't open:**

| You see | What to do |
|---|---|
| "Refused to connect" (`ERR_CONNECTION_REFUSED`) | Trackly isn't running on this computer: do step 4 again and keep the terminal open. The address starts with `http` (not `https`) and ends with `:5050` |
| `python` not found | Use `py` instead of `python` (`python3` on a Mac). Still not found: install Python, then open a new terminal |
| `requirements.txt` or `app.py` not found | The terminal is in the wrong folder: do step 3 again |
| `No module named 'flask'` | The install didn't finish: do step 3 again |

`trackly.db` (data) and `photos/` (journal photos) are created on the first run.
Fonts come from Google Fonts, so the computer needs internet for the exact design look.

### Open it in a phone's browser

1. Run `python app.py` (`app.py` already uses `host="0.0.0.0"`, so phones on the same network can connect); if Windows asks, allow **Private networks**.
2. Run `ipconfig` and note the **IPv4 Address**, e.g. `192.168.1.23`.
3. On a phone on the **same Wi-Fi**, open `http://192.168.1.23:5050`.
4. Optional: browser menu → "Add to Home Screen".

School/public Wi-Fi often blocks this; use the phone's hotspot instead.

### Android app

The same Python code is packed as an Android app with [BeeWare Briefcase](https://briefcase.readthedocs.io/). Everything stays on the phone; no computer needed, and it works offline (only the fonts differ).

- **Install:** send `Trackly.apk` to the phone, open it and allow the install. To update, install over the old one; **uninstalling deletes the data**. The APK is too big for this repository: ask a group member, or build it.
- **Build:** `pip install briefcase==0.3.26`, then `briefcase create android` (first time only, downloads the Android tools) and `briefcase build android -u`. The file is `build/trackly/android/gradle/app/build/outputs/apk/debug/app-debug.apk`.
- **Extra in the app:** a reminder 30 minutes before a task starts if it has **Remind me** on (or right at the start, if you add it later than that), a midday nudge if today has unfinished tasks (the time can be changed), and a Check List widget where a tap ticks a task.

### How it fits together

The phone shows screens and sends taps (`static/app.js`). The computer receives each request (`app.py`),
builds the screen in Python (`views/`, one file per tab; text from `i18n.py`) and reads/writes data (`db.py` → `trackly.db`).
`static/style.css` and `static/img/` hold the design's colors, fonts and images.
`trackly/` and `android/` are the shell that turns all this into the Android app.

| To change… | Edit… | Then… |
|---|---|---|
| Text or translations | `i18n.py` | restart `python app.py`, refresh |
| What a screen shows | its function in `views/<tab>.py` | restart, refresh |
| Colors, sizes, spacing | `static/style.css` | just refresh |
| Data rules | `db.py` | restart |

Run the tests after a change: `pip install -r requirements-dev.txt`, then `python -m pytest`.

Amounts are at least 0.01 (2 decimals); dates run from 2000 to 2100, expenses and journal entries at most a year ahead.
Data lives in `trackly.db` and `photos/`; both are git-ignored, so everyone keeps their own data.
See **[API.md](API.md)** for every endpoint.
