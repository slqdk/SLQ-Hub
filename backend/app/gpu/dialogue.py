"""Client for the dialogue container's supervisor (services/dialogue/dialogued.py, 0.131.0): speech.cpp's server with
Haru-4B, started when the GPU queue gives the card to a conversation ("dialogue:<model id>") and stopped when the card
goes to something else. The conversation itself goes to the server's WebSocket (ws_url), from app/audio/haru.py."""
from __future__ import annotations

from pathlib import PurePosixPath

import httpx

LOAD_TIMEOUT = 960               # the supervisor's own limit is 900 s (a first read of 10.6 GB from a slow disk)
CALL_SECONDS = 1800              # a conversation's most: 30 minutes hold 0.85 GB of keys and values beside the model
FOLDER = "speechcpp"             # models/speechcpp: speech.cpp's own layout, the dialogue container's /models/speechcpp


class DialogueError(RuntimeError):
    pass


def is_dialogue(entry: dict | None) -> bool:
    return bool(entry) and "dialogue" in (entry.get("abilities") or [])


def model_file(entry: dict) -> str:
    """A dialogue model's file as the supervisor takes it: its path under models/speechcpp."""
    f = next((f for f in entry.get("files", []) if f.get("role") == "model"), None)
    parts = PurePosixPath(f["dest"]).parts if f else ()
    if len(parts) < 2 or parts[0] != FOLDER:
        raise DialogueError(f"{entry.get('id')} has no model file under models/{FOLDER} in the catalog")
    return PurePosixPath(*parts[1:]).as_posix()


class Dialogue:
    def __init__(self, url: str, ws_url: str, token: str, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url.rstrip("/")
        self.ws_url = ws_url
        self.token = token
        self._transport = transport

    async def _call(self, method: str, path: str, timeout: float = 30, **kw) -> dict:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5), transport=self._transport,
                                         headers={"X-Internal-Token": self.token} if self.token else {}) as c:
                r = await c.request(method, self.url + path, **kw)
        except httpx.HTTPError as exc:
            raise DialogueError(f"the dialogue service at {self.url} is not answering ({exc.__class__.__name__}) - "
                                "is its container running? (sudo bash update.sh compose ps)") from exc
        try:
            body = r.json()
        except ValueError:
            body = {"error": r.text[:300]}
        if r.status_code >= 400:
            raise DialogueError(str(body.get("error") or f"HTTP {r.status_code}"))
        return body

    async def status(self) -> dict:
        return await self._call("GET", "/status", timeout=10)

    async def load(self, model: str, max_seconds: int, device: str = "gpu") -> dict:
        """Start the server with `model` (a path under models/speechcpp) and wait until it listens."""
        return await self._call("POST", "/load", timeout=LOAD_TIMEOUT,
                                json={"model": model, "max_seconds": max_seconds, "device": device})

    async def unload(self) -> dict:
        return await self._call("POST", "/unload", timeout=60)
