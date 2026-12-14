"""YouTube (and other yt-dlp sites): stream URLs for mpv and ffmpeg, Chinese subtitles saved to a local cache."""

import os
from pathlib import Path

import yt_dlp

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "ankiminer" / "youtube"
# h264 first: the player decodes in software, and AV1/VP9 at 1080p cost far more CPU
FORMAT = "bv*[height<=1080][vcodec^=avc1]+ba/bv*[height<=1080]+ba/b[height<=1080]/b"


class YoutubeError(Exception):
    pass


def chinese_subtitles(info: dict) -> list[tuple[str, str, str]]:
    """(language, url, ext) of the subtitles uploaded in Chinese; srt preferred over vtt.

    shortcut: YouTube's automatic captions are skipped (rolling duplicated lines, often machine-translated);
    videos without real subtitles wait for speech recognition."""
    found = []
    for lang, tracks in (info.get("subtitles") or {}).items():
        if not lang.lower().startswith("zh"):
            continue
        by_ext = {t.get("ext"): t["url"] for t in tracks if t.get("url")}
        ext = next((e for e in ("srt", "vtt") if e in by_ext), None)
        if ext:
            found.append((lang, by_ext[ext], ext))
    return found


def resolve(url: str, cache_dir: Path = CACHE_DIR) -> dict:
    """{title, video, audio ("" when the video URL has sound), subtitles: [local paths]}.

    shortcut: stream URLs expire after some hours; reopen the video if cards stop getting audio."""
    options = {"quiet": True, "no_warnings": True, "noplaylist": True, "format": FORMAT}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
            subtitles = []
            for lang, sub_url, ext in chinese_subtitles(info):
                path = cache_dir / f"{info['id']}.{lang}.{ext}"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(ydl.urlopen(sub_url).read())
                subtitles.append(str(path))
    except yt_dlp.utils.DownloadError as e:
        raise YoutubeError(str(e).removeprefix("ERROR: ")) from None
    streams = info.get("requested_formats") or [info]
    return {
        "title": info.get("title") or url,
        "video": streams[0]["url"],
        "audio": streams[1]["url"] if len(streams) > 1 else "",
        "subtitles": subtitles,
    }
