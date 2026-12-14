"""Video item for QML: mpv renders into a Qt Quick framebuffer, so QML can draw subtitles on top."""

import ctypes
import locale
import os

import mpv
from PySide6.QtCore import Property, QUrl, Signal, Slot
from PySide6.QtOpenGL import QOpenGLFramebufferObject
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickFramebufferObject, QQuickOpenGLUtils

QML_IMPORT_NAME = "AnkiMiner"
QML_IMPORT_MAJOR_VERSION = 1

# shortcut: resolves GL functions through EGL, which is what Qt uses on Wayland; X11/GLX would need glXGetProcAddress
_egl = ctypes.CDLL("libEGL.so.1")
_egl.eglGetProcAddress.restype = ctypes.c_void_p
_egl.eglGetProcAddress.argtypes = [ctypes.c_char_p]


def _get_proc_address(_ctx, name):
    return _egl.eglGetProcAddress(name)


_proc_address_fn = mpv.MpvGlGetProcAddressFn(_get_proc_address)  # module-level so ctypes never frees it


class _Renderer(QQuickFramebufferObject.Renderer):
    """Lives on Qt's render thread."""

    def __init__(self, item: "MpvPlayer"):
        super().__init__()
        self._item = item
        self._ctx = None

    def createFramebufferObject(self, size):
        if self._ctx is None:
            self._ctx = mpv.MpvRenderContext(
                self._item.mpv, "opengl", opengl_init_params={"get_proc_address": _proc_address_fn}
            )
            self._ctx.update_cb = self._item.frameReady.emit  # called on mpv's thread
            self._item.renderContextReady.emit()
        # keep a reference: PySide would otherwise free the FBO while Qt still renders into it
        self._fbo = QOpenGLFramebufferObject(size)
        return self._fbo

    def render(self):
        fbo = self.framebufferObject()
        self._ctx.render(flip_y=False, opengl_fbo={"w": fbo.width(), "h": fbo.height(), "fbo": fbo.handle()})
        QQuickOpenGLUtils.resetOpenGLState()

    def free(self):
        if self._ctx is not None:
            self._ctx.free()
            self._ctx = None


@QmlElement
class MpvPlayer(QQuickFramebufferObject):
    frameReady = Signal()
    renderContextReady = Signal()
    positionChanged = Signal()
    durationChanged = Signal()
    pausedChanged = Signal()
    subtitleChanged = Signal()
    subtitleTracksChanged = Signal()
    fileLoaded = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv refuses to start under a non-C numeric locale
        self.mpv = mpv.MPV(
            vo="libmpv",
            keep_open="yes",
            sub_auto="fuzzy",  # load subtitle files next to the video
            sub_visibility="no",  # we draw subtitles ourselves; sub-text still updates
            slang="zh,chi,zho,chs,cht,zh-Hans,zh-Hant",
        )
        self._renderer = None
        self._pending_url: QUrl | None = None  # mpv drops the video track if a file starts before the render context exists
        self._render_ready = False
        self._position = 0.0
        self._duration = 0.0
        self._paused = True
        self._subtitle = ""
        self._subtitle_tracks: list[dict] = []

        self.frameReady.connect(self.update)
        self.renderContextReady.connect(self._on_render_ready)
        # mpv observers run on mpv's event thread; signals hop to the GUI thread
        self._observe("time-pos", "_position", self.positionChanged, lambda v: v or 0.0)
        self._observe("duration", "_duration", self.durationChanged, lambda v: v or 0.0)
        self._observe("pause", "_paused", self.pausedChanged, bool)
        self._observe("sub-text", "_subtitle", self.subtitleChanged, lambda v: (v or "").strip())
        self._observe("track-list", "_subtitle_tracks", self.subtitleTracksChanged, _subtitle_tracks)
        self.mpv.event_callback("file-loaded")(lambda _e: self.fileLoaded.emit())

    def _observe(self, prop, attr, signal, convert):
        def changed(_name, value):
            setattr(self, attr, convert(value))
            signal.emit()

        self.mpv.observe_property(prop, changed)

    def createRenderer(self):
        self._renderer = _Renderer(self)  # keep a Python reference: Qt owns it but must not outlive the wrapper
        return self._renderer

    def releaseResources(self):
        if self._renderer is not None:
            self._renderer.free()

    @Slot()
    def shutdown(self):
        """Call before the window closes: the render context must go before mpv itself."""
        if self._renderer is not None:
            self._renderer.free()
        self.mpv.terminate()

    # --- commands -------------------------------------------------------
    def _on_render_ready(self):
        self._render_ready = True
        if self._pending_url is not None:
            self.load(self._pending_url)

    @Slot(QUrl)
    def load(self, url: QUrl):
        if not self._render_ready:
            self._pending_url = url
            return
        self._pending_url = None
        self.mpv.play(_path(url))
        self.mpv.pause = False

    @Slot(str)
    def setAudioFile(self, url: str):
        """Separate audio stream (YouTube serves video and audio apart); set before load()."""
        self.mpv.audio_files = [url] if url else []

    @Slot(QUrl)
    def addSubtitle(self, url: QUrl):
        self.mpv.command("sub-add", _path(url), "select")

    @Slot(int)
    def selectSubtitle(self, track_id: int):
        self.mpv.sid = track_id

    @Slot()
    def pause(self):
        self.mpv.pause = True

    @Slot()
    def togglePause(self):
        self.mpv.pause = not self.mpv.pause

    @Slot(float)
    def seek(self, seconds: float):
        self.mpv.seek(seconds, "relative+exact")

    @Slot(float)
    def seekTo(self, seconds: float):
        self.mpv.seek(seconds, "absolute+exact")

    @Slot()
    def subSeekPrevious(self):
        """Back to the start of the current line; from (near) its start, to the previous line."""
        start = self.mpv.sub_start
        if start is not None and self._position - start > 1.0:
            self.seekTo(start)
        else:
            self.mpv.command("sub-seek", -1)

    @Slot()
    def subSeekNext(self):
        self.mpv.command("sub-seek", 1)

    @Slot(result="QVariantMap")
    def clipInfo(self) -> dict:
        """What a card needs from the moment on screen: subtitle timing, frame time, audio stream."""
        audio = next((t for t in self.mpv.track_list or [] if t.get("type") == "audio" and t.get("selected")), {})
        external = audio.get("external-filename") if audio.get("external") else None  # YouTube's separate audio
        return {
            "path": self.mpv.path or "",
            "audioPath": external or "",
            "position": self._position,
            "subStart": self.mpv.sub_start,  # None when no subtitle is shown
            "subEnd": self.mpv.sub_end,
            "audioIndex": -1 if external else audio.get("ff-index", -1),
        }

    position = Property(float, lambda self: self._position, notify=positionChanged)
    duration = Property(float, lambda self: self._duration, notify=durationChanged)
    paused = Property(bool, lambda self: self._paused, notify=pausedChanged)
    subtitle = Property(str, lambda self: self._subtitle, notify=subtitleChanged)
    subtitleTracks = Property(list, lambda self: self._subtitle_tracks, notify=subtitleTracksChanged)


def _path(url: QUrl) -> str:
    return url.toLocalFile() if url.isLocalFile() else url.toString()


def _subtitle_tracks(tracks) -> list[dict]:
    return [
        {
            "id": t["id"],
            # dict.fromkeys drops repeats: mpv titles external files with their own file name
            "label": " · ".join(dict.fromkeys(
                str(x) for x in (t.get("lang"), t.get("title"), os.path.basename(t.get("external-filename") or "")) if x
            ))
            or f"Faixa {t['id']}",
            "selected": bool(t.get("selected")),
            "external": bool(t.get("external")),
            "externalFilename": t.get("external-filename") or "",
            "ffIndex": t.get("ff-index", -1),
            "codec": t.get("codec") or "",
        }
        for t in (tracks or [])
        if t.get("type") == "sub"
    ]
