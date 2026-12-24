"""會互動的熊貓:摸熊貓的反應(依今天的心情)與存檔後的加油話。
文字都在 i18n.py;這裡只決定「用哪一組、選哪一句、配哪張圖」。

The interactive panda: how it reacts to being petted (based on today's mood) and the
cheer it gives after a save. All text lives in i18n.py; this module only decides which
set of lines, which line and which picture."""

import random

import moods

from .ui import IMG

# 連續點幾下熊貓會有更大的反應:第一個數字起 = 中等反應(泡泡說一句 mid),
# 剛好到第二個數字 = 特別動作(react)+ 泡泡說一句 max
# Taps in a row at which the panda reacts more: from the first number on = medium
# reaction (a bubble with a "mid" line); exactly the second number = the special
# animation ("react") plus a bubble with a "max" line
PET_STEPS = [3, 8]

# 每種心情的特別動作名稱(動畫在 style.css,由 app.js 套用)
# The special animation for each mood (the animation itself is in style.css, applied by app.js)
REACT = {"happy": "roll",     # 開心:活潑地滾一圈 / happy: an energetic roll-over
         "calm": "giggle",    # 平靜:咯咯笑 / calm: a giggle
         "tired": "sway",     # 累了:慢慢地搖 / tired: a slow, sleepy sway
         "sad": "hug",        # 難過:輕輕抱一下 / sad: a gentle squeeze
         "": "giggle"}        # 還沒選心情 / no mood picked yet

# 存檔後加油的種類 / The kinds of cheer after a save
CHEER_KINDS = ("task", "task_done", "day_done", "expense", "journal")
# 累了或難過時用比較溫柔的句子 / Gentler lines when tired or sad
GENTLE_MOODS = ("tired", "sad")


def _mood(c):
    """今天的心情(自選的 emoji → 最接近的內建心情);不認得的當作沒選
    Today's mood (a picked emoji → the closest built-in mood); anything unknown counts as none."""
    return moods.feeling(c.mood)


def pet_config(c):
    """給 app.js 的摸熊貓設定(放在 /ui/render 回應的 "panda")
    The petting setup for app.js (sent as "panda" in the /ui/render reply)."""
    mood = _mood(c)
    return {"mood": mood, "steps": list(PET_STEPS), "react": REACT[mood],
            "mid": list(c.t("panda_mid")[mood]), "max": list(c.t("panda_max")[mood])}


def cheer(c, kind, big=False):
    """存檔 / 完成任務後熊貓說的一句加油話;big=True 是「今天全部完成」的大慶祝
    The panda's cheer after a save / finishing a task; big=True is the "all done today"
    celebration (bigger panda picture with leaves)."""
    if kind not in CHEER_KINDS:
        raise ValueError("Unknown cheer")
    tone = "gentle" if _mood(c) in GENTLE_MOODS else "normal"
    line = random.choice(c.t("cheer_" + kind)[tone])
    return {"line": line, "img": IMG + ("panda-leaves.png" if big else "panda-small.png"), "big": bool(big)}
