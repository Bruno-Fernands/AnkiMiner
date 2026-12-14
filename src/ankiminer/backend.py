import threading
from datetime import datetime, timedelta

import opencc

from PySide6.QtCore import Property, QByteArray, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import anki, cards, chinese, config, db, dictionary, video_stats, youtube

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
    youtubeReady = Signal("QVariantMap")  # youtube.resolve() result: open a player with it
    fieldsReady = Signal(str, list)  # note type, its field names
    _workerDone = Signal(object, object)  # (callback, result) from a worker thread, run on the UI thread

    def __init__(self):
        super().__init__()
        self._cfg = config.load()
        self._db = db.connect()
        self._stats = db.stats(self._db)
        self._anki_version = 0  # 0 = not connected
        self._syncing = False
        self._sync_message = ""
        self._note_types: list[str] = []
        self._decks: list[str] = []
        self._exporting = False
        self._export_message = ""
        self._youtube_busy = False
        self._youtube_message = ""
        self._dictionary_ready = False
        self._dictionary_message = "Carregando dicionário…"
        self._importing = False
        self._dictionaries = dictionary.list_dictionaries(self._db)
        self._video_segmented = None  # [(start, words)] of the subtitle track being watched
        self._video_stats: dict = {}
        self._video_stats_message = ""
        self._analysis_id = 0  # ignore results of an analysis superseded by a newer track
        self._status_revision = 0
        self._load_word_status()

        self._workerDone.connect(lambda callback, result: callback(result))
        self._net = QNetworkAccessManager(self)
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.checkAnki)
        self._timer.start()
        self.checkAnki()
        self._load_dictionary()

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
            self._set_sync(False, "Escolha nas Configurações os tipos de nota e campos que têm as palavras.")
            return
        self._set_sync(True, "Lendo cartas do Anki…")
        url, known_days = self._cfg["anki_url"], self._cfg["known_interval_days"]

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
            return words, len(card_ids), skipped

        self._in_background(work, self._on_sync_finished)

    def _on_sync_finished(self, result):
        if isinstance(result, Exception):  # the previous snapshot stays in the db
            self._set_sync(False, f"Falha ao ler o Anki: {result or type(result).__name__}")
            return
        words, n_cards, skipped = result
        db.replace_anki_words(self._db, words)
        self._refresh_stats()
        self._load_word_status()
        msg = f"{n_cards} cartas lidas, {len(words)} palavras."
        if skipped:
            msg += f" Cartas sem hanzi no campo escolhido: {skipped}."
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
                self._dictionary_message = f"Dicionário indisponível: {result}"
            else:
                self._dictionary_ready, self._dictionary_message = True, ""
            self.dictionaryChanged.emit()
            self._refresh_dictionaries()
            self._bump_status()  # subtitles shown so far were not segmented yet

        if not dictionary.has_cedict(self._db):
            self._dictionary_message = "Baixando o dicionário CC-CEDICT (só na primeira vez)…"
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
        self._dictionary_message = "Importando dicionário…"
        self.dictionariesChanged.emit()
        self.dictionaryChanged.emit()
        self._in_background(lambda: dictionary.import_yomitan(db.connect(), path), self._on_imported)

    def _on_imported(self, result):
        self._importing = False
        if isinstance(result, Exception):
            self._dictionary_message = f"Não consegui importar: {result}"
        else:
            kinds = [f"{result['terms']} definições"] * bool(result["terms"])
            kinds += [f"{result['frequencies']} frequências"] * bool(result["frequencies"])
            self._dictionary_message = f"“{result['title']}” importado: {', '.join(kinds)}."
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

    def _status(self, word: str) -> str:
        if not word:
            return "none"
        return self._overrides.get(word) or self._word_status.get(word, "unknown")

    statusRevision = Property(int, lambda self: self._status_revision, notify=wordStatusChanged)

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
    @Slot(QUrl, "QVariantMap")
    def analyzeSubtitles(self, video: QUrl, track: dict):
        self._analysis_id += 1
        analysis_id = self._analysis_id
        self._video_segmented, self._video_stats = None, {}
        if not track:
            self._set_video_stats_message("Sem legenda para analisar.")
            return
        self._set_video_stats_message("Analisando a legenda…")
        path = video.toLocalFile() if video.isLocalFile() else video.toString()

        def work():
            lines = video_stats.load_lines(path, track)
            chinese.initialize()  # no-op once loaded
            return video_stats.segment(lines, opencc.OpenCC("t2s").convert)  # own converter: other thread

        def done(result):
            if analysis_id != self._analysis_id:
                return
            if isinstance(result, Exception):
                self._set_video_stats_message(f"Não consegui ler a legenda: {result}")
                return
            self._video_segmented = result
            self._recompute_video_stats()

        self._in_background(work, done)

    def _recompute_video_stats(self):
        self._video_stats = video_stats.compute(self._video_segmented, self._status)
        has_chinese = self._video_stats["hasChinese"]
        self._set_video_stats_message("" if has_chinese else "Esta legenda não tem texto em chinês.")

    def _set_video_stats_message(self, message: str):
        self._video_stats_message = message
        self.videoStatsChanged.emit()

    videoStats = Property("QVariantMap", lambda self: self._video_stats, notify=videoStatsChanged)
    videoStatsMessage = Property(str, lambda self: self._video_stats_message, notify=videoStatsChanged)

    # --- Card export ------------------------------------------------------
    @Slot(str, str, int, int, "QVariantMap")
    def exportCard(self, word: str, display_sentence: str, start: int, end: int, clip: dict):
        """word: simplified, as segmented; display_sentence[start:end] is the word as shown on screen."""
        settings = self._cfg["card"]
        if self._exporting or not word:
            return
        if not (settings["note_type"] and settings["deck"] and settings["field_items"]):
            self._set_export(False, "Escolha o tipo de nota, o baralho e os campos da carta nas Configurações.")
            return
        displayed = display_sentence[start:end]
        info = self.lookup(word, displayed)
        values = {
            "word": displayed,
            "reading": self.pinyin(word),
            "definition": cards.definition_html(info["dictionaries"]),
            "frequency": info["frequencies"][0]["display"] if info["frequencies"] else "",
            "sentence": cards.sentence_html(display_sentence, start, end),
            "sentence_pinyin": chinese.sentence_pinyin(self.tokenize(display_sentence)["tokens"], self._reading_of),
        }
        url, wanted = self._cfg["anki_url"], set(settings["field_items"].values())
        video, sub_start, sub_end = clip.get("path", ""), clip.get("subStart"), clip.get("subEnd")

        def work():
            media, warning = {}, ""
            if "sentence_audio" in wanted and sub_start is not None and sub_end is not None:
                media["sentence_audio"] = cards.sentence_audio(clip.get("audioPath") or video, sub_start, sub_end,
                                                               int(clip.get("audioIndex", -1)))
            if "picture" in wanted:
                media["picture"] = cards.screenshot(video, clip.get("position", 0.0))
            if "word_audio" in wanted:
                try:  # online: without it the card is still worth making
                    media["word_audio"] = cards.word_audio(displayed, settings["voice"])
                except Exception as e:
                    warning = f" (sem áudio da palavra: {e or type(e).__name__})"
            note = cards.build_note(settings, values, media, cards.media_name(word))
            return anki.invoke(url, "addNote", note=note), warning

        def done(result):
            if isinstance(result, Exception):
                text = str(result)
                if "duplicate" in text:
                    text = "já existe uma carta com essa palavra nesse baralho"
                self._set_export(False, f"Não criei a carta: {text}")
                return
            note_id, warning = result
            db.add_card(self._db, datetime.now().isoformat(timespec="seconds"), word, note_id)
            if self._overrides.get(word) == "unknown":  # it's in Anki now: let the Anki status count
                db.clear_override(self._db, word)
                del self._overrides[word]
            self._word_status.setdefault(word, "learning")  # until the next sync reads the new card
            self._refresh_stats()
            self._bump_status()
            self._set_export(False, f"Carta de {displayed} criada{warning}.")

        self._set_export(True, "Criando carta…")
        self._in_background(work, done)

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
        self._set_youtube(True, "Buscando o vídeo…")

        def done(result):
            if isinstance(result, Exception):
                self._set_youtube(False, f"Não consegui abrir: {result}")
                return
            self._set_youtube(False, "" if result["subtitles"] else
                              "Este vídeo não tem legenda em chinês no YouTube; dá para abrir uma no player (Legenda…).")
            result["subtitles"] = [QUrl.fromLocalFile(p).toString() for p in result["subtitles"]]
            self.youtubeReady.emit(result)

        self._in_background(lambda: youtube.resolve(url), done)

    def _set_youtube(self, busy: bool, message: str):
        self._youtube_busy, self._youtube_message = busy, message
        self.youtubeChanged.emit()

    youtubeBusy = Property(bool, lambda self: self._youtube_busy, notify=youtubeChanged)
    youtubeMessage = Property(str, lambda self: self._youtube_message, notify=youtubeChanged)

    # --- Player -----------------------------------------------------------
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
            config.save(self._cfg)
            self.settingsChanged.emit()

    # --- Settings -------------------------------------------------------
    def _setting(key, kind, notify, to_qml=lambda v: v):  # noqa: N805
        return Property(kind, lambda self: to_qml(self._cfg[key]), notify=notify)

    ankiUrl = _setting("anki_url", str, settingsChanged)
    ankiNoteFields = _setting("anki_note_fields", list, settingsChanged)
    knownIntervalDays = _setting("known_interval_days", int, settingsChanged)
    subtitleScript = _setting("subtitle_script", str, settingsChanged)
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
        config.save(self._cfg)
        self.settingsChanged.emit()
        self.checkAnki()
        if self._anki_version:
            self.syncAnki()
