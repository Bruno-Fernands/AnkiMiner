"""AnkiMiner sync server: accounts and sync for the desktop app."""


def main() -> None:
    """Run the API (the container entry point runs migrations first)."""
    import uvicorn

    uvicorn.run("ankiminer_server.app:app", host="0.0.0.0", port=8000, proxy_headers=True)
