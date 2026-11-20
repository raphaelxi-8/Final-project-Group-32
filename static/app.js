/* Trackly on the phone: a thin helper. The screens themselves are drawn in Python
 * (views.py, via POST /ui/render). This file only remembers where you are, sends taps
 * and form input to the backend, shows the little "saved" bubble, and runs the tutorial.
 */
(function () {
  "use strict";
  const API = window.TracklyAPI;
  const $ = (s, r = document) => r.querySelector(s);
  const view = $("#view");
  const scroller = $("#scroller");
  const MAX_PHOTO = 8 * 1024 * 1024;

  const today = API.today();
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
  const top = () => state.stack[state.stack.length - 1];

  // ---------- talking to Python ----------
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
  const renderOn = (screen, params) => post("/ui/render", { screen, params, ui, draft: state.draft });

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
    const key = name + JSON.stringify(params || {});
    if (key !== state.lastScreen) { scroller.scrollTop = 0; state.lastScreen = key; }
    document.querySelectorAll("#tabs [data-tab]").forEach((b) =>
      b.dataset.tab === (r.tab || "home") ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
    if (name === "search") bindSearch();
    await showTutorial();
    return r;
  }
  function showOffline() {
    view.innerHTML = `<div class="screen state"><img class="panda" src="/static/img/panda-small.png" alt="">
      <h2>${state.strings.conn_error || "Can't reach Trackly"}</h2><p>python app.py</p>
      <button class="btn primary center" data-act="retry">↻</button></div>`;
  }

  // the little bubble at the top ("✓ 已新增任務")
  let toastTimer;
  function toast(key, vars = {}) {
    const el = $("#toast");
    let text = state.strings[key] || key;
    Object.entries(vars).forEach(([k, v]) => (text = text.replace(`{${k}}`, v)));
    el.innerHTML = `<span class="tick">✓</span>${text.replace(/[<>&]/g, "")}`;
    el.hidden = false;
    el.classList.remove("show"); void el.offsetWidth; el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.classList.remove("show"); setTimeout(() => (el.hidden = true), 250); }, 2200);
  }

  /** Save something; if the backend says no, show the design's "check again" screen. */
  async function save(fn) {
    try {
      return await fn();
    } catch (e) {
      if (e.status === 0) showOffline(); else go("error", { message: e.message });
      throw e;
    }
  }

  // ---------- navigation ----------
  function go(name, params = {}) { state.stack.push({ name, params }); return render(); }
  function setRoot(name) { state.stack = [{ name, params: {} }]; clearForm(); }
  function clearForm() { state.draft = null; state.file = null; state.dirty = false; }
  function guard(proceed, force) {
    if (!force && state.isForm && state.dirty && state.tut === null) {
      return modal("leave", () => { state.dirty = false; proceed(); });
    }
    proceed();
  }
  function tabTo(tab, force = false) { guard(() => { setRoot(tab); render(); }, force); }
  function back(force = false) {
    guard(() => {
      const wasForm = state.isForm;
      if (state.stack.length > 1) state.stack.pop(); else state.stack = [{ name: "home", params: {} }];
      if (wasForm) clearForm();
      render();
    }, force);
  }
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
  async function openForm(kind, screen, id) {
    const now = new Date();
    const extra = { now: `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`, from: top().name };
    state.draft = await post("/ui/draft", { kind, id: id ? +id : null, ui: { ...ui, ...extra } });
    state.file = null; state.dirty = false;
    return go(screen, id ? { id: +id } : {});
  }
  // Saving / deleting a record: Python (the form module in views/) does the work and replies
  // {root, ui, toast} = which tab to go back to (null = stay), ui changes, which bubble to show.
  async function follow(r) {
    if (r.root) setRoot(r.root);
    Object.entries(r.ui).forEach(([k, v]) => Object.assign(ui[k], v));
    await render();
    toast(...r.toast);
  }
  const submit = async (kind) =>
    follow(await save(() => post("/ui/submit", { kind, id: top().params.id ?? null, draft: state.draft, ui })));
  const DELETE_MODAL = { expense: "deleteExpense", task: "deleteTask", journal: "deleteJournal" };
  const remove = (kind, id, where) => modal(DELETE_MODAL[kind], () =>
    save(() => post("/ui/delete", { kind, id: +id, where })).then(follow).catch(() => {}));
  const settingsNow = async () => (await API.loadAll(ui.day)).settings;

  // ---------- what each button does ----------
  const ACTIONS = {
    back: () => back(),
    tab: (t) => tabTo(t),
    go: (name) => (name === "profile" ? openForm("profile", "profile") : go(name)),
    retry: () => render(),

    // home
    mood: async (m) => { await API.setMood(ui.day, m); render(); },
    homePeriod: () => {
      const order = ["day", "week", "month", "year"];
      ui.homePeriod = order[(order.indexOf(ui.homePeriod) + 1) % 4]; render();
    },
    changePhoto: async (id) => {
      await openForm("journal", "journalForm", id || null);
      go("photos");
    },
    openCalendar: (kind) => {
      const base = kind === "expense" ? ui.ex.refDay : ui.jr.day;
      ui.cal = { month: base.slice(0, 7), sel: base };
      go("calendar", { kind });
    },
    calMonth: (n) => {
      const [y, m] = ui.cal.month.split("-").map(Number);
      const d = new Date(y, m - 1 + +n, 1);
      ui.cal.month = API.today(d).slice(0, 7); render();
    },
    calPick: (ds) => { ui.cal.sel = ds; render(); },
    calOpen: (kind) => {
      if (kind === "expense") { ui.ex.refDay = ui.cal.sel; ui.ex.period = "day"; tabTo("expense"); }
      else { ui.jr.day = ui.cal.sel; tabTo("journal"); }
    },

    // check list
    toggleTask: async (id) => { await API.toggleTask(+id); render(); },
    clCat: (c) => { ui.cl.cat = c; render(); },
    clToggleDone: () => { ui.cl.showDone = !ui.cl.showDone; render(); },
    clDay: (n) => {
      const [y, m, d] = ui.cl.date.split("-").map(Number);
      ui.cl.date = API.today(new Date(y, m - 1, d + +n)); render();
    },
    newTask: () => openForm("task", "taskForm"),
    editTask: (id) => openForm("task", "taskForm", id),
    saveTask: async () => {
      const id = top().params.id;
      await save(() => (id ? API.updateTask(id, state.draft) : API.addTask(state.draft)));
      ui.cl.date = state.draft.date;
      setRoot("tasks"); await render(); toast(id ? "task_updated" : "task_added");
    },
    deleteTask: () => modal("deleteTask", async () => {
      await API.deleteTask(top().params.id); tabTo("tasks", true); toast("deleted");
    }),
    deleteTaskRow: (id) => modal("deleteTask", async () => { await API.deleteTask(+id); await render(); toast("deleted"); }),
    pick: (kind) => go("pick", { kind }),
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
    deleteExpense: () => remove("expense", top().params.id, "form"),
    deleteExpenseRow: (id) => remove("expense", id, "row"),
    saveBudget: async () => {
      await save(() => API.setSettings({ monthly_budget: $("#budget-input").value || 0 }));
      state.stack.pop(); await render(); toast("saved");
    },
    clearBudget: async () => { await API.setSettings({ monthly_budget: 0 }); state.stack.pop(); await render(); toast("saved"); },
    addCategory: async () => {
      const name = $("#category-input").value.trim();
      if (!name) return;
      const cats = (await settingsNow()).expense_categories;
      await save(() => API.setSettings({ expense_categories: [...cats, name] }));
      await render(); toast("saved");
    },
    removeCategory: async (name) => {
      const cats = (await settingsNow()).expense_categories.filter((c) => c !== name);
      await API.setSettings({ expense_categories: cats });
      if (ui.ex.cat === name) ui.ex.cat = "all";
      await render(); toast("deleted");
    },

    // journal
    jrDay: (ds) => { ui.jr.day = ds; render(); },
    newJournal: () => openForm("journal", "journalForm"),
    editJournal: (id) => openForm("journal", "journalForm", id),
    openJournal: (id) => go("journalDetail", { id: +id }),
    jMood: (m) => { state.draft.mood = m; state.dirty = true; render(); },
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
    removePhoto: () => {
      const d = state.draft;
      if (d.preview) URL.revokeObjectURL(d.preview);
      d.preview = ""; d.removePhoto = !!d.photoUrl; state.file = null; state.dirty = true;
      state.stack.pop(); render();
    },
    saveJournal: async () => {
      const d = state.draft, id = top().params.id;
      const payload = { date: d.date, mood: d.mood, title: d.title, body: d.body, tags: d.tags, photo: d.photo || "" };
      if (state.file) payload.photo_data = await API.fileToDataURL(state.file);
      else if (d.removePhoto) payload.remove_photo = true;
      await save(() => (id ? API.updateJournal(id, payload) : API.addJournal(payload)));
      if (d.preview) URL.revokeObjectURL(d.preview);
      ui.jr.day = d.date;
      setRoot("journal"); await render(); toast("journal_saved_toast");
    },
    deleteJournal: (id) => modal("deleteJournal", async () => {
      await API.deleteJournal(+id); tabTo("journal", true); toast("deleted");
    }),

    // settings
    openLanguage: () => go("language"),
    openNotif: () => go("notif"),
    openAbout: () => go("about"),
    openFont: () => go("fontSize"),
    openTheme: () => go("theme"),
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
      forgetPreview(); clearForm(); state.stack.pop(); await render(); toast("saved");
    },
    deleteAll: () => modal("deleteAll", async () => { await API.resetAll(); clearForm(); toast("deleted"); askName(); }),
    setupAvatar: (a) => { state.draft.avatar = a; render(); },
    saveName: async () => {
      const body = await profilePayload();
      const saved = await save(() => API.setSettings(body));
      forgetPreview();
      setRoot(saved.tutorial_done ? "home" : "welcome");
      render();
    },
    previewLoading: () => showLoading(1800),
    replayTutorial: () => tutGo(0),
    startTutorial: () => tutGo(0),
    skipTutorial: () => endTutorial(false),
    finishTutorialDone: () => { setRoot("home"); render(); },
  };

  /** Name + avatar; a newly picked photo is sent as avatar_data (Python saves it). */
  async function profilePayload() {
    const d = state.draft, body = { name: d.name };
    if (d.avatar === "custom" && state.file) body.avatar_data = await API.fileToDataURL(state.file);
    else if (d.avatar !== "custom" || !d.preview) body.avatar = d.avatar;
    return body;
  }
  function forgetPreview() {
    if (state.draft && state.draft.preview) URL.revokeObjectURL(state.draft.preview);
  }

  // ---------- events ----------
  document.addEventListener("click", (ev) => {
    const tabBtn = ev.target.closest("#tabs [data-tab]");
    if (tabBtn) {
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
    Promise.resolve(fn(el.dataset.arg)).then(() => tutAfter(name)).catch(() => {});
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    if (ev.target.matches("[role=link][data-act]")) ev.target.click();
    if (ev.target.id === "tag-input") ACTIONS.jAddTag();
    if (ev.target.id === "category-input") ACTIONS.addCategory().catch(() => {});
    if (ev.target.id === "budget-input") ACTIONS.saveBudget().catch(() => {});
  });
  view.addEventListener("input", (ev) => {
    const field = ev.target.dataset.bind;
    if (field && state.draft) { state.draft[field] = ev.target.value; state.dirty = true; }
  });
  view.addEventListener("change", async (ev) => {
    const what = ev.target.dataset.change;
    if (what === "clDate" && ev.target.value) { ui.cl.date = ev.target.value; render(); }
    if (what === "notifTime" && ev.target.value) {
      await API.setSettings({ notifications: true, notify_time: ev.target.value }).catch(() => {}); render();
    }
    if (what === "avatarFile") {
      const file = ev.target.files[0];
      if (!file) return;
      if (file.size > MAX_PHOTO) return toast("photo_too_large");
      forgetPreview();
      Object.assign(state.draft, { avatar: "custom", preview: URL.createObjectURL(file) });
      state.file = file; state.dirty = true;
      if (top().name === "avatars") state.stack.pop();     // back to the profile with the new photo
      return render();
    }
    if (what === "photoFile") {
      const file = ev.target.files[0];
      if (!file) return;
      if (file.size > MAX_PHOTO) return toast("photo_too_large");
      const d = state.draft;
      if (d.preview) URL.revokeObjectURL(d.preview);
      d.preview = URL.createObjectURL(file); d.removePhoto = false; state.file = file; state.dirty = true;
      render();
    }
  });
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

  // ---------- tutorial: 8 steps; each moves on by itself once you do it ----------
  // screen: where the step happens · target: what gets the outline · wait: the action that completes it
  const TUT = [
    { screen: "home", target: ".mood-row", wait: "mood" },
    { screen: "tasks", target: "[data-act=newTask]", wait: "newTask" },
    { screen: "taskForm", target: ".tut-name", wait: "saveTask" },
    { screen: "tasks", target: ".task-row:not(.done) .check, .task-row .check", wait: "toggleTask" },
    { screen: "expense", target: "[data-act=newExpense]", wait: "saveExpense" },
    { screen: "expense", target: ".periods [data-period=week]", wait: "exPeriod" },
    { screen: "journal", target: "[data-act=newJournal]", wait: "saveJournal" },
    { screen: "settings", target: ".theme-row .switch", wait: "toggleTheme" },
  ];
  async function openStep(i) {
    const step = TUT[i];
    if (top().name === step.screen) return render();
    if (step.screen === "taskForm") { setRoot("tasks"); return openForm("task", "taskForm"); }
    setRoot(step.screen);
    return render();
  }
  async function tutGo(i) { state.tut = i; await openStep(i); }
  /** Called after every button: if it was the step's action, go to the next step. */
  async function tutAfter(actName) {
    if (state.tut === null || TUT[state.tut].wait !== actName) return;
    if (state.tut === TUT.length - 1) return endTutorial(true);
    state.tut += 1;
    // stay on screens the action itself opened (e.g. the new-task form)
    if (state.isForm && TUT[state.tut].screen !== top().name) return showTutorial();
    await openStep(state.tut);
  }
  async function showTutorial() {
    const box = $("#tutorial");
    if (state.tut === null) { box.hidden = true; return; }
    const step = TUT[state.tut];
    const target = top().name === step.screen ? $(step.target, view) : null;
    if (target) { target.classList.add("tut-ring"); target.scrollIntoView({ block: "center", behavior: "smooth" }); }
    box.innerHTML = (await renderOn("tutorial", { step: state.tut })).html;
    box.hidden = false;
  }
  async function endTutorial(completed) {
    state.tut = null;
    $("#tutorial").hidden = true;
    await API.setSettings({ tutorial_done: true }).catch(() => {});
    setRoot(completed ? "tutorialDone" : "home");
    render();
  }
  $("#tutorial").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tut]");
    if (!b) return;
    const i = state.tut, act = b.dataset.tut;
    if (act === "back") i > 0 ? tutGo(i - 1) : endTutorial(false);
    if (act === "skip") endTutorial(false);
    if (act === "next") i < TUT.length - 1 ? tutGo(i + 1) : endTutorial(true);
    if (act === "hint") {
      const t = $(".tut-ring", view);
      if (t) { t.classList.remove("pulse"); void t.offsetWidth; t.classList.add("pulse"); }
    }
  });

  // ---------- start ----------
  function showLoading(ms) {
    const el = $("#loading");
    el.hidden = false;
    return new Promise((r) => setTimeout(() => { el.hidden = true; r(); }, ms));
  }
  /** First launch (or after deleting all data): pick your own name before anything else. */
  async function askName() {
    state.draft = await post("/ui/draft", { kind: "profile", ui });
    state.file = null; state.dirty = false;
    state.stack = [{ name: "nameSetup", params: {} }];
    return render();
  }
  async function start() {
    const minWait = new Promise((r) => setTimeout(r, 900));
    const r = await render();
    if (r && r.needs_name) await askName();
    else if (r && !r.tutorial_done) { state.stack = [{ name: "welcome", params: {} }]; await render(); }
    await minWait;
    $("#loading").hidden = true;
  }
  start();
})();
