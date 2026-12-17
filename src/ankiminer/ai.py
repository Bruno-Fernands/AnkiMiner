"""Explains a word in the context of its sentence with a free online LLM (OpenAI-compatible chat APIs).

Each provider's API key lives in the system keyring. Models are tried in order: when one fails (limit
reached, overloaded, no key) the next answers."""
import json
import re
import urllib.error
import urllib.request

import keyring
from keyring.errors import KeyringError

KEYRING_SERVICE = "ankiminer-ai"
PROVIDERS = {  # id: (name shown in settings, OpenAI-compatible base URL, where to get a key)
    "groq": ("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    "zai": ("Z.ai", "https://api.z.ai/api/paas/v4", "https://z.ai/manage-apikey/apikey-list"),
}
# best first; on Groq's free tier each model has its own daily limit (100 requests in Dec 2026)
MODELS = (
    ("groq", "openai/gpt-oss-120b", {"reasoning_effort": "low"}),
    ("groq", "qwen/qwen3.8-27b", {"reasoning_effort": "none"}),
    ("zai", "glm-4.5-flash", {"thinking": {"type": "disabled"}}),  # free but slow: the last resort
)
# what the model is asked; the user can change it in Settings > AI (config "ai_prompt", empty = this one)
DEFAULT_PROMPT = """You help a learner of Mandarin Chinese understand words in subtitles.

Sentence: {sentence}
Word: {word}

Briefly explain what the word means in this sentence and how it is used here. Answer in {language}, in plain text without markdown, in at most 3 short sentences."""
TIMEOUTS = {"groq": 20, "zai": 60}  # seconds; Z.ai's free model sometimes takes 40
_THINK = re.compile(r"<think>.*?</think>", re.S)


class AIError(Exception):
    """Its message is shown to the user as is."""


def get_key(provider: str) -> str:
    try:
        return keyring.get_password(KEYRING_SERVICE, provider) or ""
    except KeyringError:
        return ""


def set_key(provider: str, key: str) -> None:
    try:
        if key:
            keyring.set_password(KEYRING_SERVICE, provider, key)
        elif keyring.get_password(KEYRING_SERVICE, provider):
            keyring.delete_password(KEYRING_SERVICE, provider)
    except KeyringError as e:
        raise AIError(f"Couldn't use the system keyring (gnome-keyring or KWallet): {e}") from e


def messages(word: str, sentence: str, language: str, prompt: str = DEFAULT_PROMPT) -> list[dict]:
    """The prompt with its {word}, {sentence} and {language} filled in (replace, not format: a stray brace is fine)."""
    text = (prompt or DEFAULT_PROMPT).replace("{word}", word).replace("{sentence}", sentence).replace("{language}", language)
    return [{"role": "user", "content": text}]


def _post(url: str, key: str, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(url, json.dumps(body).encode(), {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "AnkiMiner"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as e:
        reason = {401: "invalid API key", 403: "invalid API key", 429: "limit reached or busy"}.get(e.code, f"HTTP {e.code}")
        raise AIError(reason) from e
    except TimeoutError as e:
        raise AIError("took too long") from e
    except urllib.error.URLError as e:
        raise AIError("took too long" if isinstance(e.reason, TimeoutError) else "no connection") from e


def explain(word: str, sentence: str, language: str = "English", prompt: str = DEFAULT_PROMPT,
            key_of=get_key, post=_post) -> tuple[str, str]:
    """(explanation, model that answered). Raises AIError when no model could answer."""
    failures = []
    for provider, model, extra in MODELS:
        key = key_of(provider)
        if not key:
            continue
        body = {"model": model, "messages": messages(word, sentence, language, prompt), "max_tokens": 600, **extra}
        try:
            reply = post(PROVIDERS[provider][1] + "/chat/completions", key, body, TIMEOUTS[provider])
            text = _THINK.sub("", reply["choices"][0]["message"].get("content") or "").replace("**", "").strip()
        except (AIError, KeyError, IndexError, TypeError, ValueError) as e:
            failures.append(f"{model.split('/')[-1]}: {e or type(e).__name__}")
            continue
        if text:
            return text, model
        failures.append(f"{model.split('/')[-1]}: empty answer")
    if not failures:
        raise AIError("Add an API key in Settings > AI.")
    raise AIError("No model could answer (" + "; ".join(failures) + ")")
