"""Sound: speech through the speech service (CPU), music and sound effects through ComfyUI (the card) - the
catalog, the tools, the graphs, what is sent, what is saved, people's turns - against the fake services."""
from __future__ import annotations

import base64
import importlib.util
import json
import shlex
from pathlib import Path

from app.agent.tools.audio import slug
from app.audio import workflows as W
from app.audio.speech import describe_voice, median_pitch

from .conftest import _install_fake_models
from .mocks import float_wav, wav_tone
from .test_agent import finish, new_chat, say
from .test_people import add_person, client_from, sign_in, turn, user_msg

ROOT = Path(__file__).resolve().parents[2]


def install(app, *ids: str) -> None:
    """Fake model files on disk; the voices are real WAVs, a low one (mic) and a high one (nic), stored as 32-bit
    float like the Røst samples on Hugging Face."""
    hub = app.state.hub
    _install_fake_models(hub.env.models_dir, set(ids))
    for e in hub.catalog.entries("audio"):
        if e["id"] in ids:
            for f in e["files"]:
                if f.get("role") == "voice":
                    hz = 118 if f["voice"] == "mic" else 205
                    (hub.env.models_dir / f["dest"]).write_bytes(_voiced(hz, encoding="float"))


def _voiced(hz: float, seconds: float = 6.0, rate: int = 24000, encoding: str = "pcm16") -> bytes:
    """A voice-like tone (harmonics, with pauses) as a WAV: 16-bit PCM, or 32-bit float."""
    import io
    import wave

    import numpy as np
    t = np.arange(int(seconds * rate)) / rate
    x = sum(np.sin(2 * np.pi * k * hz * t) / k for k in range(1, 9)) * 0.12 * (np.sin(2 * np.pi * 3 * t) > -0.4)
    if encoding == "float":
        return float_wav(x, rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def tools_offered(fakes, i: int = -1) -> dict:
    return {t["function"]["name"]: t["function"] for t in fakes.llama["requests"][i].get("tools") or []}


def system(fakes, i: int = -1) -> str:
    return fakes.llama["requests"][i]["messages"][0]["content"]


def tool_result(run) -> dict:
    return next(e["data"] for e in run.events if e["type"] == "tool_result")


def chat_dir(app, chat_id: int) -> Path:
    return app.state.hub.env.workspace_dir / "chats" / str(chat_id)


# ---------------------------------------------------------------- catalog

async def test_the_sound_models_are_in_the_catalog_and_download(signed_in, app):
    r = await signed_in.get("/hub/api/models")
    audio = {m["id"]: m for m in r.json()["audio"]}
    assert list(audio) == ["roest-v3-turbo", "roest-v3", "chatterbox-multilingual-v3", "voxcpm2", "roest-v3-check",
                           "moonshine-streaming-small", "moonshine-streaming-medium", "pocket-tts-en",   # Talk, 0.130.0
                           "haru-4b-f16", "haru-4b-q8",                                      # Talk with Haru, 0.131.0
                           "ace-step-1.5-xl-turbo", "ace-step-1.5-turbo", "stable-audio-3-medium",
                           "mel-band-roformer-vocals", "seed-vc"]
    assert not any(m["installed"] for m in audio.values())
    assert {m["engine"] for m in audio.values()} == {"speech", "comfy", "dialogue"}
    r = await signed_in.post("/hub/api/models/roest-v3/download")
    assert r.status_code == 200
    assert set(r.json()["queued"]) == {"speech/roest-v3/t3_mtl23ls_v2.safetensors", "speech/chatterbox/s3gen.pt",
                                       "speech/chatterbox/ve.pt",
                                       "speech/roest-v3/grapheme_mtl_merged_expanded_v1.json",
                                       "speech/roest-v3/voices/mic.wav", "speech/roest-v3/voices/nic.wav"}
    app.state.hub.extras["downloads"].cancel("roest-v3")
    # every file of a speech model sits under speech/, a dialogue model's in speech.cpp's own folder, every ComfyUI
    # file in a ComfyUI models folder
    for m in audio.values():
        for f in m["files"]:
            assert f["dest"].startswith({"speech": "speech/", "dialogue": "speechcpp/"}.get(m["engine"], "comfy/")), f
            assert f["size"] > 0 and f["repo"] and f["path"] and f["role"]


async def test_no_sound_tools_until_a_model_is_downloaded(signed_in, app, fakes):
    fakes.llama["replies"] = [{"content": "Hi."}, {"content": "Hi"}]
    c = await new_chat(signed_in)
    await finish(app, await say(signed_in, c["id"], "Hello"))
    offered = tools_offered(fakes, 0)
    assert not {"speech_generate", "music_generate", "sound_generate"} & set(offered)
    assert "# Sound" not in system(fakes, 0)
    install(app, "roest-v3", "stable-audio-3-medium")
    fakes.llama["requests"].clear()
    await finish(app, await say(signed_in, c["id"], "Hello again"))
    offered = tools_offered(fakes, 0)
    assert {"speech_generate", "sound_generate"} <= set(offered) and "music_generate" not in offered
    speech = offered["speech_generate"]
    # the voices with what they sound like, read from the clips themselves
    assert "Voices: mic (male voice), nic (female voice)" in speech["description"]
    assert speech["parameters"]["properties"]["model"]["enum"] == ["roest-v3"]
    assert "en" in speech["parameters"]["properties"]["language"]["enum"]          # Røst reads English too
    assert "speech_generate and sound_generate make audio files" in system(fakes, 0)
    assert "do not layer two of them" in offered["sound_generate"]["description"]     # no music model to point to
    # with a music model: one call makes the whole piece - chat 15 mixed a separate "solo" over a band
    install(app, "roest-v3", "stable-audio-3-medium", "ace-step-1.5-xl-turbo")
    fakes.llama["requests"].clear()
    await finish(app, await say(signed_in, c["id"], "And again"))
    offered = tools_offered(fakes, 0)
    assert "One music_generate call makes the whole piece" in system(fakes, 0)
    assert "A solo or lead instrument goes in the same prompt" in offered["music_generate"]["description"]
    assert "a solo for a song belongs in music_generate's prompt" in offered["sound_generate"]["description"]


def test_the_sound_section_of_the_system_prompt():
    """What the model learns about sound up front: which tools, what they cost, one piece of music per call, and a
    mix that works (chat 15: three failed ffmpeg calls with an unlabelled filter output)."""
    from app.agent.prompt import sound_text
    assert sound_text([]) == ""
    one = sound_text(["speech"])
    assert "- speech_generate makes audio files" in one and "slower than real time" in one
    assert "One music_generate call" not in one and "keep the parts" in one
    assert ('ffmpeg -i music.mp3 -i voice.mp3 -filter_complex "[0:a]volume=0.3[bg];[bg][1:a]amix=inputs=2:'
            'duration=longest[out]" -map "[out]" mix.mp3') in one
    every = sound_text(["speech", "music", "sound"])
    assert "speech_generate, music_generate, music_remake and sound_generate make audio files" in every
    assert "never mix two of them" in every and "a few minutes for a song" in every
    assert "music_remake re-performs an existing song" in every and "voice_convert" not in every
    # 0.18.0: stems and other voices, with the two steps to a song in someone's voice
    full = sound_text(["speech", "music", "sound", "voice", "separate"])
    assert "music_generate, music_remake, sound_generate, voice_convert and audio_separate make" in full
    assert "Music, sound effects, stems and voice conversion run on the GPU" in full
    assert "make the song with music_generate, then convert its singing" in full
    assert "Only a voice the user has the right to use" in full


# ---------------------------------------------------------------- speech

async def test_a_danish_sentence_is_spoken_and_saved(signed_in, app, fakes):
    install(app, "roest-v3")
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "speech_generate", "arguments": {"text": "Tredive sekunder tilbage!",
                                                                  "language": "da", "voice": "nic", "seed": 7}}]},
        {"content": "Her er den: **tredive-sekunder-tilbage.mp3**."}, {"content": "Nedtælling"}]
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "Lav en speaker der siger tredive sekunder tilbage"))
    assert run.status == "done", run.events[-1]
    body = fakes.speech["requests"][0]
    assert body["model"] == {"key": "roest-v3", "family": "chatterbox-mtl", "files": {
        "t3": "/models/speech/roest-v3/t3_mtl23ls_v2.safetensors", "s3gen": "/models/speech/chatterbox/s3gen.pt",
        "ve": "/models/speech/chatterbox/ve.pt",
        "tokenizer": "/models/speech/roest-v3/grapheme_mtl_merged_expanded_v1.json"}}
    assert body["voice"] == {"path": "/models/speech/roest-v3/voices/nic.wav"}
    assert (body["text"], body["language"], body["seed"], body["format"]) == \
        ("Tredive sekunder tilbage!", "da", 7, "mp3")
    assert body["temperature"] == 0.8 and body["cfg_weight"] == 0.5 and "exaggeration" not in body
    res = tool_result(run)
    assert res["ok"], res
    assert "Saved tredive-sekunder-tilbage.mp3: 1.8 s of Danish speech, Røst v3, voice nic, seed 7" in res["text"]
    assert res["display"] == {"audio": [{"path": "tredive-sekunder-tilbage.mp3", "seconds": 1.79, "model": "Røst v3"}]}
    saved = chat_dir(app, c["id"]) / "tredive-sekunder-tilbage.mp3"
    assert saved.read_bytes()[:2] == b"\xff\xfb"
    data = (await signed_in.get(f"/hub/api/chats/{c['id']}")).json()                # the card under the answer
    card = next(s for s in data["runs"][-1]["steps"] if s["type"] == "files")["files"]
    assert [(f["path"], f["mime"], f["new"]) for f in card] == [("tredive-sekunder-tilbage.mp3", "audio/mpeg", True)]
    # the same text again keeps the first file and takes the next free name
    fakes.llama["requests"].clear()
    fakes.llama["replies"] = [fakes.llama["replies"][0], {"content": "Igen."}]
    run = await finish(app, await say(signed_in, c["id"], "En gang til"))
    assert "Saved tredive-sekunder-tilbage-2.mp3" in tool_result(run)["text"]


async def test_english_goes_to_chatterbox_with_expression_and_a_cloned_voice(signed_in, app, fakes):
    install(app, "roest-v3", "chatterbox-multilingual-v3")
    c = await new_chat(signed_in)
    folder = chat_dir(app, c["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "me.m4a").write_bytes(b"\x00\x00\x00\x20ftypM4A " + bytes(64))       # an iPhone voice memo
    clip = wav_tone(8, hz=130)
    seen: list[dict] = []

    def ffmpeg(body):                                   # the sandbox converts the clip to a 24 kHz mono WAV
        seen.append(body)
        dst = shlex.split(body["cmd"])[-1]
        out = app.state.hub.env.workspace_dir / dst.removeprefix("/workspace/")
        out.write_bytes(clip)
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_ms": 5, "truncated": False}

    fakes.sandbox["handler"] = ffmpeg
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "speech_generate", "arguments": {
            "text": "Thirty seconds!", "language": "en", "expressiveness": 0.9, "voice": "me.m4a",
            "save_as": "announcer.wav"}}]},
        {"content": "Done."}, {"content": "Announcer"}]
    run = await finish(app, await say(signed_in, c["id"], "A stadium announcer saying thirty seconds, in my voice"))
    body = fakes.speech["requests"][0]
    assert body["model"]["key"] == "chatterbox-multilingual-v3" and body["format"] == "wav"
    assert body["model"]["files"]["conds"] == "/models/speech/chatterbox/conds.pt"
    assert body["model"]["files"]["t3"] == "/models/speech/chatterbox/t3_mtl23ls_v3.safetensors"
    assert body["exaggeration"] == 0.9 and body["cfg_weight"] == 0.3                 # lively: slower guidance
    assert base64.b64decode(body["voice"]["audio"]) == clip and body["cache_voice"] is True   # the owner's: kept
    cmd = shlex.split(seen[0]["cmd"])
    assert cmd[:2] == ["ffmpeg", "-nostdin"] and cmd[cmd.index("-i") + 1] == f"/workspace/chats/{c['id']}/me.m4a"
    assert cmd[cmd.index("-t") + 1] == "30" and cmd[cmd.index("-ar") + 1] == "24000" and "confine" not in seen[0]
    assert not list((folder / ".hub").glob("voice-*.wav"))                         # the converted copy is gone
    res = tool_result(run)
    assert res["ok"] and "of English speech, Chatterbox Multilingual V3, voice the given clip" in res["text"], res
    assert (folder / "announcer.wav").read_bytes()[:4] == b"RIFF"
    # Danish still goes to Røst, and no voice means the model's own default
    fakes.llama["requests"].clear()
    fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {"text": "Hej.",
                                                                                        "language": "da"}}]},
                              {"content": "Hej."}]
    await finish(app, await say(signed_in, c["id"], "Sig hej"))
    body = fakes.speech["requests"][1]
    assert body["model"]["key"] == "roest-v3" and body["voice"] == {"path": "/models/speech/roest-v3/voices/mic.wav"}


async def test_rost_turbo_reads_english_with_a_note(signed_in, app, fakes):
    install(app, "roest-v3-turbo")
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "speech_generate", "arguments": {"text": "Time out!", "language": "en"}}]},
        {"content": "Done."}, {"content": "Time out"}]
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "Say time out"))
    body = fakes.speech["requests"][0]
    assert body["model"]["family"] == "chatterbox-turbo"
    assert body["model"]["files"]["tokenizer"] == "/models/speech/roest-v3-turbo/tokenizer"      # a folder
    assert body["voice"] == {"path": "/models/speech/roest-v3-turbo/voices/mic.wav"}
    assert (body["top_k"], body["repetition_penalty"]) == (800, 1.2)
    res = tool_result(run)
    assert res["ok"] and "Røst v3 Turbo speaks English with a heavy Danish accent" in res["text"], res


async def test_danish_goes_to_rost_turbo_when_both_are_downloaded(signed_in, app, fakes):
    """Røst v3 Turbo comes first (0.13.4): quicker, and it sounded best in the listening tests on the Hub; the Sound
    setting still picks Røst v3."""
    install(app, "roest-v3", "roest-v3-turbo")
    c = await new_chat(signed_in)

    async def speak() -> tuple[str, str]:
        fakes.llama["requests"].clear()
        fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {
            "text": "Hej.", "language": "da"}}]}, {"content": "Ok."}, {"content": "Hej"}]
        await finish(app, await say(signed_in, c["id"], "Sig hej"))
        return fakes.speech["requests"][-1]["model"]["key"], tools_offered(fakes, 0)["speech_generate"]["description"]

    key, text = await speak()
    assert key == "roest-v3-turbo" and "Without model, Danish goes to Røst v3 Turbo." in text
    r = await signed_in.put("/hub/api/settings", json={"section": "sound", "values": {"speech_model_da": "roest-v3"}})
    assert r.status_code == 200, r.text
    key, text = await speak()
    assert key == "roest-v3" and "Without model, Danish goes to Røst v3." in text


async def test_a_piece_that_ran_to_the_token_ceiling_is_said_so(signed_in, app, fakes):
    """Full weights only (0.13.4: 8-bit T3 said wrong words), so the request carries no speed knobs; a piece the model
    did not end by itself is named in the result, with the usual fix."""
    install(app, "roest-v3")
    fakes.speech["capped"] = 1
    fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {
        "text": "Hej. Farvel.", "language": "da"}}]}, {"content": "Ok."}, {"content": "Hej"}]
    c = await new_chat(signed_in)
    res = tool_result(await finish(app, await say(signed_in, c["id"], "Speak")))
    model = fakes.speech["requests"][-1]["model"]
    assert set(model) == {"key", "family", "files"} and set(model["files"]) == {"t3", "s3gen", "ve", "tokenizer"}
    assert res["ok"] and "did not stop by itself on 1 of 2 piece(s)" in res["text"], res
    assert "another seed" in res["text"]


async def test_danish_speech_is_heard_back_when_the_check_is_downloaded(signed_in, app, fakes):
    """0.118.0: with Røst v3 listening check downloaded, each Danish request carries the check (its folder under
    the speech models); a piece still cut short after every try is named in the result. Other languages: none."""
    install(app, "roest-v3-turbo", "chatterbox-multilingual-v3")
    c = await new_chat(signed_in)

    async def speak(text: str, language: str) -> dict:
        fakes.llama["requests"].clear()
        fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {
            "text": text, "language": language}}]}, {"content": "Ok."}, {"content": "Tale"}]
        return tool_result(await finish(app, await say(signed_in, c["id"], "Sig det")))

    res = await speak("Hvor er mon Alberte og Johanne?", "da")
    assert res["ok"] and "check" not in fakes.speech["requests"][-1]               # not downloaded: as before
    install(app, "roest-v3-turbo", "chatterbox-multilingual-v3", "roest-v3-check")
    res = await speak("Hvor er mon Alberte og Johanne?", "da")
    assert fakes.speech["requests"][-1]["check"] == {"key": "roest-v3-check", "dir": "/models/speech/roest-v3-check"}
    assert res["ok"] and "listening check" not in res["text"], res
    fakes.speech["check"] = {"pieces": 1, "again": 2, "heard": ["hvor mon al berte og i"],
                             "unsure": [{"piece": "Hvor er mon Alberte og Johanne?", "heard": "hvor mon al berte og i"}]}
    res = await speak("Hvor er mon Alberte og Johanne?", "da")
    assert res["ok"] and "The listening check still heard 1 of 1 piece(s) cut short or with words missing after 3 " \
        "tries (\"hvor mon al berte og i\") - another seed may help." in res["text"], res
    fakes.speech["check"] = {"pieces": 0, "again": 0, "unsure": [], "error": "OSError: no model"}
    res = await speak("Hej.", "da")
    assert res["ok"] and "The listening check could not run (OSError: no model)" in res["text"], res
    fakes.speech.pop("check")
    await speak("Hello there.", "en")                                    # the check hears Danish only
    assert fakes.speech["requests"][-1]["model"]["key"] == "chatterbox-multilingual-v3"
    assert "check" not in fakes.speech["requests"][-1]
    # it is no voice: not offered as one, not in the self-test's list of voices
    r = await signed_in.get("/hub/api/models")
    check = next(m for m in r.json()["audio"] if m["id"] == "roest-v3-check")
    assert check["installed"] and check["abilities"] == ["listen"] and check["engine"] == "speech"
    assert [e["id"] for e in app.state.hub.extras["audio"].installed("speech")] == [
        "roest-v3-turbo", "chatterbox-multilingual-v3"]


def test_the_speech_self_test_runs_the_check_on_this_machine(app, monkeypatch):
    """selftest --speech (0.118.0): with the check downloaded, the first Danish voice model says the sentence that
    once came out cut short, and the line says what the check heard and how many times it was said again."""
    from app import cli
    hub = app.state.hub
    lines: list[tuple] = []
    sent: list[dict] = []
    answer: dict = {}

    class Rep:
        def line(self, *a):
            lines.append(a)

    def say(c, env, body):
        sent.append(body)
        return {"seconds": 2.34, "compute": 12.6, "check": answer}

    monkeypatch.setattr(cli, "_say", say)
    install(app, "roest-v3-turbo")
    danish = [e for e in hub.catalog.entries("audio") if e["id"] == "roest-v3-turbo"]

    def body_for(e, text, lang):
        return {"model": {"key": e["id"]}, "text": text, "language": lang, "seed": 1}

    cli._speech_check(Rep(), None, hub.env, hub.catalog, danish, body_for)
    assert lines[-1][:2] == ("SKIP", "speech check") and "download Røst v3 listening check" in lines[-1][2]
    install(app, "roest-v3-turbo", "roest-v3-check")
    answer.update({"pieces": 1, "again": 1, "heard": ["hvor er mon alberte og johanne"], "unsure": []})
    cli._speech_check(Rep(), None, hub.env, hub.catalog, danish, body_for)
    assert sent[-1] == {"model": {"key": "roest-v3-turbo"}, "text": "Hvor er mon Alberte og Johanne?",
                        "language": "da", "seed": 1,
                        "check": {"key": "roest-v3-check", "dir": "/models/speech/roest-v3-check"}}
    assert lines[-1] == ("PASS", "speech check", 'roest-v3-turbo said "Hvor er mon Alberte og Johanne?", heard back '
                         'as "hvor er mon alberte og johanne"; said again 1x; 2.3 s of speech in 12.6 s')
    answer.update({"again": 2, "unsure": [{"piece": "x", "heard": "hvor mon al berte og i"}]})
    cli._speech_check(Rep(), None, hub.env, hub.catalog, danish, body_for)
    assert lines[-1][0] == "WARN" and "still sounded cut short after every try" in lines[-1][2]
    answer.clear()
    answer.update({"pieces": 0, "again": 0, "unsure": [], "error": "OSError: missing"})
    cli._speech_check(Rep(), None, hub.env, hub.catalog, danish, body_for)
    assert lines[-1][:3] == ("FAIL", "speech check", "its model did not listen: OSError: missing")
    cli._speech_check(Rep(), None, hub.env, hub.catalog, [], body_for)
    assert lines[-1][:3] == ("SKIP", "speech check", "no Danish voice model is downloaded")


async def test_voxcpm2_speaks_in_a_voice_made_from_words_and_in_a_mood(signed_in, app, fakes):
    """0.119.0, Søren after the listening test: "VoxCPM2 lyder dansk. Beskrivelse på engelsk tror jeg virker bedst".
    The model is its folder; describe (who) and style (how) go as one style; a clip keeps its voice and only the
    style goes; a description to a Røst model is refused, a style left out with a note."""
    install(app, "roest-v3-turbo", "voxcpm2")
    c = await new_chat(signed_in)

    async def speak(**args) -> dict:
        fakes.llama["requests"].clear()
        fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {
            "text": "Glædelig jul, Alberte og Johanne.", "language": "da", **args}}]}, {"content": "Ok."},
            {"content": "Jul"}]
        return tool_result(await finish(app, await say(signed_in, c["id"], "Sig det")))

    res = await speak(model="voxcpm2", describe="An old grandfather with a deep, warm voice.",
                      style="heartfelt and slow")
    body = fakes.speech["requests"][-1]
    assert body["model"] == {"key": "voxcpm2", "family": "voxcpm2", "files": {"dir": "/models/speech/voxcpm2"}}
    assert body["style"] == "An old grandfather with a deep, warm voice, heartfelt and slow" and body["voice"] is None
    assert (body["cfg_value"], body["timesteps"]) == (2.0, 10) and "top_k" not in body
    assert res["ok"] and "VoxCPM2, voice made from the description" in res["text"], res
    res = await speak(model="voxcpm2")
    assert "style" not in fakes.speech["requests"][-1] and "voice one of its own (a new one each time)" in res["text"]
    folder = chat_dir(app, c["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bedstefar.wav").write_bytes(_voiced(110))

    def ffmpeg(body):                                   # the sandbox converts the clip to a 24 kHz mono WAV
        dst = shlex.split(body["cmd"])[-1]
        (app.state.hub.env.workspace_dir / dst.removeprefix("/workspace/")).write_bytes(_voiced(110))
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_ms": 5, "truncated": False}

    fakes.sandbox["handler"] = ffmpeg
    res = await speak(model="voxcpm2", voice="bedstefar.wav", describe="an old man", style="sad and quiet")
    body = fakes.speech["requests"][-1]
    assert body["style"] == "sad and quiet" and body["voice"]["audio"] and res["ok"], res
    assert "The voice clip decides the voice, so the description was left out" in res["text"]
    res = await speak(describe="an old man")                                  # Danish goes to Røst v3 Turbo
    assert not res["ok"] and "Røst v3 Turbo cannot make a voice from a description - VoxCPM2 can" in res["text"]
    res = await speak(style="sad")
    assert res["ok"] and "Røst v3 Turbo cannot say a text in a mood, so the style was left out" in res["text"]
    assert "style" not in fakes.speech["requests"][-1]
    res = await speak(model="voxcpm2", voice="nic")
    assert not res["ok"] and "VoxCPM2 has no voice called 'nic' (its voices: none: describe one)" in res["text"]
    res = await speak(model="voxcpm2", describe="x" * 200, style="y" * 120)
    assert not res["ok"] and "at most 300" in res["text"]
    # the tool's text: no voices of its own, describe and style
    tools = tools_offered(fakes, 0)["speech_generate"]
    assert "- voxcpm2: VoxCPM2, 30 languages: da, en," in tools["description"]
    assert "Voices: none of its own: describe one (describe), or give a clip" in tools["description"]
    assert "Slower than Røst, and it loads alone in the speech service." in tools["description"]
    assert "its Danish has an English accent" not in tools["description"].split("- voxcpm2")[1].split("\n")[0]
    assert {"describe", "style"} <= set(tools["parameters"]["properties"])


def test_the_speech_self_test_measures_voxcpm2_with_a_described_voice(app, monkeypatch):
    """selftest --speech (0.119.0) speaks its two sentences with VoxCPM2 too - its folder, and a voice from words,
    as it has none of its own - so its speed on the VM's CPU is measured like the others'."""
    from app import cli
    from .mocks import silent_mp3
    hub = app.state.hub
    install(app, "voxcpm2")
    lines: list[tuple] = []
    sent: list[dict] = []

    class Rep:
        def line(self, *a):
            lines.append(a)

    class Health:
        def json(self):
            return {"torch": "2.11.0+cpu", "threads": 10, "cpu": "AMD Ryzen 9 5950X (avx2)"}

    class Client:
        def get(self, url, timeout=None):
            return Health()

    def say(c, env, body):
        sent.append(body)
        return {"seconds": 3.2, "compute": 19.5, "audio": base64.b64encode(silent_mp3(3.2)).decode(),
                "t3_seconds": 19.0, "decoder_seconds": 0.0, "tokens": 20}

    monkeypatch.setattr(cli, "_say", say)
    cli._speech(Rep(), Client(), hub.env, hub.catalog, True)
    assert [b["text"] for b in sent] == ["Hej.", "Og her kommer en sætning mere, så farten kan måles."]
    assert all(b["model"] == {"key": "voxcpm2", "family": "voxcpm2", "files": {"dir": "/models/speech/voxcpm2"}}
               and b["style"] == cli.SELFTEST_VOICE and b["voice"] is None and b["timesteps"] == 10 for b in sent)
    assert any(x[:2] == ("PASS", "speech: voxcpm2") and "real-time factor 6.09; 20 patches (0.16 s each) in 19.0 s, "
               "decoding included; bfloat16 (loading 20 s)" in x[2] for x in lines), lines
    assert (hub.env.data_dir / "selftest" / "speech-voxcpm2.mp3").is_file()


async def test_a_setting_a_newer_version_removed_does_not_block_saving(signed_in, app):
    """0.13.2-0.13.3 stored sound.speech_speed. The Sound form sends back the whole section it was given, and an
    unknown key is refused - so the stale key is dropped when settings.json is read, the rest kept."""
    hub = app.state.hub
    hub.settings.path.parent.mkdir(parents=True, exist_ok=True)
    hub.settings.path.write_text(json.dumps({"sound": {"speech_model_da": "roest-v3-turbo", "speech_speed": "faster"},
                                             "web": {"search_results": 5}}))
    hub.settings._data = hub.settings._load()                       # the Hub restarting after the update
    sound = (await signed_in.get("/hub/api/settings")).json()["settings"]["sound"]
    assert "speech_speed" not in sound and sound["speech_model_da"] == "roest-v3-turbo" and sound["music_model"] == ""
    assert hub.settings.get("web", "search_results") == 5
    r = await signed_in.put("/hub/api/settings", json={"section": "sound", "values": {**sound, "speech_model": ""}})
    assert r.status_code == 200, r.text
    assert "speech_speed" not in json.loads(hub.settings.path.read_text())["sound"]
    r = await signed_in.put("/hub/api/settings", json={"section": "sound", "values": {"speech_speed": "best"}})
    assert r.status_code == 400                                      # still refused when sent


async def test_the_self_tests_speech_samples_play_in_settings(signed_in, app):
    """selftest --speech leaves data/selftest/speech-<model>.mp3 and speech.json; the Sound settings list and play
    them - for the owner only."""
    from .mocks import silent_mp3
    folder = app.state.hub.env.data_dir / "selftest"
    folder.mkdir(parents=True, exist_ok=True)
    runs = [("roest-v3", "Røst v3", 5.75), ("roest-v3-turbo", "Røst v3 Turbo", 3.9),
            ("chatterbox-multilingual-v3", "Chatterbox Multilingual V3", 5.6)]
    for model, _, _ in runs:
        (folder / f"speech-{model}.mp3").write_bytes(silent_mp3(1.0))
    (folder / "speech-roest-v3-faster.mp3").write_bytes(silent_mp3(1.0))           # left by a 0.13.2-0.13.3 run
    (folder / "notes.txt").write_text("not a sample")
    assert (await signed_in.get("/hub/api/sound/samples")).json()["samples"] == []    # no list (0.13.1): none
    (folder / "speech.json").write_text(json.dumps({"at": "2026-10-24 09:30", "cpu": "AMD Ryzen 9 5950X (avx2)",
                                                    "threads": 10, "samples": [
        *({"file": f"speech-{m}.mp3", "model": m, "name": n, "text": "Og her kommer en sætning mere.", "seconds": 3.4,
           "compute": round(3.4 * f, 1), "factor": f, "capped": m == "chatterbox-multilingual-v3"} for m, n, f in runs),
        {"file": "speech-roest-v3-faster.mp3", "model": "roest-v3", "name": "Røst v3", "setting": "faster"},
        {"file": "speech-gone.mp3", "model": "gone", "name": "Gone"},                  # its file is not there
        {"file": "../hub.db", "model": "x"}]}))
    r = await signed_in.get("/hub/api/sound/samples")
    assert r.status_code == 200, r.text
    data = r.json()
    assert (data["at"], data["threads"]) == ("2026-10-24 09:30", 10)
    assert [s["model"] for s in data["samples"]] == [m for m, _, _ in runs]           # the speed runs are gone
    assert data["samples"][2]["capped"] is True and data["samples"][0]["factor"] == 5.75
    assert "setting" not in data["samples"][0]
    r = await signed_in.get("/hub/api/sound/samples/speech-roest-v3-turbo.mp3")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content[:2] == b"\xff\xfb"
    for bad in ("notes.txt", "..%2Fhub.db", "speech-x.mp3", "speech-..%2F..%2Fhub.db.mp3"):
        assert (await signed_in.get(f"/hub/api/sound/samples/{bad}")).status_code == 404, bad
    await add_person(signed_in)
    async with client_from(app) as phone:
        await sign_in(phone)
        assert (await phone.get("/hub/api/sound/samples")).status_code == 403


async def test_speech_errors_are_reported(signed_in, app, fakes):
    install(app, "roest-v3")
    c = await new_chat(signed_in)

    async def call(args: dict) -> dict:
        fakes.llama["requests"].clear()
        fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": args}]}, {"content": "?"}]
        return tool_result(await finish(app, await say(signed_in, c["id"], "Speak")))

    res = await call({"text": "Hej", "language": "da", "voice": "bob"})
    assert not res["ok"] and "no voice called 'bob' (its voices: mic, nic)" in res["text"]
    res = await call({"text": "Hej", "language": "da", "voice": "clips/missing.wav"})
    assert not res["ok"] and "No such voice clip" in res["text"]
    folder = chat_dir(app, c["id"])
    (folder / "notes.mp3").write_bytes(b"not audio")
    fakes.sandbox["handler"] = lambda body: {"exit_code": 1, "stdout": "", "timed_out": False, "duration_ms": 5,
                                             "stderr": "notes.mp3: Invalid data found when processing input\n"}
    res = await call({"text": "Hej", "language": "da", "voice": "notes.mp3"})
    assert not res["ok"] and "could not be read (notes.mp3: Invalid data found when processing input)" in res["text"]
    fakes.sandbox.pop("handler")
    res = await call({"text": "Hej", "language": "da", "save_as": "hej.aiff"})
    assert not res["ok"] and "save_as must end in .mp3, .wav, .flac, .ogg" in res["text"]
    res = await call({"text": "Hej", "language": "da", "model": "chatterbox-multilingual-v3"})
    assert not res["ok"] and "Chatterbox Multilingual V3 is not downloaded" in res["text"]
    fakes.speech["error"] = "the voice clip is shorter than two seconds"
    res = await call({"text": "Hej", "language": "da"})
    assert not res["ok"] and "Speech failed: the voice clip is shorter than two seconds" in res["text"]
    fakes.speech.pop("error")
    fakes.speech["refuse"] = "there is no text to speak"
    res = await call({"text": "Hej", "language": "da"})
    assert not res["ok"] and "there is no text to speak" in res["text"]
    fakes.speech.pop("refuse")
    app.state.router.transports.pop("speech:7100")                                 # the service is down
    res = await call({"text": "Hej", "language": "da"})
    assert not res["ok"] and "the speech service is not answering" in res["text"]


# ---------------------------------------------------------------- music and sound effects

async def test_a_song_is_made_on_the_card_and_saved(signed_in, app, fakes):
    install(app, "ace-step-1.5-xl-turbo")
    lyrics = "[verse]\nVi spiller på is\n[chorus]\nJegerup, Jegerup!"
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "music_generate", "arguments": {
            "prompt": "upbeat Danish stadium rock, male vocals, crowd chants", "lyrics": lyrics, "duration": 45,
            "bpm": 132, "key": "a minor", "language": "da", "seed": 3, "save_as": "jegerup.mp3"}}]},
        {"content": "Here: **jegerup.mp3**."}, {"content": "Song"}]
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "Make a club song"))
    assert run.status == "done", run.events[-1]
    g = fakes.comfy["prompts"][0]
    nodes = {n["class_type"]: n["inputs"] for n in g.values()}
    assert nodes["UNETLoader"]["unet_name"] == "acestep_v1.5_xl_turbo_bf16.safetensors"
    assert (nodes["DualCLIPLoader"]["clip_name1"], nodes["DualCLIPLoader"]["clip_name2"],
            nodes["DualCLIPLoader"]["type"]) == ("qwen_0.6b_ace15.safetensors", "qwen_4b_ace15.safetensors", "ace")
    enc = nodes["TextEncodeAceStepAudio1.5"]
    assert (enc["lyrics"], enc["bpm"], enc["keyscale"], enc["language"], enc["duration"], enc["timesignature"],
            enc["seed"]) == (lyrics, 132, "A minor", "da", 45.0, "4", 3)
    assert nodes["EmptyAceStep1.5LatentAudio"]["seconds"] == 45.0
    sampler = nodes["KSampler"]
    assert (sampler["steps"], sampler["cfg"], sampler["sampler_name"]) == (8, 1.0, "euler")
    assert nodes["ModelSamplingAuraFlow"]["shift"] == 3.0
    assert (nodes["SaveAudioAdvanced"]["format"], nodes["SaveAudioAdvanced"]["format.quality"]) == ("mp3", "V0")
    starts = [s["name"] for s in fakes.sup["starts"]]
    assert starts.count("main") == 2                                   # loaded, ComfyUI, loaded again
    res = tool_result(run)
    assert res["ok"] and "Saved jegerup.mp3: 45 s, ACE-Step 1.5 XL Turbo - 132 BPM, A minor, 4/4, lyrics in da" in \
        res["text"], res
    assert (chat_dir(app, c["id"]) / "jegerup.mp3").read_bytes()[:2] == b"\xff\xfb"


async def test_in_a_project_a_song_goes_to_audio_and_settings_choose_the_model(signed_in, app, fakes):
    install(app, "ace-step-1.5-xl-turbo", "ace-step-1.5-turbo")
    r = await signed_in.put("/hub/api/settings", json={"section": "sound", "values": {"music_model":
                                                                                      "ace-step-1.5-turbo"}})
    assert r.status_code == 200, r.text
    p = (await signed_in.post("/hub/api/projects", json={"name": "Club"})).json()
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "music_generate", "arguments": {"prompt": "calm piano"}}]},
        {"content": "Done."}, {"content": "Piano"}]
    c = await new_chat(signed_in, project_id=p["id"])
    run = await finish(app, await say(signed_in, c["id"], "Some calm piano"))
    g = fakes.comfy["prompts"][0]
    nodes = {n["class_type"]: n["inputs"] for n in g.values()}
    assert nodes["UNETLoader"]["unet_name"] == "acestep_v1.5_turbo.safetensors"
    assert nodes["DualCLIPLoader"]["clip_name2"] == "qwen_1.7b_ace15.safetensors"
    assert nodes["TextEncodeAceStepAudio1.5"]["lyrics"] == "[Instrumental]"        # no lyrics: an instrumental
    res = tool_result(run)
    assert res["ok"] and "Saved hub/audio/calm-piano.mp3: 60 s" in res["text"] and "instrumental" in res["text"], res
    folder = app.state.hub.env.workspace_dir / "projects" / str(p["id"])
    assert (folder / "hub" / "audio" / "calm-piano.mp3").is_file()     # hub/: the assistant's (0.40.0)
    desc = tools_offered(fakes, 0)["music_generate"]["description"]
    assert "ace-step-1.5-turbo: ACE-Step 1.5 Turbo (used without model)" in desc
    # save_as as a sandbox path lands where it says, and a folder gets a name from the prompt
    for save_as, saved in ((f"/workspace/projects/{p['id']}/audio/intro.mp3", "audio/intro.mp3"),
                           ("jingles/", "jingles/calm-piano.mp3"), ("hub/audio", "hub/audio/calm-piano-2.mp3")):
        fakes.llama["requests"].clear()
        fakes.llama["replies"] = [{"tool_calls": [{"name": "music_generate", "arguments": {
            "prompt": "calm piano", "save_as": save_as}}]}, {"content": "Done."}]
        res = tool_result(await finish(app, await say(signed_in, c["id"], "Again")))
        assert res["ok"] and res["text"].startswith(f"Saved {saved}: 60 s"), (save_as, res)
        assert (folder / saved).is_file()
    assert not (folder / "workspace").exists()


async def test_sound_effects_with_stable_audio(signed_in, app, fakes):
    install(app, "stable-audio-3-medium")
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "sound_generate", "arguments": {
            "prompt": "Ice hockey arena horn at the end of a period, loud, huge echoing hall", "duration": 3,
            "save_as": "horn.flac"}}]},
        {"content": "Done."}, {"content": "Horn"}]
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "A period horn"))
    g = fakes.comfy["prompts"][0]
    nodes = {n["class_type"]: n["inputs"] for n in g.values()}
    assert nodes["CheckpointLoaderSimple"]["ckpt_name"] == "stable_audio_3_medium.safetensors"
    assert (nodes["CLIPLoader"]["clip_name"], nodes["CLIPLoader"]["type"]) == ("t5gemma_b_b_ul2.safetensors",
                                                                               "stable_audio")
    texts = [n["inputs"]["text"] for n in g.values() if n["class_type"] == "CLIPTextEncode"]
    assert texts == ["TrackType: SFX, Ice hockey arena horn at the end of a period, loud, huge echoing hall. "
                     "Length: 3 seconds", ""]
    assert nodes["EmptyLatentAudio"]["seconds"] == 3.0
    assert (nodes["KSampler"]["sampler_name"], nodes["KSampler"]["steps"], nodes["KSampler"]["cfg"]) == ("lcm", 8, 1.0)
    assert nodes["SaveAudioAdvanced"]["format"] == "flac" and "format.quality" not in nodes["SaveAudioAdvanced"]
    res = tool_result(run)
    assert res["ok"] and res["text"].startswith("Saved horn.flac: 3 s, Stable Audio 3 Medium"), res
    assert (chat_dir(app, c["id"]) / "horn.flac").is_file()
    # a ComfyUI without the nodes says what to do
    fakes.comfy["missing_nodes"] = ["EmptyLatentAudio"]
    app.state.hub.comfy._object_info = None
    fakes.llama["requests"].clear()
    fakes.llama["replies"] = [fakes.llama["replies"][0], {"content": "?"}]
    run = await finish(app, await say(signed_in, c["id"], "Again"))
    res = tool_result(run)
    assert not res["ok"] and "ComfyUI does not know these nodes: EmptyLatentAudio - update ComfyUI" in res["text"]


async def test_a_persons_sound_goes_to_her_device_and_comfyui_keeps_nothing(signed_in, app, fakes, tmp_path):
    hub = app.state.hub
    hub.comfy.files = fakes.comfy["files"] = tmp_path / "comfy"
    install(app, "stable-audio-3-medium", "roest-v3")
    await add_person(signed_in)
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "sound_generate", "arguments": {"prompt": "goal horn", "duration": 2}}]},
        {"tool_calls": [{"name": "speech_generate", "arguments": {"text": "Mål!", "language": "da",
                                                                  "voice": ".hub/attachments/me.wav"}}]},
        # a long FLAC would be too big to reach her device: refused before the card works on it
        {"tool_calls": [{"name": "sound_generate", "arguments": {"prompt": "rain on a roof", "duration": 300,
                                                                 "save_as": "rain.flac"}}]},
        {"content": "Both ready."}]
    seen: list[dict] = []

    def ffmpeg(body):                                   # her clip is converted in the sandbox, confined to her turn
        seen.append(body)
        dst = shlex.split(body["cmd"])[-1]
        (hub.env.workspace_dir / dst.removeprefix("/workspace/")).write_bytes(wav_tone(6))
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_ms": 5, "truncated": False}

    fakes.sandbox["handler"] = ffmpeg
    async with client_from(app) as phone:
        await sign_in(phone)
        res = await turn(app, phone, {"title": "Goal", "messages": [user_msg("A goal horn and my voice saying goal")],
                                      "files": [{"path": ".hub/attachments/me.wav", "mime": "audio/wav",
                                                 "data": base64.b64encode(wav_tone(7)).decode()}]})
        assert res["status"] == "done", res
        names = {f["path"] for f in res["files"]}
        assert names == {"goal-horn.mp3", "maal.mp3"}
        results = json.dumps([b for m in res["messages"] for b in m["content"] if b["type"] == "tool_result"])
        assert "a FLAC file of 300 s would be too big to reach the user's device" in results
        assert len(fakes.comfy["prompts"]) == 1
        card = {f["path"] for f in next(s for s in res["steps"] if s["type"] == "files")["files"]}
        assert card == names
        r = await phone.get(f"/hub/api/device/turns/{res['id']}/file", params={"path": "maal.mp3"})
        assert r.content[:2] == b"\xff\xfb"
        await phone.post(f"/hub/api/device/turns/{res['id']}/done", headers={"Origin": "http://hub"})
    assert fakes.comfy["history_deleted"] == ["p1"]                     # the prompt and the file name
    assert not any((tmp_path / "comfy").rglob("*.mp3"))                 # and the sound in its output folder
    spoken = fakes.speech["requests"][0]
    assert spoken["text"] == "Mål!" and spoken["voice"]["audio"]
    assert spoken["cache_voice"] is False                                # her voice is not kept in the service
    root = seen[0]["confine"]["root"]
    assert root.startswith("/workspace/device/") and seen[0]["confine"]["require"] is True
    assert f"-i {root}/.hub/attachments/me.wav" in seen[0]["cmd"]


async def test_a_file_too_big_for_her_device_is_said_so(signed_in, app, fakes, monkeypatch):
    from app.agent import device
    monkeypatch.setattr(device, "MAX_OUT_FILE", 4096)                  # 25 MB in real life
    install(app, "roest-v3")
    await add_person(signed_in)
    fakes.llama["replies"] = [{"tool_calls": [{"name": "speech_generate", "arguments": {
        "text": "Mål til Jegerup! " * 6, "language": "da"}}]}, {"content": "Here."}]
    async with client_from(app) as phone:
        await sign_in(phone)
        res = await turn(app, phone, {"title": "Big", "messages": [user_msg("Say it")]})
    results = json.dumps([b for m in res["messages"] for b in m["content"] if b["type"] == "tool_result"])
    assert "a file may have to reach the user's device in this chat, so it will not get there" in results
    assert "The user can play it under your answer" not in results


# ---------------------------------------------------------------- pieces

def test_graphs_and_prompts():
    assert W.ace_key("F#m") == "F# minor" and W.ace_key("bb") == "Bb major" and W.ace_key("H-dur") == "C major"
    g = W.ace_step(caption="x", lyrics="", seconds=900, seed=2**64, bpm=999, key="e minor", time_signature=7,
                   language="xx", unet="u", text_encoder="t", planner="p", vae="v", fmt="ogg")
    enc = g["5"]["inputs"]
    assert (enc["duration"], enc["bpm"], enc["timesignature"], enc["language"]) == (600.0, 300, "4", "unknown")
    assert enc["seed"] < 2**63 and g["10"]["inputs"]["format"] == "opus"
    assert W.sa3_prompt("Rain on a tin roof.", "ambience", 12.4) == \
        "TrackType: SFX, Rain on a tin roof. Length: 12 seconds"
    assert W.sa3_prompt("Lo-fi drum loop", "loop", 8, bpm=80) == \
        "TrackType: Instrument, Lo-fi drum loop. BPM: 80. Length: 8 seconds"
    assert W.sa3_prompt("TrackType: Music, jazz. Length: 30 seconds", "music", 30) == \
        "TrackType: Music, jazz. Length: 30 seconds"
    assert slug("Tredive sekunder tilbage!") == "tredive-sekunder-tilbage" and slug("Mål på ø!") == "maal-paa-oe"
    assert slug("!!!") == "audio" and len(slug("ord " * 40)) <= 48


def test_a_voice_is_heard_as_low_or_high(tmp_path):
    for hz, label in ((100, "male voice"), (125, "male voice"), (190, "female voice"), (240, "female voice")):
        p = tmp_path / f"{hz}.wav"
        p.write_bytes(_voiced(hz))
        assert abs(median_pitch(p) - hz) < hz * 0.06 and describe_voice(p) == label
    noise = tmp_path / "noise.wav"
    import numpy as np
    import wave
    with wave.open(str(noise), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((np.random.default_rng(1).normal(0, 3000, 24000 * 3)).astype(np.int16).tobytes())
    assert describe_voice(noise) == "" and describe_voice(tmp_path / "missing.wav") == ""


def _speech_server():
    spec = importlib.util.spec_from_file_location("speech_server", ROOT / "services" / "speech" / "server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _wav(tag: int, bits: int, frames: bytes, channels: int = 1, rate: int = 24000, extensible: bool = False,
         before_data: bytes = b"", data_size: int | None = None) -> bytes:
    """A WAV with any format tag and sample size; extensible puts the tag in the sub-format GUID."""
    import struct
    align = channels * bits // 8
    if extensible:
        fmt = struct.pack("<HHIIHHHHI", 0xFFFE, channels, rate, rate * align, align, bits, 22, bits, 0) + \
            struct.pack("<H", tag) + b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
    else:
        fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * align, align, bits)
    body = b"fmt " + struct.pack("<I", len(fmt)) + fmt + before_data + b"data" + \
        struct.pack("<I", len(frames) if data_size is None else data_size) + frames
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body


def test_both_wav_readers_take_pcm_and_float_and_refuse_the_rest():
    """The Hub (voice labels) and the speech service (voices, clips) read WAVs with the same small reader: the
    Røst samples are 32-bit float, ffmpeg writes 16-bit PCM with a LIST chunk, other tools 24-bit or extensible."""
    import struct

    import numpy as np

    from app.audio.wavfile import parse_wav as hub_parse
    service_parse = _speech_server().parse_wav
    x = (0.5 * np.sin(2 * np.pi * 220 * np.arange(2400) / 24000)).astype(np.float32)
    s24 = (x * 8388607).astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    cases = {
        "8-bit": (_wav(1, 8, np.round(x * 127 + 128).astype(np.uint8).tobytes()), 1 / 64),
        "16-bit": (_wav(1, 16, (x * 32767).astype("<i2").tobytes()), 1e-4),
        "24-bit": (_wav(1, 24, s24), 1e-6),
        "32-bit": (_wav(1, 32, (x * 2147483647).astype("<i4").tobytes()), 1e-6),
        "float": (float_wav(x), 1e-7),
        "double": (_wav(3, 64, x.astype("<f8").tobytes()), 1e-7),
        "extensible 16-bit": (_wav(1, 16, (x * 32767).astype("<i2").tobytes(), extensible=True), 1e-4),
        "extensible float": (_wav(3, 32, x.astype("<f4").tobytes(), extensible=True), 1e-7),
        "stereo, mixed down": (_wav(1, 16, (np.stack([x, x], 1) * 32767).astype("<i2").tobytes(), channels=2), 1e-4),
        "an odd LIST chunk first, as ffmpeg": (_wav(1, 16, (x * 32767).astype("<i2").tobytes(), before_data=b"LIST" +
                                               struct.pack("<I", 3) + b"abc\x00"), 1e-4),
        "a data size from a stream": (_wav(1, 16, (x * 32767).astype("<i2").tobytes(), data_size=0xFFFFFFFF), 1e-4),
    }
    for name, (data, tol) in cases.items():
        for parse in (hub_parse, service_parse):
            got, rate = parse(data)
            assert rate == 24000 and got.dtype == np.float32 and len(got) == len(x), name
            assert float(np.max(np.abs(got - x))) <= tol, name
    got, _ = hub_parse(float_wav(np.concatenate([x] * 20)), max_seconds=1.0)
    assert len(got) == 24000
    nan = _wav(3, 32, np.array([np.nan, np.inf, -2.0, 0.25], "<f4").tobytes())
    assert service_parse(nan)[0].tolist() == [0.0, 0.0, -1.0, 0.25]
    pcm = (x * 32767).astype("<i2").tobytes()
    for bad in (b"not a wav at all", b"RIFF\x04\x00\x00\x00WAVE", _wav(2, 4, pcm), _wav(1, 12, pcm),
                _wav(1, 16, pcm, channels=0), _wav(1, 16, pcm, rate=1000), b"OggS" + bytes(100)):
        for parse in (hub_parse, service_parse):
            try:
                parse(bad)
                raise AssertionError(bad[:16])
            except ValueError as exc:
                assert "must be a WAV file" in str(exc)


def test_the_speech_service_keeps_a_clip_voice_only_when_asked():
    from collections import OrderedDict

    import numpy as np
    S = _speech_server()
    m = S.Model.__new__(S.Model)
    m.voices, m.default = OrderedDict(), None
    made: list[float] = []
    m._prepare = lambda clip, ex: made.append(ex) or object()
    clip = np.zeros(3 * 24000, np.float32)
    m.voice(clip, "hers", 0.5, cache=False)                             # a person's clip: used, not kept
    assert not m.voices
    mine = m.voice(clip, "mine", 0.5)
    assert list(m.voices) == ["mine:0.500"] and m.voice(clip, "mine", 0.5) is mine and len(made) == 2


def test_the_speech_service_cuts_text_into_pieces():
    S = _speech_server()
    text = ("Velkommen til kampen. Holdene er klar! Vi starter om lidt...\n\n"
            "Andet afsnit kommer her. " + "Dette er en meget lang sætning, som bliver ved og ved, " * 8 + "og slutter.")
    pieces = S.split_text(text, limit=120)
    assert all(len(p) <= 120 for p, _ in pieces)
    assert pieces[0] == ("Velkommen til kampen. Holdene er klar! Vi starter om lidt...", S.PARAGRAPH_PAUSE)
    assert pieces[-1][1] == 0.0 and all(pause == S.PAUSE for _, pause in pieces[1:-1])
    assert " ".join(p for p, _ in pieces).split() == text.split()           # nothing lost, nothing added
    assert S.split_text("  \n  ") == [] and S.split_text("Ja") == [("Ja", 0.0)]
    assert S.max_tokens("Ja") == 81 and S.max_tokens("x" * 1000) == 1000
    p = S.params({"temperature": 9, "top_k": 50, "exaggeration": None})
    assert p["temperature"] == 2.0 and p["top_k"] == 50 and p["exaggeration"] == 0.5
    import numpy as np
    wav = np.concatenate([np.zeros(24000), 0.3 * np.sin(np.arange(24000) / 5), np.zeros(12000)]).astype(np.float32)
    cut = S.trim(wav)
    assert 24000 <= len(cut) <= 24000 + 2 * 0.05 * 24000


def test_the_speech_service_files_stay_in_the_models_folder(tmp_path, monkeypatch):
    S = _speech_server()
    monkeypatch.setattr(S, "MODELS_ROOT", tmp_path)
    (tmp_path / "a.pt").write_bytes(b"x")
    assert S.inside_models(str(tmp_path / "a.pt")) == tmp_path / "a.pt"
    for bad in ("/etc/passwd", str(tmp_path / ".." / "x"), str(tmp_path / "missing.pt")):
        try:
            S.inside_models(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_the_check_hears_a_cut_end_and_lets_a_sloppy_good_take_pass():
    """0.118.0, Søren: "Hvor er mon Alberte og Johanne?" came out "Hvor mon Alberth og Joh". What Røst v3's
    recognition heard of real Røst v3 Turbo takes (measured here, 2026-12-04): the cut ones fail on their last word,
    the good ones pass though the recognition mangles names and joins words."""
    S = _speech_server()
    said = "Hvor er mon Alberte og Johanne?"
    cut = S.heard_against(said, "hvor mon al berte og i")                     # seed 1004: cut after "og"
    assert not cut["ok"] and cut["tail"] == 0.0 and cut["whole"] >= 0.7       # most of it was there - the end not
    joh = S.heard_against(said, "hvor mon alberth og joh")                     # what Søren heard
    assert not joh["ok"] and (joh["tail"], joh["end"]) == (0.429, 4)
    assert not S.heard_against(said, "hvor er mon alberte og jo e")["ok"]      # a stray letter is not the end
    for heard in ("hvor er mon alberte og johanne", "vomon alberte og johanne", "wormon alberte og johanne",
                  "hvor moen er bjerte og hjanne", "mormon alberte og janne"):  # "Janne": its end was heard
        assert S.heard_against(said, heard)["ok"], heard
    assert S.heard_against("Glædelig jul, Alberte og Johanne!", "ledelig hjul er et berte og johanne")["ok"]
    assert S.heard_against("Glædelig jul, Alberte og Johanne. Jeg er så glad for, at I er her.",
                           "gledehjul at berte og johanne jeg er så glad for at i er har")["ok"]  # "har": tail 0.67
    assert not S.heard_against("Det bliver mørkt.", "det bliver vagt")["ok"]
    assert not S.heard_against("Velkommen hjem.", "")["ok"]                    # nothing heard
    assert S.heard_against("...", "hm")["ok"]                                    # nothing to hear
    assert S.letters("Æble-GRØD, 2 skåle!") == "æblegrødtoskåle"
    # 0.128.0: numbers heard as digits - Søren's line was heard as "... kun 20 år" and spoken three times
    assert S.heard_against("Hej! Jeg er Gammel nisse, og jeg er kun tyve år!",
                           "hej jeg er gammel nisse og jeg er kun 20 år")["ok"]
    assert [S.da_number(n) for n in (0, 1, 17, 20, 21, 45, 99, 100, 101, 250, 1000, 2026)] == [
        "nul", "en", "sytten", "tyve", "enogtyve", "femogfyrre", "nioghalvfems", "hundrede", "hundrede og en",
        "to hundrede og halvtreds", "tusind", "to tusind og seksogtyve"]
    # a last word of one or two letters is judged with the word before it
    assert not S.heard_against("Kom hjem til os.", "kom hjem t")["ok"]


def _takes(heard_as: list[str | None]):
    """Fakes for best_take: take n is "take n"; the check hears heard_as[n] (None: it cannot listen)."""
    S = _speech_server()
    made: list[int] = []
    sent: list[dict] = []

    async def run(fn, *args):
        return fn(*args)

    def one(attempt):
        made.append(attempt)
        return f"take {attempt}", {"tokens": 10 + attempt, "stopped": True}

    def heard(wav):
        n = int(wav.split()[-1])
        if heard_as[n] is None:
            return None
        return heard_as[n], S.heard_against("Hvor er mon Alberte og Johanne?", heard_as[n])

    async def send(ev):
        sent.append(ev)

    return S, run, one, heard, send, made, sent


async def test_a_take_cut_short_is_said_again_and_the_best_kept():
    good, cut, joh = "hvor er mon alberte og johanne", "hvor mon al berte og i", "hvor mon alberth og joh"
    # the first take is fine: said once, heard once
    S, run, one, heard, send, made, sent = _takes([good])
    checked = {"pieces": 0, "again": 0, "unsure": []}
    wav, st, listening = await S.best_take(run, one, heard, send, checked, "Hvor er mon Alberte og Johanne?", 0, 1)
    assert (wav, made, sent, listening) == ("take 0", [0], [], True)
    assert checked == {"pieces": 1, "again": 0, "unsure": [], "heard": [good]}
    # cut, then Søren's "... og Joh", then right - the third is kept, and the Hub hears about each try
    S, run, one, heard, send, made, sent = _takes([cut, joh, good])
    checked = {"pieces": 0, "again": 0, "unsure": []}
    wav, st, listening = await S.best_take(run, one, heard, send, checked, "Hvor er mon Alberte og Johanne?", 2, 5)
    assert (wav, st["tokens"], made) == ("take 2", 12, [0, 1, 2])
    assert [(e["event"], e["piece"], e["pieces"], e["heard"], e["attempt"]) for e in sent] == [
        ("again", 3, 5, cut, 2), ("again", 3, 5, joh, 3)]
    assert checked == {"pieces": 1, "again": 2, "unsure": [], "heard": [good]}
    # never right: CHECK_TRIES takes, the one that came closest kept, and the piece named as unsure
    S, run, one, heard, send, made, sent = _takes([cut, joh, cut])
    checked = {"pieces": 0, "again": 0, "unsure": []}
    wav, st, listening = await S.best_take(run, one, heard, send, checked, "Hvor er mon Alberte og Johanne?", 0, 1)
    assert (wav, made, S.CHECK_TRIES) == ("take 1", [0, 1, 2], 3)
    assert checked["unsure"] == [{"piece": "Hvor er mon Alberte og Johanne?", "heard": joh}]
    # a check that cannot listen keeps the take in hand and stops checking - speech without the check
    S, run, one, heard, send, made, sent = _takes([cut, None])
    checked = {"pieces": 0, "again": 0, "unsure": []}
    wav, st, listening = await S.best_take(run, one, heard, send, checked, "Hvor er mon Alberte og Johanne?", 0, 1)
    assert (wav, made, listening) == ("take 0", [0, 1], False) and checked["unsure"][0]["heard"] == cut
    S, run, one, heard, send, made, sent = _takes([None])
    checked = {"pieces": 0, "again": 0, "unsure": []}
    assert await S.best_take(run, one, heard, send, checked, "x", 0, 1) == ("take 0", {"tokens": 10, "stopped": True},
                                                                            False)
    assert checked == {"pieces": 0, "again": 0, "unsure": []}
    # without the check: one take
    S, run, one, heard, send, made, sent = _takes([cut])
    assert (await S.best_take(run, one, None, send, checked, "x", 0, 1))[0] == "take 0" and made == [0]


def test_the_speech_service_loads_voxcpm2_alone_and_keeps_a_style_in_one_pair_of_brackets(monkeypatch):
    """VoxCPM2 (0.119.0) takes every model slot - 6 GB beside a Chatterbox model and the check comes too close to
    the container's 12 GB - and its folder is the only file a request gives. A style loses brackets of its own."""
    S = _speech_server()
    assert S.FAMILIES["voxcpm2"].roles == ("dir",) and S.FAMILIES["voxcpm2"].slots == S.MAX_MODELS == 2
    assert S.FAMILIES["chatterbox-turbo"].slots == 1
    assert S.clean_style("sad (very) quiet") == "sad, very, quiet" and S.clean_style("(happy)") == "happy"
    assert S.clean_style("An old man,  deep\n and warm.") == "An old man, deep and warm." and S.clean_style(None) == ""
    try:
        S.clean_style("x" * 301)
        raise AssertionError("too long")
    except ValueError as exc:
        assert "at most 300" in str(exc)
    built: list[str] = []

    def fake(family, slots):
        class Fake:
            roles = ("dir",)

            def __init__(self, files):
                built.append(files["dir"])
        Fake.family, Fake.slots = family, slots
        return Fake

    monkeypatch.setattr(S, "FAMILIES", {"small": fake("small", 1), "big": fake("big", 2)})
    monkeypatch.setattr(S, "inside_models", lambda p: p)
    monkeypatch.setattr(S, "give_back_memory", lambda: None)
    sp = S.Speaker(1)
    for family, folder in (("small", "a"), ("small", "b")):
        sp.model({"key": folder, "family": family, "files": {"dir": folder}})
    assert sp.loaded() == ["a", "b"]                                   # two small ones fit
    sp.model({"key": "vox", "family": "big", "files": {"dir": "vox"}})
    assert sp.loaded() == ["vox"]                                      # the big one alone
    sp.model({"key": "a", "family": "small", "files": {"dir": "a"}})
    assert sp.loaded() == ["a"] and built == ["a", "b", "vox", "a"]
    try:
        sp.model({"key": "x", "family": "small", "files": {}})
        raise AssertionError("no folder")
    except ValueError as exc:
        assert "the model's dir file is not given" in str(exc)
    sp.pool.shutdown()


def test_a_voice_made_from_words_keeps_its_sound_through_a_long_text():
    """VoxCPM2 makes a new voice each time it reads a description, so a request's later pieces clone its earlier
    ones - a reference that grows to ADOPT_SECONDS, then stays. A clip's voice (kept between requests) is never
    changed by a request."""
    import numpy as np
    S = _speech_server()
    m = S.VoxCPM2.__new__(S.VoxCPM2)
    m._reference = lambda wav: {"seconds": round(len(wav) / S.SR, 2)}
    v = S.Voice(None, {})
    m.adopt(v, np.zeros(int(1.5 * S.SR), np.float32))
    assert "cache" not in v.gen                                          # 1.65 s with the pause: too short
    m.adopt(v, np.zeros(3 * S.SR, np.float32))
    assert v.gen["cache"] == {"seconds": 4.8} and not v.gen.get("fixed")
    m.adopt(v, np.zeros(6 * S.SR, np.float32))
    assert v.gen["cache"] == {"seconds": 10.95} and v.gen["fixed"] and "so_far" not in v.gen
    m.adopt(v, np.zeros(5 * S.SR, np.float32))
    assert v.gen["cache"] == {"seconds": 10.95}                          # fixed from then on
    clip = S.Voice(None, {"cache": {"seconds": 9.8}, "fixed": True})
    m.adopt(clip, np.zeros(5 * S.SR, np.float32))
    assert clip.gen == {"cache": {"seconds": 9.8}, "fixed": True}
    m.adopt(None, np.zeros(S.SR, np.float32))                            # a model without a voice object


def test_the_compose_file_runs_the_speech_service_without_the_gpu():
    text = (ROOT / "deploy" / "docker-compose.yml").read_text()
    speech = text.split("\n  speech:\n", 1)[1].split("\n\n  ", 1)[0]
    assert "<<: *gpu" not in speech and "/dev/kfd" not in speech
    # models/ read-only, not models/speech: Docker would make a missing mount folder as root on the first update
    assert "/models:/models:ro" in speech and "models/speech:" not in speech
    nets = speech.split("\n    networks:", 1)[1]
    assert nets == "\n      inner:\n        ipv4_address: 172.31.251.13"            # no way out (0.15.0)
    # no hard CPU cap: one above the VM's cores stops the container from starting
    assert "cpus:" not in speech and "cpu_shares:" in speech
    assert "HUB_SPEECH_URL: http://speech:7100" in text
    assert json.loads((ROOT / "backend" / "app" / "catalog" / "models.json").read_text())["audio"]
