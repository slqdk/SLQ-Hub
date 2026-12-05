"""Characters (0.111.0, Søren: "Skal der være en sektion i movies, hvor man kan oprette karakterer måske med et enkelt
prøvebillede først, og så hvis figuren er godkendt, så kan den lave billeder nok til at lave en Lora?" - and Movies and
its characters for everyone on the Hub): casting from the words or a picture of one's own, the recipe's 24 pictures
made from the anchor, the vision check, a training of kind "character" with the recipe's captions, a person's training
decided by the admin (now or tonight), a checkpoint as the character's LoRA, the character in a series' cast."""
from __future__ import annotations

import asyncio
import io
import json
from datetime import datetime

from PIL import Image

from app.agent.prompt import local_tz
from app.movies import characters as CH
from app.training import runs as R

from .test_images_models import _install
from .test_loras import KLEIN, ORIGIN, safetensors
from .test_people import add_person, client_from, sign_in
from .test_training import KLEIN_REPOS, wait_for

API = "/hub/api/characters"
MOVIES = "/hub/api/movies"
COLOURS = [(200, 30, 30), (30, 30, 200), (30, 200, 30), (120, 120, 120)]


def picture(colour=(200, 30, 30), size=(576, 704)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "PNG")
    return buf.getvalue()


def nodes(graph: dict, kind: str) -> list[dict]:
    return [n["inputs"] for n in graph.values() if n["class_type"] == kind]


def prompt_in(graph: dict) -> str:
    return " | ".join(n["inputs"]["text"] for n in graph.values()
                      if isinstance((n.get("inputs") or {}).get("text"), str))


async def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


async def done(app, cid: str, key: str) -> None:
    task = app.state.hub.extras["characters"].tasks[(cid, key)]
    await asyncio.wait_for(asyncio.shield(task), 15)


def local(hour: int) -> float:
    return datetime(2026, 12, 5, hour, 10, tzinfo=local_tz()).timestamp()


async def lora(client, name: str, trigger: str) -> str:
    return (await ok(await client.post("/hub/api/loras", files={"file": (f"{name}.safetensors", safetensors(KLEIN),
                                                                         "x")},
                                       data={"trigger": trigger}, headers=ORIGIN)))["id"]


async def pictures_made(client, app, fakes, cid: str) -> dict:
    fakes.comfy["pictures"] = [picture(c) for c in COLOURS]
    await ok(await client.post(f"{API}/{cid}/pictures", json={}, headers=ORIGIN))
    await done(app, cid, "pictures")
    return await ok(await client.get(f"{API}/{cid}"))


async def test_a_character_from_its_words_to_its_lora_and_into_a_series(signed_in, app, fakes, monkeypatch):
    monkeypatch.setattr(R, "POLL_S", 0.01)
    hub = app.state.hub
    t = hub.extras["training"]
    _install(hub, "flux2-klein-4b")
    hub.settings.update("images", {"model": "flux2-klein-4b"})
    over = await ok(await signed_in.get(API))
    assert over["mine"] == [] and over["options"]["admin"] is True and len(over["options"]["recipe"]) == 24
    assert {b["id"] for b in over["options"]["bases"]} == {"flux2-klein-4b", "flux2-klein-9b",
                                                           "flux2-klein-9b-uncensored"}
    assert (await signed_in.post(API, json={"name": " "}, headers=ORIGIN)).status_code == 400
    c = await ok(await signed_in.post(API, json={"name": "Nissen", "look": "a little Christmas elf boy, pointed "
                                                 "ears, red felt hat"}, headers=ORIGIN))
    cid = c["id"]
    assert c["stage"] == "casting" and c["shared"] is True and c["mine"] is True and len(c["recipe"]) == 24
    assert (await signed_in.post(f"{API}/{cid}/pictures", json={}, headers=ORIGIN)).status_code == 400   # no anchor

    # 1. Casting: four pictures from the words - the whole figure, portrait - one chosen as the anchor
    fakes.comfy["pictures"] = [picture(c) for c in COLOURS]
    await ok(await signed_in.post(f"{API}/{cid}/cast", headers=ORIGIN))
    await done(app, cid, "cast")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    assert len(c["candidates"]) == 4
    g = fakes.comfy["prompts"][0]
    assert ("Nissen: a little Christmas elf boy, pointed ears, red felt hat. A character design picture: one figure, "
            "the whole body from head to feet") in prompt_in(g)
    assert [(n["width"], n["height"]) for n in nodes(g, "EmptyFlux2LatentImage")] == [(896, 1152)]
    blue = c["candidates"][1]["file"]
    assert (await signed_in.post(f"{API}/{cid}/anchor", json={"file": "pics/x.png"}, headers=ORIGIN)).status_code == 404
    c = await ok(await signed_in.post(f"{API}/{cid}/anchor", json={"file": blue}, headers=ORIGIN))
    assert c["stage"] == "pictures" and c["anchor"] == blue and c["picture"] == blue
    r = await signed_in.get(f"{API}/{cid}/file", params={"path": blue})
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).getpixel((3, 3))[:3] == COLOURS[1]
    for bad in ("../character.json", "pics/../../x.png", "character.json"):
        assert (await signed_in.get(f"{API}/{cid}/file", params={"path": bad})).status_code == 404

    # 2. The recipe: 24 changes, each of the anchor, with the identity sentence and the picture's own words
    before = len(fakes.comfy["prompts"])
    c = await pictures_made(signed_in, app, fakes, cid)
    graphs = fakes.comfy["prompts"][before:]
    assert len(graphs) == 24 and c["made"] == 24 and c["kept"] == 24
    texts = [prompt_in(g) for g in graphs]
    assert all(x.startswith("The same character as in the picture: Nissen, a little Christmas elf boy, pointed ears, "
                            "red felt hat. Keep the face, age, proportions, clothes and colours exactly") for x in texts)
    assert texts[0].endswith("Full body from head to feet, front view, standing straight with arms relaxed, a friendly "
                             "neutral expression, on a plain light grey background.")
    assert "Close-up of the face, talking with the mouth open mid-word" in texts[7]
    assert all(len(nodes(g, "LoadImage")) == 1 for g in graphs)          # the anchor, each time
    assert c["picture"] == c["recipe"][0]["picture"]["file"]             # the front picture is its sheet now
    # one dropped by hand; the vision model drops one that is not the same character, not the one dropped by hand
    c = await ok(await signed_in.post(f"{API}/{cid}/keep", json={"slot": "back", "keep": False}, headers=ORIGIN))
    assert c["kept"] == 23
    fakes.llama["replies"] = [{"content": json.dumps({"same": True, "why": "same face and hat"})}] * 23 + \
        [{"content": json.dumps({"same": False, "why": "another face"})}]
    await ok(await signed_in.post(f"{API}/{cid}/check", headers=ORIGIN))
    await done(app, cid, "check")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    by = {x["slot"]: x["picture"] for x in c["recipe"]}
    assert by["above"]["keep"] is False and by["above"]["check"]["same"] is False
    assert by["back"]["keep"] is False and by["back"]["check"]["same"] is True and c["kept"] == 22
    req = fakes.llama["requests"][-1]["messages"][0]["content"]
    assert [p["type"] for p in req] == ["text", "image_url", "image_url"] and "Picture 1 shows a character (Nissen" in \
        req[0]["text"]
    assert (await signed_in.post(f"{API}/{cid}/check", headers=ORIGIN)).status_code == 200      # all checked now
    await asyncio.sleep(0.05)
    assert "Every picture is checked" in (await ok(await signed_in.get(f"{API}/{cid}")))["errors"]["check"]
    # one made again
    fakes.comfy["pictures"] = [picture((10, 10, 10))]
    await ok(await signed_in.post(f"{API}/{cid}/pictures", json={"slots": ["above"]}, headers=ORIGIN))
    await done(app, cid, "pictures")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    assert [x for x in c["recipe"] if x["slot"] == "above"][0]["picture"]["keep"] is True and c["kept"] == 23

    # 3. Training: the admin's starts at once, on the base its picture model needs; the recipe's words as captions
    fakes.hf["repos"] = KLEIN_REPOS
    c = await ok(await signed_in.post(f"{API}/{cid}/train", json={"steps": 500}, headers=ORIGIN))
    rid = c["training_view"]["run"]
    assert c["stage"] == "training" and c["training_view"]["state"] == "started" and c["trigger"].startswith("nissen")
    await wait_for(lambda: t._load(rid)["state"] == "done", 15)
    run = t._load(rid)
    assert run["kind"] == "character" and run["category"] == "Characters" and run["base"] == "flux2-klein-4b"
    trig = c["trigger"]
    assert (t.root / rid / "images" / "talk.txt").read_text() == (
        f"{trig}, close-up of the face, talking with the mouth open mid-word, soft daylight, on a plain beige "
        "background")
    assert not (t.root / rid / "images" / "back.jpg").exists() and len(list((t.root / rid / "images").glob("*.jpg"))) == 23
    cfg = fakes.trainer["jobs"][rid]["config"]["config"]["process"][0]
    assert cfg["train"]["content_or_style"] == "content" and cfg["train"]["lr"] == 1e-4
    assert cfg["sample"]["prompts"][0].startswith(f"{trig}, the whole figure from head to feet")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    tv = c["training_view"]
    assert tv["run_state"] == "done" and tv["checkpoints"] == [250, 500] and tv["samples"][0]["step"] == 250
    r = await signed_in.get(f"{API}/{cid}/sample", params={"path": tv["samples"][0]["files"][0]})
    assert r.status_code == 200
    assert (await signed_in.get(f"{API}/{cid}/sample", params={"path": "../../hub.db"})).status_code == 404

    # 4. Ready: a checkpoint becomes its LoRA, under Characters
    c = await ok(await signed_in.post(f"{API}/{cid}/use", json={"step": 500}, headers=ORIGIN))
    entry = hub.extras["loras"].get(c["lora"])
    assert c["stage"] == "ready" and entry["category"] == "Characters" and entry["trigger"] == trig
    assert entry["base"] == "flux2-klein" and "(character, step 500" in entry["note"]

    # Into a series: the character's name, looks, LoRA and sheet (a copy, chosen)
    s = await ok(await signed_in.post(MOVIES, json={"name": "Jul"}, headers=ORIGIN))
    sid = s["id"]
    s = await ok(await signed_in.post(f"{MOVIES}/{sid}/cast", json={"character": cid}, headers=ORIGIN))
    m = s["cast"][0]
    assert (m["name"], m["character"], m["lora"]) == ("Nissen", cid, c["lora"])
    assert m["sheet"].startswith("cast/") and m["variants"][0]["from"] == "character" and m["sheet_state"] == "fresh"
    assert m["character_info"]["stage"] == "ready"
    assert (await signed_in.post(f"{MOVIES}/{sid}/cast", json={"character": cid}, headers=ORIGIN)).status_code == 400
    r = await signed_in.patch(f"{MOVIES}/{sid}/cast/{m['id']}", json={"look": "a tall man"}, headers=ORIGIN)
    assert r.status_code == 400 and "Characters" in r.json()["detail"]
    # its looks follow the character
    await ok(await signed_in.patch(f"{API}/{cid}", json={"look": "a little elf, green hat"}, headers=ORIGIN))
    s = await ok(await signed_in.get(f"{MOVIES}/{sid}"))
    assert s["cast"][0]["look"] == "a little elf, green hat" and s["cast"][0]["sheet_state"] == "stale"

    # Deleted from Characters: the series keeps it as it was - LoRA, looks and sheet
    await ok(await signed_in.delete(f"{API}/{cid}", headers=ORIGIN))
    s = await ok(await signed_in.get(f"{MOVIES}/{sid}"))
    m = s["cast"][0]
    assert "character" not in m and m["lora"] == c["lora"] and m["look"] == "a little elf, green hat"
    assert (await signed_in.get(f"{MOVIES}/{sid}/file", params={"path": m["sheet"]})).status_code == 200
    assert hub.extras["loras"].get(c["lora"]) is not None and not (t.root / rid).exists()


async def test_people_have_their_own_series_characters_and_a_say_from_the_admin(signed_in, app, fakes, monkeypatch):
    hub = app.state.hub
    lib, t = hub.extras["characters"], hub.extras["training"]
    _install(hub, "flux2-klein-4b")
    hub.settings.update("images", {"model": "flux2-klein-4b"})
    toon, secret = await lora(signed_in, "toon", "toonxv"), await lora(signed_in, "rikke", "rkxv")
    await ok(await signed_in.patch(f"/hub/api/loras/{toon}", json={"movies": True}, headers=ORIGIN))
    theirs = await ok(await signed_in.post(MOVIES, json={"name": "The admin's"}, headers=ORIGIN))
    private = await ok(await signed_in.post(API, json={"name": "Hemmelig", "look": "a red fox"}, headers=ORIGIN))
    await ok(await signed_in.patch(f"{API}/{private['id']}", json={"shared": False}, headers=ORIGIN))
    person = await add_person(signed_in)
    started: list[tuple[str, dict | None]] = []

    async def start(rid, resume=False, meta=None):          # the trainer itself: tests/test_training.py
        started.append((rid, meta))
        return t._set(rid, state="queued")
    monkeypatch.setattr(t, "start", start)
    seen: list[dict] = []
    finished = hub.scheduler.on_finish

    def spy(job):
        seen.append(dict(job.meta))
        if finished:
            finished(job)
    hub.scheduler.on_finish = spy

    async with client_from(app) as phone:
        await sign_in(phone)
        # Movies: series of their own; the admin's is not there for them (nor theirs for the admin)
        over = await ok(await phone.get(MOVIES))
        assert over["series"] == [] and [x["id"] for x in over["options"]["loras"]] == [toon]
        mine = await ok(await phone.post(MOVIES, json={"name": "Mine"}, headers=ORIGIN))
        assert [x["id"] for x in (await ok(await phone.get(MOVIES)))["series"]] == [mine["id"]]
        assert (await phone.get(f"{MOVIES}/{theirs['id']}")).status_code == 404
        assert (await phone.delete(f"{MOVIES}/{theirs['id']}", headers=ORIGIN)).status_code == 404
        assert (await signed_in.get(f"{MOVIES}/{mine['id']}")).status_code == 404
        assert [x["id"] for x in (await ok(await signed_in.get(MOVIES)))["series"]] == [theirs["id"]]
        # only the LoRAs people may use in Movies
        r = await phone.patch(f"{MOVIES}/{mine['id']}", json={"style": {"lora": secret}}, headers=ORIGIN)
        assert r.status_code == 400 and "people may use" in r.json()["detail"]
        await ok(await phone.patch(f"{MOVIES}/{mine['id']}", json={"style": {"lora": toon}}, headers=ORIGIN))
        assert (await phone.get("/hub/api/loras")).status_code == 403              # not the LoRA list itself

        # Characters: the admin's private one is not there; shared, it is - to use, not to change
        assert (await ok(await phone.get(API)))["others"] == []
        assert (await phone.get(f"{API}/{private['id']}")).status_code == 404
        await ok(await signed_in.patch(f"{API}/{private['id']}", json={"shared": True}, headers=ORIGIN))
        assert [x["id"] for x in (await ok(await phone.get(API)))["others"]] == [private["id"]]
        r = await phone.patch(f"{API}/{private['id']}", json={"name": "Mine now"}, headers=ORIGIN)
        assert r.status_code == 403 and "only they can change it" in r.json()["detail"]
        s = await ok(await phone.post(f"{MOVIES}/{mine['id']}/cast", json={"character": private["id"]},
                                      headers=ORIGIN))
        assert s["cast"][0]["character"] == private["id"]

        # Their own: a photo of a real person as the anchor makes it private
        pc = await ok(await phone.post(API, json={"name": "Bamse", "look": "a brown teddy bear"}, headers=ORIGIN))
        cid = pc["id"]
        r = await phone.post(f"{API}/{cid}/picture", files={"file": ("me.jpg", picture((90, 60, 30)), "image/png")},
                             data={"photo": "true"}, headers=ORIGIN)
        c = await ok(r)
        assert c["anchor"].startswith("pics/anchor-") and c["photo"] is True and c["shared"] is False
        # the admin sees it among other people's (to decide on its training); nobody else does
        assert [x["shared"] for x in (await ok(await signed_in.get(API)))["others"] if x["id"] == cid] == [False]
        tiny = await phone.post(f"{API}/{cid}/picture", files={"file": ("t.png", picture(size=(100, 90)), "image/png")},
                                headers=ORIGIN)
        assert tiny.status_code == 400 and "too small" in tiny.json()["detail"]
        c = await pictures_made(phone, app, fakes, cid)
        assert c["made"] == 24
        assert any(m.get("user_id") == person["id"] for m in seen)       # the card's time is theirs
        # A training: theirs waits for the admin - and can be taken back while it waits
        c = await ok(await phone.post(f"{API}/{cid}/train", json={}, headers=ORIGIN))
        assert c["training_view"]["state"] == "requested" and started == []
        first = c["training_view"]["run"]
        c = await ok(await phone.post(f"{API}/{cid}/training/stop", headers=ORIGIN))
        assert c["training_view"] is None and not (t.root / first).exists()
        c = await ok(await phone.post(f"{API}/{cid}/train", json={}, headers=ORIGIN))
        assert (await phone.post(f"{API}/{cid}/decide", json={"when": "now"}, headers=ORIGIN)).status_code == 403
        over = await ok(await signed_in.get(API))
        assert [x["id"] for x in over["requests"]] == [cid] and over["requests"][0]["by_name"] == "Maria"
        c = await ok(await signed_in.post(f"{API}/{cid}/decide", json={"when": "tonight"}, headers=ORIGIN))
        assert c["training_view"]["state"] == "tonight"
        assert await lib.tick(local(12)) == [] and started == []
        assert await lib.tick(local(2)) == [cid]
        assert started == [(c["training_view"]["run"], {"user_id": person["id"]})]
        assert (await ok(await phone.get(f"{API}/{cid}")))["training_view"]["state"] == "started"
        assert (await ok(await signed_in.get(API)))["requests"] == []
        # made from words, a character starts shared
        c2 = await ok(await phone.post(API, json={"name": "Kat", "look": "a black cat"}, headers=ORIGIN))
        assert c2["shared"] is True


async def test_a_training_needs_enough_kept_pictures_and_the_recipe_is_whole(signed_in, app, fakes):
    hub = app.state.hub
    _install(hub, "flux2-klein-4b")
    hub.settings.update("images", {"model": "flux2-klein-4b"})
    c = await ok(await signed_in.post(API, json={"name": "Æble Ø", "look": "an apple"}, headers=ORIGIN))
    cid = c["id"]
    await ok(await signed_in.post(f"{API}/{cid}/picture", files={"file": ("a.png", picture(), "image/png")},
                                  headers=ORIGIN))
    fakes.comfy["pictures"] = [picture()]
    await ok(await signed_in.post(f"{API}/{cid}/pictures", json={"slots": ["front", "talk"]}, headers=ORIGIN))
    await done(app, cid, "pictures")
    r = await signed_in.post(f"{API}/{cid}/train", json={}, headers=ORIGIN)
    assert r.status_code == 400 and "At least 10 kept pictures" in r.json()["detail"]
    assert (await signed_in.post(f"{API}/{cid}/pictures", json={"slots": ["nope"]}, headers=ORIGIN)).status_code == 400
    # a new anchor: the pictures from the one before are "before a change", and made again by "the missing"
    await ok(await signed_in.post(f"{API}/{cid}/picture", files={"file": ("b.png", picture((1, 2, 3)), "image/png")},
                                  headers=ORIGIN))
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    assert c["made"] == 0 and [x["state"] for x in c["recipe"][:2]] == ["stale", "none"]
    assert len({s for s, _, _ in CH.RECIPE}) == 24 and CH.make_trigger("Æble Ø")[:6] == "aebleo"
    assert CH.parse_check('{"same": false, "why": "other"}') == (False, "other") and CH.parse_check("x")[0] is None


async def test_pictures_of_ones_own_made_into_the_four_to_choose_the_anchor_from(signed_in, app, fakes):
    """0.129.0, Søren: "Hvis nu jeg har et par halvdårlige billeder af en person/dyr/nisse jeg gerne vil bruge i den
    her sammenhæng.. Er det så muligt? Altså at vælge mere end et billede [fra] computeren?" - up to four pictures of
    one's own, several at once: one used as it is, or the four to choose from made from them all."""
    hub = app.state.hub
    _install(hub, "flux2-klein-4b")
    hub.settings.update("images", {"model": "flux2-klein-4b"})
    lib = hub.extras["characters"]
    cid = (await ok(await signed_in.post(API, json={"name": "Bamse"}, headers=ORIGIN)))["id"]       # no words
    r = await signed_in.post(f"{API}/{cid}/cast", headers=ORIGIN)
    assert r.status_code == 400 and r.json()["detail"] == "Describe how Bamse looks first, or add pictures of your own."
    # three at once, each its own shape
    shapes = [((90, 60, 30), (1200, 800)), ((80, 50, 20), (600, 900)), ((70, 40, 10), (700, 700))]
    c = await ok(await signed_in.post(f"{API}/{cid}/own", files=[
        ("files", (f"{n}.jpg", picture(col, size), "image/png")) for n, (col, size) in enumerate(shapes)],
        headers=ORIGIN))
    assert len(c["own"]) == 3 and c["own_max"] == 4 and c["anchor"] == "" and c["shared"] is True
    assert all(v["file"].startswith("pics/own-") and v["photo"] is False for v in c["own"])
    # someone else who sees it (it is shared) does not see one's own pictures
    assert lib.detail(cid, {"id": "u-other", "role": "member"})["own"] == []
    r = await signed_in.post(f"{API}/{cid}/own", files=[("files", ("a.png", picture(), "image/png")),
                                                         ("files", ("b.png", picture(), "image/png"))], headers=ORIGIN)
    assert r.status_code == 400 and r.json()["detail"] == "4 pictures of your own at most - Bamse has 3, so 1 more."
    r = await signed_in.post(f"{API}/{cid}/own", files=[("files", ("x.png", b"nope", "image/png"))], headers=ORIGIN)
    assert r.status_code == 400 and r.json()["detail"] == "That could not be read as a picture (UnidentifiedImageError)."
    # Produce Now: four made from all three - upright at the casting's size, whatever their shapes
    fakes.comfy["pictures"] = [picture(col) for col in COLOURS]
    before = len(fakes.comfy["prompts"])
    await ok(await signed_in.post(f"{API}/{cid}/cast", headers=ORIGIN))
    await done(app, cid, "cast")
    graphs = fakes.comfy["prompts"][before:]
    assert len(graphs) == 4
    assert all(len(nodes(g, "LoadImage")) == 3 for g in graphs)
    assert [(n["width"], n["height"]) for n in nodes(graphs[0], "EmptyFlux2LatentImage")] == [(896, 1152)]
    assert prompt_in(graphs[0]).startswith("Pictures 1, 2 and 3 show the same figure, Bamse. Make one new, clear and "
                                           "sharp picture of exactly this figure: the whole body, standing")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    assert len(c["candidates"]) == 4 and all(v["from"] == "own" and "photo" not in v for v in c["candidates"])
    # one of one's own as it is: the anchor; out of the list, the anchor keeps its file - another's goes
    first, second = c["own"][0]["file"], c["own"][1]["file"]
    c = await ok(await signed_in.post(f"{API}/{cid}/anchor", json={"file": first}, headers=ORIGIN))
    assert c["anchor"] == first and c["photo"] is False and c["stage"] == "pictures"
    c = await ok(await signed_in.post(f"{API}/{cid}/own/remove", json={"file": first}, headers=ORIGIN))
    c = await ok(await signed_in.post(f"{API}/{cid}/own/remove", json={"file": second}, headers=ORIGIN))
    assert len(c["own"]) == 1 and c["anchor"] == first
    assert (await signed_in.get(f"{API}/{cid}/file", params={"path": first})).status_code == 200
    assert (await signed_in.get(f"{API}/{cid}/file", params={"path": second})).status_code == 404
    assert (await signed_in.post(f"{API}/{cid}/own/remove", json={"file": second}, headers=ORIGIN)).status_code == 404
    # a photo of a real person: private - and so is an anchor made from it
    c = await ok(await signed_in.post(f"{API}/{cid}/own", files=[("files", ("me.jpg", picture(), "image/png"))],
                                      data={"photo": "true"}, headers=ORIGIN))
    assert c["shared"] is False and [v["photo"] for v in c["own"]] == [False, True]
    await ok(await signed_in.post(f"{API}/{cid}/cast", headers=ORIGIN))
    await done(app, cid, "cast")
    c = await ok(await signed_in.get(f"{API}/{cid}"))
    assert prompt_in(fakes.comfy["prompts"][-1]).startswith("Pictures 1 and 2 show the same figure, Bamse.")
    made = c["candidates"][0]
    assert made["photo"] is True
    c = await ok(await signed_in.post(f"{API}/{cid}/anchor", json={"file": made["file"]}, headers=ORIGIN))
    assert c["photo"] is True and c["anchor"] == made["file"]
