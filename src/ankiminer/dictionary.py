"""Dictionaries stored in SQLite: the built-in CC-CEDICT plus any Yomitan zip (definitions and/or frequencies)."""

import gzip
import json
import re
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

# CC-CEDICT is CC BY-SA 4.0, published by mdbg.net
CEDICT_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz"
CEDICT_TITLE = "CC-CEDICT"
MAX_WORD_LEN = 8  # longest headword we try when matching inside a sentence

_LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/$")
_SYLLABLE = re.compile(r"([A-Za-züÜ:]+)([1-5])")
_REFERENCE = re.compile(r"\[([^\]]+)\]")  # pinyin inside definitions: 綠帽子|绿帽子[lu:4 mao4 zi5]
_MARKS = {"a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "ü": "ǖǘǚǜ"}
_BANK = re.compile(r"^(term_bank|term_meta_bank)_\d+\.json$")  # top level only: skips __MACOSX/ copies
_BLOCK_TAGS = {"div", "li", "p", "tr", "br", "ul", "ol", "summary", "details"}


class DictionaryError(Exception):
    pass


# --- pinyin --------------------------------------------------------------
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


# --- importing -------------------------------------------------------------
def download_cedict() -> list[str]:
    with urllib.request.urlopen(CEDICT_URL, timeout=120) as resp:
        return gzip.decompress(resp.read()).decode("utf-8").splitlines()


def import_cedict(con: sqlite3.Connection, lines) -> int:
    rows = []
    for line in lines:
        m = _LINE.match(line.strip())
        if not m:
            continue  # comments and malformed lines
        trad, simp, pinyin, defs = m.groups()
        definitions = json.dumps(
            [_REFERENCE.sub(lambda r: f"[{pinyin_marks(r.group(1))}]", d) for d in defs.split("/")], ensure_ascii=False
        )
        reading = pinyin_marks(pinyin)
        score = -1 if pinyin[:1].isupper() else 0  # proper nouns (capitalised pinyin) after common readings
        rows.append((simp, reading, trad if trad != simp else "", definitions, score))
        if trad != simp:
            rows.append((trad, reading, simp, definitions, score))
    return _store(con, CEDICT_TITLE, True, rows, [])


def _content_text(node) -> str:
    """Yomitan structured content -> plain text, one line per block element."""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_content_text(n) for n in node)
    if isinstance(node, dict):
        if node.get("tag") == "img":
            return ""
        inner = _content_text(node.get("content", ""))
        return f"\n{inner}\n" if node.get("tag") in _BLOCK_TAGS else inner
    return ""


def glossary_lines(glossary: list) -> list[str]:
    lines = []
    for g in glossary:
        if isinstance(g, str):
            text = g
        elif isinstance(g, dict) and g.get("type") == "text":
            text = g.get("text", "")
        elif isinstance(g, dict) and g.get("type") == "structured-content":
            text = _content_text(g.get("content", ""))
        else:
            continue  # images, deinflection info
        lines += [ln.strip() for ln in text.split("\n")]
    # drop empty lines and the 【headword】 line some dictionaries repeat inside the definition
    return [ln for ln in lines if ln and not (ln.startswith("【") and ln.endswith("】"))]


def frequency(data) -> tuple[float | None, str] | None:
    """Yomitan freq data: 123, "123", {value, displayValue}, or {reading, frequency: ...}."""
    if isinstance(data, bool):
        return None
    if isinstance(data, (int, float)):
        return float(data), f"{data:g}"
    if isinstance(data, str):
        return None, data
    if isinstance(data, dict):
        if "frequency" in data:
            return frequency(data["frequency"])
        value = data.get("value")
        number = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
        return number, str(data.get("displayValue") or (f"{value:g}" if number is not None else ""))
    return None


def import_yomitan(con: sqlite3.Connection, zip_path: Path) -> dict:
    try:
        z = zipfile.ZipFile(zip_path)
        index = json.loads(z.read("index.json"))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise DictionaryError("not a Yomitan dictionary (no index.json)") from e
    title = str(index.get("title") or Path(zip_path).stem)

    terms, freqs = [], []
    for name in sorted(n for n in z.namelist() if _BANK.match(n)):
        for entry in json.loads(z.read(name)):
            if name.startswith("term_meta_bank"):
                # [term, "freq", data]; pitch / ipa entries are ignored
                if len(entry) >= 3 and entry[1] == "freq" and (f := frequency(entry[2])):
                    freqs.append((entry[0].strip("\ufeff "), *f))  # some lists start with a byte-order mark
            elif len(entry) >= 6:
                # [term, reading, definitionTags, rules, score, glossary, sequence, termTags]
                lines = glossary_lines(entry[5])
                if lines:
                    score = entry[4] if isinstance(entry[4], int) else 0
                    terms.append((entry[0], entry[1] or "", "", json.dumps(lines, ensure_ascii=False), score))
    if not terms and not freqs:
        raise DictionaryError(f"“{title}” has no definitions or frequencies")
    dict_id = _store(con, title, False, terms, freqs)
    return {"id": dict_id, "title": title, "terms": len(terms), "frequencies": len(freqs)}


def _store(con, title, builtin, terms, freqs) -> int:
    with con:  # all or nothing: an interrupted import leaves no half dictionary
        dict_id = con.execute(
            "INSERT INTO dictionaries (title, builtin, terms, frequencies) VALUES (?, ?, ?, ?)",
            (title, int(builtin), len(terms), len(freqs)),
        ).lastrowid
        con.executemany(
            "INSERT INTO dict_terms (dict_id, term, reading, alt, definitions, score) VALUES (?, ?, ?, ?, ?, ?)",
            ((dict_id, *t) for t in terms),
        )
        con.executemany(
            "INSERT INTO dict_frequencies (dict_id, term, value, display) VALUES (?, ?, ?, ?)",
            ((dict_id, *f) for f in freqs),
        )
    return dict_id


def has_cedict(con: sqlite3.Connection) -> bool:
    return con.execute("SELECT 1 FROM dictionaries WHERE builtin = 1").fetchone() is not None


# --- managing and looking up --------------------------------------------
def list_dictionaries(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute("SELECT id, title, builtin, enabled, terms, frequencies FROM dictionaries ORDER BY id")
    return [
        {"id": i, "title": t, "builtin": bool(b), "enabled": bool(e), "terms": n, "frequencies": f}
        for i, t, b, e, n, f in rows
    ]


def set_enabled(con: sqlite3.Connection, dict_id: int, enabled: bool) -> None:
    with con:
        con.execute("UPDATE dictionaries SET enabled = ? WHERE id = ?", (int(enabled), dict_id))


def remove(con: sqlite3.Connection, dict_id: int) -> None:
    """The built-in CC-CEDICT can only be disabled: it would be imported again on the next start."""
    with con:
        if con.execute("SELECT builtin FROM dictionaries WHERE id = ?", (dict_id,)).fetchone() != (0,):
            return
        con.execute("DELETE FROM dict_terms WHERE dict_id = ?", (dict_id,))
        con.execute("DELETE FROM dict_frequencies WHERE dict_id = ?", (dict_id,))
        con.execute("DELETE FROM dictionaries WHERE id = ?", (dict_id,))


def _marks(values) -> str:
    return ",".join("?" * len(values))


def lookup(con: sqlite3.Connection, forms: list[str]) -> dict:
    """forms: the word as looked up (simplified) and as displayed. Definitions grouped by dictionary and
    frequencies, both only from enabled dictionaries, in dictionary order."""
    forms = list(dict.fromkeys(f for f in forms if f))
    if not forms:
        return {"frequencies": [], "dictionaries": []}
    frequencies: dict[int, dict] = {}
    for dict_id, title, display in con.execute(
        f"""SELECT d.id, d.title, f.display FROM dict_frequencies f JOIN dictionaries d ON d.id = f.dict_id
            WHERE d.enabled AND f.term IN ({_marks(forms)}) ORDER BY d.id, f.value IS NULL, f.value""",
        forms,
    ):
        frequencies.setdefault(dict_id, {"dictionary": title, "display": display})  # best rank per dictionary

    groups: dict[int, dict] = {}
    for dict_id, title, term, reading, alt, definitions in con.execute(
        f"""SELECT d.id, d.title, t.term, t.reading, t.alt, t.definitions
            FROM dict_terms t JOIN dictionaries d ON d.id = t.dict_id
            WHERE d.enabled AND t.term IN ({_marks(forms)})
            ORDER BY d.id, t.score DESC, t.rowid""",
        forms,
    ):
        group = groups.setdefault(dict_id, {"dictionary": title, "entries": []})
        entry = {"term": term, "reading": reading, "alt": alt, "definitions": json.loads(definitions)}
        # CC-CEDICT stores each entry under both scripts; show it once
        if not any(e["reading"] == reading and e["definitions"] == entry["definitions"] for e in group["entries"]):
            group["entries"].append(entry)
    return {"frequencies": list(frequencies.values()), "dictionaries": list(groups.values())}


def reading(con: sqlite3.Connection, word: str) -> str | None:
    """CC-CEDICT reading of a word, common entries before proper nouns."""
    row = con.execute(
        """SELECT t.reading FROM dict_terms t JOIN dictionaries d ON d.id = t.dict_id
           WHERE d.builtin AND t.term = ? ORDER BY t.score DESC, t.rowid LIMIT 1""",
        (word,),
    ).fetchone()
    return row[0] if row else None


def words_around(con: sqlite3.Connection, sentences: list[str], start: int, end: int) -> list[dict]:
    """Dictionary words overlapping [start, end) in any of the sentences (same offsets: simplified and as
    displayed), longest first: other ways to read a click. Offsets index sentences[0]."""
    spans: dict[str, tuple[int, int]] = {}
    for sentence in sentences:
        for i in range(max(0, start - MAX_WORD_LEN + 1), end):
            for j in range(max(i + 1, start + 1), min(len(sentence), i + MAX_WORD_LEN) + 1):
                spans.setdefault(sentence[i:j], (i, j))
    if not spans:
        return []
    found = con.execute(
        f"""SELECT DISTINCT t.term FROM dict_terms t JOIN dictionaries d ON d.id = t.dict_id
            WHERE d.enabled AND t.term IN ({_marks(spans)})""",
        list(spans),
    ).fetchall()
    positions = sorted({spans[term] for (term,) in found}, key=lambda s: (s[0] - s[1], s[0]))
    return [{"word": sentences[0][i:j], "start": i, "end": j} for i, j in positions]
