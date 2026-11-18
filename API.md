# Trackly API guide (for the UI)

The backend is `app.py` + `db.py`. Start it with `python app.py` and it serves:

- the UI at `http://127.0.0.1:5050/` (the file `static/index.html`)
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
  "settings": { "notifications": true },
  "mood": "😊",
  "summary": {
    "day":   { "start": "2026-11-18", "end": "2026-11-18", "income": 0, "expense": 120, "total": -120 },
    "week":  { "start": "2026-11-16", "end": "2026-11-22", "income": 500, "expense": 120, "total": 380 },
    "month": { "start": "2026-11-01", "end": "2026-11-30", "income": 500, "expense": 120, "total": 380 }
  }
}
```

- Weeks run **Monday → Sunday**.
- `total` = income − expense (can be negative).

### Summary only — `GET /api/summary`

Same `summary` object as above (`{day, week, month}`), optional `?day=`.
Call it after adding / editing / deleting an expense to refresh the cards.

---

## Expenses & income

**Expense object**

```json
{ "id": 1, "title": "Lunch", "amount": 120.0, "category": "Food",
  "kind": "expense", "date": "2026-11-18", "note": "" }
```

| Field | Rules |
|---|---|
| `title` | required, max 60 characters |
| `amount` | number greater than 0 (always positive — use `kind` for income vs expense) |
| `category` | required, max 30 characters (free text, e.g. "Food") |
| `kind` | `"expense"` or `"income"` (default `"expense"`) |
| `date` | required date |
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
{ "id": 2, "date": "2026-11-18", "mood": "😊", "title": "Good day", "body": "Went hiking…",
  "photo": "🌄", "photo_url": "/photos/3f9c…e1.jpg" }
```

- `photo` is the **cover emoji** (the naming is historical). Show it when there is no picture.
- `photo_url` is the uploaded picture, or `""` if none. Use it directly: `<img src="${j.photo_url}">`.

**Fields you send**

| Field | Rules |
|---|---|
| `date` | required date |
| `mood` | required, an emoji (max 8 characters) |
| `title` | required, max 80 characters |
| `body` | required ("Your thoughts"), max 5000 characters |
| `photo` | optional cover emoji, max 8 characters |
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
{ "date": "2026-11-18", "mood": "😄" }
```

`mood` must be one of: `😄 😊 😌 😔 😴 🥰 🤔`. Response: `{"mood": "😄"}`.
Read it back through `GET /api/data?day=...` (`mood`, default `😊`).

---

## Settings — `PUT /api/settings`

```json
{ "notifications": false }
```

`notifications` must be `true` or `false`. Response: `{"notifications": false}`.

## Delete all data — `POST /api/reset`

Deletes every expense, task, journal (and their pictures), moods and settings. Response `{"ok": true}`.
Ask the user to confirm first, then call `GET /api/data` again to redraw the empty app.
