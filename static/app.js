/* Trackly 手機端的小幫手。畫面本身由 Python 畫(views/,透過 POST /ui/render)。
 * 這個檔案只負責:記住你在哪個畫面、把點擊與表單內容送給後端、顯示「已儲存」小提示、跑新手導覽。
 *
 * Trackly on the phone: a thin helper. The screens themselves are drawn in Python
 * (views/, via POST /ui/render). This file only remembers where you are, sends taps
 * and form input to the backend, shows the little "saved" bubble, and runs the guided tour.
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
  // rect(元素) = 它在螢幕上的位置。文字大小會放大 #view(style.css 的 zoom),但沒更新的 Android WebView(Chrome 128
  // 以前)說的位置沒有算進去,要乘回來,光圈和泡泡才會對準。真的量一個放大兩倍的方塊,就知道是不是這種
  // rect(element) = where it is on the screen. The text size zooms #view (zoom in style.css), but an Android WebView that
  // isn't updated (before Chrome 128) leaves that out of the positions it reports: put it back, or the light and the
  // bubbles miss. Really measuring a box zoomed to twice its size tells us if this is one of those
  const rect = (() => {
    const probe = document.createElement("div");
    probe.style.cssText = "position: absolute; width: 10px; zoom: 2";
    document.body.append(probe);
    const leftOut = probe.getBoundingClientRect().width < 15;
    probe.remove();
    return (el) => {
      const r = el.getBoundingClientRect(), z = (leftOut && view.contains(el) && +getComputedStyle(view).zoom) || 1;
      return new DOMRect(r.x * z, r.y * z, r.width * z, r.height * z);
    };
  })();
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
  //   ticks:  新手清單上的勾(Python 給的),null = 清單沒開 / the ticks on the first-steps list (from Python), null = it isn't open
  //   tut:    導覽在第幾步,null = 沒在導覽 / the guided tour's step, null = no tour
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
    ticks: null, tut: null, lastScreen: null,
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
    state.ticks = r.first_steps;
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
    // 導覽中先收起卡片,只留 ↻;連上後會再出現 / during the tour the card is put away, leaving ↻; it returns once connected
    $("#tutorial").hidden = true;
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
    toastTimer = setTimeout(() => { el.classList.remove("show"); toastTimer = setTimeout(() => (el.hidden = true), 250); }, big || mark === "!" ? 3200 : 2200);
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
  // 小字放在儲存按鈕上面;沒有儲存按鈕就放在「新增」輸入框下面,都沒有(或已經離開)就用頂端小提示;
  // 導覽中也用小提示,因為卡片會蓋住那行字
  // The line goes above the save button; without one, under the "add" input box; otherwise (or after leaving) a toast.
  // Also a toast during the tour, whose card would cover the line
  async function showInvalid(e, at) {
    const html = await invalidHtml(e);
    const actions = $(".form-actions", view), addRow = $(".tag-custom", view);
    if (top() !== at || state.tut !== null || !(actions || addRow)) return warn(plain(html));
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
  // 表單改過還沒存就要離開(leaving)→ 先問「離開編輯畫面?」
  // Leaving a changed, unsaved form → ask "Leave this screen?" first
  // 回傳 proceed 的結果(重畫的 promise),導覽才能等它畫完
  // Returns what proceed returns (the render promise) so the tour can wait for it
  function guard(proceed, leaving) {
    if (leaving && state.dirty) {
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
  // 瀏覽器的上一頁 = 畫面上的 ‹(和 trackly/android.py 的返回鍵一樣),表單才會先問、打的字才不會不見。
  // 做法:點過畫面後在瀏覽紀錄多放一格,按上一頁只會用掉那一格;沒有 ‹ 的畫面(分頁)就真的離開
  // The browser's Back = the screen's ‹ (like the back key in trackly/android.py), so a form asks first and
  // nothing typed is lost. How: after a tap, one extra step is put in the browser's history, and Back only
  // uses up that step; a screen without ‹ (a tab) is really left
  function holdBack() { if (!(history.state && history.state.trackly)) history.pushState({ trackly: true }, ""); }
  window.addEventListener("popstate", (ev) => {
    if (ev.state && ev.state.trackly) return;           // 按了「下一頁」回到那一格 / Forward, onto the extra step
    if ($("#modal-root").innerHTML) { holdBack(); return closeModal(); }
    const b = $("#tutorial:not([hidden]) [data-tut=back]") || $("#tutorial:not([hidden]) [data-tut=later]") || $("[data-act=back]", view);
    if (!b) return history.back();
    holdBack(); b.click();
  });
  // 重新整理或關掉分頁:表單改過還沒存,瀏覽器會先問 / reloading or closing the tab: the browser asks first if a form has unsaved changes
  window.addEventListener("beforeunload", (ev) => { if (state.dirty) ev.preventDefault(); });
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
    let r;
    try {
      r = await save(async () => {
        const extra = file ? { photo_data: await API.fileToDataURL(file) } : {};
        return post("/ui/submit", { kind, id: at.params.id ?? null, draft: { ...draft, ...extra }, ui });
      });
    } catch (e) {
      if (e.status !== 404 || !at.params.id || top() !== at) throw e;
      // 編輯的時候,那筆在別的地方被刪掉了:表單變成「新增」,打的字留著,再按一次儲存就好(舊照片也已經刪了)
      // The record was deleted elsewhere while being edited: the form becomes a new entry with the text kept,
      // so Save works the next time (its old photo is gone too)
      at.params = {}; state.dirty = true;
      if (draft.photoUrl) { draft.photoUrl = ""; draft.removePhoto = false; }
      await render();
      return warn("gone_save_again");
    }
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
    retry: () => render(),

    // home
    mood: (m) => once("mood", () => act("/ui/mood", { date: ui.day, mood: m })),
    // 「＋」:更多心情(kind = "home" / "journal")/ "＋": more moods (kind = "home" / "journal")
    moreMoods: (kind) => go("moodPick", { kind }),
    // 選了一個 emoji:首頁 → 存成今天的心情;日記 → 請 Python 檢查後放進草稿。然後回到原本的畫面
    // An emoji was picked: from Home it's saved as today's mood; from the journal form Python checks
    // it and it goes into the draft. Then back to the screen it was opened from
    setMood: (m) => once("setMoodNow", async () => {
      const at = top(), toDraft = at.params.kind === "journal";
      await save(() => (toDraft ? renderOn("moodPick", { ...at.params, typed: m }) : post("/ui/mood", { date: ui.day, mood: m })));
      if (toDraft && top() === at) { state.draft.mood = m; state.dirty = true; }
      return leave(at);
    }),
    typedMood: () => { const m = $("#mood-input").value.trim(); if (m) return ACTIONS.setMood(m); },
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
    // 打了不是數字的東西(300-)時 value 是空的,和沒填一樣:要看 badInput,不然預算會被清掉
    // For text that isn't a number (300-) value is empty, as if nothing was typed: without badInput the budget would be erased
    saveBudget: () => once("saveBudget", () => {
      const box = $("#budget-input");
      return setBudget(box.validity.badInput ? "?" : box.value || 0);
    }),
    clearBudget: () => once("clearBudget", () => setBudget(0)),
    // 管理類別的畫面:task = 任務類別,其他 = 支出類別 / the manage screen: task = task categories, else expense
    openCats: (kind) => go(kind === "task" ? "taskCategories" : "categories"),
    // 新增 / 編輯自己的類別:還沒存的選擇放在 ui.cat / add or edit your own category: unsaved choices are in ui.cat
    // from = "pick":從表單的類別清單新增 → 存好直接選它,回到表單
    // from = "pick": added from the form's category list → once saved it's picked, back to the form
    newCat: (from) => editCat({ from }),
    editCat: (edit) => editCat({ edit }),
    catIcon: (icon) => { ui.cat.icon = icon; return render(); },
    catColor: (color) => { ui.cat.color = color; return render(); },
    saveCat: () => once("saveCat", async () => {
      const at = top(), { edit, from } = at.params, name = edit || (ui.cat.name || "").trim();
      const chosen = (a) => $(`[data-act="${a}"][aria-pressed="true"]`, view).dataset.arg;
      await save(() => post("/ui/category", { key: catKey(), [edit ? "change" : "add"]: name, icon: chosen("catIcon"), color: chosen("catColor") }));
      if (from === "pick" && top() === at) { state.stack.pop(); ACTIONS.pickValue(name); } else await leave(at);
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
    // 第一次開啟存好名字後:新的使用者就去歡迎畫面 / after the first-launch name: the welcome screen for a new user
    saveName: () => once("saveName", async () => {
      const saved = await save(async () => API.setSettings(await profilePayload()));
      setRoot(saved.tutorial_done || saved.first_steps ? "home" : "welcome");
      return render();
    }),
    previewLoading: () => showLoading(1800),

    // 新手清單(歡迎畫面、Home 上的卡片、完成畫面、Settings)/ the first-steps list (welcome, Home's card, the last screen, Settings)
    startSteps: () => once("startSteps", () => openSteps(true)),
    lookAround: () => once("lookAround", () => openSteps(false)),
    replayTutorial: () => once("replayTutorial", () => openSteps(true)),
    firstStep: (item) => { state.tut = tutStart(item); return showTutorial(); },
    hideSteps: () => once("hideSteps", async () => { await act("/ui/steps", { do: "close" }); toast("steps_hidden"); }),
    seeSteps: () => { setRoot("tutorialDone"); return render(); },
    finishSteps: () => once("finishSteps", () => closeSteps("close")),
    removeSteps: () => modal("removeSteps", () => once("removeSteps", async () => { await closeSteps("remove"); toast("deleted"); })),
    // 點子:填進表單。日記的只是開頭,游標移到最後讓人接著寫;其他的已經完整,導覽停一下就往「儲存」走
    // An idea is filled into the form. A journal one is only an opening, so the cursor goes to its end to carry on;
    // the others are complete, so after a moment the tour moves on to Save
    idea: async (json) => {
      Object.assign(state.draft, JSON.parse(json)); state.dirty = true;
      await render();
      const body = $("[data-bind=body]", view), i = state.tut;
      if (body) { body.focus(); body.setSelectionRange(body.value.length, body.value.length); }
      else if (i !== null) setTimeout(() => { if (state.tut === i) tutDo(tutNext); }, 700);
    },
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
    const task = t.name === "taskCategories" || ["taskCategory", "task"].includes(t.params.kind);
    return task ? "task_categories" : "expense_categories";
  }
  // 打開「新增 / 編輯類別」畫面 / open the "add / edit category" screen
  function editCat(params) {
    const kind = catKey() === "task_categories" ? "task" : "expense";
    ui.cat = {};
    return go("catEdit", { ...params, kind });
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
  // 連點兩下時,第一下可能已經換了畫面:第二下碰到的是別的按鈕就不算(例如「完成」的位置換成了「開始使用」)
  // The first of two quick taps may already have changed the screen: the second doesn't count if it lands on a
  // different button (e.g. on Start using, where Done was a moment ago)
  let tap = {};
  window.addEventListener("click", (ev) => {
    if (ev.isTrusted) holdBack();
    if (!ev.detail || !ev.target.closest) return;       // 用鍵盤或程式按的 / pressed by a key or a script
    const { act, tab, tut, m } = (ev.target.closest("[data-act], [data-tab], [data-tut], [data-m]") || { dataset: {} }).dataset;
    const name = act || tab || tut || m, quick = ev.timeStamp - tap.at < 500;
    if (quick && tap.name && name !== tap.name && Math.hypot(ev.clientX - tap.x, ev.clientY - tap.y) < 30) {
      ev.preventDefault(); ev.stopPropagation(); return;
    }
    tap = { name, at: ev.timeStamp, x: ev.clientX, y: ev.clientY };
  }, true);
  // 整個頁面只有一個點擊處理:找到被點的 data-act 按鈕,執行 ACTIONS 裡的函式
  // One click handler for the whole page ("event delegation"): find the tapped
  // data-act button and run its ACTIONS function. This works even for HTML that
  // Python sends later, because the listener sits on the document.
  document.addEventListener("click", (ev) => {
    const tabBtn = ev.target.closest("#tabs [data-tab]");
    if (tabBtn) {
      // 第一次開啟的畫面沒有分頁列(見 style.css);導覽中的點擊由下面的導覽處理
      // The first-launch screens have no tab bar (see style.css); taps during the tour are handled by the tour below
      if (state.tut === null) tryTo(() => tabTo(tabBtn.dataset.tab));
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
    // 導覽中點亮著的按鈕:真的執行,做完就到下一步(離線畫面的 ↻ 不算)
    // During the tour a lit button really runs, then on to the next step (the offline screen's ↻ isn't one)
    if (state.tut !== null && TUT[state.tut].done === "tap" && el.closest(".tut-ring")) return tutDo((i) => tutAct(i, () => fn(el.dataset.arg)));
    tryTo(() => fn(el.dataset.arg));
  });
  // 在輸入框按 Enter = 按旁邊的按鈕 / Enter in an input = press the button next to it
  const ENTER = { "tag-input": "jAddTag", "cat-name": "saveCat", "budget-input": "saveBudget" };
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    // 導覽中只有亮著的地方、卡片和離線的 ↻ 能用鍵盤按 / during the tour only what's lit, the card and the offline ↻ take keys
    if (state.tut !== null && !(ev.target.closest && ev.target.closest(".tut-ring, #tutorial, [data-act=retry]"))) {
      ev.preventDefault(); ev.stopPropagation(); return;
    }
    // isComposing:注音 / 拼音選字時的 Enter 不算 / an Enter that only picks a character in a Chinese keyboard doesn't count
    if (ev.key !== "Enter" || ev.isComposing || state.shown !== top()) return;
    // 導覽中在欄位按 Enter = 「下一步」/ Enter in a field during the tour = Next
    if (state.tut !== null && ev.target.matches("input[data-bind]")) { ev.preventDefault(); return tutDo(tutNext); }
    if (ev.target.matches("[role=link][data-act]")) ev.target.click();
    const name = ENTER[ev.target.id];
    if (name) tryTo(() => ACTIONS[name]());
  });
  // 打字時:data-bind="欄位" 的輸入框內容即時寫進草稿
  // While typing: inputs with data-bind="field" are copied into the draft right away
  view.addEventListener("input", (ev) => {
    const field = ev.target.dataset.bind;
    if (field && state.draft) { state.draft[field] = ev.target.value; state.dirty = true; }
    // 自己打字時點子先收起來,才不會一點就蓋掉;清空了再出現 / the ideas step aside while the user's own text is in, back once it's cleared
    const ideas = $(".ideas", view);
    if (ideas) ideas.hidden = [...view.querySelectorAll(".tut-fields [data-bind]")].some((el) => el.value.trim());
    tutReady();
    // 新類別的名字:預覽和字數跟著變 / a new category's name: the preview and the counter follow along
    if (ev.target.id === "cat-name") {
      const name = ui.cat.name = ev.target.value, shown = $("#cat-preview");
      shown.textContent = name.trim() || shown.dataset.empty;
      $("#cat-count").textContent = [...name].length;
    }
  });
  // 手機鍵盤打開後畫面變矮(Android App):正在打字的欄位還是要看得到
  // The phone's keyboard makes the page shorter (Android app): the field being typed in must stay in sight
  window.addEventListener("resize", () => {
    const box = document.activeElement;
    if (view.contains(box) && box.matches(BOXES)) box.scrollIntoView({ block: "nearest" });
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
  // 順序和底部分頁一樣;只在五個主分頁上有效(表單、導覽、確認視窗裡不行)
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
    const r = rect(el);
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
    const r = rect(panda);
    const app = rect($("#app") || document.documentElement);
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

  // ---------- 新手清單與導覽 / the first-steps list and its guided tour ----------
  // 開一張新的清單,回到 Home;guide = 從第一件事開始帶著做 / open a fresh list on Home; guide = lead through it from the first thing
  async function openSteps(guide) {
    state.ticks = (await post("/ui/steps", { do: "start" })).first_steps;
    setRoot("home");
    if (guide) state.tut = tutStart(TUT[0].item);
    return render();
  }
  // 收起清單("remove" = 剛剛新增的也刪掉),回到 Home / put the list away ("remove" also deletes what was just added) and go Home
  async function closeSteps(how) {
    await post("/ui/steps", { do: how });
    setRoot("home");
    return render();
  }

  // 導覽一次只亮一個地方(.tut-ring),小卡片指著它。每一步由 Python 決定(views/onboarding.py 的 TUTORIAL,
  // 放在 #tutorial 的 data-steps);哪些事做好了也是 Python 說的(state.ticks)。
  // The tour lights one thing at a time (.tut-ring) and a small card points at it. Python decides the steps
  // (TUTORIAL in views/onboarding.py, on #tutorial's data-steps) and also says what is done (state.ticks).
  const TUT = JSON.parse($("#tutorial").dataset.steps);
  // 換步驟時不理會再點一次,才不會跳兩步;失敗(例如離線)就留在這一步並說一聲
  // Taps during a step change are ignored, so a double tap can't skip a step; on failure (e.g. offline) stay and say so
  let tutBusy = false;
  async function tutDo(fn) {
    if (tutBusy || state.tut === null) return;
    tutBusy = true;
    try { await fn(state.tut); } catch (e) { await report(e).catch(() => {}); } finally { tutBusy = false; }
  }
  // 一件事從哪一步開始:它的分頁;已經在那裡就跳過。先清掉篩選,新增的東西才看得到
  // Where a thing starts: at its tab, skipped if we're already there. Filters are cleared first, so what's added shows up
  function tutStart(item) {
    Object.assign(ui.cl, { date: ui.day, cat: "all", showDone: true });
    Object.assign(ui.ex, { period: "day", refDay: ui.day, cat: "all", limit: ROWS });
    ui.jr.day = ui.day;
    const i = TUT.findIndex((s) => s.item === item);
    return $(TUT[i].target).dataset.tab === top().name ? i + 1 : i;
  }
  // 第 i 步之後:同一件事的下一步;做完了就換第一件還沒做的;都做好了 = null
  // After step i: the same thing's next step; when it's over, the first thing not done yet; all done = null
  function tutAfter(i) {
    const { item } = TUT[i];
    if (TUT[i + 1] && TUT[i + 1].item === item) return i + 1;
    const next = TUT.findIndex((s) => s.item !== item && !(s.item in state.ticks));
    return next < 0 ? null : next;
  }
  function tutGo(i) {
    if (i !== null) { state.tut = i; return showTutorial(); }
    state.tut = null;
    setRoot("tutorialDone");
    return render();
  }
  // 真的執行亮著的按鈕(run)。先換步驟:按鈕會重畫畫面,畫好時亮的就是下一個地方;沒成功(離線、名稱空白…)就退回來
  // Really run the lit button. The step moves first: the button redraws the screen, and then the next thing is already
  // lit. If it didn't work (offline, empty name…) the step goes back
  async function tutAct(i, run) {
    const next = tutAfter(i);
    if (next !== null) state.tut = next;
    try { await run(); } catch (e) { state.tut = i; light(); throw e; }
    if (next === null) return tutGo(null);
  }
  // 卡片上的三個按鈕。還有欄位沒填,「下一步」就把游標放過去;外觀沒有改也算做好了(就是喜歡現在這樣)
  // The card's three buttons. Next puts the cursor in a field that is still empty, if there is one; leaving the look as
  // it is counts as done too (they like it this way)
  async function tutNext(i) {
    const empty = TUT[i].done === "fill" && tutEmpty();
    if (empty) return empty.focus();
    if (TUT[i].item === "look" && !("look" in state.ticks)) state.ticks = (await post("/ui/steps", { do: "look" })).first_steps;
    return tutGo(tutAfter(i));
  }
  const tutBack = (i) => tutGo(i - 1);
  const tutLater = () => { state.tut = null; toast("steps_later"); return showTutorial(); };
  $("#tutorial").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tut]");
    if (b) tutDo({ next: tutNext, back: tutBack, later: tutLater }[b.dataset.tut]);
    else if (ev.target.closest(".tap-hint")) nudge();
  });
  // 按了別的地方:光圈跳一下,讓人看到該按哪裡 / something else was pressed: the light hops, to show what to press
  function nudge() { spot.classList.remove("nudge"); void spot.offsetWidth; spot.classList.add("nudge"); }
  // 亮著的欄位裡第一個還沒填的;有的話「下一步」是灰的 / the first lit field still empty; while there is one, Next is grey
  const tutEmpty = () => [...view.querySelectorAll(".tut-ring [data-bind]")].find((el) => (el.type === "number" ? !(+el.value > 0) : !el.value.trim()));
  function tutReady() {
    const next = $("#tutorial [data-tut=next]");
    if (next && state.tut !== null && TUT[state.tut].done === "fill") next.setAttribute("aria-disabled", !!tutEmpty());
  }

  // 把目標亮起來,並顯示卡片(每次畫好畫面都會呼叫)/ light up the target and show the card (called after every redraw)
  function light() {
    document.querySelectorAll(".tut-ring").forEach((el) => el.classList.remove("tut-ring"));
    const target = state.tut === null ? null : $(TUT[state.tut].target.replace("{id}", state.ticks.task));
    if (!target) return null;
    target.classList.add("tut-ring");
    if (view.contains(target)) {
      target.scrollIntoView({ block: "center" });
      // 放不下的高目標先看到上面 / one too tall for the space shows its top first
      scroller.scrollTop += Math.min(rect(target).top - 10 - rect($(".brand-header")).bottom, 0);
    }
    // 亮框的圓角跟著目標 / the lit frame follows the target's own rounded corners
    spot.style.borderRadius = Math.max(parseFloat(getComputedStyle(target).borderTopLeftRadius) || 0, 12) + 4 + "px";
    return target;
  }
  async function showTutorial() {
    if (!state.ticks) state.tut = null;         // 清單被收起來了,例如在另一支手機上 / the list was put away, e.g. on another phone
    const box = $("#tutorial"), i = state.tut;
    document.documentElement.classList.toggle("touring", i !== null);
    const target = light();
    if (i === null) { box.hidden = true; return; }
    if ($(".offline", view)) return;            // 連不上的畫面只有 ↻ / the "can't reach" screen only has ↻
    const { html } = await renderOn("tutorial", { step: i, lost: !target });
    // 等回覆時導覽可能已經換步或結束 / the tour may have moved on or ended while we waited
    if (state.tut !== i) return;
    box.innerHTML = html;
    box.hidden = false;
    tutReady();
    // 用鍵盤的人:游標直接到「下一步」或亮著的地方 / keyboard users: focus lands on Next, or on what's lit
    ($("[data-tut=next]:not([aria-disabled=true])", box) || target || box).focus({ preventScroll: true });
    followSpot();
  }

  // 導覽中其他地方都不能點(capture = 比其他處理先收到)。亮著的按鈕、欄位和開關是真的,交給一般的處理;
  // 亮著的分頁在這裡換。離線畫面的 ↻ 一定能點
  // During the tour nothing else can be tapped (capture = we get the click first). Lit buttons, fields and switches are
  // real and go to the normal handlers; a lit tab is changed right here. The offline screen's ↻ always works
  document.addEventListener("click", (ev) => {
    if (state.tut === null) return;
    const t = ev.target.closest ? ev.target : ev.target.parentElement;
    if (!t || t.closest("#tutorial, #modal-root, [data-act=retry]")) return;
    const ring = t.closest(".tut-ring"), { done } = TUT[state.tut];
    if (ring && !tutBusy && (done === "fill" || done === "try" || (done === "tap" && t.closest("#view [data-act]")))) return;
    ev.preventDefault();
    ev.stopPropagation();
    if (ring && done === "tab") tutDo((i) => tutAct(i, () => tabTo(ring.dataset.tab)));
    else if (!ring) nudge();
  }, true);

  // ---- 聚光燈和卡片的位置 / where the spotlight and the card go ----
  // 每一格畫面都對齊目標(捲動、重畫、轉向後也跟得上)/ lined up every frame (keeps up with scrolling, redraws, rotation)
  const spot = $("#tut-spot"), touch = matchMedia("(pointer: coarse)");
  spot.addEventListener("animationend", () => spot.classList.remove("nudge"));
  let spotLoop = 0;
  function followSpot() {
    cancelAnimationFrame(spotLoop);
    const tick = () => {
      const el = $(".tut-ring"), card = $("#tutorial"), tabs = $("#tabs");
      if (state.tut === null || !el || card.hidden) { spot.hidden = true; return; }
      // #app 有 transform,所以 fixed 是相對 #app 的框 / #app has a transform, so "fixed" is relative to its frame
      const app = rect($("#app")), r = rect(el), pad = TUT[state.tut].done === "fill" ? 10 : 5, gap = 14;
      const left = r.left - app.left, top = r.top - app.top, bottom = r.bottom - app.top;
      Object.assign(spot.style, { left: left - pad + "px", top: top - pad + "px",
        width: r.width + pad * 2 + "px", height: r.height + pad * 2 + "px" });
      spot.hidden = false;
      // 在手機上打字時鍵盤佔掉下半部:卡片縮成一條,只留按鈕。seen = 鍵盤上面還看得到的高度
      // While typing on a phone the keyboard takes the lower half: the card shrinks to one bar with just its buttons.
      // seen = the height still visible above the keyboard
      const typing = touch.matches && el.contains(document.activeElement) && document.activeElement.matches(BOXES);
      card.classList.toggle("mini", typing);
      const vv = window.visualViewport, seen = Math.min(app.height, vv ? vv.offsetTop + vv.height - app.top : app.height);
      // 卡片放哪裡,由好到差:目標下面 → 目標上面(標題圖那裡會出現提示,先讓開)→ 下面但蓋住變暗的分頁列 →
      // 上面但蓋住標題圖 → 比較空的那邊。打字時貼著鍵盤,除非正在打的那一格就在那裡
      // Where the card goes, best first: under the target → above it (clear of the banner, where messages pop up) →
      // under it, over the dimmed tab bar → above it, over the banner → the side with more room.
      // While typing it sits on the keyboard, unless the field being typed in is right there
      const w = card.offsetWidth, h = card.offsetHeight, mid = left + r.width / 2;
      const head = rect($(".brand-header")).bottom - app.top, tabsTop = rect(tabs).top - app.top;
      const under = bottom + pad + gap, above = top - pad - gap - h, fits = (end) => under + h + 8 <= Math.min(end, seen);
      const up = tabs.contains(el) || (typing
        ? !fits(seen) && rect(document.activeElement).bottom - app.top > seen - h - 16
        : !fits(tabsTop) && (above >= head || (!fits(seen) && (above >= 8 || top > seen - bottom))));
      // 左右盡量對齊目標,但整張卡片都要看得到;箭頭指著目標的中間
      // It lines up with the target as far as the screen's edges allow (the whole card stays visible); the arrow points at the target's middle
      const y = Math.max(Math.min(up ? above : under, seen - h - 8), 8);
      const x = Math.min(Math.max(mid - w / 2, 14), app.width - w - 14);
      Object.assign(card.style, { left: x + "px", top: y + "px" });
      card.style.setProperty("--arrow", mid - x + "px");
      card.classList.toggle("up", up);
      // 目標躲在標題圖或分頁列後面、或卡片沒有好位置,就捲一下(打字時瀏覽器自己會捲);放不下的高目標從上面開始,可以自己往下捲
      // Scroll a bit if the target hides behind the banner or the tab bar, or the card has no good spot (while typing the
      // browser scrolls by itself). A target too tall for the space starts at its top and can be scrolled by hand
      if (view.contains(el) && !typing) {
        const over = top - pad - head, end = bottom + pad - tabsTop, low = fits(tabsTop) || above >= head ? end : under + h + 8 - tabsTop;
        if (over < 0) scroller.scrollTop += Math.max(over, Math.min(end, 0));
        else if (low > 0) scroller.scrollTop += Math.min(low, over);
      }
      spotLoop = requestAnimationFrame(tick);
    };
    tick();
  }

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
  // App 開啟:畫首頁;第一次用就先輸入名字,再到歡迎畫面
  // App start: draw Home; first use → ask for a name, then the welcome screen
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
    else if (r && r.needs_welcome) { state.stack = [{ name: "welcome", params: {} }]; await render(); }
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
  // 正在做事就不畫(表單、導覽、確認視窗、存檔、打字);換日的話之後再試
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
