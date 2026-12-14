import json

VERSION_REQUEST = json.dumps({"action": "version", "version": 6}).encode()


def parse_version(body: bytes) -> int | None:
    """AnkiConnect answers {"result": 6, "error": null}; anything else means not connected."""
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("result"), int):
        return None
    return data["result"]
