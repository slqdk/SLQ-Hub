"""Looking through a project's or a chat's folder (0.132.1): the Files panel, list_files, search_files, the history
and the list of what a turn made all go through here.

* What sync leaves out (.git, node_modules, .venv, ...) is not opened at all. The Files panel and the tools used to go
  through every ignored folder and leave it out afterwards: 20,000 files in node_modules held the whole Hub up for
  2.5 s at each look, every 6 s, and the link to /usr/bin/python3 in a .venv ended the list in an error.
* No link is followed. Code in the sandbox writes the folder with the Hub's uid and may put a link to the Hub's own
  files anywhere in it, between two looks too: each folder is opened from the top one down with O_NOFOLLOW, and a file
  is read through its folder's descriptor.
* The upper folders come first, one folder open at a time: a walk that has to stop has seen everything near the top.
"""
from __future__ import annotations

import errno
import fnmatch
import functools
import os
import re
import stat
from collections import deque
from pathlib import PurePosixPath
from typing import Callable, Iterator, NamedTuple

IGNORE_DIRS = {".git", ".svn", ".hg", ".slqsync", "__pycache__", "node_modules", ".venv", "venv",
               ".pytest_cache", ".mypy_cache", ".idea", ".vs", ".hub"}
IGNORE_GLOBS = ["*.tmp", "*.bak", "*.orig", "*.swp", "*.slqconflict*", "*.slqsync-tmp", "thumbs.db",
                "desktop.ini", ".ds_store", "~$*", "*.pyc", "*.hub-tmp"]
_IGNORED_NAME = re.compile("|".join(fnmatch.translate(g) for g in IGNORE_GLOBS))
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK          # (a FIFO would hang a reader)
MAX_DEPTH = 64                                                    # as the repository sync (repo.py)
# A folder passed over: gone, a link or a file by now, or closed to the Hub. Anything else (no descriptors left, a disk
# error) ends the walk - a part of the folder must not look like all of it, to the history least of all.
PASSED = {errno.ENOENT, errno.ENOTDIR, errno.ELOOP, errno.EACCES, errno.EPERM}


def ignored_name(name: str) -> bool:
    """A file sync leaves out, by its own name (*.tmp, Thumbs.db, ...)."""
    return bool(_IGNORED_NAME.match(name.lower()))


def ignored(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if any(p.lower() in IGNORE_DIRS for p in parts[:-1]):
        return True
    return ignored_name(parts[-1]) if parts else False


def is_utf8(name: str) -> bool:
    """Whether a name on the disk is text: one that is not (an archive from an old Windows, say) cannot be stored in
    the history, sent to the browser or asked for."""
    try:
        name.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def shown(name: str) -> str:
    """A name that can be shown: the bytes that are not UTF-8 as U+FFFD."""
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


class Seen(NamedTuple):
    """One folder of a walk. Its descriptor is open until the next one is asked for; everything is in order of name."""
    path: str                      # from the top folder; "" for the top itself
    depth: int                     # 0 for the folder the walk began in
    fd: int
    dirs: list[os.DirEntry]
    files: list[os.DirEntry]       # regular files (not a FIFO, a socket or a device)
    links: list[os.DirEntry]       # links, to a folder or a file: never followed
    odd: list[os.DirEntry]         # files and folders whose name is not UTF-8


def open_dir(top: int, path: str) -> int:
    """A folder below the open folder `top`, opened a level at a time. OSError when one of them is a link, or gone."""
    fd = os.open(".", DIR_FLAGS, dir_fd=top)
    try:
        for part in path.split("/") if path else ():
            below = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = below
    except BaseException:
        os.close(fd)
        raise
    return fd


def walk(top: int, start: str = "", depth: int | None = None, every: bool = False) -> Iterator[Seen]:
    """The folder `start` of the open folder `top` and every folder below it - at most `depth` levels down - without
    what sync leaves out (every: only its folders; *.tmp, *.bak and the like are there). A folder that is gone, a link
    by now or not readable is passed over."""
    todo = deque([(start, 0)])
    while todo:
        path, level = todo.popleft()
        try:
            fd = open_dir(top, path)
        except OSError as exc:
            if exc.errno not in PASSED:
                raise
            continue
        dirs: list[os.DirEntry] = []
        try:
            files, links, odd = [], [], []
            try:
                with os.scandir(fd) as it:
                    found = sorted(it, key=lambda e: e.name)
            except OSError as exc:
                if exc.errno not in PASSED:
                    raise
                continue
            for e in found:
                if e.name.lower() in IGNORE_DIRS:             # a folder - or a worktree's .git file, a linked node_modules
                    continue
                is_dir = e.is_dir(follow_symlinks=False)
                if not is_dir and not every and ignored_name(e.name):
                    continue
                if not is_utf8(e.name):
                    odd.append(e)
                elif is_dir:
                    dirs.append(e)
                elif e.is_symlink():
                    links.append(e)
                elif e.is_file(follow_symlinks=False):
                    files.append(e)
            yield Seen(path, level, fd, dirs, files, links, odd)
        finally:
            os.close(fd)
        if level < MAX_DEPTH and (depth is None or level < depth):
            todo.extend((join(path, e.name), level + 1) for e in dirs)


def read(fd: int, name: str, limit: int, wanted: Callable[[bytes], bool] | None = None) -> bytes | None:
    """At most `limit` bytes of a file in an open folder; None when it is gone, or not a regular file any more.
    wanted(its first 8,000 bytes): whether to read on - None when not."""
    try:
        f = os.open(name, FILE_FLAGS, dir_fd=fd)
    except OSError:
        return None
    with os.fdopen(f, "rb") as file:
        try:
            if not stat.S_ISREG(os.fstat(f).st_mode):
                return None
            head = file.read(min(limit, 8000))
            if wanted is not None and not wanted(head):
                return None
            return head + file.read(limit - len(head))
        except OSError:
            return None


# ---------------------------------------------------------------- globs

def _braces(pattern: str) -> list[str]:
    """*.{ts,tsx} -> *.ts, *.tsx"""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", pattern)
    if not m:
        return [pattern]
    return [p for alt in m.group(1).split(",") for p in _braces(pattern[:m.start()] + alt.strip() + pattern[m.end():])]


def _one(pattern: str) -> str:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**", i):
            j = i + 2
            while pattern.startswith("*", j):
                j += 1
            if pattern.startswith("/", j):                    # **/ : any number of folders, none too
                out.append("(?:[^/]+/)*")
                i = j + 1
            else:
                out.append(".*")
                i = j
            continue
        if c == "[":
            end = pattern.find("]", i + 2)
            if end > 0:
                inner = pattern[i + 1:end].replace("\\", "\\\\").replace("[", "\\[")
                out.append("[" + ("^/" + inner[1:] if inner[0] in "!^" else inner) + "]")
                i = end + 1
                continue
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return "".join(out)


@functools.lru_cache(maxsize=128)
def _glob(pattern: str) -> re.Pattern:
    p = pattern.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = (p + "**" if p.endswith("/") else p).lstrip("/")        # src/ : everything in it
    body = "|".join(_one(x) for x in _braces(p))
    try:
        return re.compile(rf"(?:.*/)?(?:{body})\Z", re.IGNORECASE | re.DOTALL)
    except re.error:                                          # [z-a]: a class that is none
        return re.compile(rf"(?:.*/)?{re.escape(p)}\Z", re.IGNORECASE)


def matches(path: str, pattern: str) -> bool:
    """A file's path against a glob as people and models write it: *.py, src/**/*.ts, **/*.cs, *.{ts,tsx}. * and ?
    stay in one folder, ** goes through any number of them (none too), the folders before the pattern may be left out,
    and case does not count. (pathlib's match takes ** for one *: **/*.py missed the files at the top.)"""
    return bool(_glob(pattern).match(path))
