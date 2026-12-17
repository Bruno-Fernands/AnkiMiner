import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ankiminer" / "config.json"
DEFAULTS = {
    "anki_url": "http://127.0.0.1:8765",
    "anki_note_fields": [],  # [{"note_type": "HSK", "field": "Simplified"}]: where the words live in Anki
    "known_interval_days": 21,
    "subtitle_script": "original",  # original | simplified | traditional
    "show_pinyin": False,  # pinyin line above the subtitle
    "tone_colors": False,  # subtitle characters coloured by tone; word status moves to a bar under the word
    "ai_language": "English",  # language of the AI explanations (ai.py); the API keys live in the system keyring
    "ai_prompt": "",  # what the AI is asked; empty = ai.DEFAULT_PROMPT
    "theme": "grafite",  # a file name from themes/ or the user's theme folder
    # field_items: {Anki field: cards.ITEMS item}; voice: edge-tts voice of the word audio
    "card": {"note_type": "", "deck": "", "field_items": {}, "voice": "zh-CN-XiaoxiaoNeural"},
    # sync server account; the login token lives in the system keyring, not here
    "account": {"server": "", "username": "", "active": False},
}


def load(path: Path = CONFIG_PATH) -> dict:
    try:
        saved = json.loads(path.read_text())
        card = saved.get("card") or {}
        if "fields" in card:  # older versions mapped item -> field
            card["field_items"] = {f: item for item, f in card.pop("fields").items() if f}
        card.setdefault("voice", DEFAULTS["card"]["voice"])
        return {key: saved.get(key, default) for key, default in DEFAULTS.items()}  # drops keys no longer used
    except FileNotFoundError:
        return dict(DEFAULTS)


def save(cfg: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
