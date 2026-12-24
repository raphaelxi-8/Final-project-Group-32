"""心情:四個內建表情,或使用者自己選的一個 emoji(moods.py、moodPick 畫面、首頁、日記、熊貓)。
Moods: the four built-in faces, or one emoji the user picks (moods.py, the moodPick screen,
Home, the journal and the panda)."""
import pytest

import moods

DAY = "2026-11-18"
UI = {"day": DAY}


def render(client, screen, params=None, draft=None, status=200):
    r = client.post("/ui/render", json={"screen": screen, "params": params or {}, "ui": UI, "draft": draft})
    assert r.status_code == status, r.get_json()
    return r.get_json()


# ---------- 規則 / the rules ----------
@pytest.mark.parametrize("mood", [
    *moods.BASE, "🥳", "❤️", "❤", "👍🏽", "👩‍💻", "👨‍👩‍👧‍👦", "👩🏽‍❤️‍💋‍👩🏽", "🏳️‍🌈", "🇹🇼", "1️⃣", "☕",
    "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"])
def test_faces_and_single_emojis_are_moods(mood):
    assert moods.is_mood(mood) and moods.check(mood) == mood


@pytest.mark.parametrize("bad", ["great", "🥳🥳", "🥳!", " 🥳", "🥳\n", "1", "開心", "<b>", "🇹", "\u200d", "\ufe0f",
                                 "🥳\u200d", "👩‍" * 12 + "👩"])
def test_other_text_is_not_a_mood(bad):
    assert not moods.is_mood(bad)
    with pytest.raises(ValueError, match="just one emoji"):
        moods.check(bad)


@pytest.mark.parametrize("bad", ["", None, 5, ["🥳"]])
def test_missing_mood(bad):
    with pytest.raises(ValueError, match="Please choose a mood"):
        moods.check(bad)


def test_every_listed_emoji_can_be_saved_and_is_listed_once():
    listed = [e for emojis in moods.GROUPS.values() for e in emojis]
    assert set(moods.GROUPS) == set(moods.BASE)
    assert all(moods.is_mood(e) for e in listed) and len(listed) == len(set(listed))


def test_feeling():
    assert moods.feeling("tired") == "tired" and moods.feeling("😭") == "sad"
    assert moods.feeling("❤") == moods.feeling("❤️") == "happy"       # 鍵盤可能少打 FE0F / keyboards may leave FE0F out
    assert moods.feeling("🦖") == moods.feeling("") == moods.feeling("old text") == ""


# ---------- 畫面 / the screens ----------
@pytest.mark.parametrize("lang, word", [("zh", "更多心情"), ("en", "More moods")])
def test_home_shows_the_picked_emoji_on_the_more_button(client, lang, word):
    client.put("/api/settings", json={"language": lang})
    html = render(client, "home")["html"]
    assert ">＋</button>" in html and word in html
    client.post("/ui/mood", json={"date": DAY, "mood": "🦖"})
    html = render(client, "home")["html"]
    more = html[html.index("mood-more"):].split("</button>")[0]
    assert more.endswith("🦖") and 'aria-pressed="true"' in more
    assert ">＋</button>" not in html


def test_picker_marks_the_current_emoji(client):
    client.post("/ui/mood", json={"date": DAY, "mood": "🥳"})
    html = render(client, "moodPick", {"kind": "home"})["html"]
    assert 'data-arg="🥳" aria-pressed="true"' in html and html.count('aria-pressed="true"') == 1
    # 不在清單裡的 emoji 填在輸入框 / an emoji that isn't on the list is in the input box
    assert 'value="🦖"' in render(client, "moodPick", {"kind": "journal"}, draft={"mood": "🦖"})["html"]


def test_picker_lights_up_the_tab_it_came_from(client):
    assert render(client, "moodPick", {"kind": "home"})["tab"] == "home"
    assert render(client, "moodPick", {"kind": "journal"})["tab"] == "journal"


def test_picker_checks_a_typed_emoji(client):
    render(client, "moodPick", {"kind": "journal", "typed": "🦖"})
    for bad, message in [("hi", "Please use just one emoji"), ("", "Please choose a mood")]:
        assert render(client, "moodPick", {"kind": "journal", "typed": bad}, status=400)["error"] == message


def test_journal_keeps_an_emoji_mood(client):
    entry = {"date": DAY, "mood": "🦖", "title": "Dino day", "body": "Roar", "tags": []}
    r = client.post("/ui/submit", json={"kind": "journal", "id": None, "draft": entry, "ui": UI})
    assert r.status_code == 200
    saved = client.get("/api/data").get_json()["journals"][0]
    assert saved["mood"] == "🦖"
    draft = client.post("/ui/draft", json={"kind": "journal", "id": saved["id"], "ui": UI}).get_json()
    assert draft["mood"] == "🦖"
    assert "🦖" in render(client, "journalDetail", {"id": saved["id"]})["html"]
    found = client.post("/ui/render", json={"screen": "searchResults", "ui": {**UI, "search": "🦖"}}).get_json()
    assert "Dino day" in found["html"]


# ---------- 熊貓 / the panda ----------
@pytest.mark.parametrize("mood, as_mood", [("🥳", "happy"), ("😌", "calm"), ("😴", "tired"), ("😭", "sad"), ("🦖", "")])
def test_panda_follows_the_closest_mood(client, mood, as_mood):
    client.post("/ui/mood", json={"date": DAY, "mood": mood})
    r = render(client, "tasks")
    assert r["mood"] == mood and r["panda"]["mood"] == as_mood
