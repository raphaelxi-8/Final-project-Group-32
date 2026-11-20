# Trackly API guide

The backend is `app.py` (routes) + `db.py` (data) + `views.py` (screens) + `i18n.py` (text).
Start it with `python app.py` and it serves:

- the app at `http://127.0.0.1:5050/` (page frame built by `views.shell()`)
- the screens under `/ui/...` (HTML drawn in Python, see the end of this file)
- the JSON API under `/api/...`
- journal photos under `/photos/<file name>`

Because the UI is served by the same server, call the API with relative URLs
(`fetch("/api/data")`), no host name needed.

---

## General rules

- **Send JSON.** Every `POST` / `PUT` with data needs the header
  `Content-Type: application/json` and a JSON object as the body.
- **Dates** are `"YYYY-MM-DD"` (e.g. `"2026-11-18"`), exactly what `<input type="date">` gives you.
- **Times** are `"HH:MM"` 24-hour (e.g. `"09:30"`), what `<input type="time">` gives you. Optional — send `""` for no time.
- **Edits replace the whole item.** A `PUT` must include every field, not only the changed ones
  (easiest: send the whole form again).
- **Errors** always come back as JSON with a readable message you can show directly to the user:

| Status | When | Body |
|---|---|---|
| `400` | invalid input (missing title, bad amount, bad date…) | `{"error": "Amount must be greater than 0"}` |
| `404` | the item was already deleted | `{"error": "That item no longer exists"}` |
| `413` | upload bigger than 16 MB | `{"error": "Upload is too large"}` |

A helper that handles this for every call:

```js
async function api(method, url, data) {
  const res = await fetch(url, {
    method,
    headers: data ? { "Content-Type": "application/json" } : {},
    body: data ? JSON.stringify(data) : undefined,
  });
  const json = await res.json();
  if (!res.ok) throw new Error(json.error);   // show json.error as a toast / alert
  return json;
}

// usage
const all = await api("GET", "/api/data");
const exp = await api("POST", "/api/expenses", { title: "Lunch", amount: 120, category: "Food", kind: "expense", date: "2026-11-18", note: "" });
```

---

## Load everything — `GET /api/data`

Call this once when the app opens (and after "Delete all data").
Optional `?day=YYYY-MM-DD` chooses which day the mood and the summary are for (default: today).

```json
{
  "expenses": [ /* expense objects, newest date first */ ],
  "tasks":    [ /* task objects, oldest date first */ ],
  "journals": [ /* journal objects, newest date first */ ],
  "settings": { /* see Settings below */ },
  "mood": "happy",
  "summary": {
    "day":   { "start": "2026-11-18", "end": "2026-11-18", "income": 0, "expense": 120, "total": -120,
               "categories": { "Food": 120 }, "prev_expense": 60 },
    "week":  { ... }, "month": { ... }, "year": { ... }
  }
}
```

- Weeks run **Monday → Sunday**; `year` is Jan 1 → Dec 31.
- `total` = income − expense (can be negative).
- `categories` = expense total per category (income not included).
- `prev_expense` = expense total of the previous day / week / month / year (for "↓ 12% than yesterday").

### Summary only — `GET /api/summary`

Same `summary` object as above (`{day, week, month, year}`), optional `?day=`.
Call it after adding / editing / deleting an expense to refresh the cards.

---

## Expenses & income

**Expense object**

```json
{ "id": 1, "title": "Lunch", "amount": 120.0, "category": "Food",
  "kind": "expense", "date": "2026-11-18", "time": "12:30", "note": "" }
```

| Field | Rules |
|---|---|
| `title` | required, max 60 characters |
| `amount` | number greater than 0 (always positive — use `kind` for income vs expense) |
| `category` | required, max 30 characters (free text, e.g. "Food") |
| `kind` | `"expense"` or `"income"` (default `"expense"`) |
| `date` | required date |
| `time` | optional time (`""` for none); newest time is listed first |
| `note` | optional, max 200 characters |

| Action | Request | Response |
|---|---|---|
| Add | `POST /api/expenses` with the fields above | `201` + new expense object |
| Edit | `PUT /api/expenses/<id>` with **all** fields | updated expense object |
| Delete | `DELETE /api/expenses/<id>` | `{"ok": true}` |

> Amounts are decimals. When showing totals round them, e.g. `amount.toFixed(0)` or `toFixed(2)`.

---

## Check list (tasks)

**Task object**

```json
{ "id": 3, "title": "Study for exam", "date": "2026-11-18", "start": "09:00", "end": "11:00",
  "category": "School", "note": "", "done": false }
```

| Field | Rules |
|---|---|
| `title` | required, max 80 characters |
| `date` | required date |
| `start`, `end` | optional times; if both are given, `end` must be after `start` |
| `category` | required, max 30 characters |
| `note` | optional, max 300 characters |

| Action | Request | Response |
|---|---|---|
| Add | `POST /api/tasks` | `201` + new task (`done: false`) |
| Edit | `PUT /api/tasks/<id>` with all fields | updated task (does **not** change `done`) |
| Tick / untick | `POST /api/tasks/<id>/toggle` (no body) | updated task with `done` flipped |
| Delete | `DELETE /api/tasks/<id>` | `{"ok": true}` |

---

## Journal

**Journal object**

```json
{ "id": 2, "date": "2026-11-18", "mood": "happy", "title": "Good day", "body": "Went hiking…",
  "photo": "🌄", "tags": ["Study", "Coffee"], "photo_url": "/photos/3f9c…e1.jpg" }
```

- `photo` is the **cover emoji** (the naming is historical). Show it when there is no picture.
- `photo_url` is the uploaded picture, or `""` if none. Use it directly: `<img src="${j.photo_url}">`.

**Fields you send**

| Field | Rules |
|---|---|
| `date` | required date |
| `mood` | required: `happy`, `calm`, `tired` or `sad` (開心 / 平靜 / 疲倦 / 難過) |
| `title` | required, max 80 characters |
| `body` | required ("Your thoughts"), max 5000 characters |
| `photo` | optional cover emoji, max 8 characters |
| `tags` | optional list of up to 5 tags, each max 20 characters |
| `photo_data` | optional picture as a **data URL** (`data:image/jpeg;base64,...`); JPG, PNG, GIF or WEBP, max 8 MB |
| `remove_photo` | edit only: `true` removes the existing picture |

| Action | Request | Response |
|---|---|---|
| Add | `POST /api/journals` | `201` + new journal object |
| Edit | `PUT /api/journals/<id>` with all fields | updated journal object |
| Delete | `DELETE /api/journals/<id>` (also deletes the picture) | `{"ok": true}` |

On edit: leave `photo_data` out to **keep** the current picture, send a new `photo_data` to **replace** it,
or send `remove_photo: true` to **remove** it.

Turning a file input into `photo_data`:

```js
function readAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}
const photo_data = fileInput.files[0] ? await readAsDataURL(fileInput.files[0]) : undefined;
```

---

## Daily mood — `POST /api/mood`

```json
{ "date": "2026-11-18", "mood": "happy" }
```

`mood` must be `happy`, `calm`, `tired` or `sad`. Response: `{"mood": "happy"}`.
Read it back through `GET /api/data?day=...` (`mood`, `""` when not chosen yet).

---

## Settings — `PUT /api/settings`

Send only the fields you want to change. Response: all settings.

```json
{ "notifications": true, "notify_time": "20:00", "name": "", "avatar": "panda",
  "theme": "light", "language": "zh", "tutorial_done": false,
  "font_size": "standard", "monthly_budget": 0, "expense_categories": [] }
```

| Field | Values |
|---|---|
| `notifications`, `tutorial_done` | `true` / `false` |
| `notify_time` | time `"HH:MM"` |
| `name` | nickname, 1–20 characters. Starts empty: the app asks for it on first launch |
| `avatar` | `panda` or `photo` |
| `theme` | `light` or `dark` |
| `language` | `zh` or `en` |
| `font_size` | `small`, `standard` or `large` |
| `monthly_budget` | number ≥ 0 (NT$); `0` = no budget |
| `expense_categories` | your own expense categories: list of up to 8 names (max 20 characters, not Food/Transport/Shopping/Others) |

## Delete all data — `POST /api/reset`

Deletes every expense, task, journal (and their pictures), moods and settings — including the
name, so the app asks for it again. Response `{"ok": true}`. Ask the user to confirm first.

---

## Screens — `POST /ui/render` and `POST /ui/draft`

The screens are drawn in Python (`views.py`). `static/app.js` asks for one like this:

```json
{ "screen": "expense", "params": {},
  "ui": { "day": "2026-11-18", "ex": { "period": "week", "refDay": "2026-11-18", "cat": "all" } },
  "draft": null }
```

and gets back:

| Field | Meaning |
|---|---|
| `html` | the finished screen |
| `tab` | which bottom tab to highlight (`home`, `tasks`, `expense`, `journal`, `settings`) |
| `form` | `true` on screens with unsaved input (leaving asks "離開編輯畫面？") |
| `theme`, `lang`, `font` | current theme, language and font size |
| `needs_name` | `true` until the user has picked a name (show the `nameSetup` screen) |
| `tutorial_done` | `false` until the tutorial was finished or skipped (show `welcome`) |
| `mood` | today's mood |
| `strings` | the few messages `app.js` shows itself (saved / deleted / photo too large) |

Screen names are the keys of `views.SCREENS` (`home`, `tasks`, `taskForm`, `expense`, `stats`, `calendar`,
`journal`, `journalForm`, `settings`, `nameSetup`, `welcome`, `error`, …), plus `modal` (`params.kind`)
and `tutorial` (`params.step`, 0–7). The `ui` object carries the current filters and selected dates; anything
left out falls back to today / "all".

`POST /ui/draft` with `{ "kind": "task" | "expense" | "journal" | "profile", "id": 3, "ui": {...} }`
returns the starting values of a form (empty for new items, saved values when editing).

## Saving forms — `POST /ui/submit` and `POST /ui/delete`

The screens save through a **form module** (see `GLOSSARY.md`), which decides what is stored and what the app
does next. The kinds are `"expense"`, `"task"` and `"journal"`.

`POST /ui/submit` with `{ "kind": ..., "id": 3 | null, "draft": {...}, "ui": {...} }` saves the draft
(`id: null` = add). For a journal, the draft may also carry `photo_data` (a newly picked photo as a data URL);
otherwise `removePhoto: true` removes the photo, and neither keeps it.
`POST /ui/delete` with `{ "kind": ..., "id": 3, "where": "page" | "row" }` deletes: `"page"` = from the
record's own screen (edit form, journal detail), `"row"` = from a list row.
Both reply with what `app.js` should do next:

```json
{ "root": "expense", "ui": {}, "toast": ["expense_added", { "amount": "1,234.5" }] }
```

| Field | Meaning |
|---|---|
| `root` | tab to go back to; `null` = stay on the current screen (`"row"` deletes) |
| `ui` | changes to the `ui` object, per tab, e.g. `{ "cl": { "date": "2026-11-18" } }` |
| `toast` | `[key, args]`: which `strings` message to show, with its `{placeholders}` filled in |

Errors are the same as the data routes: `400 {"error": ...}` for invalid input, `404` if the record is gone.
