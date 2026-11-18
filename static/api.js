/* Trackly API connector.
 * Every backend call the UI needs, as one function each. See API.md for the fields.
 * All functions return a Promise. On failure they throw an ApiError whose
 * .message is a readable sentence you can show to the user as-is.
 *
 * Usage:  const data = await TracklyAPI.loadAll();
 *         await TracklyAPI.addExpense({ title, amount, category, kind, date, note });
 */
(function () {
  "use strict";

  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "ApiError";
      this.status = status;   // HTTP status, or 0 when the server could not be reached
    }
  }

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

  const q = (day) => (day ? `?day=${encodeURIComponent(day)}` : "");

  /** A date (default: today) as YYYY-MM-DD in the phone's own time zone. */
  function today(d = new Date()) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }

  /** Turn a File from <input type="file"> into the data URL the backend expects. */
  function fileToDataURL(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new ApiError("Could not read that photo", 0));
      reader.readAsDataURL(file);
    });
  }

  window.TracklyAPI = {
    ApiError,
    today,
    fileToDataURL,

    // everything at once: {expenses, tasks, journals, settings, mood, summary}
    loadAll: (day) => request("GET", "/api/data" + q(day)),
    getSummary: (day) => request("GET", "/api/summary" + q(day)),

    // expenses & income
    addExpense: (e) => request("POST", "/api/expenses", e),
    updateExpense: (id, e) => request("PUT", `/api/expenses/${id}`, e),
    deleteExpense: (id) => request("DELETE", `/api/expenses/${id}`),

    // check list
    addTask: (t) => request("POST", "/api/tasks", t),
    updateTask: (id, t) => request("PUT", `/api/tasks/${id}`, t),
    toggleTask: (id) => request("POST", `/api/tasks/${id}/toggle`),
    deleteTask: (id) => request("DELETE", `/api/tasks/${id}`),

    // journal (j.photo_data = await fileToDataURL(file) to attach a picture)
    addJournal: (j) => request("POST", "/api/journals", j),
    updateJournal: (id, j) => request("PUT", `/api/journals/${id}`, j),
    deleteJournal: (id) => request("DELETE", `/api/journals/${id}`),

    // mood, settings, reset
    setMood: (date, mood) => request("POST", "/api/mood", { date, mood }),
    setSettings: (s) => request("PUT", "/api/settings", s),
    resetAll: () => request("POST", "/api/reset"),

    MOODS: ["happy", "calm", "tired", "sad"],
  };
})();
