import os
import signal
import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtQuickControls2 import QQuickStyle

from . import player  # noqa: F401 - registers the MpvPlayer QML type
from .backend import Backend


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Qt's loop swallows KeyboardInterrupt; let Ctrl+C close the app
    # mpv draws through OpenGL. shortcut: the threaded render loop deadlocks with mpv's callbacks, so render on the
    # GUI thread (fine for 30-60 fps video); revisit if the UI ever stutters during playback
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
    os.environ.setdefault("QSG_RENDER_LOOP", "basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("AnkiMiner")
    for font in (Path(__file__).parent / "fonts").glob("*.ttf"):  # Inter for the interface; CJK fonts come from the system
        QFontDatabase.addApplicationFont(str(font))
    QQuickStyle.setStyle("Material")

    backend = Backend()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(Path(__file__).parent / "qml" / "Main.qml")
    if not engine.rootObjects():
        sys.exit(1)
    code = app.exec()
    backend.final_sync()
    del engine  # destroy QML before backend, or bindings read a dead object on exit
    sys.exit(code)
