"""The download queue (Settings -> Models): what came is checked (0.133.1, at the end), and
Cancel stops one model's files and the queue goes on (0.26.0: before,
cancelling the file being downloaded ended the queue, and the next model's files waited for ever - and an update
waiting for the Hub to be free with them)."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

import httpx
import pytest

from app.downloads import Downloads

CHUNK = 512 * 1024          # the queue reads 4 MiB at a time: a file of three of those


class Slow(httpx.AsyncByteStream):
    def __init__(self, chunks: int):
        self.chunks = chunks

    async def __aiter__(self):
        for _ in range(self.chunks):
            await asyncio.sleep(0.01)
            yield b"g" * CHUNK


class Catalog:
    def __init__(self, root: Path):
        self.root = root
        self.entries = {m: {"id": m, "files": [{"repo": f"acme/{m}", "path": f"{m}.gguf", "dest": f"llm/{m}.gguf",
                                                "size": 24 * CHUNK}]} for m in ("big", "small")}

    def get(self, group: str, entry_id: str):
        return self.entries.get(entry_id) if group == "llm" else None

    def path(self, f: dict) -> Path:
        return self.root / f["dest"]

    def pin(self, entry: dict, f: dict) -> dict:
        return getattr(self, "pins", {}).get(f["path"], {})


async def test_cancel_stops_one_model_and_the_queue_goes_on(tmp_path):
    asked = []

    async def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, headers={"content-length": str(24 * CHUNK)}, stream=Slow(24))
    cat = Catalog(tmp_path)
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    d.enqueue("big")
    d.enqueue("small")
    for _ in range(200):
        if d.state["llm/big.gguf"]["done"]:
            break
        await asyncio.sleep(0.01)
    d.cancel("big")
    for _ in range(500):
        if not d.snapshot()["active"]:
            break
        await asyncio.sleep(0.01)
    assert d.state["llm/big.gguf"]["status"] == "cancelled"
    assert d.state["llm/small.gguf"]["status"] == "done" and cat.path(cat.entries["small"]["files"][0]).is_file()
    # asked for again, it downloads (an earlier Cancel does not linger)
    d.enqueue("big")
    for _ in range(500):
        if not d.snapshot()["active"]:
            break
        await asyncio.sleep(0.01)
    assert d.state["llm/big.gguf"]["status"] == "done" and cat.path(cat.entries["big"]["files"][0]).is_file()


async def test_a_gated_file_says_what_to_do(tmp_path, monkeypatch):
    """0.61.0: FLUX.2 klein 9B's model file is gated on Hugging Face - 401 without HF_TOKEN, 403 when the token's
    account has not accepted the licence. The download fails with the steps to take, not a bare status code."""
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        return httpx.Response(401 if not request.headers.get("authorization") else 403)
    cat = Catalog(tmp_path)
    for token, wanted in ((None, "is gated: sign in on Hugging Face"), ("hf_x", "accept its licence at huggingface.co")):
        if token:
            monkeypatch.setenv("HF_TOKEN", token)
        else:
            monkeypatch.delenv("HF_TOKEN", raising=False)
        d = Downloads(cat, transport=httpx.MockTransport(handler))
        d.enqueue("big")
        for _ in range(300):
            if not d.snapshot()["active"]:
                break
            await asyncio.sleep(0.01)
        st = d.state["llm/big.gguf"]
        assert st["status"] == "failed" and wanted in st["error"] and "acme/big" in st["error"], st
        assert len(st["error"]) <= 300
    assert seen == [None, "Bearer hf_x"]
    from app.downloads import hf_login                       # a token Hugging Face does not take: 401 with a token
    assert "did not take the token" in hf_login("acme/big", 401) and len(hf_login("acme/big", 401)) <= 300


async def test_a_file_a_training_fetched_is_linked_not_downloaded(tmp_path):
    """0.63.0: FLUX.2 [klein] 9B uncensored's 16.4 GB text encoder is also what a training on klein 9B uncensored
    fetches into Hugging Face's cache. A copy there at exactly the file's size becomes the model's file by a hard link
    - one file on disk, no download; one of another size is not taken."""
    asked = []

    async def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, headers={"content-length": str(24 * CHUNK)}, stream=Slow(24))
    cat = Catalog(tmp_path)
    cached = tmp_path / "hf/hub/models--acme--big/snapshots/0a1b2c/big.gguf"
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b"g" * (24 * CHUNK))
    (tmp_path / "llm").mkdir()
    (tmp_path / "llm" / "big.gguf.part").write_bytes(b"g" * 10)             # a download begun before
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    d.enqueue("big")
    for _ in range(300):
        if not d.snapshot()["active"]:
            break
        await asyncio.sleep(0.01)
    dest = cat.path(cat.entries["big"]["files"][0])
    assert d.state["llm/big.gguf"]["status"] == "done" and asked == []
    assert dest.stat().st_ino == cached.stat().st_ino and dest.stat().st_nlink == 2
    assert not dest.with_name("big.gguf.part").exists() and d.state["llm/big.gguf"]["done"] == 24 * CHUNK

    other = tmp_path / "hf/hub/models--acme--small/snapshots/0a1b2c/small.gguf"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"g" * 100)                                         # not the file: downloaded as before
    d.enqueue("small")
    for _ in range(500):
        if not d.snapshot()["active"]:
            break
        await asyncio.sleep(0.01)
    small = cat.path(cat.entries["small"]["files"][0])
    assert asked == ["/acme/small/resolve/main/small.gguf"] and small.stat().st_nlink == 1


async def test_a_cached_file_in_hugging_faces_own_layout_is_linked_to_its_data(tmp_path):
    """0.63.0 (found by a review): a cache filled by Hugging Face's own tools keeps the data in blobs/ and a relative
    symlink in the snapshot. Linux hard-links a symlink itself, which in another folder points nowhere - the data is
    linked instead."""
    async def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("downloaded")
    cat = Catalog(tmp_path)
    repo = tmp_path / "hf/hub/models--acme--big"
    (repo / "blobs").mkdir(parents=True)
    (repo / "blobs" / "9f8e").write_bytes(b"g" * (24 * CHUNK))
    (repo / "snapshots/0a1b2c").mkdir(parents=True)
    (repo / "snapshots/0a1b2c/big.gguf").symlink_to("../../blobs/9f8e")
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    d.enqueue("big")
    for _ in range(300):
        if not d.snapshot()["active"]:
            break
        await asyncio.sleep(0.01)
    dest = cat.path(cat.entries["big"]["files"][0])
    assert d.state["llm/big.gguf"]["status"] == "done" and not dest.is_symlink()
    assert dest.stat().st_ino == (repo / "blobs" / "9f8e").stat().st_ino



class Record(dict):
    """A file's state that remembers every error it was given."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.errors: list[str] = []

    def __setitem__(self, key, value):
        if key == "error" and value:
            self.errors.append(value)
        super().__setitem__(key, value)


class Drops(httpx.AsyncByteStream):
    """`chunks` pieces, then the connection drops (as a long download over a slow line does now and then)."""
    def __init__(self, chunks: int, drop: bool):
        self.chunks, self.drop = chunks, drop

    async def __aiter__(self):
        for _ in range(self.chunks):
            yield b"g" * CHUNK
        if self.drop:
            raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")


def _state(cat, m="big") -> Record:
    f = cat.entries[m]["files"][0]
    return Record({"model": m, "dest": f["dest"], "status": "queued", "done": 0, "total": f["size"], "rate": 0,
                   "error": None})


async def test_a_long_download_with_many_drops_goes_on_while_bytes_come(tmp_path, monkeypatch):
    """0.115.5: Søren's Qwen4 table (11.5 GB at 1.4 MB/s). Eight interruptions in all used to end a download even
    when every try had fetched something; now only eight tries in a row without a byte do. And each error is shown
    with what went wrong."""
    import app.downloads as downloads

    async def no_pause(_s):
        return None
    monkeypatch.setattr(downloads, "_pause", no_pause)
    size = 96 * CHUNK                                      # 48 MiB: twelve tries of 4 MiB each
    asked = []

    async def handler(request: httpx.Request) -> httpx.Response:
        start = int((request.headers.get("range") or "bytes=0-")[6:].rstrip("-"))
        asked.append(start)
        left = (size - start) // CHUNK
        take = min(8, left)
        return httpx.Response(206 if start else 200, headers={"content-length": str(left * CHUNK)},
                              stream=Drops(take, drop=take < left))
    cat = Catalog(tmp_path)
    cat.entries["big"]["files"][0]["size"] = size
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    st = _state(cat)
    await d._download("big", cat.entries["big"]["files"][0], st)
    assert len(asked) == 12 and asked[:3] == [0, 8 * CHUNK, 16 * CHUNK]       # each try goes on where it was
    assert cat.path(cat.entries["big"]["files"][0]).stat().st_size == size and st["error"] is None
    assert st.errors[0] == ("RemoteProtocolError: peer closed connection without sending complete message body - "
                            "trying again")


async def test_eight_tries_in_a_row_without_a_byte_end_it(tmp_path, monkeypatch):
    import app.downloads as downloads

    async def no_pause(_s):
        return None
    monkeypatch.setattr(downloads, "_pause", no_pause)

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("The read operation timed out", request=request)
    cat = Catalog(tmp_path)
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    st = _state(cat)
    try:
        await d._download("big", cat.entries["big"]["files"][0], st)
    except RuntimeError as exc:
        assert str(exc) == "gave up: 8 tries in a row brought nothing (ReadTimeout: The read operation timed out)"
    else:
        raise AssertionError("it should have given up")
    assert st.errors[0] == "ReadTimeout: The read operation timed out - trying again (1 of 8 without a byte)"
    assert st.errors[-1].endswith("(7 of 8 without a byte)")


async def test_what_is_on_disk_counts_before_the_first_new_byte(tmp_path):
    """0.115.5: a download begun before (a .part) showed "0 B of 11.6 GB" until new bytes came."""
    cat = Catalog(tmp_path)
    part = cat.path(cat.entries["big"]["files"][0])
    part.parent.mkdir(parents=True)
    part.with_name(part.name + ".part").write_bytes(b"g" * (5 * CHUNK))

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(500)
    d = Downloads(cat, transport=httpx.MockTransport(handler))
    d.enqueue("big")
    assert d.state["llm/big.gguf"]["done"] == 5 * CHUNK        # queued: already counted
    for _ in range(100):
        if d.state["llm/big.gguf"]["status"] == "downloading":
            break
        await asyncio.sleep(0.01)
    assert d.state["llm/big.gguf"]["done"] == 5 * CHUNK        # asking Hugging Face: still counted
    d.cancel("big")
    d._task.cancel()


# ---------------------------------------------------------------- what came is the file it should be (0.133.1)

OLD, NEW = "a" * 40, "b" * 40
VERSIONS = {OLD: b"old" * 400_000, NEW: b"new" * 400_000}            # the same size, as a model trained again has


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class HuggingFace:
    """A repository with two commits, answering as the real one does: the file's commit and SHA-256 are on the redirect
    to its storage. main: the commit it is at; gone: commits that are not there any more; cut: how much of the next
    answer comes before the connection breaks; busy: how many answers are a 429."""

    def __init__(self):
        self.main, self.gone, self.cut, self.busy, self.asked = NEW, set(), None, 0, []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "cdn.test":
            data = VERSIONS[request.url.path.strip("/")]
            start = int((request.headers.get("range") or "bytes=0-")[6:].rstrip("-"))
            if start >= len(data):
                return httpx.Response(416)
            part, self.cut = data[start:start + self.cut] if self.cut else data[start:], None
            return httpx.Response(206 if start else 200, headers={"content-length": str(len(data) - start)},
                                  stream=Cut(part, len(part) < len(data) - start))
        rev = re.search(r"/resolve/(\w+)/", request.url.path)[1]
        self.asked.append(rev)
        if self.busy:
            self.busy -= 1
            return httpx.Response(429)
        rev = self.main if rev == "main" else rev
        if rev in self.gone:
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": f"https://cdn.test/{rev}", "x-repo-commit": rev,
                                            "x-linked-etag": f'"{sha(VERSIONS[rev])}"'})


class Cut(httpx.AsyncByteStream):
    def __init__(self, data: bytes, drop: bool):
        self.data, self.drop = data, drop

    async def __aiter__(self):
        yield self.data
        if self.drop:
            raise httpx.RemoteProtocolError("peer closed connection")


@pytest.fixture
def hf(tmp_path, monkeypatch):
    async def no_pause(_s):
        return None
    monkeypatch.setattr("app.downloads._pause", no_pause)
    hf = HuggingFace()
    hf.cat = Catalog(tmp_path)
    hf.file = hf.cat.entries["big"]["files"][0]
    hf.dest = hf.cat.path(hf.file)
    hf.part, hf.note = hf.dest.with_name("big.gguf.part"), hf.dest.with_name("big.gguf.part.json")

    async def get() -> dict:
        d = Downloads(hf.cat, transport=httpx.MockTransport(hf))
        d.enqueue("big")
        await asyncio.wait_for(d._task, 10)
        return d.state["llm/big.gguf"]
    hf.get = get
    return hf


async def test_a_listed_models_file_is_the_one_it_was_tried_with(hf):
    hf.cat.pins = {"big.gguf": {"rev": OLD, "sha256": sha(VERSIONS[OLD]), "size": len(VERSIONS[OLD])}}
    st = await hf.get()
    assert st["status"] == "done" and hf.dest.read_bytes() == VERSIONS[OLD] and set(hf.asked) == {OLD}
    assert st["checking"] is False and not hf.part.exists() and not hf.note.exists()


async def test_one_somebody_added_is_the_newest_and_checked_too(hf, monkeypatch):
    st = await hf.get()
    assert st["status"] == "done" and hf.dest.read_bytes() == VERSIONS[NEW] and hf.asked == ["main"]
    hf.dest.unlink()
    monkeypatch.setattr("app.downloads.sha256_of", lambda path: "0" * 64)           # damaged on its way
    st = await hf.get()
    assert st["status"] == "failed" and "SHA-256" in st["error"] and "Download it again" in st["error"]
    assert len(st["error"]) < 300 and not hf.dest.exists() and not hf.part.exists() and not hf.note.exists()


async def test_a_broken_off_download_goes_on_with_the_same_version(hf):
    hf.main, hf.cut = OLD, 500_000
    d = Downloads(hf.cat, transport=httpx.MockTransport(hf))
    real = hf.__call__

    async def then_gone(request):
        r = await real(request)
        hf.main = NEW                                               # changed on Hugging Face meanwhile
        return r
    d._transport = httpx.MockTransport(then_gone)
    d.enqueue("big")
    await asyncio.wait_for(d._task, 10)
    assert d.state["llm/big.gguf"]["status"] == "done" and hf.dest.read_bytes() == VERSIONS[OLD]
    assert hf.asked == ["main", OLD]
    # and after the Hub was started again in between
    hf.dest.unlink()
    hf.part.write_bytes(VERSIONS[OLD][:7])
    hf.note.write_text(json.dumps({"rev": OLD, "sha256": sha(VERSIONS[OLD])}))
    hf.asked.clear()
    assert (await hf.get())["status"] == "done" and hf.dest.read_bytes() == VERSIONS[OLD] and hf.asked == [OLD]


async def test_a_file_of_two_halves_is_not_used(hf):
    hf.dest.parent.mkdir(parents=True)
    hf.part.write_bytes(VERSIONS[OLD][:600_001])                    # begun before 0.133.1: nobody knows of which
    st = await hf.get()
    assert st["status"] == "failed" and "SHA-256" in st["error"] and not hf.dest.exists() and not hf.part.exists()
    assert (await hf.get())["status"] == "done" and hf.dest.read_bytes() == VERSIONS[NEW]


async def test_a_part_of_a_version_the_catalog_left_is_thrown_away(hf):
    hf.dest.parent.mkdir(parents=True)
    hf.part.write_bytes(VERSIONS[OLD][:600_001])
    hf.note.write_text(json.dumps({"rev": OLD, "sha256": sha(VERSIONS[OLD])}))
    hf.cat.pins = {"big.gguf": {"rev": NEW, "sha256": sha(VERSIONS[NEW])}}
    assert (await hf.get())["status"] == "done" and hf.dest.read_bytes() == VERSIONS[NEW]


async def test_a_commit_that_is_gone(hf):
    """A repository begun afresh: its old commits answer 404, and the same file is there under a new one."""
    hf.gone = {"c" * 40}
    hf.cat.pins = {"big.gguf": {"rev": "c" * 40, "sha256": sha(VERSIONS[NEW])}}
    assert (await hf.get())["status"] == "done" and hf.asked == ["c" * 40, "main"]
    hf.dest.unlink()
    hf.cat.pins = {"big.gguf": {"rev": "c" * 40, "sha256": sha(VERSIONS[OLD])}}     # not the same file
    st = await hf.get()
    assert st["status"] == "failed" and "the Hub needs an update" in st["error"] and not hf.dest.exists()


async def test_asked_too_often_is_tried_again(hf):
    hf.busy = 3
    assert (await hf.get())["status"] == "done" and len(hf.asked) == 4


async def test_a_trainings_copy_of_another_version_is_not_taken(hf):
    cached = hf.cat.root / "hf/hub/models--acme--big/snapshots/0a1b2c/big.gguf"
    cached.parent.mkdir(parents=True)
    cached.write_bytes(VERSIONS[OLD])
    hf.cat.pins = {"big.gguf": {"rev": NEW, "sha256": sha(VERSIONS[NEW]), "size": len(VERSIONS[NEW])}}
    assert (await hf.get())["status"] == "done"
    assert hf.dest.read_bytes() == VERSIONS[NEW] and cached.read_bytes() == VERSIONS[OLD]


def test_every_file_of_the_catalog_is_pinned():
    from app.catalog import BUNDLED, PINS, Catalog as Real
    pins = json.loads(PINS.read_text())["files"]
    cat = Real(Path("/nowhere"), Path("/nowhere/models.override.json"))
    n = 0
    for entries in json.loads(BUNDLED.read_text()).values():
        for e in entries if isinstance(entries, list) else []:
            for f in e["files"]:
                pin = cat.pin(e, f)
                assert pin, f"{e['id']}: {f['path']} has no pin - run tools/pin_models.py"
                assert re.fullmatch(r"[0-9a-f]{40}", pin["rev"]) and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"])
                assert not f.get("url") or f"/resolve/{pin['rev']}/" in f["url"]
                assert abs(pin["size"] - f["size"]) < max(1e6, 0.02 * pin["size"]), f["path"]
                n += 1
    assert n > 150 and len(pins) > 130
    assert cat.pin({"custom": True}, f) == {}                       # one somebody added: the newest


def test_the_installer_takes_the_same_files(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("hub_models", Path(__file__).resolve().parents[2] / "tools" / "models.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    f = m.load_catalog()["llm"][0]["files"][0]
    assert f"/resolve/{f['rev']}/" in m.file_url(f) and len(f["sha256"]) == 64

    class Answer:
        status, headers = 200, {"Content-Length": "5"}

        def __init__(self, data=b"wrong"):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            data, self.data = self.data, b""
            return data
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda req, timeout: Answer())
    f = {**f, "dest": "llm/x.gguf"}
    assert m.download(f, tmp_path) == "failed" and list((tmp_path / "llm").iterdir()) == []
    assert m.download({**f, "sha256": sha(b"wrong")}, tmp_path) == "ok" and (tmp_path / "llm" / "x.gguf").is_file()
