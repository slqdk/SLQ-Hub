"""What nothing uses any more, and what the owner should hear of (0.133.0).

The check of 2026-12-25: a deleted chat's pictures and attachments stayed on the disk for good, and so did the folders
of deleted projects in data/trash, with no word when the disk ran low. Once a night (`schedule`):

* A stored file (data/blobs) that nothing names any more goes to the trash: one box a night, <time>-files, with a list
  of their names. "Names" is taken broadly (`named`): its 64 hex digits anywhere in the database, or in any text file
  the Hub keeps or a project has. One stored or used again in the last week stays whatever it is - attached to a
  message not yet sent, say. From the trash it can be put back.
* What has been in the trash for 30 days is deleted. What was there before this rule counts from its first night.

notices(): a disk that runs low, a backup that was not made, settings that could not be read - at the top of the page,
not in Settings alone.
"""
from __future__ import annotations

import asyncio
import errno
import json
import logging
import os
import re
import shutil
import sqlite3
import stat
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from . import auth, db
from .projects import blobs
from .projects.walk import FILE_FLAGS, IGNORE_DIRS

log = logging.getLogger("hub.housekeeping")

TRASH_DAYS = 30
FRESH_DAYS = 7
DAY = 86400
AT_HOUR = 3                              # local time: done before the nightly backup (04:20)
HEX = re.compile(rb"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
SHA = re.compile(r"^[0-9a-f]{64}$")
PIECE = 4 * 1024 * 1024
NOT_LOOKED_IN = {"blobs", "logs", "git", "trash", "tmp", "selftest", "sandbox-home"}         # folders of data/
SKIPPED = IGNORE_DIRS - {".hub"}         # packages and repositories in a project: nothing in them names a file here
STAMP = re.compile(r"^(\d{8}-\d{6})-(project|chat|files)(?:-(\d+))?$")
MANY_FAILED = 10                         # sign-ins from outside in a day, before the owner hears of them
LOW, VERY_LOW = 15 * 1024 ** 3, 6 * 1024 ** 3        # VERY_LOW: MIN_FREE in tools/hub_update.py - no update below it

_busy = threading.Lock()                 # the night's work, emptying and putting back: one at a time


def _state_file(data: Path) -> Path:
    return data / "housekeeping.json"


def state(data: Path) -> dict:
    try:
        d = json.loads(_state_file(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, d: dict) -> None:
    tmp = _state_file(data).with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, _state_file(data))


# ---------------------------------------------------------------- what is still named

def _in_file(path: str, found: set[bytes]) -> None:
    """The names in one file, a piece at a time - none when it is not text, and none in a link."""
    try:
        fd = os.open(path, FILE_FLAGS)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ELOOP, errno.ENXIO):           # (ENXIO: a socket)
            return
        raise
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return
        tail = f.read(8000)
        if b"\0" in tail:
            return
        while piece := f.read(PIECE):
            tail += piece
            found.update(HEX.findall(tail))
            tail = tail[-65:]                         # a name over the edge of two pieces
        found.update(HEX.findall(tail))


def named(data: Path) -> set[str]:
    """Every sha256 that something names: in the database - but for the list of stored files itself - or in a text file
    under data/. Too many rather than too few: what cannot be read raises, and nothing goes then. (But for a folder of
    the workspace that is closed to the Hub: code in the sandbox makes those.)"""
    found: set[bytes] = set()
    with closing(sqlite3.connect(data / "hub.db", timeout=30)) as con:
        con.text_factory = bytes
        for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            table = table.decode()
            if table == "uploads" or table.startswith("sqlite_"):
                continue
            for row in con.execute('SELECT * FROM "{}"'.format(table.replace('"', '""'))):
                for value in row:
                    if isinstance(value, bytes) and len(value) >= 64:
                        found.update(HEX.findall(value))

    top, workspace = str(data), str(data / "workspace") + os.sep

    def failed(exc: OSError) -> None:
        if not (isinstance(exc, FileNotFoundError) or isinstance(exc, PermissionError)
                and str(exc.filename).startswith(workspace)):
            raise exc
    for here, dirs, files in os.walk(top, onerror=failed):
        dirs[:] = [d for d in dirs if d.lower() not in (NOT_LOOKED_IN if here == top else SKIPPED)]
        for name in files:
            if here == top and name.startswith("hub.db"):
                continue
            try:
                _in_file(os.path.join(here, name), found)
            except OSError as exc:
                failed(exc)
    return {f.decode() for f in found}


# ---------------------------------------------------------------- the night's work

def _old(before: float) -> list[tuple[str, int]]:
    """The stored files last stored before then, and their sizes. What a store that was cut off left goes."""
    out = []
    for folder in sorted(blobs.root().iterdir()):
        for p in sorted(folder.iterdir()) if folder.is_dir() else []:
            try:
                st = p.stat()
                if st.st_mtime < before:
                    if SHA.match(p.name):
                        out.append((p.name, st.st_size))
                    elif ".tmp" in p.name:
                        p.unlink()
            except FileNotFoundError:
                continue
    return out


def _to_trash(data: Path, unused: list[tuple[str, int]], before: float, now: float) -> tuple[int, int]:
    box = data / "trash" / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}-files"
    box.mkdir(parents=True)
    with db.connect() as con:
        rows = {r["sha"]: dict(r) for r in con.execute("SELECT * FROM uploads")}
    names = {sha: rows.get(sha) or {"sha": sha, "size": size} for sha, size in unused}
    (box / "names.json").write_text(json.dumps(names, indent=1, ensure_ascii=False), encoding="utf-8")
    moved, total = [], 0
    for sha, size in unused:
        with blobs.LOCK:
            p = blobs.path(sha)
            try:
                if p.stat().st_mtime >= before:       # stored again since it was looked at
                    continue
                os.replace(p, box / sha)
            except FileNotFoundError:
                continue
        moved.append(sha)
        total += size
    with db.transaction() as con:
        con.executemany("DELETE FROM uploads WHERE sha=?", [(sha,) for sha in moved])
    if not moved:
        shutil.rmtree(box)
    return len(moved), total


def _entries(data: Path) -> list[Path]:
    trash = data / "trash"
    return sorted(trash.iterdir()) if trash.is_dir() else []


def _came(name: str, since: float) -> float | None:
    """When a thing came to the trash - for what was there before this rule, the rule's first night."""
    m = STAMP.match(name)
    return max(datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").timestamp(), since) if m else None


def _delete(entry: Path) -> None:
    if entry.is_dir() and not entry.is_symlink():
        shutil.rmtree(entry)
    else:
        entry.unlink()


def _forget_histories(data: Path) -> None:
    """The history of a deleted project, once its folder has left the trash too: what it stored is let go with it."""
    in_trash = {int(m.group(3)) for e in _entries(data) if (m := STAMP.match(e.name)) and m.group(2) == "project"
                and m.group(3)}
    with db.transaction() as con:
        known = {r[0] for r in con.execute("SELECT id FROM projects")}
        for table in ("sync_changes", "sync_revs"):
            for (pid,) in con.execute(f"SELECT DISTINCT project_id FROM {table}").fetchall():
                if pid not in known and pid not in in_trash:
                    con.execute(f"DELETE FROM {table} WHERE project_id=?", (pid,))


def sweep(hub, now: float | None = None) -> dict:
    """The night's work; what it did."""
    data, now = hub.env.data_dir, now or time.time()
    with _busy:
        s = state(data)
        since = float(s.get("since") or now)
        deleted = 0
        for entry in _entries(data):
            came = _came(entry.name, since)
            if came is not None and now - came > TRASH_DAYS * DAY:
                _delete(entry)
                deleted += 1
        _forget_histories(data)
        before = now - FRESH_DAYS * DAY
        old = _old(before)
        keep = named(data) if old else set()
        unused = [f for f in old if f[0] not in keep]
        files, size = _to_trash(data, unused, before, now) if unused else (0, 0)
        done = {"at": now, "files": files, "bytes": size, "deleted": deleted}
        _save(data, {**s, "since": since, "last": done})
    if files or deleted:
        log.info("housekeeping: %s stored files that nothing names any more went to the trash (%.1f MB); %s thing(s) "
                 "there for %s days were deleted", files, size / 1e6, deleted, TRASH_DAYS)
    return done


# ---------------------------------------------------------------- the trash, as Settings -> System shows it

def _holds(entry: Path, kind: str) -> list[str]:
    """The first names in it: which project it was, which files."""
    try:
        if kind == "files":
            found = json.loads((entry / "names.json").read_text(encoding="utf-8")).values()
            return [str(f["filename"]) for f in found if f.get("filename")][:4]
        return [n for n in sorted(os.listdir(entry)) if not n.startswith(".")][:4] if entry.is_dir() else []
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def _size(path: Path) -> tuple[int, int]:
    files = size = 0
    for here, _dirs, names in os.walk(path):
        for n in names:
            try:
                size += os.lstat(os.path.join(here, n)).st_size
                files += 1
            except OSError:
                continue
    return files, size


def trash(hub) -> dict:
    data = hub.env.data_dir
    s = state(data)
    since = float(s.get("since") or time.time())
    out = []
    for entry in _entries(data):
        m = STAMP.match(entry.name)
        kind = m.group(2) if m else "other"
        files, size = _size(entry)
        came = _came(entry.name, since)
        out.append({"name": entry.name, "kind": kind, "holds": _holds(entry, kind), "bytes": size,
                    "files": files - 1 if kind == "files" else files,          # (names.json is not one of them)
                    "goes": came + TRASH_DAYS * DAY if came is not None else None})
    return {"entries": out, "bytes": sum(e["bytes"] for e in out), "days": TRASH_DAYS, "last": s.get("last")}


def empty(hub, name: str | None = None) -> int:
    """Everything in the trash deleted now, or one thing of it."""
    with _busy:
        entries = [e for e in _entries(hub.env.data_dir) if name is None or e.name == name]
        for e in entries:
            _delete(e)
    return len(entries)


def put_back(hub, name: str) -> int:
    """A box of stored files back where they were, each under its name."""
    m = STAMP.match(name)
    box = hub.env.data_dir / "trash" / name
    with _busy:
        if not m or m.group(2) != "files" or not box.is_dir():
            raise FileNotFoundError(name)
        try:
            names = json.loads((box / "names.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            names = {}
        n = 0
        for p in sorted(box.iterdir()):
            if not SHA.match(p.name):
                continue
            row = names.get(p.name) or {}
            size = p.stat().st_size
            with blobs.LOCK:
                target = blobs.path(p.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(p, target)
                os.utime(target)                      # as if stored now: not away again the next night
            with db.connect() as con:
                con.execute("INSERT OR IGNORE INTO uploads (sha, filename, mime, size, width, height, created_at)"
                            " VALUES (?,?,?,?,?,?,?)",
                            (p.name, row.get("filename") or p.name, row.get("mime") or "application/octet-stream",
                             size, row.get("width"), row.get("height"), row.get("created_at") or db.utcnow()))
            n += 1
        shutil.rmtree(box)
    return n


# ---------------------------------------------------------------- at night

def due(data: Path, now: float) -> bool:
    """Whether it is time: in the small hours, once a night - or at any hour, when the Hub was off for two of them."""
    s = state(data)
    if not s.get("since"):
        _save(data, {**s, "since": now})              # the rule begins: what is in the trash counts from now
        return False
    last = float((s.get("last") or {}).get("at") or s["since"])
    return now - last > 47 * 3600 or (now - last > 20 * 3600 and time.localtime(now).tm_hour == AT_HOUR)


async def schedule(hub) -> None:
    while True:
        await asyncio.to_thread(_tonight, hub)
        await asyncio.sleep(900)


def _tonight(hub) -> None:
    data = hub.env.data_dir
    try:
        if due(data, time.time()):
            sweep(hub)
    except Exception as exc:  # noqa: BLE001 - there is another night, and Settings -> System says why not this one
        log.exception("housekeeping failed")
        try:
            _save(data, {**state(data), "last": {"at": time.time(), "error": str(exc)[:300] or type(exc).__name__}})
        except OSError:
            pass


def install(hub) -> None:
    async def start() -> None:
        hub.extras["housekeeping"] = asyncio.get_running_loop().create_task(schedule(hub))
    hub.extras["startup_hooks"].append(start)


# ---------------------------------------------------------------- what the owner should hear of

def backups(data: Path) -> dict | None:
    """The backups, as the updater left word of them (data/backups.json, tools/hub_update.py): the Hub does not see
    their folder. None before the first word."""
    try:
        d = json.loads((data / "backups.json").read_text(encoding="utf-8"))
        made = sorted(({**b, "at": datetime.fromisoformat(b["created"]).timestamp()} for b in d["backups"]
                       if b.get("created")), key=lambda b: b["at"])
        return {"dir": str(d.get("dir") or ""), "same_disk": bool(d.get("same_disk")), "count": len(made),
                "keep_daily": int(d.get("keep_daily") or 0), "problem": str(d.get("problem") or ""),
                "newest": made[-1] if made else None}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _gb(n: float) -> str:
    return f"{n / 1024 ** 3:.1f} GB"


def notices(hub, now: float | None = None) -> list[dict]:
    """[{id, level: "fault" | "act", text}] - each of them until it is dealt with."""
    now = now or time.time()
    out = []
    try:
        free = shutil.disk_usage(hub.env.data_dir).free
    except OSError:
        free = LOW
    if free < LOW:
        full = "No update can be installed, and a full disk stops the Hub. " if free < VERY_LOW else ""
        out.append({"id": "disk", "level": "fault" if full else "act", "text":
                    f"Only {_gb(free)} of the Hub's disk is free. {full}Delete models you do not use (Settings -> "
                    "Models), or empty the trash (Settings -> System)."})
    b = backups(hub.env.data_dir)
    if b and b["problem"]:
        out.append({"id": "backup", "level": "fault", "text": f"The last backup was not made: {b['problem']}"})
    elif b and b["keep_daily"] and b["newest"] and now - b["newest"]["at"] > 3 * DAY:
        out.append({"id": "backup", "level": "act", "text":
                    f"The newest backup is {int((now - b['newest']['at']) // DAY)} days old, and there should be one "
                    "every night. On the VM, sudo bash /opt/slq-hub/update.sh status says more."})
    day = datetime.fromtimestamp(now - DAY, timezone.utc).isoformat(timespec="seconds")
    failed, _ = auth.failed_sign_ins(day, away_only=True)
    if failed >= MANY_FAILED:
        out.append({"id": "sign-ins", "level": "act", "text":
                    f"{failed} sign-ins from outside the home network failed in the last day. If they are not yours, "
                    "somebody is guessing passwords: Settings -> System lists them."})
    if hub.settings.problem:
        out.append({"id": "settings", "level": "fault", "text": hub.settings.problem})
    return out
