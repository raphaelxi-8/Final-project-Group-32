# Glossary

Words with a specific meaning in Trackly's code.

**Form module**: the class in a tab's views file (e.g. `ExpenseForm` in `views/expense.py`) that owns one
record type's form from start to finish: the starting draft, which fields are saved, saving, deleting, and
what the app does next (which tab, which toast). `app.js` only collects the input and applies the reply.
See `Form` in `views/ui.py`.
