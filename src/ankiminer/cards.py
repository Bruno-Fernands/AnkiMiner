"""Anki cards from the player: sentence audio and a screenshot cut with ffmpeg, sent with AnkiConnect's addNote."""

import asyncio
import base64
import html
import re
import subprocess
import time

import edge_tts

# what the app can fill in; config "card.field_items" says which one goes in each field of the note type
TEXT_ITEMS = ("word", "reading", "definition", "frequency", "sentence", "sentence_pinyin", "ai_explanation")
ITEMS = (*TEXT_ITEMS, "sentence_audio", "word_audio", "picture")
DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"
AUDIO_PADDING = (0.1, 0.25)  # seconds before / after the subtitle: timings often cut the first and last syllable


_NUMBERED = re.compile(r"^\s*[①-⑳]\s*")  # some dictionaries number their senses; the list numbers them already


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


def word_audio(text: str, voice: str = DEFAULT_VOICE) -> bytes:
    """Microsoft Edge's online text-to-speech (no key needed), mp3."""
    async def speak():
        # short timeouts: offline, the card should not wait a minute for audio it can do without
        tts = edge_tts.Communicate(text, voice, connect_timeout=5, receive_timeout=10, max_retries=1)
        chunks = [c["data"] async for c in tts.stream() if c["type"] == "audio"]
        return b"".join(chunks)

    data = asyncio.run(speak())  # runs on a worker thread, which has no event loop of its own
    if not data:
        raise CardError("the voice service returned no audio")
    return data


def screenshot(video: str, at: float, width: int = 640, jpeg: bool = False) -> bytes:
    encode = ["-c:v", "mjpeg", "-q:v", "4", "-f", "image2"] if jpeg else ["-c:v", "libwebp", "-quality", "80", "-f", "webp"]
    return _ffmpeg(["-ss", f"{at:.3f}", "-i", video, "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", *encode, "-"])


def definition_html(groups: list[dict]) -> str:
    """Definitions of every dictionary, like the popup: dictionary name, then reading and a numbered list per
    entry. Inline styles only, and colours by opacity, so it reads well on any note type and in night mode."""
    out = []
    for i, group in enumerate(groups):
        out.append(f'<div style="font-size:0.7em;opacity:0.6;letter-spacing:0.05em;margin-top:{0 if i == 0 else 0.8}em">'
                   f"{html.escape(group['dictionary'].upper())}</div>")
        for e in group["entries"][:4]:
            head = f"<b>{html.escape(e['reading'])}</b>" if e["reading"] else ""
            if e.get("alt"):
                head += f' <span style="opacity:0.6">{html.escape(e["alt"])}</span>'
            if head:
                out.append(f'<div style="margin-top:0.2em">{head}</div>')
            items = [html.escape(_NUMBERED.sub("", d)) for d in e["definitions"][:8]]
            out.append(f'<ol style="margin:0.1em 0 0.3em;padding-left:1.6em">{"".join(f"<li>{d}</li>" for d in items)}</ol>'
                       if len(items) > 1 else f"<div>{items[0] if items else ''}</div>")
    return f'<div style="text-align:left">{"".join(out)}</div>' if out else ""


def sentence_html(sentence: str, start: int, end: int) -> str:
    return html.escape(sentence[:start]) + f"<b>{html.escape(sentence[start:end])}</b>" + html.escape(sentence[end:])


def text_html(text: str) -> str:
    return html.escape(text).replace("\n", "<br>")


def build_note(settings: dict, values: dict[str, str], media: dict[str, bytes | None], media_name: str) -> dict:
    """AnkiConnect addNote params. settings: {"note_type", "deck", "field_items": {Anki field: item}};
    values: text of each TEXT_ITEMS item; media: {"sentence_audio" | "word_audio" | "picture": bytes}."""
    items = settings["field_items"]
    note = {
        "deckName": settings["deck"],
        "modelName": settings["note_type"],
        "fields": {field: values.get(item, "") for field, item in items.items() if item in TEXT_ITEMS},
        "options": {"allowDuplicate": False, "duplicateScope": "deck"},
        "tags": ["ankiminer"],
    }
    for kind, item, suffix in (("audio", "sentence_audio", ".mp3"), ("audio", "word_audio", "_word.mp3"),
                               ("picture", "picture", ".webp")):
        targets = [field for field, i in items.items() if i == item]
        if media.get(item) and targets:
            note.setdefault(kind, []).append(
                {"data": base64.b64encode(media[item]).decode(), "filename": media_name + suffix, "fields": targets})
    return note


def media_name(word: str) -> str:
    safe = re.sub(r"[^\w-]", "", word) or "card"
    return f"ankiminer_{safe}_{int(time.time() * 1000)}"  # unique, so Anki never overwrites older media
