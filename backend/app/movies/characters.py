"""Characters (0.111.0) - Movies' library of figures, each with its own LoRA.

Søren, with nine pictures of a nisse that were nine different nisser in one costume: "Skal der være en sektion i
movies, hvor man kan oprette karakterer måske med et enkelt prøvebillede først, og så hvis figur/personen/dyret er
godkendt, så kan den lave billeder nok til at lave en Lora?" - and everyone on the Hub should use Movies and the
characters made there, other people's too.

A character is made in four stages; each stops for its owner and goes on from there whenever they come back:
1. Casting: pictures from the words - or from pictures of one's own (0.129.0: up to four, half good ones too, made
   into four clean ones), or one of those as it is - one is chosen as the anchor. Everything after it is made from the
   anchor, so the character keeps one face.
2. Pictures: the recipe's 24 pictures, each made from the anchor by the picture model's change (FLUX.2 klein reads
   it as a reference): turned round, up close with five expressions (talking among them, for lip sync later), in
   poses and places, in other light. Only a few have Christmas-like or busy places: a LoRA learns the background too.
   The vision model compares each with the anchor and drops one that is not the same character; the owner keeps or
   drops any picture in the end, and makes one again.
3. Training: the kept pictures as a training of kind "character" (app/training/runs.py), each captioned with the
   recipe's words for it - the pose, the framing, the place, never the character itself, so the trigger word takes
   the character. The admin's starts at once; a person's waits for the admin, who starts it now or tonight
   (01:00-06:00, when nobody chats): a training holds the card for an hour or more.
4. Ready: a checkpoint chosen by its sample pictures becomes the character's LoRA.

The library is the Hub's: a character is its owner's to change, and anyone may put one that is shared into their
series (studio.py links the cast member: the LoRA and the looks follow the character). One made from a picture of a
real person starts private. The admin sees and can change every character.

The files live in data/characters/<id>/ (character.json, pics/), out of the sandbox's reach. The jobs run through the
queue like Movies' (owner "movies", priority normal: chats go first); a person's jobs carry their user id, so the card's
time is theirs in Settings -> Usage.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from .. import auth
from ..audio.pipeline import LANGUAGE_NAMES
from . import cut as C
from .common import (PICTURE_MAX, PRIORITY, MovieError, _now, _text, is_member, own_picture,
                     pipeline_pictures)


def _and_or(items: list[str]) -> str:
    return items[0] if len(items) < 2 else f"{', '.join(items[:-1])} or {items[-1]}"

log = logging.getLogger(__name__)

ID_RE = re.compile(r"^[a-z0-9]{2,16}$")
FILE_RE = re.compile(r"^(pics/[a-z0-9][a-z0-9-]{0,80}\.png|voice/[a-z0-9][a-z0-9-]{0,80}\.wav)$")
NAME_MAX, LOOK_MAX = 60, 600
CAST_COUNT = 4                       # pictures per casting
CAST_SIZE = (896, 1152)              # portrait, about a megapixel: the whole figure, with a face big enough to keep
MAX_CANDIDATES = 12                  # casting pictures kept (the anchor always)
MAX_UPLOAD = PICTURE_MAX
OWN_MAX = 4                          # pictures of one's own (0.129.0): the four to choose from are made from them all
MIN_KEEP = 10                        # kept pictures before a training (20 or more is better)
STEPS = 1500                         # Training's default; 250-6000
NIGHT = (1, 6)                       # tonight: a person's training starts between 01:00 and 06:00, local time
TICK = 60
JOBS = ("cast", "pictures", "check", "voice")
VOICE_LANGUAGE = "da"                # 0.127.0: the language a voice from words is made in (0.127.1: its own choice)

# The recipe: (slot, label, the words). The words go after the identity sentence in the change's prompt, and - with
# the first letter small and the trigger word first - are the picture's caption for the training.
RECIPE: list[tuple[str, str, str]] = [
    ("front", "Front, whole figure",
     "Full body from head to feet, front view, standing straight with arms relaxed, a friendly neutral expression, "
     "on a plain light grey background."),
    ("three-left", "Three-quarter left",
     "Full body, three-quarter view turned to the left, standing, on a plain light grey background."),
    ("three-right", "Three-quarter right",
     "Full body, three-quarter view turned to the right, standing, on a plain light grey background."),
    ("profile", "Profile", "Full body, side view in profile facing left, standing, on a plain light grey background."),
    ("back", "From behind", "Full body seen from behind, standing, on a plain light grey background."),
    ("portrait", "Head and shoulders",
     "Head and shoulders facing the camera, a calm neutral expression, on a plain white background."),
    ("laugh", "Laughing", "Close-up of the face, laughing with the mouth open, on a plain light grey background."),
    ("talk", "Talking", "Close-up of the face, talking with the mouth open mid-word, soft daylight, on a plain beige "
                        "background."),
    ("surprised", "Surprised", "Close-up of the face, surprised with raised eyebrows and the mouth in an O, on a plain "
                               "light blue background."),
    ("sad", "Sad", "Close-up of the face, sad, looking slightly down, on a plain grey background."),
    ("grumpy", "Grumpy", "Half body, grumpy with arms crossed, on a plain white background."),
    ("side-face", "Face in profile", "Head and shoulders in profile, side view, on a plain light grey background."),
    ("gesture", "Talking, gesturing", "Head and shoulders, three-quarter view, talking and gesturing with one hand, on "
                                      "a plain beige background."),
    ("wave", "Waving", "Half body, waving at the camera and smiling, in a garden, daylight."),
    ("holding", "Holding a present", "Half body, holding a small wrapped present with both hands, in a simple "
                                     "kitchen, morning light."),
    ("chair", "On a chair", "Full body, sitting on a wooden chair in a simple kitchen, daylight."),
    ("walk", "Walking", "Full body, walking towards the camera on a forest path, overcast light."),
    ("run", "Running", "Full body, running, side view, on a village street, daytime."),
    ("floor", "On the floor", "Full body, sitting cross-legged on the floor, on a plain light grey background."),
    ("point", "Pointing", "Half body, pointing at something outside the picture, excited, in a wooden workshop."),
    ("jump", "Jumping", "Full body, jumping with joy in an open field, bright sunshine."),
    ("night", "At night", "Medium shot, outdoors at night under a warm street lamp."),
    ("summer", "Summer garden", "Medium shot, in a green summer garden, bright daylight."),
    ("above", "From above", "Full body seen from above at a high angle, sitting on a rug in a plain living room."),
]
SLOTS = [s for s, _, _ in RECIPE]
WORDS = {s: w for s, _, w in RECIPE}
LABELS = {s: label for s, label, _ in RECIPE}

CASTING = ("{name}: {look}. A character design picture: one figure, the whole body from head to feet, standing and "
           "facing the viewer with a friendly expression, on a plain light grey background, nothing else in the "
           "picture.")
# 0.129.0, Søren: "Hvis nu jeg har et par halvdårlige billeder af en person/dyr/nisse jeg gerne vil bruge i den her
# sammenhæng.. Er det så muligt? Altså at vælge mere end et billede [fra] computeren?" - the four to choose the anchor
# from, made from the pictures of one's own (a change of them all, upright at CAST_SIZE whatever their shapes).
OWN_CASTING = ("{shown} {who}. Make one new, clear and sharp picture of exactly this figure: the whole body, standing "
               "and facing the viewer with a friendly expression, the face clearly seen, on a plain light grey "
               "background, nothing else in the picture. Keep the face, age, proportions, hair or fur, clothes and "
               "colours exactly as in the {pictures} - and the style: a photo stays a photo, a drawing a drawing.")
SAME = "The same character as in the picture{who}. Keep the face, age, proportions, clothes and colours exactly as in " \
       "the picture."
CHECK = ("Picture 1 shows a character{who}. Is the figure in picture 2 the same character - the same face, hair, body "
         "shape, clothes and colours? A different pose, expression, place, light or framing is fine; only the "
         "character counts. Answer with JSON only: {{\"same\": true or false, \"why\": \"a few words\"}}.")
CHECK_SCHEMA = {"type": "object", "properties": {"same": {"type": "boolean"}, "why": {"type": "string"}},
                "required": ["same", "why"]}
# the picture model a character's pictures are made with -> the klein base its LoRA is trained on
BASE_OF = {"flux2-klein-4b": "flux2-klein-4b", "flux2-klein-9b": "flux2-klein-9b",
           "flux2-klein-9b-base": "flux2-klein-9b", "flux2-klein-9b-uncensored": "flux2-klein-9b-uncensored"}


class CharacterError(MovieError):
    pass


def caption(trigger: str, slot: str) -> str:
    words = WORDS[slot].rstrip(".")
    return f"{trigger}, {words[:1].lower()}{words[1:]}"


def make_trigger(name: str) -> str:
    """A made-up word for the LoRA: the name's letters and three random ones - "Nissen" -> "nissenq7k"."""
    letters = re.sub(r"[^a-z]", "", name.lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa"))[:16]
    return f"{letters or 'char'}{secrets.choice('qxzvk')}{secrets.randbelow(10)}{secrets.choice('qxzvk')}"


def night_now(now: float | None = None) -> bool:
    from ..agent.prompt import local_tz
    t = datetime.fromtimestamp(time.time() if now is None else now, local_tz())
    return NIGHT[0] <= t.hour < NIGHT[1]


class Characters:
    def __init__(self, hub):
        self.hub = hub
        self.root = Path(hub.env.data_dir) / "characters"
        self.locks: dict[str, asyncio.Lock] = {}
        self.tasks: dict[tuple[str, str], asyncio.Task] = {}
        self.queues: dict[tuple[str, str], list[str]] = {}
        self.live: dict[tuple[str, str], dict] = {}
        self.errors: dict[tuple[str, str], str] = {}
        self.schedule_job: asyncio.Task | None = None

    # ------------------------------------------------------------ storage
    def _dir(self, cid: str) -> Path:
        if not ID_RE.match(cid or ""):
            raise CharacterError("No such character.", 404)
        return self.root / cid

    def load(self, cid: str) -> dict:
        try:
            return json.loads((self._dir(cid) / "character.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise CharacterError("No such character.", 404) from None

    def peek(self, cid: str) -> dict | None:
        """A character as it is, whoever asks - for a series that has it in its cast (studio.py)."""
        try:
            return self.load(cid)
        except MovieError:
            return None

    def _save(self, c: dict) -> None:
        d = self._dir(c["id"])
        d.mkdir(parents=True, exist_ok=True)
        c["updated"] = _now()
        tmp = d / f".character.{secrets.token_hex(4)}.tmp"
        tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(d / "character.json")

    @asynccontextmanager
    async def edit(self, cid: str):
        lock = self.locks.setdefault(cid, asyncio.Lock())
        async with lock:
            c = self.load(cid)
            yield c
            self._tidy(c)
            self._save(c)

    def path(self, cid: str, rel: str) -> Path:
        if not FILE_RE.match(rel or ""):
            raise CharacterError("No such file.", 404)
        p = self._dir(cid) / rel
        if p.is_symlink() or not p.resolve().is_relative_to(self._dir(cid).resolve()):
            raise CharacterError("No such file.", 404)
        return p

    def file(self, cid: str, rel: str) -> Path:
        p = self.path(cid, rel)
        if not p.is_file():
            raise CharacterError("No such file.", 404)
        return p

    def _put(self, cid: str, rel: str, data: bytes) -> str:
        p = self.path(cid, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{secrets.token_hex(3)}.tmp")
        tmp.write_bytes(data)
        tmp.replace(p)
        return rel

    @staticmethod
    def _files(c: dict) -> set[str]:
        out = {v["file"] for v in (c.get("candidates") or []) + (c.get("own") or [])}
        out |= {p["file"] for p in (c.get("pictures") or {}).values() if p.get("file")}
        if c.get("anchor"):
            out.add(c["anchor"])
        if c.get("voice_clip"):
            out.add(c["voice_clip"])
        return out

    def _tidy(self, c: dict) -> None:
        keep = self._files(c)
        for sub in ("pics", "voice"):
            folder = self._dir(c["id"]) / sub
            if folder.is_dir():
                for p in folder.iterdir():
                    if p.is_file() and not p.name.startswith(".") and f"{sub}/{p.name}" not in keep:
                        p.unlink(missing_ok=True)

    # ------------------------------------------------------------ who may do what
    @staticmethod
    def _admin(user: dict | None) -> bool:
        return user is not None and not is_member(user)

    def visible(self, c: dict, user: dict | None) -> bool:
        return self._admin(user) or (user is not None and (c.get("owner") == user.get("id") or bool(c.get("shared"))))

    def editable(self, c: dict, user: dict | None) -> bool:
        return self._admin(user) or (user is not None and c.get("owner") == user.get("id"))

    def get(self, cid: str, user: dict | None, edit: bool = False) -> dict:
        c = self.load(cid)
        if not self.visible(c, user):
            raise CharacterError("No such character.", 404)
        if edit and not self.editable(c, user):
            raise CharacterError(f"{c['name']} is {c.get('owner_name') or 'someone else'}'s - only they can change "
                                 "it.", 403)
        return c

    def visible_loras(self, user: dict | None) -> set[str] | None:
        """The LoRAs a user may use in Movies: every one for the admin (None); for a person, those the admin lets
        people use there and the LoRAs of the characters they may see."""
        if self._admin(user):
            return None
        out: set[str] = set()
        store = self.hub.extras.get("loras")
        if store is not None:
            out |= {x["id"] for x in store.list() if x.get("movies")}
        for c in self._all():
            if c.get("lora") and self.visible(c, user):
                out.add(c["lora"])
        return out

    def _all(self) -> list[dict]:
        out = []
        if self.root.is_dir():
            for d in self.root.iterdir():
                c = self.peek(d.name) if ID_RE.match(d.name) else None
                if c is not None:
                    out.append(c)
        return out

    # ------------------------------------------------------------ what a character is now
    @staticmethod
    def fresh(c: dict) -> dict[str, dict]:
        """The recipe's pictures made from the anchor as it is now (a new anchor makes the others "before a
        change")."""
        return {s: p for s, p in (c.get("pictures") or {}).items()
                if p.get("file") and p.get("anchor") == c.get("anchor_id") and s in WORDS}

    def kept(self, c: dict) -> list[str]:
        f = self.fresh(c)
        return [s for s in SLOTS if s in f and f[s].get("keep", True)]

    @staticmethod
    def sheet_of(c: dict) -> str:
        """The picture a series takes as the character's sheet: the recipe's front picture, kept and made from the
        anchor as it is now - else the anchor."""
        p = (c.get("pictures") or {}).get("front") or {}
        if p.get("file") and p.get("anchor") == c.get("anchor_id") and p.get("keep", True):
            return p["file"]
        return c.get("anchor") or ""

    def stage(self, c: dict) -> str:
        if not c.get("anchor"):
            return "casting"
        if c.get("lora"):
            return "ready"
        if c.get("training"):
            return "training"
        return "pictures"

    def _run(self, c: dict) -> dict | None:
        t = c.get("training") or {}
        tr = self.hub.extras.get("training")
        if not t.get("run") or tr is None:
            return None
        from ..training.runs import TrainingError
        try:
            return tr.detail(t["run"])
        except TrainingError:
            return None

    def training_view(self, c: dict) -> dict | None:
        t = c.get("training")
        if not t:
            return None
        d = self._run(c)
        samples: dict[int, list[str]] = {}
        for s in (d or {}).get("samples") or []:
            samples.setdefault(int(s["step"]), []).append(s["path"])
        return {"run": t.get("run") or "", "state": t.get("state") or "", "requested": t.get("requested"),
                "by_name": t.get("by_name") or "",
                "error": t.get("error") or (d or {}).get("error") or "", "note": t.get("note") or "",
                "base": t.get("base") or "", "base_label": (d or {}).get("base_label") or "",
                "steps": (d or {}).get("steps") or t.get("steps"), "pictures": t.get("pictures") or 0,
                "run_state": (d or {}).get("state") or ("gone" if t.get("run") else ""),
                "progress": (d or {}).get("progress"), "checkpoints": [cp["step"] for cp in (d or {}).get("checkpoints") or []],
                "samples": [{"step": k, "files": v} for k, v in sorted(samples.items())]}

    def summary(self, c: dict, user: dict | None) -> dict:
        t = c.get("training") or {}
        return {"id": c["id"], "name": c["name"], "owner_name": c.get("owner_name") or "",
                "mine": user is not None and c.get("owner") == user.get("id"), "shared": bool(c.get("shared")),
                "photo": bool(c.get("photo")), "stage": self.stage(c), "picture": self.sheet_of(c),
                "lora": c.get("lora") or "", "training": t.get("state") or "", "updated": c.get("updated") or 0,
                "working": self.working(c["id"])}

    def detail(self, cid: str, user: dict | None) -> dict:
        c = self.get(cid, user)
        fresh = self.fresh(c)
        recipe = []
        for slot, label, words in RECIPE:
            p = (c.get("pictures") or {}).get(slot) or {}
            made = bool(p.get("file"))
            recipe.append({"slot": slot, "label": label, "words": words,
                           "picture": {"file": p["file"], "seed": p.get("seed"), "made": p.get("made"),
                                       "check": p.get("check"), "keep": bool(p.get("keep", True))} if made else None,
                           "state": "none" if not made else "fresh" if slot in fresh else "stale",
                           **({"error": p["error"]} if p.get("error") else {})})
        store = self.hub.extras.get("loras")
        lora = store.get(c["lora"]) if store is not None and c.get("lora") else None
        out = {**self.summary(c, user), "look": c.get("look") or "", "model": c.get("model") or "",
               "anchor": c.get("anchor") or "", "candidates": c.get("candidates") or [], "recipe": recipe,
               # pictures of one's own (0.129.0): only for those who may change it - they may be photos of a person
               "own": (c.get("own") or []) if self.editable(c, user) else [], "own_max": OWN_MAX,
               "made": len(fresh), "kept": len(self.kept(c)), "min_keep": MIN_KEEP, "trigger": c.get("trigger") or "",
               "lora_name": (lora or {}).get("name") or "", "can_edit": self.editable(c, user),
               "training_view": self.training_view(c), **self.voice_view(c),
               "jobs": {key: {**self.live.get((cid, key), {}), "queued": list(self.queues.get((cid, key), []))}
                        for (x, key), task in self.tasks.items() if x == cid and not task.done()},
               "errors": {key: err for (x, key), err in self.errors.items() if x == cid}}
        return out

    @staticmethod
    def voice_view(c: dict) -> dict:
        """Its voice (0.127.0): the words, the clip - made from the words, or a real voice given as a clip."""
        return {"voice_words": c.get("voice_words") or "", "voice_clip": c.get("voice_clip") or "",
                "voice_clip_seconds": c.get("voice_clip_seconds") or 0, "voice_made": c.get("voice_made") or "",
                "voice_language": c.get("voice_language") or VOICE_LANGUAGE,
                "voice_made_in": c.get("voice_made_in") or (VOICE_LANGUAGE if c.get("voice_made") else "")}

    def list(self, user: dict | None) -> dict:
        mine, others, requests = [], [], []
        for c in sorted(self._all(), key=lambda x: -(x.get("updated") or 0)):
            if not self.visible(c, user):
                continue
            item = self.summary(c, user)
            (mine if item["mine"] else others).append(item)
            if self._admin(user) and (c.get("training") or {}).get("state") in ("requested", "tonight"):
                t = c["training"]
                requests.append({**item, "by_name": t.get("by_name") or "", "requested": t.get("requested"),
                                 "pictures": t.get("pictures") or 0, "state": t.get("state")})
        return {"mine": mine, "others": others, "requests": requests}

    def options(self, user: dict | None) -> dict:
        from ..images.pipeline import abilities, family
        pipe, tr = self.hub.extras.get("images"), self.hub.extras.get("training")
        models = [{"id": e["id"], "name": e["name"], "family": family(e)}
                  for e in (pipe.installed("edit") if pipe else []) if "generate" in abilities(e)]
        default = pipe.chosen(None) if pipe else ""
        entry = pipe.entry(default) if pipe else None
        bases = [b for b in (tr.bases() if tr else []) if b["id"] in BASE_OF.values()]
        voice = self._voice_model()
        return {"models": models, "default_model": {"id": default, "name": (entry or {}).get("name") or default},
                "voice_model": (voice or {}).get("name") or "",
                "voice_languages": [{"code": k, "name": LANGUAGE_NAMES.get(k, k)} for k in C.VOICE_SAMPLE],
                "bases": bases, "recipe": [{"slot": s, "label": label} for s, label, _ in RECIPE],
                "min_keep": MIN_KEEP, "night": f"{NIGHT[0]:02d}:00-{NIGHT[1]:02d}:00", "admin": self._admin(user),
                "can_check": self._seer() is not None, "training": tr is not None}

    # ------------------------------------------------------------ a character
    def create(self, user: dict, name: str, look: str = "") -> dict:
        name = _text(name, NAME_MAX)
        if not name:
            raise CharacterError("Give the character a name.")
        self.root.mkdir(parents=True, exist_ok=True)
        cid = secrets.token_hex(4)
        c = {"id": cid, "name": name, "look": _text(look, LOOK_MAX), "owner": user["id"],
             "owner_name": auth.display_name(user), "member": is_member(user), "shared": True, "photo": False,
             "model": "", "created": _now(), "updated": _now(), "candidates": [], "anchor": "", "anchor_id": "",
             "pictures": {}, "trigger": "", "training": None, "lora": "", "voice_words": "", "voice_clip": "",
             "voice_clip_seconds": 0, "voice_made": ""}
        self._save(c)
        return self.detail(cid, user)

    async def update(self, cid: str, user: dict, fields: dict) -> dict:
        self.get(cid, user, edit=True)
        async with self.edit(cid) as c:
            if fields.get("name") is not None:
                name = _text(fields["name"], NAME_MAX)
                if not name:
                    raise CharacterError("Give the character a name.")
                c["name"] = name
            if fields.get("look") is not None:
                c["look"] = _text(fields["look"], LOOK_MAX)
            if fields.get("shared") is not None:
                c["shared"] = bool(fields["shared"])
            if fields.get("voice_words") is not None:
                c["voice_words"] = _text(fields["voice_words"], C.VOICE_WORDS_MAX)
            if fields.get("voice_language") is not None:  # 0.127.1: what its voice is made in - its accent
                code = C.lang_code(str(fields["voice_language"]))
                if code not in C.VOICE_SAMPLE:
                    raise CharacterError(f"A voice can be made in {_and_or([LANGUAGE_NAMES[k] for k in C.VOICE_SAMPLE])}.")
                c["voice_language"] = code
            if fields.get("model") is not None:
                model = str(fields["model"] or "")
                pipe = self.hub.extras.get("images")
                if model and (pipe is None or pipe.entry(model) is None):
                    raise CharacterError(f"There is no picture model called {model}.")
                c["model"] = model
            if c.get("owner") == user["id"]:
                c["owner_name"] = auth.display_name(user)
        return self.detail(cid, user)

    async def delete(self, cid: str, user: dict) -> None:
        c = self.get(cid, user, edit=True)
        if self.working(cid):
            raise CharacterError("It is working - stop it first.", 409)
        run = self._run(c)
        from ..training.runs import ACTIVE
        if run and run.get("state") in ACTIVE:
            raise CharacterError("Its LoRA is being trained - stop the training first.", 409)
        movies = self.hub.extras.get("movies")
        if movies is not None:                  # the series that have it keep its LoRA, looks and sheet
            await movies.detach_character(cid, c)
        tr = self.hub.extras.get("training")
        if run and tr is not None:
            tr.delete(run["id"])
        shutil.rmtree(self._dir(cid), ignore_errors=True)
        for key in [k for k in self.errors if k[0] == cid]:
            self.errors.pop(key, None)

    # ------------------------------------------------------------ the voice (0.127.0)
    # Søren: "Definition af stemmen på en karakter skal ligge her. Man skal kunne uploade sin egen, som den så kan
    # gemme og bruge ... Mood og stemning osv skal stadig være i shot, men karakterens generelle stemme skal kunne
    # gemmes/genereres her." A character's voice is a clip kept with it - every speech model on the Hub speaks in the
    # voice of a clip - used in every series that has it (no series gives it another); the lines' moods stay in the
    # shots. It goes with the character when it is shared, a real voice too (his answer).
    def _voice_model(self) -> dict | None:
        """The speech model that makes a voice from words (VoxCPM2), if one is downloaded."""
        audio = self.hub.extras.get("audio")
        if audio is None:
            return None
        return next((e for e in audio.installed("speech") if e.get("designs")), None)

    def make_voice(self, cid: str, user: dict) -> None:
        c = self.get(cid, user, edit=True)
        if not (c.get("voice_words") or "").strip():
            raise CharacterError(f"Describe {c['name']}'s voice first: who speaks, in English.")
        model = self._voice_model()
        if model is None:
            raise CharacterError("A voice from words needs VoxCPM2 (Settings -> Models) - or give a real voice.")
        self._start(cid, "voice", self._make_voice(cid, model["id"]))

    async def _make_voice(self, cid: str, model: str) -> None:
        """About ten seconds of the voice saying the sample, kept as its clip: VoxCPM2 makes a new voice each time it
        reads a description, so it is made once and every line is then said in this one."""
        from ..audio.pipeline import AudioError
        key = (cid, "voice")
        c = self.load(cid)
        words = c.get("voice_words") or ""
        code = c.get("voice_language") or VOICE_LANGUAGE      # 0.127.1: its own; the lines are the series' language
        self.live[key] = {"what": "voice", "name": c["name"]}
        try:
            out = await self.hub.extras["audio"].speak(
                text=C.VOICE_SAMPLE.get(code, C.VOICE_SAMPLE["en"]), language=code, model=model, describe=words,
                fmt="wav", on_progress=self._progress(key))
        except AudioError as exc:
            raise CharacterError(f"The voice could not be made: {exc}") from exc
        async with self.edit(cid) as c2:
            c2.update(voice_clip=self._put(cid, f"voice/{secrets.token_hex(4)}.wav", out["data"]),
                      voice_clip_seconds=round(float(out["seconds"]), 1), voice_made=words, voice_made_in=code)

    async def set_voice_clip(self, cid: str, user: dict, data: bytes, filename: str = "") -> dict:
        """A real voice: the clip's first 30 s as the speech models take it (24 kHz mono WAV), converted by ffmpeg in
        the sandbox - the place for files from outside (audio/clips.py)."""
        from ..audio import clips
        self.get(cid, user, edit=True)
        if self.working(cid, "voice"):
            raise CharacterError("Its voice is being made - stop that first.", 409)
        try:
            out, seconds = await clips.convert(self.hub, data, filename)
        except clips.ClipError as exc:
            raise CharacterError(str(exc), exc.status) from exc
        async with self.edit(cid) as c:
            c.update(voice_clip=self._put(cid, f"voice/{secrets.token_hex(4)}.wav", out),
                     voice_clip_seconds=round(seconds, 1), voice_made="", voice_made_in="")
        return self.detail(cid, user)

    def voice_bytes(self, cid: str, rel: str) -> bytes:
        """A character's voice clip, for a series that speaks its lines (sound.py)."""
        return self.file(cid, rel).read_bytes()

    # ------------------------------------------------------------ 1. casting
    def cast(self, cid: str, user: dict) -> None:
        c = self.get(cid, user, edit=True)
        if not c.get("look") and not c.get("own"):
            raise CharacterError(f"Describe how {c['name']} looks first, or add pictures of your own.")
        self._pictures_ready()
        self._start(cid, "cast", self._cast(cid))

    @staticmethod
    def own_prompt(c: dict, n: int) -> str:
        """The change that makes the anchors from n pictures of one's own (0.129.0)."""
        look = (c.get("look") or "").strip().rstrip(".")
        who = f"{c['name']}: {look}" if look else c["name"]
        nums = [str(i + 1) for i in range(n)]
        shown = ("The picture shows" if n == 1 else
                 f"Pictures {', '.join(nums[:-1])} and {nums[-1]} show the same figure,")
        return " ".join(OWN_CASTING.format(shown=shown, who=who, pictures="picture" if n == 1 else "pictures").split())

    async def _cast(self, cid: str) -> None:
        from ..images.pipeline import ImageError
        key = (cid, "cast")
        c = self.load(cid)
        own = c.get("own") or []
        self.live[key] = {"what": "cast", "name": c["name"], "own": len(own)}
        pipe = self.hub.extras["images"]
        w, h = CAST_SIZE
        try:
            if own:                             # 0.129.0: from the pictures of one's own, all of them read
                refs = [self.file(cid, v["file"]).read_bytes() for v in own]
                prompt = self.own_prompt(c, len(refs))
                pictures = await pipeline_pictures(lambda: pipe.edit(
                    prompt, refs, model=c.get("model") or None, owner="movies", priority=PRIORITY,
                    on_progress=self._progress(key), count=CAST_COUNT, size=CAST_SIZE))
            else:
                prompt = " ".join(CASTING.format(name=c["name"], look=c["look"].rstrip(".")).split())
                pictures = await pipeline_pictures(lambda: pipe.generate(
                    prompt, w, h, count=CAST_COUNT, model=c.get("model") or None, owner="movies", priority=PRIORITY,
                    on_progress=self._progress(key)))
        except (ImageError, OSError) as exc:
            raise CharacterError(f"The pictures failed: {exc}") from exc
        # made from photos of a real person: still that person (the anchor chosen among them keeps it private)
        photo = any(v.get("photo") for v in own)
        async with self.edit(cid) as c:
            tok = secrets.token_hex(3)
            new = [{"file": self._put(cid, f"pics/cast-{tok}-{i + 1}.png", data), "seed": it.get("seed"),
                    "made": _now(), **({"from": "own"} if own else {}), **({"photo": True} if photo else {})}
                   for i, (it, data) in enumerate(pictures)]
            old = c.get("candidates") or []
            kept = (new + old)[:MAX_CANDIDATES]
            if c.get("anchor") and all(v["file"] != c["anchor"] for v in kept):
                kept += [v for v in old if v["file"] == c["anchor"]]
            c["candidates"] = kept

    async def pick_anchor(self, cid: str, user: dict, file: str) -> dict:
        """One of the pictures made to choose from - or one of one's own as it is (0.129.0) - as the anchor."""
        self.get(cid, user, edit=True)
        if self.working(cid, "pictures"):
            raise CharacterError("It is making pictures from the anchor - stop that first.", 409)
        async with self.edit(cid) as c:
            v = next((v for v in (c.get("candidates") or []) + (c.get("own") or []) if v["file"] == file), None)
            if v is None:
                raise CharacterError("No such picture.", 404)
            if c.get("anchor") != file:
                c["anchor"], c["anchor_id"], c["photo"] = file, secrets.token_hex(4), bool(v.get("photo"))
        return self.detail(cid, user)

    async def use_picture(self, cid: str, user: dict, data: bytes, photo: bool = False) -> dict:
        """A picture of one's own as the anchor - a drawing, a picture made in a chat, a photo. A photo of a real
        person makes the character private (it can be shared again, by its owner). The page adds pictures of one's
        own instead (add_own, 0.129.0); this stays for the API."""
        self.get(cid, user, edit=True)
        if self.working(cid, "pictures"):
            raise CharacterError("It is making pictures from the anchor - stop that first.", 409)
        png = own_picture(data)
        async with self.edit(cid) as c:
            c["anchor"] = self._put(cid, f"pics/anchor-{secrets.token_hex(3)}.png", png)
            c["anchor_id"], c["photo"] = secrets.token_hex(4), bool(photo)
            if photo:
                c["shared"] = False
        return self.detail(cid, user)

    async def add_own(self, cid: str, user: dict, pictures: list[bytes], photo: bool = False) -> dict:
        """Pictures of one's own (0.129.0) - up to OWN_MAX, half good ones too: one is used as it is (pick_anchor), or
        the four to choose from are made from them all (cast). Photos of a real person make the character private,
        and so is an anchor made from them."""
        c = self.get(cid, user, edit=True)
        if not pictures:
            raise CharacterError("No picture was given.")
        have = len(c.get("own") or [])
        if have + len(pictures) > OWN_MAX:
            raise CharacterError(f"{OWN_MAX} pictures of your own at most - {c['name']} has {have}"
                                 + (": remove one first." if have >= OWN_MAX else f", so {OWN_MAX - have} more."))
        pngs = [own_picture(d, n + 1 if len(pictures) > 1 else None) for n, d in enumerate(pictures)]
        async with self.edit(cid) as c:
            if len(c.get("own") or []) + len(pngs) > OWN_MAX:
                raise CharacterError(f"{OWN_MAX} pictures of your own at most.")
            for png in pngs:
                c.setdefault("own", []).append({"file": self._put(cid, f"pics/own-{secrets.token_hex(3)}.png", png),
                                                "photo": bool(photo), "made": _now()})
            if photo:
                c["shared"] = False
        return self.detail(cid, user)

    async def remove_own(self, cid: str, user: dict, file: str) -> dict:
        """A picture of one's own out of the list (and its file, unless it is the anchor)."""
        self.get(cid, user, edit=True)
        async with self.edit(cid) as c:
            own = c.get("own") or []
            if not any(v["file"] == file for v in own):
                raise CharacterError("No such picture.", 404)
            c["own"] = [v for v in own if v["file"] != file]
        return self.detail(cid, user)

    # ------------------------------------------------------------ 2. the pictures
    def recipe_prompt(self, c: dict, slot: str) -> str:
        look = (c.get("look") or "").strip().rstrip(".")
        who = f": {c['name']}, {look}" if look else f": {c['name']}"
        return " ".join(f"{SAME.format(who=who)} {WORDS[slot]}".split())

    def make_pictures(self, cid: str, user: dict, slots: list[str] | None = None) -> None:
        """The recipe's pictures - the given ones again, or each not made from the anchor as it is now. Asked for
        while it works, they join its queue."""
        c = self.get(cid, user, edit=True)
        if not c.get("anchor"):
            raise CharacterError("Choose the anchor first.")
        if slots:
            bad = [s for s in slots if s not in WORDS]
            if bad:
                raise CharacterError(f"No such picture in the recipe: {', '.join(bad)}.")
            todo = [s for s in SLOTS if s in slots]
        else:
            fresh = self.fresh(c)
            todo = [s for s in SLOTS if s not in fresh]
        if not todo:
            raise CharacterError("Every picture is made from the anchor as it is now.")
        self._pictures_ready()
        q = self.queues.setdefault((cid, "pictures"), [])
        for s in todo:
            if s not in q:
                q.append(s)
        if not self.working(cid, "pictures"):
            self._start(cid, "pictures", self._make(cid))

    async def _make(self, cid: str) -> None:
        from ..images.pipeline import ImageError
        key = (cid, "pictures")
        queue = self.queues.setdefault(key, [])
        done = 0
        while queue:
            slot = queue.pop(0)
            c = self.load(cid)
            if not c.get("anchor"):
                break
            anchor_id = c["anchor_id"]
            done += 1
            self.live[key] = {"what": "pictures", "slot": slot, "label": LABELS[slot], "done": done - 1,
                              "total": done + len(queue)}
            pipe = self.hub.extras["images"]
            try:
                anchor = self.file(cid, c["anchor"]).read_bytes()
                prompt = self.recipe_prompt(c, slot)
                pictures = await pipeline_pictures(lambda: pipe.edit(
                    prompt, [anchor], model=c.get("model") or None, owner="movies", priority=PRIORITY,
                    on_progress=self._progress(key), count=1))
            except (ImageError, MovieError, OSError) as exc:
                log.warning("character %s, picture %s: %s", cid, slot, exc)
                async with self.edit(cid) as c2:
                    c2.setdefault("pictures", {}).setdefault(slot, {})["error"] = f"It failed: {exc}"
                continue
            async with self.edit(cid) as c2:
                if c2.get("anchor_id") != anchor_id:
                    continue                                  # a new anchor meanwhile: this one is not of it
                it, data = pictures[0]
                c2.setdefault("pictures", {})[slot] = {
                    "file": self._put(cid, f"pics/{slot}-{secrets.token_hex(3)}.png", data), "seed": it.get("seed"),
                    "made": _now(), "anchor": anchor_id, "keep": True, "keep_set": False, "check": None}

    async def keep(self, cid: str, user: dict, slot: str, keep: bool) -> dict:
        self.get(cid, user, edit=True)
        async with self.edit(cid) as c:
            p = (c.get("pictures") or {}).get(slot)
            if not p or not p.get("file"):
                raise CharacterError("No such picture.", 404)
            p["keep"], p["keep_set"] = bool(keep), True
        return self.detail(cid, user)

    def _seer(self) -> dict | None:
        """The chat model when it is downloaded and can see pictures - it compares them with the anchor."""
        from ..agent.loop import vision
        entry = self.hub.catalog.get_llm(self.hub.settings.get("models", "default") or "")
        return entry if entry and vision(entry) and self.hub.catalog.installed(entry) else None

    def check(self, cid: str, user: dict) -> None:
        c = self.get(cid, user, edit=True)
        if not self.fresh(c):
            raise CharacterError("Make the pictures first.")
        if self._seer() is None:
            raise CharacterError("The chat model cannot see pictures (Settings -> Models) - look at them yourself.")
        self._start(cid, "check", self._check(cid))

    async def _check(self, cid: str) -> None:
        """Each picture made from the anchor (not checked yet) beside the anchor: the vision model says whether it is
        the same character, and one that is not is dropped - unless its owner kept or dropped it already."""
        from ..gpu.scheduler import SchedulerError
        from ..llm import payload as P
        from ..llm.client import LlmError
        from ..llm.messages import image_part
        from ..llm.stream import Accumulator
        key = (cid, "check")
        entry = self._seer()
        if entry is None:
            raise CharacterError("The chat model cannot see pictures (Settings -> Models).")
        c = self.load(cid)
        todo = [s for s in SLOTS if s in self.fresh(c) and not (c["pictures"][s].get("check") or {}).get("model")]
        if not todo:
            raise CharacterError("Every picture is checked.")
        anchor = self.file(cid, c["anchor"]).read_bytes()
        look = (c.get("look") or "").strip().rstrip(".")
        who = f" ({c['name']}{': ' + look if look else ''})"
        self.live[key] = {"what": "check", "done": 0, "total": len(todo), "model": entry.get("name") or entry["id"]}
        try:
            ticket = await self.hub.scheduler.acquire("movies", "check", self.hub.model_need(entry["id"]), PRIORITY,
                                                      label=f"Checking {c['name']}'s pictures"[:80])
        except SchedulerError as exc:
            raise CharacterError(f"The chat model could not check them: {exc}") from exc
        try:
            for i, slot in enumerate(todo):
                self.live[key].update(done=i, slot=slot, label=LABELS[slot])
                p = c["pictures"][slot]
                try:
                    pic = self.file(cid, p["file"]).read_bytes()
                except MovieError:
                    continue
                msg = [{"role": "user", "content": [{"type": "text", "text": CHECK.format(who=who)},
                                                    image_part(anchor), image_part(pic)]}]
                pl = P.build(entry, msg, thinking=False, sampling={"max_tokens": 200, "temperature": 0.1},
                             response_format={"type": "json_schema",
                                              "json_schema": {"name": "same", "schema": CHECK_SCHEMA}})
                acc = Accumulator()
                try:
                    async for chunk in self.hub.llm.stream_chat(self.hub.main_url, pl):
                        acc.feed(chunk)
                except LlmError as exc:
                    raise CharacterError(f"The chat model could not check them: {exc}") from exc
                same, why = parse_check(acc.result().get("content") or "")
                async with self.edit(cid) as c2:
                    q = (c2.get("pictures") or {}).get(slot)
                    if not q or q.get("file") != p["file"]:
                        continue                              # made again meanwhile
                    q["check"] = {"same": same, "why": why, "model": entry.get("name") or entry["id"]}
                    if same is not None and not q.get("keep_set"):
                        q["keep"] = same
        finally:
            await ticket.release()

    # ------------------------------------------------------------ 3. training
    def default_base(self, c: dict) -> str:
        pipe, tr = self.hub.extras.get("images"), self.hub.extras.get("training")
        model = c.get("model") or (pipe.chosen(None) if pipe else "")
        if model in BASE_OF:
            return BASE_OF[model]
        ready = [b["id"] for b in (tr.bases() if tr else []) if b.get("ready") and b["id"] in BASE_OF.values()]
        return next((b for b in ("flux2-klein-9b", "flux2-klein-4b") if b in ready), "flux2-klein-4b")

    async def train(self, cid: str, user: dict, base: str | None = None, steps: int | None = None) -> dict:
        """The kept pictures into a training of kind "character", captioned with the recipe's words. The admin's
        starts now (through the queue); a person's waits for the admin."""
        from ..training.runs import ACTIVE, KLEIN, TrainingError
        c = self.get(cid, user, edit=True)
        tr = self.hub.extras.get("training")
        if tr is None:
            raise CharacterError("This Hub has no LoRA training.")
        if self.working(cid, "pictures") or self.working(cid, "check"):
            raise CharacterError("It is still making or checking pictures - wait for it.", 409)
        run = self._run(c)
        if run and run.get("state") in ACTIVE:
            raise CharacterError("Its LoRA is being trained already.", 409)
        kept = self.kept(c)
        if len(kept) < MIN_KEEP:
            raise CharacterError(f"At least {MIN_KEEP} kept pictures made from the anchor - {len(kept)} now (20 or "
                                 "more is better).")
        base = base or self.default_base(c)
        if base not in BASE_OF.values() or base not in KLEIN:
            raise CharacterError("Train on FLUX.2 klein 4B, 9B or 9B uncensored.")
        trigger = c.get("trigger") or make_trigger(c["name"])
        try:
            new = tr.create(f"{c['name']} (character)", trigger, "character", steps or STEPS, 16, base=base,
                            category="Characters")
            tr.add_images(new["id"], [(f"{s}.png", self.file(cid, c["pictures"][s]["file"]).read_bytes())
                                      for s in kept])
            tr.set_captions(new["id"], {f"{s}.jpg": caption(trigger, s) for s in kept})
        except TrainingError as exc:
            raise CharacterError(str(exc), exc.status) from exc
        if run:                                        # the training before (its LoRAs stay in the list)
            try:
                tr.delete(run["id"])
            except TrainingError:
                pass
        admin = self._admin(user)
        async with self.edit(cid) as c2:
            c2["trigger"] = trigger
            c2["training"] = {"run": new["id"], "state": "requested", "base": base, "steps": new["steps"],
                              "pictures": len(kept), "requested": _now(), "by": user["id"],
                              "by_name": auth.display_name(user), "error": "", "note": ""}
        if admin:
            await self._start_training(cid)
        return self.detail(cid, user)

    async def _start_training(self, cid: str) -> None:
        """A requested training into the trainer's queue - for a person's character, their time on the card."""
        from ..training.runs import TrainingError
        c = self.load(cid)
        t = c.get("training") or {}
        tr = self.hub.extras.get("training")
        if not t.get("run") or tr is None:
            raise CharacterError("There is no training to start.")
        meta = {"user_id": c["owner"]} if c.get("member") else None
        try:
            await tr.start(t["run"], meta=meta)
            state, error = "started", ""
        except TrainingError as exc:
            state, error = "requested", str(exc)
        async with self.edit(cid) as c2:
            if (c2.get("training") or {}).get("run") == t["run"]:
                c2["training"].update(state=state, error=error)
        if error:
            raise CharacterError(f"The training did not start: {error}", 409)

    async def decide(self, cid: str, user: dict, when: str, note: str = "") -> dict:
        """The admin's answer to a person's training: now, tonight (between 01:00 and 06:00) or no."""
        if not self._admin(user):
            raise CharacterError("Only the Hub's admin decides when a person's training runs.", 403)
        c = self.get(cid, user)
        t = c.get("training") or {}
        if t.get("state") not in ("requested", "tonight", "declined"):
            raise CharacterError("It is not waiting for you.")
        if when == "now":
            await self._start_training(cid)
        elif when in ("tonight", "decline"):
            async with self.edit(cid) as c2:
                c2["training"].update(state="tonight" if when == "tonight" else "declined", error="",
                                      note=_text(note, 300) if when == "decline" else "")
        else:
            raise CharacterError("Now, tonight or decline.")
        return self.detail(cid, user)

    async def stop_training(self, cid: str, user: dict) -> dict:
        """Stop the training while it works (the checkpoints made so far stay, to choose from) - or take back one
        that has not started: it goes, with its pictures' copies."""
        from ..training.runs import ACTIVE, TrainingError
        c = self.get(cid, user, edit=True)
        run = self._run(c)
        tr = self.hub.extras.get("training")
        if run and tr is not None and run.get("state") in ACTIVE:
            await tr.cancel(run["id"])
        elif (c.get("training") or {}).get("state") in ("requested", "tonight", "declined"):
            if run and tr is not None:
                try:
                    tr.delete(run["id"])
                except TrainingError:
                    pass
            async with self.edit(cid) as c2:
                c2["training"] = None
        else:
            raise CharacterError("No training is working or waiting.")
        return self.detail(cid, user)

    async def use(self, cid: str, user: dict, step: int | None) -> dict:
        """A checkpoint, chosen by its samples, becomes the character's LoRA."""
        from ..training.runs import TrainingError
        c = self.get(cid, user, edit=True)
        run = self._run(c)
        tr = self.hub.extras.get("training")
        if not run or tr is None:
            raise CharacterError("There is no training with checkpoints.", 409)
        try:
            entry = tr.use(run["id"], step)
        except TrainingError as exc:
            raise CharacterError(str(exc), exc.status) from exc
        async with self.edit(cid) as c2:
            c2["lora"] = entry["id"]
        return self.detail(cid, user)

    def sample(self, cid: str, user: dict, rel: str) -> Path:
        from ..training.runs import TrainingError
        c = self.get(cid, user)
        t = c.get("training") or {}
        tr = self.hub.extras.get("training")
        if not t.get("run") or tr is None or not str(rel).startswith(f"output/{t['run']}/samples/"):
            raise CharacterError("No such file.", 404)
        try:
            return tr.file(t["run"], rel)
        except TrainingError as exc:
            raise CharacterError(str(exc), exc.status) from exc

    # ------------------------------------------------------------ tonight's trainings
    async def tick(self, now: float | None = None) -> list[str]:
        """Between 01:00 and 06:00: each training the admin said yes to for tonight starts (they queue for the
        card, one after the other) -> the characters whose training started."""
        if not night_now(now):
            return []
        started = []
        for c in self._all():
            if (c.get("training") or {}).get("state") == "tonight":
                try:
                    await self._start_training(c["id"])
                    started.append(c["id"])
                except MovieError as exc:
                    log.info("tonight's training of %s did not start: %s", c["id"], exc)
        return started

    async def start_schedule(self) -> None:
        self.schedule_job = asyncio.get_running_loop().create_task(self._schedule(), name="character-trainings")

    async def _schedule(self) -> None:
        while True:
            await asyncio.sleep(TICK)
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - the next look comes all the same
                log.exception("tonight's trainings")

    # ------------------------------------------------------------ jobs
    def _pictures_ready(self) -> None:
        pipe = self.hub.extras.get("images")
        if pipe is None or not pipe.available():
            raise CharacterError("No picture model is downloaded (Settings -> Models).")

    def working(self, cid: str, key: str | None = None) -> bool:
        return any(not t.done() for (x, k), t in self.tasks.items() if x == cid and (key is None or k == key))

    def _progress(self, key: tuple[str, str]):
        async def cb(value: int, maximum: int, node=None):
            live = self.live.get(key)
            if live is not None:
                live.update(value=value, max=maximum)
        return cb

    def _start(self, cid: str, key: str, coro) -> None:
        if self.working(cid, key):
            coro.close()
            raise CharacterError("It is already working on that.", 409)
        self.errors.pop((cid, key), None)
        self.tasks[(cid, key)] = asyncio.get_running_loop().create_task(self._job(cid, key, coro))

    async def _job(self, cid: str, key: str, coro) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            self.errors[(cid, key)] = "Stopped."
        except MovieError as exc:
            self.errors[(cid, key)] = str(exc)
        except Exception as exc:  # noqa: BLE001 - the page says what stopped it
            log.exception("character job %s %s failed", cid, key)
            self.errors[(cid, key)] = f"It stopped: {exc}"
        finally:
            self.live.pop((cid, key), None)
            left = self.queues.get((cid, key))
            if left and key == "pictures":            # asked for while it stopped: a new job, once this one ended
                asyncio.get_running_loop().call_soon(self._again, cid)
            else:
                self.queues.pop((cid, key), None)

    def _again(self, cid: str) -> None:
        if self.queues.get((cid, "pictures")) and not self.working(cid, "pictures"):
            self._start(cid, "pictures", self._make(cid))

    async def cancel(self, cid: str, user: dict, key: str) -> dict:
        self.get(cid, user, edit=True)
        task = self.tasks.get((cid, key))
        if task is not None and not task.done():
            q = self.queues.get((cid, key))
            if q is not None:
                q.clear()
            task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(task), 10)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):  # noqa: BLE001
                pass
        return self.detail(cid, user)


def parse_check(text: str) -> tuple[bool | None, str]:
    """The vision model's answer: (same or not - None when it gave none, why)."""
    raw = text or ""
    start, end = raw.find("{"), raw.rfind("}")
    try:
        data = json.loads(raw[start:end + 1]) if 0 <= start < end else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("same"), bool):
        return None, "no answer"
    return data["same"], _text(data.get("why"), 200)
