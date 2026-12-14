"""Word segmentation for subtitle lines."""

import re
import warnings

with warnings.catch_warnings():
    warnings.simplefilter("ignore", SyntaxWarning)  # jieba 0.42 has old-style regex escapes
    import jieba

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
