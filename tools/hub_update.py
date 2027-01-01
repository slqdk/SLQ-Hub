#!/usr/bin/env python3
"""Update SLQ Hub on its VM, with a backup and a way back.

Ported from SLQ Companion's tools/slq_container.py (2.66.0), for several
services. Run on the VM as root, from the clone (normally through update.sh):

    sudo bash update.sh                  pull, build, wait until nobody uses the Hub, back up, restart, check
    sudo bash update.sh --yes            the same without the question (cron)
    sudo bash update.sh --now            do not wait: stop the Hub right after the build
    sudo bash update.sh --force          rebuild and restart even with nothing new
    sudo bash update.sh --here           wait and install in this window, not in the background
    sudo bash update.sh cancel           stop an update that builds or waits
    sudo bash update.sh status           version, containers, health, firewall, backups
    sudo bash update.sh backups          list the backups
    sudo bash update.sh backup           make one now, while the Hub runs (kept until you delete it)
    sudo bash update.sh rollback [name]  back to a backup (code + images + data); without a name the newest from an
                                         update
    sudo bash update.sh firewall         install this version's firewall and apply it

`status`, `firewall` and an update try each model container's way out (a
connection to 1.1.1.1:443 from inside it): with the firewall's rules, none.
    sudo bash update.sh compose <args>   docker compose with the right files

What `update` does, in an order that keeps the running Hub safe as long as
possible:

  1. Checks the clone is clean and docker compose works. Fetches; nothing
     new -> nothing happens.
  2. Shows the new commits and version, and asks.
  3. Tags the running images `:rollback`, fast-forwards, and BUILDS the new
     images while the old ones keep serving. A failed build puts the code
     back - nothing was stopped. When the fast-forward changed the updater
     itself, the new updater does the rest (from the build on): what it
     changed applies to this update, not only the next one.
  4. Waits until nobody uses the Hub (0.26.0): it asks the running Hub
     (/hub/api/internal/busy, with the internal token) whether a chat, a
     person's chat, a picture, a video, a test run, a library or a download is
     going, and goes on once the Hub has had nothing to do for --quiet seconds
     (60). Started in a terminal, the waiting and installing run in a session
     of their own - right after the build, or before it when the new updater
     took over - and the terminal shows their log (/srv/slq-hub/update.log):
     Ctrl+C or closing the window does not stop them. `update.sh cancel`
     stops an update that still builds or waits, and so does anything that
     goes wrong before the install: the code and the images' tags go back. A
     Hub older than 0.26.0 cannot say: the card's own load (gpu_busy_percent)
     decides. --now skips the wait; --here keeps it all in the window.
  5. Stops everything and backs up /srv/slq-hub/data (not the models, which
     can be downloaded again) to <backups>/<time>_<version>.tar.gz + .json.
     Between updates a timer makes one every night while the Hub runs
     (0.133.0: <time>_<version>-daily, HUB_BACKUP_DAILY in .env says how many
     are kept; 0 turns it off).
  6. Starts the new version and waits until /hub/api/health answers.
  7. Healthy -> the VM's firewall script is brought up to this version and
     applied, and old backups beyond --keep are deleted. Not healthy within
     --timeout -> the log is shown and everything is put back: old code,
     old images, and the data from step 5.

Settings live in /srv/slq-hub/.env; compose changes in
/srv/slq-hub/docker-compose.override.yml - the clone stays clean, so
updates are fast-forwards. Standard library only.
"""
from __future__ import annotations

import argparse
import errno
import gzip
import http.client
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
HUB_ROOT = Path(os.environ.get("HUB_ROOT", "/srv/slq-hub"))
ENV_FILE = HUB_ROOT / ".env"
COMPOSE = ROOT / "deploy" / "docker-compose.yml"
OVERRIDE = HUB_ROOT / "docker-compose.override.yml"
PROJECT = "slq-hub"
BUILT = ("hub", "llm", "comfyui", "sandbox", "speech", "trainer",  # services with their own image (trainer: optional)
         "dialogue")
# SearXNG is not built here: every update pulls its newest image, as its authors ask - the search engines it reads change
# all the time. The image before is kept like the built ones (0.133.1), for when the newest does not answer.
SEARCH = "searxng"
KEPT = (*BUILT, SEARCH)
# Folders the services mount, made (owned by uid 1000, the containers' user) before they start: Docker would
# create a missing one as root, and the Hub could not download into it.
FOLDERS = ("data", "models/llm", "models/comfy", "models/speech", "comfy/input", "comfy/output", "comfy/user",
           "windows/storage", "windows/oem", "windows/shared", "data/training", "models/hf", "models/comfy/checkpoints",
           "data/logs/comfyui",   # ComfyUI's log (0.77.0), written by its container, read by the Hub
           "data/git",            # the Hub's copies of GitHub repositories (0.81.0), the sandbox's /hub-git
           "models/speechcpp")    # Talk with Haru (0.131.0): speech.cpp's model folder, the dialogue container's
# Folders whose files must all be the Hub's (uid 1000), so that Settings -> Models can delete them: tools/haru-test.sh
# (0.130.6) fetched Haru-4B into models/speechcpp as root, and the Hub now keeps it there (0.131.0).
OWNED = ("models/speechcpp",)
KEEP = 3
KEEP_DAILY = 3            # of the nightly backups (HUB_BACKUP_DAILY in .env; 0: none are made)
DAILY, BY_HAND, SAFETY = "-daily", "-by-hand", "-before-rollback"     # the endings of backups no update made
TIMEOUT = 300
# 2026-11-05: the build and the backup, as root, wrote into the 5% of the disk ext4 keeps for root. The Hub, which is uid
# 1000, had 0 bytes left: "sqlite3.OperationalError: disk I/O error" for the new version and for the old one put back.
MIN_FREE = 6 * 1024 ** 3   # of the disk, for a user who is not root, when the Hub is stopped: a backup, and room to run
WATCH = float(os.environ.get("HUB_UPDATE_WATCH", "2"))    # seconds between looks at the disk while building (0.83.1)
POLL = float(os.environ.get("HUB_UPDATE_POLL", "3"))
QUIET = 10                # seconds the Hub must have had nothing to do before an update stops it (0.26.0: 60;
                          # 0.117.0: 10 - Søren: "10 sekunder er nok". The busy question already names every
                          # job, chat, upload, download and training, so the wait only bridges the gaps between)
CHECK = float(os.environ.get("HUB_UPDATE_CHECK", "5"))
BUSY_PERCENT = 10         # a Hub older than 0.26.0 cannot say what it does: the card's own load decides
# Left out of the backups: logs, and what is downloaded or built again by itself - the sandbox's NuGet packages
# and caches, and .NET build output (.hub/dotnet) in any working folder (0.15.1).
RESTORING, REPLACED = ".restoring", ".replaced"       # in data/, while a backup takes its place (restore_data)
BACKUP_EXCLUDE = ("./logs", "./sandbox-home/.nuget", "./sandbox-home/.local/share/NuGet",
                  "./git",    # 0.81.0: copies of GitHub repositories - fetched again, and kept by a restore
                  f"./{RESTORING}", f"./{REPLACED}")
BACKUP_EXCLUDE_ANYWHERE = ("/.hub/dotnet",)
# LoRA trainings (0.53.0): a run's checkpoints and samples (output/) and ai-toolkit's caches beside its pictures
# (images/_latent_cache, _t_e_cache) - gigabytes ai-toolkit makes again; with them a backup was 10.3 GB and took the
# Hub away for ten minutes (2026-10-30). The pictures, captions and run.json are backed up; a restore leaves the
# trainings' folders as they are and puts those back over them, so it never deletes checkpoints.
BACKUP_EXCLUDE_RE = re.compile(r"^\./training/[^/]+/(output|images/_[^/]+)(/|$)")
RESTORE_KEEP = {"logs", "training", "git"}   # git (0.81.0): not in the backups, and the working copies' origin


class Stop(Exception):
    """A refusal with a reason the user can act on."""


class LowDisk(Exception):
    """A build stopped because the Hub had less than MIN_FREE of the disk left (0.83.1)."""

    def __init__(self, free: int):
        super().__init__(f"{free} bytes left")
        self.free = free


class Out:
    def __init__(self) -> None:
        self.tty = sys.stdout.isatty()

    def _c(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.tty else text

    def say(self, text: str = "") -> None:
        try:
            print(text, flush=True)
        except OSError:              # the window was closed (--here): the update goes on without it
            pass

    def head(self, text: str) -> None:
        self.say(self._c(text, "36;1"))

    def ok(self, text: str) -> None:
        self.say(self._c("  [OK]   ", "32") + text)

    def warn(self, text: str) -> None:
        self.say(self._c("  [WARN] ", "33") + text)

    def bad(self, text: str) -> None:
        self.say(self._c("  [FAIL] ", "31") + text)

    def info(self, text: str) -> None:
        self.say("         " + text)


out = Out()


# ---------------------------------------------------------------- helpers

def read_env(path: Path | None = None) -> dict[str, str]:
    env: dict[str, str] = {}
    path = path or ENV_FILE
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def stamp(now: datetime | None = None) -> str:
    return (now or datetime.now()).strftime("%Y-%m-%d_%H%M%S")


def backup_name(version: str, now: datetime | None = None) -> str:
    safe = "".join(ch if ch.isalnum() or ch in ".-" else "_" for ch in version)
    return f"{stamp(now)}_{safe}"


def backups_to_delete(names: list[str], keep: int = KEEP) -> list[str]:
    """Oldest first. Names start with a timestamp, so lexical = chronological."""
    return sorted(sorted(names, reverse=True)[keep:])


def health_verdict(state: str, answered: bool, restarts_seen: int) -> str:
    if answered and state == "running":
        return "ok"
    if state in ("exited", "dead"):
        return "failed"
    if restarts_seen >= 3:
        return "failed"
    return "wait"


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def run(cmd: list[str], capture: bool = True, check: bool = False,
        watch: bool = False) -> subprocess.CompletedProcess:
    if watch:                                          # a build: its output shown, the disk watched (0.83.1)
        r = subprocess.CompletedProcess(cmd, watched(cmd), "", "")
    else:
        r = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=capture, errors="replace")
    if check and r.returncode != 0:
        raise Stop(f"{' '.join(cmd[:4])} ... failed:\n         "
                   + ((r.stderr or r.stdout or "").strip()[-800:] if capture else "see above"))
    return r


def watched(cmd: list[str]) -> int:
    """Run a build with its output shown, and stop it when the Hub's disk runs low (0.83.1). On 2026-11-25 pip filled
    the disk to its last byte, building ComfyUI's PyTorch anew while the Hub ran beside it - and on 2026-11-05 a
    full disk kept the Hub from starting at all. Raises LowDisk once less than MIN_FREE is left for the Hub; a
    Ctrl+C or `cancel` ends the build as subprocess.run would."""
    child = subprocess.Popen(cmd, cwd=str(ROOT))
    try:
        while True:
            try:
                return child.wait(timeout=WATCH)
            except subprocess.TimeoutExpired:
                pass
            try:
                free = free_space()
            except OSError:                            # cannot tell: let the build go on
                continue
            if free < MIN_FREE:
                child.terminate()                      # compose cancels the build; BuildKit drops the step's files
                try:
                    child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                raise LowDisk(free)
    except BaseException:
        if child.poll() is None:
            child.kill()
            child.wait()
        raise


def git(*args: str) -> subprocess.CompletedProcess:
    return run(["git", *args])


def compose_args() -> list[str]:
    args = ["docker", "compose", "-p", PROJECT, "--env-file", str(ENV_FILE), "-f", str(COMPOSE)]
    if OVERRIDE.is_file():
        args += ["-f", str(OVERRIDE)]
    return args


def compose(*args: str, capture: bool = True, check: bool = False,
            watch: bool = False) -> subprocess.CompletedProcess:
    return run([*compose_args(), *args], capture=capture, check=check, watch=watch)


# ---------------------------------------------------------------- which images an update builds (0.83.1)

def build_block(text: str, service: str) -> list[str]:
    """The lines of `service`'s build: section in a compose file, without comments ([] when it has none). The file
    is the Hub's own, two spaces a level."""
    found: list[str] = []
    in_services = in_service = in_build = False
    for raw in text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw.rstrip())
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_services, in_service, in_build = stripped == "services:", False, False
        elif in_services and indent == 2:
            in_service, in_build = stripped == f"{service}:", False
        elif in_service and indent == 4:
            in_build = stripped.split(":", 1)[0] == "build"
            if in_build:
                found.append(stripped)
        elif in_service and in_build and indent > 4:
            found.append(stripped)
    return found


def build_paths(block: list[str]) -> list[str] | None:
    """The repository paths an image is built from: its build context (relative to deploy/, where the compose file
    is) and the Dockerfile it names. None when they cannot be told from the section."""
    def value(key: str) -> str:
        for line in block:
            if line.startswith(f"{key}:"):
                return line.split(":", 1)[1].strip().strip("'\"")
        return ""
    context = value("context") or value("build")      # build: ../services/x is the short form
    if not context or "$" in context:
        return None
    root = ROOT.resolve()
    base = (COMPOSE.parent / context).resolve()
    try:
        paths = [base.relative_to(root).as_posix()]
        dockerfile = value("dockerfile")
        if dockerfile:
            paths.append((base / dockerfile).resolve().relative_to(root).as_posix())
    except ValueError:                                 # outside the repository: git cannot tell
        return None
    return paths


def to_build(old: str) -> tuple[list[str], list[str]] | None:
    """The services whose image an update builds (0.83.1), and those it keeps: built are the ones whose build
    context, or build: section in the compose file, changed since `old` - the commit the running images were built
    from - and any without an image. The others keep theirs. On 2026-11-25 Docker had lost its build cache, so an
    update that changed only the Hub's and the sandbox's images built ComfyUI's and the trainer's anew as well:
    PyTorch from scratch, tens of gigabytes beside the old images (the disk ran full), and newer versions of whatever
    their Dockerfiles do not pin. None: build them all, as before 0.83.1 - the list could not be made."""
    services = compose("config", "--services")
    shown = git("show", f"{old}:deploy/docker-compose.yml")
    try:
        now = COMPOSE.read_text(encoding="utf-8")
    except OSError:
        return None
    if services.returncode != 0 or not services.stdout.strip() or shown.returncode != 0:
        return None
    todo, kept = [], []
    order = {svc: i for i, svc in enumerate(BUILT)}
    # the services the profiles in .env turn on, as `build` builds them; in the order of BUILT (compose's varies)
    for svc in sorted(services.stdout.split(), key=lambda svc: (order.get(svc, len(order)), svc)):
        block = build_block(now, svc)
        if not block:                                  # an image from a registry (searxng, windows)
            continue
        paths = build_paths(block)
        if (paths is None or block != build_block(shown.stdout, svc) or image_id(svc, "latest") is None
                or git("diff", "--quiet", old, "HEAD", "--", *paths).returncode != 0):
            todo.append(svc)
        else:
            kept.append(svc)
    return todo, kept


def build_images(state: dict) -> int:
    """Build what this update needs, the disk watched; the exit code. --force with nothing new builds them all."""
    plan = None if state.get("build_all") else to_build(state["old"])
    if plan is None:
        return compose("build", capture=False, watch=True).returncode
    todo, kept = plan
    if kept:
        out.info(f"Unchanged since {state.get('old_version') or 'the running version'}, kept as they are: "
                 f"{', '.join(kept)}")
    if not todo:
        out.info("No image to build.")
        return 0
    out.info(f"Building: {', '.join(todo)}")
    return compose("build", *todo, capture=False, watch=True).returncode


def backup_dir() -> Path:
    env = read_env()
    return Path(os.environ.get("HUB_BACKUP_DIR") or env.get("HUB_BACKUP_DIR")
                or (HUB_ROOT / "backups")).resolve()


def read_version_at(ref: str = "HEAD") -> str:
    r = git("show", f"{ref}:VERSION")
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "unknown"


def failed_file() -> Path:
    return backup_dir() / "last-failed.json"


def last_failed() -> dict:
    try:
        return json.loads(failed_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def list_backups(where: Path) -> list[dict]:
    items = []
    for meta in sorted(where.glob("*.json"), reverse=True):
        tar = where / (meta.stem + ".tar.gz")
        if not tar.is_file():
            continue
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info = {}
        info.update(name=meta.stem, size=tar.stat().st_size)
        items.append(info)
    return items


def kind(name: str) -> str:
    """Which sort of backup it is, by its name: "update", "daily", "by hand" or "before a rollback"."""
    return next((words for end, words in ((DAILY, "daily"), (BY_HAND, "by hand"), (SAFETY, "before a rollback"))
                 if name.endswith(end)), "update")


def keep_daily() -> int:
    try:
        return max(0, int(read_env().get("HUB_BACKUP_DAILY") or KEEP_DAILY))
    except ValueError:
        return KEEP_DAILY


def same_disk(where: Path | None = None) -> bool:
    """Whether the backups are on the disk the data is on - lost with it, when that disk is."""
    where = where or backup_dir()
    while not where.exists() and where != where.parent:
        where = where.parent
    try:
        return os.stat(where).st_dev == os.stat(HUB_ROOT / "data").st_dev
    except OSError:
        return True


def zoned(created: str | None) -> str | None:
    """A backup's time as its .json has it (this machine's clock), with the zone: the Hub's container may be in
    another."""
    try:
        return datetime.fromisoformat(created).astimezone().isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return None


def note_backups(problem: str = "") -> None:
    """Leaves word for the Hub, which does not see the backups' folder: Settings -> System shows it. Best effort."""
    data = HUB_ROOT / "data"
    where = backup_dir()
    note = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "dir": str(where),
            "same_disk": same_disk(where), "keep_daily": keep_daily(), "problem": problem,
            "backups": [{"name": b["name"], "kind": kind(b["name"]), "version": b.get("version"), "size": b["size"],
                         "created": zoned(b.get("created"))} for b in list_backups(where)][:30]}
    try:
        tmp = data / "backups.json.tmp"
        tmp.write_text(json.dumps(note, indent=1), encoding="utf-8")
        owner = data.stat()
        os.chown(tmp, owner.st_uid, owner.st_gid)
        os.replace(tmp, data / "backups.json")
    except OSError:
        pass


# ---------------------------------------------------------------- steps

def preflight(need_clean: bool = True) -> str:
    if os.geteuid() != 0:
        raise Stop("run it as root:  sudo bash update.sh")
    for tool in ("git", "docker"):
        if shutil.which(tool) is None:
            raise Stop(f"{tool} is not installed. Run install.sh first.")
    if run(["docker", "compose", "version"]).returncode != 0:
        raise Stop("docker compose is not available - run install.sh first.")
    if not ENV_FILE.is_file():
        raise Stop(f"{ENV_FILE} does not exist - run install.sh first.")
    if not (ROOT / ".git").is_dir():
        raise Stop(f"{ROOT} is not a git clone.")
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if need_clean:
        dirty = [l for l in git("status", "--porcelain", "--untracked-files=no").stdout.splitlines()
                 if l.strip()]
        if dirty:
            out.warn("Files in the clone have been changed by hand:")
            for l in dirty:
                out.info(l)
            raise Stop(f"put machine settings in {ENV_FILE} and compose changes in {OVERRIDE}, "
                       "undo the edits (git checkout -- <file>), then update again.")
    return branch


def image_ref(service: str, tag: str) -> str:
    if service == SEARCH and tag == "latest":
        return f"docker.io/searxng/searxng:{read_env().get('SEARXNG_TAG') or 'latest'}"
    return f"slq-hub-{service}:{tag}"


def image_id(service: str, tag: str) -> str | None:
    r = run(["docker", "image", "inspect", image_ref(service, tag), "--format", "{{.Id}}"])
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def tag_images(src: str, dst: str) -> dict[str, str | None]:
    """Tag every image that is kept src -> dst; returns service -> image id (None = none)."""
    ids = {}
    for svc in KEPT:
        iid = image_id(svc, src)
        ids[svc] = iid
        if iid:
            run(["docker", "tag", image_ref(svc, src), image_ref(svc, dst)], check=True)
    return ids


def container_id(service: str = "hub") -> str | None:
    r = compose("ps", "-a", "-q", service)
    return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None


def container_state(service: str = "hub") -> str:
    cid = container_id(service)
    if not cid:
        return "missing"
    r = run(["docker", "inspect", "--format", "{{.State.Status}}", cid])
    return (r.stdout.strip() or "missing") if r.returncode == 0 else "missing"


def health_url() -> str:
    port = read_env().get("HUB_PORT") or "8080"
    return f"http://127.0.0.1:{port}/hub/api/health"


def answers() -> bool:
    try:
        with urllib.request.urlopen(health_url(), timeout=5) as r:
            return r.status == 200
    except OSError:
        return False


def wait_healthy(timeout: float) -> bool:
    start, restarting = time.monotonic(), 0
    out.info(f"Waiting for the Hub to answer (up to {int(timeout)} s)...")
    while time.monotonic() - start < timeout:
        state = container_state()
        restarting = restarting + 1 if state == "restarting" else 0
        verdict = health_verdict(state, state == "running" and answers(), restarting)
        if verdict == "ok":
            out.ok(f"The Hub answers ({int(time.monotonic() - start)} s)")
            return True
        if verdict == "failed":
            out.bad(f"The hub container is {state}.")
            return False
        time.sleep(POLL)
    out.bad(f"No answer within {int(timeout)} s.")
    return False


SEARCH_PROBE = ("import os, urllib.request\n"
                "url = os.environ.get('HUB_SEARXNG_URL', 'http://searxng:8080')\n"
                "urllib.request.urlopen(url + '/healthz', timeout=5)")


def check_search(timeout: float = 90) -> None:
    """Whether the SearXNG that came with this update answers the Hub. One that does not (its settings change now and
    then) gives way to the image from before, so the Hub keeps its web search."""
    end = time.monotonic() + timeout
    while compose("exec", "-T", "hub", "python", "-c", SEARCH_PROBE).returncode != 0:
        if time.monotonic() > end:
            break
        time.sleep(POLL)
    else:
        return
    before = image_id(SEARCH, "rollback")
    if not before or before == image_id(SEARCH, "latest"):
        out.warn("Search  : SearXNG does not answer - see: sudo bash update.sh compose logs searxng")
        return
    run(["docker", "tag", before, image_ref(SEARCH, "latest")], check=True)
    compose("up", "-d", SEARCH)
    out.warn("Search  : the newest SearXNG does not answer, so the one from before is back")


def show_log(lines: int = 40) -> None:
    r = compose("logs", "--no-color", "--tail", str(lines), "hub")
    text = (r.stdout or "") + (r.stderr or "")
    if text.strip():
        out.say("  ---- hub log (last lines) ----")
        for l in text.rstrip().splitlines()[-lines:]:
            out.say("  | " + l)
        out.say("  ------------------------------")


# ---------------------------------------------------------------- waiting until nobody uses the Hub (0.26.0)

class Cancelled(Exception):
    """`update.sh cancel`, a closed terminal or Ctrl+C while the update waited for the card."""


def busy_url() -> str:
    port = read_env().get("HUB_PORT") or "8080"
    return f"http://127.0.0.1:{port}/hub/api/internal/busy"


def card_load(drm: str = "/sys/class/drm") -> int | None:
    """The card's own load in percent (amdgpu's gpu_busy_percent; the busiest card), None without one."""
    best = None
    for p in Path(drm).glob("card*/device/gpu_busy_percent"):
        try:
            v = int(p.read_text().strip())
        except (OSError, ValueError):
            continue
        best = v if best is None else max(best, v)
    return best


_noted: set[str] = set()


def note_once(text: str) -> None:
    if text not in _noted:
        _noted.add(text)
        out.warn(text)


def hub_busy() -> tuple[bool, list[str]]:
    """(busy, what is going on), as the running Hub says (0.26.0 on). A Hub that does not say - older, refusing,
    not answering or cut off while it restarts - leaves it to the card's own load."""
    req = urllib.request.Request(busy_url(), headers={"X-Internal-Token": read_env().get("HUB_INTERNAL_TOKEN", "")})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        why = [str(w) for w in data.get("why") or []]
        return bool(data.get("busy")) or bool(why), why
    except urllib.error.HTTPError as exc:            # 401 or 404 from a Hub before 0.26.0: it has no such question
        if exc.code == 403:
            note_once("The Hub refused the updater's question (403): is HUB_INTERNAL_TOKEN in .env the Hub's? "
                      "Watching the card's load instead.")
        elif exc.code >= 500:
            note_once(f"The Hub could not answer ({exc.code}). Watching the card's load instead.")
    except Cancelled:
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, AttributeError, TypeError):
        pass
    load = card_load()
    if load is not None and load >= BUSY_PERCENT:
        return True, [f"the card is {load} % busy (the running Hub cannot say what for)"]
    return False, []


def wait_until_free(quiet: float) -> None:
    """Back once the Hub has had nothing to do for `quiet` seconds; says what it waits for when that changes, and
    every ten minutes. Raises Cancelled from the signal handlers."""
    free_since, said, said_at = None, None, 0.0
    while True:
        busy, why = hub_busy()
        now = time.monotonic()
        if busy:
            free_since = None
            if why != said or now - said_at > 600:
                out.info(f"{datetime.now():%H:%M} waiting: " + "; ".join(why))
                said, said_at = why, now
        else:
            if free_since is None:
                free_since = now
                if said is not None:
                    out.info(f"{datetime.now():%H:%M} free - going on after {int(quiet)} s without work")
                said = None
            if now - free_since >= quiet:
                return
        time.sleep(CHECK)


def _cancel(signum, frame):
    raise Cancelled(signal.Signals(signum).name)


def attached() -> bool:
    """Run from a terminal that may close (not cron, not the background updater)."""
    return sys.stdout.isatty()


def lock_file() -> Path:
    return HUB_ROOT / "update.lock"


def log_file() -> Path:
    return HUB_ROOT / "update.log"


LOCK_MARK = b"tools/hub_update.py"   # in the command line of the process a lock names (not a pid used again)
CANCELLABLE = ("building", "waiting")


def boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def lock_data() -> dict:
    try:
        lock = json.loads(lock_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        lock_file().unlink(missing_ok=True)          # written whole (os.replace), so this one is broken
        return {}
    return lock if isinstance(lock, dict) else {}


def lock_alive(lock: dict) -> bool:
    """Its process still runs: the same boot, and that pid is an updater (not a process that got the number since)."""
    try:
        if lock.get("boot") and lock["boot"] != boot_id():
            return False
        return LOCK_MARK in Path(f"/proc/{int(lock['pid'])}/cmdline").read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return False


def read_lock() -> dict:
    """The update that builds, waits or installs now ({} when none). A lock whose process is gone stays for
    recover_cut_off() to deal with."""
    lock = lock_data()
    return lock if lock and lock_alive(lock) else {}


def write_lock(state: dict, phase: str) -> None:
    lock = lock_data()
    since = lock.get("since") if lock.get("pid") == os.getpid() else None
    data = {"pid": os.getpid(), "boot": boot_id(), "version": state["new_version"], "phase": phase,
            "since": since or datetime.now().isoformat(timespec="seconds"), "log": str(log_file()),
            "old": state["old"], "old_version": state["old_version"]}
    tmp = lock_file().with_name(lock_file().name + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, lock_file())


def drop_own_lock() -> None:
    if lock_data().get("pid") == os.getpid():
        lock_file().unlink(missing_ok=True)


def recover_cut_off(args) -> None:
    """An update whose process is gone (killed, the VM reset) left its lock. Before the install nothing was
    stopped: its code and its images' tags go back, so this update can offer the version again. Cut off during the
    install, the Hub may be stopped or half-updated: say what to do (--force restarts this version)."""
    lock = lock_data()
    if not lock or lock_alive(lock):
        return
    phase, version = str(lock.get("phase", "")), lock.get("version")
    if phase.startswith(CANCELLABLE) and lock.get("old"):
        out.warn(f"An update to {version} stopped while it was {phase} (since {lock.get('since')}), and its "
                 f"process is gone. Putting the code back at {lock.get('old_version')} first - nothing was stopped.")
        undo_build(lock)
    elif not args.force:
        raise Stop(f"an update to {version} was cut off while it was {phase} (since {lock.get('since')}; its log: "
                   f"{lock.get('log')}). Check the Hub: sudo bash update.sh status. To start this version again: "
                   "sudo bash update.sh --force; to go back to the last backup: sudo bash update.sh rollback.")
    else:
        out.warn(f"An update to {version} was cut off while it was {phase}: --force builds and starts again.")
    lock_file().unlink(missing_ok=True)


def quiet_signals() -> None:
    """From here on nothing may cut it off: neither `cancel` nor a closed window or Ctrl+C."""
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(s, signal.SIG_IGN)


def free_space(path: Path | None = None) -> int:
    """What a user who is not root can still write: the Hub. disk_usage leaves out the blocks kept for root."""
    return shutil.disk_usage(path or HUB_ROOT).free


def short_of_room() -> str:
    """Why the Hub should not be stopped for an update, or nothing."""
    try:
        free = free_space()
    except OSError:
        return ""
    if free >= MIN_FREE:
        return ""
    return f"only {human(free)} of the disk is left for the Hub, and an update needs {human(MIN_FREE)}."


def undo_build(state: dict) -> None:
    """Back to before the fast-forward, as after a failed build: the old code, the old images as :latest."""
    git("reset", "--hard", state["old"])
    tag_images("rollback", "latest")


def go_background(args, state: dict) -> int:
    """The rest of the update by an updater in a session of its own (0.26.0), so that neither Ctrl+C nor a closed
    window cuts it off - least of all while it stops, backs up and starts the Hub. This window shows its log."""
    path, log = resume_file(), log_file()
    child, start, why = None, 0, ""
    try:
        path.write_text(json.dumps({**state, "detached": True}), encoding="utf-8")
        if log.exists():
            log.replace(log.with_name(log.name + ".1"))
        flags = ["--keep", str(args.keep), "--timeout", str(args.timeout), "--quiet", str(args.quiet)] + \
            (["--no-backup"] if args.no_backup else []) + (["--now"] if args.now else [])
        with open(log, "w", encoding="utf-8") as f:
            f.write(f"SLQ Hub update {state['old_version']} -> {state['new_version']}, from "
                    f"{datetime.now():%Y-%m-%d %H:%M:%S}\n")
            f.flush()
            start = f.tell()
            child = subprocess.Popen([sys.executable, str(ROOT / "tools" / "hub_update.py"), "update", "--resume",
                                      str(path), "--yes", *flags], cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=f,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(60):
            if not path.exists() or child.poll() is not None:
                break
            time.sleep(0.5)
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - `cancel`, Ctrl+C, a disk error: see below
        why = f" ({type(exc).__name__}: {exc})" if str(exc) else f" ({type(exc).__name__})"
    if child is None or path.exists():                  # it never took over: nothing was stopped, the code goes back
        quiet_signals()
        path.unlink(missing_ok=True)
        try:
            if child is not None:
                child.kill()
        except OSError:
            pass
        undo_build(state)
        raise Stop(f"the update could not go on in the background{why} (see {log}). The code is back where it "
                   "was; nothing was stopped.")
    out.info("The rest runs in the background: Ctrl+C or closing this window does not stop it.")
    out.info(f"Its log      : sudo tail -f {log}")
    out.info("Stop it while it builds or waits: sudo bash update.sh cancel")
    out.say()
    return follow(child, log, start)


def follow(child, log: Path, start: int = 0) -> int:
    """Shows the background updater's log until it ends (its exit code). The update is the other process's now:
    nothing here may undo it - Ctrl+C, `cancel` aimed at this one or a closed window only stop the showing."""
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.SIG_DFL)
    pos = start
    try:
        while True:
            done = child.poll()
            pos = show_from(log, pos)
            if done is not None:
                return done
            time.sleep(0.5)
    except KeyboardInterrupt:
        out.say()
        out.info(f"No longer shown here - the update goes on. Follow it: sudo tail -f {log}")
    except Exception:  # noqa: BLE001 - the window went away
        pass
    return 0


def show_from(log: Path, pos: int) -> int:
    try:
        with open(log, "rb") as f:
            f.seek(pos)
            new = f.read()
    except OSError:
        return pos
    if new:
        sys.stdout.write(new.decode("utf-8", "replace"))
        sys.stdout.flush()
    return pos + len(new)


def _exclude(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    if any(info.name == e or info.name.startswith(e + "/") for e in BACKUP_EXCLUDE):
        return None
    if BACKUP_EXCLUDE_RE.match(info.name):
        return None
    return None if any(e + "/" in info.name + "/" for e in BACKUP_EXCLUDE_ANYWHERE) else info


class Steady:
    """A file of the running Hub, read at the length it had when it was opened: one that grows meanwhile is cut there,
    one that shrinks ends in zeros - the archive stays whole."""

    def __init__(self, f, size: int):
        self.f, self.left = f, size

    def read(self, n: int) -> bytes:
        n = min(n, self.left)
        self.left -= n
        got = self.f.read(n)
        return got + bytes(n - len(got))


class Roomy:
    """Where a nightly backup is written: it stops before it takes the room the Hub needs to run."""

    def __init__(self, f, where: Path):
        self.f, self.where, self.since = f, where, 0

    def write(self, data: bytes) -> int:
        self.since += len(data)
        if self.since > 64 * 1024 ** 2:
            self.since = 0
            if free_space(self.where) < MIN_FREE:
                raise OSError(errno.ENOSPC, f"less than {human(MIN_FREE)} of the disk would be left for the Hub")
        return self.f.write(data)

    def __getattr__(self, name):
        return getattr(self.f, name)


def copy_database(src: Path, dst: Path) -> None:
    """hub.db as it is at one moment, while the Hub goes on writing: SQLite's own copy, which a plain copy of the file
    (and of what is still in its -wal) would not be. Checked, so that a damaged database does not push out the
    backups from before."""
    dst.unlink(missing_ok=True)
    with closing(sqlite3.connect(f"file:{quote(str(src))}?mode=ro", uri=True, timeout=60)) as live:
        with closing(sqlite3.connect(dst)) as copy:
            live.backup(copy)
            found = copy.execute("PRAGMA quick_check(1)").fetchone()[0]
    if found != "ok":
        raise Stop(f"{src} is damaged ({found}) - no backup was made of it, and the ones there are kept.")


def add_running(tar: tarfile.TarFile, data: Path, scratch: Path) -> None:
    """The data into the archive while the Hub runs. The database first: what it names is stored before it names it."""
    db = data / "hub.db"
    if db.is_file():
        copy_database(db, scratch)
        info, was = tar.gettarinfo(str(scratch), arcname="./hub.db"), db.stat()
        info.uid, info.gid, info.mode, info.uname, info.gname = was.st_uid, was.st_gid, stat.S_IMODE(was.st_mode), "", ""
        with open(scratch, "rb") as f:
            tar.addfile(info, f)
        scratch.unlink()

    def add(path: str, name: str) -> bool:
        try:
            info = tar.gettarinfo(path, arcname=name)
            if info is None or _exclude(info) is None:                # (None: a socket)
                return False
            if info.isreg():
                with open(path, "rb") as f:
                    info.size = os.fstat(f.fileno()).st_size
                    tar.addfile(info, Steady(f, info.size))
            else:
                tar.addfile(info)
            return True
        except FileNotFoundError:                                     # gone since the folder was listed
            return False
    add(str(data), ".")
    for here, dirs, files in os.walk(data):
        name = "./" + Path(here).relative_to(data).as_posix() if here != str(data) else "."
        dirs[:] = [d for d in sorted(dirs) if add(os.path.join(here, d), f"{name}/{d}")]
        for f in sorted(files):
            if name != "." or f not in ("hub.db", "hub.db-wal", "hub.db-shm"):
                add(os.path.join(here, f), f"{name}/{f}")


def make_backup(name: str, info: dict, running: bool = False) -> Path:
    """The data as <name>.tar.gz, and info beside it as <name>.json - for root alone (0.133.0: settings.json in it has
    the tokens, and anybody on the VM could read it). Written under another name until it is whole."""
    where = backup_dir()
    where.mkdir(parents=True, exist_ok=True)
    data = HUB_ROOT / "data"
    tar_path, part = where / f"{name}.tar.gz", where / f"{name}.tar.gz.part"
    scratch = where / f"{name}.db.part"
    try:
        where.chmod(0o700)
    except OSError:                                                    # a share that has no such thing
        pass
    for left in where.glob("*.part"):                                  # of one that was cut off
        try:
            if left.stat().st_mtime < time.time() - 12 * 3600:
                left.unlink()
        except OSError:
            pass
    try:
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw:
            # (level 6: two thirds of the time 9 takes, and pictures and sound do not get smaller anyway)
            with tarfile.open(fileobj=Roomy(raw, where) if running else raw, mode="w:gz", compresslevel=6) as tar:
                if running:
                    add_running(tar, data, scratch)
                else:
                    tar.add(str(data), arcname=".", filter=_exclude)
            raw.flush()
            os.fsync(raw.fileno())
        with open(os.open(where / f"{name}.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                  encoding="utf-8") as f:
            f.write(json.dumps(info, indent=1))
        os.replace(part, tar_path)
    except (OSError, sqlite3.Error, tarfile.TarError) as exc:
        (where / f"{name}.json").unlink(missing_ok=True)
        raise Stop(f"the backup of {data} failed: {exc}") from exc
    finally:
        part.unlink(missing_ok=True)
        scratch.unlink(missing_ok=True)
    return tar_path


def check_archive(name: str) -> int:
    """Reads a backup through to its end, and says how many bytes it unpacks to. Raises Stop when it is damaged or cut
    short: known before anything is stopped or replaced."""
    path = backup_dir() / f"{name}.tar.gz"
    if not path.is_file():
        raise Stop(f"no backup {name}.tar.gz in {backup_dir()}")
    size, database = 0, False
    try:
        with gzip.open(path, "rb") as gz:
            with tarfile.open(fileobj=gz, mode="r|") as tar:
                for member in tar:
                    size += member.size if member.isreg() else 0
                    database = database or member.name.removeprefix("./") == "hub.db"
            while gz.read(1 << 20):                                     # to the checksum at its end
                pass
    except (OSError, EOFError, zlib.error, tarfile.TarError) as exc:
        raise Stop(f"the backup {name} is damaged ({exc}). Nothing was changed; `update.sh backups` lists the others.") \
            from exc
    if not database:
        raise Stop(f"the backup {name} has no hub.db in it. Nothing was changed.")
    return size


def _empty(folder: Path) -> None:
    if folder.is_symlink() or folder.is_file():
        folder.unlink()
    elif folder.exists():
        shutil.rmtree(folder)


def _merge(src: Path, dst: Path) -> None:
    """A folder's files over another's; what else is there stays."""
    for here, _dirs, files in os.walk(src):
        there = dst / Path(here).relative_to(src)
        if not there.is_dir():
            there.mkdir(parents=True)
            st = os.stat(here)
            os.chown(there, st.st_uid, st.st_gid)
            there.chmod(stat.S_IMODE(st.st_mode))
        for f in files:
            os.replace(Path(here) / f, there / f)


def restore_data(name: str, size: int | None = None, in_place: bool = False) -> None:
    """The data as a backup has it (RESTORE_KEEP's folders stay, with the backup's files over them). Everything is
    unpacked beside the data first, and the two change places when all of it is there: a damaged archive, a full disk
    or a cut leaves the data as it was. (Until 0.133.0 the data was deleted first: an archive that was cut short
    would have cost the database and the settings.) size: what check_archive said, when it has been asked. in_place:
    with no room for both, over the data - after the archive was read through - as the last way back to a Hub that
    runs. Raises Stop, with the data untouched."""
    if size is None:
        size = check_archive(name)
    data = HUB_ROOT / "data"
    data.mkdir(parents=True, exist_ok=True)
    fresh, replaced = data / RESTORING, data / REPLACED
    _empty(fresh)
    archive = backup_dir() / f"{name}.tar.gz"
    if free_space() < size + 1024 ** 3:
        if not in_place:
            raise Stop(f"{human(size)} is needed to unpack {name} beside the data, and {human(free_space())} is free. "
                       "The data was not touched.")
        out.warn("Data   : no room to unpack the backup beside the data - it is unpacked over it")
        for child in data.iterdir():
            if child.name not in RESTORE_KEEP:
                _empty(child)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(str(data), filter="tar", numeric_owner=True)
        return
    fresh.mkdir(mode=0o700)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(str(fresh), filter="tar", numeric_owner=True)
    except (OSError, EOFError, zlib.error, tarfile.TarError) as exc:
        _empty(fresh)
        raise Stop(f"the backup {name} could not be unpacked ({exc}). The data was not touched.") from exc
    replaced.mkdir(mode=0o700, exist_ok=True)
    moved: list[tuple[Path, Path]] = []
    try:
        for child in sorted(data.iterdir()):
            if child.name not in RESTORE_KEEP and child not in (fresh, replaced):
                _empty(replaced / child.name)
                os.rename(child, replaced / child.name)
                moved.append((replaced / child.name, child))
        for child in sorted(fresh.iterdir()):
            if child.name not in RESTORE_KEEP:
                os.rename(child, data / child.name)
                moved.append((data / child.name, child))
    except OSError as exc:
        for now, was in reversed(moved):
            os.rename(now, was)
        raise Stop(f"the backup {name} could not be put in place ({exc}). The data is as it was.") from exc
    for child in fresh.iterdir():
        _merge(child, data / child.name)
    _empty(fresh)
    _empty(replaced)


def prune_backups(keep: int, which: str = "update") -> list[str]:
    """Deletes the oldest of one kind beyond `keep`: the nightly ones do not push out the ones an update made - the way
    back to the version before."""
    where = backup_dir()
    gone = backups_to_delete([b["name"] for b in list_backups(where) if kind(b["name"]) == which], keep)
    for n in gone:
        for ext in (".tar.gz", ".json"):
            (where / f"{n}{ext}").unlink(missing_ok=True)
    return gone


def ensure_folders(root: Path | None = None) -> list[str]:
    """Make the mounted folders that are missing (an update can add one); returns those it made."""
    root = root or HUB_ROOT
    made = []
    for rel in FOLDERS:
        p = root / rel
        if p.is_dir():
            continue
        new = [q for q in (p, *p.parents) if root in q.parents and not q.exists()]   # it and missing parents
        p.mkdir(parents=True, exist_ok=True)
        for q in new:
            try:
                os.chown(q, 1000, 1000)
            except OSError:
                pass
        made.append(rel)
    return made


def own_folders(root: Path | None = None, owned=OWNED) -> list[str]:
    """Give uid 1000 the files in OWNED that another user owns (see OWNED); returns the folders it changed."""
    root = root or HUB_ROOT
    changed = []
    for rel in owned:
        top = root / rel
        if not top.is_dir():
            continue
        found = False
        for q in [top, *top.rglob("*")]:
            try:
                st = q.lstat()
                if st.st_uid != 1000 or st.st_gid != 1000:
                    os.lchown(q, 1000, 1000)
                    found = True
            except OSError:
                pass
        if found:
            changed.append(rel)
    return changed


def ensure_windows_password(path: Path | None = None) -> str | None:
    """With the Windows container's profile on (COMPOSE_PROFILES=windows, 0.39.0) and no WINDOWS_PASSWORD in .env,
    write a random one there - Windows would otherwise get dockur's default password, with RDP open to the LAN.
    Returns the new password, or None when nothing was needed."""
    path = path or ENV_FILE
    env = read_env(path)
    profiles = {p.strip() for p in env.get("COMPOSE_PROFILES", "").split(",")}
    if "windows" not in profiles or env.get("WINDOWS_PASSWORD"):
        return None
    import secrets
    password = secrets.token_urlsafe(12)
    text = path.read_text(encoding="utf-8")
    path.write_text(text + ("" if text.endswith("\n") or not text else "\n") + f"WINDOWS_PASSWORD={password}\n",
                    encoding="utf-8")
    return password


def start_new_services() -> list[str]:
    """Services of a compose profile turned on since the last update (COMPOSE_PROFILES in .env - the LoRA trainer,
    Windows) that have never had a container: built and started, so "add the profile, run update.sh" works when
    there is no new version to fetch (0.50.1). A service that exists, running or stopped, is left as it is."""
    wanted = compose("config", "--services")
    have = compose("ps", "-a", "--services")
    if wanted.returncode != 0 or have.returncode != 0:
        return []
    new = sorted(set(wanted.stdout.split()) - set(have.stdout.split()))
    if not new:
        return []
    ensure_folders(HUB_ROOT)
    say_windows_password()
    out.info(f"Turned on in .env since the last update: {', '.join(new)} - building and starting it (a first build "
             "can take a long while)")
    if compose("up", "-d", "--build", *new, capture=False).returncode != 0:
        raise Stop(f"could not build or start {', '.join(new)} - see above. Try again: "
                   f"sudo bash update.sh compose up -d --build {' '.join(new)}")
    return new


def say_windows_password() -> None:
    new = ensure_windows_password()
    if new:
        user = read_env().get("WINDOWS_USER") or "hub"
        out.ok(f"Windows: a password for RDP was written to {ENV_FILE} (WINDOWS_PASSWORD) - user {user}, "
               f"password {new}")


FIREWALL = ((ROOT / "deploy" / "firewall" / "slq-hub-firewall.sh", Path("/usr/local/sbin/slq-hub-firewall.sh"), 0o755),
            (ROOT / "deploy" / "firewall" / "slq-hub-firewall.service",
             Path("/etc/systemd/system/slq-hub-firewall.service"), 0o644))


def sync_firewall(files=FIREWALL, systemctl: str = "systemctl") -> str:
    """The VM's firewall as this version has it: install.sh put the script in place once, and a new rule (the
    model containers' network, 0.15.0) comes with an update. Copies what changed and applies the rules again -
    they are added only when missing, so this is safe every time. Returns what it did."""
    changed = []
    for src, dst, mode in files:
        if not src.is_file():
            continue
        if dst.is_file() and dst.read_bytes() == src.read_bytes():
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            os.chmod(dst, mode)
            changed.append(dst.name)
        except OSError as exc:
            return f"could not install {dst} ({exc})"
    if shutil.which(systemctl) is None:
        return "no systemd here: " + (", ".join(changed) + " copied" if changed else "nothing to do")
    if changed:
        run([systemctl, "daemon-reload"])
    r = run([systemctl, "restart", "slq-hub-firewall.service"])
    if r.returncode != 0:
        return "the firewall did not apply - see: journalctl -u slq-hub-firewall"
    return ("updated " + ", ".join(changed) + " and applied" if changed else "applied")


TIMER = "slq-hub-backup.timer"
UNITS = ROOT / "deploy" / "backup"


def sync_timer(units: Path | None = None, systemctl: str = "systemctl") -> str:
    """The nightly backup's timer as this version has it (0.133.0): its two units, the clone's own path in them, on
    and running - or off, when HUB_BACKUP_DAILY is 0. Returns what it did."""
    units = units or Path("/etc/systemd/system")
    keep = keep_daily()
    if shutil.which(systemctl) is None:
        return "no systemd here: no nightly backup"
    changed = False
    try:
        for src in sorted(UNITS.glob("slq-hub-backup.*")):
            text = src.read_text(encoding="utf-8").replace("@ROOT@", str(ROOT))
            dst = units / src.name
            if not dst.is_file() or dst.read_text(encoding="utf-8") != text:
                dst.write_text(text, encoding="utf-8")
                changed = True
    except OSError as exc:
        return f"could not install the nightly backup's timer ({exc})"
    if changed:
        run([systemctl, "daemon-reload"])
    if not keep:
        run([systemctl, "disable", "--now", TIMER])
        return "off (HUB_BACKUP_DAILY=0)"
    if run([systemctl, "enable", "--now", TIMER]).returncode != 0:
        return f"the nightly backup's timer did not start - see: systemctl status {TIMER}"
    return f"every night, the last {keep} kept in {backup_dir()}"


def say_timer() -> None:
    did = sync_timer()
    (out.ok if did.startswith(("every", "off")) else out.warn)(f"Backups : {did}")
    if did.startswith("every") and same_disk():
        out.info("They are on the same disk as the data: lost with it if the disk fails. HUB_BACKUP_DIR in .env puts "
                 "them elsewhere (docs/INSTALL.md, Backups).")


MODELS = ("llm", "comfyui", "speech", "dialogue")
WAY_OUT = ("import socket\n"
           "s = socket.socket()\n"
           "s.settimeout(4)\n"
           "try:\n"
           "    s.connect(('1.1.1.1', 443))\n"
           "    print('open')\n"
           "except OSError:\n"
           "    print('closed')\n")


def ways_out(services=MODELS) -> dict[str, str]:
    """Whether each model container can open a connection to the internet (1.1.1.1:443) - with the inner
    network's firewall rules it cannot. "open", "closed", or why it was not tried."""
    def probe(svc: str) -> str:
        if container_state(svc) != "running":
            return "not running"
        try:
            r = subprocess.run([*compose_args(), "exec", "-T", svc, "python3", "-c", WAY_OUT], cwd=str(ROOT),
                               text=True, capture_output=True, errors="replace", timeout=60, check=False)
        except subprocess.TimeoutExpired:
            return "no answer"
        last = (r.stdout.strip().splitlines() or [""])[-1]
        return last if r.returncode == 0 and last in ("open", "closed") else "could not try"
    with ThreadPoolExecutor(len(services)) as pool:
        return dict(zip(services, pool.map(probe, services)))


def report_ways_out() -> bool:
    """Tries each model container's way out and says what it found; False when one reaches the internet."""
    found = ways_out()
    for svc, state in found.items():
        if state == "closed":
            out.ok(f"{svc:<8}: no way out (the internet does not answer it)")
        elif state == "open":
            out.bad(f"{svc:<8}: reaches the internet - its firewall rule is missing (sudo bash update.sh firewall)")
        else:
            out.info(f"{svc:<8}: {state}")
    return "open" not in found.values()


def bring_back(commit: str, images: dict[str, str | None]) -> None:
    """The code and the images of another version, without stopping or starting anything: an image that is still here
    gets its tag back, one that is not is built from that version's code."""
    git("reset", "--hard", commit)
    out.ok(f"Code   : back at {commit[:10]} ({read_version_at()})")
    missing = []
    for svc in KEPT:
        want = images.get(svc)
        if want is None:                       # the service is new in the version being put back: nothing to restore
            continue
        if want in (image_id(svc, "latest"), image_id(svc, "rollback")) or has_image(want):
            run(["docker", "tag", want, image_ref(svc, "latest")], check=True)
        elif svc == SEARCH:
            out.info("SearXNG's image from then is gone: the one that is here stays")
        else:
            missing.append(svc)
    if missing:
        out.info(f"Images that are gone since: {', '.join(missing)} - building them from the old code...")
        if compose("build", *missing, capture=False).returncode != 0:
            raise Stop("rebuilding the previous version failed. The data is in the backup.")
    out.ok("Images : the previous ones")


def has_image(iid: str) -> bool:
    return run(["docker", "image", "inspect", iid, "--format", "{{.Id}}"]).returncode == 0


def put_back(commit: str, images: dict[str, str | None], backup: str | None, timeout: float) -> bool:
    """The version before, after one that did not start: its code, its images and the data from before."""
    out.head("Putting the previous version back...")
    compose("stop")
    bring_back(commit, images)
    if backup:
        try:
            restore_data(backup, in_place=True)
            out.ok(f"Data   : restored from {backup}")
        except Stop as exc:                    # the data is as the new version left it: a Hub on that beats none
            out.bad(f"Data   : {exc}")
    compose("up", "-d", "--remove-orphans", capture=False, check=True)    # a service the old version lacks goes
    return wait_healthy(timeout)


# ---------------------------------------------------------------- commands

def cmd_update(args) -> int:
    if args.resume:                                   # the old updater handed over, or this one went to the background
        state = take_over(args.resume)
        out.head("=== SLQ Hub - update, " + ("in the background ===" if state.get("detached")
                                             else "continued by the new updater ==="))
        return finish_update(args, state)
    out.head("=== SLQ Hub - update ===")
    branch = preflight()
    recover_cut_off(args)
    other = read_lock()
    if other:
        raise Stop(f"an update to {other.get('version')} is already {other.get('phase')} (since {other.get('since')}, "
                   f"process {other.get('pid')}). Follow it: sudo tail -f {other.get('log')}; stop it while it "
                   "waits: sudo bash update.sh cancel")
    old = git("rev-parse", "HEAD").stdout.strip()
    old_version = read_version_at()
    out.info(f"Clone  : {ROOT}  ({branch} at {old[:10]}, version {old_version})")
    out.info(f"Backups: {backup_dir()}")
    if git("fetch", "origin").returncode != 0:
        raise Stop("could not fetch from GitHub (network?).")
    if git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}").returncode != 0:
        raise Stop(f"the clone is on '{branch}', which the remote does not have.")
    incoming = [l for l in git("log", "--oneline", f"HEAD..origin/{branch}").stdout.splitlines() if l.strip()]
    if not incoming and not args.force:
        started = start_new_services()
        out.ok(f"Already up to date ({old_version}). " + (f"Started {', '.join(started)}." if started
                                                         else "Nothing to do."))
        return 0
    new_version = read_version_at(f"origin/{branch}")
    target = git("rev-parse", f"origin/{branch}").stdout.strip()
    failed = last_failed()
    if failed.get("commit") == target and not args.force:
        raise Stop(f"{new_version} ({target[:10]}) did not start when it was tried at "
                   f"{failed.get('at')}, and nothing newer has been pushed. Try again with --force.")
    room = short_of_room()
    if room:
        raise Stop(f"{room} Nothing was changed. See what takes it: sudo docker system df, and "
                   f"sudo du -sh {HUB_ROOT}/*")
    if incoming:
        out.head(f"New: {old_version} -> {new_version}")
        for l in incoming[:30]:
            out.info(l)
        if len(incoming) > 30:
            out.info(f"... and {len(incoming) - 30} more")
    else:
        out.warn("No new commits - rebuilding and restarting anyway (--force).")
    if not args.yes:
        if not sys.stdin.isatty():
            raise Stop("not asking without a terminal - add --yes to update unattended.")
        when = "right after the build" if args.now else f"once nobody has used it for {int(args.quiet)} s"
        if input(f"\n  Update? The new version is built while the Hub runs; it is stopped for the backup {when}. "
                 "[y/N] ").strip().lower() not in ("y", "yes", "j", "ja"):
            out.info("Nothing changed.")
            return 0

    old_images = tag_images("latest", "rollback")
    if incoming and run(["git", "merge", "--ff-only", f"origin/{branch}"], capture=False).returncode != 0:
        raise Stop("the update is not a fast-forward - the clone has commits of its own.")
    state = {"v": RESUME_VERSION, "old": old, "old_version": old_version, "new_version": new_version,
             "target": target, "old_images": old_images,
             "build_all": not incoming}     # --force with nothing new: rebuild every image (0.83.1)
    if incoming and updater_changed(old):
        return hand_over(args, state)
    return finish_update(args, state)


# The rest of an update, done by the updater of the version being installed when the fast-forward changed this
# file or update.sh: the old one writes what the new one needs (RESUME_VERSION 1 - every later updater reads it)
# and waits for it. The new one deletes the file when it takes over; a file still there afterwards means it never
# did (it did not start), and the old one puts the code back as a failed build would.
RESUME_VERSION = 1
UPDATER_FILES = ("tools/hub_update.py", "update.sh")


def updater_changed(old: str) -> bool:
    return git("diff", "--quiet", old, "HEAD", "--", *UPDATER_FILES).returncode == 1


def resume_file() -> Path:
    return HUB_ROOT / "update-resume.json"


def hand_over(args, state: dict) -> int:
    path = resume_file()
    path.write_text(json.dumps(state), encoding="utf-8")
    out.info("The updater itself changed - the new one does the rest of this update.")
    flags = ["--keep", str(args.keep), "--timeout", str(args.timeout), "--quiet", str(args.quiet)] + \
        (["--no-backup"] if args.no_backup else []) + (["--now"] if args.now else []) + (["--here"] if args.here else [])
    child = subprocess.Popen([sys.executable, str(ROOT / "tools" / "hub_update.py"), "update", "--resume", str(path),
                              *flags])
    while True:
        try:
            rc = child.wait()
            break
        except KeyboardInterrupt:     # the new updater got the Ctrl+C too: killing it could cut off its undo
            continue
    if path.exists():                                   # it never took over: as a failed build
        path.unlink(missing_ok=True)
        git("reset", "--hard", state["old"])
        tag_images("rollback", "latest")
        raise Stop(f"the new updater did not start (exit code {rc}). The code is back where it was; nothing was "
                   "stopped.")
    return rc


def take_over(path: str) -> dict:
    """The state the old updater left (and the file gone, so it knows this one took over)."""
    p = Path(path)
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Stop(f"cannot read {p} ({exc}).") from exc
    if not isinstance(state, dict) or state.get("v") != RESUME_VERSION or not state.get("old"):
        raise Stop(f"{p} is not an update this updater can continue.")   # leave the file: the old one rolls back
    p.unlink(missing_ok=True)                        # now the old updater sees it is gone and knows this one took over
    state["old_images"] = state.get("old_images") or {}
    return state


def finish_update(args, state: dict) -> int:
    """Build, wait until nobody uses the Hub, back up, start, check - or put the old version back."""
    try:
        return _finish_update(args, state)
    finally:
        drop_own_lock()


def in_terminal(args, state: dict) -> bool:
    """Started in a window that may close (not cron, not the background updater, not --here)."""
    return attached() and not state.get("detached") and not args.here


def _finish_update(args, state: dict) -> int:
    old, old_version, new_version = state["old"], state["old_version"], state["new_version"]
    old_images = state["old_images"]
    if args.resume and in_terminal(args, state):
        # Handed over by the old updater, which kills this one a quarter of a second after a Ctrl+C - even in the
        # middle of putting the code back: the build goes to the background too.
        return go_background(args, state)
    for s in (signal.SIGTERM, signal.SIGHUP):          # `update.sh cancel`, a closed window: undo, stop nothing
        signal.signal(s, _cancel)
    phase, detach = "building", False
    try:
        if not state.get("built"):
            write_lock(state, phase)
            out.head("Building the new images (the Hub keeps running)...")
            compose("pull", SEARCH, capture=False)
            if build_images(state) != 0:
                quiet_signals()
                undo_build(state)
                raise Stop("the build failed (see above). The code is back where it was; nothing was stopped.")
            out.ok("Built")
            state["built"] = True
        if in_terminal(args, state):                   # stopping, the backup and the start: in a session of its own
            detach = True
        elif container_state() == "running" and not args.now:   # 0.26.0: not while somebody uses the Hub
            phase = "waiting for the Hub to be free"
            write_lock(state, phase)
            out.head(f"Waiting until nobody has used the Hub for {int(args.quiet)} s...")
            wait_until_free(args.quiet)
            out.ok("Nobody uses the Hub")
        room = short_of_room()                         # the last moment the Hub can simply run on
        if room:
            quiet_signals()
            undo_build(state)
            run(["docker", "image", "prune", "-f"])    # what the build just took
            raise Stop(f"{room} The code is back where it was; nothing was stopped. Make room and update again.")
    except Stop:
        raise
    except LowDisk as exc:
        quiet_signals()
        undo_build(state)
        run(["docker", "image", "prune", "-f"])        # images built before the stop, untagged by the undo
        raise Stop(f"the build was stopped with {human(exc.free)} of the disk left for the Hub, so that the Hub can "
                   "go on running. The code is back where it was; nothing was stopped. Make room and update again "
                   f"- see what takes it: sudo docker system df, and sudo du -sh {HUB_ROOT}/*") from exc
    except (Cancelled, KeyboardInterrupt) as exc:
        quiet_signals()
        undo_build(state)
        raise Stop(f"cancelled while {phase} ({str(exc) or 'Ctrl+C'}). The code is back where it was; nothing was "
                   "stopped, and the next update.sh offers this version again.")
    except Exception as exc:  # noqa: BLE001 - anything before the install: the Hub runs on as it was
        quiet_signals()
        undo_build(state)
        raise Stop(f"{type(exc).__name__} while {phase}: {exc}. The code is back where it was; nothing was "
                   "stopped.") from exc
    if detach:
        return go_background(args, state)
    quiet_signals()                                     # from here on it finishes, or puts the old version back
    write_lock(state, "being installed")

    name = None
    first = container_id() is None
    if args.no_backup:
        out.warn("Backup : skipped (--no-backup)")
    elif first:
        out.info("Backup : skipped - first start, there is no data yet")
    else:
        out.head("Backing up the data...")
        compose("stop", check=True)
        name = backup_name(old_version)
        try:
            tar = make_backup(name, {"commit": old, "version": old_version, "images": old_images,
                                     "created": datetime.now().isoformat(timespec="seconds"),
                                     "reason": "before update to " + new_version})
        except Stop:
            out.bad("Starting the old version again.")
            git("reset", "--hard", old)
            tag_images("rollback", "latest")
            compose("up", "-d")
            raise
        out.ok(f"Backup : {tar.name} ({human(tar.stat().st_size)})")

    out.head("Starting the new version...")
    say_windows_password()
    made = ensure_folders()
    if made:
        out.ok("Folders: made " + ", ".join(made))
    owned = own_folders()
    if owned:
        out.ok("Folders: given to uid 1000 (the Hub can delete what is in them) - " + ", ".join(owned))
    compose("up", "-d", "--remove-orphans", capture=False, check=True)
    if wait_healthy(args.timeout):
        fw = sync_firewall()
        (out.ok if fw.startswith(("applied", "updated")) else out.warn)(f"Firewall: {fw}")
        report_ways_out()
        check_search()
        say_timer()
        gone = prune_backups(args.keep)
        if gone:
            out.info(f"Deleted {len(gone)} old backup(s), keeping {args.keep}.")
        note_backups()
        run(["docker", "image", "prune", "-f"])
        failed_file().unlink(missing_ok=True)
        out.head("=== Update complete ===")
        out.info(f"Version: {old_version} -> {read_version_at()}")
        return 0

    show_log()
    room = short_of_room()
    if room:
        out.bad(room + " A Hub that cannot write to its disk does not start.")
    if not any(old_images.values()):
        raise Stop("the new version does not start, and there are no earlier images to go back to.")
    backup_dir().mkdir(parents=True, exist_ok=True)
    failed_file().write_text(json.dumps({"commit": state["target"], "version": new_version,
                                         "at": datetime.now().isoformat(timespec="seconds")}),
                             encoding="utf-8")
    if put_back(old, old_images, name, args.timeout):
        out.head("=== Update undone ===")
        out.warn(f"{new_version} did not start; {old_version} runs again with the data from before. "
                 f"update.sh skips {new_version} until something newer is pushed (or --force).")
        return 1
    show_log()
    raise Stop(f"the previous version did not come back either. The backup is {name or '(none)'} "
               f"in {backup_dir()}.")


def cmd_rollback(args) -> int:
    """Back to a backup. What can be found wrong is found while the Hub runs - a damaged archive, no room, an image
    that cannot be built; it is stopped for the safety copy and the change alone, and what goes wrong then starts it
    again as it was."""
    out.head("=== SLQ Hub - roll back ===")
    preflight()
    other = read_lock()
    if other:
        raise Stop(f"an update to {other.get('version')} is {other.get('phase')} (since {other.get('since')}): wait for "
                   "it, or stop it while it waits: sudo bash update.sh cancel")
    backups = list_backups(backup_dir())
    if not backups:
        raise Stop(f"there are no backups in {backup_dir()}.")
    # without a name: the last one an update made, or the way back from a rollback - not last night's, which is of the
    # version that runs
    pick = next((b for b in backups if b["name"] == args.backup), None) if args.backup else \
        next((b for b in backups if kind(b["name"]) in ("update", "before a rollback")), None)
    if pick is None:
        raise Stop(f"no backup called {args.backup}. `update.sh backups` lists them." if args.backup else
                   "no update has made a backup yet. `update.sh backups` lists the ones there are: name one.")
    commit = pick.get("commit")
    if not commit or git("cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        raise Stop(f"the backup does not name a commit this clone has ({commit}).")
    out.info(f"Back to : {pick['name']} - version {pick.get('version')}, made {pick.get('created')}")
    out.info("Reading the backup through...")
    size = check_archive(pick["name"])
    room = size + int(pick["size"] * 1.5) + 1024 ** 3          # unpacked beside the data, and the copy of what is there
    if free_space() < room:
        raise Stop(f"{human(free_space())} of the disk is free, and going back needs about {human(room)}: the backup "
                   "unpacked beside the data, and a copy of the data as it is now. Nothing was changed.")
    out.warn("Everything changed since then (chats, settings, files) is replaced by the backup. "
             "A backup of the current state is made first.")
    if not args.yes:
        if not sys.stdin.isatty():
            raise Stop("not asking without a terminal - add --yes.")
        if input("  Roll back? [y/N] ").strip().lower() not in ("y", "yes", "j", "ja"):
            out.info("Nothing changed.")
            return 0
    now, now_version = git("rev-parse", "HEAD").stdout.strip(), read_version_at()
    now_images = {svc: image_id(svc, "latest") for svc in KEPT}
    safety = backup_name(now_version) + SAFETY

    def as_it_was(why: BaseException, stopped: bool) -> Stop:
        """The version that ran, on the data it ran on."""
        out.bad(f"{why}")
        out.head("Back to the version that ran...")
        git("reset", "--hard", now)
        for svc, iid in now_images.items():
            if iid:
                run(["docker", "tag", iid, image_ref(svc, "latest")])
        if stopped:
            compose("up", "-d", "--remove-orphans", capture=False)
        return Stop("not rolled back (see above). " + ("The Hub was started again as it was." if stopped
                                                       else "Nothing was stopped; the Hub runs on as it was."))
    quiet_signals()                                            # from here it finishes, or puts things back
    write_lock({"new_version": str(pick.get("version")), "old": now, "old_version": now_version}, "being rolled back to")
    try:
        try:
            bring_back(commit, pick.get("images") or {})
        except Exception as exc:  # noqa: BLE001 - docker, git or the disk: the Hub runs on
            raise as_it_was(exc, stopped=False) from exc
        try:
            compose("stop", check=True)
            out.head("Saving the current state...")
            make_backup(safety, {"commit": now, "version": now_version, "images": now_images,
                                 "created": datetime.now().isoformat(timespec="seconds"),
                                 "reason": "before rolling back to " + pick["name"]})
            out.ok(f"Current state saved as {safety}")
            restore_data(pick["name"], size)
            out.ok(f"Data   : restored from {pick['name']}")
        except Exception as exc:  # noqa: BLE001 - each of these leaves the data as it was
            raise as_it_was(exc, stopped=True) from exc
        ensure_folders()
        compose("up", "-d", "--remove-orphans", capture=False, check=True)
        healthy = wait_healthy(args.timeout)
        note_backups()
    finally:
        drop_own_lock()
    if healthy:
        out.head("=== Rolled back ===")
        out.info(f"Version: {read_version_at()}. `update.sh` brings the newest version back; `update.sh rollback "
                 f"{safety}` the state from before.")
        return 0
    show_log()
    raise Stop(f"the restored version does not answer. {safety} holds the state from before: sudo bash update.sh "
               f"rollback {safety}")


def cmd_backup(args) -> int:
    """A backup while the Hub runs (0.133.0): by hand, or every night by the timer."""
    if os.geteuid() != 0:
        raise Stop("run it as root: sudo bash update.sh backup")
    keep = keep_daily()
    if args.nightly and not keep:
        out.info("The nightly backup is off (HUB_BACKUP_DAILY=0).")
        return 0
    other = read_lock()
    if other and str(other.get("phase", "")).startswith("being"):
        out.info(f"An update or a rollback ({other.get('version')}) is at work: it makes a backup of its own.")
        return 0
    try:
        where = backup_dir()
        where.mkdir(parents=True, exist_ok=True)
        last = next(iter(list_backups(where)), None)
        need = MIN_FREE + int((last or {}).get("size", 0) * 1.1)
        if free_space(where) < need:
            raise Stop(f"only {human(free_space(where))} is free in {where}, and a backup needs about {human(need)}: as "
                       "much as the last one took, and room for the Hub to run.")
        version = read_version_at()
        name = backup_name(version) + (DAILY if args.nightly else BY_HAND)
        tar = make_backup(name, {"commit": git("rev-parse", "HEAD").stdout.strip(), "version": version,
                                 "images": {svc: image_id(svc, "latest") for svc in KEPT},
                                 "created": datetime.now().isoformat(timespec="seconds"),
                                 "reason": "every night" if args.nightly else "by hand"}, running=True)
    except Stop as stop:
        note_backups(str(stop))                                # Settings -> System says that there was none, and why
        raise
    out.ok(f"Backup : {tar.name} ({human(tar.stat().st_size)})")
    gone = prune_backups(keep, "daily") if args.nightly else []
    if gone:
        out.info(f"Deleted {len(gone)} older nightly backup(s), keeping {keep}.")
    note_backups()
    return 0


def cmd_status(args) -> int:
    out.head("=== SLQ Hub - status ===")
    preflight(need_clean=False)
    out.info(f"Clone  : {ROOT} at {git('rev-parse', '--short', 'HEAD').stdout.strip()}, "
             f"version {read_version_at()}")
    for svc in services():
        state = container_state(svc)
        (out.ok if state == "running" else out.warn)(f"{svc:<8}: {state}")
    (out.ok if answers() else out.bad)("Hub answers" if answers() else "Hub does not answer")
    fw = run(["systemctl", "is-active", "slq-hub-firewall.service"]) if shutil.which("systemctl") else None
    if fw is not None:
        active = fw.stdout.strip() == "active"
        current = all(dst.is_file() and dst.read_bytes() == src.read_bytes() for src, dst, _ in FIREWALL
                      if src.is_file())
        (out.ok if active and current else out.warn)(
            "Firewall: " + ("applied" if active else fw.stdout.strip() or "not active")
            + ("" if current else " - an older script; run: sudo bash update.sh firewall"))
    report_ways_out()
    b = list_backups(backup_dir())
    out.info(f"Backups: {len(b)} in {backup_dir()}" + (f", newest {b[0]['name']}" if b else "")
             + (" - on the same disk as the data" if same_disk() else ""))
    nightly = run(["systemctl", "is-active", TIMER]) if shutil.which("systemctl") else None
    if nightly is not None and keep_daily():
        on = nightly.stdout.strip() == "active"
        (out.ok if on else out.warn)("Nightly backup: " + ("on" if on else "its timer is not running - an update, or "
                                                           "sudo bash update.sh timer, starts it"))
    free = free_space()
    (out.ok if free >= MIN_FREE else out.bad)(f"Disk   : {human(free)} free")
    lock = lock_data()
    if lock and lock_alive(lock):
        out.warn(f"Update : to {lock.get('version')} {lock.get('phase')} since {lock.get('since')} "
                 f"(process {lock.get('pid')}, log {lock.get('log')})")
    elif lock:
        out.bad(f"Update : to {lock.get('version')} was cut off while it was {lock.get('phase')} (since "
                f"{lock.get('since')}; log {lock.get('log')}) - the next update.sh deals with it")
    return 0


def services() -> list[str]:
    """Every service this install has: the compose file's, with the profiles in .env (dialogue and trainer too, which
    a list written down here left out until 0.133.0)."""
    r = compose("config", "--services")
    found = r.stdout.split() if r.returncode == 0 else []
    order = {svc: i for i, svc in enumerate(("hub", "llm", "comfyui", "speech", "dialogue", "trainer", "searxng",
                                             "sandbox"))}
    return sorted(found, key=lambda svc: (order.get(svc, len(order)), svc)) or list(order)


def cmd_timer(args) -> int:
    """Put the nightly backup's timer in place (an update and install.sh do this by themselves)."""
    if os.geteuid() != 0:
        raise Stop("run it as root: sudo bash update.sh timer")
    say_timer()
    return 0


def cmd_cancel(args) -> int:
    """Stop an update that builds or waits for the Hub to be free (the code and images go back; nothing was
    stopped)."""
    if os.geteuid() != 0:
        raise Stop("run it as root: sudo bash update.sh cancel")
    lock = read_lock()
    if not lock:
        out.info("No update is building or waiting.")
        return 0
    if not str(lock.get("phase", "")).startswith(CANCELLABLE):
        raise Stop(f"the update to {lock.get('version')} is {lock.get('phase')} now - too late to cancel; it "
                   "finishes, or puts the old version back by itself.")
    os.kill(int(lock["pid"]), signal.SIGTERM)
    for _ in range(120):
        if not read_lock():
            out.ok(f"The update to {lock.get('version')} is cancelled; the Hub runs on as it was.")
            return 0
        time.sleep(0.5)
    raise Stop(f"the waiting update (process {lock['pid']}) did not stop - see {lock.get('log')}.")


def cmd_firewall(args) -> int:
    """Install this version's firewall script and apply it (an update does this by itself)."""
    if os.geteuid() != 0:
        raise Stop("run it as root: sudo bash update.sh firewall")
    fw = sync_firewall()
    ok = fw.startswith(("applied", "updated"))
    (out.ok if ok else out.bad)(f"Firewall: {fw}")
    return 0 if report_ways_out() and ok else 1


def cmd_backups(args) -> int:
    b = list_backups(backup_dir())
    if not b:
        out.info(f"No backups in {backup_dir()}.")
        return 0
    for x in b:
        out.say(f"  {x['name']:<44} {human(x['size']):>9}  version {x.get('version', '?'):<9} "
                f"{x.get('reason', '')}")
    if same_disk():
        out.info("On the same disk as the data (HUB_BACKUP_DIR in .env puts them elsewhere).")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "compose":          # passthrough, flags and all
        if not ENV_FILE.is_file():
            out.bad(f"{ENV_FILE} does not exist - run install.sh first.")
            return 1
        say_windows_password()
        ensure_folders()
        return run([*compose_args(), *argv[1:]], capture=False).returncode
    if not argv or argv[0].startswith("-"):
        argv = ["update", *argv]
    p = argparse.ArgumentParser(prog="update.sh", description="SLQ Hub updates")
    sub = p.add_subparsers(dest="command", required=True)
    u = sub.add_parser("update", help="pull, build, back up, restart, check (the default)")
    u.add_argument("--yes", "-y", action="store_true", help="do not ask")
    u.add_argument("--force", action="store_true", help="rebuild and restart even with nothing new")
    u.add_argument("--no-backup", action="store_true", help="skip the data backup")
    u.add_argument("--keep", type=int, default=KEEP, help=f"backups to keep (default {KEEP})")
    u.add_argument("--timeout", type=float, default=TIMEOUT, help="seconds to wait for the Hub")
    u.add_argument("--now", action="store_true", help="do not wait until nobody uses the Hub")
    u.add_argument("--here", action="store_true", help="wait and install in this window, not in the background")
    u.add_argument("--quiet", type=float, default=QUIET,
                   help=f"seconds without work before the Hub is stopped (default {QUIET})")
    u.add_argument("--resume", metavar="FILE", help=argparse.SUPPRESS)      # the old updater handing over
    r = sub.add_parser("rollback", help="back to a backup: its code, images and data")
    r.add_argument("backup", nargs="?", help="backup name (default: the newest an update made)")
    r.add_argument("--yes", "-y", action="store_true")
    r.add_argument("--timeout", type=float, default=TIMEOUT)
    sub.add_parser("status", help="version, containers, health, firewall, backups")
    sub.add_parser("backups", help="list the backups")
    b = sub.add_parser("backup", help="make a backup now, while the Hub runs")
    b.add_argument("--nightly", action="store_true", help=argparse.SUPPRESS)      # the timer's
    sub.add_parser("timer", help="put the nightly backup's timer in place")
    sub.add_parser("firewall", help="install this version's firewall script and apply it")
    sub.add_parser("cancel", help="stop an update that builds or waits for the Hub to be free")
    sub.add_parser("compose", help="docker compose with this install's files")
    args = p.parse_args(argv)
    try:
        return {"update": cmd_update, "rollback": cmd_rollback, "status": cmd_status, "backups": cmd_backups,
                "backup": cmd_backup, "timer": cmd_timer, "firewall": cmd_firewall,
                "cancel": cmd_cancel}[args.command](args)
    except Stop as stop:
        out.say()
        out.bad(f"STOPPED: {stop}")
        out.say()
        return 1
    except (KeyboardInterrupt, Cancelled):
        out.say()
        out.warn("Interrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
