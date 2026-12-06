"""Talk with Haru (0.131.0): a voice conversation with Haru-4B - the GPU queue gives the dialogue container the card,
the Hub relays the page's microphone to speech.cpp's /v1/dialogue (tests/mocks.py FakeHaru: a real WebSocket server)
and Haru's frames and text back, hears the user's side with Talk's ear (the fake speech service), and keeps both sides
in the chat as one message, which the chat's model reads as a transcript. The dialogue container's supervisor
(services/dialogue/dialogued.py) is tested on its own with a stand-in for speech.cpp."""
from __future__ import annotations

import importlib.util
import io
import json
import math
import socket
import struct
import sys
import wave
from pathlib import Path

import warnings

import pytest

with warnings.catch_warnings():               # Starlette would have httpx2 for its TestClient (WebSockets): a warning only
    warnings.simplefilter("ignore")
    from starlette.testclient import TestClient

from app.agent.context import dialogue_text, to_model_messages
from app.audio.haru import CARD, Ear, HaruLines, clean_card, transcript
from app.chats import store as chats

from .mocks import FakeHaru
from .test_agent import finish, say
from .test_audio import install

ROOT = Path(__file__).resolve().parents[2]
REV = "fc026182f7bbfaa0400b2d44358a5e9e327b957f"
F16 = f"sakasegawa--Haru-4B-GGUF/{REV}/Haru-4B-F16.gguf"


def pcm(seconds: float, amp: float = 0.001, hz: float = 300) -> bytes:
    n = int(24000 * seconds)
    return b"".join(struct.pack("<h", int(32767 * amp * math.sin(2 * math.pi * hz * i / 24000))) for i in range(n))


def pieces(data: bytes, size: int = 1920):
    for i in range(0, len(data), size):
        yield data[i:i + size]


@pytest.fixture
def haru(app):
    state: dict = {}
    server = FakeHaru(state)
    app.state.hub.backend.dialogue.ws_url = server.start()
    yield state
    server.stop()


def signed_client(app) -> TestClient:
    client = TestClient(app)
    r = client.post("/hub/api/auth/login", json={"username": "soren", "password": "correct horse battery"})
    assert r.status_code == 200, r.text
    return client


def until(ws, kind: str) -> tuple[dict, list[dict], int]:
    """Messages until one of `kind`: (it, the text messages before it, binary frames meanwhile)."""
    seen, frames = [], 0
    while True:
        m = ws.receive()
        if m.get("bytes") is not None:
            frames += 1
            continue
        d = json.loads(m["text"])
        if d["type"] == kind:
            return d, seen, frames
        seen.append(d)


# ---------------------------------------------------------------- the catalog and Talk's status

async def test_haru_is_in_the_catalog_and_talk_says_when_it_is_there(signed_in, app):
    r = await signed_in.get("/hub/api/models")
    audio = {m["id"]: m for m in r.json()["audio"]}
    f16, q8 = audio["haru-4b-f16"], audio["haru-4b-q8"]
    assert f16["engine"] == q8["engine"] == "dialogue" and f16["abilities"] == ["dialogue"]
    # speech.cpp's own layout, at the revision speech.cpp 0.12.0 fetches - the files the haru test left on the VM
    assert f16["files"][0]["dest"] == f"speechcpp/{F16}" and f16["files"][0]["size"] == 10561406688
    assert q8["files"][0]["dest"].endswith(f"{REV}/Haru-4B-Q8_0.gguf") and q8["files"][0]["size"] == 6623102720
    assert all(f["url"].startswith(f"https://huggingface.co/sakasegawa/Haru-4B-GGUF/resolve/{REV}/")
               for m in (f16, q8) for f in m["files"])
    s = (await signed_in.get("/hub/api/talk")).json()["haru"]
    assert s["ready"] is False and "download it" in s["missing"] and s["card"] == CARD
    assert [m["id"] for m in s["models"]] == ["haru-4b-f16", "haru-4b-q8"]
    install(app, "haru-4b-q8")
    s = (await signed_in.get("/hub/api/talk")).json()["haru"]
    assert s["ready"] is True and s["missing"] == "" and [m["installed"] for m in s["models"]] == [False, True]


# ---------------------------------------------------------------- a conversation

def test_a_conversation_with_haru_is_relayed_and_kept_in_the_chat(app, fakes, haru):
    install(app, "haru-4b-f16", "moonshine-streaming-small")
    hub = app.state.hub
    chat = chats.create_chat()
    client = signed_client(app)
    with client.websocket_connect("/hub/api/talk/haru") as ws:
        ws.send_json({"type": "start", "chat_id": chat["id"], "model": "haru-4b-f16",
                      "card": {"persona": "x" * 900, "gender": "robot", "situation": "  On a   walk. "}})
        started, before, _ = until(ws, "started")
        assert all(m["type"] == "waiting" for m in before)
        assert started == {"type": "started", "sample_rate": 24000, "frame_samples": 3200, "max_seconds": 1800,
                           "model": "Haru-4B F16 (Talk with Haru, English)", "name": "Haru", "heard": True}
        # the GPU queue gave the dialogue container the card, with the model's path under models/speechcpp
        assert fakes.dialogue["loads"] == [{"model": F16, "max_seconds": 1800, "device": "gpu"}]
        assert set(fakes.dialogue["tokens"]) == {"tok"}
        assert hub.scheduler.current == "dialogue:haru-4b-f16"
        assert [j["label"] for j in hub.scheduler.snapshot()["running"]] == [
            "Talk with Haru (Haru-4B F16 (Talk with Haru, English))"]
        # half a second of the room, a second of speech, a second and a half of the room: 22 frames heard
        audio = pcm(0.5) + pcm(1.0, amp=0.3) + pcm(1.5)
        for piece in pieces(audio):
            ws.send_bytes(piece)
        texts, heard, frames = [], [], 0
        while frames < 23:                       # the card's first frame, and one for each frame heard
            m = ws.receive()
            if m.get("bytes") is not None:
                assert len(m["bytes"]) == 6400
                frames += 1
                continue
            d = json.loads(m["text"])
            (texts if d["type"] == "text" else heard).append(d)
        # 0.131.1: the hang-up says what the page did with Haru's sound (chat 369 heard none)
        ws.send_json({"type": "hang_up", "agent": "Mozilla/5.0 (Linux; Android 16) Chrome/143.0" + "x" * 300,
                      "sound": {"framesIn": 23, "played": 23, "dropped": 0, "late": 1, "peakDb": -18.04,
                                "lastDb": -30, "state": "running", "states": ["running"], "rate": 48000,
                                "outputLatency": 0.0421, "evil": "<script>", "played_extra": [1]}})
        ended, more, _ = until(ws, "ended")
        saved, last, _ = until(ws, "saved")
        heard += [m for m in more + last if m["type"] == "heard"]
    assert [t["text"] for t in texts] == ["Hi", " there,", " how are you?"]
    assert [(h["type"], h["text"], h["who"]) for h in heard] == [("heard", "hello there", "user")]
    assert heard[0]["at"] == 0.5                              # where the voice began
    assert ended["why"] == "hung up" and ended["seconds"] >= 0
    assert saved["lines"] == 3 and isinstance(saved["message_id"], int)
    # what Haru was told: the card in English, the user's name as the other's, the persona cut to its 400
    start = haru["starts"][0]
    assert {k: start[k] for k in ("type", "sample_rate", "language", "max_seconds", "speak_first")} == {
        "type": "start", "sample_rate": 24000, "language": "en", "max_seconds": 1800, "speak_first": True}
    assert start["name"] == "Haru" and start["gender"] == "female" and start["other_name"] == "Soren"
    assert start["persona"] == "x" * 400 and start["situation"] == "On a walk."
    assert start["relationship"] == CARD["relationship"]
    assert haru["bytes"] == len(audio)
    # the ear heard the speech as a 24 kHz WAV
    sent = fakes.speech["heard"]
    assert len(sent) == 1 and sent[0]["model"]["key"] == "moonshine-streaming-small"
    import base64
    with wave.open(io.BytesIO(base64.b64decode(sent[0]["audio"]))) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
        assert 1.3 < w.getnframes() / 24000 < 2.4                 # 0.4 s before, the second, 0.8 s after
    # the chat keeps both sides as one message of the user's
    rows = chats.messages(chat["id"])
    assert len(rows) == 1 and rows[0]["id"] == saved["message_id"] and rows[0]["role"] == "user"
    block = rows[0]["content"][0]
    assert {k: block[k] for k in ("type", "with", "model_id", "heard", "ended")} == {
        "type": "dialogue", "with": "Haru", "model_id": "haru-4b-f16", "heard": True, "ended": "hung up"}
    assert [(ln["who"], ln["text"]) for ln in block["lines"]] == [
        ("haru", "Hi there,"), ("user", "hello there"), ("haru", "how are you?")]
    assert block["lines"][2]["at"] == round(20 * 3200 / 24000, 2)
    assert block["frames"] == block["sent"] == 23
    assert block["page"] == {"framesIn": 23, "played": 23, "dropped": 0, "late": 1, "rate": 48000, "peakDb": -18.0,
                             "lastDb": -30.0, "outputLatency": 0.042, "state": "running", "states": ["running"],
                             "agent": ("Mozilla/5.0 (Linux; Android 16) Chrome/143.0" + "x" * 300)[:200]}
    assert chats.get_chat(chat["id"])["title"] == "Talk with Haru"
    # the card is free for the next job (Haru stays loaded until something else needs it)
    assert hub.scheduler.snapshot()["running"] == [] and hub.scheduler.current == "dialogue:haru-4b-f16"


def test_haru_is_loaded_again_when_its_container_lost_it(app, fakes, haru):
    """Its container restarted (the haru test stops it): the queue thinks Haru is on the card, the supervisor says
    it is not - the next conversation loads it again instead of failing."""
    install(app, "haru-4b-f16")
    chat = chats.create_chat()
    client = signed_client(app)
    for n in (1, 2):
        with client.websocket_connect("/hub/api/talk/haru") as ws:
            ws.send_json({"type": "start", "chat_id": chat["id"], "model": "haru-4b-f16"})
            until(ws, "started")
            ws.send_json({"type": "hang_up"})
            saved, _, _ = until(ws, "saved")
            assert saved["lines"] == 1                         # Haru's "Hi"
        assert len(fakes.dialogue["loads"]) == 1               # the second found it there
    fakes.dialogue.update(state="idle", model=None)            # the container restarted
    with client.websocket_connect("/hub/api/talk/haru") as ws:
        ws.send_json({"type": "start", "chat_id": chat["id"], "model": "haru-4b-f16"})
        until(ws, "started")
        ws.send_json({"type": "hang_up"})
        until(ws, "saved")
    assert len(fakes.dialogue["loads"]) == 2


def test_hanging_up_while_haru_is_loaded(app, fakes, haru):
    install(app, "haru-4b-f16")
    chat = chats.create_chat()
    client = signed_client(app)
    fakes.dialogue["hold"] = True
    with client.websocket_connect("/hub/api/talk/haru") as ws:
        ws.send_json({"type": "start", "chat_id": chat["id"]})        # the first downloaded model
        m = ws.receive_json()
        while not m.get("loading"):
            m = ws.receive_json()
        assert m == {"type": "waiting", "position": 0, "loading": True, "busy": []}      # next, being loaded
        ws.send_json({"type": "hang_up"})
        assert ws.receive_json() == {"type": "ended", "why": "hung up", "seconds": 0}
    fakes.dialogue["hold"] = False
    assert haru["starts"] == [] and chats.messages(chat["id"]) == []
    assert app.state.hub.scheduler.snapshot()["pending"] == []


def test_what_goes_wrong_is_said(app, fakes, haru):
    install(app, "haru-4b-f16")
    chat = chats.create_chat()
    client = signed_client(app)

    def first_error(start: dict) -> str:
        with client.websocket_connect("/hub/api/talk/haru") as ws:
            ws.send_json(start)
            err, _, _ = until(ws, "error")
            return err["message"]
    assert first_error({"type": "start", "chat_id": 999}) == "There is no such chat."
    fakes.dialogue["fail"] = "speech: out_of_memory (Vulkan0): not enough device memory"
    assert first_error({"type": "start", "chat_id": chat["id"]}) == (
        "Haru could not be loaded onto the card: could not load dialogue:haru-4b-f16: speech: out_of_memory "
        "(Vulkan0): not enough device memory")
    fakes.dialogue["fail"] = ""
    haru["refuse"] = "persona is too long"
    assert first_error({"type": "start", "chat_id": chat["id"]}) == "Haru did not start: persona is too long"
    assert chats.messages(chat["id"]) == []
    # without Haru's files
    (app.state.hub.env.models_dir / "speechcpp" / F16).unlink()
    assert first_error({"type": "start", "chat_id": chat["id"]}).startswith("Talk with Haru needs Haru-4B")


def test_a_conversation_that_reaches_its_limit_is_kept(app, fakes, haru):
    install(app, "haru-4b-f16")                       # no ear: Haru's side only
    chat = chats.create_chat()
    client = signed_client(app)
    haru["max_frames"] = 8
    with client.websocket_connect("/hub/api/talk/haru") as ws:
        ws.send_json({"type": "start", "chat_id": chat["id"]})
        started, _, _ = until(ws, "started")
        assert started["heard"] is False
        for piece in pieces(pcm(2.0, amp=0.3)):
            ws.send_bytes(piece)
        ended, _, frames = until(ws, "ended")
        saved, _, _ = until(ws, "saved")
    assert frames == 8 and ended["why"] == "the 30 minutes a conversation may last"
    block = chats.messages(chat["id"])[0]["content"][0]
    assert block["heard"] is False and [ln["who"] for ln in block["lines"]] == ["haru"]
    assert fakes.speech.get("heard") is None


def test_only_the_signed_in_owner_from_the_hubs_own_page(app, haru):
    install(app, "haru-4b-f16")
    client = TestClient(app)
    with client.websocket_connect("/hub/api/talk/haru") as ws:
        assert ws.receive_json() == {"type": "error", "message": "Sign in to the Hub first."}
    client = signed_client(app)
    with pytest.raises(Exception):                         # another site's page: refused before it is answered
        with client.websocket_connect("/hub/api/talk/haru", headers={"origin": "https://evil.test"}) as ws:
            ws.receive_json()
    assert haru["starts"] == []


# ---------------------------------------------------------------- the transcript and the chat's model

def test_the_pieces_of_a_transcript():
    lines = HaruLines()
    lines.text("Hello")                                   # the card's frame
    lines.frame()
    for _ in range(4):
        lines.frame()
    lines.text(" you.")                                   # 4 frames later: the same line
    for _ in range(12):
        lines.frame()
    lines.text("So?")                                     # 12 frames of silence: a new line
    assert [(ln["text"], ln["at"]) for ln in lines.lines] == [("Hello you.", 0.0), ("So?", round(17 * 3200 / 24000, 2))]
    user = [{"who": "user", "text": " well  hi ", "at": 0.9}, {"who": "user", "text": "and bye", "at": 1.5}]
    assert transcript(user, lines.lines) == [{"who": "haru", "text": "Hello you.", "at": 0.0},
                                             {"who": "user", "text": "well hi and bye", "at": 0.9},
                                             {"who": "haru", "text": "So?", "at": 2.27}]
    assert transcript([{"who": "haru", "text": " ... ", "at": 0}]) == []
    card = clean_card({"name": "Mika", "gender": "male", "persona": 7, "situation": ""}, "Søren")
    assert card == {**CARD, "name": "Mika", "gender": "male", "other_name": "Søren"}


async def test_the_ear_cuts_the_users_speech_into_pieces():
    got = []

    async def hear(wav: bytes) -> str:
        got.append(len(wav))
        return "  some   words "
    ear = Ear(hear)
    ear.feed(pcm(0.6) + pcm(0.05, amp=0.3) + pcm(1.0))      # a click: too short
    ear.feed(pcm(0.8, amp=0.2))
    lines = await ear.finish()                             # spoken to the end: heard all the same
    assert len(got) == 1 and [ln["text"] for ln in lines] == ["some words"]
    assert 1.6 <= lines[0]["at"] <= 1.66 and Ear(None).hear is None        # the voice began at 1.65 s


async def test_the_chats_model_reads_the_conversation_as_a_transcript(signed_in, app, fakes):
    """Haru's words are not the chat's model's: the conversation is a user message - joined with the user's next one,
    so that no two user messages follow each other - and the card switches from Haru back to the chat's model."""
    install(app, "haru-4b-f16")
    hub = app.state.hub
    t = await hub.scheduler.acquire("talk", "dialogue", "dialogue:haru-4b-f16", "interactive")
    await t.release()
    assert fakes.dialogue["loads"][0]["model"] == F16 and hub.scheduler.current == "dialogue:haru-4b-f16"
    c = chats.create_chat()
    block = {"type": "dialogue", "with": "Haru", "model": "Haru-4B F16", "model_id": "haru-4b-f16", "seconds": 61.0,
             "ended": "hung up", "heard": True,
             "lines": [{"who": "haru", "text": "Hi there!", "at": 0.0}, {"who": "user", "text": "Hello.", "at": 1.2}]}
    chats.add_message(c["id"], "user", [block])
    fakes.llama["replies"] = [{"content": "She said hi."}, {"content": "Titel"}]
    await finish(app, await say(signed_in, c["id"], "What did Haru say?"))
    msgs = fakes.llama["requests"][0]["messages"]
    users = [i for i, m in enumerate(msgs) if m["role"] == "user"]
    assert len(users) == 1 and msgs[users[0] - 1]["role"] == "system"
    text = msgs[users[0]]["content"]
    assert "(The user talked with Haru by voice in this chat - Haru-4B F16, a separate model" in text
    assert "Haru: Hi there!\nUser: Hello." in text and text.rstrip().endswith("What did Haru say?")
    assert fakes.dialogue["unloads"] == 1                 # Haru left the card for the chat's model
    rows = [{"id": 1, "role": "user", "content": [block], "created_at": None},
            {"id": 2, "role": "assistant", "content": [{"type": "text", "text": "Nice."}], "created_at": None},
            {"id": 3, "role": "user", "content": [block], "created_at": None},
            {"id": 4, "role": "user", "content": [block], "created_at": None}]
    out = to_model_messages(rows)
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[2]["content"].count(dialogue_text(block)) == 2


async def test_a_conversation_in_the_chats_export(signed_in, app):
    c = chats.create_chat(title="Talk with Haru")
    block = {"type": "dialogue", "with": "Haru", "model": "Haru-4B F16", "model_id": "haru-4b-f16", "seconds": 12.5,
             "ended": "hung up", "heard": False, "lines": [{"who": "haru", "text": "Hi!", "at": 0.0}],
             "frames": 95, "sent": 95, "page": {"framesIn": 95, "played": 95, "late": 2, "dropped": 0,
                                                "peakDb": -60.0, "state": "running", "states": ["running"],
                                                "rate": 48000, "outputLatency": 0.04, "agent": "Chrome/143"}}
    chats.add_message(c["id"], "user", [block])
    chats.add_message(c["id"], "user", [{**block, "page": None}])
    del block["frames"]                                  # a conversation of 0.131.0
    chats.add_message(c["id"], "user", [block])
    r = await signed_in.get(f"/hub/api/chats/{c['id']}/export", params={"format": "md"})
    assert r.status_code == 200, r.text
    text = r.text
    assert "*(a voice conversation with Haru - Haru-4B F16, 12.5 s, ended: hung up; your side was not heard" in text
    assert "- **Haru** (0.0 s): Hi!" in text
    assert ("*(sound: Haru made 95 frames, the Hub sent 95 on; the page received 95, played 95 (2 late, 0 dropped), "
            "loudest -60.0 dB; its sound was running at 48000 Hz (running), output latency 0.04 s; Chrome/143)*") in text
    assert "the Hub sent 95 on; the page did not say what it played (it did not hang up))*" in text
    assert text.count("*(sound:") == 2


async def test_haru_on_the_card_keeps_its_files(signed_in, app):
    import asyncio
    install(app, "haru-4b-f16")
    sched = app.state.hub.scheduler
    turn = await sched.acquire("web", "chat", "llm:qwen3.8-27b", "interactive", label="a chat's turn")
    waiting = asyncio.create_task(sched.acquire("talk", "dialogue", "dialogue:haru-4b-f16", "interactive"))
    await asyncio.sleep(0.05)
    r = await signed_in.delete("/hub/api/models/haru-4b-f16/files")
    assert r.status_code == 409 and r.json()["detail"] == ("A conversation with it is waiting or going on. Try again "
                                                           "when it has ended.")
    await turn.release()
    await (await waiting).release()
    r = await signed_in.delete("/hub/api/models/haru-4b-f16/files")
    assert r.status_code == 409 and r.json()["detail"] == "It is on the card now. Free the GPU first."
    r = await signed_in.delete("/hub/api/models/haru-4b-q8/files")      # the other one may go
    assert r.status_code == 200


# ---------------------------------------------------------------- the dialogue container's supervisor

FAKE_SPEECH = r'''
import http.server, os, sys, threading, time
args = sys.argv[1:]
if args == ["--version"]:
    print("speech.cpp 0.12.0, C API 4.4")
    sys.exit(0)
assert args[0] == "serve", args
model = args[1]
if "broken" in model:
    print("loading Haru-4B ...", flush=True)
    print("speech: out_of_memory (Vulkan0): not enough device memory for Haru-4B-F16.gguf", flush=True)
    sys.exit(1)
port = int(args[args.index("--port") + 1])
with open(os.environ["FAKE_ARGS"], "w") as f:
    f.write(" ".join(args))
time.sleep(0.3)
print("  \x1b[32m✓\x1b[0m Haru-4B-F16   dialogue   Vulkan0   0.30 s", flush=True)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"status":"ok"}')
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture
def dialogued(tmp_path, monkeypatch):
    models = tmp_path / "speechcpp"
    (models / "repo" / "rev").mkdir(parents=True)
    (models / "repo" / "rev" / "Haru-4B-F16.gguf").write_bytes(b"GGUF")
    (models / "repo" / "rev" / "broken.gguf").write_bytes(b"GGUF")
    (tmp_path / "outside.gguf").write_bytes(b"GGUF")
    script = tmp_path / "speech.py"
    script.write_text(FAKE_SPEECH)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("DIALOGUE_MODELS", str(models))
    monkeypatch.setenv("DIALOGUE_SPEECH", f"{sys.executable} {script}")
    monkeypatch.setenv("DIALOGUE_SERVE_PORT", str(port))
    monkeypatch.setenv("DIALOGUE_STOP_GRACE", "3")
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.txt"))
    spec = importlib.util.spec_from_file_location("dialogued_test", ROOT / "services" / "dialogue" / "dialogued.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    yield mod, tmp_path
    mod.unload()


def test_the_supervisor_starts_and_stops_speech_cpps_server(dialogued):
    mod, tmp = dialogued
    assert mod.VERSION == "speech.cpp 0.12.0, C API 4.4"
    for bad in ("../outside.gguf", "/etc/passwd.gguf", "repo/rev/missing.gguf", "repo/rev/Haru-4B-F16.bin", ""):
        assert mod.load({"model": bad})[0] == 400, bad
    code, body = mod.load({"model": "repo/rev/Haru-4B-F16.gguf", "max_seconds": 99999})
    assert code == 200, body
    assert body["state"] == "ready" and body["model"] == "repo/rev/Haru-4B-F16.gguf" and body["seconds"] > 0.2
    args = (tmp / "args.txt").read_text().split()
    assert args[1] == str(tmp / "speechcpp" / "repo" / "rev" / "Haru-4B-F16.gguf")
    assert args[2:] == ["--host", "0.0.0.0", "--port", str(mod.SERVE_PORT), "--device", "gpu", "--max-seconds", "3600"]
    st = mod.status()
    assert st["state"] == "ready" and st["port"] == mod.SERVE_PORT
    assert any("Haru-4B-F16   dialogue" in line and "\x1b" not in line for line in st["log"])
    proc = mod.proc
    assert mod.load({"model": "repo/rev/Haru-4B-F16.gguf"}) == (200, {"ok": True, "state": "ready",
                                                                       "model": "repo/rev/Haru-4B-F16.gguf",
                                                                       "seconds": 0, "kept": True})
    assert mod.proc is proc
    assert mod.unload() == (200, {"ok": True, "state": "idle"})
    assert proc.poll() is not None and mod.status()["state"] == "idle"
    # a load that fails says speech.cpp's own words
    code, body = mod.load({"model": "repo/rev/broken.gguf"})
    assert code == 500 and body["error"].startswith("speech: out_of_memory (Vulkan0)")
    assert mod.status()["state"] == "failed"


def test_the_supervisor_wants_the_hubs_token(dialogued, monkeypatch):
    from http.server import ThreadingHTTPServer
    import threading
    import urllib.error
    import urllib.request
    mod, _ = dialogued
    monkeypatch.setattr(mod, "TOKEN", "tok")
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert json.load(urllib.request.urlopen(base + "/health")) == {"ok": True}
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/status")
        assert e.value.code == 401
        req = urllib.request.Request(base + "/status", headers={"X-Internal-Token": "tok"})
        assert json.load(urllib.request.urlopen(req))["state"] == "idle"
    finally:
        server.shutdown()


def test_the_dialogue_image_pins_speech_cpp():
    text = (ROOT / "services" / "dialogue" / "Dockerfile").read_text()
    assert "ARG SPEECH_CPP=0.12.0" in text and "FROM ubuntu:24.04" in text
    assert "ARG SPEECH_CPP_SHA256=e218b2087448d8e6b85f281ff0ba9dc7ea3c600c35a7ded033139b6ffcb70c71" in text
    assert 'sha256sum -c -' in text and "libvulkan1 mesa-vulkan-drivers" in text and "USER 1000:1000" in text
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    block = compose.split("\n  dialogue:\n", 1)[1].split("\n\n  ", 1)[0]
    assert "<<: *gpu" in block and "models/speechcpp:/models/speechcpp:ro" in block
    assert "SUPERVISOR_TOKEN: ${HUB_INTERNAL_TOKEN" in block
    hub = compose.split("\n  hub:\n", 1)[1].split("\n\n  ", 1)[0]
    assert "HUB_DIALOGUE_URL: http://dialogue:7400" in hub and "HUB_DIALOGUE_WS: ws://dialogue:7401/v1/dialogue" in hub
