"""CC-CEDICT (CC BY-SA 4.0, mdbg.net): download, parse, look up, and pinyin with tone marks."""

import gzip
import re
import urllib.request
from pathlib import Path

CEDICT_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz"
MAX_WORD_LEN = 8  # longest headword we try when matching inside a sentence

_LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/$")
_SYLLABLE = re.compile(r"([A-Za-züÜ:]+)([1-5])")
_REFERENCE = re.compile(r"\[([^\]]+)\]")  # pinyin inside definitions: 綠帽子|绿帽子[lu:4 mao4 zi5]
_MARKS = {"a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "ü": "ǖǘǚǜ"}


def download(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(CEDICT_URL, timeout=120) as resp:
        data = gzip.decompress(resp.read())
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)  # never leave a half-written dictionary behind


def _mark_syllable(match: re.Match) -> str:
    syl, tone = match.group(1).replace("u:", "ü").replace("U:", "Ü"), int(match.group(2))
    if tone == 5:
        return syl
    lower = syl.lower()
    # rule: a or e takes the mark; in "ou" the o does; otherwise the last vowel
    if "a" in lower:
        i = lower.index("a")
    elif "e" in lower:
        i = lower.index("e")
    elif "ou" in lower:
        i = lower.index("o")
    else:
        i = max((lower.rfind(v) for v in "iouü"), default=-1)
        if i < 0:
            return match.group(0)  # no vowel to mark, e.g. "m2": keep the tone number
    marked = _MARKS[lower[i]][tone - 1]
    return syl[:i] + (marked.upper() if syl[i].isupper() else marked) + syl[i + 1 :]


def pinyin_marks(numbered: str) -> str:
    """'shang4 dang4' -> 'shàng dàng'."""
    return _SYLLABLE.sub(_mark_syllable, numbered)


class Dictionary:
    def __init__(self, lines):
        self._by_word: dict[str, list[dict]] = {}
        for line in lines:
            m = _LINE.match(line.strip())
            if not m:
                continue  # comments and malformed lines
            trad, simp, pinyin, defs = m.groups()
            definitions = [_REFERENCE.sub(lambda r: f"[{pinyin_marks(r.group(1))}]", d) for d in defs.split("/")]
            entry = {"traditional": trad, "simplified": simp, "pinyin": pinyin_marks(pinyin), "definitions": definitions}
            self._by_word.setdefault(simp, []).append(entry)
            if trad != simp:
                self._by_word.setdefault(trad, []).append(entry)

    @classmethod
    def load(cls, path: Path) -> "Dictionary":
        with path.open(encoding="utf-8") as f:
            return cls(f)

    def lookup(self, word: str) -> list[dict]:
        # common-word readings first; capitalised pinyin marks proper nouns (surnames, places)
        return sorted(self._by_word.get(word, []), key=lambda e: e["pinyin"][:1].isupper())

    def __contains__(self, word: str) -> bool:
        return word in self._by_word

    def words_around(self, sentence: str, start: int, end: int) -> list[dict]:
        """Dictionary words in sentence overlapping [start, end), longest first: other ways to read a click."""
        found = []
        for i in range(max(0, start - MAX_WORD_LEN + 1), end):
            for j in range(max(i + 1, start + 1), min(len(sentence), i + MAX_WORD_LEN) + 1):
                if sentence[i:j] in self._by_word:
                    found.append({"word": sentence[i:j], "start": i, "end": j})
        return sorted(found, key=lambda w: (-len(w["word"]), w["start"]))
