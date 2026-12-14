import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ankiminer" / "config.json"
DEFAULTS = {"anki_url": "http://127.0.0.1:8765"}


def load(path: Path = CONFIG_PATH) -> dict:
    try:
        return DEFAULTS | json.loads(path.read_text())
    except FileNotFoundError:
        return dict(DEFAULTS)


def save(cfg: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
