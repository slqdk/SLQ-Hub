"""Talk (0.130.0): a live conversation in a chat, in English. The page listens (it hears when you pause, or while
you hold a button), sends each spoken turn here to be heard - Moonshine Streaming, speech recognition on the CPU in
the speech service - and posts the words as the chat's next message, marked spoken. The chat's model answers as in
any turn (its tools too), and the page has its sentences said one by one as they stream in - Kyutai's Pocket TTS,
also on the CPU - so the card keeps the chat model all the while. The owner's: people's chats are on their devices.

Søren, 2026-12-05: "Haru 4B er det rigtigt at jeg kan snakke med en model lige som den her nærmst live?" - then, of
the ways to do it, "Vi kører med den klogeste løsning så": the chat's own model with an ear and a voice, not a
speech-to-speech model."""
from __future__ import annotations

import base64
import re
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from ..state import get_hub
from .pipeline import AudioError, AudioPipeline, role_files
from .speech import SpeechError

router = APIRouter()

HEAR_MAX = 2_500_000        # a spoken turn: 60 s of 16 kHz 16-bit mono is 1.92 MB (the page sends that)
SAY_CHARS = 600             # a /say: a sentence or two (the page sends one sentence at a time)
VOICE = re.compile(r"^[a-z0-9_]{1,40}$")
NO_EAR = "Talk needs an English ear: download Moonshine Streaming Small (Settings -> Models -> Sound, music and speech)."
NO_VOICE = "Talk needs a voice: download Pocket TTS (Settings -> Models -> Sound, music and speech)."


def _pipe(request: Request) -> AudioPipeline:
    pipe = get_hub(request).extras.get("audio")
    if pipe is None:
        raise HTTPException(503, "sound is not set up on this Hub")
    return pipe


def _folder(pipe: AudioPipeline, entry: dict, role: str) -> str:
    """A model's folder as the speech service sees it."""
    f = role_files(entry, role)
    if not f:
        raise HTTPException(500, f"{entry['id']} has no {role} file in the catalog")
    return f"{pipe.hub.env.speech_models}/{Path(f[0]['dest']).parent.as_posix()}"


def voices_of(entry: dict) -> list[str]:
    """A talk voice model's voices, in the catalog's order."""
    return [f["talkvoice"] for f in role_files(entry, "talkvoice") if f.get("talkvoice")]


def ear_of(pipe: AudioPipeline) -> dict | None:
    """The ear: Settings -> Assistant -> Sound, else the first downloaded (Small comes first)."""
    try:
        return pipe.chosen("hear")
    except AudioError:
        return None


def voice_of(pipe: AudioPipeline) -> dict | None:
    try:
        return pipe.chosen("talk")
    except AudioError:
        return None


# Markdown and such, as it should not be said: the page's sentences come from the model's streamed answer.
_LINK = re.compile(r"\[([^\]]+)\]\((?:[^)\s]+)\)")
_URL = re.compile(r"https?://\S+")
_MARKS = re.compile(r"[*_`#>|~]+")
_BULLET = re.compile(r"^\s*(?:[-+•]|\d+[.)])\s+", re.M)
_SPACE = re.compile(r"\s+")


def speakable(text: str) -> str:
    """A piece of an answer as it is said: links as their words, a web address as "a link", without Markdown's marks
    and list bullets; one line."""
    text = _LINK.sub(r"\1", text or "")
    text = _URL.sub("a link", text)
    text = _BULLET.sub("", text)
    text = _MARKS.sub("", text)
    return _SPACE.sub(" ", text).strip()


@router.get("/hub/api/talk")
async def status(request: Request):
    """Whether Talk can run here: its ear and voice, the voices, and what to download when they are missing."""
    pipe = _pipe(request)
    ear, voice = ear_of(pipe), voice_of(pipe)
    missing = [why for why, have in ((NO_EAR, ear), (NO_VOICE, voice)) if not have]
    return {"ready": not missing, "missing": missing,
            "ear": {"id": ear["id"], "name": ear.get("name") or ear["id"]} if ear else None,
            "voice": {"id": voice["id"], "name": voice.get("name") or voice["id"], "voices": voices_of(voice)}
            if voice else None}


@router.post("/hub/api/talk/hear")
async def hear(request: Request, file: UploadFile = File(...)):
    """One spoken turn (a WAV, 16 kHz 16-bit mono from the page) -> its words."""
    pipe = _pipe(request)
    ear = ear_of(pipe)
    if ear is None:
        raise HTTPException(409, NO_EAR)
    data = await file.read(HEAR_MAX + 1)
    if len(data) > HEAR_MAX:
        raise HTTPException(413, "a spoken turn is at most a minute")
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise HTTPException(400, "the turn must be a WAV (the page sends 16 kHz 16-bit mono)")
    body = {"model": {"key": ear["id"], "dir": _folder(pipe, ear, "ear")}, "audio": base64.b64encode(data).decode()}
    try:
        got = await pipe.speech.hear(body)
    except SpeechError as exc:
        raise HTTPException(502, str(exc))
    return {"text": str(got.get("text") or "").strip(), "seconds": got.get("seconds"), "compute": got.get("compute"),
            "ear": ear["id"]}


class SayIn(BaseModel):
    text: str
    voice: str = ""


@router.post("/hub/api/talk/say")
async def say(body: SayIn, request: Request):
    """A sentence of an answer -> its sound (MP3), with X-Seconds and X-Compute."""
    pipe = _pipe(request)
    voice = voice_of(pipe)
    if voice is None:
        raise HTTPException(409, NO_VOICE)
    text = speakable(body.text)
    if not text:
        raise HTTPException(400, "there is nothing to say in that")
    if len(text) > SAY_CHARS:
        raise HTTPException(400, f"at most {SAY_CHARS} characters at a time (a sentence or two)")
    names = voices_of(voice)
    name = body.voice or (names[0] if names else "")
    if not VOICE.match(name) or name not in names:
        raise HTTPException(400, f"{body.voice!r} is not one of {voice.get('name') or voice['id']}'s voices: "
                                 f"{', '.join(names)}")
    req = {"model": {"key": voice["id"], "dir": _folder(pipe, voice, "model")}, "text": text, "voice": name,
           "format": "mp3"}
    try:
        data, mime, info = await pipe.speech.say(req)
    except SpeechError as exc:
        raise HTTPException(502, str(exc))
    return Response(content=data, media_type=mime, headers={
        "X-Seconds": f"{info['seconds']:.2f}", "X-Compute": f"{info['compute']:.3f}", "Cache-Control": "no-store"})
