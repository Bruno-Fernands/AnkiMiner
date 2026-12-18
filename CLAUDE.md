# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

AnkiMiner is a desktop app (PySide6/QML + libmpv) for mining Chinese vocabulary from videos into Anki, plus an optional account/sync server in `server/`. The two are separate uv projects with their own `pyproject.toml` and `uv.lock`.

## Commands

Desktop app (repo root; needs system libmpv, ffmpeg, a CJK font, and Anki with AnkiConnect for most features):

```
uv sync
uv run ankiminer                      # start the app
uv run python tests/test_core.py      # all desktop tests; prints "ok"
```

`tests/test_core.py` is a plain assert script, not pytest: there is no way to run a single test, so add new checks to it in the same style. Tests cover the pure modules (`anki`, `chinese`, `config`, `db`, `dictionary`, `cloud`, ...), not the Qt/QML layer.

Server (`cd server`):

```
docker compose up -d db               # Postgres on 127.0.0.1:5433 (what the tests expect)
uv run pytest -q                      # all server tests
uv run pytest -q tests/test_sync.py::test_name
docker compose up api                 # API on 127.0.0.1:8100
uv run alembic revision --autogenerate -m "..."   # new migration
uv run ankiminer-admin invite         # admin CLI (invites, password resets)
```

Tests create and drop their own `ankiminer_test` database; `TEST_ADMIN_URL` overrides the Postgres URL (CI sets it). CI (`.github/workflows/server.yml`) runs the server tests and, on a `server-v*` tag, publishes `ghcr.io/bruno-fernands/ankiminer-server`. Deployment (TrueNAS + Cloudflare Tunnel) is documented in `server/deploy/README.md`.

## Desktop architecture

- `__init__.py:main` sets up Qt (OpenGL, `QSG_RENDER_LOOP=basic` because the threaded render loop deadlocks with mpv callbacks), registers the `MpvPlayer` QML type from `player.py`, exposes one `Backend` instance as the `backend` context property, and loads `qml/Main.qml`.
- `backend.py` (`Backend`) is the only bridge between QML and Python: every screen reads `Property`s and calls `Slot`s on it. Blocking work (AnkiConnect, yt-dlp, dictionary imports, sync) runs through `_in_background(work, callback)`, which runs `work` on a thread and delivers the result (or the exception) to `callback` on the UI thread via the `_workerDone` signal. Keep the other modules free of Qt so they stay testable.
- Domain modules: `anki.py` (AnkiConnect calls, word extraction from note fields, known/learning classification by interval), `chinese.py` (jieba segmentation, pinyin, tones), `dictionary.py` (CC-CEDICT and Yomitan zips into SQLite), `cards.py` (card export: ffmpeg audio/screenshot, edge-tts word audio), `video_stats.py`, `stats.py` (statistics page queries), `ai.py` (AI explanations), `youtube.py` (yt-dlp), `cloud.py` (sync client).
- Storage: `db.py` is the local SQLite at `$XDG_DATA_HOME/ankiminer/ankiminer.db`, schema created/migrated in `db.connect()`. `config.py` is JSON at `$XDG_CONFIG_HOME/ankiminer/config.json`; `DEFAULTS` defines every key and `load()` drops unknown keys and migrates old shapes.
- Word status: `anki_words` is a snapshot rebuilt from Anki on each sync; `word_overrides` (set by hand in the player) wins over it.
- Sync is offline-first: local SQLite is the source of truth, every local edit leaves a row in `sync_pending`, and a sync pulls then pushes, newest edit wins. Only the settings in `cloud.SYNCED_SETTINGS` follow the account. The login token lives in the system keyring, never in the config file.
- UI: `qml/` (registered via `qmldir`); `Theme.qml` is a singleton reading `backend.theme`, and every colour/font must come from it. Themes are JSON files in `src/ankiminer/themes/` (or the user's `~/.config/ankiminer/themes/`), validated against `themes.COLOR_KEYS`.

## Server architecture

FastAPI + SQLAlchemy + Alembic on PostgreSQL (`server/src/ankiminer_server/`): `app.py` routes, `auth.py` (invite-only accounts by username, argon2, access + refresh JWTs, rate limiter), `sync.py` (push/pull of records, `MAX_CHANGES` per request, mirrored by `cloud.BATCH` on the client), `admin.py` (CLI), `settings.py` (env: `DATABASE_URL`, `SECRET_KEY`). The container runs migrations before starting uvicorn.

## Conventions

- Everything is in English: UI strings, user-facing error messages, code, comments and documentation.
- Known limits are marked with `# shortcut: <limit>, <when to revisit>` comments.
