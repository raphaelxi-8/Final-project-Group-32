/* Trackly API 連接器:每個後端功能一個函式(欄位見 API.md)。
 * 都回傳 Promise;失敗時丟出 ApiError,它的 .message 可以直接顯示給使用者。
 *
 * Trackly API connector.
 * Every backend call the UI needs, as one function each. See API.md for the fields.
 * All functions return a Promise. On failure they throw an ApiError whose
 * .message is a readable sentence you can show to the user as-is.
 *
 * Usage:  const data = await TracklyAPI.loadAll();
 *         await TracklyAPI.addExpense({ title, amount, category, kind, date, note });
 */
(function () {
  "use strict";

  // 自己的錯誤種類,多帶一個 HTTP 狀態碼 / our own error type that also carries the HTTP status
  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "ApiError";
      this.status = status;   // HTTP status, or 0 when the server could not be reached
    }
  }

  // 所有 API 呼叫都經過這裡:送出請求、讀 JSON、失敗就丟出 ApiError
  // Every API call goes through here: send the request, read the JSON, throw an ApiError on failure
  async function request(method, url, data) {
    let res;
    try {
      res = await fetch(url, {
        method,
        headers: data !== undefined ? { "Content-Type": "application/json" } : {},
        body: data !== undefined ? JSON.stringify(data) : undefined,
      });
    } catch (e) {
      throw new ApiError("Can't reach the server. Is python app.py running?", 0);
    }
    let json = null;
    try {
      json = await res.json();
    } catch (e) {
      /* not JSON (e.g. a crash page) */
    }
    if (!res.ok) {
      throw new ApiError((json && json.error) || `Something went wrong (${res.status})`, res.status);
    }
    return json;
  }

  // 有日期就加上 ?day=YYYY-MM-DD / add ?day=YYYY-MM-DD when a day is given
  const q = (day) => (day ? `?day=${encodeURIComponent(day)}` : "");

  /** 日期(預設今天)轉成 YYYY-MM-DD,用手機自己的時區
   *  A date (default: today) as YYYY-MM-DD in the phone's own time zone. */
  function today(d = new Date()) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }

  /** 把 <input type="file"> 選到的檔案轉成後端要的 data URL
   *  Turn a File from <input type="file"> into the data URL the backend expects. */
  function fileToDataURL(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new ApiError("Could not read that photo", 400));
      reader.readAsDataURL(file);
    });
  }

  // 放在 window 上,app.js 才用得到 / put on window so app.js can use it
  window.TracklyAPI = {
    ApiError,
    today,
    fileToDataURL,

    // 一次拿全部 / everything at once: {expenses, tasks, journals, settings, mood, summary}
    loadAll: (day) => request("GET", "/api/data" + q(day)),
    getSummary: (day) => request("GET", "/api/summary" + q(day)),

    // 支出與收入 / expenses & income
    addExpense: (e) => request("POST", "/api/expenses", e),
    updateExpense: (id, e) => request("PUT", `/api/expenses/${id}`, e),
    deleteExpense: (id) => request("DELETE", `/api/expenses/${id}`),

    // 待辦 / check list
    addTask: (t) => request("POST", "/api/tasks", t),
    updateTask: (id, t) => request("PUT", `/api/tasks/${id}`, t),
    toggleTask: (id) => request("POST", `/api/tasks/${id}/toggle`, {}),
    deleteTask: (id) => request("DELETE", `/api/tasks/${id}`),

    // 日記 / journal (j.photo_data = await fileToDataURL(file) to attach a picture)
    addJournal: (j) => request("POST", "/api/journals", j),
    updateJournal: (id, j) => request("PUT", `/api/journals/${id}`, j),
    deleteJournal: (id) => request("DELETE", `/api/journals/${id}`),

    // 心情、設定、重設 / mood, settings, reset
    setMood: (date, mood) => request("POST", "/api/mood", { date, mood }),
    // 只讀設定(不用整包 /api/data)/ just the settings (no need for all of /api/data)
    getSettings: () => request("GET", "/api/settings"),
    setSettings: (s) => request("PUT", "/api/settings", s),
    resetAll: () => request("POST", "/api/reset", { confirm: true }),

    MOODS: ["happy", "calm", "tired", "sad"],
  };
})();
