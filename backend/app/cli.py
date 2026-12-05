"""Command line inside the hub container.

    python -m app.cli selftest [--images] [--speech]   check every service, load the model, answer once
    python -m app.cli set-password [USER]   new password (asked, or one line on stdin)
    python -m app.cli create-key NAME [--priority normal|interactive|background]
    python -m app.cli keys                  list API keys

On the VM:  sudo bash /opt/slq-hub/update.sh compose exec hub python -m app.cli selftest

The self-test talks to the running Hub over its own API for anything that
uses the GPU, so it waits in the same queue as everything else.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
import sys
import time
from pathlib import Path

import httpx

from . import auth, db
from .catalog import GROUPS, Catalog
from .config import load_env

GREEN, RED, YELLOW, DIM, END = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    GREEN = RED = YELLOW = DIM = END = ""

ISOLATION_PROBE = r"""
import json, socket, sys
out = {}
for host, port in json.loads(sys.argv[1]):
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect((host, port)); out[f"{host}:{port}"] = "open"
    except socket.timeout:
        out[f"{host}:{port}"] = "timeout"
    except ConnectionRefusedError:
        out[f"{host}:{port}"] = "refused"
    except OSError as e:
        out[f"{host}:{port}"] = "unreachable" if e.errno in (101, 113) else f"error {e.errno}"
    finally:
        s.close()
print(json.dumps(out))
"""


class Report:
    def __init__(self):
        self.failed = 0
        self.warned = 0

    def line(self, state: str, name: str, detail: str = "", hint: str = "") -> None:
        colour = {"PASS": GREEN, "FAIL": RED, "WARN": YELLOW, "SKIP": DIM}[state]
        print(f"  {colour}{state:4}{END}  {name:22} {detail}")
        if hint and state in ("FAIL", "WARN"):
            print(f"        {DIM}-> {hint}{END}")
        self.failed += state == "FAIL"
        self.warned += state == "WARN"


def _confinement(rep, c, env, hz: dict) -> None:
    """People's code (accounts the owner added) runs confined to its folder with Landlock; without it, the
    Hub refuses their code. A probe: a confined command must not see a file next to its folder."""
    abi = int(hz.get("landlock") or 0)
    if abi < 1:
        rep.line("WARN", "sandbox for people", "Landlock is not available, so people's chats cannot run code",
                 "needs Linux 5.13+ with Landlock; the HWE kernel has it. Other things work.")
        return
    probe = ("mkdir -p .hub/confine-test/box && echo secret > .hub/confine-test/outside.txt && cd .hub/confine-test")
    try:
        _sandbox_exec(c, env, probe)
        root = (hz.get("root") or "/workspace").rstrip("/")
        r = c.post(env.sandbox_url + "/exec", headers={"X-Internal-Token": env.internal_token},
                   json={"cmd": "cat ../outside.txt 2>&1; echo ok > inside.txt && cat inside.txt",
                         "cwd": f"{root}/.hub/confine-test/box",
                         "confine": {"root": f"{root}/.hub/confine-test/box", "require": True}}, timeout=60).json()
        _sandbox_exec(c, env, "rm -rf .hub/confine-test")
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "sandbox for people", f"the confinement probe failed ({exc.__class__.__name__}: {exc})",
                 "docker compose logs sandbox")
        return
    out = r.get("stdout") or ""
    if "secret" in out:
        rep.line("FAIL", "sandbox for people", "a confined command read a file outside its folder",
                 "people's code is not safe here; switch 'May run code' off for everyone")
    elif "ok" in out:
        rep.line("PASS", "sandbox for people", f"Landlock ABI {abi}: people's code stays in its folder")
    else:
        rep.line("WARN", "sandbox for people", f"the confined probe did not run as expected: {out[:200]}",
                 "docker compose logs sandbox")


OFFLINE_PROBE = r"""
import socket
out = []
def attempt(name, way):
    try:
        way()
        out.append(name + "=open")
    except OSError as e:
        out.append(name + ("=refused" if e.errno in (1, 13) else f"=error{e.errno}"))
attempt("tcp", lambda: socket.create_connection(("1.1.1.1", 443), 4).close())
attempt("mptcp", lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM, 262).close())
attempt("udp", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close())
print(" ".join(out))
"""


def _offline(rep, c, env, hz: dict) -> None:
    """Internet for the assistant set to ask first runs code offline (Landlock ABI 4 + a seccomp filter). A
    probe run that way: a TCP connection, an MPTCP socket and a UDP socket must all be refused."""
    abi = int(hz.get("landlock") or 0)
    if abi < 4:
        rep.line("WARN", "offline code", f"Landlock ABI {abi}: code cannot be kept off the internet here, so with "
                 "'Ask first' every command asks", "needs Linux 6.7+ (Landlock ABI 4); the HWE kernel has it")
        return
    try:
        r = c.post(env.sandbox_url + "/exec", headers={"X-Internal-Token": env.internal_token},
                   json={"cmd": "python3 -c " + _sh(OFFLINE_PROBE), "cwd": "/workspace", "timeout": 30,
                         "offline": True}, timeout=45).json()
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "offline code", f"the probe failed ({exc.__class__.__name__}: {exc})",
                 "docker compose logs sandbox")
        return
    seen = dict(p.split("=", 1) for p in (r.get("stdout") or "").split() if "=" in p)
    if r.get("exit_code") == 126 or not seen:
        rep.line("FAIL", "offline code", "the sandbox could not run a command offline: "
                 + ((r.get("stderr") or r.get("stdout") or "").strip()[:200]), "docker compose logs sandbox")
    elif "open" in seen.values():
        rep.line("FAIL", "offline code", "a command run offline still has " +
                 ", ".join(k for k, v in seen.items() if v == "open"),
                 "keep Settings -> Assistant -> Web -> Internet for the assistant on Allowed until this passes")
    elif seen.get("tcp") == "refused" and seen.get("udp") == "refused":
        rep.line("PASS", "offline code", f"Landlock ABI {abi} + seccomp: a command run offline cannot connect "
                 "(internet: ask first)")
    else:
        rep.line("WARN", "offline code", f"the probe did not answer as expected: {seen}", "docker compose logs sandbox")


WINDOWS_TYPED = "Søren: ÆØÅ æøå"
WINDOWS_PROBE = {
    "SelfTest.csproj": """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <UseWindowsForms>true</UseWindowsForms>
  </PropertyGroup>
</Project>
""",
    "Program.cs": """static class P
{
    [System.STAThread]
    static int Main()
    {
        var form = new System.Windows.Forms.Form { Text = "SLQ Hub self-test", Width = 320, Height = 160 };
        var box = new System.Windows.Forms.TextBox { Left = 20, Top = 14, Width = 260 };
        var close = new System.Windows.Forms.Button { Text = "Close", Left = 110, Top = 52, Width = 90 };
        int code = 2;
        close.Click += (_, _) =>
        {
            code = box.Text == "%s" ? 0 : 3;
            var said = System.Text.Encoding.UTF8.GetBytes("typed: " + box.Text + "\\n");
            using (var o = System.Console.OpenStandardOutput()) o.Write(said, 0, said.Length);
            form.Close();
        };
        form.Controls.Add(box);
        form.Controls.Add(close);
        form.ActiveControl = box;
        System.Windows.Forms.Application.Run(form);
        return code;
    }
}
""" % WINDOWS_TYPED}


def _windows(rep, c, env, hz: dict) -> None:
    """windows_app: a small Windows Forms program is built (offline where the sandbox can do that: the Windows packs
    are in the image) and run under Wine; Danish letters are typed into it and must arrive exactly, and its button,
    found by its text, closes it."""
    if not hz.get("windows"):
        rep.line("WARN", "windows programs", "the sandbox cannot run Windows programs (Wine or the Windows .NET "
                 "runtime is missing in its image)", "update the Hub; docker compose logs sandbox")
        return
    root, folder = (hz.get("root") or "/workspace").rstrip("/"), ".hub/selftest-windows"
    files = " && ".join(f"printf %s {_sh(text)} > {folder}/{name}" for name, text in WINDOWS_PROBE.items())
    req = {"target": f"{root}/{folder}", "steps": [{"type": WINDOWS_TYPED}, {"click": "Close"}],
           "out": f"{root}/{folder}/shots", "timeout": 90}
    try:
        _sandbox_exec(c, env, f"rm -rf {folder} && mkdir -p {folder} && {files}")
        r = c.post(env.sandbox_url + "/exec", headers={"X-Internal-Token": env.internal_token},
                   json={"cmd": "winshot --json " + _sh(json.dumps(req)), "cwd": root, "timeout": 420,
                         "offline": hz.get("offline") is True, "env": {"ArtifactsPath": f"{root}/{folder}/.hub/dotnet"}},
                   timeout=450).json()
        _sandbox_exec(c, env, f"rm -rf {folder}")
        res = json.loads((r.get("stdout") or "").strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "windows programs", f"the probe failed ({exc.__class__.__name__}: {exc})",
                 "docker compose logs sandbox")
        return
    rep.line(*windows_verdict(res, hz.get("offline") is True))


def windows_verdict(res: dict, offline: bool) -> tuple[str, str, str, str]:
    """(status, what, hint) for the self-test's line from winshot's result."""
    titles = [w.get("title") for s in res.get("shots") or [] for w in s.get("windows") or []]
    how = "built offline and " if offline else "built and "
    typed = next((ln[len("typed: "):] for ln in (res.get("output") or "").splitlines() if ln.startswith("typed: ")),
                 None)
    if res.get("ok") and "SLQ Hub self-test" in titles and res.get("exit_code") == 0:
        return ("PASS", "windows programs", f"a Windows Forms program {how}ran under Wine; \"{WINDOWS_TYPED}\" "
                f"typed into it arrived exactly, and its button, found by its text, closed it ({res.get('seconds')} s)", "")
    if res.get("ok") and res.get("exit_code") == 3:
        return ("FAIL", "windows programs", f"typing into a Windows program: \"{WINDOWS_TYPED}\" arrived as "
                f"\"{typed}\"", "windows_app types through HubKeys (winshot.py); docker compose logs sandbox")
    if res.get("ok") and "SLQ Hub self-test" in titles:
        return ("WARN", "windows programs", "the program ran under Wine, but clicking its Close button did not "
                f"close it: {res.get('steps')}", "windows_app can show programs; clicks by text may miss")
    return ("FAIL", "windows programs", str(res.get("error") or res)[:300], "docker compose logs sandbox")


WEB_PROBE = {
    "index.html": """<!doctype html>
<html><head><meta charset="utf-8"><title>SLQ Hub self-test</title></head>
<body><input id="name"> <button id="count">Count</button> <span id="n">0</span>
<script src="probe.js"></script></body></html>
""",
    "probe.js": """let n = 0;
document.getElementById("count").addEventListener("click", () => {
  n += 1;
  document.getElementById("n").textContent = String(n);
});
fetch("data/word.json").then((r) => r.json()).then((d) => { window.word = d.word; console.log("loaded " + d.word); });
""",
    "data/word.json": '{"word": "hello"}\n',
}
WEB_STEPS = [{"click": "#name"}, {"type": WINDOWS_TYPED}, {"click": "Count"}, {"click": "Count"},
             {"eval": "[document.getElementById('name').value, document.getElementById('n').textContent, window.word]"}]
WEB_EXPECT = [WINDOWS_TYPED, "2", "hello"]


def _web(rep, c, env, hz: dict) -> None:
    """web_app: a small page that fetch()es its own data file is opened in the sandbox's browser (offline where the
    sandbox can run code offline - the page needs nothing from the internet); Danish letters are typed into it and
    must arrive exactly, and its button, found by its text, counts two clicks."""
    if not hz.get("browser"):
        rep.line("WARN", "web pages", "the sandbox has no browser (Playwright's Chromium is missing in its image, or "
                 "does not start)", "update the Hub; docker compose logs sandbox")
        return
    root, folder = (hz.get("root") or "/workspace").rstrip("/"), ".hub/selftest-web"
    files = " && ".join(f"printf %s {_sh(text)} > {folder}/{name}" for name, text in WEB_PROBE.items())
    req = {"root": f"{root}/{folder}", "path": "index.html", "steps": WEB_STEPS, "timeout": 60,
           "out": f"{root}/{folder}/shots", "online": False}
    try:
        _sandbox_exec(c, env, f"rm -rf {folder} && mkdir -p {folder}/data && {files}")
        r = c.post(env.sandbox_url + "/exec", headers={"X-Internal-Token": env.internal_token},
                   json={"cmd": "pageshot --json " + _sh(json.dumps(req)), "cwd": root, "timeout": 120,
                         "offline": hz.get("offline") is True}, timeout=150).json()
        _sandbox_exec(c, env, f"rm -rf {folder}")
        res = json.loads((r.get("stdout") or "").strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "web pages", f"the probe failed ({exc.__class__.__name__}: {exc})",
                 "docker compose logs sandbox")
        return
    rep.line(*web_verdict(res, hz.get("offline") is True))


def web_verdict(res: dict, offline: bool) -> tuple[str, str, str, str]:
    """(status, what, detail, hint) for the self-test's line from pageshot's result."""
    if not res.get("ok"):
        return ("FAIL", "web pages", str(res.get("error") or res)[:300], "docker compose logs sandbox")
    said = next((str(s["did"])[len("value: "):] for s in res.get("steps") or []
                 if str(s.get("did") or "").startswith("value: ")), None)
    try:
        value = json.loads(said) if said else None
    except ValueError:
        value = None
    problems = [str(e.get("message")) for e in res.get("errors") or []]
    problems += [f"{f.get('url')}: {f.get('status') or f.get('error')}" for f in res.get("failed") or []]
    if problems:
        return ("FAIL", "web pages", "the self-test page went wrong in the browser: " + "; ".join(problems)[:300],
                "pageshot.py in the sandbox; docker compose logs sandbox")
    if value == WEB_EXPECT:
        how = "offline " if offline else ""
        return ("PASS", "web pages", f"a page opened {how}in Chromium fetched its own data file, \"{WINDOWS_TYPED}\" "
                f"typed into it arrived exactly, and its button, found by its text, counted two clicks "
                f"({res.get('seconds')} s)", "")
    if isinstance(value, list) and len(value) == 3 and value[0] != WINDOWS_TYPED:
        return ("FAIL", "web pages", f"typing into a page: \"{WINDOWS_TYPED}\" arrived as \"{value[0]}\"",
                "web_app types with Playwright (pageshot.py); docker compose logs sandbox")
    if isinstance(value, list) and len(value) == 3 and value[2] != "hello":
        return ("FAIL", "web pages", "the page could not fetch() its own data file (served at http://page.local/)",
                "pageshot.py in the sandbox; docker compose logs sandbox")
    steps = "; ".join(str(s.get("error") or s.get("did")) for s in res.get("steps") or [])
    return ("WARN", "web pages", f"the page opened, but did not answer as expected: {steps}"[:300],
            "web_app can show pages; clicks by text may miss")


def _comfy_folders(rep, env) -> None:
    """People's pictures: the Hub deletes ComfyUI's copies after each answer, through the mounted folders."""
    base = env.comfy_files
    if base is None:
        rep.line("WARN", "comfyui folders", "not mounted in the Hub (HUB_COMFY_FILES): copies of people's pictures "
                 "stay in comfy/output", "update: deploy/docker-compose.yml mounts them")
        return
    bad = [k for k in ("input", "output") if not (base / k).is_dir() or not os.access(base / k, os.W_OK | os.X_OK)]
    if bad:
        rep.line("WARN", "comfyui folders", f"{', '.join(str(base / k) for k in bad)} missing or not writable: "
                 "copies of people's pictures stay there", "on the VM: sudo chown -R 1000:1000 /srv/slq-hub/comfy "
                 "(HUB_ROOT/comfy)")
    else:
        rep.line("PASS", "comfyui folders", "the copies of people's pictures are deleted after each answer")


def comfy_memory(stats: dict) -> tuple[str, str, str] | None:
    """ComfyUI 0.42.3 pages model weights in and out of the card ("dynamic VRAM") on AMD from ROCm 7.14 unless told
    not to - and with it Wan 2.2 5B's videos from a picture came out as flat colours or black on the RX 7900 XTX: the
    first 512-px decode tile right, the rest not (2026-11-03, HANDOFF item 57). Off, the decode needs room ComfyUI's
    estimate leaves out (6.75 GiB for one 3D convolution with MIOpen off), which --reserve-vram 6 keeps free.
    -> (state, what, the fix) for the self-test; None for a card that is not AMD's."""
    system = stats.get("system") or {}
    device = (stats.get("devices") or [{}])[0] or {}
    if "rocm" not in str(system.get("pytorch_version") or "").lower() and "AMD" not in str(device.get("name") or ""):
        return None
    argv = [str(a) for a in system.get("argv") or []]
    fix = ("COMFY_ARGS=--disable-dynamic-vram --reserve-vram 6 in /srv/slq-hub/.env, then: sudo bash update.sh "
           "compose up -d comfyui")
    if "--disable-dynamic-vram" not in argv:
        return "WARN", "dynamic VRAM is on: videos from a picture come out as flat colours or black on this card", fix
    if "--reserve-vram" not in argv:
        return "WARN", "dynamic VRAM off without --reserve-vram: a video's decode runs out of memory", fix
    reserve = argv[argv.index("--reserve-vram") + 1] if argv.index("--reserve-vram") + 1 < len(argv) else "?"
    return "PASS", f"dynamic VRAM off, {reserve} GB kept free for decoding videos", ""


def _sandbox_exec(c: httpx.Client, env, cmd: str, timeout: int = 60) -> dict:
    r = c.post(env.sandbox_url + "/exec", headers={"X-Internal-Token": env.internal_token},
               json={"cmd": cmd, "cwd": "/workspace", "timeout": timeout}, timeout=timeout + 15)
    r.raise_for_status()
    return r.json()


def _speech(rep, c, env, cat, try_it: bool) -> None:
    """The speech service, and with --speech one sentence from each downloaded speech model (its real-time factor
    on this machine's CPU)."""
    try:
        h = c.get(env.speech_url + "/health", timeout=10).json()
    except Exception as exc:  # noqa: BLE001
        rep.line("WARN", "speech", f"not answering ({exc.__class__.__name__}) - text to speech is off",
                 "bash update.sh compose logs speech")
        return
    cpu = f", {h['cpu']}" if h.get("cpu") else ""
    rep.line("PASS", "speech", f"torch {h.get('torch')} on {h.get('threads')} CPU threads{cpu}")
    models = [e for e in cat.entries("audio") if "speech" in (e.get("abilities") or []) and cat.installed(e)]
    if not try_it:
        rep.line("SKIP", "speech models", "run with --speech to speak one sentence with each downloaded voice model"
                 if models else "none downloaded (Settings -> Models -> Sound, music and speech)")
        return
    _talk(rep, c, env, cat)
    from .audio.pipeline import role_files, speech_files
    sentences = {"da": ("Hej.", "Og her kommer en sætning mere, så farten kan måles."),
                 "en": ("Hello.", "And here is one more sentence, to measure the speed.")}
    out = Path(env.data_dir) / "selftest"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("speech-*.mp3"):                  # the samples are always the last run's
        old.unlink(missing_ok=True)
    samples = []
    def body_for(e: dict, text: str, lang: str) -> dict:
        voice = role_files(e, "voice")                  # Røst: its first voice file; Chatterbox: its built-in voice
        return {"model": {"key": e["id"], "family": e["family"], "files": speech_files(e, env.speech_models)},
                "text": text, "language": lang, "seed": 1, "format": "mp3",
                "voice": {"path": f"{env.speech_models}/{voice[0]['dest']}"}
                if voice and not role_files(e, "conds") else None, **(e.get("sampling") or {}),
                **({"style": SELFTEST_VOICE} if e.get("designs") else {})}   # VoxCPM2: a voice from words

    for e in models:
        lang = "da" if "da" in (e.get("languages") or []) else "en"
        spoken = []
        try:
            for text in sentences[lang]:                # the first loads the model, the second is the speed
                spoken.append(_say(c, env, body_for(e, text, lang)))
        except Exception as exc:  # noqa: BLE001
            rep.line("FAIL", f"speech: {e['id']}", str(exc), "bash update.sh compose logs speech")
            continue
        first, done = spoken
        secs, took = float(done["seconds"]), float(done["compute"])
        t3, dec, tokens = done.get("t3_seconds"), done.get("decoder_seconds"), done.get("tokens")
        factor = took / max(secs, 0.01)
        where = f"; T3 {tokens} tokens in {t3:.1f} s ({tokens / max(t3, 0.01):.1f}/s), decoder {dec:.1f} s" \
            if t3 is not None and dec is not None and tokens else ""
        if e.get("family") == "voxcpm2" and t3 is not None and tokens:   # no T3 and decoder of its own (0.120.2)
            where = (f"; {tokens} patches (0.16 s each) in {t3:.1f} s, decoding included; "
                     f"{h.get('voxcpm_dtype') or 'bfloat16'}")
        name = f"speech-{e['id']}.mp3"
        (out / name).write_bytes(base64.b64decode(done["audio"]))
        line = (f"{secs:.1f} s of speech in {took:.1f} s, real-time factor {factor:.2f}{where} "
                f"(loading {float(first['compute']):.0f} s)")
        if done.get("capped"):
            rep.line("WARN", f"speech: {e['id']}", line + " - it did not stop by itself (ran to its length limit): "
                     "the end is probably noise", f"listen to {name}")
        else:
            rep.line("PASS", f"speech: {e['id']}", line)
        samples.append({"file": name, "model": e["id"], "name": e.get("name") or e["id"], "text": sentences[lang][1],
                        "seconds": secs, "compute": took, "factor": round(factor, 2), "t3_seconds": t3,
                        "decoder_seconds": dec, "tokens": tokens, "capped": bool(done.get("capped"))})
    if samples:
        (out / "speech.json").write_text(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M"), "cpu": h.get("cpu"),
                                                     "threads": h.get("threads"), "samples": samples}, indent=1))
        rep.line("PASS", "speech files", f"{len(samples)} samples, the same sentence and seed with each voice model: "
                 "listen under Settings -> Assistant -> Sound")
    _speech_check(rep, c, env, cat, [e for e in models if "da" in (e.get("languages") or [])], body_for)


TALK_TEXTS = ("Hello there.", "The weather looks grey today, but it should clear up by the weekend. Shall I check?")


def _talk(rep, c, env, cat) -> None:
    """0.130.0: Talk on this machine - its voice says two sentences (the first loads it, the second is the speed), its
    ear hears the second back twice (loading, then the speed): what a turn costs before the chat model answers."""
    import base64 as b64
    import io
    import wave

    from .audio.pipeline import role_files
    ears = [e for e in cat.entries("audio") if "hear" in (e.get("abilities") or []) and cat.installed(e)]
    voices = [e for e in cat.entries("audio") if "talk" in (e.get("abilities") or []) and cat.installed(e)]
    if not ears or not voices:
        rep.line("SKIP", "talk", "download Moonshine Streaming Small and Pocket TTS (Settings -> Models -> Sound, "
                 "music and speech) for Talk in a chat")
        return

    def folder(e: dict, role: str) -> str:
        return f"{env.speech_models}/{Path(role_files(e, role)[0]['dest']).parent.as_posix()}"
    voice = voices[0]
    name = next((f["talkvoice"] for f in role_files(voice, "talkvoice")), "")
    said = []
    try:
        for text in TALK_TEXTS:
            r = c.post(env.speech_url + "/say", json={"model": {"key": voice["id"], "dir": folder(voice, "model")},
                                                      "text": text, "voice": name, "format": "wav"}, timeout=300)
            if r.status_code != 200:
                raise RuntimeError(r.text[:300])
            said.append(r)
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", f"talk: {voice['id']}", str(exc), "bash update.sh compose logs speech")
        return
    secs, took = float(said[1].headers.get("x-seconds") or 0), float(said[1].headers.get("x-compute") or 0)
    first = float(said[0].headers.get("x-total") or 0)
    rep.line("PASS" if took < secs else "WARN", f"talk: {voice['id']}",
             f"{secs:.1f} s of speech in {took:.2f} s (real-time factor {took / max(secs, 0.01):.2f}; the first "
             f"sentence {first:.1f} s with loading)" + ("" if took < secs else " - slower than real time: the answer "
                                                         "would wait between sentences"))
    with wave.open(io.BytesIO(said[1].content)) as w:          # 24 kHz 16-bit -> 16 kHz, as the page sends a turn
        rate, raw = w.getframerate(), w.readframes(w.getnframes())
    import numpy as np
    x = np.frombuffer(raw, np.int16).astype(np.float32)
    y = np.interp(np.arange(0, len(x), rate / 16000), np.arange(len(x)), x).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(y.tobytes())
    ear = next((e for e in ears if e["id"] == (cat_setting(env, "hear_model") or "")), ears[0])
    heard = []
    try:
        for _ in range(2):
            r = c.post(env.speech_url + "/hear", json={"model": {"key": ear["id"], "dir": folder(ear, "ear")},
                                                       "audio": b64.b64encode(buf.getvalue()).decode()}, timeout=300)
            if r.status_code != 200:
                raise RuntimeError(r.text[:300])
            heard.append(r.json())
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", f"talk: {ear['id']}", str(exc), "bash update.sh compose logs speech")
        return
    rep.line("PASS", f"talk: {ear['id']}", f"heard {float(heard[1]['seconds']):.1f} s in "
             f"{float(heard[1]['compute']):.2f} s (the first {float(heard[0]['total']):.1f} s with loading): "
             f"\"{heard[1]['text']}\"")


def cat_setting(env, key: str) -> str:
    """A Sound setting from settings.json (the self-test runs beside the Hub, not in it)."""
    try:
        data = json.loads((Path(env.data_dir) / "settings.json").read_text(encoding="utf-8"))
        return str(((data.get("sound") or {}).get(key)) or "")
    except (OSError, ValueError, AttributeError):
        return ""


CHECK_TEXT = "Hvor er mon Alberte og Johanne?"       # Røst v3 Turbo's "... og Joh" (0.118.0)
SELFTEST_VOICE = "A calm adult voice, clear and natural"     # VoxCPM2's sample (0.119.0)


def _speech_check(rep, c, env, cat, danish: list[dict], body_for) -> None:
    """0.118.0: the listening check on this machine - the first Danish voice model says a sentence a take of
    which once came out cut short, the check hears it back (and has it said again when it sounds cut short)."""
    from .audio.pipeline import role_files
    listen = next((e for e in cat.entries("audio") if "listen" in (e.get("abilities") or [])
                   and "da" in (e.get("languages") or []) and cat.installed(e)), None)
    if listen is None or not danish:
        rep.line("SKIP", "speech check", "download Røst v3 listening check (Settings -> Models -> Sound, music and "
                 "speech) to have Danish speech heard back" if danish else "no Danish voice model is downloaded")
        return
    folder = Path(role_files(listen, "check")[0]["dest"]).parent.as_posix()
    body = {**body_for(danish[0], CHECK_TEXT, "da"), "check": {"key": listen["id"],
                                                                "dir": f"{env.speech_models}/{folder}"}}
    try:
        done = _say(c, env, body)
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "speech check", str(exc), "bash update.sh compose logs speech")
        return
    chk = done.get("check") or {}
    if chk.get("error") or not chk.get("pieces"):
        rep.line("FAIL", "speech check", f"its model did not listen: {chk.get('error') or 'no piece was checked'}",
                 "bash update.sh compose logs speech")
        return
    line = (f"{danish[0]['id']} said \"{CHECK_TEXT}\", heard back as \"{'; '.join(chk.get('heard') or [])}\"; "
            f"said again {int(chk.get('again') or 0)}x; {float(done['seconds']):.1f} s of speech in "
            f"{float(done['compute']):.1f} s")
    if chk.get("unsure"):
        rep.line("WARN", "speech check", line + " - still sounded cut short after every try", "listen to it in a chat")
    else:
        rep.line("PASS", "speech check", line)


def _say(c, env, body: dict) -> dict:
    """One /speak request to the speech service; its "done" event (or an error with the service's words)."""
    done = None
    with c.stream("POST", env.speech_url + "/speak", json=body, timeout=900) as r:
        if r.status_code != 200:
            raise RuntimeError((r.read().decode(errors="replace") or f"HTTP {r.status_code}")[:300])
        for line in r.iter_lines():
            ev = json.loads(line) if line.strip() else {}
            if ev.get("event") in ("done", "error"):
                done = ev
    if not done or done.get("event") != "done":
        raise RuntimeError((done or {}).get("message") or "no answer")
    return done


def selftest(images: bool = False, speech: bool = False) -> int:
    env = load_env()
    rep = Report()
    print(f"SLQ Hub {env.version} self-test\n")
    hub_url = f"http://127.0.0.1:{os.environ.get('HUB_LISTEN_PORT', '8080')}"
    c = httpx.Client(timeout=20, trust_env=False)
    internal = {"X-Internal-Token": env.internal_token}

    # ---- the database
    try:
        db.configure(env.db_path)
        with db.connect() as con:
            users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        rep.line("PASS", "database", f"{env.db_path} ({users} user)")
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "database", str(exc))
        return 1

    # ---- the Hub itself
    try:
        h = c.get(hub_url + "/hub/api/health").json()
        rep.line("PASS", "hub", f"version {h.get('version')}")
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "hub", f"no answer on {hub_url} ({exc.__class__.__name__})",
                 "docker compose logs hub")

    # ---- the GPU, through the llm container's supervisor
    try:
        g = c.get(env.llm_url + "/gpu", headers=internal).json()
        total = g.get("vram_total") or 0
        if total > 8 * 1024**3:
            rep.line("PASS", "gpu", f"{total / 1024**3:.1f} GB VRAM, {(g.get('vram_used') or 0) / 1024**3:.1f} GB used")
        else:
            rep.line("FAIL", "gpu", f"the llm container sees no usable GPU ({g})",
                     "check /dev/kfd and /dev/dri in the VM, RENDER_GID in .env, and amdgpu (docs/INSTALL.md)")
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "gpu", f"the llm supervisor does not answer ({exc.__class__.__name__})",
                 "docker compose logs llm")

    # ---- models on disk
    cat = Catalog(env.models_dir, env.data_dir / "models.override.json")
    missing = [e["id"] for g in GROUPS for e in cat.entries(g)
               if e.get("default") and not cat.installed(e)]
    if missing:
        rep.line("WARN", "models", "not downloaded: " + ", ".join(missing),
                 "Settings -> Models in the UI, or: python3 tools/models.py pull --defaults")
    else:
        rep.line("PASS", "models", "all default models are downloaded")

    # ---- the sandbox and its isolation
    try:
        hz = c.get(env.sandbox_url + "/health").json()
        res = _sandbox_exec(c, env, "python3 --version && node --version && tesseract --version 2>&1 | head -1; "
                                    "dotnet --version 2>/dev/null | sed 's/^/.NET /'")
        tools = " / ".join(x.strip() for x in res["stdout"].splitlines()[:4])
        if hz.get("uid") == 0:
            rep.line("FAIL", "sandbox", "runs as root", "the sandbox image must run as uid 1000")
        else:
            rep.line("PASS", "sandbox", f"uid {hz.get('uid')}: {tools}")
        targets = [("172.31.250.10", 8080)] + [(ip, 81) for ip in env.trusted_proxies]
        targets += [("1.1.1.1", 443)]
        probe = _sandbox_exec(c, env, "python3 -c " + _sh(ISOLATION_PROBE) + " " + _sh(json.dumps(targets)))
        seen = json.loads(probe["stdout"].strip().splitlines()[-1])
        leaks = [k for k, v in seen.items() if not k.startswith("1.1.1.1") and v in ("open", "refused")]
        if leaks:
            rep.line("FAIL", "sandbox isolation", "the sandbox reaches " + ", ".join(leaks),
                     "systemctl status slq-hub-firewall; sudo bash deploy/firewall/slq-hub-firewall.sh")
        else:
            rep.line("PASS", "sandbox isolation", "no access to the Hub or the LAN")
        if seen.get("1.1.1.1:443") == "open":
            rep.line("PASS", "sandbox internet", "can reach the internet (pip, npm, web)")
        else:
            rep.line("WARN", "sandbox internet", f"1.1.1.1:443 is {seen.get('1.1.1.1:443')}",
                     "the agent cannot install packages; check the VM's outbound network")
        _confinement(rep, c, env, hz)
        _offline(rep, c, env, hz)
        _windows(rep, c, env, hz)
        _web(rep, c, env, hz)
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "sandbox", f"{exc.__class__.__name__}: {exc}", "docker compose logs sandbox")

    # ---- web search
    try:
        r = c.get(env.searxng_url + "/search", params={"q": "open source", "format": "json"}, timeout=30)
        n = len(r.json().get("results") or [])
        rep.line("PASS" if n else "WARN", "web search", f"{n} results",
                 "SearXNG answered without results; its engines may be rate-limited - try again later")
    except Exception as exc:  # noqa: BLE001
        rep.line("FAIL", "web search", f"SearXNG does not answer ({exc.__class__.__name__})",
                 "docker compose logs searxng")

    # ---- ComfyUI
    try:
        st = c.get(env.comfy_url + "/system_stats").json()
        dev = (st.get("devices") or [{}])[0]
        rep.line("PASS", "comfyui", f"{dev.get('name', '?')}, torch {st.get('system', {}).get('pytorch_version')}")
        memory = comfy_memory(st)
        if memory:
            rep.line(memory[0], "comfyui memory", memory[1], memory[2])
    except Exception as exc:  # noqa: BLE001
        rep.line("WARN", "comfyui", f"not answering ({exc.__class__.__name__}) - image tools are off",
                 "docker compose logs comfyui")
    _comfy_folders(rep, env)
    _speech(rep, c, env, cat, speech)

    # ---- the model, through the Hub's own API (and its queue)
    key = auth.create_api_key(f"selftest-{os.getpid()}-{int(time.time())}", "interactive", "")
    api = {"Authorization": f"Bearer {key['key']}"}
    try:
        models = cat.llm_models()
        default = json.loads((env.data_dir / "settings.json").read_text()).get("models", {}).get("default") \
            if (env.data_dir / "settings.json").is_file() else None
        default = default or next((m["id"] for m in models if m.get("default")), None)

        def resident() -> str | None:        # the model on the card now (the Hub preloads the default)
            try:
                ms = c.get(hub_url + "/api/ps", headers=api, timeout=30).json().get("models") or []
                return ms[0].get("model") if ms else None
            except Exception:  # noqa: BLE001
                return None

        def vram_used() -> float | None:
            try:
                return (c.get(env.llm_url + "/gpu", headers=internal, timeout=10).json().get("vram_used") or 0) / 1024**3
            except Exception:  # noqa: BLE001
                return None

        was_loaded = default is not None and resident() == default
        t0 = time.monotonic()
        r = c.post(hub_url + "/v1/chat/completions", headers=api, timeout=900, json={
            "model": default, "max_tokens": 64, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": "Reply with the single word: OK"}]})
        secs = time.monotonic() - t0
        if r.status_code != 200:
            rep.line("FAIL", "chat model", f"{default}: HTTP {r.status_code} {r.text[:200]}",
                     "docker compose logs llm; Settings -> System -> logs")
        else:
            body = r.json()
            text = (body["choices"][0]["message"].get("content") or "").strip()
            tps = (body.get("timings") or {}).get("predicted_per_second")
            detail = (f"{default} answered {text[:20]!r} in {secs:.1f} s "
                      f"({'already loaded' if was_loaded else 'incl. loading'})")
            if tps:
                detail += f", {tps:.0f} tokens/s"
            used = vram_used()
            if used:
                detail += f"; {used:.1f} GB VRAM in use"
            rep.line("PASS" if "OK" in text.upper() else "WARN", "chat model", detail)
        r = c.post(hub_url + "/v1/embeddings", headers=api, timeout=300, json={"model": "embed-text", "input": "hello"})
        if r.status_code == 200:
            rep.line("PASS", "embeddings", f"{len(r.json()['data'][0]['embedding'])} dimensions")
        else:
            rep.line("WARN", "embeddings", f"HTTP {r.status_code} {r.text[:150]} - libraries will not index")
        if images:
            t0 = time.monotonic()
            r = c.post(hub_url + "/v1/images/generations", headers=api, timeout=900, json={
                "prompt": "a red apple on a wooden table, photo", "size": "512x512", "quality": "low",
                "response_format": "b64_json"})
            if r.status_code == 200 and r.json().get("data"):
                rep.line("PASS", "image generation", f"{time.monotonic() - t0:.1f} s (incl. switching the card)")
            else:
                rep.line("FAIL", "image generation", f"HTTP {r.status_code} {r.text[:200]}",
                         "docker compose logs comfyui")
        else:
            rep.line("SKIP", "image generation", "run with --images to try one")
    except httpx.HTTPError as exc:
        rep.line("FAIL", "chat model", f"{exc.__class__.__name__}: {exc}")
    finally:
        auth.delete_api_key(key["id"])

    print()
    if rep.failed:
        print(f"{RED}{rep.failed} check(s) failed{END}, {rep.warned} warning(s).")
        return 1
    print(f"{GREEN}All checks passed{END}" + (f", {rep.warned} warning(s)." if rep.warned else "."))
    return 0


def _sh(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def set_password(user: str | None) -> int:
    env = load_env()
    db.configure(env.db_path)
    user = user or env.admin_user
    if sys.stdin.isatty():
        pw = getpass.getpass(f"New password for {user}: ")
        if pw != getpass.getpass("Again: "):
            print("The passwords differ.")
            return 1
    else:
        pw = sys.stdin.readline().rstrip("\n")
    if len(pw) < 10:
        print("Use at least 10 characters.")
        return 1
    if not auth.set_password(user, pw):
        print(f"There is no user {user!r}.")
        return 1
    print(f"Password changed for {user}; all sessions are signed out.")
    return 0


def create_key(name: str, priority: str) -> int:
    env = load_env()
    db.configure(env.db_path)
    k = auth.create_api_key(name, priority, "")
    print(k["key"])
    print(f"(an API key for {name}, priority {priority} - it is shown only now)", file=sys.stderr)
    return 0


def list_keys() -> int:
    env = load_env()
    db.configure(env.db_path)
    for k in auth.list_api_keys():
        print(f"{k['id']:4}  {k['name']:24} {k['priority']:12} {k.get('prefix', '')}  last used {k.get('last_used') or '-'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.cli", description="SLQ Hub command line")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("selftest", help="check every service and answer one question")
    st.add_argument("--images", action="store_true", help="also generate one image")
    st.add_argument("--speech", action="store_true", help="also speak one sentence with each speech model")
    sp = sub.add_parser("set-password", help="set a user's password")
    sp.add_argument("user", nargs="?")
    ck = sub.add_parser("create-key", help="create an API key for an app")
    ck.add_argument("name")
    ck.add_argument("--priority", default="normal", choices=["interactive", "normal", "background"])
    sub.add_parser("keys", help="list API keys")
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return selftest(a.images, a.speech)
    if a.cmd == "set-password":
        return set_password(a.user)
    if a.cmd == "create-key":
        return create_key(a.name, a.priority)
    return list_keys()


if __name__ == "__main__":
    sys.exit(main())
