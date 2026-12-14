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


def extract_word(value: str) -> str | None:
    """First run of hanzi in a field, after dropping pinyin annotations, sound tags and HTML."""
    text = _TAGS.sub("", _BRACKETS.sub("", _RT.sub("", value)))
    m = _HAN.search(text)
    return m.group() if m else None


def card_word(card: dict, field_names: list[str]) -> str | None:
    fields = {name.lower(): f["value"] for name, f in card["fields"].items()}
    for name in field_names:
        word = extract_word(fields.get(name.lower(), ""))
        if word:
            return word
    return None


def classify(cards: list[dict], field_names: list[str], known_days: int) -> tuple[dict[str, tuple[str, int]], int]:
    """Returns ({word: (status, best_interval)}, cards_without_word).

    A word is "known" if any of its review cards has interval >= known_days,
    "learning" if any card was already studied, otherwise "new" (in Anki, never studied).
    """
    best: dict[str, int] = {}  # word -> best review interval, -1 = only new cards
    skipped = 0
    for card in cards:
        word = card_word(card, field_names)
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
