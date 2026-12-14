"""Run with: uv run python tests/test_core.py"""
import tempfile
from pathlib import Path

from ankiminer import anki, config, db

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
assert db.stats(con) == {"hours_watched": 0, "cards_made": 0, "known": 0, "learning": 0, "new": 0}
con.execute("INSERT INTO watch_sessions (started_at, seconds) VALUES ('t', 5400)")
con.execute("INSERT INTO cards (created_at, word) VALUES ('t', '学习')")
db.replace_anki_words(con, words)
db.replace_anki_words(con, words)  # re-sync replaces, doesn't duplicate
assert db.stats(con) == {"hours_watched": 1.5, "cards_made": 1, "known": 2, "learning": 1, "new": 1}

print("ok")
