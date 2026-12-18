import json
import os
import sqlite3
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

DB_PATH = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ankiminer" / "ankiminer.db"

STATUSES = ("known", "learning", "unknown", "ignored")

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
    status TEXT NOT NULL CHECK (status IN ('known', 'learning')),
    interval INTEGER NOT NULL
);
-- status chosen by hand in the player; wins over Anki
CREATE TABLE IF NOT EXISTS word_overrides (
    word TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('known', 'learning', 'unknown', 'ignored'))
);
-- imported dictionaries (CC-CEDICT and Yomitan zips): definitions and/or frequencies
CREATE TABLE IF NOT EXISTS dictionaries (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    builtin INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    terms INTEGER NOT NULL DEFAULT 0,
    frequencies INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS dict_terms (
    dict_id INTEGER NOT NULL,
    term TEXT NOT NULL,
    reading TEXT NOT NULL,
    alt TEXT NOT NULL DEFAULT '',  -- other script of the term, when the dictionary has it
    definitions TEXT NOT NULL,  -- JSON list of strings
    score INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS dict_terms_term ON dict_terms (term);
CREATE TABLE IF NOT EXISTS dict_frequencies (
    dict_id INTEGER NOT NULL,
    term TEXT NOT NULL,
    value REAL,
    display TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS dict_frequencies_term ON dict_frequencies (term);
-- videos (later texts) opened in the player: the library and "continue watching"
CREATE TABLE IF NOT EXISTS media (
    key TEXT PRIMARY KEY,  -- local path, or the page URL for YouTube
    kind TEXT NOT NULL,  -- file | youtube
    title TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    duration REAL NOT NULL DEFAULT 0,
    thumbnail TEXT NOT NULL DEFAULT '',
    segments TEXT NOT NULL DEFAULT '',  -- JSON [[start, [words]]] of the last analysed subtitle
    last_opened TEXT NOT NULL
);
-- account sync (cloud.py): items edited here and not sent yet, and the sync cursor
CREATE TABLE IF NOT EXISTS sync_pending (
    collection TEXT NOT NULL,
    key TEXT NOT NULL,
    updated_at TEXT NOT NULL,  -- UTC, when the edit happened; decides conflicts on the server
    PRIMARY KEY (collection, key)
);
CREATE TABLE IF NOT EXISTS sync_state (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- words in Anki per day, rebuilt from Anki's review log (anki.vocabulary_history) at most once a day
CREATE TABLE IF NOT EXISTS vocab_history (
    day TEXT PRIMARY KEY,
    known INTEGER NOT NULL,
    learning INTEGER NOT NULL
);
-- AI explanations of a word in its sentence (ai.py): asked once, reused by the popup and the card
CREATE TABLE IF NOT EXISTS ai_explanations (
    word TEXT NOT NULL,
    sentence TEXT NOT NULL,
    text TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (word, sentence)
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    if path != Path(":memory:"):
        path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")  # dictionary imports write from a background thread
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def _migrate(con: sqlite3.Connection) -> None:
    with con:
        # ignored_words became word_overrides
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'ignored_words'").fetchone():
            con.execute("INSERT OR IGNORE INTO word_overrides SELECT word, 'ignored' FROM ignored_words")
            con.execute("DROP TABLE ignored_words")
        # cards never studied used to be 'new'; they now count as learning
        if "'new'" in con.execute("SELECT sql FROM sqlite_master WHERE name = 'anki_words'").fetchone()[0]:
            con.executescript("""
                ALTER TABLE anki_words RENAME TO anki_words_old;
                CREATE TABLE anki_words (
                    word TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK (status IN ('known', 'learning')),
                    interval INTEGER NOT NULL
                );
                INSERT INTO anki_words SELECT word, CASE status WHEN 'new' THEN 'learning' ELSE status END, interval
                    FROM anki_words_old;
                DROP TABLE anki_words_old;
            """)
        # sessions and cards need an id that is the same on every computer
        for table in ("watch_sessions", "cards"):
            if "uid" not in {row[1] for row in con.execute(f"PRAGMA table_info({table})")}:
                con.execute(f"ALTER TABLE {table} ADD COLUMN uid TEXT")
                con.execute(f"UPDATE {table} SET uid = lower(hex(randomblob(16))) WHERE uid IS NULL")
            con.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {table}_uid ON {table} (uid)")
        # cards remember the video they were made from (statistics; not synced: the server doesn't keep it)
        if "media_key" not in {row[1] for row in con.execute("PRAGMA table_info(cards)")}:
            con.execute("ALTER TABLE cards ADD COLUMN media_key TEXT NOT NULL DEFAULT ''")


def _mark(con: sqlite3.Connection, collection: str, key: str) -> None:
    """Queues an item for the next sync push (inside the caller's transaction)."""
    con.execute("INSERT OR REPLACE INTO sync_pending (collection, key, updated_at) VALUES (?, ?, ?)",
                (collection, key, datetime.now(UTC).isoformat(timespec="milliseconds")))


def mark_pending(con: sqlite3.Connection, collection: str, key: str) -> None:
    with con:
        _mark(con, collection, key)


def replace_anki_words(con: sqlite3.Connection, words: dict[str, tuple[str, int]]) -> None:
    with con:  # one transaction: a failed sync keeps the previous snapshot
        con.execute("DELETE FROM anki_words")
        con.executemany(
            "INSERT INTO anki_words (word, status, interval) VALUES (?, ?, ?)",
            ((w, s, i) for w, (s, i) in words.items()),
        )


def anki_word_status(con: sqlite3.Connection) -> dict[str, str]:
    return dict(con.execute("SELECT word, status FROM anki_words").fetchall())


def anki_word_intervals(con: sqlite3.Connection) -> dict[str, int]:
    return dict(con.execute("SELECT word, interval FROM anki_words").fetchall())


def word_overrides(con: sqlite3.Connection) -> dict[str, str]:
    return dict(con.execute("SELECT word, status FROM word_overrides").fetchall())


def set_override(con: sqlite3.Connection, word: str, status: str) -> None:
    if status not in STATUSES:
        raise ValueError(status)
    with con:
        con.execute("INSERT OR REPLACE INTO word_overrides (word, status) VALUES (?, ?)", (word, status))
        _mark(con, "word_status", word)


def clear_override(con: sqlite3.Connection, word: str) -> None:
    with con:
        con.execute("DELETE FROM word_overrides WHERE word = ?", (word,))
        _mark(con, "word_status", word)


def add_card(con: sqlite3.Connection, created_at: str, word: str, note_id: int, media_key: str = "") -> None:
    with con:
        uid = uuid.uuid4().hex
        con.execute("INSERT INTO cards (uid, created_at, word, anki_note_id, media_key) VALUES (?, ?, ?, ?, ?)",
                    (uid, created_at, word, note_id, media_key))
        _mark(con, "card", uid)


def card_note_ids(con: sqlite3.Connection, word: str) -> list[int]:
    """Anki notes of the cards AnkiMiner made for this word."""
    return [r[0] for r in con.execute("SELECT DISTINCT anki_note_id FROM cards WHERE word = ? AND anki_note_id IS NOT NULL", (word,))]


def vocab_history_stamp(con: sqlite3.Connection) -> str:
    """When the history was last rebuilt and with which known interval: "2026-12-18|21"."""
    row = con.execute("SELECT value FROM sync_state WHERE name = 'vocab_history'").fetchone()
    return row[0] if row else ""


def replace_vocab_history(con: sqlite3.Connection, rows: list[tuple[str, int, int]], stamp: str) -> None:
    with con:
        con.execute("DELETE FROM vocab_history")
        con.executemany("INSERT INTO vocab_history (day, known, learning) VALUES (?, ?, ?)", rows)
        # sync_state is only read by name, so this local marker doesn't touch the account sync
        con.execute("INSERT OR REPLACE INTO sync_state (name, value) VALUES ('vocab_history', ?)", (stamp,))


def ai_explanation(con: sqlite3.Connection, word: str, sentence: str) -> str:
    row = con.execute("SELECT text FROM ai_explanations WHERE word = ? AND sentence = ?", (word, sentence)).fetchone()
    return row[0] if row else ""


def save_ai_explanation(con: sqlite3.Connection, word: str, sentence: str, text: str, model: str) -> None:
    with con:
        con.execute("INSERT OR REPLACE INTO ai_explanations VALUES (?, ?, ?, ?, ?)",
                    (word, sentence, text, model, datetime.now().isoformat(timespec="seconds")))


def add_watch_session(con: sqlite3.Connection, started_at: str, seconds: float) -> None:
    with con:
        uid = uuid.uuid4().hex
        con.execute("INSERT INTO watch_sessions (uid, started_at, seconds) VALUES (?, ?, ?)", (uid, started_at, seconds))
        _mark(con, "watch_session", uid)


def open_media(con: sqlite3.Connection, key: str, kind: str, title: str, opened_at: str) -> None:
    with con:
        con.execute("""INSERT INTO media (key, kind, title, last_opened) VALUES (?, ?, ?, ?)
                       ON CONFLICT (key) DO UPDATE SET title = excluded.title, last_opened = excluded.last_opened""",
                    (key, kind, title, opened_at))
        _mark(con, "media", key)


def update_media(con: sqlite3.Connection, key: str, **values) -> None:
    """position, duration, thumbnail or segments (a list, stored as JSON)."""
    allowed = {"position", "duration", "thumbnail", "segments"}
    values = {k: json.dumps(v, ensure_ascii=False) if k == "segments" else v for k, v in values.items() if k in allowed}
    if values:
        with con:
            con.execute(f"UPDATE media SET {', '.join(f'{k} = ?' for k in values)} WHERE key = ?", (*values.values(), key))
            if values.keys() & {"position", "duration"}:  # thumbnail and segments stay on this computer
                _mark(con, "media", key)


def list_media(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute("SELECT key, kind, title, position, duration, thumbnail, segments, last_opened "
                       "FROM media ORDER BY last_opened DESC").fetchall()
    return [{"key": k, "kind": kind, "title": t, "position": p, "duration": d, "thumbnail": th,
             "segments": json.loads(s) if s else None, "lastOpened": lo}
            for k, kind, t, p, d, th, s, lo in rows]


def remove_media(con: sqlite3.Connection, key: str) -> None:
    with con:
        con.execute("DELETE FROM media WHERE key = ?", (key,))
        _mark(con, "media", key)


def activity(con: sqlite3.Connection, today: date, days: int) -> list[dict]:
    """One entry per day, oldest first: seconds watched and cards made."""
    first = today - timedelta(days=days - 1)
    per_day = {first + timedelta(days=i): {"seconds": 0.0, "cards": 0} for i in range(days)}
    for day, seconds in con.execute("SELECT substr(started_at, 1, 10), SUM(seconds) FROM watch_sessions "
                                    "WHERE started_at >= ? GROUP BY 1", (first.isoformat(),)):
        if (d := date.fromisoformat(day)) in per_day:
            per_day[d]["seconds"] = seconds
    for day, n in con.execute("SELECT substr(created_at, 1, 10), COUNT(*) FROM cards WHERE created_at >= ? GROUP BY 1",
                              (first.isoformat(),)):
        if (d := date.fromisoformat(day)) in per_day:
            per_day[d]["cards"] = n
    return [{"date": d.isoformat(), **v} for d, v in per_day.items()]


def stats(con: sqlite3.Connection) -> dict:
    seconds = con.execute("SELECT COALESCE(SUM(seconds), 0) FROM watch_sessions").fetchone()[0]
    cards = con.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    by_status = dict(con.execute("""
        SELECT status, COUNT(*) FROM (
            SELECT word, status FROM word_overrides
            UNION ALL
            SELECT word, status FROM anki_words WHERE word NOT IN (SELECT word FROM word_overrides)
        ) GROUP BY status
    """).fetchall())
    return {
        "hours_watched": seconds / 3600,
        "cards_made": cards,
        "known": by_status.get("known", 0),
        "learning": by_status.get("learning", 0),
        "ignored": by_status.get("ignored", 0),
    }
