"""Talk (0.130.0): a live conversation in a chat - the ear and the voice through the speech service (fake), a
spoken message and what the model gets with it."""
from __future__ import annotations

import asyncio

from app.agent.context import SPOKEN
from app.audio.talk import speakable

from .mocks import wav_tone
from .test_agent import finish, last_user, new_chat, say, until
from .test_audio import install


async def test_talk_says_what_to_download_then_hears_and_says(signed_in, app, fakes):
    r = await signed_in.get("/hub/api/talk")
    assert r.status_code == 200
    s = r.json()
    assert s["ready"] is False and s["ear"] is None and s["voice"] is None
    assert [m.split(":")[0] for m in s["missing"]] == ["Talk needs an English ear", "Talk needs a voice"]
    wav = wav_tone(1.5)
    r = await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.wav", wav, "audio/wav")})
    assert r.status_code == 409 and "Moonshine Streaming Small" in r.json()["detail"]
    r = await signed_in.post("/hub/api/talk/say", json={"text": "Hello."})
    assert r.status_code == 409 and "Pocket TTS" in r.json()["detail"]

    install(app, "moonshine-streaming-small", "moonshine-streaming-medium", "pocket-tts-en")
    s = (await signed_in.get("/hub/api/talk")).json()
    assert s["ready"] is True and s["missing"] == []
    assert s["ear"] == {"id": "moonshine-streaming-small", "name": "Moonshine Streaming Small (English, Talk)"}
    assert s["voice"]["id"] == "pocket-tts-en" and s["voice"]["voices"][:3] == ["alba", "anna", "azelma"]
    assert len(s["voice"]["voices"]) == 21

    # a turn heard: the WAV goes to the speech service with the ear's folder
    r = await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.wav", wav, "audio/wav")})
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "hello there", "seconds": 1.5, "compute": 0.31, "ear": "moonshine-streaming-small"}
    sent = fakes.speech["heard"][-1]
    assert sent["model"] == {"key": "moonshine-streaming-small", "dir": "/models/speech/moonshine-streaming-small"}
    assert sent["audio"]                                          # base64 of the WAV
    # Settings -> Assistant -> Sound chooses the larger ear
    app.state.hub.settings.update("sound", {"hear_model": "moonshine-streaming-medium"})
    await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.wav", wav, "audio/wav")})
    assert fakes.speech["heard"][-1]["model"]["key"] == "moonshine-streaming-medium"
    r = await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.mp3", b"ID3....", "audio/mpeg")})
    assert r.status_code == 400 and "must be a WAV" in r.json()["detail"]
    r = await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.wav", b"RIFF" + b"\0" * 2_600_000,
                                                                   "audio/wav")})
    assert r.status_code == 413

    # a sentence said: Markdown out, the first voice unless one is chosen
    r = await signed_in.post("/hub/api/talk/say", json={"text": "**Sure** - see [the docs](https://x.y/z)."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert r.headers["x-seconds"] and r.headers["x-compute"] == "0.420" and r.content
    said = fakes.speech["said"][-1]
    assert said == {"model": {"key": "pocket-tts-en", "dir": "/models/speech/pocket-tts-en"},
                    "text": "Sure - see the docs.", "voice": "alba", "format": "mp3"}
    await signed_in.post("/hub/api/talk/say", json={"text": "Hi.", "voice": "marius"})
    assert fakes.speech["said"][-1]["voice"] == "marius"
    r = await signed_in.post("/hub/api/talk/say", json={"text": "Hi.", "voice": "nobody"})
    assert r.status_code == 400 and "not one of" in r.json()["detail"] and "marius" in r.json()["detail"]
    r = await signed_in.post("/hub/api/talk/say", json={"text": "```"})
    assert r.status_code == 400
    r = await signed_in.post("/hub/api/talk/say", json={"text": "word " * 200})
    assert r.status_code == 400 and "at most 600" in r.json()["detail"]
    fakes.speech["refuse"] = "the turn is over 8 MB"
    r = await signed_in.post("/hub/api/talk/hear", files={"file": ("turn.wav", wav, "audio/wav")})
    assert r.status_code == 502 and r.json()["detail"] == "the turn is over 8 MB"


def test_what_is_said_of_an_answer():
    assert speakable("## Plan\n- **First**, open `Settings`.\n- Then https://hub.slq.dk/chat") == \
        "Plan First, open Settings. Then a link"
    assert speakable("1. One\n2) Two") == "One Two"
    assert speakable("A [link](https://a.b) and *emphasis* | table |") == "A link and emphasis table"
    assert speakable("   ") == ""


async def test_a_spoken_message_asks_for_an_answer_to_be_said(signed_in, app, fakes):
    fakes.llama["replies"] = [{"content": "Sure, here it is."}, {"content": "Talk"}, {"content": "Fine."}]
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "what time is it in Tokyo", spoken=True,
                                      options={"level": "quick"}))
    assert run.status == "done"
    msgs = (await signed_in.get(f"/hub/api/chats/{c['id']}")).json()["messages"]
    first = msgs[0]["content"][0]
    assert first == {"type": "text", "text": "what time is it in Tokyo", "spoken": True}
    got = last_user(fakes.llama["requests"][0])
    assert got == SPOKEN + "\nwhat time is it in Tokyo"
    # a written message in the same chat is as before; the spoken one keeps its note (the prompt cache holds)
    fakes.llama["requests"].clear()
    await finish(app, await say(signed_in, c["id"], "thanks"))
    body = fakes.llama["requests"][0]
    assert last_user(body) == "thanks"
    users = [m for m in body["messages"] if m["role"] == "user"]
    assert SPOKEN in (users[0]["content"] if isinstance(users[0]["content"], str) else "")


async def test_talk_reads_the_chat_before_anything_is_said(signed_in, app, fakes):
    """0.130.1 (chat 360): Talk opened in a chat gets its model onto the card and the chat read now - the request
    is the one the next spoken turn sends, up to its words, so that turn reads only them."""
    fakes.llama["replies"] = [{"content": "Hi."}, {"content": "Greetings"}, {"content": "x"}, {"content": "Sure."}]
    c = await new_chat(signed_in)
    await finish(app, await say(signed_in, c["id"], "hello"))          # a written turn first (and its title)
    assert (await signed_in.get(f"/hub/api/talk/ready?chat_id={c['id']}")).status_code == 404
    fakes.llama["requests"].clear()
    r = await signed_in.post("/hub/api/talk/ready", json={"chat_id": c["id"]})
    assert r.status_code == 200 and r.json()["state"] in ("starting", "loading", "reading", "ready"), r.text
    url = f"/hub/api/talk/ready?chat_id={c['id']}"
    states: list[str] = []

    async def ready() -> bool:
        states.append((await signed_in.get(url)).json()["state"])
        return states[-1] not in ("starting", "loading", "reading")

    for _ in range(200):
        if await ready():
            break
        await asyncio.sleep(0.02)
    s = (await signed_in.get(url)).json()
    assert s["state"] == "ready", s
    assert s["model"] and s["prompt_tokens"] and "seconds" in s
    assert len(fakes.llama["requests"]) == 1
    warm = fakes.llama["requests"][0]
    assert warm["max_tokens"] == 1
    assert last_user(warm).startswith(SPOKEN + "\n")
    await app.state.hub.scheduler.drain()
    # the spoken turn that follows: the same request but for its words
    await finish(app, await say(signed_in, c["id"], "what time is it", spoken=True, options={"level": "quick"}))
    turn = fakes.llama["requests"][1]
    assert last_user(turn) == SPOKEN + "\nwhat time is it"
    assert turn["messages"][:-1] == warm["messages"][:-1]
    assert {k: v for k, v in turn.items() if k not in ("messages", "max_tokens")} == \
        {k: v for k, v in warm.items() if k not in ("messages", "max_tokens")}
    # again while nothing has changed: read again (the card may have had something else since)
    r = await signed_in.post("/hub/api/talk/ready", json={"chat_id": c["id"]})
    assert r.status_code == 200
    await until(lambda: len(fakes.llama["requests"]) == 3)
    assert (await signed_in.post("/hub/api/talk/ready", json={"chat_id": 99999})).status_code == 404


async def test_talk_does_not_read_ahead_while_a_turn_is_at_work(signed_in, app, fakes):
    fakes.llama["replies"] = [{"content": "A long answer.", "delay": 1.0}, {"content": "T"}]
    c = await new_chat(signed_in)
    run_id = await say(signed_in, c["id"], "hello")
    r = await signed_in.post("/hub/api/talk/ready", json={"chat_id": c["id"]})
    assert r.status_code == 200
    url = f"/hub/api/talk/ready?chat_id={c['id']}"
    await until(lambda: True)
    for _ in range(100):
        s = (await signed_in.get(url)).json()
        if s["state"] not in ("starting", "loading", "reading"):
            break
        await asyncio.sleep(0.02)
    assert s == {"state": "skipped", "detail": "a turn is at work"}
    await finish(app, run_id)


def test_the_self_test_measures_talk(app):
    """selftest --speech (0.130.0): Talk's voice says two sentences and its ear hears the second back twice - what a
    turn costs on the VM's CPU before the chat model answers."""
    from app import cli
    hub = app.state.hub
    lines: list[tuple] = []
    posts: list[tuple[str, dict]] = []

    class Rep:
        def line(self, *a):
            lines.append(a)

    class Resp:
        def __init__(self, status=200, headers=None, content=b"", data=None):
            self.status_code, self.headers, self.content, self._data = status, headers or {}, content, data
            self.text = ""

        def json(self):
            return self._data

    class Client:
        def post(self, url, json=None, timeout=None):
            posts.append((url.rsplit("/", 1)[1], json))
            if url.endswith("/say"):
                first = len([p for p in posts if p[0] == "say"]) == 1
                return Resp(headers={"x-seconds": "4.96", "x-compute": "1.240", "x-total": "3.1" if first else "1.3"},
                            content=wav_tone(4.96))
            n = len([p for p in posts if p[0] == "hear"])
            return Resp(data={"text": "the weather looks grey today", "seconds": 4.96, "compute": 0.41,
                              "total": 2.0 if n == 1 else 0.42})

    cli._talk(Rep(), Client(), hub.env, hub.catalog)
    assert lines[-1][:2] == ("SKIP", "talk") and not posts                     # nothing downloaded
    install(app, "moonshine-streaming-small", "pocket-tts-en")
    lines.clear()
    cli._talk(Rep(), Client(), hub.env, hub.catalog)
    assert [p[0] for p in posts] == ["say", "say", "hear", "hear"]
    assert posts[0][1]["model"] == {"key": "pocket-tts-en", "dir": "/models/speech/pocket-tts-en"}
    assert posts[0][1]["voice"] == "alba" and posts[1][1]["text"] == cli.TALK_TEXTS[1]
    assert posts[2][1]["model"] == {"key": "moonshine-streaming-small", "dir": "/models/speech/moonshine-streaming-small"}
    import base64
    import io
    import wave
    with wave.open(io.BytesIO(base64.b64decode(posts[2][1]["audio"]))) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)    # as the page sends a turn
    assert lines[0] == ("PASS", "talk: pocket-tts-en", "5.0 s of speech in 1.24 s (real-time factor 0.25; the first "
                        "sentence 3.1 s with loading)")
    assert lines[1] == ("PASS", "talk: moonshine-streaming-small", "heard 5.0 s in 0.41 s (the first 2.0 s with "
                        "loading): \"the weather looks grey today\"")
