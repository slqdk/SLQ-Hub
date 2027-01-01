"""Working with the files of the project (or the chat's scratch folder)."""
from __future__ import annotations

import asyncio
import io
import os
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from fractions import Fraction
from pathlib import Path
from typing import Callable

from ...chats import store as chats
from ...projects import walk
from ...projects.store import Listing, Workdir, is_text, mime_of
from .base import Tool, ToolContext, ToolResult, clip, obj, register

MAX_READ_LINES = 2000
MAX_READ_CHARS = 120_000
MAX_READ_BYTES = 50_000_000             # a text file bigger than this is for bash (0.132.1)
LIST_LINES = 500                        # of list_files
SEARCH_BYTES = 5_000_000                # a file bigger than this is not searched - and named (0.132.1)
SEARCH_S = 20.0                         # the longest a search may take
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


def _fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def _tree_lines(found: Listing, start: str) -> list[str]:
    """A folder's list as an indented tree; where something is left out it says how much."""
    with_lines = {e["path"].rpartition("/")[0] for e in found.entries}
    top = start.count("/") + 1 if start else 0
    lines: list[str] = []
    inside = [start]

    def leave(path: str) -> None:
        if found.cut.get(path) and path in with_lines:
            level = path.count("/") + 1 - top if path != start else 0
            lines.append("  " * level + f"... {found.cut[path]:,} more here, not shown")

    for e in found.entries:
        path = e["path"]
        while inside[-1] != start and not path.startswith(inside[-1] + "/"):
            leave(inside.pop())
        name = "  " * (path.count("/") - top) + path.rpartition("/")[2]
        if not e["dir"]:
            lines.append(f"{name}  ({e.get('note') or _fmt_size(e['size'])})")
            continue
        n = found.cut.get(path)
        lines.append(f"{name}/" + ("" if n is None or path in with_lines else f"  ({n:,} inside, not shown)" if n
                                   else "  (not looked into)"))
        inside.append(path)
    while inside:
        leave(inside.pop())
    return lines


def _matching(wd: Workdir, rel: str, pattern: str, depth: int | None) -> tuple[list[str], int, int]:
    """The files that match a glob, at any depth unless one is given: (the first LIST_LINES, how many, of how many)."""
    lines, hits, files = [], 0, 0
    for seen in wd.folders(rel, None if depth is None else depth - 1):
        for e in seen.files:
            files += 1
            path = walk.join(seen.path, e.name)
            if not walk.matches(path, pattern):
                continue
            hits += 1
            if hits <= LIST_LINES:
                try:
                    lines.append(f"{path}  ({_fmt_size(e.stat(follow_symlinks=False).st_size)})")
                except OSError:
                    hits -= 1
    return lines, hits, files


async def list_files(ctx: ToolContext, args: dict) -> ToolResult:
    wd = ctx.workdir
    base = wd.resolve(args.get("path") or ".")
    if not base.exists():
        return ToolResult(f"{args.get('path')} does not exist.", is_error=True)
    rel = wd.rel(base)
    if not base.is_dir():
        return ToolResult(f"{rel} is a file ({_fmt_size(base.stat().st_size)}), not a folder.")
    asked = max(1, min(int(args["depth"]), 20)) if args.get("depth") else None
    head = f"Folder {wd.sandbox_path}/{rel if rel != '.' else ''}".rstrip("/")
    pattern = str(args.get("pattern") or "").strip().removeprefix(wd.sandbox_path + "/")
    if pattern:
        lines, hits, files = await asyncio.to_thread(_matching, wd, rel, pattern, asked)
        if not hits:
            return ToolResult(f"{head}: no file matches {pattern} (of {files:,} files).")
        more = f"\n... {hits - len(lines):,} more that match, not shown - narrow the path or the pattern" \
            if hits > len(lines) else ""
        return ToolResult(f"{head}, {hits:,} files that match {pattern}:\n" + "\n".join(lines) + more)
    found = await asyncio.to_thread(wd.tree, rel, LIST_LINES, asked or 3)
    lines = _tree_lines(found, wd.inside(base))
    if found.cut:
        lines.append("(Not everything is shown. For the rest: a path, a depth, or a pattern such as *.py.)")
    return ToolResult(head + ":\n" + ("\n".join(lines) if lines else "(empty)"))


def _pdf_text(data: bytes, first: int, last: int | None) -> tuple[str, int]:
    import pymupdf
    doc = pymupdf.open(stream=data, filetype="pdf")
    n = doc.page_count
    last = min(n, last or n)
    parts = [f"--- page {i + 1} ---\n{doc[i].get_text()}" for i in range(max(0, first - 1), last)]
    return "\n".join(parts), n


def _docx_text(data: bytes) -> str:
    import docx
    d = docx.Document(io.BytesIO(data))
    out = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            out.append(" | ".join(c.text for c in row.cells))
    return "\n".join(out)


MAX_SHEET_ROWS = 2000


def _xlsx_text(data: bytes) -> str:
    """Every sheet as rows of cells separated by |, each cell's value and - where it is one - its formula (0.23.0:
    skills are made from Excel files too, also by people whose chats run no code)."""
    import openpyxl
    values = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    formulas = openpyxl.load_workbook(io.BytesIO(data), data_only=False, read_only=True)
    out = []
    for ws_v, ws_f in zip(values.worksheets, formulas.worksheets):
        out.append(f"--- sheet {ws_v.title} ---")
        shown = 0
        for row_v, row_f in zip(ws_v.iter_rows(), ws_f.iter_rows()):
            cells = []
            for cv, cf in zip(row_v, row_f):
                v, f = cv.value, cf.value
                text = "" if v is None else str(v)
                if isinstance(f, str) and f.startswith("="):
                    text = f"{text} ({f})" if text else f
                cells.append(text)
            while cells and not cells[-1]:
                cells.pop()
            if not cells:
                continue
            if shown >= MAX_SHEET_ROWS:
                out.append(f"(more rows - the sheet goes on past row {row_v[0].row - 1})")
                break
            out.append(f"{row_v[0].row}: " + " | ".join(cells))
            shown += 1
    return "\n".join(out)


def _pptx_text(data: bytes) -> str:
    """Every slide's text, its tables and the speaker notes."""
    from pptx import Presentation
    deck = Presentation(io.BytesIO(data))
    out = []
    for i, slide in enumerate(deck.slides, start=1):
        out.append(f"--- slide {i} ---")
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                out.append(shape.text_frame.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    out.append(" | ".join(c.text.strip() for c in row.cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                out.append(f"Notes: {notes}")
    return "\n".join(out)


DOCUMENTS = {".docx": ("Word document", _docx_text), ".xlsx": ("Excel workbook", _xlsx_text),
             ".xlsm": ("Excel workbook", _xlsx_text), ".pptx": ("PowerPoint presentation", _pptx_text)}


def document_text(name: str, data: bytes) -> tuple[str, str] | None:
    """(what it is, its text) for a Word, Excel or PowerPoint file; None for other files. A file that cannot be
    read says so instead of raising."""
    kind = DOCUMENTS.get(Path(name).suffix.lower())
    if kind is None:
        return None
    try:
        return kind[0], kind[1](data)
    except Exception as exc:  # noqa: BLE001 - a damaged or protected file
        return kind[0], f"(could not be read: {exc.__class__.__name__}: {str(exc)[:200]})"


async def read_file(ctx: ToolContext, args: dict) -> ToolResult:
    rel = args.get("path") or ""
    p = ctx.workdir.resolve(rel)
    if not p.is_file():
        return ToolResult(f"No such file: {rel}", is_error=True)
    known = p.suffix.lower() in IMAGE_EXT or p.suffix.lower() == ".pdf" or p.suffix.lower() in DOCUMENTS
    size = p.stat().st_size
    with open(p, "rb") as f:
        start = f.read(8000)
    if not known and not is_text(start):
        return ToolResult(f"{rel} is a binary file ({_fmt_size(size)}, {mime_of(p.name)}). "
                          "Use bash with a suitable tool to inspect it.", is_error=True)
    if not known and size > MAX_READ_BYTES:
        return ToolResult(f"{rel} is {_fmt_size(size)} of text - too big to read here. Use bash for the part you need "
                          "(grep -n, sed -n '100,200p', head, tail).", is_error=True)
    data = await asyncio.to_thread(p.read_bytes)
    ext = p.suffix.lower()
    if ext in IMAGE_EXT:
        up = chats.save_upload(data, p.name, mime_of(p.name))
        return ToolResult(f"The image {rel} ({up.get('width')}x{up.get('height')} px) is shown below.",
                          images=[{"sha": up["sha"], "mime": up["mime"]}])
    if ext == ".pdf":
        first = int(args.get("offset") or 1)
        text, n = _pdf_text(data, first, int(args["limit"]) + first - 1 if args.get("limit") else None)
        text, cut = clip(text, MAX_READ_CHARS)
        return ToolResult(f"{rel}: PDF with {n} pages (offset/limit select pages).\n{text}")
    doc = document_text(p.name, data)
    if doc is not None:
        text, cut = clip(doc[1], MAX_READ_CHARS)
        return ToolResult(f"{rel} ({doc[0]} text):\n{text}")
    lines = data.decode("utf-8", "replace").splitlines()
    offset = max(1, int(args.get("offset") or 1))
    limit = max(1, min(int(args.get("limit") or MAX_READ_LINES), MAX_READ_LINES))
    chunk = lines[offset - 1: offset - 1 + limit]
    width = len(str(offset + len(chunk)))
    body = "\n".join(f"{str(i).rjust(width)}\t{l}" for i, l in enumerate(chunk, start=offset))
    body, _ = clip(body, MAX_READ_CHARS)
    more = ""
    if offset - 1 + limit < len(lines):
        more = f"\n(lines {offset}-{offset + len(chunk) - 1} of {len(lines)}; read on with offset={offset + len(chunk)})"
    return ToolResult(f"{rel}:\n{body}{more}" if body else f"{rel} is empty.")


def copied_mark(new: str, there=lambda: "") -> str | None:
    """A mark the Hub puts where it left text out of what the model was shown, in text it writes and not already in
    the file (there: its text, or what gives it - read only when there is a mark): a copy of shortened context, not
    content (chat 79: its game's index.html got a heading cut short and "... [shortened by 24 characters]"). The
    mark, or None."""
    from ..context import MARK
    found = [m.group(0) for m in MARK.finditer(new)]
    if not found:
        return None
    text = there() if callable(there) else there
    return next((f for f in found if f not in text), None)


def marked(mark: str, rel: str) -> ToolResult:
    return ToolResult(f"Not written: the text for {rel} has \"{mark}\" in it. That is the Hub's mark for text left out "
                      "of what you were shown - it belongs to no file. Write that part in full (read the file or the "
                      "source again if you need its text).", is_error=True)


async def write_file(ctx: ToolContext, args: dict) -> ToolResult:
    rel = args.get("path") or ""
    content = args.get("content")
    if not isinstance(content, str):
        return ToolResult("content must be a string", is_error=True)
    p = ctx.workdir.resolve(rel)
    existed = p.exists()
    mark = copied_mark(content, lambda: p.read_text(encoding="utf-8", errors="replace") if p.is_file() else "")
    if mark:
        return marked(mark, rel)
    # Files this turn writes in parts. Chat 21 (0.20.2): twice the model left out append: true for the next part,
    # replaced the whole game with it and spent 12 of its 60 steps building the file again.
    in_parts = ctx.state.setdefault("written_in_parts", set())
    key = ctx.workdir.rel(p)
    if args.get("append") is True:
        in_parts.add(key)
    if args.get("append") is True and existed:       # the next part of a long file (0.16.2)
        if not p.is_file():
            return ToolResult(f"{rel} is a folder, not a file", is_error=True)
        data = p.read_bytes() + content.encode()
        await asyncio.to_thread(ctx.workdir.write, rel, data, "agent", "hub", f"agent added to {rel}")
        lines = data.count(b"\n") + 1
        return ToolResult(f"Added {len(content.encode())} bytes to {rel} (now {len(data)} bytes, {lines} lines).")
    if existed and key in in_parts and args.get("replace") is not True and p.is_file():
        return ToolResult(f"Not written: you are writing {rel} in parts in this turn, and this call has no append: "
                          f"true - it would replace the {p.stat().st_size:,} bytes there with these "
                          f"{len(content.encode()):,}. If this is the next part, call write_file again with append: "
                          "true. To replace the whole file, call it with replace: true.", is_error=True)
    await asyncio.to_thread(ctx.workdir.write, rel, content, "agent", "hub", f"agent wrote {rel}")
    return ToolResult(f"{'Overwrote' if existed else 'Created'} {rel} ({len(content.encode())} bytes, "
                      f"{content.count(chr(10)) + 1} lines).")


NUMBERED = re.compile(r"^ *\d+\t")          # the line number read_file puts before each line ("  12\t")


def _unnumbered(s: str, every: bool = True) -> str | None:
    """s without read_file's line numbers, when every line with text in it has one: a copy of what read_file showed,
    numbers and all. None when s is not numbered. every=False: the numbers left out where there are any."""
    lines = s.split("\n")
    if every and (not any(l.strip() for l in lines) or not all(NUMBERED.match(l) for l in lines if l.strip())):
        return None
    return "\n".join(NUMBERED.sub("", l, count=1) for l in lines)


def _squeeze(line: str) -> str:
    return " ".join(line.split())


def _indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def _step(table: dict[str, str]):
    """How one step of old's indentation is written in the file, as the table of old's indentations and the file's
    shows it (four spaces for a tab, two spaces for four): a function for the part of an indentation past one the
    table has. It leaves that part as it is when the table does not show a single, regular step."""
    steps = {(a2[len(a1):], b2[len(b1):]) for a1, b1 in table.items() for a2, b2 in table.items()
             if len(a2) > len(a1) and len(b2) > len(b1) and a2.startswith(a1) and b2.startswith(b1)}
    steps = steps or {(a, b) for a, b in table.items() if a and b}
    kinds = {(a[0], b[0], Fraction(len(b), len(a))) for a, b in steps}
    if not steps or len(kinds) != 1 or any(len(set(a)) > 1 or len(set(b)) > 1 for a, b in steps):
        return lambda rest: rest
    (was, now, ratio), = kinds

    def convert(rest: str) -> str:
        if rest and set(rest) == {was} and (len(rest) * ratio).denominator == 1:
            return now * int(len(rest) * ratio)
        return rest
    return convert


def _fit_indent(new: list[str], old: list[str], there: list[str]) -> list[str] | None:
    """new indented the way the file is, from what old's lines show of the difference: each indentation in old stands
    for the file's on the same line (four spaces for a tab, a first line copied without its indentation). None when
    that is not one-to-one, or new has an indentation it cannot place."""
    pairs = [(_indent(a), _indent(b)) for a, b in zip(old, there) if a.strip()]
    if all(a == b for a, b in pairs):
        return new
    table: dict[str, str] = {}
    for a, b in pairs[1:]:
        if table.setdefault(a, b) != b:
            return None
    first_a, first_b = pairs[0]
    alone = table.get(first_a, first_b) != first_b       # the first line alone is off: copied from after its indent
    if not alone:
        table[first_a] = first_b
    step, out = _step(table), []
    for j, line in enumerate(new):
        if not line.strip():
            out.append("")
            continue
        ind = _indent(line)
        if j == 0 and alone and ind == first_a:
            out.append(first_b + line[len(ind):])
            continue
        keys = [k for k in table if ind.startswith(k)]
        if not keys:
            return None
        k = max(keys, key=len)                          # a deeper line: the known part, then the rest converted
        out.append(table[k] + step(ind[len(k):]) + line[len(ind):])
    return out


def _loose_edit(text: str, old: str, new: str) -> tuple[str, int, bool] | str | None:
    """old in the file when whitespace does not count - line by line, the spaces and tabs at the ends of a line left
    out and a run of them inside counted as one - for a copy that came out with tabs as spaces, an indentation lost or
    a trailing space. In exactly one place: (the text with new there, its first line, whether new was re-indented);
    in several, or where new's indentation cannot be fitted: why not; nowhere: None."""
    lines = text.split("\n")
    o, n = old.split("\n"), new.split("\n")
    while o and not o[0].strip():                       # blank lines around old do not count (nor new's own)
        o.pop(0)
        if n and not n[0].strip():
            n.pop(0)
    while o and not o[-1].strip():
        o.pop()
        if n and not n[-1].strip():
            n.pop()
    if not o:
        return None
    want = [_squeeze(l) for l in o]
    have = [_squeeze(l) for l in lines]
    size = len(want)
    at = [i for i in range(len(have) - size + 1) if have[i] == want[0] and have[i:i + size] == want]
    if not at:
        return None
    if len(at) > 1:
        return (f"it matches {len(at)} places when whitespace is ignored (lines "
                f"{', '.join(str(i + 1) for i in at[:6])}). Add surrounding lines, copied exactly.")
    i = at[0]
    there = lines[i:i + size]
    fitted = _fit_indent(n, o, there)
    if fitted is None:
        exact, _ = clip("\n".join(there), 2000)
        return (f"it matches lines {i + 1}-{i + size} only when whitespace is ignored, and new_string's indentation "
                f"could not be fitted to the file's. Those lines exactly:\n{exact}")
    return "\n".join(lines[:i] + fitted + lines[i + size:]), i + 1, fitted != n


def _closest(text: str, old: str) -> str:
    """Where the file has the text most like old, as a hint: those lines exactly, to copy from. "" when nothing is
    close (or the file is too long to look through)."""
    lines = text.split("\n")
    o = old.strip("\n").split("\n")
    size = len(o)
    if len(lines) > 20000 or size > 300:
        return ""
    have = [_squeeze(l) for l in lines]
    sm = SequenceMatcher(autojunk=False)
    sm.set_seq2("\n".join(_squeeze(l) for l in o))
    best, at = 0.6, -1                                   # less alike than this is no help
    for i in range(max(1, len(lines) - size + 1)):
        sm.set_seq1("\n".join(have[i:i + size]))
        if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
            continue
        r = sm.ratio()
        if r > best:
            best, at = r, i
    if at < 0:
        return ""
    last = min(len(lines), at + size)
    exact, _ = clip("\n".join(lines[at:last]), 2000)
    return f" The most similar text is at lines {at + 1}-{last}, exactly:\n{exact}\n"


async def edit_file(ctx: ToolContext, args: dict) -> ToolResult:
    rel = args.get("path") or ""
    old, new = args.get("old_string"), args.get("new_string")
    if not isinstance(old, str) or not isinstance(new, str) or old == "":
        return ToolResult("old_string and new_string are required (old_string not empty).", is_error=True)
    p = ctx.workdir.resolve(rel)
    if not p.is_file():
        return ToolResult(f"No such file: {rel}", is_error=True)
    raw = p.read_bytes().decode("utf-8", "replace")
    crlf = raw.count("\r\n") > raw.count("\n") - raw.count("\r\n")     # written back with the line ends it had
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    old, new = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
    count, how, line = text.count(old), "", 0
    plain = _unnumbered(old) if count == 0 else None
    if plain is not None:
        # a copy of read_file's lines with their numbers (local models do this): the text without them
        old, new, count = plain, _unnumbered(new, every=False) or "", text.count(plain)
        how = " (old_string had read_file's line numbers in it - they were left out)"
    if count == 0:
        loose = _loose_edit(text, old, new)
        if isinstance(loose, str):
            return ToolResult(f"old_string was not found in {rel} exactly: {loose}", is_error=True)
        if loose is None:
            hint = _closest(text, old) or " "
            return ToolResult(f"old_string was not found in {rel}.{hint}Copy the text exactly (read the file again "
                              "if it may have changed).", is_error=True)
        updated, line, fitted = loose
        how += " (found with whitespace ignored" + (", new_string indented the file's way" if fitted else "") + ")"
    else:
        if count > 1 and not args.get("replace_all"):
            return ToolResult(f"old_string occurs {count} times in {rel}. Add surrounding lines to make it unique, "
                              "or set replace_all.", is_error=True)
        updated = text.replace(old, new) if args.get("replace_all") else text.replace(old, new, 1)
        line = text[: text.index(old)].count("\n") + 1
    mark = copied_mark(new, text)
    if mark:
        return marked(mark, rel)
    await asyncio.to_thread(ctx.workdir.write, rel, updated.replace("\n", "\r\n") if crlf else updated, "agent",
                            "hub", f"agent edited {rel}")
    n = count if count and args.get("replace_all") else 1
    return ToolResult(f"Edited {rel}: replaced {n} occurrence(s), starting at line {line}.{how}")


@dataclass
class Found:
    """What a search came to."""
    hits: list[str] = field(default_factory=list)
    searched: int = 0                          # text files looked through
    files: int = 0                             # files there are
    wanted: int = 0                            # of those, the ones the glob takes
    big: list[str] = field(default_factory=list)
    late: bool = False                         # it ran out of time


def _search(wd: Workdir, base: Path, rx: re.Pattern, glob: str, limit: int) -> Found:
    """Every text file from the folder `base` down, line by line, until `limit` lines match - or the one file, whatever
    it is called."""
    out = Found()
    end = time.monotonic() + SEARCH_S

    def look(path: str, size: int, data: Callable[[], bytes | None]) -> None:
        if size > SEARCH_BYTES:
            out.big.append(f"{path} ({_fmt_size(size)})")
            return
        text = data()
        if text is None:
            return
        out.searched += 1
        for i, line in enumerate(text.decode("utf-8", "replace").splitlines(), 1):
            if rx.search(line):
                out.hits.append(f"{path}:{i}: {line.strip()[:300]}")
                if len(out.hits) >= limit:
                    return

    if not base.is_dir():
        out.files = out.wanted = 1
        with os.fdopen(wd.open_inside(wd.rel(base)), "rb") as f:
            whole = f.read(SEARCH_BYTES + 1)
            look(wd.rel(base), os.fstat(f.fileno()).st_size, lambda: whole if is_text(whole) else None)
        return out
    for seen in wd.folders(wd.rel(base)):
        for e in seen.files:
            path = walk.join(seen.path, e.name)
            out.files += 1
            if glob and not walk.matches(path, glob):
                continue
            out.wanted += 1
            if time.monotonic() > end:
                out.late = True
                return out
            try:
                size = e.stat(follow_symlinks=False).st_size
            except OSError:
                continue
            look(path, size, lambda: walk.read(seen.fd, e.name, SEARCH_BYTES, is_text))
            if len(out.hits) >= limit:
                return out
    return out


async def search_files(ctx: ToolContext, args: dict) -> ToolResult:
    pattern = args.get("pattern") or ""
    try:
        rx = re.compile(pattern, 0 if args.get("case_sensitive") else re.IGNORECASE)
    except re.error as exc:
        return ToolResult(f"Not a valid regular expression: {exc}", is_error=True)
    wd = ctx.workdir
    glob = str(args.get("glob") or "").strip().removeprefix(wd.sandbox_path + "/")
    base = wd.resolve(args.get("path") or ".")
    if not base.exists():
        return ToolResult(f"{args.get('path')} does not exist.", is_error=True)
    limit = max(1, min(int(args.get("max_results") or 100), 500))
    found = await asyncio.to_thread(_search, wd, base, rx, glob, limit)
    notes = []
    if len(found.hits) >= limit:
        notes.append(f"(stopped at {limit} matches)")
    if found.late:
        notes.append(f"(stopped after {SEARCH_S:.0f} s and {found.searched:,} files - there are more: narrow it with "
                     "path or glob)")
    if found.big:
        notes.append("(not searched, too big - grep them in bash: " + ", ".join(found.big[:5])
                     + (f" and {len(found.big) - 5:,} more" if len(found.big) > 5 else "") + ")")
    if found.hits:
        return ToolResult("\n".join(found.hits + notes))
    if glob and not found.wanted:
        return ToolResult(f"No file matches the glob {glob} (of {found.files:,} files), so nothing was searched.")
    return ToolResult("\n".join([f"No matches for /{pattern}/ in {found.searched:,} text files.", *notes]))


async def move_file(ctx: ToolContext, args: dict) -> ToolResult:
    await asyncio.to_thread(ctx.workdir.move, args.get("source") or "", args.get("destination") or "", "agent", "hub")
    return ToolResult(f"Moved {args.get('source')} to {args.get('destination')}.")


async def delete_file(ctx: ToolContext, args: dict) -> ToolResult:
    await asyncio.to_thread(ctx.workdir.delete, args.get("path") or "", "agent", "hub")
    extra = " It can be restored from the project's history." if ctx.workdir.project_id else ""
    return ToolResult(f"Deleted {args.get('path')}.{extra}")


register(Tool("list_files", "List the files in the working folder (the project, or this chat's folder), "
              "as an indented tree with sizes.",
              obj({"path": {"type": "string", "description": "Sub-folder (default: the whole folder)"},
                   "pattern": {"type": "string", "description": "Glob, e.g. *.py: the files that match, at any depth"},
                   "depth": {"type": "integer", "description": "How many levels deep (default 3)"}}),
              list_files, read_only=True))
register(Tool("read_file", "Read a file from the working folder. Text comes back with line numbers; "
              "images are shown to you; PDF, Word, Excel (every sheet, values and formulas) and PowerPoint (slides "
              "and notes) are read as text. Use offset/limit for long files (lines; pages for PDFs).",
              obj({"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
                  ["path"]), read_file, read_only=True))
register(Tool("write_file", "Create or overwrite a text file in the working folder, or with append: true add to "
              "its end. Prefer edit_file for changes to an existing file. Write a long file in parts: the first with "
              "write_file, each next one with append: true.",
              obj({"path": {"type": "string"},
                   "content": {"type": "string", "description": "The whole file - or with append, the next part"},
                   "append": {"type": "boolean", "description": "Add content at the end of the file (it is created "
                                                                "if it does not exist)"},
                   "replace": {"type": "boolean", "description": "Start over: replace a file you are writing in "
                                                                 "parts in this turn (without it, that is refused)"}},
                  ["path", "content"]), write_file))
register(Tool("edit_file", "Replace exact text in a file. old_string must match the file exactly (whitespace "
              "included) and be unique unless replace_all is true. Read the file first.",
              obj({"path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"},
                   "replace_all": {"type": "boolean"}}, ["path", "old_string", "new_string"]), edit_file))
register(Tool("search_files", "Search the text files of the working folder with a regular expression. "
              "Returns file:line: text.",
              obj({"pattern": {"type": "string"}, "path": {"type": "string"}, "glob": {"type": "string"},
                   "case_sensitive": {"type": "boolean"}, "max_results": {"type": "integer"}}, ["pattern"]),
              search_files, read_only=True))
register(Tool("move_file", "Move or rename a file or folder in the working folder.",
              obj({"source": {"type": "string"}, "destination": {"type": "string"}}, ["source", "destination"]),
              move_file))
register(Tool("delete_file", "Delete a file or folder in the working folder (project files stay in the history).",
              obj({"path": {"type": "string"}}, ["path"]), delete_file))
