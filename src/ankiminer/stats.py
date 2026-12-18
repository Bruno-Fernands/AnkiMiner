"""Numbers for the statistics page: plain queries over the local database. Word statuses come from the
caller (status(word) -> known / learning / unknown / ignored), so overrides and script conversion stay in
one place."""
import re
import sqlite3
from datetime import date, timedelta

from . import db

TIERS = (1000, 2000, 5000, 10000, 20000)  # "Top 1k" ... of a frequency list
WEEKLY_AFTER = 120  # longer periods are charted per week
_SENSE = re.compile(r"\s*[(（]\d+[)）]$")  # BLCU lists one entry per sense: 了, 了 (2), 了 (3)
_HAN_ONLY = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0003134f]+")


def _word(term: str) -> str | None:
    """The word of a list entry (no byte-order mark or sense number), or None for non-Chinese entries."""
    word = _SENSE.sub("", term.strip("\ufeff \t"))
    return word if _HAN_ONLY.fullmatch(word) else None


def first_day(con: sqlite3.Connection, today: date, days: int) -> date:
    """Start of the period: the last `days` days, or with days <= 0 since the first thing recorded."""
    if days > 0:
        return today - timedelta(days=days - 1)
    starts = [r[0][:10] for r in con.execute("""SELECT MIN(started_at) FROM watch_sessions UNION ALL
                                                SELECT MIN(created_at) FROM cards UNION ALL
                                                SELECT MIN(day) FROM vocab_history""") if r[0]]
    return min((date.fromisoformat(s) for s in starts), default=today)


def time_series(con: sqlite3.Connection, first: date, today: date) -> tuple[list[dict], bool]:
    """Seconds watched and cards made per day, or per week (from Monday) when the period is long."""
    days = db.activity(con, today, (today - first).days + 1)
    if len(days) <= WEEKLY_AFTER:
        return days, False
    weeks: dict[str, dict] = {}
    for d in days:
        day = date.fromisoformat(d["date"])
        week = weeks.setdefault((day - timedelta(days=day.weekday())).isoformat(), {"seconds": 0.0, "cards": 0})
        week["seconds"] += d["seconds"]
        week["cards"] += d["cards"]
    return [{"date": k, **v} for k, v in weeks.items()], True


def streaks(con: sqlite3.Connection, today: date) -> tuple[int, int]:
    """(longest, current) runs of days with player time or cards; today doesn't break the current one yet."""
    active = {date.fromisoformat(r[0]) for r in con.execute(
        "SELECT substr(started_at, 1, 10) FROM watch_sessions UNION SELECT substr(created_at, 1, 10) FROM cards")}
    longest = run = 0
    for day in sorted(active):
        run = run + 1 if day - timedelta(days=1) in active else 1
        longest = max(longest, run)
    current, day = 0, today if today in active else today - timedelta(days=1)
    while day in active:
        current += 1
        day -= timedelta(days=1)
    return longest, current


def active_days(con: sqlite3.Connection, first: date) -> int:
    return con.execute("""SELECT COUNT(*) FROM (SELECT substr(started_at, 1, 10) FROM watch_sessions WHERE started_at >= ?
                          UNION SELECT substr(created_at, 1, 10) FROM cards WHERE created_at >= ?)""",
                       (first.isoformat(), first.isoformat())).fetchone()[0]


def active_hour(con: sqlite3.Connection, first: date) -> int | None:
    """Hour of the day (0-23) with the most player time since `first`."""
    row = con.execute("""SELECT CAST(substr(started_at, 12, 2) AS INTEGER) AS hour FROM watch_sessions
                         WHERE started_at >= ? GROUP BY hour ORDER BY SUM(seconds) DESC LIMIT 1""",
                      (first.isoformat(),)).fetchone()
    return row[0] if row else None


def vocabulary(con: sqlite3.Connection, first: date) -> list[dict]:
    """Words in Anki per day since `first` (days before the first card count as zero)."""
    rows = con.execute("SELECT day, known, learning FROM vocab_history WHERE day >= ? ORDER BY day",
                       (first.isoformat(),)).fetchall()
    return [{"date": d, "known": k, "learning": l} for d, k, l in rows]


def _ranked(con: sqlite3.Connection, dict_id: int, limit: int) -> list[str]:
    # shortcut: assumes the list is a rank (1 = most frequent), like BLCU and most Yomitan lists; one with
    # occurrence counts would come out backwards: sort by the dictionary's declared kind when one shows up
    ranked, seen = [], set()
    for (term,) in con.execute("""SELECT term FROM dict_frequencies WHERE dict_id = ? AND value IS NOT NULL
                                  GROUP BY term ORDER BY MIN(value), term""", (dict_id,)):
        word = _word(term)
        if word and word not in seen:
            seen.add(word)
            ranked.append(word)
            if len(ranked) == limit:
                break
    return ranked


def _count(words, status) -> dict:
    known = learning = 0
    for w in words:
        s = status(w)
        known += s in ("known", "ignored")
        learning += s == "learning"
    return {"total": len(words), "known": known, "learning": learning}


def frequency_coverage(con: sqlite3.Connection, dict_id: int, status) -> list[dict]:
    """How much of the top 1k, 2k, ... of a frequency list is known or learning."""
    ranked = _ranked(con, dict_id, max(TIERS))
    tiers = [t for t in TIERS if t <= len(ranked)] or ([len(ranked)] if ranked else [])
    return [{"label": f"Top {t // 1000}k" if t >= 1000 else f"Top {t}", "top": t, **_count(ranked[:t], status)}
            for t in tiers]


def missing_frequent(con: sqlite3.Connection, dict_id: int, top: int, status, limit: int = 300) -> list[str]:
    """Unknown words among the `top` most frequent, most frequent first."""
    return [w for w in _ranked(con, dict_id, top) if status(w) == "unknown"][:limit]


def _levels(con: sqlite3.Connection, dict_id: int) -> dict[int, list[str]]:
    levels: dict[int, list[str]] = {}
    seen = set()
    for term, level in con.execute("""SELECT term, CAST(MIN(value) AS INTEGER) AS level FROM dict_frequencies
                                      WHERE dict_id = ? AND value IS NOT NULL GROUP BY term ORDER BY level, term""", (dict_id,)):
        word = _word(term)
        if word and word not in seen:  # a word in two levels counts in the lower one
            seen.add(word)
            levels.setdefault(level, []).append(word)
    return levels


def hsk_levels(con: sqlite3.Connection, dict_id: int, status) -> list[dict]:
    levels = _levels(con, dict_id)
    top = max(levels, default=0)
    return [{"label": f"HSK {n}–9" if n == 7 and top == 7 else f"HSK {n}", "level": n, **_count(words, status)}
            for n, words in sorted(levels.items())]


def missing_hsk(con: sqlite3.Connection, dict_id: int, level: int, status, limit: int = 300) -> list[str]:
    return [w for w in _levels(con, dict_id).get(level, []) if status(w) == "unknown"][:limit]


def mined(con: sqlite3.Connection, interval_of, known_days: int) -> dict:
    """State in Anki of the words AnkiMiner made cards for. interval_of(word): best review interval in days
    (0 for new or still in learning steps), None when the word is no longer in Anki."""
    out = {"new": 0, "learning": 0, "young": 0, "known": 0, "gone": 0}
    for (word,) in con.execute("SELECT DISTINCT word FROM cards"):
        ivl = interval_of(word)
        key = ("gone" if ivl is None else "new" if ivl <= 0 else "known" if ivl >= known_days
               else "learning" if ivl < 7 else "young")
        out[key] += 1
    return out


def cards_by_media(con: sqlite3.Connection) -> dict[str, int]:
    return dict(con.execute("SELECT media_key, COUNT(*) FROM cards WHERE media_key != '' GROUP BY media_key"))
