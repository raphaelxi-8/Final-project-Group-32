# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Trackly is a mobile-first to-do / expense / journal app (a school final project). Flask + SQLite backend, and **Python also renders every screen** — the browser only runs a thin JS helper. The look follows the team's Figma design ("Trackly 設計圖"). README.md is bilingual (繁中 + English). Comments and docstrings are bilingual too: a Chinese line, then the same thing in English (`# 中文` / `# English`, or `中文 / English` on one line). Keep that pattern in new code.

**Hard constraint:** the repo must stay ≥50% Python on GitHub's language bar. Put UI/screen logic in the `views/` package, not in `static/app.js`. Keep JS limited to state, event wiring and fetch calls.

## Commands

```
pip install -r requirements.txt          # Flask
pip install -r requirements-dev.txt      # pytest
python app.py                            # serves on port 5050 (host 0.0.0.0, see app.py bottom)
python -m pytest                         # all tests
python -m pytest tests/test_views.py::test_home_shows_today   # single test
python -m pytest -k expense              # by keyword

# Phone app (BeeWare Briefcase, config in pyproject.toml)
briefcase dev                            # app window on the PC (same as python -m trackly)
briefcase run android                    # build and start on the emulator / a plugged-in phone
briefcase build android -u               # after Python changes (see Gotchas below)
```

No linter. CSS changes need only a browser refresh; Python changes need a server restart (debug is off).

`.claude/launch.json` defines a `trackly-test` preview config on port 5051 that points `TRACKLY_DB` / `TRACKLY_PHOTOS` at `.claude/preview-data/` (git-ignored), so previews don't touch the real `trackly.db`.

## Architecture

Request flow for a screen:

1. `static/app.js` keeps all client UI state (`state.stack` of `{name, params}`, plus `state.ui` with per-tab state: `cl` checklist, `ex` expense, `jr` journal, `cal` calendar, `day`, `homePeriod`, `search`) and the current form `draft`.
2. It POSTs `{screen, params, ui, draft}` to `/ui/render`.
3. `views.render()` builds a `Ctx` (validates/defaults the `ui` dict, lazily loads settings / mood / `data`, creates a `Translator` for the saved language), looks up the screen in `views.SCREENS` (filled by the `@screen` decorator), and returns JSON: `html`, `tab`, `form`, `theme`, `font`, `lang`, `needs_name`, `needs_welcome`, `first_steps`, `mood`, and `strings` (the `CLIENT_STRINGS` toast texts the JS needs).
4. JS injects `html` into `#view`. Buttons in the generated HTML carry `data-act="name"` (and an arg); a delegated click handler calls `ACTIONS[name]` in `app.js`, which either mutates `state.ui` and re-renders, or calls the JSON API via `static/api.js` (`window.TracklyAPI`) and re-renders.

`views/` has one module per tab (`home`, `checklist`, `expense`, `journal`, `settings`, plus `onboarding` for name/welcome/first steps/tour/error/modal and `pickers` for the shared category picker and calendar). Shared helpers, `Ctx` and the `@screen` registry live in `views/ui.py`; `views/__init__.py` holds `render`, `shell`, `initial_draft` and imports every tab module so their screens register.

So adding a screen means: a function `(c, p) -> html` in the tab's module decorated with `@screen("name", tab="expense", form=True)` (`tab` = highlighted bottom tab, or a function `params -> tab` like the `pick` screen's; `form` = has unsaved-changes guard), any new strings in `i18n.py`, and any new `data-act` handlers in `ACTIONS`. A screen validates its own params (raise `ValueError`). `tests/test_views.py::test_every_screen_renders` picks up every registered screen automatically in both languages — only add an entry to its `PARAMS` dict if the screen needs params.

Category rules (task / expense / income lists, "unknown counts as Others", the user's custom task and expense categories) live in `categories.py`: `task_options()` / `task_key()` for tasks, `ExpenseCategories` for expenses (`Ctx.cats`). Custom lists are the settings `task_categories` and `expense_categories`; a custom name may not reuse a builtin one. Views keep only icons and colours. Category icons come from the Figma design: `cat_badge()` / `cat_glyph()` in `views/icons.py` colour the stencil pictures `static/img/cat-*.png` with a CSS mask (`--badge-*` colours). The user's own categories pick one of `categories.ICONS` (`static/img/pick-*.png`) and `categories.COLORS` (`--pick-*`) on the `catEdit` screen (`views/pickers.py`); saved per list in the setting `category_looks`, drawn by `c.exp_icon_html()` / `c.task_icon_html()`.

Mood rules live in `moods.py`: a mood is one of the four built-in ones (stored by name, shown as the emoji in `FACES`) or exactly one emoji (`check()`); `GROUPS` lists the emojis on the `moodPick` screen by feeling, and `feeling()` maps an emoji to the closest face so the panda can react. `mood_buttons()` in `views/ui.py` draws the row on Home and in the journal form. New root modules must also be added to `sources` in `pyproject.toml`.

Other pieces:
- `views.shell()` returns the outer page (`GET /`): tab bar, modal/tutorial/toast containers. Modals (`MODALS`) and tutorial cards are ordinary registered screens `"modal"` / `"tutorial"`, rendered via the same `/ui/render` endpoint. `shell()` also holds the banner (`.brand-header`: `brand-header.png` in light mode, `brand-header-dark.png` in dark, chosen in CSS, same proportions) and the favicon (`static/img/app-icon.png`, same picture as `icons/`).
- **Tutorial = first steps:** a list of five things (`db.FIRST_STEPS`: mood, task, expense, journal, look) that tick themselves when they're really done. What the user makes is real and is kept.
  - **Data:** the setting `first_steps` is `None` when the list isn't open, else `{thing: id of the record it added}`. `db.tick_step` runs inside `add_task` / `add_expense` / `add_journal` / `set_mood` / `set_settings` (theme, text size), so it doesn't matter where the thing was done. `POST /ui/steps` opens it, puts it away, or puts it away and deletes what was added for it. `tutorial_done` = finished or put away.
  - **Screens** (`views/onboarding.py`): `welcome` shows the list and offers "Guide me" or "Look around first"; `steps_card()` is the list on Home; `ideas()` puts one-tap ideas in the first new form of each kind; `tutorialDone` lists what was made and can remove it.
  - **Guided tour:** the steps are `TUTORIAL` (sent to JS on `#tutorial[data-steps]`), the texts `tut` in `i18n.py` (one title + one short sentence each). One thing is lit, a small card points at it, and the user presses the real thing: `"tab"` / `"tap"` = press it, `"fill"` = fill it in before Next works (a grey Next puts the cursor in the empty field), `"try"` = play with it, then Next. During `html.touring` nothing else can be pressed; trying to makes the light hop (`nudge`). A save error shows as a toast, because the card covers the form's own error line. Later turns the light off; the list on Home stays and any row starts the tour again. In `app.js`: `tutDo`, `tutAct`, `light`, `followSpot` (which also picks the card's place).
  - Tests: `tests/test_tutorial.py`.
- `/ui/draft` → `views.initial_draft()` seeds add/edit forms.
- **Form modules** (`GLOSSARY.md`): a record type's draft, payload, save, delete and post-save step live in one `Form` subclass in its tab module, registered with `@form` (base class + `FORMS` in `views/ui.py`). `/ui/submit` and `/ui/delete` reply `{root, ui, toast}`; `app.js`'s `submit()` / `remove()` / `follow()` just apply it. `ExpenseForm` (views/expense.py), `TaskForm` (views/checklist.py) and `JournalForm` (views/journal.py) cover all records; only the profile form (name/avatar, not a record) still saves via `/api/settings` from `app.js`. A journal's newly picked photo is the one thing JS adds: `submit("journal", {photo_data})`; `JournalForm.payload` decides new photo / remove / keep. `/ui/delete` `where` is `"page"` (edit form or journal detail → back to the tab) or `"row"` (stay). `clearForm()` releases the photo preview's object URL. Tests: `tests/test_forms.py`.
- **Panda:** `views/panda.py` holds the interactive panda: `pet_config(c)` (mood → tap `steps`, `react` animation, `mid`/`max` bubble lines from `i18n` `panda_mid`/`panda_max`) is sent as `"panda"` by `/ui/render`; `cheer(c, kind, big)` picks the line every `next_step` reply carries as `"cheer"` (None on delete). `POST /ui/toggle` → `views.toggle_task` ticks a task and cheers (big + `panda-leaves.png` when it finishes the day). The `#panda-fx` overlay in `shell()` is where JS draws hearts and the bubble.
- **Category names:** show them with `c.cat(name)`, never `t(name)`: only builtin names are i18n keys, and a user's category called `hello` would hit a lambda. Tests: `tests/test_screen_fixes.py`.
- **Safety:** every POST / PUT route calls `body()` (JSON content type only), which blocks cross-site "simple" requests; `/api/reset` also needs `{"confirm": true}`. `tests/test_safety.py` walks `app.url_map`, so new routes are checked too.
- **Settings writes** go through `db._update_settings` (read + write in one transaction). Custom categories are added / removed one at a time with `POST /ui/category`, not by sending the whole list back.
- **app.js rules:** screen requests are numbered (`drawNo`), old replies are dropped; saving actions are wrapped in `once(key, fn)` (no double saves, button shows `aria-busy`); taps run through `tryTo`, so failures show a toast; the second tap of a quick double tap is ignored when it lands on a different button (the screen has just changed); `scroll-padding` on `#scroller` plus the `resize` listener keep the field being typed in clear of the banner, the tab bar and the keyboard; automatic redraws go through `refresh()` / `wake()`, which skip while a form, pop-up or typed text is open; `rollDay()` moves "today" past midnight.
- **Browser Back:** `holdBack()` keeps one extra history step after a tap, and `popstate` presses the screen's `‹` (or the tour's Back / Later), the same rule as `PRESS_BACK` in `trackly/android.py`; on a tab's root Back really leaves. `beforeunload` asks when a form is dirty.
- **Edited record deleted elsewhere:** `submit()` gets a 404, drops the id so the form becomes a new entry (text kept), and shows `gone_save_again`.
- **Positions in app.js:** measure with `rect()`, never `getBoundingClientRect` directly (older Android WebViews ignore the text size's zoom). A number box's bad text has an empty `value`: check `validity.badInput`.
- **Long lists:** Expense draws 100 rows and journal search 50 (`row_limit`, `more_button` in `views/ui.py`; `ui.ex.limit`, `ui.searchLimit`); totals always cover everything.
- `/api/*` routes in `app.py` are thin wrappers over `db.py`; full reference in `API.md`.
- **Errors:** `db.py` validates everything and raises `ValueError` with an English message → `app.py` returns `400 {"error": ...}`; `db.NotFoundError` → 404. Chinese versions of these messages live in `i18n.ERRORS_ZH` / `FIELDS_ZH` and are applied by `translate_error()` — add a translation when adding a new validation message.
- **Limits:** dates run from `db.FIRST_DAY` to `LAST_DAY` (2000-2100; `valid_day` in `views/ui.py` falls back outside it), expenses and journals at most a year ahead (`last_record_day`); amounts are rounded to 2 decimals and must be at least 0.01. `ExpenseForm.after_save` moves the Expense tab to where the saved entry can be seen. Tests: `tests/test_bug_hunt.py`.
- **i18n:** `i18n.ZH` is the source; `EN = dict(ZH)` then overrides. Values may be strings, lists, dicts, or lambdas taking args. Bottom-tab labels stay English in both languages (per design).
- **Data:** `db.py` uses SQLite tables `expenses`, `tasks`, `journals`, and a `kv` table for daily moods and all settings. Settings are described by `db.SETTINGS` (`key: (default, validator)`); add a new setting there. Replacing a photo (journal or avatar) goes through the `db._photo_swap` context manager, which removes the new file if the write fails and the old one if it succeeds. `init_db()` creates tables and migrates old databases with `_add_column` — schema changes must go through that so existing `trackly.db` files keep working. Photos are stored as files in `photos/` (from data-URL uploads, size/type-checked). Paths come from env vars `TRACKLY_DB` / `TRACKLY_PHOTOS`, defaulting to the repo dir; both are git-ignored.
- Category order: builtins, then the user's custom ones, then `Others` (tasks: `Study, Life, Health`; expenses: `Food, Transport, Shopping`, custom max 8).

## Phone app (Android): reminders and the widget

`trackly/` is the BeeWare Briefcase shell (Toga WebView around the same Flask app):
- `trackly/phone.py`: the Toga app; starts the server and shows it in a full-screen WebView.
- `trackly/server.py`: runs the normal Flask `app` on a background thread at `127.0.0.1` with a
  system-picked port (other devices can't reach it). `use_data_dir()` points `db` at the app's
  private data folder.
- `trackly/android.py`: what Toga's WebView lacks on Android: the photo picker for
  `<input type="file">`, the back key (presses the screen's `‹`, or backgrounds the app on a tab's
  root), full screen, and room for the keyboard (`keyboard_height`: the page gets shorter while it's open).

Android-only extras:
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
- Exact alarms need `USE_EXACT_ALARM` (Android 13+) in the manifest, or reminders come up to 10 minutes late. An alarm
  always lands just after its time: `reminders.WAKE_UP` allows for that.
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
- For phone demos the server binds `0.0.0.0` and phones connect over the same Wi-Fi/hotspot via `http://<PC IPv4>:5050` (plain http).
