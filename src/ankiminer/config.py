import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ankiminer" / "config.json"
DEFAULTS = {
    "anki_url": "http://127.0.0.1:8765",
    "anki_sources": [],  # [{"deck": "Chinese", "field": "Expression"}], words are read from that field of that deck
    "known_interval_days": 21,
}


def load(path: Path = CONFIG_PATH) -> dict:
    try:
        saved = json.loads(path.read_text())
        return {key: saved.get(key, default) for key, default in DEFAULTS.items()}  # drops keys no longer used
    except FileNotFoundError:
        return dict(DEFAULTS)


def save(cfg: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
