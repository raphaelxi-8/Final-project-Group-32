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
BUILTIN = TASK + EXPENSE_FIXED + INCOME           # 所有內建名字 / every built-in name

# 使用者自己的類別可以選的圖示(Figma「類型編輯」畫面;圖片是 static/img/pick-<名稱>.png)
# The icons a user's own category can have (Figma's "category editor"; pictures: static/img/pick-<name>.png)
ICONS = ("cup", "burger", "cake", "train", "car", "plane", "bag", "shirt", "gift", "film", "game", "music",
         "book", "pencil", "pill", "heart", "paw", "home", "phone", "bolt", "sparkles", "leaf", "dumbbell", "star",
         "dog", "cat", "drink", "briefcase", "guitar")
# 可以選的六種顏色 → 甜甜圈圖和桌面小工具用的色碼(圖示圓底的粉彩色在 style.css 的 --pick-*)
# The six colours to choose from → the shade for the donut chart and the phone widget
# (the pastel circle behind the icon is --pick-* in style.css)
COLORS = {"lilac": "#B9A6E8", "pink": "#EE9DBB", "blue": "#93BDEA", "yellow": "#EBCB62",
          "peach": "#F2B27F", "mint": "#8CD0B4"}

ALL = "all"                                       # 篩選「全部」的值(不是類別)/ the filter value for "everything" (not a category)


# 存自訂類別的設定名稱 / the setting that holds each kind's custom categories
SETTING = {"task": "task_categories", "expense": "expense_categories"}


def is_builtin(name):
    """是不是內建類別。只有內建名字可以翻譯;使用者取的名字(包括已刪除的)要原樣顯示
    Is this a built-in category? Only built-in names may be translated; a name the user
    typed (also one that was deleted since) is shown exactly as it is."""
    return name in BUILTIN


def filter_value(name):
    """篩選按鈕送出的值。自訂類別剛好叫 "all" 時多加一個空白,才不會和「全部」搞混
    (存檔時名字前後的空白會去掉,所以不會有別的類別叫 "all ")
    The value a filter chip sends. A custom category that is called "all" gets a space added,
    so it isn't mistaken for "everything" (names are saved without spaces at the ends, so
    no other category can be called "all ")."""
    return name + " " if name == ALL else name


def filter_choice(value, names):
    """檢查畫面送來的篩選值:不在清單裡的(例如剛被刪掉的類別)就回到「全部」
    Check a filter value sent by the screen: one that isn't on the list (e.g. a category
    that was just deleted) goes back to "everything"."""
    return value if value in [filter_value(x) for x in names] else ALL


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
        """讓草稿的類別符合收入 / 支出:
        - 在清單裡 → 不變
        - 和這筆紀錄原本存的一樣(draft["saved"])→ 不變,就算那個類別已經刪掉了
        - 是另一邊清單裡的(剛切換收入 ↔ 支出)→ 換成第一個
        - 其他 → Others
        Make the draft's category fit income / expense:
        - on the list → keep it
        - the same as what this record had saved (draft["saved"]) → keep it, even if that
          category was deleted since
        - on the other side's list (income ↔ expense was just switched) → the first one
        - anything else → Others"""
        kind, name = draft.get("kind"), draft.get("category")
        options = self.options(kind)
        if name in options or self._is_saved(draft):
            return draft
        other = self.options("expense" if kind == "income" else "income")
        draft["category"] = options[0] if name in other else OTHERS
        return draft

    @staticmethod
    def _is_saved(draft):
        """收入 / 支出和類別都還是這筆紀錄原本的值?(saved 來自瀏覽器,所以先檢查格式)
        Are the kind and category still the record's own? (saved comes from the browser,
        so its shape is checked first)"""
        saved, name = draft.get("saved"), draft.get("category")
        return (isinstance(saved, dict) and isinstance(name, str) and name.strip() != ""
                and saved.get("kind") == draft.get("kind") and saved.get("category") == name)
