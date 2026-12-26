# Glossary

Words with a specific meaning in Trackly's code.

**Form module**: the class in a tab's views file (e.g. `ExpenseForm` in `views/expense.py`) that owns one
record type's form from start to finish: the starting draft, which fields are saved, saving, deleting, and
what the app does next (which tab, which toast). `app.js` only collects the input and applies the reply.
See `Form` in `views/ui.py`.

**First steps**: the list of five things a new user does once (pick a mood, add a task, an expense and a journal
entry, choose a look). A thing is ticked when it's really done, wherever that happens. The **guided tour** is the
optional helper that lights up where to press for each of them. See `FIRST_STEPS` in `db.py` and
`views/onboarding.py`.
