"""Word segmentation for subtitle lines."""

import re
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


def pinyin(word: str, reading_of) -> str:
    """reading_of(word) -> dictionary reading or None. Dictionaries know neutral tones (事情 shìqing) that
    pypinyin misses; single characters have many dictionary readings (说 shuì/shuō), so pypinyin picks those."""
    if len(word) > 1 and (reading := reading_of(word)):
        return reading.replace(" ", "")
    syllables = lazy_pinyin(word, style=Style.TONE)
    if len(syllables) != len(word):
        return "".join(syllables)
    return "".join(_PARTICLES.get(ch, py) if len(word) == 1 or ch == "得" else py for ch, py in zip(word, syllables))


def sentence_pinyin(tokens: list[dict], reading_of) -> str:
    """Words joined the Hanyu Pinyin way (wǒ juéde nǐ shuōdeduì), punctuation kept."""
    return "".join(" " + pinyin(t["word"], reading_of) if t["word"] else t["text"] for t in tokens).strip()
