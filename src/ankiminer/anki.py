import json
import re
import urllib.request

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


def _search_term(key: str, name: str) -> str:
    """Exact-name search term; * and _ are wildcards in Anki search, so escape them."""
    escaped = re.sub(r'([\\"*_])', r"\\\1", name)
    return f'{key}:"{escaped}"'


def deck_query(deck: str) -> str:
    return _search_term("deck", deck)  # includes subdecks, like Anki's browser


def multi(url: str, calls: list[tuple[str, dict]]) -> list:
    """Several actions in one request; each AnkiConnect round trip is slow."""
    results = invoke(url, "multi", actions=[{"action": a, "params": p} for a, p in calls])
    for r in results:
        if isinstance(r, dict) and r.get("error"):
            raise AnkiError(r["error"])
    return [r["result"] if isinstance(r, dict) and "result" in r else r for r in results]


def deck_fields(url: str, deck: str) -> list[str]:
    """Field names of every note type that has notes in this deck."""
    models = invoke(url, "modelNames")
    found = multi(url, [("findNotes", {"query": f"{deck_query(deck)} {_search_term('note', m)}"}) for m in models])
    used = [m for m, notes in zip(models, found) if notes]
    fields: list[str] = []
    for names in multi(url, [("modelFieldNames", {"modelName": m}) for m in used]):
        fields += [f for f in names if f not in fields]
    return fields


def extract_word(value: str) -> str | None:
    """First run of hanzi in a field, after dropping pinyin annotations, sound tags and HTML."""
    text = _TAGS.sub("", _BRACKETS.sub("", _RT.sub("", value)))
    m = _HAN.search(text)
    return m.group() if m else None


def classify(cards: list[tuple[dict, str]], known_days: int) -> tuple[dict[str, tuple[str, int]], int]:
    """cards: (card, field holding the word). Returns ({word: (status, best_interval)}, cards_without_word).

    Cards whose note type lacks the field are skipped silently: decks often mix note types.

    A word is "known" if any of its review cards has interval >= known_days,
    "learning" if any card was already studied, otherwise "new" (in Anki, never studied).
    """
    best: dict[str, int] = {}  # word -> best review interval, -1 = only new cards
    skipped = 0
    for card, field in cards:
        if field not in card["fields"]:
            continue
        word = extract_word(card["fields"][field]["value"])
        if word is None:
            skipped += 1
            continue
        if card["type"] == REVIEW:
            ivl = card["interval"]
        elif card["type"] == 0:
            ivl = -1
        else:
            ivl = 0  # learning / relearning
        best[word] = max(best.get(word, -1), ivl)

    words = {}
    for word, ivl in best.items():
        status = "known" if ivl >= known_days else "learning" if ivl >= 0 else "new"
        words[word] = (status, max(ivl, 0))
    return words, skipped
