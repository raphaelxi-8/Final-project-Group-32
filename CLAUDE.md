# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Trackly is a mobile-first to-do / expense / journal app (a school final project). Flask + SQLite backend, and **Python also renders every screen** — the browser only runs a thin JS helper. The look follows the team's Figma design ("Trackly 設計圖"). README.md is bilingual (繁中 + English); code comments are mostly Chinese.

**Hard constraint:** the repo must stay ≥50% Python on GitHub's language bar. Put UI/screen logic in the `views/` package, not in `static/app.js`. Keep JS limited to state, event wiring and fetch calls.

## Commands

```
pip install -r requirements.txt          # Flask
pip install -r requirements-dev.txt      # pytest
python app.py                            # serves on port 5050 (host 0.0.0.0, see app.py bottom)
python -m pytest                         # all tests
python -m pytest tests/test_views.py::test_home_shows_today   # single test
python -m pytest -k expense              # by keyword
```

No linter or build step. CSS changes need only a browser refresh; Python changes need a server restart (debug is off).

`.claude/launch.json` defines a `trackly-test` preview config on port 5051 that points `TRACKLY_DB` / `TRACKLY_PHOTOS` at a scratch location, so previews don't touch the real `trackly.db`.

## Architecture

Request flow for a screen:

1. `static/app.js` keeps all client UI state (`state.stack` of `{name, params}`, plus `state.ui` with per-tab state: `cl` checklist, `ex` expense, `jr` journal, `cal` calendar, `day`, `homePeriod`, `search`) and the current form `draft`.
2. It POSTs `{screen, params, ui, draft}` to `/ui/render`.
3. `views.render()` builds a `Ctx` (validates/defaults the `ui` dict, lazily loads settings / mood / `data`, creates a `Translator` for the saved language), looks up the screen in `views.SCREENS` (filled by the `@screen` decorator), and returns JSON: `html`, `tab`, `form`, `theme`, `font`, `lang`, `tutorial_done`, `needs_name`, `mood`, and `strings` (the `CLIENT_STRINGS` toast texts the JS needs).
4. JS injects `html` into `#view`. Buttons in the generated HTML carry `data-act="name"` (and an arg); a delegated click handler calls `ACTIONS[name]` in `app.js`, which either mutates `state.ui` and re-renders, or calls the JSON API via `static/api.js` (`window.TracklyAPI`) and re-renders.

`views/` has one module per tab (`home`, `checklist`, `expense`, `journal`, `settings`, plus `onboarding` for welcome/name/tutorial/error/modal and `pickers` for the shared category picker and calendar). Shared helpers, `Ctx` and the `@screen` registry live in `views/ui.py`; `views/__init__.py` holds `render`, `shell`, `initial_draft` and imports every tab module so their screens register.

So adding a screen means: a function `(c, p) -> html` in the tab's module decorated with `@screen("name", tab="expense", form=True)` (`tab` = highlighted bottom tab, `form` = has unsaved-changes guard), any new strings in `i18n.py`, and any new `data-act` handlers in `ACTIONS`. A screen validates its own params (raise `ValueError`). `tests/test_views.py::test_every_screen_renders` picks up every registered screen automatically in both languages — only add an entry to its `PARAMS` dict if the screen needs params.

Category rules (task / expense / income lists, "unknown counts as Others", custom expense categories) live in `categories.py`; `Ctx.cats` is the user's `ExpenseCategories`. Views keep only icons and colours.

Other pieces:
- `views.shell()` returns the outer page (`GET /`): tab bar, modal/tutorial/toast containers. Modals (`MODALS`) and tutorial cards (`TUTORIAL_STEPS = 8`; step targets defined in `TUT` in `app.js`; the tutorial is a show-only tour: `html.touring` makes the app untappable and `#tut-spot` dims everything but the target, only the card's Back/Skip/Next work) are ordinary registered screens `"modal"` / `"tutorial"`, rendered via the same `/ui/render` endpoint.
- `/ui/draft` → `views.initial_draft()` seeds add/edit forms.
- **Form modules** (`GLOSSARY.md`): a record type's draft, payload, save, delete and post-save step live in one `Form` subclass in its tab module, registered with `@form` (base class + `FORMS` in `views/ui.py`). `/ui/submit` and `/ui/delete` reply `{root, ui, toast}`; `app.js`'s `submit()` / `remove()` / `follow()` just apply it. `ExpenseForm` (views/expense.py), `TaskForm` (views/checklist.py) and `JournalForm` (views/journal.py) cover all records; only the profile form (name/avatar, not a record) still saves via `/api/settings` from `app.js`. A journal's newly picked photo is the one thing JS adds: `submit("journal", {photo_data})`; `JournalForm.payload` decides new photo / remove / keep. `/ui/delete` `where` is `"page"` (edit form or journal detail → back to the tab) or `"row"` (stay). `clearForm()` releases the photo preview's object URL. Tests: `tests/test_forms.py`.
- `/api/*` routes in `app.py` are thin wrappers over `db.py`; full reference in `API.md`.
- **Errors:** `db.py` validates everything and raises `ValueError` with an English message → `app.py` returns `400 {"error": ...}`; `db.NotFoundError` → 404. Chinese versions of these messages live in `i18n.ERRORS_ZH` / `FIELDS_ZH` and are applied by `translate_error()` — add a translation when adding a new validation message.
- **i18n:** `i18n.ZH` is the source; `EN = dict(ZH)` then overrides. Values may be strings, lists, dicts, or lambdas taking args. Bottom-tab labels stay English in both languages (per design).
- **Data:** `db.py` uses SQLite tables `expenses`, `tasks`, `journals`, and a `kv` table for daily moods and all settings. Settings are described by `db.SETTINGS` (`key: (default, validator)`); add a new setting there. Replacing a photo (journal or avatar) goes through the `db._photo_swap` context manager, which removes the new file if the write fails and the old one if it succeeds. `init_db()` creates tables and migrates old databases with `_add_column` — schema changes must go through that so existing `trackly.db` files keep working. Photos are stored as files in `photos/` (from data-URL uploads, size/type-checked). Paths come from env vars `TRACKLY_DB` / `TRACKLY_PHOTOS`, defaulting to the repo dir; both are git-ignored.
- Expense categories = builtin `Food, Transport, Shopping` + user custom categories (max 8, from settings) + `Others`; see `categories.ExpenseCategories`.

## Phone app (Android): reminders and the widget

`trackly/` is the BeeWare Briefcase shell (Toga WebView around the same Flask app). Android-only extras:
- `trackly/reminders.py`: plain-Python rules, tested on the PC (`tests/test_reminders.py`).
  - Task pings: tasks with `remind` + a start time, 30 min before, or at the start if saved later.
  - The midday nudge at `notify_time` (default 12:00), only if today has unfinished tasks.
  - A midnight tick.
  - Widget rows and empty texts.
- `trackly/alarms.py` keeps exactly one AlarmManager alarm (the next event).
  - `AlarmReceiver` shows `due_now` notices, refreshes the widget and schedules the next one.
  - It also reschedules on boot, app update and time/time-zone changes.
  - `alarms.install(app)` hooks `db.on_change`, which `db.py` calls after every task / settings write.
- `trackly/widget.py`: the Keep-style Check List home-screen widget.
  - `ChecklistWidget` plus `RowsService`; tapping a row calls `db.complete_task`.
- The receivers run with the app closed. Chaquopy's `PyApplication` starts Python, and the
  receivers open the same db through `server.use_data_dir(<filesDir>/data)`.
- `android/AndroidManifest.xml` and `android/res/` are merged into the Briefcase build through
  `build_gradle_extra_content` in `pyproject.toml`. The same place lists the static-proxy modules.

Gotchas:
- Chaquopy `static_proxy` classes can't call the Java parent through `super()`.
- A Python `int` put into an Intent extra becomes a Java `long`.
- Receivers must catch everything, because an exception there kills the whole app.
- After changing `android/` or `pyproject.toml`: `rm -rf build/trackly/android && briefcase create android`.
  After Python changes: `briefcase build android -u` (without `-u` the old Python is packaged).

Emulator testing:
- `am force-stop` blocks all broadcasts until the app is opened again. Use HOME + `am kill` to
  simulate "closed".
- `adb forward` the WebView devtools socket to find the app's internal server port, then forward
  that port to call `/api/*`.

## Tests

`tests/conftest.py` sets `TRACKLY_DB`/`TRACKLY_PHOTOS` to a temp dir *before* importing `app` (which calls `db.init_db()` on import), and the `client` fixture monkeypatches `db.DB_PATH`/`PHOTO_DIR` to a fresh per-test database. Use the `client` fixture; never let tests touch the real `trackly.db`.

## Workflow notes

- Active development branch is `ui-integration`; `main` is the PR base.
- For phone demos the server binds `0.0.0.0` and phones connect over the same Wi-Fi/hotspot via `http://<PC IPv4>:5050` (plain http). README's phone instructions still mention changing `127.0.0.1` → `0.0.0.0`, but `app.py` already uses `0.0.0.0`.
