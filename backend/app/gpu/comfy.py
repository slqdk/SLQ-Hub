"""Client for the headless ComfyUI in the `comfyui` container.

Only the scheduler's image and sound jobs call it; the scheduler has made
sure no LLM is on the card first.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from . import comfy_log

try:  # websockets >= 13
    from websockets.asyncio.client import connect as ws_connect
except ImportError:  # pragma: no cover
    ws_connect = None


log = logging.getLogger("hub.comfy")


class ComfyError(RuntimeError):
    pass


ProgressFn = Callable[[int, int, str | None], Awaitable[None] | None]


QUIET_S = 300                   # a ComfyUI that answers nothing for this long while a job runs is given up on
LOST = ("ComfyUI no longer has the job: it restarted, or the job was taken out of its queue, while the job ran")


def crashed(line: str) -> str:
    """0.115.3: what a job says when ComfyUI's own log shows it died under the job."""
    line = line if len(line) <= 300 else line[:297] + "..."
    return (f"ComfyUI crashed while it worked - its log says: \"{line}\". It starts again by itself, which can take "
            "a few minutes; then try again. The whole log: Settings -> System -> Logs -> ComfyUI.")
LOADERS = {"LoadImage": "image", "LoadImageMask": "image", "LoadAudio": "audio",   # node -> its file input
           "LoadVideo": "file"}
OUTPUT_KINDS = ("images", "audio", "3d")    # what saving nodes put in a job's history


def input_images(graph: dict) -> list[str]:
    """The files a graph loads from ComfyUI's input folder (pictures, sound)."""
    out = []
    for node in graph.values():
        if isinstance(node, dict) and node.get("class_type") in LOADERS:
            name = (node.get("inputs") or {}).get(LOADERS[node["class_type"]])
            if isinstance(name, str) and name:
                out.append(name)
    return out


class Comfy:
    def __init__(self, url: str, transport: httpx.AsyncBaseTransport | None = None, use_ws: bool = True,
                 files: Path | None = None, log: Path | None = None):
        self.url = url.rstrip("/")
        self.log = log                # ComfyUI's own log as its container writes it (0.115.3: a crash is seen there)
        self._transport = transport
        self.use_ws = use_ws and ws_connect is not None and transport is None
        self.files = files            # ComfyUI's input/ and output/ folders as mounted in the Hub (None: not mounted)
        self._object_info: dict | None = None
        self._object_info_at = 0.0

    def client(self, timeout: float = 30) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=timeout, transport=self._transport)

    async def _get(self, path: str, timeout: float = 30, **kw) -> httpx.Response:
        try:
            async with self.client(timeout) as c:
                r = await c.get(self.url + path, **kw)
        except httpx.HTTPError as exc:
            raise ComfyError(f"ComfyUI at {self.url} is not answering ({exc.__class__.__name__})") from exc
        if r.status_code >= 400:
            raise ComfyError(f"ComfyUI {path}: {r.status_code} {r.text[:300]}")
        return r

    async def system_stats(self) -> dict:
        return (await self._get("/system_stats", timeout=10)).json()

    async def object_info(self, max_age: float = 300) -> dict:
        """The nodes ComfyUI knows. A ComfyUI too busy to list them (it answered in time but this did not, in the
        test run of 2026-10-25) is not a reason to fail a job: the last list is used while there is one."""
        if self._object_info is None or time.monotonic() - self._object_info_at > max_age:
            try:
                self._object_info = (await self._get("/object_info", timeout=60)).json()
            except ComfyError:
                if self._object_info is None:
                    raise
                log.warning("ComfyUI did not list its nodes in time; using the list from before")
                return self._object_info
            self._object_info_at = time.monotonic()
        return self._object_info

    async def free(self) -> None:
        try:
            async with self.client(15) as c:
                await c.post(self.url + "/free", json={"unload_models": True, "free_memory": True})
        except httpx.HTTPError:
            pass        # not running = nothing on the card

    async def interrupt(self, prompt_id: str | None = None) -> None:
        try:
            async with self.client(10) as c:
                await c.post(self.url + "/interrupt", json={"prompt_id": prompt_id} if prompt_id else {})
        except httpx.HTTPError:
            pass

    async def clear_queue(self, prompt_id: str | None = None) -> None:
        """Take one waiting job (or all) out of ComfyUI's queue."""
        try:
            async with self.client(10) as c:
                await c.post(self.url + "/queue", json={"delete": [prompt_id]} if prompt_id else {"clear": True})
        except httpx.HTTPError:
            pass

    async def cancel(self, prompt_id: str) -> None:
        """A job the Hub has given up on does not go on in ComfyUI, holding the card: stopped if it runs, taken out
        of the queue if it waits. (In the test run of 2026-10-25 a video job kept ComfyUI busy after the Hub stopped
        waiting for it, and no chat model could load after it.)"""
        await self.interrupt(prompt_id)
        await self.clear_queue(prompt_id)

    async def upload_image(self, data: bytes, filename: str, mime: str = "image/png") -> str:
        """A file into ComfyUI's input folder - a picture, or sound for LoadAudio (ComfyUI takes both at
        /upload/image)."""
        try:
            async with self.client(300) as c:
                r = await c.post(self.url + "/upload/image", files={"image": (filename, data, mime)},
                                 data={"overwrite": "true", "type": "input"})
        except httpx.HTTPError as exc:
            raise ComfyError(f"upload to ComfyUI failed ({exc.__class__.__name__})") from exc
        if r.status_code >= 400:
            raise ComfyError(f"ComfyUI refused the upload: {r.status_code} {r.text[:300]}")
        body = r.json()
        return f"{body['subfolder']}/{body['name']}" if body.get("subfolder") else body["name"]

    async def queue(self, graph: dict, client_id: str) -> str:
        try:
            async with self.client(60) as c:
                r = await c.post(self.url + "/prompt", json={"prompt": graph, "client_id": client_id})
        except httpx.HTTPError as exc:
            raise ComfyError(f"ComfyUI is not answering ({exc.__class__.__name__})") from exc
        if r.status_code >= 400:
            raise ComfyError("ComfyUI refused the workflow: " + _describe_errors(r))
        return r.json()["prompt_id"]

    async def history(self, prompt_id: str) -> dict:
        return (await self._get(f"/history/{prompt_id}")).json().get(prompt_id) or {}

    async def view(self, filename: str, subfolder: str = "", kind: str = "output") -> bytes:
        return (await self._get("/view", timeout=120,
                                params={"filename": filename, "subfolder": subfolder, "type": kind})).content

    async def run(self, graph: dict, on_progress: ProgressFn | None = None, timeout: float = 1800) -> list[tuple[str, bytes]]:
        """Queue a workflow, wait for it, and return its output images."""
        return (await self.run_outputs(graph, on_progress, timeout))[0]

    async def run_outputs(self, graph: dict, on_progress: ProgressFn | None = None, timeout: float = 1800,
                          keep: bool = True) -> tuple[list[tuple[str, bytes]], dict[str, list[str]]]:
        """Like run(), plus the text outputs by node id (PreviewAny shows text). keep=False: ComfyUI keeps
        nothing of the job afterwards (forget())."""
        return await self.run_job(graph, on_progress, timeout, keep, kind="images")

    async def run_job(self, graph: dict, on_progress: ProgressFn | None = None, timeout: float = 1800,
                      keep: bool = True, kind: str = "images") -> tuple[list[tuple[str, bytes]], dict[str, list[str]]]:
        """Queue a workflow, wait for it, and return the files its saving nodes wrote - pictures (kind "images"),
        sound ("audio") or video ("video": SaveVideo reports its file among "images", marked animated) - with
        the text outputs by node id."""
        client_id = uuid.uuid4().hex
        prompt_id: str | None = None
        hist: dict | None = None
        queued: dict = {}                       # the prompt id as soon as ComfyUI has the job
        try:
            if self.use_ws:
                prompt_id = await self._run_ws(graph, client_id, on_progress, timeout, queued)
            else:
                mark = self._log_mark()
                prompt_id = queued["id"] = await self.queue(graph, client_id)
                await self._poll(prompt_id, timeout, mark=mark)
            hist = await self.history(prompt_id)
            status = hist.get("status") or {}
            if status.get("status_str") == "error":
                raise ComfyError("ComfyUI reported an error: " + _status_message(status))
            files: list[tuple[str, bytes]] = []
            texts: dict[str, list[str]] = {}
            for node_id, out in (hist.get("outputs") or {}).items():
                if isinstance(out.get("text"), list):
                    texts[str(node_id)] = [str(t) for t in out["text"]]
                if kind == "video" and not out.get("animated"):
                    continue
                for item in out.get("images" if kind == "video" else kind) or []:
                    if item.get("type") not in (None, "output"):
                        continue
                    data = await self.view(item["filename"], item.get("subfolder", ""), item.get("type", "output"))
                    files.append((item["filename"], data))
            if not files:
                raise ComfyError({"images": "the workflow finished without an output image",
                                  "video": "the workflow finished without a video"}.get(kind,
                                                                                         "the workflow finished without a sound file"))
            return files, texts
        except BaseException:
            # Stopped, failed or given up on: whatever ComfyUI still does with the job, it stops doing.
            if queued.get("id"):
                await asyncio.shield(self.cancel(queued["id"]))
            raise
        finally:
            if not keep:
                await asyncio.shield(self.forget(graph, prompt_id or queued.get("id"), hist))

    async def run_any(self, graph: dict, on_progress: ProgressFn | None = None, timeout: float = 3600,
                      keep: bool = True) -> tuple[list[dict], dict[str, list[str]]]:
        """Queue any workflow (0.67.0: the Workflows page, picture to 3D) and return every file its nodes saved:
        [{"kind": "image" | "video" | "audio" | "3d", "name", "data", "node"}], with the text outputs by node id.
        Previews (ComfyUI's temp folder) count only when nothing was saved - many workflows end in a preview."""
        client_id = uuid.uuid4().hex
        prompt_id: str | None = None
        hist: dict | None = None
        queued: dict = {}
        try:
            if self.use_ws:
                prompt_id = await self._run_ws(graph, client_id, on_progress, timeout, queued)
            else:
                mark = self._log_mark()
                prompt_id = queued["id"] = await self.queue(graph, client_id)
                await self._poll(prompt_id, timeout, mark=mark)
            hist = await self.history(prompt_id)
            status = hist.get("status") or {}
            if status.get("status_str") == "error":
                raise ComfyError("ComfyUI reported an error: " + _status_message(status))
            found: list[tuple[str, str, dict]] = []
            texts: dict[str, list[str]] = {}
            for node_id, out in (hist.get("outputs") or {}).items():
                if isinstance(out.get("text"), list):
                    texts[str(node_id)] = [str(t) for t in out["text"]]
                animated = any(bool(a) for a in out.get("animated") or [])
                for key in ("images", "audio", "3d", "video", "gifs"):
                    for item in out.get(key) or []:
                        if not isinstance(item, dict) or not item.get("filename"):
                            continue
                        kind = {"images": "video" if animated else "image", "gifs": "video"}.get(key, key)
                        found.append((str(node_id), kind, item))
            saved = [f for f in found if (f[2].get("type") or "output") == "output"]
            items = []
            for node_id, kind, item in saved or [f for f in found if f[2].get("type") == "temp"]:
                data = await self.view(item["filename"], item.get("subfolder", ""), item.get("type") or "output")
                items.append({"kind": kind, "name": item["filename"], "data": data, "node": node_id})
            return items, texts
        except BaseException:
            if queued.get("id"):
                await asyncio.shield(self.cancel(queued["id"]))
            raise
        finally:
            if not keep:
                await asyncio.shield(self.forget(graph, prompt_id or queued.get("id"), hist))

    async def forget(self, graph: dict, prompt_id: str | None, hist: dict | None = None) -> None:
        """Delete what ComfyUI keeps of a job: its history entry (the prompt and file names, in memory) and, with
        its folders mounted here, the pictures and sound the job saved and the files it loaded. Best effort."""
        files: list[tuple[str, str, str]] = [("input", "", name) for name in input_images(graph)]
        if prompt_id:
            if hist is None:
                try:
                    hist = await self.history(prompt_id)
                except ComfyError:
                    hist = None
            for out in ((hist or {}).get("outputs") or {}).values():
                for kind in OUTPUT_KINDS:
                    for item in out.get(kind) or []:
                        files.append((item.get("type") or "output", item.get("subfolder") or "",
                                      item.get("filename") or ""))
            try:
                async with self.client(10) as c:
                    await c.post(self.url + "/history", json={"delete": [prompt_id]})
            except httpx.HTTPError:
                pass
        self.delete_files(files)

    def delete_files(self, files: list[tuple[str, str, str]]) -> None:
        """(kind input/output, subfolder, name) - when ComfyUI's folders are mounted here."""
        if self.files is None:
            return
        for kind, sub, name in files:
            if kind not in ("input", "output") or not name:
                continue
            base = (self.files / kind).resolve()
            p = (base / sub / name).resolve()
            if base not in p.parents:
                continue
            try:
                p.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                log.warning("could not delete ComfyUI's %s/%s: %s", kind, name, exc)

    def _log_mark(self) -> tuple[int, int] | None:
        return comfy_log.mark(self.log) if self.log is not None else None

    async def _crash(self, mark: tuple[int, int] | None) -> str | None:
        """0.115.3: ComfyUI's log, since the job was queued, says it died - asked while it does not answer. A
        dying ComfyUI can keep its socket open and silent for minutes (seven on 2026-12-04): its log has the
        reason within a second."""
        if mark is None or self.log is None:
            return None
        try:
            return await asyncio.to_thread(comfy_log.crash_since, self.log, mark)
        except OSError:
            return None

    async def _poll(self, prompt_id: str, timeout: float, quiet: float = QUIET_S,
                    mark: tuple[int, int] | None = None) -> None:
        """Until the job ends. A ComfyUI that does not answer for a while (loading a large model) is asked again;
        one that has not answered for `quiet` seconds is given up on, one whose log says it died (since `mark`)
        at once, and a job it no longer has (it restarted) ends at once."""
        deadline = time.monotonic() + timeout
        answered = time.monotonic()
        looked = 0.0
        while time.monotonic() < deadline:
            try:
                hist = await self.history(prompt_id)
            except ComfyError as exc:
                crash = await self._crash(mark)
                if crash:
                    raise ComfyError(crashed(crash)) from exc
                if time.monotonic() - answered > quiet:
                    raise ComfyError(f"ComfyUI has not answered for {int(quiet)} s ({exc})") from exc
                log.info("ComfyUI did not answer while job %s runs (%s); waiting on", prompt_id, exc)
                await asyncio.sleep(2.0)
                continue
            answered = time.monotonic()
            status = hist.get("status") or {}
            if status.get("completed") or status.get("status_str") in ("success", "error"):
                return
            if not hist and time.monotonic() - looked > 10:
                looked = time.monotonic()
                if await self._lost(prompt_id):
                    raise ComfyError(LOST)
            await asyncio.sleep(1.0)
        raise ComfyError(f"the ComfyUI job did not finish within {int(timeout)} s")

    async def _lost(self, prompt_id: str) -> bool:
        """Neither in ComfyUI's history nor in its queue: it restarted (its history and queue are in memory), or
        the job was deleted. False when that cannot be told."""
        try:
            q = (await self._get("/queue", timeout=10)).json()
        except (ComfyError, ValueError):
            return False
        waiting = {item[1] for key in ("queue_running", "queue_pending") for item in q.get(key) or []
                   if isinstance(item, list) and len(item) > 1}
        if prompt_id in waiting:
            return False
        try:
            return not await self.history(prompt_id)         # not just finished between the two questions
        except ComfyError:
            return False

    async def _run_ws(self, graph: dict, client_id: str, on_progress: ProgressFn | None, timeout: float,
                      queued: dict | None = None) -> str:
        queued = queued if queued is not None else {}
        mark = self._log_mark()
        ws_url = self.url.replace("http://", "ws://").replace("https://", "wss://") + f"/ws?clientId={client_id}"
        try:
            # No keepalive pings. In the second test run the socket closed during a 14B video job, 162 s after
            # its last message, and the Hub gave the job up - ComfyUI's log shows it going on for almost five
            # minutes more, loading its second expert, too busy to answer pings. A ComfyUI that stops closes the
            # connection itself; a closed or quiet one is asked about the job (one that restarted no longer has it:
            # that ends it).
            ws = await ws_connect(ws_url, max_size=64 * 1024 * 1024, open_timeout=10, ping_interval=None)
        except Exception:                       # no websocket: poll instead
            prompt_id = queued["id"] = await self.queue(graph, client_id)
            await self._poll(prompt_id, timeout, mark=mark)
            return prompt_id
        async with ws:
            prompt_id = queued["id"] = await self.queue(graph, client_id)
            deadline = time.monotonic() + timeout
            heard = time.monotonic()                        # the last word from ComfyUI: a message or an answer
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise ComfyError(f"the ComfyUI job did not finish within {int(timeout)} s")
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=min(left, 30))
                except asyncio.TimeoutError:
                    try:
                        hist = await self.history(prompt_id)   # missed the end?
                    except ComfyError as exc:              # busy (loading a model): the socket is still open
                        crash = await self._crash(mark)    # - or dying, its socket open (0.115.3)
                        if crash:
                            raise ComfyError(crashed(crash)) from exc
                        if time.monotonic() - heard > QUIET_S:
                            raise ComfyError(f"ComfyUI has not answered for {QUIET_S} s ({exc})") from exc
                        log.info("ComfyUI did not answer while job %s runs (%s); waiting on", prompt_id, exc)
                        continue
                    heard = time.monotonic()
                    if (hist.get("status") or {}).get("completed"):
                        return prompt_id
                    if not hist and await self._lost(prompt_id):
                        raise ComfyError(LOST)
                    continue
                except Exception as exc:                    # the socket closed: follow the job by asking instead
                    log.warning("ComfyUI's websocket closed while job %s runs (%s: %s); asking about the job instead",
                                prompt_id, exc.__class__.__name__, exc)
                    await self._poll(prompt_id, max(1.0, deadline - time.monotonic()), mark=mark)
                    return prompt_id
                heard = time.monotonic()
                if isinstance(msg, bytes):
                    continue                                    # preview frames
                try:
                    ev = json.loads(msg)
                except ValueError:
                    continue
                kind, data = ev.get("type"), ev.get("data") or {}
                if data.get("prompt_id") not in (None, prompt_id):
                    continue
                if kind == "progress" and on_progress:
                    res = on_progress(int(data.get("value", 0)), int(data.get("max", 0)), data.get("node"))
                    if asyncio.iscoroutine(res):
                        await res
                elif kind == "execution_error":
                    raise ComfyError(f"{data.get('node_type', 'a node')} failed: "
                                     f"{data.get('exception_message', '').strip()[:500]}")
                elif kind == "execution_interrupted":
                    raise ComfyError("the ComfyUI job was interrupted")
                elif kind == "execution_success" and data.get("prompt_id") == prompt_id:
                    return prompt_id
                elif kind == "executing" and data.get("node") is None and data.get("prompt_id") == prompt_id:
                    return prompt_id


def _describe_errors(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return f"{r.status_code} {r.text[:300]}"
    parts = []
    err = body.get("error")
    if isinstance(err, dict):
        parts.append(err.get("message") or "")
        if err.get("details"):
            parts.append(str(err["details"]))
    elif err:
        parts.append(str(err))
    for node_id, ne in (body.get("node_errors") or {}).items():
        for e in ne.get("errors") or []:
            parts.append(f"node {node_id} ({ne.get('class_type')}): {e.get('message')} {e.get('details', '')}")
    return "; ".join(p for p in parts if p)[:1500] or str(r.status_code)


def _status_message(status: dict) -> str:
    for kind, data in status.get("messages") or []:
        if kind == "execution_error":
            return f"{data.get('node_type')}: {data.get('exception_message', '')}"[:500]
    return status.get("status_str") or "unknown"
