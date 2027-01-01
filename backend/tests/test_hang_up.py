"""A caller that hangs up while it waits for a whole (not streamed) answer: its place in the queue goes, or the answer
being written for it stops (0.132.1). Before, the card came to it in its turn and wrote an answer for nobody - up to
half an hour later - and an app that gave up and asked again stood in the queue twice. Against a real server: the
in-process test client cannot hang up."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
import uvicorn

from app import auth

from .mocks import PNG_1x1
from .test_people import add_person, until


@pytest.fixture
async def served(app):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="off",
                                           proxy_headers=False))
    task = asyncio.create_task(server.serve())
    await until(lambda: server.started)
    yield server.servers[0].sockets[0].getsockname()[1]
    server.should_exit = server.force_exit = True        # (a request nobody ended would keep it up)
    await task


async def ask(port: int, path: str, body: bytes, headers: dict) -> asyncio.StreamWriter:
    """Sends a request and leaves the connection open, without reading."""
    _, w = await asyncio.open_connection("127.0.0.1", port)
    head = {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json", "Content-Length": str(len(body)), **headers}
    w.write(f"POST {path} HTTP/1.1\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in head.items()).encode()
            + b"\r\n" + body)
    await w.drain()
    return w


MESSAGES = [{"role": "user", "content": "Hvad er klokken?"}]
BOUNDARY = "----hub"
FORM = (f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="prompt"\r\n\r\nblue\r\n--{BOUNDARY}\r\n'
        'Content-Disposition: form-data; name="image"; filename="a.png"\r\nContent-Type: image/png\r\n\r\n').encode() \
    + PNG_1x1 + f"\r\n--{BOUNDARY}--\r\n".encode()
CALLS = {
    "openai": ("/v1/chat/completions", json.dumps({"model": "qwen3.8-27b", "messages": MESSAGES}).encode(), {}),
    "ollama chat": ("/api/chat", json.dumps({"model": "qwen3.8-27b", "messages": MESSAGES, "stream": False}).encode(), {}),
    "ollama generate": ("/api/generate", json.dumps({"model": "qwen3.8-27b", "prompt": "Hej", "stream": False}).encode(),
                        {}),
    "anthropic": ("/v1/messages", json.dumps({"model": "qwen3.8-27b", "max_tokens": 50, "messages": MESSAGES}).encode(),
                  {}),
    "a picture": ("/v1/images/generations", json.dumps({"prompt": "a fox"}).encode(), {}),
    "a picture's change": ("/v1/images/edits", FORM, {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}),
}


@pytest.mark.parametrize("call", CALLS)
async def test_hung_up_while_it_waits_the_place_goes(app, served, api_key, call):
    hub = app.state.hub
    path, body, headers = CALLS[call]
    holding = [await hub.scheduler.acquire("web", "agent", hub.model_need("qwen3.8-27b"), "interactive", lease=True)
               for _ in range(2)]                                        # both of the model's slots
    w = await ask(served, path, body, {"Authorization": f"Bearer {api_key}", **headers})
    await until(lambda: len(hub.scheduler.pending) == 1)
    w.close()
    await until(lambda: not hub.scheduler.pending, 3)
    for t in holding:
        await t.release()
    await hub.scheduler.drain()


@pytest.mark.parametrize("call", [c for c in CALLS if "picture" not in c])
async def test_hung_up_while_it_is_answered_the_model_stops(app, served, api_key, fakes, call):
    hub = app.state.hub
    path, body, headers = CALLS[call]
    fakes.llama["replies"] = [{"content": "et langt svar", "delay": 30}]
    w = await ask(served, path, body, {"Authorization": f"Bearer {api_key}", **headers})
    await until(lambda: len(fakes.llama["requests"]) == 1)               # the model has it
    w.close()
    await until(lambda: not hub.scheduler.running, 3)


async def test_an_apps_question_too_and_two_given_up_do_not_keep_her_out(app, served, signed_in, fakes):
    """/hub/api/device/ask lets a person have two waiting at a time: two she gave up on kept her out for as long as
    the queue was long."""
    hub = app.state.hub
    await add_person(signed_in)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{served}") as phone:
        r = await phone.post("/hub/api/auth/login", json={"username": "maria", "password": "a long password 1"})
        assert r.status_code == 200, r.text
        cookie = {"Cookie": f"{auth.SESSION_COOKIE}={phone.cookies[auth.SESSION_COOKIE]}"}
        holding = [await hub.scheduler.acquire("web", "agent", hub.model_need("qwen3.8-27b"), "interactive", lease=True)
                   for _ in range(2)]
        body = json.dumps({"model": "qwen3.8-27b", "messages": MESSAGES}).encode()
        for _ in range(2):
            w = await ask(served, "/hub/api/device/ask", body, cookie)
            await until(lambda: len(hub.scheduler.pending) == 1)
            w.close()
            await until(lambda: not hub.scheduler.pending, 3)
        for t in holding:
            await t.release()
        r = await phone.post("/hub/api/device/ask", content=body)
        assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"]


async def test_one_who_stays_gets_the_answer_and_a_stopped_one_is_told(app, served, api_key, fakes):
    hub = app.state.hub
    auth_header = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{served}", headers=auth_header, timeout=20) as c:
        r = await c.post("/v1/chat/completions", json={"model": "qwen3.8-27b", "messages": MESSAGES})
        assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"]
        # Stop in the queue drawer, while the model answers: the caller hears so, and is not cut off without a word
        for path, body in (("/v1/chat/completions", {"messages": MESSAGES}), ("/api/chat", {"messages": MESSAGES, "stream": False}),
                           ("/v1/messages", {"messages": MESSAGES, "max_tokens": 9})):
            fakes.llama["replies"] = [{"content": "et langt svar", "delay": 30}]
            n = len(fakes.llama["requests"])
            asked = asyncio.create_task(c.post(path, json={"model": "qwen3.8-27b", **body}))
            await until(lambda: len(fakes.llama["requests"]) == n + 1)
            assert hub.scheduler.cancel(next(iter(hub.scheduler.running)))
            r = await asked
            assert r.status_code == 503 and "stopped" in json.dumps(r.json()), r.text
            await hub.scheduler.drain()
