"""Run the Hub against the fake services, for UI work without a GPU.

    cd backend && python -m tests.devserver [--port 8080] [--data /tmp/hub-dev]

Signs in as soren / "correct horse battery". The fake model answers by
keyword: "files" (writes and runs a script), "key tag" (a design: the 3D editor opens; "bigger hole" changes it),
"snowflake" (a design with an outline repeated round a centre), "name plate" (chat 330's plate: two lines of
italic text in a serif font), "ask me" (a question card it waits for), "install" (code that needs the
internet), "read dr.dk" (web_fetch), "jingle" (a command makes a
sound, a PDF and notes: the card under the answer), "announce" (speech),
"song" (music), "horn" (a sound effect), "video" (Wan 2.2 5B: ffmpeg's test
pattern when ffmpeg is installed), "game" (slow steps, to try
sending a message while it works), "page" (makes an artifact), "react page" (a React artifact; "react page in the
browser" tries it with web_app), "web game" (writes a game and plays it with web_app: needs --sandbox), "review
game" (a game the independent review finds a fault in, and the fix; every turn that writes a file or an artifact is
reviewed - the reviewer here reads the last file and finds it fine), "slow review" (a reviewer that keeps reading
until its last step, which has no tools: the Hub's two messages in the review), "long work" (17 steps: the NOTES.md
reminder at step 15, then it writes the file), a test case of
Settings -> Tests (tests/dev_evals.py), "endless" (a file each step until the
step limit: the answer is marked unfinished, with Continue), "think" (reasons first), "long thinking" (a box full of
thinking, streamed slowly), "search" (web search), "web picture" (a picture
from the web in the answer), "picture" (an image), "darker" (edits the newest picture it made, by its file),
"hand it over" (Qwen3.6 35B-A3B hands the turn to Qwen3.8 27B, which the chat then keeps), "plc build" (writes
src/Main.st and gives it to the fake MCP server's build tool, which takes files: asked first, the question lists it),
"push the game" (git_push's card with the commits and files, then the pull request - the server faked),
"loop" (repeats the same searches until the Hub makes it answer), "long chat" (a long answer with a big
tool result, to fill the context: Continue in a new chat is offered), "make a skill" (writes a skill and shows its
card with Add skill), "window" (writes a
Windows Forms program and looks at it with windows_app: needs --sandbox), a chat with a persona (an answer in
character; "husk"/"remember" adds a note), or anything else (a short markdown answer). --sandbox http://IP:7000 sends the sandbox's work to a real sandbox daemon (token "tok") that mounts
this Hub's data/workspace as /workspace. The built UI (frontend/dist) is
served when it exists; otherwise use `npm run dev` in frontend/.
"""
from __future__ import annotations

import argparse
import os
import io
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

import httpx
import uvicorn

from app import auth
from app.config import Env, _networks
from app.main import create_app
from app.state import Transports

from . import dev_evals
from .conftest import _install_fake_models
from .mocks import (FakeHaru, HostRouter, float_wav, make_civitai, make_civitai_delivery, make_comfy, make_dialogue,
                    make_hf, make_instagram, make_llama, make_mcp_http, make_sandbox, make_searxng, make_speech,
                    make_supervisor, make_trainer, silent_mp3)

ROOT = Path(__file__).resolve().parents[2]

ANSWER = """Here is a short overview.

| Model | Size | Context |
|---|---|---|
| Qwen3.8 27B | 17 GB | 64K per request |
| Qwen3.6 35B-A3B | 18 GB | 64K |

The energy is $E = mc^2$, and for a sum:

$$\\sum_{k=1}^{n} k = \\frac{n(n+1)}{2}$$

```python
def fib(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
```

That is all - ask for more detail if you need it."""

PAGE = """<div class="p-8 max-w-xl mx-auto">
  <h1 class="text-3xl font-semibold mb-3">Pump status</h1>
  <p class="text-slate-600 mb-6">Live values from the plant (demo).</p>
  <div class="grid grid-cols-2 gap-4">
    <div class="rounded-lg border p-4"><div class="text-sm text-slate-500">Speed</div><div class="text-2xl">1450 rpm</div></div>
    <div class="rounded-lg border p-4"><div class="text-sm text-slate-500">Pressure</div><div class="text-2xl">3.2 bar</div></div>
  </div>
</div>"""


WINFORMS_PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <UseWindowsForms>true</UseWindowsForms>
    <ImplicitUsings>enable</ImplicitUsings>
  </PropertyGroup>
</Project>
"""
WINFORMS_PROGRAM = """static class Program
{
    [STAThread]
    static void Main()
    {
        ApplicationConfiguration.Initialize();
        var form = new Form { Text = "Tester", ClientSize = new Size(360, 220), StartPosition = FormStartPosition.CenterScreen };
        var name = new TextBox { Location = new Point(16, 40), Width = 200 };
        var greet = new Button { Text = "Greet", Location = new Point(230, 38), Size = new Size(100, 28) };
        var pumps = new ComboBox { Location = new Point(16, 80), Width = 200, DropDownStyle = ComboBoxStyle.DropDownList };
        pumps.Items.AddRange(new object[] { "Pump 1", "Pump 2", "Pump 3" });
        pumps.SelectedIndex = 0;
        greet.Click += (_, _) => MessageBox.Show(form, "Hello " + name.Text, "Greeting");
        form.Controls.AddRange(new Control[] { name, greet, pumps });
        Application.Run(form);
    }
}
"""


REMOTE_PAGE = """<h1 class="text-2xl font-semibold">Remote things</h1>
<p id="state">loading</p>
<img id="pic" src="https://example.com/pixel.png" alt="a picture from the web">
<link rel="stylesheet" href="https://fonts.example.com/font.css">
<script src="https://cdn.example.com/lib.js"></script>
<script>
fetch("https://api.example.com/data").then(function () { document.getElementById("state").textContent = "fetched"; },
  function () { document.getElementById("state").textContent = "fetch stopped"; });
</script>
<a id="go" href="https://example.com/elsewhere">go elsewhere</a>"""


REACT_COUNTER = """import { useState } from "react";

type Props = { start?: number };

export default function App({ start = 0 }: Props) {
  const [n, setN] = useState<number>(start);
  return (
    <div className="p-6 space-y-3">
      <h1 className="text-2xl font-semibold">Snowflakes caught</h1>
      <button className="rounded bg-sky-600 px-4 py-2 text-white" onClick={() => setN(n + 1)}>Snow {n}</button>
    </div>
  );
}
"""

WEB_GAME = {
    "game/index.html": '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Snow catcher</title>
<style>body{font-family:system-ui;margin:0;background:#0b1d33;color:#fff}canvas{display:block;margin:12px auto;
background:#123}p{text-align:center}</style></head>
<body><p>Score: <b id="score">0</b> - level <span id="level">?</span></p><canvas id="c" width="480" height="320"></canvas>
<script src="game.js"></script></body></html>
''',
    "game/game.js": '''window.game = { x: 220, score: 0, level: null };
const ctx = document.getElementById("c").getContext("2d");
fetch("data/level.json").then((r) => r.json()).then((d) => {
  game.level = d.name;
  document.getElementById("level").textContent = d.name;
  console.log("level " + d.name + " loaded");
});
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") game.x = Math.min(440, game.x + 8);
  if (e.key === "ArrowLeft") game.x = Math.max(0, game.x - 8);
});
function frame() {
  ctx.clearRect(0, 0, 480, 320);
  ctx.fillStyle = "#fff";
  ctx.fillRect(game.x, 296, 40, 12);
  requestAnimationFrame(frame);
}
frame();
''',
    "game/data/level.json": '{"name": "Vojens"}\n',
}

SKILL_MD = """---
name: pump-alarms
description: Explains the alarm codes of the demo pumps and the first thing to check for each. Use it when someone \
asks what a pump alarm or error code means.
---

# Pump alarms

1. Find the code in references/codes.md.
2. Say what it means, then the first thing to check.
3. When the code is not in the list, say so - do not guess.
"""


CHECKS = {"pictures": 0}                            # Extra's picture checks so far (0.71.0)


KEY_TAG = """{
  "format": "slq-hub-3d",
  "version": 1,
  "parts": [
    {"id": "tag", "name": "Tag", "shape": "box", "size": [50, 22, 3], "at": [0, 0, 1.5], "radius": 1, "sides": 32},
    {"id": "ring", "shape": "cylinder", "size": [5, 5, 6], "at": [-19, 0, 1.5], "hole": true},
    {"id": "word", "shape": "text", "text": "SLQ", "size": [0, 8, 1], "at": [-1, 0, 3.5], "color": "#d9822b"}
  ]
}
"""


def _snowflake() -> str:
    """hub3d format's snowflake, from the sandbox's hub3d.py (its own example, built by its self-test)."""
    text = (Path(__file__).resolve().parents[2] / "services" / "sandbox" / "hub3d.py").read_text(encoding="utf-8")
    return text.split('DESIGN_SNOWFLAKE = """\\\n', 1)[1].split('"""', 1)[0]


SNOWFLAKE = _snowflake()
NAME_PLATE = """{
  "format": "slq-hub-3d",
  "version": 1,
  "parts": [
    {"id": "plate", "name": "Plate", "shape": "box", "size": [100, 100, 3], "at": [0, 0, 1.5], "color": "#cccccc"},
    {"id": "name", "name": "Name", "shape": "text", "text": "Søren\\nLyder", "font": "serif", "italic": true,
     "size": [80, 0, 2], "at": [0, 0, 3.9], "color": "#2b7bd9"}
  ]
}
"""


def responder(body: dict) -> dict:
    msgs = body["messages"]

    def own(m: dict) -> bool:                       # the user's own message, not the Hub's notes or returned images
        raw = m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])
        return m["role"] == "user" and "Images returned" not in raw and not raw.lstrip().startswith("(SLQ Hub")
    last_user = next((m for m in reversed(msgs) if own(m)), {"content": ""})
    text = last_user["content"] if isinstance(last_user["content"], str) else " ".join(
        p.get("text", "") for p in last_user["content"])
    text = re.sub(r"^\[[^\]\n]{8,40}\]\n", "", text)          # the time it was sent
    after_tool = msgs[-1]["role"] == "tool" or (msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list)
                                                and "Images returned" in json.dumps(msgs[-1]["content"]))
    # tool steps in this turn: after the user's own last message
    start = max((i for i, m in enumerate(msgs) if own(m)), default=-1)
    tools_done = sum(1 for m in msgs[start + 1:] if m["role"] == "tool")
    low = text.lower()
    if "for training a picture model" in low:        # LoRA training (0.50.0): a caption for one picture
        return {"content": "a small grey device on a table, seen from the front, soft daylight"}
    if "short title" in low:
        return {"content": text.split("starts with:")[-1].strip()[:40].title() or "Chat"}
    if "condense the conversation" in low:
        return {"content": "## Goal\n- The chat so far, condensed.\n## Next\n- Go on."}
    if "continues in a new chat" in low:      # Continue in a new chat (0.27.0): the notes, slowly enough to watch
        return {"content": "## Goal\n- Carry on with the work of the chat before.\n## Decisions and facts\n"
                           "- Everything that mattered there.\n## Next\n- The next step.", "delay": 1.5}
    if body.get("max_tokens") == 1:                      # Talk's getting ready (0.130.1): the chat read, one token
        return {"content": "x", "delay": 2.5}
    if "(said aloud in a voice conversation" in low:       # Talk (0.130.0): plain sentences, streamed to be said
        heard = text.rsplit(")", 1)[-1].strip()
        spoken = sum(1 for m in msgs if m["role"] == "user" and "(Said aloud" in json.dumps(m["content"]))
        return {"content": f"I heard you say {heard!r}. The pump on line two has run for six hours without a fault. "
                           "Its pressure is steady at three bar. Do you want me to look at the log as well?",
                "delay": 5.0 if spoken == 1 else 0.8, "content_pace": 0.05}   # the first one thinks for a while
    system = str(msgs[0].get("content") or "") if msgs and msgs[0]["role"] == "system" else ""
    persona = re.match(r"You are ([^,.]+)[^\n]*? You are chatting with", system)
    if persona and "short title" not in low:       # Personas (0.74.0): in character; "husk"/"remember" notes it
        offered = {t["function"]["name"] for t in body.get("tools") or []}
        if text.startswith("Scheduled task") and "post_draft" in offered:     # 0.75.0: a task's post
            video = "video_generate" in offered and "video" in low
            if tools_done == 0 and "image_generate" in offered:
                return {"content": "", "delay": 0.4, "tool_calls": [{"name": "image_generate", "arguments": {
                    "prompt": "A woman in a red running jacket on a harbour path at sunset, smiling, photo",
                    "me": True, "save_as": "post.png"}}]}
            if tools_done == 1 and video:
                return {"content": "", "delay": 0.4, "tool_calls": [{"name": "video_generate", "arguments": {
                    "prompt": "she jogs towards the camera, slow push in", "image": "post.png",
                    "save_as": "post.mp4"}}]}
            if not any(m["role"] == "tool" and "Handed in" in str(m.get("content")) for m in msgs[start + 1:]):
                media = ["post.mp4"] if video else ["post.png"] if "image_generate" in offered else []
                return {"content": "", "delay": 0.4, "tool_calls": [{"name": "post_draft", "arguments": {
                    "text": "Mandagsløb ✅ 10 km langs havnen i aftes - benene protesterede, hovedet jublede. Hvem "
                            "løber med næste mandag? 🏃‍♀️\n\n#løb #mandagsløb #aarhus", "media": media}}]}
            return {"content": "Lagt klar til dig.", "delay": 0.3}
        if tools_done == 0 and re.search(r"\b(husk|remember)\b", low):
            note = re.sub(r"^.*?\b(husk|remember)\b( at| that)?[:,]?\s*", "", text, flags=re.I | re.S)[:120]
            return {"content": "Det skal jeg nok huske.", "tool_calls": [{"name": "remember", "arguments": {
                "action": "add", "text": note or text[:120]}}], "delay": 0.4}
        if tools_done:
            return {"content": "Noteret, makker. Hvad skal vi så nu?", "delay": 0.4}
        return {"content": f"Hej! {persona.group(1)} her. Det lyder godt - fortæl mig lidt mere: hvordan gik "
                           "træningen i går, og hvad har du spist i dag?", "delay": 0.6}
    if text.startswith("You write the storyboard"):     # Movies (0.72.0): the dev series' cast and kitchen
        return {"delay": 1.5, "content": json.dumps({"shots": [
            {"seconds": 5, "set": "Køkken", "characters": ["Far"], "picture": "Far in striped pyjamas tiptoes through "
             "the dark kitchen at night, moonlight through the window, full body", "motion": "exaggerated sneaking "
             "steps, the camera slowly pushes in", "sound": "creaking floorboards", "lines": []},
            {"seconds": 5, "set": "Køkken", "characters": ["Far"], "picture": "Close-up from inside the fridge: Far's "
             "face lit by the fridge light, the last slice of layer cake in front of him", "motion": "his eyes widen, "
             "he licks his lips", "sound": "an angelic choir 'aaah'", "lines": []},
            {"seconds": 5, "set": "Køkken", "characters": ["Far", "Mor"], "picture": "Mor in her dressing gown "
             "behind Far, both holding forks, medium shot", "motion": "both lean in, eyes narrow", "sound": "western "
             "whistle", "lines": [{"who": "Mor", "text": "Seriøst?"}], "talking": True},
            {"seconds": 5, "set": "Køkken", "characters": ["Lille Bo"], "picture": "Lille Bo sits on the floor in "
             "front of the open fridge, cheeks full, cream on his nose, an empty plate", "motion": "he chews and "
             "blinks", "sound": "theme sting", "lines": [{"who": "Lille Bo", "text": "Mm?"}], "talking": True}]})}
    if text.startswith("You check a picture an image model just made"):     # 0.71.0: Extra's check of a picture -
        CHECKS["pictures"] += 1                         # the first of each two has a mistake: watch it made again
        if CHECKS["pictures"] % 2:
            return {"content": json.dumps({"figures": [{"what": "fox", "heads": 1, "arms": 0, "hands": 0, "legs": 5}],
                                           "mistakes": [{"what": "the fox has a fifth leg growing from its chest",
                                                         "serious": True}], "verdict": "mistakes"}), "delay": 1}
        return {"content": json.dumps({"figures": [{"what": "fox", "heads": 1, "arms": 0, "hands": 0, "legs": 4}],
                                       "mistakes": [{"what": "a blurry snowflake on the left", "serious": False}],
                                       "verdict": "ok"}), "delay": 1}
    if text.startswith("You check a video a video model just made"):        # and of a video's frames
        return {"content": json.dumps({"mistakes": [{"what": "the fox's tail splits in two", "frame": 3,
                                                     "serious": True}], "verdict": "mistakes"}), "delay": 1}
    if "Your task: an independent review" in str(msgs[0].get("content") or ""):     # 0.30.0: the reviewer
        listed = re.findall(r"^- (\S+) \((?:new|changed),", text, re.M) + re.findall(r"its source: ([^\s;]+)", text)
        if tools_done == 0 and listed:
            return {"content": "I read the work first.", "tool_calls": [{"name": "read_file",
                                                                         "arguments": {"path": listed[-1]}}]}
        if "slow review" in low:          # 0.32.0: it keeps looking until its last step, which has no tools
            if not body.get("tools"):
                return {"content": "1. game/score.js:1 - the score is never reset between rounds (read the file).\n"
                                   "Checked: the file loads.\nNot checked: the sound.\nVERDICT: PROBLEMS", "delay": 0.5}
            return {"tool_calls": [{"name": "read_file", "arguments": {"path": listed[-1] if listed else "game",
                                                                       "limit": tools_done + 1}}], "delay": 0.15}
        if "review game" in low:
            return {"content": "1. game/game.js:1 - `TEAMS` is used but defined nowhere: choosing a team throws "
                               "ReferenceError: TEAMS is not defined (read the file; no data file defines it).\n"
                               "Checked: index.html loads game.js.\nVERDICT: PROBLEMS", "delay": 1}
        return {"content": f"Read {', '.join(listed) or 'the files'}: they do what was asked.\nVERDICT: OK"}
    if "slow review" in low:          # 0.32.0: a reviewer that reports only when the Hub asks it to
        if "independent reviewer" in str(msgs[-1].get("content") or ""):
            return {"content": "Fixed: the score starts at 0 each round."}
        if tools_done == 0:
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": "game/score.js",
                                                                        "content": "let score = 0;\n"}}]}
        return {"content": "The score file is ready: **game/score.js**."}
    if "review game" in low:                                     # a game the review finds a fault in, then fixed
        if "independent reviewer" in str(msgs[-1].get("content") or "") and tools_done == 2:
            return {"content": "The reviewer is right - I check and fix it.", "tool_calls": [{"name": "edit_file",
                    "arguments": {"path": "game/game.js", "old_string": "TEAMS.map",
                                  "new_string": "(window.TEAMS || []).map"}}]}
        if tools_done == 0:
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": "game/index.html", "content":
                    "<!doctype html><title>Holdspil</title><ul id=t></ul><script src=game.js></script>\n"}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": "game/game.js", "content":
                    "document.getElementById('t').innerHTML = TEAMS.map((x) => `<li>${x}</li>`).join('');\n"}}]}
        if tools_done == 2:
            return {"content": "The game is ready: **game/index.html** lists the teams."}
        return {"content": "Fixed: `TEAMS` was not defined - the list now starts empty until the team data is there."}
    scripted = dev_evals.answer(text, msgs, tools_done)          # Settings -> Tests: each case answered well
    if scripted is not None:
        return scripted
    if "make a skill" in low:         # the skill maker: the skill's folder, then its card (Add skill)
        if tools_done == 0:
            return {"content": "I will write the skill.", "tool_calls": [{"name": "write_file", "arguments": {
                "path": "skills/pump-alarms/SKILL.md", "content": SKILL_MD}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "write_file", "arguments": {
                "path": "skills/pump-alarms/references/codes.md",
                "content": "| Code | Meaning | Check first |\n|---|---|---|\n| E12 | Dry run | The inlet valve |\n"
                           "| E31 | Motor too hot | The fan and the filter |\n"}}]}
        if tools_done == 2:
            return {"tool_calls": [{"name": "skill_propose", "arguments": {"path": "skills/pump-alarms"}}]}
        return {"content": "The skill **pump-alarms** is ready. Press **Add skill** on the card to keep it."}
    if "long work" in low:            # 0.31.0: 17 parts; at step 15 the Hub reminds it of NOTES.md, which it writes
        if "has not been written in this turn" in str(msgs[-1].get("content") or ""):
            return {"content": "Right - my notes first.", "tool_calls": [{"name": "write_file", "arguments": {
                "path": "NOTES.md", "content": "# Notes\n- checked: parts 1-15 are written and read back\n"
                                               "- still a guess: the last two parts\n"}}]}
        if tools_done < 17:
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": f"long/part{tools_done + 1}.txt",
                                                                        "content": f"part {tools_done + 1}\n"}}]}
        return {"content": "All parts are written; what I found is in **NOTES.md**."}
    if "endless" in low:              # never done: one more file each step, until the step limit (then Continue)
        return {"content": f"Part {tools_done + 1}.", "tool_calls": [{"name": "write_file", "arguments": {
            "path": f"endless/part{tools_done + 1}.txt", "content": f"part {tools_done + 1}\n"}}]}
    if "window" in low:                                 # a Windows program on the virtual screen (a real sandbox)
        if tools_done == 0:
            return {"content": "I will write a small Windows Forms program.", "tool_calls": [{"name": "write_file",
                    "arguments": {"path": "Tester/Tester.csproj", "content": WINFORMS_PROJECT}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": "Tester/Program.cs",
                                                                        "content": WINFORMS_PROGRAM}}]}
        if tools_done == 2:
            return {"content": "Now I look at it.", "tool_calls": [{"name": "windows_app", "arguments": {
                "target": "Tester", "steps": [{"click": [120, 80]}, {"type": "Søren"}, {"click": "Greet"},
                                              {"shot": "the greeting"}, {"click": "OK"}, {"click": [120, 120]}]}}]}
        return {"content": "The form opens, the greeting shows the name, and the list has the three pumps."}
    if "web picture" in low:                            # a picture from the web in the answer (a link while asking)
        return {"content": "Here is one from the web:\n\n![a red fox](https://example.com/fox.jpg)\n\nThat is all."}
    if "ask me" in low:                                 # 0.43.0: a question card; the turn waits for the answer
        if tools_done == 0:
            return {"content": "A few choices first.", "tool_calls": [{"name": "ask_user", "arguments": {"questions": [
                {"question": "Which style should the card have?", "options": ["Classic", "Modern", "Cartoon"]},
                {"question": "Which colours?", "options": ["Red", "Green", "Gold", "Silver"], "multi": True}]}}]}
        return {"content": "Thanks - I will make it like that."}
    if "push the game" in low:                          # 0.81.0: git_push's card, with its preview (GitHub faked)
        if tools_done == 0:
            return {"tool_calls": [{"name": "git_push", "arguments": {"pull_request": True,
                                                                      "body": "The beer costs 8 now."}}]}
        return {"content": "Pull request **#7** is open: https://github.com/octo/game/pull/7"}
    if "plc build" in low:                              # 0.36.0: an MCP tool that takes files; its question lists them
        if tools_done == 0:
            return {"tool_calls": [{"name": "write_file", "arguments": {
                "path": "src/Main.st", "content": "PROGRAM Main\nVAR\n    count : INT;\nEND_VAR\ncount := count + 1;\n"
                                                  "END_PROGRAM\n"}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "mcp_call", "arguments": {"server": "calc", "tool": "build", "arguments": {
                "files": ["src/Main.st"], "target": "plc"}}}]}
        return {"content": "The build server got **src/Main.st**."}
    if "work steps" in low:          # 0.46.0: thoughts and calls as a working turn has them - one edit misses
        md = ("---\nname: picture-animals\ndescription: A picture with animals.\n---\n\n# Questions\n\n"
              "- Which animal should be in the picture?\n- How many animals should be in the picture?\n")
        plan = [
            ("The user wants a question about the season. First I write the skill file to work on.",
             "write_file", {"path": "skills/picture-animals/SKILL.md", "content": md}),
            ("Let me read the file to see the exact questions block.",
             "read_file", {"path": "skills/picture-animals/SKILL.md"}),
            ("Now I add the season question after the question about how many animals.",
             "edit_file", {"path": "skills/picture-animals/SKILL.md", "old_string": "- How many animals?",
                           "new_string": "- How many animals?\n- Which season?"}),
            ("The text was not what I remembered. I copy it exactly from the lines the error showed.",
             "edit_file", {"path": "skills/picture-animals/SKILL.md",
                           "old_string": "- How many animals should be in the picture?",
                           "new_string": "- How many animals should be in the picture?\n- Which season should it be?"}),
            ("Let me check that the questions block still has three questions.",
             "bash", {"about": "Count the questions", "command": "grep -c '^- ' skills/picture-animals/SKILL.md"}),
        ]
        if tools_done < len(plan):
            thought, name, args = plan[tools_done]
            more = " The file has a front matter block and a list of questions under it. Each question is one line."
            return {"reasoning": thought + more * 3, "pace": 0.05, "delay": 1.5,
                    "tool_calls": [{"name": name, "arguments": args}]}
        return {"content": "Done: **picture-animals** now asks which season the picture should show."}
    if "key tag" in low:                                # 0.87.0: a design for the 3D editor, which opens beside the chat
        if tools_done == 0:
            return {"content": "A key tag as a design.", "tool_calls": [{"name": "write_file", "arguments": {
                "path": "key-tag.3d.json", "content": KEY_TAG}}]}
        return {"content": "The key tag is open in the 3D editor: 50 x 22 mm, a 5 mm hole for the ring and SLQ on top."}
    if "snowflake" in low:                              # 0.88.0: outlines and a repeat - hub3d format's own example
        if tools_done == 0:
            return {"content": "A snowflake: one arm, repeated six times.", "tool_calls": [{"name": "write_file",
                    "arguments": {"path": "snowflake.3d.json", "content": SNOWFLAKE}}]}
        return {"content": "The snowflake is open in the 3D editor: 120 mm across, 3 mm thick, flat on the plate."}
    if "name plate" in low:                             # 0.89.0: chat 330's plate - its text big, italic, in a serif
        if tools_done == 0:
            return {"content": "A 100 mm plate with the name on two lines.", "tool_calls": [{"name": "write_file",
                    "arguments": {"path": "plate.3d.json", "content": NAME_PLATE}}]}
        return {"content": "The plate is open in the 3D editor: the name in italic Bitter, 80 mm wide."}
    if "bigger hole" in low:                            # ... and a change to it while it is open
        if tools_done == 0:
            return {"content": "Making the hole 8 mm.", "tool_calls": [{"name": "edit_file", "arguments": {
                "path": "/workspace/chats/1/key-tag.3d.json" if "sandbox path" in low else "key-tag.3d.json",
                "old_string": '"size": [5, 5, 6]', "new_string": '"size": [8, 8, 6]'}}]}
        return {"content": "The hole is 8 mm now."}
    if "files" in low:
        if tools_done == 0:
            return {"content": "I will write the script first.", "tool_calls": [{"name": "write_file", "arguments": {
                "path": "fib.py", "content": "def fib(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n"
                                             "    return a\n\nprint([fib(i) for i in range(10)])\n"}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "bash", "arguments": {"about": "Run the Fibonacci script", "command": "python fib.py"}}]}
        return {"content": "The script `fib.py` is in the chat's folder and prints the first ten Fibonacci numbers."}
    if "jingle" in low:
        if tools_done == 0:
            return {"content": "Making the sound with ffmpeg.", "tool_calls": [{"name": "bash", "arguments": {
                "command": "ffmpeg -f lavfi -i sine=440:d=1.2 jingle.wav && make-guide guide.pdf"}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "write_file", "arguments": {
                "path": "notes/jingle.md", "content": "# Jingle\n\nA 440 Hz tone, 1.2 s.\n"}}]}
        return {"content": "Done: **jingle.wav** (1.2 s), a one-page **guide.pdf** and notes in `notes/jingle.md`."}
    if "announce" in low:
        if tools_done == 0:
            return {"content": "Making the announcement.", "tool_calls": [{"name": "speech_generate", "arguments": {
                "text": "Tredive sekunder tilbage af tredje periode!", "language": "da", "voice": "mic"}}]}
        return {"content": "Here it is: **tredive-sekunder-tilbage-af-tredje-periode.mp3**, read by Mic (Røst v3)."}
    if "song" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "music_generate", "arguments": {
                "prompt": "upbeat Danish stadium rock, male vocals, crowd chants", "duration": 45, "bpm": 132,
                "key": "A minor", "language": "da", "save_as": "club-song.mp3",
                "lyrics": "[verse]\nVi spiller på is\n[chorus]\nJegerup, Jegerup!"}}]}
        return {"content": "The song is ready: **club-song.mp3** (45 s, 132 BPM)."}
    if "video" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "video_generate", "arguments": {
                "prompt": "A red fox runs through fresh snow at dawn, low tracking shot, soft golden light",
                "seconds": 5}}]}
        return {"content": "The video: **a-red-fox-runs-through-fresh-snow-at-dawn-low.mp4** (5 s, no sound)."}
    if "horn" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "sound_generate", "arguments": {
                "prompt": "Ice hockey arena horn at the end of a period, loud, huge echoing hall", "duration": 3}}]}
        return {"content": "The horn: **ice-hockey-arena-horn-at-the-end-of-a-period.mp3** (3 s)."}
    if "react page" in low:                             # a React artifact (TSX: Babel 8 in the panel, 0.29.0)
        if tools_done == 0:
            return {"tool_calls": [{"name": "artifact", "arguments": {"action": "create", "id": "snow-counter",
                                                                      "title": "Snow counter", "type": "react",
                                                                      "content": REACT_COUNTER}}]}
        if tools_done == 1 and "browser" in low:
            return {"content": "Now I try it.", "tool_calls": [{"name": "web_app", "arguments": {
                "artifact": "snow-counter", "steps": [{"click": "Snow 0"}, {"click": "Snow 1"},
                                                      {"eval": "document.querySelector('button').textContent"}]}}]}
        return {"content": "The counter is open on the right."}
    if "web game" in low:                               # a game in files, played with web_app (needs --sandbox)
        names = list(WEB_GAME)
        if tools_done < len(names):
            return {"tool_calls": [{"name": "write_file", "arguments": {"path": names[tools_done],
                                                                        "content": WEB_GAME[names[tools_done]]}}]}
        if tools_done == len(names):
            return {"content": "Now I play it.", "tool_calls": [{"name": "web_app", "arguments": {
                "target": "game", "steps": [{"hold": "ArrowRight", "seconds": 1}, {"eval": "[game.x, game.level]"},
                                            {"shot": "moved right"}]}}]}
        return {"content": "The game loads its level, and the paddle moves with the arrow keys."}
    if "remote page" in low:                            # an artifact that loads from the web (stopped while asking)
        if tools_done == 0:
            return {"tool_calls": [{"name": "artifact", "arguments": {"action": "create", "id": "remote",
                                                                      "title": "Remote things", "type": "html",
                                                                      "content": REMOTE_PAGE}}]}
        return {"content": "The page is open on the right."}
    if "long chat" in low:                            # the request was 70 % of the context: the long-chat hint
        return {"content": "Here is a long answer about the game's physics.\n\n" + "Detail. " * 60,
                "usage": {"prompt_tokens": 46000, "completion_tokens": 400, "total_tokens": 46400}}
    if "page" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "todo_write", "arguments": {"todos": [
                {"content": "Lay out the status page", "status": "completed"},
                {"content": "Add the values", "status": "in_progress"}]}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "artifact", "arguments": {"action": "create", "id": "pump-status",
                                                                      "title": "Pump status", "type": "html",
                                                                      "content": PAGE}}]}
        return {"content": "The page is open on the right. Tell me what to change."}
    if "hand it over" in low:         # 0.33.0: the fast model hands over, and the chat goes on with the one that took it
        if body.get("model") == "qwen3.6-35b-a3b":
            return {"content": "This needs the stronger model.", "delay": 1,
                    "tool_calls": [{"name": "escalate", "arguments": {"reason": "it needs a stronger model"}}]}
        return {"content": f"Done by {body.get('model')}.", "delay": 2}
    if "darker" in low:               # 0.32.1: changes the newest picture it made - the file its result named
        made = re.findall(r"Saved as (images/[^\s\"\\]+\.png)", json.dumps([m.get("content") for m in msgs]))
        if tools_done == 0 and made:
            return {"tool_calls": [{"name": "image_edit", "arguments": {"prompt": "make it darker",
                                                                        "images": [made[-1]]}}]}
        return {"content": "Darker now." if made else "There is no picture of mine to change yet."}
    if "picture" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "image_generate", "arguments": {"prompt": "a red fox in the snow", "fast": True}}]}
        return {"content": "Here is the fox."}
    if low.startswith("(the user wrote this while you were working"):
        note = text.split("\n", 1)[-1].strip()
        return {"content": f'Noted: "{note[:80]}". I take that into account from here.', "delay": 1}
    if "game" in low:                                   # slow steps: try sending something while it works
        if tools_done == 0:
            return {"content": "I will write the game first.", "delay": 3, "tool_calls": [
                {"name": "write_file", "arguments": {"path": "game.js", "content": "console.log('jump')\n"}}]}
        if tools_done == 1:
            return {"delay": 3, "tool_calls": [{"name": "bash", "arguments": {"about": "Try the game", "command": "node game.js"}}]}
        return {"content": "The game runs.", "delay": 2}
    asked = " ".join(m["content"] for m in msgs if m["role"] == "user" and isinstance(m["content"], str)).lower()
    if "loop" in asked:                                 # a small model stuck repeating itself (the Hub stops it)
        if "handed this turn over" in json.dumps(msgs[-1]):   # the stronger model it was handed over to
            return {"content": "Taking over: the XC60 diesel emits about 170 g CO2/km on the road; the Tesla's "
                               "share depends on the Danish grid. Sources follow."}
        if not body.get("tools"):
            return {"content": "I could not find the exact figure; here is what the two pages say."}
        return {"content": "I have the numbers now. Let me fetch the exact figures to be precise.",
                "tool_calls": [{"name": "web_search", "arguments": {"query": "volvo xc60 2.0 diesel co2"}},
                               {"name": "web_search", "arguments": {"query": "tesla model 3 kwh per 100 km"}}]}
    if "slow" in low:
        return {"content": "That took a while, but here it is.", "delay": 5}
    if "add numbers" in low:                           # 0.85.0: what the servers have, then the call
        if tools_done == 0:
            return {"tool_calls": [{"name": "mcp_tools", "arguments": {"server": "calc"}}]}
        if tools_done == 1:
            return {"tool_calls": [{"name": "mcp_call", "arguments": {"server": "calc", "tool": "add",
                                                                      "arguments": {"a": 2, "b": 3}}}]}
        return {"content": "2 + 3 = 5, says the calculator."}
    if "You are a subagent" in msgs[0]["content"]:
        if tools_done == 0:
            return {"tool_calls": [{"name": "web_search", "arguments": {"query": "pump maintenance intervals"}}]}
        return {"content": "Report: pumps are serviced yearly; seals every six months."}
    if "research" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "task", "arguments": {"description": "Find maintenance intervals",
                                                                   "prompt": "Find pump maintenance intervals."}}]}
        return {"content": "The subagent found it: yearly service, seals every six months."}
    if "install" in low:                                # code that needs the internet (asks when Settings says so)
        if tools_done == 0:
            return {"tool_calls": [{"name": "bash", "arguments": {"about": "Install rich", "command": "pip install rich", "internet": True}}]}
        return {"content": "Installed rich."}
    if "read dr.dk" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "web_fetch", "arguments": {"url": "https://www.dr.dk/nyheder"}}]}
        return {"content": "I read the page."}
    if "search" in low:
        if tools_done == 0:
            return {"tool_calls": [{"name": "web_search", "arguments": {"query": text[:60]}}]}
        return {"content": "Two results came back; the first one looks most relevant.\n\nSources:\n- [Result](https://example.com/a)"}
    if "long thinking" in low:                          # 0.28.2: a box full of thinking, arriving slowly
        steps = [f"{n}. Step {n} of the plan: check the field descriptors at offset 0x{n * 64:04X}, compare them "
                 f"with the record layout, and note what differs before going on." for n in range(1, 41)]
        text = ("Actually, let me do this systematically:\n\n" + "\n".join(steps[:20]) + "\n\nA longer thought "
                "without line breaks follows, as models often write them: " + " ".join(
                    f"the {w} part has to fit the rest of the structure," for w in ("first", "second", "third",
                                                                                     "fourth", "fifth", "sixth"))
                + " and then the records.\n\n" + "\n".join(steps[20:]))
        return {"reasoning": text, "pace": 0.02, "content": "Done thinking: **the layout is clear**."}
    if "think" in low:
        return {"reasoning": "The user wants me to think. First I consider the question, then I check the numbers, "
                             "and then I write a short answer.", "content": "After thinking it over: **42**."}
    if after_tool:
        return {"content": "Done."}
    return {"content": ANSWER, "reasoning": "A quick look at what was asked."}


# A fake Hugging Face repository for Settings -> Models -> Add from Hugging Face
# (real-looking sizes; the "downloads" are 1 KB).
def _hf_file(path: str, gb: float) -> dict:
    return {"type": "file", "oid": "x", "size": int(gb * 1024**3), "path": path}


HF_DEMO = {"tiny_downloads": True, "repos": {"unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF": {
    "tree": [_hf_file(f"Qwen3-Coder-30B-A3B-Instruct-{q}.gguf", gb) for q, gb in
             (("UD-IQ2_XXS", 8.0), ("Q3_K_M", 13.7), ("Q4_K_M", 17.3), ("Q5_K_M", 20.2), ("Q6_K", 23.4), ("Q8_0", 30.3))]
            + [_hf_file("BF16/Qwen3-Coder-30B-A3B-Instruct-BF16-00001-of-00002.gguf", 46.5),
               _hf_file("BF16/Qwen3-Coder-30B-A3B-Instruct-BF16-00002-of-00002.gguf", 10.4),
               _hf_file("README.md", 0.00001)],
    "gguf": {"architecture": "qwen3moe", "context_length": 262144, "total": 30532122624,
             "chat_template": "{% if tools %}<tools>{% endif %}"}}}}


# Search ("Ornith 1.5 9B" in the dialog): the records the search API returns, and Ornith's own repository.
# LoRA training (0.50.0): what the Hub fetches for the trainer (tiny downloads here)
HF_DEMO["repos"]["black-forest-labs/FLUX.2-klein-base-4B"] = {"sha": "0a1b2c", "tree": [
    _hf_file("flux-2-klein-base-4b.safetensors", 7.75), _hf_file("transformer/diffusion_pytorch_model.safetensors", 7.75)]}
HF_DEMO["repos"]["ai-toolkit/flux2_vae"] = {"sha": "3d4e5f", "tree": [_hf_file("ae.safetensors", 0.34)]}
HF_DEMO["repos"]["Qwen/Qwen3-4B"] = {"sha": "6a7b8c", "tree": [
    _hf_file("model-00001-of-00003.safetensors", 3.96), _hf_file("model-00002-of-00003.safetensors", 3.99),
    _hf_file("model-00003-of-00003.safetensors", 0.1), _hf_file("config.json", 0.000001)]}
# klein 9B (0.61.0) - not gated here, so a training on it can be clicked through without a token
HF_DEMO["repos"]["black-forest-labs/FLUX.2-klein-base-9B"] = {"sha": "9b0c1d", "tree": [
    _hf_file("flux-2-klein-base-9b.safetensors", 18.16)]}
HF_DEMO["repos"]["Qwen/Qwen3-8B"] = {"sha": "8c9d0e", "tree": [
    _hf_file(f"model-0000{i}-of-00005.safetensors", gb) for i, gb in ((1, 4.0), (2, 3.99), (3, 3.96), (4, 3.19),
                                                                     (5, 1.24))] + [_hf_file("config.json", 0.000001)]}
# Sign-ins for downloads (0.64.0): Hugging Face takes this token (Check it), no other
HF_DEMO["whoami"] = {"hf_demo_read_token": {"type": "user", "name": "soren", "auth": {
    "type": "access_token", "accessToken": {"displayName": "hub", "role": "read"}}}}
# klein 9B uncensored (0.63.0): ponpoke's text encoder - its GGUF files are not fetched
HF_DEMO["repos"]["ponpoke/flux2-klein-9b-uncensored-text-encoder"] = {"sha": "5e6f7a", "tree": [
    _hf_file("model.safetensors", 15.26), _hf_file("config.json", 0.000002), _hf_file("tokenizer.json", 0.0107),
    _hf_file("tokenizer_config.json", 0.0000004), _hf_file("chat_template.jinja", 0.000004),
    _hf_file("flux2-klein-9b-uncensored-q8_0.gguf", 8.11)]}
HF_DEMO["repos"]["ornith-ai/Ornith-1.5-9B-GGUF"] = {
    "tree": [_hf_file(f"Ornith-1.5-9B-{q}.gguf", gb) for q, gb in
             (("Q4_K_M", 5.38), ("Q5_K_M", 6.18), ("Q6_K", 7.04), ("Q8_0", 9.12), ("BF16", 17.14))]
            + [_hf_file("README.md", 0.00001)],
    "gguf": {"architecture": "qwen35", "context_length": 262144, "total": 9_200_000_000,
             "chat_template": "{% if tools %}<tools>{% endif %}{% if enable_thinking %}<think>{% endif %}"}}
# Qwen4 (0.113.0): unsloth/Qwen4-35B-A3B-GGUF's quants as listed on 2026-12-04, each in two parts - the second the
# n-gram table alone (11.5 GB; 21.8 in Q8_K_XL), whose header the lookup reads


def _gguf_table_part() -> bytes:
    def s(text: str) -> bytes:
        return struct.pack("<Q", len(text)) + text.encode()
    kv = s("split.no") + struct.pack("<IH", 2, 1) + s("split.count") + struct.pack("<IH", 2, 2)
    tensor = s("per_layer_token_embd.weight") + struct.pack("<IQQIQ", 2, 2048, 10_000_000, 20, 0)
    return b"GGUF" + struct.pack("<IQQ", 3, 1, 2) + kv + tensor + b"\0" * 64


def _gguf_qwen4_first() -> bytes:
    """A first part's header with Qwen4-35B-A3B's numbers (its model card) and its tensor list - what the dialog reads
    for the KV cache per token and the experts' share."""
    def s(text: str) -> bytes:
        return struct.pack("<Q", len(text)) + text.encode()

    def u32(key: str, n: int) -> bytes:
        return s(key) + struct.pack("<II", 4, n)
    ratios = [4 if (i + 1) % 4 == 0 else 0 for i in range(41)]
    kv = [s("general.architecture") + struct.pack("<I", 8) + s("qwen4exp")] + [u32(f"qwen4exp.{k}", n) for k, n in (
        ("block_count", 41), ("nextn_predict_layers", 1), ("embedding_length", 2048), ("attention.head_count", 16),
        ("attention.head_count_kv", 2), ("attention.key_length", 256), ("attention.value_length", 256),
        ("full_attention_interval", 4), ("attention.indexer.key_length", 128), ("expert_count", 256))] + [
        s("qwen4exp.attention.compress_ratios") + struct.pack("<IIQ", 9, 4, 41) + struct.pack("<41I", *ratios)]
    expert = 256 * 512 * 2048
    tensors = [("token_embd.weight", 248_320 * 2048), ("output.weight", 248_320 * 2048)] + [
        (f"blk.{i}.{n}", c) for i in range(41) for n, c in (("attn_qkv.weight", 2048 * 8192),
                                                            ("ffn_gate_exps.weight", expert),
                                                            ("ffn_up_exps.weight", expert),
                                                            ("ffn_down_exps.weight", expert))]
    out = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(kv)) + b"".join(kv)
    for name, count in tensors:
        out += s(name) + struct.pack("<IQQIQ", 2, count // 2048, 2048, 20, 0)
    return out + b"\0" * 64


_QWEN4_FIRST = _gguf_qwen4_first()
_QWEN4 = {"tree": [], "files": {},
          "gguf": {"architecture": "qwen4exp", "context_length": 1_048_576, "total": 56_400_000_000,
                   "chat_template": "{% if tools %}<tools>{% endif %}{% if enable_thinking %}<think>{% endif %}"}}
for _q, _gb in (("UD-IQ1_S", 21.3), ("UD-IQ1_M", 22.3), ("UD-IQ2_XXS", 23.4), ("UD-IQ2_M", 26.6),
                ("UD-Q3_K_XL", 30.9), ("UD-IQ4_XS", 32.0), ("UD-IQ4_NL", 33.1), ("UD-Q4_K_S", 34.2),
                ("UD-Q4_K_M", 35.2), ("UD-Q4_K_XL", 36.2), ("UD-Q5_K_M", 42.4), ("UD-Q8_K_XL", 62.3)):
    _table = 21.8 if _q == "UD-Q8_K_XL" else 11.5
    _one, _two = (f"{_q}/Qwen4-35B-A3B-{_q}-0000{_n}-of-00002.gguf" for _n in (1, 2))
    _QWEN4["tree"] += [{"type": "file", "oid": "x", "size": int((_gb - _table) * 1e9), "path": _one},
                       {"type": "file", "oid": "x", "size": int(_table * 1e9), "path": _two}]
    _QWEN4["files"][_two] = _gguf_table_part()
    _QWEN4["files"][_one] = _QWEN4_FIRST
_QWEN4["tree"] += [{"type": "file", "oid": "x", "size": 858_000_000, "path": "mmproj-F16.gguf"},
                   {"type": "file", "oid": "x", "size": 2_010_000_000, "path": "MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf"}]
HF_DEMO["repos"]["unsloth/Qwen4-35B-A3B-GGUF"] = _QWEN4
HF_DEMO["listing"] = [
    {"id": "ornith-ai/Ornith-1.5-9B-GGUF", "downloads": 48210, "likes": 312, "tags": ["gguf"],
     "createdAt": "2026-09-30T10:00:00.000Z"},
    {"id": "bartowski/ornith-ai_Ornith-1.5-9B-GGUF", "downloads": 9120, "likes": 41, "tags": ["gguf"],
     "createdAt": "2026-10-01T08:00:00.000Z"},
    {"id": "ornith-ai/Ornith-1.5-27B-GGUF", "downloads": 20511, "likes": 140, "tags": ["gguf"],
     "createdAt": "2026-09-30T10:00:00.000Z"},
    {"id": "ornith-ai/Ornith-1.0-9B-GGUF", "downloads": 30122, "likes": 201, "tags": ["gguf"],
     "createdAt": "2026-07-02T10:00:00.000Z"},
    {"id": "ornith-ai/Ornith-1.5-9B", "downloads": 15000, "likes": 260, "tags": ["safetensors"],
     "createdAt": "2026-09-30T10:00:00.000Z"},
    {"id": "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF", "downloads": 523000, "likes": 900, "tags": ["gguf"],
     "createdAt": "2025-08-01T10:00:00.000Z"},
]


# Picture models from a link: a Hugging Face repository with an SDXL and an SD 1.5 checkpoint, and a Civitai
# model with a Pony version and a Flux one (try https://civitai.com/models/257749 in Add image model).
_T = {"dtype": "F16", "shape": [4], "data_offsets": [0, 8]}
SDXL_HEADER = {"model.diffusion_model.input_blocks.0.0.weight": {**_T, "shape": [320, 4, 3, 3]},
               "model.diffusion_model.label_emb.0.0.weight": {**_T, "shape": [1280, 2816]},
               "conditioner.embedders.0.transformer.text_model.final_layer_norm.weight": _T,
               "conditioner.embedders.1.model.ln_final.weight": _T, "first_stage_model.decoder.conv_in.weight": _T}
SD15_HEADER = {"cond_stage_model.transformer.text_model.final_layer_norm.weight": _T,
               "model.diffusion_model.input_blocks.0.0.weight": {**_T, "shape": [320, 4, 3, 3]},
               "first_stage_model.decoder.conv_in.weight": _T}
HF_DEMO["repos"]["someone/sdxl-mirror"] = {"tree": [
    {**_hf_file("juggernautXL_v10.safetensors", 6.6), "header": SDXL_HEADER},
    {**_hf_file("sd15/realisticVision.safetensors", 2.0), "header": SD15_HEADER}, _hf_file("README.md", 0.00001)]}


def _civitai_version(vid: int, name: str, base: str) -> dict:
    return {"id": vid, "name": name, "baseModel": base, "files": [
        {"id": vid * 10, "name": f"{name}.safetensors", "sizeKB": 6_775_430.0, "type": "Model", "primary": True,
         "metadata": {"format": "SafeTensor", "size": "pruned", "fp": "fp16"}, "hashes": {"SHA256": "AB12"},
         "downloadUrl": f"https://civitai.com/api/download/models/{vid}?fileId={vid * 10}"}]}


CIVITAI_DEMO = {"models": {257749: {"id": 257749, "name": "Pony Diffusion V6 XL", "type": "Checkpoint", "nsfw": True,
                                    "creator": {"username": "PurpleSmartAI"},
                                    "modelVersions": [_civitai_version(290640, "V6 (start with this one)", "Pony"),
                                                      _civitai_version(290641, "Flux port", "Flux.1 D")]}}}


def _tone(seconds: float = 1.2, hz: float = 440.0, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * hz * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


def _voice(hz: float, seconds: float = 6.0, rate: int = 24000) -> bytes:
    """A voiced tone with harmonics, as 32-bit float like the Røst samples: the Hub reads its pitch to call the
    voice male or female."""
    return float_wav([0.09 * sum(math.sin(2 * math.pi * k * hz * i / rate) / k for k in range(1, 8))
                      for i in range(int(seconds * rate))], rate)


PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 144]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>"
       b"endobj\n4 0 obj<</Length 44>>stream\nBT /F1 24 Tf 40 70 Td (Jingle guide) Tj ET\nendstream endobj\n"
       b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def sandbox_handler(workspace: Path):
    """The fake sandbox's commands: "jingle" makes real files in the folder, like ffmpeg would."""
    def handle(body: dict) -> dict:
        cmd = body.get("cmd") or ""
        folder = workspace / str(body.get("cwd") or "/workspace").removeprefix("/workspace").lstrip("/")
        if str(body.get("cwd") or "").startswith("/workspace/movies-tmp/") and shutil.which("ffmpeg"):
            run = subprocess.run(["sh", "-c", cmd], cwd=folder, capture_output=True, text=True, timeout=300)
            return {"exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr, "timed_out": False,
                    "duration_ms": 5, "truncated": False}            # a movie's preview (0.72.0): joined for real
        if "/.hub/tmp/check-" in cmd and shutil.which("ffmpeg"):    # Extra's video check (0.71.0): its frames, real
            run = subprocess.run(["sh", "-c", cmd.replace("/workspace/", f"{workspace}/")], capture_output=True,
                                 text=True, timeout=120)
            return {"exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr, "timed_out": False,
                    "duration_ms": 5, "truncated": False}
        if "jingle.wav" in cmd:
            (folder / "jingle.wav").write_bytes(_tone())
            (folder / "guide.pdf").write_bytes(PDF)
        return {"exit_code": 0, "stdout": f"ran: {cmd}\n", "stderr": "", "timed_out": False, "duration_ms": 5,
                "truncated": False}
    return handle


def _pictures() -> list[bytes]:
    """The fake ComfyUI's pictures, one per queued prompt: a fox-coloured square, then a blue one, and so on - Extra's
    check makes the first again (0.71.0), and the two must look apart."""
    from PIL import Image, ImageDraw
    out = []
    for i in range(200):
        img = Image.new("RGB", (512, 512), (214, 110, 40) if i % 2 == 0 else (60, 110, 200))
        ImageDraw.Draw(img).text((20, 20), f"picture {i + 1}", fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        out.append(buf.getvalue())
    return out


def _test_clip(base: Path) -> bytes | None:
    """A real, playable MP4 for the fake ComfyUI's videos (ffmpeg's test pattern), when ffmpeg is installed."""
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        return None
    out = base / "test-clip.mp4"
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=640x352:rate=24", "-t", "5", "-pix_fmt", "yuv420p", "-c:v", "libx264",
                        "-movflags", "+faststart", str(out)], check=True, timeout=60)
        return out.read_bytes()
    except (OSError, subprocess.SubprocessError):
        return None


def _controller(size: int, bg: tuple, x: int, y: int, label: str = "") -> bytes:
    """A made-up photo of a small grey controller with lamps, for the training demo."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (size, size), bg)
    d = ImageDraw.Draw(img)
    for i in range(0, size, 24):                                   # a little texture: a bench, a wall
        d.line([(0, i), (size, i + 12)], fill=tuple(max(0, c - 14) for c in bg), width=3)
    w, h = size * 2 // 5, size // 2
    d.rectangle([x, y, x + w, y + h], fill=(58, 62, 68), outline=(30, 32, 36), width=4)
    d.rectangle([x + 12, y + 14, x + w - 12, y + 52], fill=(40, 44, 50))
    for j, colour in enumerate(((60, 200, 90), (60, 200, 90), (240, 160, 40), (60, 200, 90))):
        d.rectangle([x + 18 + j * 26, y + 70, x + 34 + j * 26, y + 82], fill=colour)
    for k in range(4):                                             # the terminals
        d.rectangle([x + 16, y + 110 + k * 30, x + w - 16, y + 126 + k * 30], fill=(205, 205, 200))
    if label:
        d.text((16, size - 28), label, fill=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _seed_loras(data: Path, models: Path) -> None:
    """Movies (0.72.0): a character's LoRA and a cartoon style's, for FLUX.2 klein 4B - fake files, as the fake ComfyUI
    reads none."""
    if (data / "loras.json").exists():
        return
    entries = [{"id": "far", "name": "Far", "base": "flux2-klein", "trigger": "farxv", "strength": 1.0,
                "category": "People"},
               {"id": "tegneserie", "name": "Tegneserie", "base": "flux2-klein", "trigger": "toonxv", "strength": 0.8,
                "category": "Styles"}]
    data.mkdir(parents=True, exist_ok=True)
    (data / "loras.json").write_text(json.dumps(entries))
    for e in entries:
        f = models / "comfy" / "loras" / "hub" / f"{e['id']}.safetensors"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"fake")


def _seed_training(data: Path) -> None:
    """Two LoRA trainings: one trained (samples by step, checkpoints), one being prepared (pictures, no captions)."""
    import time as _t
    places = [((176, 132, 92), "on a wooden workbench in daylight, seen from the front"),
              ((236, 236, 232), "on a plain white table, studio light, seen from above"),
              ((120, 124, 130), "mounted on a DIN rail in a grey control cabinet, close-up"),
              ((196, 170, 130), "on a desk next to a laptop, warm evening light"),
              ((90, 110, 140), "held in a hand in front of a blue wall, from the side"),
              ((210, 200, 180), "on a shelf with other parts, soft window light"),
              ((150, 160, 150), "on a test stand with cables plugged in, from a low angle"),
              ((230, 220, 200), "in its open box on a counter, seen from the front")]
    lora = json.dumps({"diffusion_model.single_blocks.0.linear1.lora_A.weight":
                       {"dtype": "F16", "shape": [16, 3072], "data_offsets": [0, 0]}}).encode()
    lora = struct.pack("<Q", len(lora)) + lora
    for rid, name, trig, state, n, captioned, steps in (
            ("cx9020-controller-20261027-201500", "CX9020 controller", "cx9020x", "done", 8, True, 1000),
            ("workshop-style-20261028-091200", "Workshop sketches", "skchx", "draft", 5, False, 2000)):
        root = data / "training" / rid
        if root.exists():
            continue
        (root / "images").mkdir(parents=True)
        out = root / "output" / rid
        (out / "samples").mkdir(parents=True)
        for i in range(n):
            bg, cap = places[i % len(places)]
            (root / "images" / f"img-{i + 1}.jpg").write_bytes(_controller(640, bg, 120 + 30 * (i % 3), 110 + 20 * (i % 4)))
            if captioned:
                (root / "images" / f"img-{i + 1}.txt").write_text(f"{trig}, {cap}")
        if state == "done":
            for step in (0, 250, 500, 750, 1000):
                for k, (bg, _) in enumerate(places[:3]):
                    # before training: no controller at all; then more and more like it
                    pic = _controller(384, bg, 80, 70) if step else _controller(384, bg, 900, 900, "a box")
                    (out / "samples" / f"17617{step:05d}{k}__{step:09d}_{k}.jpg").write_bytes(pic)
                if step:
                    (out / (f"{rid}_{step:09d}.safetensors" if step < 1000 else f"{rid}.safetensors")).write_bytes(lora)
        (root / "run.json").write_text(json.dumps({
            "id": rid, "name": name, "trigger": trig, "kind": "thing" if state == "done" else "style", "steps": steps,
            "rank": 16, "base": "flux2-klein-4b", "state": state, "error": "", "created": _t.time() - 86400,
            "lora": None, **({"started": _t.time() - 80000, "ended": _t.time() - 70000} if state == "done" else {})}))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--data", default="")
    ap.add_argument("--public-url", default="", help="the address through the proxy, e.g. https://hub.example.test")
    ap.add_argument("--proxy", default="", help="treat this peer as the trusted proxy (X-Forwarded-For is believed)")
    ap.add_argument("--lan-host", default="", help="the Hub's LAN address, for the Apps page")
    ap.add_argument("--sandbox", default="", help="a real sandbox daemon (http://IP:7000, token tok) that mounts "
                                                  "this Hub's data/workspace as /workspace")
    ap.add_argument("--object-info", default="", help="a real ComfyUI's /object_info saved as JSON, for the fake "
                                                      "ComfyUI to answer with (Settings -> Models -> Workflows)")
    a = ap.parse_args()
    from app.ui import system_routes                     # 0.113.0: this machine's memory says nothing of the VM's
    system_routes._memory_total = lambda: 64 * 1024**3
    base = Path(a.data or tempfile.mkdtemp(prefix="hub-dev-"))
    data, models = base / "data", base / "models"
    _install_fake_models(models, {"qwen3.8-27b", "qwen3.6-35b-a3b", "embed-text", "rerank", "embed-vl",
                                  "qwen-image-2.1", "qwen-image-2.1-turbo", "ernie-image-turbo", "z-image-turbo",
                                  "roest-v3", "roest-v3-turbo", "ace-step-1.5-xl-turbo", "stable-audio-3-medium",
                                  "wan2.2-5b", "wan2.2-s2v-14b", "flux2-klein-4b",
                                  "moonshine-streaming-small", "pocket-tts-en", "haru-4b-f16", "haru-4b-q8"})
    _seed_loras(data, models)
    for model in ("roest-v3", "roest-v3-turbo"):
        for name, hz in (("mic", 118), ("nic", 205)):          # the voices: a low one and a high one, as WAV
            (models / "speech" / model / "voices" / f"{name}.wav").write_bytes(_voice(hz))
    samples = data / "selftest"                                 # what selftest --speech leaves: Settings -> Sound
    samples.mkdir(parents=True, exist_ok=True)
    runs = (("roest-v3-turbo", "Røst v3 Turbo", 3.3, 12.9), ("roest-v3", "Røst v3", 3.4, 19.6))   # catalog order
    for model, _, secs, _ in runs:
        (samples / f"speech-{model}.mp3").write_bytes(silent_mp3(secs))
    (samples / "speech.json").write_text(json.dumps({
        "at": "2026-10-24 09:30", "cpu": "AMD Ryzen 9 5950X 16-Core Processor (avx2)", "threads": 10,
        "samples": [{"file": f"speech-{m}.mp3", "model": m, "name": n,
                     "text": "Og her kommer en sætning mere, så farten kan måles.", "seconds": secs, "compute": took,
                     "factor": round(took / secs, 2), "capped": False} for m, n, secs, took in runs]}))
    dist = ROOT / "frontend" / "dist"
    env = Env(data_dir=data, models_dir=models, llm_url="http://supervisor", llm_host="llm", comfy_url="http://comfy",
              searxng_url="http://searxng", sandbox_url=a.sandbox or "http://sandbox:7000", sandbox_ip="172.31.250.20",
              internal_token="tok", secret_key="dev", public_url=a.public_url,
              trusted_proxies=(a.proxy,) if a.proxy else (), lan_host=a.lan_host,
              lan_networks=tuple(_networks(["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"])),
              admin_user="soren", admin_password_hash=auth.hash_password("correct horse battery", n=2**10),
              static_dir=dist if (dist / "index.html").is_file() else None, speech_url="http://speech:7100")
    _seed_training(data)
    fakes = {"sup": {}, "llama": {"responder": responder},
             "comfy": {"audio_seconds": 3.0, "video_bytes": _test_clip(base), "pictures": _pictures()},
             "sandbox": {"handler": sandbox_handler(data / "workspace")}, "mcp": {}, "speech": {},
             # LoRA training: a job "trains" for a few minutes (60 looks, one per 5 s), then writes its results
             "trainer": {"root": str(data / "training"), "looks_to_finish": 60},
             # Settings -> Cloud: OpenAI-compatible, base URL http://cloud.test/v1, any key (0.37.0)
             "cloud": {"responder": lambda body: {"content": "The cloud model took it over and finished the work "
                                                             "(a fake answer from cloud.test)."}}}
    if a.object_info:
        fakes["comfy"]["object_info"] = json.loads(Path(a.object_info).read_text(encoding="utf-8"))

    async def fetch(url: str) -> bytes:                # Instagram fetches a signed link: here, from this server itself
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as c:
            return (await c.get(url)).content

    # Instagram (0.76.0): its sign-in page is not faked - the UI check sends the browser straight to the callback with
    # code CODE1 and the app's secret must be a1b2c3d4e5f6a7b8c9d0; posting works, the files fetched from here
    instagram = make_instagram({"fetch": fetch})
    router = HostRouter({"supervisor": make_supervisor(fakes["sup"]), "llm": make_llama(fakes["llama"]),
                         "comfy": make_comfy(fakes["comfy"]), "sandbox:7000": make_sandbox(fakes["sandbox"]),
                         "searxng": make_searxng(), "mcp.test": make_mcp_http(fakes["mcp"]),
                         "huggingface.co": make_hf(HF_DEMO), "civitai.com": make_civitai(CIVITAI_DEMO),
                         "delivery.civitai.test": make_civitai_delivery(CIVITAI_DEMO),
                         "speech:7100": make_speech(fakes["speech"]), "cloud.test": make_llama(fakes["cloud"]),
                         "trainer:7300": make_trainer(fakes["trainer"]), "api.instagram.com": instagram,
                         "graph.instagram.com": instagram, "graph.facebook.com": instagram,
                         "dialogue:7400": make_dialogue({})},        # Talk with Haru (0.131.0)
                        streaming=("llm",))
    t = Transports(llm=router, runner=router, comfy=router, sandbox=None if a.sandbox else router, web=router,
                   speech=router, trainer=router, dialogue=router)
    app = create_app(env, t, startup=False)
    app.state.hub.catalog._pins = {}                  # 0.133.1: the stand-in's files are not the real ones
    hub = app.state.hub
    fake_git(hub)
    # Talk with Haru: speech.cpp's conversation socket, faked - a quiet tone for every frame heard, and a few words
    hub.backend.dialogue.ws_url = FakeHaru({}, {0: "Hi Soren!", 3: " Good", 4: " to hear", 5: " you.", 40: " So,",
                                                 41: " what", 42: " are you", 43: " up to", 44: " today?"}).start()

    async def read_power() -> None:                    # the card's power, as in production (the fake reads 280 W)
        import asyncio
        asyncio.get_running_loop().create_task(hub.extras["energy"].run())

    hub.extras["startup_hooks"].append(read_power)
    print(f"SLQ Hub (fake services{', a real sandbox' if a.sandbox else ''}) on http://127.0.0.1:{a.port}  "
          f"data: {base}")
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning", proxy_headers=False)   # as in production


def fake_git(hub) -> None:
    """0.81.0/0.82.0: a git server (a Forgejo, unless one is set up), and a push that only plans and pretends ("push
    the game"): git_push's card and answer, without a repository or a server. The other git tools are offered but reach
    no server here. 0.83.0: Forgejo's admin API for Settings' Users on Forgejo, three users in memory."""
    from app.agent import gitserver as gs
    if not gs.configured(hub.settings):
        hub.settings.update("git", {"server": "forgejo", "url": "https://forgejo.example", "token": "dev",
                                    "admin_token": "dev-admin"})
    # 0.84.0: the server's repositories are bare ones in the data folder - adminsorenlyder/SLQ-Game-Lobby with a
    # game in it, and an empty one - so a project links, pulls and pushes with git for real.
    remotes = hub.env.data_dir / "dev-remotes"
    gs.GIT_OVERRIDE = f"file://{remotes}"
    lobby = remotes / "adminsorenlyder" / "slq-game-lobby.git"
    if not lobby.exists():
        import subprocess
        import tempfile
        env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "Søren",
               "GIT_AUTHOR_EMAIL": "soren@example.com", "GIT_COMMITTER_NAME": "Søren",
               "GIT_COMMITTER_EMAIL": "soren@example.com"}
        for bare in (lobby, remotes / "adminsorenlyder" / "empty.git"):
            bare.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, env=env)
        with tempfile.TemporaryDirectory() as seed:
            subprocess.run(["git", "clone", "-q", str(lobby), seed], check=True, env=env)
            (Path(seed) / "index.html").write_text("<!doctype html><title>SLQ Game Lobby</title>\n")
            (Path(seed) / "lobby.js").write_text("const beer = 10;\n")
            (Path(seed) / ".gitignore").write_text("node_modules/\n")
            subprocess.run(["git", "add", "."], cwd=seed, check=True, env=env)
            subprocess.run(["git", "commit", "-qm", "The lobby"], cwd=seed, check=True, env=env)
            subprocess.run(["git", "push", "-q", "origin", "main"], cwd=seed, check=True, env=env)
    users = {u["login"]: u for u in (
        {"login": "soren", "full_name": "Søren", "email": "soren@example.com", "is_admin": True,
         "prohibit_login": False, "active": True, "last_login": "2026-11-25T08:10:00+01:00"},
        {"login": "anna", "full_name": "Anna Hansen", "email": "anna@example.com", "is_admin": False,
         "prohibit_login": False, "active": True, "last_login": "1970-01-01T01:00:00+01:00"},
        {"login": "bo", "full_name": "", "email": "bo@example.com", "is_admin": False, "prohibit_login": True,
         "active": True, "last_login": "2026-11-02T19:40:00+01:00"})}

    async def admin_call(_hub, method: str, path: str, body: dict | None = None,
                         params: dict | None = None) -> httpx.Response:
        name = path.rsplit("/", 1)[-1].lower()
        if method == "GET" and path == "/admin/users":
            return httpx.Response(200, json=list(users.values()) if (params or {}).get("page") == "1" else [])
        if name not in users and method != "POST":
            return httpx.Response(404, json={"message": "user does not exist"})
        if method == "GET":
            return httpx.Response(200, json=users[name])
        if method == "PATCH":
            users[name]["prohibit_login"] = bool((body or {}).get("prohibit_login"))
            return httpx.Response(200, json=users[name])
        login = str((body or {}).get("username"))
        if login.lower() in users:
            return httpx.Response(422, json={"message": f"user already exists [name: {login}]"})
        users[login.lower()] = {"login": login, "full_name": (body or {}).get("full_name", ""), "is_admin": False,
                                "email": (body or {}).get("email"), "prohibit_login": False, "active": True,
                                "last_login": "1970-01-01T01:00:00+01:00"}
        return httpx.Response(201, json=users[login.lower()])
    gs._admin_call = admin_call

    async def plan(_hub, _wd, args: dict) -> gs.PushPlan:
        srv = gs.need(hub.settings)
        return gs.PushPlan("game", "octo", "game", "octo/game", "cheaper-beer", "1" * 40, "main", None,
                           ["a1b2c3d Cheaper beer", "9f8e7d6 Test the bar's prices"], 2,
                           " 2 files changed, 14 insertions(+), 3 deletions(-)\n public/js/bar.js  |  4 ++--\n"
                           " tools/selftest.mjs | 13 +++++++++++-", bool(args.get("pull_request")),
                           str(args.get("title") or "Test the bar's prices"), str(args.get("body") or ""),
                           srv.name, srv.web("octo", "game"))

    async def push(_hub, _wd, p: gs.PushPlan) -> gs.Pushed:
        url = gs.need(hub.settings).web("octo", "game") + "/pulls/7"
        return gs.Pushed(p, True, url if p.pr else "", 7 if p.pr else 0, p.pr)
    gs.plan_push, gs.push = plan, push


if __name__ == "__main__":
    main()
