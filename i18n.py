"""Trackly 介面文字(繁體中文 / English)。
Trackly screen text (Traditional Chinese / English).

"zh" 的文字與 Figma 設計稿一致;"en" 是英文版。
底部導覽列在兩種語言都保留英文標籤(設計稿的註記)。
值可以是字串、清單、字典,或需要參數的函式(例如 notif_on("20:00"))。
The "zh" text matches the Figma design; "en" is the English version.
The bottom tab bar keeps English labels in both languages (noted in the design).
A value can be a string, list, dict, or a function that takes arguments
(e.g. notif_on("20:00")).

怎麼用 / How to use it:
- 畫面用 Translator:t = Translator("zh");t("today_mood") → "今日心情"
  Screens use a Translator: t = Translator("en"); t("today_mood") → "Today's mood"
- 找不到的 key 原樣回傳。但不要把使用者打的文字(例如類別名稱)丟進 t():剛好和 key 同名時
  會變成別的文字,甚至出錯。類別名稱請用 views/ui.py 的 c.cat(name)
  An unknown key comes back unchanged. But never pass text the user typed (e.g. a category
  name) to t(): if it happens to match a key you get some other text, or even a crash.
  For category names use c.cat(name) in views/ui.py
- ZH 是主表;EN 先複製 ZH,再覆蓋要翻成英文的部分(沒覆蓋的就沿用 ZH)
  ZH is the main table; EN starts as a copy of ZH and overrides what needs English
  (anything not overridden stays as in ZH)
- 後端的錯誤訊息是英文,translate_error() 在中文介面時把它翻成中文
  Backend error messages are English; translate_error() turns them into Chinese for the zh UI

新增文字:在 ZH 加一個 key,需要的話在 EN 也加上英文。
Adding text: add a key to ZH, and to EN as well if the English differs.
"""

# 中文(主表)/ Chinese (the main table)
ZH = {
    "weekdays": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
    "week_letters": ["S", "M", "T", "W", "T", "F", "S"],
    # ---- Home ----
    "today_mood": "今日心情",
    "to_do": "To do",
    "todays_total": "Today's Total",
    "period_total": lambda p: f"{p} Total",
    "total": "Total",
    "no_tasks_today": "今天還沒有任務",
    "no_spending_yet": "這段時間還沒有花費 🌱",
    # ---- Check List ----
    "checklist_sub": "Plan today, achieve tomorrow.",
    "tasks": "Tasks",
    "encourage_done": "今天的任務\n全部完成了！♡",
    "encourage_empty": "今天想完成\n哪些小事呢？",
    "add_task": "Add a new task",
    "all": "All", "Study": "Study", "Life": "Life", "Health": "Health", "Others": "Others",
    "Food": "Food", "Transport": "Transport", "Shopping": "Shopping",
    "Allowance": "Allowance", "Salary": "Salary",
    "empty_tasks_title": "今天留一點空白",
    "empty_tasks_text": "這天還沒有任務，從一件小事開始吧。",
    "add_first_task": "新增第一個任務",
    "no_tasks_in_cat": "這個類別還沒有任務。",
    "prev_day": "前一天", "next_day": "後一天",
    # ---- task form ----
    "new_task_title": "Add a new task",
    "edit_task_title": "Edit task",
    "task_name": "任務名稱 *",
    "task_name_ph": "例如：閱讀 20 分鐘",
    "date": "日期 *",
    "time": "時間",
    "category": "類別",
    "note": "備註",
    "save_task": "儲存任務",
    "delete_task": "刪除任務",
    "continue": "繼續",
    "delete_task_q": "刪除這個任務？",
    "delete_task_text": "刪除後將從清單移除。",
    "confirm_delete": "確認刪除",
    "cancel_keep_editing": "取消，繼續編輯",
    "cancel": "取消",
    "task_category_title": "任務類別",
    "pick_one": "選擇一項；保留其他已選內容。",
    "done": "完成",
    "back": "返回",
    # ---- Expense ----
    "today": "Today", "one_day": "Day", "week": "Week", "month": "Month", "year": "Year",
    "total_expense": "Total Expense",
    "than_prev": {"day": "than yesterday", "week": "than last week",
                  "month": "than last month", "year": "than last year"},
    # 看的不是現在(例如日曆選的別天)時用這組 / used when not looking at now (e.g. another day from the calendar)
    "than_before": {"day": "than the day before", "week": "than the week before",
                    "month": "than the month before", "year": "than the year before"},
    "income_balance": lambda i, b: f"收入 {i} · 結餘 {b}",
    "add_expense": "Add expense",
    "edit_expense": "Edit expense",
    "expense_form_note": "金額以新台幣計算",
    "expense_name": "支出名稱 *",
    "expense_name_ph": "例如：下午茶",
    "income_name": "收入名稱 *",
    "amount": "金額（NT$）*",
    "date_time": "日期與時間",
    "type": "類型",
    "type_expense": "支出", "type_income": "收入",
    "save_expense": "儲存支出",
    "delete_expense": "刪除支出",
    "delete_expense_q": "刪除這筆支出？",
    "delete_expense_text": "刪除後將從紀錄移除。",
    "expense_category_title": "支出類別",
    "no_expenses": "這段期間還沒有紀錄。",
    "sort_time": "依時間排序",
    "statistics": "Statistics",
    "stats_sub": "看見每一筆，找到生活的平衡。",
    "by_category": "分類統計",
    "ntd": "NT$",
    "calendar_btn": "日曆",
    "expense_calendar": "Expense calendar",
    "expense_cal_sub": "選擇日期查看支出。",
    "expense_on_day": lambda d, n: f"{d} 日有 {n} 筆紀錄" if n else f"{d} 日沒有紀錄",
    "expense_on_day_hint": "點選日期回到 Expense 查看當天明細。",
    "prev_month": "上個月", "next_month": "下個月",
    # ---- Journal ----
    "journal_sub": "Record today, a better tomorrow.",
    "search": "搜尋",
    "calendar": "日曆",
    "write_memory": "Write a little memory",
    "fresh_page": "A fresh little page",
    "no_journal_day": "這天還沒有日記",
    "no_journal_text": "寫下一件小事，讓今天有個溫柔的記號。",
    "start_writing": "開始寫日記",
    "back_to_calendar": "返回日曆",
    "journal_editor": "Journal editor",
    "todays_mood": "今天的心情",
    "moods": {"happy": "開心", "calm": "平靜", "tired": "疲倦", "sad": "難過"},
    "journal_title_ph": "今天的小確幸",
    "journal_body_ph": "寫下今天的想法⋯",
    "choose_photo": "選擇照片",
    "tag_ph": "新增標籤",
    "add": "新增",
    "save_journal": "儲存日記",
    "journal_detail": "Journal detail",
    "edit_journal": "編輯日記",
    "delete": "刪除",
    "delete_journal_q": "刪除這篇日記？",
    "delete_journal_text": "照片也會一起刪除。",
    "photos": "Photos",
    "photos_sub": "從手機相簿或相機選一張照片。",
    "pick_photo": "從相簿選擇照片",
    "use_photo": "使用這張照片",
    "remove_photo": "移除照片",
    "search_title": "搜尋日記",
    "search_ph": "輸入關鍵字，例如：咖啡",
    "no_results": "沒有符合的日記。",
    "calendar_title": "Calendar",
    "calendar_sub": "點選日期，找回那天的心情與回憶。",
    "journal_on_day": lambda d, n: f"{d} 日有 {n} 篇日記" if n else f"{d} 日還沒有日記",
    "journal_on_day_hint": "點選日期查看或新增日記。",
    # ---- Settings ----
    "settings": "Settings",
    "settings_sub": "Make a little space for yourself.",
    "edit_profile": "編輯個人資料與頭像 →",
    "theme": "外觀主題",
    "language": "語言 Language",
    "notifications": "通知設定",
    "about": "關於 Trackly",
    "replay_tutorial": "重新播放新手教學",
    "delete_all": "刪除所有資料",
    "delete_all_q": "刪除所有資料？",
    "delete_all_text": "所有任務、支出、日記與照片都會被刪除，無法復原。",
    "version": "Trackly 2.0 · 資料保存在這台電腦上",
    "profile": "Profile",
    "change_avatar": "更換頭像",
    "nickname": "暱稱",
    "profile_note": "暱稱與頭像會顯示在設定頁。",
    "save_changes": "儲存變更",
    "choose_avatar": "選擇頭像",
    "choose_avatar_sub": "選擇熊貓、生活照片，或上傳自己的照片。",
    "language_title": "Language",
    "language_sub": "選擇顯示語言",
    "language_note": "底部導覽保留英文標籤。",
    "theme_title": "Theme",
    "theme_sub": "選擇舒服的閱讀外觀",
    "light": "Light Mode", "dark": "Dark Mode",
    "theme_note": "主題套用至所有主要畫面。\n原始插畫與照片保留原色。",
    "notif_title": "Notifications",
    "notif_head": "留一點時間給自己",
    "notif_sub": "每天這個時間，如果還有沒做完的任務就提醒你；也控制任務提醒。",
    # ---- 提醒與桌面小工具(手機 App)/ reminders and the home-screen widget (phone app) ----
    "ping_text": lambda start, mins: f"{start} 開始（還有 {mins} 分鐘）" if mins else f"{start} 現在開始",
    "nudge_title": "下午也加油！",
    "nudge_text": lambda n: f"今天還有 {n} 件事要做 💪",
    "widget_all_done": "今天都完成了 🎉",
    "widget_no_tasks": "今天還沒有任務",
    "widget_date": lambda d: f"{d.month}月{d.day}日 週{'一二三四五六日'[d.weekday()]}",
    "widget_left": lambda n: f"還有 {n} 件",
    "remind_me": "提醒我 🔔",
    "remind_hint": "開始前 30 分鐘通知你",
    "channel_name": "Trackly 提醒",
    "notif_blocked": "通知被 Android 擋住了，請到手機的「設定 → 應用程式 → Trackly → 通知」打開。",
    "notif_on": lambda t: f"已開啟 · 每天 {t}",
    "notif_off": "已關閉",
    "turn_on": "開啟提醒",
    "turn_off": "關閉提醒",
    "about_title": "About Trackly",
    "tagline": "Small steps, big growth.",
    "about_text": "用待辦、記帳與日記，陪伴每一小步。",
    "about_more": "資料儲存在執行 Trackly 的電腦上（trackly.db）。\n照片存放在 photos/ 資料夾。",
    "preview_loading": "Preview loading state",
    # ---- common / messages ----
    "saved": "已儲存",
    "deleted": "已刪除",
    "photo_too_large": "照片太大了（最大 8 MB）",
    "leave_q": "離開編輯畫面？",
    "leave_text": "尚未儲存的內容將不會保留。",
    "leave": "離開",
    "invalid": lambda m: f"無效：{m}",
    "conn_error": "連不上 Trackly",
    "conn_hint": "請確認電腦上的 python app.py 還開著，而且手機和電腦連同一個 Wi-Fi。",
    "server_error": "Trackly 出了一點問題",
    "server_error_hint": "請再試一次。",
    "offline_toast": "連不上 Trackly，剛剛的動作可能沒有成功",
    "item_gone": "這筆資料已經不存在了",
    "retry": "重新連線",
    # ---- 第一次開啟:輸入名字 / first launch: type your name ----
    "name_title": "嗨！該怎麼稱呼你？",
    "name_sub": "取一個你喜歡的名字，Trackly 會這樣叫你。",
    "name_ph": "輸入你的名字",
    "name_avatar": "選一個頭像",
    "name_hint": "之後可以在 Settings 的個人資料修改。",
    "hello": lambda n: f"嗨，{n}！",
    # ---- Welcome / Loading / Tutorial ----
    "welcome": "Welcome to Trackly!",
    "welcome_sub": "Let's explore your daily life companion.",
    "five_steps": "只要八個小步驟，一起動手試試看！",
    "start_tutorial": "Start Tutorial · 8 steps",
    "skip": "Skip for Now",
    "welcome_note": "資料會儲存在這台電腦上，\n隨時可以在 Settings 重新播放教學。",
    "loading_text": "正在準備你的小小日常⋯",
    "tut_back": "返回", "tut_skip": "略過",
    "tut_next": "繼續 →", "tut_done": "完成 ♡",
    # 新手教學每一步:(標題, 說明) 或「會打開畫面」的步驟 (標題, 說明, 打開後的說明);
    # 每一步都說要點哪裡(順序和 views/onboarding.py 的 TUTORIAL 一樣)
    # Each tutorial step: (title, text), or for a step that opens a screen (title, text, inside text);
    # every step says what to tap (same order as TUTORIAL in views/onboarding.py)
    "tut": [
        ("心情小站", "首頁一次看到今天的任務、花費和日記。\n每天選一個心情吧！\n點一個心情試試看。"),
        ("新增任務", "Check List 幫你規劃每天要做的事。\n點發光的「＋」按鈕打開任務表單。",
         "在這裡寫任務名稱，選日期和開始 / 結束時間；\n有開始時間就能開「提醒我」，也能選類別。\n"
         "看完點左上角的 ‹ 回來，教學不會存任何東西。"),
        ("完成一小步", "這裡顯示完成幾個 / 總共幾個，熊貓也會幫你加油！\n勾選任務就是完成。\n點這張卡片繼續。"),
        ("記下一筆花費", "Expense 記下每一筆花費和收入。\n點「＋ Add expense」打開表單。",
         "在這裡選「支出」或「收入」，填金額、名稱和類別；\n類別清單裡也能新增自己的類別。\n"
         "看完點左上角的 ‹ 回來，教學不會存任何東西。"),
        ("切換期間", "想看多久的花費？\n點 Today / Week / Month / Year 其中一個試試看。"),
        ("看統計", "總額卡片顯示這段期間花了多少。\n點它打開 Statistics。",
         "這裡是每個類別花了多少的完整明細。\n看完點左上角的 ‹ 回來。"),
        ("寫下一篇日記", "Journal 為每天留下一段小紀錄。\n點發光的「＋」按鈕打開日記。",
         "在這裡選心情、寫下今天、加照片和標籤。\n看完點左上角的 ‹ 回來，教學不會存任何東西。"),
        ("舒服的設定", "這裡能改主題、字體大小、語言和通知。\n點這個開關切換深色模式；\n之後隨時可以在設定這裡換回來。"),
    ],
    "tut_done_title": "教學完成！🎉",
    "tut_done_sub": "你已經學會 Trackly 的所有基本操作了：",
    "tut_done_items": ["記錄今天的心情", "打開新增任務的表單", "看今天完成了幾個任務", "打開記帳表單",
                       "切換 Today / Week / Month / Year", "查看花費統計", "打開寫日記的表單", "一鍵切換深色模式"],
    "start_my_day": "開始我的小日子",
    "watch_again": "再看一次教學",
    # ---- 提示泡泡 / toast messages
    "task_added": "已新增任務",
    "task_updated": "已更新任務",
    "expense_added": "已新增支出 ${amount}",
    "expense_updated": "已更新支出",
    "journal_saved_toast": "已儲存日記",
    "task_done": "已完成任務",
    # ---- 熊貓:連續摸牠時泡泡裡的話(依今天的心情;"" = 還沒選心情)
    # ---- Panda: what the bubble says when it's petted again and again (by today's mood; "" = none picked)
    "panda_mid": {
        "happy": ["嘿嘿，好癢！", "今天好開心！", "再摸一下嘛！", "心情超好的！"],
        "calm": ["好舒服喔～", "慢慢來就好", "今天很平靜呢", "嗯～很放鬆"],
        "tired": ["休息一下也沒關係", "有點想睡了…", "辛苦你了", "慢慢來喔"],
        "sad": ["我在這裡陪你", "抱抱你", "沒事的，慢慢來", "你已經很努力了"],
        "": ["嗨！你好呀", "今天心情如何？", "被你發現了！", "陪你一起加油"],
    },
    "panda_max": {
        "happy": ["開心到滾一圈！", "今天超讚的！", "耶！一起衝吧！"],
        "calm": ["咯咯咯，好好笑", "這樣剛剛好～", "一起悠閒一下"],
        "tired": ["我們一起休息吧", "累了就早點睡喔", "今天這樣就很好了"],
        "sad": ["給你一個大抱抱", "明天會更好的", "難過也沒關係喔"],
        "": ["你好有趣耶！", "我們是好朋友！", "今天也要開心喔"],
    },
    # ---- 熊貓加油:存檔或完成任務後的一句話(gentle = 累了或難過時)
    # ---- Panda cheers after a save or a finished task (gentle = when tired or sad)
    "cheer_task": {
        "normal": ["加油，一步一步來！", "計畫好了，出發吧！", "你一定做得到！"],
        "gentle": ["一點一點來就好", "不急，慢慢來喔", "記下來就很棒了"],
    },
    "cheer_task_done": {
        "normal": ["完成一件，好棒！", "又前進一步了！", "做得好！繼續加油"],
        "gentle": ["完成了，辛苦了", "你做到了，真好", "一件一件來就好"],
    },
    "cheer_day_done": {
        "normal": ["今天的任務全部完成！太厲害了！", "全部完成！給你拍拍手！", "今天全勝！好好獎勵自己！"],
        "gentle": ["今天全部完成了，好好休息吧", "全部做完了，你真的很棒", "辛苦了！今天都完成了"],
    },
    "cheer_expense": {
        "normal": ["記帳好習慣！", "又記下一筆，好棒！", "錢花在哪都清楚了！"],
        "gentle": ["記下來就很好了", "慢慢記，不用急", "有記就很棒了"],
    },
    "cheer_journal": {
        "normal": ["寫下今天，真好！", "又多了一段回憶！", "謝謝你分享今天！"],
        "gentle": ["寫出來會好一點", "謝謝你寫下心情", "今天也辛苦了"],
    },
    # ---- Check List
    "encourage_n": lambda n: f"再完成 {n} 件小事，\n就離目標更近了 ♡",
    "all_done_banner": "🎉 這天的任務都完成了，好棒！",
    "done_section": lambda n: f"已完成（{n}）",
    "task_form_note": "填寫任務內容，標示 * 的欄位為必填。",
    "start_time": "開始時間",
    "end_time": "結束時間",
    # ---- Expense
    "new_label": "新紀錄",
    "nothing_prev": {"day": "昨天沒有支出", "week": "上週沒有支出",
                     "month": "上個月沒有支出", "year": "去年沒有支出"},
    "nothing_before": {"day": "前一天沒有支出", "week": "前一週沒有支出",
                       "month": "前一個月沒有支出", "year": "前一年沒有支出"},
    "more_entries": lambda n: f"顯示更多（還有 {n:,} 筆）",
    "more_journals": lambda n: f"顯示更多（還有 {n:,} 篇）",
    "budget_cta": "設定每月預算",
    "budget_cta_sub": "設定後會顯示這個月還能花多少",
    "budget_status": lambda spent, budget: f"本月已花 ${spent} / ${budget}",
    "budget_left": lambda left: f"還能花 ${left}",
    "budget_over": lambda over: f"超出預算 ${over}",
    "budget_title": "每月預算",
    "budget_sub": "設定一個月想花多少，Expense 頁會顯示這個月還剩多少。",
    "budget_ph": "例如：5000",
    "budget_save": "儲存預算",
    "budget_clear": "取消預算",
    "add_category": "新增",
    "categories_title": "支出類別",
    "categories_sub": "內建類別：Food、Transport、Shopping、Others。\n你可以再新增自己的類別（最多 8 個）。",
    "new_category": "新增自己的類別（把 Others 分細）",
    "category_ph": "例如：Coffee",
    "task_categories_title": "任務類別",
    "task_categories_sub": "內建類別：Study、Life、Health、Others。\n你可以再新增自己的類別（最多 8 個）。",
    "task_category_ph": "例如：Work",
    "no_custom": "還沒有自訂類別。",
    "remove": "移除",
    # ---- Settings
    "group_prefs": "偏好設定", "group_money": "記帳", "group_data": "資料", "group_other": "其他",
    "font_size": "字體大小",
    "font_title": "Font size",
    "font_sub": "選擇讀起來最舒服的字體大小",
    "font_small": "小", "font_standard": "標準", "font_large": "大",
    "not_set": "未設定",
    "off": "關閉",
    "n_custom": lambda n: f"{n} 個自訂" if n else "內建",
    "data_row": "資料管理",
    "data_title": "Data",
    "data_sub": "資料儲存在執行 Trackly 的電腦上（trackly.db），照片在 photos/ 資料夾。",
    "data_counts": lambda t, e, j: f"{t} 個任務 · {e} 筆收支 · {j} 篇日記",
    # ---- Home
    "change_photo": "更換",
    "upload_photo": "上傳自己的照片",
    "read_journal": "看日記 ›",
}


def _ordinal(n):
    """英文序數:1st、2nd、3rd、11th…
    English ordinals: 1st, 2nd, 3rd, 11th…
    11–20 always end in "th"; otherwise the last digit decides (1→st, 2→nd, 3→rd, rest→th)."""
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# 英文版:先複製中文表,再覆蓋需要翻譯的文字
# English version: copy the Chinese table, then override the text that needs translating
EN = dict(ZH)
EN.update({
    "today_mood": "Today's mood",
    "no_tasks_today": "No tasks yet today",
    "no_spending_yet": "No spending yet 🌱",
    "encourage_done": "Everything's done\nfor today! ♡",
    "encourage_empty": "What small things\nwill you do today?",
    "empty_tasks_title": "A little blank space",
    "empty_tasks_text": "No tasks on this day yet. Start with one small thing.",
    "add_first_task": "Add your first task",
    "no_tasks_in_cat": "No tasks in this category yet.",
    "prev_day": "Previous day", "next_day": "Next day",
    "task_name": "Task name *",
    "task_name_ph": "e.g. Read for 20 minutes",
    "date": "Date *",
    "time": "Time",
    "category": "Category",
    "note": "Note",
    "save_task": "Save task",
    "delete_task": "Delete task",
    "continue": "Continue",
    "delete_task_q": "Delete this task?",
    "delete_task_text": "It will be removed from the list.",
    "confirm_delete": "Delete",
    "cancel_keep_editing": "Cancel, keep editing",
    "cancel": "Cancel",
    "task_category_title": "Task category",
    "pick_one": "Choose one; everything else stays as it is.",
    "done": "Done",
    "back": "Back",
    "income_balance": lambda i, b: f"Income {i} · Balance {b}",
    "expense_form_note": "Amounts are in NT$",
    "expense_name": "Expense name *",
    "expense_name_ph": "e.g. Afternoon tea",
    "income_name": "Income name *",
    "amount": "Amount (NT$) *",
    "date_time": "Date & time",
    "type": "Type",
    "type_expense": "Expense", "type_income": "Income",
    "save_expense": "Save expense",
    "delete_expense": "Delete expense",
    "delete_expense_q": "Delete this entry?",
    "delete_expense_text": "It will be removed from your records.",
    "expense_category_title": "Expense category",
    "no_expenses": "No entries in this period yet.",
    "sort_time": "Sort by time",
    "stats_sub": "See every entry, find your balance.",
    "by_category": "By category",
    "calendar_btn": "Calendar",
    "expense_cal_sub": "Pick a date to see its expenses.",
    "expense_on_day": lambda d, n: (f"{n} entr{'ies' if n > 1 else 'y'} on the {_ordinal(d)}"
                                    if n else f"No entries on the {_ordinal(d)}"),
    "expense_on_day_hint": "Tap a date to see that day in Expense.",
    "prev_month": "Previous month", "next_month": "Next month",
    "search": "Search",
    "calendar": "Calendar",
    "no_journal_day": "No journal for this day",
    "no_journal_text": "Write down one small thing to mark today.",
    "start_writing": "Start writing",
    "back_to_calendar": "Back to calendar",
    "todays_mood": "Today's mood",
    "moods": {"happy": "Happy", "calm": "Calm", "tired": "Tired", "sad": "Sad"},
    "journal_title_ph": "Today's little joy",
    "journal_body_ph": "Write your thoughts…",
    "choose_photo": "Choose a photo",
    "tag_ph": "Add a tag",
    "add": "Add",
    "save_journal": "Save journal",
    "edit_journal": "Edit",
    "delete": "Delete",
    "delete_journal_q": "Delete this journal?",
    "delete_journal_text": "Its photo will be deleted too.",
    "photos_sub": "Pick a photo from your library or camera.",
    "pick_photo": "Choose from library",
    "use_photo": "Use this photo",
    "remove_photo": "Remove photo",
    "search_title": "Search journal",
    "search_ph": "Type a keyword, e.g. coffee",
    "no_results": "No matching journals.",
    "calendar_sub": "Pick a date to revisit that day.",
    "journal_on_day": lambda d, n: (f"{n} journal{'s' if n > 1 else ''} on the {_ordinal(d)}"
                                    if n else f"No journal on the {_ordinal(d)}"),
    "journal_on_day_hint": "Tap a date to read or write.",
    "edit_profile": "Edit profile & avatar →",
    "theme": "Theme",
    "notifications": "Notifications",
    "replay_tutorial": "Replay tutorial",
    "delete_all": "Delete all data",
    "delete_all_q": "Delete all data?",
    "delete_all_text": "All tasks, expenses, journals and photos will be deleted. This cannot be undone.",
    "change_avatar": "Change avatar",
    "nickname": "Nickname",
    "profile_note": "Your nickname and avatar appear in Settings.",
    "save_changes": "Save changes",
    "choose_avatar": "Choose an avatar",
    "choose_avatar_sub": "Pick the panda, a cozy photo, or upload your own.",
    "language_sub": "Choose a display language",
    "language_note": "The bottom navigation keeps its English labels.",
    "theme_sub": "Choose a comfortable look",
    "theme_note": "The theme applies to every main screen.\nIllustrations and photos keep their colors.",
    "notif_head": "Leave a little time for yourself",
    "notif_sub": "At this time each day, if tasks are left, Trackly nudges you. Also turns task reminders on or off.",
    "ping_text": lambda start, mins: f"Starts at {start} (in {mins} min)" if mins else f"Starts now ({start})",
    "nudge_title": "Halfway through the day",
    "nudge_text": lambda n: f"You still have {n} things to do today 💪",
    "widget_all_done": "All done today 🎉",
    "widget_no_tasks": "No tasks today",
    # 不用 strftime:它會跟著手機的語系走
    # Not strftime: it would follow the phone's locale
    "widget_date": lambda d: (f"{('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')[d.weekday()]}, "
                              f"{('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')[d.month - 1]} {d.day}"),
    "widget_left": lambda n: f"{n} left",
    "remind_me": "Remind me 🔔",
    "remind_hint": "Pings you 30 min before it starts",
    "channel_name": "Trackly reminders",
    "notif_blocked": "Android is blocking notifications. Turn them on in Settings → Apps → Trackly → Notifications.",
    "notif_on": lambda t: f"On · every day at {t}",
    "notif_off": "Off",
    "turn_on": "Turn on reminder",
    "turn_off": "Turn off reminder",
    "about_text": "To-dos, expenses and a journal, for every small step.",
    "about_more": "Data is stored on the computer running Trackly (trackly.db).\n"
                  "Photos are kept in the photos/ folder.",
    "saved": "Saved",
    "deleted": "Deleted",
    "photo_too_large": "Photo is too large (max 8 MB)",
    "leave_q": "Leave this screen?",
    "leave_text": "Unsaved changes will be lost.",
    "leave": "Leave",
    "invalid": lambda m: f"Invalid: {m}",
    "conn_error": "Can't reach Trackly",
    "conn_hint": "Check that python app.py is still running on the computer and that the phone is on the same Wi-Fi.",
    "server_error": "Something went wrong in Trackly",
    "server_error_hint": "Please try again.",
    "offline_toast": "Can't reach Trackly. That may not have gone through.",
    "item_gone": "That item no longer exists",
    "retry": "Try again",
    "name_title": "Hi! What should we call you?",
    "name_sub": "Pick a name you like. Trackly will greet you with it.",
    "name_ph": "Your name",
    "name_avatar": "Choose an avatar",
    "name_hint": "You can change it later in Settings → Profile.",
    "hello": lambda n: f"Hi, {n}!",
    "five_steps": "Just eight small steps. Let's try it together!",
    "welcome_note": "Your data is saved on this computer.\nReplay the tutorial anytime in Settings.",
    "loading_text": "Getting your little day ready…",
    "tut_back": "Back", "tut_skip": "Skip",
    "tut_next": "Next →", "tut_done": "Done ♡",
    "tut": [
        ("Mood corner", "Home shows today's tasks, spending and journal at a glance.\nPick a mood every day!\n"
                        "Tap a mood to try it."),
        ("Add a task", "Check List plans what you'll do each day.\nTap the glowing “＋” button to open the task form.",
         "Type the task name, pick a date and start / end time;\nwith a start time you can turn on “Remind me”, "
         "and pick a category.\nThen tap ‹ at the top left to come back. The tutorial saves nothing."),
        ("One small step", "This shows done / total, and the panda cheers you on!\nTick a task to finish it.\n"
                           "Tap this card to go on."),
        ("Log a spend", "Expense keeps every spend and income.\nTap “＋ Add expense” to open the form.",
         "Choose Expense or Income, fill in the amount, name and category;\nthe category list can add your own.\n"
         "Then tap ‹ at the top left to come back. The tutorial saves nothing."),
        ("Pick a period", "How far back do you want to look?\nTap Today, Week, Month or Year to try it."),
        ("See statistics", "The total card shows what you spent in this period.\nTap it to open Statistics.",
         "Here is the full breakdown by category.\nThen tap ‹ at the top left to come back."),
        ("Write a journal", "Journal keeps a little note about each day.\nTap the glowing “＋” button to open it.",
         "Pick a mood, write about your day, add a photo and tags.\n"
         "Then tap ‹ at the top left to come back. The tutorial saves nothing."),
        ("Comfy settings", "Theme, font size, language and notifications live here.\n"
                           "Tap this switch for dark mode;\nyou can switch it back here in Settings any time."),
    ],
    "tut_done_title": "Tutorial complete! 🎉",
    "tut_done_sub": "You've learned all the basics of Trackly:",
    "tut_done_items": ["Record today's mood", "Open the new-task form", "See how many tasks are done",
                       "Open the expense form", "Switch Today / Week / Month / Year", "Check spending statistics",
                       "Open the journal form", "Turn on dark mode"],
    "start_my_day": "Start my day",
    "watch_again": "Watch again",
    "task_added": "Task added",
    "task_updated": "Task updated",
    "expense_added": "Expense added ${amount}",
    "expense_updated": "Expense updated",
    "journal_saved_toast": "Journal saved",
    "task_done": "Task done",
    "panda_mid": {
        "happy": ["Hehe, that tickles!", "What a happy day!", "Pet me again!", "Feeling great!"],
        "calm": ["Ahh, so comfy~", "Nice and slow", "Such a calm day", "Mmm, so relaxing"],
        "tired": ["It's okay to rest a little.", "Getting sleepy...", "You've worked hard", "Take it easy"],
        "sad": ["I'm right here with you", "Sending you a hug", "It's okay, go slow", "You're doing your best"],
        "": ["Hi there!", "How's your day?", "You found me!", "Let's do our best"],
    },
    "panda_max": {
        "happy": ["So happy I'm rolling!", "Today is awesome!", "Yay! Let's go!"],
        "calm": ["Hehehe, that's funny", "Just right~", "Let's chill together"],
        "tired": ["Let's rest together", "Sleep early tonight", "Today was enough"],
        "sad": ["A big hug for you", "Tomorrow will be better", "It's okay to feel sad"],
        "": ["You're so fun!", "We're best friends!", "Have a happy day!"],
    },
    "cheer_task": {
        "normal": ["You got this, step by step!", "Planned! Let's go!", "You can do it!"],
        "gentle": ["Little by little is fine", "No rush, take it slow", "Writing it down is great"],
    },
    "cheer_task_done": {
        "normal": ["One done, nice!", "Another step forward!", "Well done! Keep going"],
        "gentle": ["Done. You did well", "You did it, that's great", "One at a time is fine"],
    },
    "cheer_day_done": {
        "normal": ["All of today's tasks done!", "Everything done! Bravo!", "Full day done! Treat yourself!"],
        "gentle": ["All done today. Go rest", "All done. You're amazing", "Well done! Today's all done"],
    },
    "cheer_expense": {
        "normal": ["Great tracking habit!", "Another one logged, nice!", "Now you know where it went!"],
        "gentle": ["Logging it is enough", "No rush, one at a time", "Nice that you logged it"],
    },
    "cheer_journal": {
        "normal": ["Lovely, today is saved!", "One more memory!", "Thanks for sharing today!"],
        "gentle": ["Writing it out helps", "Thanks for writing it down", "You did well today"],
    },
    "encourage_n": lambda n: f"{n} more small thing{'s' if n > 1 else ''}\nand you're closer ♡",
    "all_done_banner": "🎉 Every task for this day is done. Great job!",
    "done_section": lambda n: f"Done ({n})",
    "task_form_note": "Fields marked * are required.",
    "start_time": "Start",
    "end_time": "End",
    "new_label": "New",
    "nothing_prev": {"day": "nothing yesterday", "week": "nothing last week",
                     "month": "nothing last month", "year": "nothing last year"},
    "nothing_before": {"day": "nothing the day before", "week": "nothing the week before",
                       "month": "nothing the month before", "year": "nothing the year before"},
    "more_entries": lambda n: f"Show more ({n:,} left)",
    "more_journals": lambda n: f"Show more ({n:,} left)",
    "budget_cta": "Set a monthly budget",
    "budget_cta_sub": "See how much you can still spend this month",
    "budget_status": lambda spent, budget: f"Spent ${spent} of ${budget} this month",
    "budget_left": lambda left: f"${left} left",
    "budget_over": lambda over: f"${over} over budget",
    "budget_title": "Monthly budget",
    "budget_sub": "Set how much you want to spend per month. Expense shows how much is left.",
    "budget_ph": "e.g. 5000",
    "budget_save": "Save budget",
    "budget_clear": "Remove budget",
    "add_category": "Add",
    "categories_title": "Expense categories",
    "categories_sub": "Built in: Food, Transport, Shopping, Others.\nAdd up to 8 of your own.",
    "new_category": "Add your own category (split up Others)",
    "category_ph": "e.g. Coffee",
    "task_categories_title": "Task categories",
    "task_categories_sub": "Built in: Study, Life, Health, Others.\nAdd up to 8 of your own.",
    "task_category_ph": "e.g. Work",
    "no_custom": "No custom categories yet.",
    "remove": "Remove",
    "group_prefs": "Preferences", "group_money": "Money", "group_data": "Data", "group_other": "Other",
    "font_size": "Font size",
    "font_sub": "Choose the most comfortable text size",
    "font_small": "Small", "font_standard": "Standard", "font_large": "Large",
    "not_set": "Not set",
    "off": "Off",
    "n_custom": lambda n: f"{n} custom" if n else "Built in",
    "data_row": "Data",
    "data_sub": "Data is stored on the computer running Trackly (trackly.db); photos are in photos/.",
    "data_counts": lambda t, e, j: f"{t} tasks · {e} entries · {j} journals",
    "version": "Trackly 2.0 · Data is saved on this computer",
    "change_photo": "Change",
    "upload_photo": "Upload your own",
    "read_journal": "Read ›",
})

LANGS = {"zh": ZH, "en": EN}

# 後端驗證訊息(英文)的中文版;畫面上的「再檢查一下吧」會顯示這些文字
# Chinese versions of the backend's (English) error messages; shown in the
# "Let's check again" box. Add one here whenever db.py gets a new message.
ERRORS_ZH = {
    "Amount must be a number": "金額必須是數字。",
    "Amount must be greater than 0": "金額必須大於 0。",
    "End time must be after start time": "結束時間要晚於開始時間。",
    "Please choose a mood": "請選擇一個心情。",
    "Please enter a valid date": "請輸入正確的日期。",
    "New tasks can't be in the past": "新任務只能排在今天或以後。",
    "Please enter a valid time": "請輸入正確的時間。",
    "Too many tags (max 5)": "標籤太多了（最多 5 個）。",
    "Photo is too large (max 8 MB)": "照片太大了（最大 8 MB）。",
    "Upload is too large": "上傳的檔案太大了。",
    "Invalid image data": "照片檔案有問題，請換一張。",
    "The file is not a valid image": "這個檔案不是圖片。",
    "Unsupported image type (use JPG, PNG, GIF or WEBP)": "不支援這種圖片格式（請用 JPG、PNG、GIF 或 WEBP）。",
    "That item no longer exists": "這筆資料已經不存在了。",
    "Budget must be a number": "預算必須是數字。",
    "Budget can't be negative": "預算不能是負的。",
    "Budget is too large": "預算太大了。",
    "That category already exists": "已經有這個類別了。",
    "Too many categories (max 8)": "類別太多了（最多 8 個）。",
    "Unknown font size": "不支援這個字體大小。",
    "Please choose a photo": "請選一張照片。",
    "Amount is too large (max 999,999,999)": "金額太大了（最多 999,999,999）。",
}
# 欄位名稱的中文,給 "X is required" / "X is too long" 這種有欄位名的訊息用
# Chinese field names, for messages that contain a field name like "X is required"
FIELDS_ZH = {"Title": "標題", "Task name": "任務名稱", "Category": "類別", "Note": "備註",
             "Your thoughts": "日記內容", "Nickname": "暱稱", "Tag": "標籤", "Cover emoji": "封面表情"}


def translate_error(message, lang):
    """把後端的英文錯誤訊息翻成中文(英文介面就原樣顯示)
    Turn a backend English error into Chinese (the English UI shows it unchanged)."""
    message = str(message)
    if lang != "zh":
        return message
    # 1. 整句都在表裡 / 1. the whole sentence is in the table
    if message in ERRORS_ZH:
        return ERRORS_ZH[message]
    # 2. 有欄位名的訊息:換掉欄位名再組成中文句子
    # 2. a message with a field name: swap the field name and build the Chinese sentence
    for field, zh in FIELDS_ZH.items():
        if message == f"{field} is required":
            return f"{zh}不能空白。"
        prefix = f"{field} is too long (max "
        if message.startswith(prefix) and message.endswith(" characters)"):
            # 中間那段就是數字,例如 "Title is too long (max 60 characters)" → "60"
            # The middle part is the number, e.g. "Title is too long (max 60 characters)" → "60"
            return f"{zh}太長了（最多 {message[len(prefix):-len(' characters)')]} 字）。"
    # 3. 不認得就原樣顯示 / 3. unknown: show it as-is
    return message


class Translator:
    """t("key") 取得文字;沒有這個 key 時原樣回傳。只給程式裡寫好的 key 用,不要放使用者打的文字。
    t("key") gives the text; an unknown key comes back unchanged. Only for keys written in the
    code, never for text the user typed."""

    def __init__(self, lang):
        # 不認得的語言就用中文 / unknown language → Chinese
        self.lang = lang if lang in LANGS else "zh"
        self.table = LANGS[self.lang]

    # __call__ 讓物件可以像函式一樣用:t("key") / __call__ lets the object be used like a function: t("key")
    def __call__(self, key, *args):
        value = self.table.get(key, key)
        # 值是函式(lambda)的話,把參數傳進去,例如 t("hello", "Amy") → "Hi, Amy!"
        # If the value is a function (lambda), call it with the arguments,
        # e.g. t("hello", "Amy") → "Hi, Amy!"
        return value(*args) if callable(value) else value
