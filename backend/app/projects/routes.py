"""UI routes: projects, and the files of a project or a chat folder
(tree, read, write, upload, move, delete, history, restore)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from starlette.background import BackgroundTask

from .. import db
from ..state import Hub, get_hub
from . import store, syncstore

router = APIRouter()
MAX_UPLOAD = 200 * 1024 * 1024
MAX_ZIP = 2 * 1024 ** 3                       # what one ZIP of a folder may hold


class ProjectIn(BaseModel):
    name: str
    instructions: str = ""
    settings: dict | None = None
    sync_folder: str | None = None          # 0.40.0: the folder synced to the PC; None = from the name, "." = all


class ProjectPatch(BaseModel):
    name: str | None = None
    instructions: str | None = None
    settings: dict | None = None
    archived: bool | None = None


@router.get("/hub/api/projects")
async def list_projects(archived: bool = False):
    return store.list_projects(archived)


@router.post("/hub/api/projects")
async def create_project(body: ProjectIn, request: Request):
    try:
        p = store.create_project(body.name, body.instructions, body.settings, body.sync_folder)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    store.make_folders(get_hub(request).env.workspace_dir, p)
    return p


@router.get("/hub/api/projects/{pid}")
async def get_project(pid: int):
    p = store.get_project(pid)
    if not p:
        raise HTTPException(404, "No such project.")
    from .. import usage                               # what its chats used of the card (0.24.0)
    return {**p, "head": syncstore.head(pid), "usage": usage.project_totals(pid)}


@router.patch("/hub/api/projects/{pid}")
async def patch_project(pid: int, body: ProjectPatch):
    p = store.update_project(pid, body.name, body.instructions, body.settings, body.archived)
    if not p:
        raise HTTPException(404, "No such project.")
    return p


@router.delete("/hub/api/projects/{pid}")
async def delete_project(pid: int, request: Request):
    hub = get_hub(request)
    if not store.delete_project(pid, hub.env.workspace_dir, hub.env.data_dir / "trash"):
        raise HTTPException(404, "No such project.")
    repos = hub.extras.get("repos")
    if repos is not None:                         # the Hub's copy of its repository (0.84.0); the server keeps it
        repos.forget(pid)
    return {"ok": True}


# ---------------------------------------------------------------- folders

def workdir(hub: Hub, kind: str, fid: int) -> store.Workdir:
    ws = hub.env.workspace_dir
    if kind == "project":
        project = store.get_project(fid)
        if not project:
            raise HTTPException(404, "No such project.")
        return store.project_workdir(ws, fid, hub.env.sandbox_workspace, project)
    if kind == "chat":
        with db.connect() as con:
            r = con.execute("SELECT project_id FROM chats WHERE id=?", (fid,)).fetchone()
        if not r:
            raise HTTPException(404, "No such chat.")
        if r["project_id"]:
            return workdir(hub, "project", r["project_id"])
        agent = hub.extras.get("agent")
        if agent is not None and fid in agent.moving:        # (0.31.0) - not even a look: that would make it again
            raise HTTPException(409, "This chat is being moved into a project - try again in a moment.")
        return store.Workdir(store.chat_dir(ws, fid), None, ws, hub.env.sandbox_workspace)
    raise HTTPException(404, "Unknown folder kind.")


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except FileNotFoundError as exc:
        raise HTTPException(404, f"No such file: {exc}")
    except (ValueError, syncstore.SyncError) as exc:
        raise HTTPException(400, str(exc))


async def _change(wd: store.Workdir, fn, *a, **kw):
    """A change in the folder. In a project it is checked in after - the whole folder compared with the history - so it
    runs beside the event loop (0.132.1). A chat's own folder has no history, and stays one step: Move to a project
    counts on no change being under way when it takes the folder."""
    if wd.project_id is None:
        return _safe(fn, *a, **kw)
    return await asyncio.to_thread(_safe, fn, *a, **kw)


def _tree_json(wd: store.Workdir) -> tuple[bytes, str]:
    found = wd.tree()
    data = json.dumps({"root": wd.sandbox_path, "projectId": wd.project_id, "entries": found.entries,
                       "cut": found.cut, "files": found.files}, separators=(",", ":"))
    return data.encode(), hashlib.sha256(data.encode()).hexdigest()[:16]


@router.get("/hub/api/folders/{kind}/{fid}/tree")
async def tree(kind: str, fid: int, request: Request, have: str = ""):
    """The folder's files (Workdir.tree), found and written beside the event loop. have: the `sig` of the list the page
    has - when nothing has changed since, only {"same": true} goes back (the Files panel asks every few seconds)."""
    data, sig = await asyncio.to_thread(_safe, _tree_json, workdir(get_hub(request), kind, fid))
    if have == sig:
        return {"same": True, "sig": sig}
    return Response(b'{"sig":"' + sig.encode() + b'",' + data[1:], media_type="application/json")


@router.get("/hub/api/folders/{kind}/{fid}/file")
async def read_file(kind: str, fid: int, path: str, request: Request):
    """A text file's text; of anything else only what it is (a video's bytes are not read to say that it is one).
    Text over TEXT_LIMIT is not binary, but too big to show."""
    wd = workdir(get_hub(request), kind, fid)
    size, data = await asyncio.to_thread(_safe, wd.read_start, path, store.TEXT_LIMIT + 1)
    is_text = store.is_text(data)
    text = data.decode("utf-8", "replace") if is_text and size <= store.TEXT_LIMIT else None
    return {"path": path, "size": size, "mime": store.mime_of(path), "text": text, "binary": not is_text}


def _harmless(mime: str) -> dict[str, str]:
    """The headers a file of a folder is sent with: the browser takes it for what it is called, and a page the
    assistant - or a stranger's ZIP - put there does not run as the Hub, with the owner's sign-in. The PDF viewer does
    not work in a sandbox."""
    headers = {"X-Content-Type-Options": "nosniff"}
    if mime != "application/pdf":
        headers["Content-Security-Policy"] = "sandbox"
    return headers


@router.get("/hub/api/folders/{kind}/{fid}/raw")
async def raw_file(kind: str, fid: int, path: str, request: Request, download: bool = False):
    wd = workdir(get_hub(request), kind, fid)
    p = _safe(wd.resolve, path)
    if not p.is_file():
        raise HTTPException(404, "No such file.")
    mime = store.mime_of(path)
    return FileResponse(p, media_type=mime, filename=p.name if download else None, headers=_harmless(mime))


# ---------------------------------------------------------------- a folder as a site (0.117.0)
# Søren: a game the assistant made (wolfenstein/index.html) could be read and downloaded, not played - the raw
# route sends every file with a bare `sandbox`, which stops scripts. A signed link serves the folder as a site, so
# relative links (style.css, js/game.js) work too, with scripts on but in an opaque origin: no `allow-same-origin`,
# so the page has no cookie, no storage and no Hub API of the person who opened it - code the model wrote runs as
# nobody. The link needs no sign-in (an opaque page sends no cookie with its own requests) and lasts SITE_TTL; its
# Referer is never sent on.
SITE_TTL = 12 * 3600
SITE_MAX = 200 * 1024 * 1024
SITE_POLICY = "sandbox allow-scripts allow-pointer-lock allow-forms allow-modals allow-popups allow-downloads"
WEB_TYPES = {".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
             ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8", ".json": "application/json", ".map": "application/json",
             ".wasm": "application/wasm", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8",
             ".md": "text/plain; charset=utf-8"}


def _site_sig(secret: str, kind: str, fid: int, exp: int) -> str:
    return hmac.new(secret.encode(), f"site:{kind}:{fid}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def site_base(secret: str, kind: str, fid: int, now: float | None = None) -> str:
    """The signed link to a folder as a site, ending in "/": a file's path goes after it."""
    exp = int((time.time() if now is None else now) + SITE_TTL)
    return f"/hub/media/site/{kind}/{fid}/{exp}/{_site_sig(secret, kind, fid, exp)}/"


@router.get("/hub/api/folders/{kind}/{fid}/site")
async def site_link(kind: str, fid: int, request: Request):
    hub = get_hub(request)
    workdir(hub, kind, fid)                              # there, and the caller's (the folder routes are the owner's)
    return {"base": site_base(hub.env.secret_key, kind, fid), "hours": SITE_TTL // 3600}


@router.get("/hub/media/site/{kind}/{fid}/{exp}/{sig}/{path:path}")
async def site_file(kind: str, fid: int, exp: int, sig: str, path: str, request: Request):
    hub = get_hub(request)
    want = _site_sig(hub.env.secret_key, kind, fid, exp)
    if not hmac.compare_digest(want.encode(), sig.encode()):
        raise HTTPException(403, "Not a link the Hub made.")
    if exp < time.time():
        raise HTTPException(403, "This link has run out: run the file again from the Hub.")
    wd = workdir(hub, kind, fid)
    rel = path.strip("/")
    if not rel or _safe(wd.resolve, rel).is_dir():       # a folder: its index.html
        rel = f"{rel}/index.html".lstrip("/")
    try:
        fd = wd.open_inside(rel)                         # no link followed on the way
    except (OSError, ValueError):
        raise HTTPException(404, "No such file.")
    with os.fdopen(fd, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        if size > SITE_MAX:
            raise HTTPException(413, "Too big to serve from the folder - download it instead.")
        data = f.read(SITE_MAX + 1)
    mime = WEB_TYPES.get(Path(rel).suffix.lower()) or store.mime_of(rel)
    return Response(data, media_type=mime, headers={
        "Content-Security-Policy": SITE_POLICY, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",              # the page's own modules and fetches come from origin "null"
    })


def _zip_name(kind: str, fid: int, wd: store.Workdir, asked: str) -> str:
    """The ZIP's file name: the one asked for, else the project's name or the chat's title."""
    name = asked
    if not name.strip() and wd.project_id:
        name = (store.get_project(wd.project_id) or {}).get("name") or ""
    if not name.strip() and kind == "chat":
        with db.connect() as con:
            r = con.execute("SELECT title FROM chats WHERE id=?", (fid,)).fetchone()
        name = (r["title"] if r else "") or f"chat {fid}"
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .-")[:80].strip(" .-")
    return (name or "files") + ".zip"


def _write_zip(out: str, wd: store.Workdir, files: list[tuple[str, str, int]]) -> None:
    """The files into a ZIP, each read link-safe (open_inside) and no more of it than was listed - a file that
    grows (or was swapped for something endless) does not fill the disk."""
    from ..chats.export import STORED                  # pictures, sound, video, archives: already packed
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, name, size in files:
            try:
                fd = wd.open_inside(rel)
            except (OSError, ValueError):              # gone, or no longer a plain file
                continue
            with os.fdopen(fd, "rb") as f:
                st = os.fstat(f.fileno())
                when = min(max(time.localtime(st.st_mtime)[:6], (1980, 1, 1, 0, 0, 0)), (2107, 12, 31, 23, 59, 58))
                info = zipfile.ZipInfo(name, date_time=when)
                info.compress_type = zipfile.ZIP_STORED if Path(name).suffix.lower() in STORED else zipfile.ZIP_DEFLATED
                info.external_attr = ((st.st_mode & 0o777) | 0o100000) << 16
                left = size
                with z.open(info, "w", force_zip64=size > zipfile.ZIP64_LIMIT) as dst:
                    while left > 0:
                        chunk = f.read(min(left, 1 << 20))
                        if not chunk:
                            break
                        dst.write(chunk)
                        left -= len(chunk)


def _sweep(tmp: Path) -> None:
    """ZIPs a broken-off download left (the response deletes its own once sent)."""
    for old in tmp.glob("folder-*.zip"):
        try:
            if old.stat().st_mtime < time.time() - 3600:
                old.unlink()
        except OSError:
            pass


@router.get("/hub/api/folders/{kind}/{fid}/zip")
async def zip_folder(kind: str, fid: int, request: Request, path: list[str] = Query(default=[]), name: str = "",
                     check: bool = False):
    """The folder as a ZIP, or the files and folders given (path=..., repeated): the files card's Download all, the
    Files panel's Download as ZIP (0.29.0). check=true: only what it would hold ({files, bytes, name}) - or why
    not, which the page shows before it starts the download."""
    hub = get_hub(request)
    wd = workdir(hub, kind, fid)
    files = await asyncio.to_thread(_safe, wd.zip_files, path or None)
    if not files:
        raise HTTPException(404, "There are no files to put in a ZIP.")
    total = sum(size for _, _, size in files)
    if total > MAX_ZIP:
        raise HTTPException(413, f"The files come to {total / 1024 ** 3:.1f} GB - more than one ZIP takes "
                                 f"({MAX_ZIP // 1024 ** 3} GB).")
    filename = _zip_name(kind, fid, wd, name)
    if check:
        return {"files": len(files), "bytes": total, "name": filename}
    tmp = hub.env.data_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_sweep, tmp)
    fd, out = tempfile.mkstemp(dir=tmp, prefix="folder-", suffix=".zip")
    os.close(fd)
    try:
        await asyncio.to_thread(_write_zip, out, wd, files)
    except Exception as exc:  # noqa: BLE001 - whatever it was, the half-made ZIP goes
        Path(out).unlink(missing_ok=True)
        raise HTTPException(500, f"The ZIP could not be made: {exc}") from exc
    return FileResponse(out, media_type="application/zip", filename=filename,
                        background=BackgroundTask(Path(out).unlink, missing_ok=True))


class FileWrite(BaseModel):
    path: str
    text: str


@router.put("/hub/api/folders/{kind}/{fid}/file")
async def write_file(kind: str, fid: int, body: FileWrite, request: Request):
    wd = workdir(get_hub(request), kind, fid)
    await _change(wd, wd.write, body.path, body.text, "user", "web", f"edited {body.path}")
    return {"ok": True, "head": syncstore.head(wd.project_id) if wd.project_id else None}


@router.delete("/hub/api/folders/{kind}/{fid}/file")
async def delete_file(kind: str, fid: int, path: str, request: Request):
    wd = workdir(get_hub(request), kind, fid)
    await _change(wd, wd.delete, path, "user", "web")
    return {"ok": True}


class MoveIn(BaseModel):
    src: str
    dst: str


@router.post("/hub/api/folders/{kind}/{fid}/move")
async def move_file(kind: str, fid: int, body: MoveIn, request: Request):
    wd = workdir(get_hub(request), kind, fid)
    await _change(wd, wd.move, body.src, body.dst, "user", "web")
    return {"ok": True}


class MkdirIn(BaseModel):
    path: str


@router.post("/hub/api/folders/{kind}/{fid}/mkdir")
async def mkdir(kind: str, fid: int, body: MkdirIn, request: Request):
    wd = workdir(get_hub(request), kind, fid)
    _safe(wd.mkdir, body.path)
    return {"ok": True}


@router.post("/hub/api/folders/{kind}/{fid}/upload")
async def upload(kind: str, fid: int, request: Request, files: list[UploadFile] = File(...), dir: str = Form("")):
    wd = workdir(get_hub(request), kind, fid)
    folder = dir.strip("/") or wd.own.rstrip("/")     # no folder chosen: hub/ in a project that syncs one (0.40.0)
    saved = []
    for f in files:
        data = await f.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, f"{f.filename} is larger than {MAX_UPLOAD // (1024 * 1024)} MB.")
        name = Path(f.filename or "upload").name
        rel = f"{folder}/{name}" if folder else name
        p = _safe(wd.resolve, rel)
        _safe(store.safe_write, wd.root, p, data)
        saved.append(wd.rel(p))
    await _change(wd, wd.checkin, "user", "web", f"uploaded {', '.join(saved)[:200]}")
    return {"saved": saved}


# ---------------------------------------------------------------- history

@router.get("/hub/api/projects/{pid}/revisions")
async def revisions(pid: int, before: int = 0, limit: int = 50):
    return {"head": syncstore.head(pid), "revisions": syncstore.revisions(pid, limit, before or None)}


@router.get("/hub/api/projects/{pid}/history")
async def history(pid: int, path: str):
    return syncstore.file_history(pid, path)


@router.get("/hub/api/projects/{pid}/rev-file")
async def rev_file(pid: int, path: str, rev: int):
    sha = syncstore.manifest(pid, rev).get(path)
    if not sha:
        raise HTTPException(404, "The file did not exist at that revision.")
    data = _safe(syncstore.blob, pid, sha)
    if store.is_text(data):
        return {"path": path, "rev": rev, "text": data.decode("utf-8", "replace")}
    mime = store.mime_of(path)                    # an .html that is not all text opened by its link ran as the owner
    return Response(data, media_type=mime, headers=_harmless(mime))          # (0.132.1)


class RestoreIn(BaseModel):
    path: str
    rev: int


@router.post("/hub/api/projects/{pid}/restore")
async def restore(pid: int, body: RestoreIn, request: Request):
    hub = get_hub(request)
    wd = workdir(hub, "project", pid)
    sha = syncstore.manifest(pid, body.rev).get(body.path)
    if not sha:
        raise HTTPException(404, "The file did not exist at that revision.")
    data = _safe(syncstore.blob, pid, sha)
    await _change(wd, wd.write, body.path, data, "user", "web", f"restored {body.path} from r{body.rev}")
    return {"ok": True, "head": syncstore.head(pid)}
