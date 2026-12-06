"""Talk with Haru (0.131.0): Talk's other way. Søren, 2026-12-06: "Vi skal måske se om vi kan få den lille 4B model
til at virke? På amd" - tools/haru-test.sh measured Haru-4B on the card (F16: 31 ms a step of 133) - and of the
choices then: F16 first ("Prøv F16 først"), the chat keeps both sides of the conversation ("Begge sider"), and Haru
speaks in its own voice ("Modellens egen").

Haru-4B listens and speaks at the same time: every 133 ms it hears a frame of the microphone and answers with a frame
of its own - silence, words, a "mm-hm" - so it can be talked over and may talk over you. It runs in the dialogue
container (speech.cpp's server, services/dialogue), which the GPU queue gives the whole card for the conversation
("dialogue:<model id>"; the chat's model leaves the card meanwhile). The page sends its microphone here over a
WebSocket as 24 kHz 16-bit PCM; this relays it to the server's /v1/dialogue, and Haru's frames and text back. Haru
is a base model that chats - no tools, no instructions - so the chat's model takes no part; afterwards the chat keeps
the conversation as one message with both sides: Haru's own text, and the user's words heard piece by piece by Talk's
ear (Moonshine on the CPU) while the conversation goes on.

Page -> Hub: {"type": "start", "chat_id", "model", "card": {name, gender, persona, relationship, situation}}, then its
microphone as binary messages once it has "started", and {"type": "hang_up"}.
Hub -> page: {"type": "waiting", "position", "loading", "busy"} while the card is not free yet, {"type": "started",
...}, Haru's frames as binary messages, {"type": "text", "text"} (what Haru begins to say in the frame after it),
{"type": "heard", "text", "at"} (a piece of the user's words), {"type": "ended", "why", "seconds"}, {"type": "saved",
"message_id", "lines"}, {"type": "error", "message"}."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import io
import json
import logging
import math
import re
import time
import wave
from collections import deque
from typing import Awaitable, Callable

import numpy as np
from fastapi import APIRouter, WebSocket

from ..chats import store as chats
from ..gate import websocket_user
from ..gpu.dialogue import CALL_SECONDS, is_dialogue
from ..gpu.scheduler import SchedulerError
from .talk import _folder, ear_of

try:  # websockets >= 13, as app/gpu/comfy.py
    from websockets.asyncio.client import connect as ws_connect
except ImportError:  # pragma: no cover
    ws_connect = None

router = APIRouter()
log = logging.getLogger("hub.haru")

RATE = 24000                     # Haru's audio, both ways: 16-bit mono PCM
FRAME = 3200                     # 133 ms: a frame heard, a frame said
FRAME_S = FRAME / RATE
PIECE_MAX = RATE * 2 * 2         # bytes: the page sends 40 ms at a time; more than 2 s at once is not a microphone
NO_HARU = "Talk with Haru needs Haru-4B: download it (Settings -> Models -> Sound, music and speech)."
# The card the haru test spoke with (tools/haru-test.sh), Søren's name as the other's: a card needs its language
# (English here), and without one the model "speaks as it will, often in a language of its own choosing".
CARD = {"name": "Haru", "gender": "female",
        "persona": "Haru is a friendly, curious woman who likes to chat about everyday things.",
        "relationship": "Old friends.", "situation": "A relaxed phone call."}
CARD_CHARS = {"name": 40, "persona": 400, "relationship": 200, "situation": 200, "other_name": 40}
LINE_GAP = 8                     # Haru's frames without a word (1.07 s) end one of its lines
HEAR_WAIT = 30                   # s after the end for the words of the user's last piece
START_WAIT = 60                  # s for the server's "started" (it runs the card's prompt first)
END_WAIT = 10                    # s for its "end" after hang_up
NOTHING = object()


def haru_models(catalog) -> list[dict]:
    return [e for e in catalog.entries("audio") if is_dialogue(e)]


def haru_status(hub) -> dict:
    """For GET /hub/api/talk: the Haru models, which of them are downloaded, Haru's card, and what is missing."""
    models = haru_models(hub.catalog)
    have = [m for m in models if hub.catalog.installed(m)]
    return {"ready": bool(have), "missing": "" if have else NO_HARU, "card": CARD,
            "models": [{"id": m["id"], "name": m["name"], "installed": hub.catalog.installed(m)} for m in models]}


def owner_name(hub) -> str:
    """What the user is called (as the agent's prompt has it)."""
    return hub.settings.get("agent", "user_name") or (hub.env.admin_user or "").title()


def clean_card(card, other_name: str) -> dict:
    """The card the page sent, within bounds; what it leaves out is CARD's. The other's name: the user's."""
    out = dict(CARD)
    if other_name:
        out["other_name"] = other_name[:CARD_CHARS["other_name"]]
    if isinstance(card, dict):
        for key, limit in CARD_CHARS.items():
            value = card.get(key)
            if isinstance(value, str) and value.strip():
                out[key] = " ".join(value.split())[:limit]
        if card.get("gender") in ("female", "male"):
            out["gender"] = card["gender"]
    return out


def clean_page(sound, agent) -> dict | None:
    """What the page said at the hang-up of Haru's sound (0.131.1: chat 369 heard none) - frames received and played,
    how loud, its output's state - and its browser, within bounds, for the chat's export."""
    if not isinstance(sound, dict):
        return None
    out: dict = {}
    for key in ("framesIn", "played", "dropped", "late", "rate"):
        v = sound.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 10 ** 7:
            out[key] = int(v)
    for key in ("peakDb", "lastDb"):
        v = sound.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and -200 <= v <= 20:
            out[key] = round(float(v), 1)
    v = sound.get("outputLatency")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 10:
        out["outputLatency"] = round(float(v), 3)
    if isinstance(sound.get("state"), str):
        out["state"] = sound["state"][:20]
    if isinstance(sound.get("states"), list):
        out["states"] = [str(x)[:20] for x in sound["states"][:8]]
    if isinstance(agent, str) and agent:
        out["agent"] = agent[:200]
    return out or None


def wav_of(pcm: bytes, rate: int = RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


class Ear:
    """The user's side, for the transcript: the microphone as it is relayed, cut into pieces where the user speaks -
    an energy gate over a noise floor, as the page's own Talk hears turns (frontend/src/lib/talk.ts) - each piece
    heard (`hear`: a WAV -> its words) while the conversation goes on. Times are seconds of the conversation."""
    STEP = 480                   # 20 ms at 24 kHz
    START = 4                    # loud steps in a row start a piece (80 ms)
    PREROLL = 20                 # steps kept from before it (0.4 s)
    END = 40                     # 0.8 s of quiet ends it
    MIN_VOICED = 15              # under 0.3 s of voice: a cough or a click
    MAX = 30 * 50                # a piece is at most 30 s

    def __init__(self, hear: Callable[[bytes], Awaitable[str]] | None,
                 on_line: Callable[[dict], Awaitable[None]] | None = None):
        self.hear = hear
        self.on_line = on_line
        self.lines: list[dict] = []
        self._pending = bytearray()
        self._steps = 0
        self._floor = -60.0
        self._loud = self._quiet = self._voiced = 0
        self._ring: deque[bytes] = deque(maxlen=self.PREROLL)
        self._piece: list[bytes] | None = None
        self._at = 0.0
        self._tasks: set[asyncio.Task] = set()

    def feed(self, data: bytes) -> None:
        if self.hear is None:
            return
        self._pending += data
        n = len(self._pending) // (2 * self.STEP)
        for i in range(n):
            self._step(bytes(self._pending[i * 2 * self.STEP:(i + 1) * 2 * self.STEP]))
        del self._pending[:n * 2 * self.STEP]

    def _step(self, chunk: bytes) -> None:
        x = np.frombuffer(chunk, dtype="<i2").astype(np.float32) / 32768.0
        db = 10 * math.log10(float(np.mean(x * x)) + 1e-10)
        t = self._steps * self.STEP / RATE
        self._steps += 1
        if self._piece is None:
            # the room's noise floor follows quiet steps down fast and up slowly
            self._floor = db if db < self._floor else min(self._floor + 0.05, -20.0)
        loud = db > max(self._floor + 12, -52.0)
        if self._piece is None:
            self._ring.append(chunk)
            self._loud = self._loud + 1 if loud else 0
            if self._loud >= self.START:
                self._piece = list(self._ring)
                self._at = max(0.0, t - (self._loud - 1) * self.STEP / RATE)     # where the voice began
                self._voiced, self._quiet = self._loud, 0
                self._ring.clear()
            return
        self._piece.append(chunk)
        if loud:
            self._voiced += 1
            self._quiet = 0
        else:
            self._quiet += 1
        if self._quiet >= self.END or len(self._piece) >= self.MAX:
            self._end()

    def _end(self) -> None:
        piece, voiced, at = self._piece or [], self._voiced, self._at
        self._piece = None
        self._loud = self._quiet = self._voiced = 0
        if voiced < self.MIN_VOICED or self.hear is None:
            return
        task = asyncio.get_running_loop().create_task(self._hear(b"".join(piece), at))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _hear(self, pcm: bytes, at: float) -> None:
        try:
            text = " ".join((await self.hear(wav_of(pcm))).split())
        except Exception as exc:              # noqa: BLE001 - the speech service down, a refusal: that piece only
            log.warning("Talk with Haru: a piece of the user's words was not heard: %s", exc)
            return
        if not re.search(r"\w", text):
            return
        line = {"who": "user", "text": text, "at": round(at, 2)}
        self.lines.append(line)
        if self.on_line is not None:
            await self.on_line(line)

    async def finish(self, wait: float = HEAR_WAIT) -> list[dict]:
        """The conversation ended: the piece under way is heard too, and its words waited for (at most `wait`)."""
        if self._piece is not None:
            self._end()
        if self._tasks:
            await asyncio.wait(set(self._tasks), timeout=wait)
        return sorted(self.lines, key=lambda line: line["at"])


class HaruLines:
    """Haru's side: its text as it streams, one line per stretch of speech. A text comes before the frame it begins
    in; frame k answers what was heard up to k frames into the conversation (the first, the card's prompt)."""

    def __init__(self) -> None:
        self.frames = 0
        self.lines: list[dict] = []
        self._last = -LINE_GAP - 1

    def text(self, piece: str) -> None:
        if not piece:
            return
        k = self.frames
        if not self.lines or k - self._last > LINE_GAP:
            self.lines.append({"who": "haru", "text": "", "at": round(k * FRAME_S, 2)})
        self.lines[-1]["text"] += piece
        self._last = k

    def frame(self) -> None:
        self.frames += 1


def transcript(*sides: list[dict]) -> list[dict]:
    """Both sides in the order they were said; what one says before the other answers is one line."""
    out: list[dict] = []
    for line in sorted((ln for side in sides for ln in side), key=lambda ln: (ln["at"], ln["who"] != "user")):
        text = " ".join(line["text"].split())
        if not re.search(r"\w", text):
            continue
        if out and out[-1]["who"] == line["who"]:
            out[-1]["text"] += " " + text
        else:
            out.append({"who": line["who"], "text": text, "at": line["at"]})
    return out


class HaruCall:
    """One conversation, from the page's start to the message the chat keeps."""

    def __init__(self, hub, ws: WebSocket, user: dict):
        self.hub = hub
        self.ws = ws
        self.user = user
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.page_gone = False
        self.ear = Ear(None)
        self.voice = HaruLines()
        self.started = False
        self.seconds = 0.0
        self.why = ""                         # how it ended
        self.page: dict | None = None         # what the page did with Haru's sound (its hang-up says)
        self.sent = 0                         # Haru's frames sent on to the page

    # ------------------------------------------------------------ the page
    async def send(self, msg: dict | bytes) -> None:
        if self.page_gone:
            return
        try:
            if isinstance(msg, (bytes, bytearray)):
                await self.ws.send_bytes(bytes(msg))
            else:
                await self.ws.send_json(msg)
        except Exception:                     # noqa: BLE001 - the page went away: the conversation is kept anyway
            self.page_gone = True

    async def _read_page(self) -> None:
        try:
            while True:
                m = await self.ws.receive()
                if m.get("type") == "websocket.disconnect":
                    break
                if m.get("bytes") is not None:
                    await self.inbox.put(m["bytes"])
                elif m.get("text") is not None:
                    try:
                        d = json.loads(m["text"])
                    except ValueError:
                        continue
                    if isinstance(d, dict):
                        await self.inbox.put(d)
        except Exception:                     # noqa: BLE001 - a closed socket
            pass
        finally:
            self.page_gone = True
            await self.inbox.put(None)

    async def _either(self, task: asyncio.Future, timeout: float):
        """The page's next message (None: it went away), or NOTHING when `task` ends first or `timeout` passes."""
        get = asyncio.ensure_future(self.inbox.get())
        try:
            await asyncio.wait({task, get}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            if not get.done():
                get.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await get
        return get.result() if get.done() and not get.cancelled() else NOTHING

    # ------------------------------------------------------------ the conversation
    async def run(self, start: dict) -> None:
        reader = asyncio.create_task(self._read_page())
        try:
            await self._run(start)
        except Exception as exc:              # noqa: BLE001 - the page says so; the log has the trace
            log.exception("Talk with Haru failed")
            await self.send({"type": "error", "message": f"Talk with Haru stopped: {exc}"[:400]})
        finally:
            reader.cancel()
            with contextlib.suppress(Exception):
                await self.ws.close()

    async def _run(self, start: dict) -> None:
        try:
            chat_id = int(start.get("chat_id") or 0)
        except (TypeError, ValueError):
            chat_id = 0
        chat = chats.get_chat(chat_id) if chat_id else None
        if chat is None:
            return await self.send({"type": "error", "message": "There is no such chat."})
        models = [m for m in haru_models(self.hub.catalog) if self.hub.catalog.installed(m)]
        entry = next((m for m in models if m["id"] == start.get("model")), models[0] if models else None)
        if entry is None:
            return await self.send({"type": "error", "message": NO_HARU})
        if ws_connect is None:
            return await self.send({"type": "error", "message": "The Hub's websockets library is missing."})
        card = clean_card(start.get("card"), owner_name(self.hub))
        self.ear = Ear(self._hear_fn(), lambda line: self.send({"type": "heard", **line}))
        need = f"dialogue:{entry['id']}"
        if self.hub.scheduler.current == need:
            self.hub.scheduler.suspect()      # loaded before: still there? (a restart of its container stops it)
        ticket = await self._wait_for_card(need, entry, card, chat_id)
        if ticket is None:
            return
        try:
            await self._talk(entry, card)
        finally:
            await ticket.release()
        if self.started:
            await self._save(chat_id, entry, card)

    def _hear_fn(self) -> Callable[[bytes], Awaitable[str]] | None:
        """Talk's ear (Settings -> Assistant -> Sound), when one is downloaded: the user's side of the transcript."""
        pipe = self.hub.extras.get("audio")
        ear = ear_of(pipe) if pipe is not None else None
        if ear is None:
            return None
        spec = {"key": ear["id"], "dir": _folder(pipe, ear, "ear")}

        async def hear(wav: bytes) -> str:
            got = await pipe.speech.hear({"model": spec, "audio": base64.b64encode(wav).decode()})
            return str(got.get("text") or "")
        return hear

    async def _wait_for_card(self, need: str, entry: dict, card: dict, chat_id: int):
        """The card, through the GPU queue (Haru loaded onto it if it is not there): the ticket, or None when the
        user hung up or went away meanwhile, or Haru could not be loaded (the page is told)."""
        sched = self.hub.scheduler
        job: dict = {}
        acquire = asyncio.create_task(sched.acquire(
            "talk", "dialogue", need, "interactive", label=f"Talk with {card['name']} ({entry['name']})",
            meta={"chat_id": chat_id, "model": entry["id"]}, on_job=lambda j: job.setdefault("job", j)))
        said = None
        while not acquire.done():
            m = await self._either(acquire, 1.0)
            if m is None or isinstance(m, dict) and m.get("type") == "hang_up":
                acquire.cancel()
                with contextlib.suppress(asyncio.CancelledError, SchedulerError):
                    ticket = await acquire
                    await ticket.release()    # admitted just as it was given up
                self.why = "hung up" if m is not None else "gone"
                await self.send({"type": "ended", "why": self.why, "seconds": 0})
                return None
            if acquire.done():
                break
            now = self._queue_state(job.get("job"), need)
            if now != said:
                said = now
                await self.send(now)
        try:
            return acquire.result()
        except SchedulerError as exc:
            await self.send({"type": "error", "message": f"Haru could not be loaded onto the card: {exc}"[:500]})
            return None

    def _queue_state(self, job, need: str) -> dict:
        sched = self.hub.scheduler
        busy = [j["label"] for j in sched.snapshot()["running"] if job is None or j["id"] != job.id]
        return {"type": "waiting", "position": sched.position(job) if job is not None else -1,
                "loading": sched.switching == need, "busy": busy[:2]}

    async def _talk(self, entry: dict, card: dict) -> None:
        url = self.hub.backend.dialogue.ws_url
        try:
            srv = await ws_connect(url, max_size=2 ** 22, open_timeout=15, ping_interval=None, compression=None)
        except Exception as exc:              # noqa: BLE001 - refused, a 409 (another conversation), unreachable
            self.hub.scheduler.suspect()
            return await self.send({"type": "error", "message": f"Haru's server did not take the conversation "
                                                                f"({exc.__class__.__name__}: {exc})"[:500]})
        up = down = None
        try:
            await srv.send(json.dumps({"type": "start", "sample_rate": RATE, "language": "en",
                                       "max_seconds": CALL_SECONDS, "speak_first": True, **card}))
            first = await asyncio.wait_for(srv.recv(), START_WAIT)
            ev = json.loads(first) if isinstance(first, str) else {}
            if ev.get("type") != "started":
                why = (ev.get("error") or {}).get("message") or f"it answered {str(first)[:200]!r}"
                return await self.send({"type": "error", "message": f"Haru did not start: {why}"[:500]})
            self.started = True
            t0 = time.monotonic()
            await self.send({"type": "started", "sample_rate": ev.get("sample_rate", RATE),
                             "frame_samples": ev.get("frame_samples", FRAME), "max_seconds": CALL_SECONDS,
                             "model": entry["name"], "name": card["name"], "heard": self.ear.hear is not None})
            up = asyncio.create_task(self._up(srv))
            down = asyncio.create_task(self._down(srv))
            done, _ = await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
            if down not in done and up.result() == "hung up":
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.shield(down), END_WAIT)
            self.seconds = time.monotonic() - t0
            self.why = self.why or "ended"
            await self.send({"type": "ended", "why": self.why, "seconds": round(self.seconds, 1)})
        except Exception as exc:              # noqa: BLE001 - the server went away; what was said is kept
            log.warning("Talk with Haru: the conversation broke off: %s", exc)
            self.why = self.why or f"broke off: {exc.__class__.__name__}"
            await self.send({"type": "error", "message": f"The conversation broke off ({exc.__class__.__name__})"})
        finally:
            for task in (up, down):
                if task is not None and not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await task
            with contextlib.suppress(Exception):
                await srv.close()

    async def _up(self, srv) -> str:
        """The page's microphone to Haru (and the ear), until it hangs up ("hung up") or goes away ("gone")."""
        while True:
            m = await self.inbox.get()
            if m is None:
                self.why = self.why or "the page went away"
                return "gone"
            if isinstance(m, dict):
                if m.get("type") == "hang_up":
                    self.page = clean_page(m.get("sound"), m.get("agent"))
                    self.why = self.why or "hung up"
                    try:
                        await srv.send(json.dumps({"type": "hang_up"}))
                    except Exception:         # noqa: BLE001 - it ended on its own meanwhile
                        return "closed"
                    return "hung up"
                continue
            data = bytes(m[:PIECE_MAX])
            if len(data) % 2:
                data = data[:-1]
            if not data:
                continue
            try:
                await srv.send(data)
            except Exception:                 # noqa: BLE001 - the server ended (an error it sent says why)
                return "closed"
            self.ear.feed(data)

    async def _down(self, srv) -> None:
        """Haru's frames and text to the page, until the server ends the conversation."""
        try:
            async for msg in srv:
                if isinstance(msg, (bytes, bytearray)):
                    self.voice.frame()
                    await self.send(bytes(msg))
                    self.sent += not self.page_gone
                    continue
                try:
                    ev = json.loads(msg)
                except ValueError:
                    continue
                kind = ev.get("type")
                if kind == "text":
                    text = str(ev.get("text") or "")
                    self.voice.text(text)
                    await self.send({"type": "text", "text": text})
                elif kind == "end":
                    self.why = self.why or "hung up"
                    return
                elif kind == "error":
                    err = ev.get("error") or {}
                    if err.get("param") == "max_seconds":
                        self.why = f"the {CALL_SECONDS // 60} minutes a conversation may last"
                    else:
                        self.why = f"error: {err.get('message') or err}"[:300]
                        await self.send({"type": "error", "message": f"Haru stopped: {err.get('message') or err}"[:500]})
                    return
        except Exception as exc:              # noqa: BLE001 - the connection closed
            log.info("Talk with Haru: the server's connection ended: %s", exc)

    async def _save(self, chat_id: int, entry: dict, card: dict) -> None:
        """Both sides into the chat, as one message (app/agent/context.py gives it to the chat's model as a
        transcript, not as words of its own)."""
        lines = transcript(await self.ear.finish(), self.voice.lines)
        chat = chats.get_chat(chat_id)
        if not lines or chat is None:
            return await self.send({"type": "saved", "message_id": None, "lines": 0})
        block = {"type": "dialogue", "with": card["name"], "model": entry["name"], "model_id": entry["id"],
                 "seconds": round(self.seconds, 1), "ended": self.why, "heard": self.ear.hear is not None,
                 "lines": lines, "frames": self.voice.frames, "sent": self.sent}
        if self.page:
            block["page"] = self.page
        msg = chats.add_message(chat_id, "user", [block])
        if (chat.get("title") or "New chat") == "New chat":
            chats.update_chat(chat_id, title=f"Talk with {card['name']}")
        await self.send({"type": "saved", "message_id": msg["id"], "lines": len(lines)})


@router.websocket("/hub/api/talk/haru")
async def haru(ws: WebSocket):
    """A conversation with Haru (see the module's docstring)."""
    hub = ws.app.state.hub
    user, why = websocket_user(ws.scope, hub)
    if user is None and why.startswith("cross-origin"):
        await ws.close(code=4403)             # another site's page: refused before it is answered
        return
    await ws.accept()
    if user is None:                          # the page says why
        await ws.send_json({"type": "error", "message": "Sign in to the Hub first." if why == "not signed in"
                            else why})
        await ws.close(code=4401 if why == "not signed in" else 4403)
        return
    try:
        start = json.loads(await asyncio.wait_for(ws.receive_text(), 30))
    except Exception:                         # noqa: BLE001 - no start message: nothing to do
        await ws.close(code=4400)
        return
    if not isinstance(start, dict) or start.get("type") != "start":
        await ws.send_json({"type": "error", "message": "A conversation begins with {\"type\": \"start\", ...}."})
        await ws.close(code=4400)
        return
    await HaruCall(hub, ws, user).run(start)
