from PySide6.QtCore import Property, QByteArray, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import anki, config, db


class Backend(QObject):
    """Everything the QML screens read or call goes through here."""

    ankiChanged = Signal()
    statsChanged = Signal()
    settingsChanged = Signal()

    def __init__(self):
        super().__init__()
        self._cfg = config.load()
        self._db = db.connect()
        self._stats = db.stats(self._db)
        self._anki_version = 0  # 0 = not connected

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
            self._anki_version = version
            self.ankiChanged.emit()

    def _anki_connected(self):
        return self._anki_version > 0

    def _anki_version_get(self):
        return self._anki_version

    ankiConnected = Property(bool, _anki_connected, notify=ankiChanged)
    ankiVersion = Property(int, _anki_version_get, notify=ankiChanged)

    # --- Stats ----------------------------------------------------------
    def _hours(self):
        return self._stats["hours_watched"]

    def _cards(self):
        return self._stats["cards_made"]

    hoursWatched = Property(float, _hours, notify=statsChanged)
    cardsMade = Property(int, _cards, notify=statsChanged)

    # --- Settings -------------------------------------------------------
    def _anki_url(self):
        return self._cfg["anki_url"]

    ankiUrl = Property(str, _anki_url, notify=settingsChanged)

    @Slot(str)
    def saveSettings(self, anki_url: str):
        self._cfg["anki_url"] = anki_url.strip() or config.DEFAULTS["anki_url"]
        config.save(self._cfg)
        self.settingsChanged.emit()
        self.checkAnki()
