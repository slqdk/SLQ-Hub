"""The model catalog: which models exist, where their files are, how to
start them, and what names apps may use for them.

The bundled catalog is app/catalog/models.json. Per-model changes made in
Settings -> Models (context, slots, extra llama-server flags, the name the Hub
shows for a chat or picture model) are stored in <data>/models.override.json
and merged over it. Language models added from
Hugging Face (Settings -> Models -> Add from Hugging Face, app/hf.py) and SDXL
picture models added from a link (Add image model, app/images/sources.py)
live in <data>/models.custom.json and are marked "custom".
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from pathlib import Path

BUNDLED = Path(__file__).resolve().parent / "catalog" / "models.json"
PINS = BUNDLED.with_name("pins.json")    # 0.133.1: the commit and SHA-256 of its files (tools/pin_models.py)
# Sampling for a model added from Hugging Face, whose entry has none: what its family recommends, as the
# bundled Qwen cards use (Qwen3 and the many fine-tunes built on it: presence_penalty 1.5 against endless
# repetition). Without it llama-server's own defaults apply, with no presence penalty at all.
QWEN3_SAMPLING = {"thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
                  "instruct": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5}}


# Sampling values that may be set per model in Settings -> Models, and their limits.
SAMPLING_LIMITS = {"temperature": (0.0, 2.0), "top_p": (0.0, 1.0), "top_k": (0, 500), "min_p": (0.0, 1.0),
                   "presence_penalty": (-2.0, 2.0), "repeat_penalty": (0.5, 2.0)}
SAMPLING_MODES = ("instruct", "thinking")
THINKING_MODES = ("follow", "on", "off")


def clean_sampling(values) -> dict:
    """One mode's sampling values from Settings, checked; empty fields are left out."""
    if not isinstance(values, dict):
        raise ValueError("sampling values must be an object")
    out = {}
    for key, raw in values.items():
        if key not in SAMPLING_LIMITS:
            raise ValueError(f"not a sampling value: {key}")
        if raw is None or raw == "":
            continue
        lo, hi = SAMPLING_LIMITS[key]
        try:
            v = int(raw) if key == "top_k" else float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number")
        if isinstance(raw, bool) or not lo <= v <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        out[key] = v
    return out


# 0.113.0: Qwen4-35B-A3B's card (qwen4exp) - no presence penalty while it thinks
QWEN4_SAMPLING = {"thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
                  "instruct": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5}}


def family_sampling(architecture: str | None) -> dict | None:
    arch = (architecture or "").lower()
    if arch.startswith("qwen3"):                                  # qwen3, qwen3moe, qwen35, qwen35moe, qwen3next
        return copy.deepcopy(QWEN3_SAMPLING)
    if arch.startswith("qwen4"):                                  # qwen4exp
        return copy.deepcopy(QWEN4_SAMPLING)
    return None


# 0.113.0: tables llama.cpp reads from the model's file as each token needs their rows, kept off the card: Qwen4's
# n-gram table (per_layer_token_embd, 20.5B parameters - 11.5 GB in most of its GGUFs). The flags of llama.cpp b12973,
# as unsloth's Qwen4 guide gives them. Left out when the owner's own flags (Server settings) set any of them.
DISK_TABLES = {"qwen4exp": ["--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU"]}
DISK_TABLE_FLAGS = {"--load-mode", "--lazy-mode", "-ot", "--override-tensor"}
# The catalog's groups: language models, CPU helpers, picture models (ComfyUI), and sound - music and sound effects
# (ComfyUI) and speech (the speech service) -, video, and 3D models from a picture (0.67.0, ComfyUI).
GROUPS = ("llm", "aux", "comfy", "audio", "video", "model3d")
RENAMABLE = ("llm", "comfy")             # what chats show by name: the chat models and the picture models
ORDERABLE = RENAMABLE                    # ... and in the owner's order (0.17.0)
MAX_NAME = 60
EDITABLE_SERVER_KEYS = {"ctx", "parallel", "kv_unified", "cache_type", "gpu_layers", "flash_attn",
                        "cache_ram_mib", "extra", "per_request", "cpu_moe"}
# per_request (0.26.0): the most one chat's request may use - the model card's context_per_request until the owner
# sets it. Raising the context alone gave a chat no more room (chat 74 ran with 128,000 and was cut at 65,536).
SIZED_SERVER_KEYS = ("ctx", "parallel", "per_request", "cache_ram_mib", "cpu_moe")
# cpu_moe (0.113.0): the first N layers' routed experts kept in RAM (--n-cpu-moe), so a long context has room on the
# card - slower answers, the more of them there are
MIN_CONTEXT = 4096


class Catalog:
    def __init__(self, models_dir: Path, override_path: Path, bundled: Path = BUNDLED,
                 custom_path: Path | None = None):
        self.models_dir = models_dir
        self.override_path = override_path
        self.custom_path = custom_path or override_path.with_name("models.custom.json")
        self.bundled = bundled
        self._lock = threading.Lock()
        self._pins = self._read(PINS).get("files") or {}
        self._data = self._load()

    def pin(self, entry: dict, f: dict) -> dict:
        """Which version of a file the Hub was made with: {"rev", "size", "sha256"} - {} for a model somebody added,
        whose newest version is what they asked for."""
        pin = None if entry.get("custom") else self._pins.get(f"{f.get('repo')}/{f.get('path')}")
        return dict(pin) if pin else {}

    # ------------------------------------------------------------ loading
    @staticmethod
    def _read(path: Path) -> dict:
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _write(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    def _load(self) -> dict:
        data = json.loads(self.bundled.read_text(encoding="utf-8"))
        over = self._read(self.override_path)
        # Models added from Hugging Face (Settings -> Models), after the bundled ones.
        known = {e["id"] for g in GROUPS for e in data.get(g, [])}
        custom = self._read(self.custom_path)
        for c in custom.get("llm") or []:
            if isinstance(c, dict) and c.get("id") and c["id"] not in known and c.get("files") and c.get("server"):
                entry = {**c, "custom": True}
                if not entry.get("sampling"):
                    arch = entry.get("architecture") or self._architecture(entry)
                    if arch:
                        entry["architecture"] = arch
                    fam = family_sampling(arch)
                    if fam:
                        entry["sampling"] = fam
                data.setdefault("llm", []).append(entry)
                known.add(c["id"])
        for c in custom.get("comfy") or []:
            if isinstance(c, dict) and c.get("id") and c["id"] not in known and c.get("files") \
                    and c.get("family") == "sdxl":
                data.setdefault("comfy", []).append({**c, "custom": True})
                known.add(c["id"])
        for entry in data.get("llm", []):
            o = (over.get("llm") or {}).get(entry["id"]) or {}
            if isinstance(o.get("server"), dict):
                entry["server"].update({k: v for k, v in o["server"].items() if k in EDITABLE_SERVER_KEYS})
            if isinstance(o.get("aliases"), list):
                entry["aliases"] = [str(a) for a in o["aliases"]]
            if isinstance(o.get("sampling"), dict):          # set in Settings: it replaces the card's, per mode
                entry["sampling_card"] = copy.deepcopy(entry.get("sampling") or {})
                own = {m: v for m, v in o["sampling"].items() if m in SAMPLING_MODES and isinstance(v, dict)}
                entry["sampling"] = {**(entry.get("sampling") or {}), **own}
                entry["sampling_own"] = True
            if o.get("thinking_mode") in ("on", "off"):          # think in chats regardless of Settings -> Assistant
                entry["thinking_mode"] = o["thinking_mode"]
        for group in RENAMABLE:                                   # the owner's name for a bundled model
            for entry in data.get(group, []):
                name = ((over.get(group) or {}).get(entry["id"]) or {}).get("name")
                if isinstance(name, str) and name.strip() and not entry.get("custom"):
                    entry["name_card"] = entry["name"]
                    entry["name"] = name.strip()[:MAX_NAME]
        order = over.get("order") if isinstance(over.get("order"), dict) else {}
        for group in ORDERABLE:                                   # the owner's order; the rest after, as before
            rank = {mid: n for n, mid in enumerate(i for i in order.get(group) or [] if isinstance(i, str))}
            if rank:
                items = list(enumerate(data.get(group, [])))
                data[group] = [e for _, e in sorted(items, key=lambda p: (rank.get(p[1]["id"], len(rank)), p[0]))]
        return data

    def _architecture(self, entry: dict) -> str | None:
        """From the model file's own header (models added before 0.9.1 have none stored)."""
        from . import gguf
        first = next((f for f in entry.get("files") or [] if not f.get("role")), None)
        if not first or not first.get("dest"):
            return None
        path = self.models_dir / first["dest"]
        return gguf.architecture(path) if path.is_file() else None

    def reload(self) -> None:
        with self._lock:
            self._data = self._load()

    def save_override(self, model_id: str, server: dict | None = None, aliases: list | None = None,
                      sampling: dict | None = None, reset_sampling: bool = False,
                      thinking_mode: str | None = None) -> dict:
        with self._lock:
            if not any(e["id"] == model_id for e in self._data.get("llm", [])):
                raise KeyError(model_id)
            try:
                over = json.loads(self.override_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                over = {}
            entry = over.setdefault("llm", {}).setdefault(model_id, {})
            if server is not None:
                bad = set(server) - EDITABLE_SERVER_KEYS
                if bad:
                    raise ValueError(f"not editable: {', '.join(sorted(bad))}")
                server = dict(server)
                own = entry.setdefault("server", {})
                for key in SIZED_SERVER_KEYS:
                    if key not in server:
                        continue
                    v = server.pop(key)
                    if v is None:                             # null: the model card's again
                        own.pop(key, None)
                        continue
                    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or v < 0:
                        raise ValueError(f"{key} is a whole number of 0 or more")
                    own[key] = int(v)
                own.update(server)
                if not own.get("per_request"):
                    own.pop("per_request", None)              # empty: the model card's again
                now = {**self._card_server(model_id), **own}
                ctx = int(now.get("ctx") or 0)
                if ctx < MIN_CONTEXT:
                    raise ValueError(f"The context must be at least {MIN_CONTEXT} tokens.")
                if int(now.get("parallel") if now.get("parallel") is not None else 1) < 1:
                    raise ValueError("There must be at least one slot.")
                per = own.get("per_request")
                if per is not None and not MIN_CONTEXT <= per <= ctx:
                    raise ValueError(f"Context per chat goes from {MIN_CONTEXT} up to the context ({ctx} tokens).")
            if aliases is not None:
                entry["aliases"] = [str(a).strip() for a in aliases if str(a).strip()]
            if reset_sampling:
                entry.pop("sampling", None)
            elif sampling is not None:
                bad = set(sampling) - set(SAMPLING_MODES)
                if bad:
                    raise ValueError(f"sampling modes are {' and '.join(SAMPLING_MODES)}, not {', '.join(sorted(bad))}")
                entry["sampling"] = {mode: clean_sampling(values) for mode, values in sampling.items()}
            if thinking_mode is not None:
                if thinking_mode not in THINKING_MODES:
                    raise ValueError(f"thinking_mode is one of {', '.join(THINKING_MODES)}")
                if thinking_mode == "follow":
                    entry.pop("thinking_mode", None)
                else:
                    entry["thinking_mode"] = thinking_mode
            self.override_path.parent.mkdir(parents=True, exist_ok=True)
            self.override_path.write_text(json.dumps(over, indent=1), encoding="utf-8")
        self.reload()
        return self.get_llm(model_id) or {}

    def _card_server(self, model_id: str) -> dict:
        """The server settings as the model's card has them (bundled, or added from Hugging Face)."""
        for path in (self.bundled, self.custom_path):
            for e in self._read(path).get("llm") or []:
                if isinstance(e, dict) and e.get("id") == model_id and isinstance(e.get("server"), dict):
                    return dict(e["server"])
        return {}

    def rename(self, model_id: str, name: str) -> dict:
        """The name the Hub shows for a chat or picture model - in chats, the model choices, Settings and on the
        phone page. The id, which apps and settings use, stays. A model the owner added keeps the name in its own
        entry; a bundled one in the overrides, where an empty name (or the card's) goes back to the card's."""
        name = " ".join(str(name or "").split())[:MAX_NAME]
        with self._lock:
            group, entry = next(((g, e) for g in RENAMABLE for e in self._data.get(g, []) if e["id"] == model_id),
                                (None, None))
            if entry is None:
                raise KeyError(model_id)
            if name and any(e["id"] != model_id and e["name"].casefold() == name.casefold()
                            for e in self._data.get(group, [])):
                raise ValueError(f"Another model is already called {name}.")
            if entry.get("custom"):
                data = self._read(self.custom_path)
                own = next((e for e in data.get(group) or [] if isinstance(e, dict) and e.get("id") == model_id), None)
                if own is None:
                    raise KeyError(model_id)
                own["name"] = name or model_id
                self._write(self.custom_path, data)
            else:
                over = self._read(self.override_path)
                slot = over.setdefault(group, {}).setdefault(model_id, {})
                if name and name != entry.get("name_card", entry["name"]):
                    slot["name"] = name
                else:
                    slot.pop("name", None)
                    if not slot:
                        del over[group][model_id]
                self._write(self.override_path, over)
        self.reload()
        return self.get(group, model_id) or {}

    def set_order(self, group: str, ids: list) -> list[dict]:
        """The owner's order for the chat models (llm) or the picture models (comfy), from Settings -> Models: the
        chat's model choices, Settings and the phone page list them so. Models it does not name come after the
        ones it does, in the catalog's order - a model added later goes last."""
        if group not in ORDERABLE:
            raise ValueError(f"only {' and '.join(ORDERABLE)} models have an order")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ValueError("ids must be a list of model ids")
        if len(set(ids)) != len(ids):
            raise ValueError("a model is named twice")
        with self._lock:
            known = {e["id"] for e in self._data.get(group, [])}
            unknown = next((i for i in ids if i not in known), None)
            if unknown is not None:
                raise KeyError(unknown)
            over = self._read(self.override_path)
            order = over.get("order") if isinstance(over.get("order"), dict) else {}
            order[group] = ids
            over["order"] = order
            self._write(self.override_path, over)
        self.reload()
        return self.entries(group)

    def add_custom(self, entry: dict, group: str = "llm") -> dict:
        """Add a language model from Hugging Face (hf.make_entry) or, with
        group "comfy", an SDXL picture model from a link (sources.make_entry)."""
        with self._lock:
            taken = {e["id"] for g in GROUPS for e in self._data.get(g, [])}
            if entry["id"] in taken:
                raise ValueError(f"There is already a model called {entry['id']}.")
            data = self._read(self.custom_path)
            data.setdefault(group, []).append({k: v for k, v in entry.items() if k != "custom"})
            self._write(self.custom_path, data)
        self.reload()
        return self.get(group, entry["id"]) or {}

    def update_custom(self, model_id: str, changes: dict) -> dict:
        """Change an added picture model's name or SDXL settings."""
        with self._lock:
            data = self._read(self.custom_path)
            entry = next((e for e in data.get("comfy") or [] if isinstance(e, dict) and e.get("id") == model_id), None)
            if entry is None:
                raise KeyError(model_id)
            entry.update({k: v for k, v in changes.items() if k in ("name", "sdxl")})
            self._write(self.custom_path, data)
        self.reload()
        return self.get("comfy", model_id) or {}

    def remove_custom(self, model_id: str) -> dict:
        """Forget an added model; returns its entry (files are the caller's)."""
        with self._lock:
            data = self._read(self.custom_path)
            gone = None
            for group in ("llm", "comfy"):
                items = data.get(group) or []
                gone = next((e for e in items if isinstance(e, dict) and e.get("id") == model_id), None)
                if gone is not None:
                    data[group] = [e for e in items if e is not gone]
                    break
            if gone is None:
                raise KeyError(model_id)
            self._write(self.custom_path, data)
            over = self._read(self.override_path)
            changed = model_id in (over.get("llm") or {})
            if changed:
                del over["llm"][model_id]
            for ids in (over.get("order") or {}).values() if isinstance(over.get("order"), dict) else ():
                if isinstance(ids, list) and model_id in ids:
                    ids.remove(model_id)
                    changed = True
            if changed:
                self._write(self.override_path, over)
        self.reload()
        return gone

    # ------------------------------------------------------------ lookups
    def entries(self, group: str) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._data.get(group, []))

    def llm_models(self) -> list[dict]:
        return self.entries("llm")

    def get(self, group: str, entry_id: str) -> dict | None:
        return next((e for e in self.entries(group) if e["id"] == entry_id), None)

    def get_llm(self, model_id: str) -> dict | None:
        return self.get("llm", model_id)

    @staticmethod
    def strength(entry: dict) -> float | None:
        """A language model's size for telling which of two is the stronger, in billions of parameters (0.105.0): its
        parameter_size ("27B", "30.7B"), else the size in its card's name or id ("qwen3.5-9b-..."); a mixture of
        experts counts as the geometric mean of all and its active ones (35B-A3B: about 10B - Qwen3.8 27B is the
        stronger of the two, as the Hub's own pair has it). None when nothing says."""
        for text in (entry.get("parameter_size"), entry.get("name_card"), entry.get("id"), entry.get("name")):
            s = str(text or "")
            m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z])", s)
            if m:
                active = re.search(r"[aA](\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z])", s[m.end():])
                total = float(m.group(1))
                return (total * float(active.group(1))) ** 0.5 if active else total
        return None

    @staticmethod
    def label(entry: dict) -> str:
        """A model's name for the model's own texts (its system prompt, the tool descriptions): the owner's name
        with the model's own after it, so hints about the model still find it - "Store hjerne (Qwen3.8 27B)"."""
        card = entry.get("name_card")
        return f"{entry['name']} ({card})" if card and card != entry["name"] else entry["name"]

    def path(self, f: dict) -> Path:
        return self.models_dir / f["dest"]

    def installed(self, entry: dict) -> bool:
        return all(self.path(f).is_file() for f in entry.get("files", []))

    def resolve(self, name: str | None, fallback: str = "") -> str | None:
        """A catalog id for a name an app sent: the id itself, an alias, either
        with an Ollama-style ':latest', or the fallback (may be '')."""
        raw = (name or "").strip()
        if not raw:
            return fallback or None
        cands = {raw, raw.lower()}
        for suffix in (":latest",):
            if raw.lower().endswith(suffix):
                cands.add(raw[: -len(suffix)])
                cands.add(raw[: -len(suffix)].lower())
        models = self.llm_models()
        for m in models:
            names = {m["id"], m["id"].lower(), *m.get("aliases", []), *(a.lower() for a in m.get("aliases", []))}
            if cands & names:
                return m["id"]
        if fallback and any(m["id"] == fallback for m in models):
            return fallback
        return None

    # ------------------------------------------------------------ starting
    def server_args(self, model_id: str, container_models_dir: str = "/models") -> list[str]:
        m = self.get_llm(model_id)
        if not m:
            raise KeyError(model_id)
        s = m["server"]
        files = m["files"]
        main = next(f for f in files if f.get("role") != "mmproj")
        args = ["-m", f"{container_models_dir}/{main['dest']}"]
        mm = next((f for f in files if f.get("role") == "mmproj"), None)
        if mm:
            args += ["--mmproj", f"{container_models_dir}/{mm['dest']}"]
        args += ["-c", str(int(s.get("ctx", 32768))), "-np", str(int(s.get("parallel", 1)))]
        if s.get("kv_unified"):
            args.append("-kvu")
            per = self.context_per_request(model_id)
            if per < int(s.get("ctx", 32768)):           # one request may not take the whole shared pool
                args += ["--kv-unified-per-slot", str(per)]
        if s.get("cache_type"):
            args += ["-ctk", str(s["cache_type"]), "-ctv", str(s["cache_type"])]
        args += ["-ngl", str(s.get("gpu_layers", "all")), "-fa", str(s.get("flash_attn", "on"))]
        args += ["--jinja", "--reasoning-format", "deepseek", "--metrics", "--no-webui",
                 "--alias", model_id]
        if s.get("cache_ram_mib") is not None:
            args += ["--cache-ram", str(int(s["cache_ram_mib"]))]
        extra = [str(a) for a in s.get("extra", [])]
        if not {"--cache-idle-slots", "--no-cache-idle-slots"} & set(extra):
            # llama-server's default: every new request moves the idle slots into the RAM prompt cache and clears
            # them from the shared KV cache, and a conversation too big for that cache is simply lost - a chat's
            # title on the other slot made its next message read 30K tokens again (chat 11). Idle slots stay on
            # the card instead, until the room is needed.
            args.append("--no-cache-idle-slots")
        table = DISK_TABLES.get(str(m.get("architecture") or "").lower())
        if table and not DISK_TABLE_FLAGS & set(extra):
            args += table
        n_moe = int(s.get("cpu_moe") or 0)
        if n_moe > 0 and not {"--n-cpu-moe", "-ncmoe", "--cpu-moe", "-cmoe"} & set(extra):
            args += ["--n-cpu-moe", str(n_moe)]
        return args + extra

    def aux_args(self, aux_id: str, container_models_dir: str = "/models") -> list[str]:
        a = self.get("aux", aux_id)
        if not a:
            raise KeyError(aux_id)
        files = a["files"]
        main = next(f for f in files if f.get("role") != "mmproj")
        args = ["-m", f"{container_models_dir}/{main['dest']}"]
        mm = next((f for f in files if f.get("role") == "mmproj"), None)
        if mm:
            args += ["--mmproj", f"{container_models_dir}/{mm['dest']}"]
        args += [str(x) for x in a.get("args", [])]
        args += ["--no-webui", "--alias", aux_id]
        return args

    def slots(self, model_id: str) -> int:
        m = self.get_llm(model_id)
        return max(1, int((m or {}).get("server", {}).get("parallel", 1)))

    def context_per_request(self, model_id: str) -> int:
        """The most one request - one chat's turn - may use: the owner's choice (Settings -> Models), else the
        model card's; never more than a slot has (the whole shared context with a unified KV cache, else a share)."""
        m = self.get_llm(model_id) or {}
        s = m.get("server", {})
        ctx = int(s.get("ctx", 32768))
        room = ctx if s.get("kv_unified") else ctx // max(1, int(s.get("parallel", 1)))
        want = int(s.get("per_request") or m.get("context_per_request") or room)
        return max(1024, min(want, room))

    def native_context(self, entry: dict) -> int | None:
        """The context the model was trained for, from its file's header (None before it is downloaded)."""
        from . import gguf
        first = next((f for f in entry.get("files") or [] if not f.get("role")), None)
        if not first or not first.get("dest"):
            return None
        path = self.models_dir / first["dest"]
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return None
        return gguf.context_length_cached(str(path), stamp)
