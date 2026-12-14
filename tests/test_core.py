"""Run with: uv run python tests/test_core.py"""
import tempfile
from pathlib import Path

from ankiminer import anki, config, db

# AnkiConnect reply parsing
assert anki.parse_version(b'{"result": 6, "error": null}') == 6
assert anki.parse_version(b'{"result": null, "error": "boom"}') is None
assert anki.parse_version(b"not json") is None
assert anki.parse_version(b"[6]") is None

# config: defaults when missing, roundtrip, new defaults merged into old files
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "sub" / "config.json"
    assert config.load(p) == config.DEFAULTS
    config.save({"anki_url": "http://x:1"}, p)
    assert config.load(p)["anki_url"] == "http://x:1"

# db: empty stats, then sums
con = db.connect(Path(":memory:"))
assert db.stats(con) == {"hours_watched": 0, "cards_made": 0}
con.execute("INSERT INTO watch_sessions (started_at, seconds) VALUES ('t', 5400)")
con.execute("INSERT INTO cards (created_at, word) VALUES ('t', '学习')")
assert db.stats(con) == {"hours_watched": 1.5, "cards_made": 1}

print("ok")
