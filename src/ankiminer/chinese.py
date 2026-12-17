"""Word segmentation for subtitle lines."""

import re
import unicodedata
import warnings

with warnings.catch_warnings():
    warnings.simplefilter("ignore", SyntaxWarning)  # jieba 0.42 has old-style regex escapes
    import jieba
from pypinyin import Style, lazy_pinyin

jieba.setLogLevel(60)

_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0003134f]")


def initialize() -> None:
    jieba.initialize()  # ~1 s: loads jieba's dictionary


def tokenize(display: str, to_simplified) -> tuple[str, list[dict]]:
    """Split a subtitle line into words.

    jieba works on simplified text, so we segment the simplified form and slice the displayed
    text at the same offsets. Returns (simplified sentence, tokens); token["word"] is the
    simplified word used for lookups, or "" for punctuation, latin text and spaces.
    """
    sentence = to_simplified(display)
    if len(sentence) != len(display):  # a rare phrase-level conversion changed the length
        sentence = display
    tokens, pos = [], 0
    for piece in jieba.cut(sentence, HMM=False):  # HMM guesses unseen words and splits 他长|得 wrongly
        end = pos + len(piece)
        tokens.append({"text": display[pos:end], "word": piece if _HAN.search(piece) else "", "start": pos, "end": end})
        pos = end
    return sentence, tokens


# shortcut: standalone 的/得/地 are read as the particle "de"; the rarer děi/dì/dí need a fix by hand on the card
_PARTICLES = {"的": "de", "得": "de", "地": "de"}


def _syllables(word: str, reading_of) -> list[str]:
    """reading_of(word) -> dictionary reading or None. Dictionaries know neutral tones (事情 shìqing) that
    pypinyin misses; single characters have many dictionary readings (说 shuì/shuō), so pypinyin picks those."""
    if len(word) > 1 and (reading := reading_of(word)):
        return reading.split()
    syllables = lazy_pinyin(word, style=Style.TONE)
    if len(syllables) != len(word):
        return syllables
    return [_PARTICLES.get(ch, py) if len(word) == 1 or ch == "得" else py for ch, py in zip(word, syllables)]


def pinyin(word: str, reading_of) -> str:
    return "".join(_syllables(word, reading_of))


_TONE_MARKS = {"\u0304": 1, "\u0301": 2, "\u030c": 3, "\u0300": 4}  # combining macron, acute, caron, grave


def tones(word: str, reading_of) -> list[int]:
    """Tone of each character (1-4, 5 = neutral), from the same reading as pinyin(); [] when no reading
    lines up one syllable per character."""
    syllables = _syllables(word, reading_of)
    if len(syllables) != len(word):  # a dictionary reading without spaces (juéde): ask pypinyin instead
        syllables = _syllables(word, lambda _: None)
    if len(syllables) != len(word):
        return []
    return [next((_TONE_MARKS[c] for c in unicodedata.normalize("NFD", s) if c in _TONE_MARKS), 5) for s in syllables]


def sentence_pinyin(tokens: list[dict], reading_of) -> str:
    """Words joined the Hanyu Pinyin way (wǒ juéde nǐ shuōdeduì), punctuation kept."""
    return "".join(" " + pinyin(t["word"], reading_of) if t["word"] else t["text"] for t in tokens).strip()
