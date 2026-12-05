"""Talking shots (0.112.0, after 0.111.0's characters - Søren: "... som jeg kan bruge til at lave en video, med tale?"):
Wan 2.2 S2V moves a keyframe by a voice. The speaker's lines, each at its time in the shot, are made into one voice in
the sandbox; the graph follows ComfyUI's template (chunks of 77 frames, the extend node for more, the first-frame
fix); the clip is stamped with the lines' takes, so a line spoken again makes it out of date."""
from __future__ import annotations

import json
import zipfile
import io
import shutil
import subprocess

import pytest

from app.movies import cut as C
from app.movies import studio as S
from app.video import workflows as W

from .test_audio import install
from .test_loras import ORIGIN
from .test_movies import API, BLUE, STORY, done, ok, series, story_writer
from .test_movies_sound import SCRATCH, _clip, answer
from .mocks import _png


def kinds(graph: dict) -> list[str]:
    return sorted(n["class_type"] for n in graph.values())


def node(graph: dict, kind: str) -> list[dict]:
    return [n["inputs"] for n in graph.values() if n["class_type"] == kind]


def test_the_graph_follows_the_template_in_chunks():
    assert (W.s2v_chunk_frames(), W.s2v_made(1), W.s2v_made(2)) == (80, 78, 158)
    # up to a quarter of a second short rather than a whole chunk more (the cut holds the last frame): 5 s in one, 6 s
    # and 10 s in two
    assert [W.s2v_chunks(f) for f in (16, 76, 80, 82, 83, 96, 156, 160, 162, 163)] == [1, 1, 1, 1, 2, 2, 2, 2, 2, 3]
    common = dict(prompt="Mor raises her fork", negative_prompt="", width=480, height=848, seed=7, unet="s2v.st",
                  audio_encoder="wav2vec2.st", text_encoder="umt5.st", vae="wan_2.1_vae.st", image="kf.png",
                  audio="voice.flac")
    g = W.wan_s2v(frames=80, lora="lightx2v.st", **common)
    assert kinds(g).count("KSampler") == 1 and "WanSoundImageToVideoExtend" not in kinds(g)
    assert node(g, "LoraLoaderModelOnly") == [{"model": ["1", 0], "lora_name": "lightx2v.st", "strength_model": 1.0}]
    assert node(g, "ModelSamplingSD3")[0]["shift"] == 8.0
    assert node(g, "CLIPLoader") == [{"clip_name": "umt5.st", "type": "wan", "device": "default"}]
    assert node(g, "AudioEncoderLoader") == [{"audio_encoder_name": "wav2vec2.st"}]
    assert node(g, "LoadAudio") == [{"audio": "voice.flac"}]
    s2v = node(g, "WanSoundImageToVideo")[0]
    assert (s2v["width"], s2v["height"], s2v["length"], s2v["ref_image"], s2v["audio_encoder_output"]) == \
        (480, 848, 77, ["8", 0], ["11", 0])
    k = node(g, "KSampler")[0]
    assert (k["steps"], k["cfg"], k["sampler_name"], k["scheduler"], k["latent_image"]) == (4, 1.0, "uni_pc", "simple",
                                                                                              ["12", 2])
    # the template's fix: the first latent frame doubled, three frames dropped; 78 of the 80 made, all kept
    assert node(g, "LatentCut") == [{"samples": ["13", 0], "dim": "t", "index": 0, "amount": 1}]
    assert node(g, "ImageFromBatch") == [{"image": ["22", 0], "batch_index": 3, "length": 78}]
    assert node(g, "CreateVideo") == [{"images": ["23", 0], "fps": 16.0}]
    assert node(g, "VAEDecodeTiled")[0]["tile_size"] == 512
    # 10 s: one extension on the latent so far, joined on "t"; full quality has no LoRA and 20 steps at cfg 6
    g = W.wan_s2v(frames=160, steps=20, cfg=6.0, **common)
    assert "LoraLoaderModelOnly" not in kinds(g) and kinds(g).count("KSampler") == 2
    ext = node(g, "WanSoundImageToVideoExtend")[0]
    assert (ext["video_latent"], ext["length"], ext["positive"]) == (["13", 0], 77, ["6", 0])
    assert node(g, "LatentConcat")[0] == {"samples1": ["13", 0], "samples2": ["34", 0], "dim": "t"}
    assert node(g, "ImageFromBatch")[0]["length"] == 158 and W.s2v_samplers(g) == ["13", "34"]


def test_the_voice_is_the_speakers_lines_at_their_times():
    series = {"cast": [{"id": "c1", "name": "Far"}, {"id": "c2", "name": "Mor"}]}
    shot = {"characters": ["c2"], "seconds": 6, "talk": True, "lines": [
        {"id": "l1", "who": "Narrator", "text": "Imens i køkkenet"},
        {"id": "l2", "who": "c2", "text": "Seriøst?", "audio": {"file": "e/a.mp3", "seconds": 1.0}},
        {"id": "l3", "who": "c1", "text": "Ja", "audio": {"file": "e/b.mp3", "seconds": 0.5}},
        {"id": "l4", "who": "c2", "text": "Nej!", "at": 4.0, "audio": {"file": "e/c.mp3", "seconds": 0.8}}]}
    # Far is not in the picture: Mor speaks; the narrator and Far are heard over it
    assert C.talker(series, shot) == "c2"
    assert [(p["line"]["id"], round(p["start"], 2)) for p in C.talk_lines(series, shot)] == [("l2", 1.75), ("l4", 4.0)]
    env = {"s2v": "wan2.2-s2v-14b"}
    assert C.talk_state(series, shot, env) == "ready" and C.talk_state(series, shot, {"s2v": ""}) == "no_model"
    assert C.talk_state(series, {**shot, "characters": ["c1"], "lines": shot["lines"][:1]}, env) == "no_speaker"
    # 0.128.0: not a talking shot, but Mor speaks in it - said when a model could move her lips
    assert C.talk_state(series, {**shot, "talk": False}, env) == "silent"
    assert C.talk_state(series, {**shot, "talk": False}, {"s2v": ""}) == "off"
    assert C.talk_state(series, {**shot, "talk": False, "characters": ["c1"], "lines": shot["lines"][:1]}, env) == "off"
    cmd = C.voice_command(C.talk_lines(series, shot), 6.0)
    assert cmd.startswith("ffmpeg -nostdin -v error -y -i v1.mp3 -i v2.mp3 -filter_complex ")
    assert "adelay=delays=1750:all=1,asetpts=N/SR/TB[a0]" in cmd and "adelay=delays=4000:all=1,asetpts=N/SR/TB[a1]" in cmd
    assert "amix=inputs=2:duration=longest:normalize=0,apad=whole_dur=6.000,atrim=duration=6.000[out]" in cmd
    assert cmd.endswith("-ac 1 -ar 16000 -c:a flac voice.flac")
    # a shot that does not talk keeps the stamp it always had
    plain = {"keyframe": "e/k.png", "motion": "he waves", "seconds": 5.0, "lines": []}
    st = {"style": {**S.DEFAULT_STYLE}, "cast": series["cast"]}
    assert S.clip_stamp(st, plain, {**S.env_of(st), "video": "v"}) == S._stamp(
        "clip", "e/k.png", "he waves", 5.0, S.DEFAULT_STYLE["words"], "v", "fast")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_the_voice_track_keeps_its_start(tmp_path):
    """0.125.0, from Søren's export: one line in a talking shot (no amix) made a voice track 4.828 s long for a 5 s
    shot, its line 0.17 s early - adelay's silence had no timestamp, and atrim cut the start. An mp3 from LAME (it
    starts 23 ms in, as the speech service's do) at 0.3 s in a 5 s shot: 5.000 s, the tone at 0.30 s."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=1000:duration=1:sample_rate=24000",
                    "-c:a", "libmp3lame", "-b:a", "64k", "v1.mp3"], cwd=tmp_path, check=True)
    subprocess.run(C.voice_command([{"start": 0.3}], 5.0), shell=True, cwd=tmp_path, check=True)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "voice.flac", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         cwd=tmp_path, capture_output=True, check=True).stdout
    samples = [int.from_bytes(raw[i:i + 2], "little", signed=True) for i in range(0, len(raw), 2)]
    assert len(samples) == 80000                                  # 5.000 s at 16 kHz
    first = next(i for i, v in enumerate(samples) if abs(v) > 3000)
    assert abs(first / 16000 - 0.3) < 0.01, first / 16000


async def test_a_talking_shot_moves_the_speakers_lips_with_their_line(signed_in, app, fakes, tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed here")
    x = await series(signed_in, app)
    sid = x["sid"]
    install(app, "wan2.2-5b", "roest-v3")
    talky = {"shots": [STORY["shots"][0], {**STORY["shots"][1], "talking": True}, STORY["shots"][2]]}
    # without a speech-to-video model: the rules keep speakers out of the picture, and no shot talks
    s = await ok(await signed_in.post(f"{API}/{sid}/episodes", json={"title": "Kagen", "premise": "Far vil have kage."},
                                      headers=ORIGIN))
    eid = s["new_episode"]
    seen: dict = {}
    fakes.llama["responder"] = story_writer(seen, talky)
    await ok(await signed_in.post(f"{API}/{sid}/episodes/{eid}/storyboard", json={}, headers=ORIGIN))
    await done(app, sid, f"storyboard:{eid}")
    text = seen["story"][-1]["messages"][0]["content"]
    assert "the video has no lip sync" in text and "talking: false - the video has no lip sync." in text
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert [sh["talk"] for sh in s["episodes"][0]["shots"]] == [False, False, False]
    assert s["style"]["rules"] == S.DEFAULT_RULES and "lip sync" not in S.DEFAULT_RULES
    assert (await ok(await signed_in.get(API)))["options"]["talk_model"] == ""
    # with one: the prompt lets them face the camera, and Mor's shot talks (she is in it and speaks)
    install(app, "wan2.2-s2v-14b")
    await ok(await signed_in.post(f"{API}/{sid}/episodes/{eid}/storyboard", json={"replace": True}, headers=ORIGIN))
    await done(app, sid, f"storyboard:{eid}")
    text = seen["story"][-1]["messages"][0]["content"]
    assert S.TALK_RULE in text and "talking: true when a character in the picture says the shot's lines" in text
    assert "the video cannot walk them across the picture" in text and "when they walk or move far" in text  # 0.129.1
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    e = s["episodes"][0]
    shots = e["shots"]
    assert [sh["talk"] for sh in shots] == [False, True, False]
    assert (shots[1]["talk_state"], shots[1]["speaker"]) == ("unspoken", "Mor")
    assert (await ok(await signed_in.get(API)))["options"]["talk_model"] == "Wan 2.2 14B speech to video"
    first, hid = shots[0]["id"], shots[1]["id"]
    base = f"{API}/{sid}/episodes/{eid}"
    await ok(await signed_in.patch(base, json={"approved": True}, headers=ORIGIN))
    fakes.comfy["pictures"] = [_png((16, 16), BLUE)]
    await ok(await signed_in.post(f"{base}/keyframes", json={"shots": [first, hid]}, headers=ORIGIN))
    await done(app, sid, f"keyframes:{eid}")
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    for n, h in ((0, first), (1, hid)):
        kf = s["episodes"][0]["shots"][n]["variants"][0]["file"]
        await ok(await signed_in.post(f"{base}/shots/{h}/pick", json={"file": kf}, headers=ORIGIN))
    # its lips move with its lines: not before they are spoken - asked for, it says so; the missing clips are made
    # without it
    r = await signed_in.post(f"{base}/clips", json={"shots": [hid]}, headers=ORIGIN)
    assert r.status_code == 400 and r.json()["detail"] == ("Speak the lines of shot 2 first (its Sound, 2 Lines) - its "
                                                           "talking clip moves the lips with them.")
    before = len(fakes.comfy["prompts"])
    await ok(await signed_in.post(f"{base}/clips", json={}, headers=ORIGIN))
    await done(app, sid, f"clips:{eid}")
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert [bool(sh["clip"]) for sh in s["episodes"][0]["shots"]] == [True, False, False]
    assert len(fakes.comfy["prompts"]) == before + 1 and "WanSoundImageToVideo" not in kinds(fakes.comfy["prompts"][-1])
    r = await signed_in.post(f"{base}/clips", json={}, headers=ORIGIN)
    assert r.status_code == 400 and r.json()["detail"].startswith("Speak the lines of shot 2 first")
    await ok(await signed_in.post(f"{base}/voices", json={}, headers=ORIGIN))
    await done(app, sid, f"voices:{eid}")
    ws = app.state.hub.env.workspace_dir
    ran: list[dict] = []

    def sandbox(body):                                    # the sandbox's ffmpeg, for real
        folder = ws / body["cwd"].removeprefix(SCRATCH)
        run = subprocess.run(["sh", "-c", body["cmd"]], cwd=folder, capture_output=True, text=True, timeout=120)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels:format=duration",
                                "-of", "json", str(folder / "voice.flac")], capture_output=True, text=True)
        ran.append({"body": body, "files": sorted(p.name for p in folder.iterdir()), "probe": json.loads(probe.stdout
                                                                                                         or "{}")})
        return answer(run.returncode, run.stderr)
    fakes.sandbox["handler"] = sandbox
    app.state.hub.comfy.files = fakes.comfy["files"] = tmp_path / "comfy"
    fakes.comfy["video_bytes"] = _clip(tmp_path / "talk.mp4", 2.0)
    before = len(fakes.comfy["prompts"])
    await ok(await signed_in.post(f"{base}/clips", json={}, headers=ORIGIN))          # the missing one: shot 2's
    await done(app, sid, f"clips:{eid}")
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert f"clips:{eid}" not in s["errors"], s["errors"]
    sh = s["episodes"][0]["shots"][1]
    # the voice: Mor's line in the sandbox (offline), 10 s - the shot's length - mono 16 kHz
    assert len(ran) == 1 and ran[0]["body"]["offline"] and ran[0]["files"] == ["v1.mp3", "voice.flac"]
    st = ran[0]["probe"]["streams"][0]
    assert (int(st["sample_rate"]), st["channels"]) == (16000, 1)
    assert abs(float(ran[0]["probe"]["format"]["duration"]) - 10.0) < 0.05
    # the graph: speech to video with the keyframe and that voice, two chunks for 10 s, at 480p in its shape
    graphs = fakes.comfy["prompts"][before:]
    assert len(graphs) == 1
    g = graphs[0]
    assert node(g, "LoadAudio")[0]["audio"].endswith("-voice.flac")
    assert node(g, "UNETLoader")[0]["unet_name"] == "wan2.2_s2v_14B_fp8_scaled.safetensors"
    assert node(g, "AudioEncoderLoader")[0]["audio_encoder_name"] == "wav2vec2_large_english_fp16.safetensors"
    assert node(g, "LoraLoaderModelOnly")[0]["lora_name"] == "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"
    assert len(node(g, "WanSoundImageToVideoExtend")) == 1 and node(g, "ImageFromBatch")[0]["length"] == 158
    wh = node(g, "WanSoundImageToVideo")[0]
    assert (wh["width"], wh["height"]) == (624, 624)        # 832 x 480's pixels in the square keyframe's shape
    assert "both lean in" in node(g, "CLIPTextEncode")[0]["text"]
    assert "Mor is talking, the mouth moving clearly with every word." in node(g, "CLIPTextEncode")[0]["text"]
    assert not list((tmp_path / "comfy" / "input").iterdir())     # the keyframe and the voice left its input folder
    clip = sh["clip"]
    assert clip["talk"] is True and clip["fps"] == 16 and sh["clip_state"] == "fresh" and sh["talk_state"] == "ready"
    # 0.124.0: the episode exported for troubleshooting - its talking shot's voice track and graph, its media
    r = await signed_in.get(f"{base}/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"].startswith(f'attachment; filename="episode-{eid}-kagen-')
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"README.txt", "episode.json", "cut.json", "talking.json", "logs/comfyui.txt", "files/shot1/clip.mp4",
            "files/shot2/clip-talking.mp4", "files/shot2/line1-mor.mp3", "files/shot2/keyframe.png"} <= names
    assert z.read("files/shot2/clip-talking.mp4") == (await signed_in.get(f"{API}/{sid}/file",
                                                                            params={"path": clip["file"]})).content
    doc = json.loads(z.read("episode.json"))
    assert [e["id"] for e in doc["series"]["episodes"]] == [eid] and doc["view"]["episode"]["id"] == eid
    assert doc["exported"]["full"] is False and not [f for f in doc["files"] if f.get("skipped")
                                                     and "too big" in f["skipped"]]
    talking = json.loads(z.read("talking.json"))
    assert [t["shot"] for t in talking] == [2]
    s2v = talking[0]["s2v"]
    assert (s2v["fps"], s2v["frames_wanted"], s2v["chunks"], s2v["frames_made"]) == (16, 160, 2, 158)
    assert node(s2v["graph_now"], "ImageFromBatch")[0]["length"] == 158
    assert node(s2v["graph_now"], "KSampler")[0]["seed"] == clip["seed"]
    assert talking[0]["voice_lines"][0]["start"] == 0.3 and "adelay=delays=300" in talking[0]["voice_command"]
    assert json.loads(z.read("cut.json"))["command"].startswith("ffmpeg ")
    # 0.125.0: the talking shots' own quality - full: no speed LoRA, 20 steps at cfg 6; the clips that do not talk
    # stay as they are, the talking one is from before a change
    s = await ok(await signed_in.patch(f"{API}/{sid}", json={"style": {"talk_quality": "full"}}, headers=ORIGIN))
    assert s["style"]["talk_quality"] == "full" and s["style"]["quality"] == "fast"
    assert [x["clip_state"] for x in s["episodes"][0]["shots"][:2]] == ["fresh", "stale"]
    before = len(fakes.comfy["prompts"])
    await ok(await signed_in.post(f"{base}/clips", json={"shots": [hid]}, headers=ORIGIN))
    await done(app, sid, f"clips:{eid}")
    g = fakes.comfy["prompts"][before]
    assert "WanSoundImageToVideo" in kinds(g) and not node(g, "LoraLoaderModelOnly")
    assert (node(g, "KSampler")[0]["steps"], node(g, "KSampler")[0]["cfg"]) == (20, 6.0)
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert [x["clip_state"] for x in s["episodes"][0]["shots"][:2]] == ["fresh", "fresh"]
    s = await ok(await signed_in.patch(f"{API}/{sid}", json={"style": {"talk_quality": ""}}, headers=ORIGIN))
    assert s["episodes"][0]["shots"][1]["clip_state"] == "stale"
    clip = s["episodes"][0]["shots"][1]["clip"]
    # Mor's line spoken again: the clip is from before a change
    line = sh["lines"][0]["id"]
    await ok(await signed_in.post(f"{base}/voices", json={"shots": [hid], "line": line}, headers=ORIGIN))
    await done(app, sid, f"voices:{eid}")
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert s["episodes"][0]["shots"][1]["clip_state"] == "stale"
    # not a talking shot any more: a plain clip from the picture
    s = await ok(await signed_in.patch(f"{base}/shots/{hid}", json={"talk": False}, headers=ORIGIN))
    assert s["episodes"][0]["shots"][1]["talk_state"] == "silent"       # Mor speaks in it: her lips will not move
    before = len(fakes.comfy["prompts"])
    await ok(await signed_in.post(f"{base}/clips", json={"shots": [hid]}, headers=ORIGIN))
    await done(app, sid, f"clips:{eid}")
    g = fakes.comfy["prompts"][before]
    assert "WanSoundImageToVideo" not in kinds(g) and "Wan22ImageToVideoLatent" in kinds(g)
    s = await ok(await signed_in.get(f"{API}/{sid}"))
    assert "talk" not in s["episodes"][0]["shots"][1]["clip"]


async def test_the_rules_lose_the_sentence_against_lip_sync_and_keep_the_owners_changes(signed_in, app):
    s = await ok(await signed_in.post(API, json={"name": "Gammel"}, headers=ORIGIN))
    folder = app.state.hub.env.data_dir / "movies" / s["id"]
    data = json.loads((folder / "series.json").read_text())

    async def rules_after(rules: str) -> str:
        data["style"]["rules"] = rules
        (folder / "series.json").write_text(json.dumps(data))
        return (await ok(await signed_in.get(f"{API}/{s['id']}")))["style"]["rules"]
    assert S.OLD_RULES.replace(" " + S.NO_TALK_RULE, "") == S.DEFAULT_RULES
    assert await rules_after(S.OLD_RULES) == S.DEFAULT_RULES
    assert await rules_after(S.OLD_RULES.replace("Family-friendly.", "Til børn.")) == \
        S.DEFAULT_RULES.replace("Family-friendly.", "Til børn.")
    assert await rules_after(f"{S.NO_TALK_RULE} Alt på dansk.\nKorte scener.") == "Alt på dansk.\nKorte scener."
    assert await rules_after("My own rules.") == "My own rules."


def test_the_export_has_the_pictures_its_keyframes_are_combined_from():
    from app.movies import export as E
    series = {"style": {}, "cast": [{"id": "c1", "name": "Mor", "sheet": "cast/c1-a-1.png"},
                                    {"id": "c2", "name": "Far", "sheet": "cast/c2-a-1.png"}],
              "sets": [{"id": "k1", "name": "Kitchen", "picture": "sets/k1-a-1.png"},
                       {"id": "k2", "name": "Garden", "picture": "sets/k2-a-1.png"}]}
    episode = {"shots": [{"characters": ["c1"], "set": "k1", "lines": [], "keyframe": "shots/h1-a-1.png"}]}
    media = {m["zip"]: m["file"] for m in E._media(series, episode)}
    # only those in its shots: Mor's sheet and the kitchen - not Far, not the garden
    assert media == {"files/shot1/keyframe.png": "shots/h1-a-1.png", "files/cast/mor.png": "cast/c1-a-1.png",
                     "files/sets/kitchen.png": "sets/k1-a-1.png"}
