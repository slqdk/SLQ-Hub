"""Training LoRAs on the card (0.50.0) - the admin's alone, like the LoRAs themselves.

A run is a folder, data/training/<id>/: run.json (name, trigger word, kind, steps, state), images/ (the pictures,
each with its caption as a .txt beside it - ai-toolkit's layout) and output/ (what ai-toolkit writes: a checkpoint
every SAVE_EVERY steps and sample pictures). The trainer (services/trainer, compose profile "training") sees the
same folder as /training/<id>.

The steps, each started by the admin:
1. pictures in (turned upright, at most 2048 px, as JPEG);
2. captions - written by the chat model when it can see (through the GPU queue, as a chat would), or typed;
3. training: the base model's files are fetched first, by the Hub (the trainer, like the other model containers,
   cannot reach the internet), into Hugging Face's cache layout in models/hf, which the trainer reads offline; then
   the run takes the whole card through the GPU queue ("train") and holds it until ai-toolkit is done, cancelled
   or failed;
4. a checkpoint - chosen by its sample pictures - becomes a LoRA (app/images/loras.py, source "trained").

The bases are FLUX.2 klein 4B, 9B and 9B uncensored (KLEIN), or one of the Hub's SDXL checkpoints. A klein LoRA is
trained on the undistilled base (black-forest-labs/FLUX.2-klein-base-4B or -9B) and used on the 4-step model in ComfyUI
(BFL's and Hugging Face's guides). What ai-toolkit reads for it (checked in its source at the commit the trainer image
pins, AI_TOOLKIT_REF - flux2_klein_model.py): the base's single file (not its diffusers folders), the VAE from
ai-toolkit/flux2_vae (ae.safetensors) and the text encoder from the Qwen3 repository the model class names (a class
attribute, not a config key - unless the trainer's patch lets te_name_or_path name another, 0.63.0). 4B in bf16 fits
in 24 GB when the captions' text embeddings are cached and the text
encoder leaves the card (cache_text_embeddings), so its config needs no quantisation - the least sure part on AMD.
9B (0.61.0) cannot: its transformer alone is 18 GB in bf16, see KLEIN.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import secrets
import shutil
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from .. import tokens
from ..images.loras import has_word

log = logging.getLogger("hub.training")

# The FLUX.2 klein bases. A LoRA fits only the size it was trained on, so each size is a picture-model family of its
# own (app/images/loras.py). `file` is the single file ai-toolkit loads from `repo`, `te_repo` its text encoder (both
# fetched by the Hub), `lora_for` the catalog's picture model that uses the LoRA, `download_gb` what a first start
# fetches (the VAE is shared).
# 9B (0.61.0, Søren): FLUX Non-Commercial licence, gated on Hugging Face (a token). Its transformer is 18.2 GB in
# bf16 and Qwen3-8B 16.4 GB, so in bf16 it does not fit in 24 GB even with the text encoder gone after caching. Both
# are quantised to 8 bit on load with quanto's qfloat8 - ai-toolkit's own default for this model (its ui.tsx): fp8
# weights, multiplied in bf16 (optimum-quanto 0.2.4's qbytes_mm dequantises; no fp8 maths, which RDNA3 lacks) - about
# 9 + 8 GB once both are loaded (ai-toolkit then parks the transformer in RAM while it encodes the captions), then
# about 9 GB plus the training. Estimates; fp8 storage has NOT run on this card before (docs/HISTORY.md says what to watch).
# 9B uncensored (0.63.0, Søren - ponpoke/flux2-klein-9b-uncensored-text-encoder): the same base with ponpoke's
# abliterated Qwen3-8B as the text encoder, as FLUX.2 [klein] 9B uncensored's pictures have it - the captions are encoded
# as its prompts are. ai-toolkit takes klein's text encoder from the class attribute; the trainer image patches it to
# take the config's te_name_or_path first (services/trainer/patch_aitk.py, "klein_te" in its /health). The repository
# is a whole Hugging Face model (config.json, model.safetensors in F16, tokenizer.json saved by transformers 5), which
# from_pretrained reads as it reads Qwen/Qwen3-8B; its GGUF files are not fetched. Its one 16.4 GB file is the picture
# model's text encoder too: linked, not fetched twice (Training.fetch, app/downloads.py). `gated`: the repositories a
# training needs an accepted licence (and a token, app/tokens.py) for.
KLEIN = {
    "flux2-klein-4b": {"model": "flux2-klein-4b", "family": "flux2-klein", "label": "FLUX.2 klein 4B",
                       "repo": "black-forest-labs/FLUX.2-klein-base-4B", "file": "flux-2-klein-base-4b.safetensors",
                       "arch": "flux2_klein_4b", "te_repo": "Qwen/Qwen3-4B", "qtype": None,
                       "lora_for": "FLUX.2 [klein] 4B", "download_gb": 16, "licence": "Apache 2.0", "gated": ()},
    "flux2-klein-9b": {"model": "flux2-klein-9b", "family": "flux2-klein-9b", "label": "FLUX.2 klein 9B",
                       "repo": "black-forest-labs/FLUX.2-klein-base-9B", "file": "flux-2-klein-base-9b.safetensors",
                       "arch": "flux2_klein_9b", "te_repo": "Qwen/Qwen3-8B", "qtype": "qfloat8",
                       "lora_for": "FLUX.2 [klein] 9B", "download_gb": 35, "licence": "FLUX Non-Commercial",
                       "gated": ("black-forest-labs/FLUX.2-klein-base-9B",)},
    "flux2-klein-9b-uncensored": {
        "model": "flux2-klein-9b-uncensored", "family": "flux2-klein-9b", "label": "FLUX.2 klein 9B uncensored",
        "repo": "black-forest-labs/FLUX.2-klein-base-9B", "file": "flux-2-klein-base-9b.safetensors",
        "arch": "flux2_klein_9b", "te_repo": "ponpoke/flux2-klein-9b-uncensored-text-encoder", "te_config": True,
        # what from_pretrained reads of it: the weights (one file or shards), the JSON files, the chat template - not
        # a file added to the repository later (another precision would be 16 GB more for every training)
        "te_files": re.compile(r"^(model(-\d+-of-\d+)?\.safetensors|[^/]+\.json|[^/]+\.txt|chat_template\.jinja)$"),
        "qtype": "qfloat8", "lora_for": "FLUX.2 [klein] 9B uncensored", "download_gb": 35,
        "licence": "FLUX Non-Commercial",
        "gated": ("black-forest-labs/FLUX.2-klein-base-9B", "ponpoke/flux2-klein-9b-uncensored-text-encoder"),
        "note": "Its captions are read by ponpoke's uncensored text encoder, as FLUX.2 [klein] 9B uncensored reads "
                "prompts. Teach it what klein never learned - the encoder alone only lets the prompt through."},
}
BASE = KLEIN["flux2-klein-4b"]          # the default base
VAE_REPO, VAE_FILE = "ai-toolkit/flux2_vae", "ae.safetensors"


def gated_help(repo: str, token: bool, status: int | None = None) -> str:
    """What to do about a gated Hugging Face repository (FLUX.2 klein 9B's): no token; a token Hugging Face does not
    take (401 - wrong or expired); or one whose account has not accepted the licence (403). The token: Settings ->
    Models -> Sign-ins for downloads (0.64.0), or HF_TOKEN in .env."""
    page = f"https://huggingface.co/{repo}"
    if not token:
        return (f"{repo} is gated on Hugging Face: sign in there, accept its licence on {page}, create a read token "
                "(Settings -> Access Tokens there) and add it here under Settings -> Models -> Sign-ins for "
                "downloads. Or upload its files from your computer: Base model files, on the training's page.")
    if status == 401:
        return (f"Hugging Face did not take the token for {repo} - is it a valid read token (Settings -> Models -> "
                f"Sign-ins for downloads), and has its account accepted the licence on {page}?")
    return (f"Hugging Face refused {repo} for this token: accept its licence on {page} with the account the token "
            "belongs to (it is granted at once), then start again.")
# SDXL (0.56.0): a LoRA trained on one of the Hub's SDXL checkpoints (RealVisXL 5.0 ...), used with any SDXL model.
# ai-toolkit loads the checkpoint as one file (arch "sdxl": StableDiffusionXLPipeline.from_single_file, read in its
# stable_diffusion_model.py); diffusers takes the layout from SDXL base's config files - small, fetched by the Hub
# like the base models (weights none). The trainer sees the checkpoints read-only.
SDXL_CONFIG_REPO = "stabilityai/stable-diffusion-xl-base-1.0"
SDXL_CONFIG_FILES = re.compile(r"\.(json|txt|model)$", re.I)
CHECKPOINTS = "/models/comfy/checkpoints"
SDXL_NEGATIVE = "bad hands, bad anatomy, ugly, deformed"          # RealVisXL's card, shortened
KINDS = ("person", "thing", "style", "character")
# 0.70.0: the category a training's LoRAs are listed under in a chat's picture menu - its own, or by what it learns.
# "character" (0.111.0): a figure from Movies -> Characters, its pictures made from one anchor picture.
KIND_CATEGORY = {"person": "People", "thing": "Things", "style": "Styles", "character": "Characters"}
CATEGORY_MAX = 40
SAVE_EVERY = 250
MIN_IMAGES, MAX_IMAGES = 5, 80
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
MAX_SIDE = 2048
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}\.(jpg|txt)$")
ACTIVE = ("captioning", "queued", "preparing", "training")
POLL_S = 5.0
STOP_POLL_S = 2.0
MAX_MISSES = 12                  # polls without an answer before a training counts as lost (a minute)

CAPTION_PROMPTS = {
    "person": "Describe this photo in one or two plain English sentences for training a picture model: what the "
              "person is doing, their clothes, the setting, the light and how the photo is framed. Do not describe "
              "the face, age or who it is. Call them \"the person\".",
    "thing": "Describe this photo in one or two plain English sentences for training a picture model: where the "
             "object is and how it is placed, what is around it, the light and the camera angle. Call it \"the "
             "object\" and do not name its brand or model.",
    "style": "Describe only what this picture shows, in one or two plain English sentences for training a picture "
             "model: the subject, the scene and the composition. Do not describe the style, the colours or the "
             "technique.",
    # 0.111.0: Movies' characters come with their captions (the recipe's words, app/movies/characters.py); this one
    # is for pictures added to such a training by hand
    "character": "Describe this picture in one or two plain English sentences for training a picture model: the "
                 "pose, the expression, how it is framed (close-up, half body, full body), the angle, the place and "
                 "the light. Do not describe the character's face, hair, body or clothes. Call it \"the character\".",
}
SAMPLES = {
    "person": ["{t}, smiling, a portrait photo outdoors in soft light", "{t} sitting in a café, reading a book",
               "{t} as a watercolour painting"],
    "thing": ["{t} on a wooden workbench, product photo", "{t} in a control cabinet, close-up",
              "{t} on a plain white background"],
    "style": ["{t}, a fox in a forest", "{t}, a city street at night", "{t}, a bowl of fruit on a table"],
    # what a film needs of a character: the sheet (whole, front on), talking up close, a new place from the side
    "character": ["{t}, the whole figure from head to feet, standing and facing the viewer, on a plain light grey "
                  "background", "{t}, close-up of the face, talking, in a kitchen",
                  "{t} walking through a park, seen from the side"],
}


class TrainingError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _slug(text: str, n: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:n] or "lora"


def _drop_caches(folder: Path, stem: str) -> None:
    """ai-toolkit's caches of one picture (images/_latent_cache, images/_t_e_cache: <stem>_<22-character hash>
    .safetensors). The latents are keyed by the file's name and crop, not its content."""
    pattern = re.compile(rf"^{re.escape(stem)}_[A-Za-z0-9_-]{{22}}\.safetensors$")
    for cache in folder.glob("_*"):
        if cache.is_dir():
            for f in cache.iterdir():
                if pattern.match(f.name):
                    f.unlink(missing_ok=True)


def _size(path: Path) -> int:
    total = 0
    for p in path.rglob("*") if path.is_dir() else []:
        try:
            total += p.stat().st_size if p.is_file() else 0
        except OSError:
            pass
    return total


def _category(text) -> str:
    return " ".join(str(text or "").split())[:CATEGORY_MAX]


def _next_name(name: str) -> str:
    """"Rikke" -> "Rikke v2", "Rikke v2" -> "Rikke v3"."""
    m = re.fullmatch(r"(.*?)\s+v(\d+)", name.strip())
    return f"{m.group(1)} v{int(m.group(2)) + 1}" if m else f"{name.strip()[:76]} v2"


class Training:
    def __init__(self, hub):
        self.hub = hub
        self.root = Path(hub.env.data_dir) / "training"
        self.tasks: dict[str, asyncio.Task] = {}
        self.live: dict[str, dict] = {}                  # progress from the trainer, per run
        self.stop: dict[str, asyncio.Event] = {}

    # ------------------------------------------------------------ the trainer service
    def _client(self, timeout: float = 15) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.hub.env.trainer_url, transport=self.hub.transports.trainer,
                                 timeout=timeout)

    async def service(self) -> dict | None:
        """The trainer's /health, or None when it is not there (the compose profile is off)."""
        try:
            async with self._client(5) as c:
                r = await c.get("/health")
                r.raise_for_status()
                return r.json()
        except (httpx.HTTPError, ValueError):
            return None

    def _remote(self, rid: str) -> str:
        return f"{self.hub.env.trainer_root}/{rid}"

    # ------------------------------------------------------------ the runs
    def _dir(self, rid: str) -> Path:
        if not ID_RE.match(rid or ""):
            raise TrainingError("No such training.", 404)
        d = self.root / rid
        if not (d / "run.json").is_file():
            raise TrainingError("No such training.", 404)
        return d

    def _load(self, rid: str) -> dict:
        return json.loads((self._dir(rid) / "run.json").read_text())

    def _save(self, run: dict) -> None:
        d = self.root / run["id"]
        tmp = d / f".run.{secrets.token_hex(4)}.tmp"
        tmp.write_text(json.dumps(run, ensure_ascii=False, indent=1))
        tmp.replace(d / "run.json")

    def _set(self, rid: str, **fields) -> dict:
        run = self._load(rid)
        run.update(fields)
        self._save(run)
        return run

    def list(self) -> list[dict]:
        if not self.root.is_dir():
            return []
        out = []
        for d in sorted(self.root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if (d / "run.json").is_file():
                run = json.loads((d / "run.json").read_text())
                out.append({**run, "images": len(list((d / "images").glob("*.jpg"))), "progress": self.live.get(d.name),
                            "size": _size(d), "base_label": self.base_label(run)})
        return out

    # ------------------------------------------------------------ the base a run trains on
    def sdxl_checkpoints(self) -> list[dict]:
        """The SDXL checkpoints the Hub has downloaded (Settings -> Models -> Add image model): id, name, the file
        under models/comfy/checkpoints, and the quality tags and negative prompt the Hub makes its pictures with
        (its settings: Pony's score tags, Illustrious' quality tags)."""
        out = []
        for e in self.hub.catalog.entries("comfy"):
            if e.get("family") != "sdxl" or not self.hub.catalog.installed(e):
                continue
            dest = next((str(f.get("dest")) for f in e.get("files") or []
                         if str(f.get("dest") or "").startswith("comfy/checkpoints/")), "")
            rel = dest[len("comfy/checkpoints/"):]
            if rel.endswith(".safetensors") and ".." not in Path(rel).parts:
                own = e.get("sdxl") or {}
                out.append({"id": e["id"], "name": e.get("name") or e["id"], "path": rel,
                            "prefix": str(own.get("prefix") or "").strip(),
                            "negative": str(own.get("negative") or "").strip() if "negative" in own else None})
        return out

    def bases(self) -> list[dict]:
        """What a new training can be based on: the klein sizes (gated: the page to accept the licence on), then
        the SDXL checkpoints the Hub has."""
        cat = self.hub.catalog
        klein = [{"id": k["model"], "label": k["label"], "family": k["family"], "lora_for": k["lora_for"],
                  # its picture model is downloaded (the catalog entry has the base's id), so the LoRA can be used
                  "ready": bool((e := cat.get("comfy", k["model"])) and cat.installed(e)),
                  "download_gb": k["download_gb"], "licence": k["licence"],
                  **({"note": k["note"]} if k.get("note") else {}),
                  # the pages to accept the licences on (0.63.0: a list - 9B uncensored has two)
                  **({"gated": [f"https://huggingface.co/{r}" for r in k["gated"]]} if k["gated"] else {})}
                 for k in KLEIN.values()]
        return klein + [{"id": f"sdxl:{c['id']}", "label": f"{c['name']} (SDXL)", "family": "sdxl"}
                        for c in self.sdxl_checkpoints()]

    @staticmethod
    def klein(run: dict) -> dict:
        """The klein base of a run (runs from before 0.56.0 have no base: 4B, the only one then)."""
        return KLEIN.get(str(run.get("base") or ""), BASE)

    @classmethod
    def base_label(cls, run: dict) -> str:
        if run.get("base") == "sdxl":
            return f"{run.get('checkpoint_name') or 'SDXL'} (SDXL)"
        return cls.klein(run)["label"]

    @classmethod
    def family(cls, run: dict) -> str:
        return "sdxl" if run.get("base") == "sdxl" else cls.klein(run)["family"]

    def _base_fields(self, base: str | None) -> dict:
        base = base or BASE["model"]
        if base in KLEIN:
            return {"base": base}
        if base.startswith("sdxl:"):
            ck = next((c for c in self.sdxl_checkpoints() if c["id"] == base[5:]), None)
            if ck is None:
                raise TrainingError("That SDXL model is not downloaded (Settings -> Models -> Add image model).")
            # its quality tags and negative prompt for the samples (0.61.0), kept with the run: a training made
            # before goes on with the samples it had (SDXL_NEGATIVE, no tags), so its steps stay comparable
            return {"base": "sdxl", "checkpoint": ck["id"], "checkpoint_name": ck["name"], "checkpoint_path": ck["path"],
                    "sample_prefix": str(ck.get("prefix") or ""),
                    **({"sample_negative": str(ck["negative"])} if ck.get("negative") is not None else {})}
        raise TrainingError("Train on FLUX.2 klein 4B, 9B or 9B uncensored, or on one of your SDXL models.")

    def create(self, name: str, trigger: str, kind: str = "thing", steps: int = 1500, rank: int = 16,
               base: str | None = None, category: str | None = None) -> dict:
        name = " ".join(str(name).split())[:80]
        trigger = str(trigger).strip()[:41]
        if not name:
            raise TrainingError("Give the LoRA a name.")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,40}", trigger):
            raise TrainingError("The trigger word is one made-up word of 3-40 letters or digits, e.g. cx9020x.")
        if kind not in KINDS:
            raise TrainingError("What is it: a person, a thing, a style or a character?")
        steps, rank = self._checked(steps, rank)
        on = self._base_fields(base)
        rid = f"{_slug(name, 30)}-{time.strftime('%Y%m%d-%H%M%S')}"
        if (self.root / rid).exists():
            rid = f"{rid}-{secrets.token_hex(2)}"
        d = self.root / rid
        (d / "images").mkdir(parents=True)
        (d / "output").mkdir()
        run = {"id": rid, "name": name, "trigger": trigger, "kind": kind, "steps": steps, "rank": rank,
               "category": KIND_CATEGORY[kind] if category is None else _category(category),
               **on, "state": "draft", "error": "", "created": time.time(), "lora": None}
        self._save(run)
        return run

    @staticmethod
    def _checked(steps, rank) -> tuple[int | None, int | None]:
        try:
            steps = None if steps is None else int(steps)
            rank = None if rank is None else int(rank)
        except (TypeError, ValueError):
            raise TrainingError("Steps and rank are whole numbers.")
        if steps is not None and not 250 <= steps <= 6000:
            raise TrainingError("Between 250 and 6000 steps.")
        if rank is not None and rank not in (8, 16, 32, 64):
            raise TrainingError("Rank 8, 16, 32 or 64.")
        return steps, rank

    def category_of(self, run: dict) -> str:
        """The category its LoRAs get: its own, or for a training made before 0.70.0 the one of what it learns."""
        return str(run["category"]) if "category" in run else KIND_CATEGORY.get(run.get("kind", ""), "")

    def set_category(self, rid: str, category: str) -> dict:
        """A training's category, also while it works - and its LoRAs already in the list move with it."""
        run = self._set(rid, category=_category(category))
        store = self.hub.extras.get("loras")
        if store is not None:
            mine = {x["id"]: run["category"] for x in store.list() if (x.get("source") or {}).get("run") == rid}
            store.categorize(mine)
        return run

    def categorize_loras(self) -> int:
        """At start-up (0.70.0): LoRAs trained here before categories get their training's (or, for one whose
        training is gone, the kind its note names, else "Trained"). Only those that never had one."""
        store = self.hub.extras.get("loras")
        if store is None:
            return 0
        wanted = {}
        for x in store.list():
            src = x.get("source") or {}
            if src.get("kind") != "trained":
                continue
            try:
                wanted[x["id"]] = self.category_of(self._load(str(src.get("run") or "")))
            except (OSError, ValueError, TrainingError):
                m = re.search(r"\((person|thing|style|character), step", str(x.get("note") or ""))
                wanted[x["id"]] = KIND_CATEGORY[m.group(1)] if m else "Trained"
        return store.categorize(wanted, only_unset=True)

    async def categorize_after_start(self) -> None:
        self.categorize_loras()

    def update(self, rid: str, name: str | None = None, steps: int | None = None, rank: int | None = None,
               category: str | None = None) -> dict:
        """Name, steps and rank of a run that is not working (the trigger word and kind are in its captions); its
        category at any time."""
        if category is not None and name is None and steps is None and rank is None:
            return self.set_category(rid, category)
        run = self._editable(rid)
        if category is not None:
            self.set_category(rid, category)
        steps, rank = self._checked(steps, rank)
        fields: dict = {}
        if name is not None:
            fields["name"] = " ".join(str(name).split())[:80]
            if not fields["name"]:
                raise TrainingError("Give the LoRA a name.")
        if steps is not None:
            fields["steps"] = steps
            if run.get("trained") is None and (self._dir(rid) / "output" / rid / f"{rid}.safetensors").is_file():
                fields["trained"] = run["steps"]           # the last checkpoint keeps its step when Steps change
        if rank is not None:
            fields["rank"] = rank
            if rank != run["rank"] and "trained_rank" not in run and self.checkpoints(rid):
                fields["trained_rank"] = run["rank"]      # its checkpoints cannot be continued at another rank
        return self._set(rid, **fields)

    def duplicate(self, rid: str, name: str | None = None, trigger: str | None = None,
                  kind: str | None = None, base: str | None = None) -> dict:
        """A new training with this one's pictures, captions, steps and rank - not its checkpoints or samples, so a
        v2 can be tried while v1's results stay. A new trigger word replaces the old one in the captions. `base`
        (0.60.0) trains the copy on another model - an SDXL person moved to FLUX.2 klein without adding the pictures
        again; without it the copy keeps this one's."""
        src = self._load(rid)
        folder = self._dir(rid) / "images"
        run = self.create(name or _next_name(src["name"]), trigger or src["trigger"], kind or src["kind"],
                          src["steps"], src["rank"],
                          base=base or (f"sdxl:{src.get('checkpoint')}" if src.get("base") == "sdxl"
                                        else self.klein(src)["model"]),
                          category=src["category"] if "category" in src and (kind or src["kind"]) == src["kind"]
                          else None)                               # another kind: that kind's category
        old, new = src["trigger"], run["trigger"]
        word = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(old)}(?![A-Za-z0-9_])", re.I)
        dest = self.root / run["id"] / "images"
        for p in sorted(folder.glob("*.jpg")):                     # not ai-toolkit's caches: they are rebuilt
            shutil.copyfile(p, dest / p.name)
            cap = p.with_suffix(".txt")
            if cap.is_file():
                text = cap.read_text(encoding="utf-8")
                (dest / cap.name).write_text(word.sub(new, text) if new != old else text, encoding="utf-8")
        return run

    def captioner(self) -> dict | None:
        """The chat model when it is downloaded and can see pictures - it writes the captions."""
        from ..agent.loop import vision
        entry = self.hub.catalog.get_llm(self.hub.settings.get("models", "default") or "")
        return entry if entry and vision(entry) and self.hub.catalog.installed(entry) else None

    def detail(self, rid: str) -> dict:
        d = self._dir(rid)
        run = self._load(rid)
        images = []
        for p in sorted((d / "images").glob("*.jpg")):
            cap = p.with_suffix(".txt")
            images.append({"name": p.name, "caption": cap.read_text(encoding="utf-8").strip() if cap.is_file() else "",
                           "v": int(p.stat().st_mtime)})
        cps = self.checkpoints(rid)
        return {**run, "images_list": images, "checkpoints": cps, "samples": self.samples(rid),
                "progress": self.live.get(rid), "freeable": self._freeable(rid), "base_label": self.base_label(run),
                "resume_step": self.resume_step(run, cps)}

    def resume_step(self, run: dict, cps: list[dict] | None = None) -> int | None:
        """The step Continue goes on from: the newest checkpoint, while it is short of the run's steps and made at its
        rank (a LoRA of another rank cannot be loaded). ai-toolkit itself finds that checkpoint in the output folder,
        with optimizer.pt when a stopped run left it."""
        if run["state"] in ACTIVE or run.get("trained_rank", run["rank"]) != run["rank"]:
            return None
        cps = self.checkpoints(run["id"]) if cps is None else cps
        step = cps[-1]["step"] if cps else None
        return step if step is not None and 0 < step < run["steps"] else None

    def _cache_dirs(self, rid: str) -> list[Path]:
        return [p for p in (self._dir(rid) / "images").glob("_*") if p.is_dir()]

    def _freeable(self, rid: str) -> int:
        """The bytes Free space gives back: the checkpoints, ai-toolkit's optimizer state and its caches."""
        out = self._dir(rid) / "output" / rid
        files = [*out.glob("*.safetensors"), out / "optimizer.pt"] if out.is_dir() else []
        return sum(p.stat().st_size for p in files if p.is_file()) + sum(_size(c) for c in self._cache_dirs(rid))

    def free_space(self, rid: str) -> int:
        """Free space (0.53.0): a training's checkpoints, optimizer state and caches go - its pictures, captions and
        sample pictures stay, and so do the LoRAs added from it (copies in the LoRA folder). Three trainings held
        10.5 GB on the VM (2026-10-30), all of it in every backup until then. Returns the bytes given back."""
        run = self._load(rid)
        if run["state"] in ACTIVE:
            raise TrainingError("Not while it is working.", 409)
        freed = self._freeable(rid)
        out = self._dir(rid) / "output" / rid
        for p in [*out.glob("*.safetensors"), out / "optimizer.pt"] if out.is_dir() else []:
            p.unlink(missing_ok=True)
        for c in self._cache_dirs(rid):
            shutil.rmtree(c, ignore_errors=True)
        return freed

    def delete(self, rid: str) -> None:
        d = self._dir(rid)
        if self._load(rid)["state"] in ACTIVE:
            raise TrainingError("Stop it first.", 409)
        shutil.rmtree(d, ignore_errors=True)

    # ------------------------------------------------------------ pictures and captions
    def _editable(self, rid: str) -> dict:
        run = self._load(rid)
        if run["state"] in ACTIVE:
            raise TrainingError("Not while it is working.", 409)
        return run

    def add_images(self, rid: str, files: list[tuple[str, bytes]]) -> list[str]:
        self._editable(rid)
        folder = self._dir(rid) / "images"
        have = len(list(folder.glob("*.jpg")))
        if have + len(files) > MAX_IMAGES:
            raise TrainingError(f"At most {MAX_IMAGES} pictures.")
        if any(Path(n).suffix.lower() in (".heic", ".heif") for n, _ in files):
            try:
                import pillow_heif                     # iPhone photos, when the library is there
                pillow_heif.register_heif_opener()
            except ImportError:
                pass
        saved = []
        for filename, data in files:
            if Path(filename).suffix.lower() not in IMAGE_EXT:
                raise TrainingError(f"{filename} is not a picture.")
            try:
                with Image.open(io.BytesIO(data)) as img:
                    img = ImageOps.exif_transpose(img).convert("RGB")
                    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
                    if min(img.size) < 256:
                        raise TrainingError(f"{filename} is too small ({img.size[0]}x{img.size[1]}); 512 px at "
                                            "least, 1024 or more is better.")
                    stem, n = _slug(Path(filename).stem, 50), 2
                    name = f"{stem}.jpg"
                    while (folder / name).exists():
                        name, n = f"{stem}-{n}.jpg", n + 1
                    _drop_caches(folder, Path(name).stem)    # left by a picture of that name before
                    img.save(folder / name, "JPEG", quality=95)
            except TrainingError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise TrainingError(f"{filename} could not be read as a picture: {exc}")
            saved.append(name)
        self._set(rid, state="draft", error="")
        return saved

    def remove_image(self, rid: str, name: str) -> None:
        self._editable(rid)
        if not NAME_RE.match(name or "") or not name.endswith(".jpg"):
            raise TrainingError("No such picture.", 404)
        folder = self._dir(rid) / "images"
        (folder / name).unlink(missing_ok=True)
        (folder / name).with_suffix(".txt").unlink(missing_ok=True)
        _drop_caches(folder, Path(name).stem)

    def set_captions(self, rid: str, captions: dict) -> None:
        run = self._editable(rid)
        folder = self._dir(rid) / "images"
        for name, text in (captions or {}).items():
            if not NAME_RE.match(str(name)) or not str(name).endswith(".jpg") or not (folder / name).is_file():
                continue
            text = " ".join(str(text).split())[:600]
            if text and not has_word(text, run["trigger"]):
                text = f"{run['trigger']}, {text}"            # the trigger word is what the LoRA learns to answer
            (folder / name).with_suffix(".txt").write_text(text, encoding="utf-8")

    async def write_captions(self, rid: str, overwrite: bool = False) -> None:
        """Captions by the chat model, for the pictures without one (or all), in the background."""
        run = self._editable(rid)
        if rid in self.tasks and not self.tasks[rid].done():
            raise TrainingError("It is already working.", 409)
        entry = self.captioner()
        if entry is None:
            raise TrainingError("The chat model cannot see pictures - write the captions yourself.")
        if not list((self._dir(rid) / "images").glob("*.jpg")):
            raise TrainingError("Add the pictures first.")
        self._set(rid, state="captioning", error="")
        self.tasks[rid] = asyncio.create_task(self._captions(run, entry, overwrite))

    async def _captions(self, run: dict, entry: dict, overwrite: bool) -> None:
        from ..llm import payload as P
        from ..llm.messages import image_part
        from ..llm.stream import Accumulator
        rid = run["id"]
        folder = self.root / rid / "images"
        todo = [p for p in sorted(folder.glob("*.jpg")) if overwrite or not p.with_suffix(".txt").is_file()]
        ticket = None
        empty = 0
        try:
            ticket = await self.hub.scheduler.acquire("training", "caption", self.hub.model_need(entry["id"]),
                                                      "interactive", label=f"Captions for the LoRA {run['name']}",
                                                      meta={"who": "owner"})
            for i, p in enumerate(todo):
                self.live[rid] = {"what": "captions", "done": i, "total": len(todo)}
                msg = [{"role": "user", "content": [{"type": "text", "text": CAPTION_PROMPTS[run["kind"]]},
                                                    image_part(p.read_bytes())]}]
                pl = P.build(entry, msg, thinking=False, sampling={"max_tokens": 160, "temperature": 0.2})
                acc = Accumulator()
                async for chunk in self.hub.llm.stream_chat(self.hub.main_url, pl):
                    acc.feed(chunk)
                text = " ".join((acc.result().get("content") or "").split()).strip().strip('"')
                if text:
                    p.with_suffix(".txt").write_text(f"{run['trigger']}, {text}"[:600], encoding="utf-8")
                else:
                    empty += 1
            self._set(rid, state="draft", error=f"The chat model gave no caption for {empty} picture(s) - write "
                                                "those yourself." if empty else "")
        except Exception as exc:  # noqa: BLE001
            log.warning("captions for %s failed: %s", rid, exc)
            self._set(rid, state="draft", error=f"The captions stopped: {exc}")
        finally:
            self.live.pop(rid, None)
            if ticket is not None:
                await ticket.release()

    # ------------------------------------------------------------ training
    @staticmethod
    def _quantise(k: dict) -> dict:
        """The model's quantisation keys: none for 4B; for 9B the transformer and the text encoder in 8 bit (KLEIN)."""
        if not k["qtype"]:
            return {"quantize": False, "quantize_te": False}
        return {"quantize": True, "qtype": k["qtype"], "quantize_te": True, "qtype_te": k["qtype"]}

    def config(self, run: dict) -> dict:
        """ai-toolkit's config (its JSON form) for a run - the keys of its FLUX.2 klein examples."""
        if run.get("base") == "sdxl":
            return self._sdxl_config(run)
        rid, t = run["id"], run["trigger"]
        k = self.klein(run)
        remote = self._remote(rid)
        lr = 8e-5 if run["kind"] == "style" else 1e-4               # BFL: lower for style, higher for characters
        return {"job": "extension", "config": {"name": rid, "process": [{
            "type": "diffusion_trainer", "training_folder": f"{remote}/output", "device": "cuda",
            "trigger_word": t,
            "network": {"type": "lora", "linear": run["rank"], "linear_alpha": run["rank"]},
            "save": {"dtype": "bf16", "save_every": SAVE_EVERY, "max_step_saves_to_keep": 40},
            "datasets": [{"folder_path": f"{remote}/images", "caption_ext": "txt", "cache_latents_to_disk": True,
                          "resolution": [512, 768, 1024]}],
            # cache_text_embeddings: each caption (and sample prompt) is encoded once, then the text encoder leaves
            # the card - what lets 4B fit in 24 GB in bf16, and 9B in 8 bit
            "train": {"batch_size": 1, "steps": run["steps"], "gradient_accumulation": 1, "train_unet": True,
                      "train_text_encoder": False, "gradient_checkpointing": True, "noise_scheduler": "flowmatch",
                      "optimizer": "adamw", "lr": lr, "timestep_type": "weighted", "dtype": "bf16",
                      "cache_text_embeddings": True,
                      "content_or_style": {"person": "content", "thing": "content",
                                           "character": "content"}.get(run["kind"], "style")},
            "model": {"name_or_path": k["repo"], "arch": k["arch"], **self._quantise(k), "low_vram": False,
                      # another text encoder than the model class's own (9B uncensored, 0.63.0): read by the trainer's
                      # patched ai-toolkit only - start() checks that it has the patch
                      **({"te_name_or_path": k["te_repo"]} if k.get("te_config") else {})},
            "sample": {"sampler": "flowmatch", "sample_every": SAVE_EVERY, "width": 1024, "height": 1024,
                       "prompts": [p.format(t=t) for p in SAMPLES[run["kind"]]], "neg": "", "seed": 42,
                       "walk_seed": True, "guidance_scale": 4, "sample_steps": 25}}]},
            "meta": {"name": run["name"], "version": "1.0"}}

    def _sdxl_config(self, run: dict) -> dict:
        """SDXL with ai-toolkit's own defaults for it (extensions_built_in/diffusion_models/ui.tsx: no quantising,
        ddpm noise scheduler, guidance 6; no timestep type) - the text encoders are small and stay. The samples use
        DPM++ 2M Karras (0.59.4), as the Hub's own SDXL pictures do. Some samples still show speckles of noise that
        the LoRA does not have in a chat (0.59.5) - their cause in ai-toolkit's sampling is open.
        The sample prompts get the checkpoint's own quality tags and negative prompt (0.61.0, stored with the run
        when it is made), as its pictures in a chat do: Pony without its score tags makes poor pictures, so its
        samples would look worse than the LoRA. The tags are joined as workflows.sdxl_t2i joins them."""
        rid, t = run["id"], run["trigger"]
        remote = self._remote(rid)
        head = str(run.get("sample_prefix") or "").strip().rstrip(",").strip()
        negative = SDXL_NEGATIVE if run.get("sample_negative") is None else str(run["sample_negative"])
        prompts = [f"{head}, {p.format(t=t)}" if head else p.format(t=t) for p in SAMPLES[run["kind"]]]
        return {"job": "extension", "config": {"name": rid, "process": [{
            "type": "diffusion_trainer", "training_folder": f"{remote}/output", "device": "cuda",
            "trigger_word": t,
            "network": {"type": "lora", "linear": run["rank"], "linear_alpha": run["rank"]},
            "save": {"dtype": "fp16", "save_every": SAVE_EVERY, "max_step_saves_to_keep": 40},
            "datasets": [{"folder_path": f"{remote}/images", "caption_ext": "txt", "cache_latents_to_disk": True,
                          "resolution": [768, 1024]}],
            "train": {"batch_size": 1, "steps": run["steps"], "gradient_accumulation": 1, "train_unet": True,
                      "train_text_encoder": False, "gradient_checkpointing": True, "noise_scheduler": "ddpm",
                      "optimizer": "adamw", "lr": 8e-5 if run["kind"] == "style" else 1e-4, "dtype": "bf16"},
            "model": {"name_or_path": f"{CHECKPOINTS}/{run['checkpoint_path']}", "arch": "sdxl", "quantize": False,
                      "quantize_te": False},     # no vae_dtype: ai-toolkit runs the VAE in the train dtype (0.59.3)
            "sample": {"sampler": "k_dpmsolver++", "sample_every": SAVE_EVERY, "width": 1024, "height": 1024,
                       "prompts": prompts, "neg": negative, "seed": 42,
                       "walk_seed": True, "guidance_scale": 6, "sample_steps": 30}}]},
            "meta": {"name": run["name"], "version": "1.0"}}

    def downloads(self, run: dict) -> list[tuple[str, tuple[str, ...] | None, re.Pattern | None]]:
        """What ai-toolkit loads for a run's base, per repository: (repo, the files - None for all but read-mes and
        pictures, a pattern the files must match)."""
        if run.get("base") == "sdxl":
            return [(SDXL_CONFIG_REPO, None, SDXL_CONFIG_FILES)]
        k = self.klein(run)
        return [(k["repo"], (k["file"],), None), (VAE_REPO, (VAE_FILE,), None),
                (k["te_repo"], None, k.get("te_files"))]

    async def start(self, rid: str, resume: bool = False, meta: dict | None = None) -> dict:
        """Train from the start (the output folder is emptied), or with resume go on from the newest checkpoint - a
        stopped run, or a finished one given more steps. `meta` (0.111.0): whose time on the card it is - a person's
        character ({"user_id": ...}); the owner's by default."""
        run = self._editable(rid)
        step = self.resume_step(run) if resume else None
        if resume and step is None:
            raise TrainingError("There is no checkpoint to go on from (or Steps are not above it) - start over instead.")
        if run.get("base") == "sdxl" and run.get("checkpoint") not in {c["id"] for c in self.sdxl_checkpoints()}:
            raise TrainingError(f"{run.get('checkpoint_name') or 'Its SDXL model'} is no longer downloaded.")
        folder = self._dir(rid) / "images"
        pics = list(folder.glob("*.jpg"))
        if len(pics) < MIN_IMAGES:
            raise TrainingError(f"At least {MIN_IMAGES} pictures (15-40 is best).")
        missing = [p.name for p in pics if not p.with_suffix(".txt").is_file()]
        if missing:
            raise TrainingError(f"{len(missing)} picture(s) have no caption yet.")
        health = await self.service()
        if health is None:
            raise TrainingError("The trainer is not running: add COMPOSE_PROFILES=training to /srv/slq-hub/.env "
                                "and run update.sh.", 503)
        if not health.get("toolkit"):
            raise TrainingError("The trainer has no ai-toolkit - rebuild it (update.sh).", 503)
        if run.get("base") != "sdxl" and self.klein(run).get("te_config") and not health.get("klein_te"):
            # an older trainer image would train with Qwen3-8B without a word: the LoRA would not match its pictures
            raise TrainingError(f"The trainer cannot use {self.klein(run)['label']}'s text encoder: it is older than "
                                "this Hub (rebuild it: sudo bash update.sh --force), or its ai-toolkit is not the "
                                "pinned one (AI_TOOLKIT_REF in .env) and did not take the patch - the trainer's build "
                                "log says so.", 503)
        if step is not None:
            out = self._dir(rid) / "output" / rid
            final, numbered = out / f"{rid}.safetensors", out / f"{rid}_{step:09d}.safetensors"
            if final.is_file() and not numbered.exists():
                final.rename(numbered)      # the last round's end stays a checkpoint; renamed, it is ai-toolkit's newest
            fields: dict = {"trained": None}
        else:
            for old in (self._dir(rid) / "output").glob("*"):       # a run starts over
                shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)
            fields = {"lora": None, "trained": None, "trained_rank": run["rank"]}
        run = self._set(rid, state="queued", error="", started=time.time(), **fields)
        self.stop[rid] = asyncio.Event()
        self.tasks[rid] = asyncio.create_task(self._train(run, meta))
        return run

    async def cancel(self, rid: str) -> None:
        run = self._load(rid)
        if run["state"] not in ACTIVE:
            return
        ev = self.stop.get(rid)
        if ev is not None:
            ev.set()
        task = self.tasks.get(rid)
        if run["state"] in ("captioning", "queued", "preparing") and task is not None and not task.done():
            task.cancel()

    async def _train(self, run: dict, meta: dict | None = None) -> None:
        rid = run["id"]
        ticket = None
        try:
            # 1. the base model's files, before the card is taken (they are big, and need no GPU)
            self._set(rid, state="preparing")
            for repo, files, pattern in self.downloads(run):
                await self.fetch(repo, rid, files, pattern)
            # 2. the whole card, through the queue
            self._set(rid, state="queued")
            self.live[rid] = {"what": "queue"}
            stop = self.stop.setdefault(rid, asyncio.Event())
            ticket = await self.hub.scheduler.acquire("training", "train", "train", "background",
                                                      label=f"Training the LoRA {run['name']}",
                                                      meta={"cancel": stop.set, **(meta or {"who": "owner"})})
            self._set(rid, state="training")
            async with self._client() as c:
                r = await c.post("/jobs", json={"id": rid, "config": self.config(run), "dir": self._remote(rid)})
                if r.status_code >= 400:
                    raise TrainingError(r.json().get("error") or f"the trainer said {r.status_code}")
                asked, misses = False, 0
                while True:
                    if stop.is_set() and not asked:        # once: the trainer stops it, then says "cancelled"
                        try:
                            await c.post(f"/jobs/{rid}/cancel")
                            asked = True
                        except httpx.HTTPError:
                            pass
                    try:
                        r = await c.get(f"/jobs/{rid}")
                        misses = 0
                    except httpx.HTTPError:                # a blip is waited out; a minute of silence is not
                        misses += 1
                        if misses >= MAX_MISSES:
                            raise TrainingError("The trainer stopped answering.")
                        await asyncio.sleep(POLL_S)
                        continue
                    if r.status_code == 404:
                        raise TrainingError("The trainer no longer knows the job (did it restart?) - start it again.")
                    st = r.json()
                    self.live[rid] = {"what": "stopping" if asked else "training", "step": st.get("step", 0),
                                      "total": st.get("total") or run["steps"], "loss": st.get("loss"),
                                      "eta_s": st.get("eta_s"), "log": (st.get("log") or [])[-12:]}
                    if st.get("state") in ("done", "failed", "cancelled"):
                        break
                    await asyncio.sleep(POLL_S)
            state = {"done": "done", "cancelled": "cancelled"}.get(st["state"], "failed")
            self._set(rid, state=state, error=(st.get("error") or "the trainer stopped") if state == "failed" else "",
                      ended=time.time(), log=(st.get("log") or [])[-30:],
                      **({"trained": run["steps"]} if state == "done" else {}))
        except asyncio.CancelledError:
            self._set(rid, state="cancelled", error="", ended=time.time())
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("training %s failed: %s", rid, exc)
            self._set(rid, state="failed", error=str(exc)[:500], ended=time.time())
        finally:
            self.live.pop(rid, None)
            # ai-toolkit's optimizer state lets Continue go on exactly where a stopped run was. A finished run's is
            # hundreds of MB that training further can do without (AdamW starts its averages again).
            try:
                done = self._load(rid).get("state") not in ("cancelled", "failed")
            except (OSError, ValueError):
                done = True
            if done:
                (self.root / rid / "output" / rid / "optimizer.pt").unlink(missing_ok=True)
            if ticket is not None:
                await ticket.release()

    # ------------------------------------------------------------ base models, into Hugging Face's cache
    def cache_dir(self, repo: str) -> Path:
        return Path(self.hub.env.models_dir) / "hf" / "hub" / f"models--{repo.replace('/', '--')}"

    def _hf_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=httpx.Timeout(120, connect=30), follow_redirects=True,
                                 transport=self.hub.transports.web)

    @staticmethod
    async def _listing(c: httpx.AsyncClient, repo: str, only: tuple[str, ...] | None,
                       pattern: re.Pattern | None) -> tuple[str, list[dict], dict]:
        """(the commit, the files ai-toolkit reads of a repository with their sizes, the repository's info) - from
        Hugging Face's API, which lists a gated repository's files to anyone."""
        from ..hf import HF, _headers, _tree
        token = bool(tokens.hf())
        info = await c.get(f"{HF}/api/models/{repo}", headers=_headers())
        if info.status_code in (401, 403):
            raise TrainingError(gated_help(repo, token, info.status_code), 403)
        if info.status_code >= 400:
            raise TrainingError(f"Hugging Face answered {info.status_code} for {repo}.", 502)
        meta = info.json() or {}
        sha = re.sub(r"[^0-9a-f]", "", str(meta.get("sha") or ""))[:40] or "hub"
        files = [x for x in await _tree(c, repo) if x.get("type") == "file" and not re.search(
            r"\.(gguf|onnx|png|jpe?g|gif|webp|mp4|md)$|^\.", x.get("path", ""), re.I)]
        if pattern is not None:                         # SDXL base: its config files, not its weights
            files = [x for x in files if pattern.search(str(x.get("path") or ""))]
        if only is not None:
            files = [x for x in files if x.get("path") in only]
            missing = set(only) - {x.get("path") for x in files}
            if missing:
                raise TrainingError(f"Hugging Face has no {', '.join(sorted(missing))} in {repo} - the trainer "
                                    "expects it there (has ai-toolkit changed?).", 502)
        files = [x for x in files if ".." not in Path(str(x["path"])).parts and not str(x["path"]).startswith("/")]
        return sha, files, meta

    async def base_files(self, base: str) -> list[dict]:
        """The files a klein base's training reads (0.62.0), as Hugging Face lists them now, and whether each is
        here - to upload them from the computer instead of downloading them (the 9B base is gated)."""
        if base not in KLEIN:
            raise TrainingError("Only FLUX.2 klein's base model files are uploaded here.", 404)
        out = []
        async with self._hf_client() as c:
            for repo, only, pattern in self.downloads({"base": base}):
                sha, files, meta = await self._listing(c, repo, only, pattern)
                snap = self.cache_dir(repo) / "snapshots" / sha
                for f in files:
                    p, size = snap / str(f["path"]), int(f.get("size") or 0)
                    # a picture model's copy counts: the training links it when it starts (0.63.0)
                    out.append({"repo": repo, "path": str(f["path"]), "size": size, "sha": sha,
                                "gated": bool(meta.get("gated")),
                                "here": (p.is_file() and (not size or p.stat().st_size == size))
                                or bool(self._picture_copies(repo, str(f["path"]), size))})
        return out

    async def place_base_file(self, base: str, repo: str, path: str, uploads, uid: str) -> dict:
        """An uploaded file into Hugging Face's cache where the download would have put it (0.62.0): exactly the
        size Hugging Face gives for it, and a .safetensors must read as one."""
        from ..images.loras import LoraError, read_header
        from ..uploads import UploadError
        if any(r["state"] == "preparing" for r in self.list()):
            raise TrainingError("A training is fetching its base model now - upload when it is done.", 409)
        f = next((x for x in await self.base_files(base) if x["repo"] == repo and x["path"] == path), None)
        if f is None:
            raise TrainingError(f"{KLEIN[base]['label']}'s training does not read {repo}/{path}.", 404)
        cached = self.cache_dir(repo) / "snapshots" / f["sha"] / path
        # in the cache itself: "here" also counts a picture model's copy, which a link may yet fail to bring (0.63.0)
        if cached.is_file() and (not f["size"] or cached.stat().st_size == f["size"]):
            raise TrainingError(f"{Path(path).name} is here already.", 409)
        try:
            m = uploads.done(uid)
            if f["size"] and m["size"] != f["size"]:
                raise UploadError(f"{m['name']} is {m['size']:,} bytes; {Path(path).name} on Hugging Face is "
                                  f"{f['size']:,}. Is it the right file?")
            if path.endswith(".safetensors"):
                await asyncio.to_thread(read_header, uploads.part(uid))
            snap = self.cache_dir(repo) / "snapshots" / f["sha"]
            dest = snap / path
            dest.with_name(dest.name + ".part").unlink(missing_ok=True)      # a download begun before
            uploads.take(uid, dest)
        except (UploadError, LoraError) as exc:
            raise TrainingError(str(exc), getattr(exc, "status", 400))
        (self.cache_dir(repo) / "refs").mkdir(parents=True, exist_ok=True)
        (self.cache_dir(repo) / "refs" / "main").write_text(f["sha"])
        return {**f, "here": True}

    def _picture_copies(self, repo: str, path: str, size: int) -> list[Path]:
        """The same file of the same repository, downloaded already for a model in Settings -> Models (0.63.0: 9B
        uncensored's 16.4 GB text encoder) - at exactly Hugging Face's size."""
        from ..catalog import GROUPS
        if not size:
            return []
        cat, out = self.hub.catalog, []
        for e in (e for g in GROUPS for e in cat.entries(g)):
            for f in e.get("files") or []:
                if f.get("repo") == repo and f.get("path") == path:
                    try:
                        p = cat.path(f)
                        if p.is_file() and p.stat().st_size == size and p not in out:
                            out.append(p)
                    except OSError:
                        continue
        return out

    def _link_picture_copy(self, repo: str, path: str, size: int, dest: Path) -> bool:
        """A picture model's copy linked into the cache instead of fetched again: one file on disk for both. False
        when there is none, or the folders are on different file systems."""
        for src in self._picture_copies(repo, path, size):
            tmp = dest.with_name(dest.name + ".link")
            try:
                tmp.unlink(missing_ok=True)
                os.link(src.resolve(strict=True), tmp)   # the data itself: Linux links a symlink, not its target
                os.replace(tmp, dest)
            except OSError:
                tmp.unlink(missing_ok=True)
                continue
            dest.with_name(dest.name + ".part").unlink(missing_ok=True)        # a download begun before
            return True
        return False

    async def fetch(self, repo: str, rid: str | None = None, only: tuple[str, ...] | None = None,
                    pattern: re.Pattern | None = None) -> None:
        """A Hugging Face repository (or `only` these files of it) into models/hf in the cache's own layout
        (refs/main and snapshots/<commit>), which the trainer's libraries read with HF_HUB_OFFLINE. Files there at
        their size are kept; a partial download goes on where it stopped. The Hugging Face token (app/tokens.py) for a gated
        repository."""
        from ..downloads import hf_url, sha256_of
        from ..hf import _headers
        token = bool(tokens.hf())
        async with self._hf_client() as c:
            sha, files, meta = await self._listing(c, repo, only, pattern)
            base = self.cache_dir(repo)
            snap = base / "snapshots" / sha
            total = sum(int(x.get("size") or 0) for x in files)

            def here(f: dict) -> bool:
                p, size = snap / str(f["path"]), int(f.get("size") or 0)
                return p.is_file() and (not size or p.stat().st_size == size)
            # what a picture model has downloaded already is linked first - it needs no token (0.63.0)
            for f in files:
                if not here(f):
                    (snap / str(f["path"])).parent.mkdir(parents=True, exist_ok=True)
                    self._link_picture_copy(repo, str(f["path"]), int(f.get("size") or 0), snap / str(f["path"]))
            # A gated repository (FLUX.2 klein 9B's) lists its files to anyone but serves them only to a signed-in
            # user who accepted its licence: said before anything is fetched - and not when all is here already.
            if meta.get("gated") and not token and not all(here(f) for f in files):
                raise TrainingError(gated_help(repo, token), 403)
            done = 0
            for f in files:
                path = str(f["path"])
                if ".." in Path(path).parts or path.startswith("/"):
                    continue
                dest = snap / path
                size = int(f.get("size") or 0)
                if here(f):
                    done += size
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                part = dest.with_name(dest.name + ".part")
                have = part.stat().st_size if part.exists() else 0
                h = {**_headers(), **({"Range": f"bytes={have}-"} if have else {})}
                # the commit that was listed, whatever the newest is by now (0.133.1)
                async with c.stream("GET", hf_url(repo, path, sha if len(sha) == 40 else None), headers=h) as r:
                    if r.status_code in (401, 403):
                        raise TrainingError(gated_help(repo, token, r.status_code), 403)
                    if r.status_code >= 400 and r.status_code != 416:
                        raise TrainingError(f"Hugging Face answered {r.status_code} for {repo}/{path}.", 502)
                    if r.status_code != 206:
                        have = 0
                    with open(part, "ab" if have else "wb") as out:
                        async for chunk in r.aiter_bytes(1024 * 1024):
                            out.write(chunk)
                            if rid:
                                self.live[rid] = {"what": "download", "repo": repo, "done": done + out.tell(),
                                                  "total": total}
                want = str((f.get("lfs") or {}).get("oid") or "")
                if len(want) == 64 and await asyncio.to_thread(sha256_of, part) != want:
                    part.unlink()
                    raise TrainingError(f"{path} of {repo} is not the file Hugging Face says it is (another SHA-256), so "
                                        "it was deleted. Start the training again to fetch it again.", 502)
                part.replace(dest)
                done += size or dest.stat().st_size
            (base / "refs").mkdir(parents=True, exist_ok=True)
            (base / "refs" / "main").write_text(sha)

    async def resume_after_restart(self) -> None:
        """At start-up: a run the Hub was following when it stopped is ended. If ai-toolkit is still at work, it is
        stopped, and the card is held through the queue - ahead of anything else - until it has: in the new
        scheduler's eyes the card is free, so a model would load into memory the training still holds."""
        for run in self.list():
            if run["state"] in ACTIVE:
                self._set(run["id"], state="failed", error="The Hub restarted while it was working - start it again.")
        health = await self.service()
        if health and health.get("busy"):
            self.tasks["-restart"] = asyncio.create_task(self._stop_leftover(str(health.get("job") or "")))

    async def _stop_leftover(self, job: str) -> None:
        # Told to stop first: taking the card waits for its memory to be free (GpuBackend), which only happens as
        # ai-toolkit exits.
        try:
            async with self._client(10) as c:
                if job:
                    await c.post(f"/jobs/{job}/cancel")
        except httpx.HTTPError as exc:
            log.warning("could not stop the training left from before the restart: %s", exc)
        ticket = await self.hub.scheduler.acquire("training", "train", "train", "interactive",
                                                  label="Stopping a training from before the restart",
                                                  meta={"who": "owner"})
        try:
            async with self._client(10) as c:
                for _ in range(100):                     # the trainer gives ai-toolkit up to 85 s to stop
                    if not (await c.get("/health")).json().get("busy"):
                        break
                    await asyncio.sleep(STOP_POLL_S)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("could not see the training left from before the restart stop: %s", exc)
        finally:
            await ticket.release()

    # ------------------------------------------------------------ results
    def checkpoints(self, rid: str) -> list[dict]:
        """The saved LoRAs by step (ai-toolkit: <name>_000000250.safetensors; the last one <name>.safetensors)."""
        out_dir = self._dir(rid) / "output" / rid
        if not out_dir.is_dir():
            return []
        run = self._load(rid)
        found = []
        for p in out_dir.glob("*.safetensors"):
            m = re.search(r"_(\d{6,})\.safetensors$", p.name)
            step = int(m.group(1)) if m else ((run.get("trained") or run["steps"]) if p.stem == rid else None)
            if step is not None:
                found.append({"step": step, "file": p.name, "size": p.stat().st_size})
        return sorted(found, key=lambda x: x["step"])

    def samples(self, rid: str) -> list[dict]:
        """The sample pictures by step (ai-toolkit: samples/<time>__<step>_<n>.jpg)."""
        folder = self._dir(rid) / "output" / rid / "samples"
        if not folder.is_dir():
            return []
        found = []
        for p in sorted(folder.iterdir()):
            m = re.search(r"_(\d{6,})_(\d+)\.(jpg|jpeg|png|webp)$", p.name)
            if m:
                found.append({"step": int(m.group(1)), "n": int(m.group(2)), "path": f"output/{rid}/samples/{p.name}"})
        return sorted(found, key=lambda x: (x["step"], x["n"]))

    def file(self, rid: str, rel: str) -> Path:
        d = self._dir(rid).resolve()
        p = (d / rel).resolve()
        if d not in p.parents or not p.is_file() or p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            raise TrainingError("No such file.", 404)
        return p

    def use(self, rid: str, step: int | None = None) -> dict:
        """A checkpoint into the LoRAs (the last one unless a step is chosen)."""
        run = self._load(rid)
        cps = self.checkpoints(rid)
        if not cps:
            raise TrainingError("There is no checkpoint yet.", 409)
        cp = next((x for x in cps if x["step"] == step), None) if step is not None else cps[-1]
        if cp is None:
            raise TrainingError("No checkpoint at that step.", 404)
        store = self.hub.extras["loras"]
        src = self._dir(rid) / "output" / rid / cp["file"]
        label = run["name"] if cp == cps[-1] else f"{run['name']} (step {cp['step']})"
        entry = store.add_file(src, src.name, name=label, base=self.family(run), trigger=run["trigger"], move=False,
                               note=f"Trained here on {self.base_label(run)} from "
                                    f"{len(list((self._dir(rid) / 'images').glob('*.jpg')))} pictures ({run['kind']}, "
                                    f"step {cp['step']} of {run['steps']}).",
                               source={"kind": "trained", "run": rid, "step": cp["step"]},
                               category=self.category_of(run))
        self._set(rid, lora=entry["id"])
        return entry
