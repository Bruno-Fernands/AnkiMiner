"""Colour themes: one JSON file each. Built-in ones live here; more can be dropped in the user's theme folder."""

import json
import os
from pathlib import Path

BUILTIN_DIR = Path(__file__).parent
USER_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ankiminer" / "themes"
DEFAULT = "grafite"
COLOR_KEYS = ("bg", "side", "surface", "surface2", "line", "ink", "muted", "faint",
              "accent", "accentInk", "unknown", "learning", "known")


def _read(path: Path) -> dict | None:
    """A theme with every colour, or None; a user theme may leave out radius and fonts."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        colors = data["colors"]
        if not all(isinstance(colors.get(k), str) for k in COLOR_KEYS):
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    fonts = {"ui": "Inter Variable", "han": "Noto Sans CJK SC", "heading": "Inter Variable", "headingWeight": 600}
    fonts.update(data.get("fonts") or {})
    return {
        "id": path.stem,
        "name": str(data.get("name") or path.stem),
        "order": data.get("order", 100),
        "dark": bool(data.get("dark", True)),
        "radius": int(data.get("radius", 10)),
        "fonts": fonts,
        **{k: colors[k] for k in COLOR_KEYS},
    }


def load_all(user_dir: Path = USER_DIR) -> dict[str, dict]:
    """id -> theme; a user file with a built-in's name replaces it."""
    themes = {}
    for folder in (BUILTIN_DIR, user_dir):
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            if theme := _read(path):
                themes[theme["id"]] = theme
    return dict(sorted(themes.items(), key=lambda kv: (kv[1]["order"], kv[1]["name"])))
