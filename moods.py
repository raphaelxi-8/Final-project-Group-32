"""Trackly 心情規則:四個內建表情,或使用者自己選的任何一個 emoji。
Trackly mood rules: the four built-in faces, or any one emoji the user picks.

只有規則,沒有 HTML 也沒有資料庫。心情存成文字:"happy"(內建)或 "🥳"(emoji)。
Rules only, no HTML and no database. A mood is stored as text: "happy" (built in) or "🥳" (an emoji).
"""

import re

# 內建的四個心情 → 顯示的 emoji(存檔時還是存名字,所以以前的紀錄都能用)
# The four built-in moods → the emoji shown (the name is what gets saved, so older records still work)
FACES = {"happy": "😊", "calm": "😌", "tired": "😴", "sad": "😢"}
BASE = tuple(FACES)

# 「更多心情」畫面上的 emoji,依感覺分成四組;組名就是最接近的內建心情,熊貓用它決定反應。
# 只放比較舊的 emoji(2019 年以前),舊手機才不會顯示成方塊
# The emojis on the "More moods" screen, in four groups by feeling. A group's name is the closest
# built-in mood, which decides how the panda reacts. Only older emojis (up to 2019), so old
# phones don't show empty boxes
GROUPS = {
    "happy": "😄 🥰 😍 🥳 🤩 😎 😂 😋 🤗 💪 ✨ ❤️".split(),
    "calm": "🙂 🧘 😇 🤓 🤔 😏 🍀 ☕ 🌿 🌈 🎧 📖".split(),
    "tired": "🥱 😪 🛌 😵 🤒 🤧 🤯 😩 🥵 🥶 🙃 💤".split(),
    "sad": "😭 🥺 😞 😔 😟 😰 😱 😡 😤 😬 🙄 💔".split(),
}

# 一個 emoji 長什麼樣子。看起來是一個圖,背後可能是好幾個字元:
# What one emoji looks like. It shows as one picture but can be several characters:
#   ❤️ = ❤ + FE0F(「用彩色顯示」/ "show in colour")      👍🏽 = 👍 + 膚色 / a skin tone
#   👩‍💻 = 👩 + ZWJ(連接字元 / a joiner, 200D) + 💻        🇹🇼 = 兩個地區字母 / two region letters
#   1️⃣ = 1 + FE0F + 20E3                                  🏴󠁧󠁢󠁥󠁮󠁧󠁿 = 🏴 + 標籤字元 / tag characters
_PICTURE = ("[\u00a9\u00ae\u203c\u2049\u2122\u2139\u2194-\u2199\u21a9\u21aa\u2300-\u23ff\u25a0-\u27bf"
            "\u2934\u2935\u2b00-\u2bff\u3030\u303d\u3297\u3299"
            "\U0001f000-\U0001f1e5\U0001f200-\U0001f3fa\U0001f400-\U0001faff]")
_PART = _PICTURE + "\ufe0f?[\U0001f3fb-\U0001f3ff]?(?:[\U000e0020-\U000e007e]+\U000e007f)?"
_EMOJI = re.compile(f"{_PART}(?:\u200d{_PART})*|[\U0001f1e6-\U0001f1ff]{{2}}|[0-9#*]\ufe0f?\u20e3")
MAX_CHARS = 20                                    # 最長的家庭 / 旗子 emoji 也不到 20 個字元 / even the longest family or flag emoji is shorter


def is_mood(value):
    """是不是可以存的心情:內建的名字,或剛好一個 emoji
    Can this be saved as a mood? A built-in name, or exactly one emoji."""
    return isinstance(value, str) and (
        value in BASE or (len(value) <= MAX_CHARS and _EMOJI.fullmatch(value) is not None))


def check(value):
    """檢查心情,不行就丟出 ValueError / Check a mood; raises ValueError if it can't be used."""
    if not value or not isinstance(value, str):
        raise ValueError("Please choose a mood")
    if not is_mood(value):
        raise ValueError("Please use just one emoji")
    return value


def feeling(mood):
    """最接近的內建心情;不在上面四組裡的 emoji 或沒選 → 空字串
    The closest built-in mood; "" for an emoji outside the four groups, or no mood."""
    if mood in BASE:
        return mood
    plain = str(mood).replace("\ufe0f", "")       # 鍵盤打的 ❤ 可能沒有 FE0F / a typed ❤ may come without FE0F
    return next((name for name, emojis in GROUPS.items()
                 if plain in [FACES[name], *(e.replace("\ufe0f", "") for e in emojis)]), "")
