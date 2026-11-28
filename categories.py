"""Trackly 類別規則(任務 / 支出 / 收入)。
Trackly category rules (tasks / expenses / income).

只有規則,沒有 HTML 也沒有資料庫:
Rules only, no HTML and no database:
- 不在清單裡的類別一律算 "Others"
  Any category not on the list counts as "Others"
- 支出類別 = 內建三類 + 使用者自訂類別 + Others
  Expense categories = the 3 built-in ones + the user's own + Others
- 圖示、顏色等外觀放在 views.py
  Looks (icons, colours) live in views/
"""

OTHERS = "Others"
# tuple(用小括號)= 不能被修改的清單 / a tuple (round brackets) is a list that can't be changed
TASK = ("Study", "Life", "Health", OTHERS)
EXPENSE_BUILTIN = ("Food", "Transport", "Shopping")
EXPENSE_FIXED = EXPENSE_BUILTIN + (OTHERS,)       # 不能被自訂類別重複使用的名字 / names a custom category may not reuse
INCOME = ("Allowance", "Salary", OTHERS)


def task_key(name, custom=()):
    """任務類別:內建或使用者自訂的照原樣,不認得的都算 Others
    Task category: built-in or the user's own stay as they are; anything unknown counts as Others."""
    return name if name in TASK or name in custom else OTHERS


def task_options(custom=()):
    """任務表單可選的類別:內建三類 + 自訂 + Others
    The categories a task can have: the 3 built-in + the user's own + Others."""
    return list(TASK[:-1]) + list(custom or []) + [OTHERS]


class ExpenseCategories:
    """某位使用者的支出類別(內建 + 自訂 + Others)
    One user's expense categories (built-in + custom + Others)."""

    def __init__(self, custom=()):
        # custom = 使用者在設定裡加的類別 / the categories the user added in Settings
        self.custom = list(custom or [])
        self.all = list(EXPENSE_BUILTIN) + self.custom + [OTHERS]

    def group(self, name):
        """支出要歸在哪一類:不認得的(例如被刪掉的自訂類別)都算 Others
        Which group an expense goes in: unknown ones (e.g. a deleted custom category) count as Others."""
        return name if name in self.all else OTHERS

    def is_fixed(self, name):
        """內建類別或 Others(有自己的圖示和顏色)
        True for a built-in category or Others (they have their own icon and colour)."""
        return name in EXPENSE_FIXED

    def custom_index(self, name):
        """第幾個自訂類別(用來挑顏色);不是自訂類別就回傳 None
        Position among the custom categories (used to pick a colour); None if it isn't custom."""
        return self.custom.index(name) if name in self.custom else None

    def options(self, kind):
        """表單上可選的類別:收入和支出各有自己的清單
        The categories a form offers: income and expense each have their own list."""
        return list(INCOME) if kind == "income" else self.all

    def normalize(self, draft):
        """切換收入 / 支出後,類別不在新清單裡就換成第一個
        After switching income ↔ expense, if the category isn't in the new list, pick the first one."""
        options = self.options(draft.get("kind"))
        if draft.get("category") not in options:
            draft["category"] = options[0]
        return draft
