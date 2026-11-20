"""Trackly 類別規則(任務 / 支出 / 收入)。

只有規則,沒有 HTML 也沒有資料庫:
- 不在清單裡的類別一律算 "Others"
- 支出類別 = 內建三類 + 使用者自訂類別 + Others
- 圖示、顏色等外觀放在 views.py
"""

OTHERS = "Others"
TASK = ("Study", "Life", "Health", OTHERS)
EXPENSE_BUILTIN = ("Food", "Transport", "Shopping")
EXPENSE_FIXED = EXPENSE_BUILTIN + (OTHERS,)       # 不能被自訂類別重複使用的名字
INCOME = ("Allowance", "Salary", OTHERS)


def task_key(name):
    """任務類別:不認得的都算 Others"""
    return name if name in TASK else OTHERS


class ExpenseCategories:
    """某位使用者的支出類別(內建 + 自訂 + Others)"""

    def __init__(self, custom=()):
        self.custom = list(custom or [])
        self.all = list(EXPENSE_BUILTIN) + self.custom + [OTHERS]

    def group(self, name):
        """支出要歸在哪一類:不認得的(例如被刪掉的自訂類別)都算 Others"""
        return name if name in self.all else OTHERS

    def is_fixed(self, name):
        """內建類別或 Others(有自己的圖示和顏色)"""
        return name in EXPENSE_FIXED

    def custom_index(self, name):
        """第幾個自訂類別(用來挑顏色);不是自訂類別就回傳 None"""
        return self.custom.index(name) if name in self.custom else None

    def options(self, kind):
        """表單上可選的類別:收入和支出各有自己的清單"""
        return list(INCOME) if kind == "income" else self.all

    def normalize(self, draft):
        """切換收入 / 支出後,類別不在新清單裡就換成第一個"""
        options = self.options(draft.get("kind"))
        if draft.get("category") not in options:
            draft["category"] = options[0]
        return draft
