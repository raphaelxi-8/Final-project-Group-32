/* Trackly 手機端的小幫手。畫面本身由 Python 畫(views/,透過 POST /ui/render)。
 * 這個檔案只負責:記住你在哪個畫面、把點擊與表單內容送給後端、顯示「已儲存」小提示、跑新手教學。
 *
 * Trackly on the phone: a thin helper. The screens themselves are drawn in Python
 * (views/, via POST /ui/render). This file only remembers where you are, sends taps
 * and form input to the backend, shows the little "saved" bubble, and runs the tutorial.
 *
 * 整個檔案包在 (function () { ... })() 裡,變數才不會跑到全域。
 * The whole file is wrapped in (function () { ... })() so its variables stay private.
 */
(function () {
  "use strict";
  // API = api.js 裡的函式(讀寫資料)/ the data functions from api.js
  // $("#id") = 找畫面上的一個元素 / find one element on the page
  const API = window.TracklyAPI;
  const $ = (s, r = document) => r.querySelector(s);
  const view = $("#view");
  const scroller = $("#scroller");
  // 照片上限 8 MB(和 db.py 一樣)/ photo limit 8 MB (same as db.py)
  const MAX_PHOTO = 8 * 1024 * 1024;

  const today = API.today();
  // state = App 目前的狀態(在哪個畫面、篩選、正在填的表單)
  // state = where the app is right now (which screen, filters, the form being filled in)
  //   stack:  畫面堆疊,最上面那個就是目前畫面;「返回」= 拿掉最上面 / screen stack; the top is the
  //           current screen and "back" removes it
  //   ui:     每個分頁的篩選狀態,每次都送給 Python / each tab's filters, sent to Python every time
  //   draft:  正在填的表單內容 / the form being filled in
  //   file:   剛選的照片(還沒上傳)/ a just-picked photo (not uploaded yet)
  //   dirty:  表單有沒有改過(離開時要不要問)/ was the form changed (ask before leaving?)
  //   tut:    教學在第幾步,null = 沒在教學 / tutorial step, null = no tutorial
  const state = {
    stack: [{ name: "home", params: {} }],
    ui: {
      day: today, homePeriod: "day", search: "",
      cl: { date: today, cat: "all", showDone: true },
      ex: { period: "day", refDay: today, cat: "all", asc: false },
      jr: { day: today },
      cal: { month: today.slice(0, 7), sel: today },
    },
    draft: null, file: null, dirty: false, isForm: false,
    tut: null, strings: {}, lastScreen: null,
  };
  const ui = state.ui;
  // 目前的畫面 = 堆疊最上面 / the current screen = top of the stack
  const top = () => state.stack[state.stack.length - 1];

  // ---------- 和 Python 溝通 / talking to Python ----------
  // 送 JSON 給 Python,回傳 Python 的 JSON;失敗就丟出 ApiError
  // Send JSON to Python and return its JSON reply; throw an ApiError on failure
  async function post(url, data) {
    let res;
    try {
      res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    } catch (e) {
      throw new API.ApiError("offline", 0);
    }
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw new API.ApiError(json.error || `Error ${res.status}`, res.status);
    return json;
  }
  // 請 Python 畫某個畫面(回傳 HTML 與設定)/ ask Python to draw a screen (returns HTML + settings)
  const renderOn = (screen, params) => post("/ui/render", { screen, params, ui, draft: state.draft });

  // 重畫目前的畫面:請 Python 畫好,放進 #view,再更新主題、底部分頁等
  // Redraw the current screen: get the HTML from Python, put it in #view, then update
  // the theme, highlighted bottom tab, etc. Almost every button ends by calling this.
  async function render() {
    const { name, params } = top();
    let r;
    try {
      r = await renderOn(name, params);
    } catch (e) {
      return showOffline();
    }
    const root = document.documentElement;
    root.dataset.theme = r.theme;
    root.dataset.font = r.font;
    root.lang = r.lang === "en" ? "en" : "zh-Hant";
    state.strings = r.strings;
    state.isForm = r.form;
    view.innerHTML = r.html;
    // 換到不同畫面才捲回最上面;同一個畫面重畫時保留捲動位置
    // Scroll to the top only on a different screen; a redraw of the same one keeps its scroll
    const key = name + JSON.stringify(params || {});
    if (key !== state.lastScreen) { scroller.scrollTop = 0; state.lastScreen = key; }
    document.querySelectorAll("#tabs [data-tab]").forEach((b) =>
      b.dataset.tab === (r.tab || "home") ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
    if (name === "search") bindSearch();
    await showTutorial();
    return r;
  }
  // 連不到 Python 時顯示的畫面 / shown when Python can't be reached
  function showOffline() {
    view.innerHTML = `<div class="screen state"><img class="panda" src="/static/img/panda-small.png" alt="">
      <h2>${state.strings.conn_error || "Can't reach Trackly"}</h2><p>python app.py</p>
      <button class="btn primary center" data-act="retry">↻</button></div>`;
  }

  // 頂端的小提示("✓ 已新增任務")/ the little bubble at the top ("✓ Task added")
  let toastTimer;
  function toast(key, vars = {}) {
    const el = $("#toast");
    let text = state.strings[key] || key;
    Object.entries(vars).forEach(([k, v]) => (text = text.replace(`{${k}}`, v)));
    el.innerHTML = `<span class="tick">✓</span>${text.replace(/[<>&]/g, "")}`;
    el.hidden = false;
    // 讀 offsetWidth 讓瀏覽器「重來一次」,動畫才會重新播放
    // Reading offsetWidth forces the browser to restart the animation
    el.classList.remove("show"); void el.offsetWidth; el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.classList.remove("show"); setTimeout(() => (el.hidden = true), 250); }, 2200);
  }

  // 存檔;Python 說不行就在表單上顯示一行「無效:…」小字(不開新頁)
  // Save; if Python says no, show a small "Invalid: …" line on the form (no new page)
  async function save(fn) {
    try {
      return await fn();
    } catch (e) {
      if (e.status === 0) showOffline(); else await showInvalid(e.message);
      throw e;
    }
  }
  // 小字放在儲存按鈕上面;沒有儲存按鈕就放在「新增」輸入框下面,都沒有就用頂端小提示
  // The line goes above the save button; without one, under the "add" input box; otherwise a toast
  async function showInvalid(message) {
    const html = (await renderOn("error", { message })).html;
    view.querySelectorAll(".form-error").forEach((el) => el.remove());
    const actions = $(".form-actions", view), addRow = $(".tag-custom", view);
    if (actions) actions.insertAdjacentHTML("beforebegin", html);
    else if (addRow) addRow.insertAdjacentHTML("afterend", html);
    else return toast(html.replace(/<[^>]*>/g, ""));
    $(".form-error", view).scrollIntoView({ block: "center", behavior: "smooth" });
  }

  // ---------- 換畫面 / navigation ----------
  // go:開一個新畫面(疊在上面)/ open a new screen on top of the stack
  // setRoot:換分頁,清空堆疊 / switch tab and clear the stack
  // clearForm:忘掉正在填的表單 / forget the form being filled in
  function go(name, params = {}) { state.stack.push({ name, params }); return render(); }
  function setRoot(name) { state.stack = [{ name, params: {} }]; clearForm(); }
  function clearForm() { forgetPreview(); state.draft = null; state.file = null; state.dirty = false; }
  // 表單改過還沒存就要離開 → 先問「離開編輯畫面?」(教學中不問)
  // Leaving a changed, unsaved form → ask "Leave this screen?" first (not during the tutorial)
  function guard(proceed, force) {
    if (!force && state.isForm && state.dirty && state.tut === null) {
      return modal("leave", () => { state.dirty = false; proceed(); });
    }
    proceed();
  }
  // 點底部分頁 / tap a bottom tab
  function tabTo(tab, force = false) { guard(() => { setRoot(tab); render(); }, force); }
  // 返回上一個畫面 / go back one screen
  function back(force = false) {
    guard(() => {
      const wasForm = state.isForm;
      if (state.stack.length > 1) state.stack.pop(); else state.stack = [{ name: "home", params: {} }];
      if (wasForm) clearForm();
      render();
    }, force);
  }
  // 確認視窗:按「確認」才執行 onOk;按取消或背景就關掉
  // Confirm pop-up: onOk runs only on "confirm"; cancel or tapping outside closes it
  async function modal(kind, onOk) {
    const root = $("#modal-root");
    root.innerHTML = (await renderOn("modal", { kind })).html;
    root.onclick = (e) => {
      const b = e.target.closest("[data-m]");
      if (!b && !e.target.classList.contains("modal-wrap")) return;
      root.innerHTML = "";
      if (b && b.dataset.m === "ok") onOk();
    };
  }
  // 開表單:先向 Python 要表單一開始的內容(新增 = 預設值,編輯 = 那筆紀錄)
  // Open a form: ask Python for the starting values (new = defaults, edit = that record)
  async function openForm(kind, screen, id) {
    const now = new Date();
    const extra = { now: `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`, from: top().name };
    state.draft = await post("/ui/draft", { kind, id: id ? +id : null, ui: { ...ui, ...extra } });
    state.file = null; state.dirty = false;
    return go(screen, id ? { id: +id } : {});
  }
  // 存檔 / 刪除:Python(views/ 裡的表單模組)做事,回傳 {root, ui, toast}
  // = 回到哪個分頁(null = 留在原地)、ui 要改什麼、顯示哪個提示。
  // Saving / deleting a record: Python (the form module in views/) does the work and replies
  // {root, ui, toast} = which tab to go back to (null = stay), ui changes, which bubble to show.
  async function follow(r) {
    if (r.root) setRoot(r.root);
    Object.entries(r.ui).forEach(([k, v]) => Object.assign(ui[k], v));
    await render();
    toast(...r.toast);
  }
  // extra:只有瀏覽器才拿得到、要加進草稿的東西(新選的照片,轉成 photo_data)
  // extra: things only the browser can add to the draft (a newly picked photo, read as photo_data)
  const submit = async (kind, extra = {}) =>
    follow(await save(() => post("/ui/submit", { kind, id: top().params.id ?? null, draft: { ...state.draft, ...extra }, ui })));
  // 刪除前先問;where = "page"(從那筆的頁面刪)或 "row"(從列表刪)
  // Ask before deleting; where = "page" (from the record's page) or "row" (from a list)
  const DELETE_MODAL = { expense: "deleteExpense", task: "deleteTask", journal: "deleteJournal" };
  const remove = (kind, id, where) => modal(DELETE_MODAL[kind], () =>
    save(() => post("/ui/delete", { kind, id: +id, where })).then(follow).catch(() => {}));
  // 讀目前存好的設定 / read the currently saved settings
  const settingsNow = async () => (await API.loadAll(ui.day)).settings;

  // ---------- 每個按鈕做什麼 / what each button does ----------
  // 每個 data-act="名字" 的按鈕被點時,執行這裡同名的函式,data-arg 是參數
  // When a button with data-act="name" is tapped, the function with that name here runs,
  // with data-arg as its argument. Each one changes state and/or saves, then redraws.
  const ACTIONS = {
    back: () => back(),
    tab: (t) => tabTo(t),
    go: (name) => (name === "profile" ? openForm("profile", "profile") : go(name)),
    retry: () => render(),

    // home
    mood: async (m) => { await API.setMood(ui.day, m); render(); },
    // 每點一次換下一個:日 → 週 → 月 → 年 → 日 / each tap moves on: day → week → month → year → day
    homePeriod: () => {
      const order = ["day", "week", "month", "year"];
      ui.homePeriod = order[(order.indexOf(ui.homePeriod) + 1) % 4]; render();
    },
    // 首頁的「更換」照片:開那篇日記的表單,直接到選照片畫面
    // Home's "Change" photo: open that journal entry's form and jump to the photo screen
    changePhoto: async (id) => {
      await openForm("journal", "journalForm", id || null);
      go("photos");
    },
    openCalendar: (kind) => {
      const base = kind === "expense" ? ui.ex.refDay : ui.jr.day;
      ui.cal = { month: base.slice(0, 7), sel: base };
      go("calendar", { kind });
    },
    // 上 / 下個月;new Date 會自動處理跨年 / previous / next month; new Date handles year changes
    calMonth: (n) => {
      const [y, m] = ui.cal.month.split("-").map(Number);
      const d = new Date(y, m - 1 + +n, 1);
      ui.cal.month = API.today(d).slice(0, 7); render();
    },
    calPick: (ds) => { ui.cal.sel = ds; render(); },
    // 從日曆跳到那天的 Expense 或 Journal / jump from the calendar to that day in Expense or Journal
    calOpen: (kind) => {
      if (kind === "expense") { ui.ex.refDay = ui.cal.sel; ui.ex.period = "day"; tabTo("expense"); }
      else { ui.jr.day = ui.cal.sel; tabTo("journal"); }
    },

    // check list
    toggleTask: async (id) => { await API.toggleTask(+id); render(); },
    clCat: (c) => { ui.cl.cat = c; render(); },
    clToggleDone: () => { ui.cl.showDone = !ui.cl.showDone; render(); },
    // 前一天 / 後一天 / previous / next day
    clDay: (n) => {
      const [y, m, d] = ui.cl.date.split("-").map(Number);
      ui.cl.date = API.today(new Date(y, m - 1, d + +n)); render();
    },
    newTask: () => openForm("task", "taskForm"),
    editTask: (id) => openForm("task", "taskForm", id),
    saveTask: () => submit("task"),
    // 「提醒我」開關 / the "Remind me" switch
    tRemind: () => { state.draft.remind = !state.draft.remind; state.dirty = true; render(); },
    deleteTask: () => remove("task", top().params.id, "page"),
    deleteTaskRow: (id) => remove("task", id, "row"),
    pick: (kind) => go("pick", { kind }),
    // 選好類別:寫進草稿,回到表單 / category chosen: put it in the draft, back to the form
    pickValue: (v) => { state.draft.category = v; state.dirty = true; state.stack.pop(); render(); },

    // expense
    exPeriod: (p) => { ui.ex.period = p; render(); },
    exCat: (c) => { ui.ex.cat = c; render(); },
    exSort: () => { ui.ex.asc = !ui.ex.asc; render(); },
    openStats: () => go("stats"),
    newExpense: () => openForm("expense", "expenseForm"),
    editExpense: (id) => openForm("expense", "expenseForm", id),
    exKind: (k) => { state.draft.kind = k; state.dirty = true; render(); },
    saveExpense: () => submit("expense"),
    deleteExpense: () => remove("expense", top().params.id, "page"),
    deleteExpenseRow: (id) => remove("expense", id, "row"),
    saveBudget: async () => {
      await save(() => API.setSettings({ monthly_budget: $("#budget-input").value || 0 }));
      state.stack.pop(); await render(); toast("saved");
    },
    clearBudget: async () => { await API.setSettings({ monthly_budget: 0 }); state.stack.pop(); await render(); toast("saved"); },
    // 管理類別的畫面:task = 任務類別,其他 = 支出類別 / the manage screen: task = task categories, else expense
    openCats: (kind) => go(kind === "task" ? "taskCategories" : "categories"),
    // 新增自訂類別:讀目前的清單,加上新的再存回去
    // Add a custom category: read the current list, add the new one, save it back
    // from = "pick":從表單的類別清單新增 → 直接選它,回到表單
    // from = "pick": added from the form's category list → pick it and go back to the form
    addCategory: async (from) => {
      const name = $("#category-input").value.trim();
      if (!name) return;
      const key = catKey();
      const cats = (await settingsNow())[key];
      await save(() => API.setSettings({ [key]: [...cats, name] }));
      if (from === "pick") return ACTIONS.pickValue(name);
      await render(); toast("saved");
    },
    removeCategory: async (name) => {
      const key = catKey();
      const cats = (await settingsNow())[key].filter((c) => c !== name);
      await API.setSettings({ [key]: cats });
      if (ui.ex.cat === name) ui.ex.cat = "all";
      if (ui.cl.cat === name) ui.cl.cat = "all";
      await render(); toast("deleted");
    },

    // journal
    jrDay: (ds) => { ui.jr.day = ds; render(); },
    newJournal: () => openForm("journal", "journalForm"),
    editJournal: (id) => openForm("journal", "journalForm", id),
    openJournal: (id) => go("journalDetail", { id: +id }),
    jMood: (m) => { state.draft.mood = m; state.dirty = true; render(); },
    // 點標籤:有就拿掉,沒有就加上 / tap a tag: remove it if chosen, add it if not
    jTag: (tag) => {
      const tags = state.draft.tags;
      state.draft.tags = tags.includes(tag) ? tags.filter((x) => x !== tag) : [...tags, tag];
      state.dirty = true; render();
    },
    jAddTag: () => {
      const v = $("#tag-input").value.trim();
      if (v && !state.draft.tags.includes(v)) { state.draft.tags.push(v); state.dirty = true; }
      render();
    },
    // 移除照片:原本有存照片才需要告訴 Python 刪掉(removePhoto)
    // Remove photo: only a saved photo needs Python to delete it (removePhoto)
    removePhoto: () => {
      const d = state.draft;
      forgetPreview();
      d.preview = ""; d.removePhoto = !!d.photoUrl; state.file = null; state.dirty = true;
      state.stack.pop(); render();
    },
    // 有新選的照片就轉成 data URL 一起送 / a newly picked photo is sent along as a data URL
    saveJournal: async () =>
      submit("journal", state.file ? { photo_data: await API.fileToDataURL(state.file) } : {}),
    deleteJournal: (id) => remove("journal", id, "page"),

    // settings
    openLanguage: () => go("language"),
    openNotif: () => go("notif"),
    openAbout: () => go("about"),
    openFont: () => go("fontSize"),
    openTheme: () => go("theme"),
    // 淺色 ↔ 深色 / light ↔ dark
    toggleTheme: async () => {
      const dark = document.documentElement.dataset.theme === "dark";
      await API.setSettings({ theme: dark ? "light" : "dark" }); render();
    },
    setLang: async (l) => { await API.setSettings({ language: l }); render(); },
    setTheme: async (t) => { await API.setSettings({ theme: t }); render(); },
    setFont: async (f) => { await API.setSettings({ font_size: f }); render(); },
    notifOff: async () => { await API.setSettings({ notifications: false }); render(); },
    pickAvatar: (a) => { state.draft.avatar = a; state.dirty = true; state.stack.pop(); render(); },
    saveProfile: async () => {
      const body = await profilePayload();
      await save(() => API.setSettings(body));
      clearForm(); state.stack.pop(); await render(); toast("saved");
    },
    // 刪除所有資料後,像第一次開啟一樣重新輸入名字 / after deleting everything, ask for a name like on first launch
    deleteAll: () => modal("deleteAll", async () => { await API.resetAll(); clearForm(); toast("deleted"); askName(); }),
    setupAvatar: (a) => { state.draft.avatar = a; render(); },
    // 第一次開啟存好名字後:沒看過教學就去歡迎畫面 / after the first-launch name: welcome screen if the tutorial wasn't done
    saveName: async () => {
      const body = await profilePayload();
      const saved = await save(() => API.setSettings(body));
      setRoot(saved.tutorial_done ? "home" : "welcome");
      render();
    },
    previewLoading: () => showLoading(1800),
    replayTutorial: () => tutGo(0),
    startTutorial: () => tutGo(0),
    skipTutorial: () => endTutorial(false),
    finishTutorialDone: () => { setRoot("home"); render(); },
  };

  // 目前畫面在改哪一種類別:任務(任務類別畫面 / 任務的類別清單)或支出
  // Which category list the current screen edits: tasks (task categories / the task picker) or expenses
  function catKey() {
    const t = top();
    const task = t.name === "taskCategories" || (t.name === "pick" && t.params.kind === "taskCategory");
    return task ? "task_categories" : "expense_categories";
  }

  /** 名字 + 頭像;新選的照片用 avatar_data 送出(Python 存檔)
   *  Name + avatar; a newly picked photo is sent as avatar_data (Python saves it). */
  async function profilePayload() {
    const d = state.draft, body = { name: d.name };
    if (d.avatar === "custom" && state.file) body.avatar_data = await API.fileToDataURL(state.file);
    else if (d.avatar !== "custom" || !d.preview) body.avatar = d.avatar;
    return body;
  }
  // 釋放照片預覽佔用的記憶體 / free the memory used by the photo preview
  function forgetPreview() {
    if (state.draft && state.draft.preview) URL.revokeObjectURL(state.draft.preview);
  }

  // ---------- 事件(點擊、打字、選檔案)/ events (taps, typing, file picks) ----------
  // 整個頁面只有一個點擊處理:找到被點的 data-act 按鈕,執行 ACTIONS 裡的函式
  // One click handler for the whole page ("event delegation"): find the tapped
  // data-act button and run its ACTIONS function. This works even for HTML that
  // Python sends later, because the listener sits on the document.
  document.addEventListener("click", (ev) => {
    const tabBtn = ev.target.closest("#tabs [data-tab]");
    if (tabBtn) {
      // 教學中或還沒輸入名字時,底部分頁不能點 / bottom tabs are locked during the tutorial or the name screen
      const onNameScreen = state.stack.some((s) => s.name === "nameSetup");
      if (state.tut === null && !onNameScreen) tabTo(tabBtn.dataset.tab);
      return;
    }
    const el = ev.target.closest("[data-act]");
    if (!el || !view.contains(el)) return;
    ev.preventDefault();
    ev.stopPropagation();
    const name = el.dataset.act, fn = ACTIONS[name];
    if (!fn) return;
    Promise.resolve(fn(el.dataset.arg)).catch(() => {});
  });
  // 在輸入框按 Enter = 按旁邊的按鈕 / Enter in an input = press the button next to it
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    if (ev.target.matches("[role=link][data-act]")) ev.target.click();
    if (ev.target.id === "tag-input") ACTIONS.jAddTag();
    if (ev.target.id === "category-input") ACTIONS.addCategory(top().name === "pick" ? "pick" : undefined).catch(() => {});
    if (ev.target.id === "budget-input") ACTIONS.saveBudget().catch(() => {});
  });
  // 打字時:data-bind="欄位" 的輸入框內容即時寫進草稿
  // While typing: inputs with data-bind="field" are copied into the draft right away
  view.addEventListener("input", (ev) => {
    const field = ev.target.dataset.bind;
    if (field && state.draft) { state.draft[field] = ev.target.value; state.dirty = true; }
  });
  // 選了日期 / 時間 / 照片(data-change="...")/ a date, time or photo was chosen (data-change="...")
  view.addEventListener("change", async (ev) => {
    const what = ev.target.dataset.change;
    // 任務的開始時間改了:重畫,「提醒我」才會出現 / 消失
    // A task's start time changed: redraw so "Remind me" shows / hides
    if (ev.target.dataset.bind === "start" && top().name === "taskForm") return render();
    if (what === "clDate" && ev.target.value) { ui.cl.date = ev.target.value; render(); }
    if (what === "notifTime" && ev.target.value) {
      await API.setSettings({ notifications: true, notify_time: ev.target.value }).catch(() => {}); render();
    }
    if (what === "avatarFile") {
      const file = ev.target.files[0];
      if (!file) return;
      if (file.size > MAX_PHOTO) return toast("photo_too_large");
      forgetPreview();
      // createObjectURL:不用上傳就能先在畫面上預覽照片 / preview the photo without uploading it yet
      Object.assign(state.draft, { avatar: "custom", preview: URL.createObjectURL(file) });
      state.file = file; state.dirty = true;
      if (top().name === "avatars") state.stack.pop();     // 帶著新照片回到個人資料 / back to the profile with the new photo
      return render();
    }
    if (what === "photoFile") {
      const file = ev.target.files[0];
      if (!file) return;
      if (file.size > MAX_PHOTO) return toast("photo_too_large");
      const d = state.draft;
      forgetPreview();
      d.preview = URL.createObjectURL(file); d.removePhoto = false; state.file = file; state.dirty = true;
      render();
    }
  });
  // ---------- 左右滑動換分頁 / swipe left / right to change tab ----------
  // 順序和底部分頁一樣;只在五個主分頁上有效(表單、教學、確認視窗裡不行)
  // Same order as the bottom tabs; only on the five main tabs (not in forms, the tour or pop-ups)
  const TAB_ORDER = ["tasks", "expense", "home", "journal", "settings"];
  // 從這些東西開始滑不算(它們自己會左右捲,或是在打字)
  // Swipes that start on these don't count (they scroll sideways themselves, or you're typing)
  const NO_SWIPE = ".chips-scroll, input, textarea, select";
  let swipe = null;
  scroller.addEventListener("touchstart", (ev) => {
    const t = ev.touches[0];
    swipe = ev.touches.length === 1 && !ev.target.closest(NO_SWIPE) ? { x: t.clientX, y: t.clientY, at: Date.now() } : null;
  }, { passive: true });
  scroller.addEventListener("touchend", (ev) => {
    if (!swipe) return;
    const t = ev.changedTouches[0], dx = t.clientX - swipe.x, dy = t.clientY - swipe.y;
    const quick = Date.now() - swipe.at < 600;
    swipe = null;
    // 要夠長、夠水平、夠快,才不會和上下捲動搞混 / long, flat and quick enough not to be mistaken for scrolling
    if (!quick || Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
    const i = TAB_ORDER.indexOf(top().name);
    if (i < 0 || state.stack.length > 1 || state.tut !== null || $("#modal-root").innerHTML) return;
    const next = TAB_ORDER[i + (dx < 0 ? 1 : -1)];
    if (!next) return;
    // 主分頁不是表單,不用問「離開?」;畫好後新分頁從滑的方向進來
    // A main tab isn't a form, so no "leave?" question; once drawn, the new tab slides in from that side
    view.classList.remove("slide-left", "slide-right");
    setRoot(next);
    render().then(() => view.classList.add(dx < 0 ? "slide-left" : "slide-right"));
  }, { passive: true });
  view.addEventListener("animationend", () => view.classList.remove("slide-left", "slide-right"));

  // 搜尋:停止打字 0.2 秒後才請 Python 找,只更新結果那一塊
  // Search: wait until typing pauses for 0.2 s, then ask Python and refresh only the results
  let searchTimer;
  function bindSearch() {
    const input = $("#search-input");
    input.addEventListener("input", () => {
      ui.search = input.value;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(async () => {
        $("#search-results").innerHTML = (await renderOn("searchResults", {})).html;
      }, 200);
    });
  }

  // ---------- 新手教學 / tutorial ----------
  // 教學 8 步:只「看」不用按。畫面變暗、目標發光,用卡片上的「繼續」換下一步
  // The 8 tutorial steps are a guided tour: nothing in the app can be tapped.
  // The screen dims, the target glows, and the card's Next button moves on.
  // screen:在哪個畫面 / where the step happens · target:要發光的東西 / what glows
  const TUT = [
    { screen: "home", target: ".mood-row" },
    { screen: "tasks", target: "[data-act=newTask]" },
    { screen: "taskForm", target: ".tut-name" },
    { screen: "tasks", target: ".progress-card" },
    { screen: "expense", target: "[data-act=newExpense]" },
    { screen: "expense", target: ".periods" },
    { screen: "journal", target: "[data-act=newJournal]" },
    { screen: "settings", target: ".theme-row .switch" },
  ];
  // 切到第 i 步的畫面 / go to step i's screen
  async function openStep(i) {
    const step = TUT[i];
    if (top().name === step.screen) return render();
    if (step.screen === "taskForm") { setRoot("tasks"); return openForm("task", "taskForm"); }
    setRoot(step.screen);
    return render();
  }
  async function tutGo(i) { state.tut = i; await openStep(i); }
  // 把目標框起來,並顯示教學卡片 / mark the target and show the tutorial card
  async function showTutorial() {
    const box = $("#tutorial");
    document.documentElement.classList.toggle("touring", state.tut !== null);
    if (state.tut === null) { box.hidden = true; return; }
    const step = TUT[state.tut];
    const target = top().name === step.screen ? $(step.target, view) : null;
    if (target) { target.classList.add("tut-ring"); target.scrollIntoView({ block: "center", behavior: "smooth" }); }
    box.innerHTML = (await renderOn("tutorial", { step: state.tut })).html;
    box.hidden = false;
    followSpot();
  }

  // ---- 聚光燈:其他地方變暗,目標發光 / spotlight: the rest goes dark, the target glows ----
  // 教學中 html 有 .touring,CSS 讓 App 本身不能點,只剩教學卡片
  // While touring, <html> has .touring and CSS makes the app itself untappable; only the card works
  const spot = $("#tut-spot");
  // 每一格畫面都把聚光燈對齊目標(捲動、重畫後也跟得上)
  // Every frame, line the spotlight up with its target (keeps up with scrolling and redraws)
  let spotLoop = 0;
  function followSpot() {
    cancelAnimationFrame(spotLoop);
    const tick = () => {
      if (state.tut === null) { spot.hidden = true; return; }
      const el = $(".tut-ring", view), card = $("#tutorial");
      if (!el) {
        spot.hidden = true;
      } else {
        // #app 有 transform,所以 fixed 是相對 #app 的框 / #app has a transform, so "fixed" is relative to its frame
        const r = el.getBoundingClientRect(), app = $("#app").getBoundingClientRect(), pad = 6;
        const top = r.top - app.top;
        Object.assign(spot.style, {
          left: r.left - app.left - pad + "px", top: top - pad + "px",
          width: r.width + pad * 2 + "px", height: r.height + pad * 2 + "px",
        });
        spot.hidden = false;
        // 目標在下半部 → 卡片放上面,才不會擋住 / target in the lower half → card goes on top so it doesn't cover it
        card.classList.toggle("top", top + r.height / 2 > app.height / 2);
      }
      spotLoop = requestAnimationFrame(tick);
    };
    tick();
  }

  // 結束教學(completed = 做完 / 略過),記住已經看過 / end the tutorial (completed or skipped) and remember it
  async function endTutorial(completed) {
    state.tut = null;
    spot.hidden = true;
    document.documentElement.classList.remove("touring");
    $("#tutorial").hidden = true;
    await API.setSettings({ tutorial_done: true }).catch(() => {});
    setRoot(completed ? "tutorialDone" : "home");
    render();
  }
  // 教學卡片上的按鈕:返回 / 略過 / 繼續 / buttons on the card: back / skip / next
  $("#tutorial").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tut]");
    if (!b) return;
    const i = state.tut, act = b.dataset.tut;
    if (act === "back") i > 0 ? tutGo(i - 1) : endTutorial(false);
    if (act === "skip") endTutorial(false);
    if (act === "next") i < TUT.length - 1 ? tutGo(i + 1) : endTutorial(true);
  });

  // ---------- 開始 / start ----------
  // 載入畫面(熊貓 + 進度條)顯示 ms 毫秒 / show the loading screen for ms milliseconds
  function showLoading(ms) {
    const el = $("#loading");
    el.hidden = false;
    return new Promise((r) => setTimeout(() => { el.hidden = true; r(); }, ms));
  }
  /** 第一次開啟(或刪除所有資料後):先輸入自己的名字
   *  First launch (or after deleting all data): pick your own name before anything else. */
  async function askName() {
    state.draft = await post("/ui/draft", { kind: "profile", ui });
    state.file = null; state.dirty = false;
    state.stack = [{ name: "nameSetup", params: {} }];
    return render();
  }
  // App 開啟:畫首頁;第一次用就先輸入名字,沒看過教學就去歡迎畫面
  // App start: draw Home; first use → ask for a name; tutorial not done → welcome screen
  // The loading screen stays at least 0.9 s so it doesn't just flash
  async function start() {
    const minWait = new Promise((r) => setTimeout(r, 900));
    // 從通知或桌面小工具打開:?open=tasks:YYYY-MM-DD → 直接到那天的 Check List
    // Opened from a notification or the widget: ?open=tasks:YYYY-MM-DD → that day's Check List
    const open = new URLSearchParams(location.search).get("open") || "";
    const m = open.match(/^tasks(?::(\d{4}-\d{2}-\d{2}))?$/);
    if (m) { if (m[1]) ui.cl.date = m[1]; state.stack = [{ name: "tasks", params: {} }]; }
    const r = await render();
    if (r && r.needs_name) await askName();
    else if (r && !r.tutorial_done) { state.stack = [{ name: "welcome", params: {} }]; await render(); }
    await minWait;
    $("#loading").hidden = true;
  }
  // 回到 App 時重畫(桌面小工具可能剛勾掉任務);正在填表單就不重畫
  // Coming back to the app: redraw (the widget may have just ticked a task); not while filling in a form
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !state.isForm && state.tut === null) render();
  });
  start();
})();
