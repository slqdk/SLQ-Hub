"""An episode, exported for troubleshooting (0.124.0, Søren: "Måske du kan lave en export til troubleshooting,
ligesom i chats.. så kan jeg sende den til dig" - after the lips of a talking shot seemed to move too slowly).

A ZIP with everything the Hub knows about one episode, for finding out why it came out as it did: the series as
stored (this episode only), the page's view of it (states, reasons, jobs, errors), the models it uses and their
settings, where everything goes in the cut (the timeline, the overlays, ffmpeg's command), each talking shot's voice
track (where its lines start, the command that joins them) and the speech-to-video graph as the Hub builds it, the
media - the lines' takes, the clips, the film, the keyframes, the effects, the theme, the voices made from words - and
ComfyUI's recent log. Never a key or a token.

The media fit one message to Claude by default (about 28 MB, the most telling first: the lines, the talking clips,
the other clips, the film); `full` takes everything up to 400 MB. What is left out is listed, with why.
"""
from __future__ import annotations

import asyncio
import io
import json
import zipfile
from datetime import datetime, timezone

from . import cut as C
from .common import _by_id

FORMAT = 1
BUDGET = 28 * 1024 * 1024                  # what one upload to a chat takes
FULL_BUDGET = 400 * 1024 * 1024
SETTINGS = ("models", "images", "video", "sound", "queue")    # no keys or tokens live in these
STORED = (".png", ".jpg", ".jpeg", ".webp", ".mp3", ".mp4", ".flac", ".ogg", ".m4a", ".wav")
LOG_LINES = 3000


def _slug(text: str) -> str:
    from ..chats.export import slug
    return slug(text)


def filename(episode: dict) -> str:
    return f"episode-{episode['id']}-{_slug(episode.get('title') or '')}-{datetime.now(timezone.utc):%Y-%m-%d}.zip"


def _media(series: dict, episode: dict) -> list[dict]:
    """The episode's files, the most telling first: (what it is, where it goes in the ZIP, the series' path)."""
    out: list[dict] = []

    def add(what: str, zip_name: str, rel: str | None, rank: int) -> None:
        if rel:
            out.append({"what": what, "zip": zip_name, "file": rel, "rank": rank})

    for n, sh in enumerate(episode["shots"], 1):
        for k, ln in enumerate(sh.get("lines") or [], 1):
            c = _by_id(series.get("cast") or [], ln.get("who") or "")
            name = _slug(c["name"] if c else "narrator")             # a line of no one in the cast: the narrator's
            add(f"shot {n}, line {k} ({ln.get('text', '')[:60]})", f"files/shot{n}/line{k}-{name}.mp3",
                (ln.get("audio") or {}).get("file"), 0)
        clip = sh.get("clip") or {}
        talking = bool(clip.get("talk"))
        add(f"shot {n}'s clip" + (" (talking)" if talking else ""),
            f"files/shot{n}/clip{'-talking' if talking else ''}.mp4", clip.get("file"), 1 if talking else 2)
    add("the film (the cut)", "files/final.mp4", (episode.get("final") or {}).get("file"), 3)
    for n, sh in enumerate(episode["shots"], 1):
        add(f"shot {n}'s keyframe", f"files/shot{n}/keyframe{_ext(sh.get('keyframe') or '')}", sh.get("keyframe"), 4)
        add(f"shot {n}'s effect", f"files/shot{n}/effect.mp3", (sh.get("sfx") or {}).get("file"), 5)
    # 0.128.0: what the keyframes are made from - the sheets of those in the shots, the sets' pictures
    in_shots = {cid for sh in episode["shots"] for cid in sh.get("characters") or []}
    places = {sh.get("set") for sh in episode["shots"] if sh.get("set")}
    for c in series.get("cast") or []:
        if c.get("id") in in_shots and c.get("sheet"):
            add(f"{c.get('name')}'s sheet", f"files/cast/{_slug(c.get('name') or c['id'])}{_ext(c['sheet'])}",
                c["sheet"], 5)
    for k in series.get("sets") or []:
        if k.get("id") in places and k.get("picture"):
            add(f"the set {k.get('name')}", f"files/sets/{_slug(k.get('name') or k['id'])}{_ext(k['picture'])}",
                k["picture"], 5)
    add("the theme", "files/theme.mp3", C.theme_of(series)["file"], 6)
    whos = {ln.get("who") for sh in episode["shots"] for ln in sh.get("lines") or []}
    for c in series.get("cast") or []:
        if c.get("id") not in whos:
            continue
        own = (c.get("character_voice") or {}).get("file") if c.get("character") else None
        if own:                                 # 0.127.0: a character's voice, kept with the character
            add(f"{c.get('name')}'s voice (its character's)", f"files/voices/{_slug(c.get('name') or c['id'])}.wav",
                f"{c['character']}/{own}", 6)
            out[-1]["character"] = True
        elif c.get("voice_clip") and not c.get("character"):
            add(f"{c.get('name')}'s voice", f"files/voices/{_slug(c.get('name') or c['id'])}{_ext(c['voice_clip'])}",
                c["voice_clip"], 6)
    st = series.get("style") or {}
    if st.get("narrator_clip"):
        add("the narrator's voice", f"files/voices/narrator{_ext(st['narrator_clip'])}", st["narrator_clip"], 6)
    add("the preview (the clips joined, no sound)", "files/preview.mp4", (episode.get("preview") or {}).get("file"), 7)
    for n, sh in enumerate(episode["shots"], 1):
        for k, take in enumerate(sh.get("takes") or [], 1):
            add(f"shot {n}'s clip, {k} before", f"files/shot{n}/take{k}.mp4", take.get("file"), 8)
    return sorted(out, key=lambda f: f["rank"])


def _ext(path: str) -> str:
    dot = path.rfind(".")
    return path[dot:].lower() if dot > path.rfind("/") else ""


def _talking(studio, series: dict, episode: dict) -> list[dict]:
    """Each talking shot: its voice track (where the speaker's lines start, ffmpeg's command that joins them, as long
    as the shot) and the speech-to-video graph as the Hub builds it now, with the clip's seed and size."""
    from ..video import pipeline as V
    from ..video import workflows as W
    from .studio import talk_prompt, talk_quality
    video = studio.hub.extras.get("video")
    out = []
    for n, sh in enumerate(episode["shots"], 1):
        if not sh.get("talk"):
            continue
        item: dict = {"shot": n, "talker": C.talker(series, sh), "seconds": sh.get("seconds")}
        try:
            lines = C.talk_lines(series, sh)
            item["voice_lines"] = [{"start": p["start"], "length": p["length"], "text": p["line"].get("text"),
                                    "take": (p["line"].get("audio") or {}).get("file"),
                                    "take_seconds": (p["line"].get("audio") or {}).get("seconds")} for p in lines]
            item["voice_command"] = C.voice_command(lines, float(sh["seconds"]))
            frames = max(1, int(round(float(sh["seconds"]) * W.S2V_FPS)))
            entry = video.chosen(V.SPEECH) if video is not None and video.available(V.SPEECH) else None
            settings = (entry or {}).get("settings") or {}
            chunk = int(settings.get("chunk") or 77)
            chunks = W.s2v_chunks(frames, chunk)
            item["s2v"] = {"fps": W.S2V_FPS, "frames_wanted": frames, "chunk": chunk, "chunks": chunks,
                           "frames_made": min(frames, W.s2v_made(chunks, chunk)),
                           "model": (entry or {}).get("name"), "settings": settings}
            clip = sh.get("clip") or {}
            if entry and clip.get("talk"):
                quality = talk_quality(series)
                item["s2v"]["quality"] = quality
                mode = settings.get(quality) or {}
                steps = int(mode.get("steps") or (4 if quality == "fast" else 20))
                item["s2v"]["graph_now"] = W.wan_s2v(
                    prompt=talk_prompt(series, sh), frames=frames, width=int(clip.get("width") or 0),
                    height=int(clip.get("height") or 0), seed=int(clip.get("seed") or 0), image="(the keyframe)",
                    audio="(the voice track)", steps=steps, cfg=float(mode.get("cfg") or 1.0),
                    shift=float(settings.get("shift") or 8.0), sampler=str(settings.get("sampler") or "uni_pc"),
                    scheduler=str(settings.get("scheduler") or "simple"), chunk=chunk,
                    unet=V.comfy_name(entry, "unet"), audio_encoder=V.comfy_name(entry, "audio_encoder"),
                    text_encoder=V.comfy_name(entry, "text_encoder"), vae=V.comfy_name(entry, "vae"),
                    lora=V.comfy_name(entry, "lora") if quality == "fast" else None)
        except Exception as exc:  # noqa: BLE001 - the rest of the bundle is still worth having
            item["error"] = f"{type(exc).__name__}: {exc}"
        out.append(item)
    return out


def _cut(series: dict, episode: dict) -> dict:
    """Where everything goes in the cut, and ffmpeg's command for it, as the Hub makes them now."""
    out: dict = {}
    try:
        tl = C.timeline(series, episode)
        out["timeline"] = tl
        first = next((sh["clip"] for sh in episode["shots"] if sh.get("clip")), None)
        if first:
            w, h = int(first["width"]), int(first["height"])
            overlays = C.overlay_items(series, episode, tl, w, h, "bg.png" if tl["end"] else None)
            out["overlays"] = overlays
            out["command"] = C.cut_command(tl, w, h, overlays, bool(C.theme_of(series)["file"] and tl["cut"]["music"]))
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


async def bundle(studio, sid: str, eid: str, full: bool = False) -> tuple[str, bytes]:
    """(the ZIP's name, the ZIP) for one episode."""
    from ..gpu import comfy_log
    hub = studio.hub
    series = studio.load(sid)
    episode = _by_id(series["episodes"], eid)
    if episode is None:
        from .common import MovieError
        raise MovieError("No such episode.", 404)
    stored = {**series, "episodes": [episode]}
    detail = studio.detail(sid)
    keys = {k for k in detail.get("jobs", {}) | detail.get("errors", {})
            if k.endswith(f":{eid}") or k == "theme" or k.startswith("voice:")}
    view = {"episode": next((e for e in detail["episodes"] if e["id"] == eid), None),
            "audio": detail.get("audio"), "jobs": {k: v for k, v in detail.get("jobs", {}).items() if k in keys},
            "errors": {k: v for k, v in detail.get("errors", {}).items() if k in keys}}
    try:
        env = studio.env(series)
    except Exception as exc:  # noqa: BLE001
        env = {"error": f"{type(exc).__name__}: {exc}"}
    talking = _talking(studio, series, episode)
    cut = _cut(series, episode)
    settings = {name: hub.settings.get(name) for name in SETTINGS}
    media = _media(series, episode)
    log = await asyncio.to_thread(comfy_log.tail, hub.env.comfy_log, LOG_LINES)
    budget = FULL_BUDGET if full else BUDGET
    version = hub.env.version

    def build() -> bytes:
        buf = io.BytesIO()
        total = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            lib = hub.extras.get("characters")
            for f in media:
                try:
                    rel = f.pop("file")
                    if f.pop("character", False):
                        cid, _, rel = rel.partition("/")
                        p = lib.file(cid, rel)
                    else:
                        p = studio.file(sid, rel)
                    size = p.stat().st_size
                except Exception:  # noqa: BLE001 - gone, or never there
                    f["skipped"] = "not on the Hub any more"
                    continue
                f["size"] = size
                if total + size > budget:
                    f["skipped"] = "too big for the bundle" + ("" if full else " (full=1 takes up to 400 MB)")
                    continue
                total += size
                z.writestr(f["zip"], p.read_bytes(), compress_type=zipfile.ZIP_STORED
                           if _ext(f["zip"]) in STORED else zipfile.ZIP_DEFLATED)
            for f in media:
                f.pop("rank", None)
                if f.get("skipped"):
                    f.pop("zip", None)
            doc = {"exported": {"app": "SLQ Hub", "version": version, "format": FORMAT, "full": full,
                                "at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                   "series": stored, "view": view, "env": env, "settings": settings, "files": media}
            z.writestr("episode.json", json.dumps(doc, ensure_ascii=False, indent=1, default=str))
            z.writestr("cut.json", json.dumps(cut, ensure_ascii=False, indent=1, default=str))
            z.writestr("talking.json", json.dumps(talking, ensure_ascii=False, indent=1, default=str))
            z.writestr("logs/comfyui.txt", log if log is not None else "(no ComfyUI log yet)\n")
            z.writestr("README.txt", README.format(title=episode.get("title") or "", id=eid,
                                                   series=series.get("name") or "", version=version,
                                                   at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                                                   mb=round(total / 1024 / 1024, 1)))
        return buf.getvalue()

    return filename(episode), await asyncio.to_thread(build)


README = """SLQ Hub - episode export for troubleshooting
Episode {id} "{title}" of the series "{series}", exported {at} from SLQ Hub {version}.

episode.json        the series as stored, with this episode only (its shots, lines and their takes,
                    clips, stamps, the cut's settings); "view": the page's view of it (states, the
                    reasons a button is grey, the jobs and errors); "env": the models it uses now;
                    "settings": the Hub's picture, video and sound settings (no keys or tokens);
                    "files": what is in files/, and what was left out and why
cut.json            where everything goes in the cut (the timeline), the overlays (bubbles, captions,
                    the end card) and ffmpeg's command for the cut, as the Hub makes them now
talking.json        each talking shot: where the speaker's lines start in its voice track, ffmpeg's
                    command that joins them (the track is as long as the shot), and the speech-to-
                    video graph as the Hub builds it now with the clip's seed and size
logs/comfyui.txt    ComfyUI's recent log
files/              {mb} MB of media: shot<n>/ (line takes, the clip, the keyframe, the effect),
                    the film, cast/ and sets/ (the pictures keyframes are combined from), the
                    theme, voices/ (the voices, made from words or real), the preview
"""
