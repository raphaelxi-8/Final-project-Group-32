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
  // 長清單一開始最多畫幾列(支出 / 日記搜尋)/ how many rows a long list starts with (expenses / journal search)
  const ROWS = 100, HITS = 50;
  // 外框沒帶文字時的備用英文 / English fallbacks in case the page came without its texts
  const FALLBACK = {
    conn_error: "Can't reach Trackly", conn_hint: "python app.py", offline_toast: "Can't reach Trackly. That may not have gone through.",
    server_error: "Something went wrong", server_error_hint: "Please try again.", item_gone: "That item no longer exists",
  };
  // state = App 目前的狀態(在哪個畫面、篩選、正在填的表單)
  // state = where the app is right now (which screen, filters, the form being filled in)
  //   stack:  畫面堆疊,最上面那個就是目前畫面;「返回」= 拿掉最上面 / screen stack; the top is the
  //           current screen and "back" removes it
  //   ui:     每個分頁的篩選狀態,每次都送給 Python / each tab's filters, sent to Python every time
  //   draft:  正在填的表單內容 / the form being filled in
  //   file:   剛選的照片(還沒上傳)/ a just-picked photo (not uploaded yet)
  //   dirty:  表單有沒有改過(離開時要不要問)/ was the form changed (ask before leaving?)
  //   shown:  畫面上現在顯示的是堆疊裡的哪一個 / which stack entry is on the page right now
  //   tut:    教學在第幾步,null = 沒在教學 / tutorial step, null = no tutorial
  //   tutIn:  教學這一步打開的畫面裡(要點 ‹ 回來)/ inside the screen this tutorial step opened (tap ‹ to come back)
  const state = {
    stack: [{ name: "home", params: {} }],
    ui: {
      day: today, homePeriod: "day", search: "", searchLimit: HITS,
      cl: { date: today, cat: "all", showDone: true },
      ex: { period: "day", refDay: today, cat: "all", asc: false, limit: ROWS },
      jr: { day: today },
      cal: { month: today.slice(0, 7), sel: today },
    },
    draft: null, file: null, dirty: false, shown: null,
    tut: null, tutIn: false, lastScreen: null,
    // Python 放在 #view 上的提示文字,離線時也有正確的語言 / texts Python put on #view, so the language is right even offline
    strings: { ...FALLBACK, ...JSON.parse(view.dataset.strings || "{}") },
    // panda:Python 給的摸熊貓設定(心情、幾下有反應、說的話)
    // panda: Python's petting setup (mood, how many taps for a reaction, what it says)
    panda: null,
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

  // 每次要畫面都拿一個號碼;回覆到的時候已經有更新的號碼,就是舊畫面,不能蓋上去。
  // drawn = 最後真的放上去的號碼,drawnDay = 那時的「今天」
  // Every request for a screen takes a number; if a newer number exists when the reply arrives, the
  // reply is old and must not cover the page. drawn = the last number really shown, drawnDay = its "today"
  let drawNo = 0, drawn = 0, drawnDay = today;
  function placed(at) { state.shown = at; drawn = drawNo; drawnDay = ui.day; }

  // 重畫目前的畫面:請 Python 畫好,放進 #view,再更新主題、底部分頁等
  // (舊的回覆不放上去,但還是回傳;失敗才回傳 undefined)
  // Redraw the current screen: get the HTML from Python, put it in #view, then update
  // the theme, highlighted bottom tab, etc. Almost every button ends by calling this.
  // (An old reply isn't shown but is still returned; undefined means it failed.)
  async function render() {
    const at = top(), no = ++drawNo;
    let r;
    try {
      r = await renderOn(at.name, at.params);
    } catch (e) {
      if (no === drawNo) showOffline(e);
      return undefined;
    }
    if (no === drawNo) await apply(r, at);
    return r;
  }
  // 把 Python 畫好的畫面 r 放上去(at = 那是哪個畫面 {name, params})
  // Put a screen Python drew (r) on the page; at = which screen it is ({name, params})
  async function apply(r, at) {
    const { name, params } = at;
    const root = document.documentElement;
    root.dataset.theme = r.theme;
    root.dataset.font = r.font;
    root.lang = r.lang === "en" ? "en" : "zh-Hant";
    state.strings = { ...FALLBACK, ...r.strings };
    state.panda = r.panda || state.panda;
    view.innerHTML = r.html;
    placed(at);
    showBusy();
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
  // 做一件事並順便重畫目前畫面,只跑一趟:請求帶上目前的畫面,Python 回覆裡的 view 直接放上去
  // Do something and redraw the current screen in ONE round trip: the request carries the
  // current screen, and the reply's "view" (drawn by Python) goes straight onto the page
  async function act(url, data) {
    const at = top(), no = ++drawNo;
    let r;
    try {
      r = await post(url, { ...data, screen: at.name, params: at.params, ui, draft: state.draft });
    } catch (e) {
      // 沒成功,但我們的號碼可能讓前一個重畫作廢了 → 補畫 / it failed, but our number may have voided an earlier redraw → do it now
      if (no === drawNo) { if (drawn < no - 1) render(); else drawn = no; }
      throw e;
    }
    // 已經存好了,只是這張畫面舊了 → 重新畫一次 / it is saved, only this picture is old → draw again
    if (no === drawNo) await apply(r.view, at);
    else await redraw(at);
    return r;
  }
  // 正在打字,或有還沒存的輸入(預算、類別名稱)/ typing, or a box holds unsaved text (budget, category name)
  const BOXES = "input:not([type=file]), textarea";
  // (點過日期框後它會一直有焦點,那不算在打字)/ (a date box keeps the focus after a tap; that isn't typing)
  const typing = () => state.shown === top() && [...view.querySelectorAll(BOXES)].some(
    (el) => (el === document.activeElement && el.type !== "date") || el.value !== el.defaultValue);
  // 不打斷使用者的重畫:在填表單或打字就不畫 / a redraw that never interrupts: skipped while filling in a form or typing
  const refresh = () => (state.draft || typing() ? undefined : render());
  // 在畫面 at 做的事做完了:還在那裡就重畫,不在就別打斷 / something done on screen at is finished: redraw it, or don't interrupt elsewhere
  const redraw = (at) => (top() === at ? render() : refresh());
  // 改設定 + 重畫 / change settings + redraw
  const setAndRender = (settings) => act("/ui/settings", { settings });

  // 畫不出來時顯示的畫面:連不到 Python,或 Python 回了錯誤
  // Shown when a screen can't be drawn: Python can't be reached, or it replied with an error
  function showOffline(e) {
    const key = e && e.status === 0 ? "conn" : "server", s = state.strings;
    view.innerHTML = `<div class="screen state offline"><img class="panda" src="/static/img/panda-small.png" alt="">
      <h2>${esc(s[key + "_error"])}</h2><p>${esc(s[key === "conn" ? "conn_hint" : "server_error_hint"])}</p>
      <button class="btn primary center" data-act="retry">↻</button></div>`;
    // 教學卡片移到上面,小螢幕也不會蓋住 ↻ / the tutorial card moves to the top, so it can't cover ↻ on a small screen
    $("#tutorial").classList.add("top");
    placed(top());
  }

  // 頂端的小提示("✓ 已新增任務")/ the little bubble at the top ("✓ Task added")
  // cheer = Python 給的熊貓鼓勵 {line, img, big}:有的話用熊貓圖取代 ✓,下面多一行小字;
  // big = 大慶祝(停久一點、熊貓跳一下、冒愛心)
  // cheer = the panda's encouragement from Python {line, img, big}: a panda picture replaces the ✓
  // and the line goes underneath; big = a celebration (stays longer, panda pops, hearts fly)
  // mark = "!" 是錯誤提示 / "!" marks an error
  let toastTimer;
  const esc = (s) => String(s).replace(/[<>&"]/g, (ch) => `&#${ch.charCodeAt(0)};`);
  const warn = (key) => toast(key, {}, null, "!");
  function toast(key, vars = {}, cheer = null, mark = "✓") {
    const el = $("#toast");
    let text = state.strings[key] || key;
    Object.entries(vars).forEach(([k, v]) => (text = text.replace(`{${k}}`, v)));
    el.innerHTML = cheer
      ? `<img class="toast-panda" src="${esc(cheer.img)}" alt=""><span class="toast-text"><b>${esc(text)}</b><small>${esc(cheer.line)}</small></span>`
      : `<span class="tick${mark === "!" ? " warn" : ""}">${mark}</span>${esc(text)}`;
    const big = !!(cheer && cheer.big);
    el.classList.toggle("cheer", !!cheer);
    el.classList.toggle("big", big);
    el.hidden = false;
    // 讀 offsetWidth 讓瀏覽器「重來一次」,動畫才會重新播放
    // Reading offsetWidth forces the browser to restart the animation
    el.classList.remove("show"); void el.offsetWidth; el.classList.add("show");
    clearTimeout(toastTimer);
    // 同一個 toastTimer:新提示出現時,舊的「藏起來」也會取消 / same toastTimer, so a new toast also cancels the old one's hiding
    toastTimer = setTimeout(() => { el.classList.remove("show"); toastTimer = setTimeout(() => (el.hidden = true), 250); }, big ? 3200 : 2200);
    // 等小提示滑進來再從熊貓冒愛心 / let the bubble slide in, then hearts rise from its panda
    if (big) setTimeout(() => { const img = $(".toast-panda", el); if (img) heartsFrom(img, 6); }, 260);
  }

  // ---------- 出錯與重複點 / errors and double taps ----------
  // 執行一個點擊要做的事;失敗一定會告訴使用者 / run what a tap does; a failure always tells the user
  async function tryTo(fn) {
    try { return await fn(); } catch (e) { await report(e).catch(() => {}); }
  }
  async function report(e) {
    if (e.shown) return;                        // 表單上已經寫了 / already written on the form
    if (e.status === undefined) console.error(e);
    if (e.status === 0) return warn("offline_toast");
    if (e.status === 404) { warn("item_gone"); return refresh(); }
    warn(fixable(e) ? await invalidHtml(e).then(plain, () => "server_error") : "server_error");
  }
  // 使用者可以修正的錯誤(400、413…),不是離線、找不到或當機 / errors the user can fix, not offline / gone / a crash
  const fixable = (e) => e.status >= 400 && e.status < 500 && e.status !== 404;
  // Python 把錯誤翻成目前的語言,畫成一行小字 / Python translates the error and draws it as one small line
  const invalidHtml = async (e) => (await renderOn("error", { message: e.message })).html;
  const plain = (html) => Object.assign(document.createElement("div"), { innerHTML: html }).textContent;
  // 存檔;Python 說不行就在表單上顯示一行「無效:…」小字(不開新頁)。離線時表單留著,可以再按一次
  // Save; if Python says no, show a small "Invalid: …" line on the form (no new page). Offline the
  // form stays as it is, so Save can be tapped again
  async function save(fn) {
    const at = top();
    try {
      return await fn();
    } catch (e) {
      if (fixable(e) && top() === at) { await showInvalid(e, at); e.shown = true; }
      throw e;
    }
  }
  // 小字放在儲存按鈕上面;沒有儲存按鈕就放在「新增」輸入框下面,都沒有(或已經離開)就用頂端小提示
  // The line goes above the save button; without one, under the "add" input box; otherwise (or after leaving) a toast
  async function showInvalid(e, at) {
    const html = await invalidHtml(e);
    const actions = $(".form-actions", view), addRow = $(".tag-custom", view);
    if (top() !== at || !(actions || addRow)) return warn(plain(html));
    view.querySelectorAll(".form-error").forEach((el) => el.remove());
    if (actions) actions.insertAdjacentHTML("beforebegin", html);
    else addRow.insertAdjacentHTML("afterend", html);
    $(".form-error", view).scrollIntoView({ block: "center", behavior: "smooth" });
  }
  // 同一件事還在做就不做第二次;key = 按鈕名字,或「名字:參數」(只鎖那一筆)
  // Don't do the same thing twice at once; key = the button's name, or "name:arg" (locks that record only)
  const saving = new Set();
  async function once(key, fn) {
    if (saving.has(key)) return;
    saving.add(key); showBusy();
    try { return await fn(); } finally { saving.delete(key); showBusy(); }
  }
  // 還在存的按鈕變成「忙碌」;重畫後也要再標一次 / mark the buttons still saving as busy (again after each redraw)
  function showBusy() {
    view.querySelectorAll("button[data-act]").forEach((b) => {
      const busy = saving.has(b.dataset.act) || saving.has(`${b.dataset.act}:${b.dataset.arg}`);
      if (busy) { b.disabled = true; b.setAttribute("aria-busy", "true"); }
      else if (b.hasAttribute("aria-busy")) { b.disabled = false; b.removeAttribute("aria-busy"); }
    });
  }

  // ---------- 換畫面 / navigation ----------
  // go:開一個新畫面(疊在上面);form = 它是要填的表單 / open a new screen on top; form = it's a form to fill in
  // setRoot:換分頁,清空堆疊 / switch tab and clear the stack
  // clearForm:忘掉正在填的表單(連同還開著的「離開?」)/ forget the form being filled in (and its open "leave?" pop-up)
  function go(name, params = {}, form = false) { state.stack.push({ name, params, form }); return render(); }
  function setRoot(name) { state.stack = [{ name, params: {} }]; clearForm(); }
  function clearForm() { forgetPreview(); state.draft = null; state.file = null; state.dirty = false; closeModal(); }
  // 表單改過還沒存就要離開(leaving)→ 先問「離開編輯畫面?」(教學中不問)
  // Leaving a changed, unsaved form → ask "Leave this screen?" first (not during the tutorial)
  // 回傳 proceed 的結果(重畫的 promise),教學才能等它畫完
  // Returns what proceed returns (the render promise) so the tutorial can wait for it
  function guard(proceed, leaving) {
    if (leaving && state.dirty && state.tut === null) {
      return modal("leave", () => { state.dirty = false; return proceed(); });
    }
    return proceed();
  }
  // 點底部分頁;在表單的類別 / 照片 / 頭像畫面上也算離開表單
  // Tap a bottom tab; from the form's category / photo / avatar screens that leaves the form too
  const tabTo = (tab) => guard(() => { setRoot(tab); return render(); }, state.stack.some((s) => s.form));
  // 返回上一個畫面(有確認視窗就只關掉它)/ go back one screen (an open pop-up is just closed)
  function back() {
    if ($("#modal-root").innerHTML) return closeModal();
    const at = top();
    return guard(() => {
      if (state.stack.length > 1) state.stack.pop(); else state.stack = [{ name: "home", params: {} }];
      if (at.form) clearForm();
      return render();
    }, at.form);
  }
  // 存好後離開畫面 at(連同疊在上面的);使用者已經自己離開了就不拉他回來
  // After saving, leave screen at (and anything on top of it); if the user already left, don't pull them back
  function leave(at) {
    const i = state.stack.indexOf(at);
    if (i < 1) return refresh();
    if (at.form) clearForm();
    state.stack.length = i;
    return render();
  }
  // 確認視窗:按「確認」才執行 onOk;按取消或背景就關掉。editing = 是不是從編輯表單打開的
  // Confirm pop-up: onOk runs only on "confirm"; cancel or tapping outside closes it.
  // editing = whether it was opened from an edit form
  // 只有最新的請求能打開;回答過或換了畫面就不開 / only the newest request may open, and not once answered or on another screen
  let modalNo = 0;
  function closeModal() { modalNo++; $("#modal-root").innerHTML = ""; }
  async function modal(kind, onOk) {
    const root = $("#modal-root"), at = top(), no = ++modalNo;
    const { html } = await renderOn("modal", { kind, editing: !!at.form });
    if (no !== modalNo || top() !== at) return;
    root.innerHTML = html;
    root.onclick = (e) => {
      const b = e.target.closest("[data-m]");
      if (!b && !e.target.classList.contains("modal-wrap")) return;
      closeModal();
      if (b && b.dataset.m === "ok") tryTo(onOk);
    };
  }
  // 開表單:先向 Python 要表單一開始的內容(新增 = 預設值,編輯 = 那筆紀錄)
  // Open a form: ask Python for the starting values (new = defaults, edit = that record)
  // 等的時候換了畫面或又點一次,這次就不開;回傳表單有沒有開著
  // If the screen changed or it was tapped again meanwhile, this one doesn't open; returns whether the form is open
  let formNo = 0;
  async function openForm(kind, screen, id) {
    const at = top(), no = ++formNo, now = new Date();
    const extra = { now: `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`, from: at.name };
    const draft = await post("/ui/draft", { kind, id: id ? +id : null, ui: { ...ui, ...extra } });
    if (no !== formNo || top() !== at) return false;
    state.draft = draft; state.file = null; state.dirty = false;
    const drawing = go(screen, id ? { id: +id } : {}, true), form = top();
    await drawing;
    return top() === form;
  }
  // 存檔 / 刪除:Python(views/ 裡的表單模組)做事,回傳 {root, ui, toast}
  // = 回到哪個分頁(null = 留在原地)、ui 要改什麼、顯示哪個提示。
  // at = 從哪個畫面做的;使用者已經離開它的話,只重畫 + 提示
  // Saving / deleting a record: Python (the form module in views/) does the work and replies
  // {root, ui, toast} = which tab to go back to (null = stay), ui changes, which bubble to show.
  // at = the screen it was done from; if the user has left it, only redraw + show the bubble
  async function follow(r, at) {
    if (r.root && state.stack.includes(at)) {
      setRoot(r.root);
      Object.entries(r.ui).forEach(([k, v]) => Object.assign(ui[k], v));
      await render();
    } else await redraw(at);
    toast(...r.toast, r.cheer);
  }
  // 新選的照片(state.file)只有瀏覽器有,轉成 photo_data 加進草稿一起送
  // A newly picked photo (state.file) exists only in the browser: it's read as photo_data and sent with the draft
  const submit = (kind, key) => once(key, async () => {
    const at = top(), { draft, file } = state;
    const r = await save(async () => {
      const extra = file ? { photo_data: await API.fileToDataURL(file) } : {};
      return post("/ui/submit", { kind, id: at.params.id ?? null, draft: { ...draft, ...extra }, ui });
    });
    await follow(r, at);
  });
  // 刪除前先問;where = "page"(從那筆的頁面刪)或 "row"(從列表刪)
  // Ask before deleting; where = "page" (from the record's page) or "row" (from a list)
  const DELETE_MODAL = { expense: "deleteExpense", task: "deleteTask", journal: "deleteJournal" };
  const LIST_TAB = { expense: "expense", task: "tasks", journal: "journal" };
  function remove(kind, id, where) {
    const at = top(), name = DELETE_MODAL[kind];
    // 和按鈕的 data-act 同名,垃圾桶才會顯示忙碌 / same names as the buttons' data-act, so the bin shows as busy
    const key = where === "row" ? `${name}Row:${id}` : name;
    return modal(name, () => once(key, async () => {
      try {
        await follow(await post("/ui/delete", { kind, id: +id, where }), at);
      } catch (e) {
        // 早就不在了:離開它的頁面,回到列表 / already gone: leave its page for the list
        if (e.status === 404 && where === "page" && state.stack.includes(at)) setRoot(LIST_TAB[kind]);
        throw e;
      }
    }));
  }
  // 改支出列表的篩選:長清單從頭開始 / change the expense list's filters: a long list starts over
  const exSet = (changes) => { Object.assign(ui.ex, { limit: ROWS }, changes); return render(); };

  // ---------- 每個按鈕做什麼 / what each button does ----------
  // 每個 data-act="名字" 的按鈕被點時,執行這裡同名的函式,data-arg 是參數
  // When a button with data-act="name" is tapped, the function with that name here runs,
  // with data-arg as its argument. Each one changes state and/or saves, then redraws.
  const ACTIONS = {
    back: () => back(),
    tab: (t) => tabTo(t),
    go: (name) => (name === "profile" ? openForm("profile", "profile") : go(name)),
    retry: () => (state.tut === null ? render() : tutRetry()),

    // home
    mood: (m) => once("mood", () => act("/ui/mood", { date: ui.day, mood: m })),
    // 每點一次換下一個:日 → 週 → 月 → 年 → 日 / each tap moves on: day → week → month → year → day
    homePeriod: () => {
      const order = ["day", "week", "month", "year"];
      ui.homePeriod = order[(order.indexOf(ui.homePeriod) + 1) % 4]; render();
    },
    // 首頁的「更換」照片:開那篇日記的表單,直接到選照片畫面
    // Home's "Change" photo: open that journal entry's form and jump to the photo screen
    changePhoto: async (id) => {
      if (await openForm("journal", "journalForm", id || null)) return go("photos");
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
      if (kind === "expense") { Object.assign(ui.ex, { refDay: ui.cal.sel, period: "day", limit: ROWS }); tabTo("expense"); }
      else { ui.jr.day = ui.cal.sel; tabTo("journal"); }
    },

    // check list
    // 打勾 / 取消打勾;完成時 Python 會回一個提示(可能帶熊貓鼓勵)
    // Tick / untick; on completion Python replies with a toast (maybe with a panda cheer)
    // 勾選和重畫一起,只跑一趟 / tick and redraw together, one round trip
    toggleTask: (id) => once(`toggleTask:${id}`, async () => {
      const r = await act("/ui/toggle", { id: +id });
      if (r.toast) toast(...r.toast, r.cheer);
    }),
    clCat: (c) => { ui.cl.cat = c; render(); },
    clToggleDone: () => { ui.cl.showDone = !ui.cl.showDone; render(); },
    // 前一天 / 後一天 / previous / next day
    clDay: (n) => {
      const [y, m, d] = ui.cl.date.split("-").map(Number);
      ui.cl.date = API.today(new Date(y, m - 1, d + +n)); render();
    },
    newTask: () => openForm("task", "taskForm"),
    editTask: (id) => openForm("task", "taskForm", id),
    saveTask: () => submit("task", "saveTask"),
    // 「提醒我」開關 / the "Remind me" switch
    tRemind: () => { state.draft.remind = !state.draft.remind; state.dirty = true; render(); },
    deleteTask: () => remove("task", top().params.id, "page"),
    deleteTaskRow: (id) => remove("task", id, "row"),
    pick: (kind) => go("pick", { kind }),
    // 選好類別:寫進草稿,回到表單 / category chosen: put it in the draft, back to the form
    pickValue: (v) => { state.draft.category = v; state.dirty = true; state.stack.pop(); render(); },

    // expense
    // 日 / 週 / 月 / 年都回到「現在」(從日曆跳去的那天不留著)
    // Day / week / month / year all return to the present (a day picked on the calendar is dropped)
    exPeriod: (p) => exSet({ period: p, refDay: ui.day }),
    exCat: (c) => exSet({ cat: c }),
    exSort: () => exSet({ asc: !ui.ex.asc }),
    // 長清單的「再多一些」/ "show more" on a long list
    exMore: (n) => { ui.ex.limit = +n; return render(); },
    openStats: () => go("stats"),
    newExpense: () => openForm("expense", "expenseForm"),
    editExpense: (id) => openForm("expense", "expenseForm", id),
    exKind: (k) => { state.draft.kind = k; state.dirty = true; render(); },
    saveExpense: () => submit("expense", "saveExpense"),
    deleteExpense: () => remove("expense", top().params.id, "page"),
    deleteExpenseRow: (id) => remove("expense", id, "row"),
    saveBudget: () => once("saveBudget", () => setBudget($("#budget-input").value || 0)),
    clearBudget: () => once("clearBudget", () => setBudget(0)),
    // 管理類別的畫面:task = 任務類別,其他 = 支出類別 / the manage screen: task = task categories, else expense
    openCats: (kind) => go(kind === "task" ? "taskCategories" : "categories"),
    // 新增自訂類別(Python 加進清單)/ add a custom category (Python adds it to the list)
    // from = "pick":從表單的類別清單新增 → 直接選它,回到表單
    // from = "pick": added from the form's category list → pick it and go back to the form
    addCategory: (from) => once("addCategory", async () => {
      const at = top(), data = { key: catKey(), add: $("#category-input").value.trim() };
      if (!data.add) return;
      if (from === "pick") {
        await save(() => post("/ui/category", data));
        if (top() === at) return ACTIONS.pickValue(data.add);
        await refresh();
      } else await save(() => act("/ui/category", data));
      toast("saved");
    }),
    removeCategory: (name) => once(`removeCategory:${name}`, async () => {
      const key = catKey(), list = key === "task_categories" ? ui.cl : ui.ex;
      // 篩選選的是它的話改回「全部」(重畫前先改,同一趟就畫對)
      // A filter set to it goes back to "all" (changed first so the one-trip redraw is right)
      if (list.cat === name) list.cat = "all";
      await act("/ui/category", { key, remove: name }); toast("deleted");
    }),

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
    searchMore: (n) => { ui.searchLimit = +n; return search(); },
    saveJournal: () => submit("journal", "saveJournal"),
    deleteJournal: (id) => remove("journal", id, "page"),

    // settings
    openLanguage: () => go("language"),
    openNotif: () => go("notif"),
    openAbout: () => go("about"),
    openFont: () => go("fontSize"),
    openTheme: () => go("theme"),
    // 淺色 ↔ 深色 / light ↔ dark
    toggleTheme: () => once("toggleTheme", () =>
      setAndRender({ theme: document.documentElement.dataset.theme === "dark" ? "light" : "dark" })),
    setLang: (l) => once("setLang", () => setAndRender({ language: l })),
    setTheme: (t) => once("setTheme", () => setAndRender({ theme: t })),
    setFont: (f) => once("setFont", () => setAndRender({ font_size: f })),
    notifOff: () => once("notifOff", () => setAndRender({ notifications: false })),
    pickAvatar: (a) => { state.draft.avatar = a; state.dirty = true; state.stack.pop(); render(); },
    saveProfile: () => once("saveProfile", async () => {
      const at = top();
      await save(async () => API.setSettings(await profilePayload()));
      await leave(at); toast("saved");
    }),
    // 刪除所有資料後,像第一次開啟一樣重新輸入名字 / after deleting everything, ask for a name like on first launch
    deleteAll: () => modal("deleteAll", () => once("deleteAll", async () => {
      await API.resetAll(); clearForm(); toast("deleted"); await askName();
    })),
    setupAvatar: (a) => { state.draft.avatar = a; render(); },
    // 第一次開啟存好名字後:沒看過教學就去歡迎畫面 / after the first-launch name: welcome screen if the tutorial wasn't done
    saveName: () => once("saveName", async () => {
      const saved = await save(async () => API.setSettings(await profilePayload()));
      setRoot(saved.tutorial_done ? "home" : "welcome");
      return render();
    }),
    previewLoading: () => showLoading(1800),
    replayTutorial: () => tutGo(0),
    startTutorial: () => tutGo(0),
    skipTutorial: () => endTutorial(false),
    finishTutorialDone: () => { setRoot("home"); render(); },
  };

  async function setBudget(value) {
    const at = top();
    await save(() => API.setSettings({ monthly_budget: value }));
    await leave(at); toast("saved");
  }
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
      if (state.tut === null && !onNameScreen) tryTo(() => tabTo(tabBtn.dataset.tab));
      return;
    }
    const el = ev.target.closest("[data-act]");
    if (!el || !view.contains(el)) return;
    ev.preventDefault();
    ev.stopPropagation();
    const name = el.dataset.act, fn = ACTIONS[name];
    // 已經要換到別的畫面,只是還沒畫好:舊畫面上的點擊不算(例如連點兩下 ‹)
    // Already on the way to another screen that isn't drawn yet: taps on the old one don't count (e.g. a double tap on ‹)
    if (!fn || state.shown !== top()) return;
    // 教學中點的是發光的目標:等它做完,再算這一步做完了
    // During the tutorial a tap on the glowing target counts as doing the step, once its action finishes
    if (state.tut !== null && el.closest(".tut-ring")) return tutAction(name, () => fn(el.dataset.arg));
    tryTo(() => fn(el.dataset.arg));
  });
  // 在輸入框按 Enter = 按旁邊的按鈕 / Enter in an input = press the button next to it
  const ENTER = { "tag-input": "jAddTag", "category-input": "addCategory", "budget-input": "saveBudget" };
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    // 教學中只有目標和教學卡片能用鍵盤按 / during the tutorial only the target and the card take keys
    if (state.tut !== null && !(ev.target.closest && ev.target.closest(".tut-ring, #tutorial"))) {
      ev.preventDefault(); ev.stopPropagation(); return;
    }
    // isComposing:注音 / 拼音選字時的 Enter 不算 / an Enter that only picks a character in a Chinese keyboard doesn't count
    if (ev.key !== "Enter" || ev.isComposing || state.shown !== top()) return;
    if (ev.target.matches("[role=link][data-act]")) ev.target.click();
    const name = ENTER[ev.target.id];
    if (name) tryTo(() => ACTIONS[name](top().name === "pick" ? "pick" : undefined));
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
      // 存不了也要重畫,把時間改回存好的那個 / redraw even if saving fails, to show the saved time again
      const at = top();
      await tryTo(() => setAndRender({ notifications: true, notify_time: ev.target.value })
        .catch(async (e) => { if (top() === at) await render(); throw e; }));
    }
    if (what === "avatarFile") {
      const file = ev.target.files[0];
      if (!file || !state.draft) return;
      if (file.size > MAX_PHOTO) return warn("photo_too_large");
      forgetPreview();
      // createObjectURL:不用上傳就能先在畫面上預覽照片 / preview the photo without uploading it yet
      Object.assign(state.draft, { avatar: "custom", preview: URL.createObjectURL(file) });
      state.file = file; state.dirty = true;
      if (top().name === "avatars") state.stack.pop();     // 帶著新照片回到個人資料 / back to the profile with the new photo
      return render();
    }
    if (what === "photoFile") {
      const file = ev.target.files[0];
      if (!file || !state.draft) return;
      if (file.size > MAX_PHOTO) return warn("photo_too_large");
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
    const at = top();
    render().then(() => { if (state.shown === at) view.classList.add(dx < 0 ? "slide-left" : "slide-right"); });
  }, { passive: true });
  view.addEventListener("animationend", (ev) => {
    if (ev.target === view) view.classList.remove("slide-left", "slide-right");
  });

  // ---------- 摸熊貓 / petting the panda ----------
  // 愛心和對話泡泡都放在 #panda-fx(蓋在畫面上的透明層),所以不會被卡片裁掉,也不會推動版面
  // Hearts and the speech bubble live in #panda-fx (a see-through layer over the app),
  // so no card clips them and the layout never moves
  const fx = () => $("#panda-fx");
  const pick = (lines) => lines[Math.floor(Math.random() * lines.length)];
  // 從某個元素冒出 n 顆愛心(往上飄、淡出;樣式在 style.css 的 .heart)
  // n hearts rise from an element and fade (look: .heart in style.css)
  function heartsFrom(el, n) {
    const box = fx();
    if (!box) return;
    const r = el.getBoundingClientRect();
    for (let i = 0; i < n; i++) {
      const h = document.createElement("span");
      h.className = "heart";
      h.style.left = `${r.left + r.width / 2}px`;
      h.style.top = `${r.top + r.height * 0.3}px`;
      h.style.setProperty("--dx", `${Math.round((Math.random() - 0.5) * (n > 1 ? 80 : 30))}px`);
      h.style.animationDelay = `${i * 70}ms`;
      h.addEventListener("animationend", () => h.remove());
      box.append(h);
    }
  }
  // 熊貓頭上的對話泡泡:一次只有一個,新的取代舊的;不超出 App 的寬度,約 2 秒後自己消失
  // The speech bubble above a panda: only one at a time (a new one replaces the old),
  // kept inside the app's width, gone after about 2 s
  let bubbleTimer;
  function bubble(panda, lines) {
    const box = fx();
    if (!box || !lines || !lines.length) return;
    $(".panda-bubble", box)?.remove();
    const b = document.createElement("div");
    b.className = "panda-bubble";
    b.textContent = pick(lines);
    box.append(b);
    const r = panda.getBoundingClientRect();
    const app = ($("#app") || document.documentElement).getBoundingClientRect();
    const w = b.offsetWidth, h = b.offsetHeight, cx = r.left + r.width / 2;
    const left = Math.min(Math.max(cx - w / 2, app.left + 8), app.right - w - 8);
    // 上面放不下就放到熊貓下面 / no room above → put it below the panda
    const below = r.top - h - 12 < app.top + 8;
    b.classList.toggle("below", below);
    b.style.left = `${left}px`;
    b.style.top = `${below ? r.bottom + 12 : r.top - h - 12}px`;
    b.style.setProperty("--tail", `${Math.min(Math.max(cx - left, 16), w - 16)}px`);
    clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => b.remove(), 2200);
  }
  // 重播熊貓的一個動畫(先拿掉舊的;讀 offsetWidth 強制重排,動畫才會從頭開始)
  // Replay one of the panda's animations (drop the old one; reading offsetWidth restarts it)
  const MOVES = ["boing", "react-roll", "react-giggle", "react-sway", "react-hug"];
  function play(panda, cls) {
    panda.classList.remove(...MOVES);
    void panda.offsetWidth;
    panda.classList.add(cls);
  }
  // 連續摸:每下彈一下 + 1 顆愛心;摸到 steps[0] 下開始 3 顆並說一句話;
  // 摸到 steps[1] 下有特別反應(react-…)、一大把愛心、再說一句,然後重新數。停 1.5 秒沒摸就重新數。
  // A petting streak: each tap = a bounce + 1 heart; from steps[0] taps on, 3 hearts and a line;
  // at steps[1] a special reaction (react-…), a burst of hearts and another line, then the count
  // starts over. 1.5 s without a tap also starts it over.
  const pet = { n: 0, timer: 0 };
  document.addEventListener("pointerdown", (ev) => {
    const panda = ev.target.closest && ev.target.closest(".panda");
    if (!panda) return;
    clearTimeout(pet.timer);
    pet.timer = setTimeout(() => (pet.n = 0), 1500);
    const p = state.panda || {};
    const [mid, max] = p.steps || [3, 8];
    pet.n++;
    if (pet.n >= max) {
      play(panda, `react-${p.react || "roll"}`);
      heartsFrom(panda, 7);
      bubble(panda, p.max);
      pet.n = 0;
      return;
    }
    play(panda, "boing");
    heartsFrom(panda, pet.n >= mid ? 3 : 1);
    if (pet.n === mid) bubble(panda, p.mid);
  });
  document.addEventListener("animationend", (ev) => {
    if (ev.target.classList.contains("panda")) ev.target.classList.remove(...MOVES);
  });

  // 搜尋:停止打字 0.2 秒後才請 Python 找,只更新結果那一塊
  // Search: wait until typing pauses for 0.2 s, then ask Python and refresh only the results
  // 只放最新那次的結果 / only the newest request's results are shown
  let searchTimer, searchNo = 0;
  async function search() {
    const no = ++searchNo;
    const { html } = await renderOn("searchResults", {});
    const box = $("#search-results");
    if (box && no === searchNo) box.innerHTML = html;
  }
  function bindSearch() {
    const input = $("#search-input");
    input.addEventListener("input", () => {
      ui.search = input.value; ui.searchLimit = HITS;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { if (top().name === "search") tryTo(search); }, 200);
    });
  }

  // ---------- 新手教學 / tutorial ----------
  // 教學 8 步:畫面變暗、目標發光;只有目標和教學卡片能點。點目標會真的做那件事,並算這一步做完。
  // 每一步的畫面和目標由 Python 決定(views/onboarding.py 的 TUTORIAL,放在 #tutorial 的 data-steps)。
  //   done = "tap":點目標就到下一步
  //   done = "open":目標打開另一個畫面 → 同一步的「裡面」階段,目標換成左上角的 ‹,點了回來 = 下一步
  // The 8 tutorial steps: the screen dims and the target glows; only the target and the card can
  // be tapped. Tapping the target really does its thing and counts as doing the step.
  // Python decides each step's screen and target (TUTORIAL in views/onboarding.py, on #tutorial's data-steps).
  //   done = "tap": tapping the target moves on
  //   done = "open": the target opens another screen → the same step's "inside" phase, whose target
  //                  is the ‹ at the top left; tapping it comes back = next step
  const TUT = JSON.parse($("#tutorial").dataset.steps);
  const BACK = "[data-act=back]";
  // busy = 正在換步驟(這時不理會再點一次,才不會跳兩步)
  // busy = a step change is in progress (taps are ignored meanwhile, so a double tap can't skip a step)
  let tutBusy = false;
  // 切到第 i 步的畫面(setRoot 會關掉打開的表單,不存)/ go to step i's screen (setRoot closes an open form, unsaved)
  function openStep(i) {
    setRoot(TUT[i].screen);
    return render();
  }
  // 到第 i 步;畫不出來(離線)就退回原本那一步,卡片和步驟才不會對不上(↻ 會重開那一步)
  // Go to step i; if it can't be drawn (offline), fall back to the step we were on so the card
  // and the step stay in sync (↻ then reopens that step)
  async function tutGo(i, inside = false) {
    const was = [state.tut, state.tutIn];
    state.tut = i; state.tutIn = inside;
    let r;
    try { r = await openStep(i); } catch (e) { showOffline(e); }
    if (r === undefined) [state.tut, state.tutIn] = was;
    return r;
  }
  // 離線畫面的 ↻(教學中):重開目前這一步的開頭 / the offline screen's ↻ during the tour: reopen the current step's start
  async function tutRetry() {
    if (tutBusy) return;
    tutBusy = true;
    try { await tutGo(state.tut); } finally { tutBusy = false; }
  }
  // 點了目標的按鈕:等它做完再往下走 / the target's button was tapped: wait for it, then move on
  async function tutAction(name, run) {
    if (tutBusy) return;
    tutBusy = true;
    const i = state.tut, inside = state.tutIn;
    try {
      // 在打開的畫面裡點 ‹:直接到下一步(換畫面時表單就關掉了,什麼都不存)
      // ‹ inside the opened screen: go straight to the next step (switching screens closes the form, nothing saved)
      if (inside && name === "back") return await tutNext(i);
      await run();
      // 「打開」的步驟:畫好新畫面時 showTutorial 已經換成「裡面」階段,這裡不用再做什麼
      // An "open" step: showTutorial already switched to the inside phase when the new screen was drawn
      if (state.tut !== i || TUT[i].done === "open") return;
      await tutNext(i);
    } catch (e) {
      // 失敗(例如離線)就留在這一步,並說一聲 / on failure (e.g. offline) stay on this step and say so
      await report(e).catch(() => {});
    } finally {
      tutBusy = false;
    }
  }
  // 點了沒有按鈕的目標(例如進度卡)/ a target without a button was tapped (e.g. the progress card)
  async function tutPlainTap() {
    if (tutBusy) return;
    tutBusy = true;
    try { await tutNext(state.tut); } finally { tutBusy = false; }
  }
  // 第 i 步做完:下一步,或最後一步做完就結束 / step i done: the next step, or the end after the last one
  const tutNext = (i) => (i < TUT.length - 1 ? tutGo(i + 1) : endTutorial(true));

  // 把目標框起來,並顯示教學卡片 / mark the target and show the tutorial card
  async function showTutorial() {
    const box = $("#tutorial");
    document.documentElement.classList.toggle("touring", state.tut !== null);
    view.querySelectorAll(".tut-ring").forEach((el) => el.classList.remove("tut-ring"));
    if (state.tut === null) { box.hidden = true; return; }
    const i = state.tut, step = TUT[i];
    // 「裡面」階段:目標是打開的畫面的 ‹;一般階段:這一步畫面上的目標
    // Inside phase: the target is the opened screen's ‹; otherwise the step's target on its screen
    // 「打開」的那一步已經在打開的畫面上 → 就是「裡面」階段 / an "open" step already on the opened screen → inside phase
    if (!state.tutIn && step.done === "open" && state.stack.length > 1) state.tutIn = true;
    let target = null;
    if (state.tutIn) target = top().name !== step.screen ? $(BACK, view) : null;
    else if (top().name === step.screen && state.stack.length === 1) target = $(step.target, view);
    if (target) { target.classList.add("tut-ring"); target.scrollIntoView({ block: "center", behavior: "smooth" }); }
    const html = (await renderOn("tutorial", { step: i, phase: state.tutIn ? "inside" : "tap" })).html;
    // 等回覆時教學可能已經換步或結束 / the tour may have moved on or ended while we waited
    if (state.tut !== i) return;
    box.innerHTML = html;
    box.hidden = false;
    followSpot();
  }

  // 教學中:不是點在目標或教學卡片上的點擊一律擋掉(capture = 比其他處理先收到);
  // 這也擋住程式送出的點擊,例如 Android 返回鍵按 ‹(只有 ‹ 是目標時才有用)
  // During the tutorial: block every click that isn't on the target or the card (capture = we get
  // it before any other handler); this also blocks scripted clicks such as the Android back key
  // pressing ‹ (which then only works when ‹ is the target).
  // 離線畫面的 ↻ 一定能點,才救得回來 / the offline screen's ↻ always works, so the tour can recover
  document.addEventListener("click", (ev) => {
    if (state.tut === null) return;
    const t = ev.target.closest ? ev.target : ev.target.parentElement;
    if (!t || t.closest("#tutorial, #modal-root, [data-act=retry]")) return;
    const ring = t.closest(".tut-ring");
    if (ring && !tutBusy) {
      // 目標自己有按鈕 → 交給一般的點擊處理(上面的 tutAction)
      // The target has buttons → leave it to the normal click handler (tutAction above)
      if (ring.matches("[data-act]") || $("[data-act]", ring)) return;
      tutPlainTap();
    }
    ev.preventDefault();
    ev.stopPropagation();
  }, true);

  // ---- 聚光燈:其他地方變暗,目標發光 / spotlight: the rest goes dark, the target glows ----
  // 教學中 html 有 .touring,CSS 讓 App 只剩目標(.tut-ring)和教學卡片能點
  // While touring, <html> has .touring and CSS leaves only the target (.tut-ring) and the card tappable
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
        // 卡片放在放得下、空間比較大的那一邊(下面要扣掉分頁列),才不會擋住目標
        // The card goes on a side where it fits, the roomier one (minus the tab bar below), so it doesn't cover the target
        const tabsTop = $("#tabs").getBoundingClientRect().top;
        const below = tabsTop - r.bottom, above = r.top - app.top;
        const room = card.offsetHeight + 14 + pad, onTop = above >= room && (below < room || above > below);
        card.classList.toggle("top", onTop);
        // 教學中不能自己捲,所以目標跑到分頁列下面或 App 上緣外面時,只捲需要的距離把它拉回來
        // (兩邊都放不下時,卡片放下面,也要捲到卡片蓋不到目標)
        // The user can't scroll during the tour, so when the target is below the tab bar or above the
        // app's top edge, scroll just the needed amount to bring it back (and when the card fits neither
        // side it sits below, so also scroll until the card no longer covers the target)
        const floor = onTop ? tabsTop : Math.min(tabsTop, card.getBoundingClientRect().top);
        const under = r.bottom + pad - floor, over = app.top - (r.top - pad);
        const sc = $("#scroller");
        if (over > 0) sc.scrollTop -= over;
        else if (under > 0) sc.scrollTop += Math.min(under, -over);
      }
      spotLoop = requestAnimationFrame(tick);
    };
    tick();
  }

  // 結束教學(completed = 做完 / 略過),記住已經看過 / end the tutorial (completed or skipped) and remember it
  async function endTutorial(completed) {
    state.tut = null; state.tutIn = false;
    spot.hidden = true;
    document.documentElement.classList.remove("touring");
    document.querySelectorAll(".tut-ring").forEach((el) => el.classList.remove("tut-ring"));
    $("#tutorial").hidden = true;
    await API.setSettings({ tutorial_done: true }).catch(() => {});
    setRoot(completed ? "tutorialDone" : "home");
    return render();
  }
  // 教學卡片上的按鈕:返回 / 略過 / 繼續(換步驟中不理會)
  // 返回:「裡面」階段 → 同一步的開頭;否則 → 上一步(第一步 → 結束)。繼續:兩個階段都到下一步
  // Buttons on the card: back / skip / next (ignored while a step change is in progress).
  // Back: inside phase → the start of the same step; otherwise → the previous step (first step → end).
  // Next: from either phase → the next step
  $("#tutorial").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-tut]");
    if (!b || tutBusy || state.tut === null) return;
    const i = state.tut, act = b.dataset.tut;
    tutBusy = true;
    try {
      if (act === "back") await (state.tutIn ? tutGo(i) : i > 0 ? tutGo(i - 1) : endTutorial(false));
      if (act === "skip") await endTutorial(false);
      if (act === "next") await tutNext(i);
    } finally {
      tutBusy = false;
    }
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
  // 載入畫面至少停 0.4 秒,才不會一閃而過(不再多等)
  // The loading screen stays at least 0.4 s so it doesn't just flash (no longer than that)
  async function start() {
    const minWait = new Promise((r) => setTimeout(r, 400));
    // 從通知或桌面小工具打開:?open=tasks:YYYY-MM-DD → 直接到那天的 Check List
    // Opened from a notification or the widget: ?open=tasks:YYYY-MM-DD → that day's Check List
    const open = new URLSearchParams(location.search).get("open") || "";
    const m = open.match(/^tasks(?::(\d{4}-\d{2}-\d{2}))?$/);
    if (m) { if (m[1]) ui.cl.date = m[1]; state.stack = [{ name: "tasks", params: {} }]; }
    const r = await render();
    if (r && r.needs_name) await tryTo(askName);
    else if (r && !r.tutorial_done) { state.stack = [{ name: "welcome", params: {} }]; await render(); }
    await minWait;
    $("#loading").hidden = true;
  }
  // 過了午夜:「今天」往前走,還停在舊的今天的日期跟著走;使用者自己選的日期不動
  // Past midnight: "today" moves on, and so does every date still on the old today; a date the user picked stays
  function rollDay() {
    const old = ui.day, now = API.today();
    if (now === old) return;
    ui.day = now;
    if (ui.cl.date === old) ui.cl.date = now;
    if (ui.ex.refDay === old) Object.assign(ui.ex, { refDay: now, limit: ROWS });
    if (ui.jr.day === old) ui.jr.day = now;
    if (ui.cal.sel === old) {
      ui.cal.sel = now;
      if (ui.cal.month === old.slice(0, 7)) ui.cal.month = now.slice(0, 7);
    }
  }
  // 自動重畫:回到 App 時(always,桌面小工具可能剛勾掉任務),或換了一天。
  // 正在做事就不畫(表單、教學、確認視窗、存檔、打字);換日的話之後再試
  // Redraw by itself: on coming back to the app (always: the widget may have just ticked a task) or on a
  // new day. Not while the user is busy (form, tour, pop-up, saving, typing); a new day is tried again later
  function wake(always) {
    rollDay();
    const free = state.tut === null && !saving.size && !$("#modal-root").innerHTML;
    if (free && (always || drawnDay !== ui.day)) refresh();
  }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") wake(true); });
  // persisted = 瀏覽器從記憶體拿回整頁(上一頁 / 下一頁)/ the browser brought the whole page back from memory
  window.addEventListener("pageshow", (ev) => wake(ev.persisted));
  window.addEventListener("focus", () => wake(false));
  setInterval(() => wake(false), 30000);
  start();
})();
