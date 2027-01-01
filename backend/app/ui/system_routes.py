"""Queue, live events, settings, models, API keys and system status."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from .. import auth, hf, housekeeping, tokens
from ..agent import gitserver
from ..catalog import GROUPS
from ..config import DEFAULTS
from ..gpu.dialogue import DialogueError
from ..gpu.scheduler import SchedulerError
from ..images import sources
from ..images import workflows as W
from ..state import get_hub

router = APIRouter()
SECRET_SETTINGS = {("cloud", "api_key"), ("tokens", "huggingface"), ("tokens", "civitai"),         # shown masked
                   ("instagram", "app_secret"), ("git", "token"), ("git", "admin_token")}


# ---------------------------------------------------------------- queue + events

def queue_for(snap: dict, user: dict | None) -> dict:
    """What a viewer may see of the queue. People see their own jobs, and that the card is busy - not with
    what or for whom. (People's jobs carry no chat title, so the owner sees only their name.)"""
    if not auth.is_member(user):
        return snap

    def one(j: dict) -> dict:
        meta = j.get("meta") or {}
        if meta.get("user_id") == user["id"]:
            return j
        return {**j, "owner": "", "label": "Another job", "meta": {k: v for k, v in meta.items() if k == "model"}}
    return {**snap, "last_error": None, "running": [one(j) for j in snap.get("running") or []],
            "pending": [one(j) for j in snap.get("pending") or []]}


@router.get("/hub/api/queue")
async def queue(request: Request):
    return queue_for(get_hub(request).scheduler.snapshot(), getattr(request.state, "user", None))


@router.post("/hub/api/queue/{job_id}/cancel")
async def cancel_job(job_id: int, request: Request):
    hub, user = get_hub(request), getattr(request.state, "user", None)
    job = hub.scheduler.job(job_id)
    if job is not None and auth.is_member(user) and job.meta.get("user_id") != user["id"]:
        raise HTTPException(403, "That is not your job.")
    if not hub.scheduler.cancel(job_id):
        raise HTTPException(404, "That job is not in the queue any more.")
    return {"ok": True}


@router.get("/hub/api/events")
async def events(request: Request):
    """Live queue snapshots for the header indicator and the queue drawer."""
    hub = get_hub(request)
    user = getattr(request.state, "user", None)

    async def gen():
        q = hub.scheduler.subscribe()
        try:
            yield f"event: queue\ndata: {json.dumps(queue_for(hub.scheduler.snapshot(), user))}\n\n".encode()
            while True:
                try:
                    snap = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: queue\ndata: {json.dumps(queue_for(snap, user))}\n\n".encode()
                except asyncio.TimeoutError:
                    yield b": keep-alive\n\n"
        finally:
            hub.scheduler.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- settings

MASK = "********"


def _masked(data: dict) -> dict:
    out = json.loads(json.dumps(data))
    for section, key in SECRET_SETTINGS:
        if out.get(section, {}).get(key):
            out[section][key] = MASK
    for srv in (out.get("mcp") or {}).get("servers") or []:      # MCP headers and env hold API keys
        for field in ("headers", "env"):
            if isinstance(srv.get(field), dict):
                srv[field] = {k: (MASK if v else v) for k, v in srv[field].items()}
    return out


def _unmask_mcp(values: dict, current: dict) -> dict:
    old = {s.get("name"): s for s in current.get("servers") or [] if isinstance(s, dict)}
    for srv in values.get("servers") or []:
        if not isinstance(srv, dict):
            continue
        prev = old.get(srv.get("name")) or {}
        for field in ("headers", "env"):
            if isinstance(srv.get(field), dict):
                srv[field] = {k: ((prev.get(field) or {}).get(k, "") if v == MASK else v)
                              for k, v in srv[field].items()}
    return values


def _for_people(hub) -> dict:
    """The few settings a person's chat needs (defaults for the composer)."""
    s = hub.settings
    return {"models": {"default": s.get("models", "default")},
            "agent": {"level_chats": s.get("agent", "level_chats"), "effort": s.get("agent", "effort")},
            "images": {"model": s.get("images", "model")}}


@router.get("/hub/api/settings")
async def get_settings(request: Request):
    hub = get_hub(request)
    if auth.is_member(getattr(request.state, "user", None)):
        mine = _for_people(hub)
        return {"settings": mine, "defaults": mine}
    return {"settings": _masked(hub.settings.all()), "defaults": _masked(DEFAULTS)}


class SettingsPatch(BaseModel):
    section: str
    values: dict


@router.put("/hub/api/settings")
async def put_settings(body: SettingsPatch, request: Request):
    hub = get_hub(request)
    values = dict(body.values)
    for section, key in SECRET_SETTINGS:
        if body.section == section and values.get(key) == MASK:
            values.pop(key)                      # unchanged secret
    if body.section == "mcp":
        values = _unmask_mcp(values, hub.settings.get("mcp"))
    if body.section == "costs":                  # numbers, not below zero
        for key in ("price_per_kwh", "other_watts"):
            if key in values:
                try:
                    values[key] = max(0.0, round(float(values[key]), 4))
                except (TypeError, ValueError):
                    raise HTTPException(400, f"{key} must be a number")
    try:
        hub.settings.update(body.section, values)
    except KeyError as exc:
        raise HTTPException(400, str(exc))
    if body.section == "costs" and "energy" in hub.extras:
        hub.extras["energy"].other_w = float(hub.settings.get("costs", "other_watts") or 0)
    if body.section == "queue":
        q = hub.settings.get("queue")
        hub.scheduler.affinity_window = float(q.get("affinity_window_s", 20))
        hub.scheduler.aging_s = float(q.get("aging_s", 120))
    if body.section == "mcp" and "mcp" in hub.extras:
        asyncio.get_running_loop().create_task(hub.extras["mcp"].reload())
    return {"settings": _masked(hub.settings.all())}


# ---------------------------------------------------------------- sign-ins for downloads (0.64.0)

async def _hf_whoami(hub) -> dict:
    """Whether Hugging Face takes the token, whose it is, and - for a fine-grained token, which may be made without -
    whether it may read gated repositories (FLUX.2 klein 9B's). Its own API (whoami-v2), with the token only. The
    errors follow "Hugging Face: " in the page."""
    token = tokens.hf()
    if not token:
        return {"ok": False, "error": "No token is set."}
    try:
        async with httpx.AsyncClient(timeout=20, transport=hub.transports.web) as c:
            r = await c.get(f"{hf.HF}/api/whoami-v2", headers={"Authorization": f"Bearer {token}",
                                                               "User-Agent": "slq-hub/1"})
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"it could not be reached ({exc.__class__.__name__}) - try again."}
    if r.status_code == 401:
        return {"ok": False, "error": "it does not take this token - wrong, expired or deleted? Make a new read "
                                      "token on huggingface.co (Settings, Access Tokens)."}
    if r.status_code == 429:                 # huggingface_hub: "intentionally strict for security reasons"
        return {"ok": False, "error": "it lets this be asked only now and then - check again in a few minutes. A "
                                      "download tries the token anyway."}
    if r.status_code >= 400:
        return {"ok": False, "error": f"it answered {r.status_code} - try again later."}
    try:
        data = r.json()
    except ValueError:
        data = {}

    def part(d, key: str) -> dict:
        v = d.get(key) if isinstance(d, dict) else None
        return v if isinstance(v, dict) else {}
    access = part(part(data, "auth"), "accessToken")
    role = str(access.get("role") or "")
    gated = part(access, "fineGrained").get("canReadGatedRepos") if role == "fineGrained" else None
    return {"ok": True, "name": str(data.get("name") or "") if isinstance(data, dict) else "", "role": role,
            **({"gated": bool(gated)} if gated is not None else {})}


@router.get("/hub/api/tokens")
async def download_tokens(request: Request, check: bool = False):
    """Where each sign-in for downloads comes from - "settings" (Settings -> Models), "env" (.env on the VM) or "" -
    never the token itself. check=true asks Hugging Face whether it takes its token."""
    hub = get_hub(request)
    out: dict = {name: {"from": tokens.where(name)} for name in tokens.ENV}
    if check and out["huggingface"]["from"]:
        out["huggingface"]["check"] = await _hf_whoami(hub)
    return out


@router.get("/hub/api/git")
async def git_status(request: Request, check: bool = False):
    """The assistant's git server (0.81.0, 0.82.0): which one, whether it is set up - never the token itself;
    check=true asks it whose the token is and which repositories it reaches."""
    hub = get_hub(request)
    s = hub.settings.get("git") or {}
    srv = gitserver.server(hub.settings)
    out: dict = {"server": str(s.get("server") or "github"), "ready": srv is not None,
                 "plain_http": bool(srv and srv.base.startswith("http://")),
                 "admin": gitserver.admin(hub.settings) is not None}
    if srv is None and str(s.get("server")) == "forgejo" and str(s.get("token") or "").strip():
        try:
            gitserver.normal_url(str(s.get("url") or ""))
            out["problem"] = "Forgejo's address is missing."
        except ValueError as exc:
            out["problem"] = str(exc)
    if check and srv is not None:
        out["check"] = await gitserver.whoami(hub)
    return out


class NewGitUser(BaseModel):
    username: str
    email: str
    full_name: str = ""


class GitUserLogin(BaseModel):
    blocked: bool


@router.get("/hub/api/git/users")
async def git_users(request: Request):
    """The users on the owner's Forgejo (0.83.0), with the admin token from Settings - the owner's page alone."""
    try:
        return {"users": await gitserver.list_users(get_hub(request))}
    except gitserver.AdminError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.post("/hub/api/git/users")
async def git_user_create(request: Request, body: NewGitUser):
    """A new user on Forgejo (POST /api/v1/admin/users): a random password, changed at the first login, shown here
    once and kept nowhere."""
    try:
        return await gitserver.create_user(get_hub(request), body.username, body.email, body.full_name)
    except gitserver.AdminError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.patch("/hub/api/git/users/{username}")
async def git_user_login(request: Request, username: str, body: GitUserLogin):
    """Block a user's login on Forgejo, or allow it again (prohibit_login)."""
    try:
        return await gitserver.block_user(get_hub(request), username, body.blocked)
    except gitserver.AdminError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


# ---------------------------------------------------------------- models

@router.get("/hub/api/models")
async def models(request: Request):
    hub = get_hub(request)
    downloads = hub.extras["downloads"].snapshot()
    by_model: dict[str, list] = {}
    for f in downloads["files"]:
        by_model.setdefault(f["model"], []).append(f)
    out = {}
    users = file_users(hub)
    for group in GROUPS:
        out[group] = []
        for e in hub.catalog.entries(group):
            row = {**e, "installed": hub.catalog.installed(e), "downloads": by_model.get(e["id"], []),
                   "loaded": group == "llm" and hub.loaded_model() == e["id"]}
            if not row["installed"]:                 # which files are here (0.62.0: the others can be uploaded)
                row["files"] = [{**f, "here": hub.catalog.path(f).is_file()} for f in e.get("files", [])]
            if row["installed"] and not e.get("custom"):  # what Delete files would give back (0.27.0)
                own = own_files(e, users)
                row["freeable"] = sum(_size_of(hub.catalog.path(f)) for f in own)
                # whether it has files of its own to delete at all (0.63.0): one linked to a training's copy
                # frees nothing, but goes - freeable 0 alone no longer means "all shared"
                row["own_files"] = len(own)
            if group == "llm":                       # what one chat may use now, and what the model was trained for
                row["context_per_chat"] = hub.catalog.context_per_request(e["id"])
                row["context_native"] = hub.catalog.native_context(e)
            out[group].append(row)
    out["current"] = hub.scheduler.current
    out["defaults"] = hub.settings.get("models")
    out["sdxl"] = {"presets": sources.PRESETS, "samplers": list(W.SDXL_SAMPLERS),
                   "schedulers": list(W.SDXL_SCHEDULERS)}
    return out


@router.get("/hub/api/models/hf")
async def hf_lookup(repo: str, request: Request):
    """The GGUF files of a Hugging Face repository, grouped into choices."""
    hub = get_hub(request)
    try:
        res = await hf.lookup(hf.parse_repo(repo), transport=hub.transports.web)
    except hf.HFError as exc:
        raise HTTPException(exc.status, str(exc))
    res["suggested"]["id"] = _unique_id(hub, res["suggested"]["id"])
    hub.env.models_dir.mkdir(parents=True, exist_ok=True)
    res["freeDisk"] = shutil.disk_usage(hub.env.models_dir).free
    gpu = await hub.runner.gpu()
    res["vram"] = gpu.get("vram_total") or 0
    res["ram"] = _memory_total()                    # 0.113.0: room for experts kept in RAM
    if res["meta"].get("llama_needs"):
        res["meta"] = {**res["meta"], **await _llama_running(hub)}
    return res


async def _llama_running(hub) -> dict:
    """The llama.cpp build the llm container runs, by the image its supervisor says it is built from (0.115.2).
    The Hub's own LLAMA_IMAGE is .env as it was when the Hub started: after .env changes and only llm is rebuilt,
    it still names the old build (Søren, 2026-12-04). An older llm image, or none answering: the Hub's own."""
    try:
        image = (await hub.runner.status(timeout=5)).get("image")
    except Exception:  # noqa: BLE001 - the supervisor down or rebuilding: fall back to .env
        image = None
    build = hf.llama_build(image) if isinstance(image, str) and image else None
    return {"llama_build": build, "llama_from": "llm"} if build else {"llama_from": "env"}


def _memory_total() -> int:
    """The VM's memory in bytes (the containers share its /proc/meminfo); 0 when unknown."""
    try:
        for line in open("/proc/meminfo", encoding="ascii"):
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


SECTIONS = {"llm": "Language models", "aux": "Helpers for libraries", "comfy": "Image models (ComfyUI)",
            "audio": "Sound, music and speech", "video": "Video models", "model3d": "3D models"}


def _in_hub(hub, q: str) -> list[dict]:
    """Models in the Hub's own list whose name or id holds the words searched for (spaces and punctuation
    aside): the add dialog finds only chat models on Hugging Face, and someone looking for "Seed-VC" there
    should learn it is a download in Sound, music and speech (0.19.0)."""
    want = re.sub(r"[^a-z0-9]+", "", q.lower())
    if len(want) < 3:
        return []
    out = []
    for group in GROUPS:
        for e in hub.catalog.entries(group):
            hay = re.sub(r"[^a-z0-9]+", "", f"{e.get('name', '')} {e['id']}".lower())
            if want in hay:
                out.append({"id": e["id"], "name": e.get("name") or e["id"], "group": group,
                            "section": SECTIONS.get(group, group), "installed": hub.catalog.installed(e)})
    return out[:5]


@router.get("/hub/api/models/hf/search")
async def hf_search(q: str, request: Request):
    """GGUF models on Hugging Face matching some words, for the add dialog - and the Hub's own models that
    match, which are downloaded from their own section instead."""
    hub = get_hub(request)
    in_hub = _in_hub(hub, q)
    try:
        return {"results": await hf.search(q, transport=hub.transports.web), "in_hub": in_hub}
    except hf.HFError as exc:
        if in_hub:
            return {"results": [], "in_hub": in_hub}
        raise HTTPException(exc.status, str(exc))


class HFAdd(BaseModel):
    repo: str
    file: str                      # the chosen quantisation: its first file
    mmproj: str | None = None      # a vision projector from the same repository
    id: str
    name: str = ""
    ctx: int = 32768
    tools: bool = True
    thinking: bool = False
    cache_type: str = "q8_0"       # 0.113.0: the KV cache's type (f16, q8_0, q4_0)
    cpu_moe: int = 0               # 0.113.0: the first N layers' experts kept in RAM, for room for the context


@router.post("/hub/api/models/hf")
async def hf_add(body: HFAdd, request: Request):
    """Add a model from Hugging Face to the catalog and start downloading it."""
    hub = get_hub(request)
    try:
        repo = hf.parse_repo(body.repo)
        res = await hf.lookup(repo, transport=hub.transports.web)      # sizes from the source, not the browser
        choice = next((c for c in res["choices"] if c["key"] == body.file), None)
        if choice is None:
            raise hf.HFError(f"{body.file} is not a model file in {repo}.")
        mm = None
        if body.mmproj:
            mm = next((m for m in res["mmproj"] if m["path"] == body.mmproj), None)
            if mm is None:
                raise hf.HFError(f"{body.mmproj} is not a vision projector in {repo}.")
        limit = int(res["meta"].get("context_length") or 262144)
        ctx = max(2048, min(int(body.ctx), limit))
        if body.cache_type not in hf.CACHE_TYPES:
            raise hf.HFError(f"The KV cache is one of {', '.join(hf.CACHE_TYPES)}.")
        moe = res["meta"].get("moe") or {}
        most = int(moe.get("layers") or 0) + int(moe.get("first") or 0)
        if body.cpu_moe < 0 or body.cpu_moe > most:
            raise hf.HFError(f"Experts in RAM: from 0 to {most} layers." if most else "This model has no experts to "
                             "keep in RAM.")
        entry = hf.make_entry(repo, choice, mm, body.id.strip(), body.name, ctx, body.tools, body.thinking,
                              res["meta"], body.cache_type, body.cpu_moe)
    except hf.HFError as exc:
        raise HTTPException(exc.status, str(exc))
    _disk_check(hub, entry)
    try:
        added = hub.catalog.add_custom(entry)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    queued = hub.extras["downloads"].enqueue(entry["id"])
    return {"model": added, "queued": queued}


def _unique_id(hub, want: str) -> str:
    taken = {e["id"] for g in GROUPS for e in hub.catalog.entries(g)}
    mid, n = want, 2
    while mid in taken:
        mid = f"{want}-{n}"
        n += 1
    return mid


def _disk_check(hub, entry: dict) -> None:
    hub.env.models_dir.mkdir(parents=True, exist_ok=True)
    need = sum(int(f.get("size") or 0) for f in entry["files"] if not hub.catalog.path(f).is_file())
    free = shutil.disk_usage(hub.env.models_dir).free
    if need > free - 5 * 1024**3:                          # keep 5 GB for chats, images and updates
        raise HTTPException(400, f"Not enough disk space: it needs {need / 1e9:.1f} GB, {free / 1e9:.1f} GB is free "
                                 "and the Hub keeps 5 GB spare.")


@router.get("/hub/api/models/images/lookup")
async def image_lookup(link: str, request: Request, pick: str | None = None):
    """What an SDXL link points at (Hugging Face files or Civitai versions),
    which of them the Hub can run, and settings to start from."""
    hub = get_hub(request)
    try:
        res = await sources.lookup(link, pick, transport=hub.transports.web)
    except sources.SourceError as exc:
        raise HTTPException(exc.status, str(exc))
    res["suggested"]["id"] = _unique_id(hub, res["suggested"]["id"])
    hub.env.models_dir.mkdir(parents=True, exist_ok=True)
    res["freeDisk"] = shutil.disk_usage(hub.env.models_dir).free
    res["presets"] = sources.PRESETS
    res["samplers"] = list(W.SDXL_SAMPLERS)
    res["schedulers"] = list(W.SDXL_SCHEDULERS)
    res["tokens"] = {"hf": bool(tokens.hf()), "civitai": bool(tokens.civitai())}
    return res


class ImageAdd(BaseModel):
    link: str
    pick: str                      # the Hugging Face file or the Civitai version
    id: str
    name: str = ""
    settings: dict = {}


@router.post("/hub/api/models/images")
async def image_add(body: ImageAdd, request: Request):
    """Add an SDXL checkpoint from a link to the catalog and start downloading it."""
    hub = get_hub(request)
    try:
        res = await sources.lookup(body.link, body.pick, transport=hub.transports.web)   # checked at the source
        entry = sources.make_entry(res, body.id.strip(), body.name, sources.clean_settings(body.settings))
    except sources.SourceError as exc:
        raise HTTPException(exc.status, str(exc))
    _disk_check(hub, entry)
    try:
        added = hub.catalog.add_custom(entry, "comfy")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    queued = hub.extras["downloads"].enqueue(entry["id"])
    return {"model": added, "queued": queued}


class ImagePatch(BaseModel):
    name: str | None = None
    settings: dict | None = None


@router.put("/hub/api/models/images/{model_id}")
async def image_update(model_id: str, body: ImagePatch, request: Request):
    """An added picture model's name and settings (steps, CFG, sampler, tags...)."""
    hub = get_hub(request)
    entry = hub.catalog.get("comfy", model_id)
    if not entry or not entry.get("custom"):
        raise HTTPException(404, "Only picture models added from a link have these settings.")
    changes: dict = {}
    if body.name is not None:
        changes["name"] = body.name.strip()[:80] or entry["name"]
    if body.settings is not None:
        try:
            changes["sdxl"] = sources.clean_settings(body.settings)
        except sources.SourceError as exc:
            raise HTTPException(exc.status, str(exc))
    return {"model": hub.catalog.update_custom(model_id, changes)}


def file_users(hub) -> dict[str, set[str]]:
    """Each model file (its dest) -> the models that use it - downloaded ones, and ones being downloaded - their
    own files and those of the models they require (Qwen-Image 2.1 Turbo runs on the base's text encoder and VAE;
    Wan's text encoder serves four video models)."""
    entries = {e["id"]: e for g in GROUPS for e in hub.catalog.entries(g)}
    fetching = {f["model"] for f in hub.extras["downloads"].snapshot()["files"]
                if f.get("status") in ("downloading", "queued")}
    out: dict[str, set[str]] = {}
    for e in entries.values():
        if not (hub.catalog.installed(e) or e["id"] in fetching):
            continue
        for part in [e, *(entries[r] for r in e.get("requires", []) if r in entries)]:
            for f in part.get("files", []):
                out.setdefault(f["dest"], set()).add(e["id"])
    return out


def own_files(entry: dict, users: dict[str, set[str]]) -> list[dict]:
    """The model's files that no other downloaded model uses."""
    return [f for f in entry.get("files", []) if not users.get(f["dest"], set()) - {entry["id"]}]


def _size_of(p) -> int:
    """What deleting the file gives back: nothing while another name links the same data (0.63.0: a picture model's
    file that a LoRA training's copy in Hugging Face's cache shares - app/downloads.py)."""
    try:
        st = p.stat()
        return st.st_size if p.is_file() and st.st_nlink <= 1 else 0
    except OSError:
        return 0


def in_use(hub, entry: dict, group: str) -> str:
    """Why the model's files may not go now ("" when they may)."""
    mid, st = entry["id"], hub.settings
    snap = hub.scheduler.snapshot()
    if group == "llm":
        if hub.loaded_model() == mid:
            return "It is on the card now. Free the GPU first."
        if any(j["need"] == hub.model_need(mid) for j in snap["running"] + snap["pending"]):
            return "A chat is waiting to use it. Try again when the queue is empty."
        if st.get("models", "default") == mid:
            return "It is the model for chats. Choose another one first (Defaults, above)."
        if st.get("models", "fallback_alias") == mid:
            return "Unknown model names from apps go to it. Choose another model for them first (Defaults, above)."
        if st.get("agent", "escalate_to") == mid:
            return "Stuck turns are handed over to it. Choose another model first (Assistant, When the model gets stuck)."
    chosen = {"comfy": [("images", "model", "Assistant, Images")],
              "audio": [("sound", k, "Assistant, Sound") for k in ("music_model", "sound_model", "speech_model_da",
                                                                   "speech_model", "hear_model", "talk_model")],
              "video": [("video", k, "Assistant, Video") for k in ("t2v_model", "i2v_model")]}.get(group, [])
    for section, key, where in chosen:
        if st.get(section, key) == mid:
            return f"It is chosen under {where}. Choose another model there first."
    if group == "audio" and "dialogue" in (entry.get("abilities") or []):     # Talk with Haru (0.131.0)
        need = f"dialogue:{mid}"
        if hub.scheduler.current == need or hub.scheduler.switching == need:
            return "It is on the card now. Free the GPU first."
        if any(j["need"] == need for j in snap["running"] + snap["pending"]):
            return "A conversation with it is waiting or going on. Try again when it has ended."
    if group in ("comfy", "audio", "video", "model3d") and any(j["need"] == "comfy" for j in snap["running"]):
        return "The card is making a picture, a sound, a video or a 3D model now. Wait for it to finish."
    libraries = hub.extras.get("libraries")
    if group == "aux" and libraries is not None and getattr(libraries, "current", None):
        return "A library is reading a document with the helpers now. Wait for it to finish."
    return ""


@router.delete("/hub/api/models/{model_id}/files")
async def delete_model_files(model_id: str, request: Request):
    """The files of a downloaded model from the Hub's own list (0.27.0): the disk space back, and Download fetches
    them again. A file another downloaded model uses stays (Wan's text encoder serves the 5B, the Turbo and the
    14B pair)."""
    hub = get_hub(request)
    found = next(((e, g) for g in GROUPS for e in hub.catalog.entries(g) if e["id"] == model_id), None)
    if found is None:
        raise HTTPException(404, "No such model.")
    entry, group = found
    if entry.get("custom"):
        raise HTTPException(400, "A model you added goes with Remove, files and all.")
    why = in_use(hub, entry, group)
    if why:
        raise HTTPException(409, why)
    hub.extras["downloads"].cancel(model_id)
    users = file_users(hub)
    mine = {f["dest"] for f in own_files(entry, users)}
    root = hub.env.models_dir.resolve()
    deleted, kept, freed = [], [], 0
    for f in entry.get("files", []):
        if f["dest"] not in mine and users.get(f["dest"]):
            kept.append(f["dest"])
            continue
        p = hub.catalog.path(f)
        for q in (p, p.with_name(p.name + ".part")):
            try:
                if q.resolve().is_relative_to(root) and q.is_file():
                    size = _size_of(q)                  # a file a training's copy links frees nothing (0.63.0)
                    q.unlink()
                    freed += size
                    deleted.append(str(q.relative_to(hub.env.models_dir)))
            except (OSError, ValueError):
                pass
    return {"deleted": deleted, "kept": kept, "freed": freed}


@router.delete("/hub/api/models/{model_id}")
async def remove_model(model_id: str, request: Request, files: bool = True):
    """Remove a model that was added from Hugging Face or a link (and its files)."""
    hub = get_hub(request)
    entry, group = hub.catalog.get_llm(model_id), "llm"
    if entry is None:
        entry, group = hub.catalog.get("comfy", model_id), "comfy"
    if not entry or not entry.get("custom"):
        raise HTTPException(404, "Only models you added yourself can be removed.")
    if group == "llm":
        if hub.loaded_model() == model_id:
            raise HTTPException(409, "It is on the card now. Free the GPU first.")
        if hub.settings.get("models", "default") == model_id:
            raise HTTPException(409, "It is the model for chats. Choose another one first.")
    elif hub.settings.get("images", "model") == model_id:
        raise HTTPException(409, "It is the model for pictures (Settings -> Assistant -> Images). Choose another "
                                 "one first.")
    hub.extras["downloads"].cancel(model_id)
    hub.catalog.remove_custom(model_id)
    if hub.settings.get("models", "fallback_alias") == model_id:
        hub.settings.update("models", {"fallback_alias": ""})
    if files:
        # an added model's own folders: llm/hf (from Hugging Face), llm/upload (from the computer, 0.62.0),
        # comfy/checkpoints/hub (picture models from a link or the computer)
        roots = [(hub.env.models_dir / r).resolve() for r in (("llm/hf", "llm/upload") if group == "llm"
                                                              else ("comfy/checkpoints/hub",))]
        for f in entry.get("files", []):
            p = hub.catalog.path(f)
            root = next((r for r in roots if p.resolve().is_relative_to(r)), None)
            if root is None:
                continue
            for q in (p, p.with_name(p.name + ".part")):
                try:
                    if q.is_file():
                        q.unlink()
                except OSError:
                    pass
            d = p.parent                                   # empty folders up to the root
            while d.resolve() != root and d.resolve().is_relative_to(root):
                try:
                    d.rmdir()
                except OSError:
                    break
                d = d.parent
    return {"ok": True}


@router.post("/hub/api/models/{model_id}/download")
async def download(model_id: str, request: Request):
    try:
        added = get_hub(request).extras["downloads"].enqueue(model_id)
    except KeyError:
        raise HTTPException(404, "No such model in the catalog.")
    except ValueError as exc:                     # a file uploaded from the computer has nowhere to come from
        raise HTTPException(400, str(exc))
    return {"queued": added}


@router.post("/hub/api/models/{model_id}/cancel-download")
async def cancel_download(model_id: str, request: Request):
    get_hub(request).extras["downloads"].cancel(model_id)
    return {"ok": True}


class ModelPatch(BaseModel):
    server: dict | None = None
    aliases: list[str] | None = None
    sampling: dict | None = None         # {"instruct": {...}, "thinking": {...}} - replaces the card's values
    reset_sampling: bool = False         # back to the card's (or the family's) values
    thinking_mode: str | None = None     # follow | on | off


class ModelOrder(BaseModel):
    group: str = "llm"                   # llm: the chat models; comfy: the picture models
    ids: list[str]


@router.put("/hub/api/models/order")    # before /hub/api/models/{model_id}, which would take "order" for an id
async def order_models(body: ModelOrder, request: Request):
    """The owner's order for a group of models: Settings, the chat's model choices and the phone page follow it."""
    try:
        return {body.group: get_hub(request).catalog.set_order(body.group, body.ids)}
    except KeyError as exc:
        raise HTTPException(404, f"No such model: {exc.args[0]}")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.put("/hub/api/models/{model_id}")
async def update_model(model_id: str, body: ModelPatch, request: Request):
    hub = get_hub(request)
    try:
        entry = hub.catalog.save_override(model_id, body.server, body.aliases, body.sampling, body.reset_sampling,
                                          body.thinking_mode)
    except KeyError:
        raise HTTPException(404, "No such model.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    # Sampling and thinking go with each request; only server settings need the model loaded again.
    return {"model": entry, "reloadNeeded": body.server is not None and hub.loaded_model() == model_id}


class ModelName(BaseModel):
    name: str = ""                       # "" = the model's own name again


@router.put("/hub/api/models/{model_id}/name")
async def rename_model(model_id: str, body: ModelName, request: Request):
    """The name the Hub shows for a chat or picture model; its id - what apps and settings use - stays."""
    try:
        return {"model": get_hub(request).catalog.rename(model_id, body.name)}
    except KeyError:
        raise HTTPException(404, "Only chat and picture models can be renamed.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/hub/api/models/{model_id}/load")
async def load_model(model_id: str, request: Request):
    hub = get_hub(request)
    if not hub.catalog.get_llm(model_id):
        raise HTTPException(404, "No such model.")
    try:
        t = await hub.scheduler.acquire("web", "load", hub.model_need(model_id), "interactive",
                                        label=f"load {model_id}", max_wait=1800)
        await t.release()
    except SchedulerError as exc:
        raise HTTPException(500, str(exc))
    return {"current": hub.scheduler.current}


@router.post("/hub/api/models/unload")
async def unload_models(request: Request):
    hub = get_hub(request)
    try:
        t = await hub.scheduler.acquire("web", "unload", "idle", "interactive", label="free the GPU",
                                        max_wait=1800)
        await t.release()
    except SchedulerError as exc:
        raise HTTPException(500, str(exc))
    return {"current": hub.scheduler.current}


# ---------------------------------------------------------------- API keys

class KeyCreate(BaseModel):
    name: str
    priority: str = "normal"
    allowed_ips: str = ""
    away: bool = False                      # also through the proxy (hub.slq.dk), from outside the home network


class KeyPatch(BaseModel):
    priority: str | None = None
    allowed_ips: str | None = None
    enabled: bool | None = None
    away: bool | None = None


@router.get("/hub/api/keys")
async def list_keys():
    return auth.list_api_keys()


@router.post("/hub/api/keys")
async def create_key(body: KeyCreate):
    try:
        return auth.create_api_key(body.name, body.priority, body.allowed_ips, away=body.away)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/hub/api/keys/{key_id}")
async def patch_key(key_id: int, body: KeyPatch):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        if not auth.update_api_key(key_id, **fields):
            raise HTTPException(404, "No such key.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True}


@router.delete("/hub/api/keys/{key_id}")
async def delete_key(key_id: int):
    if not auth.delete_api_key(key_id):
        raise HTTPException(404, "No such key.")
    return {"ok": True}


# ---------------------------------------------------------------- system

async def _probe(url: str, transport=None, timeout: float = 4, details: bool = False) -> dict:
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as c:
            r = await c.get(url)
        out = {"ok": r.status_code < 400, "status": r.status_code}
        if details and r.status_code < 400:
            try:
                body = r.json()
                if isinstance(body, dict):
                    out["health"] = body
            except ValueError:
                pass
        return out
    except httpx.HTTPError as exc:
        return {"ok": False, "error": exc.__class__.__name__}


async def _dialogue(hub) -> dict:
    """Talk with Haru's container, in words: what its supervisor says of itself."""
    try:
        return {"ok": True, "health": await hub.backend.dialogue.status()}
    except DialogueError as exc:
        return {"ok": False, "error": str(exc)}


@router.get("/hub/api/system")
async def system(request: Request):
    hub = get_hub(request)
    env = hub.env
    try:
        runner = await hub.runner.status()
    except Exception as exc:  # noqa: BLE001
        runner = {"error": str(exc)}
    try:
        comfy = await hub.comfy.system_stats()
    except Exception as exc:  # noqa: BLE001
        comfy = {"error": str(exc)}

    def disk(path):
        try:
            u = shutil.disk_usage(path)
            return {"total": u.total, "used": u.used, "free": u.free}
        except OSError:
            return {}

    speech, dialogue, trainer, searxng, sandbox = await asyncio.gather(
        _probe(env.speech_url + "/health", hub.transports.speech, details=True),
        _dialogue(hub),
        _probe(env.trainer_url + "/health", hub.transports.trainer, details=True),
        _probe(env.searxng_url + "/healthz", hub.transports.web),
        _probe(env.sandbox_url + "/health", hub.transports.sandbox))
    return {
        "version": env.version,
        "services": {"llm": runner, "comfyui": comfy, "speech": speech, "dialogue": dialogue, "trainer": trainer,
                     "searxng": searxng, "sandbox": sandbox},
        "gpu": runner.get("gpu") if isinstance(runner, dict) else {},
        "disk": {"data": disk(env.data_dir), "models": disk(env.models_dir)},
        "backups": housekeeping.backups(env.data_dir),
        "queue": hub.scheduler.snapshot(),
        "lastLoadError": hub.scheduler.last_error,
    }


@router.get("/hub/api/connection")
async def connection(request: Request):
    """How other apps reach the Hub (for the Apps page). homeNetwork is the
    LAN range the Hub itself sits in, for keys that should work only at home
    (the other LAN ranges may be WireGuard or a VPN)."""
    env = get_hub(request).env
    return {"lanHost": env.lan_host, "uiPort": env.ui_port, "ollamaPort": env.ollama_port,
            "publicUrl": env.public_url, "homeNetwork": _home_network(env)}


def _home_network(env) -> str:
    import ipaddress
    try:
        addr = ipaddress.ip_address((env.lan_host or "").strip())
    except ValueError:
        return ""
    nets = [n for n in env.lan_networks if n.version == addr.version and addr in n and not n.is_loopback]
    return str(min(nets, key=lambda n: n.num_addresses)) if nets else ""


@router.get("/hub/api/system/logs/{name}")
async def logs(name: str, request: Request, tail: int = 300):
    return {"name": name, "text": await get_hub(request).runner.logs(name, tail)}


@router.get("/hub/api/system/comfyui-log")
async def comfyui_log(request: Request, tail: int = 400, download: bool = False):
    """ComfyUI's log (0.77.0, gpu/comfy_log.py): its last lines, or all of it as a file to send."""
    from ..gpu import comfy_log
    path = get_hub(request).env.comfy_log
    if download:
        text = await asyncio.to_thread(comfy_log.whole, path)
        if text is None:
            raise HTTPException(404, "There is no ComfyUI log yet.")
        name = time.strftime("comfyui-%Y-%m-%d-%H%M.log")
        return Response(text, media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    text = await asyncio.to_thread(comfy_log.tail, path, max(1, min(5000, tail)))
    return {"name": "comfyui", "text": comfy_log.NONE_YET if text is None else text, "exists": text is not None}
