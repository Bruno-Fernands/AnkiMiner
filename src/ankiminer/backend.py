import threading

from PySide6.QtCore import Property, QByteArray, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import anki, config, db


class Backend(QObject):
    """Everything the QML screens read or call goes through here."""

    ankiChanged = Signal()
    statsChanged = Signal()
    settingsChanged = Signal()
    syncChanged = Signal()
    _syncFinished = Signal(object)  # emitted from the sync thread, handled on the UI thread

    def __init__(self):
        super().__init__()
        self._cfg = config.load()
        self._db = db.connect()
        self._stats = db.stats(self._db)
        self._anki_version = 0  # 0 = not connected
        self._syncing = False
        self._sync_message = ""

        self._syncFinished.connect(self._on_sync_finished)
        self._net = QNetworkAccessManager(self)
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.checkAnki)
        self._timer.start()
        self.checkAnki()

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

    # --- Anki word sync -------------------------------------------------
    @Slot()
    def syncAnki(self):
        if self._syncing:
            return
        if not self._cfg["anki_query"].strip():
            self._set_sync(False, "Defina nas Configurações a busca do Anki (ex.: deck:Chines).")
            return
        self._set_sync(True, "Lendo cartas do Anki…")
        cfg = dict(self._cfg)
        threading.Thread(target=self._sync_worker, args=(cfg,), daemon=True).start()

    def _sync_worker(self, cfg: dict):
        try:
            cards = anki.fetch_cards(cfg["anki_url"], cfg["anki_query"])
            words, skipped = anki.classify(cards, cfg["anki_word_fields"], cfg["known_interval_days"])
            self._syncFinished.emit((words, len(cards), skipped, None))
        except Exception as e:  # shown to the user; the previous snapshot stays in the db
            self._syncFinished.emit((None, 0, 0, str(e) or type(e).__name__))

    def _on_sync_finished(self, result):
        words, n_cards, skipped, error = result
        if error:
            self._set_sync(False, f"Falha ao ler o Anki: {error}")
            return
        db.replace_anki_words(self._db, words)
        self._refresh_stats()
        msg = f"{n_cards} cartas lidas, {len(words)} palavras."
        if skipped:
            msg += f" Cartas sem hanzi nos campos configurados: {skipped}."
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
    del _stat

    # --- Settings -------------------------------------------------------
    def _setting(key, kind, notify, to_qml=lambda v: v):  # noqa: N805
        return Property(kind, lambda self: to_qml(self._cfg[key]), notify=notify)

    ankiUrl = _setting("anki_url", str, settingsChanged)
    ankiQuery = _setting("anki_query", str, settingsChanged)
    ankiWordFields = _setting("anki_word_fields", str, settingsChanged, ", ".join)
    knownIntervalDays = _setting("known_interval_days", int, settingsChanged)
    del _setting

    @Slot(str, str, str, int)
    def saveSettings(self, anki_url: str, anki_query: str, word_fields: str, known_days: int):
        self._cfg["anki_url"] = anki_url.strip() or config.DEFAULTS["anki_url"]
        self._cfg["anki_query"] = anki_query.strip()
        self._cfg["anki_word_fields"] = [f.strip() for f in word_fields.split(",") if f.strip()]
        self._cfg["known_interval_days"] = max(1, known_days)
        config.save(self._cfg)
        self.settingsChanged.emit()
        self.checkAnki()
        if self._anki_version:
            self.syncAnki()
