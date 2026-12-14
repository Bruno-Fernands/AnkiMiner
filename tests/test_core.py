"""Run with: uv run python tests/test_core.py"""
import tempfile
from pathlib import Path

import opencc

from ankiminer import anki, chinese, config, db, dictionary

# AnkiConnect reply parsing
assert anki.parse_version(b'{"result": 6, "error": null}') == 6
assert anki.parse_version(b'{"result": null, "error": "boom"}') is None
assert anki.parse_version(b"not json") is None
assert anki.parse_version(b"[6]") is None

# word extraction from real-looking field values
assert anki.extract_word("上当[shang4 dang4;动词]") == "上当"
assert anki.extract_word("<b><t>总分</t></b>") == "总分"
assert anki.extract_word("<ruby>学<rt>xué</rt>习<rt>xí</rt></ruby>") == "学习"
assert anki.extract_word("[sound:abc.mp3]") is None
assert anki.extract_word("恋爱 (romantic) love") == "恋爱"

def card(fields, type_, ivl):
    return {"fields": {k: {"value": v, "order": i} for i, (k, v) in enumerate(fields.items())},
            "type": type_, "interval": ivl}

cards = [
    (card({"Expression": "上当[shang4 dang4]"}, 2, 30), "Expression"),  # known
    (card({"Simplified": "恋爱", "Expression": "x"}, 2, 5), "Simplified"),  # learning (review, short ivl)
    (card({"Expression": "恋爱"}, 2, 40), "Expression"),  # same word in another note type -> known wins
    (card({"Expression": "总分"}, 1, 0), "Expression"),  # learning
    (card({"Expression": "新词"}, 0, 0), "Expression"),  # new
    (card({"Expression": "hello"}, 2, 100), "Expression"),  # no hanzi -> skipped
    (card({"Front": "汉字"}, 2, 100), "Expression"),  # field renamed in Anki -> ignored, not counted
]
words, skipped = anki.classify(cards, 21)
assert words == {"上当": ("known", 30), "恋爱": ("known", 40), "总分": ("learning", 0), "新词": ("new", 0)}, words
assert skipped == 1

# note type names are searched literally (Anki treats * and _ as wildcards)
assert anki.note_type_query("Copy: Migaku Chinese Simplified") == 'note:"Copy: Migaku Chinese Simplified"'
assert anki.note_type_query('a"b*c_d') == 'note:"a\\"b\\*c\\_d"'

# config: defaults when missing, roundtrip, new defaults merged into old files
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "sub" / "config.json"
    assert config.load(p) == config.DEFAULTS
    config.save({"anki_url": "http://x:1", "old_key": 1}, p)
    assert config.load(p)["anki_url"] == "http://x:1"
    assert "old_key" not in config.load(p)

# db: empty stats, then sums
con = db.connect(Path(":memory:"))
assert db.stats(con) == {"hours_watched": 0, "cards_made": 0, "known": 0, "learning": 0, "new": 0, "ignored": 0}
db.add_watch_session(con, "2026-12-14T10:00:00", 5400)
con.execute("INSERT INTO cards (created_at, word) VALUES ('t', '学习')")
db.replace_anki_words(con, words)
db.replace_anki_words(con, words)  # re-sync replaces, doesn't duplicate
db.set_ignored(con, "啊", True)
db.set_ignored(con, "啊", True)  # idempotent
db.set_ignored(con, "嗯", True)
db.set_ignored(con, "嗯", False)
assert db.ignored_words(con) == {"啊"}
assert db.stats(con) == {"hours_watched": 1.5, "cards_made": 1, "known": 2, "learning": 1, "new": 1, "ignored": 1}

# pinyin tone marks
assert dictionary.pinyin_marks("shang4 dang4") == "shàng dàng"
assert dictionary.pinyin_marks("nu:3 hai2 zi5") == "nǚ hái zi"
assert dictionary.pinyin_marks("gou3 xiu1 dui4 liu2") == "gǒu xiū duì liú"
assert dictionary.pinyin_marks("Bei3 jing1") == "Běi jīng"
assert dictionary.pinyin_marks("r5 m2") == "r m2"  # no vowel: left as is

# CC-CEDICT parsing and lookups
d = dictionary.Dictionary([
    "# comment",
    "上當 上当 [shang4 dang4] /taken in (by sb's deceit)/to be fooled/",
    "帥 帅 [Shuai4] /surname Shuai/",
    "帥 帅 [shuai4] /handsome/",
    "會 会 [hui4] /can/",
    "上 上 [shang4] /on/",
    "綠帽子 绿帽子 [lu:4 mao4 zi5] /green hat/",
    "綠 绿 [lu:4] /green/see 綠帽子|绿帽子[lu:4 mao4 zi5]/",
])
assert d.lookup("上当")[0]["pinyin"] == "shàng dàng"
assert d.lookup("上當") == d.lookup("上当")  # traditional headwords work too
assert [e["pinyin"] for e in d.lookup("帅")] == ["shuài", "Shuài"]  # proper nouns last
assert d.lookup("绿")[0]["definitions"][1] == "see 綠帽子|绿帽子[lǜ mào zi]"
assert d.lookup("nothing") == []
around = d.words_around("我会上当吗", 1, 3)  # jieba's wrong token 会上
assert [w["word"] for w in around] == ["上当", "会", "上"], around
assert around[0] == {"word": "上当", "start": 2, "end": 4}

# segmentation works on simplified text but returns the displayed (traditional) characters
chinese.initialize()
sentence, tokens = chinese.tokenize("他長得很帥，OK？", opencc.OpenCC("t2s").convert)
assert sentence == "他长得很帅，OK？"
assert [(t["text"], t["word"]) for t in tokens] == [
    ("他", "他"), ("長", "长"), ("得", "得"), ("很", "很"), ("帥", "帅"), ("，", ""), ("OK", ""), ("？", "")], tokens
assert "".join(t["text"] for t in tokens) == "他長得很帥，OK？"

print("ok")
