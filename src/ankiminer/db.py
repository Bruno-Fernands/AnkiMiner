import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ankiminer" / "ankiminer.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_sessions (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    seconds REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    word TEXT NOT NULL,
    anki_note_id INTEGER
);
-- snapshot of the Anki collection, rebuilt on every sync
CREATE TABLE IF NOT EXISTS anki_words (
    word TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('known', 'learning', 'new')),
    interval INTEGER NOT NULL
);
-- words marked "ignored" in the player (names, interjections...): never shown as unknown
CREATE TABLE IF NOT EXISTS ignored_words (
    word TEXT PRIMARY KEY
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    if path != Path(":memory:"):
        path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def replace_anki_words(con: sqlite3.Connection, words: dict[str, tuple[str, int]]) -> None:
    with con:  # one transaction: a failed sync keeps the previous snapshot
        con.execute("DELETE FROM anki_words")
        con.executemany(
            "INSERT INTO anki_words (word, status, interval) VALUES (?, ?, ?)",
            ((w, s, i) for w, (s, i) in words.items()),
        )


def anki_word_status(con: sqlite3.Connection) -> dict[str, str]:
    return dict(con.execute("SELECT word, status FROM anki_words").fetchall())


def ignored_words(con: sqlite3.Connection) -> set[str]:
    return {w for (w,) in con.execute("SELECT word FROM ignored_words")}


def set_ignored(con: sqlite3.Connection, word: str, ignored: bool) -> None:
    with con:
        if ignored:
            con.execute("INSERT OR IGNORE INTO ignored_words (word) VALUES (?)", (word,))
        else:
            con.execute("DELETE FROM ignored_words WHERE word = ?", (word,))


def add_watch_session(con: sqlite3.Connection, started_at: str, seconds: float) -> None:
    with con:
        con.execute("INSERT INTO watch_sessions (started_at, seconds) VALUES (?, ?)", (started_at, seconds))


def stats(con: sqlite3.Connection) -> dict:
    seconds = con.execute("SELECT COALESCE(SUM(seconds), 0) FROM watch_sessions").fetchone()[0]
    cards = con.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    by_status = dict(con.execute("SELECT status, COUNT(*) FROM anki_words GROUP BY status").fetchall())
    ignored = con.execute("SELECT COUNT(*) FROM ignored_words").fetchone()[0]
    return {
        "hours_watched": seconds / 3600,
        "cards_made": cards,
        "known": by_status.get("known", 0),
        "learning": by_status.get("learning", 0),
        "new": by_status.get("new", 0),
        "ignored": ignored,
    }
