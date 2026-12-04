"""What the parts of Movies share: the error the routes turn into an answer, and small helpers for text, numbers and
stamps (studio.py makes the pictures and clips, sound.py the sound and the cut, cut.py says what goes where)."""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import math
import secrets
import time

from fastapi import Request

log = logging.getLogger(__name__)

PRIORITY = "normal"                        # chats go first, then movies, then background work
NARRATOR = "Narrator"

# 0.111.0: who asked - the signed-in user of the request (routes.py and character_routes.py set it). A person sees
# only their own series, and of the LoRAs only those the Hub lets people use in Movies (Studio.allowed_loras).
ACTOR: contextvars.ContextVar[dict | None] = contextvars.ContextVar("movies_actor", default=None)


def is_member(user: dict | None) -> bool:
    from .. import auth
    return auth.is_member(user)


async def as_actor(request: Request):
    """A dependency of Movies' and Characters' routes: the signed-in user is ACTOR while the request is answered,
    and a person's jobs - the GPU jobs it asks for, and those of the jobs it starts (they copy the context) - carry
    their user id (gpu/scheduler.JOB_META)."""
    from ..gpu.scheduler import JOB_META
    user = getattr(request.state, "user", None)
    actor = ACTOR.set(user)
    meta = JOB_META.set({"user_id": user["id"]} if user and is_member(user) else None)
    try:
        yield user
    finally:
        for var, token in ((JOB_META, meta), (ACTOR, actor)):
            try:
                var.reset(token)
            except ValueError:               # ended in another context than it began: nothing of it stays here
                var.set(None)


async def pipeline_pictures(call) -> list[tuple[dict, bytes]]:
    """The picture pipeline's pictures, with their bytes - and what it stored as uploads goes again: Movies keeps its
    own copies (a series' folder, a character's), and deleting those frees them."""
    from ..chats import store as chats
    from ..projects import blobs
    made: set[str] = set()
    listening = chats.upload_listener.set(lambda sha, new: made.add(sha) if new else None)
    try:
        items = await call()
        return [(it, blobs.read(it["sha"])) for it in items]
    finally:
        chats.upload_listener.reset(listening)
        for sha in made:
            try:
                chats.forget_upload(sha)
            except Exception:  # noqa: BLE001 - the rest still goes
                log.exception("could not delete %s", sha[:12])


class MovieError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> int:
    return int(time.time())


def _id(prefix: str) -> str:
    return prefix + secrets.token_hex(3)


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _para(value, limit: int) -> str:
    """Text that keeps its line breaks (a premise, the rules)."""
    lines = [" ".join(x.split()) for x in str(value or "").replace("\r", "").split("\n")]
    return "\n".join(lines).strip()[:limit]


def _stamp(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _number(value, default: float) -> float:
    """A finite number, or the default (NaN and infinity from a hand-made request too)."""
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return v if math.isfinite(v) else default


def _whole(value, lo: int, hi: int, default: int) -> int:
    return int(max(lo, min(hi, _number(value, default))))


def _given(value, what: str) -> float:
    """A number the owner gave: refused when it is none (NaN and infinity from a hand-made request too)."""
    v = _number(value, math.nan)
    if math.isnan(v):
        raise MovieError(f"{what} must be a number.")
    return v


def _by_id(items: list[dict], iid: str) -> dict | None:
    return next((x for x in items if x.get("id") == iid), None)


def _and(items: list) -> str:
    """2 / 2 and 5 / 2, 5 and 7."""
    words = [str(x) for x in items]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"
