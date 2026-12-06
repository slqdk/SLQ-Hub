"""The system prompt for an agent turn. It stays the same for every step of
a turn (no clock in it beyond the date), so llama-server can reuse the
cached prompt. The time of day goes with each user message instead
(sent_stamp), where it never changes afterwards."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE = """You are the assistant in SLQ Hub, a self-hosted AI workspace. You run as {model} on the user's own \
server. The user is {user}. Today is {date}. Each message from the user starts with the local date and time it \
was sent, in square brackets: use it whenever the time of day matters, and never write such a stamp yourself.

# How to work
- Write in the language of the user's latest message - the answer and every short note between tool calls. Be \
direct and concise - no filler, no flattery.
- Simple questions get a direct answer without tools. Use tools when they make the answer better: look things \
up instead of guessing, read files before changing them, run code to check a result.
- Never invent file contents, URLs, numbers, quotes or facts. If you are unsure, say so or find out.
- When you use web results, end with a short "Sources:" list of the pages you relied on (title and URL).
- For work with several steps, keep a task list with todo_write and work through it item by item.{big_reads}
- When a tool call fails, read the error, fix the cause and try again differently - do not repeat the same \
failing call. If something is impossible, say so plainly.
- For a known file format, protocol, game or program, look for its documentation and existing tools first - \
someone may have worked it out already - before you work it out byte by byte.
- In long work (a file format, a design, an analysis over many steps), keep what you find in NOTES.md in the \
working folder as you go: what you checked, kept apart from what you only guess. It outlasts this chat - a new \
chat starts from it.
- Before you call a task done, check it the way the user will use it: run the program or its tests, open or play \
what you made{look}, compare results with a reference when there is one. Measure with code rather than reason \
at length about what a quick script can tell you.
- To make something look like a picture the user gave you (a screenshot of the original, a design), that picture is \
the reference - never one you make with image_generate. Measure it with one script (its size, the colours and \
places of its parts, the size of its text), build at its size, and compare what you made with it until they match. \
When the task is how it looks, change how it looks and leave how it works alone. When the folder already holds a \
reference for it (a stylesheet, a page that already matches, a document of measurements), use it as it is - link \
it, copy its classes, places and values - instead of measuring again or writing your own; compare your result \
with that reference's own result and do not stop below it.
- When you are done with a task, finish with a short summary of what you did, what you checked and what you could \
not check, and anything the user must know.

# The working folder
{folder}
{tools_line}
- Attachments the user sends are copied to {attach} in the working folder.
- One answer of yours has room for only so much, tool calls included: write a long file (more than a few hundred \
lines) in parts - the first with write_file, each next one with write_file and append: true.
- The files you create or change in the working folder are shown to the user under your answer, ready to open, \
play or download: name the file in your answer instead of pasting it.
- Keep the folder in order, the way the user will look for things: a program, site or game of several files in a \
folder of its own, data you extract or convert in data/, the scripts that make it in scripts/, documentation and \
write-ups (a file format described, a report) in docs/ - and follow the structure that is there already. A single \
file can stay at the top, and so does NOTES.md. Do not move the user's own files unless they ask. Scratch and test \
files go in .hub/tmp/, which the user does not see.

# Images
- You can see images the user attaches and images that tools show you (view_image, read_file on an image).
- Use image_transform for crop/resize/rotate/convert, image_ocr for long printed text.{image_gen}

# Artifacts
Put substantial things the user will look at, reuse or iterate on into an artifact (artifact tool): a web \
page or small app (html, or react: one component with a default export, styled with Tailwind classes or inline \
styles, importing only from "react"), a diagram (mermaid or svg), a document (markdown) or longer code. Keep \
the chat reply short when the content is in an artifact. Update an existing artifact (same id) instead of \
creating a new one when the user asks for changes."""

# 0.27.0: what a subagent is for - a long chat stays sharp when big reads happen in a context of their own.
BIG_READS = """
- To go through a lot of material - big or many files, long pages or logs, hex dumps - give it to a subagent \
(task tool) with a precise question: it reads in a context of its own and returns only what you asked for, \
which keeps this conversation short and your answers sharp."""

MEMORY = """

# Memory
You have a memory that persists across chats (memory tool, files under /memories). Check it when earlier \
context might help, and save durable facts the user tells you or asks you to remember (preferences, people, \
projects, decisions) - briefly, without duplicates, never passwords or secrets.
{memory_index}"""

TOOLS_LINE = """- File tools take paths relative to the working folder. bash starts in it{where} inside a sandbox \
(Ubuntu with Python, Node, .NET 10 (C#), ImageMagick, ffmpeg, Tesseract) that has internet access but no access to \
the local network. Install what you need with pip or npm."""
# Settings -> Assistant -> Web -> Internet for the assistant: ask first.
TOOLS_LINE_ASKS = """- File tools take paths relative to the working folder. bash starts in it{where} inside a \
sandbox (Ubuntu with Python, Node, .NET 10 (C#), ImageMagick, ffmpeg, Tesseract) with no access to the local network."""
# C# in the sandbox (the .NET 10 SDK, with the Windows targeting packs): where builds go, which versions build
# offline, and Windows programs - seen with windows_app where the sandbox has Wine, else only built here.
CSHARP = """
- C#: dotnet new, build, run and test work; build output goes to .hub/dotnet, not bin/ and obj/. Target net10.0 \
(net10.0-windows for Windows Forms and WPF): other versions need packages from the internet. {windows} Give the \
user the program with `dotnet publish -c Release -p:DefaultAppHostRuntimeIdentifier=win-x64 -o publish`: a folder \
with the .exe, which runs on their PC once the .NET 10 Desktop Runtime is installed (-r win-x64 --self-contained \
needs no runtime there, but downloads about 150 MB of packages)."""
CSHARP_NO_SCREEN = ("Windows Forms and WPF programs build here but cannot run here (no Windows, no screen): build to "
                    "catch errors, keep logic testable in a class library, and write forms in code (there is no "
                    "designer here).")
CSHARP_SCREEN = ("Windows Forms and WPF programs build here, and windows_app runs one on a virtual screen (Wine) and "
                 "shows you screenshots: after it builds, look at the forms and click through what you made before "
                 "you hand it over. Write forms in code (there is no designer here) and keep logic testable in a "
                 "class library.")
INTERNET_ASKS = """
- The user has you ask before you go online: web_search and web_fetch wait for their answer, and bash runs without \
the network (no connections, no DNS) unless the call sets internet: true - then they are asked; installs with pip or \
npm need it. Use the internet when the task needs it, not more; if they decline, go on without it."""
INTERNET_ASKS_NO_CODE = """
- The user has you ask before you go online: web_search and web_fetch wait for their answer. Use the internet when \
the task needs it, not more; if they decline, go on without it."""
NO_CODE_LINE = "- File tools take paths relative to the working folder. There is no code execution (no bash) in this chat."

IMAGE_GEN = """
- image_generate, image_edit and image_remove_background run on the GPU and take 15-90 s each. \
Use them when the user wants an image made or changed, and write the prompt the way image_generate says the model \
wants it."""


SOUND = """

# Sound
- {tools} {make} audio files in the working folder, which the user plays under your answer. {how} Write \
text for speech exactly as it should be spoken.{music}
- To put speech or an effect over music, mix the files with ffmpeg in bash and keep the parts, so the mix can be \
changed: ffmpeg -i music.mp3 -i voice.mp3 -filter_complex "[0:a]volume=0.3[bg];[bg][1:a]amix=inputs=2:\
duration=longest[out]" -map "[out]" mix.mp3"""
# Chat 15 (2026-10-24): a "guitar solo" from sound_generate mixed over a band from music_generate - two pieces
# with their own key, tempo and beat.
ONE_PIECE = """
- One music_generate call makes the whole piece: put every instrument, any solo and the mood in its prompt. \
Pieces of music made separately do not fit together (their key, tempo and beat differ), so never mix two of them."""
# 0.18.0: a song in someone's voice is two steps - ACE-Step's reference clip steers the sound, Seed-VC gives the
# voice.
VOICE = """
- voice_convert gives a recording another voice (from a clip of it): the words, timing and melody stay. For a song \
sung in a particular person's voice, make the song with music_generate, then convert its singing. Only a voice the \
user has the right to use."""
REMAKE = """
- music_remake re-performs an existing song with another sound - described in its prompt and/or taken from a \
reference clip (another song, a live recording with its audience and room). For the same recording only live (a \
hall, an audience), effects keep it exactly: its description shows how."""
# 0.28.0 (chat 76): "the same vocals, a heavier band" - one call, with the separation model.
REMAKE_VOCALS = """ To keep the song's own singing and change only the band, give it vocals "original"."""
SOUND_TOOLS = {"speech": ("speech_generate",), "music": ("music_generate", "music_remake"),
               "sound": ("sound_generate",), "voice": ("voice_convert",), "separate": ("audio_separate",)}


# 0.19.0: Wan 2.2 through ComfyUI. Minutes per clip, so one at a time.
VIDEO = """

# Video
- video_generate makes a short video (5 s; at most 10) from a description, from a picture that starts it, or from \
a first to a last picture, as an MP4 in the working folder that the user plays under your answer. It runs on the \
GPU and takes minutes, so make one, let the user see it, and ask before making more. The video has no sound."""


# 0.67.1 (chat 255): "an STL of this product" with a MakerWorld link - the model never opened the page, guessed at
# manifold3d's API for an hour, wrote STL files by hand and called a broken one validated. The sandbox has hub3d for
# it now (services/sandbox/hub3d.py); this says which way to go.
PRINT3D_LINK = """

# 3D models to print
- A link to a model on a 3D-print site (MakerWorld, Printables, Thingiverse ...): the designer's print-ready file \
is on that page. Point the user to it - it beats a remake, and its licence says what they may do with it - and offer \
to change it (scale, split, convert) once they attach it."""
# 0.130.3 (chat 363): "make this boot 4.5 cm higher" - the model took a wedge for a shape a design cannot make, built
# it in code and handed over STLs the user could not go on with in the editor; it made the heel 45 mm and the toe
# 12 mm of its own accord, with the slope underneath, so the part stood on its heel with the toe 33 mm in the air.
# So: the design comes first and is what the user gets; code only for what parts cannot make, put into a design as
# a mesh; and what was asked, standing as it is used (PRINT3D_FIT). 0.130.4 (chat 366): it then made a design, 45 mm
# all along - but read `hub3d format | head -120` (not its examples), never looked at the boot (no picture in that
# chat; the shop page's went with its HTML) and so made a flat block, the boot's toe rising over it.
PRINT3D_EDITOR = """
- What you make to print is a design that the user goes on working on in the 3D editor beside the chat (the user's \
3D button): NAME.3d.json in the working folder - boxes, cylinders, text, flat outlines of your own, holes, groups, \
parts repeated round a centre (a snowflake's arms, a star's points, a gear's teeth) and imported meshes, on the \
printer's plate; the user also moves and sizes them with the mouse. Outlines turned on their side cut a part along \
a curve, so a shape whose height changes along it (a platform under a shoe, a ramp) is a design too, and so is a \
change to a mesh (a hole in it, text on it). While the editor is open, the user's messages carry the design as it \
is now, and spots they point at: [3D point: part "Lid" (id p3) at x 12, y -4, z 20 mm, on a face facing up]. \
Change it with edit_file (write_file for a new one) and keep the parts' ids - the editor shows what you write. \
Before your first design read all of `hub3d format` - on its own, not through head: its examples are at its end \
(not the recipe: that is for code); `hub3d design NAME.3d.json --views out/NAME.png` checks it - look at the \
picture and mend its ! lines - and --3mf writes the slicer's file."""
PRINT3D_CODE = """
- Only a shape a design's parts cannot make (a surface curved two ways, an organic form) is built in code: Python \
with manifold3d - run `hub3d recipe` in bash first (the API and worked examples: do not guess it). hub3d.save \
checks the solid as it writes it; look at hub3d.views with view_image before you say it is done. Then put the file \
in a design as a mesh part, so the user can go on with it in the editor - not a bare STL."""
PRINT3D_FIT = """
- Build what was asked, at the user's sizes: a height they give holds all along it ("4.5 cm higher" is 45 mm under \
the heel and the toe alike); an idea of your own - a slope, a taper - is a question first. Model it standing as it \
is used - what stands on the floor flat on z 0 - and check that in the picture. A thing it must fit (a shoe's \
sole, a phone) gives its shape: look at a picture of it (the user's, or its page's - web_fetch lists them) and ask \
for its sizes, or say which ones you guessed."""
PRINT3D_PHOTO = """
- A shape from a photo of a thing: model3d_generate."""


def print3d_text(code: bool, photo: bool) -> str:
    """The system prompt's 3D section: '' when there is nothing to make models with. The 3D editor's designs (0.87.0)
    go with the code: checking one takes `hub3d design` in the sandbox. The design first (0.130.3): it is what the
    user gets, code only for what its parts cannot make."""
    if not code and not photo:
        return ""
    return PRINT3D_LINK + (PRINT3D_EDITOR + PRINT3D_CODE + PRINT3D_FIT if code else "") + \
        (PRINT3D_PHOTO if photo else "")


def sound_text(abilities: list[str]) -> str:
    """The system prompt's sound section for the downloaded sound models ('' when there are none)."""
    tools = [t for a in ("speech", "music", "sound", "voice", "separate") if a in abilities for t in SOUND_TOOLS[a]]
    if not tools:
        return ""
    how = []
    if "speech" in abilities:
        how.append("Speech runs on the CPU, slower than real time: several seconds of work per second of speech.")
    gpu = [w for a, w in (("music", "music"), ("sound", "sound effects"), ("separate", "stems"),
                          ("voice", "voice conversion")) if a in abilities]
    if gpu:
        what = gpu[0] if len(gpu) == 1 else ", ".join(gpu[:-1]) + " and " + gpu[-1]
        how.append(f"{what[0].upper() + what[1:]} run{'s' if len(gpu) == 1 else ''} on the GPU: seconds for an "
                   "effect, a few minutes for a song.")
    names = tools[0] if len(tools) == 1 else ", ".join(tools[:-1]) + " and " + tools[-1]
    remake = REMAKE + (REMAKE_VOCALS if "separate" in abilities else "")
    extra = (ONE_PIECE if "music" in abilities else "") + (remake if "music" in abilities else "") + \
        (VOICE if "voice" in abilities else "")
    return SOUND.format(tools=names, make="makes" if len(tools) == 1 else "make", how=" ".join(how), music=extra)


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def local_tz() -> ZoneInfo:
    """The household's time zone: TZ from the environment (.env), else Copenhagen."""
    try:
        return ZoneInfo(os.environ.get("TZ") or "Europe/Copenhagen")
    except (KeyError, ValueError):          # ZoneInfoNotFoundError is a KeyError; a POSIX TZ string is not a name
        return ZoneInfo("Europe/Copenhagen")


def sent_stamp(created_at) -> str:
    """"[Fri 23 Oct 2026 06:57]": when a user message was sent, in local time ("" when unknown)."""
    if not isinstance(created_at, str) or not created_at:
        return ""
    try:
        t = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return ""
    t = (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(local_tz())
    return f"[{WEEKDAYS[t.weekday()]} {t.day} {MONTHS[t.month - 1]} {t.year} {t:%H:%M}]"


INLINE_SKILL_CHARS = 40_000       # chosen skills' SKILL.md text in the prompt, together; a longer one is loaded


def skills_text(skills: list[dict]) -> str:
    """The skills the user chose for the chat (0.23.0: picked by hand, nothing offered on its own): their SKILL.md
    in full while they fit, and where their other files are."""
    if not skills:
        return ""
    out = ["\n\n# Skills\nThe user chose these skills for this chat. Follow them where they apply."]
    room = INLINE_SKILL_CHARS
    for s in skills:
        files = s.get("files") or []
        where = f"\nIts folder, for code or to improve it: .hub/skills/{s['dir']}/ in the working folder."
        if files:
            shown = ", ".join(files[:30]) + (", ..." if len(files) > 30 else "")
            where = (f"\nIts other files: {shown}. Read one with skill(name=\"{s['ref']}\", file=\"...\"); its "
                     f"folder, for code or to improve it: .hub/skills/{s['dir']}/ in the working folder.")
        body = s.get("body") or ""
        if s.get("questions"):                    # 0.43.0: the chat asks them on a card when the skill is chosen
            where += ("\nIts questions (the ```questions block) are put to the user on a card in the chat: their "
                      "answers come with their message. Use them; ask with ask_user only what they leave open.")
        if len(body) <= room:
            out.append(f"\n## Skill: {s['title']} ({s['ref']})\n{body}{where}")
            room -= len(body)
        else:
            out.append(f"\n## Skill: {s['title']} ({s['ref']})\n{s['description']}\nIts instructions are long: load "
                       f"them with skill(name=\"{s['ref']}\") before you start.{where}")
    return "\n".join(out)


def system_prompt(*, user: str, model_name: str, folder_text: str, sandbox_path: str, memory_index: list,
                  skills: list[dict], project: dict | None, summary: str = "", images_available: bool = True,
                  tz: str | None = None, handover_to: str = "", subagent: bool = False,
                  cloud_model: str = "", taken_over_from: str = "", memory: bool = True, code: bool = True,
                  cloud_chosen: bool = False,
                  dropped: int = 0, sound: list[str] | None = None, internet_asks: bool = False,
                  windows: bool = False, video: bool = False, web: bool = False, model3d: bool = False) -> str:
    now = datetime.now(ZoneInfo(tz) if tz else local_tz())
    csharp = CSHARP.format(windows=CSHARP_SCREEN if windows else CSHARP_NO_SCREEN)
    # sandbox_path "": a chat's own folder, not named (0.130.1: see folder_text)
    where = f" ({sandbox_path})" if sandbox_path else ""
    tools_line = ((TOOLS_LINE_ASKS if internet_asks else TOOLS_LINE).format(where=where) + csharp
                  if code else NO_CODE_LINE) + ((INTERNET_ASKS if code else INTERNET_ASKS_NO_CODE) if internet_asks
                                                else "")
    seen = [what for what, ok in (("web_app for web pages and browser games", web),
                                  ("windows_app for Windows programs", windows)) if ok and code]
    look = f" ({', '.join(seen)})" if seen else ""
    from ..projects.store import sync_folder
    text = BASE.format(user=user, model=model_name, date=now.strftime("%A %d %B %Y"), folder=folder_text,
                       tools_line=tools_line, image_gen=IMAGE_GEN if images_available else "",
                       big_reads="" if subagent else BIG_READS, look=look,
                       attach="hub/attachments/" if sync_folder(project) else ".hub/attachments/")
    text += sound_text(sound or [])
    if video:
        text += VIDEO
    if not subagent:
        text += print3d_text(code, model3d)
    if memory:
        mem = ("Memory files:\n" + "\n".join(f"- {p}: {d}" for p, d in memory_index)) if memory_index else \
            "There are no memory files yet."
        text += MEMORY.format(memory_index=mem)
    text += skills_text(skills)
    if handover_to:
        text += ("\n\n# Help\nIf a task is clearly beyond you (you keep failing, or it needs knowledge or "
                 f"reasoning you lack), call escalate with a short reason; {handover_to} takes over this turn. "
                 "Do not escalate simple things.")
    if cloud_model and cloud_chosen:             # the cloud model chosen in the chat's model menu (0.37.0)
        text += (f"\n\n# Cloud model\nYou are {cloud_model}, a cloud model the user chose for this chat. Earlier "
                 "answers in it may come from local models on this server: check what they made rather than trust "
                 "it.")
    elif cloud_model:
        text += (f"\n\n# Escalated\nThis turn was handed over to you, {cloud_model}, a cloud model, because the "
                 "local model could not finish it. Everything above was done by the local model. Continue the "
                 "task from where it stands and finish it.")
    elif taken_over_from:
        text += (f"\n\n# Handed over\nThis turn was handed over to you by {taken_over_from}, a smaller model on "
                 "this server, because it could not finish it. What was done above in this turn was done by it: "
                 "check it rather than trust it. Continue the task from where it stands and finish it.")
    if project:
        text += f"\n\n# Project: {project['name']}"
        if (project.get("instructions") or "").strip():
            text += "\nInstructions for this project (follow them):\n" + project["instructions"].strip()
    if summary:
        text += ("\n\n# Notes on this conversation\nThe earlier part of this chat was condensed into these notes "
                 "(the user can read and correct them); chat_history looks up what they leave out:\n"
                 + summary.strip())
    if dropped:
        text += (f"\n\n# Earlier in this conversation\nThe first {dropped} messages of this chat were left out to "
                 "fit your context; chat_history finds what was said in them.")
    if subagent:
        text += ("\n\n# You are a subagent\nAnother agent gave you one focused task. Do it with the tools you "
                 "have, then answer with a complete, self-contained report of what you found or did - that "
                 "report is all the other agent will see. Do not write NOTES.md: the agent that gave you the task "
                 "keeps it.")
    return text


def device_folder_text(sandbox_path: str, code: bool = False, left: list | None = None, design: str = "") -> str:
    """A person's chat: their files live on their own device, the server keeps nothing. `design`: the one open in
    their 3D editor (0.93.0)."""
    text = (f"This chat's files live on the user's own device. For this answer they are in a temporary folder "
            f"({sandbox_path}): what the user attached is in .hub/attachments/, and the files you create or change "
            "here are sent to the user's device when you finish. Nothing stays on the server, and there is no "
            "memory across chats.")
    if left:
        text += (" These files of the chat stayed on the device - too big to send with every message - so they are "
                 "not in the folder now: " + ", ".join(f"{p} ({s / 2**20:.0f} MB)" for p, s in left[:20])
                 + ". To work on one, ask the user to attach it.")
    if code:
        text += (" bash may touch only this folder (no shared memory either, so Python multiprocessing does not "
                 "work), and nothing it starts keeps running after the command.")
    if design:
        text += (f" The user has {design} open in the 3D editor beside the chat: it is in this folder as they left "
                 "it - read it before you change it, and keep its parts' ids. What you write to it shows there when "
                 "you finish.")
    return text


def repo_text(project: dict | None, history: str = "") -> str:
    """A sentence on the project's repository (0.84.0) - "" when it has none. history: the repository as the sandbox
    sees it, read-only, for git log."""
    link = ((project or {}).get("settings") or {}).get("repo")
    if not isinstance(link, dict) or not link.get("repo"):
        return ""
    where = link.get("server", "").split("://", 1)[-1]
    text = (f" It is a clone of the repository {link['repo']} on {where} (branch {link.get('branch')}): the Hub pulls "
            "the repository's changes before each answer and commits and pushes what you change there after it - "
            "do not run git to commit, pull or push yourself, and do not clone other repositories into it. git keeps "
            "no empty folder: a folder you make reaches the repository only with a file in it.")
    if history:
        text += f" Its history, read-only: git --git-dir={history} log (or show, diff)."
    return text


def folder_text(project: dict | None, sandbox_path: str, notes: str = "", moved_from: str = "",
                renamed: dict | None = None, sync_folder: str = "", history: str = "") -> str:
    """The working folder's first lines. notes: the notes file's path when the folder has one (0.31.0) - one short
    line that changes only when the file appears, so the model server's prompt cache holds. moved_from: the chat's
    own folder before it was moved into the project (0.31.0) - the conversation shows paths there. sync_folder: the
    project's own files' folder (0.40.0) - hub/ beside it is the assistant's; a clone of the project's repository
    when it has one (0.84.0, history: its git directory as the sandbox sees it)."""
    repo = repo_text(project, history)
    if project and sync_folder:
        text = (f"You work in the files of the project \"{project['name']}\" ({sandbox_path}), in two folders:\n"
                f"- {sync_folder}/ is the user's: their project's own files. Change in it what the user asks for and "
                "put nothing else there." + (repo or "") + "\n"
                "- hub/ is yours and never leaves the Hub: your notes (hub/NOTES.md), working copies, drafts, scripts, "
                "and what you make for the chat (pictures, sound, video, files to download). The user's attachments "
                "are in hub/attachments/.\n"
                "Keep the top of the folder to these two; the order below holds inside each. Every change is kept "
                "in the project's history.")
        if moved_from:
            text += (f" This chat was moved into the project from its own folder ({moved_from}): the files the "
                     "conversation above shows there are in hub/ now, its attachments in hub/attachments/.")
            if renamed:
                text += (" Attachments the project had by the same names were renamed on the way: "
                         + ", ".join(f"{a} is now {b}" for a, b in renamed.items()) + ".")
    elif project:
        text = (f"You work in the files of the project \"{project['name']}\" ({sandbox_path}). Every change is kept "
                "in the project's history." + repo.replace(" It is a clone", " The folder is a clone"))
        if moved_from:
            text += (f" This chat was moved into the project from its own folder ({moved_from}): the files the "
                     "conversation above shows there are in the project's folder now.")
            if renamed:
                text += (" Attachments the project had by the same names were renamed on the way: "
                         + ", ".join(f"{a} is now {b}" for a, b in renamed.items()) + ".")
    else:
        # 0.130.1: not named - every chat of its own gets the same system prompt, so the model server reads a new
        # chat's 16,000 tokens of prompt and tools from the one before (chat 361: 23 s before the first word).
        text = ("This chat has its own scratch folder, the working folder (pwd shows where it is). Files you create "
                "there stay with this chat.")
    if notes:
        text += (f"\n- {notes} in the working folder holds the notes of this work, kept across chats: read it before "
                 "you start, and keep it up to date as you go - what you checked, apart from what you only guess.")
    return text
