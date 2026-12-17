"""Account and sync with the AnkiMiner server (server/ in this repo).

The local SQLite stays the source of truth and the app works offline. Every local edit leaves a
row in sync_pending (what changed and when); a sync pulls the server's changes, then pushes the
pending items with their current value, or as deleted when they no longer exist. The newest edit
wins, on the server and here."""
import json
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

# settings that follow the account; the AnkiConnect address and the account itself stay per computer
SYNCED_SETTINGS = ("theme", "show_pinyin", "tone_colors", "subtitle_script", "known_interval_days", "anki_note_fields", "card")
KEYRING_SERVICE = "ankiminer"
EPOCH = "1970-01-01T00:00:00+00:00"  # edit time of items queued by a first sync: a copy on the server wins
BATCH = 1000  # the server's limit per push and pull


class CloudError(Exception):
    """Its message is shown to the user as is."""


class LoggedOut(CloudError):
    """The login is gone (expired, revoked or never made): the user must log in again."""


def check_server(url: str) -> str:
    """The server address, normalised. Plain http only to this computer: a password must not cross a network in clear."""
    url = url.strip().rstrip("/")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and parts.netloc:
        return url
    if parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1"):
        return url
    raise CloudError("O endereço do servidor precisa começar com https://")


class Client:
    """HTTP calls to the server. The refresh token is kept in the system keyring; the access token only in memory."""

    def __init__(self, server: str, username: str, timeout: float = 15):
        self.server, self.username, self.timeout = check_server(server), username.strip().lower(), timeout
        self._access: str | None = None
        self._lock = threading.Lock()  # two refreshes at once would look like a stolen token to the server

    # --- tokens ---------------------------------------------------------------
    @property
    def _keyring_user(self) -> str:
        return f"{self.username}@{self.server}"

    def _keyring(self, action, *args):
        try:
            return action(KEYRING_SERVICE, self._keyring_user, *args)
        except PasswordDeleteError:
            return None
        except KeyringError as e:
            raise CloudError(f"Não consegui usar o chaveiro do sistema (gnome-keyring ou KWallet): {e}") from e

    def _store(self, tokens: dict) -> None:
        self._access = tokens["access_token"]
        self._keyring(keyring.set_password, tokens["refresh_token"])

    def _forget(self) -> None:
        self._access = None
        self._keyring(keyring.delete_password)

    # --- HTTP -----------------------------------------------------------------
    def _http(self, method: str, path: str, body=None, token: str | None = None) -> tuple[int, object]:
        request = urllib.request.Request(self.server + path, method=method,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "AnkiMiner"})
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:
                raw = reply.read()
                return reply.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            return e.code, None
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise CloudError(f"Não consegui falar com o servidor ({reason}).") from e

    @staticmethod
    def _check(status: int, messages: dict[int, str]) -> None:
        if status >= 400:
            raise CloudError(messages.get(status) or (f"O servidor está fora do ar (erro {status})." if status >= 500
                                                      else f"O servidor recusou o pedido (erro {status})."))

    def login(self, password: str) -> None:
        status, data = self._http("POST", "/auth/login", {"username": self.username, "password": password})
        self._check(status, {401: "Usuário ou senha errados.", 422: "Usuário ou senha errados.",
                             429: "Muitas tentativas erradas. Espere 15 minutos e tente de novo."})
        self._store(data)

    def register(self, invite: str, password: str) -> None:
        status, data = self._http("POST", "/auth/register",
                                  {"invite": invite.strip(), "username": self.username, "password": password})
        self._check(status, {400: "Convite inválido, vencido ou já usado.", 409: "Esse nome de usuário já existe.",
                             422: "Usuário: 3 a 32 letras minúsculas, números ou _. Senha: pelo menos 8 caracteres."})
        self._store(data)

    def logout(self) -> None:
        """Ends this computer's login on the server (best effort) and forgets the token here."""
        token = self._keyring(keyring.get_password)
        if token:
            try:
                self._http("POST", "/auth/logout", {"refresh_token": token})
            except CloudError:
                pass  # offline: the token expires on its own
        self._forget()

    def _refresh(self) -> None:
        token = self._keyring(keyring.get_password)
        if not token:
            raise LoggedOut("Entre na sua conta de novo.")
        status, data = self._http("POST", "/auth/refresh", {"refresh_token": token})
        if status == 401:
            self._forget()
            raise LoggedOut("Seu login expirou. Entre na conta de novo.")
        self._check(status, {})
        self._store(data)

    def _call(self, method: str, path: str, body=None):
        with self._lock:
            for attempt in (1, 2):
                if self._access is None:
                    self._refresh()
                status, data = self._http(method, path, body, self._access)
                if status == 401 and attempt == 1:  # access token expired (15 min): refresh once
                    self._access = None
                    continue
                self._check(status, {422: "O servidor recusou os dados enviados (versões diferentes do app?)."})
                return data

    def push(self, changes: list[dict]) -> dict:
        return self._call("POST", "/sync/push", {"changes": changes})

    def pull(self, since: int) -> dict:
        return self._call("GET", f"/sync/pull?since={since}")


# --- local side -----------------------------------------------------------------
def _utc(text: str) -> str:
    """App times are local and naive ("2026-12-14T21:03:00"); the server wants them with a zone."""
    return datetime.fromisoformat(text).astimezone(UTC).isoformat()


def _local(text: str) -> str:
    return datetime.fromisoformat(text).astimezone().replace(tzinfo=None).isoformat(timespec="seconds")


def _state(con: sqlite3.Connection, name: str, value: str | None = None) -> str | None:
    if value is not None:
        con.execute("INSERT OR REPLACE INTO sync_state (name, value) VALUES (?, ?)", (name, value))
        return value
    row = con.execute("SELECT value FROM sync_state WHERE name = ?", (name,)).fetchone()
    return row[0] if row else None


def start_over(con: sqlite3.Connection) -> None:
    """After a login (or a server restored from backup): pull everything again and offer every local
    item. Queued with an old time, so whatever the server already has wins; real unsent edits keep theirs."""
    items = [("word_status", w) for (w,) in con.execute("SELECT word FROM word_overrides")]
    items += [("watch_session", u) for (u,) in con.execute("SELECT uid FROM watch_sessions")]
    items += [("card", u) for (u,) in con.execute("SELECT uid FROM cards")]
    items += [("media", k) for (k,) in con.execute("SELECT key FROM media")]
    items += [("setting", k) for k in SYNCED_SETTINGS]
    with con:
        con.executemany("INSERT OR IGNORE INTO sync_pending (collection, key, updated_at) VALUES (?, ?, ?)",
                        [(c, k, EPOCH) for c, k in items])
        _state(con, "cursor", "0")


def _current(con: sqlite3.Connection, cfg: dict, collection: str, key: str) -> dict | None:
    """The item's value as the server stores it, or None when it was deleted."""
    if collection == "word_status":
        row = con.execute("SELECT status FROM word_overrides WHERE word = ?", (key,)).fetchone()
        return row and {"status": row[0]}
    if collection == "watch_session":
        row = con.execute("SELECT started_at, seconds FROM watch_sessions WHERE uid = ?", (key,)).fetchone()
        return row and {"started_at": _utc(row[0]), "seconds": min(row[1], 24 * 3600)}
    if collection == "card":
        row = con.execute("SELECT created_at, word, anki_note_id FROM cards WHERE uid = ?", (key,)).fetchone()
        return row and {"created_at": _utc(row[0]), "word": row[1][:64], "anki_note_id": row[2]}
    if collection == "media":
        row = con.execute("SELECT kind, title, position, duration, last_opened FROM media WHERE key = ?",
                          (key,)).fetchone()
        return row and {"kind": row[0], "title": row[1][:500], "position": max(0.0, row[2]),
                        "duration": max(0.0, row[3]), "last_opened": _utc(row[4])}
    return {"value": cfg[key]}  # setting


def push(con: sqlite3.Connection, client: Client, cfg: dict) -> int:
    sent = 0
    while rows := con.execute("SELECT collection, key, updated_at FROM sync_pending LIMIT ?", (BATCH,)).fetchall():
        changes = []
        for collection, key, updated_at in rows:
            if len(key) > 512 or (collection == "setting" and key not in SYNCED_SETTINGS):
                continue  # the server would refuse the whole batch; dropped below
            data = _current(con, cfg, collection, key)
            changes.append({"collection": collection, "key": key, "updated_at": updated_at,
                            "deleted": data is None, "data": data})
        if changes:
            client.push(changes)
            sent += len(changes)
        with con:  # an item edited again during the push keeps its newer row
            con.executemany("DELETE FROM sync_pending WHERE collection = ? AND key = ? AND updated_at = ?", rows)
    return sent


def apply(con: sqlite3.Connection, cfg: dict, changes: list[dict]) -> set[str]:
    """Writes pulled changes locally (without queueing them back). Returns the collections touched;
    pulled settings are written into cfg."""
    touched = set()
    with con:
        for change in changes:
            collection, key, data, deleted = change["collection"], change["key"], change["data"], change["deleted"]
            row = con.execute("SELECT updated_at FROM sync_pending WHERE collection = ? AND key = ?",
                              (collection, key)).fetchone()
            if row and datetime.fromisoformat(row[0]) > datetime.fromisoformat(change["updated_at"]):
                continue  # our unsent edit is newer: it goes up in the push
            # (on a tie the server keeps the copy it has, so this side must take it too)
            con.execute("DELETE FROM sync_pending WHERE collection = ? AND key = ?", (collection, key))
            if collection == "word_status":
                if deleted:
                    con.execute("DELETE FROM word_overrides WHERE word = ?", (key,))
                else:
                    con.execute("INSERT OR REPLACE INTO word_overrides (word, status) VALUES (?, ?)", (key, data["status"]))
            elif collection == "watch_session":
                if deleted:
                    con.execute("DELETE FROM watch_sessions WHERE uid = ?", (key,))
                else:
                    con.execute("INSERT OR IGNORE INTO watch_sessions (uid, started_at, seconds) VALUES (?, ?, ?)",
                                (key, _local(data["started_at"]), data["seconds"]))
            elif collection == "card":
                if deleted:
                    con.execute("DELETE FROM cards WHERE uid = ?", (key,))
                else:
                    con.execute("INSERT OR IGNORE INTO cards (uid, created_at, word, anki_note_id) VALUES (?, ?, ?, ?)",
                                (key, _local(data["created_at"]), data["word"], data["anki_note_id"]))
            elif collection == "media":
                if deleted:
                    con.execute("DELETE FROM media WHERE key = ?", (key,))
                else:
                    con.execute("""INSERT INTO media (key, kind, title, position, duration, last_opened)
                                   VALUES (?, ?, ?, ?, ?, ?)
                                   ON CONFLICT (key) DO UPDATE SET kind = excluded.kind, title = excluded.title,
                                       position = excluded.position, duration = excluded.duration,
                                       last_opened = excluded.last_opened""",
                                (key, data["kind"], data["title"], data["position"], data["duration"],
                                 _local(data["last_opened"])))
            elif collection == "setting" and key in SYNCED_SETTINGS and not deleted:
                cfg[key] = data["value"]
            else:
                continue  # something a newer app version syncs
            touched.add(collection)
    return touched


def sync(con: sqlite3.Connection, client: Client, cfg: dict) -> set[str]:
    """Pull, then push. Returns the collections changed here; pulled settings land in cfg."""
    touched = set()
    since = int(_state(con, "cursor") or 0)
    while True:
        page = client.pull(since)
        if since > page["server_seq"]:  # the server went back in time (restored backup): resend everything
            start_over(con)
            since = 0
            continue
        touched |= apply(con, cfg, page["changes"])
        since = page["next"]
        with con:
            _state(con, "cursor", str(since))
        if not page["more"]:
            break
    push(con, client, cfg)
    return touched


def pending_count(con: sqlite3.Connection) -> int:
    return con.execute("SELECT COUNT(*) FROM sync_pending").fetchone()[0]
