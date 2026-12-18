"""Run with: uv run python tests/test_core.py"""
import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

import opencc

from ankiminer import anki, chinese, config, db, dictionary

# AnkiConnect reply parsing
assert anki.parse_version(b'{"result": 6, "error": null}') == 6
assert anki.parse_version(b'{"result": null, "error": "boom"}') is None
assert anki.parse_version(b"not json") is None
assert anki.parse_version(b"[6]") is None

# word extraction from real-looking field values
assert anki.extract_word("上当[shang4 dang4;动词]") == "上当"
assert anki.extract_word("<b><t>总分</t></b>") == "总分"
assert anki.extract_word("<ruby>学<rt>xué</rt>习<rt>xí</rt></ruby>") == "学习"
assert anki.extract_word("[sound:abc.mp3]") is None
assert anki.extract_word("恋爱 (romantic) love") == "恋爱"

def card(fields, type_, ivl):
    return {"fields": {k: {"value": v, "order": i} for i, (k, v) in enumerate(fields.items())},
            "type": type_, "interval": ivl}

cards = [
    (card({"Expression": "上当[shang4 dang4]"}, 2, 30), "Expression"),  # known
    (card({"Simplified": "恋爱", "Expression": "x"}, 2, 5), "Simplified"),  # learning (review, short ivl)
    (card({"Expression": "恋爱"}, 2, 40), "Expression"),  # same word in another note type -> known wins
    (card({"Expression": "总分"}, 1, 0), "Expression"),  # learning
    (card({"Expression": "新词"}, 0, 0), "Expression"),  # in the deck, never studied -> learning
    (card({"Expression": "hello"}, 2, 100), "Expression"),  # no hanzi -> skipped
    (card({"Front": "汉字"}, 2, 100), "Expression"),  # field renamed in Anki -> ignored, not counted
]
words, skipped = anki.classify(cards, 21)
assert words == {"上当": ("known", 30), "恋爱": ("known", 40), "总分": ("learning", 0), "新词": ("learning", 0)}, words
assert skipped == 1

# notes that already hold a word: substring hits are re-read exactly, AnkiMiner's own cards count as they are
asked = []
def fake_anki(action, **params):
    asked.append(params)
    return [1, 2, 3] if action == "findNotes" else [
        {"noteId": 1, "modelName": "HSK", "fields": {"Simple_field": {"value": "<b>觉得</b>"}}},
        {"noteId": 2, "modelName": "HSK", "fields": {"Simple_field": {"value": "觉"}}},  # a substring hit, dropped on re-reading
        {"noteId": 3, "modelName": "Mining", "fields": {"Word": {"value": "觉得"}}}]
assert anki.find_notes("", "觉得", [{"note_type": "HSK", "field": "Simple_field"}], [3], call=fake_anki) == [1, 3]
assert asked[0]["query"] == '(note:"HSK" "Simple\\_field:*觉得*") or nid:3', asked[0]["query"]
assert anki.find_notes("", "觉得", [], [], call=fake_anki) == []  # nothing to search: Anki isn't asked

# note type names are searched literally (Anki treats * and _ as wildcards)
assert anki.note_type_query("Copy: Migaku Chinese Simplified") == 'note:"Copy: Migaku Chinese Simplified"'
assert anki.note_type_query('a"b*c_d') == 'note:"a\\"b\\*c\\_d"'

# config: defaults when missing, roundtrip, new defaults merged into old files
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "sub" / "config.json"
    assert config.load(p) == config.DEFAULTS
    config.save({"anki_url": "http://x:1", "old_key": 1}, p)
    assert config.load(p)["anki_url"] == "http://x:1"
    assert "old_key" not in config.load(p)
    config.save({"card": {"note_type": "M", "deck": "D", "fields": {"word": "Front", "picture": ""}}}, p)
    assert config.load(p)["card"] == {"note_type": "M", "deck": "D", "field_items": {"Front": "word"},
                                      "voice": "zh-CN-XiaoxiaoNeural"}

# db: empty stats, then sums; manual statuses win over Anki
con = db.connect(Path(":memory:"))
assert db.stats(con) == {"hours_watched": 0, "cards_made": 0, "known": 0, "learning": 0, "ignored": 0}
db.add_watch_session(con, "2026-12-14T10:00:00", 5400)
con.execute("INSERT INTO cards (created_at, word) VALUES ('t', '学习')")
db.replace_anki_words(con, words)
db.replace_anki_words(con, words)  # re-sync replaces, doesn't duplicate
assert db.stats(con) == {"hours_watched": 1.5, "cards_made": 1, "known": 2, "learning": 2, "ignored": 0}
db.set_override(con, "啊", "ignored")
db.set_override(con, "你", "known")
db.set_override(con, "总分", "unknown")  # Anki says learning, user says unknown
db.set_override(con, "你", "known")  # idempotent
assert db.word_overrides(con) == {"啊": "ignored", "你": "known", "总分": "unknown"}
assert db.stats(con) == {"hours_watched": 1.5, "cards_made": 1, "known": 3, "learning": 1, "ignored": 1}
try:
    db.set_override(con, "x", "new")
    raise AssertionError("invalid status accepted")
except ValueError:
    pass

# db migration from the previous schema: ignored_words table and 'new' Anki status
with tempfile.TemporaryDirectory() as d:
    old = sqlite3.connect(Path(d) / "old.db")
    old.executescript("""
        CREATE TABLE anki_words (word TEXT PRIMARY KEY,
            status TEXT NOT NULL CHECK (status IN ('known', 'learning', 'new')), interval INTEGER NOT NULL);
        INSERT INTO anki_words VALUES ('新词', 'new', 0), ('上当', 'known', 30);
        CREATE TABLE ignored_words (word TEXT PRIMARY KEY);
        INSERT INTO ignored_words VALUES ('啊');
    """)
    old.commit()
    old.close()
    migrated = db.connect(Path(d) / "old.db")
    assert db.word_overrides(migrated) == {"啊": "ignored"}
    assert db.anki_word_status(migrated) == {"新词": "learning", "上当": "known"}
    db.connect(Path(d) / "old.db")  # running the migration twice is harmless

# pinyin tone marks
assert dictionary.pinyin_marks("shang4 dang4") == "shàng dàng"
assert dictionary.pinyin_marks("nu:3 hai2 zi5") == "nǚ hái zi"
assert dictionary.pinyin_marks("gou3 xiu1 dui4 liu2") == "gǒu xiū duì liú"
assert dictionary.pinyin_marks("Bei3 jing1") == "Běi jīng"
assert dictionary.pinyin_marks("r5 m2") == "r m2"  # no vowel: left as is

# CC-CEDICT parsing and lookups
con = db.connect(Path(":memory:"))
dictionary.import_cedict(con, [
    "# comment",
    "上當 上当 [shang4 dang4] /taken in (by sb's deceit)/to be fooled/",
    "帥 帅 [Shuai4] /surname Shuai/",
    "帥 帅 [shuai4] /handsome/",
    "會 会 [hui4] /can/",
    "上 上 [shang4] /on/",
    "綠 绿 [lu:4] /green/see 綠帽子|绿帽子[lu:4 mao4 zi5]/",
])
assert dictionary.has_cedict(con)
cedict = dictionary.lookup(con, ["上当"])["dictionaries"]
assert cedict == [{"dictionary": "CC-CEDICT", "entries": [{"term": "上当", "reading": "shàng dàng", "alt": "上當",
                   "definitions": ["taken in (by sb's deceit)", "to be fooled"]}]}], cedict
assert dictionary.lookup(con, ["上當"])["dictionaries"][0]["entries"][0]["alt"] == "上当"  # traditional works too
assert dictionary.lookup(con, ["上当", "上當"])["dictionaries"][0]["entries"].__len__() == 1  # shown once
assert [e["reading"] for e in dictionary.lookup(con, ["帅"])["dictionaries"][0]["entries"]] == ["shuài", "Shuài"]
assert dictionary.lookup(con, ["绿"])["dictionaries"][0]["entries"][0]["definitions"][1] == "see 綠帽子|绿帽子[lǜ mào zi]"
assert dictionary.lookup(con, ["nothing"]) == {"frequencies": [], "dictionaries": []}
around = dictionary.words_around(con, ["我会上当吗", "我會上當嗎"], 1, 3)  # jieba's wrong token 会上
assert [w["word"] for w in around] == ["上当", "会", "上"], around
assert around[0] == {"word": "上当", "start": 2, "end": 4}

# Yomitan import: definitions (plain and structured), frequencies in every shape, junk files skipped
with tempfile.TemporaryDirectory() as d:
    path = Path(d) / "dict.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("index.json", json.dumps({"title": "Teste", "format": 3}))
        z.writestr("term_bank_1.json", json.dumps([
            ["上当", "shàngdàng", "", "", 0, ["动。受骗吃亏。"], 1, ""],
            ["帅", "shuài", "", "", 0, [{"type": "structured-content", "content": [
                {"tag": "div", "content": "【帥・帅】"},
                {"tag": "ul", "content": [{"tag": "li", "content": "handsome"}, {"tag": "li", "content": [
                    "cool ", {"tag": "span", "content": "(coll.)"}]}, {"tag": "img", "path": "x.png"}]}]}], 2, ""],
            ["空", "kōng", "", "", 0, [{"type": "image", "path": "x.png"}], 3, ""],  # nothing to show -> skipped
        ]))
        z.writestr("term_meta_bank_1.json", json.dumps([
            ["上当", "freq", 9397],
            ["上当", "freq", 12000],  # second reading: the best rank is shown
            ["帅", "freq", {"value": 500, "displayValue": "500㋕"}],
            ["会", "freq", {"reading": "huì", "frequency": {"value": 20}}],
            ["上", "pitch", {"reading": "x", "pitches": []}],  # not a frequency
        ]))
        z.writestr("__MACOSX/._term_bank_1.json", "garbage")
    result = dictionary.import_yomitan(con, path)
    assert result["title"] == "Teste" and result["terms"] == 2 and result["frequencies"] == 4, result
    info = dictionary.lookup(con, ["帅"])
    assert info["frequencies"] == [{"dictionary": "Teste", "display": "500㋕"}]
    assert info["dictionaries"][1]["entries"][0]["definitions"] == ["handsome", "cool (coll.)"], info
    assert dictionary.lookup(con, ["上当"])["frequencies"] == [{"dictionary": "Teste", "display": "9397"}]
    assert dictionary.lookup(con, ["会"])["frequencies"] == [{"dictionary": "Teste", "display": "20"}]

    bad = Path(d) / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("readme.txt", "hi")
    try:
        dictionary.import_yomitan(con, bad)
        raise AssertionError("bad zip accepted")
    except dictionary.DictionaryError:
        pass

# disabling hides a dictionary everywhere; the built-in one can't be removed
cedict_id, teste_id = [x["id"] for x in dictionary.list_dictionaries(con)]
dictionary.set_enabled(con, teste_id, False)
assert dictionary.lookup(con, ["帅"])["frequencies"] == []
assert [g["dictionary"] for g in dictionary.lookup(con, ["帅"])["dictionaries"]] == ["CC-CEDICT"]
dictionary.remove(con, cedict_id)
dictionary.remove(con, teste_id)
assert [x["title"] for x in dictionary.list_dictionaries(con)] == ["CC-CEDICT"]
assert con.execute("SELECT COUNT(*) FROM dict_frequencies").fetchone()[0] == 0

# segmentation works on simplified text but returns the displayed (traditional) characters
chinese.initialize()
sentence, tokens = chinese.tokenize("他長得很帥，OK？", opencc.OpenCC("t2s").convert)
assert sentence == "他长得很帅，OK？"
assert [(t["text"], t["word"]) for t in tokens] == [
    ("他", "他"), ("長", "长"), ("得", "得"), ("很", "很"), ("帥", "帅"), ("，", ""), ("OK", ""), ("？", "")], tokens
assert "".join(t["text"] for t in tokens) == "他長得很帥，OK？"

# whole-subtitle statistics
from ankiminer import video_stats

with tempfile.TemporaryDirectory() as d:
    ass = Path(d) / "x.ass"
    ass.write_text("""[Script Info]
ScriptType: v4.00+

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,{\\b1}你好{\\b0}
Dialogue: 1,0:00:03.00,0:00:04.00,Default,,0,0,0,,{\\b1}你好{\\b0}
Comment: 0,0:00:05.00,0:00:06.00,Default,,0,0,0,,注释
Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,我們學習
""", encoding="utf-8")
    lines = video_stats.load_lines("", {"external": True, "externalFilename": str(ass)})
    assert lines == [(1.0, "我們學習"), (3.0, "你好")], lines  # sorted, tags stripped, layer copy and comment dropped
    gbk = Path(d) / "x.srt"
    gbk.write_bytes("1\n00:00:01,000 --> 00:00:02,000\n你以为我会上当吗\n".encode("gb18030"))
    assert video_stats.load_lines("", {"external": True, "externalFilename": str(gbk)}) == [(1.0, "你以为我会上当吗")]
    big5 = Path(d) / "y.srt"
    big5.write_bytes("1\n00:00:01,000 --> 00:00:02,000\n你以為我會上當嗎\n".encode("big5"))
    assert video_stats.load_lines("", {"external": True, "externalFilename": str(big5)}) == [(1.0, "你以為我會上當嗎")]
try:
    video_stats.load_lines("x.mkv", {"external": False, "ffIndex": 3, "codec": "hdmv_pgs_subtitle"})
    raise AssertionError("bitmap subtitle accepted")
except video_stats.SubtitleError:
    pass

seg = [(1.0, ["我", "喜欢", "你"]), (4.0, ["我", "讨厌", "他"]), (6.0, ["啊"]), (8.0, [])]
status = {"我": "known", "喜欢": "known", "你": "known", "讨厌": "unknown", "他": "learning", "啊": "ignored"}.get
st = video_stats.compute(seg, status)
assert st["coverage"] == 5 / 7  # 我 x2, 喜欢, 你, 啊 understood out of 7 occurrences
assert (st["uniqueWords"], st["uniqueKnown"], st["uniqueLearning"], st["uniqueUnknown"]) == (6, 4, 1, 1)
assert (st["lines"], st["comprehensibleLines"], st["oneUnknownLines"]) == (3, 2, [4.0])
assert st["topUnknown"] == [{"word": "讨厌", "count": 1, "firstAt": 4.0}]
assert video_stats.compute([(1.0, [])], status) == {"hasChinese": False}

# --- cards
import base64
import subprocess

from ankiminer import cards

assert cards.sentence_html("你<说>得对", 1, 4) == "你<b>&lt;说&gt;</b>得对"
html_def = cards.definition_html([
    {"dictionary": "CC-CEDICT", "entries": [{"reading": "duì", "alt": "對", "definitions": ["right", "a&b"]}]},
    {"dictionary": "HSK", "entries": [{"reading": "", "alt": "", "definitions": ["x"]}]}])
assert html_def.count("<li>") == 2 and "a&amp;b" in html_def and "<b>duì</b>" in html_def and "對" in html_def
assert "<li>b</li>" in cards.definition_html([{"dictionary": "X", "entries": [{"reading": "", "definitions": ["①a", "② b"]}]}])
assert "CC-CEDICT" in html_def and "<div>x</div>" in html_def and cards.definition_html([]) == ""
settings = {"note_type": "Mining", "deck": "Chinês",
            "field_items": {"Word": "word", "Audio": "sentence_audio", "Audio2": "sentence_audio", "Py": "sentence_pinyin"}}
settings["field_items"]["WordAudio"] = "word_audio"
note = cards.build_note(settings, {"word": "说得对", "sentence_pinyin": "shuōdeduì"},
                        {"sentence_audio": b"mp3", "word_audio": b"w", "picture": b"img"}, "n1")
assert note["fields"] == {"Word": "说得对", "Py": "shuōdeduì"} and note["deckName"] == "Chinês" and note["modelName"] == "Mining"
assert note["audio"] == [{"data": base64.b64encode(b"mp3").decode(), "filename": "n1.mp3", "fields": ["Audio", "Audio2"]},
                         {"data": base64.b64encode(b"w").decode(), "filename": "n1_word.mp3", "fields": ["WordAudio"]}]
assert "picture" not in note  # not mapped
assert cards.media_name("说/得 对").startswith("ankiminer_说得对_")

with tempfile.TemporaryDirectory() as d:  # real ffmpeg on a generated 3 s clip
    video = str(Path(d) / "v.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:duration=3",
                    "-f", "lavfi", "-i", "sine=duration=3", "-shortest", video], check=True)
    assert cards.sentence_audio(video, 1.0, 2.0)[:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3")
    img = cards.screenshot(video, 1.5)
    assert img[:4] == b"RIFF" and img[8:12] == b"WEBP"
    try:
        cards.screenshot(str(Path(d) / "missing.mp4"), 0)
        raise AssertionError("missing video must fail")
    except cards.CardError:
        pass

readings = {"觉得": "jué de", "事情": "shì qing"}.get
toks = chinese.tokenize("我觉得，这件事情说得对", opencc.OpenCC("t2s").convert)[1]
assert chinese.sentence_pinyin(toks, readings) == "wǒ juéde， zhèjiàn shìqing shuōdeduì", chinese.sentence_pinyin(toks, readings)
assert chinese.pinyin("得", readings) == "de" and chinese.pinyin("说", readings) == "shuō"
# tone colours: same reading as the pinyin, neutral = 5, ü with a mark still counts
assert chinese.tones("事情", readings) == [4, 5] and chinese.tones("说得对", readings) == [1, 5, 4]
assert chinese.tones("绿", readings) == [4] and chinese.tones("的", readings) == [5]
assert chinese.tones("觉得", {"觉得": "juéde"}.get) == [2, 5]  # reading without spaces: per character from pypinyin

from ankiminer import youtube

info = {"subtitles": {
    "zh-Hans": [{"ext": "json3", "url": "j"}, {"ext": "vtt", "url": "v"}, {"ext": "srt", "url": "s"}],
    "zh-TW": [{"ext": "vtt", "url": "tw"}],
    "zh-Hant-x": [{"ext": "ttml", "url": "t"}],  # no usable format
    "en": [{"ext": "srt", "url": "e"}]},
    "automatic_captions": {"zh-Hans": [{"ext": "srt", "url": "auto"}]}}
assert youtube.chinese_subtitles(info) == [("zh-Hans", "s", "srt"), ("zh-TW", "tw", "vtt")]
assert youtube.chinese_subtitles({}) == []

# --- themes
from ankiminer import themes

with tempfile.TemporaryDirectory() as d:
    user = Path(d)
    builtin = themes.load_all(user)
    assert list(builtin)[:3] == ["grafite", "papel", "noite"] and builtin["papel"]["dark"] is False
    good = json.loads((themes.BUILTIN_DIR / "noite.json").read_text())
    good["name"], good["order"] = "Meu tema", 5
    (user / "meu.json").write_text(json.dumps(good))
    (user / "quebrado.json").write_text('{"colors": {"bg": "#000"}}')  # missing colours: skipped
    (user / "lixo.json").write_text("not json")
    loaded = themes.load_all(user)
    assert "meu" in loaded and "quebrado" not in loaded and "lixo" not in loaded
    order = list(loaded)  # by order, then name: "Meu tema" (5) comes right before Porcelana (5)
    assert order.index("meu") == order.index("porcelana") - 1 and loaded["meu"]["fonts"]["han"] == "Noto Sans CJK SC"
    assert len(builtin) == 8 and all(t["name"] for t in builtin.values())

# --- library and activity
from datetime import date

con = db.connect(Path(":memory:"))
db.open_media(con, "/v/a.mkv", "file", "a", "2026-12-01T10:00:00")
db.open_media(con, "https://youtu.be/x", "youtube", "X", "2026-12-02T10:00:00")
db.update_media(con, "/v/a.mkv", position=12.5, duration=100.0, segments=[[1.0, ["你好"]]], bogus=1)
db.open_media(con, "/v/a.mkv", "file", "a2", "2026-12-03T10:00:00")  # reopening keeps progress, moves to the top
media = db.list_media(con)
assert [m["key"] for m in media] == ["/v/a.mkv", "https://youtu.be/x"]
assert media[0]["title"] == "a2" and media[0]["position"] == 12.5 and media[0]["segments"] == [[1.0, ["你好"]]]
assert media[1]["segments"] is None
db.remove_media(con, "https://youtu.be/x")
assert len(db.list_media(con)) == 1

db.add_watch_session(con, "2026-12-13T20:00:00", 600)
db.add_watch_session(con, "2026-12-13T21:00:00", 300)
db.add_watch_session(con, "2026-11-01T21:00:00", 999)  # before the window
db.add_card(con, "2026-12-14T09:00:00", "你好", 1)
days = db.activity(con, date(2026, 12, 14), 3)
assert days == [{"date": "2026-12-12", "seconds": 0.0, "cards": 0}, {"date": "2026-12-13", "seconds": 900, "cards": 0},
                {"date": "2026-12-14", "seconds": 0.0, "cards": 1}], days

# account sync: two computers through an in-memory server with the real server's rules
from datetime import UTC, datetime as _dt

from ankiminer import cloud


class FakeServer:
    def __init__(self):
        self.records, self.seq = {}, 0

    def push(self, changes):
        for c in changes:
            key = (c["collection"], c["key"])
            old = self.records.get(key)
            if old is None or _dt.fromisoformat(old["updated_at"]) < _dt.fromisoformat(c["updated_at"]):
                self.seq += 1
                self.records[key] = {**c, "seq": self.seq}
        return {"accepted": 0, "seq": self.seq}

    def pull(self, since):
        rows = sorted((r for r in self.records.values() if r["seq"] > since), key=lambda r: r["seq"])[:2]  # small pages
        return {"changes": rows, "next": rows[-1]["seq"] if rows else since,
                "more": any(r["seq"] > (rows[-1]["seq"] if rows else since) for r in self.records.values()),
                "server_seq": self.seq}


server = FakeServer()
pc_a, pc_b = db.connect(Path(":memory:")), db.connect(Path(":memory:"))
cfg_a, cfg_b = config.load(Path("/nonexistent")), config.load(Path("/nonexistent"))
cfg_a = {**cfg_a, "theme": "papel"}

db.set_override(pc_a, "觉得", "known")
db.add_card(pc_a, "2026-12-14T21:03:00", "觉得", 42)
db.add_watch_session(pc_a, "2026-12-14T20:00:00", 600)
db.open_media(pc_a, "/videos/long.mp4", "file", "long", "2026-12-14T20:00:00")
db.update_media(pc_a, "/videos/long.mp4", position=22.5, duration=62, thumbnail="/x.jpg")
db.set_override(pc_b, "觉得", "unknown")  # an old mark on B, made before B had an account
db.set_override(pc_b, "太", "learning")

for con in (pc_a, pc_b):
    con.execute("DELETE FROM sync_pending")  # as if made before the account existed
    con.commit()
cloud.start_over(pc_a)  # A logs in first
assert cloud.sync(pc_a, server, cfg_a) == set()  # nothing on the server yet
assert len(server.records) == 4 + len(cloud.SYNCED_SETTINGS)
cloud.start_over(pc_b)  # then B
touched = cloud.sync(pc_b, server, cfg_b)
assert touched == {"word_status", "card", "watch_session", "media", "setting"}, touched
assert db.word_overrides(pc_b) == {"觉得": "known", "太": "learning"}  # server's copy beat B's unsent old mark
assert pc_b.execute("SELECT created_at, word, anki_note_id FROM cards").fetchall() == [("2026-12-14T21:03:00", "觉得", 42)]
assert pc_b.execute("SELECT started_at, seconds FROM watch_sessions").fetchall() == [("2026-12-14T20:00:00", 600)]
assert pc_b.execute("SELECT position, thumbnail FROM media").fetchall() == [(22.5, "")]  # thumbnails stay local
assert cfg_b["theme"] == "papel"
assert cloud.pending_count(pc_b) == 0
cloud.sync(pc_a, server, cfg_a)
assert db.word_overrides(pc_a) == {"觉得": "known", "太": "learning"}

# newest edit wins, whoever syncs last; deletions travel
db.set_override(pc_a, "你", "unknown")
db.set_override(pc_b, "你", "known")  # later
db.clear_override(pc_b, "太")
cloud.sync(pc_b, server, cfg_b)
cloud.sync(pc_a, server, cfg_a)
assert db.word_overrides(pc_a) == {"觉得": "known", "你": "known"}, db.word_overrides(pc_a)
cloud.sync(pc_b, server, cfg_b)
assert db.word_overrides(pc_b) == {"觉得": "known", "你": "known"}

# a newer unsent local edit is not overwritten by a pull
db.set_override(pc_a, "觉得", "ignored")
cloud.apply(pc_a, cfg_a, [{"collection": "word_status", "key": "觉得", "updated_at": "2000-01-01T00:00:00+00:00",
                          "deleted": False, "data": {"status": "learning"}}])
assert db.word_overrides(pc_a)["觉得"] == "ignored"

# a server restored from an older backup gets everything again
server_seq = server.seq
cloud.sync(pc_a, server, cfg_a)
server.records.clear()
server.seq = 0
cloud.sync(pc_a, server, cfg_a)  # notices since > server_seq and queues everything
cloud.sync(pc_a, server, cfg_a)
assert ("word_status", "觉得") in server.records and server_seq > 0

# times: local naive <-> UTC
assert cloud._local(cloud._utc("2026-12-14T21:03:00")) == "2026-12-14T21:03:00"
for bad in ("http://example.com", "ftp://x", "example.com"):
    try:
        cloud.check_server(bad)
        raise AssertionError(bad)
    except cloud.CloudError:
        pass
assert cloud.check_server(" https://ankiminer.example.com/ ") == "https://ankiminer.example.com"
assert cloud.check_server("http://localhost:8100") == "http://localhost:8100"

# the uid migration: an old database gets ids on its existing rows
with tempfile.TemporaryDirectory() as tmp:
    old = sqlite3.connect(Path(tmp) / "old.db")
    old.executescript("CREATE TABLE cards (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, word TEXT NOT NULL, "
                      "anki_note_id INTEGER); INSERT INTO cards (created_at, word) VALUES ('2026-01-01T00:00:00', '好');")
    old.commit()
    old.close()
    migrated = db.connect(Path(tmp) / "old.db")
    assert len(migrated.execute("SELECT uid FROM cards").fetchone()[0]) == 32

# AI explanation: models in order, the next one answers when one fails; providers without a key are skipped
from ankiminer import ai

asked = []


def fake_post(url, key, body, timeout):
    asked.append((url.split("/")[2], body["model"], key))
    if body["model"] == "openai/gpt-oss-120b":
        raise ai.AIError("limit reached or busy")
    return {"choices": [{"message": {"content": "<think>hmm</think> **拖** here means to delay.\nSecond line."}}]}


text, model = ai.explain("拖", "这件事不能再拖了。", "English", key_of={"groq": "g", "zai": ""}.get, post=fake_post)
assert (text, model) == ("拖 here means to delay.\nSecond line.", "qwen/qwen3.8-27b"), (text, model)
assert asked == [("api.groq.com", "openai/gpt-oss-120b", "g"), ("api.groq.com", "qwen/qwen3.8-27b", "g")]
prompt = ai.messages("拖", "这件事不能再拖了。", "Português")[0]["content"]
assert "Word: 拖" in prompt and "Sentence: 这件事不能再拖了。" in prompt and "Answer in Português" in prompt
assert ai.messages("拖", "s", "English", "Explain {word} {x} in {language}")[0]["content"] == "Explain 拖 {x} in English"
assert ai.messages("拖", "s", "English", "")[0]["content"] == ai.messages("拖", "s", "English")[0]["content"]
for keys, message in (({}, "Add an API key"), ({"zai": "z"}, "glm-4.5-flash: limit")):
    def always_busy(url, key, body, timeout):
        raise ai.AIError("limit reached or busy")
    try:
        ai.explain("拖", "x", key_of=keys.get, post=always_busy)
        raise AssertionError(keys)
    except ai.AIError as e:
        assert message in str(e), e
assert cards.text_html("a <b>\nc") == "a &lt;b&gt;<br>c"
mem = db.connect(Path(":memory:"))
assert db.ai_explanation(mem, "拖", "s") == ""
db.save_ai_explanation(mem, "拖", "s", "delay", "m")
db.save_ai_explanation(mem, "拖", "s", "to delay", "m")  # asked again: replaced
assert db.ai_explanation(mem, "拖", "s") == "to delay"
assert config.DEFAULTS["ai_prompt"] == ""  # empty: ai.DEFAULT_PROMPT, so a better default reaches everyone

# vocabulary history from Anki's review log: learning from the card's creation, known while interval >= 21
from datetime import datetime as _datetime

from ankiminer import stats


def _ms(day):
    return int(_datetime(2026, 1, 1 + day, 12).timestamp() * 1000)


def _hist_card(cid, word):
    return {"cardId": cid, "fields": {"W": {"value": word}}}


history = anki.vocabulary_history(
    [(_hist_card(_ms(0), "觉得"), "W"), (_hist_card(_ms(3), "麻烦"), "W"), (_hist_card(_ms(3) + 1, "<b>麻烦</b>"), "Other")],
    {_ms(0): [{"id": _ms(2), "ivl": 3}, {"id": _ms(5), "ivl": 25}, {"id": _ms(8), "ivl": -600}]}, 21, date(2026, 1, 10))
assert [(k, l) for _, k, l in history] == [(0, 1)] + [(0, 2)] * 2 + [(1, 1)] * 3 + [(0, 2)] * 2, history
assert history[0][0] == "2026-01-03" and history[-1][0] == "2026-01-10"  # from the first review
assert anki.vocabulary_history([], {}, 21, date(2026, 1, 10)) == []
old = anki.vocabulary_history([(_hist_card(5, "觉得"), "W"), (_hist_card(_ms(1), "麻烦"), "W")],  # imported: id from 1970
                              {_ms(1): [{"id": _ms(2), "ivl": 30}]}, 21, date(2026, 1, 4))
assert old == [("2026-01-03", 1, 1), ("2026-01-04", 1, 1)], old  # starts at the first review

# statistics page
st = db.connect(Path(":memory:"))
for day, seconds, hour in (("2026-03-01", 600, 21), ("2026-03-02", 1200, 21), ("2026-03-04", 300, 9), ("2026-03-05", 60, 21)):
    db.add_watch_session(st, f"{day}T{hour}:00:00", seconds)
db.add_card(st, "2026-03-02T21:10:00", "觉得", 1, "/v/a.mkv")
db.add_card(st, "2026-03-05T21:10:00", "麻烦", 2)
today = date(2026, 3, 5)
assert stats.first_day(st, today, 0) == date(2026, 3, 1) and stats.first_day(st, today, 30) == date(2026, 2, 4)
assert stats.streaks(st, today) == (2, 2)  # 1-2 and 4-5
assert stats.streaks(st, date(2026, 3, 6)) == (2, 2)  # today still empty: the run goes on
assert stats.streaks(st, date(2026, 3, 7)) == (2, 0)
assert stats.active_days(st, date(2026, 3, 2)) == 3 and stats.active_hour(st, date(2026, 3, 1)) == 21
days, weekly = stats.time_series(st, date(2026, 3, 1), today)
assert not weekly and len(days) == 5 and days[1] == {"date": "2026-03-02", "seconds": 1200, "cards": 1}
weeks, weekly = stats.time_series(st, date(2025, 3, 1), today)
assert weekly and all(date.fromisoformat(w["date"]).weekday() == 0 for w in weeks)
assert sum(w["seconds"] for w in weeks) == 2160 and sum(w["cards"] for w in weeks) == 2
assert stats.cards_by_media(st) == {"/v/a.mkv": 1}
st.execute("INSERT INTO dictionaries (id, title) VALUES (5, 'BLCU'), (6, 'HSK')")
st.executemany("INSERT INTO dict_frequencies (dict_id, term, value, display) VALUES (?, ?, ?, '')",
               [(5, chr(0x4E00 + i), i) for i in range(1, 1501)] + [(5, "\ufeff的", 0), (5, chr(0x4E01) + " (2)", 1), (5, "OK", 2)]
               + [(6, "我", 1), (6, "觉得", 2), (6, "麻烦", 3), (6, "我", 4), (6, "麻烦 (2)", 3)])
status = {"的": "known", chr(0x4E01): "known", chr(0x4E02): "ignored", chr(0x4E03): "learning", chr(0x4E00 + 1200): "known"}.get
cov = stats.frequency_coverage(st, 5, lambda w: status(w, "unknown"))
assert cov[0]["label"] == "Top 1k" and cov[0]["total"] == 1000, cov
assert cov[0]["known"] == 2 + 1 and cov[0]["learning"] == 1, cov  # 的 without its BOM, 丁 (2) merged, OK dropped
assert stats.missing_frequent(st, 5, 1000, lambda w: status(w, "unknown"))[:2] == [chr(0x4E04), chr(0x4E05)]
hsk = stats.hsk_levels(st, 6, lambda w: {"我": "known"}.get(w, "unknown"))
assert [(h["label"], h["total"], h["known"]) for h in hsk] == [("HSK 1", 1, 1), ("HSK 2", 1, 0), ("HSK 3", 1, 0)], hsk
assert stats.missing_hsk(st, 6, 3, lambda w: "unknown") == ["麻烦"]
assert stats.mined(st, {"觉得": 30}.get, 21) == {"new": 0, "learning": 0, "young": 0, "known": 1, "gone": 1}
assert stats.mined(st, {"觉得": 10, "麻烦": 0}.get, 21) == {"new": 1, "learning": 0, "young": 1, "known": 0, "gone": 0}
db.replace_vocab_history(st, [("2026-03-01", 1, 2), ("2026-03-05", 3, 4)], "2026-03-05|21")
assert db.vocab_history_stamp(st) == "2026-03-05|21"
assert stats.vocabulary(st, date(2026, 3, 2)) == [{"date": "2026-03-05", "known": 3, "learning": 4}]

print("ok")
