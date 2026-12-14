import signal
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from .backend import Backend


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Qt's loop swallows KeyboardInterrupt; let Ctrl+C close the app
    app = QGuiApplication(sys.argv)
    app.setApplicationName("AnkiMiner")
    QQuickStyle.setStyle("Material")

    backend = Backend()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(Path(__file__).parent / "qml" / "Main.qml")
    if not engine.rootObjects():
        sys.exit(1)
    code = app.exec()
    del engine  # destroy QML before backend, or bindings read a dead object on exit
    sys.exit(code)
