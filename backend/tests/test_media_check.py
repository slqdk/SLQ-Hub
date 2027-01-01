"""Pictures and videos checked before the user gets them, at the Effort Extra (0.71.0). Søren: "When i create a
picture or a video, and the thinking is set on Extra.. i would like it to verify the picture. Like check for extra or
missing bodyparts on humans, animals or just out of shape stuff before delivering the result to me.. if it cant make
it right, then suggest improvements to my prompt." The fake model answers the check's requests by their first line;
the fake ComfyUI gives one picture per queued prompt (fakes.comfy["pictures"])."""
from __future__ import annotations

import importlib.util
import io
import json
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from app.agent import hand_count as H
from app.agent import media_check as M
from app.chats import store as chats
from app.projects import blobs

from .mocks import _png
from .test_agent import finish, last_user, new_chat, say
from .test_audio import chat_dir, install, tool_result
from .test_images_chain import SAVED, colour
from .test_images_models import _install
from .test_loras import KLEIN, ORIGIN, safetensors

RED, BLUE, GREEN = (200, 30, 30, 255), (30, 30, 200, 255), (30, 200, 30, 255)
PICTURE_MARK = M.PICTURE.splitlines()[0]
HANDS_MARK = M.HANDS.splitlines()[0].split(":")[0]
VIDEO_MARK = M.VIDEO.splitlines()[0].split(":")[0]
BODIES = "Before you answer, look at the people in them"


def wrong(*what: str, minor: str = "") -> dict:
    mistakes = [{"what": w, "serious": True} for w in what] + ([{"what": minor, "serious": False}] if minor else [])
    return {"content": json.dumps({"figures": [{"what": "woman", "heads": 1, "arms": 3, "hands": 2, "legs": 2}],
                                   "mistakes": mistakes, "verdict": "mistakes"})}


def right(minor: str = "") -> dict:
    return {"content": json.dumps({"figures": [{"what": "woman", "heads": 1, "arms": 2, "hands": 2, "legs": 2}],
                                   "mistakes": [{"what": minor, "serious": False}] if minor else [],
                                   "verdict": "ok"})}


def answers(turn: list[dict], checks: list[dict], seen: dict):
    """The turn's replies and the check's, each in order (the last repeats); titles apart."""
    def answer(body):
        text = last_user(body)
        if "short title" in text:
            return {"content": "Title"}
        who = "checks" if PICTURE_MARK in text or VIDEO_MARK in text or HANDS_MARK in text else "turn"
        seen.setdefault(who, []).append(body)
        replies = checks if who == "checks" else turn
        return replies[min(len(seen[who]) - 1, len(replies) - 1)]
    return answer


HAND_MODEL = M.HAND_MODEL                # the real one, where it is there (test_the_hand_count_itself)


@pytest.fixture(autouse=True)
def _no_hand_count(monkeypatch, tmp_path):
    """The scripted answers are for a check without the hand count, also on a machine that has its model (the Hub's
    image): with it the turn has steps of its own."""
    monkeypatch.setattr(M, "HAND_MODEL", tmp_path / "no-model.task")


def extra(app, **agent) -> None:
    app.state.hub.settings.update("agent", {"level_chats": "extra", **agent})


def make(prompt: str, **args) -> list[dict]:
    return [{"tool_calls": [{"name": "image_generate", "arguments": {"prompt": prompt, **args}}]},
            {"content": "Here it is."}]


async def draw(app, client, fakes, turn: list[dict], checks: list[dict], pictures: list[bytes],
               text: str = "Draw it") -> tuple:
    fakes.comfy["pictures"] = pictures
    seen: dict = {}
    fakes.llama["responder"] = answers(turn, checks, seen)
    c = await new_chat(client)
    run = await finish(app, await say(client, c["id"], text))
    assert run.status == "done", run.events[-1]
    return c, run, tool_result(run), seen


async def test_extra_makes_a_picture_with_a_mistake_again(signed_in, app, fakes):
    extra(app)
    c, run, res, seen = await draw(app, signed_in, fakes, make("a woman waving at a dog in a park"),
                                   [wrong("the woman has a third arm on her left side"), right("a blurry leaf")],
                                   [_png((16, 16), RED), _png((16, 16), BLUE)])
    assert len(fakes.comfy["prompts"]) == 2                             # made again once
    assert len(seen["checks"]) == 2
    first = seen["checks"][0]
    assert len(first["messages"]) == 1                                  # its own request, not the conversation
    parts = first["messages"][0]["content"]
    assert parts[0]["text"].startswith(PICTURE_MARK) and "a woman waving at a dog in a park" in parts[0]["text"]
    assert "It was made from this description:" in parts[0]["text"]
    assert parts[1]["type"] == "image_url" and parts[1]["image_url"]["url"].startswith("data:image/")
    assert first["response_format"]["type"] == "json_schema"
    assert first["response_format"]["json_schema"]["schema"] == M.PICTURE_SCHEMA
    assert first["chat_template_kwargs"] == {"enable_thinking": False} and not first.get("tools")
    # the user gets the second try, saved as the file; the first is kept with the call
    path = SAVED.search(res["text"]).group(1)
    assert colour((chat_dir(app, c["id"]) / path).read_bytes()) == BLUE
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [BLUE]
    checked = res["display"]["checked"]
    assert checked["by"] == "Qwen3.8 27B"
    assert checked["pictures"] == [{"state": "ok", "tries": 2, "try": 2, "mistakes": [], "minor": ["a blurry leaf"]}]
    assert [(r["picture"], r["try"], r["mistakes"]) for r in checked["rejected"]] == [
        (1, 1, ["the woman has a third arm on her left side"])]
    assert colour(blobs.read(checked["rejected"][0]["sha"])) == RED
    assert res["display"]["generated"][0]["sha"] == res["images"][0]["sha"]
    assert ("The picture: no serious mistake. It was made 2 times: the other tries had the woman has a third arm on "
            "her left side. Small things it noticed: a blurry leaf.") in res["text"]
    assert BODIES not in res["text"]                                    # it was looked at already
    # the model's next step reads it; the try shows in the tool row; the checks are in the turn's steps
    after = seen["turn"][1]["messages"]
    assert any(m["role"] == "tool" and "no serious mistake" in str(m["content"]) for m in after)
    labels = [e["data"].get("label") for e in run.events if e["type"] == "image_progress"]
    assert labels == ["checking", "checking try 2"]             # (the fake ComfyUI sends no sampler steps)
    steps = chats.runs_for_chat(c["id"])[-1]["steps"]
    assert [(s["what"], s["verdict"], s["mistakes"]) for s in steps if s["type"] == "check"] == [
        ("picture", "mistakes", 1), ("picture", "ok", 0)]
    # the export shows the check and the try it threw away
    md = (await signed_in.get(f"/hub/api/chats/{c['id']}/export", params={"format": "md"})).text
    assert "*(Checked by Qwen3.8 27B: no mistakes found on try 2.)*" in md
    assert "try 1, thrown away: the woman has a third arm on her left side" in md


async def test_still_wrong_after_its_tries_the_fewest_mistakes_win_and_the_prompt_is_questioned(signed_in, app,
                                                                                                fakes):
    extra(app)
    c, run, res, seen = await draw(
        app, signed_in, fakes, make("three acrobats juggling on a unicycle"),
        [wrong("a third arm", "a hand without fingers"), wrong("two heads", "a third arm", "a leg missing"),
         wrong("an acrobat merged with the unicycle")],
        [_png((16, 16), RED), _png((16, 16), BLUE), _png((16, 16), GREEN)])
    assert len(fakes.comfy["prompts"]) == 3                             # the first and its 2 tries (the default)
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [GREEN]
    checked = res["display"]["checked"]
    assert checked["pictures"][0] == {"state": "mistakes", "tries": 3, "try": 3,
                                      "mistakes": ["an acrobat merged with the unicycle"], "minor": []}
    assert [(r["try"], colour(blobs.read(r["sha"]))) for r in checked["rejected"]] == [(1, RED), (2, BLUE)]
    assert ("The picture still has serious mistakes after 3 tries: an acrobat merged with the unicycle. The other "
            "tries had: a third arm; a hand without fingers; two heads.") in res["text"]   # (two of each try)
    assert "Tell the user plainly what is wrong - do not call it fine - and suggest how to change the prompt" in \
        res["text"]
    assert "fewer people or animals, a simpler pose" in res["text"]
    md = (await signed_in.get(f"/hub/api/chats/{c['id']}/export", params={"format": "md"})).text
    assert "still wrong after 3 tries (kept try 3) - an acrobat merged with the unicycle" in md


async def test_only_the_pictures_with_a_mistake_are_made_again(signed_in, app, fakes):
    extra(app)
    c, run, res, seen = await draw(app, signed_in, fakes, make("two cats on a sofa", count=2),
                                   [right(), wrong("a cat with five legs"), right()],
                                   [_png((16, 16), RED), _png((16, 16), BLUE), _png((16, 16), GREEN)])
    assert len(fakes.comfy["prompts"]) == 3
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [RED, GREEN]      # in their places
    pics = res["display"]["checked"]["pictures"]
    assert [(p["state"], p["tries"]) for p in pics] == [("ok", 1), ("ok", 2)]
    assert "Picture 1: no serious mistake. Picture 2: no serious mistake. It was made 2 times: the other tries " \
           "had a cat with five legs." in res["text"]
    files = sorted((chat_dir(app, c["id"]) / "images").iterdir())
    assert [colour(f.read_bytes()) for f in files] == [RED, GREEN]                   # only those are saved


async def test_a_seed_is_checked_but_not_made_again(signed_in, app, fakes):
    extra(app)
    _, _, res, seen = await draw(app, signed_in, fakes, make("a horse", seed=42), [wrong("a horse with six legs")],
                                 [_png((16, 16), RED), _png((16, 16), BLUE)])
    assert len(fakes.comfy["prompts"]) == 1 and len(seen["checks"]) == 1
    assert res["display"]["checked"]["seeded"] is True
    assert "It was not made again: the call gave a seed" in res["text"] and "suggest how to change" in res["text"]


async def test_the_settings_turn_it_off_or_check_only(signed_in, app, fakes):
    extra(app, check_media="0")
    _, _, res, seen = await draw(app, signed_in, fakes, make("a horse"), [wrong("a horse with six legs")],
                                 [_png((16, 16), RED), _png((16, 16), BLUE)])
    assert len(fakes.comfy["prompts"]) == 1 and res["display"]["checked"]["only"] is True
    assert "It was not made again (Settings -> Assistant: check only)." in res["text"]
    fakes.comfy["prompts"].clear()
    extra(app, check_media="off")
    _, _, res, seen = await draw(app, signed_in, fakes, make("a horse"), [wrong("a horse with six legs")],
                                 [_png((16, 16), RED)])
    assert "checks" not in seen and "checked" not in res["display"] and BODIES in res["text"]
    assert M.tries(app.state.hub.settings) is None


async def test_quick_does_not_check(signed_in, app, fakes):
    app.state.hub.settings.update("agent", {"level_chats": "quick"})
    _, run, res, seen = await draw(app, signed_in, fakes, make("a horse"), [wrong("a horse with six legs")],
                                   [_png((16, 16), RED)])
    assert "checks" not in seen and "checked" not in res["display"] and len(fakes.comfy["prompts"]) == 1
    assert BODIES in res["text"]                                        # it looks itself, as before


async def test_a_model_that_cannot_see_does_not_check(signed_in, app, fakes, monkeypatch):
    extra(app)
    monkeypatch.setattr("app.agent.loop.vision", lambda model: False)
    _, _, res, seen = await draw(app, signed_in, fakes, make("a horse"), [wrong("x")], [_png((16, 16), RED)])
    assert "checks" not in seen and res["display"]["checked"] == {"skipped": "Qwen3.8 27B cannot see pictures"}
    assert "Not checked before the user got it (Effort Extra): Qwen3.8 27B cannot see pictures." in res["text"]


async def test_no_clear_answer_is_not_made_again(signed_in, app, fakes):
    extra(app)
    _, _, res, seen = await draw(app, signed_in, fakes, make("a horse"), [{"content": "It looks great to me!"}],
                                 [_png((16, 16), RED), _png((16, 16), BLUE)])
    assert len(fakes.comfy["prompts"]) == 1
    assert res["display"]["checked"]["pictures"][0]["state"] == "unclear"
    assert "The picture: the check gave no clear answer - look at it yourself." in res["text"]


async def test_when_the_check_fails_the_pictures_are_given(signed_in, app, fakes):
    extra(app)
    _, run, res, seen = await draw(app, signed_in, fakes, make("a horse"), [{"error": "the model fell over"}],
                                   [_png((16, 16), RED)])
    assert res["ok"] and [colour(blobs.read(i["sha"])) for i in res["images"]] == [RED]
    assert res["display"]["checked"]["pictures"][0]["state"] == "unchecked"
    assert "the check stopped" in res["display"]["checked"]["stopped"]
    assert "The picture was not checked." in res["text"] and "the pictures are given as they are" in res["text"]


async def test_when_a_new_try_fails_the_best_so_far_is_given(signed_in, app, fakes):
    extra(app)
    fakes.comfy["pictures"] = [_png((16, 16), RED)]
    seen: dict = {}
    checks = answers(make("a horse"), [wrong("a horse with six legs")], seen)

    def answer(body):                                   # the card runs out of memory after the first picture
        if PICTURE_MARK in last_user(body):
            fakes.comfy["fail_with"] = "HIP out of memory"
        return checks(body)
    fakes.llama["responder"] = answer
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "Draw a horse"))
    res = tool_result(run)
    assert res["ok"] and [colour(blobs.read(i["sha"])) for i in res["images"]] == [RED]
    assert res["display"]["checked"]["stopped"].startswith("a new try could not be made:")
    assert "The picture still has serious mistakes: a horse with six legs." in res["text"]
    assert "(A new try could not be made: " in res["text"] and "the pictures are given as they are.)" in res["text"]


async def test_an_edit_is_checked_too(signed_in, app, fakes):
    extra(app)
    up = (await signed_in.post("/hub/api/uploads", files={"file": ("photo.png", _png((20, 10), RED),
                                                                    "image/png")})).json()
    fakes.comfy["pictures"] = [_png((20, 10), BLUE), _png((20, 10), GREEN)]
    seen: dict = {}
    fakes.llama["responder"] = answers(
        [{"tool_calls": [{"name": "image_edit", "arguments": {"prompt": "give her a red hat",
                                                              "images": [".hub/attachments/photo.png"]}}]},
         {"content": "A red hat."}],
        [wrong("her hand has seven fingers"), right()], seen)
    c = await new_chat(signed_in)
    run = await finish(app, await say(signed_in, c["id"], "Give her a red hat", attachments=[up["sha"]]))
    res = tool_result(run)
    assert res["ok"], res
    assert "It was made by changing another picture, as asked here:" in seen["checks"][0]["messages"][0]["content"][0][
        "text"]
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [GREEN]
    assert "It was made 2 times: the other tries had her hand has seven fingers." in res["text"]


async def test_a_loras_trigger_word_is_not_text_to_draw(signed_in, app, fakes):
    extra(app)
    _install(app.state.hub, "flux2-klein-4b")
    lid = (await signed_in.post("/hub/api/loras", files={"file": ("rikke.safetensors", safetensors(KLEIN), "x")},
                                data={"trigger": "rkxv"}, headers=ORIGIN)).json()["id"]
    fakes.comfy["pictures"] = [_png((16, 16), RED)]
    seen: dict = {}
    fakes.llama["responder"] = answers(make("rkxv riding a bike"), [right()], seen)
    c = await new_chat(signed_in, settings={"image_model": "flux2-klein-4b", "image_loras": [lid]})
    run = await finish(app, await say(signed_in, c["id"], "Draw Rikke on a bike"))
    assert tool_result(run)["ok"]
    text = seen["checks"][0]["messages"][0]["content"][0]["text"]
    assert "It was made with the LoRAs rikke: a made-up word in the description (a LoRA's trigger word) names a " \
           "person, a thing or a style the image model learned - it is not text to draw." in text


def _jpeg(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), color[:3]).save(buf, "JPEG")
    return buf.getvalue()


async def test_a_video_is_checked_from_its_frames_and_not_made_again(signed_in, app, fakes):
    extra(app)
    install(app, "wan2.2-5b")
    c = await new_chat(signed_in)
    folder = chat_dir(app, c["id"])

    def ffmpeg(body):                                   # the sandbox's ffmpeg: the frames into the folder it names
        dst = re.search(r"mkdir -p (\S+)", body["cmd"]).group(1)
        out = folder / dst[len(body["cwd"]) + 1:]
        out.mkdir(parents=True, exist_ok=True)
        for k in range(len(re.findall(r"ffmpeg ", body["cmd"]))):
            (out / f"f{k + 1}.jpg").write_bytes(_jpeg(RED if k != 2 else BLUE))
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_ms": 5, "truncated": False}
    fakes.sandbox["handler"] = ffmpeg
    seen: dict = {}
    fakes.llama["responder"] = answers(
        [{"tool_calls": [{"name": "video_generate", "arguments": {"prompt": "A red fox runs through snow"}}]},
         {"content": "Done."}],
        [{"content": json.dumps({"mistakes": [{"what": "the fox has five legs", "frame": 3, "serious": True},
                                              {"what": "snow flickers", "frame": 5, "serious": False}],
                                 "verdict": "mistakes"})}], seen)
    run = await finish(app, await say(signed_in, c["id"], "Make a video of a fox"))
    res = tool_result(run)
    assert res["ok"], res
    assert len(fakes.comfy["prompts"]) == 1                             # not made again: minutes on the card
    cmd = fakes.sandbox["execs"][-1]
    assert cmd["offline"] and cmd["cmd"].count("ffmpeg -nostdin -v error -y -ss ") == M.FRAMES
    assert "-ss 2.1 -i " in cmd["cmd"] and "a-red-fox-runs-through-snow.mp4" in cmd["cmd"]
    assert not list((folder / ".hub" / "tmp").iterdir())                # its frames folder is gone
    parts = seen["checks"][0]["messages"][0]["content"]
    assert parts[0]["text"].startswith(VIDEO_MARK) and "A red fox runs through snow" in parts[0]["text"]
    assert [p["text"] for p in parts if p["type"] == "text"][1:4] == ["Frame 1 (0.42 s):", "Frame 2 (1.26 s):",
                                                                      "Frame 3 (2.1 s):"]
    assert sum(p["type"] == "image_url" for p in parts) == M.FRAMES
    assert seen["checks"][0]["response_format"]["json_schema"]["schema"] == M.VIDEO_SCHEMA
    checked = res["display"]["checked"]
    assert checked["state"] == "mistakes" and checked["mistakes"] == ["frame 3 (2.1 s): the fox has five legs"]
    assert checked["minor"] == ["frame 5 (3.78 s): snow flickers"]
    assert checked["frames"] == [0.42, 1.26, 2.1, 2.94, 3.78, 4.62]
    with Image.open(io.BytesIO(blobs.read(checked["sheet"]))) as sheet:  # what was checked, for the user
        assert sheet.format == "JPEG" and sheet.size[0] > 64 * 3
    assert "Serious mistakes: frame 3 (2.1 s): the fox has five legs. It was not made again (a video takes " \
           "minutes)." in res["text"]
    assert "simpler and slower movement" in res["text"]
    labels = [e["data"].get("label") for e in run.events if e["type"] == "video_progress"]
    assert "checking" in labels
    md = (await signed_in.get(f"/hub/api/chats/{c['id']}/export", params={"format": "md"})).text
    assert "*(Checked 6 frames with Qwen3.8 27B: frame 3 (2.1 s): the fox has five legs.)*" in md


async def test_a_video_whose_frames_cannot_be_taken_is_given_unchecked(signed_in, app, fakes):
    extra(app)
    install(app, "wan2.2-5b")
    fakes.sandbox["handler"] = lambda body: {"exit_code": 1, "stdout": "", "stderr": "moov atom not found",
                                             "timed_out": False, "duration_ms": 5, "truncated": False}
    seen: dict = {}
    fakes.llama["responder"] = answers(
        [{"tool_calls": [{"name": "video_generate", "arguments": {"prompt": "A red fox"}}]}, {"content": "Done."}],
        [right()], seen)
    c = await new_chat(signed_in)
    res = tool_result(await finish(app, await say(signed_in, c["id"], "Make a video of a fox")))
    assert res["ok"] and "checks" not in seen
    assert res["display"]["checked"] == {"skipped": "its frames could not be taken (ffmpeg gave no frames: moov atom "
                                                    "not found)"}


def test_the_answer_is_read_however_it_comes():
    fenced = "Sure!\n```json\n" + json.dumps({"figures": [{}, {}], "mistakes": [
        {"what": "  a third\narm ", "serious": "true"}, {"what": "odd shadow", "serious": "false"}, "a melted face",
        {"what": ""}, 7], "verdict": "mistakes"}) + "\n```"
    v = M.parse(fenced)
    assert (v.state, v.serious, v.minor, v.figures) == ("mistakes", ["a third arm", "a melted face"], ["odd shadow"], 2)
    assert M.parse('{"mistakes": [], "verdict": "ok"}').state == "ok"
    assert M.parse('{"mistakes": [{"what": "a smudge", "serious": false}], "verdict": "mistakes"}').state == "ok"
    assert M.parse('{"mistakes": [], "verdict": "mistakes"}').state == "unclear"     # nothing it could name
    assert M.parse('{"mistakes": [{"what": "an extra paw"}], "verdict": "ok"}').state == "mistakes"
    assert M.parse("no JSON here").state == "unclear" and M.parse('{"broken": ').state == "unclear"
    assert M.parse('{"mistakes": [{"what": "x", "frame": 9}]}', [1.0, 2.0]).serious == ["x"]
    ranks = sorted([M.Verdict("mistakes", ["a", "b"]), M.Verdict("ok"), M.Verdict("unclear"),
                    M.Verdict("mistakes", ["a"])], key=M.Verdict.rank)
    assert [(r.state, len(r.serious)) for r in ranks] == [("ok", 0), ("unclear", 0), ("mistakes", 1), ("mistakes", 2)]
    assert M.frame_times(6.0, 3) == [1.0, 3.0, 5.0]


def test_the_setting(app):
    s = app.state.hub.settings
    assert M.tries(s) == 2                                              # the default
    for raw, want in (("0", 0), ("3", 3), ("9", M.MAX_TRIES), ("off", None), ("nonsense", 2), (1, 1)):
        s.update("agent", {"check_media": raw})
        assert M.tries(s) == want, raw


async def test_a_persona_with_check_pictures_has_its_pictures_checked_at_any_effort(signed_in, app, fakes):
    """0.78.0, Søren of his persona Laura's pictures: "There are something in almost all pictures that is not
    correct". A persona answers at once or thinks first, never at Extra: its own switch turns the check on, in its
    chats and its tasks' chats."""
    from .test_personas import API, anna, chat_with
    from .test_loras import ORIGIN
    p = await anna(signed_in)
    pid = p["id"]
    assert p["check_pictures"] is False                                 # off unless turned on
    d = await signed_in.patch(f"{API}/{pid}", json={"pictures": True, "check_pictures": True}, headers=ORIGIN)
    assert d.status_code == 200 and d.json()["check_pictures"] is True
    assert (await signed_in.get(f"{API}/{pid}")).json()["check_pictures"] is True
    fakes.comfy["pictures"] = [_png((16, 16), RED), _png((16, 16), BLUE)]
    seen: dict = {}
    fakes.llama["responder"] = answers(make("a woman waving at a dog in a park"),
                                       [wrong("the woman has a third hand on the table"), right()], seen)
    c = await chat_with(signed_in, pid)
    run = await finish(app, await say(signed_in, c["id"], "Tegn det"))
    assert run.status == "done", run.events[-1]
    res = tool_result(run)
    assert len(fakes.comfy["prompts"]) == 2 and len(seen["checks"]) == 2     # checked, made again, checked
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [BLUE]
    checked = res["display"]["checked"]
    assert [(r["try"], r["mistakes"]) for r in checked["rejected"]] == [(1, ["the woman has a third hand on the table"])]
    graph = fakes.comfy["prompts"][-1]
    made = res["display"]["made_with"]                                  # the seed of the picture shown (0.78.0)
    assert made["seeds"] == [int(re.search(r"seed (\d+)", res["text"]).group(1))]
    assert str(made["seeds"][0]) in json.dumps(graph)                  # the one it was made with
    # off again: no check, as in any chat below Extra
    await signed_in.patch(f"{API}/{pid}", json={"check_pictures": False}, headers=ORIGIN)
    fakes.comfy["pictures"] = [_png((16, 16), RED)]
    seen.clear()
    c2 = await chat_with(signed_in, pid)
    run = await finish(app, await say(signed_in, c2["id"], "Tegn det igen"))
    assert run.status == "done" and "checks" not in seen and len(fakes.comfy["prompts"]) == 3
    assert "checked" not in (tool_result(run)["display"] or {})


# ---------------------------------------------------------------- the hands up close (0.80.0)

def with_hands(*boxes: list[int]) -> dict:
    """The first look: nothing wrong, and where the hands are."""
    data = json.loads(right()["content"])
    return {"content": json.dumps({**data, "hands_at": list(boxes)})}


def looked(*hands: dict) -> dict:
    return {"content": json.dumps({"hands": list(hands)})}


def hand(digits: int = 5, mistake: str = "", serious: bool = False, crop: int = 1) -> dict:
    return {"crop": crop, "which": "the hand on the left", "digits": digits, "mistake": mistake, "serious": serious}


def spotted(size=(1000, 1000), spot=(600, 700, 700, 800)) -> bytes:
    """A blue picture with a red square where the hand is (left, top, right, bottom in pixels)."""
    img = Image.new("RGB", size, BLUE[:3])
    img.paste(RED[:3], spot)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def picture_of(part: dict) -> Image.Image:
    from app.llm.messages import decode_data_url
    return Image.open(io.BytesIO(decode_data_url(part["image_url"]["url"]))).convert("RGB")


async def test_a_hand_with_too_many_fingers_is_made_again(signed_in, app, fakes):
    """Søren, of Laura's post: five fingers lined up on a mug, and a thumb. A whole picture reaches the model too small
    to count them: the first look says where the hands are, the second gets each one enlarged."""
    extra(app)
    c, run, res, seen = await draw(app, signed_in, fakes, make("a woman holding a mug"),
                                   [with_hands([700, 600, 800, 700]),
                                    looked(hand(6, "five fingers lined up on the mug and a thumb", True)),
                                    right()],
                                   [spotted(), _png((16, 16), BLUE)])
    assert len(fakes.comfy["prompts"]) == 2                             # made again for what the close look found
    first, close, again = seen["checks"]
    assert PICTURE_MARK in first["messages"][0]["content"][0]["text"]
    assert first["response_format"]["json_schema"]["schema"] == M.PICTURE_SCHEMA
    assert "hands_at" in first["response_format"]["json_schema"]["schema"]["required"]
    assert close["response_format"]["json_schema"]["schema"] == M.HANDS_SCHEMA
    assert close["chat_template_kwargs"] == {"enable_thinking": False} and not close.get("tools")
    assert len(close["messages"]) == 1                                  # its own request, not the conversation
    parts = close["messages"][0]["content"]
    assert parts[0]["text"].startswith(HANDS_MARK) and "a woman holding a mug" in parts[0]["text"]
    assert parts[1] == {"type": "text", "text": "Crop 1:"} and len(parts) == 3
    crop = picture_of(parts[2])
    assert crop.size == (M.HAND_SIDE, M.HAND_SIDE)
    r, g, b = crop.getpixel((M.HAND_SIDE // 2, M.HAND_SIDE // 2))
    assert r > 150 and b < 100                                          # the hand is in the middle of it
    assert picture_of(parts[2]).getpixel((5, 5))[2] > 150               # with what is round it
    assert PICTURE_MARK in again["messages"][0]["content"][0]["text"]   # the new try is looked at from the start
    assert [colour(blobs.read(i["sha"])) for i in res["images"]] == [BLUE]
    checked = res["display"]["checked"]
    assert checked["pictures"] == [{"state": "ok", "tries": 2, "try": 2, "mistakes": [], "minor": []}]
    thrown = checked["rejected"][0]
    assert thrown["mistakes"] == ["five fingers lined up on the mug and a thumb"]
    with Image.open(io.BytesIO(blobs.read(thrown["hands"]))) as img:    # what it saw, to see whether it was right
        assert img.size == (320, 320)
    assert (thrown["hands"], "try 1: the hands it looked at") in M.shown_shas(checked)
    steps = [s for s in chats.runs_for_chat(c["id"])[-1]["steps"] if s["type"] == "check"]
    assert [(s["what"], s["verdict"]) for s in steps] == [("picture", "ok"), ("hands", "mistakes"), ("picture", "ok")]
    assert "five fingers lined up on the mug" in steps[1]["answer"]     # what it said, for the export (0.80.1)
    assert '"hands_at"' in steps[0]["answer"]


async def test_hands_that_are_right_cost_one_close_look(signed_in, app, fakes):
    extra(app)
    _, _, res, seen = await draw(app, signed_in, fakes, make("a woman waving"),
                                 [with_hands([100, 100, 200, 200], [120, 120, 210, 220]),
                                  looked(hand(5), hand(4, "none", True), hand(5, "a slightly thick thumb", False))],
                                 [spotted()])
    assert len(fakes.comfy["prompts"]) == 1 and len(seen["checks"]) == 2
    parts = seen["checks"][1]["messages"][0]["content"]
    assert len(parts) == 3                                              # two boxes on one hand: one crop
    picture = res["display"]["checked"]["pictures"][0]
    assert picture["state"] == "ok" and picture["mistakes"] == [] and picture["minor"] == ["a slightly thick thumb"]
    assert (picture["hands"], "the hands it looked at") in M.shown_shas(res["display"]["checked"])
    assert "Small things it noticed: a slightly thick thumb." in res["text"]


async def test_a_picture_already_wrong_or_without_hands_gets_no_close_look(signed_in, app, fakes):
    extra(app)
    bad = wrong("a third arm")
    bad["content"] = json.dumps({**json.loads(bad["content"]), "hands_at": [[100, 100, 200, 200]]})
    _, _, res, seen = await draw(app, signed_in, fakes, make("a woman waving"), [bad, right()],
                                 [spotted(), spotted()])
    assert len(seen["checks"]) == 2                                     # the two first looks only
    assert not any(HANDS_MARK in last_user(b) for b in seen["checks"])
    assert "hands" not in res["display"]["checked"]["pictures"][0]


async def test_the_first_look_stands_when_the_close_look_stops(signed_in, app, fakes, monkeypatch):
    extra(app)
    real = M.ask

    async def ask(ctx, content, schema):
        if schema == M.HANDS_SCHEMA:
            raise RuntimeError("the model server went away")
        return await real(ctx, content, schema)
    monkeypatch.setattr(M, "ask", ask)
    _, run, res, _ = await draw(app, signed_in, fakes, make("a woman waving"), [with_hands([100, 100, 200, 200])],
                                [spotted()])
    assert run.status == "done"
    assert res["display"]["checked"]["pictures"] == [{"state": "ok", "tries": 1, "try": 1, "mistakes": [], "minor": []}]
    assert "stopped" not in res["display"]["checked"]


def test_where_the_hands_are():
    assert M._box([100, 200, 300, 400]) == (0.2, 0.1, 0.4, 0.3)         # [ymin, xmin, ymax, xmax] of 1000
    assert M._box([0.1, 0.2, 0.3, 0.4]) == (0.2, 0.1, 0.4, 0.3)         # of 1
    assert M._box([300, 400, 100, 200]) == (0.2, 0.1, 0.4, 0.3)         # the wrong way round
    assert M._box([900, 900, 1100, 1100]) == (0.9, 0.9, 1.0, 1.0)       # past the edge
    for no in ([1, 2, 3], "here", None, [0, 0, 1000, 1000], [5, 5, 5, 9], ["a", 1, 2, 3], [None, 1, 2, 3]):
        assert M._box(no) is None, no
    v = M.parse(json.dumps({"figures": [], "mistakes": [], "verdict": "ok",
                            "hands_at": [[100, 200, 300, 400], "here", [0, 0, 1000, 1000]]}))
    assert v.hands == [(0.2, 0.1, 0.4, 0.3)]
    assert M.parse(json.dumps({"figures": [], "mistakes": [], "verdict": "ok", "hands_at": "none"})).hands == []
    assert M.parse(json.dumps({"figures": [], "mistakes": [], "verdict": "ok"})).hands == []


async def test_two_hands_round_a_phone_are_no_mistake(signed_in, app, fakes):
    """0.80.1, Søren, of chat 292: "I dont think the latest picture is wrong. But it was flagged wrong" - all three tries
    "more than five fingers and thumb together", 0.80.0's own words, for two right hands round a phone."""
    extra(app)
    said = "more than five fingers and thumb together"
    _, _, res, seen = await draw(app, signed_in, fakes, make("a woman reading her phone"),
                                 [with_hands([560, 280, 700, 460], [545, 225, 690, 330]),
                                  looked(hand(9, said, True), hand(5, said, True))],
                                 [spotted((1280, 1600), (280, 880, 590, 1020))])
    assert len(fakes.comfy["prompts"]) == 1                             # not made again
    picture = res["display"]["checked"]["pictures"][0]
    assert picture["state"] == "ok" and picture["mistakes"] == [] and picture["minor"] == []
    parts = seen["checks"][1]["messages"][0]["content"]
    assert len(parts) == 3                                              # one grip, one crop
    text = parts[0]["text"]
    assert said not in text and "together" not in text and "Never add two hands up." in text
    assert "lying over or between each other are no mistake" in text
    assert M.HANDS_SCHEMA["properties"]["hands"]["items"]["required"][:3] == ["crop", "which", "digits"]


def test_what_the_close_look_says():
    assert M.parse_hands(json.dumps({"hands": [hand(6), hand(7, "seven fingers", False)]})) == (
        ["a hand with six fingers"], [])                                # six is serious; seven is two hands added up
    assert M.parse_hands(json.dumps({"hands": [hand(4), hand(3, "None.", True), hand(5, "n/a", True)]})) == ([], [])
    for said in ("more than five fingers and thumb together", "too many fingers", "an extra finger", "a sixth digit",
                 "6 fingers on this hand", "seven visible fingers"):        # without a count of six behind it
        assert M.parse_hands(json.dumps({"hands": [hand(5, said, True), hand(10, said, True)]})) == ([], []), said
        assert M.parse_hands(json.dumps({"hands": [hand(6, said, False)]})) == ([said], []), said
    assert M.parse_hands(json.dumps({"hands": [hand(5, "an extra joint on the index finger", True)]})) == (
        ["an extra joint on the index finger"], [])                     # other mistakes stand
    assert M.parse_hands(json.dumps({"hands": [hand(5, "two fingers grown into one", True),
                                               hand(5, "a short nail", False)]})) == (
        ["two fingers grown into one"], ["a short nail"])
    assert M.parse_hands(json.dumps({"hands": ["five", {"digits": "many", "mistake": "melted"}]})) == (["melted"], [])
    assert M.parse_hands("I cannot see any hands.") == ([], []) and M.parse_hands("") == ([], [])


def test_each_hand_is_cropped_inside_the_picture():
    data = spotted((1000, 1250), (0, 1150, 100, 1250))                  # a hand in the corner, of a 4:5 picture
    crops = M.hand_crops(data, [(0.0, 0.92, 0.1, 1.0)])
    assert len(crops) == 1
    with Image.open(io.BytesIO(crops[0])) as img:
        assert img.size == (M.HAND_SIDE, M.HAND_SIDE)
        assert img.convert("RGB").getpixel((5, M.HAND_SIDE - 5))[0] > 150      # kept in, not cut by the corner
    far = [(k / 10, 0.1, k / 10 + 0.05, 0.15) for k in range(0, 10, 2)]
    assert len(M.hand_crops(data, far)) == M.HANDS_LOOKED_AT            # the biggest hands, as the model gave them
    small = M.hand_crops(data, [(0.5, 0.5, 0.501, 0.501)])              # a rough box still shows a hand's worth
    assert len(small) == 1


def test_a_grip_is_one_crop_and_two_hands_apart_are_two():
    data = spotted((1280, 1600), (280, 880, 590, 1020))
    grip = [(0.28, 0.56, 0.46, 0.70), (0.225, 0.545, 0.33, 0.69)]       # chat 292's, about: the boxes overlap
    assert M._joined([(a * 1280, b * 1600, c * 1280, d * 1600) for a, b, c, d in grip]) == [
        (0.225 * 1280, 0.545 * 1600, 0.46 * 1280, 0.70 * 1600)]
    assert len(M.hand_crops(data, grip)) == 1
    with Image.open(io.BytesIO(M.hand_crops(data, grip)[0])) as img:    # both whole: the red runs to neither edge
        r = img.convert("RGB")
        assert r.getpixel((5, M.HAND_SIDE // 2))[0] < 100 and r.getpixel((M.HAND_SIDE - 5, M.HAND_SIDE // 2))[0] < 100
    apart = [(0.05, 0.5, 0.2, 0.62), (0.75, 0.5, 0.9, 0.62)]
    assert len(M.hand_crops(data, apart)) == 2


def test_what_the_check_found_goes_to_the_post():
    ctx = SimpleNamespace(state={})
    pictures = {"pictures": [{"mistakes": ["a third arm"]}, {"mistakes": []}]}
    M.for_post(ctx, ["a.png", "b.png"], M.Outcome([], pictures, ""))
    M.for_post(ctx, ["c.mp4"], M.Outcome(None, {"state": "mistakes", "mistakes": ["five legs"]}, ""))
    M.for_post(ctx, ["d.png"], None)                                    # not checked
    assert ctx.state["checked"] == {"a.png": ["a third arm"], "b.png": [], "c.mp4": ["five legs"]}


# ---------------------------------------------------------------- the hand count (0.80.4)

THREE = [{"box": [0.0064, 0.7637, 0.1565, 0.8195], "side": "R"}, {"box": [0.363, 0.787, 0.4721, 0.9111], "side": "L"},
         {"box": [0.3957, 0.669, 0.5524, 0.7402], "side": "L"}]              # chat 298, as the detector gave them
TWO = THREE[1:]


def detector(monkeypatch, *answers) -> list:
    """What the hand count says, picture by picture (the last again and again)."""
    asked: list = []

    async def count(sha):
        asked.append(sha)
        return answers[min(len(asked), len(answers)) - 1]
    monkeypatch.setattr(M, "count_hands", count)
    return asked


async def test_a_third_hand_is_found_by_counting(signed_in, app, fakes, monkeypatch):
    """Søren, of chat 298: "the 3rd hand here is not good". Gemma 4 said two arms and two hands, with two boxes. A language
    model knows how many hands a person has; a detector does not."""
    extra(app)
    detector(monkeypatch, THREE, TWO)
    c, _, res, seen = await draw(app, signed_in, fakes, make("a woman on a bed"),
                                 [with_hands([644, 397, 712, 545], [733, 0, 806, 187]), with_hands(), looked(hand(5))],
                                 [spotted(), spotted()])
    assert len(fakes.comfy["prompts"]) == 2                             # made again
    checked = res["display"]["checked"]
    assert checked["rejected"][0]["mistakes"] == ["3 hands on one person"]
    assert checked["pictures"][0]["state"] == "ok" and checked["pictures"][0]["try"] == 2
    close = [b for b in seen["checks"] if HANDS_MARK in last_user(b)]
    assert len(close) == 1                                              # none for the try already found wrong
    steps = [s for s in chats.runs_for_chat(c["id"])[-1]["steps"] if s["type"] == "check"]
    assert [(s["what"], s["verdict"]) for s in steps] == [
        ("picture", "ok"), ("hand count", "mistakes"), ("picture", "ok"), ("hand count", "ok"), ("hands", "ok")]
    assert json.loads(steps[1]["answer"]) == THREE                      # what it found, for the export


async def test_the_close_look_gets_the_hands_the_detector_found(signed_in, app, fakes, monkeypatch):
    extra(app)
    detector(monkeypatch, [{"box": [0.6, 0.7, 0.7, 0.8], "side": "L"}])
    _, _, _, seen = await draw(app, signed_in, fakes, make("a woman waving"),
                               [with_hands([0, 0, 50, 50]), looked(hand(5))], [spotted()])     # a wrong box of its own
    crop = picture_of(seen["checks"][1]["messages"][0]["content"][2])
    assert crop.getpixel((M.HAND_SIDE // 2, M.HAND_SIDE // 2))[0] > 150      # the red square, where the detector said


async def test_a_detector_with_nothing_to_say_changes_nothing(signed_in, app, fakes, monkeypatch):
    extra(app)
    detector(monkeypatch, None)
    _, _, res, seen = await draw(app, signed_in, fakes, make("a woman waving"),
                                 [with_hands([600, 700, 700, 800]), looked(hand(5))], [spotted()])
    assert len(seen["checks"]) == 2 and res["display"]["checked"]["pictures"][0]["state"] == "ok"
    detector(monkeypatch, [])                                           # it saw none: the model's boxes stay
    v = M.Verdict("ok", figures=1, hands=[(0.1, 0.1, 0.2, 0.2)])
    M.judge_count(v, [], "a woman")
    assert v.hands == [(0.1, 0.1, 0.2, 0.2)] and v.state == "ok"


def test_how_many_hands_are_too_many():
    def judged(found, figures=1, prompt="a woman on a bed"):
        v = M.Verdict("ok", figures=figures)
        M.judge_count(v, found, prompt)
        return v.state, v.serious

    assert judged(TWO) == ("ok", [])
    assert judged(THREE) == ("mistakes", ["3 hands on one person"])
    assert judged(THREE, figures=2) == ("ok", [])
    assert judged([*THREE, *THREE[:2]], figures=2) == ("mistakes", ["5 hands on 2 people"])
    assert judged(THREE, figures=0) == ("mistakes", ["3 hands on one person"])     # no clear answer from the model
    assert judged(THREE, prompt="a woman in front of the mirror") == ("ok", [])
    assert judged(THREE, prompt="her reflection in a window") == ("ok", [])


def test_each_hand_counts_once():
    grip = [{"box": [0.278, 0.5261, 0.4186, 0.6534], "side": "L"}, {"box": [0.2479, 0.5173, 0.3239, 0.615], "side": "R"}]
    assert M.distinct_hands(grip) == grip                               # chat 292: overlapping, a left and a right
    twice = [{"box": [0.2, 0.51, 0.28, 0.62], "side": "R"}, {"box": [0.23, 0.52, 0.3, 0.62], "side": "R"}]
    assert M.distinct_hands(twice) == twice[:1]                         # one hand, given twice
    assert M.distinct_hands(THREE) == THREE
    assert M.distinct_hands(["hand", {"box": "here"}, {"box": [1, 2]}, {"box": [0, 0, 0, 0], "side": "L"}]) == [
        {"box": [0, 0, 0, 0], "side": "L"}]
    assert M.distinct_hands(None) == []


def spot(box: list, side: str) -> dict:
    return {"box": box, "side": side}


def test_parts_of_a_picture_find_what_the_whole_missed():
    """Chat 299, measured: crossed arms and a third hand on a thigh. The whole picture found one of the three."""
    right = spot([0.588, 0.468, 0.741, 0.584], "R")
    arm = spot([0.265, 0.456, 0.374, 0.556], "L")
    thigh = spot([0.427, 0.813, 0.537, 0.923], "L")
    parts = [[arm, spot([0.59, 0.461, 0.65, 0.579], "R")], [spot([0.591, 0.467, 0.739, 0.583], "R")],
             [spot([0.422, 0.809, 0.544, 0.927], "L"), spot([0.265, 0.457, 0.374, 0.556], "L")],
             [spot([0.592, 0.467, 0.742, 0.583], "R"), thigh]]
    assert H.merged([right], parts) == [right, parts[2][0], arm]
    assert M.distinct_hands(H.merged([right], parts)) == [right, parts[2][0], arm]


def test_one_part_alone_does_not_make_a_hand():
    """Chat 292, measured: one part took a shoulder for a hand. No other part did."""
    whole = [spot([0.506, 0.636, 0.687, 0.759], "R"), spot([0.589, 0.665, 0.708, 0.789], "L")]
    parts = [[], [spot([0.421, 0.361, 0.501, 0.483], "L")], [spot([0.51, 0.636, 0.65, 0.759], "R")],
             [spot([0.506, 0.637, 0.687, 0.757], "R"), spot([0.601, 0.664, 0.715, 0.789], "L")]]
    assert H.merged(whole, parts) == whole


def test_a_grip_stays_two_hands_and_gets_no_third():
    grip = [spot([0.278, 0.5261, 0.4186, 0.6534], "L"), spot([0.2479, 0.5173, 0.3239, 0.615], "R")]
    assert H.merged(grip, [[], [], [], []]) == grip
    other_side = spot([0.25, 0.52, 0.275, 0.6], "L")                    # the right hand, called a left by two parts
    assert H.merged(grip, [[other_side], [other_side], [], []]) == grip


def test_a_part_gives_its_hand_in_the_whole_picture():
    assert H.in_picture([(0, 0), (0.5, 0.5)], (0.35, 0.4, 1, 1)) == [0.35, 0.4, 0.675, 0.7]
    assert H.in_picture([(0, 0), (0.5, 0.5)], (0, 0, 1, 1)) == [0, 0, 0.5, 0.5]
    assert H.in_picture([(-0.2, 1.3)], (0, 0.4, 0.65, 1)) == [0, 1, 0, 1]   # marks outside the part stay in it


def test_the_parts_cover_the_picture_and_overlap():
    def parts_at(x: float, y: float) -> int:
        return sum(left <= x <= right and top <= y <= bottom for left, top, right, bottom in H.PARTS)

    assert all(parts_at(x / 20, y / 20) for x in range(21) for y in range(21))
    assert parts_at(0.45, 0.2) == parts_at(0.2, 0.45) == parts_at(0.55, 0.8) == parts_at(0.8, 0.55) == 2


async def test_the_count_says_nothing_when_it_cannot(app, tmp_path, monkeypatch):
    sha = blobs.store(spotted())

    async def run(script: str) -> list | None:
        count = tmp_path / "count.py"
        count.write_text(script)
        monkeypatch.setattr(M, "HAND_COUNT", count)
        return await M.count_hands(sha)

    monkeypatch.setattr(M, "HAND_MODEL", tmp_path / "nothing.task")
    assert await run("print('[]')") is None                             # no model: as before 0.80.4
    model = tmp_path / "hand.task"
    model.write_bytes(b"")
    monkeypatch.setattr(M, "HAND_MODEL", model)
    assert await run("print('[]')") == []
    assert await run("import sys; print(sys.argv[1], sys.argv[2])") is None     # no JSON
    assert await run("import os; os.abort()") is None                   # a library that dies
    assert await run("""print('noise'); print('[{"box": [0, 0, 1, 1], "side": "L"}]')""") == [
        {"box": [0, 0, 1, 1], "side": "L"}]
    monkeypatch.setattr(M, "HAND_COUNT_SECONDS", 0.2)
    assert await run("import time; time.sleep(30)") is None             # hung: killed


def test_the_hand_count_itself(tmp_path, monkeypatch):
    """Needs MediaPipe and the model: in the Hub's image, and wherever HUB_HAND_MODEL points at it."""
    if importlib.util.find_spec("mediapipe") is None or not HAND_MODEL.exists():
        pytest.skip("no MediaPipe or no hand model")
    picture = tmp_path / "blue.png"
    picture.write_bytes(spotted())
    out = subprocess.run([sys.executable, "-I", str(M.HAND_COUNT), str(picture), str(HAND_MODEL)], capture_output=True,
                         text=True, timeout=60, check=True)
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []


def test_the_check_knows_a_body_can_end_too_soon():
    assert "a torso rising straight out of a flat duvet" in M.MISTAKES


def test_a_sheet_says_what_is_on_it():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (90, 90, 90)).save(buf, "JPEG")
    frames = [(1.5, buf.getvalue()), (2.5, buf.getvalue())]
    assert M.sheet(frames) != M.sheet(frames, labels=["crop 1", "crop 2"])
