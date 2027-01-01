"""Configuration: the environment (fixed per machine) and runtime settings
(edited in the UI, stored in <data>/settings.json).

Environment variables come from /srv/slq-hub/.env through compose. In
development everything has a default that points at localhost and ./data.
"""
from __future__ import annotations

import copy
import ipaddress
import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("hub.config")


def _list(value: str | None) -> list[str]:
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _networks(values: list[str]) -> list[ipaddress._BaseNetwork]:
    out = []
    for v in values:
        try:
            out.append(ipaddress.ip_network(v, strict=False))
        except ValueError:
            pass
    return out


@dataclass(frozen=True)
class Env:
    data_dir: Path
    models_dir: Path
    llm_url: str                 # the llama-server supervisor
    llm_host: str                # where the llama-servers listen
    comfy_url: str
    searxng_url: str
    sandbox_url: str
    sandbox_ip: str
    internal_token: str
    secret_key: str
    public_url: str
    trusted_proxies: tuple[str, ...]
    lan_networks: tuple = field(default_factory=tuple)
    admin_user: str = "admin"
    admin_password_hash: str = ""
    version: str = "dev"
    static_dir: Path | None = None
    lan_host: str = ""                 # the VM's LAN address, for "how to connect" in the UI
    ui_port: int = 8080                # published ports on the VM
    ollama_port: int = 11434
    comfy_files: Path | None = None    # ComfyUI's input/ and output/ (mounted), to delete people's pictures there
    speech_url: str = "http://127.0.0.1:7100"   # the speech service (text to speech on the CPU)
    speech_models: str = "/models"     # the models folder as the speech service sees it
    trainer_url: str = "http://trainer:7300"    # the LoRA trainer (0.50.0; compose profile "training")
    trainer_root: str = "/training"    # data/training as the trainer sees it
    dialogue_url: str = "http://dialogue:7400"            # Talk with Haru (0.131.0): the dialogue container's supervisor
    dialogue_ws: str = "ws://dialogue:7401/v1/dialogue"   # ... and speech.cpp's conversations there

    @property
    def db_path(self) -> Path:
        return self.data_dir / "hub.db"

    @property
    def workspace_dir(self) -> Path:
        """The Hub's view of the shared workspace (projects and chat folders)."""
        return self.data_dir / "workspace"

    @property
    def comfy_log(self) -> Path:
        """ComfyUI's output as its container writes it (services/comfyui/logpump.py, 0.77.0)."""
        return self.data_dir / "logs" / "comfyui" / "comfyui.log"

    sandbox_workspace: str = "/workspace"   # the sandbox's view of the same folder
    sandbox_git: str = "/hub-git"           # data/git as the sandbox sees it, read-only (0.81.0)

    @property
    def git_dir(self) -> Path:
        """The Hub's own copies of git repositories (0.81.0, app/agent/gitserver.py): only the Hub writes them."""
        return self.data_dir / "git"


def _read_version() -> str:
    for p in (Path(__file__).resolve().parents[1] / "VERSION",
              Path(__file__).resolve().parents[2] / "VERSION"):
        try:
            return p.read_text().strip()
        except OSError:
            continue
    return "dev"


def load_env() -> Env:
    e = os.environ
    data = Path(e.get("HUB_DATA_DIR") or (Path.cwd() / "data")).resolve()
    static = None
    for p in (Path(e.get("HUB_STATIC_DIR", "")) if e.get("HUB_STATIC_DIR") else None,
              Path(__file__).resolve().parents[1] / "static",
              Path(__file__).resolve().parents[2] / "frontend" / "dist"):
        if p and (p / "index.html").is_file():
            static = p
            break
    return Env(
        data_dir=data,
        models_dir=Path(e.get("HUB_MODELS_DIR") or (data.parent / "models")).resolve(),
        llm_url=e.get("HUB_LLM_URL", "http://127.0.0.1:9000").rstrip("/"),
        llm_host=e.get("HUB_LLM_HOST", "127.0.0.1"),
        comfy_url=e.get("HUB_COMFY_URL", "http://127.0.0.1:8188").rstrip("/"),
        searxng_url=e.get("HUB_SEARXNG_URL", "http://127.0.0.1:8888").rstrip("/"),
        sandbox_url=e.get("HUB_SANDBOX_URL", "http://127.0.0.1:7000").rstrip("/"),
        sandbox_ip=e.get("HUB_SANDBOX_IP", "172.31.250.20"),
        internal_token=e.get("HUB_INTERNAL_TOKEN", ""),
        secret_key=e.get("HUB_SECRET_KEY", "dev-secret"),
        public_url=e.get("HUB_PUBLIC_URL", ""),
        trusted_proxies=tuple(_list(e.get("HUB_TRUSTED_PROXIES"))),
        lan_networks=tuple(_networks(_list(e.get(
            "HUB_LAN_CIDRS", "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8")))),
        admin_user=e.get("HUB_ADMIN_USER", "admin"),
        admin_password_hash=e.get("HUB_ADMIN_PASSWORD_HASH", ""),
        version=_read_version(),
        static_dir=static,
        lan_host=e.get("HUB_LAN_HOST", ""),
        ui_port=int(e.get("HUB_PORT") or 8080),
        ollama_port=int(e.get("HUB_OLLAMA_PORT") or 11434),
        comfy_files=Path(e["HUB_COMFY_FILES"]) if e.get("HUB_COMFY_FILES") else None,
        speech_url=e.get("HUB_SPEECH_URL", "http://127.0.0.1:7100").rstrip("/"),
        speech_models=e.get("HUB_SPEECH_MODELS", "/models").rstrip("/") or "/models",
        trainer_url=e.get("HUB_TRAINER_URL", "http://trainer:7300").rstrip("/"),
        trainer_root=e.get("HUB_TRAINER_ROOT", "/training").rstrip("/") or "/training",
        dialogue_url=e.get("HUB_DIALOGUE_URL", "http://dialogue:7400").rstrip("/"),
        dialogue_ws=e.get("HUB_DIALOGUE_WS", "ws://dialogue:7401/v1/dialogue"),
    )


# ---------------------------------------------------------------- runtime settings

DEFAULTS: dict = {
    "models": {
        "default": "qwen3.8-27b",          # web chats and the agent
        "fallback_alias": "qwen3.8-27b",   # unknown model names from apps map here ("" = refuse)
        "preload": True,                   # load the default model when the Hub starts
    },
    "queue": {
        "affinity_window_s": 20,           # how long a waiting job lets same-model work go first
        "aging_s": 120,                    # every N seconds of waiting raises a job one priority level
        "max_wait_s": 1800,                # an API request waits at most this long for its turn
    },
    "api": {
        "cors_origins": [],                # browser apps allowed to call the model API
        "allow_external": False,           # model API through the proxy (from outside the LAN)
    },
    "agent": {
        "max_steps": 60,
        "compact_at": 0.75,                # share of the model's context
        "level_chats": "quick",            # effort in plain chats (0.38.0): quick | think | extra (extra: + review)
        "level_projects": "extra",         # and in projects; a project or a chat can choose its own
        "effort": "medium",
        "thinking_budget": 8000,           # most thinking tokens in one model step (0 = no limit): then it acts
        "tool_output_chars": 12000,
        "user_name": "",                   # how the assistant calls the user ("" = the admin user name)
        "escalate_to": "qwen3.8-27b",      # a stuck turn goes on with this model ("" = it answers with what it has)
        "review_model": "",                # "" = the hand-over model above (else the same), "same", or a model id
        "review_minutes": 15,              # the review's time: then it is asked for its report (0 = only its steps)
        "check_media": "2",                # Extra (0.71.0): pictures and videos checked; a picture with a serious
                                           # mistake made again up to this often ("0": only checked, "off": not)
        "notes_file": True,                # NOTES.md in the working folder: written, reminded of, read first (0.31.0)
    },
    "cloud": {
        "provider": "anthropic",           # anthropic | openai (any OpenAI-compatible endpoint)
        "api_key": "",
        "model": "claude-sonnet-5-5",
        "base_url": "",                    # OpenAI-compatible base URL (DeepSeek, OpenRouter, ...)
        "max_tokens": 16000,
    },
    "instagram": {                         # 0.76.0: the owner's Meta app, which posts personas' posts (instagram.py)
        "app_id": "",                      # its app ID (Unified login) - or its Instagram app ID (Instagram login)
        "app_secret": "",                  # the matching secret (masked, in no export)
        "config_id": "",                   # 0.76.1: Unified login's configuration ID ("": Instagram login)
    },
    "git": {                               # 0.81.0/0.82.0: the assistant's git server (app/agent/gitserver.py)
        "server": "github",                # github | forgejo
        "url": "",                         # Forgejo's address as the Hub reaches it (https://git.example.com)
        "token": "",                       # its access token (only the repositories it may work on)
        "admin_token": "",                 # 0.83.0, Forgejo: an administrator's write:admin token, for Settings'
    },                                     # users list alone - never the assistant's
    "tokens": {                            # sign-ins for model downloads (0.64.0, app/tokens.py); "" = .env's, if any
        "huggingface": "",                 # a read token: gated models (FLUX.2 klein 9B, its uncensored encoder)
        "civitai": "",                     # an API key: Civitai files that want a signed-in user
    },
    "web": {
        "access": "allow",                 # allow | ask: internet for the assistant - ask first: web search, pages
                                           # and code that goes online wait for the user's answer
        "search_results": 8,
        "fetch_max_chars": 30000,
        "blocked_cidrs": [],               # extra ranges web_fetch refuses (private ranges always are)
    },
    "sandbox": {
        "timeout_s": 120,
        "max_timeout_s": 1800,
    },
    "images": {
        "model": "qwen-image-2.1",
        "steps": 25,
        "turbo_steps": 8,
        "klein_steps": 4,                  # FLUX.2 klein's new pictures (0.68.0); 8 by default in 0.68.0-0.69.0,
                                           # back to its own 4 in 0.69.1: 8 did not help on Søren's card
        "klein_base_steps": 20,            # klein 9B base (0.80.0): ComfyUI's template has 20
        "enhance_prompts": True,           # ERNIE-Image: let its own prompt enhancer expand the prompt
        "cfg": 1.0,
        "default_size": 1024,
    },
    "sound": {                             # "" = the first downloaded one (Settings -> Models order)
        "music_model": "",
        "sound_model": "",
        "speech_model_da": "",             # Danish speech
        "speech_model": "",                # every other language
        "hear_model": "",                  # 0.130.0: Talk's ear (English speech recognition)
        "talk_model": "",                  # 0.130.0: Talk's voice
    },
    "video": {                             # "" = the first downloaded one that can (Settings -> Models order)
        "t2v_model": "",                   # from a description
        "i2v_model": "",                   # from a picture (and from a first and a last picture, when it can)
    },
    "libraries": {
        "page_images": "cpu",              # cpu | gpu | off: embed page images for visual search (gpu = fast,
                                           # but it unloads the chat model while indexing)
        "results": 6,                      # hits per library_search
        "images_in_results": 2,            # page images shown to the model with the hits
        "rerank": True,
    },
    "mcp": {
        "servers": [],                     # [{name, transport: http|stdio, url|command, headers, enabled}]
    },
    "costs": {                             # 0.24.0: what the card's energy costs (Settings -> Usage)
        "price_per_kwh": 3.0,              # kr per kWh, a fixed price
        "other_watts": 0,                  # the rest of the PC while the card works (the card's reading is its own)
    },
}


class Settings:
    """settings.json with defaults merged in. Writes are whole-file and atomic; callers change one section at a time
    through update().

    A settings.json that cannot be read - a slip in an edit by hand, a file cut off by a power cut - is not the same as
    none (0.133.0): it is set aside under a name that says when, the last one that could be read (GOOD, kept at every
    change) takes its place, and `problem` tells the owner (housekeeping.notices). Until then the Hub started with its
    defaults without a word, and the next change saved them over the file: the sign-ins, the models' choices and the
    MCP servers were gone."""

    GOOD = "settings.last-good.json"

    def __init__(self, path: Path):
        self.path = path
        self.problem = ""
        self._lock = threading.Lock()
        self._data = self._load()

    @staticmethod
    def _parse(raw: bytes) -> dict:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not the Hub's settings")
        return data

    def _read(self) -> dict:
        good = self.path.with_name(self.GOOD)
        try:
            raw = self.path.read_bytes()
            stored = self._parse(raw)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            return self._instead(good, exc)
        try:
            if not good.is_file() or good.read_bytes() != raw:     # edited by hand, and right
                self._write(good, raw)
        except OSError as exc:
            log.warning("could not keep a copy of settings.json: %s", exc)
        return stored

    def _instead(self, good: Path, exc: Exception) -> dict:
        """What the Hub starts with when settings.json cannot be read."""
        aside = self.path.with_name(time.strftime("settings.damaged-%Y%m%d-%H%M%S.json"))
        try:
            os.replace(self.path, aside)
            kept = f"The damaged file is kept beside it as {aside.name}."
        except OSError as err:
            kept = f"It could not be set aside ({err}): the next change in Settings replaces it."
        try:
            raw = good.read_bytes()
            stored = self._parse(raw)
            saved = time.strftime("%Y-%m-%d %H:%M", time.localtime(good.stat().st_mtime))
            uses = f"The Hub uses the settings as they were saved {saved}."
            self._write(self.path, raw)
        except (OSError, ValueError):
            stored = {}
            uses = "There was no earlier copy, so the Hub started with its default settings: choose them again."
        self.problem = f"{self.path.name} could not be read ({exc}). {uses} {kept}"
        log.error("settings: %s", self.problem)
        return stored

    def _load(self) -> dict:
        merged = copy.deepcopy(DEFAULTS)
        for section, values in self._read().items():
            if isinstance(values, dict) and isinstance(merged.get(section), dict):
                # a setting a newer version removed is dropped: the UI sends back what it was given, and
                # update() refuses keys it does not know (sound.speech_speed, gone in 0.13.4)
                merged[section].update({k: v for k, v in values.items() if k in DEFAULTS[section]})
            else:
                merged[section] = values
        return merged

    @staticmethod
    def _write(path: Path, raw: bytes) -> None:
        """Whole or not at all, also over a power cut - and for the Hub alone: it holds the sign-ins."""
        tmp = path.with_suffix(".tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)                       # one left from before 0.133.0 keeps its own
        os.replace(tmp, path)

    def get(self, section: str, key: str | None = None, default=None):
        with self._lock:
            sec = self._data.get(section, {})
            if key is None:
                return copy.deepcopy(sec)
            return copy.deepcopy(sec.get(key, default)) if isinstance(sec, dict) else default

    def all(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def update(self, section: str, values: dict) -> dict:
        with self._lock:
            data = copy.deepcopy(self._data)       # changed here too once it is saved, not before: a full disk
            cur = data.setdefault(section, {})
            if not isinstance(cur, dict):
                cur = data[section] = {}
            for k, v in values.items():
                if section in DEFAULTS and k not in DEFAULTS[section]:
                    raise KeyError(f"unknown setting {section}.{k}")
                cur[k] = v
            raw = json.dumps(data, indent=1).encode("utf-8")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._write(self.path, raw)
            self._data = data
            try:
                self._write(self.path.with_name(self.GOOD), raw)
            except OSError as exc:
                log.warning("could not keep a copy of settings.json: %s", exc)
            return copy.deepcopy(cur)
