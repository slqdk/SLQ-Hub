#!/usr/bin/env python3
"""SLQ Hub's dialogue service (0.131.0): speech.cpp's `speech serve` with a dialogue model - Haru-4B, a model that
listens and speaks at the same time - on the card through Vulkan, for Talk's Haru mode. Standard library only.

The Hub's GPU queue decides when it runs: it hands this container the whole card (POST /load), and takes it back
(POST /unload) before anything else is loaded. This only starts and stops the server and says how it is; the Hub
talks to the server itself, on SERVE_PORT, over speech.cpp's /v1/dialogue WebSocket (docs/server.md there).

    GET  /health                       {"ok": true} - the container is up (no token)
    GET  /status                       {"state": idle|loading|ready|failed, "model", "error", "seconds": the load,
                                        "port", "version", "log": its last lines}
    POST /load {"model", "max_seconds", "device"}   start the server with the model (a .gguf under MODELS, as a
                                        path below it) and answer once it listens - or why it did not. The same
                                        model already listening: at once
    POST /unload                       stop it: the card is free when this answers

Every call but /health needs the Hub's token in X-Internal-Token. The server listens on all addresses: the Hub is in
another container. Not on a loopback address, speech serve has no page and loads nothing on its own (its page's
endpoints exist only there), and /v1/dialogue answers any Host. It has no authentication of its own; only the
"inner" network reaches it, which the VM's firewall keeps from everything outside (deploy/firewall), as it keeps
llama-server's ports in the llm container.
"""
from __future__ import annotations

import collections
import json
import os
import re
import shlex
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("DIALOGUE_PORT", "7400"))
SERVE_PORT = int(os.environ.get("DIALOGUE_SERVE_PORT", "7401"))
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
MODELS = Path(os.environ.get("DIALOGUE_MODELS", "/models/speechcpp")).resolve()
SPEECH = shlex.split(os.environ.get("DIALOGUE_SPEECH", "/opt/speech/speech"))
LOAD_TIMEOUT = float(os.environ.get("DIALOGUE_LOAD_TIMEOUT", "900"))    # a first read of 10.6 GB from a slow disk
STOP_GRACE = float(os.environ.get("DIALOGUE_STOP_GRACE", "10"))
MAX_SECONDS = 3600                     # Haru-4B's limit for one conversation
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

lock = threading.Lock()                # one load or unload at a time
lock_state = threading.Lock()          # the state and proc, between the pump's thread and the requests'
log_lines: collections.deque[str] = collections.deque(maxlen=400)
state: dict = {"state": "idle", "model": None, "error": "", "seconds": None, "started": None}
proc: subprocess.Popen | None = None


def version() -> str:
    """speech.cpp's own words for its release ("speech.cpp 0.12.0, C API 4.4")."""
    try:
        r = subprocess.run([*SPEECH, "--version"], capture_output=True, text=True, timeout=20, check=False)
        return (r.stdout or r.stderr).strip().splitlines()[0][:120]
    except (OSError, subprocess.SubprocessError, IndexError):
        return ""


VERSION = version()


def note(line: str) -> None:
    line = ANSI.sub("", line).rstrip()
    if line.strip():
        log_lines.append(line[:500])
        print(f"[speech] {line}", flush=True)


def _pump(p: subprocess.Popen) -> None:
    """The server's output (stderr and stdout together) into the log, line by line."""
    assert p.stdout is not None
    for raw in iter(p.stdout.readline, b""):
        note(raw.decode("utf-8", "replace"))
    code = p.wait()
    with lock_state:
        if proc is p and state["state"] in ("loading", "ready"):
            state.update(state="failed", error=_why(f"speech serve stopped (exit code {code})"))



def _why(fallback: str) -> str:
    """The last line of the log that names a failure (speech.cpp's "speech: out_of_memory (...): ..."), else the
    fallback."""
    for line in reversed(log_lines):
        low = line.lower()
        if "error" in low or "speech:" in low or "failed" in low or "out of" in low:
            return line.strip()[:400]
    return fallback


def model_path(rel: str) -> Path | None:
    """A model file named by the Hub, inside MODELS; None for anything else."""
    if not rel or not rel.endswith(".gguf") or rel.startswith("/") or ".." in Path(rel).parts:
        return None
    p = (MODELS / rel).resolve()
    return p if MODELS in p.parents and p.is_file() else None


def _listening(timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{SERVE_PORT}/health", timeout=timeout) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _stop() -> None:
    """Stop the server, if one runs: Ctrl-C as speech serve wants it, then harder. Holds `lock`."""
    global proc
    with lock_state:
        p, proc = proc, None
        state.update(state="idle", model=None, error="", seconds=None, started=None)
    if p is None or p.poll() is not None:
        return
    for sig, wait in ((signal.SIGINT, STOP_GRACE), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            return
        try:
            p.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def load(body: dict) -> tuple[int, dict]:
    global proc
    rel = str(body.get("model") or "")
    path = model_path(rel)
    if path is None:
        return 400, {"error": f"no model file {rel!r} under {MODELS}"}
    try:
        seconds = int(body.get("max_seconds") or MAX_SECONDS)
    except (TypeError, ValueError):
        return 400, {"error": "max_seconds is a number of seconds"}
    seconds = max(10, min(MAX_SECONDS, seconds))
    device = str(body.get("device") or "gpu")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", device):
        return 400, {"error": "device is a name such as gpu"}
    with lock:
        with lock_state:
            same = state["state"] == "ready" and state["model"] == rel and proc is not None and proc.poll() is None
        if same and _listening():
            return 200, {"ok": True, "state": "ready", "model": rel, "seconds": 0, "kept": True}
        _stop()
        log_lines.clear()
        cmd = [*SPEECH, "serve", str(path), "--host", "0.0.0.0", "--port", str(SERVE_PORT), "--device", device,
               "--max-seconds", str(seconds)]
        note("$ " + " ".join(shlex.quote(c) for c in cmd))
        t0 = time.monotonic()
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 start_new_session=True, env={**os.environ, "NO_COLOR": "1",
                                                              "SPEECH_NO_UPDATE_CHECK": "1"})
        except OSError as exc:
            with lock_state:
                state.update(state="failed", error=f"speech.cpp did not start: {exc}")
            return 500, {"error": state["error"], "log": list(log_lines)}
        with lock_state:
            proc = p
            state.update(state="loading", model=rel, error="", seconds=None, started=time.time())
        threading.Thread(target=_pump, args=(p,), daemon=True).start()
        while True:
            if p.poll() is not None:
                time.sleep(0.2)                       # the pump's last lines
                why = _why(f"speech serve stopped while it loaded the model (exit code {p.returncode})")
                _stop()
                with lock_state:
                    state.update(state="failed", error=why)
                return 500, {"error": why, "log": list(log_lines)[-40:]}
            if _listening(0.5):
                took = round(time.monotonic() - t0, 2)
                with lock_state:
                    state.update(state="ready", seconds=took)
                return 200, {"ok": True, "state": "ready", "model": rel, "seconds": took, "log": list(log_lines)[-20:]}
            if time.monotonic() - t0 > LOAD_TIMEOUT:
                _stop()
                with lock_state:
                    state.update(state="failed", error=f"the model was not loaded after {int(LOAD_TIMEOUT)} s")
                return 500, {"error": state["error"], "log": list(log_lines)[-40:]}
            time.sleep(0.25)


def unload() -> tuple[int, dict]:
    with lock:
        _stop()
    return 200, {"ok": True, "state": "idle"}


def status() -> dict:
    with lock_state:
        out = {k: state[k] for k in ("state", "model", "error", "seconds")}
        alive = proc is not None and proc.poll() is None
    if out["state"] == "ready" and not alive:
        out.update(state="failed", error=out["error"] or _why("speech serve is not running"))
    return {**out, "port": SERVE_PORT, "version": VERSION, "log": list(log_lines)[-60:]}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self) -> bool:
        if TOKEN and self.headers.get("X-Internal-Token") == TOKEN:
            return True
        self._send(401, {"error": "bad or missing X-Internal-Token" if TOKEN else "SUPERVISOR_TOKEN is not set"})
        return False

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}") if 0 < n < 100_000 else {}
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            return self._send(200, {"ok": True})
        if not self._allowed():
            return
        if self.path == "/status":
            return self._send(200, status())
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._allowed():
            return
        if self.path == "/load":
            return self._send(*load(self._body()))
        if self.path == "/unload":
            return self._send(*unload())
        self._send(404, {"error": "not found"})

    def log_message(self, fmt: str, *args) -> None:       # quiet: the Hub asks often
        pass


def main() -> None:
    def bye(*_):
        with lock:
            _stop()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, bye)
    print(f"dialogued: {VERSION or 'speech.cpp not found'}; models in {MODELS}; the server on port {SERVE_PORT}",
          flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
