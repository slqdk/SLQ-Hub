"""Movies -> Characters (0.111.0): the library of characters, each made from an anchor picture into the recipe's
pictures and a LoRA (characters.py). Everyone signed in: a person sees their own characters and those shared with
everyone, and changes only their own; the admin sees and changes all, and decides when a person's training runs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..state import get_hub
from .characters import MAX_UPLOAD, OWN_MAX

MAX_VOICE = 25 * 1024 * 1024              # a voice clip (audio/clips.py takes its first 30 s)
from .common import ACTOR, MovieError, as_actor

router = APIRouter(prefix="/hub/api/characters", dependencies=[Depends(as_actor)])


def _c(request: Request):
    """The library and who asks (as_actor: a person's jobs carry their user id - the card's time is theirs, and the
    queue shows them their own jobs)."""
    user = ACTOR.get()
    if user is None:
        raise HTTPException(401, "not signed in")
    return get_hub(request).extras["characters"], user


def _fail(exc: MovieError):
    raise HTTPException(exc.status, str(exc))


@router.get("")
async def overview(request: Request):
    lib, user = _c(request)
    return {**lib.list(user), "options": lib.options(user)}


class NewIn(BaseModel):
    name: str
    look: str = ""


@router.post("")
async def create(body: NewIn, request: Request):
    lib, user = _c(request)
    try:
        return lib.create(user, body.name, body.look)
    except MovieError as exc:
        _fail(exc)


@router.get("/{cid}")
async def detail(cid: str, request: Request):
    lib, user = _c(request)
    try:
        return lib.detail(cid, user)
    except MovieError as exc:
        _fail(exc)


class CharacterPatch(BaseModel):
    name: str | None = None
    look: str | None = None
    shared: bool | None = None
    model: str | None = None              # the picture model ("": Settings')
    voice_words: str | None = None        # 0.127.0: its voice in words (VoxCPM2 makes it once into the clip)
    voice_language: str | None = None     # 0.127.1: the language its voice is made in ("da", "en")


@router.patch("/{cid}")
async def change(cid: str, body: CharacterPatch, request: Request):
    lib, user = _c(request)
    try:
        return await lib.update(cid, user, body.model_dump())
    except MovieError as exc:
        _fail(exc)


@router.delete("/{cid}")
async def delete(cid: str, request: Request):
    lib, user = _c(request)
    try:
        await lib.delete(cid, user)
    except MovieError as exc:
        _fail(exc)
    return {"ok": True}


@router.post("/{cid}/cast")
async def cast(cid: str, request: Request):
    """Pictures of it from the words, to choose the anchor among."""
    lib, user = _c(request)
    try:
        lib.cast(cid, user)
        return lib.detail(cid, user)
    except MovieError as exc:
        _fail(exc)


class FileIn(BaseModel):
    file: str


@router.post("/{cid}/anchor")
async def anchor(cid: str, body: FileIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.pick_anchor(cid, user, body.file)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/picture")
async def picture(cid: str, request: Request, file: UploadFile = File(...), photo: bool = Form(False)):
    """A picture of one's own as the anchor; photo: it shows a real person (the character starts private)."""
    lib, user = _c(request)
    data = await file.read(MAX_UPLOAD + 1)
    try:
        return await lib.use_picture(cid, user, data, photo)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/own")
async def own(cid: str, request: Request, files: list[UploadFile] = File(...), photo: bool = Form(False)):
    """0.129.0: pictures of one's own - up to four, half good ones too - to make the anchor from, or one to use as it
    is; photo: they show a real person (the character goes private)."""
    lib, user = _c(request)
    if len(files) > OWN_MAX:
        raise HTTPException(400, f"{OWN_MAX} pictures of your own at most.")
    data = [await f.read(MAX_UPLOAD + 1) for f in files]
    try:
        return await lib.add_own(cid, user, data, photo)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/own/remove")
async def own_remove(cid: str, body: FileIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.remove_own(cid, user, body.file)
    except MovieError as exc:
        _fail(exc)


class SlotsIn(BaseModel):
    slots: list[str] | None = None        # these pictures again; none: each not made from the anchor as it is now


@router.post("/{cid}/pictures")
async def pictures(cid: str, body: SlotsIn, request: Request):
    lib, user = _c(request)
    try:
        lib.make_pictures(cid, user, body.slots)
        return lib.detail(cid, user)
    except MovieError as exc:
        _fail(exc)


class KeepIn(BaseModel):
    slot: str
    keep: bool


@router.post("/{cid}/keep")
async def keep(cid: str, body: KeepIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.keep(cid, user, body.slot, body.keep)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/check")
async def check(cid: str, request: Request):
    lib, user = _c(request)
    try:
        lib.check(cid, user)
        return lib.detail(cid, user)
    except MovieError as exc:
        _fail(exc)


class TrainIn(BaseModel):
    base: str | None = None               # a FLUX.2 klein base; none: the one its picture model needs
    steps: int | None = None


@router.post("/{cid}/train")
async def train(cid: str, body: TrainIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.train(cid, user, body.base, body.steps)
    except MovieError as exc:
        _fail(exc)


class DecideIn(BaseModel):
    when: str                             # "now", "tonight" or "decline" - the admin's
    note: str = ""


@router.post("/{cid}/decide")
async def decide(cid: str, body: DecideIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.decide(cid, user, body.when, body.note)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/training/stop")
async def stop_training(cid: str, request: Request):
    lib, user = _c(request)
    try:
        return await lib.stop_training(cid, user)
    except MovieError as exc:
        _fail(exc)


class UseIn(BaseModel):
    step: int | None = None               # none: the last checkpoint


@router.post("/{cid}/use")
async def use(cid: str, body: UseIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.use(cid, user, body.step)
    except MovieError as exc:
        _fail(exc)


class JobIn(BaseModel):
    key: str                              # "cast", "pictures", "check" or "voice"


@router.post("/{cid}/voice/make")
async def make_voice(cid: str, request: Request):
    """0.127.0: its voice from its words (VoxCPM2) - about ten seconds, kept as its voice."""
    lib, user = _c(request)
    try:
        lib.make_voice(cid, user)
        return lib.detail(cid, user)
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/voice")
async def voice_clip(cid: str, request: Request, file: UploadFile = File(...)):
    """0.127.0: a real voice for it - a recording, a voice memo, a video; its first 30 s."""
    lib, user = _c(request)
    data = await file.read(MAX_VOICE + 1)
    if len(data) > MAX_VOICE:
        raise HTTPException(413, "The clip is over 25 MB - 10-20 seconds of speech is enough.")
    try:
        return await lib.set_voice_clip(cid, user, data, file.filename or "")
    except MovieError as exc:
        _fail(exc)


@router.post("/{cid}/jobs/cancel")
async def cancel(cid: str, body: JobIn, request: Request):
    lib, user = _c(request)
    try:
        return await lib.cancel(cid, user, body.key)
    except MovieError as exc:
        _fail(exc)


@router.get("/{cid}/file")
async def file(cid: str, path: str, request: Request):
    lib, user = _c(request)
    try:
        lib.get(cid, user)
        return FileResponse(lib.file(cid, path), headers={"Cache-Control": "private, max-age=31536000, immutable",
                                                          "X-Content-Type-Options": "nosniff"})
    except MovieError as exc:
        _fail(exc)


@router.get("/{cid}/sample")
async def sample(cid: str, path: str, request: Request):
    """A training's sample picture (the training's own route is the admin's)."""
    lib, user = _c(request)
    try:
        return FileResponse(lib.sample(cid, user, path), headers={"Cache-Control": "private, max-age=3600",
                                                                  "X-Content-Type-Options": "nosniff"})
    except MovieError as exc:
        _fail(exc)
