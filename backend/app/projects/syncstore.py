"""A project's history: every change to its folder, kept by the Hub (Files -> History, Restore).

Ported from SLQ Companion's syncstore.py (2.64.0), where it was also the server side of SLQ Sync's Windows client;
that went in 0.84.0 - a project's folder reaches a PC through its repository now (repo.py) - and the history stayed.

* Linear history per project. Revision 1, 2, 3 ... Each revision records
  only the files that changed (path -> sha256, or None for a delete). The
  state at revision R is, per path, the newest change at or before R.
  Contents live in the blob store, so a file is stored once.
* The folder is the head. snapshot() compares it with the head and checks in
  the difference - after the Hub writes, and after the repository brings
  changes - so nothing written in the folder is missed.
"""
from __future__ import annotations

import hashlib
import logging
import os
import threading
from pathlib import Path, PurePosixPath
from typing import Iterator

from .. import db
from . import blobs, walk
from .walk import IGNORE_DIRS, IGNORE_GLOBS, ignored  # noqa: F401 - what sync leaves out; others ask for it here

log = logging.getLogger("hub.projects")
MAX_FILE_BYTES = 25 * 1024 * 1024


class SyncError(ValueError):
    """Something the client can fix - shown as it is."""


def clean_path(rel: str) -> str:
    rel = (rel or "").replace("\\", "/").strip()
    while rel.startswith("./"):
        rel = rel[2:]
    p = PurePosixPath(rel)
    if not rel or p.is_absolute() or ":" in p.parts[0] or any(x in ("..", "") for x in p.parts):
        raise SyncError(f"Not a valid project path: {rel!r}")
    return str(p)


_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()
_sha_cache: dict[str, tuple[int, int, str]] = {}


def lock(pid: int) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(pid, threading.Lock())


def _kept(top: int) -> Iterator[tuple[str, int, str, os.stat_result]]:
    """The files of an open folder the history keeps, as they are now: (path, its own folder open for reading, name,
    stat). Not a link - one to a file of the Hub's would put that file's text into the history - and not a name that is
    not UTF-8, which the database cannot hold (one such file ended every write of the project in an error)."""
    for seen in walk.walk(top):
        for e in seen.files:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if st.st_size <= MAX_FILE_BYTES:
                yield walk.join(seen.path, e.name), seen.fd, e.name, st


# ---------------------------------------------------------------- reading

def head(pid: int) -> int:
    with db.connect() as con:
        r = con.execute("SELECT MAX(rev) FROM sync_revs WHERE project_id=?", (pid,)).fetchone()
    return r[0] or 0


def manifest(pid: int, rev: int | None = None) -> dict[str, str]:
    if rev is None:
        rev = head(pid)
    with db.connect() as con:
        rows = con.execute(
            "SELECT c.path, c.sha FROM sync_changes c"
            " JOIN (SELECT path, MAX(rev) r FROM sync_changes WHERE project_id=? AND rev<=?"
            "       GROUP BY path) last ON last.path = c.path AND last.r = c.rev"
            " WHERE c.project_id=?", (pid, rev, pid)).fetchall()
    return {r["path"]: r["sha"] for r in rows if r["sha"]}


def revisions(pid: int, limit: int = 50, before: int | None = None, prefix: str = "") -> list[dict]:
    """The newest revisions first. prefix (a synced folder and "/", 0.40.0): only those that changed something
    under it, their files named without it - what the PC sees."""
    cut = len(prefix)
    q = ("SELECT r.rev, r.author, r.origin, r.message, r.created_at,"
         " COUNT(c.path) n FROM sync_revs r " + ("JOIN" if prefix else "LEFT JOIN") + " sync_changes c"
         " ON c.project_id=r.project_id AND c.rev=r.rev"
         + (" AND substr(c.path, 1, ?) = ? AND length(c.path) > ?" if prefix else "") + " WHERE r.project_id=?")
    params: list = [cut, prefix, cut, pid] if prefix else [pid]
    if before:
        q += " AND r.rev < ?"
        params.append(before)
    q += " GROUP BY r.rev ORDER BY r.rev DESC LIMIT ?"
    params.append(max(1, min(limit, 500)))
    with db.connect() as con:
        rows = con.execute(q, params).fetchall()
        out = []
        for r in rows:
            files = [{"path": c["path"][cut:], "deleted": c["sha"] is None} for c in con.execute(
                "SELECT path, sha FROM sync_changes WHERE project_id=? AND rev=?"
                + (" AND substr(path, 1, ?) = ? AND length(path) > ?" if prefix else "") + " ORDER BY path LIMIT 30",
                (pid, r["rev"], cut, prefix, cut) if prefix else (pid, r["rev"]))]
            out.append({"rev": r["rev"], "author": r["author"], "origin": r["origin"], "message": r["message"],
                        "createdAt": r["created_at"], "fileCount": r["n"], "files": files})
    return out


def file_history(pid: int, path: str, limit: int = 100) -> list[dict]:
    with db.connect() as con:
        rows = con.execute(
            "SELECT c.rev, c.sha, c.size, r.author, r.origin, r.message, r.created_at FROM sync_changes c"
            " JOIN sync_revs r ON r.project_id=c.project_id AND r.rev=c.rev"
            " WHERE c.project_id=? AND c.path=? ORDER BY c.rev DESC LIMIT ?", (pid, path, limit)).fetchall()
    return [{"rev": r["rev"], "sha": r["sha"], "size": r["size"], "author": r["author"], "origin": r["origin"],
             "message": r["message"], "createdAt": r["created_at"], "deleted": r["sha"] is None} for r in rows]


def blob(pid: int, sha: str) -> bytes:
    if not sha or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise SyncError("Not a blob id.")
    with db.connect() as con:
        known = con.execute("SELECT 1 FROM sync_changes WHERE project_id=? AND sha=? LIMIT 1",
                            (pid, sha)).fetchone()
    if not known or not blobs.exists(sha):
        raise SyncError("No such blob in this project.")
    return blobs.read(sha)


# ---------------------------------------------------------------- writing

def _record(con, pid: int, changes: dict[str, str | None], author: str, origin: str, message: str) -> int:
    rev = (con.execute("SELECT MAX(rev) FROM sync_revs WHERE project_id=?", (pid,)).fetchone()[0] or 0) + 1
    con.execute("INSERT INTO sync_revs (project_id, rev, author, origin, message, created_at) VALUES (?,?,?,?,?,?)",
                (pid, rev, author[:80], origin[:80], (message or "")[:500], db.utcnow()))
    for path, sha in sorted(changes.items()):
        con.execute("INSERT INTO sync_changes (project_id, rev, path, sha, size) VALUES (?,?,?,?,?)",
                    (pid, rev, path, sha, blobs.size(sha) if sha else 0))
    return rev


def _snapshot_locked(pid: int, workdir: Path, author: str, origin: str, message: str) -> int | None:
    before = manifest(pid)
    now: set[str] = set()
    changes: dict[str, str | None] = {}
    try:
        top = os.open(workdir, walk.DIR_FLAGS)
    except FileNotFoundError:
        top = None                                       # the whole folder is gone: so is every file in it
    except OSError as exc:
        log.warning("project %s: its folder is not one now (%s) - nothing checked in", pid, exc)
        return None
    try:
        for path, fd, name, st in _kept(top) if top is not None else ():
            key = f"{workdir}/{path}"
            hit = _sha_cache.get(key)
            sha = hit[2] if hit and hit[:2] == (st.st_mtime_ns, st.st_size) else None
            if sha is None or (before.get(path) != sha and not blobs.exists(sha)):
                data = walk.read(fd, name, MAX_FILE_BYTES + 1)
                if data is None or len(data) > MAX_FILE_BYTES:   # gone since it was listed, or too big by now
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if before.get(path) != sha:
                    blobs.store(data)
                _sha_cache[key] = (st.st_mtime_ns, st.st_size, sha)
            now.add(path)
            if before.get(path) != sha:
                changes[path] = sha
    finally:
        if top is not None:
            os.close(top)
    for path in before:
        if path not in now:
            changes[path] = None
    if not changes:
        return None
    with db.connect() as con:
        return _record(con, pid, changes, author, origin, message)


def snapshot(pid: int, workdir: Path, author: str = "hub", origin: str = "hub", message: str = "") -> int | None:
    """Check in whatever differs between the folder and the head. Returns the
    new revision number, or None when nothing changed."""
    with lock(pid):
        return _snapshot_locked(pid, Path(workdir), author, origin, message)


def reset_cache() -> None:
    _sha_cache.clear()
