import json
import re
import urllib.request
from datetime import date

VERSION_REQUEST = json.dumps({"action": "version", "version": 6}).encode()

# Anki card "type": 0 new, 1 learning, 2 review, 3 relearning
REVIEW = 2

_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0003134f]+")
_RT = re.compile(r"<rt>.*?</rt>", re.S)
_BRACKETS = re.compile(r"\[[^\]]*\]")  # [sound:x.mp3], pinyin like 上当[shang4 dang4]
_TAGS = re.compile(r"<[^>]+>")


class AnkiError(Exception):
    pass


def parse_version(body: bytes) -> int | None:
    """AnkiConnect answers {"result": 6, "error": null}; anything else means not connected."""
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("result"), int):
        return None
    return data["result"]


def invoke(url: str, action: str, **params):
    body = json.dumps({"action": action, "version": 6, "params": params}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    if data.get("error"):
        raise AnkiError(data["error"])
    return data["result"]


def fetch_cards(url: str, query: str, batch: int = 500) -> list[dict]:
    ids = invoke(url, "findCards", query=query)
    cards = []
    for i in range(0, len(ids), batch):
        cards += invoke(url, "cardsInfo", cards=ids[i : i + batch])
    return cards


def fetch_reviews(url: str, card_ids, batch: int = 500) -> dict[int, list[dict]]:
    """Review log of each card: [{"id": time in ms, "ivl": days (negative: seconds, in learning), ...}]."""
    ids, reviews = sorted(card_ids), {}
    for i in range(0, len(ids), batch):
        for card_id, log in invoke(url, "getReviewsOfCards", cards=[str(c) for c in ids[i : i + batch]]).items():
            reviews[int(card_id)] = log
    return reviews


def vocabulary_history(cards: list[tuple[dict, str]], reviews: dict[int, list[dict]], known_days: int,
                       today: date) -> list[tuple[str, int, int]]:
    """(day, known words, learning words) for every day from the first review to today, counted as classify()
    would have that day: a word is learning from its first card's creation (a card id is its creation time
    in ms) and known while one of its cards has a review interval >= known_days. Imported decks keep their
    authors' old card ids, so nothing starts before the collection's first review."""
    events: dict[str, list[tuple[int, int, int]]] = {}  # word -> [(time ms, card id, interval days)]
    for card, field in cards:
        if field not in card["fields"]:
            continue
        word = extract_word(card["fields"][field]["value"])
        if word is None:
            continue
        card_id = card["cardId"]
        events.setdefault(word, []).append((card_id, card_id, 0))
        events[word] += [(r["id"], card_id, max(0, r["ivl"])) for r in reviews.get(card_id, [])]
    if not events:
        return []
    reviewed = [r["id"] for log in reviews.values() for r in log]
    floor = min(reviewed) if reviewed else min(t for word_events in events.values() for t, _, _ in word_events)
    events = {w: [(max(t, floor), c, i) for t, c, i in word_events] for w, word_events in events.items()}
    first = date.fromtimestamp(floor / 1000)
    days = (today - first).days + 1
    changes = {"known": [0] * (days + 1), "learning": [0] * (days + 1)}  # +1 where a span starts, -1 after it
    for word_events in events.values():
        intervals, spans = {}, []  # spans: [(first day index, status)]
        for t, card_id, ivl in sorted(word_events):
            intervals[card_id] = ivl
            status = "known" if max(intervals.values()) >= known_days else "learning"
            day = min(days - 1, max(0, (date.fromtimestamp(t / 1000) - first).days))
            if spans and spans[-1][0] == day:
                spans[-1] = (day, status)  # the status at the end of the day counts
            elif not spans or spans[-1][1] != status:
                spans.append((day, status))
        for i, (day, status) in enumerate(spans):
            changes[status][day] += 1
            changes[status][spans[i + 1][0] if i + 1 < len(spans) else days] -= 1
    rows, known, learning = [], 0, 0
    for i in range(days):
        known += changes["known"][i]
        learning += changes["learning"][i]
        rows.append((date.fromordinal(first.toordinal() + i).isoformat(), known, learning))
    return rows


def _escape(name: str) -> str:
    """* and _ are wildcards in Anki search, and \\ and " would end the quoted term: escape them."""
    return re.sub(r'([\\"*_])', r"\\\1", name)


def _search_term(key: str, name: str) -> str:
    """Exact-name search term."""
    return f'{key}:"{_escape(name)}"'


def note_type_query(note_type: str) -> str:
    return _search_term("note", note_type)


def extract_word(value: str) -> str | None:
    """First run of hanzi in a field, after dropping pinyin annotations, sound tags and HTML."""
    text = _TAGS.sub("", _BRACKETS.sub("", _RT.sub("", value)))
    m = _HAN.search(text)
    return m.group() if m else None


def classify(cards: list[tuple[dict, str]], known_days: int) -> tuple[dict[str, tuple[str, int]], int]:
    """cards: (card, field holding the word). Returns ({word: (status, best_interval)}, cards_without_word).

    Cards whose note type lacks the field (renamed since it was configured) are skipped silently.

    A word is "known" if any of its review cards has interval >= known_days, otherwise "learning"
    (a card in the deck, even never studied, means you are learning it).
    """
    best: dict[str, int] = {}  # word -> best review interval (0 for new / learning cards)
    skipped = 0
    for card, field in cards:
        if field not in card["fields"]:
            continue
        word = extract_word(card["fields"][field]["value"])
        if word is None:
            skipped += 1
            continue
        ivl = card["interval"] if card["type"] == REVIEW else 0
        best[word] = max(best.get(word, 0), ivl)

    words = {w: ("known" if ivl >= known_days else "learning", ivl) for w, ivl in best.items()}
    return words, skipped


def find_notes(url: str, word: str, sources: list[dict], own_ids: list[int], call=None) -> list[int]:
    """Notes that hold this word: those whose configured field reads as exactly the word (the same reading
    the status sync uses), plus own_ids (cards AnkiMiner made) that still exist."""
    call = call or (lambda action, **params: invoke(url, action, **params))
    fields_by_type: dict[str, list[str]] = {}
    for src in sources:
        fields_by_type.setdefault(src["note_type"], []).append(src["field"])
    # the field search is a substring match (觉 finds 觉得 too), so every hit is checked below
    terms = [f'({note_type_query(src["note_type"])} "{_escape(src["field"])}:*{word}*")' for src in sources]
    if own_ids:
        terms.append("nid:" + ",".join(map(str, own_ids)))
    if not terms:
        return []
    ids = call("findNotes", query=" or ".join(terms))
    if not ids:
        return []
    return [n["noteId"] for n in call("notesInfo", notes=ids)
            if n and (n["noteId"] in own_ids or any(
                f in n["fields"] and extract_word(n["fields"][f]["value"]) == word
                for f in fields_by_type.get(n["modelName"], [])))]
