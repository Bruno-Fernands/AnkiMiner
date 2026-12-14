"""Anki cards from the player: sentence audio and a screenshot cut with ffmpeg, sent with AnkiConnect's addNote."""

import base64
import html
import re
import subprocess
import time

# what the app can fill in; config "card.fields" maps each one to a field of the chosen note type
ITEMS = ("word", "reading", "definition", "sentence", "sentence_audio", "picture")
AUDIO_PADDING = (0.1, 0.25)  # seconds before / after the subtitle: timings often cut the first and last syllable


class CardError(Exception):
    pass


def _ffmpeg(args: list[str]) -> bytes:
    run = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *args], capture_output=True)
    if run.returncode or not run.stdout:
        raise CardError(f"ffmpeg falhou: {run.stderr.decode(errors='replace').strip()[-300:]}")
    return run.stdout


def sentence_audio(video: str, start: float, end: float, audio_index: int = -1) -> bytes:
    start = max(0.0, start - AUDIO_PADDING[0])
    stream = f"0:{audio_index}" if audio_index >= 0 else "0:a:0"
    return _ffmpeg(["-ss", f"{start:.3f}", "-i", video, "-t", f"{end + AUDIO_PADDING[1] - start:.3f}",
                    "-map", stream, "-vn", "-c:a", "libmp3lame", "-q:a", "4", "-f", "mp3", "-"])


def screenshot(video: str, at: float, width: int = 640) -> bytes:
    return _ffmpeg(["-ss", f"{at:.3f}", "-i", video, "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2",
                    "-c:v", "libwebp", "-quality", "80", "-f", "webp", "-"])


def definition_html(entries: list[dict]) -> str:
    return "<br>".join(
        (f"<b>{html.escape(e['reading'])}</b> " if e["reading"] else "") + html.escape("; ".join(e["definitions"][:6]))
        for e in entries[:4]
    )


def sentence_html(sentence: str, start: int, end: int) -> str:
    return html.escape(sentence[:start]) + f"<b>{html.escape(sentence[start:end])}</b>" + html.escape(sentence[end:])


def build_note(settings: dict, word: str, reading: str, definition: str, sentence: str,
               audio: bytes | None, picture: bytes | None, media_name: str) -> dict:
    """AnkiConnect addNote params. settings: {"note_type", "deck", "fields": {item: anki field}}."""
    fields = {item: name for item, name in settings["fields"].items() if item in ITEMS and name}
    values = {"word": word, "reading": reading, "definition": definition, "sentence": sentence}
    note = {
        "deckName": settings["deck"],
        "modelName": settings["note_type"],
        "fields": {fields[item]: value for item, value in values.items() if item in fields},
        "options": {"allowDuplicate": False, "duplicateScope": "deck"},
        "tags": ["ankiminer"],
    }
    if audio and "sentence_audio" in fields:
        note["audio"] = [{"data": base64.b64encode(audio).decode(), "filename": media_name + ".mp3",
                          "fields": [fields["sentence_audio"]]}]
    if picture and "picture" in fields:
        note["picture"] = [{"data": base64.b64encode(picture).decode(), "filename": media_name + ".webp",
                            "fields": [fields["picture"]]}]
    return note


def media_name(word: str) -> str:
    safe = re.sub(r"[^\w-]", "", word) or "card"
    return f"ankiminer_{safe}_{int(time.time() * 1000)}"  # unique, so Anki never overwrites older media
