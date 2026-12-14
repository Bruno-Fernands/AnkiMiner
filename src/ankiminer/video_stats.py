"""Whole-subtitle statistics: how much of a video you already understand."""

import subprocess
from collections import Counter
from pathlib import Path

import pysubs2

from . import chinese

# Chinese subtitle files are often GBK (gb18030 is its superset) or Big5 instead of UTF-8. Both legacy
# encodings decode each other's bytes without errors, so the one yielding more common characters wins.
_COMMON = set(
    "的一是不了人我在有他这个们中来上大为和国地到以说时要就出会可也你对生能而子那得于着下自之年过发后作里用道"
    "行所然家种事成方多经么去法学如都同现当没动面起看定天分还进好小部其些主样理心她本前开但因只从想实"
    "這個們來說為國會對時麼還現點進後動種經頭問間開長聽讓沒嗎妳給見覺過"
)
_FORMATS = {".srt": "srt", ".ass": "ass", ".ssa": "ssa", ".vtt": "vtt", ".sub": "microdvd"}

# image-based subtitle codecs have no text to read (they'd need OCR)
_BITMAP_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}


class SubtitleError(Exception):
    pass


def load_lines(video_path: str, track: dict) -> list[tuple[float, str]]:
    """(start seconds, text) for every subtitle line of an mpv track (external file or embedded stream)."""
    if track.get("codec") in _BITMAP_CODECS:
        raise SubtitleError("legenda em imagem (sem texto)")
    if track.get("external"):
        subs = _read_file(Path(track["externalFilename"]))
    else:
        out = subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", video_path,
             "-map", f"0:{track['ffIndex']}", "-f", "srt", "-"],
            capture_output=True, text=True, timeout=120,
        )
        if out.returncode != 0:
            raise SubtitleError(out.stderr.strip() or "ffmpeg falhou ao extrair a legenda")
        subs = pysubs2.SSAFile.from_string(out.stdout)

    lines, seen = [], set()
    for event in sorted(subs, key=lambda e: e.start):
        text = event.plaintext.strip()
        # ASS files repeat lines across layers / effects; count each line once
        if event.is_comment or not text or (event.start, text) in seen:
            continue
        seen.add((event.start, text))
        lines.append((event.start / 1000, text))
    return lines


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    candidates = []
    for encoding in ("gb18030", "big5"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        candidates.append((sum(ch in _COMMON for ch in text), text))
    if not candidates:
        raise SubtitleError("codificação da legenda não reconhecida")
    return max(candidates, key=lambda c: c[0])[1]  # ties keep gb18030, the more common one


def _read_file(path: Path) -> pysubs2.SSAFile:
    return pysubs2.SSAFile.from_string(decode(path.read_bytes()), format_=_FORMATS.get(path.suffix.lower()))


def segment(lines: list[tuple[float, str]], to_simplified) -> list[tuple[float, list[str]]]:
    """(start, simplified words) per line; the slow part, done once per track."""
    return [(start, [t["word"] for t in chinese.tokenize(text, to_simplified)[1] if t["word"]]) for start, text in lines]


def compute(segmented: list[tuple[float, list[str]]], status) -> dict:
    """status(word) -> known / learning / unknown / ignored. Ignored words count as understood."""
    tokens = Counter(w for _, words in segmented for w in words)
    if not tokens:
        return {"hasChinese": False}

    by_status = Counter()
    for word, n in tokens.items():
        by_status[status(word)] += n
    understood = by_status["known"] + by_status["ignored"]

    unique = Counter(status(w) for w in tokens)
    comprehensible, one_unknown = 0, []
    for start, words in segmented:
        if not words:
            continue
        unknown = sum(status(w) == "unknown" for w in words)
        comprehensible += unknown == 0
        if unknown == 1:
            one_unknown.append(start)

    first_seen: dict[str, float] = {}
    for start, words in segmented:
        for w in words:
            first_seen.setdefault(w, start)
    top_unknown = [
        {"word": w, "count": n, "firstAt": first_seen[w]}
        for w, n in tokens.most_common()
        if status(w) == "unknown"
    ][:40]

    lines_with_words = sum(1 for _, words in segmented if words)
    return {
        "hasChinese": True,
        "coverage": understood / sum(tokens.values()),  # share of all word occurrences you understand
        "uniqueWords": len(tokens),
        "uniqueKnown": unique["known"] + unique["ignored"],
        "uniqueLearning": unique["learning"],
        "uniqueUnknown": unique["unknown"],
        "lines": lines_with_words,
        "comprehensibleLines": comprehensible,
        "oneUnknownLines": one_unknown,  # start times of lines with exactly one unknown word (i+1)
        "topUnknown": top_unknown,
    }
