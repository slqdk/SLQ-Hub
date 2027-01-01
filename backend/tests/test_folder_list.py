"""Looking through a folder (0.132.1, projects/walk.py): the Files panel, list_files, search_files and the history. The
check of 2026-12-25 found the list ended by a .venv, blind past 2,000 entries without a word, and holding the whole Hub
up over a node_modules - and a page from a project's history running with the owner's sign-in."""
from __future__ import annotations

import os
import threading
from types import SimpleNamespace

import pytest

from app.agent.tools import files as F
from app.projects import store, syncstore, walk

from .test_agent import new_chat


@pytest.fixture
def project(app):
    syncstore.reset_cache()
    p = store.create_project("Spil", sync_folder=".")
    ws = app.state.hub.env.workspace_dir
    return store.Workdir(store.project_dir(ws, p["id"]), p["id"], ws)


def put(wd, *paths: str, text: str = "x") -> None:
    for rel in paths:
        (wd.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (wd.root / rel).write_text(text)


def shown(found) -> list[str]:
    return [e["path"] for e in found.entries]


async def tool(fn, wd, **args) -> str:
    res = await fn(SimpleNamespace(workdir=wd, state={}), args)
    assert not res.is_error, res.text
    return res.text


# ---------------------------------------------------------------- what is listed

async def test_a_venv_does_not_end_the_list(signed_in, project, tmp_path):
    put(project, "src/main.py", text="needle = 1")
    (project.root / ".venv" / "bin").mkdir(parents=True)
    (project.root / ".venv" / "bin" / "python3").symlink_to("/usr/bin/env")
    r = await signed_in.get(f"/hub/api/folders/project/{project.project_id}/tree")
    assert r.status_code == 200 and [e["path"] for e in r.json()["entries"]] == ["src", "src/main.py"]
    assert "main.py" in await tool(F.list_files, project)
    assert await tool(F.search_files, project, pattern="needle") == "src/main.py:1: needle = 1"


async def test_a_folder_of_thousands_hides_no_other(project, monkeypatch):
    put(project, *(f"assets/a{i:04}.png" for i in range(2100)))
    put(project, "src/main.ts", "src/lib/util.ts", "README.md", text="const needle = 1;")
    found = project.tree()
    assert found.files == 2103 and not found.cut and len(found.entries) == 2106       # the panel has room for them all
    found = project.tree(limit=100)
    assert {"src/main.ts", "src/lib/util.ts", "README.md"} <= set(shown(found)) and len(found.entries) <= 100
    listed = sum(p.startswith("assets/") for p in shown(found))
    assert listed > 80 and found.cut == {"assets": 2100 - listed}
    text = await tool(F.list_files, project)
    assert "src/\n" in text and "    util.ts  (17 B)" in text
    assert f"  ... {2100 - sum('.png' in x for x in text.splitlines()):,} more here, not shown" in text
    assert "Not everything is shown" in text and len(text.splitlines()) < 510
    hits = await tool(F.search_files, project, pattern="needle")
    assert sorted(hits.splitlines()) == ["README.md:1: const needle = 1;", "src/lib/util.ts:1: const needle = 1;",
                                         "src/main.ts:1: const needle = 1;"]


async def test_more_folders_than_fit_are_counted_too(project):
    put(project, *(f"d{i:03}/x.txt" for i in range(60)), "a.txt")
    found = project.tree(limit=40)
    folders = [e for e in found.entries if e["dir"]]
    assert len(folders) == 20 and "a.txt" in shown(found) and found.files == 61
    assert found.cut[""] == 40
    # a folder too big to look through whole: what was not looked into says so
    found = project.tree(limit=1000)
    assert not found.cut
    with pytest.MonkeyPatch.context() as m:
        m.setattr(store, "WALK_LIMIT", 70)
        found = project.tree(limit=1000)
    assert found.cut and set(found.cut.values()) == {0} and "a.txt" in shown(found)
    assert "(not looked into)" in "\n".join(F._tree_lines(found, ""))


async def test_ignored_folders_are_not_even_opened(signed_in, project, monkeypatch):
    put(project, "src/app.js", "node_modules/left-pad/index.js", "web/node_modules/x/y.js", ".git/config",
        "bin/Thumbs.db", "bin/app.pyc", "bin/tool.exe")
    (project.root / "packages").mkdir()
    (project.root / "packages" / "node_modules").symlink_to(project.root / "node_modules")     # as pnpm links it
    opened, threads = [], []
    real = walk.open_dir
    monkeypatch.setattr(walk, "open_dir", lambda top, path: opened.append(path) or real(top, path))
    tree = store.Workdir.tree
    monkeypatch.setattr(store.Workdir, "tree", lambda *a, **k: threads.append(threading.current_thread()) or tree(*a, **k))
    r = await signed_in.get(f"/hub/api/folders/project/{project.project_id}/tree")
    assert [e["path"] for e in r.json()["entries"]] == ["bin", "bin/tool.exe", "packages", "src", "src/app.js", "web"]
    assert not [p for p in opened if "node_modules" in p or ".git" in p]
    assert threads and threading.main_thread() not in threads                  # not on the event loop


async def test_the_panel_hears_only_of_changes(signed_in, project):
    put(project, "a.txt")
    url = f"/hub/api/folders/project/{project.project_id}/tree"
    first = (await signed_in.get(url)).json()
    assert first["root"] == project.sandbox_path and first["projectId"] == project.project_id and first["files"] == 1
    assert (await signed_in.get(url, params={"have": first["sig"]})).json() == {"same": True, "sig": first["sig"]}
    put(project, "b.txt")
    second = (await signed_in.get(url, params={"have": first["sig"]})).json()
    assert [e["path"] for e in second["entries"]] == ["a.txt", "b.txt"] and second["sig"] != first["sig"]


async def test_links_are_named_and_not_followed(signed_in, project, tmp_path):
    secret = tmp_path / "settings.json"
    secret.write_text('{"api_key": "needle"}')
    put(project, "src/a.txt", text="needle")
    (project.root / "data").symlink_to(tmp_path)
    (project.root / "key.json").symlink_to(secret)
    (project.root / "latest").symlink_to("src")
    found = project.tree()
    notes = {e["path"]: e["note"] for e in found.entries if "note" in e}
    assert notes == {"data": f"a link to {tmp_path}", "key.json": f"a link to {secret}", "latest": "a link to src"}
    assert "latest  (a link to src)" in await tool(F.list_files, project)
    assert await tool(F.search_files, project, pattern="needle") == "src/a.txt:1: needle"
    # and the history does not take a linked file's text in
    project.write("src/b.txt", "x")
    assert set(syncstore.manifest(project.project_id)) == {"src/a.txt", "src/b.txt"}


def test_a_folder_swapped_for_a_link_while_it_is_looked_through(project, tmp_path):
    """Code in the sandbox has the same uid and the same folder: it may put a link to the Hub's own files where a
    folder was, after the list of its parent was read."""
    (tmp_path / "hub.db").write_text("secret")
    put(project, "a/x.txt", "b/y.txt")
    seen = []
    for folder in project.folders():
        seen.append(folder.path)
        if folder.path == "":
            (project.root / "b" / "y.txt").unlink()
            (project.root / "b").rmdir()
            (project.root / "b").symlink_to(tmp_path)
    assert seen == ["", "a"]
    fd = os.open(project.root, walk.DIR_FLAGS)                       # a file swapped for one, and a pipe
    try:
        (project.root / "c").symlink_to(tmp_path / "hub.db")
        os.mkfifo(project.root / "d")
        assert walk.read(fd, "c", 100) is None and walk.read(fd, "d", 100) is None
    finally:
        os.close(fd)


async def test_a_name_that_is_not_utf8_breaks_nothing(signed_in, project):
    """An archive from an old Windows: the panel's list, every later write of the project and its ZIP ended in an
    error over one such name."""
    (project.root / os.fsdecode(b"Bl\xe5b\xe6r.txt")).write_text("sour")
    project.write("ok.txt", "x")
    assert set(syncstore.manifest(project.project_id)) == {"ok.txt"}
    r = await signed_in.get(f"/hub/api/folders/project/{project.project_id}/tree")
    entry = r.json()["entries"][0]
    assert r.status_code == 200 and entry["path"] == "Bl\ufffdb\ufffdr.txt" and "not UTF-8" in entry["note"]
    import io
    import zipfile
    z = await signed_in.get(f"/hub/api/folders/project/{project.project_id}/zip")
    names = zipfile.ZipFile(io.BytesIO(z.content))
    assert sorted(names.namelist()) == ["Bl\ufffdb\ufffdr.txt", "ok.txt"] and names.read("Bl\ufffdb\ufffdr.txt") == b"sour"


def test_a_folder_that_cannot_be_read_now_is_not_a_deleted_one(project, monkeypatch, tmp_path):
    put(project, "a/x.txt")
    project.write("b.txt", "b")
    assert set(syncstore.manifest(project.project_id)) == {"a/x.txt", "b.txt"}
    real = walk.open_dir

    def no_more(top, path):
        if path == "a":
            raise OSError(24, "Too many open files")
        return real(top, path)
    monkeypatch.setattr(walk, "open_dir", no_more)
    with pytest.raises(OSError, match="Too many"):
        project.checkin()
    monkeypatch.undo()
    assert set(syncstore.manifest(project.project_id)) == {"a/x.txt", "b.txt"}
    project.root.rename(tmp_path / "moved")                    # the folder itself a link: nothing is checked in
    project.root.symlink_to(tmp_path)
    assert syncstore.snapshot(project.project_id, project.root) is None


# ---------------------------------------------------------------- the tools' answers

async def test_list_files_says_what_it_left_out(project):
    put(project, "a/b/c/d/deep.py", "a/b/c/two.py", "top.py", "a/readme.md")
    text = await tool(F.list_files, project)
    assert text.splitlines()[1:] == ["a/", "  b/", "    c/  (2 inside, not shown)", "  readme.md  (1 B)", "top.py  (1 B)",
                                     "(Not everything is shown. For the rest: a path, a depth, or a pattern such as "
                                     "*.py.)"]
    assert "Not everything" not in await tool(F.list_files, project, depth=5)
    assert "deep.py" in await tool(F.list_files, project, depth=5)
    assert "deep.py" in await tool(F.list_files, project, path="a/b/c")
    by_glob = await tool(F.list_files, project, pattern="*.py")              # at any depth, by their paths
    assert by_glob.splitlines()[1:] == ["top.py  (1 B)", "a/b/c/two.py  (1 B)", "a/b/c/d/deep.py  (1 B)"]
    assert (await tool(F.list_files, project, pattern="*.py", depth=1)).splitlines()[1:] == ["top.py  (1 B)"]
    assert "no file matches *.ts (of 4 files)" in await tool(F.list_files, project, pattern="*.ts")
    assert await tool(F.list_files, project, path="top.py") == "top.py is a file (1 B), not a folder."
    res = await F.list_files(SimpleNamespace(workdir=project, state={}), {"path": "nope"})
    assert res.is_error and "does not exist" in res.text


async def test_no_matches_says_what_was_searched(project, monkeypatch):
    put(project, "src/a.ts", "src/b.cs", text="alpha\nbeta")
    (project.root / "pic.png").write_bytes(b"\x89PNG\0\0beta")
    (project.root / "big.log").write_text("beta\n" * 20)
    monkeypatch.setattr(F, "SEARCH_BYTES", 50)
    assert await tool(F.search_files, project, pattern="gamma", glob="*.ts") == "No matches for /gamma/ in 1 text files."
    text = await tool(F.search_files, project, pattern="gamma")
    assert text.splitlines() == ["No matches for /gamma/ in 2 text files.",
                                 "(not searched, too big - grep them in bash: big.log (100 B))"]
    assert "No file matches the glob *.py (of 4 files), so nothing was searched." in await tool(
        F.search_files, project, pattern="beta", glob="*.py")
    assert await tool(F.search_files, project, pattern="beta", path="src/a.ts") == "src/a.ts:2: beta"     # one file,
    put(project, "old.bak", ".hub/outputs/run.txt", text="beta")                 # also one that is never listed
    assert await tool(F.search_files, project, pattern="beta", path="old.bak") == "old.bak:1: beta"
    assert "run.txt:1: beta" in await tool(F.search_files, project, pattern="beta", path=".hub/outputs")
    assert (await tool(F.search_files, project, pattern="beta", glob="**/*.{ts,cs}")).count("beta") == 2
    res = await F.search_files(SimpleNamespace(workdir=project, state={}), {"pattern": "x", "path": "nope"})
    assert res.is_error and "does not exist" in res.text
    monkeypatch.setattr(F, "SEARCH_S", -1.0)
    assert "stopped after" in await tool(F.search_files, project, pattern="beta")


async def test_a_binary_or_endless_file_is_not_read_whole(project, monkeypatch, signed_in):
    (project.root / "film.mp4").write_bytes(b"\0" * 50)
    (project.root / "trace.log").write_text("line\n" * 30)
    monkeypatch.setattr(F, "MAX_READ_BYTES", 100)
    for name, words in (("film.mp4", "a binary file (50 B, video/mp4)"), ("trace.log", "150 B of text - too big")):
        res = await F.read_file(SimpleNamespace(workdir=project, state={}), {"path": name})
        assert res.is_error and words in res.text
    monkeypatch.setattr(store, "TEXT_LIMIT", 100)
    url = f"/hub/api/folders/project/{project.project_id}/file"
    film = (await signed_in.get(url, params={"path": "film.mp4"})).json()
    log = (await signed_in.get(url, params={"path": "trace.log"})).json()
    assert film["binary"] and film["text"] is None and film["size"] == 50
    assert not log["binary"] and log["text"] is None and log["size"] == 150              # too big to show, not binary
    asked = []
    read = store.Workdir.read_start
    monkeypatch.setattr(store.Workdir, "read_start", lambda self, rel, limit: asked.append(limit) or read(self, rel, limit))
    await signed_in.get(url, params={"path": "film.mp4"})
    assert asked == [101]


@pytest.mark.parametrize("path, pattern, hit", [
    ("main.py", "*.py", True), ("src/app/main.py", "*.py", True), ("src/main.py", "src/*.py", True),
    ("x/src/main.py", "src/*.py", True), ("src/app/main.py", "src/*.py", False), ("main.py", "**/*.py", True),
    ("src/app/main.py", "src/**/*.py", True), ("src/main.py", "src/**/*.py", True), ("src/a/b.ts", "src/**", True),
    ("src/a/b.ts", "src/", True), ("a.tsx", "*.{ts,tsx}", True), ("a.jsx", "*.{ts,tsx}", False),
    ("POUs/MAIN.TcPOU", "*.tcpou", True), ("a1.txt", "a[0-9].txt", True), ("ab.txt", "a[!0-9].txt", True),
    ("a1.txt", "a[!0-9].txt", False), ("a+b(1).txt", "a+b(1).txt", True), ("main.py", "./main.py", True),
    ("main.pyc", "*.py", False), ("a/b.py", "a?b.py", False), ("x[1", "x[1", True), ("src\\x.py", "nope", False),
])
def test_globs_as_people_write_them(path, pattern, hit):
    assert walk.matches(path, pattern) is hit


# ---------------------------------------------------------------- what may run

async def test_a_page_from_the_history_does_not_run_as_the_owner(signed_in, project):
    """An .html that is not all text (a NUL in it) came back as the page it is, with nothing to stop its scripts: opened
    by its link it made an API key with the owner's sign-in."""
    page = b"<!DOCTYPE html><script>fetch('/hub/api/keys', {method: 'POST'})</script>\0"
    for name, data in (("evil.html", page), ("evil.svg", b"<svg onload='x()'>\0"), ("doc.pdf", b"%PDF-1.4\0"),
                       ("ok.html", b"<p>hej</p>")):
        project.write(name, data)
    url = f"/hub/api/projects/{project.project_id}/rev-file"
    rev = syncstore.head(project.project_id)
    for name in ("evil.html", "evil.svg"):
        r = await signed_in.get(url, params={"path": name, "rev": rev})
        assert r.status_code == 200 and r.headers["content-security-policy"] == "sandbox"
        assert r.headers["x-content-type-options"] == "nosniff"
    r = await signed_in.get(url, params={"path": "doc.pdf", "rev": rev})         # the PDF viewer needs it off, as /raw
    assert "content-security-policy" not in r.headers and r.headers["x-content-type-options"] == "nosniff"
    assert (await signed_in.get(url, params={"path": "ok.html", "rev": rev})).json()["text"] == "<p>hej</p>"


async def test_every_file_a_chat_or_project_sends_is_harmless(signed_in, app):
    c = await new_chat(signed_in)
    folder = app.state.hub.env.workspace_dir / "chats" / str(c["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page.html").write_text("<script>x()</script>")
    r = await signed_in.get(f"/hub/api/folders/chat/{c['id']}/raw", params={"path": "page.html"})
    assert r.headers["content-security-policy"] == "sandbox" and r.headers["x-content-type-options"] == "nosniff"
