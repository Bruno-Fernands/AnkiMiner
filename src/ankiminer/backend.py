import copy
import hashlib
import os
import threading
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import opencc

from PySide6.QtCore import Property, QByteArray, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import ai, anki, cards, chinese, cloud, config, db, dictionary, stats, themes, video_stats, youtube

# s2t only swaps characters; the regional variants (s2twp...) would also swap vocabulary
_SCRIPT_CONVERTERS = {"simplified": opencc.OpenCC("t2s"), "traditional": opencc.OpenCC("s2t")}
_to_simplified = _SCRIPT_CONVERTERS["simplified"].convert


class Backend(QObject):
    """Everything the QML screens read or call goes through here."""

    ankiChanged = Signal()
    statsChanged = Signal()
    settingsChanged = Signal()
    syncChanged = Signal()
    wordStatusChanged = Signal()
    dictionaryChanged = Signal()
    dictionariesChanged = Signal()
    videoStatsChanged = Signal()
    noteTypesChanged = Signal()
    cardExportChanged = Signal()
    youtubeChanged = Signal()
    themeChanged = Signal()
    libraryChanged = Signal()
    accountChanged = Signal()  # login state, sync running, last sync, message
    youtubeReady = Signal("QVariantMap")  # youtube.resolve() result: open a player with it
    fieldsReady = Signal(str, list)  # note type, its field names
    ankiNotesFound = Signal(str, list)  # word, the Anki notes that hold it (empty when Anki can't be reached)
    aiChanged = Signal()  # an API key was saved or removed
    wordExplained = Signal(str, str, str, str)  # word, sentence, explanation, error
    _workerDone = Signal(object, object)  # (callback, result) from a worker thread, run on the UI thread

    def __init__(self):
        super().__init__()
        self._cfg = config.load()
        self._db = db.connect()
        self._stats = db.stats(self._db)
        self._anki_version = 0  # 0 = not connected
        self._ai_key_cache = None  # {provider: has a key}
        self._explaining = set()  # (word, sentence) asked and not answered yet
        self._syncing = False
        self._sync_message = ""
        self._note_types: list[str] = []
        self._decks: list[str] = []
        self._exporting = False
        self._export_message = ""
        self._themes = themes.load_all()
        self._library: list[dict] = []
        self._library_unknown: list[dict] = []
        self._video_lines: list[dict] = []
        self._youtube_busy = False
        self._youtube_message = ""
        self._dictionary_ready = False
        self._dictionary_message = "Loading dictionary…"
        self._importing = False
        self._dictionaries = dictionary.list_dictionaries(self._db)
        self._video_segmented = None  # [(start, words)] of the subtitle track being watched
        self._video_stats: dict = {}
        self._video_stats_message = ""
        self._analysis_id = 0  # ignore results of an analysis superseded by a newer track
        self._status_revision = 0
        self._load_word_status()  # also builds the library

        self._workerDone.connect(lambda callback, result: callback(result))
        self._net = QNetworkAccessManager(self)
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.checkAnki)
        self._timer.start()
        self.checkAnki()
        self._load_dictionary()

        # account sync: on start, every 2 minutes, on demand and on quit (final_sync)
        self._synced_settings = self._settings_snapshot()
        account = self._cfg["account"]
        self._client = cloud.Client(account["server"], account["username"]) if account.get("active") else None
        self._cloud_busy = False
        self._cloud_message = ""
        self._cloud_last = ""
        self._cloud_timer = QTimer(self, interval=120_000)
        self._cloud_timer.timeout.connect(self.cloudSync)
        self._cloud_timer.start()
        QTimer.singleShot(2000, self.cloudSync)

    # --- Anki connection -------------------------------------------------
    @Slot()
    def checkAnki(self):
        req = QNetworkRequest(QUrl(self._cfg["anki_url"]))
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        req.setTransferTimeout(2000)
        reply = self._net.post(req, QByteArray(anki.VERSION_REQUEST))
        reply.finished.connect(lambda: self._on_anki_reply(reply))

    def _on_anki_reply(self, reply: QNetworkReply):
        reply.deleteLater()
        ok = reply.error() == QNetworkReply.NetworkError.NoError
        version = (anki.parse_version(bytes(reply.readAll().data())) if ok else None) or 0
        if version != self._anki_version:
            just_connected = self._anki_version == 0
            self._anki_version = version
            self.ankiChanged.emit()
            if version and just_connected:
                self.syncAnki()

    def _anki_connected(self):
        return self._anki_version > 0

    def _anki_version_get(self):
        return self._anki_version

    ankiConnected = Property(bool, _anki_connected, notify=ankiChanged)
    ankiVersion = Property(int, _anki_version_get, notify=ankiChanged)

    def _in_background(self, work, callback):
        """Run work() off the UI thread (AnkiConnect calls block); callback gets its result or the exception."""

        def run():
            try:
                result = work()
            except Exception as e:  # handed to the callback, which shows it to the user
                result = e
            self._workerDone.emit(callback, result)

        threading.Thread(target=run, daemon=True).start()

    # --- Note type / field pickers for the settings dialog ----------------
    @Slot()
    def loadNoteTypes(self):
        """Note types and decks, for the settings dialog."""
        url = self._cfg["anki_url"]
        self._in_background(lambda: (anki.invoke(url, "modelNames"), anki.invoke(url, "deckNames")),
                            self._on_note_types)

    def _on_note_types(self, result):
        self._note_types, self._decks = ([], []) if isinstance(result, Exception) else map(sorted, result)
        self.noteTypesChanged.emit()

    noteTypes = Property(list, lambda self: self._note_types, notify=noteTypesChanged)
    decks = Property(list, lambda self: self._decks, notify=noteTypesChanged)

    @Slot(str)
    def requestFields(self, note_type: str):
        url = self._cfg["anki_url"]
        self._in_background(
            lambda: anki.invoke(url, "modelFieldNames", modelName=note_type),
            lambda result: self.fieldsReady.emit(note_type, [] if isinstance(result, Exception) else result),
        )

    # --- Anki word sync -------------------------------------------------
    @Slot()
    def syncAnki(self):
        if self._syncing:
            return
        sources = self._cfg["anki_note_fields"]
        if not sources:
            self._set_sync(False, "Choose in Settings the note types and fields that hold your words.")
            return
        self._set_sync(True, "Reading cards from Anki…")
        url, known_days = self._cfg["anki_url"], self._cfg["known_interval_days"]
        stamp = f"{date.today().isoformat()}|{known_days}"
        need_history = db.vocab_history_stamp(self._db) != stamp  # the review log is big: once a day is enough

        def work():
            fields_by_type: dict[str, list[str]] = {}
            for src in sources:
                fields_by_type.setdefault(src["note_type"], []).append(src["field"])
            cards, card_ids = [], set()
            for note_type, fields in fields_by_type.items():  # fetch each note type once
                type_cards = anki.fetch_cards(url, anki.note_type_query(note_type))
                card_ids.update(c["cardId"] for c in type_cards)
                cards += [(c, f) for c in type_cards for f in fields]
            words, skipped = anki.classify(cards, known_days)
            history = None
            if need_history:
                try:  # statistics only: the word statuses are worth having without it
                    reviews = anki.fetch_reviews(url, card_ids)
                    history = anki.vocabulary_history(cards, reviews, known_days, date.today()), stamp
                except Exception:
                    pass
            return words, len(card_ids), skipped, history

        self._in_background(work, self._on_sync_finished)

    def _on_sync_finished(self, result):
        if isinstance(result, Exception):  # the previous snapshot stays in the db
            self._set_sync(False, f"Couldn't read Anki: {result or type(result).__name__}")
            return
        words, n_cards, skipped, history = result
        db.replace_anki_words(self._db, words)
        if history is not None:
            db.replace_vocab_history(self._db, *history)
        self._refresh_stats()
        self._load_word_status()
        msg = f"{n_cards} cards read, {len(words)} words."
        if skipped:
            msg += f" Cards with no hanzi in the chosen field: {skipped}."
        self._set_sync(False, msg)

    def _set_sync(self, syncing: bool, message: str):
        self._syncing = syncing
        self._sync_message = message
        self.syncChanged.emit()

    def _syncing_get(self):
        return self._syncing

    def _sync_message_get(self):
        return self._sync_message

    syncing = Property(bool, _syncing_get, notify=syncChanged)
    syncMessage = Property(str, _sync_message_get, notify=syncChanged)

    # --- Stats ----------------------------------------------------------
    def _refresh_stats(self):
        self._stats = db.stats(self._db)
        self.statsChanged.emit()

    def _stat(key, kind, notify):  # noqa: N805 - builds read-only stat properties below
        return Property(kind, lambda self: self._stats[key], notify=notify)

    hoursWatched = _stat("hours_watched", float, statsChanged)
    cardsMade = _stat("cards_made", int, statsChanged)
    knownWords = _stat("known", int, statsChanged)
    learningWords = _stat("learning", int, statsChanged)
    ignoredWords = _stat("ignored", int, statsChanged)
    del _stat

    # --- Dictionaries -----------------------------------------------------
    def _load_dictionary(self):
        def work():
            con = db.connect()  # sqlite connections stay on their own thread
            if not dictionary.has_cedict(con):
                legacy = db.DB_PATH.parent / "cedict_ts.u8"  # downloaded by older versions; import it instead
                lines = legacy.read_text(encoding="utf-8").splitlines() if legacy.exists() else dictionary.download_cedict()
                dictionary.import_cedict(con, lines)
                legacy.unlink(missing_ok=True)
            chinese.initialize()

        def done(result):
            if isinstance(result, Exception):
                self._dictionary_message = f"Dictionary unavailable: {result}"
            else:
                self._dictionary_ready, self._dictionary_message = True, ""
            self.dictionaryChanged.emit()
            self._refresh_dictionaries()
            self._bump_status()  # subtitles shown so far were not segmented yet

        if not dictionary.has_cedict(self._db):
            self._dictionary_message = "Downloading the CC-CEDICT dictionary (first time only)…"
        self._in_background(work, done)

    def _refresh_dictionaries(self):
        self._dictionaries = dictionary.list_dictionaries(self._db)
        self.dictionariesChanged.emit()

    dictionaryReady = Property(bool, lambda self: self._dictionary_ready, notify=dictionaryChanged)
    dictionaryMessage = Property(str, lambda self: self._dictionary_message, notify=dictionaryChanged)
    dictionaries = Property(list, lambda self: self._dictionaries, notify=dictionariesChanged)
    importingDictionary = Property(bool, lambda self: self._importing, notify=dictionariesChanged)

    @Slot(QUrl)
    def importDictionary(self, url: QUrl):
        if self._importing:
            return
        path = url.toLocalFile()
        self._importing = True
        self._dictionary_message = "Importing dictionary…"
        self.dictionariesChanged.emit()
        self.dictionaryChanged.emit()
        self._in_background(lambda: dictionary.import_yomitan(db.connect(), path), self._on_imported)

    def _on_imported(self, result):
        self._importing = False
        if isinstance(result, Exception):
            self._dictionary_message = f"Couldn't import: {result}"
        else:
            kinds = [f"{result['terms']} definitions"] * bool(result["terms"])
            kinds += [f"{result['frequencies']} frequencies"] * bool(result["frequencies"])
            self._dictionary_message = f"“{result['title']}” imported: {', '.join(kinds)}."
        self.dictionaryChanged.emit()
        self._refresh_dictionaries()

    @Slot(int, bool)
    def setDictionaryEnabled(self, dict_id: int, enabled: bool):
        dictionary.set_enabled(self._db, dict_id, enabled)
        self._refresh_dictionaries()

    @Slot(int)
    def removeDictionary(self, dict_id: int):
        dictionary.remove(self._db, dict_id)
        self._refresh_dictionaries()

    # --- Word status --------------------------------------------------------
    def _load_word_status(self):
        # Anki words may be traditional; subtitles are looked up in simplified
        self._word_status = {_to_simplified(w): s for w, s in db.anki_word_status(self._db).items()}
        self._overrides = db.word_overrides(self._db)
        self._bump_status()

    def _bump_status(self):
        self._status_revision += 1
        self.wordStatusChanged.emit()
        if self._video_segmented is not None:
            self._recompute_video_stats()
        self._refresh_library()

    def _status(self, word: str) -> str:
        if not word:
            return "none"
        return self._overrides.get(word) or self._word_status.get(word, "unknown")

    statusRevision = Property(int, lambda self: self._status_revision, notify=wordStatusChanged)

    @Slot(str, result=str)
    def wordStatus(self, word: str) -> str:
        return self._status(word)

    @Slot(str, str)
    def setWordStatus(self, word: str, status: str):
        if not word or status not in db.STATUSES:
            return
        db.set_override(self._db, word, status)
        self._overrides[word] = status
        self._refresh_stats()
        self._bump_status()

    @Slot(str, result="QVariantMap")
    def tokenize(self, display_text: str) -> dict:
        if not self._dictionary_ready:  # jieba isn't loaded yet either
            return {"sentence": display_text, "tokens": [{"text": display_text, "word": "", "start": 0,
                                                          "end": len(display_text), "status": "none"}]}
        sentence, tokens = chinese.tokenize(display_text, _to_simplified)
        for t in tokens:
            t["status"] = self._status(t["word"])
            t["tones"] = chinese.tones(t["word"], self._reading_of) if t["word"] else []
        return {"sentence": sentence, "tokens": tokens}

    @Slot(str, str, result="QVariantMap")
    def lookup(self, word: str, displayed: str) -> dict:
        result = dictionary.lookup(self._db, [word, displayed]) if self._dictionary_ready else {
            "frequencies": [], "dictionaries": []}
        return {"word": word, "status": self._status(word), **result}

    def _reading_of(self, word: str) -> str | None:
        return dictionary.reading(self._db, word)

    @Slot(str, result=str)
    def pinyin(self, word: str) -> str:
        """Same reading the card gets (dictionary for words, pypinyin for single characters)."""
        return chinese.pinyin(word, self._reading_of) if word else ""

    @Slot(str, str, int, int, result=list)
    def wordsAround(self, sentence: str, displayed: str, start: int, end: int) -> list:
        if not self._dictionary_ready:
            return []
        return dictionary.words_around(self._db, [sentence, displayed], start, end)

    # --- Video statistics ---------------------------------------------------
    @Slot(QUrl, "QVariantMap", str)
    def analyzeSubtitles(self, video: QUrl, track: dict, media_key: str = ""):
        self._analysis_id += 1
        analysis_id = self._analysis_id
        self._video_segmented, self._video_stats, self._video_lines = None, {}, []
        if not track:
            self._set_video_stats_message("No subtitles to analyze.")
            return
        self._set_video_stats_message("Analyzing the subtitles…")
        path = video.toLocalFile() if video.isLocalFile() else video.toString()

        def work():
            lines = video_stats.load_lines(path, track)
            chinese.initialize()  # no-op once loaded
            return lines, video_stats.segment(lines, opencc.OpenCC("t2s").convert)  # own converter: other thread

        def done(result):
            if analysis_id != self._analysis_id:
                return
            if isinstance(result, Exception):
                self._set_video_stats_message(f"Couldn't read the subtitles: {result}")
                return
            lines, self._video_segmented = result
            self._video_lines = [{"start": start, "text": text} for start, text in lines]
            if media_key:
                db.update_media(self._db, media_key, segments=self._video_segmented)
                self._refresh_library()
            self._recompute_video_stats()

        self._in_background(work, done)

    def _recompute_video_stats(self):
        self._video_stats = video_stats.compute(self._video_segmented, self._status)
        has_chinese = self._video_stats["hasChinese"]
        self._set_video_stats_message("" if has_chinese else "These subtitles have no Chinese text.")

    def _set_video_stats_message(self, message: str):
        self._video_stats_message = message
        self.videoStatsChanged.emit()

    videoStats = Property("QVariantMap", lambda self: self._video_stats, notify=videoStatsChanged)
    videoStatsMessage = Property(str, lambda self: self._video_stats_message, notify=videoStatsChanged)
    videoLines = Property(list, lambda self: self._video_lines, notify=videoStatsChanged)  # transcript panel

    # --- Card export ------------------------------------------------------
    @Slot(str, str, int, int, "QVariantMap")
    def exportCard(self, word: str, display_sentence: str, start: int, end: int, clip: dict):
        """word: simplified, as segmented; display_sentence[start:end] is the word as shown on screen."""
        settings = self._cfg["card"]
        if self._exporting or not word:
            return
        if not (settings["note_type"] and settings["deck"] and settings["field_items"]):
            self._set_export(False, "Choose the note type, deck and card fields in Settings.")
            return
        displayed = display_sentence[start:end]
        info = self.lookup(word, displayed)
        explanation = db.ai_explanation(self._db, displayed, display_sentence)
        values = {
            "ai_explanation": cards.text_html(explanation),
            "word": displayed,
            "reading": self.pinyin(word),
            "definition": cards.definition_html(info["dictionaries"]),
            "frequency": info["frequencies"][0]["display"] if info["frequencies"] else "",
            "sentence": cards.sentence_html(display_sentence, start, end),
            "sentence_pinyin": chinese.sentence_pinyin(self.tokenize(display_sentence)["tokens"], self._reading_of),
        }
        url, wanted = self._cfg["anki_url"], set(settings["field_items"].values())
        explain = "ai_explanation" in wanted and not explanation and self.aiReady
        language, prompt = self._cfg["ai_language"], self._cfg["ai_prompt"]
        video, sub_start, sub_end = clip.get("path", ""), clip.get("subStart"), clip.get("subEnd")

        def work():
            media, warning, asked = {}, "", None
            if explain:
                try:  # online too: the card is still worth making without it
                    asked = ai.explain(displayed, display_sentence, language, prompt)
                    values["ai_explanation"] = cards.text_html(asked[0])
                except ai.AIError as e:
                    warning = f" (no AI explanation: {e})"
            if "sentence_audio" in wanted and sub_start is not None and sub_end is not None:
                media["sentence_audio"] = cards.sentence_audio(clip.get("audioPath") or video, sub_start, sub_end,
                                                               int(clip.get("audioIndex", -1)))
            if "picture" in wanted:
                media["picture"] = cards.screenshot(video, clip.get("position", 0.0))
            if "word_audio" in wanted:
                try:  # online: without it the card is still worth making
                    media["word_audio"] = cards.word_audio(displayed, settings["voice"])
                except Exception as e:
                    warning += f" (no word audio: {e or type(e).__name__})"
            note = cards.build_note(settings, values, media, cards.media_name(word))
            return anki.invoke(url, "addNote", note=note), warning, asked

        def done(result):
            if isinstance(result, Exception):
                text = str(result)
                if "duplicate" in text:
                    text = "a card with this word already exists in this deck"
                self._set_export(False, f"Card not created: {text}")
                return
            note_id, warning, asked = result
            if asked:
                self._explained(displayed, display_sentence, asked)
            db.add_card(self._db, datetime.now().isoformat(timespec="seconds"), word, note_id, clip.get("mediaKey", ""))
            if self._overrides.get(word) == "unknown":  # it's in Anki now: let the Anki status count
                db.clear_override(self._db, word)
                del self._overrides[word]
            self._word_status.setdefault(word, "learning")  # until the next sync reads the new card
            self._refresh_stats()
            self._bump_status()
            self._set_export(False, f"Card for {displayed} created{warning}.")

        self._set_export(True, "Creating card…")
        self._in_background(work, done)

    # --- AI explanation -----------------------------------------------------
    def _ai_keys(self) -> dict:
        if self._ai_key_cache is None:  # the keyring is slow to ask on every property read
            self._ai_key_cache = {p: bool(ai.get_key(p)) for p in ai.PROVIDERS}
        return self._ai_key_cache

    aiReady = Property(bool, lambda self: any(self._ai_keys().values()), notify=aiChanged)
    aiProviders = Property(list, lambda self: [{"id": p, "name": name, "keyUrl": url, "hasKey": self._ai_keys()[p]}
                                               for p, (name, _, url) in ai.PROVIDERS.items()], notify=aiChanged)
    aiLanguage = Property(str, lambda self: self._cfg["ai_language"], notify=settingsChanged)
    aiPrompt = Property(str, lambda self: self._cfg["ai_prompt"] or ai.DEFAULT_PROMPT, notify=settingsChanged)
    aiDefaultPrompt = Property(str, lambda self: ai.DEFAULT_PROMPT, constant=True)

    @Slot(str, str, result=str)
    def setAiKey(self, provider: str, key: str) -> str:
        """Saves (or with an empty key removes) a provider's API key; returns an error message or ""."""
        try:
            ai.set_key(provider, key.strip())
        except ai.AIError as e:
            return str(e)
        self._ai_key_cache = None
        self.aiChanged.emit()
        return ""

    @Slot(str)
    def setAiLanguage(self, language: str):
        self._cfg["ai_language"] = language.strip() or config.DEFAULTS["ai_language"]
        self._save_config()
        self.settingsChanged.emit()

    @Slot(str)
    def setAiPrompt(self, prompt: str):
        """Blank or the default prompt is stored as "": that user then follows the app's default when it changes."""
        self._cfg["ai_prompt"] = "" if prompt.strip() in ("", ai.DEFAULT_PROMPT) else prompt
        self._save_config()
        self.settingsChanged.emit()

    @Slot(str, str, result=str)
    def cachedExplanation(self, word: str, sentence: str) -> str:
        return db.ai_explanation(self._db, word, sentence)

    @Slot(str, str)
    def explainWord(self, word: str, sentence: str):
        """word as shown in sentence; answers with wordExplained (the popup and the card share the answer)."""
        if (word, sentence) in self._explaining:
            return
        self._explaining.add((word, sentence))
        language, prompt = self._cfg["ai_language"], self._cfg["ai_prompt"]

        def done(result):
            self._explaining.discard((word, sentence))
            if isinstance(result, Exception):
                error = str(result) if isinstance(result, ai.AIError) else f"AI explanation failed: {result}"
                self.wordExplained.emit(word, sentence, "", error)
            else:
                self._explained(word, sentence, result)

        self._in_background(lambda: ai.explain(word, sentence, language, prompt), done)

    def _explained(self, word: str, sentence: str, answer: tuple[str, str]):
        db.save_ai_explanation(self._db, word, sentence, *answer)
        self.wordExplained.emit(word, sentence, answer[0], "")

    @Slot(str)
    def findAnkiNotes(self, word: str):
        """Answers with ankiNotesFound: the popup shows "already in Anki" and a button to open the notes."""
        url, sources, own = self._cfg["anki_url"], self._cfg["anki_note_fields"], db.card_note_ids(self._db, word)
        self._in_background(lambda: anki.find_notes(url, word, sources, own),
                            lambda ids: self.ankiNotesFound.emit(word, [] if isinstance(ids, Exception) else ids))

    @Slot(list)
    def openAnkiNotes(self, note_ids: list):
        """Opens Anki's card browser on these notes."""
        query = "nid:" + ",".join(str(int(i)) for i in note_ids)
        self._in_background(lambda: anki.invoke(self._cfg["anki_url"], "guiBrowse", query=query),
                            lambda r: isinstance(r, Exception) and self._set_export(False, f"Couldn't open Anki: {r}"))

    def _set_export(self, exporting: bool, message: str):
        self._exporting, self._export_message = exporting, message
        self.cardExportChanged.emit()

    exportingCard = Property(bool, lambda self: self._exporting, notify=cardExportChanged)
    exportMessage = Property(str, lambda self: self._export_message, notify=cardExportChanged)

    # --- YouTube ---------------------------------------------------------
    @Slot(str)
    def openYoutube(self, url: str):
        url = url.strip()
        if self._youtube_busy or not url:
            return
        self._set_youtube(True, "Fetching the video…")

        def done(result):
            if isinstance(result, Exception):
                self._set_youtube(False, f"Couldn't open it: {result}")
                return
            self._set_youtube(False, "" if result["subtitles"] else
                              "This video has no Chinese subtitles on YouTube; you can open a subtitle file in the player.")
            result["subtitles"] = [QUrl.fromLocalFile(p).toString() for p in result["subtitles"]]
            result["page"] = url  # the library keeps the page: stream URLs expire
            self.youtubeReady.emit(result)

        self._in_background(lambda: youtube.resolve(url), done)

    def _set_youtube(self, busy: bool, message: str):
        self._youtube_busy, self._youtube_message = busy, message
        self.youtubeChanged.emit()

    youtubeBusy = Property(bool, lambda self: self._youtube_busy, notify=youtubeChanged)
    youtubeMessage = Property(str, lambda self: self._youtube_message, notify=youtubeChanged)

    # --- Library and activity ---------------------------------------------
    @Slot(str, str, str, result=float)
    def mediaOpened(self, key: str, kind: str, title: str) -> float:
        """Returns where to resume, in seconds (0: from the start)."""
        if not key:
            return 0.0
        saved = next((m for m in db.list_media(self._db) if m["key"] == key), None)
        db.open_media(self._db, key, kind, title or Path(key).stem, datetime.now().isoformat(timespec="seconds"))
        self._refresh_library()
        if saved and 5 < saved["position"] < saved["duration"] - 10:
            return saved["position"]
        return 0.0

    @Slot(str, float, float, str)
    def mediaClosed(self, key: str, position: float, duration: float, frame_source: str):
        """Saves where you stopped and grabs that frame as the library thumbnail."""
        if not key:
            return
        db.update_media(self._db, key, position=position, duration=duration)
        self._refresh_library()
        if not frame_source:
            return
        thumb = Path(youtube.CACHE_DIR).parent / "thumbnails" / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".jpg")

        def work():
            data = cards.screenshot(frame_source, max(0.0, position - 0.5), width=480, jpeg=True)
            thumb.parent.mkdir(parents=True, exist_ok=True)
            thumb.write_bytes(data)
            return str(thumb)

        def done(result):
            if not isinstance(result, Exception):  # no thumbnail is fine: the card shows the title
                db.update_media(self._db, key, thumbnail=result)
                self._refresh_library()

        self._in_background(work, done)

    @Slot(str)
    def removeMedia(self, key: str):
        db.remove_media(self._db, key)
        self._refresh_library()

    def _refresh_library(self):
        """Coverage and i+1 of every video with today's word statuses, and its unknown words across all."""
        library, unknown = [], Counter()
        for m in db.list_media(self._db):
            info = video_stats.compute(m["segments"], self._status) if m["segments"] else {"hasChinese": False}
            if info["hasChinese"]:
                unknown.update({w["word"]: w["count"] for w in info["topUnknown"]})
            mtime = os.path.getmtime(m["thumbnail"]) if m["thumbnail"] and os.path.exists(m["thumbnail"]) else 0
            library.append({
                **{k: v for k, v in m.items() if k != "segments"},
                "thumbnail": QUrl.fromLocalFile(m["thumbnail"]).toString() + f"?v={mtime:.0f}" if mtime else "",
                "hasChinese": info["hasChinese"],
                "coverage": info.get("coverage", 0),
                "learningShare": info.get("uniqueLearning", 0) / max(1, info.get("uniqueWords", 0)),
                "oneUnknown": len(info.get("oneUnknownLines", [])),
                "unknownWords": info.get("uniqueUnknown", 0),
            })
        self._library = library
        self._library_unknown = [{"word": w, "count": n, "pinyin": self.pinyin(w)} for w, n in unknown.most_common(8)]
        self.libraryChanged.emit()

    library = Property(list, lambda self: self._library, notify=libraryChanged)
    libraryUnknown = Property(list, lambda self: self._library_unknown, notify=libraryChanged)

    @Slot(result="QVariantMap")
    def activity(self) -> dict:
        """Heatmap of the last 26 weeks (columns from Monday) and this week's totals."""
        today = date.today()
        days = db.activity(self._db, today, 7 * 25 + today.weekday() + 1)
        week = days[-(today.weekday() + 1):]
        streak = 0
        for d in reversed(days if days[-1]["seconds"] or days[-1]["cards"] else days[:-1]):  # today may be still empty
            if not (d["seconds"] or d["cards"]):
                break
            streak += 1
        return {"days": days, "weekSeconds": sum(d["seconds"] for d in week), "weekCards": sum(d["cards"] for d in week),
                "totalSeconds": sum(d["seconds"] for d in days), "totalCards": sum(d["cards"] for d in days),
                "streak": streak}

    # --- Statistics page ----------------------------------------------------
    def _frequency_lists(self) -> tuple[list[dict], int]:
        """Enabled frequency lists for the coverage picker, and the HSK one (0 when there is none)."""
        lists = [d for d in self._dictionaries if d["enabled"] and d["frequencies"]]
        hsk = next((d["id"] for d in lists if "hsk" in d["title"].lower()), 0)
        return [{"id": d["id"], "title": d["title"]} for d in lists if d["id"] != hsk], hsk

    @Slot(int, int, result="QVariantMap")
    def statistics(self, days: int, frequency_id: int) -> dict:
        """Everything the statistics page shows, for the last `days` days (<= 0: since the beginning)."""
        today = date.today()
        first = stats.first_day(self._db, today, days)
        time, weekly = stats.time_series(self._db, first, today)
        seconds, cards_made = sum(d["seconds"] for d in time), sum(d["cards"] for d in time)
        vocab = stats.vocabulary(self._db, first)
        zero = {"known": 0, "learning": 0}  # "All", or a period that starts before the history
        start = vocab[0] if days > 0 and vocab and vocab[0]["date"] == first.isoformat() else zero
        end = vocab[-1] if vocab else zero
        longest, current = stats.streaks(self._db, today)
        lists, hsk = self._frequency_lists()
        if frequency_id not in [f["id"] for f in lists]:
            frequency_id = lists[0]["id"] if lists else 0
        intervals = {_to_simplified(w): i for w, i in db.anki_word_intervals(self._db).items()}
        per_media = stats.cards_by_media(self._db)
        library = sorted(({**m, "cards": per_media.get(m["key"], 0)} for m in self._library if m["hasChinese"]),
                         key=lambda m: abs(m["coverage"] - 0.9))  # the best next watch first: ~90% understood
        return {
            "first": first.isoformat(),
            "days": (today - first).days + 1,
            "known": self._stats["known"],
            "learning": self._stats["learning"],
            "hasHistory": bool(vocab),
            "knownGain": end["known"] - start["known"],
            "newWords": end["known"] + end["learning"] - start["known"] - start["learning"],
            "vocabulary": vocab,
            "seconds": seconds,
            "cards": cards_made,
            "time": time,
            "weekly": weekly,
            "activeDays": stats.active_days(self._db, first),
            "longestStreak": longest,
            "currentStreak": current,
            "activeHour": stats.active_hour(self._db, first) if seconds else -1,
            "frequencyLists": lists,
            "frequencyId": frequency_id,
            "frequency": stats.frequency_coverage(self._db, frequency_id, self._status) if frequency_id else [],
            "hskId": hsk,
            "hsk": stats.hsk_levels(self._db, hsk, self._status) if hsk else [],
            "library": library,
            "mined": stats.mined(self._db, intervals.get, self._cfg["known_interval_days"]),
        }

    @Slot(str, int, int, result=list)
    def missingWords(self, kind: str, dict_id: int, value: int) -> list:
        """Unknown words of a frequency tier (value: top N) or an HSK level (value: the level), with a gloss."""
        words = (stats.missing_frequent(self._db, dict_id, value, self._status) if kind == "frequency"
                 else stats.missing_hsk(self._db, dict_id, value, self._status))
        out = []
        for word in words:
            groups = self.lookup(word, word)["dictionaries"] if self._dictionary_ready else []
            # the entry with the most senses is usually the main one (后: 後 "back", not 后 "empress")
            main = max(groups[0]["entries"], key=lambda e: len(e["definitions"]), default=None) if groups else None
            out.append({"word": word, "pinyin": self.pinyin(word),
                        "gloss": main["definitions"][0] if main and main["definitions"] else ""})
        return out

    # --- Themes -----------------------------------------------------------
    def _theme_get(self) -> dict:
        return self._themes.get(self._cfg["theme"]) or self._themes[themes.DEFAULT]

    theme = Property("QVariantMap", _theme_get, notify=themeChanged)
    themeList = Property(list, lambda self: list(self._themes.values()), notify=themeChanged)

    @Slot(str)
    def setTheme(self, theme_id: str):
        if theme_id in self._themes:
            self._cfg["theme"] = theme_id
            self._save_config()
            self.themeChanged.emit()

    # --- Player -----------------------------------------------------------
    @Slot(str, result=str)
    def sentencePinyin(self, text: str) -> str:
        if not text or not self._dictionary_ready:
            return ""
        return chinese.sentence_pinyin(self.tokenize(text)["tokens"], self._reading_of)

    @Slot(bool)
    def setShowPinyin(self, show: bool):
        self._cfg["show_pinyin"] = show
        self._save_config()
        self.settingsChanged.emit()

    @Slot(bool)
    def setToneColors(self, on: bool):
        self._cfg["tone_colors"] = on
        self._save_config()
        self.settingsChanged.emit()

    @Slot(str, str, result=str)
    def convertScript(self, text: str, script: str) -> str:
        converter = _SCRIPT_CONVERTERS.get(script)
        return converter.convert(text) if converter else text

    @Slot(float)
    def recordWatchTime(self, seconds: float):
        if seconds < 1:
            return
        started = datetime.now() - timedelta(seconds=seconds)
        db.add_watch_session(self._db, started.isoformat(timespec="seconds"), seconds)
        self._refresh_stats()

    @Slot(str)
    def setSubtitleScript(self, script: str):
        if script in ("original", *_SCRIPT_CONVERTERS):
            self._cfg["subtitle_script"] = script
            self._save_config()
            self.settingsChanged.emit()

    # --- Account sync -----------------------------------------------------
    def _settings_snapshot(self) -> dict:
        return copy.deepcopy({k: self._cfg[k] for k in cloud.SYNCED_SETTINGS})

    def _save_config(self):
        """Saves config.json and queues the synced settings that changed."""
        config.save(self._cfg)
        for key in cloud.SYNCED_SETTINGS:
            if self._cfg[key] != self._synced_settings[key]:
                db.mark_pending(self._db, "setting", key)
        self._synced_settings = self._settings_snapshot()

    def _set_cloud(self, busy: bool, message: str):
        self._cloud_busy, self._cloud_message = busy, message
        self.accountChanged.emit()

    accountServer = Property(str, lambda self: self._cfg["account"]["server"], notify=accountChanged)
    accountUser = Property(str, lambda self: self._cfg["account"]["username"], notify=accountChanged)
    accountLoggedIn = Property(bool, lambda self: self._client is not None, notify=accountChanged)
    cloudBusy = Property(bool, lambda self: self._cloud_busy, notify=accountChanged)
    cloudMessage = Property(str, lambda self: self._cloud_message, notify=accountChanged)
    cloudLastSync = Property(str, lambda self: self._cloud_last, notify=accountChanged)

    @Slot(str, str, str)
    def accountLogin(self, server: str, username: str, password: str):
        self._account_auth(server, username, lambda client: client.login(password))

    @Slot(str, str, str, str)
    def accountRegister(self, server: str, invite: str, username: str, password: str):
        self._account_auth(server, username, lambda client: client.register(invite, password))

    def _account_auth(self, server: str, username: str, action):
        if self._cloud_busy:
            return
        try:
            client = cloud.Client(server, username)
        except cloud.CloudError as e:
            self._set_cloud(False, str(e))
            return
        self._set_cloud(True, "Signing in…")

        def work():
            action(client)
            cloud.start_over(db.connect())  # pull everything and offer what this computer has

        def done(result):
            if isinstance(result, Exception):
                self._set_cloud(False, str(result) if isinstance(result, cloud.CloudError) else f"Error: {result}")
                return
            self._client = client
            self._cfg["account"] = {"server": client.server, "username": client.username, "active": True}
            config.save(self._cfg)
            self._set_cloud(False, "")
            self.cloudSync()

        self._in_background(work, done)

    @Slot()
    def accountLogout(self):
        client = self._client
        if client is None:
            return
        self._drop_account("")
        self._in_background(client.logout, lambda result: None)

    def _drop_account(self, message: str):
        self._client = None
        self._cfg["account"] = {**self._cfg["account"], "active": False}
        config.save(self._cfg)
        self._set_cloud(False, message)

    @Slot()
    def cloudSync(self):
        if self._client is None or self._cloud_busy:
            return
        self._set_cloud(True, "Syncing…")
        client, cfg = self._client, copy.deepcopy(self._cfg)

        def work():
            con = db.connect()
            try:
                return cloud.sync(con, client, cfg), cfg
            finally:
                con.close()

        self._in_background(work, self._on_cloud_synced)

    def _on_cloud_synced(self, result):
        if isinstance(result, cloud.LoggedOut):
            self._drop_account(str(result))
            return
        if isinstance(result, Exception):
            self._set_cloud(False, str(result) if isinstance(result, cloud.CloudError) else f"Sync failed: {result}")
            return
        touched, cfg = result
        if "setting" in touched:
            for key in cloud.SYNCED_SETTINGS:
                self._cfg[key] = cfg[key]
            self._synced_settings = self._settings_snapshot()  # came from the server: nothing to queue
            config.save(self._cfg)
            self.settingsChanged.emit()
            self.themeChanged.emit()
        if "word_status" in touched:
            self._overrides = db.word_overrides(self._db)
            self._bump_status()  # also rebuilds the library
        elif "media" in touched:
            self._refresh_library()
        if touched & {"word_status", "watch_session", "card"}:
            self._refresh_stats()
        self._cloud_last = datetime.now().strftime("%H:%M")
        self._set_cloud(False, "")

    def final_sync(self):
        """On quit: send what is still pending, briefly, so the other computer sees today's work."""
        if self._client is None or not cloud.pending_count(self._db):
            return
        self._client.timeout = 5
        try:
            cloud.push(self._db, self._client, self._cfg)
        except Exception:  # offline or logged out: it goes up on the next start
            pass

    # --- Settings -------------------------------------------------------
    def _setting(key, kind, notify, to_qml=lambda v: v):  # noqa: N805
        return Property(kind, lambda self: to_qml(self._cfg[key]), notify=notify)

    ankiUrl = _setting("anki_url", str, settingsChanged)
    ankiNoteFields = _setting("anki_note_fields", list, settingsChanged)
    knownIntervalDays = _setting("known_interval_days", int, settingsChanged)
    subtitleScript = _setting("subtitle_script", str, settingsChanged)
    showPinyin = _setting("show_pinyin", bool, settingsChanged)
    toneColors = _setting("tone_colors", bool, settingsChanged)
    cardSettings = _setting("card", "QVariantMap", settingsChanged)
    del _setting

    @Slot(str, list, int, "QVariantMap")
    def saveSettings(self, anki_url: str, sources: list, known_days: int, card: dict):
        self._cfg["anki_url"] = anki_url.strip() or config.DEFAULTS["anki_url"]
        clean = []
        for src in sources:  # drop half-filled rows and duplicates
            pair = {"note_type": str(src.get("note_type") or ""), "field": str(src.get("field") or "")}
            if pair["note_type"] and pair["field"] and pair not in clean:
                clean.append(pair)
        self._cfg["anki_note_fields"] = clean
        self._cfg["known_interval_days"] = max(1, known_days)
        self._cfg["card"] = {
            "note_type": str(card.get("note_type") or ""),
            "deck": str(card.get("deck") or ""),
            "field_items": {str(f): v for f, v in (card.get("field_items") or {}).items() if v in cards.ITEMS},
            "voice": str(card.get("voice") or cards.DEFAULT_VOICE),
        }
        self._save_config()
        self.settingsChanged.emit()
        self.checkAnki()
        if self._anki_version:
            self.syncAnki()
