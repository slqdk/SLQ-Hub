"""Projects and the folders the agent works in.

    <data>/workspace/projects/<id>/   a project's files (the sandbox sees
                                      /workspace/projects/<id>/)
    <data>/workspace/chats/<id>/      scratch folder of a chat outside a project

Every write to a project folder through the Hub is checked in as a revision
of the project's history, so it can be restored - and, in a project linked
to a repository (0.84.0, repo.py), goes to the repository a while after.
"""
from __future__ import annotations

import codecs
import errno
import json
import logging
import mimetypes
import os
import re
import shutil
import stat
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from .. import db
from . import syncstore, walk

log = logging.getLogger("hub.projects")

# Called after every check-in of a project's folder - (project id, origin, message) - from any thread: the
# repository link (0.84.0, projects/repo.py) syncs a while after the last one.
CHECKIN_HOOKS: list = []

PROJECT_DEFAULTS = {"model": None, "cloud_escalation": False, "skills": [], "libraries": [], "thinking": None,
                    "image_model": None, "level": None}    # level (0.38.0): the project's effort; None = Settings'
TEXT_LIMIT = 2_000_000


def _row(r) -> dict:
    d = dict(r)
    try:
        d["settings"] = {**PROJECT_DEFAULTS, **json.loads(d.get("settings") or "{}")}
    except ValueError:
        d["settings"] = dict(PROJECT_DEFAULTS)
    return d


HUB_FOLDER = "hub"     # 0.40.0: the assistant's own files and the attachments, in a project that syncs one folder
WHOLE = "."            # sync_folder of a project that syncs as a whole (every project from before 0.40.0)


def sync_folder(project: dict | None) -> str:
    """The folder of a project that SLQ Sync keeps the same as the folder on the user's PC (0.40.0) - beside it,
    hub/ holds the assistant's own files and never leaves the Hub. '' for a project that syncs as a whole: one from
    before (no sync_folder) or made so on purpose (".")."""
    v = ((project or {}).get("settings") or {}).get("sync_folder")
    return v if isinstance(v, str) and v not in ("", WHOLE) else ""


def clean_sync_folder(value: str | None, project_name: str) -> str:
    """A new project's synced folder: the name the user gave, or else the project's name - one folder whose name
    holds letters, digits, _ - and . (a space becomes -). "." keeps the project in one piece (the older way).
    Raises ValueError for a name that cannot be used."""
    typed = (value or "").strip()
    if typed == WHOLE:
        return WHOLE
    name = re.sub(r"[^\w.-]", "", re.sub(r"\s+", "-", typed or project_name or ""))
    name = name.strip(".-")[:60].strip(".-")
    if not name:
        if typed:
            raise ValueError("The synced folder needs a name of letters or digits.")
        name = "files"
    if name.lower() == HUB_FOLDER or name.lower() in syncstore.IGNORE_DIRS:
        if typed:
            raise ValueError(f"\"{name}\" cannot be the synced folder: "
                             + ("hub/ is the assistant's folder." if name.lower() == HUB_FOLDER
                                else "sync leaves a folder of that name out."))
        name = f"{name}-files"
    return name


def create_project(name: str, instructions: str = "", settings: dict | None = None,
                   sync_folder: str | None = None) -> dict:
    """A new project. It syncs only its synced folder (0.40.0), named from sync_folder or else from the project's
    name - unless sync_folder is "." (the whole project, as before); make_folders makes its folders."""
    name = " ".join((name or "").split())[:120] or "Untitled project"
    folder = clean_sync_folder(sync_folder, name)
    now = db.utcnow()
    with db.connect() as con:
        cur = con.execute("INSERT INTO projects (name, instructions, settings, created_at, updated_at)"
                          " VALUES (?,?,?,?,?)",
                          (name, instructions or "",
                           json.dumps({**PROJECT_DEFAULTS, **(settings or {}), "sync_folder": folder}), now, now))
        return get_project(cur.lastrowid)


def make_folders(workspace: Path, project: dict) -> Path:
    """The project's folder, and in it the synced folder and hub/ when it has them."""
    root = project_dir(workspace, project["id"])
    folder = sync_folder(project)
    if folder:
        real_dir(root, folder)
        real_dir(root, HUB_FOLDER)
    return root


def get_project(pid: int) -> dict | None:
    with db.connect() as con:
        r = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    return _row(r) if r else None


def list_projects(archived: bool = False) -> list[dict]:
    with db.connect() as con:
        rows = con.execute("SELECT p.*, (SELECT COUNT(*) FROM chats c WHERE c.project_id=p.id) chats"
                           " FROM projects p WHERE archived=? ORDER BY updated_at DESC", (1 if archived else 0,)).fetchall()
    return [_row(r) for r in rows]


def update_project(pid: int, name: str | None = None, instructions: str | None = None,
                   settings: dict | None = None, archived: bool | None = None) -> dict | None:
    p = get_project(pid)
    if not p:
        return None
    fields: dict = {"updated_at": db.utcnow()}
    if name is not None:
        fields["name"] = " ".join(name.split())[:120] or p["name"]
    if instructions is not None:
        fields["instructions"] = instructions
    if settings is not None:                     # sync_folder is not among them: set when the project is made
        merged = {**p["settings"], **{k: v for k, v in settings.items() if k in PROJECT_DEFAULTS}}
        fields["settings"] = json.dumps(merged)
    if archived is not None:
        fields["archived"] = 1 if archived else 0
    sets = ", ".join(f"{k}=?" for k in fields)
    with db.connect() as con:
        con.execute(f"UPDATE projects SET {sets} WHERE id=?", (*fields.values(), pid))
    return get_project(pid)


def set_settings(pid: int, settings: dict) -> dict | None:
    """The project's settings as they are given - for what PATCH does not set (the repository link, 0.84.0)."""
    with db.connect() as con:
        con.execute("UPDATE projects SET settings=?, updated_at=? WHERE id=?",
                    (json.dumps(settings), db.utcnow(), pid))
    return get_project(pid)


def touch_project(pid: int) -> None:
    with db.connect() as con:
        con.execute("UPDATE projects SET updated_at=? WHERE id=?", (db.utcnow(), pid))


def delete_project(pid: int, workspace: Path, trash: Path) -> bool:
    """The database rows go; the folder is moved to <data>/trash, not deleted."""
    with db.connect() as con:
        n = con.execute("DELETE FROM projects WHERE id=?", (pid,)).rowcount
    folder = workspace / "projects" / str(pid)
    if folder.exists():
        trash.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(trash / f"{time.strftime('%Y%m%d-%H%M%S')}-project-{pid}"))
    return n > 0


# ---------------------------------------------------------------- folders

def real_dir(base: Path, *parts: str) -> Path:
    """base/parts... as real folders inside base (0.27.0). Code in the sandbox sees the whole workspace and may plant
    a symlink where a folder belongs - chats/7 -> /data - which the Hub, with more of the disk in view, would follow:
    a link in the way is removed, never followed."""
    base.mkdir(parents=True, exist_ok=True)
    d = base
    for part in parts:
        d = d / part
        if d.is_symlink() or (d.exists() and not d.is_dir()):
            d.unlink()
        d.mkdir(exist_ok=True)
    if not d.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"{d} is not a folder of {base}")
    return d


def project_dir(workspace: Path, pid: int) -> Path:
    return real_dir(workspace, "projects", str(pid))


def chat_dir(workspace: Path, chat_id: int) -> Path:
    return real_dir(workspace, "chats", str(chat_id))


def project_workdir(workspace: Path, pid: int, sandbox_root: str = "/workspace",
                    project: dict | None = None) -> "Workdir":
    """A project's folder as a Workdir that knows its synced folder (0.40.0)."""
    project = project if project is not None else get_project(pid)
    return Workdir(project_dir(workspace, pid), pid, workspace, sandbox_root, sync_folder(project))


TREE_LIMIT = 10_000                      # entries the Files panel gets
WALK_LIMIT = 200_000                     # entries looked at for one list


@dataclass
class Listing:
    """What is in a folder (Workdir.tree)."""
    entries: list[dict] = field(default_factory=list)      # {path, dir, size, modified}: a folder, then what is in it,
    #                                                        by name; a `note` on what the Hub does not open (a link)
    cut: dict[str, int] = field(default_factory=dict)      # a folder ("" the one listed) -> how many more are right
    #                                                        in it than are listed; 0: not looked into
    files: int = 0                                         # the files there are, the ones not listed too


def _entry(seen: "walk.Seen", e: os.DirEntry, folder: bool = False) -> dict | None:
    """A thing in a folder as the list has it; None when it is gone since."""
    try:
        st = e.stat(follow_symlinks=False)
        d = {"path": walk.join(seen.path, e.name), "dir": folder, "size": 0 if folder else st.st_size,
             "modified": int(st.st_mtime)}
        if e.is_symlink():
            d.update(size=0, note="a link to " + walk.shown(os.readlink(e.name, dir_fd=seen.fd)))
        elif not walk.is_utf8(e.name):
            d.update(path=walk.join(seen.path, walk.shown(e.name)),
                     note="its name is not UTF-8 text: rename it, and the Hub can open it")
        return d
    except OSError:
        return None


def _share(counts: list[int], room: int) -> list[int]:
    """How many files each folder lists when together they may list `room`: a small folder all of its files, the big
    ones the same number each - and one more in the first of them, until the room is used."""
    left = sorted(counts)
    while left and left[0] * len(left) <= room:
        room -= left.pop(0)
    if not left:
        return counts
    each, over = divmod(room, len(left))
    out = []
    for n in counts:
        more = 1 if n > each and over else 0
        over -= more
        out.append(min(n, each + more))
    return out


@dataclass
class Workdir:
    """A folder the UI or the agent works in, with every path kept inside it.
    For a project folder, writes become sync revisions."""
    root: Path
    project_id: int | None
    workspace: Path
    sandbox_root: str = "/workspace"
    sync_folder: str = ""          # 0.40.0: the project's folder that is synced to the PC; "" = all of it

    @property
    def sandbox_path(self) -> str:
        return f"{self.sandbox_root}/{self.root.relative_to(self.workspace).as_posix()}"

    @property
    def own(self) -> str:
        """Where the assistant's own files go, as a prefix: "hub/" in a project that syncs one folder, else ""."""
        return f"{HUB_FOLDER}/" if self.sync_folder else ""

    @property
    def own_root(self) -> Path:
        return self.root / HUB_FOLDER if self.sync_folder else self.root

    @property
    def attach_dir(self) -> str:
        """Where the user's attachments are copied: hub/attachments in a project that syncs one folder (shown in
        Files, never synced), else .hub/attachments."""
        return f"{HUB_FOLDER}/attachments" if self.sync_folder else ".hub/attachments"

    def _keep_folders(self, p: Path, what: str) -> None:
        """The synced folder and hub/ stay: one deleted or renamed would empty the PC's folder (0.40.0)."""
        if self.sync_folder and p.parent == self.root.resolve() and p.name in (self.sync_folder, HUB_FOLDER):
            raise ValueError(f"{p.name}/ is one of the project's two folders - {what} what is in it instead")

    def resolve(self, rel: str | None) -> Path:
        rel = (rel or ".").replace("\\", "/").strip()
        if rel.startswith(self.sandbox_path):           # the agent may use sandbox paths
            rel = rel[len(self.sandbox_path):].lstrip("/") or "."
        if rel.startswith("/"):
            rel = rel.lstrip("/")
        p = (self.root / rel).resolve()
        root = self.root.resolve()
        if self.root.is_symlink() or not root.is_relative_to(self.workspace.resolve()):
            raise ValueError("the working folder was replaced by a link")      # planted while the turn ran
        if p != root and root not in p.parents:
            raise ValueError(f"{rel} is outside the working folder")
        return p

    def rel(self, p: Path) -> str:
        return p.resolve().relative_to(self.root.resolve()).as_posix() or "."

    def zip_files(self, paths: list[str] | None = None) -> list[tuple[str, str, int]]:
        """(its path in the folder, its name in the ZIP, its size) for a ZIP of the folder, or of the files and folders
        given - named from the folder that holds them all, so a game's files from one answer come out as index.html,
        game.js, data/... (0.29.0). A folder brings what it holds, without what sync leaves out (.hub, .git,
        node_modules, ...); a file given by name comes as it is, and one given that is not there any more is left
        out. Regular files only, no links (open_inside reads them the same way). Raises ValueError, and
        FileNotFoundError when none of those given is there."""
        root = self.root.resolve()
        picked = [p for p in (self.resolve(rel) for rel in paths or ["."]) if p.exists()]
        if not picked:
            raise FileNotFoundError(", ".join(paths or ["."]))
        base = Path(os.path.commonpath([str(p if p == root else p.parent) for p in picked]))
        out: dict[str, tuple[str, int]] = {}

        def add(rel: str, st: os.stat_result) -> None:
            if stat.S_ISREG(st.st_mode):
                out.setdefault(walk.shown((root / rel).relative_to(base).as_posix()), (rel, st.st_size))

        for p in picked:
            if not p.is_dir():
                try:
                    add(self.rel(p), p.lstat())
                except OSError:
                    pass
                continue
            for seen in self.folders(self.rel(p)):
                for e in (*seen.files, *seen.odd):                # a name that is not UTF-8: readable in the ZIP
                    try:
                        add(walk.join(seen.path, e.name), e.stat(follow_symlinks=False))
                    except OSError:
                        continue
        return sorted(((rel, name, size) for name, (rel, size) in out.items()), key=lambda x: x[1])

    def open_top(self) -> int:
        """The folder itself, opened from the workspace down without following a link: it is not taken on trust
        either - sandboxed code could have put a link in its place. OSError when it is one, or gone."""
        ws = os.open(self.workspace.resolve(), os.O_RDONLY | os.O_DIRECTORY)
        try:
            return walk.open_dir(ws, self.root.relative_to(self.workspace).as_posix())
        finally:
            os.close(ws)

    def folders(self, rel: str = ".", depth: int | None = None) -> Iterator["walk.Seen"]:
        """The folder at `rel` and every one in it, the upper ones first, each open while it is at hand - without
        what sync leaves out, and through no link (walk.py)."""
        base = self.resolve(rel)
        top = self.open_top()
        try:
            yield from walk.walk(top, self.inside(base), depth)
        finally:
            os.close(top)

    def inside(self, p: Path) -> str:
        """rel(), but "" for the folder itself: what a path in it goes after."""
        r = self.rel(p)
        return "" if r == "." else r

    def open_inside(self, rel: str) -> int:
        """A file of the folder opened for reading without following a link anywhere on its way - not even one that
        sandboxed code (the same uid, the same folder) puts in place of a file or a folder after it was listed: from
        the workspace down, each folder opened from the one before with O_NOFOLLOW, the file too, and only a regular
        file (not a FIFO that would hang, not a device). A file descriptor. Raises OSError (ELOOP: a link), ValueError."""
        parts = [p for p in rel.split("/") if p not in ("", ".")]
        if not parts or ".." in parts:
            raise ValueError(f"{rel}: not a path inside the folder")
        top = self.open_top()
        try:
            fd = walk.open_dir(top, "/".join(parts[:-1]))
        finally:
            os.close(top)
        try:
            f = os.open(parts[-1], walk.FILE_FLAGS, dir_fd=fd)
        finally:
            os.close(fd)
        if not stat.S_ISREG(os.fstat(f).st_mode):
            os.close(f)
            raise OSError(errno.EINVAL, f"{rel}: not a regular file")
        return f

    def tree(self, rel: str = ".", limit: int | None = None, depth: int | None = None) -> "Listing":
        """What is in the folder from `rel` down: the Files panel's list, and list_files'. At most `limit` entries:
        folders come first, the upper ones before the ones in them, and the files share the rest evenly, so that one
        folder of thousands does not take the place of every other folder's files. What is not listed is counted in
        `cut`. depth: how many levels to list (of the folders at the last one, only how much is in them)."""
        limit = TREE_LIMIT if limit is None else limit
        found = Listing()
        base = self.resolve(rel)
        if not base.is_dir():
            return found
        start = self.inside(base)
        folders: dict[str, list[dict]] = {start: []}            # a folder -> the folders in it, as entries
        files: dict[str, list[dict]] = {}                       # a folder -> the rest in it
        listed = looked = 0
        for seen in self.folders(rel, depth):
            if looked > WALK_LIMIT:
                found.cut.update((path, 0) for path in folders if path not in files)
                break
            n = len(seen.dirs) + len(seen.files) + len(seen.links) + len(seen.odd)
            looked += n + 1
            found.files += len(seen.files) + len(seen.odd)
            if seen.path not in folders:                        # it did not fit itself: counted where it is
                continue
            if depth is not None and seen.depth == depth:
                files[seen.path] = []
                if n:
                    found.cut[seen.path] = n
                continue
            fit = seen.dirs[:max(0, limit // 2 - listed)]
            folders[seen.path] = [d for e in fit if (d := _entry(seen, e, True))]
            listed += len(folders[seen.path])
            folders.update((d["path"], []) for d in folders[seen.path])
            rest = [*seen.files, *seen.links, *seen.odd]
            files[seen.path] = [d for e in rest[:limit] if (d := _entry(seen, e))]
            if left := len(seen.dirs) - len(fit) + len(rest) - len(rest[:limit]):
                found.cut[seen.path] = left
        for (path, there), n in zip(files.items(), _share([len(f) for f in files.values()], max(0, limit - listed))):
            if len(there) > n:
                found.cut[path] = found.cut.get(path, 0) + len(there) - n
                files[path] = there[:n]
        todo = [start]
        while todo:                                             # a folder, then what is in it
            at = todo.pop()
            if isinstance(at, dict):
                found.entries.append(at)
                if not at["dir"]:
                    continue
                at = at["path"]
            todo += sorted((*folders[at], *files.get(at, [])), key=lambda d: d["path"], reverse=True)
        return found

    def read_start(self, rel: str, limit: int) -> tuple[int, bytes]:
        """A file's size, and its first `limit` bytes (a whole video is not read to say that it is one)."""
        p = self.resolve(rel)
        if not p.is_file():
            raise FileNotFoundError(rel)
        with open(p, "rb") as f:
            return os.fstat(f.fileno()).st_size, f.read(limit)

    def write(self, rel: str, data: bytes | str, author: str = "hub", origin: str = "hub",
              message: str = "") -> Path:
        p = self.resolve(rel)
        safe_write(self.root, p, data.encode("utf-8") if isinstance(data, str) else data)
        self.checkin(author, origin, message or f"wrote {self.rel(p)}")
        return p

    def delete(self, rel: str, author: str = "hub", origin: str = "hub") -> None:
        p = self.resolve(rel)
        if p == self.root.resolve():
            raise ValueError("refusing to delete the whole folder")
        self._keep_folders(p, "delete")
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        else:
            raise FileNotFoundError(rel)
        self.checkin(author, origin, f"deleted {rel}")

    def move(self, src: str, dst: str, author: str = "hub", origin: str = "hub") -> Path:
        a, b = self.resolve(src), self.resolve(dst)
        if not a.exists():
            raise FileNotFoundError(src)
        self._keep_folders(a, "move")
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(a), str(b))
        self.checkin(author, origin, f"moved {src} -> {dst}")
        return b

    def mkdir(self, rel: str) -> Path:
        p = self.resolve(rel)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def checkin(self, author: str = "hub", origin: str = "hub", message: str = "") -> int | None:
        if self.project_id is None:
            return None
        rev = syncstore.snapshot(self.project_id, self.root, author=author, origin=origin, message=message)
        touch_project(self.project_id)
        for hook in CHECKIN_HOOKS:
            try:
                hook(self.project_id, origin, message)
            except Exception:  # noqa: BLE001
                log.exception("a check-in hook failed")
        return rev


def safe_write(root: Path, p: Path, data: bytes) -> None:
    """Write `p` inside `root` without following a symlink that a sandboxed
    process (the same uid, the same folder) may have planted: a fresh temp
    file (O_EXCL) in the checked folder, then a rename over the target - a
    rename replaces a symlink rather than writing through it."""
    root = root.resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    parent = p.parent.resolve()
    if parent != root and root not in parent.parents:
        raise ValueError(f"{p.name}: the folder is outside the working folder")
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=f".{p.name[:80]}.", suffix=".hub-tmp")
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, parent / p.name)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def mime_of(path: str) -> str:
    return mimetypes.guess_type(path)[0] or "application/octet-stream"


# ---------------------------------------------------------------- what a turn made

SNAPSHOT_LIMIT = 20_000                  # files; a bigger folder is not compared
PRODUCED_LIMIT = 50                      # files listed for one answer


def snapshot(root: Path, limit: int = SNAPSHOT_LIMIT) -> dict[str, tuple[int, int]] | None:
    """path -> (size, mtime_ns) of the folder's files, without what sync ignores (.hub, .git, node_modules, ...).
    None when it has more than `limit` files."""
    out: dict[str, tuple[int, int]] = {}
    try:
        top = os.open(root, walk.DIR_FLAGS)
    except OSError:
        return out
    try:
        for seen in walk.walk(top):
            for e in seen.files:                          # regular files: not a link, a pipe or a socket
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                out[walk.join(seen.path, e.name)] = (st.st_size, st.st_mtime_ns)
                if len(out) > limit:
                    return None
    finally:
        os.close(top)
    return out


def produced(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]],
             limit: int = PRODUCED_LIMIT) -> list[dict]:
    """The files that are new or changed from one snapshot to the next, the last written first."""
    changed = [(rel, size, mtime, rel not in before) for rel, (size, mtime) in after.items()
               if before.get(rel) != (size, mtime)]
    changed.sort(key=lambda c: (-c[2], c[0]))
    return [{"path": rel, "size": size, "mime": mime_of(rel), "new": new} for rel, size, _, new in changed[:limit]]


def is_text(data: bytes) -> bool:
    if b"\x00" in data[:8000]:
        return False
    try:
        # Incremental, so a character cut in two at byte 8000 is not taken for binary.
        codecs.getincrementaldecoder("utf-8")().decode(data[:8000], final=False)
        return True
    except UnicodeDecodeError:
        return False
