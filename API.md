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

- **Send JSON.** Every `POST` / `PUT` needs the header `Content-Type: application/json` and a JSON
  object as the body (`{}` if there is nothing to send); anything else is `400 "Invalid request"`.
  This also keeps other websites out: a page on another site can make your browser send a form or
  plain text to Trackly, but for `application/json` (and for any `PUT` / `DELETE`) the browser asks
  Trackly for permission first, and Trackly never gives it.
- **Dates** are `"YYYY-MM-DD"` (e.g. `"2026-11-18"`), exactly what `<input type="date">` gives you. From 2000 to 2100; expenses and journals at most a year ahead.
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
| `amount` | number, at least 0.01, kept to 2 decimals (always positive — use `kind` for income vs expense) |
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
| Add | `POST /api/tasks` | `201` + new task (`done: false`); `400` "New tasks can't be in the past" if `date` is before today (editing with PUT still accepts past dates) |
| Edit | `PUT /api/tasks/<id>` with all fields | updated task (does **not** change `done`) |
| Tick / untick | `POST /api/tasks/<id>/toggle` with `{}` | updated task with `done` flipped |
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
| `mood` | required: `happy`, `calm`, `tired` or `sad` (開心 / 平靜 / 疲倦 / 難過), or exactly one emoji such as `🥳` |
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

`mood` must be `happy`, `calm`, `tired` or `sad`, or exactly one emoji. Response: `{"mood": "happy"}`.
Read it back through `GET /api/data?day=...` (`mood`, `""` when not chosen yet).

---

## Settings — `GET /api/settings` and `PUT /api/settings`

`GET /api/settings` returns all settings (the same object as `settings` in `GET /api/data`, without
loading every record). `PUT`: send only the fields you want to change. Response: all settings.
To add or remove one category use `POST /ui/category` (below): sending a whole list can undo a change
made on another device at the same moment.

```json
{ "notifications": true, "notify_time": "20:00", "name": "", "avatar": "panda",
  "theme": "light", "language": "zh", "tutorial_done": false, "first_steps": null,
  "font_size": "standard", "monthly_budget": 0, "expense_categories": [], "category_looks": {} }
```

| Field | Values |
|---|---|
| `notifications` | `true` / `false` |
| `tutorial_done` | `true` once the first-steps list was finished or put away |
| `first_steps` | the first-steps list: `null` = not open, else what is ticked so far, with the id of the record it added (`0` = no record): `{ "mood": 0, "task": 12 }`. Opened and closed by `POST /ui/steps` |
| `notify_time` | time `"HH:MM"` |
| `name` | nickname, 1–20 characters. Starts empty: the app asks for it on first launch |
| `avatar` | `panda` or `photo` |
| `theme` | `light` or `dark` |
| `language` | `zh` or `en` |
| `font_size` | `small`, `standard` or `large` |
| `monthly_budget` | number ≥ 0 (NT$), kept to 2 decimals; `0` = no budget |
| `expense_categories` | your own expense categories: list of up to 8 names (max 20 characters, not Food/Transport/Shopping/Others) |
| `category_looks` | icon and colour of your own categories: `{ "expense_categories": { "Pets": { "icon": "dog", "color": "peach" } }, "task_categories": { } }` |

## Delete all data — `POST /api/reset`

Body: `{ "confirm": true }` (exactly `true`); without it the reply is `400` and nothing is deleted.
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
| `needs_welcome` | `true` for a new user who hasn't chosen on the `welcome` screen yet |
| `first_steps` | the first-steps list, as in the settings (`null` = not open) |
| `mood` | today's mood |
| `panda` | how the panda reacts to petting, from today's mood (see below) |
| `strings` | the few messages `app.js` shows itself (saved / deleted / photo too large) |

Screen names are the keys of `views.SCREENS` (`home`, `tasks`, `taskForm`, `expense`, `stats`, `calendar`,
`journal`, `journalForm`, `settings`, `nameSetup`, `welcome`, `error`, …), plus `modal` (`params.kind`)
and `tutorial` (one card of the guided tour: `params.step`, 0–16). The `ui` object carries the current filters and selected dates; anything
left out falls back to today / "all".

`panda` (built in `views/panda.py`, lines in `i18n.py`):

```json
{ "mood": "tired", "steps": [3, 8], "react": "sway",
  "mid": ["休息一下也沒關係", "..."], "max": ["我們一起休息吧", "..."] }
```

`mood` is `"happy" | "calm" | "tired" | "sad" | ""` (none picked). An emoji mood counts as the closest of
the four (`moods.feeling`), or `""` when it is in none of the groups. Tapping the panda this many times in a
row: from `steps[0]` on, a speech bubble with a line from `mid`; at exactly `steps[1]`, the special
animation named by `react` (`roll` happy, `giggle` calm or none, `sway` tired, `hug` sad) and a line
from `max`. Lines are in the current language.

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
{ "root": "expense", "ui": {}, "toast": ["expense_added", { "amount": "1,234.5" }],
  "cheer": { "line": "記帳好習慣！", "img": "/static/img/panda-small.png", "big": false } }
```

| Field | Meaning |
|---|---|
| `root` | tab to go back to; `null` = stay on the current screen (`"row"` deletes) |
| `ui` | changes to the `ui` object, per tab, e.g. `{ "cl": { "date": "2026-11-18" } }` |
| `toast` | `[key, args]`: which `strings` message to show, with its `{placeholders}` filled in |
| `cheer` | the panda's encouraging line after a save (picked at random, gentler when today's mood is tired / sad); `null` after a delete |

A `cheer` is `{ "line": text in the current language, "img": "/static/img/panda-small.png" or
"/static/img/panda-leaves.png", "big": true | false }`; `big` (with the leaves picture) is only the
"every task of the day is done" celebration below.

Errors are the same as the data routes: `400 {"error": ...}` for invalid input, `404` if the record is gone
(the app then turns the form into a new entry: the next save sends `id: null`).

## Ticking a task — `POST /ui/toggle`

`{ "id": 3, "ui": {...} }` ticks or unticks the task (like `POST /api/tasks/<id>/toggle`, which still works)
and replies:

```json
{ "task": { "id": 3, "done": true, "...": "..." },
  "cheer": { "line": "完成一件，好棒！", "img": "/static/img/panda-small.png", "big": false },
  "toast": ["task_done", {}] }
```

`task` is the saved task. When it became **done**, `cheer` is set and `toast` is `["task_done", {}]`; if
that made every task on its date done, `cheer.big` is `true` with `panda-leaves.png` and a celebration
line. When it was **unticked**, `cheer` and `toast` are `null`. A missing task is `404`, a bad id `400`.

## One round trip: change something and redraw — `"screen"` on `/ui/toggle`, `/ui/mood`, `/ui/settings`, `/ui/category`, `/ui/steps`

On a phone over Wi-Fi each request costs a network round trip, so the app sends the screen it wants
redrawn together with the change. These routes accept the optional fields of `POST /ui/render`:

```json
{ "screen": "tasks", "params": {}, "ui": {...}, "draft": null }
```

and then add the redrawn screen to their reply as **`view`** (exactly what `POST /ui/render` returns).
Without `screen` there is no `view` and the reply is as before. An unknown `screen` is `400` and
nothing is changed.

| Route | Body (besides the screen fields) | Reply (plus `view`) |
|---|---|---|
| `POST /ui/toggle` | `{ "id": 3 }` | as above: `{task, cheer, toast}` |
| `POST /ui/mood` | `{ "date": "2026-11-18", "mood": "happy" }` (like `POST /api/mood`) | `{ "mood": "happy" }` |
| `POST /ui/settings` | `{ "settings": { "theme": "dark" } }` (fields as in `PUT /api/settings`) | `{ "settings": { all settings } }` |
| `POST /ui/category` | `{ "key": "expense_categories", "add": "Pets", "icon": "dog", "color": "peach" }`, `{ "key": ..., "change": "Pets", "icon": ..., "color": ... }` or `{ "key": ..., "remove": "Pets" }` | `{ "settings": { all settings } }` |
| `POST /ui/steps` | `{ "do": "start" }` opens a fresh first-steps list, `"look"` ticks "choose your look" without changing it, `"close"` puts the list away, `"remove"` puts it away and deletes the task, expense and journal entry it added | `{ "first_steps": { "mood": 0 } }`, `null` once closed |

`/ui/category` adds, changes or removes **one** custom category; `key` is `expense_categories` or
`task_categories`. Send exactly one of `add` / `change` / `remove`. `icon` is a name from `ICONS` and `color` one
from `COLORS` (both in `categories.py`); `add` works without them, and `change` only changes the look. Adding follows the same rules as the setting
(`400` for a duplicate, an empty or too long name, or more than 8); removing a name that is already gone
is not an error. The server reads and saves the list in one step, so two devices adding at the same
moment both keep their category.
