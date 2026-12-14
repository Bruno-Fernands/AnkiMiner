import threading
from datetime import datetime, timedelta

import opencc

from PySide6.QtCore import Property, QByteArray, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import anki, chinese, config, db, dictionary
from .dictionary import Dictionary

# s2t only swaps characters; the regional variants (s2twp...) would also swap vocabulary
_SCRIPT_CONVERTERS = {"simplified": opencc.OpenCC("t2s"), "traditional": opencc.OpenCC("s2t")}
_to_simplified = _SCRIPT_CONVERTERS["simplified"].convert
DICTIONARY_PATH = db.DB_PATH.parent / "cedict_ts.u8"


class Backend(QObject):
    """Everything the QML screens read or call goes through here."""

    ankiChanged = Signal()
    statsChanged = Signal()
    settingsChanged = Signal()
    syncChanged = Signal()
    wordStatusChanged = Signal()
    dictionaryChanged = Signal()
    noteTypesChanged = Signal()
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
        self._dictionary: Dictionary | None = None
        self._dictionary_message = "Carregando dicionário…"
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
        url = self._cfg["anki_url"]
        self._in_background(lambda: anki.invoke(url, "modelNames"), self._on_note_types)

    def _on_note_types(self, result):
        self._note_types = [] if isinstance(result, Exception) else sorted(result)
        self.noteTypesChanged.emit()

    def _note_types_get(self):
        return self._note_types

    noteTypes = Property(list, _note_types_get, notify=noteTypesChanged)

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
    newWords = _stat("new", int, statsChanged)
    ignoredWords = _stat("ignored", int, statsChanged)
    del _stat

    # --- Dictionary and word status ---------------------------------------
    def _load_dictionary(self):
        def work():
            if not DICTIONARY_PATH.exists():
                dictionary.download(DICTIONARY_PATH)
            chinese.initialize()
            return Dictionary.load(DICTIONARY_PATH)

        def done(result):
            if isinstance(result, Exception):
                self._dictionary_message = f"Dicionário indisponível: {result}"
            else:
                self._dictionary, self._dictionary_message = result, ""
            self.dictionaryChanged.emit()
            self._bump_status()  # subtitles shown so far were not segmented yet

        if not DICTIONARY_PATH.exists():
            self._dictionary_message = "Baixando o dicionário CC-CEDICT (só na primeira vez)…"
        self._in_background(work, done)

    def _load_word_status(self):
        # Anki words may be traditional; subtitles are looked up in simplified
        self._word_status = {_to_simplified(w): s for w, s in db.anki_word_status(self._db).items()}
        self._ignored = db.ignored_words(self._db)
        self._bump_status()

    def _bump_status(self):
        self._status_revision += 1
        self.wordStatusChanged.emit()

    def _status(self, word: str) -> str:
        if not word:
            return "none"
        if word in self._ignored:
            return "ignored"
        return self._word_status.get(word, "unknown")

    statusRevision = Property(int, lambda self: self._status_revision, notify=wordStatusChanged)
    dictionaryReady = Property(bool, lambda self: self._dictionary is not None, notify=dictionaryChanged)
    dictionaryMessage = Property(str, lambda self: self._dictionary_message, notify=dictionaryChanged)

    @Slot(str, result="QVariantMap")
    def tokenize(self, display_text: str) -> dict:
        if self._dictionary is None:  # jieba isn't loaded yet either
            return {"sentence": display_text, "tokens": [{"text": display_text, "word": "", "start": 0,
                                                          "end": len(display_text), "status": "none"}]}
        sentence, tokens = chinese.tokenize(display_text, _to_simplified)
        for t in tokens:
            t["status"] = self._status(t["word"])
        return {"sentence": sentence, "tokens": tokens}

    @Slot(str, result="QVariantMap")
    def lookup(self, word: str) -> dict:
        entries = self._dictionary.lookup(word) if self._dictionary else []
        return {"word": word, "entries": entries, "status": self._status(word)}

    @Slot(str, int, int, result=list)
    def wordsAround(self, sentence: str, start: int, end: int) -> list:
        return self._dictionary.words_around(sentence, start, end) if self._dictionary else []

    @Slot(str, bool)
    def setIgnored(self, word: str, ignored: bool):
        db.set_ignored(self._db, word, ignored)
        self._ignored = db.ignored_words(self._db)
        self._refresh_stats()
        self._bump_status()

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
    del _setting

    @Slot(str, list, int)
    def saveSettings(self, anki_url: str, sources: list, known_days: int):
        self._cfg["anki_url"] = anki_url.strip() or config.DEFAULTS["anki_url"]
        clean = []
        for src in sources:  # drop half-filled rows and duplicates
            pair = {"note_type": str(src.get("note_type") or ""), "field": str(src.get("field") or "")}
            if pair["note_type"] and pair["field"] and pair not in clean:
                clean.append(pair)
        self._cfg["anki_note_fields"] = clean
        self._cfg["known_interval_days"] = max(1, known_days)
        config.save(self._cfg)
        self.settingsChanged.emit()
        self.checkAnki()
        if self._anki_version:
            self.syncAnki()
