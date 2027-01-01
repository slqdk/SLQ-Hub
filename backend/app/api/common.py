"""Shared by the three API formats: who is calling, which model they mean,
and a turn on the card."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Coroutine

from fastapi import Request, Response

from ..gpu.scheduler import Ticket
from ..state import Hub, get_hub
from ..wire import utf8

log = logging.getLogger("hub.api")


@dataclass
class Caller:
    owner: str            # the API key's name, or "web" for a signed-in browser
    priority: str
    via: str              # "key" | "session"
    user_id: int | None = None      # a person's own question (0.132.0): their job in the queue, and their usage


def caller(request: Request) -> Caller:
    c = getattr(request.state, "caller", None)
    return c or Caller(owner="anonymous", priority="normal", via="none")


def resolve_model(hub: Hub, name: str | None) -> dict | None:
    fallback = hub.settings.get("models", "fallback_alias") or ""
    mid = hub.catalog.resolve(name, fallback)
    entry = hub.catalog.get_llm(mid) if mid else None
    if entry and not hub.catalog.installed(entry):
        return None
    return entry


async def acquire_llm(hub: Hub, who: Caller, model_id: str, label: str) -> Ticket:
    max_wait = float(hub.settings.get("queue", "max_wait_s") or 1800)
    meta = {"model": model_id, **({"user_id": who.user_id} if who.user_id is not None else {})}
    ticket = await hub.scheduler.acquire(who.owner, "api", hub.model_need(model_id), who.priority,
                                         label=label, meta=meta, max_wait=max_wait)
    task = asyncio.current_task()
    if task is not None:
        ticket.job.meta["cancel"] = task.cancel        # the queue drawer's Stop button
    return ticket


async def _hung_up(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def answered(request: Request, work: Coroutine, stopped: Response) -> Any:
    """What `work` answers, as long as the caller is there to hear it (0.132.1). One who hangs up before - an app's
    timeout, a closed laptop - takes the work along: its place in the queue, or the answer half written, which would
    otherwise hold the card for nobody. (A streamed answer needs none of this: Starlette stops one nobody reads.)
    stopped: the answer when the owner presses Stop in the queue, in the API's own form."""
    await request.body()                               # all of it, so that what comes after is the hang-up
    task = asyncio.ensure_future(work)
    gone = asyncio.ensure_future(_hung_up(request))
    try:
        await asyncio.wait({task, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not task.done():
            log.info("%s: the caller hung up - its job is dropped", request.url.path)
            return Response(status_code=499)           # (nobody reads it)
        return stopped if task.cancelled() else task.result()
    finally:
        gone.cancel()
        if not task.done():
            task.cancel()
            await asyncio.wait({task})
            if not task.cancelled():
                task.exception()                       # (looked at, or asyncio logs it as never heard of)


STOPPED = "stopped by the owner of the Hub"


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ndjson(obj: dict) -> bytes:
    return utf8(json.dumps(obj, ensure_ascii=False) + "\n")


def sse(obj: dict, event: str | None = None) -> bytes:
    head = f"event: {event}\n" if event else ""
    return utf8(head + "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n")


class Clock:
    """Wall-clock marks for Ollama-style durations (nanoseconds)."""

    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.admitted = self.t0

    def admit(self) -> None:
        self.admitted = time.monotonic()

    def ns(self, a: float, b: float) -> int:
        return int((b - a) * 1e9)


def hub_of(request: Request) -> Hub:
    return get_hub(request)
