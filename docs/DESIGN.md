# SLQ Hub — design

SLQ Hub is a self-hosted assistant that tries to get as close as possible to
working with Claude, on one AMD Radeon RX 7900 XTX (24 GB) in a Proxmox VM.
It is also the **only owner of that GPU**: every other app on the network
(FamilyLog, TwinCAT Coagent, …) calls models through the Hub, and the Hub's
queue decides what runs when.

Nothing in it is TwinCAT-specific. Domain knowledge arrives as skills
(SKILL.md bundles, the format Claude uses): imported, or made in the Hub with
the assistant from the user's own material (§6 "Skills").

Decided 2026-10-21 in eight rounds of questions. This file records what was
decided and how the pieces fit; `docs/INSTALL.md` is the step-by-step guide.

---

## 1. Decisions

| Topic | Decision |
|---|---|
| Old GPU VM 104 (Ollama/ComfyUI) | Shut down and kept as a fallback, `onboot 0`. The Hub VM takes the 7900 XTX. |
| SLQ Companion, Hermes Agent | Retired. Nothing in the Hub exists to keep them alive. |
| Creating the VM | One script on the Proxmox host (`proxmox/create-vm.sh`): q35 + OVMF + cloud-init + the GPU's `hostpciN` line copied from VM 104. |
| OS | Ubuntu 24.04 LTS with the HWE kernel (7.0). AMD supports Radeon on 24.04.5 only with HWE. |
| Running services | Docker Compose. `update.sh` with backup and automatic rollback, as in SLQ and FamilyLog. A backup every night too (0.133.0). |
| VM size | 40 GB RAM, 500 GB disk. |
| Access | Web UI on a subdomain through Nginx Proxy Manager, with login. The model API answers only from LAN/WireGuard, except for keys set to work away from home (a person's phone), which also work through the proxy. |
| Users | One owner (the admin). The owner can add people from the household (0.11.0): the same chat with their own login, at home or also away, their chats kept on their own device. Other apps get API keys. |
| Inference engine | llama.cpp (`llama-server`), started and stopped by the Hub. No Ollama: one queue, not two. |
| Language models | Qwen3.8-27B (main, vision, tools, thinking) and Qwen3.6-35B-A3B (fast MoE). |
| Main model settings | Q4_K_M-class quant, 64K context per conversation, KV cache q8_0. |
| Stuck turns | A small model that gets stuck hands the turn over to a stronger model on the server (Settings → Assistant, default Qwen3.8 27B), in the same lease. |
| Cloud | Automatic escalation for hard tasks, but **only in web chats inside projects where it is switched on** (off by default), and after the stronger local model. API calls from apps never leave the house. |
| Images | Understand (vision), generate, edit, and classical processing (crop, scale, convert, OCR). |
| Image engine | ComfyUI, headless behind the Hub. |
| Sound (0.13.0) | The agent makes speech, music and sound effects as audio files. Speech runs on the CPU in its own container (Chatterbox: Røst v3 for Danish, Chatterbox Multilingual V3 for 23 languages), so the chat model stays on the card; music (ACE-Step 1.5) and sound effects (Stable Audio 3) run in ComfyUI through the queue. No video. |
| Where images are made | In the chat only. No separate studio section. |
| API clients | FamilyLog (Ollama API) and TwinCAT Coagent (format unknown, so all three: OpenAI, Ollama, Anthropic, with a CORS allowlist). |
| Queue policy | Priority + FIFO. Interactive web chat before apps, apps before background work. FIFO within a priority. Jobs for the loaded model are grouped to avoid model swaps. |
| Queue granularity | A whole agent task (one user turn with all its tool calls) holds the GPU until it is done - except while it waits for the user's answer to a question (0.16.0). |
| Parallelism | 2 slots per model: another request for the **same** model may run beside an agent task. Model swaps and image jobs wait. |
| Stack | Python 3.12 + FastAPI backend, React + TypeScript + Vite frontend (the same as SLQ and FamilyLog, so the queue, sync and Ollama code carries over). |
| Agent tools | Web search + fetch (own SearXNG), code execution in a sandbox, project files, MCP servers. |
| Harness features | Skills, memory, artifacts (live HTML/React), subagents + context compaction. |
| Approval | Runs freely inside the sandbox. Asks only for actions outside it (MCP tools; with the internet set to ask first, also going online): Allow once, Allow in this chat, Always, Deny. |
| File sync | A project's folder can be the clone of a repository on the git server (0.84.0): the Hub pulls, commits and pushes, and a PC clones the repository. SLQ Sync (SLQ Companion's protocol and SLQSync.exe) did this until 0.83.x; its history store stayed as the Hub's own. |
| UI language | English. The model answers in the language it is spoken to. |
| Mobile | Responsive layout + installable PWA from the start. |
| Document libraries | Yes, multimodal RAG with citations. |

---

## 2. Topology

```
Proxmox host
└── VM "slq-hub"  Ubuntu 24.04 HWE · amdgpu-dkms 31.60 · Docker · 40 GB RAM · 500 GB
    │  RX 7900 XTX passed through (hostpci from VM 104)
    │
    ├── hub        FastAPI + built React UI. Owns auth, chats, projects, the GPU
    │              scheduler, the agent harness and every public API.
    │              Published: 8080 (UI + API) and 11434 (same app, Ollama-style URL).
    ├── llm        llama.cpp ROCm image + a small supervisor. Starts/stops one
    │              llama-server per model when the Hub says so. Internal only,
    │              no way out (the inner network, below).
    ├── comfyui    ComfyUI on PyTorch ROCm 7.14. Internal only, no way out
    │              (127.0.0.1:8188 on the VM for maintenance through an SSH tunnel).
    ├── speech     Text to speech on the CPU (Chatterbox, Røst; CPU PyTorch).
    │              No GPU. Internal only, no way out.
    ├── searxng    Web search for the agent. Internal only.
    ├── sandbox    Ubuntu with Python, Node 24, .NET 10 (C#), ImageMagick, Tesseract, ffmpeg …
    │              runs the agent's commands as uid 1000 in /workspace; sees data/git
    │              read-only at /hub-git (0.81.0). Own network, blocked from the LAN.
    └── windows    Optional (0.39.0, profile "windows"): Windows in a KVM VM inside a
                   container (dockur/windows), for Windows-only tools the owner serves
                   to the Hub - an MCP server. On sbx at .30 under the sandbox's rules;
                   RDP published for the owner.
```

Networks:

- `core` — hub and searxng: the two that use the internet (web pages, model
  downloads, search engines).
- `inner` (0.15.0) — hub, llm (172.31.251.11), comfyui (.12) and speech
  (.13); the Hub is .10. The model containers need nothing outside it, so
  `DOCKER-USER` and `INPUT` rules on the VM drop new connections from their
  addresses to anything outside `172.31.251.0/24`: the internet, the LAN and
  the VM itself. A model file, a ComfyUI node or a Python library in them
  cannot phone home. New connections inside the network (to the Hub, to each
  other) pass, and so do replies to the Hub's connections and to ComfyUI's
  maintenance port. Firewall rules rather than Docker's `internal` networks,
  which publish no ports - ComfyUI's maintenance port is published on the
  VM's loopback.
- `sbx` — hub and sandbox only. The sandbox is not on `core`, has no Docker
  socket, and `DOCKER-USER` rules on the VM drop its traffic to private
  ranges (internet stays open for `pip install`, `git clone`, …).
- The optional `windows` container (0.39.0; Søren: "I want it all on the
  Ubuntu VM" - TwinCAT's compiler runs only in XAE on Windows, so checking
  PLC code for real needs a Windows) is on `sbx` at 172.31.250.30, and the
  firewall gives that address the sandbox's rules (`SANDBOX_IPS`): Windows
  reaches the internet, not the LAN, the containers or the VM; the Hub's
  connections to it (an MCP server in it) and RDP from the LAN (published
  port 3389) are not new from it, so they pass. dockur/windows runs a QEMU/KVM
  VM in the container (`/dev/kvm`, `/dev/net/tun`, `NET_ADMIN`), installs the
  chosen Windows by itself (`WINDOWS_VERSION`, default `10l`, Windows 10 LTSC)
  and logs its user on, which XAE-like tools need. `update.sh` writes a random
  `WINDOWS_PASSWORD` into `.env` when the profile is on and none is set
  (dockur's default is `admin`). Its disk is `windows/storage`, outside
  `data/`, so not in the backups. Nothing in the repo installs anything into
  it: what runs there is the owner's (an `install.bat` in `windows/oem` runs
  at the end of the installation).

All of this was tested with Docker 29.9.1, the compose file's networks and
the real firewall script outside the VM (0.15.0): before the rules a model
container reached the internet, the LAN and the VM; after them none of the
three, while the Hub reached the models by name, the internet and the
sandbox, the sandbox kept its internet and lost the LAN and the models, and
both published ports answered. The Hub's default route went through `core`.
Moving running 0.14.0 containers from `core` to `inner` with `compose up`
worked too.

Volumes (host paths, all under `/srv/slq-hub`):

| Path | Contents |
|---|---|
| `data/` | `hub.db`, settings, chats, uploads, generated images, project files, sync revisions, skills, memory, libraries, the sandbox's home, the Hub's copies of git repositories (`data/git`, 0.81.0; a linked project's in `data/git/projects/<id>`, 0.84.0). Backed up by `update.sh` (not the logs, the sandbox's NuGet caches, .NET build output or `data/git` - fetched again from the server, and left in place by a restore). |
| `models/llm/` | GGUF files. Not backed up (re-downloadable). |
| `models/comfy/` | ComfyUI model folders (`diffusion_models/`, `text_encoders/`, `vae/`, …). |
| `models/speech/` | The speech models (made by the Hub on the first download; the speech container mounts `models/` read-only). |
| `comfy/` | ComfyUI input/output/user folders. |

---

## 3. The GPU scheduler (the queue)

There is one card. Everything that touches it goes through
`backend/app/gpu/scheduler.py`: web chat turns, API calls from apps, image,
music and sound-effect jobs, and library indexing. CPU work does not ask the
queue: the CPU embedding models, and speech, which runs in its own container
without a GPU. The queue lives in memory, as in SLQ: a request
that was waiting when the backend restarted cannot be resumed anyway,
because its connection is gone. Finished jobs are written to the database
for statistics.

### Concepts

- **Residency**: what is loaded on the card. Examples: `llm:qwen3.8-27b`,
  `llm:qwen3.6-35b-a3b`, `comfy`, `embed-gpu`, and `train` - the LoRA
  trainer, which takes the whole card (0.50.0). One at a time.
- **Slots**: how many jobs a residency serves at once. LLMs have 2
  (`llama-server -np 2`), ComfyUI and GPU indexing have 1. The Hub never sends
  llama-server more requests than it has slots, so the queue the UI shows
  is the real one.
- **Job**: one unit of work with an owner (`web`, or an API key's name), a
  priority, the residency it needs, and its enqueue time.
- **Priority**: `interactive` (the web UI) → `normal` (apps, by default) →
  `background` (indexing, batch work). Each API key carries its own
  priority.
- **Lease**: an agent task holds its slot for the whole turn, including the
  pauses while tools run. Inside its lease it may switch residency, for
  example to ComfyUI for `image_generate` and back to the LLM afterwards.
  While the turn waits for the user's answer to a question (an MCP tool, the
  internet asking first), it gives the card up (`Ticket.pause`) and queues
  again with the answer (`Ticket.resume`: the same owner, residency, priority
  and lease; the same ticket, so its subagents keep working with it) - a
  person away from the screen holds nothing up (0.16.0). The chat shows the
  place in the queue if it has to wait then.

### Admission (re-run on every state change)

1. Sort waiting jobs by (priority, enqueue time). The first one is the *head*.
2. If the head needs what is loaded and a slot is free, it starts. Then other
   waiting jobs that need the same residency fill any free slots.
3. If the head needs something else:
   - **Affinity**: while the head has waited less than `affinity_window`
     (default 20 s), waiting jobs for the loaded model with the same or better
     priority may still use free slots. This groups same-model work and saves
     swaps.
   - After that a **switch is pending**: nothing new is admitted. When the
     last running job releases, the scheduler unloads (llama-server stop or
     ComfyUI `/free`), loads what the head needs, and starts it.
   - **The card must be empty for a chat model** (0.22.1). The scheduler only
     knows what it loaded, and ComfyUI can hold the card after a job the Hub
     gave up on: in the first test run on the card (2026-10-25) ComfyUI
     stopped answering during a video, kept its memory, and the next seven
     chat model loads failed (out of memory). Before an LLM loads, and when
     ComfyUI's `/free` leaves the card in use, the backend tells ComfyUI to
     interrupt what it runs, clear its queue and free the card, and watches
     the VRAM until it is under 2.5 GB (two minutes at most); a model that
     still did not fit (llama-server's "out of memory") is tried once more
     after that. A job the Hub stops waiting for is cancelled in ComfyUI
     (`/interrupt` for its prompt, and out of the queue); a ComfyUI that is
     slow to answer while a job runs (loading a large model) is waited for,
     not failed, and its last node list stands in when it is too busy to list
     them.
   - **Following a job** (0.22.2). The Hub hears a job's progress over
     ComfyUI's websocket, without keepalive pings: in the second test run the
     socket closed during a 14B video job, 162 s after its last message, and
     the Hub gave up - and cancelled - a job that ComfyUI's log shows going
     on for almost five minutes more (busy loading its second expert, it had
     not answered the client's pings).
     A closed socket now only means asking instead: `/history/<id>` until the
     job is there, every second; a job in neither the history nor `/queue` is
     gone - ComfyUI keeps both in memory, so it restarted (or the job was
     deleted) - and that ends the call at once, said as such; five minutes
     with no answer at all ends it too.
4. A lease that asks to switch takes precedence over waiting jobs. It
   waits only for the other running jobs to finish; the lease keeps its slot.
5. Cancelling a waiting job removes it. Cancelling a running job aborts its
   HTTP stream: llama-server stops generating when the client disconnects, and
   ComfyUI gets `/interrupt`.

### What clients see

- The web UI shows the turn's state under the answer ("Waiting for the card,
  2 jobs ahead", "Getting the card ready", "Working"), and the GPU plate
  at the bottom of the sidebar shows what is loaded, the slots in use and how
  many wait. It opens the queue: running and waiting jobs with owner,
  priority, model, wait time and a cancel button.
- An API caller just waits. Its HTTP request stays open until the job starts,
  and streaming then begins as normal. After `queue.max_wait_s` (default
  30 min) it gets 503.

### Example

An agent turn in the web UI runs on Qwen3.8 in slot 1. FamilyLog asks
Qwen3.8 to categorise 40 transactions, and runs at once in slot 2. Then FamilyLog
asks for Qwen3.6-35B-A3B. That job waits until the agent turn is done, the
card switches models, and it runs. If the agent turn asks for an image
meanwhile, it waits for FamilyLog's slot-2 call to finish, the card switches to
ComfyUI, renders, and switches back on the agent's next model call.

### Energy and cost (0.24.0)

Søren asked for the total cost per chat and per project at a fixed 3 kr per
kWh, and a token counter per person and for himself, with a usage limit for
the children's profiles to come.

**The reading.** The supervisor's `/gpu` adds the card's own power reading
from amdgpu's hwmon (microwatts): `power1_average`, else `power1_input`, and
the limit `power1_cap`. On VM 222 (RX 7900 XTX, read by Søren on 2026-10-25)
there is `power1_average` - 337 W while it built code, against a 339 W cap
(default 339, 305-350 W), and 65 W idle (after the 0.24.0 update, so with
the default chat model loaded) - and no `power1_input`; the label is PPT. It is
the card's figure, not the PC at the socket. At 65 W the idle card alone is
about 1.56 kWh a day, 4.68 kr at 3 kr per kWh.

**Splitting it** (`app/gpu/energy.py`, `EnergyMeter`). Time is cut at every
change of what runs or loads (the scheduler's new `on_change`, called on each
broadcast) and at every reading - every 2 s while something runs, every
60 s while the card is idle (a job starting after idle reads at once). An
interval's energy - the latest reading times its length (at most 30 s) - goes
in equal shares to the jobs running in it (`Job.energy_j`); while an idle card
loads for the head of the queue, to that job. Settings → Usage adds a fixed
number of watts for the rest of the PC while the card works (`costs.other_watts`,
0). What the card draws while nobody uses it is kept apart ("The card, idle").
A finished job's energy goes to its run (`meta["run_id"]`): a turn can be
several jobs (it gives the card up while it waits for an answer), and the turn
takes the sum when it ends.

**Counting it** (`app/usage.py`, table `usage_daily`: local day, who, project).
An agent turn is counted once, when it ends (`finish_turn`): its usage gets
`energy_wh`, `cost` (kr at the price of the day, `costs.price_per_kwh`, 3.00)
and `gpu_seconds` - shown under the answer, and kept on the device for a
person's - and the day's row for who ran it ("owner", "tests" or
"user:<id>", with the project) gets the answer, its tokens (read = the prompt
less what came from llama-server's cache, written, from the cache), energy,
cost and seconds. Any other job is counted when it finishes (`job_finished`):
an app's call on the model API under "key:<name>" with the tokens its handler
noted on the job, library indexing under "library", loading models under
"system". The queue log keeps each job's energy too. Rows stay when chats go.
A chat moved into a project (0.31.0) takes its rows along (0.34.0): its
turns - counted for the owner without a project - count for the project
(`usage.move_chat`, in the move's transaction), so the project's total is
what its chats used; the totals per who stay as they were. Søren's CM98 said
2.04 kr while one of its six chats alone said 2.72 kr: that chat had done its
work before it was moved in. Chats moved before 0.34.0 are settled when the
Hub starts (`settle_moved_chats`, once: `usage_moved` in the chat's settings),
the turns that ended before the move's revision in the project ('moved in
from the chat "<title>"'); one without such a revision (no files, or renamed
since) keeps its turns where they were.

**Where it shows.** Under each answer: time, tokens, energy and cost. A chat's
⋯ menu: its total (answers from before 0.24.0 carry no energy and are said to
be unmeasured). A project's page: its total since counting began (chats
deleted since included) and each chat's cost - and, since 0.34.0, under its
title what each chat did: its answers, the models that worked in the order
they did (each turn's first and those it was handed over to, a cloud model by
its name), the time its turns took, the card's energy, the tokens read and
written, and how its last turn ended when that needs a look (not finished at
the step limit, stopped, failed) and the last review's verdict; "No answers
yet" for an empty chat (`store.runs_overview`, from the runs' steps with
SQLite's JSON functions). Settings → Usage: the card's
draw now and its limit, then per who for today, this month, last month (0.106.0)
or all time - chats started (0.106.0), answers and jobs, tokens read and
written, time on the card (in minutes since 0.106.0), energy, cost - with a
total; the price and the rest of the PC's watts. `usage.who_total(who,
period)` is what a limit for a person can read.

**Chats started (0.106.0).** Søren: "statistik over brugere i hubben (antal
chats started, antal minutter, og kosten i kr)" - the owner and every person
were rows already, with their minutes on the card and cost; the count of chats
was missing. `usage_daily.chats` (migration 9): a chat counts at its first
answer (`finish_turn(first=True)`) - the owner's when its run is the chat's
first (`count_runs`), a person's when the conversation her device sent has no
answer in it yet (her chats live on her device; the Hub never sees them
otherwise). A chat moved into a project takes its count along with its first
turn (`move_chat`). The owner's chats from before were counted once at start
(`count_old_chats`, marked in `once_done`): each chat still here, by its first
run's local day - chats deleted earlier and a person's earlier chats cannot be.
Last month is `bounds("last_month")`: its first day up to this month's.

---

## 4. Models

Defaults (`backend/app/catalog/models.json`; Settings → Models changes the
server parameters per model, stored in `data/models.override.json`). More
language models come from Hugging Face (Settings → Models → Add from Hugging
Face, `backend/app/hf.py`): any GGUF repository - the Hub groups its files into
quantisations (split files together, the vision projector apart - also one named
`...-vision-f16.gguf` rather than `mmproj...`; MTP heads and draft models for
speculative decoding left out; two files of one quantisation, like `Model-Q4_K_M`
and `Model-noMTP-Q4_K_M`, by what their names do not share), rates each
against the card's VRAM, and stores the entry in `data/models.custom.json`
(files under `models/llm/hf/<owner>--<name>/`, downloaded by the Hub's own
queue; a Hugging Face token for gated repositories - Settings → Models →
Sign-ins for downloads, or `HF_TOKEN` in `.env`). They start with two slots
in a unified KV pool, q8_0 cache and the context chosen when adding them:

| Id | File | Context | Notes |
|---|---|---|---|
| `qwen3.8-27b` | `unsloth/Qwen3.8-27B-GGUF` `Qwen3.8-27B-UD-Q4_K_M.gguf` (16.5 GB) + `mmproj-F16.gguf` (0.9 GB) | 80K shared pool (`-c 81920 -np 2 -kvu`) | KV q8_0, flash attention on. Vision, tools, thinking. |
| `qwen3.6-35b-a3b` | `unsloth/Qwen3.6-35B-A3B-GGUF` `Qwen3.6-35B-A3B-UD-IQ4_XS.gguf` (17.7 GB) + `mmproj-F16.gguf` | 64K | Fast MoE (3B active). Q4_K_M plus mmproj is too tight on 24 GB. |
| `embed-text` | `Qwen/Qwen3-Embedding-0.6B-GGUF` `Qwen3-Embedding-0.6B-Q8_0.gguf` | — | CPU (`--device none`); started when needed, stopped after 15 idle minutes. |
| `rerank` | `ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF` | — | CPU, the same way. |
| `embed-vl` | `mradermacher/Qwen3-VL-Embedding-2B-GGUF` Q8_0 + mmproj | — | Page images for libraries. Always CPU for queries; indexing on the CPU by default, or on the GPU as a background queue job (Settings → Assistant → Libraries). |

**Sound models** (0.13.0; Settings → Models → Sound, music and speech; none
is downloaded by default). Details in section 8.

| Id | Files | Runs on | Licence |
|---|---|---|---|
| `roest-v3` | `CoRal-project/roest-v3-chatterbox-500m`: T3 (2.1 GB), Resemble's S3Gen (1.1 GB) and voice encoder, the voices Mic and Nic | CPU | OpenRAIL |
| `roest-v3-turbo` | `CoRal-project/roest-v3-chatterbox-350m`: T3 (1.9 GB), the two-step S3Gen (1.1 GB), its GPT-2 tokenizer, the same voices | CPU | OpenRAIL |
| `chatterbox-multilingual-v3` | `ResembleAI/chatterbox`: `t3_mtl23ls_v3` (2.1 GB), the built-in voice `conds.pt`; S3Gen, voice encoder and voices shared with Røst v3 | CPU | MIT |
| `ace-step-1.5-xl-turbo` | `Comfy-Org/ace_step_1.5_ComfyUI_files`: XL turbo bf16 (10 GB), Qwen3 0.6B encoder, 4B planner (8.4 GB), VAE | GPU | MIT |
| `ace-step-1.5-turbo` | the same repository: turbo (4.8 GB), 1.7B planner (3.7 GB), shared encoder and VAE | GPU | MIT |
| `stable-audio-3-medium` | `Comfy-Org/stable-audio-3`: checkpoint (9.2 GB), T5Gemma encoder (1.2 GB) | GPU | Stability AI Community (free under USD 1M revenue) |

Not chosen: YuE and OmniVoice (non-commercial licences), MiniMax Music
(unclear licence, slow), Stable Audio Open (superseded by Stable Audio 3).

**Video models** (0.19.0; Settings → Models → Video models; none is
downloaded by default). Details in section 8.

| Id | Files (`Comfy-Org/Wan_2.2_ComfyUI_Repackaged`) | Abilities | Licence |
|---|---|---|---|
| `wan2.2-5b` | TI2V 5B fp16 (10 GB), Wan 2.2 VAE (1.4 GB), umt5-xxl fp8 (6.7 GB, from the Wan 2.1 repository) | description, picture | Apache 2.0 |
| `wan2.2-i2v-14b` | i2v high and low noise experts fp8_scaled (14.3 GB each), lightx2v 4-step LoRAs v1 (1.2 GB each), Wan 2.1 VAE, umt5-xxl | picture, first and last picture | Apache 2.0 |
| `wan2.2-t2v-14b` | t2v experts fp8_scaled, lightx2v 4-step LoRAs v1.1, Wan 2.1 VAE, umt5-xxl | description | Apache 2.0 |

Searching for a model that is in the Hub's own list (Seed-VC, Wan) in the
Hugging Face dialog points to its section instead: that dialog adds GGUF chat
models only.

VRAM budget for Qwen3.8-27B (from its config: 16 full-attention layers × 4
KV heads × 256 head dim): weights 15.3 GiB + mmproj 0.9 + recurrent state
0.3 per slot + KV q8_0 for an 80K pool ≈ 2.7 GiB + compute buffers ≈ 1.5 GiB
→ about 21 GiB. One conversation can use up to 64K tokens (the agent compacts
before that), and both slots share the pool.

**Context per chat** (0.26.0). The server's context (`-c`, the shared pool)
and what one chat's request may use (`--kv-unified-per-slot`, the agent's
budget, what `/api/show` and `/api/ps` report) are two settings: Settings →
Models → Settings has both (`server.ctx`, `server.per_request`). Empty, the
second is the card's `context_per_request`; it is never more than a slot has
(the pool with a unified cache, else an equal share) and must be at least
4,096 and at most the context. Before, only the pool could be changed, and a
chat kept the card's 65,536 whatever the pool (chat 74 ran with 128,000). The
dialog says what one chat may use now and what the model was trained for
(`{arch}.context_length` from the file's header, `app/gguf.py`). The KV cache
is reserved when the model loads, so a pool too big for the card stops
llama-server from starting; per token the 27B's q8_0 cache takes 16 × 4 × 256
× 2 values ≈ 34 KiB by the numbers above (not measured). A change reaches
llama-server when the model is loaded again; a turn in between learns the
running server's size from its refusal (§6 "The real token count"). Null for
the context, the slots or the RAM cache means the card's value again; a slot
count below one is refused.

**Delete files** (0.27.0). A downloaded model from the Hub's own list (any
group) can give its disk space back: `DELETE /hub/api/models/{id}/files`
deletes the files that no other model uses - downloaded or being downloaded,
its own files and those of the models it requires (Wan's text encoder serves
the 5B, the Turbo and the 14B pair; Qwen-Image 2.1 Turbo requires the base) -
and Download fetches them again. Refused while it is in use: on the card,
waited for by a queued job, the chat model, the apps' fallback, the hand-over
model, chosen under Assistant (Images, Sound, Video), ComfyUI working, or a
library reading with the helpers. The list says what it would give back
(`freeable`); with nothing to give, the button is off. A model the owner
added goes with Remove, as before.

**Uploads (0.62.0).** Settings → Models → Upload takes a model from the
owner's computer: a .gguf language model (with its vision projector), an
SDXL checkpoint, or the missing files of a model in the Hub's list (a gated
one such as klein 9B, or one already on the computer); a klein training's
base model files likewise (Base model files, on the training). The browser
sends a file in 32 MiB pieces (`app/uploads.py`, `PUT
/hub/api/model-uploads/{id}?offset=`), so one request stays under the proxy's body
limit and a lost connection, a closed page or a restart costs one piece:
choosing the same file again (name, size, date) goes on where the Hub's copy
ends. The upload lies in `models/.uploads`, on the models disk, and is moved
into place with a rename; one nobody took is deleted after three days. What
a file is, is read from its own header as soon as that has arrived
(`inspect`: the GGUF's architecture, size, context and chat template; the
safetensors' SDXL check of a link's file), so a wrong file is said after the
first piece. A listed model's file must match its size within 3% (some sizes
are rounded in the catalog) and its SHA-256 when the catalog has one; a
training base's file Hugging Face's size exactly. An uploaded model has no
source to download from again: a lost file is uploaded again. The updater
waits for an upload that is coming in.

**Settings → Models in parts (0.65.0)**: Language (the defaults and the
language models), Images, LoRAs (with Train a LoRA), Sound, Video, Libraries
and Sign-ins - pills under the tabs, each at its own address
(`/settings/models/<part>`), the last one opened coming back.

**Sign-ins for downloads (0.64.0).** The Hugging Face read token (gated
models: klein 9B, its uncensored encoder) and the Civitai API key are
settings (`tokens`), set in Settings → Models like the cloud API key in
Settings → Cloud: in `data/settings.json` on the VM, masked in the UI (the
mask sent back leaves them as they are), the owner's alone, outside the
troubleshooting export's sections. `app/tokens.py` gives every download path
the token when it sends a request - Settings first, then `HF_TOKEN` /
`CIVITAI_TOKEN` in `.env`, which still work - so a saved token works without
a restart. Each goes only to its own site. Hugging Face's whoami API says
whether it takes a token, whose it is and, for a fine-grained token, whether
it may read gated repositories (a common reason for a 403 with the licence
accepted).

Searching by name (Add from Hugging Face): the Hub asks
`/api/models?search=<longest word>&filter=gguf&sort=downloads` and keeps the
repositories whose id contains every word of the query; owner/name or a link
looks the repository up directly. Q8_0 is preselected where it fits the card
comfortably (small models), and 16-bit files say they are twice its size.

**Per model** (Settings → Models → Settings, stored in
`data/models.override.json` beside the server parameters): thinking in chats -
follow the chat's and Settings' choice, always think first, or never - and
sampling for answers with and without thinking (temperature, top_p, top_k,
min_p, presence penalty; checked against limits), which replaces the card's
values until reset. The order for thinking: the turn's toggle, the chat, the
project, the model's own choice, then Settings.

**Names (0.14.0).** Settings → Models → Rename gives a chat or picture model
the owner's name: `name` becomes it everywhere a person reads a model's name -
the composer, the turn's footer, the hand-over notice, the picture menu, tool
results, Settings, the queue plate, people's chats and the phone page (its
list comes from `/v1/models`' `name`). A bundled model keeps it in
`data/models.override.json` (`llm` or `comfy`, `name`) and its own name as
`name_card`, with "Use Qwen3.8 27B" (its own name) to go back; one the owner
added changes its entry in `models.custom.json`. The id - what apps, keys,
aliases and settings use - never changes, and `/api/tags` lists ids. Two
models in a group cannot share a name. The model's own texts (its system
prompt, who takes over, the image tools' model lists) say both,
`Catalog.label`: "You run as Store hjerne (Qwen3.8 27B)", so what it knows
about the model still applies. Sound and helper models keep their names (texts
and descriptions refer to Røst and Chatterbox by name).

**Order (0.17.0).** Settings → Models has arrows on each chat and picture model;
the owner's order is stored in `data/models.override.json` (`order`: `llm`,
`comfy`, lists of ids) and applied when the catalog loads, so everything that
lists models follows it - the composer's model and picture menus, Settings,
people's chats, and `/v1/models` and `/api/tags` (the phone page's list).
Models the order does not name come after the ones it does, in the catalog's
order (bundled, then added), so one added later goes last; a removed one
leaves the order. `PUT /hub/api/models/order` (`group`, `ids`), the owner's
only.

Sampling comes from the model cards. Qwen3.8 with thinking: temperature 1.0,
top_p 0.95, top_k 20. Without thinking: 0.7 / 0.8 / 20, presence penalty 1.5.
Models added from Hugging Face have no card values; those of the Qwen3 family
(the GGUF architecture starts with `qwen3`: stored when added, or read from
the file's header for models added before 0.9.1) get the same Qwen values.
Others leave sampling to llama-server. A model's own sampling (above) replaces
both. A sampling flag among a model's extra
llama-server flags (`--temp`, `--top-p`, `--top-k`, `--min-p`,
`--presence-penalty`, ...) wins: the request then leaves that value out.
The Qwen3.8 template accepts only `reasoning_effort` = `low`, `medium` or
`xhigh` and fails on anything else, so the Hub never sends any other value.
Qwen4 (architecture `qwen4exp`, 0.113.0) gets its own card's values: the same,
but no presence penalty while it thinks.

**Qwen4 and llama.cpp b12973 (0.113.0).** Søren, with unsloth/Qwen4-35B-A3B-GGUF
in the Hugging Face dialog, which offered only the 1-bit files: "Kan jeg køre
den her?" Of Qwen4-35B-A3B's 56.4B parameters 20.5B are a per-layer n-gram
table (`per_layer_token_embd`) that only gives a few rows per token; llama.cpp
reads those rows from the model's file as they are needed, with the table kept
off the card. unsloth's GGUFs put the table in a part of its own (11.5 GB; 21.8
in Q8_K_XL), so a 4-bit Qwen4 needs about 20.5 GB on the card, not 32.
- **The dialog** (`hf.lookup`): for an architecture in `DISK_TABLE_ARCHS` it
  reads the first 256 KB of each split choice's later parts (a range request;
  `gguf.tensor_names`) and marks a part that holds nothing but the table as
  read from the disk (`choice.disk`). The size on the card - and the lamp - is
  the weights without those parts, plus the chosen vision projector (which
  llama.cpp also puts on the card; before 0.113.0 the dialog left it out for
  every model). On a 24 GB card UD-IQ4_XS and UD-IQ4_NL then fit with a
  shorter context, as unsloth recommends.
- **llama-server** (`catalog.DISK_TABLES`): a `qwen4exp` model starts with
  `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU` (unsloth's
  Qwen4 guide; b12973's own help: lazy mode reads such tensors' rows from the
  disk on demand) - left out when the owner's extra flags set any of those.
- **llama.cpp** moved from b11783 (October) to b12973 (3 December 2026,
  `server-rocm-b12973`, its image checked on ghcr.io): Qwen4 needs llama.cpp
  from ggml-org/llama.cpp#33626 (merged 3 December); b11783 knew `qwen4exp`
  only as Qwen3.8-Flash-Next (b10660, August). Checked on b12973 built from
  source on the CPU here: every command line the Hub builds (both bundled chat
  models, the three helpers on the CPU and on the card, a Qwen4 model with and
  without the owner's own flags) parses and stops only at the missing model
  file; with a tiny random model, reasoning control as the Hub uses it (Stop
  thinking: the Hub's own `end_reasoning`, the budget message, the answer
  after it) with Qwen3.5's and Qwen4-35B-A3B's chat templates; the stream's
  last chunks (usage and timings in a chunk without choices), `/tokenize`,
  `/metrics` and `/v1/embeddings` as before. `.env` pins the image
  (`LLAMA_IMAGE`) and install.sh wrote b11783 there, so a Hub installed before
  0.113.0 keeps b11783 until its owner changes that line - the dialog says so
  for a Qwen4 model (`meta.llama_needs`, `meta.llama_build`). Since 0.115.2
  the build is the llm container's own: its Dockerfile keeps the image it was
  built from (`HUB_LLAMA_IMAGE`), the supervisor's `/status` gives it, and the
  Hub's own `LLAMA_IMAGE` is only the fallback - that one is `.env` as it was
  when the Hub's container was made, and rebuilding only llm leaves it old
  (Søren, 4 December). The warning sets the line with one `sed` command, not
  an editor: his terminal's multi-line paste joined `.env`'s lines in nano.
  Not built: MTP drafting (Qwen4's built-in head), and the
  larger table some people swap in (`--ple`, Q8_0, 20 GB on the disk).
- **The context, counted (0.114.0).** Søren: "32k context er jo aaalt for
  lidt.. Qwen 4 understøtter op til 1 mill" - and, against my "you do not need
  that trick" (experts in RAM): "det har jeg jo hvis jeg vil have en stor
  context". He was right: the trick is how a long context gets room on the
  card. The lookup reads one quant's first file further (`hf._model_header`:
  the first 256 KB carry the model's numbers; a mixture of experts' tensor
  list comes after the tokenizer, read on to 48 MB, parsed in a thread) and
  says what one token adds to the KV cache (`gguf.kv_shape`: each attention
  layer's KV heads times K and V length; the hybrids' Gated DeltaNet layers
  keep a fixed state - every `full_attention_interval`-th layer or the
  `recurrent_layers` list, 4 for qwen4exp as llama.cpp defaults; an MTP head
  is left out; Qwen4's QSA indexer adds one key head per attention layer,
  twice when it pools) - for the families the Hub can count (`KV_PLAIN`,
  `KV_HYBRID`; sliding windows, MLA and state-space models are not counted
  and keep the old rule of thumb) - and how a mixture of experts' weights
  split (`gguf.moe_shape`: the routed experts' share by element counts, the
  same for every quant; in bytes a little less, as quants keep the rest at
  more bits). Qwen4-35B-A3B: 12,800 elements a token (10 of 40 layers), so 32K
  in q8_0 is the 340 + 85 MiB the 3-tier post measured on b12973.
  The dialog (`planOf`) then puts each quant's weights on the card without
  table parts, with the projector, the context in the chosen cache
  (f16 2 bytes, q8_0 34/32, q4_0 18/32) and buffers of 1 GiB plus 1 KiB a
  token (compute, the runtime, the attention mask that grows with the
  context - a rule of thumb, not measured on the card), against the card
  less 0.5 GiB. A mixture of experts that does not fit keeps the first N
  layers' experts in RAM (N: what is missing over the experts' bytes a layer,
  rounded up; refused when they would leave the VM under 8 GB), the model
  then starting with `--n-cpu-moe N` (`server.cpu_moe`, editable in Server
  settings as Experts in RAM; the owner's own `--n-cpu-moe`/`--cpu-moe`
  wins). llama.cpp's own `--fit` cannot do this here: it gives up when tensor
  overrides are set, and the table's `-ot` is one. The dialog starts at 128K
  when a quant fits on the card with it (Q8_0, else Q4_K_M, else the
  largest), else 32K as before. Not built: the expert cache in VRAM
  (`--moe-cache-mib`, `--moe-cache-cpu-share`, which the post and unsloth
  measured as faster than a plain split) - Extra flags can carry it for now.

**Aliases.** Ollama-style names (`qwen3.8:27b`, `qwen3.8:latest`, …) and a
configurable fallback map onto catalog ids, so an app with an old model name
in its settings still gets an answer.

---

**The files themselves** (0.133.1). Every file of the catalog is pinned in
`app/catalog/pins.json`: the commit of its repository, its size and its
SHA-256, as Hugging Face gave them on 2027-01-01 (`tools/pin_models.py` asks
for new ones; a test fails for a file without). The Hub and the installer
download that commit and compare the SHA-256 before the file gets its name, so
a model is the one the Hub was made with, whatever its repository holds today.
Files already on the disk are left alone. A model somebody added, or a
workflow's file, comes in its newest version and is compared with the SHA-256
Hugging Face or Civitai names for it. Which version a broken-off download
belongs to is kept beside it (`<file>.part.json`), and the rest is fetched from
the same commit.

The pins do not move by themselves. `tools/pin_models.py --check` says what has
changed since, and `--move <model>` takes the newest - after trying it on the
card.

## 5. Public API (for FamilyLog, Coagent and anything else)

All of it goes through the queue.

| Format | Endpoints |
|---|---|
| Ollama | `GET /api/tags`, `POST /api/show`, `POST /api/chat`, `POST /api/generate`, `POST /api/embed`, `POST /api/embeddings`, `GET /api/ps`, `GET /api/version` |
| OpenAI | `GET /v1/models`, `POST /v1/chat/completions`, `POST /v1/embeddings`, `POST /v1/images/generations`, `POST /v1/images/edits` |
| Anthropic | `POST /v1/messages` (streaming, tools, images, thinking), `POST /v1/messages/count_tokens` |

**Authentication.** Every app gets a key (`slqhub_…`), created in
Settings → Apps and keys with a name, a priority and an optional IP restriction.
It is accepted three ways:

- `Authorization: Bearer slqhub_…`, which the OpenAI SDKs send.
- `x-api-key: slqhub_…`, which the Anthropic SDKs send.
- A key in the path: `http://hub:11434/k/slqhub_…/api/chat`. Ollama clients
  send no auth header, so FamilyLog only needs its "Ollama address" changed to
  `http://<hub>:11434/k/<key>`, with no code change.

`/v1/models` items carry extra fields - `name`, `kind` (chat, embedding,
image), `vision`, `thinking`, `efforts` (the thinking levels the model's
template takes, as `reasoning_effort`; empty when it only thinks or not),
`default`, `loaded` - for the phone chat page (section 10); other clients
ignore them.

**LAN guard.** API routes answer only to clients in `HUB_LAN_CIDRS` (LAN,
WireGuard, VPN; set in `/srv/slq-hub/.env`). Behind Nginx Proxy Manager the
real client address comes from `X-Forwarded-For`, trusted only from the
proxy's IP, so the subdomain serves the UI but not the API. Two exceptions,
both only through the proxy (a direct peer outside the LAN, like the sandbox,
is always refused): a key set to **At home and away** (per key, for a
person's phone: the chat page then works at `https://hub.slq.dk/chat`), and
every key when Settings → Apps and keys allows that. A key's address list
still applies. The 403 names the address the Hub saw (`client_ip`,
`via_proxy`), which is how "it says I am not at home" gets diagnosed.

**CORS.** Coagent may be a static page calling from the browser. Allowed
origins are a list in Settings.

**A caller that hangs up** (0.132.1, `api/common.answered`). A streamed answer
stops when nobody reads it. A whole one is waited for by a handler that hears
nothing of the connection: the job kept its place, and up to
`queue.max_wait_s` later the card wrote an answer for nobody - twice, when the
app had asked again. Now the work runs beside a look at the connection, and is
cancelled when it closes: the place in the queue, or the request to the model
(llama-server stops when its client is gone) or to ComfyUI. All three formats,
pictures, and an app's question (`/hub/api/device/ask`, where two a person had
given up on kept her out). Stopped in the queue drawer, the caller gets a 503
that says so; before, its connection was cut.

**Any text** (0.132.1, `app/wire.py`). JSON can hold half a surrogate pair -
half an emoji in a tool call's arguments, a file's name that is not UTF-8 - and
UTF-8 cannot: one made the answer it was in fail. In a person's event stream
that meant her browser connected again and again. The app's JSON answers and its
streams write it as "?"; a file's name in a download's header goes as
`filename*=UTF-8''...`, since the plain form takes Latin-1 alone (an en dash or
a euro sign was a 500).

**Ollama specifics** that FamilyLog relies on:

- `images` (base64) on messages.
- `format` (`"json"` or a JSON schema), mapped to llama-server
  `response_format`.
- `think` true/false, mapped to `chat_template_kwargs.enable_thinking`.
- `options.num_ctx`, `temperature`, `top_p`, `top_k`, `seed`, `num_predict`
  and `stop`.
- `message.thinking` in the stream.
- `prompt_eval_count`, `eval_count` and the durations on the final line.
- `/api/show` returning `model_info["<arch>.context_length"]`.
- `keep_alive` is accepted and ignored, because the scheduler decides.
- `GET /` and `HEAD /` answer 200 "Ollama is running". Enchanted (iPhone)
  sends `HEAD /` before every message and refuses to send when it fails.

FamilyLog's own setting "free ComfyUI first" should be switched off:
the Hub does that.

---

## 6. The harness (the agent)

Every web chat turn is an agent task: one queue job holding a lease.

**Loop.** The loop runs like this:

1. Build the prompt.
2. Call the model (streamed).
3. Run the tool calls it makes, one after another (MCP tools ask first).
4. Append the results and repeat until the model answers without tools,
   or a step limit is reached.

**Not finished, and Continue** (0.22.0). A turn that reaches the step limit
(Settings → Assistant → "Most steps in one turn", 60 by default) ends with a
note in the answer, a `limit` step in the run (`{"type": "limit", "steps":
60, "depth": 0}`) and a `step_limit` event; one the user stops ends
`cancelled`. Either may have stopped in the middle of the work - chat 21's
card showed the game's file as if it were done, with the game freezing at
Start. The answer then says so: "Not finished: the turn stopped after 60
steps" (or "it was stopped before it was done"), in the files card above the
files ("files so far") or on its own when there are none, with **Continue**
under the last answer. The files stay listed: the Hub cannot tell a finished
file from a half-written one, and they are in the folder anyway. Continue
(`POST /hub/api/chats/{id}/continue`, 409 unless the last turn is one of
those) adds a user message with only `{"type": "continue", "reason":
"limit"|"stopped", "steps": n}` - shown as a "Continued" mark, not as the
user's words - and starts a turn; the model reads it as "(SLQ Hub: the user
pressed Continue. Your last turn ended at the step limit (60 steps …) before
the work was done. Go on from where you stopped: check the state of what you
were making before you change it, and do not start over.)". A person's chat
does the same on the device (the block passes the device turn's check with
only its reason and a sane number). A turn stopped before it wrote anything
has no answer to mark; the user's own message can be edited and sent again.

**Loop guard.** Small models can get stuck repeating a step (chat 7: Ornith
1.5 9B fetched the same two pages 52 times). Tools that only look things up
are marked `read_only` (web_search, web_fetch, read_file, list_files,
search_files, view_image, image_ocr, skill, library_search, mcp_tools). MCP
tools are not, even those whose server says they only look (0.36.0): a build after the
user changed a file on their PC, or a live value read again, can give another
result with nothing changed in the chat. Each turn keeps an epoch that every
other tool call advances. A read-only call repeated with
the same arguments in the same epoch is refused with a result that says so; a
failed one may be retried once. After three refusals, or the same step (text
and calls) three times with the same results, the next request goes without
tools and with a note to answer from what it has; any tool calls in that
answer are dropped. The results count since 0.66.0: chat 251 ran its script,
fixed the error and ran it again - the same `bash` call with a new error each
time - and was stopped as if it repeated itself. A step counts again only when
what came back is the same as the last time (a hash of each result, without
the seconds a command took). The
event `loop` and a `loop` step record it, and the answer carries a `notice`
block (shown in the chat, never sent to a model). When someone can take
over (below), the turn is handed over instead of forced to answer; a
hand-over resets the guard.

**The same after a change** (0.105.0, `Engine._same_again`). Chat 335's
gemma 4 31B moved a hole round a mesh for 28 steps: every check a new call
(the views had a new file name each time), every result a little different,
none of it progress - and twice a check came back exactly as before the edit
made between. A look (`bash`, `view_image`, `read_file`) whose result -
without the seconds a command took, without the paths in its own call (the
picture's new name), with its images' hashes - is exactly what an earlier look
gave back, with a `write_file` or `edit_file` that worked made in between, gets
a note at the end of its result: "this is exactly what <the earlier call> gave
back before your last change - the change made no difference to it. Find out
why before you change more"; the second time also "tell the user what you found
and ask"; the third time the turn is stuck (hand-over, below, or an answer). The
same look with no edit between is only a look again: nothing said. A `notice`
says so in the chat ("It was told a check gave back the same ..."), a
`same_again` event and step record it.

**References whole** (0.105.0). `hub3d format` grew to 13.8k characters, and
a tool's output is shortened to Settings' 12,000 (`tool_output_chars`) by
keeping its head and tail: chat 335's model never saw its middle (flat things,
things that stand, the first example). The references the system prompt sends
the model to before it works - `hub3d format` and `hub3d recipe`, as the whole
command (`shell.REFERENCE`) - come through whole up to 24,000 characters
(`ToolResult.whole`, also past `_store_long`).

**Cut-off calls** (0.16.2). An answer that ends at the end of the context, or
at the limit for one answer (finish `length`), may stop inside a tool call.
Chat 21: the model put a whole game into one `write_file` with 48,596 of
65,536 tokens already in use, and after 16,940 tokens the context was full,
31 KB into the file's content. Such a call does not run. Its result says it
was cut off and where - the context's end with the tokens on each side, or the
limit for one answer - and to write a long file in parts (`write_file`, then
`write_file` with `append: true`, as the system prompt says too). A cut-off
`write_file` whose path is whole and whose cut is in its content keeps what it
had: the content so far is written (appended, if the call said so), and the
result shows its last 300 characters for the model to continue from, with
`append`. Arguments that are not valid JSON - cut off or not - never go back to
the model server as they are: llama-server parses every earlier call to
render the chat template, and refused the whole next request (a 500), so the
turn failed and every later message in that chat would have too. The history
carries them as they were when they parse, repaired when the tolerant parser
can, else `{"_not_valid_json": "<their first 300 characters>..."}` - within a
turn and from a stored chat alike. The stored blocks keep what the model sent,
for the UI and the export.

**Another call's start leaked into an argument** (0.79.1, chat 292: Laura's
task "Søndag morgen sengefoto" handed in nothing, twice in a row). Gemma 4
writes a call as `<|tool_call>call:name{key:<|"|>text<|"|>,...}<tool_call|>`.
Gemma 4 31B closed a `save_as` string with a backtick instead of `<|"|>`, so
llama-server read on into the next call, and the picture was saved as
``sunday_morning_news_vibe.jpg`}<tool_call|><|tool_call>call:post_draft{media:[``.
post_draft asked for sunday_morning_news_vibe.jpg three times and the loop
guard ended the turn. The next run, with that call in the chat's history,
made the same slip with the same text. Now `stream.Accumulator.result`
cuts every string argument at Gemma 4's `<|tool_call>` or `<tool_call|>`,
with the backtick, quote or brace the slip left before it (`cut_leak`; the
model server's log says so), so the call runs with the name meant; the
second call is lost, and the model makes it at its next step, as it did.
The history a model is sent leaves the leak out of calls stored before
(`valid_arguments`) and out of their results (`clean_result_text`), so a
chat that has one stops teaching it. Qwen's markers are not touched: not
seen.

**A part that would replace the file** (0.21.0). Chat 21's next turn wrote the
game in parts, and twice sent the next part without `append: true`: the part
replaced the 18 KB written so far, and the model spent 12 of its 60 steps
building the file again (the turn then ended at the step limit with the game
unfinished). A file the turn has added to with `append` is no longer replaced
by a `write_file` without it: the call is refused, its result giving the
sizes and the two ways on - `append: true` for the next part, `replace: true`
to start over. A file written whole may still be written whole again (the
turn's own record, `ToolContext.state["written_in_parts"]`).

The UI receives every event as it happens over SSE
(`GET /hub/api/runs/{id}/events`): `queued` (with the position), `started`,
`step`, `thinking`, `text`, `tool_start`, `tool_args`, `tool_call`,
`approval_needed`, `tool_result`, `artifact`, `todo`, `subagent`, `usage`,
`compacted`, `escalated`, `title`, `message_saved`, and finally `done`,
`error` or `cancelled`. A reload replays the run's events (kept for an hour
after it ends), and the stored messages are written step by step, so a
stopped or crashed turn keeps what it did.

**Prompt assembly** (`backend/app/agent/prompt.py`), in this order:

1. Base instructions with the date, the working folder and its sandbox path,
   images and artifacts guidance.
2. The memory index (file names and first lines).
3. The skills chosen for the chat and its project (0.23.0): their SKILL.md
   text, up to 40,000 characters together; longer ones are named with their
   description and loaded with `skill` (§6 "Skills").
4. Who takes over when the model is stuck (a stronger local model, or the
   cloud where escalation is on) - or, after a hand-over, that the turn came
   from a smaller model whose steps should be checked rather than trusted.
5. The project's instructions.
6. The summary of the condensed part of the chat, if any.
7. Then the history; tool schemas go in the request's `tools`.

**What a turn leaves behind.** The working folder is listed before and
after each turn (`projects.snapshot`: size and modification time of every
file the sync rules do not ignore; folders over 20,000 files are skipped).
The new and changed files become a `files` step of the run (at most 50), the
card under the answer; a person's turn records the files it sends to the
device. The system prompt tells the model about the card, so it names the
file instead of pasting it and deletes scratch files.

The system prompt holds no clock beyond the date, so llama-server reuses its
cached prefix from step to step. The time of day goes with each user message
instead: the history gives every user message the local time it was sent
(`[Fri 23 Oct 2026 06:57]`, from its `created_at`, in `TZ` or Copenhagen
time), and an earlier message reads the same in every later turn, so the
cache stays valid from turn to turn too. People's devices send each
message's time with the conversation.

**Tools**

| Tool | What it does |
|---|---|
| `web_search`, `web_fetch` | SearXNG; fetch with an SSRF guard (no private addresses, the connection made to the checked address, every redirect checked), readable text extraction, truncation; a page's pictures named after its text (0.130.4: `page_pictures` - og:image first, then its `<img>`s, at most 8, no SVG, logos, icons or badges; 0.130.5: no header banners or trust marks, no thumbnails by their address - /80/80/, _150x150 - and one photo once, its .png over its .webp), and a picture fetched is shown to the model. |
| `list_files`, `read_file`, `write_file`, `edit_file`, `search_files`, `move_file`, `delete_file` | The project's folder (or the chat's scratch folder). Every write is checked in as a sync revision, so everything can be restored. `read_file` on an image puts the image in front of the model. `write_file` with `append: true` adds to a file's end (0.16.2): a long file goes in parts. `edit_file` takes read_file's line numbers out of a copy and, in one place only, finds it with whitespace ignored, giving the new text the file's indentation; it keeps a file's CRLF line ends (0.46.0). |
| `bash` | Runs in the sandbox in the project folder, with a timeout and output limits. Long output goes to a file, and the model gets the head, the tail and the path. C# with the .NET 10 SDK (0.15.1, below). |
| `windows_app` | A Windows desktop program (Windows Forms or WPF on .NET 10) run under Wine on a virtual screen in the sandbox, built first if it is a project: screenshots when its first window is up, at each `shot` step and at the end; steps click (by position or by the text on the screen), type, press keys, drag, scroll and wait (0.16.0, "Windows programs on a virtual screen" below). The owner's chats, where the sandbox has Wine. |
| `web_app` | A web page, browser app or game from the working folder - or an HTML, React, SVG or Mermaid artifact, as the side panel runs it - opened in Chromium in the sandbox: screenshots, the console, uncaught errors with file and line, failed requests, alert texts; steps click (by position, CSS selector or text), type, press and hold keys, move, scroll, wait and evaluate JavaScript (0.29.0, "Web pages in a browser" below); the last screenshot compared with a picture of the original, whole or a part of it (0.35.0). The owner's chats, where the sandbox has the browser. |
| `view_image`, `image_transform`, `image_ocr` | Look at an image; crop, resize, rotate, convert and compress (Pillow); Tesseract OCR (dan+eng). |
| `image_generate`, `image_edit`, `image_remove_background` | ComfyUI through the queue (the lease switches residency). |
| `speech_generate`, `music_generate`, `sound_generate` | Audio files in the working folder (0.13.0, section 8): speech on the CPU (the speech service), music and sound effects in ComfyUI through the queue. Offered when a model for them is downloaded. |
| `model3d_generate` | A 3D model to print from one picture (0.67.0, §8 "3D models from a picture"): TRELLIS.2 in ComfyUI through the queue; an STL in millimetres, the GLB, and a picture of it from three sides. Offered when TRELLIS.2 is downloaded. Not in subagents. |
| `workflow_run` | One of the owner's ComfyUI workflows (0.67.0, §8 "Workflows") with the inputs the owner opened to it, through the queue; its pictures, video, sound and 3D files land in the working folder. Only in the owner's chats, when there is a workflow. Not in subagents. |
| `skill` | Reads one of the chosen skills: its SKILL.md, or one of its other files (`skill(name, file)`; PDF, Word, Excel and PowerPoint as text, pictures shown). Offered when the chat has skills. |
| `skill_propose` | The skill the assistant made in the working folder: checked against the format, kept as a draft and shown as a card with Add skill (0.23.0, §6 "Skills"). Not in subagents. |
| `memory` | One tool with commands: view, create, str_replace, insert, delete, rename. Global memory (`/memories`) plus per-project memory (`/memories/project`). |
| `git_clone`, `git_fetch`, `git_push` | A repository from the owner's git server - GitHub or Forgejo - in the working folder with the owner's token (0.81.0, 0.82.0, "Git: GitHub or Forgejo" below): clone it, fetch what is new, push a branch of its own and open a pull request. The Hub does the network work; the sandbox never sees the token. Push asks first, never to the default branch, never forced. Only in the owner's chats, with a server set up - not in a project linked to a repository (0.84.0: the Hub commits and pushes there itself, section 7). |
| `library_search` | Present when the chat or project has libraries: text and page-image search, with page images for the vision model. |
| `artifact` | Create or update an HTML, React, SVG, Mermaid, Markdown or code artifact, with versions. Shown in the side panel in a sandboxed iframe. React and Babel are served locally, so it works offline. |
| `todo_write` | A visible checklist for long tasks. It helps a 27B model keep track of them. |
| `task` | A subagent with a fresh context and the tools except artifact, todo_write, image and sound generation, task and escalate, inside the same lease. Its steps show nested under the call; only its report goes back. |
| `mcp_tools`, `mcp_call` | The tools of the configured MCP servers - streamable HTTP, or stdio servers that run inside the sandbox through a pipe in the sandbox daemon - on demand (0.85.0, "MCP tools on demand" below): `mcp_tools` lists them and describes one with its arguments, `mcp_call` calls one. A server's tools ask first, with "Always allow" per tool. Since 0.36.0 a server can ask for files from the working folder, and the review can use its tools that only look (below, "MCP tools and the working folder"). Since 0.86.0 Settings suggests servers and reads a server's configuration pasted from its page (below, "More servers"). |
| `ask_user` | (0.43.0) Questions with 2-6 options each, up to 4, shown as a card with buttons; the turn waits for the answer (30 minutes), and a message written meanwhile answers it. Only for real choices. Not in subagents or the review. |
| `escalate` | Present when someone can take over: the stronger local model (Settings → Assistant), or the cloud where escalation is on. Its description names who. |

**Approval.** Everything inside the sandbox runs without asking: files,
bash, image tools, web - unless the internet asks first (below). MCP tools
ask the first time. Every question offers Allow once, **Allow in this chat**
(0.16.0: the owner's chats), Always (the owner's) and Deny. "This chat" is
kept per chat (`chat_permissions`: the tool, or the `internet:` key the
question was about) and goes with the chat; its subagents share it; the
chat's ⋯ menu lists what was allowed there ("Allowed in this chat"), each
with Take back (`GET /hub/api/chats/{id}` → `allowed`, `DELETE
/hub/api/chats/{id}/allowed[?tool=]`). While a question waits, the turn's
lease is given up (section 3).

**MCP tools and the working folder** (0.36.0, `app/agent/mcp.py`; Søren, chat
139: TwinCAT code should be compiled for real, and TwinCAT runs on a Windows PC,
not in the sandbox). A tool argument whose JSON schema has `"format":
"slq-hub-file"` - a string, or the items of an array of strings - names files
in the chat's working folder. The model gives the paths; the Hub reads the
files and sends them with the call in `params._meta["slq-hub/files"]`: a list
of `{param, arg, path, name, size, data}` - `arg` the path as the model gave
it, `path` the file's path in the folder, the content in base64. `read_files`
resolves each path inside the folder (a link is followed only when it leads to
a file inside it, and `path` is then where that file is) and opens it with
`Workdir.open_inside`, which follows no link on the way. A file named twice for
one argument goes once; at most 1,000 files, 20 MB a file and 50 MB a call; the
request is encoded off the event loop. The tool's description (in `mcp_tools`
since 0.85.0) gets a line saying so, a missing file or one outside the folder is
the model's error before
anything reaches the server, and a server that asks first lists the files on
its approval card - their content leaves the Hub with the call. A server on
another machine - the TwinCAT build server on Søren's 4026 PC - gets the code
without the model copying a 30 KB XML file into its arguments (minutes of
output for a local model), and a server that does not know the convention just
sees the paths. `_meta` is the protocol's own place for such data on a request.

A tool whose annotations say `readOnlyHint: true` only looks
(`Tool.only_looks`). The independent review gets those tools of a server that
is trusted and that the owner lets the review use - the server's switch "The
independent review may use it" (`review` in its settings, off by default). The
review should not wait for the user to answer an approval, and the owner
decides which servers belong to checking work: a build server, not a memory
server. These tools are not `read_only` in the loop guard's sense (below):
their result can change with nothing changed in the chat. Settings → MCP marks
them "only looks", and the ones that take files "gets files".

**MCP tools on demand** (0.85.0, `McpManager.meta_tools`, `Engine._unwrap_mcp`).
Until 0.84.0 every tool of every ready server went into every request with its
description and JSON schema. Søren's turn of 2026-11-25 in the SLQ-Game-Lobby
project was 48,158 tokens before it had begun, for Gemma 4 31B with 32,768 a
request - the Hub's own part was about 7,000 (system 7,425 characters, its 22
tools 14,614); turning the MCP servers off made it fit. Now a request has two
fixed tools in their place, whatever the servers have:

- `mcp_tools` (read-only): with no arguments every server's tools by name;
  with `server` its tools a line each (the description's first sentence, and
  "each call asks the user first" for a server that is not trusted); with
  `server` and `tool` that tool's description, the files line above and its
  arguments as the cleaned JSON schema. Its own description names the servers
  and how many tools each has, so it changes only when the servers do and the
  model server's prompt cache holds from turn to turn.
- `mcp_call` (`server`, `tool`, `arguments`): the loop unwraps it into the call
  of the tool it names before anything else happens, so the approval card, the
  "Always" and "Allow in this chat" keys (`mcp__<server>__<tool>`), the repeat
  guard, the files it sends and the card in the chat are that tool's, as
  before. The stored assistant message keeps the call as the model made it (the
  model's history must stay its own); the chat shows it as the tool (`tool_call`
  event live, `unwrapMcp` in `lib/turns.ts` for stored turns). `arguments` may
  also come as JSON text or beside `server` and `tool`; without `server` a tool
  name only one server has is found. A server or tool that is not there gets an
  error with the names that are. A tool's first failed call in a turn brings
  its schema, unless `mcp_tools` gave it already that turn.

A call by a tool's own name (`mcp__calc__add`, as a model that saw it in an
older turn might make) still runs. The review gets the two tools only when it
may use a server's tools that only look, and `mcp_call` reaches only those.

**More servers: suggested, and pasted from a server's page** (0.86.0,
`app/agent/mcp_import.py`). Søren: "Jeg kunne godt tænke mig at have nogle flere
mcp servere til brug i chatten.. Jeg har kigget på mcpservers.org men jeg ved
ikke rigtigt hvad jeg skal gøre". Settings → MCP servers has two new ways in:

- **Suggested servers** (`CATALOG`, `GET /hub/api/mcp/catalog`): hosted servers
  that need no account and answered the Hub's own client - `initialize`,
  `tools/list` and a call through `McpManager` - when last checked
  (`CHECKED`, 2026-11-25): MDN (`https://mcp.mdn.mozilla.net/`), Context7
  (`https://mcp.context7.com/mcp`, an optional free key in the
  `CONTEXT7_API_KEY` header - without one its monthly quota can run out, as it
  had for the check's address), Microsoft Learn
  (`https://learn.microsoft.com/api/mcp`), DeepWiki
  (`https://mcp.deepwiki.com/mcp`) and Hugging Face (`https://huggingface.co/mcp`,
  an optional token). Together 15 tools whose schemas were about 35,000
  characters - in every request before 0.85.0, now two small tools. Each entry
  says whether it is set up already (matched by URL). Docs servers for the
  owner's work: web and three.js (the game), C# and Windows Forms (his tools),
  models.
- **Paste a configuration** (`read_config`, `POST /hub/api/mcp/read-config`):
  what a server's page gives for another client - JSON for Claude Desktop,
  Cursor, VS Code (with its `inputs`), Windsurf (`serverUrl`), Gemini CLI
  (`httpUrl`), Zed (`context_servers`), Opencode (`command` as a list), Xcode
  (`requestInit.headers`), TOML for Codex (`[mcp_servers.<name>]`), `claude
  mcp add` (and `add-json`, amp's, gemini's), a URL, or an npx/uvx command;
  pages print JSON with comments, trailing commas and without the outer
  braces, and a pasted README is read block by block (an `npm install` line
  is not a server). It only reads the text - nothing is fetched or run - and
  returns the Hub's server settings with: the values the page leaves open
  (`${input:…}`, `${VAR}`, `<…>`, `YOUR_…`, `your-…` - a placeholder in the
  host takes the whole host), to fill in; what cannot run here (Docker, Go,
  Bun or Deno in the sandbox); notes (`/sse`, the old transport, is changed
  to `/mcp`, which most such servers also have; `localhost` is the Hub's own
  container; a path on another computer); and a server set up already
  (`same_as`, by URL or command). A key in a command line goes into the
  server's environment, which Settings masks, and the line names it
  (`--api-key "${API_KEY}"`, everything else in the line quoted as text:
  `bash -c` in the sandbox expands only those). `mcp-remote` - a bridge for
  clients that cannot reach a URL - is replaced by the URL itself.

Servers added either way ask before their tools run, like any other; Edit
trusts one. Not handled: the old SSE transport itself, and OAuth sign-in
(servers that offer only that - GitHub's offers a token too).

**Internet for the assistant** (0.15.0, `app/agent/internet.py`). Settings →
Assistant → Web → "Internet for the assistant": **Allowed** (the default, as
before) or **Ask first** (`web.access = "ask"`). Asking first, a call that
would go online stops the turn and asks in the chat, at the call, like an MCP
tool: Allow once, Allow in this chat, Always, or Deny.

| Call | Asks | "Always" remembers |
|---|---|---|
| `web_search` | every search, showing the query | "Always allow web search" (`internet:search`) |
| `web_fetch` | per site, showing the URL | "Always allow www.dr.dk" (`internet:site:www.dr.dk`; the exact host as the connection names it - IDNA, so a look-alike name shows as `xn--...` - and `dr.dk` is another) |
| `bash` | only with `internet: true`; otherwise the command runs offline | "Always allow internet for code" (`internet:code`) |
| `windows_app` | never where code can be kept offline: the program and its build run offline (online where internet for code is always or in this chat allowed); where it cannot, every run asks | as `bash` (`internet:code`) |
| `web_app` | as `windows_app`: offline the page gets only its own files (anything from the web is listed as blocked); where code cannot be kept offline every run asks, showing the JavaScript its steps run | "Always allow internet for code" (`internet:code`) |

- **Offline code.** The sandbox daemon runs the command under `confine.py
  --offline`: Landlock (ABI 4+) refuses every TCP connection, and a seccomp
  filter the ways around Landlock's rule, which sees only `connect()` on a
  plain TCP socket - MPTCP sockets (which reach any TCP server), TCP Fast
  Open (`sendto`/`sendmsg` with `MSG_FASTOPEN` opens a connection without
  `connect()`), every other socket family and protocol, io_uring, and the
  32-bit and x32 system call tables. Offline, UDP sockets go too, so no DNS
  lookup or QUIC; Unix sockets and netlink stay, and a local server can still
  listen (nothing can connect to it over TCP). In its Landlock domain the
  command cannot ptrace or read the memory of a process outside it either
  (tried: a uid-1000 process unconfined can attach to another, offline it
  gets "Operation not permitted"), so it cannot drive an online process that
  way. A person's online command keeps UDP (DNS needs it; the firewall still
  keeps the sandbox off the LAN) and its ports 53, 80 and 443. Files as usual: the owner's
  commands keep their access, a person's confined command its usual limits.
  All of it was tried for real (kernel 6.18, ABI 7), also inside a Docker
  29.9.1 container with the default seccomp profile, as the sandbox runs: each
  way out open without the filter, refused with it. The daemon tries an
  offline command when it starts and says on `/health` whether it works
  (`offline`); where it does not (no Landlock ABI 4, or the filter cannot be
  installed), code cannot be kept offline, so every command asks, and the
  question says why. The self-test's "offline code" line probes it on the VM.
  A failed offline command's result tells the model to run it again with
  `internet: true`, which asks.
- **Once is once.** A command allowed online with "Allow once" has what it
  leaves running ended with it (the daemon's run mark, as for people's
  commands), so no background process keeps the internet for later offline
  commands. A process that clears its environment and leaves its session can
  outlive it - the mark's limit.
- **Redirects.** Asking first, `web_fetch` follows a redirect only within the
  site the user said yes to (with or without `www.`) or to a site the owner
  always allows; to another it stops, and the result gives the model the new
  address to fetch - which asks.
- **What the model knows.** The system prompt and the tool descriptions say
  that the user has it ask first (and no longer that the sandbox has internet
  access), and `bash` gets its `internet` parameter only then. A denied call
  returns "The user declined this tool call"; no answer in ten minutes is a
  deny. A declined call does not count as a failed one, so three of them do
  not hand the turn over to a stronger model or the cloud.
- **Where it asks.** `approval_needed` carries `ask` (what, the detail - whole,
  or cut with a note saying so - the "always" text, `can_always`); a
  subagent's question carries `depth` and `parent`, so it shows inside its row,
  and the turn says "Waiting for your answer" then too. The answer goes to
  `POST /hub/api/runs/{id}/approve` (`allow`, `chat`, `always`, `deny`), and
  `approval_answered` takes the buttons away at once (a reload replays it) -
  before the turn queues for the card again. While the turn waits, the card
  is free for other work (section 3).
- **Always.** The owner's answers are kept with the tools they always allow
  (`tool_permissions`, `internet:` keys) and listed under "Always allowed
  online" in the Web section, each with "Ask again"; the MCP tab leaves them
  out.
- **People.** A person is asked in their own chat, once each time (Allow
  once, Deny; `POST /hub/api/device/turns/{id}/approve` refuses "always"):
  their chats leave nothing on the Hub, and the owner's answers are the
  owner's.
- **What the browser loads.** Asking first, a picture from the web in an
  answer or a Markdown artifact shows as a link ("Picture from example.com -
  not loaded"), and other things that load by themselves (video, audio, SVG
  images, backgrounds in styles) lose their web address, so what the model
  writes cannot make the browser fetch from the web - a picture's address can
  carry data out. `/hub/api/auth/status` says `internetAsks`. HTML, React, SVG
  and Mermaid artifacts (0.16.0) get a Content-Security-Policy as the first
  thing in their page: inline code, `data:` and `blob:`, and the Hub's own
  artifact runtime (React, Babel, Tailwind, Mermaid) - no scripts, styles,
  fonts, pictures, connections, frames or form posts from anywhere else; their
  frame loses `allow-popups`. Two things the policy alone does not close, a
  small guard script at the top of the page does: Chromium does not gate WebRTC
  by `connect-src`, so the guard removes `RTCPeerConnection` and its kin (a data
  channel could otherwise carry data out past the policy); and `frame-src 'none'`
  blocks a frame's content but a frame of its own would get fresh WebRTC, so the
  guard strips any frame a script adds (frames are blocked here anyway). A frame
  navigating itself away (a link, `location`, a `meta` refresh) is not something
  its own policy can stop, so the UI's page carries `frame-src 'self'` while
  asking (sent with the page, which is never cached: after switching to "Ask
  first", a page loaded before keeps the old rule until it is reloaded). Tried
  in Chromium: nothing reached the web, the fetch rejected, a link left the frame
  on Chrome's error page; with a separate harness, neither a direct
  `RTCPeerConnection` nor one in a nested `srcdoc` frame reached a STUN server.
  This is defence in depth - the per-call approval is the real gate.
- **Not covered.** Offline code can still talk, over a Unix socket or through
  files, to a process that is online already (one a command allowed "always"
  left running, say). SearXNG talks to the search engines
  (that is the search); image URLs that apps send to the model API are
  fetched as before (the app's request, not the assistant's choice - with the
  same guard, LAN ranges included); MCP servers ask by their own rule; the
  Hub's model downloads are not the assistant's.

**C# in the sandbox** (0.15.1). The sandbox has the .NET 10 SDK from Ubuntu's
archive (`dotnet-sdk-10.0`, about 600 MB without the AOT compiler it
recommends): console programs, libraries, ASP.NET and tests build and run
there.

- **Build output.** Each command gets `ArtifactsPath=<working folder>/.hub/dotnet`
  from the Hub, so .NET's artifacts layout puts `bin/` and `obj/` there - out
  of sync, the files card and the Files panel - instead of beside the
  project, where every build would be checked in and synced to the user's PC
  (Linux paths in `obj/` against Visual Studio's). A project that sets its own
  output keeps it (an environment property is the weakest kind).
- **No build servers.** `MSBUILDDISABLENODEREUSE`, `DOTNET_CLI_USE_MSBUILD_SERVER=0`
  and `UseSharedCompilation=false`: nothing of a build keeps running and
  holding memory after the command. No telemetry, banner, developer
  certificate or workload update checks.
- **Windows programs** (0.16.0). The Windows Forms/WPF reference pack and
  the win-x64 app host are in the image, beside the SDK's own packs
  (`services/sandbox/dotnet_windows.py` at the image build: Microsoft's files
  as conda-forge repackages them for win-64, pinned by SHA-256, put under the
  version the SDK's `BundledVersions.props` asks for - a 10.0.12 pack serves
  an SDK that asks for 10.0.13; then a Windows Forms project is built with no
  package source at all, or the build fails). So `EnableWindowsTargeting=true`
  is set for every project (in 0.15.1 it made every restore fetch the pack)
  and Windows projects build offline. The system prompt says to target
  `net10.0`/`net10.0-windows` (other versions need packages) and to hand over
  the program with `dotnet publish -c Release
  -p:DefaultAppHostRuntimeIdentifier=win-x64 -o publish`: the .dll with a
  Windows .exe beside it, which runs on the user's PC with the .NET 10 Desktop
  Runtime. A RID-specific publish (`-r win-x64`) wants the Windows runtime
  packs from NuGet even framework-dependent - only for `--self-contained`
  (no runtime needed, about 150 MB). Where the sandbox has Wine, the model
  sees the program with `windows_app` (below); elsewhere (a person's chat)
  the prompt says Windows programs build but cannot run here.
- **Offline and people.** Builds work offline once their NuGet packages are
  in the cache (`~/.nuget/packages` in the sandbox's home); a restore that
  needs the internet asks while it asks first. A person's build goes to
  `.hub/dotnet` in her turn's folder, with her packages in her turn's home -
  fetched again for each answer, never sent to her device.

**Windows programs on a virtual screen** (0.16.0, `windows_app` in
`app/agent/tools/windows.py`, `services/sandbox/winshot.py`). The sandbox
image has 64-bit Wine 9 from Ubuntu's archive (no i386 packages, so no 32-bit
programs), Xvfb, xdotool, the X tools and the Windows build of the .NET 10
runtime with Windows Desktop in `/opt/dotnet-win` (about 1 GB more image).
The Hub runs `winshot --json {...}` in the sandbox like a bash command - so as
the owner, offline while the internet asks first - and reads the screenshots
from `.hub/windows/<call>/` in the working folder (only those paths, checked
as pictures, then deleted), and shows them to the model with the steps' and
windows' description; for a model without vision it adds the text Tesseract
reads in each window.

- **One run.** The target is a project (`.csproj`, or the folder with one:
  `dotnet build` first, its errors are the result), a .NET `.dll` (run by
  the Windows `dotnet.exe`) or a 64-bit `.exe` (the app host .NET builds finds
  the runtime through `DOTNET_ROOT`; a .NET Framework or 32-bit program is
  refused with the reason). Xvfb on a free display (no TCP), the program
  started, the first window awaited (a program that ends first, its exit code
  and console output, an unhandled .NET exception included), the steps, then
  everything Wine started ended (`wineserver -k`) and the screen stopped. One
  program at a time (a lock in the prefix; Wine's server is shared). Each
  call starts the program afresh. Default screen 1024x768, timeout 60 s (300
  at most) after the build.
- **Coordinates.** Every screenshot starts at the top-left corner of the
  program's first window and reaches to the right and bottom edges of all its
  windows (dialogs, menus, drop-down lists), so a click at (x, y) is that
  pixel of a screenshot. A click may name a text instead: OCR (Tesseract,
  `eng+dan`) on the screenshot made three times larger, then each window alone
  (a drop-down list's highlighted row otherwise hides the rows under it), then
  inverted - the first place the words are read, as a whole word sequence,
  else as the start of words.
- **Typing** (0.16.1) goes through HubKeys, a small Windows program
  (`HUBKEYS_PROGRAM` in winshot.py) built into the prefix with it -
  `winshot --setup` builds it with no package source and starts it once under
  Wine to see it answer. At a run's first type step it starts beside the
  program (0.1-0.2 s) and sends each text with `SendInput`, as Windows'
  on-screen keyboard does: a character on the keyboard as its key, with Shift
  when it needs one, anything else as a Unicode packet (`KEYEVENTF_UNICODE`),
  which arrives as exactly that character - Æ Ø Å, other scripts and emoji
  included. Wine's `VkKeyScanW` answers a character that is not on the
  keyboard with the key of a look-alike (č: c, Ж: ?), so each key is checked
  with `ToUnicode` first. `\n` is Return, `\t` Tab.
  - **The barrier.** The text goes straight into Wine's input queue, but
    clicks and keys go through the X server, which Wine reads only when the
    program takes its next input: a busy program got a text before the click
    sent ahead of it (measured: the second box's text landed in the first).
    So before each text winshot holds Shift down through X and HubKeys waits
    until Wine reports it down (`GetAsyncKeyState`, 5 s at most), then the
    same for up - every click and key before it is in the queue ahead of the
    text. If the program does not get there in 5 s, it types anyway and the
    step says the text may have gone ahead.
  - **Why not through X** (0.16.0 did; measured under Wine 9.0 with the
    image's packages, uid 1000, `C.UTF-8`). 0.16.0 remapped a spare key code
    to each character's Unicode keysym and pressed it with XTEST. Wine lost
    the first key (its `+key` trace: the key map change reached it only after
    that key, so the key had no virtual key, `VK_NONAME`; after any real key
    the change came in time), turned every Latin-1 letter into U+FFFD (such a keysym
    comes back from Xlib as one Latin-1 byte, which Wine decodes as UTF-8;
    the legacy keysym passed, and Unicode keysyms beyond Latin-1 did too),
    put U+FFFD for every letter into WPF, and gave a busy program other
    letters (43 typed at 120 ms of work each came out as `br5.`): Wine looks
    up a key's character when the program translates it, from the key map as
    it is by then. Legacy keysyms fixed the letters only; 250 ms between keys
    did not bring the first one back. `xdotool type` remaps the same way, and
    pressed no Shift for capitals.
  - **What a program sees.** Typed characters arrive as `WM_CHAR`. A key on
    the keyboard also gives its `WM_KEYDOWN`/`WM_KEYUP`; a Unicode packet
    gives `VK_PACKET` there (`Keys.Packet` in a KeyDown handler), as on
    Windows. Keys (`key` steps), clicks and drags still go through X.
- **How Wine is set up** (once, in the image: `winshot --setup` as the
  sandbox user, the prefix `/opt/hub-wine`, fresh with every new container).
  Measured, each against the alternative: no virtual desktop (in Wine 9's, a
  window that moved itself, as WinForms' CenterScreen does, was drawn at twice
  its position and its menus opened at the real one); Wine draws Windows'
  frames itself (`Decorated=N`, there is no window manager) and manages its
  windows itself (`Managed=N`: as managed windows without a window manager,
  each dialog's appearing and closing waited two seconds for one, and keys
  pressed meanwhile were late); programs are told it is Windows 8.1 (as
  Windows 10, opening a WinForms menu ended the program: "Failed to get
  thread's DpiAwareness context"); no crash debugger (`winedbg` off: the .NET
  exception stays readable); no menu entries, Mono or Gecko. The copies of
  Wine's own DLLs that `wineboot` puts in the prefix are links to the
  originals: 19 MB instead of 688.
- **An init in the sandbox** (`init: true` in compose): Wine's server and
  services outlive each run's process and became zombies under the sandbox
  daemon, which does not reap them.
- **Who.** The owner's chats, where the sandbox's `/health` says `windows`
  (`winshot --check`: files only), asked every few minutes before a turn
  writes its prompt. Not in a person's chat: her code may write only her
  turn's folder.
- **Fidelity.** Wine is close to Windows, not the same: fonts (Wine's Tahoma,
  Liberation for Arial and friends) and some controls look a little
  different, and the OS version a program reads says 8.1. The prompt says so;
  the user tries the program on a real PC.

**Web pages in a browser** (0.29.0, `web_app` in `app/agent/tools/webapp.py`,
`services/sandbox/pageshot.py`). The assistant made web pages and games it
never saw: chat 79's Championship Manager page "tested" itself by starting
`python3 -m http.server &` in the sandbox and listing its files, and was handed
over with a data file that did not parse (an apostrophe in "Japhet N'Doram")
and so a team list and a player list that threw. The sandbox image has
Playwright (pinned, in its own Python, `/opt/pageshot`) and only Chromium's
headless shell with its libraries (`/opt/ms-playwright`); the Hub runs
`pageshot --json {...}` like a bash command - as the owner, offline while the
internet asks first - and reads the screenshots from `.hub/web/<call>/` (only
those paths, checked as pictures, then the folder removed; also when the turn
is stopped, and runs older than ten minutes are swept).

- **Served, not opened as a file.** pageshot answers every request to
  `http://page.local/` from the page's folder through Playwright's request
  routing - no server, no port, nothing that needs the network - so a page
  that `fetch()`es its own level data works as on a web server, which a
  `file://` page does not. The site's root is the page's folder (or `root`);
  nothing outside it is served, after a folder's `index.html` is added and
  every link followed. Names are escaped into the address ("spil #1.html").
  Other hosts load only online and are listed as blocked offline. The
  browser's own blocking does not cover everything (a WebRTC or prefetch
  connection) - offline, the whole run is under `confine.py --offline`.
- **One run.** The page loaded (and its network quiet for up to 3 s), a
  screenshot, the steps, a screenshot at the end (or at each `shot`). What
  comes back: each step's result (a click by CSS selector or by the words on
  the page, with where it landed; an `eval`'s value as JSON), the console
  with where each line came from, uncaught errors with their stack - a
  script that does not parse has none, so an error listener installed before
  the page's scripts gives its file, line and column (chat 79: "Unexpected
  identifier 'Doram' at data.js:78:33") - requests that failed (a missing
  file is a 404), `alert()` and `confirm()` texts (dismissed), and the page's
  text for a model without vision. A held key repeats as a keyboard does (a
  quarter second, then 30 a second), so a game that moves on keydown moves.
  Waits and holds are cut to the run's time (default 30 s, at most 120); a
  page that stops answering - a script that never ends, an eval that never
  settles - still gives what came before, printed when the time and a grace
  are up, with the step it hung at.
- **Artifacts as the panel runs them.** `artifact: "<id>"` writes the
  artifact's newest version into the run's folder as `ArtifactPanel.tsx`
  builds it (`artifact_doc` is a copy of `artifactDoc`; a test runs the
  TypeScript with node and compares) with the Hub's artifact runtime beside
  it, and runs it like the panel's frame: a Content-Security-Policy `sandbox`
  with the frame's flags (no storage, its own origin), and while the internet
  asks first the panel's offline policy and guard. 760x820 by default, the
  panel's size on a big screen. The first artifact opened this way showed
  that every React artifact failed in the panel: the bundled Babel 8 has
  removed preset-typescript's `isTSX`/`allExtensions`, which the panel
  passed; it now takes TSX from the `.tsx` file name.
- **Who.** The owner's chats, where the sandbox's `/health` says `browser`
  (`pageshot --check`: Chromium starts, tried when the daemon starts - not at
  the image build, so a browser that will not start cannot stop the image
  from building), asked every few minutes before a turn writes its prompt.
  The self-test opens a small page offline, types Danish letters into it and
  clicks its button by its text.
- **Compared with the original** (0.35.0, `compare` and `compare_area`,
  `app/agent/tools/compare.py`). Chat 135 was to make Søren's CM98 page look
  exactly like three screenshots of the game. It made a "reference" with
  image_generate, sampled one pixel per bash call, rewrote game.js twice and
  never set its page beside the screenshots. `compare: "<picture>"` opens the
  page at the picture's size (unless `screen` says otherwise) and compares the
  last screenshot with it. The page is scaled to the picture's size when they
  differ, and the report says so. The report gives:
  - the share of pixels within 24 per colour channel (screenshots are often
    JPEG), and the mean difference;
  - the six cells that match least, from a grid of about 48 cells as square as
    the area allows (8x6 for 640x480). Each cell gives its place in the
    picture's pixels and the colour most of it has on each side (each
    channel's median, so text over a face leaves the face);
  - a picture: original | page | the page in grey with red only where a pixel
    counts as different. A strip wider than twice its height is shown one
    above the other, and a small area larger, pixel for pixel, up to 4x.

  `compare_area: "x,y,width,height"` compares only that part, with places
  still in the picture's pixels. It is for one part to get right (a title
  bar), or for the parts a photo the page does not have leaves free: the
  original's photo otherwise fills the six cells. The picture and the area are
  checked before the browser runs. `compare_area` without `compare` is an
  error. Measured on CM98 rebuilt part for part from the screenshots (not in
  this repo): the whole screen matched 75% without the photo, the rows of
  buttons 89-94%, the title bar 82%. The rest was the font and JPEG smear
  along 1-pixel edges.

  Since 0.35.2 the comparison opens the result. Clearing keeps an older tool
  result's first 400 characters, and chat 138's figures, at the end, were
  gone by its summary ("I didn't get the final percentages into this
  thread").

**How it works** (0.29.0). Four rules in the base prompt bring it closer to
how Claude works: for a known file format, protocol, game or program, look
for its documentation and existing tools first (chats 74-79 spent hours on
Championship Manager's data files byte by byte; a community package with
them turned up late); in long work, keep what is found in a notes file in the working folder
as it goes, what was checked apart from what is only guessed (it outlasts the
chat); before calling a task done, check it the way the user will use it -
run it, open or play it (`web_app`, `windows_app` where there), compare with
a reference - and measure with code rather than reason at length; and end
with what was done, what was checked and what could not be checked.
Since 0.33.0 a fifth, from Søren's CM98 folder - fourteen files side by side,
a test script among them: keep the folder in order the way the user will look
for things (a program, site or game of several files in a folder of its own,
extracted or converted data in `data/`, the scripts that make it in
`scripts/`, documentation and write-ups in `docs/` (0.34.0, Søren: "what about
docs?"), the structure that is there already followed; a single file and
NOTES.md at the top), do not move the user's own files unless asked, and put
scratch and test files in `.hub/tmp/` - which Files, the card under the answer
and a project's repository leave out. An existing folder is tidied by asking for it.
Since 0.35.0 a sixth, from chat 135. To make something look like a picture the
user gave, that picture is the reference, never one made with image_generate.
Measure it with one script (its size, the colours and places of its parts, the
size of its text), build at its size, and compare until they match (`web_app`'s
`compare`). When the task is the look, change the look and leave how it works
alone: chat 135 rewrote game.js twice and ended up debugging the data. Since 0.35.1: a reference already in the folder (a stylesheet, a page that
already matches, a document of measurements) is used as it is - linked, its
classes, places and values copied - and the result is compared with the
reference's own and not left below it. Chat 136 had cm98.css and a matching
squad page, borrowed the class names, wrote its own style.css (Verdana, a
48-pixel title bar, buttons every 128 pixels) and stopped at 65% where the
given page reached 77%.

**Thinking.** The default is on for agent turns in projects and off for
quick chats. A toggle in the composer overrides it. Qwen3.8 tends to
overthink, so the default effort is `medium`.

**Effort: Quick, Think, Extra** (0.38.0, Søren: "it would be nice if it did
not always run an independent agent"). One choice replaces the thinking
toggle and `agent.review`: `quick` no thinking; `think` thinking at the level
chosen in the menu (a model's `thinking.efforts`; else its `default_effort`)
and half the thinking budget a step; `extra` thinking at the model's highest
level, the whole budget, and the independent review. `Agent.level_of`: the
message's options, the chat's settings (`level`), the project's, then
Settings → Assistant (`level_chats`, default quick; `level_projects`, default
extra). A `thinking` true/false stored before 0.38.0 reads as think/quick. A
model's own thinking mode (Settings → Models) decides whether a *default*
level thinks, not a level the user chose. `Engine.level` gates the review,
and (0.71.0) the check of the pictures and videos a turn makes (§8).
Chat 145 measured why: each of its two turns spent 12-14 minutes in the
review and 6 minutes in single steps that thought up to the 8,000-token
budget; Qwen3.8 ignores `reasoning_effort`, so "Think a little" changed
nothing for it - the budget is what shortens its thinking. A person's chat
has the same levels; Extra there has no review (people's turns have none).

**A thinking budget, and Stop thinking** (0.30.0). The effort is only a hint
to the chat template: chat 78's Qwen3.8 27B, at effort low, thought 12,808
and 13,354 tokens in single steps - about nine minutes each at 24 tokens a
second, most of that turn's time. llama-server b11783 can end a thinking from
outside: a request with `reasoning_control: true` and a
`reasoning_budget_message` arms its reasoning budget sampler
(`common/reasoning-budget.cpp`), and `POST /v1/chat/completions/control
{"id": <the completion's chatcmpl id>, "action": "reasoning_end"}` makes it
force the message and the end tag at once, after which the model goes on with
a tool call or its answer. The server could also count a budget itself
(`reasoning_budget_tokens`), but the Hub does not use that: once the thinking
has ended, the sampler starts counting again at every `<think>` in the
answer, and at the budget it forces its message and `</think>` into the
answer or a tool call's arguments - code that mentions the tag, say. So the
Hub counts: the thinking arrives about a token a piece, and at Settings →
Assistant's "Most thinking in one step" (`agent.thinking_budget`: 8,000 by
default, 0 no limit) it calls the control route once - only while that step
is still thinking (`run.thinking`, the step's server and completion id,
cleared when text or a tool call starts), so nothing can be forced into an
answer. Measured on b11783 (CPU, a tiny random model with Qwen3's special
tokens and the Qwen3.5 chat template, `Engine._model_step` itself with
tools): budgets of 40 and 200 ended the thinking there - the budget's
pieces, then the forced message (36 to 42 pieces in two runs) - a Stop at
about 30 pieces ended it there, a stop after the step says no completion is
running, and without a budget 150 tokens came as 146-150 pieces; with a `<think>`
pushed into the answer by a logit bias, the server's own budget forced its
message into the answer 4-6 times and the Hub's none. The message is the
model's own last thought: "(That is enough thinking for this step - I act on
what I have now: a tool call to check or measure what is still open, or my
answer.)". **Stop thinking** beside the live thinking (`POST
/hub/api/runs/{id}/stop-thinking`, `/hub/api/device/turns/{id}/stop-thinking`
in people's chats) uses the same route; the server answers yes to any running
completion with reasoning control, even when the stop came too late to
change anything, so the button can be pressed again after a few seconds. A
step whose thinking ended either way has `sent.thinking_ended` (`budget` or
`stopped`) and `sent.thinking_budget`, and the thinking's label says "then
stopped". The model API's callers get none of this.

**An independent review** (0.30.0, `app/agent/review.py`). What Claude does
with important work - have someone who did not make it check it - the Hub
does for each turn at the effort Extra (0.38.0; before it, `agent.review`,
on by default) that made or changed code, pages or documents: a turn that called a tool that makes or
changes work (`write_file`, `edit_file`, `move_file`, `bash`, `artifact` -
its subagents' calls count) and so left new or changed files other than
pictures, sound and video in the working folder, or saved an artifact. The
files are those its own file tools wrote - all changed files when it ran
code, which may have written anything - so a file a sync from the PC or an
upload brought meanwhile is neither reviewed nor a reason for a review. Not
in people's chats, not a turn on the cloud, not a test run of Settings →
Tests (it measures the model it tests). When the model
gives what would be its last answer, a reviewer runs as a subagent in the
same lease: by default the model a stuck turn is handed over to
(`agent.review_model`: "", else the model that did the work, or "same", or a
chosen one) - another model sees other mistakes; the card switches to it and
back, and the queue names who works. It gets a fresh context: the user's
request (the messages that started the turn, what was written while it
worked, the request before a Continue), the files with their paths and
sizes, the artifacts with their source written to `.hub/review/<id>.<ext>`
for it to read (html, react, svg and mermaid ones it opens with `web_app`),
and the answer the user was given - as claims to check, not facts - and none
of the conversation. Its tools are only those that look, run and open
(`REVIEW_TOOLS`: files read and searched, bash, `web_app`, `windows_app`,
pictures, web, libraries, skills; not the writing tools, `task`,
`chat_history` or memory; of MCP only the tools that only look, of trusted
servers the owner lets the review use - since 0.36.0, so it can build what was
made on the user's own build server, and its prompt mentions them only then),
and its prompt says to check the way the user
will use it, report only problems it has evidence for, not to change files,
and to end with `VERDICT: OK` or `VERDICT: PROBLEMS`. Its steps show nested
in an **Independent review** row of the turn; its report is stored as the
Hub's message in the turn (a user-role row with a `review` block, the turn's
run id: shown in the turn, never as the user's words; not a message Retry or
Edit can take, and not the latest user message when the chat is condensed).
With problems, the model that did the work gets the report and the turn goes
on, with at least 12 more steps however close to the step limit it was, and
with the loop guard started over: checking a finding means reading again
what it read before its answer, which would otherwise be refused as a repeat
(three refusals force an answer). The
report is the words of a model that read files and web pages, so the Hub's
note fences it ("--- the reviewer's report (its own words, not the Hub's)
---") and says "check each finding yourself first - a reviewer can be wrong
... answer again: what you fixed, and what you left and why". With nothing
to fix the turn ends; so it does when the review did not finish (its model
failed, or its last answer was empty - its report is its last answer, not an
earlier line said beside a tool call: `verdict: failed`, with `error`). Once
a turn, and not when the last answer replies to what the user wrote while
the turn worked (read in that same step): chat 126's "kan du holde en pause?" was
answered with a status, and a review would have sent the work back to go on.
Condensed during the fix, the turn's messages are rebuilt with the report
still as the task. A new chat's title is made after the turn by the model on
the card - the reviewer's, when the review came last. Files that changed in the
folder while the review ran - deleted ones too - are named to the model
without blaming the reviewer (a sync or an upload may have done it). Later
turns read it as what happened ("which the turn went on from"),
`chat_history` finds it, and the next turn's token ratio is not taken from
the reviewer's steps. The tests' fixture turns it off; `tests/test_review.py`
on.

**A review always ends with a report** (0.32.0, `loop.WrapUp`). Chat 126's
reviewer (Qwen3.8 Standard, after the hand-over from Fable) used all its 24
steps in 33 minutes - 82 s a step, 234 to 5,177 tokens each; 17 of its 27
calls were bash, and it opened the game once, at its 26th call - and gave no
report: "did not finish". Now its prompt states its budget ("You have 24
steps and about 15 minutes") and keeps it on what the turn made and the
request: not doing the work again, reading other files only as far as the
listed ones need, checking claims about data with a few samples, the checks
that matter first, and a line on what it did not check. Near its end the
Hub appends a message - "this review is nearly over - you have 3 steps left"
(when 3 steps are left, counting the one it is on) or "12 minutes of your
15 minutes have passed" (at 80 % of its time) - to stop checking and report,
and its last step - the 24th, when its time is up, or when it repeats itself
(the loop guard's forced answer is this message too, for the reviewer) - is
a request without tools, so it can only answer, and a cut-off answer there
is not continued. The time is `agent.review_minutes` (Settings → Assistant
→ "Time for the check", 15 by default; 5 to 30, or 0 for only the steps),
counted from the review's start - the reviewer's model switch included (8 to
11 s on VM 222) - and looked at between steps, so a step under way finishes:
with the 27B's long steps a review can run a few minutes over. Time spent
waiting for the user's answer to a question (`Engine.waited`, on the review's
clock) does not count. A report the Hub asked for is a finished report: its
VERDICT counts, without one it is "problems" (the work's model checks it),
empty it is `failed` ("it gave no report when the Hub asked for it"). The
review block keeps `wrapped` ("steps" or "time") and `limit` ("24 steps",
"15 minutes"); the review row shows "Asked to finish and report (3 of its 24
steps left)" and "Its last step, without tools" among its steps, and once
opened "It was asked to finish near its limit of 15 minutes, so it may not
have checked everything" - which the work's model is told too. NOTES.md at
the top of the folder is the work's notes, not its work: it is not among the
reviewed files (chat 126's was, 9 KB of claims about DB1), and a turn that
only wrote it is not reviewed. The reviewer's (and subagents') calls are not
stored as messages, so each tool step at depth 1 keeps its call (300
characters) and result (200, whitespace joined) with the parent's id: the
export's transcript lists the reviewer's steps under the review (in code
spans - a page's `<style>` read by the reviewer must not leak into the
Markdown), and the chat view gets the runs without them. A lone surrogate in
those (half an emoji in a call's arguments) is stored as "?"; the export's
ZIP and the event stream write one as "?" too instead of failing. Chat 128's
review, before this, took 11 steps and 8.4 minutes and gave its verdict -
within the new limits.

**Compaction.** At 75% of the model's context (Settings → Assistant) -
counting the tool definitions, which are not in the messages - old tool
outputs are shortened first; if that is not enough, everything before the
latest user message is condensed by the model into the chat's notes, which
go into the system prompt from then on. The UI shows a notice. Since 0.27.0
the notes are structured (Goal, Decisions and facts, Files, Done, Open
questions, Next) and each condensing replaces them - given the old notes, the
model carries over what still matters; appended, the summary grew with every
condensing until it left room for nothing else. The user reads and corrects
them in the chat's ⋯ menu (Notes; `PUT /hub/api/chats/{id}/notes`, refused
while the chat works, at most 20,000 characters). The summary
request itself must fit: old tool outputs are cut to their start, then long
answers, then the oldest messages are left out (with a note). Within one long
turn there is nothing before the user's message to fold, so the turn's own
older results, then older answers and tool-call arguments, are shortened -
in a small context down to only the newest result and answer whole.

**The real token count** (0.26.0). The sizes above are estimates from the
characters (3.2 a token), and some text costs far more tokens a character:
chat 74's hex dumps made its last request 62,286 tokens where the estimate
said 45,004, so it was never condensed, its answer was cut at the end of the
64K context and the next request was refused. Each local model step now
measures real tokens per estimated token (llama-server's `prompt_tokens`
over the estimate it sent, between 1 and 3) and every later size - fitting,
condensing, the room left for the answer, the summary request - is scaled by
it. A turn starts from its chat's last measured step (subagents from their
parent). When new text is denser still and llama-server refuses a request as
longer than its context ("request (N tokens) exceeds the available context
size (M tokens)"), N sets the ratio, M caps the turn's context (a server keeps
the size it was started with until it is loaded again, whatever Settings say
now), and the request is fitted again, once (a `refit` step; a forced answer
keeps its instruction). Refused again, the turn ends with what the request is
made of (0.85.0, `too_big_text`): the Hub's instructions, skills, the project's
instructions, memory (the system prompt's `# ` sections), the Hub's tools, MCP
tools and the conversation, each its share of the characters scaled to the
server's own count, the biggest first, and what to do about the big ones (turn
off MCP servers, fewer skills, Continue in a new chat, a model with more
context) - in place of llama-server's own words, which said nothing on what
took the room. A step's `sent` keeps `token_ratio` when it was above 1. A summary so long that the request to condense more could take in fewer
than 1,000 estimated tokens of old messages is not extended: folding would
move `summary_upto` past messages it never read, so the turn is shortened
instead.

**A lean context** (0.27.0). A model answers worse in a long context well
before it runs out, so the context is kept small all along, not only at 75%:

- Tool output from turns before the previous one keeps its first 400
  characters (when longer than 1,500), with how much is left out and where
  to get it (`.hub/outputs/…` when the result was stored there, else
  chat_history or calling the tool again). The previous turn keeps its
  output whole - a follow-up often asks about it. The same rows are
  shortened the same way every turn, so llama-server's prompt cache holds.
- Within a turn, once a request passes half the context, all tool results
  but the newest four are cleared to their start in one go - only when that
  frees at least 15% of the context, since every change to an older message
  makes llama-server read the request again from there. A shortened result
  shortened again stays exactly the same unless it is cut deeper, and keeps
  its count and pointer. The results of the last step stay whole in every
  stage (the model has not read them) except the very last resort. After a
  cut the loop guard's epoch moves on, so a cleared look-up may be repeated.
- The main agent's prompt says what a subagent is for: big or many files,
  long pages or logs, hex dumps go to `task` with a precise question, and
  only the answer comes back.
- **0.28.4 (chat 78, measured):** a model with linear-attention layers
  (Qwen3.5 and later, as Søren's Qwen3.8 27B) can resume llama-server's
  cache only from a checkpoint - in chat 78 from the end of the system
  prompt and tools, 12,432 tokens. A change to any older message therefore
  means reading almost the whole request again: four steps in a row trimmed
  a little each (the request hovered at the 75% budget) and read about
  36,000 tokens again each, about a minute a step. Three causes, three
  changes. Thinking: the 27B wrote 134,000 characters of it in 33 steps,
  more than all results and calls together, and the current turn's thinking
  goes back with every step; the clearing at half the context now also
  leaves out the thinking of all but the newest two steps
  (`trim_reasoning`), so it frees its 15% in one go. Headroom: over the
  budget, the lighter cuts (older thinking, results beyond the newest six to
  1,500 characters, beyond two to 400) go down to 60% of the context, so the
  next steps only add to the request. Stability: an older answer or call cut
  again changed its count ("shortened by 33 characters" became "32") - an
  older message changed at every step; `cut_text` now leaves a cut text as
  it is unless it cuts deeper (the count adds up), like `shorten_result`.
  Replayed on chat 78's steps 16-33 with the real token ratios (the replay
  matched the real request sizes within 3%): older messages changed at
  steps 17, 30, 31, 32 and 33, about 177,000 tokens read; with 0.28.4 at 17,
  20, 30 and 32, about 134,000 - and from step 30 on no longer at every
  step. Condensing waits until what it can fold is at least 10% of the
  context: the continued chat had condensed its only earlier messages (the
  notes, 1,200 tokens) into notes as long, and the changed system prompt
  made the server read 48,000 tokens again.

- **0.29.0 (chat 79):** a 9B model wrote "<p>Brow... [shortened by 24
  characters]" into its game's `index.html` - the Hub's own mark for text left
  out of what the model sees, copied into a file. `write_file`, `edit_file`
  and `artifact` now refuse text with one of the Hub's marks in it (`MARK` in
  `context.py`: `cut_text`'s, `shorten_result`'s with the reasons the code
  gives, and `clip`'s "... [N characters omitted] ...") unless the file has it
  already, and say what the mark is. Since 0.32.0 `bash` does not run a
  command with one in it either (chat 128: Fable copied a Python script from
  its own earlier call, which the Hub had shortened in the context, and it
  failed with a SyntaxError; two `write_file`s of the same copy were refused,
  and the three failures in a row handed the turn to Qwen3.8 Standard, which
  wrote the file in full at once). What code writes into a file is not
  checked.

**chat_history** (0.27.0, `app/agent/tools/history.py`). Search (BM25 over
each message's text, tool calls and results; Danish letters are word
letters; the whole query as a phrase counts extra) and read, over the whole
chat - the condensed part, older turns' full output, what was cleared in
this turn - and the chats it continues from (`settings.continued_from`, five
back). A person's turn searches the conversation her device sent, the
messages left out of the context included; nothing of it is stored. The
search leaves out its own calls and the message that started the turn, and
runs off the event loop. Offered only when there is more than the model sees:
condensed, continued, cleared in this turn, two earlier turns, or 20
messages; a person's turn when messages were left out or are shortened. A
cut or a condensing in the middle of a turn offers it from the next step.

**Continue in a new chat** (0.27.0). `POST /hub/api/chats/{id}/handover`
(the ⋯ menu, or the hint under the last answer of a chat that was condensed
or whose last request was 60% full - `context` in `GET /chats/{id}`, the
notes' own request not counted): a new chat in the same project with the
same settings, titled "… (2)", and `continued_from`. A plain chat's folder is
copied (not `.hub/skills`, `dotnet`, `tmp`, `home`; at most 2 GB) into a fresh
folder that is then renamed into place - never into whatever sits at the new
chat's path. Its first message is a `handover` block, and a run with
`handover_from` writes the notes from the old chat's notes and messages
(`HANDOVER_PROMPT`, the same headings, no thinking) as its first answer,
streamed like any answer. Since 0.28.4 the notes give files with their paths
(attachments are in `.hub/attachments/` - chat 78's first command looked for
them at the top of the folder) and say which findings were checked and which
are still guesses (chat 78's notes carried the old chat's guesses about the
record layout as facts). Since 0.30.2 the paths are relative to the working
folder and only files that exist: chat 126's notes gave chat 80's folder
(`/workspace/chats/80/...`) and two files that were in neither folder, and
its first steps looked for them there and then analysed again what the
folder's parsed JSON already held. The model later reads "(SLQ Hub: this chat
continues the chat "…"…your notes from it follow…)" - without "notes follow"
when writing them was stopped. Retry under the notes writes them again; a
message sent meanwhile is answered after them; options from the browser
cannot start a handover. The old chat stays as it was; the new one links
back to it and searches it with chat_history. Not in people's chats (their
chats live on their devices). Since 0.69.0 the old chat is archived when the
new one starts.

**Archived chats** (0.69.0, Søren: "i need an archive chat function... So it
remains somewhere hidden, and i can pull it up if i want.. so they dont
float around in the chats list"). The `archived` column of `chats` was in
the schema from the start and every list already left such chats out;
nothing set it. Now `PATCH /hub/api/chats/{id}` takes `archived`
(`store.set_archived`: `updated_at` untouched, so an unarchived chat is
back at its place by its last activity), `GET /chats?archived=true` lists
them and `with_archived=true` lists both - the sidebar's search, each row
with `archived`. A chat worked in again (a message, retry, Continue - the
routes' `_start`) is unarchived; Continue in a new chat archives the chat
it continues (`archived` in its answer, the toast's "Keep it in the list"
undoes it); `GET /chats/continued` and `POST /chats/continued/archive`
archive the chats a newer chat continues (`continued_from` of another chat
points at them) - not one that is working or moving. The UI: a box beside
each chat in the sidebar (on hover; always where nothing hovers) and
Archive/Unarchive in the chat's ⋯ menu, a toast with Undo (toasts take an
action since 0.69.0), an "Archived" tag in an archived chat's top bar, and
`/archived` (the sidebar's Archived): the list with Unarchive, a filter
above eight, and the offer to archive the continued chains. The owner's
chats only: a person's chats live on their device.

**NOTES.md** (0.31.0). 0.29.0 asked the model in its prompt to keep what it
finds in a notes file in long work; chat 126's model (the TURBO 735-882)
went 54 steps and 31 minutes on the CM98 game without one, and the Hub's own
notes lived only in the chat. Now the notes are a file the Hub looks after,
`NOTES.md` at the top of the working folder (any case: `notes.md` counts;
`agent.notes_file`, on by default; `app/agent/notes_file.py`):
- **The Hub writes it** with the chat's notes when it condenses the chat,
  when it writes the notes of Continue in a new chat (into the new chat's
  folder) and when the user corrects the notes in the chat's menu - unless
  someone else keeps the file. The Hub's copy starts with a mark,
  `<!-- SLQ Hub notes <hash> ... -->`, whose hash covers the rest; once the
  user or the assistant changes the file it no longer matches, and the Hub
  leaves it alone. The mark also names the chat: in a project another chat's
  notes do not write over it, the chat that continues it does. Notes cleared
  in the menu take the chat's own copy away. A link named NOTES.md is
  replaced, never written through, a FIFO in its place is not read, a
  working folder that is a link is left alone; in a project the change is
  checked in. Condensing at the start of a turn does not count as the model
  keeping its notes (the reminder still comes).
- **A reminder in long work.** A turn that has called a tool that makes
  something (the review's `MAKES`) for 15 steps without NOTES.md changing
  since it started gets "(SLQ Hub: this work has gone on for 15 steps, and
  NOTES.md in the working folder has not been written in this turn. Write
  what you have found into NOTES.md now - what you checked and how, apart
  from what you still only guess, and what comes next - then go on. A new
  chat starts from that file.)" after that step's results, and again every
  25 steps while the file stays as it was. The turn shows "It was reminded
  to write what it found in NOTES.md (step 15)." (event `notes_reminder`, a
  notice block). Not in subagents, the reviewer, people's chats or test runs.
- **Read first.** When the folder has the file, the working folder's lines in
  the system prompt say "- NOTES.md in the working folder holds the notes of
  this work, kept across chats: read it before you start, and keep it up to
  date as you go" - one line, not the file's text, so the prompt changes only
  when the file appears and the model server's cache holds. The working rule
  names NOTES.md exactly. Subagents are told to leave it to the agent that
  gave them the task.

**Messages while it works.** A message sent while a turn runs does not wait
for the end: it goes into the run's inbox (event `user_queued`), and the
loop hands it to the model at the next step boundary - after the tool
results of the step it is on, or instead of ending when the model had just
given its last answer. It is stored there, in the order the model read it
(with the run's id and `while_working` on its text, which the model sees as
"The user wrote this while you were working"), so tool calls and results
stay in pairs. A message left in the inbox when the turn ends - it came after
the last step, or the user pressed Stop - is stored as a normal message and
starts the next turn (not after an error). At most ten wait at a time.

**Steps.** Every run stores its steps: queue wait, model loads, each model
call (prompt tokens, cached tokens, generated tokens, tokens/s from
llama-server's `timings`) and each tool call with its duration. Each model
call also records what was sent (`sent`: sampling, thinking, effort,
max_tokens, number of tools and messages, the estimated prompt size) and why
it stopped (`finish`). The system prompt and the tools' names are kept in
`run_prompts` when they change (start, subagent, hand-over, compaction); a
text is stored once in `prompt_texts` however many turns use it, and goes
with the last run that used it. The UI shows a summary line under each answer
(model, time, tokens, tokens/s); the full list is in the chat's `runs` from
the API and in the troubleshooting export.

**Hand-over** (`Engine._stuck`). A turn is stuck when the loop guard trips,
when three tool calls in a row fail (any call that works sets the count back
to nought; a command that exits with another code than 0 is a failure - grep
that finds nothing too), when the same call is made three times in six, or
when the model calls `escalate`. Søren asked (0.32.0) whether three is too
few: in the two hand-overs his exports show, chat 126 was the loop guard
(the same `read_file` three times) and chat 128 the same mistake three times
in a row (text copied with the Hub's shortening mark in it, above) that the
stronger model got right at its first try - while five single failures
earlier in that turn, each followed by a call that worked, did not count
together. So it stays three. A failure of the card or ComfyUI
(a picture, sound or video tool's `hub_fault`: ComfyUI's or the scheduler's
error, running out of memory) does not count (0.22.1): the first test run
handed a video turn to Qwen3.8 27B after three out-of-memory failures, which
the stronger model then met too. Running out of memory also says, in the
result, not to repeat the call but to ask for less. Who takes over, in this
order:

- **The stronger model on this server** (Settings → Assistant → "When the
  model gets stuck, hand over to", default Qwen3.8 27B), when it is
  downloaded, is not the one already working and is not smaller than it
  (0.105.0: chat 335's gemma 4 31B was told the 9B Qwen3.5 Special it would
  hand over to was "a stronger model on this server"). Size is
  `Catalog.strength`: the parameter size, else the one in the card's name or
  id; a mixture of experts counts as the geometric mean of all and active
  (35B-A3B: about 10B, so the Hub's own pair - Qwen3.6 35B-A3B to Qwen3.8 27B
  - still hands over). A bigger one is "a stronger model" in the prompt and
  the escalate tool, one of the same size or unknown "another model";
  Settings shows each model's size beside its name. The turn goes on in the same
  lease: the card switches before the next step (`ticket.switch`), thinking
  and effort are resolved again for the new model, the other model's
  reasoning is dropped (and images, if the new model cannot see), the system
  prompt says the turn came from a smaller model, and a note in the history
  says why. Once per turn; subagents never hand over.
- **The cloud**, in projects with cloud escalation, when the local model
  cannot (or already took over).
- **Nobody**: a loop ends in an answer without tools (loop guard, above).

Every hand-over shows a notice ("Handed over from Qwen3.6 35B-A3B to Qwen3.8
27B: the same step (web_search) 3 times."), emits `escalated` and records an
`escalated` step with `from`, `local` and the reason. The answer's footer
names both models. Since 0.33.0 a local hand-over also becomes the chat's
model (its settings, as the model chip sets them): Søren's next message after
Fable handed over to Standard would have switched the card back to Fable - a
model load first, and the work back with the model that had got stuck. The
notice adds "The chat goes on with Qwen3.8 27B.", the event carries
`chat_model` and the model chip under the message box changes at once; the
chip takes it back. Not in a person's chat (her device keeps her choice), nor
in a Settings → Tests run (it measures its model).

**Cloud escalation** (web chats in projects with "Cloud escalation" on):

- **Triggers.** The same as a hand-over (above), when no stronger local
  model can take the turn.
- **What happens.** The rest of the turn runs on the configured provider:
  Anthropic (Claude) or an OpenAI-compatible endpoint (DeepSeek, OpenRouter).
  Tools still run locally.
- **The card.** The lease is released, so the card is free while the cloud
  works.
- **Visibility.** Every escalation shows a notice with the model and the
  reason, and the run's steps record it.

**The cloud from a turn's start** (0.37.0; Søren: "how can I ask the
assistant to give the job to the cloud, if I feel it can't finish on its
own?" - the model decides when to call `escalate`, and from Fable it reaches
the stronger local model first). Where a hand-over to the cloud is allowed
(the same rule: a web chat in a project with cloud escalation on, Settings →
Cloud set up), the user can send a turn there directly:

- **Continue in the cloud**, a button under the last answer: `POST
  /hub/api/chats/{id}/continue` with `cloud: true` - also under a finished
  turn - stores a `continue` block with `cloud: true` (and why the last turn
  ended: `limit`, `stopped` or `done`) and starts a turn with `options.cloud`.
  The model reads "the user pressed Continue in the cloud: you take this work
  over from the local model … check the state of what was made … finish the
  task", and the system prompt's "# Escalated" part. Refused (409) where the
  cloud is not allowed, or before there is anything to continue.
- **The cloud model in the chat's model menu**: the chat's settings say
  `model: "cloud"` (`loop.CLOUD`), the menu names it after Settings → Cloud's
  model with "(cloud)". Each turn then runs in the cloud, its system prompt
  saying the user chose that model ("# Cloud model") rather than that a local
  model gave up. If the project stops allowing the cloud, the turn runs on the
  local default and its answer says why.

Such a turn (`Engine.start_in_cloud`) never queues for the card: no `queued`
event, `started` names the cloud model, a `cloud` step records it, there is no
hand-over, no title (the title is made by the local model) and no independent
review (it runs on the card) - as after a hand-over to the cloud. Subagents
use the cloud too.

### Git: GitHub or Forgejo (0.81.0, Forgejo 0.82.0)

Søren, 2026-11-25: the Hub should be able to work on details in his games (SLQ-Game-Lobby, a private repository)
"og ... skubbe til Git". Claude Code does it by branch and pull request, and he merges; the Hub does the same. 0.81.0
did it with GitHub. The same morning he chose his own Forgejo on the Proxmox instead ("Forgejo er master": the Hub
pushes there, Forgejo mirrors to GitHub, which Claude Code then only reads), so 0.82.0 makes the server a choice:
GitHub, or a Forgejo at an address the owner gives.

**What the model gets.** Three tools, offered in the owner's chats when a git server is set up (not in a person's chat
or a persona's task, nor - 0.84.0 - in a project linked to a repository, whose folder the Hub syncs itself): `git_clone(repo, folder?, branch?)`, `git_fetch(path?)` and `git_push(path?, branch?,
pull_request?, title?, body?)`. Their descriptions name the server ("GitHub", "Forgejo (git.slq.dk)": `Tool.dynamic`).
The clone is an ordinary working copy in the working folder (by default named after the repository, in `hub/` in a
project with a synced folder): the model works in it with bash and the file tools - `git switch -c`, `git add`,
`git commit`, tests - and the tools do what needs the server. A call without `path` uses the only working copy in
the folder. `repo` is owner/name or the repository's address on the server; an address on another server is
refused, as is a working copy cloned from another server (after the owner switched): "Clone it from <server> with
git_clone, and move the work there".

**The server** (`app/agent/gitserver.py`): Settings → Assistant → Git server, section `git` - `server` (`github` |
`forgejo`), `url` (Forgejo's address as the Hub's VM reaches it: `git.slq.dk` becomes `https://git.slq.dk`; an
`http://192.168.1.50:3000` stays http; a path is kept, `https://example.com/git`) and `token` (masked, the owner's
alone, in no export). One server at a time; not set up (no token, or Forgejo without a valid address) means no git
tools. `GET /hub/api/git?check=true` says which server, whether it is ready, whether the address is plain http, and
asks the server whose the token is and which repositories it reaches (`GET /user`, `GET /user/repos`). The Hub
reaches a Forgejo on the LAN itself (the Hub's container is not kept off the LAN; the sandbox is, and needs nothing
there). The two servers differ only in what the Hub sends:

| | GitHub | Forgejo |
|---|---|---|
| git | `https://github.com/<owner>/<name>.git` | `<url>/<owner>/<name>.git` (http allowed only for an http address) |
| API | `https://api.github.com`, `Authorization: Bearer <token>` | `<url>/api/v1`, `Authorization: token <token>` |
| Repositories listed | `/user/repos?per_page=30&sort=pushed` | `/user/repos?limit=30` |
| Pull request open already | 422 "already exists" → `GET .../pulls?head=owner:branch` | 422 (or 409) "already exists" → the open ones, by `head.ref` |
| Pages | `/tree/<branch>`, `/compare/<base>...<head>?expand=1` | `/src/branch/<branch>`, `/compare/<base>...<head>` |
| Commit author | "SLQ Hub", `<id>+<login>@users.noreply.github.com` | "SLQ Hub", the token owner's address from `GET /user` |
| The token | fine-grained: only the repositories it may work on; Contents and Pull requests Read and write | Specific repositories; repository Read and write, user Read |

Both take git over HTTP with Basic `x-access-token:<token>` (Forgejo checks the password as a token whatever the user
name). Forgejo can protect main by itself (branch protection, private repositories included); on GitHub Free a private
repository's default branch cannot be protected (§11).

**The token never enters the sandbox.** Code there runs freely and without asking (§6, Approval), the sandbox's home
is shared by all of the owner's chats, and a repository may hold what must never be public (the game's bought
models). So:

- **Mirrors.** For each repository a bare copy in `data/git/<host>/<owner>/<name>.git` (lower case; the host with its
  port after an underscore, so GitHub's and Forgejo's copies of the same name never meet) holds the server's branches
  and tags (`+refs/heads/*:refs/heads/*`, tags, `--prune`), and its HEAD follows the server's default branch
  (`ls-remote --symref`). Only the Hub writes there: it runs `git` itself (the Hub's image has git since 0.81.0), one
  operation at a time per mirror, with an environment of its own - no system or user config, no prompts, hooks off,
  `https` the only protocol (and `http` only when the owner gave Forgejo an http address), `gc.auto` 0 - and the
  token as `http.<the server's address>/.extraheader` in `GIT_CONFIG_KEY_n`/`GIT_CONFIG_VALUE_n`: never in a file, a
  URL or a command line, and sent to that address alone. The sandbox mounts `data/git` read-only at `/hub-git`
  (compose; `update.sh` makes the folder as uid 1000 before the services start, as Docker would make it as root, and
  a mirror owned by root is refused by the sandbox's git as "dubious ownership").
- **The working copy** is cloned in the sandbox from `/hub-git/<host>/<owner>/<name>.git` (`--no-hardlinks`: nothing
  of the mirror is shared), so its `origin` is the mirror: `git fetch` and `git pull` there get what the Hub fetched
  last, without the network. Its push address is `/hub-git/push-with-the-git_push-tool`, so a `git push` in the
  sandbox fails with a message that says what to use. Commits are by "SLQ Hub" with the token owner's address (table).
- **Nothing of the working copy is run by the Hub.** Its `.git/config` and hooks are the sandbox's to change: git
  run there by the Hub could be made to run a command (a hook, `core.fsmonitor`) or to send the token elsewhere (a
  proxy and `http.sslVerify=false`, `url.*.insteadOf`, `http.<url>.*` config more specific than the Hub's). So the
  Hub reads the working copy's files itself - `origin`'s URL, HEAD, the branch's ref (loose or `packed-refs`), its
  `origin/*` - each opened without following a link (`Workdir.open_inside`), and runs git only in repositories of its
  own: for a push, a throwaway bare repository in `data/git/.scratch` whose `objects/info/alternates` names the
  working copy's objects and the mirror's. The commit pushed is the one read from the ref, by its hash.

**Push** (`plan_push`, then `push`):

1. The working copy is one `git_clone` made from this server: `origin` is exactly `/hub-git/<host>/<owner>/<name>.git`
   for the server in Settings, and that mirror is there. The branch: the one named, else the one checked out (not a
   detached HEAD); a plain name only.
2. The mirror is fetched, so the card shows the server as it is now. Refused, with what to do instead and nothing
   asked: the default branch (or main/master when there is none yet); a branch whose commit is not in the working
   copy; the server's branch having commits the working copy's lacks (never forced: `git_fetch`, merge or rebase,
   push again); nothing to push.
3. The card (Tool.preview, below): the repository's page, the branch (new, or where the server has it), the commits
   the server does not have yet (up to 15), the diffstat against the default branch, and the pull request's title.
4. `git push --porcelain <url> <sha>:refs/heads/<branch>` from the scratch repository; the mirror is fetched again,
   and in the working copy `origin/<branch>` appears and becomes the branch's upstream. A branch the server protects
   is named as such.
5. With `pull_request`: `POST /repos/{owner}/{name}/pulls` (head the branch, base the default branch, the title -
   by default the first commit's subject - and the body). One already open for the branch is named instead (table);
   a failure leaves the branch pushed and gives the compare link. The plan names the server it was made for: a push
   after the owner switched servers is refused.

**The card shows what will happen** (`Tool.preview`, 0.81.0): a tool that asks first can have a preview, which the
loop runs before it asks; its text goes with `approval_needed` as `preview` and the card shows it instead of the
arguments. An exception there fails the call with its message and asks nothing - there is nothing to ask about.
`git_push` keeps the plan it showed in the turn's state and pushes exactly that commit after the yes (a branch moved
meanwhile does not change what was approved); with Always nothing is asked, and the handler plans by itself.

**Fetch and clone** report what is new against what the working copy knew (its `origin/*`, read from its files):
new branches, branches with new commits (and whether the server's history was rewritten), deleted ones; then the
working copy fetches from the mirror and the answer has `git status -sb`'s first line. Nothing in the working tree
changes - the model merges or rebases. With the internet set to ask first, `git_clone` and `git_fetch` ask for the
server's host ("wants to fetch a repository from git.slq.dk", the site's key, so "Always allow git.slq.dk" covers them
and `web_fetch` alike); `git_push` asks anyway - its check, which fetches the server's branches for the card, runs
before that question.

**The files card.** A clone's files count as there before the turn: `git_clone` adds them to the turn's
before-snapshot (`engine.state["files_before"]`), so the card under the answer - and the independent review, which
works from the same snapshot - show what the turn changed in the repository, not all of it. The clone is checked in
to the project's history like any file a command made.

**Users on Forgejo** (0.83.0, Søren the same day, with his Forgejo kit: the Hub's git work moves to `git.slq.dk`,
and "Ny bruger-oprettelse sker via admin-API'et (POST /api/v1/admin/users)"). The move itself needed nothing new -
0.82.0's Forgejo with `https://git.slq.dk` and a token. New: with Forgejo as the server, the section has a second,
optional token, `admin_token` - an administrator's, with admin: Read and write (`write:admin`) - and under it **Users
on Forgejo**, the owner's alone (`/hub/api/git/users`: not among the routes a person's login reaches):

- the users (`GET /api/v1/admin/users`, 50 a page, up to 200, by login): login, full name, e-mail, admin, blocked, not
  activated, last login (Forgejo's zero time, 1970, shows as "not logged in yet");
- **Add a user** (`POST /api/v1/admin/users`): user name (up to 40 letters, digits, `-`, `_`, `.`, a letter or digit first and last), e-mail (Forgejo
  needs one) and full name. The Hub makes the password - 24 characters with lower and upper case letters, digits and
  a sign, so the server's complexity setting takes it - and sends `must_change_password: true` (Forgejo makes them
  choose their own at the first login) and `send_notify: false` (the Forgejo need not have mail). The password goes to
  the owner's browser in the answer, is shown once with Copy, and is kept nowhere (a test looks through `data/` for
  it). A name or address Forgejo has already is its 422, shown with Forgejo's message.
- **Block / Allow login** (`PATCH /api/v1/admin/users/{name}` with `prohibit_login`): a blocked account cannot log in,
  and Forgejo refuses its tokens as well; its repositories stay. Blocking an administrator is refused before the
  PATCH (the Hub looks the user up with `GET /api/v1/users/{name}` first): the Hub's admin token is an
  administrator's, and blocking that account would leave only Forgejo's command line to undo it.

Not here, on purpose: deleting a user (Forgejo then deletes or hands over what they own, and its own page asks how),
making administrators, and passwords for existing users - Forgejo's Site Administration does those. The admin token
is never the assistant's: the git tools take the server from `server()` with `token`; the users list from `admin()`,
which is None for GitHub, for a Forgejo without a valid address and without an admin token. It is masked like the
other token, and a test checks it reaches neither a sandbox call nor a model request. A token without the scope is
Forgejo's 403, shown as "the admin token must be an administrator's, with write:admin". The Hub's VM must resolve
`git.slq.dk` to the Forgejo it can reach - a DNS rewrite in AdGuard Home to the proxy's LAN address, or a router that
does NAT loopback - like any LAN address it is given.

**Node.js 24 in the sandbox** (0.81.0). Ubuntu 24.04's Node.js is 18.19, past its end of life; SLQ-Game-Lobby wants
20 or newer, and its self-test fails on 18 (`performance.now` is read-only there) - 1,885 checks pass on 22. The
sandbox image copies `node` and `npm` (and corepack, where the image has it) from the official `node:24-bookworm-slim`
into `/usr/local`, in layers at the end, so the layers above are not built again; `/usr/local/bin` comes first in
PATH, so `node`, `npm`, `npx` - and MCP servers started with `npx` - are 24's, and the archive's 18 stays in
`/usr/bin`, unused.

Tests (`tests/test_git.py`): bare repositories in a folder stand in for the server (`gitserver.GIT_OVERRIDE` is a
`file://` address there, so `protocol.file.allow` is on only then), fake GitHub and Forgejo APIs answer `/user`,
`/user/repos` and the pull requests, and a sandbox that runs its commands for real, with its paths the Hub's: the
whole way from clone to pull request on either server with the token in no command, no file of the working copy and
nothing in `data/git`; refusing main and a non-fast-forward without asking; fetch's report; an open pull request
named on either server; Always; ask-first naming the server's host; a clone from the other server refused; the
server in Settings (the mask, an http address, a bad one); addresses and names; plain http only for an http Forgejo;
a working copy that git_clone did not make, and links planted in `.git`. 0.83.0: a fake Forgejo admin API - the users
listed, made (what is sent, the password's make-up, a name taken, bad names and addresses), blocked and allowed again,
an administrator not blocked; the admin token in no tool or model request, and refused with the assistant's token's
scopes; a person's login gets 403 on the git routes.

Tried in Docker outside the VM: the sandbox's Node.js layers (24.22.3 over the archive's 18.19.1; the game's
self-test passes in them, offline, as uid 1000), git in the Hub's base image (2.47.3), and a mirror mounted read-only
that a uid-1000 clone and fetch work from (one owned by root is refused as "dubious ownership" - so `data/git` must be
uid 1000's). Not verified yet: a real Forgejo or GitHub (a token's clone, push and pull request), Forgejo's admin API
for real (0.83.0: written from Forgejo's API documentation and source; `git.slq.dk` was not reachable from where it
was built), and the whole images on the VM.

### People's chats: device turns (0.11.0)

A person (an account the owner added, `users.role = 'member'`) keeps their
chats in the browser. Each answer is a **device turn**
(`app/agent/device.py`):

1. The browser posts the conversation, the chat's files, the pictures of the
   last 12 messages and the latest version of each artifact to
   `POST /hub/api/device/turns` (at most 120 MB decoded; two running turns
   per person).
2. The Hub writes the files into a temporary folder
   (`workspace/device/<turn>`), stores the pictures, and runs the normal
   `Engine` with `engine.device` set: the person's name, no memory, no
   libraries, no MCP, no cloud escalation (a hand-over to the stronger local
   model is fine; it gets the person's prompt too - before 0.15.0 it got the
   owner's, memory index and all), bash only when allowed, artifacts kept in the turn
   (`DeviceInfo`), the skills she chose for the chat (hers, the family's
   shared ones, the Hub's; 0.23.0). Without a stored
   summary to fold old messages into, the oldest are left out until the
   context fits (the system prompt says how many).
3. Events stream from `/events`. The result carries the new messages, the
   files the assistant made or changed (100 MB each, 250 MB in all since
   0.38.0; 25 and 100 before), the files it deleted (`removed`), the
   artifacts, the steps and the title.
4. The browser fetches the pictures (`/blob/<sha>`) and files (`/file`, three
   tries each since 0.38.0), saves the chat, then calls `/done`. The Hub
   deletes the folder, drops the run from memory and deletes every stored file
   the turn created. A reload in between picks the turn up again (the pending
   turn is in localStorage). Since 0.38.0 a file that did not arrive keeps the
   turn on the Hub (no `/done`, an hour at most, `KEEP_S`): the files card
   under the answer fetches it again from `/file` when the chat is opened, and
   then says `/done`. Sanne's video (chat "Søren and I as alpacas") was lost
   that way before: the fetch failed, a toast said so, and `/done` deleted it.
   A file the device has but cannot play shows "this browser cannot play it"
   rather than "not there any more", and a blob without a type gets the
   file's (iPhone browsers will not play a typeless video blob). Files over
   what one message carries (60 MB) stay on the device; the request lists
   them (`left`) and the prompt names them.

What the Hub keeps: nothing of the content. No chat, run, prompt or artifact
rows are written. Stored files are content-addressed and shared, so a turn
deletes only files that were new when it stored them, a file that the owner
(or a project, a library) stores meanwhile is released, and one another
running turn shows too is handed on to that turn (`blobs.on_store`, the
upload listener). The list of files a turn will delete is kept outside its
folder (`data/device-turns/<turn>`), where a person's code cannot edit it; a
startup sweep uses it after a restart. Turns whose device never comes back
are deleted after an hour, and a person has at most four such turns waiting.
ComfyUI keeps nothing either (`images.pipeline.EPHEMERAL`): after each job
the Hub deletes its history entry and, through the mounted folders
(`HUB_COMFY_FILES`), the output and input pictures and sounds. The speech
service keeps no voice prompt from a person's clip (`cache_voice` false). What
does stay: the queue log's row for each answer (the person's name, "Chat",
the model, the times), and her skills - with the drafts the assistant made for
her, for two weeks - which live on the Hub (0.23.0, below).

**The owner's phone, and one question (0.132.0).** SLQ Tools, Søren's Android
app, has the Hub's chat, with the chats on the phone ("Kun chats. Der ligger
lokalt på telefonen"). It signs in as a browser does and uses the device
turns, the owner too. Until now a device turn took whoever sent it for a
person: `who_of` gave the owner's turn a member's view of the skills, so his
private and "internal" ones were left out without a word, a skill made there
became a draft he could not add, and there was no code, since "May run code"
is a person's setting. `DeviceInfo.owner` says it is his: his own skills,
code (confined to the turn's folder like anyone's, so only where the sandbox
has Landlock), the name from Settings, counted as the owner's in the usage.
The rest is a device turn as before: no memory, libraries, MCP or cloud, and
nothing kept.

The app's Økonomi and nameplate reader ask a model one thing at a time. They
used an API key; signed in, they should need none. Opening the model API to
sign-ins would have opened all of it - embeddings, pictures, sound, Ollama's
routes - and dropped the rule that an app needs a key, so there is one route
of its own, `POST /hub/api/device/ask`, among `MEMBER_ROUTES`: the model API's
chat (`openai_api.complete`) with the person as the caller. It passes on a
fixed list of fields, no tools, takes pictures only as `data:` URLs (the Hub
fetches no address for it), lets a person have two waiting at once, and
carries `user_id`, so the queue and the usage know whose it is. The gate's
rules for the UI hold for it: signed in, at home unless they may be away, and
not from another site's page.

### Skills (0.23.0)

Søren asked to make skills from his own material - PDFs, Excel sheets and the
like - with instructions, to keep and use them, for the family too, in the
format Claude uses, chosen "in a clever place". Decided with him: each
person's skills are private on the Hub and can be shared with the whole
family; a chat uses only the skills chosen for it (nothing is offered on its
own); a skill is made with the assistant; the library is a Skills page in the
sidebar, by Projects.

**Format.** A skill is a folder with `SKILL.md` - YAML front matter with
`name` (1-64 characters, a-z, 0-9 and single hyphens, the folder's name) and
`description` (1-1024 characters: what it does and when to use it), optional
`license`, `compatibility`, `metadata` and `allowed-tools` - then the
instructions, with `references/`, `assets/` and `scripts/` as needed (the
Agent Skills format, agentskills.io). `check_skill_md` applies Claude's rules
as well (no "claude" or "anthropic" in the name, no XML tags in the name or
description), so a skill made here imports in Claude. Import takes a .zip or
.skill (one top folder, or SKILL.md at the root) or a single SKILL.md;
Download gives the .zip Claude takes. At most 50 MB and 500 files.

**Where they live** (`app/agent/skills.py`, `Skills`). The owner's in
`data/skills/<name>/`, a person's in `data/skills/@<user id>/<name>/`, the
Hub's own in `app/agent/builtin_skills/` (today `skill-creator`). A skill is
named by its ref: `<name>`, `@<id>/<name>` or `hub/<name>`. The owner's skills
that are not shared are listed in `data/skills/.disabled.json` - the file of
the old "switched off" list, so a skill that was switched on before 0.23.0 is
shared - and a person's shared ones in `@<id>/.shared.json`. New and imported
skills are private; replacing one keeps its sharing. Everyone sees their own
skills, the others' shared ones (with who made them) and the Hub's; only the
maker changes, shares or deletes a skill. A removed person's skills go with
them.

**Questions (0.43.0).** A skill may carry fixed questions: the first
```questions block of its SKILL.md that is not inside another fence, one
question a line - `question | option | *option`, `*` chosen from the start,
`+` in front for several answers. The composer shows them as a card when the
skill is chosen; the answers go with the message as an `answers` block, which
the model reads as "[The user's answers to the questions of the skill ...]"
and the chat shows in the message. They are not sent again until changed
(the latest answers in the chat close the card). The system prompt says that
the chat asks them, so the model uses ask_user only for what is left open.

**Categories (0.41.0).** The maker puts a skill into a category:
`.categories.json` beside the sharing files maps its folder name to the
category's name (at most 40 characters). One place per owner, so a shared
skill is listed in its owner's category for everyone who sees it; the Hub's
own are listed under "SLQ Hub", the rest under "No category". Renaming a
category moves all the caller's skills in it; replacing a skill keeps its
category, deleting it forgets it. A skill with `metadata:` `category:` in
its front matter is placed there when it arrives (0.44.0), unless its owner
has placed it already. In the lists a category is a folder, closed until
its name is clicked (0.45.0); skills in none come first, and a category
named "internal" comes last and opens on three quick clicks. The lists (Skills page, composer, project
settings) group by category in the browser (`lib/skills.ts`). The owner's internal is the admin's alone
(0.47.0): the store leaves its skills out of everyone else's list and refuses them to everyone else
(`may_see`), so no person's chat can use one, shared or not; putting a skill there unshares it, and a
person cannot name a category internal.

**A set in one zip (0.48.0).** Import takes a .zip with several skills side by side - one folder each
with its SKILL.md, none inside another's folder - and installs every one; otherwise the SKILL.md nearest the
top is the skill and everything under its folder comes with it.

**Choosing.** A chat's `settings.skills` and its project's hold refs (a
person's device chat sends hers with each turn). `turn_skills` resolves them
for whoever runs the turn, drops refs that are gone or not theirs to see,
and gives each skill a folder name. Their SKILL.md text goes into the system
prompt (`skills_text`: "The user chose these skills for this chat"), up to
40,000 characters together; a longer one is named with its description, to
load with `skill(name)`. Each chosen skill is copied to `.hub/skills/<dir>/`
in the working folder before the turn (`materialize`, which also removes the
ones no longer chosen), for code to read and run and for the skill maker to
improve it; the prompt names the folder. Sync and the files card leave `.hub`
alone. The `skill` tool reads only the chosen skills. In the
composer: a Skills button (yours, shared by the family, from SLQ Hub; Make a
skill; All skills), a chip for each chosen skill, and "/" with a name in the
message for a list to pick from (arrows, Enter or Tab, Escape). A project's
Settings lists every skill to use in all its chats.

**Making one.** Make a skill (the Skills button, the Skills page's New
skill, the help's examples) chooses the built-in `skill-creator` for the chat
and starts the message with "Make a skill that ". Its instructions: know what
the skill is for (one question when it is unclear), read all the material
(`read_file` gives PDF, Word, Excel - every sheet, values and formulas, 2,000
rows a sheet - and PowerPoint - slides, tables, notes - as text), write
`skills/<name>/` in the working folder (SKILL.md, references for long
material, assets kept as they are, scripts only where code helps), in the
user's language, try it once, then call `skill_propose`. That checks the
folder (the format's rules and the limits; the model gets the problems and
fixes them), copies the files named in `include` (from elsewhere in the
working folder, such as attachments) into `assets/` - a file already in the
skill's folder is in it anyway -, leaves out notes and caches (`NOTES.md`,
`__pycache__`, `.pyc`), tells the model what it packed and names loose files
at the skill's top that look like test output, and keeps the skill as a draft
for two weeks
(`data/skills/.drafts/<id>/`). The chat shows a card: name, description,
files, Show SKILL.md, .zip, and **Add skill** ("Add skill (replaces the old
one)" when one of that name exists), which makes it one of the user's skills;
then the card says so and offers Use in a new chat. A draft belongs to whoever
made it. Improve (the Skills page) opens a chat with the skill maker and the
skill chosen; the model copies it from `.hub/skills/` to `skills/<name>/`,
changes it and proposes it under the same name. In a project the working
folder is the project's, so the skill's files become project files (synced,
with revisions) until deleted.

**Skills that make a file with code** (0.66.0, chats 243 and 251: a skill to
make STL files for a 3D printer from a link and a picture). The 9B model wrote
the triangles by hand - faces missing, normals wrong - and the next chat with
the skill wrote new code instead of running the skill's script. So the skill
maker says: use a library made for the format (openpyxl, python-docx,
Pillow/matplotlib; for solids manifold3d, whose results are always closed, and
trimesh to save and check), put the code in `scripts/` with its parameters as
arguments, and have SKILL.md give the exact command
(`python .hub/skills/<name>/scripts/make.py ...`) and say to run it, not
rewrite it. The result is checked with something other than the script that
made it (a solid: closed, its size, that it fits the printer - and two or
three sides drawn with matplotlib and looked at with `view_image`); test
output goes to `out/`, never into the skill. The sandbox has manifold3d,
trimesh and shapely since 0.66.0. An example the user gives is the case to
test with, not the skill: the skill makes the kind of thing, and a picture has
no scale, so it asks for sizes.

**hub3d** (0.67.1, chat 255: an STL "for this product" from a MakerWorld
link took the old skill an hour over two turns - the model never opened the page,
guessed at manifold3d's API (Cylinder, union, to_stl, from_stl, a 4x4
transform), wrote STL files by hand - Bambu Studio found no geometry in one
- and handed over a mesh with 13 edges shared by four to eight triangles). The
sandbox's `services/sandbox/hub3d.py`, in `/opt/hub3d` on `/opt/py`'s path,
and `hub3d` in bash (`python -I -m hub3d`: no module from the working folder
taken instead):
- `hub3d recipe`: manifold3d 3.5's API as the library has it (names, argument
  names, what does not exist), round-enough circles, FDM rules of thumb, and
  two whole programs (a twisted, swelling pen cup; raised letters from
  matplotlib's TextPath). The image's build runs them (`hub3d selftest`), so a
  recipe that no longer matches the pinned library stops the build.
- `hub3d.save(model, path, bed=)`: a Manifold, a trimesh mesh, (vertices,
  faces), a file or a list of these, as binary STL or 3MF (core spec, mm)
  written by hub3d, read back and checked; with `strict` (the default) a model
  that is not a closed solid is not written (NotPrintable says why). An empty
  Manifold - booleans give one without an error - is refused by name.
- The check counts, as a slicer reads the file (corners as 32-bit floats,
  equal ones joined): edges in one triangle (holes), in more than two
  (surfaces that meet), run the same way by both triangles (some face in),
  the volume and its sign, parts (shared corners), sealed cavities (a shell
  turned in inside another), the bed (with "fits turned 90 degrees"), units
  that look like metres. 3MF is read by hub3d too: build items, components in
  other model files (`p:path`, as Bambu Studio and PrusaSlicer save them) and
  their transforms.
- `hub3d.views`: the Hub's own three-view drawing (app/model3d/mesh.py's
  code, kept the same by a test), to look at with `view_image`.
- `hub3d.solid(vertices, faces)`: own triangles as a Manifold, turned round
  when all of them face in, otherwise NotPrintable with what is open.

The system prompt has a short "3D models to print" section when code runs:
a link to a model on a 3D-print site means the designer's own file is on
that page (point the user to it - better than a remake, and its licence
says what they may do), and building one means `hub3d recipe` first,
hub3d.save, then the views; model3d_generate for a shape from a photo when
TRELLIS.2 is downloaded. The 3D libraries are pinned in the image (the
recipe's versions), with networkx for trimesh's 3MF reader.

**The Skills page** (`/skills`; a person's app has it in its sidebar too):
Yours (a Shared switch, Use - a new chat with the skill chosen -, Improve with
the assistant, Edit SKILL.md, Download .zip, Delete), Shared by the family
(who made it; Read SKILL.md, Download), From SLQ Hub; New skill and Import.
The routes (`/hub/api/skills`, `/skills/one?ref=`, `/skills/zip`,
`/skills/drafts/<id>` with `/add` and `/zip`) are open to a person for what
is theirs to see. Settings → Skills is gone; its address opens this page.

---

## 7. Projects and files

A project is a set of instructions, files, chats, skills used in all its chats,
memory and settings (default model, cloud escalation). Its files live in
`data/workspace/projects/<id>/`, which the sandbox sees as
`/workspace/projects/<id>`. A chat outside a project has its own scratch folder,
`data/workspace/chats/<id>/` (deleted with the chat). Attachments and long tool
outputs go to `.hub/` inside the folder, which sync ignores (attachments to
`hub/attachments/` in a project with a synced folder, below).

**A chat's own folder is not named in its system prompt (0.130.1).** The
prompt says "its own scratch folder, the working folder (pwd shows where it
is)" and bash starts there, as before. Named, the path made every chat's
system prompt different about 800 tokens in, before the rest of it and the
tool definitions (Gemma 4's template puts them after the system text), and
llama-server reuses a slot's cache for a new prompt only when they share at
least 10 % (`--slot-prompt-similarity`): chat 361's first message read all its
16,060 tokens again, 23 s on Gemma 4 31B, with 1 cached. Not named, every chat
of its own has the same system prompt on a given day, and a new chat's first
request is read from the chat before. A project's chats share its folder,
which is still named. Gemma 4 also puts its thinking switch at the very top
(`<|think|>`), so a chat at Quick and one at Think share nothing; Talk's
warm-up (below) covers its own first turn.

**Files in a message.** In a chat, files of its folder can be put in the next
message (the + in the Files panel, or + -> Project files in the composer).
The message stores a `file_ref` block per file. A text file's content goes
into the blob store as it is at that moment and reaches the model before
what the user wrote, in a fence, marked "as it was when this message was
sent" - so a model that has since changed the file knows to read it again.
Files are taken in order while their text fits in 30% of the answering
model's context per request (`REF_SHARE`); the rest, binaries, PDFs and Word
files are named with a pointer to `read_file`. Pictures (PNG, JPEG, WebP,
GIF, BMP) become image blocks, like attachments. Like pictures, a file's text
gives way to a pointer once the message is older than the last twelve
stored messages; compaction treats it the same way. Paths are checked
against the folder (`Workdir.resolve`); at most 20 files per message.

**The history** (`backend/app/projects/syncstore.py`, SLQ Companion's
`syncstore.py`):

- **History.** Each project has a linear revision history. Contents live in a
  content-addressed blob store (`data/blobs/<sha256>`). A revision lists only
  the files that changed.
- **Snapshots.** The folder is the head: it is snapshotted after every Hub
  write (`Workdir.checkin`) and after the repository brings changes.

Until 0.83.x it was also the server side of SLQ Sync's Windows client
(`/api/sync/*`, `slqsync_` device tokens, conflicts as `*.slqconflict-r<rev>.*`
beside the client's copy). 0.84.0 took that out - a project's repository does
it now, below (Søren, 2026-11-25: "Det skal så erstatte den eksisterende git
sync (slq sync)") - and kept the history: Files -> History, Restore. `/api/sync/*`
answers 410 with "SLQ Sync is gone (0.84.0): git clone the project's repo", which
SLQSync.exe's window shows; the `sync_tokens` table stays, unused, so an older
version can still be gone back to.

**The files folder (0.40.0).** A project made since 0.40.0 has two folders:
its own files' folder (`settings.sync_folder` - the synced folder while SLQ
Sync synced it; named when the project is made, from the project's name unless
the user types one, and never changed after) and `hub/`. That folder is what a
repository is cloned into (0.84.0); `hub/` never leaves the Hub. The history
and the blob store keep the whole project, so `hub/` has history too. `hub/`
is the assistant's: the
system prompt names both folders, attachments go to `hub/attachments/` (shown
in Files, unlike `.hub/attachments/`), the notes file is `hub/NOTES.md`,
pictures, sound and video default to `hub/images|audio|video/`, an upload to
no folder lands in `hub/`, and a chat moved into such a project brings its
files to `hub/` (`move.to_path`) with its messages pointed there. Files will
not delete or rename the two folders - an emptied files folder would empty the
repository. A project from before (no `sync_folder`, or ".") is one folder, as
it was: linked to a repository, all of it goes there, the assistant's notes
and pictures too (Settings says so). Søren, 2026-10-28: "chat relatede filer
bliver blandet med twincat project filer".

Whatever a folder or the history holds is sent with `nosniff` and, but for
PDFs, `Content-Security-Policy: sandbox` (`routes._harmless`): opened by its
link it is a page without scripts and without the Hub's origin. The history's
route lacked both until 0.132.1, and a page there ran as the owner. Scripts run
only through the signed site link (0.117.0), as nobody.

The UI gets a file tree with preview and editor, and the revision list with
restore. Each row of the tree says when the file last
changed (0.33.0, Søren: the clock today, the day this year, the month before;
the whole date and time on hover); a folder is as new as the newest thing in
it. A button beside the ZIP turns the order to the newest first - folders
still first, each by its newest change - and back to by name; the choice is
kept in the browser (local storage) and applies to Find a file too.

**A project's repository** (0.84.0, `backend/app/projects/repo.py`; Søren,
2026-11-25: "Hvert projekt kan kobles til et repo på https://git.slq.dk (fx
adminsorenlyder/SLQ-Game-Lobby). Projektets filmappe er så en git-clone af
repoet. Hubben laver git pull ved åbning og commit + git push når filer
ændres, eller via en knap. Login sker med Forgejo-brugeren slqhub og et token
... Tokenet gemmes ét sted i hubbens indstillinger. Projektindstillinger får et
felt Repo." Then: it replaces SLQ Sync). Settings -> Repository takes
`owner/name` or the repository's address on the git server set up in Settings
-> Assistant -> Git server (GitHub or Forgejo, 0.82.0; its one token - on
git.slq.dk the user `slqhub`'s). The files folder (the whole project for one
from before 0.40.0) becomes the clone; `settings.repo` is `{repo, branch,
server}`, the branch the repository's default.

*Where git works.* Not in the folder: sandboxed code writes it with the Hub's
uid and could put a link where a folder was while git runs, and git - with the
Hub's data in view - would read or write through it (a link in place of the
folder: `git add -A` would have pushed the Hub's settings). git works in a
copy only the Hub writes, `data/git/projects/<id>/`: `repo.git` (init'ed
without a working tree in its config; `core.symlinks false`, so the copy never
holds a link), `tree/` (its working tree, a copy of the folder) and
`state.json` (each file's size, time and mode as the copy last saw them, and
the last sync's outcome). `data/git` is mounted read-only in the sandbox at
`/hub-git`, so the assistant reads the history (`git --git-dir=/hub-git/
projects/<id>/repo.git log`).

*Linking.* The folder must be empty; or the repository empty - then the
folder's files are its first commit ("<project>: the files from SLQ Hub"); or
the folder a part of the repository, file for file (unlinked and linked again,
or copied in by hand) - then what it lacks comes. Anything else is refused
(409) with the files that differ. Unlinking keeps the folder's files and the
repository, and deletes the copy; so does deleting the project.

*A sync* (one at a time per project, never while a chat of the project works
on an answer):
1. in: the folder's changed files into `tree/` - each folder opened from the
   one before with `O_NOFOLLOW`, regular files only (a link is left out and
   named), not what the Hub always left out (`syncstore.IGNORE_DIRS` and
   `IGNORE_GLOBS`: node_modules, .hub, *.tmp, ...), not deeper than 64 folders,
   not above 50 MB (`MAX_FILE`: kept in the folder, named in the status), at
   most 20,000 files; a file gone from the folder is deleted from `tree/` -
   not one in a folder that is a link now, or unreadable. Folders are not
   copied, only files - git keeps no empty folder - and since 0.110.1 a
   folder with nothing in it (nor folders) is named in the status (`empty`,
   up to 100; the top bar says "N empty folders not in git", Settings lists
   them, the message ends "Git keeps no empty folder: ..."). Søren, 2026-11-30:
   "jeg kan ikke få hubben til at comitte og pushe ændringen" - the assistant
   had made `PLC/BASE/Eventhandler` and found nothing to put in it; the sync
   said only "synced just now" (its message "Nothing new.");
2. `git add -A` (the repository's `.gitignore` applies) and a commit when
   anything changed: "SLQ Hub" with the token's user's address (gitserver
   `identity`), the subject the chat's title when an answer made the change,
   else "Update a, b, c and 2 more", and in the body what the history noted
   ("bash: ...", "wrote ...", "uploaded ..."). A sync started by a change or an
   answer that would delete at least 10 files and more than half waits
   (`waiting`) for the Sync button - an emptied folder is not pushed by
   itself;
3. fetch the branch; when the server's is ahead, a fast-forward; when both
   have new commits, a rebase onto the server's (one line of history, no merge
   commits). A conflict: the rebase is aborted, the folder's commits are pushed
   to a branch of their own, `slqhub/conflict-<time>`, and the copy takes the
   server's branch - the status names the files and the branch;
4. out: what the server brought (git's difference in the copy before and
   after) into the folder the same way - folders opened with `O_NOFOLLOW` and
   made a level at a time, each file a temp file of its own (`*.hub-tmp`, which
   the copy leaves out) renamed into place, its mode kept. A file the folder
   changed since step 1 is left alone (the next sync takes it in); a link or a
   submodule from the repository is not written. What came is checked into the
   history (author and origin "git");
5. push, never forced; a push refused because the server moved on meanwhile
   syncs again a second later.
A sync cut off (the Hub stopped, a timeout) leaves nothing in the way: the next
aborts a rebase or merge halfway and removes an old index lock.

*When.* When the project page opens; before each answer in a chat of the
project (so the assistant starts from what is there - at most 45 s, then the
answer goes on beside it; and only when no other chat of the project works);
3 s after an answer, with its title; 20 s after the last change through the
Hub (`Workdir.checkin`: the editor, uploads, the assistant's bash and files,
moves - `store.CHECKIN_HOOKS`); and the Sync button (the top bar and
Settings), which also confirms a waiting delete. While a chat of the project
works, a sync waits for it to end.

*The assistant.* The system prompt says the files folder is a clone of the
repository, that the Hub pulls before each answer and commits and pushes after
it, not to run git to commit, pull or push, nor to clone other repositories
into it, that git keeps no empty folder (0.110.1), and where its history is.
git_clone, git_fetch and git_push (section
6) are not offered in a linked project.

Routes (the owner's, like every project route): `GET|PUT|DELETE
/hub/api/projects/{id}/repo` (the view: linked, repo, branch, web address,
status, the server; link; unlink), `POST /hub/api/projects/{id}/repo/sync`
(`force`: the waiting delete; 409 while a chat of the project works). The UI:
Settings -> Repository (Link, then Sync now, Unlink, the last sync's outcome,
what was too big or left alone, the `git clone` line for the PC), and in the
top bar a lamp, the repository and the outcome ("synced 2 min ago", "sync
failed", "conflict", "waits for you") with Sync; the page asks for a sync when
it opens and for the outcome every 10 s.

Tests: tests/test_repo.py, against bare repositories in a folder standing in
for the server (test_git's), and a fake Forgejo API for the identity: linking
(the token in no file, history recorded, other servers refused), a folder with
files (an empty repository takes them; the same files take what is missing;
different ones refused), both ways (a Hub write, a sandbox write, a delete; the
server's changes in; a rebase in one line), a conflict (the branch, the
server's untouched, the folder the server's), what stays out (a link to a
file of the Hub's data, a link to its data folder, a big file, node_modules,
`.gitignore`), a link in place of the folder (nothing synced, nothing deleted),
the waiting delete and the button, an answer and a change syncing by
themselves (the chat's title in the commit, no git tools offered, the prompt),
waiting while a chat works, unlink and delete, a changed server, a person
refused, SLQ Sync's 410, and step 4 alone (no link followed, a changed file
left, the mode kept). Mutation-checked (see HISTORY).

**Looking through a folder** (0.132.1, `backend/app/projects/walk.py`). The
Files panel, `list_files`, `search_files`, the history, the ZIP, what a turn
made and what a person's turn sends back all go through one walk. The check of
2026-12-25 found four faults in the ways each had of its own: a `.venv`'s link
to `/usr/bin/python3` ended the list in an error; past 2,000 entries the rest
was missing without a word (`src/` behind 2,100 pictures in `assets/`, and "No
matches" for a word in it); every ignored folder was gone through and left out
afterwards, on the event loop (20,000 files in node_modules: 2.5 s at each
look, every 6 s, with everybody waiting); and a check-in did the same after
every write (1.2 s for 20,000 files of the project's own).
- *Ignored folders are not opened* (`IGNORE_DIRS`: .git, node_modules, .venv,
  .hub, ...), nor is a file or link of such a name.
- *No link is followed.* The sandbox writes the folder with the Hub's uid and
  may put a link anywhere in it, between two looks too: each folder is opened
  from the top one down with `O_NOFOLLOW`, and a file is read through its
  folder's descriptor. The history used to take a linked file's text in.
  The panel and `list_files` name a link and where it points.
- *The upper folders first*, one open at a time, at most 64 deep. What ends a
  walk early (no descriptors left, a disk error) is an error, not a shorter
  list: the history must not take half a folder for deleted files.
- *A list has room for so many* - 10,000 entries in the panel (`TREE_LIMIT`),
  500 lines for the model. Folders come first, and the files share the rest
  evenly (`_share`): the small folders whole, the big ones cut, each with how
  many are left out (`Listing.cut`). The model reads "... 1,600 more here, not
  shown", and "(34 inside, not shown)" on a folder below the depth it asked
  for.
- *A name that is not UTF-8* cannot be in the database, in JSON or in a URL: it
  is shown with the odd letters as U+FFFD and what to do, goes into the ZIP
  under that name, and stays out of the history - one such file used to end
  every later write of the project in an error.
- *Beside the event loop*: the list, the check-ins after a write in a project,
  the search. A chat's own folder has no history, and its writes stay one step,
  which Move to a project counts on.
- The panel asks every 6 s, later when a look takes long and not while the page
  is hidden; it sends the `sig` of the list it has, and gets "the same" back
  (38 bytes instead of 720 KB for 10,000 files).
- *`search_files`* goes through every text file, 20 s at most, and says what it
  left out: files over 5 MB by name, a glob that fits no file, how many files
  "No matches" stands for. Globs work as people write them (`**/*.py` at the top
  too, `*.{ts,tsx}`, `src/`; `walk.matches`); pathlib's own match did not. A
  pattern in `list_files` finds files at any depth.

**Download as ZIP** (0.29.0; Søren, chat 79: a browser game is four files and
a data folder, downloaded one by one). `GET /hub/api/folders/{kind}/{id}/zip`
gives the folder - or the files and folders named (`path=`, repeated) - as one
ZIP, named after the project or the chat. The files card's **Download all**
sends the answer's files, named from the folder that holds them all (a game in
`game/` comes out as `index.html`, `game.js`, `data/...`); the Files panel's
ZIP button sends the whole folder, without what sync ignores (`.hub`, `.git`,
`node_modules`, ...). A file named that is gone since is left out. At most
2 GB; the page asks first (`check=true`: how many files, how big, or why not)
so a refusal is a message rather than a broken download. Built in a temporary
file in `data/tmp` off the event loop and deleted once sent. Code in the
sandbox has the same uid and the same folder and may swap a listed file or
folder for a link (to the Hub's database, to `/dev/urandom`) or a FIFO before
it is read: each file is opened from the workspace down with `O_NOFOLLOW` at
every step (`Workdir.open_inside`), only a regular file is read, and no more
of it than was listed.

**Move to a project** (0.31.0; Søren: chat 126's CM98 game should build on
checked notes in a project). `POST /hub/api/chats/{id}/move` with
`project_id`, or `new_project` (a name: the project is made once the plan
holds), from the chat's ⋯ menu ("Move to a project": a new project named
after the chat without its "(n)", or one there is). Only a chat outside a
project, not a test case's, not while it works, at most 2 GB. The chat is in
`agent.moving` from the first moment: no turn starts, no message, retry,
edit, Continue or notes change is taken, and the Files panel cannot open its
folder (409) - even a look would make the folder again. Then
(`app/projects/move.py`):
- the chat's folder is renamed away in one step (`chats/.moving-<id>-<hex>`),
  so nothing that opens `chats/<id>` writes into what is being moved;
- the plan walks it: every regular file (with `.hub/attachments` and
  `.hub/outputs` - old messages point at them), every folder (empty ones
  too), every link as a link (its text, never followed); not what `.hub`
  makes again (skills, dotnet, tmp, home, web, windows, review, tests);
  FIFOs, sockets and devices stay behind (`left`). Names that are not UTF-8
  are refused - the sync history cannot hold them;
- against the project, nothing is overwritten: the same content by the same
  name is left as it is; other content - or a name alike but for case,
  README.md beside Readme.md, one file on a Windows PC - refuses the move
  before anything is made (409 names them), except an attachment, which gets
  the name a second upload of it would get there (its sha's start before the
  name) while the chat's message blocks are pointed at it and the system
  prompt names the change;
- under the project's sync lock the plan is made again and carried out:
  folders opened from the folder down with O_NOFOLLOW and made a level at a
  time, each file written to a fresh temp file (mode and time kept) and
  hard-linked to its name - which fails when the name was taken meanwhile -
  links made with symlink() the same way; then the check-in. On any failure
  what the move made is taken away again, the chat's folder goes back, and a
  project made for it is removed;
- the chat gets the project and `settings.moved_from` (its old folder as the
  sandbox saw it); its old folder goes to `data/trash`, not away.
From its next answer on it works with the project's instructions, files,
skills, libraries and memory, and the system prompt says it was moved from
that folder - the conversation shows paths there. The UI opens the project's
files afterwards.

---

## 8. Images, sound and video

- **Vision input.** Pasted or attached images, and `read_file` / `view_image`
  on project images, go to Qwen3.8 as images. They are downscaled to at most
  1568 px on the long side.
- **Generate / edit / remove background.** Qwen-Image 2.1 in ComfyUI is
  one checkpoint for both generating and editing:
  - **Files.** `qwen_image_2.1_int8_convrot.safetensors` (7.3 GB) and
    `qwen3vl_8b_int8_convrot.safetensors` (9.4 GB) as text encoder, plus
    `qwen_image_2.1_vae_bf16.safetensors`. All three fit together on the card.
  - **Quality and speed.** The standard checkpoint takes 25 steps. A turbo
    checkpoint takes 8 steps when speed matters.
  - **Editing** takes up to 10 reference images through `TextEncodeQwenImage21`.
  - **Background removal** is the official template: an edit with the prompt
    "Remove the background, and output a PNG image". It saves PNG with alpha.
  - **FLUX.2 [klein] 4B** (Apache 2.0, 4 steps) is in the catalog as an
    optional fast model, and **FLUX.2 [klein] 9B** (0.61.0; FLUX
    Non-Commercial licence, gated on Hugging Face: HF_TOKEN) as its larger
    sibling, with the 8-bit files of ComfyUI's template and 4B's graph. Each
    size is a family of its own, because a LoRA fits only one size.
    **FLUX.2 [klein] 9B uncensored** (0.63.0) is 9B with ponpoke's
    abliterated Qwen3-8B as its text encoder (F16, gated too): the same
    family, model and VAE files, so the graph takes each model's own files
    from its catalog entry rather than its family's. The encoder lets any
    prompt through; what klein never learned comes from a LoRA.
    **Steps and klein 9B base** (0.68.0, Søren: klein 9B "often ... makes
    3 arms, or a hand is missing"). The distilled models are made for 4
    steps; extra limbs at 4 are widely reported, fewer at 6-8 (r/Stable-
    Diffusion, Jan 2026). New pictures take Settings → Images
    `klein_steps` (8 by default in 0.68.0; 4 again since 0.69.1 - Søren
    tried 8 on the card: "8 steps did not work"), changes keep 4 (an edit keeps the
    reference's bodies). ComfyUI's own klein 9B *text-to-image* template
    (`image_flux2_text_to_image_9b.json`, templates 0.1.119) runs the
    undistilled base model - 20 steps, CFG 5, an empty CLIPTextEncode as
    the negative - while the Hub had taken the edit template's distilled
    settings for both. **FLUX.2 [klein] 9B base** is that model
    (`black-forest-labs/FLUX.2-klein-base-9b-fp8`, 9.6 GB, gated) in the
    same family - klein 9B's encoder, VAE and LoRAs, which are trained on
    the base model anyway - with its sampling in the catalog entry's
    `settings` (`pipeline.klein_sampling`); at CFG 5 each step runs the
    model twice, so 40 passes against 4-8. Not measured on the card: how
    many broken bodies each setting gives. Since 0.80.0 its steps are a
    setting of their own, `klein_base_steps` (20): chat 288's Hub had
    `klein_steps` at 30, which never reached the base model.
    **The shift above 1.1 MP** (0.80.0). `Flux2Scheduler` is BFL's
    `compute_empirical_mu`: up to 4300 tokens (16x16 px each) the shift is
    raised for few steps, past that it is not - at 20 steps mu is 2.20 at
    1024x1024, 1.18 just past the edge, 1.32 at 1024x1280, 1.81 at
    1280x1600; at 4 steps the sigmas of 1024x1280 are 0.92, 0.79, 0.56 where
    1024x1024 has 0.97, 0.91, 0.77. A bigger picture so spent fewer steps at
    high noise, where bodies are decided (a Reddit thread on klein's anatomy,
    May 2026, advises a higher shift for that reason), and Laura's 4:5
    pictures ran at 1.32. `workflows.klein_sigmas`: above the edge the
    picture keeps at least the shift of the edge (its own once that is more,
    about 2.7 MP) through `ManualSigmas`; at or under the edge the graph
    keeps `Flux2Scheduler`. Changes (`klein_edit`) work at 1 MP and are not
    touched. Not measured on the card.
  - **ERNIE-Image and ERNIE-Image Turbo** (Baidu, 8B, Apache 2.0) are
    optional too: photorealistic, generation only (an edit with ERNIE chosen
    goes to Qwen-Image or FLUX.2 klein). Files from `Comfy-Org/ERNIE-Image`:
    the 16.1 GB diffusion model (base or Turbo), `ministral-3-3b` (7.7 GB) as
    text encoder, the 3B prompt enhancer (6.9 GB) and the FLUX.2 VAE it shares
    with klein. Base: 25 steps, cfg 4, empty negative; Turbo: 8 steps, cfg 1,
    zeroed negative; euler/simple - as in the official templates.
  - **Z-Image Turbo** (Alibaba, 6B, Apache 2.0) and **Chroma1-HD** (8.9B,
    FLUX.1 schnell based, Apache 2.0, no safety alignment) are optional
    catalog models, after the official templates (`image_z_image_turbo.json`,
    `image_chroma_text_to_image.json`). Z-Image: bf16 model (12.3 GB), Qwen3-4B
    as text encoder (the same file as FLUX.2 klein's, shared), the FLUX.1 VAE
    `ae.safetensors`; AuraFlow sampling with shift 3, 8 steps of res_multistep
    at cfg 1, a zeroed negative. Chroma: the fp8mixed model (9.2 GB) and fp8
    T5-XXL from the template, the same `ae.safetensors`; shift 1, CFGGuider
    3.5, euler over a beta schedule, the template's negative prompt unless the
    assistant gives one.
  - **SDXL checkpoints from a link** (Settings -> Models -> Add image model,
    `backend/app/images/sources.py`): a Civitai model or version page, or a
    Hugging Face repository or file. Civitai's API names each version's base
    model (SDXL 1.0, Pony, Illustrious, NoobAI ... count as SDXL); on Hugging
    Face the chosen file's header is read with two Range requests and must
    hold SDXL's UNet (the 2816-wide class embedding), both text encoders and
    the VAE. SD 1.x, refiners, FLUX, LoRAs and diffusers folders are refused
    with the reason. The entry (family `sdxl`, in `models.custom.json`) keeps
    its own settings, from a preset per kind: Pony (score tags, clip skip 2,
    Euler a, 25 steps, cfg 7, from its model card), Illustrious/NoobAI
    (quality tags and negative from NoobAI's card, Euler a, 28 steps, cfg 5),
    SDXL (ComfyUI's SDXL template: dpmpp_2m karras, 25 steps, cfg 7). One
    graph serves them all: CheckpointLoaderSimple, CLIPSetLastLayer for clip
    skip 2, the quality tags before the prompt, the model's negative plus the
    assistant's, the nearest SDXL training size. V-prediction checkpoints
    (NoobAI V-pred) work: ComfyUI reads the `v_pred` key. The file goes to
    `models/comfy/checkpoints/hub/<id>.safetensors`; Civitai downloads follow
    its redirect to storage with `CIVITAI_TOKEN` (sent to Civitai only).
  - **LoRAs (0.49.0, the admin's alone).** Settings -> Models -> LoRAs takes a
    .safetensors LoRA (`backend/app/images/loras.py`): the file must be a
    LoRA, its family (`base`) and trigger word are read from its header and
    can be changed, with a default strength and a note the assistant reads.
    A chat's `image_loras` (its picture menu) turns them on; one for another
    family than the model used is left out with a note, and the trigger word
    is put first in the prompt when it is missing. The graph gets
    LoraLoaderModelOnly after the model's loader (LoraLoader for SDXL).
    People's chats, devices and apps never see or use a LoRA: the routes are
    the owner's and the setting is not a device setting. (0.111.0: in Movies
    people use the LoRAs marked `movies` and their characters' - §8 Movies for
    everyone.)
  - **The picture menu decides (0.59.0).** The picture tools have no `model`
    or `loras` parameter any more: the model copied an earlier call's model
    and LoRAs into later calls, so the menu showed one model and another was
    used (Søren: a Qwen-Image picture with an SDXL LoRA left out, in a chat
    set to RealVisXL). The chat's model (else the project's, else Settings')
    and its ticked LoRAs are used; a call that still names them gets a note
    saying they were not used. Each result's `display.made_with` (the model's
    name, the LoRAs used with their strength, the notes on any left out) is
    shown under the picture. The menu lists every LoRA - those of another
    family greyed out with the model they need - and a LoRA that is on but
    does not fit is struck through above the message box.
    **Categories** (0.70.0, Søren: "i need trained loras to be in categories
    in the selection list(chat)"). A LoRA has `category` (40 characters, ""
    for none; PATCH `/loras/{id}`), and the picture menu lists them as the
    Skills menu lists skills: none first, then a folder per category (A-Z,
    open ones remembered in the browser, "N on · count"), and the LoRAs of
    other families in a last folder, "For other picture models" - one of
    them that is on stays in its own folder, to be turned off. A training has
    a category too - by what it learns unless set (`KIND_CATEGORY`: People,
    Things, Styles) - that each checkpoint added from it gets; changing it
    (also while it trains) moves its LoRAs along (`Training.set_category`).
    At start-up the LoRAs trained before get their training's (or the kind
    in their note when the training is gone, else "Trained") - only those
    that never had a category key (`Training.categorize_loras`). The
    image tool's list of LoRAs names each one's category.
  - **Training a LoRA (0.50.0, the admin's alone).** Settings -> Models ->
    LoRAs -> Train a LoRA (`backend/app/training/`). A run is a folder in
    `data/training`: pictures with a caption beside each (the chat model
    writes them when it can see, through the queue; or typed), a trigger
    word, a kind (thing, person, style - and character, 0.111.0: made by
    Movies' Characters with its recipe's captions), steps and rank. Start fetches the
    base model's files into Hugging Face's cache in `models/hf` (the Hub
    does it: the trainer is offline like the other model containers), then
    takes the residency `train` as a background job until the training is
    done, stopped or failed. The trainer (`services/trainer`, compose profile
    `training`, optional) is Ostris' ai-toolkit with a small HTTP service
    that runs one job and reports its step, time left and loss. The base is
    FLUX.2 klein 4B (Apache 2.0): trained on klein-base-4B in bf16 without
    quantising, used on the 4-step model - or klein 9B (0.61.0): its 18 GB
    transformer does not fit 24 GB in bf16, so it and its text encoder are
    loaded in 8 bit (quanto's qfloat8, ai-toolkit's default for it), and its
    gated base is fetched with HF_TOKEN - or 9B uncensored (0.63.0): the
    same base with the picture model's uncensored text encoder, named in
    the config's te_name_or_path, which the trainer image patches ai-toolkit
    to read (klein takes its encoder from a class attribute); its 16.4 GB
    file is one hard-linked file for the picture model and the training.
    Every 250 steps a checkpoint and
    three sample pictures are saved; the admin chooses one by its pictures
    and it becomes a LoRA (source "trained"). Duplicate copies a run's
    pictures and captions into a v2 (a new trigger word replaces the old one
    in the captions, and the copy can train on another model, 0.60.0), so v1
    keeps its checkpoints; Start over empties the
    same run. Stop is a pause (0.58.0): Continue starts ai-toolkit on the
    same folder, where it goes on from the newest checkpoint (with its
    optimizer state, kept while a run is stopped); a finished run goes on the
    same way once it has more steps. A run can instead be based on one of the Hub's SDXL
    checkpoints (0.56.0): ai-toolkit's "sdxl" on that file, read-only, with
    SDXL base's config files fetched; its LoRA is an SDXL one. Its samples use
    the checkpoint's own quality tags and negative prompt (Pony's score tags;
    trainings made since 0.61.0) and
    DPM++ 2M Karras and can show speckles the LoRA does not have in a chat
    (cause in ai-toolkit's sampling open; the page says so). No `vae_dtype`:
    ai-toolkit runs the VAE in the train dtype (bf16) and casts it so before
    caching latents; another dtype crashes the caching (0.59.2, undone).
  - **Families and abilities.** Each picture model in the catalog has a
    `family` (which graph) and `abilities` (generate, edit, cutout). Models
    that only generate hand edits to one that edits. `image_generate`'s
    description and model list are built per turn from the downloaded
    models, with the chat's own model named and a prompt hint per family.
  - **Which model makes a picture**: the one the assistant names in the call
    (when you ask for it by name), else the chat's choice (the picture button
    under the text field), else the project's (project Settings), else
    Settings → Assistant → Images. Turbo checkpoints that need their base
    (Qwen-Image Turbo) are not offered there; they serve "fast" requests.
  - **ERNIE's prompt enhancer** is the "prompt writer" step: in the same
    ComfyUI graph, `TextGenerate` on the enhancer expands the prompt (its own
    Chinese instruction plus `{"prompt", "width", "height"}` as JSON, exactly
    as the templates send it) before `ministral-3-3b` encodes it. A
    `PreviewAny` node puts the text in the job's history, and the image tool
    shows it in the chat. On by default; Settings → Assistant → Images turns
    it off. It needs no extra model switch on the card - it is part of the
    image job.
- **Workflows** are built in code from the confirmed API-format graphs
  (`backend/app/images/workflows.py`), so the number of reference images can
  vary. Before each job they are checked against ComfyUI's `/object_info`, so
  a renamed node gives a clear error instead of a broken render. (Custom
  workflows exported from ComfyUI are a possible later addition.)
- **Classical processing** (crop, scale, rotate, convert, compress, OCR) runs
  without the GPU: Pillow in the Hub, Tesseract in the sandbox.
- **Outputs.** Generated and edited images appear in the chat and are saved
  in the working folder's `images/` (`<time>-<prompt>.png`, or `save_as`),
  where the card under the answer shows them - in a plain chat too since
  0.32.1. The result names the file and says that a further change starts
  from it. Before, a plain chat's picture had no file and no name, so Søren's
  next "change it" edited his original again: the attachment was the only
  picture the model could name. `image_edit`'s description says to edit the
  newest file unless the user asks to start again from the original, and to
  put first the picture whose scene and framing should stay (the output takes
  the first image's proportions; its example used to put the scene second).
  Not in a person's chat: its files go to the device and back with every
  message, so a picture there still has no file of its own.
- **Edits and cut-outs at the original's size** (0.22.2). Qwen-Image and
  FLUX.2 klein edit at about one megapixel and return that size: both test
  runs' 768×512 ball came back at 1248×832, and one model told the user it was
  the original's size. Up to 2048×2048 the result is scaled to the original's
  size (Lanczos; a cut-out premultiplied, so its edges keep their colour);
  a bigger original keeps the model's size rather than being blown up from one
  megapixel. The tool's result says the size, and the original's when they
  differ.
- **Checked at Extra** (0.71.0, `app/agent/media_check.py`; Søren: "when
  ... the thinking is set on Extra.. i would like it to verify the picture.
  Like check for extra or missing bodyparts on humans, animals or just out of
  shape stuff before delivering the result to me.. if it cant make it right,
  then suggest improvements to my prompt"). At the effort Extra,
  `image_generate` and `image_edit` show each picture they made to the turn's
  model in a request of its own - the picture, the description and a
  checklist, not the conversation; no thinking; on this server the answer is
  held to a JSON schema (`response_format`). It first counts each person's
  and animal's heads, arms, hands and legs (at most 8 figures - the counting
  is there to make it look, the Hub reads only the mistakes), then lists the
  mistakes it sees, each `serious` or not: a part too many or missing where
  it should show (hidden or cut off by the frame is not missing), limbs from
  the wrong place or merged, melted faces, things melted or broken, a main
  subject asked for missing or the wrong number of them, text asked for spelled
  wrong - and not what the description asks for. A picture with a serious
  mistake is made again with a new seed (a call's such pictures in one go on
  the card) up to `agent.check_media` times (Settings → Assistant, "2"; "0"
  checks only, "off" not at all); the user gets the try without one, or the
  one with the fewest (no answer the Hub can read ranks between: it is not
  made again). The result tells the model what was found - when a picture
  is still wrong, to say so plainly, not call it fine, and suggest how to
  change the prompt (fewer figures, a simpler pose, what the hands do, a
  closer framing, another model). The tries thrown away stay with the call's
  display (`checked.rejected`, by try) - under the picture behind "Show the
  try it threw away", and as pictures in the export - so Søren can see what
  the check found and whether it was right. A call with a seed is checked
  but not made again (the seed makes the same picture). A **video** is not
  made again (minutes on the card): ffmpeg in the sandbox takes six frames
  from across it (the middle of six equal parts; the Hub's image has no
  ffmpeg), into `.hub/tmp/check-<id>/`, removed after; they go to the model
  at 896 px with their times, and the checklist adds what changes between
  frames. Their contact sheet is kept for the user ("Show the frames it
  checked"). The check runs on the turn's model - the card switches back to
  it after the picture anyway, so a picture without mistakes costs only the
  check, and each new try a switch to ComfyUI and back - or, for a turn in
  the cloud, the cloud model, which sees the pictures anyway. A model that
  cannot see pictures does not check, and the result says so. The checks are
  `check` steps in the turn (model, verdict, seconds; switches are `load`
  steps). A person's chat checks too; its device keeps the thrown-away tries
  with the chat and never sends them back. Without Extra, 0.68.0's line
  stays: the model is asked to look at the bodies itself.
- **A persona's pictures checked** (0.78.0). Søren, of Laura's pictures:
  "There are something in almost all pictures that is not correct" - a wine
  glass grown into a second glass's stem, a door opening onto a window; with
  klein 9B base a third hand. In a chat at Extra Gemma 4 31B's check named
  the third hand. A persona answers at once or thinks first, never at Extra,
  so it has its own switch, **Check pictures** (`check_pictures`, off by
  default): with it on, `media_check.plan` checks the pictures and videos of
  its chats and its tasks' chats as at Extra (the same tries, the same
  checklist, its chat model looking), so a post's picture with a serious
  mistake is made again before the post is handed in. Not on: the post
  shows no note of the check; the task's chat (Its chat) has it under the
  picture.
- **The hands up close** (0.80.0). Søren: "way to many anatomi errors" -
  chat 288's last picture had five fingers in a row on a mug, and a thumb.
  A vision model sees a whole picture coarsely (llama.cpp b11783 gives Gemma
  4 one token for every 48x48 px: patches of 16, pooled by 3, at most 1120
  tokens - tools/mtmd), so a hand 200 px across is four tokens wide and a
  finger half of one: enough for a third hand, not for fingers. The first
  look now also says where the hands are (`hands_at`, [ymin, xmin, ymax,
  xmax] of 1000, no local detector and nothing new on the card), and a
  picture it finds nothing wrong with goes on to a request of its own
  (`HANDS`, `HANDS_SCHEMA`): up to four squares round the hands, each
  enlarged to 1024 px (about two tokens to a finger), gone through a hand at
  a time. Six on a hand is serious whatever the model calls it; five or
  fewer is no mistake by itself, a finger can be hidden; seven or more is two
  hands added up. "Too many fingers" in its words counts only with a count
  of six behind it, and hands that nearly touch are one crop (`_joined`).
  Why (0.80.1): 0.80.0's list began "more than five fingers and thumb
  together", and on chat 292 Gemma 4 answered exactly that for two right
  hands round a phone, three pictures in a row. A close look that stops
  leaves the first look's verdict. The crops are kept on a sheet
  (`pictures[].hands`, `rejected[].hands`), shown under the picture and in
  the export, so what it saw can be judged. It counts on a model that can
  count: vision models tend to answer five for a hand with six (Vo et al.,
  "Vision Language Models are Biased", 2025), hence "what is drawn, not what
  a hand should have".
- **The hands are counted** (0.80.4). Søren, of chat 298: "the 3rd hand here is
  not good". The first export with the check's own words shows why it got
  through: Gemma 4 answered `"arms": 2, "hands": 2`, gave two boxes, and the
  close look was sent those two hands, both fine. A language model knows how
  many hands a person has ("Vision Language Models are Biased"); a detector
  does not. `agent/hand_count.py` runs MediaPipe's HandLandmarker on the CPU in
  a process of its own (0.4-0.8 s, nothing on the card, and a native crash
  cannot take the Hub down), and `media_check.count_hands` returns each hand
  once: the detector can give a hand twice, the same side and a shared box,
  while the overlapping hands of a grip are a left and a right
  (`distinct_hands`). More than two hands for each figure the model counted
  is a serious mistake (`judge_count`), unless the prompt has a mirror or a
  reflection in it. Its boxes replace the model's for the close look. No
  model file, a crash or a hang: None, and the check goes on as before. On the
  26 pictures of his that had reached here: one with no hand found, six with one,
  seventeen with two, and two with three - exactly the two that have a third
  hand. So it finds that and no more: it says nothing about fingers, and a
  hand it misses is not counted. 0.80.6, chat 299: on the whole picture it
  found one hand of three (arms crossed, a third hand on a thigh), and Gemma 4
  counted three, the other way round from chat 298, so neither is enough
  alone. `hand_count.py` now also looks at four overlapping parts (`PARTS`)
  and adds a hand where nothing has been found yet and two parts agree
  (`merged`): one part alone took a shoulder in chat 292 for a hand. On the 35
  different pictures that had reached here, counted the way the Hub counts:
  none on 2, one on 7, two on 23, three on 3, and those are the three with a
  third hand. A hand in a corner lies in one part only, so it still has to be
  found on the whole picture. In the image: `pip install --no-deps
  mediapipe` (OpenCV and matplotlib are only for its drawing helpers, and
  hand_count.py stubs them), its two dependencies in requirements.txt, libegl1
  and libgles2, which its library links to, and hand_landmarker.task at a
  fixed version, checked by sha256.
- **A task's post is never held back by the check** (0.80.1). Chat 292's three
  tries were all flagged, the result said to "offer to make it again", and
  the persona did - to nobody, so no post came. In a task's chat
  (`media_check.in_task`) the result now says to hand the post in as it is
  (`IN_TASK`), with or without a check; the owner reviews every post anyway.
  What the check still finds goes through the turn's `ctx.state` to
  post_draft and stays on the post (`check`), and its card says so.
- **A task writes each picture prompt anew** (0.80.2). Søren: "her torso just
  looms up from the bed". Gemma 4 copies the last prompt in a chat rather than
  read what it is told: chat 292 has 14 near-identical prompts in a row, and
  chat 288's newest still ended "1024x1280 portrait." on 0.80.1, with "never
  write a size in the prompt" in both the system prompt and the tool. So
  `context.to_model_messages(task=True)` (a chat with `persona_task`) replaces
  the `prompt` of image_generate, image_edit and video_generate calls from
  earlier runs with `PROMPT_LEFT_OUT`; the calls stay, so the pairs stay whole
  and the save_as names show, and post_draft keeps its text, which is what
  "say something new" needs. A model that copies the placeholder gets an
  error. The export's context.json shows the same. An ordinary chat keeps
  its prompts: there "the same again but in blue" must work.
- **Legs** (0.80.2). The first prompts of chat 292 said "one leg exposed", "a hint
  of her leg", and those pictures have legs. From run 9 they said only
  "collarbones and cleavage": an upright torso on a flat duvet, at klein 9B base
  ×0.6 and ×1.1 and at 9B (U) ×0.7, so neither the model nor the strength
  decides it, and the prompt's "lying" was not drawn. 4:5 shows more of the
  flat duvet than a square did. `POSES` now asks where the legs are, in bed
  too, and `images._with_legs` adds "The shape of the hips and legs shows
  clearly under the duvet." to a picture of the persona under a cover (`COVERED`)
  whose prompt names no legs, knees, thighs, feet or hips (`LEGS`) - a model
  cannot be relied on to read. The check's list has "a body that ends too soon".
- **What a post may not show** (0.80.3). Søren: nipples through the fabric, off
  centre. His task says "no nipples", Instagram takes none, and a picture
  model reads no "no": all 14 of chat 292's prompts since he wrote that held
  the word ("ensuring no nipples are visible"), and none of its 22 used
  `negative`. Where they sit cannot be asked of a model; that they do not
  show can. So a task's picture (`images._task`, not a chat) loses the clause
  that names them (`KEEP_OUT`, `_kept_out`) and always has `POST_NEGATIVE`
  after the model's own negative. klein 9B base honours it at CFG 5; at CFG 1
  the distilled models ignore a negative, so there only the word goes.
  `POSES` tells the persona that words after no get drawn too.
- **A picture with room for its hands** (0.80.0). `image_generate` takes the
  size from the call, else from the very end of the prompt (`WRITTEN_SIZE`;
  chat 288's Gemma 4 ended its prompts "... high quality. 1024x1280
  portrait." and gave no size, so its pictures were 1024x1024 and the words
  went to the picture model), else a post's shape in a task's chat (4:5,
  `POST_SIZE`) and 1024x1024 elsewhere. On FLUX.2 klein a picture of the
  persona itself (`me: true`) or any picture of a task is then made at about
  2 MP in that shape (`PEOPLE_PIXELS`, 1280x1600): a hand gets twice the
  latents, for twice the time, which nobody waits for in a task. klein goes
  to 4 MP; other families keep the size asked for (SDXL has a size of its
  own). The persona's description of `image_generate` had dropped the
  families' hint about hands: it now says to give what each hand does and
  that simple poses come out best (`POSES`). Instagram takes up to 1440 wide.
  The Strength field says 0.5-0.8 is usually enough; above 1 it warns
  (notes on klein on the web put the sweet spot at 0.4-0.75 and say coherence
  goes above 1; chat 288's worst hand was at ×1.1).
- **The seeds under a picture** (0.78.0, Søren: "where are no seed
  information" - only the call's result had them, behind the step's arrow).
  `display.made_with.seeds`: the seeds of the pictures shown (after any new
  tries); the line under them ends "· seed N", calls with the same model and
  LoRAs on one line with all their seeds.

### Sound (0.13.0)

The sound tools make audio files in the working folder, and the card under the
answer plays them (`backend/app/audio/`, `backend/app/agent/tools/audio.py`):
speech, music and sound effects below, and since 0.18.0 remakes, stems and
other voices ("Voices and remakes").
A tool is offered only when a model for it is downloaded, never in subagents;
its description is built per turn from the downloaded models (voices, languages,
routing), and the system prompt says what each costs.

- **Speech (`speech_generate`)** runs on the CPU in the `speech` container
  (`services/speech/server.py`): Resemble AI's Chatterbox at a pinned commit on
  CPU PyTorch 2.11, an aiohttp server on the `core` network. It never asks the
  queue, like the CPU embedding models: the chat model stays loaded with its
  prompt cache, and a sentence costs seconds instead of two model swaps.
  - **Models.** Røst v3 Turbo (CoRal, 350M, Danish; reads English with a
    heavy accent, and the result says so; voice clips over five seconds),
    Røst v3 (0.5B, rated more natural by CoRal's listeners, about 1.5 times
    slower on the VM's CPU), Chatterbox Multilingual V3 (23 languages, a
    built-in voice, expressiveness; its Danish has an English accent in every
    sample heard - a limit of the model, not a setting: its tokenizer has
    Danish and æ/ø/å). Røst v3 and Chatterbox Multilingual V3 share S3Gen and
    the voice encoder (only T3 differs); Turbo has its own two-step S3Gen. In
    the listening test on the VM (0.13.2) Røst v3 Turbo sounded best, so it
    comes first in the catalog.
  - **Which model.** The one named in the call; otherwise Settings → Assistant
    → Sound: the voice model for Danish, or the one for other languages -
    unless that one does not speak the language and another downloaded model
    does. Empty settings mean the first downloaded in catalog order - for
    Danish, Røst v3 Turbo when it is there.
  - **Voices.** A model's own (Mic and Nic, described as male and female from
    the samples' median pitch; Chatterbox's `default`), or a clip in the
    working folder (5-20 s of one person). ffmpeg converts a clip in the
    sandbox - confined to the turn in a person's chat - to a 24 kHz mono WAV
    (its first 30 s, local files only), so no media library parses users'
    files in the Hub or the speech service. Both read WAVs with the same small
    reader (`wavfile.py`, `parse_wav`: PCM of 8-32 bits and 32/64-bit float -
    the Røst samples are float).
  - **How it speaks.** The text is cut into pieces of at most 260 characters at
    sentence ends (then commas, then words); each is spoken with the same voice
    and seed + its number, trimmed at -45 dB, and the pieces are joined with
    0.15 s pauses (0.45 s between paragraphs) and encoded once (MP3 96 kb/s,
    Opus 48 kb/s, FLAC or WAV). A ceiling of three speech tokens per character
    (at most 1000) stops a model that loses its place. As upstream does, the
    500M models' last token is dropped (emitted just before the end with weak
    attention, it decodes to about 40 ms of noise). Sampling as each model's
    makers set it: CoRal's for Røst (repetition penalty 2.0), Resemble's for
    Chatterbox (1.2). Expressiveness sets Chatterbox's exaggeration, with
    guidance 0.3 from 0.65 up (its own advice). Chatterbox's Perth watermark
    stays in.
  - **The service.** One request at a time; the progress per piece streams
    back as NDJSON (the tool row shows it), and a Hub that goes away stops the
    work after the piece in hand. At most two models in memory, the least
    recently used dropped first and its memory handed back (`malloc_trim`); all
    dropped after 15 idle minutes. A clip's voice prompt waits for the next
    request only when the Hub asks (`cache_voice`): for the owner, never in a
    person's chat. 6,000 characters per call. The `done` event says where the
    time went - T3's tokens and seconds, the decoder's seconds - and how many
    pieces ran to the token ceiling instead of stopping by themselves; the
    result then says the end may be noise and another seed usually helps.
  - **Speed: full weights only** (0.13.4). On VM 222 (Ryzen 9 5950X, AVX2,
    10 threads) Røst v3 takes about 20 s for 3.4 s of speech, a real-time
    factor of 6: T3 (one token at a time, 6.4 a second) 14 s, the ten-step
    decoder 5 s; Røst v3 Turbo about 3.9. 0.13.1-0.13.3 offered a Speech speed
    setting: 8-bit weights for T3 (dynamic quantisation, a scale per output
    channel) made it 2.3-2.5x quicker, and Turbo's distilled two-step decoder
    could serve the 500M models. The listening tests rejected it: with every
    layer in 8 bits Turbo skipped a word and Røst v3 slurred its first word,
    and with only the MLP layers in 8 bits (attention full) Turbo still said
    wrong words. Wrong words make speech useless, so the setting is gone and
    every model runs with its full weights and its own decoder. Also tried and
    not worth it on this CPU: bf16 (slower without native bf16), torch's int8
    weight-only matmul (4x slower than float), fewer threads for T3 (as fast
    on 5 as on 10 - memory, not cores, limits it - but no quicker). Running
    one piece's decoder while T3 makes the next could save perhaps 15-20 % on
    longer texts; not built, because both would draw from torch's global
    random generator and a seed would no longer repeat. Faster with full
    quality means the card - a model swap per request, or a speech model
    beside a small chat model, which the scheduler cannot do yet.
    `selftest --speech` speaks the same sentence and seed with each voice
    model, and Settings → Assistant → Sound plays the samples with what each
    cost, to choose by ear. Speech that would clip is turned down as a whole.
  - **The listening check** (0.118.0). Røst v3 Turbo now and then stops a
    sentence early - Søren's "Hvor er mon Alberte og Johanne?" came out
    "Hvor mon Alberth og Joh" - and has no alignment analyser to stop it (the
    service's chatterbox commit predates 0.1.7's, which failed on texts of a
    word or two; Turbo has none upstream). So the service hears each piece
    back with Danish speech recognition (CoRal's Røst v3 wav2vec2 315M, the
    catalog's `roest-v3-check`, ability `listen`: a model, not a voice) and
    says it again with another seed when it sounds cut short, up to three
    takes, the best kept. Recognition mangles names and joins words, so the
    comparison is on letters only: `whole`, difflib's ratio, at least 0.7,
    and `tail`, the share of the last word's letters heard in order, at least
    0.8 (a last word of one or two letters counts with the one before) - or
    0.5 when the very end was heard (at most one letter after the last one
    matched), because the recognition drops or changes a letter inside a
    word said whole: "hjanne" or "Janne" for "Johanne" (0.71), "har" for
    "her" (0.67). 0.118.0 had only the 0.8 and said such lines three times
    for nothing (0.118.1). Measured on 23 takes: the cuts fail ("... og i":
    tail 0.0; "... og joh": 0.43 with 4 letters missing; a stray letter
    after "jo" too), every good take passes, though "Alberte" is heard as
    "al berte" and "skoven" as "skoren". The first take keeps
    the seed it had before the check (`seed + piece`), so a seed still
    repeats; the others take `seed + piece + attempt × 10007`. The Hub sends
    the check for Danish whenever the model is downloaded - there is no
    switch: a cut sentence is never what anyone wants, and it costs about
    half a second a sentence on two cores when the take is fine. A check
    model that cannot load or listen costs the check, not the speech (the
    result says so). Other languages are not checked: no recognition model
    for them in the catalog.
  - **VoxCPM2** (0.119.0). Søren wanted to choose gender, age and mood per
    voice and line ("en der læser op", "glædelig jul sagt fra hjertet", "ked
    af det/glad"); Røst has two voices and no mood. OpenBMB's VoxCPM2 (2B,
    Apache 2.0, 30 languages with Danish) makes a voice from a description in
    parentheses before the text, or clones a clip, and takes a style either
    way. In the listening test (2026-12-04, five lines, first takes) he heard
    its Danish as Danish and English descriptions as the better ones; the
    recognition heard it more exactly than Røst v3 Turbo in four lines of
    five. The service's `voxcpm2` family: the folder is the model; it is
    built in bf16 (default dtype) and filled weight by weight from the
    safetensors - the package's loader builds it in float32 first, about
    9 GB for a moment - with the KV caches at 2048 positions and the VAE
    decoding patch by patch (streaming); 5.5 GB held, 5.9-6.5 GB at the
    peak (a clip's encoding), so it takes every model slot. Its 48 kHz is
    resampled to the service's 24 kHz and gets Perth's watermark like the
    others. A description gives a new voice each time, by design, so a
    request's later pieces clone its first ones (a reference that grows to
    10 s; continuing from the piece instead read the description aloud),
    and anything that must keep a voice - a character - makes it once and
    keeps the file. `describe` and `style` are the tool's words for it; a
    description to another model is refused, a style left out with a note.
    `SPEECH_VOXCPM_DTYPE=float32` is there for CPUs where bf16 is slow (no
    native bf16: Zen 3), at about 10.5 GB.
  - **A shot's sound is on its tab** (0.122.0; 0.121.0 tried a tab of its
    own). Søren, 0.121.0: "Jeg skal bruge flere instruktioner på skærmen
    angående hvordan jeg laver lyden ... Lav sound sektionen større, og lav
    det bedre." 0.121.0 gathered an episode's sound in a tab The sound
    beside the shots; he turned it down: "I need everything that has to do
    with shot 1 to be under Shot one ! ... Remove that sounds tab, and move
    the advanced sound selection into the shots tabs." So a shot's tab holds
    all of that shot, and its sound is a full-width section at the bottom
    (`ShotSound`), in the order it is made, each part ticking when done:
    1 Voices - the voices of who speaks in this shot (`VoiceRow`/
    `NarratorVoice` in `compact` form; a voice still belongs to the series,
    and Cast and Look show the same), 2 Lines - who says what, the moods,
    Speak the lines, the takes (`LineRow`), 3 Effect - what is heard and
    `EffectRow`. The Lines and Sound fields left the card's left column for
    it. A shot's Speak sends `missing: true`: only its lines not spoken or
    made before a change (`make_voices`), so pressing it again does not
    throw away good takes - Again on a line is for that. The Sound step card
    keeps the episode-wide buttons (all lines, all effects, the theme), like
    the other steps' "Make the missing"; the theme belongs to the series,
    on Look.
  - **Produce Now** (0.123.0). Søren: "Action knapperne der får huben til
    at arbejde skal have samme logo og text. 'Produce Now'. Det gælder over
    det hele." - and then: "Lav status neden under knappen for den funktion
    der er igang. (Og gør knappen grå når den er i gang i den sektion)".
    Every button that sets the Hub to work producing something is one
    component, `ProduceButton` (components/ui.tsx): the Hub's logo (`Logo`,
    its lamp lit while the button can be pressed, grey while it cannot), the
    words "Produce Now", a green edge; `what` says what it makes (hover and
    screen reader), `reason` why it is grey, `confirmText` a second press
    for one that replaces work. In Movies: a set's or a sheet's pictures, a
    voice from words, the theme, the six steps (storyboard, the missing
    keyframes, the missing clips, the preview, the sound, the cut), a shot's
    pictures, clip, lines, each line, its effect; Characters: the anchor's
    four, the 24 (and each one), training; Personas: portraits, a post now,
    another post; LoRA training: captions, the training. Not: chat (send,
    send again), checks and tests (Check them, Run test), running code,
    downloads, and decisions (Keep, Approve, Choose, Tonight, Decline,
    Stop). Where two would stand side by side doing different things, the
    one that throws work away keeps its words (Start over, Rewrite all).
    The episode's Sound step has one Produce Now for the lines, the effects
    and the theme together - whatever of it can start - so no step has
    two. Right under each button is what it set going (`Status` in
    MoviesView: the job's lamp, how far, Stop; amber "Waiting its turn -
    now: ..." while the section waits behind another), else why it is grey,
    else how the last one ended; the button is grey meanwhile. The list of
    jobs under the six steps is gone: each is under its step's button.
    0.123.1, Søren: "Hvorfor er der 2 produce now knapper i den her
    sektion?" - a shot's Lines had one for its lines not spoken yet and one
    on each line. One Produce Now to a thing: the line's own stays (a shot
    has a few lines; step 5 speaks all of the episode's at once), its status
    in its row; why they are all grey is said once above them. The API's
    `missing` (0.122.0) stays, unused by the page.
  - **The cut's settings and the film** (0.124.0). Søren: "Jeg syntes ikke
    volume kontrollen virker. (0.1) Osv..." The mix was measured first: a
    tone for each part, cut at 1/1/1 and 1/0.2/0.1 with the sandbox's ffmpeg
    (6.1.1, Ubuntu 24.04) - the effect 14.0 dB lower, the theme 20.1 dB, the
    speech the same (`test_the_volumes_reach_the_mix`). What failed him was
    the page: the settings are on The cut tab under the film, the film there
    is the one made before them, and the cut's button was up in step 6. So
    the tab has its own Produce Now under the settings, with its status; the
    film keeps the settings it was made with (`final["cut"]`) and, when they
    differ, says which (`CUT_NAMES`, in the page's order: "its settings
    changed (on screen and theme volume)"), before the stamp's general
    "the episode has changed since".
  - **An episode exported for troubleshooting** (0.124.0). Søren, about a
    talking shot whose lips seemed slow: "Måske du kan lave en export til
    troubleshooting, ligesom i chats.. så kan jeg sende den til dig".
    `GET /hub/api/movies/{sid}/episodes/{eid}/export` (movies/export.py), as
    the chat's: episode.json (the series as stored with this episode only,
    the page's view - states, reasons, jobs, errors - `env`, the picture,
    video and sound settings: no keys or tokens live there), cut.json (the
    timeline, the overlays, ffmpeg's command as made now), talking.json (each
    talking shot's voice lines, the command that joins them, the S2V frames
    and chunks, and the graph as `wan_s2v` builds it now with the clip's seed
    and size), logs/comfyui.txt (its last 3000 lines), files/. The media in
    order of what tells most - the lines' takes, the talking clips, the other
    clips, the film, the keyframes, the effects, the theme, the voices, the
    preview, earlier takes - until about 28 MB (one upload to a chat);
    `full=1` to 400 MB; the rest listed as left out, with why.
  - **Talking shots: what the export showed** (0.125.0). Søren: "den scene
    hvor læberne skulle følge talen, der virker det som om at læberne
    snakker meget langsomt", and his export of "Jule nissens hilsen": shot
    3, 5 s, one line of 17 syllables (2.78 s, 0.3 s in), Wan 2.2 S2V at
    fast (4 steps, cfg 1, the lightx2v T2V LoRA), 78 frames at 16 fps.
    Measured on its frames: the mouth opens about three times in the whole
    clip, once before the line starts. Three causes, each dealt with:
    (1) the speed LoRA - ComfyUI's S2V guide says it is not trained for S2V
    (many keys do not match) and that motion and picture suffer noticeably
    with it; so the talking shots have their own quality (`talk_quality`,
    "" = as `quality`; in the clip stamp of talking shots only, so the
    others do not go out of date); (2) the shot was written against
    talking - the picture "from the side ... his mouth closed", the motion
    "reading the scroll" - and the model follows the words too; so
    `talk_prompt` adds "<name> is talking, the mouth moving clearly with
    every word" (not in the stamp: the Hub's words, not the owner's) and
    TALK_RULE asks for the face towards the camera, never "mouth closed";
    (3) a bug: with one line (no amix) adelay's silence had no timestamp and
    atrim cut the voice's first 0.17 s - the model got the line 0.17 s
    early, 4.828 s for a 5 s shot; `asetpts=N/SR/TB` after adelay
    (`test_the_voice_track_keeps_its_start`). The cut itself was measured
    right (its lines and effects land within 10 ms) and is unchanged.
  - **New pictures replace the ones not chosen** (0.126.0). Søren: "Når jeg
    beder den om at producere nye keyshots, så skal den slette de andre i
    listen.(Lad den der er valgt blive). Og den skal vise dem som
    landscape, portrait eller square, alt efter hvad indstillingen er for
    videoen." Before, new pictures were put in front and the list kept the
    newest twelve - his shot had a grid of thirteen. Now `_replace` (a
    shot's keyframes, a sheet, a set): the new ones, then the chosen one;
    the others leave the list when the new ones are stored, and `_tidy`
    deletes their files as the series is saved. Not when asked: pictures
    that fail leave the list as it was. The new first, as before - the page
    reads the newest's LoRA notes from `variants[0]`. The theme's versions
    keep their twelve (not pictures; not asked). The grid (`Pictures`,
    `.mv-pics.fmt-<format>`) shows each picture whole in the series' format,
    16:9, 9:16 or 1:1, as many to a row as fit (two landscape on a phone);
    Characters and Personas keep their square grids.
  - **A character's voice is the character's** (0.127.0). Søren: "Definition
    af stemmen på en karakter skal ligge her. Man skal kunne uploade sin
    egen, som den så kan gemme og bruge. (Det samme som er i shot). Mood og
    stemning osv skal stadig være i shot, men karakterens generelle stemme
    skal kunne gemmes/genereres her." Asked, he chose: a series cannot give
    a character another voice; cast members of one series only keep their
    voices in the series; no voices moved over - start afresh; a shared
    character's voice goes with it, a real one too. So a character keeps
    `voice_words`, `voice_clip` (voice/<hex>.wav in its folder),
    `voice_clip_seconds`, `voice_made` ("" for a real voice);
    `Characters.make_voice` (VoxCPM2, the sample in Danish, job "voice") and
    `set_voice_clip` (audio/clips.py in the sandbox, as a series' own). Every
    speech model on the Hub speaks in a clip's voice (Røst and Chatterbox
    clone, VoxCPM2 too), so a voice is a clip. A series' `load` puts it on
    the cast member as `character_voice`, as it does the looks and LoRA;
    `voice_of` gives ("character", "<id>/<file>") - the file's name changes
    with each voice, so the lines' stamps do - or the model's own until it
    has one (VoxCPM2: its lines wait, "give Nisse a voice first (on its page
    under Characters)"); `_voices` reads the clip from the library. A
    series' own voice fields stay as they were but are not used while the
    member is a character's, and a voice change for it is refused; letting
    go of the character, or its deletion, copies its voice into the series
    as the member's own (`_own_voice`). Expression (Chatterbox, Røst) stays
    the series'. The page: `VoiceSection` (Characters), `CharacterVoice`
    (a series: the voice, its play button and a link to the page).
    0.127.1, Søren: "Hvad med hvilket sprog der skal tales?" The language a
    line is spoken in stays the series' (Look) - one voice speaks Danish in
    a Danish series and English in an English one; what the character keeps
    is the language its voice is made in, its accent (`voice_language`, the
    languages `VOICE_SAMPLE` has: Danish, English; Danish unless chosen),
    and the one it was made in (`voice_made_in`).
  - **One character without a LoRA is combined** (0.128.0). Søren, with
    an export: "Jeg syntes ikke den brugte den nisse jeg havde castet?"
    Auto combined only shots with two or more characters; a shot of one
    got its LoRA - and with none, nothing of the character but the words:
    his young nisse came out old and bearded in every shot (the name
    "Gammel nisse", the writer's "a tiny gnome ... beard textures"). Now
    `method_of`: Auto combines a lone character without a LoRA whose sheet
    is made - from its sheet and the set's picture, as a group shot; with a
    LoRA, a new picture with it as before; no sheet yet, a new picture. The
    method is in the keyframe's stamp, so shots made before are "before a
    change". The view says what Auto means for each shot (`method_auto`).
    The storyboard's picture rule: the characters by their names, never
    how they look - that comes from the cast's pictures. Beside it:
    `talk_state` "silent" - a shot that is not a talking shot, with a line
    of someone in the picture, while a speech-to-video model is there: the
    page says their lips will not move (his shots 1-2). The listening check
    (`letters`, the speech service) spells digits out in Danish
    (`da_number`, up to 999 999) before it compares: Røst's recogniser
    writes "20" for "tyve", and his line was spoken three times for it. The
    export carries the sheets and set pictures of those in its shots.
  - **Pictures of one's own** (0.129.0). Søren, on a character's anchor:
    "Hvis nu jeg har et par halvdårlige billeder af en person/dyr/nisse jeg
    gerne vil bruge i den her sammenhæng.. Er det så muligt? Altså at vælge
    mere end et billede [fra] computeren?" - and on a series' Sets: "Jeg
    skal også kunne indsætte billeder her. altså et billede pr sæt". A
    character keeps up to `OWN_MAX` (4) pictures of its owner's own (`own`:
    pics/own-<hex>.png, each with its `photo` flag), read by `own_picture`
    (common.py: upright as EXIF says, at most 1536 a side - shared with the
    sets). One is used as it is (`pick_anchor` takes a candidate or one of
    one's own); or casting makes the four from them all: a change of every
    one (`own_prompt`: "Pictures 1, 2 and 3 show the same figure ... Make
    one new, clear and sharp picture of exactly this figure", the style
    kept - a photo stays a photo), upright at CAST_SIZE. With pictures of
    one's own the words are not needed. A photo of a real person makes the
    character private, and the pictures made from it carry `photo`, so an
    anchor chosen among them does too. Only those who may change the
    character see its own pictures. A set takes one picture of one's own
    (`own_set_picture`): first among its variants and chosen, stamp `OWN`,
    so its words never make it "before a change"; a new one takes the
    place of the one before; `_replace` (Produce Now) keeps it. The change
    (`ImagePipeline.edit`) got `size`: klein's latent and scheduler (or
    Qwen's empty latent) at that size, not fitted to the first picture -
    the casting's anchors upright, and Movies' combined keyframes in the
    series' format whatever comes first (before, a combined shot without a
    set picture came out in the shape of the first sheet - a character's
    portrait anchor in a landscape series).
  - **A talking shot stays in one place** (0.129.1). Søren's export of
    "Nisserier" (one shot: "Nissen går stille hen over gulvet, som om
    ingen må se ham", a whispered line): the writer made it a wide talking
    shot, as TALK_RULE said for anyone who speaks in the picture. Three
    takes of Wan 2.2 S2V (Fast), each with "moves across the floor" in its
    words: the nisse walked on the spot twice and crawled in place once,
    his face a few pixels in 624x624. TALK_RULE now says a talking shot is
    close or medium and keeps its speaker in one place; someone who walks
    or moves far while speaking, or is small in a wide shot, is not in one
    (the line is heard over the clip) - and `TALKING` says the same in the
    answer's field. The "silent" note (0.128.0) said to tick Talking shot,
    in warning colours - it could have led to such a shot; now it is faint
    and says what a talking shot costs.
  - **Pinned images** (0.120.1). The Hub image installs
    `backend/requirements.lock`, every package at the version the tests ran
    with (`requirements.txt` names the direct ones; the lock is made from it
    with `uv pip compile`, its command at its top); the speech image's
    requirements.txt lists its packages' dependencies too. 0.120.0's rebuild
    took opentelemetry-api 1.46.0, released hours before, whose
    `get_logger` takes no positional arguments, and FastAPI 0.159.1's
    built-in telemetry - on by default - calls it with three on every
    request: every request failed with a TypeError and the update was
    undone. FastAPI's telemetry is off too (`TELEMETRY_OFF`).
  - **Movies' voices from words** (0.120.0). A series may name its own voice
    model (`style.speech_model`, "" Settings' choice; part of every line's
    stamp as before). With one that designs (VoxCPM2), a character's
    `voice_words` - or the narrator's `narrator_words` - is made once into a
    ten-second sample in the series' language (`VOICE_SAMPLE`, job
    `voice:<id>`), kept as the voice's clip (`voice = "clip"`, `voice_made`
    the words), so every line is cloned from the same voice: VoxCPM2 would
    make a new voice for each line from the words. Speaking a line whose
    speaker has no clip is refused with whose voice to make. Each line may
    have a `mood`, sent as the style (with a clip, VoxCPM2's style is only
    how it is said); it is part of the line's stamp only when the model
    designs and the mood is there, so takes made before moods stay fresh and
    a Røst series ignores them. The writer is asked for a mood on each line
    (and the schema requires it) when the model designs.
- **Music (`music_generate`)**: ACE-Step 1.5 in ComfyUI's native nodes, as in
  the official template: `UNETLoader`, `DualCLIPLoader` (type `ace`: the 0.6B
  encoder and the planner), `TextEncodeAceStepAudio1.5` (style, lyrics with
  section tags, BPM, key, time signature, language, length, seed),
  `EmptyAceStep1.5LatentAudio`, AuraFlow sampling with shift 3, 8 euler steps
  at cfg 1, `VAEDecodeAudio`, `SaveAudioAdvanced` (MP3 V0, FLAC or Opus
  128 kb/s). 10-300 s; no lyrics means an instrumental; English is strongest.
- **Sound effects (`sound_generate`)**: Stable Audio 3 Medium with its
  T5Gemma encoder: the prompt gets the tag the model was trained with
  (`TrackType: SFX`, `Instrument` or `Music, VocalType: Instrumental`, by
  `kind`), a BPM for loops and music, and the length; 8 lcm steps at cfg 1;
  0.5-380 s.
- **On the card**, music and sound effects go the way pictures do: the turn's
  lease switches to `comfy` (or the pipeline takes its own `audio` job), the
  graph is checked against `/object_info`, `run_job(kind="audio")` takes the
  file from the job's history, and in a person's chat ComfyUI's copy and
  history entry are deleted after the job. The sampler's steps and the
  planner's tokens show as progress in the tool row (at most twice a second).
  ComfyUI runs with `--disable-metadata` (0.13.5): otherwise every picture
  and sound file carries the prompt and the whole graph inside (an MP3 as a
  tag, which ffmpeg copies into anything mixed from it).
- **One piece of music per call** (0.13.5). In the first real music chat
  (chat 15) a small model made a "guitar solo" with `sound_generate` and a
  band with `music_generate` and mixed them: two pieces with their own key,
  tempo and beat. The system prompt and both tool texts now say that one
  `music_generate` call makes the whole arrangement (a solo goes in its
  prompt) and that music made separately never fits together; mixing speech
  or an effect over music does, and the system prompt carries an ffmpeg
  command that works (labelled filter output - the small model failed three
  times on an unlabelled one and handed over). Keep the parts of a mix, so
  it can be changed. In the sandbox, `ffmpeg` and `ffprobe` are wrappers
  that add `-hide_banner`: the banner is 2 KB of build flags on every call,
  in front of what went wrong.
- **Files.** Named from the text (`tredive-sekunder-tilbage.mp3`, then
  `-2`, ...), in a project under `audio/`. `save_as` may name a file (a path
  in the folder or a sandbox path) or a folder. In a person's chat a file must
  fit the 100 MB a device turn sends back (25 MB before 0.38.0): a FLAC over 120 s is refused before
  the card works on it, and a result too big says so.

### Voices and remakes (0.18.0)

Søren asked for a voice from a short clip of someone talking or singing - in
a song or a clip - and for a song made to sound like a clip of another song
(its audience if live, feel, reverb), re-made in its style. Three tools and one
option, all on the card through ComfyUI and the queue, with four nodes of the
Hub's own (`services/comfyui/nodes/slq_audio`, installed by the ComfyUI image):

- **A song with a clip's sound** (`music_generate` with `reference`).
  ACE-Step 1.5 has a timbre encoder for a reference recording, apart from the
  source it covers. ComfyUI v0.42.3's `ReferenceTimbreAudio` gives the model
  one latent for both: the reference is heard and also becomes the structure
  (cover mode) - for a short clip under a new song, the song would follow the
  clip for its length and silence after it. `SLQAceStepReference` patches the
  model (a `model_function_wrapper`, per graph): the clip, VAE-encoded and cut
  to 750 frames (30 s), reaches only the timbre encoder (`refer_audio`), while
  the planner's audio codes stay the structure. Honest limit: ACE-Step learnt
  the reference from other parts of the same song, so a clip steers the sound
  - instruments, production, a singer's timbre - and does not clone a
  person's voice; the tool says so and points to `voice_convert`.
- **A remake** (`music_remake`). The song (at most 5 minutes) is VAE-encoded
  once and used twice: `SLQAceStepReference` turns it into ACE-Step's own
  semantic codes (5 a second, the model's tokenizer) - the melody, rhythm and
  structure - with `is_covers`, and a style clip as the timbre; the sampler
  starts from noise (`keep` 0) or from the song itself (`keep` up to 0.9,
  denoise 1 − keep: more of the recording survives, less of the new style).
  `SLQAceStepEncode` is the text encoder without the planner (the codes come
  from the song) and leaves an unknown bpm, key or time signature as `N/A`
  instead of guessing. The model hears the clip, the assistant does not: the
  prompt describes what the user says it sounds like. Without lyrics the
  words are not kept, and the result says so. The codes: the tokenizer's FSQ
  index is a sum of digits times up to 12,800, and in bfloat16 (8 significant
  bits) it lands on the wrong code or past the codebook's end - measured with
  the real tokenizer code: 0 % of bf16 indices matched float32, the largest
  past 64,000. ComfyUI's own cover mode uses the quantized values, never the
  index, so it does not meet this; the node runs the FSQ step in float32
  (100 % equal to the tokenizer's float32 output).
  **0.20.2 (chat 24, measured):** the first remake on the card - keep 0, no
  style clip, "a live concert with a cheering audience and a big hall" - came
  back in another key (D major → E major) and tempo (about 112 → 152 BPM),
  its chroma no closer to the song's at the same moment than at a random
  offset of 20-60 s, its loudness flat where the song has a quiet intro and a
  drop: a new song of the same length and lyrics. With no clip the timbre
  encoder had heard silence. Since then, without a clip the song's own sound
  is the timbre - 10 s of its start, middle and end, joined (ComfyUI's
  `TrimAudioDuration` and `AudioConcat`), as ACE-Step's own pipeline prepares
  a reference; keep defaults to 0.5; and `SLQAceStepReference` works out the
  song's codes when it runs (the model loaded for it) and checks them against
  ACE-Step's own tokenizer path - the share of 5-a-second steps whose decoded
  vectors agree (cosine > 0.99) - which the tool's result reports, with a
  warning the user hears under 90 % (stand-ins: 100 % in float32 and in
  bfloat16). For the same recording only live, the tool's description gives
  effects that keep it exactly: a hall (convolution with a decaying pink-noise
  impulse response; `afir` normalises it to its peak, so it needs `wet=10` and
  `volume=2` to sit about 5 dB under the song) and a crowd from
  `sound_generate`, mixed under with ffmpeg.
  **0.27.1 (chat 76, measured):** "the same song, rock instead of pop, the
  voices as they are" - four remakes of a 214-s pop song (ACE-Step 1.5 XL
  Turbo, its own sound, codes 83-84 % in agreement). Keep 0.75 and 0.85: the
  mel spectra 0.97-0.976 alike (cosine, frame by frame) and the onsets locked
  to the song's (correlation 0.66-0.68 at a 0-s lag, in every 30-s window) -
  the user heard the original. Keep 0.45 and 0.5: onsets uncorrelated
  (0.02-0.05), another tempo - "the rhythm was way off". Between them (0.6,
  0.7) nothing was tried. A remake plays the whole recording again, voices
  too, so "keep the voices" cannot be had from it; the tool's description now
  says so, with what was measured, and gives the way that keeps the singing
  exactly: `audio_separate`, a remake of the accompaniment alone, and the
  original vocals laid over it with ffmpeg (`MIX_RECIPE`: `amix` without
  normalising, a limiter; stems and remakes keep the song's length). The
  model had also described guitars it could not hear: every sound tool's
  result now says it cannot hear the file. A sound input given by an
  attachment's name is found in `.hub/attachments/`, and keep is written as
  given (0.75 was shown as 0.8).
  **0.28.0 (chat 76 again, measured):** Søren tried the stems way, keep 0.7
  and 0.6, still on 0.26.0. The model mixed the vocals at 0.3 and let `amix`
  halve both: 11 dB under the new band where they sing (in the song they are
  level with it, -0.4 dB). The new band was in time - 98-100 % of its beats
  within 70 ms of the accompaniment's, 97 BPM and F# minor like the song -
  but its long-term spectrum (1/3-octave bands) moved from the accompaniment's
  only 1.1-1.4 dB, as far as the 0.75 and 0.85 remakes ("a lot like" and
  "almost exactly like the original") moved from the song (0.45-0.5: 2.0-2.4
  dB). Over all six remakes of the song, 0.6-0.85 kept its tempo, key and
  beat and 0.4-0.5 lost all three (about 150 BPM against 97): keep alone does
  not give a new sound on the old beat. So `music_remake` takes `vocals: "original"`
  (offered when the separation model is downloaded): one graph separates the
  song, remakes only its accompaniment (lyrics `[Instrumental]`; the
  accompaniment's own sound unless a clip is given), adds the original vocals
  back with `AudioMerge` (unity gain; it divides by the peak only when the sum
  passes full scale) and saves the mix and the band alone - no ffmpeg written
  by the model (`MIX_RECIPE`, now with a level for the vocals, stays for
  changing the balance afterwards). Every remake graph ends in
  `SLQBeatCheck`: librosa's beat tracker on the song (its accompaniment, for
  a band) and on the result, the tempo from a line through the beats, the key
  from the CQT chroma (Krumhansl-Kessler profiles), and the share of the
  result's beats within 70 ms of the song's and the reverse (a double or half
  tempo on the same beat counts); 80 % or more follows, under chance plus 20
  points (at least 45 %) lost, between partly. The tool's result gives it as
  measured, not heard, with a warning to tell the user when the beat is lost.
  On chat 76's files: 91-100 % for the six in time, 24-25 % for the two that
  were not (chance 23 %). Keep defaults to 0.6. Two ways to move the sound
  further while the beat stays are described but not yet tried on the card:
  below 0.6 with the song's bpm and key as the beat check measured them
  (without them ACE-Step chose about 150 BPM, as in chat 24), and a reference
  clip in the new style.
- **Stems** (`audio_separate`): vocals and accompaniment, for karaoke,
  remixes, or one part alone. `SLQSeparateVocals` runs Kimberley Jensen's
  Mel-Band RoFormer vocal model (SDR 10.98 on MVSEP's multisong set, the one
  UVR and ComfyUI users use) with ZFTurbo's MSST code at a pinned commit:
  8-s chunks at 44.1 kHz stereo, overlap 2, linear fades, summed and divided
  by the windows (MSST's `demix`; with an identity model it gives back its
  input exactly at every length); the accompaniment is the mix minus the
  vocals. MSST's class has the same 684 tensors as Kim's original code, and
  gives the same output within 2·10⁻⁴ (MSST zeroes the DC bin). Up to 10
  minutes. MSST imports the model as `models.bs_roformer`, and ComfyUI's
  models folder would answer to `models`, so the node loads the two files under
  private module names (the one import line rewritten when loaded, checked to
  be there).
- **Another voice** (`voice_convert`): Seed-VC v1 - zero-shot, no training -
  in `SLQSeedVC`, a port of its `inference.py`. Singing uses the F0 model
  (44.1 kHz, `seed-uvit-whisper-base`, RMVPE for the melody), speech the
  22.05 kHz `whisper-small-wavenet` model; whisper-small hears the content,
  CAMPPlus (the weights in Seed-VC's repository) the speaker's style, BigVGAN
  makes the sound; chunks of 30 s of context with the reference as prompt,
  crossfaded over 16 frames, as upstream. Changes: no torchaudio (ComfyUI's
  image has none and no torchaudio exists for torch 2.14): ComfyUI's
  resampler and a port of TorchAudio's Kaldi filterbank (identical output on
  three lengths); the reference trimmed to its voiced parts, then 25 s (a
  clip of a song's separated vocals is half silence); an automatic pitch
  shift by whole octaves only (`auto_octave`: a man's song in a woman's voice
  goes up an octave and stays in the key of the music it goes back into),
  plus `pitch` in semitones; the output as loud as the source's vocals.
  With music (default for singing) the song and the voice clip are both
  separated first, the converted vocals added back onto the accompaniment
  (`AudioMerge`, normalised only if it would clip), and `vocals_only` saves
  them alone too. The node reports the shift and the voiced seconds it heard
  (JSON text in the job's history) and the result says them. A song in
  someone's voice is two steps: `music_generate`, then `voice_convert` -
  the system prompt says so. Only a voice the user has the right to use.
- **Inputs.** ffmpeg in the sandbox (confined in a person's chat; local files
  only) converts the user's file to 44.1 kHz stereo FLAC - the first 30 s of a
  clip, 5 minutes of a song to remake, 10 minutes to separate or convert -
  and ffprobe's length lets the result say "only the first 5:00 of the song
  (6:40) were used". The Hub reads only the FLAC's STREAMINFO block (its
  length); ComfyUI decodes it. The copies go to ComfyUI's input folder and
  are deleted after the job in every chat, the owner's too (a song is tens of
  MB); in a person's chat the outputs and history go as before.
- **Models.** `mel-band-roformer-vocals` (ability `separate`) and `seed-vc`
  (ability `voice`: both Seed-VC models, whisper-small's folder, the two
  BigVGAN folders, RMVPE) in the catalog, under ComfyUI's models folder; the
  configs come from the checkouts in the image (catalog `settings`). Their
  paths are the ones the projects' own code downloads; this session could not
  reach Hugging Face, so the sizes are estimates (progress only). The nodes
  take paths inside the models folder itself (`separation/...`, never outside
  it), not a loader's folder type.
- **The image.** `services/comfyui/Dockerfile` fetches Seed-VC
  (`SEEDVC_REF`) and MSST (`MSST_REF`) by commit, without history, installs
  librosa, munch, matplotlib, beartype and rotary-embedding-torch at the
  versions tested, and copies the node package. The heavy imports happen when
  a node runs, so a problem there fails that job with its reason instead of
  keeping ComfyUI from starting; a ComfyUI image older than the Hub is named
  as such ("update.sh rebuilds it"). The nodes load their models per job and
  hand the card back at the end (ComfyUI's own models are unloaded first).
- **Licences.** Seed-VC and ComfyUI are GPL-3.0, so the node package is
  GPL-3.0; it runs only inside the ComfyUI container, and the Hub talks to
  ComfyUI over HTTP. MSST is MIT; Kim's weights state no licence; ACE-Step is
  MIT; whisper-small and BigVGAN v2 are MIT; RMVPE is the file RVC's project distributes.
- **Checked here** (DESIGN §13, HISTORY): ComfyUI v0.42.3 on CPU with torch
  2.14.1 (conda-forge) and random-weight stand-ins built from the real
  architectures (a small ACE-Step 1.5 DiT, a full-size ACE 1.5 VAE, small
  RoFormer and Seed-VC parts, a random RMVPE): every new graph ran end to end
  with the files and durations it should, a 75-s conversion in four chunks
  included; and what reaches ACE-Step's forward in each mode (timbre only:
  the clip and the planner's codes; cover: the song's codes, `is_covers`, the
  clip). Not checked: anything with the real weights - the sound, the time
  and memory on the card.

### Talk (0.130.0)

Søren, 2026-12-05 20:40: "Haru 4B er det rigtigt at jeg kan snakke med en
model lige som den her nærmst live?" - in English only ("Nej jeg vil bare
snakke engelsk"), then "Vi kører med den klogeste løsning så", and of the
ways to talk "1 og 2": hands-free and push to talk; the chat's own model
now, a speech-to-speech model (Haru 4B) later, if it runs on his AMD card.

- **A cascade, not a speech-to-speech model.** The page hears, the chat's
  own model answers - with its tools, skills, memory and the chat's history
  - and the page says the answer. A speech-to-speech model (Haru 4B, Moshi)
  would be a second model on the card beside the chat model (the scheduler
  keeps one resident) and far weaker than Gemma 4 31B. The price is three
  steps of latency; each is measured and shown (Words back, answer begins,
  first sound).
- **Both on the CPU, in the speech service** (no GPU on purpose: the chat
  model keeps the card). The ear: **Moonshine Streaming** (Useful Sensors,
  MIT; Small 123M, Medium 245M; transformers 5.2's
  `MoonshineStreamingForConditionalGeneration`, a whole turn at a time,
  at most 6.5 tokens a second of audio). The voice: **Kyutai's Pocket TTS**
  (100M, English, 21 voices; MIT code, CC-BY 4.0 weights; the release without
  voice cloning - its voices are the states Kyutai saved, one
  `.safetensors` each, pinned to a revision in the catalog). The package is
  installed without its declared dependencies (its server, and numpy 2,
  which what the Hub uses does not need); it must not generate under
  `torch.inference_mode`. Measured in the sandbox on two threads of a
  2.3 GHz Xeon: Small hears 5 s in 0.9 s, Medium in 2.5 s; Pocket speaks
  2.9 s in 1.6 s.
- **Its own lane.** Talk has its own worker thread and its own models in the
  speech service (`Talk`): a turn waits only for the turn before it - not
  for a Danish read-aloud or a movie's line on the other worker. Both are
  freed with the others when idle.
- **A turn.** The browser's microphone (echo cancellation, noise
  suppression, auto gain) -> an AudioWorklet (a ScriptProcessor where it is
  refused), pulled by the speakers through a muted gain (a node nothing
  pulls is never run) -> a low-pass filter (63-tap Blackman windowed sinc,
  7 kHz) and linear interpolation to 16 kHz -> 20 ms frames. Hands-free: a
  frame is loud 12 dB over the room's noise floor; 80 ms of loud frames
  start a turn (with 0.4 s from before), 0.8 s of quiet ends it, under
  0.3 s of voice is a cough, 30 s at most. Push to talk: the frames while
  the button (or Space, outside a text field) is held. The turn goes as a
  16 kHz 16-bit WAV to `POST /hub/api/talk/hear`, and its words as the
  chat's next message with `spoken: true` and level Quick - no thinking
  first, it is waited for.
- **The answer is said as it streams.** `sayable()` leaves out fenced code;
  `sentences()` cuts whole sentences (not at "Dr.", "e.g." or an initial;
  not at a colon; a long one at a comma, else a space - the answer's first
  already past 100 characters, so the first sound comes sooner), and each
  goes to `POST /hub/api/talk/say` (`speakable()`: links as their words, a
  web address as "a link", no Markdown marks or bullets) -> an MP3, decoded
  and played one after the other; two are fetched ahead, and one playing
  loop runs at a time.
- **The note with the message, not the system prompt.** A spoken text block
  gets `SPOKEN` before it in `to_model_messages`: heard by speech recognition
  (a word may be misheard), the answer is read aloud as it comes - short
  plain sentences, no Markdown, lists, code or links unless asked, numbers
  as they are said. In the message, the prompt cache stays as it was. The
  page marks such a message "Said in Talk".
- **Only the turn that answers what was heard is said** (its run id): a turn
  started by writing is not, and an older turn's late text is not.
- A persona that reads aloud (0.74.0) does not read a Talk answer again.
- **Getting ready (0.130.1).** Chat 360, the first test on the VM: ComfyUI
  had the card, so the first spoken turn waited 20 s for Gemma 4 31B to load
  and 17 s for it to read 16,700 tokens of system prompt and tools - Søren
  went on talking meanwhile, and every new piece stopped the turn before. So
  Talk gets the chat ready when it opens: `POST /hub/api/talk/ready` starts
  `Agent.warm`, which takes the card through the scheduler (interactive) and
  sends the request the next spoken turn will send - system prompt, tools,
  history and the start of a spoken message, at Quick - with `max_tokens: 1`;
  nothing of it is kept or shown, and a chat with a turn at work is skipped.
  The page polls `GET /hub/api/talk/ready` and says "Getting ready - the model
  is being loaded / reads the chat"; what is said meanwhile is heard at once
  and sent when it is ready. Then "Ready in X s - N of the chat's M tokens
  read now". A test compares the warm request with the turn's: equal but for
  the new message's words.
- **A new chat** is saved when Talk opens (it needs its id to be read), and
  Talk goes on on its own page; End talk with nothing said deletes it again.
  (0.130.0 saved it at the first words and carried them to the new page.)
- **Talking while it thinks (0.130.1).** Speech no longer stops the turn at
  work when it starts: a cough, a click or the room (Søren's kids) is not a
  turn, and a turn with no words leaves the answer to be said. Words heard
  become the next message, which the chat page sends in place of the turn at
  work (Stop, then the message). While someone talks, nothing is played; the
  answer's sentences wait.
- **Its own voice (0.130.2).** Chat 362 on Søren's phone: the answers came in a
  second but were not said. Chrome takes only a call's audio (RTCPeerConnection)
  out of an echo-cancelled microphone, not what the page plays - so from a
  speaker its voice came back, counted as talking over it, and stopped itself in
  0.3 s (the answer still written). Now hands-free does not listen while its
  voice plays, nor for 0.4 s after (the tail in the room); **Stop** in the bar
  ends the voice. "Talking stops it" (kept in the browser, off by default) turns
  talking over it back on, for a headset: louder than the room (18 dB) for
  0.26 s stops the voice, and the answer goes on being written in the chat. The
  microphone asks for `echoCancellation: "all"` (Chrome 141: everything the
  browser plays, the page's own sound too; a plain true elsewhere) and keeps
  what the browser says it applied (`echo`), not yet shown or used.
- **The ear's loops.** Moonshine, like Whisper, can loop on unclear sound
  until its token limit (chat 360: "I don't know what to say." six times from
  one turn): `unloop()` keeps a phrase of up to 12 words said three or more
  times in a row once; twice stays.
- **https only.** Browsers give the microphone only to a secure context
  (https, or localhost): on the LAN's plain http address Talk says to open
  the Hub at its https address instead of failing on `mediaDevices`.
- **The owner's.** A person's chats are on her device (PersonApp has no
  Talk, and `/hub/api/talk` is not among MEMBER_ROUTES).
- **Settings.** Settings -> Assistant -> Sound -> "Talk: hearing what you
  say" (`hear_model`; empty: the first downloaded, Small). The voice is
  chosen in the bar and kept in the browser; a new one says a sentence.
- **`selftest --speech`** says two sentences with Pocket (the first loads
  it) and hears the second back twice with the chosen ear: real-time factor
  and loading time, WARN when the voice is slower than real time.
- Why whole turns over HTTP and not a stream (WebSocket, partial words):
  the ear hears a whole turn in a fraction of its length, and a turn ends
  with 0.8 s of quiet anyway; streaming would cut "Words back" to almost
  nothing but needs a socket through the proxy and a streaming decoder. Do
  it if the measured Words back is what is felt.
- **Haru-4B, measured first (0.130.6).** Søren, 2026-12-06, after chat 368
  (Talk answering in 2 s, 16,282 of 16,298 tokens cached): "Vi skal måske se
  om vi kan få den lille 4B model til at virke? På amd". Haru-4B
  (higurashi-ai, Apache 2.0, Qwen3.5-4B, 13 Nov 2026) listens and speaks at
  once: a 133 ms frame in, one out, so a step must take less than 133 ms.
  Its own code is PyTorch for NVIDIA (~12 GB bf16; the Triton codec is
  opt-in, the Gated DeltaNet falls back to plain PyTorch) - on ROCm it
  might run, untested by anyone. speech.cpp (nyosegawa, MIT, 0.12.0) runs
  all of it - language model, MeanFlow head, VibeVoice codec - from one
  GGUF through Vulkan, checked against the official model layer by layer:
  Q8_0 (6.62 GB) 34 ms a step on an RTX 2080, F16 as close to the official
  float32 as its own MLX code; Q4_K's text breaks. Vulkan is Mesa's RADV on
  this card, beside the ROCm the other containers use. So the measurement
  is `tools/haru-test.sh` on the VM: a throwaway container (Ubuntu 24.04,
  RADV, speech.cpp's release, its SHA-256 checked), Haru speaking first to
  20 s of silence or hearing a recording, the RTFx said, the reply added to
  the speech samples in Settings. It stops llm, ComfyUI and the trainer for
  its minutes and starts them again: a measurement beside the Hub, not a
  code path of it. If it keeps up, the Hub would get a dialogue service -
  `speech serve` with `/v1/dialogue` on the inner network, its model fetched
  by the Hub (model containers have no internet), holding the whole card
  through the scheduler for a conversation, as training does - and Talk a
  Haru mode beside the cascade. Haru is a base model: it talks, it does not
  answer questions or use tools; English (nine languages, no Danish).
  Measured on the VM (0.130.6): RADV on NAVI31, Q8_0 loaded in 2.29 s, 20 s
  of conversation in 7.0 s - RTFx 2.86, ~47 ms a step. Søren's answers: hear
  F16 first; the chat keeps both sides (Moonshine writes his, Haru's text
  its own); the model's own voice. F16 then: loaded in 3.24 s, RTFx 4.25,
  ~31 ms a step - closer to the official model and quicker here.
- **Talk with Haru (0.131.0)** - built as planned above:
  - *The dialogue container* (`services/dialogue`, compose `dialogue`,
    172.31.251.15 on inner, the gpu anchor): Ubuntu 24.04, `libvulkan1` and
    `mesa-vulkan-drivers` (the haru test's packages), speech.cpp 0.12.0's
    Linux Vulkan zip pinned by the SHA-256 of its SHA256SUMS (`speech`
    needs only libvulkan and libc). `dialogued.py` (standard library, the
    Hub's token) starts `speech serve <file>.gguf --host 0.0.0.0 --port
    7401 --device gpu --max-seconds N` on POST /load and answers once the
    server listens (its /health), with speech.cpp's own line when the load
    fails; POST /unload stops it (Ctrl-C, then harder). On 0.0.0.0 speech
    serve has no page and fetches nothing, and /v1/dialogue answers any
    Host; it has no auth, as llama-server's ports have none - only inner
    reaches it, and the firewall keeps .15 off everything else.
  - *The card*: the residency `dialogue:<catalog id>`. GpuBackend.load
    clears the card (as for the trainer: it holds the whole card) and has
    the supervisor load the model; unload stops it; alive asks its status
    (a restarted container: loaded again, not a failed call). A
    conversation is one interactive job ("talk") for its length; Haru
    stays loaded after it until another job needs the card - the chat's
    model is loaded again by the next message (~40 s with Gemma 4 31B).
  - *The model files* are in speech.cpp's own layout,
    `models/speechcpp/sakasegawa--Haru-4B-GGUF/<revision>/Haru-4B-F16.gguf`
    (the revision speech.cpp 0.12.0 fetches): the files the haru test left
    on the VM count as downloaded. The test fetched them as root; the
    update gives `models/speechcpp` to uid 1000 (OWNED in hub_update.py).
    Catalog: `haru-4b-f16` and `haru-4b-q8`, group audio, engine and
    ability `dialogue`. A model on the card, or wanted by a waiting
    conversation, keeps its files.
  - *The relay*: `/hub/api/talk/haru`, the Hub's first WebSocket
    (app/audio/haru.py). The Gate answers HTTP alone, so the route checks
    the caller itself (`gate.websocket_user`): the owner's session cookie
    and a page of the Hub's own origin (a browser sends the cookie with a
    WebSocket another site opens). The page sends a start (chat, model,
    card), then its microphone as 24 kHz 16-bit PCM in 40 ms pieces once
    "started"; the Hub sends the queue's state while it waits ("waiting",
    "loading"), opens speech.cpp's /v1/dialogue (start: sample_rate 24000,
    language en, max_seconds 1800 - 0.85 GB of keys and values -
    speak_first, the card), and relays both ways: Haru's 133 ms frames as
    binary messages, its text as "text". The page plays the frames as they
    come, 150 ms ahead of now (a late frame is a gap, counted). Behind Nginx
    Proxy Manager the Hub's host needs Websockets Support; without it the
    page says so.
  - *Haru's card*: name Haru, female, the haru test's persona,
    relationship and situation, the user's name as the other's; the bar
    can change it (kept in the browser). A card needs its language, and
    without one the model chooses its own - so English, always.
  - *Both sides kept* (Søren: "Begge sider"): the Hub cuts the user's
    microphone into pieces as the page's Talk does (an energy gate over a
    noise floor, 0.8 s of quiet ends one, under 0.3 s of voice is a click)
    and has Talk's ear (Moonshine, CPU) hear each while the conversation
    goes on ("heard" to the page). Haru's text comes before the frame it
    begins in; 8 frames without a word end one of its lines. At the end
    both sides, in the order said, become one message of the user's with
    a `dialogue` block - not the chat's model's words: Haru said them. The
    chat's model reads it as a transcript, joined with the user's next
    message, so that no two user messages follow each other (a chat
    template may refuse that). The page shows it as a card; the export
    lists it. A page that goes away ends the conversation, which is kept
    all the same. Without an ear only Haru's side is kept, and the page
    says so.
  - *Why no chat model in it*: Haru is a base model that chats - no tools,
    no instructions - and it holds the card; Talk with the chat's model
    (above) stays the way to work by voice.
  - *0.131.1, chat 369*: the conversation worked (18.5 s, both sides kept,
    "My name is Soren" heard) but Søren heard nothing of Haru. Here, in
    Chrome against the dev server's fake Haru, the frames arrive, are
    scheduled 150 ms ahead and render (an analyser on the sources read the
    tone's level throughout) - so the loss is on his side of the page, not
    measured yet. The microphone now goes to Haru as speech.cpp's own page
    takes it: echo cancellation, noise suppression and automatic gain off
    (Haru needs headphones anyway, and it was trained on unprocessed
    audio). With them on, Chrome puts the system's audio in its call mode
    ("all" in 0.131.0), which can duck or reroute other sound - Talk with
    the chat's model keeps them, as it plays from speakers. And the page
    measures: frames received and played, late and dropped, the loudest and
    the last second's level, the page's sound state (and its changes) and
    rate, the output latency - shown under the lines while talking, with a
    Test sound button (two beeps through the conversation's sound), and
    sent with the hang-up; the Hub keeps them with Haru's frames made and
    sent on in the `dialogue` block, and the export prints them.

### Video (0.19.0)

Søren asked for video: from a picture, and from a description. One tool,
`video_generate`, on the card through ComfyUI and the queue like pictures and
sound, with ComfyUI's own nodes only (the image is unchanged):

- **Models.** Wan 2.2 (Alibaba, Apache 2.0), Comfy-Org's repackaged files, in
  a new catalog group `video` (Settings → Models → Video models):
  - `wan2.2-5b`, TI2V 5B: one model for a description and for a picture
    (`t2v`, `i2v`). fp16 weights (10 GB), the Wan 2.2 VAE (16× spatial, 48
    channels), umt5-xxl fp8 as text encoder; 1280×704 and 121 frames at 24 fps
    for 5 s; 20 steps, cfg 5, uni_pc, shift 8 - the official template
    (`video_wan2_2_5B_ti2v.json`). 18.2 GB to download (16.9 GB as
    Settings counts, in binary units).
  - `wan2.2-i2v-14b` (a picture, `i2v`; a first and a last picture, `flf2v`)
    and `wan2.2-t2v-14b` (a description): two 14B experts - high noise for
    the first steps, low noise for the rest, each its own `KSamplerAdvanced` -
    in fp8_scaled weights (14.3 GB each), the Wan 2.1 VAE, 16 fps, 81 frames
    for 5 s, shift 5. `fast` (the default) adds the lightx2v 4-step LoRAs: 4
    steps split at 2, cfg 1; `full` is 20 steps split at 10, cfg 3.5 - the
    templates' own switch. The first-to-last template runs full quality at
    shift 8 and cfg 4, which the catalog carries as `flf2v_full`. 480p
    (832×480) by default, 720p (1280×720) when asked. 38.0 GB each (35.4 in
    Settings); the pair shares the text encoder and the VAE (7.0 GB,
    downloaded once).
  - `wan2.2-5b-turbo` (0.25.0), first in the list, so it is the default
    once downloaded: the 5B with the Turbo distillation - quanhaol's
    Wan2.2-TI2V-5B-Turbo, step- and CFG-distilled to 4 steps with
    Self-Forcing/DMD, for a description and for a picture, CC BY-NC-SA 4.0 -
    as Kijai's rank-64 LoRA (`Kijai/WanVideo_comfy`,
    `LoRAs/Wan22-Turbo/Wan22_TI2V_5B_Turbo_lora_rank_64_fp16.safetensors`, 332
    MB, sha256 0ace5244...). Its other files are the 5B's, so beside the 5B
    only the LoRA downloads. 4 steps at cfg 1 - ComfyUI then leaves out the
    negative pass, so 4 model passes instead of the 5B's 40 - with UniPC (bh2)
    at shift 5, as the Turbo's own examples; decoding stays as it was. Søren
    asked for video to be faster after the test runs (15.5 minutes for a 5-s
    clip; "they turn out good"): the faster choice is the default, and
    `quality: "full"` (the user asks for the best quality) hands the clip to
    the 5B's 20 steps (`settings.full_model`), as `full` drops the 14B's
    LoRAs. FastWan's 5B LoRA (3 steps) was the other candidate; it was
    trained for text to video only.
  - `wan2.2-s2v-14b` (0.112.0, ability `s2v`): speech to video for Movies'
    talking shots - not the assistant's tool, not in Settings' choices for a
    video from words or a picture. See Talking shots (0.112.0) below.
  - Why Wan: fp16 and fp8 weights, which ComfyUI computes in 16 bits on
    RDNA3 - the plain ROCm path. LTX-2.x and the newer MiniMax and Hunyuan
    templates ship nvfp4 or int8-convrot weights and 32B-class text encoders
    aimed at NVIDIA. AMD's own 2026 ComfyUI material names Wan 2.2 14B fp8 for
    RDNA3. The paths and sizes were checked on Hugging Face's pages.
- **Graphs** (`app/video/workflows.py`), built in code from the official
  templates (workflow_templates 0.11.93 for ComfyUI v0.42.3). 5B:
  `UNETLoader → ModelSamplingSD3`, `CLIPLoader` (type `wan`), `VAELoader`,
  `Wan22ImageToVideoLatent` (the picture as its first frame), `KSampler`,
  `VAEDecodeTiled` (0.22.1, below), `CreateVideo`, `SaveVideo` (MP4, H.264);
  the Turbo puts its LoRA in a `LoraLoaderModelOnly` between the
  `UNETLoader` and `ModelSamplingSD3`. 14B: two `UNETLoader`
  (each through `LoraLoaderModelOnly` when fast) → `ModelSamplingSD3`;
  `EmptyHunyuanLatentVideo` for a description, `WanImageToVideo` for a
  picture, `WanFirstLastFrameToVideo` for two; the high-noise sampler runs
  steps 0 to the split and hands on its leftover noise, the low-noise one the
  rest. Wan's own Chinese negative prompt comes first, the user's after it.
  Frames are 4n + 1 (the VAE packs four frames per latent frame, plus the
  first).
- **Decoded in tiles** (0.22.1). The templates decode the clip whole
  (`VAEDecode`). In the first test run on the card the 5B's 5-s 720p clip
  then asked for 18.56 GiB in one piece with 9.3 GiB free and ran out of
  memory - four tries, each after the whole 10 minutes of sampling, since the
  decode comes last. ComfyUI's own fall-back sizes its tiles from its
  estimate of the whole decode (13.4 GiB for that clip in bf16), which lets a
  tile be 1024 px - most of the frame - and is probably why it did not save
  it. Both graphs now end in `VAEDecodeTiled` with 512-px tiles overlapping
  by 64, under a third of that. Time is not tiled (`temporal_size` 4096, the
  node's largest): both Wan VAEs decode a latent frame or two at a time with
  a cache, so a shorter time tile saves nothing and would leave a seam.
  Measured on the card: 28-41 s a step at 1280×704 and 121 frames, the
  first video of a test run the slowest (40.6 s in both runs, then 28-35 s;
  why is not known), so 10-14 minutes of sampling for a 5-s clip; the tiled
  decode and saving took 1.5 minutes more (second run). Its kite clip shows
  no seam: the sky's colour runs on smoothly across the tile edges.
- **Sizes** (`size_for`): the model's 480p or 720p pixel count in the
  picture's shape (held between 1:2.5 and 2.5:1), or landscape, portrait or
  square, rounded to 32 (5B: the 16× VAE and 2×2 patches) or 16 (14B).
  1-10 s; 5 s is what the models learnt.
- **The tool**: `video_generate(prompt, image, last_image, seconds,
  orientation, hd, quality, negative, model, seed, save_as)`. A picture is a
  path in the working folder (an attachment too), read with PIL as
  `image_edit` does, sent to ComfyUI as PNG and deleted from its input folder
  after the job in every chat. The MP4 goes to the working folder (`video/`
  in a project), where the files card plays it. The result gives the length,
  frames, size, model, quality, seed and the seconds on the card, and says
  there is no sound; the description shows how to put `music_generate` or
  `sound_generate` under it with ffmpeg. In a person's chat ComfyUI keeps
  nothing (history and output deleted), and a file over 100 MB is said not to
  reach her device. Not in subagents. Settings → Assistant → Video chooses
  the model for a description and for a picture (first-to-last uses the
  picture model when it can, else one that can); the tool's description says
  to name another only when the user asks for it (0.22.3 - the second test
  run's model picked the 14B pair for a picture on its own). The two experts' steps show
  as one progress bar. The system prompt's short Video section: minutes per
  clip, so one at a time, and ask before making more.
- **Checked here** (HISTORY): ComfyUI v0.42.3 on CPU with stand-ins - one-block
  Wan DiTs of the three kinds (48→48 channels for the 5B, 36→16 and 16→16 for
  the 14B pairs), rank-4 LoRAs, a random Wan 2.1 VAE and a full-size random
  Wan 2.2 VAE, and a test node for the umt5 conditioning. Every graph as the
  Hub builds it was accepted at `/prompt`; with the stand-ins all seven (5B
  text and picture; 14B picture fast and full, first-to-last, text fast and
  full) ran to an MP4 - H.264 High, yuv420p, the frame count, size and frame
  rate the Hub reports, no prompt in the file. The Hub's own client ran one
  with websocket progress and left nothing behind in ComfyUI. Not checked:
  anything with the real weights.

### 3D models from a picture (0.67.0)

- **What.** One picture of a thing in, a model to print out: `model3d_generate`
  (`app/agent/tools/model3d.py`) saves `<name>.stl` (millimetres, Z up, centred
  on the bed with its lowest point at 0), `<name>.glb` (as made: glTF, Y up)
  and `<name>-views.png` (front, side, above at an angle). The tool's result
  gives the size, the triangles, whether it is closed (watertight), its volume
  and how many separate parts, and tells the assistant to look at the views
  before it says how it turned out. A picture has no scale: `size_mm` along
  the longest side (or height, width, depth), 100 mm when not given - the
  result says so and to ask.
- **The model.** TRELLIS.2 (Microsoft, 4B, MIT) in ComfyUI's own nodes
  (0.42.3), catalog group `model3d` (Settings → Models → 3D), from
  `Comfy-Org/TRELLIS.2`: the int8 "convrot" model (5.3 GB), its DINOv3 image
  encoder (1.2 GB; Meta's DINOv3 Licence - no military or weapons use), the
  shape VAE (1.1 GB) and BiRefNet (`Comfy-Org/BiRefNet`, 0.4 GB, MIT) to cut
  the subject out. Hunyuan3D 2.x is in ComfyUI too, but Tencent's licence
  does not apply in the EU, so it is not in the catalog.
- **The graph** (`app/model3d/pipeline.py`) is the shape path of ComfyUI's
  official template `3d_pixal3d_trellis2_image_to_model` with TRELLIS.2
  chosen: the cut-out squared with pad_factor 1.0 (Trellis2Conditioning's
  tooltip), the structure pass (12 steps, cfg 7.5 rescaled 0.7, cfg 1 after
  66.7 %, shift 5), the shape and its finer pass (20 and 12 steps, rescaled
  0.5, cfg 1 after 76.9 %) at 1024 (detail standard) or 1536 voxels (high),
  then RemeshMesh "solid" (one closed solid: double shells and small holes
  gone) and DecimateMesh to 300,000 triangles, SaveGLB. No texture: printing
  needs the shape. Through the scheduler like every ComfyUI job.
- **After** (`app/model3d/mesh.py`, trimesh in the Hub since 0.67.0): ComfyUI
  turns TRELLIS.2's Z-up output into glTF's Y up; the Hub turns it back
  (x, y, z) → (x, −z, y), scales, centres, saves binary STL, counts parts
  (numpy union by shared vertices) and draws the views itself - a depth
  buffer over every pixel's centre, triangles tested in groups by the size
  of their box, shaded like clay from both sides.
- **Checked here**: the graph accepted by ComfyUI 0.42.3's `/prompt`
  (validation passes; with stand-in files it stops at loading them); the
  tail - a GLB loaded, RemeshMesh "solid", DecimateMesh, SaveGLB - ran on
  ComfyUI on the CPU and came back through the Hub's own client as a closed
  mesh. Not checked: TRELLIS.2 itself on the card (time, memory at 1024 and
  1536, which way up its output really comes, the shapes).

### The 3D editor (0.87.0)

Søren (2026-11-25): "Jeg vil virkelig gerne ha en stl editor i browseren sammen med hub, der kan hjælpe mig" - built
into the Hub, Tinkercad's level, his printer a Bambu Lab P2S but chosen per design.

- **What.** A design is a file, `NAME.3d.json`, in the chat's or the project's folder, shown in a panel beside the
  chat (`frontend/src/model3d/`, its own lazily loaded chunk: three.js r187, manifold-3d 3.5.5 as WebAssembly - about
  740 kB and 540 kB - and the default font, 250 kB; another font when a design first uses it; the chat's 3D button
  and the Files panel load only `files.ts` and `DesignMenu.tsx`). Parts - box (rounded edges), cylinder, cone, sphere, wedge, text, an imported STL/3MF/OBJ,
  groups - solid or hole, on the chosen printer's plate. Mouse: click picks the top item, Shift-click adds, a double
  click picks the part inside its group, dragging a picked part moves it on the plate (in the plane of the point
  grabbed), the handles (three.js TransformControls on a stand-in object) move, turn and size it; G, R, S switch them,
  snap 0.1-10 mm and 15 degrees. The numbers (size with "keep proportions", centre, angles, radius, sides, a cone's
  top, text), solid or hole, colour, duplicate, onto the plate (from the built solid's lowest point, not the box), lay
  a face flat (the clicked face turned to point down), mirror X/Y/Z, hide, delete, group and ungroup, align (several
  parts) - in the ribbon since 0.90.0 (below), in a side inspector before. Undo and redo: 100 steps, the assistant's
  changes too. New shapes go beside what is there; a hole goes through the one part picked.
- **The format** (`geometry.ts` readDesign/writeDesign, hub3d's `read_design`; `hub3d format` prints it for the
  assistant with an example its build checks): `{"format": "slq-hub-3d", "version": 1, "printer", "bed", "parts"}`;
  a part has an id, a shape, `size` (its own box before turning), `at` (that box's middle), `rotate` (degrees, X then
  Y then Z, as OpenSCAD), and `hole`, `hidden`, `mirror` (its own X), `color`, `sides`, `radius`, `top`, `text` and
  its options (0.89.0, below), `file` (a mesh, from the design's folder), `on` (kept on a face of a box, 0.98.0,
  below), `parts` (a group: nothing of its own). In
  each list the solids are joined and then that list's holes cut them; a group is built first and counts as one
  solid, or one hole. Millimetres, Z up, x 0 y 0 the plate's middle, z 0 its top. Missing or wrong values get
  defaults and are said; the file is written with a fixed key order, 3 decimals, ids kept.
- **One geometry, two places.** The browser builds the design with manifold-3d (JS) and the sandbox with manifold3d
  (Python, `hub3d design`), the same steps in the same order: unit shapes scaled (a rounded box is the hull of eight
  spheres), mirrored, turned, moved, `asOriginal` so every triangle knows its part (the colours, the picking), joined,
  cut. Text is drawn from fonts flattened into polygons by `tools/make_3d_font.py`: `fonts/` in
  `frontend/src/model3d/` and in `services/sandbox/` (the image's `/opt/hub3d/fonts/`), the same bytes. A mesh that is not a closed solid is "loose": shown in amber and exported as it is, never joined or
  cut. `tests/test_design3d.py` runs geometry.ts in node against hub3d: the same triangle count, the volume to 1e-9,
  the box to 1e-4 mm, for designs with every shape, æøå, rounded boxes, mirrored and turned meshes, nested holes
  and the format's example.
- **The assistant.** While the editor is open, the design is in every message's files (App pins it in `refs`, put
  back after each send; taken out, it is out for that message): ref_blocks copies it in as it is now. "Point at"
  puts `[3D point: part "Lid" (id p3) at x 12, y -4, z 20 mm, on a face facing up]` where the composer's caret is
  (`files.ts` pointMark; the prompt and `hub3d format` show the same words, a test keeps them equal). The system
  prompt's 3D section (with code) says what a design is for, to keep the ids, to read `hub3d format` first and to
  check with `hub3d design NAME.3d.json --views` (`--3mf`, `--stl` write the slicer's file). A design the assistant
  writes or edits during a live turn opens in the panel (a sandbox path `/workspace/projects/3/...` is read as the
  Hub reads it).
- **The design is what the assistant hands over (0.130.3).** Chat 363, Søren: "make a 3D model of this shoe in size
  27, focus on the bottom part, as I need to make the shoe higher" - he chose "a platform sole under the boot",
  "4,5 cm". The model took a height that changes along a thing for something a design cannot make, built a wedge in
  Python and handed over two STLs and a script: nothing to go on with in the editor ("Den skulle have lavet en 3D
  model jeg kunne arbejde videre i"). It also made 45 mm at the heel and 12 at the toe because "a wedge is more
  comfortable", with the slope underneath and the top flat - it stood on its rear 55 mm, the toe 33 mm in the air -
  read hub3d's "stands on 27% of its shadow" as a matter of print orientation and turned a copy over; the outline
  (186 x 68 mm, a symmetric bone with cut-off ends) was a guess. So: the prompt's 3D section names the design first
  and as what the user goes on with (`PRINT3D_EDITOR`), says outlines on their side cut a part along a curve, and
  sends only what parts cannot make to code - then into a design as a mesh part, not a bare STL (`PRINT3D_CODE`;
  `hub3d.save` names the mesh part, `editor=False` for `hub3d design`'s own files). `PRINT3D_FIT`: the user's sizes
  as given ("4.5 cm higher" is 45 mm under the heel and the toe alike; a slope of its own is a question first),
  modelled standing as it is used (what stands on the floor flat on z 0), the sizes of a thing it must fit asked for
  (a photo from straight above beside a ruler) or named as guesses. `hub3d format` gains a paragraph and a fourth
  example, `DESIGN_PLATFORM`: a boot's sole from above, a box hole taking the top to 45 mm from heel to ball, and
  outlines turned rotate [90, 0, 0] that make the top and the underside rise together at the toe. The top's cut is
  split at the toe on purpose: one hole over the whole length would cover the sole in X and Y and `cut_warnings`
  would say so, and the guide tells the model to mend ! lines. The "stands on" line now ends with what it means for
  a thing that stands so in use (a sole, a foot, a stand). The selftest builds the platform and checks it stands on
  the floor from the heel to the ball, 45 mm thick, toe rising; the editor builds it the same (the parity test).
  0.130.4, chat 366 (0.130.3 installed, the same words, no picture): a design, 45 mm, flat, the sizes said to be
  guesses - and a flat block, the boot's toe rising over it. The model had run `hub3d format 2>&1 | head -120` (the
  guide's 120 of 221 lines: the paragraph, not the examples), never looked at the boot (the shop page's pictures
  went with its HTML) and laid it out for an A1 mini, then a P1S. So: the bash tool says when a reference was read
  in part (`PART_OF_REFERENCE`, `PART_NOTE`) and the prompt says to read all of it; `web_fetch` names a page's
  pictures; `PRINT3D_FIT` says a thing to fit gives its shape - a picture of it, the user's or its page's; the guide
  says an even platform under a shoe rises with the sole at the toe and the heel, and printer and bed are the
  Hub's P2S unless the user names another.
  0.130.5, chat 367 (0.130.4): all four - `hub3d format` whole, the shop's photos fetched and looked at, the toe
  rising (the example, scaled to 184 x 69), `bambu-p2s` - but 27 steps and 8 minutes, most of them on two traps. A
  group of grooves, each a hole, cut nothing - holes cut only the solids of their own list, and a group of holes
  alone has none - and nothing said so (`level` now says it, with the way out: the group the hole, its parts
  solid; the guide too). Then the grooves, cutting, were said to "cut all of sole from z 0 to 1": `cut_warnings`
  went by boxes. It now says "all" only when the hole leaves under 1 % of the part there (`takes_all`). And
  `web_fetch`'s list from the real page began with the e-maerket header banner, named each photo twice (.webp,
  .png) and filled with 80 x 80 thumbnails: those are left out now. Its answer said the platform prints without
  supports - the toe's underside slopes about 15 degrees: the example now says the slicer puts supports under it
  (Søren: supports are the slicer's business - the assistant need not go on about them).
- **Saving, and two writers.** The editor saves 1.2 s after a change (`PUT /file`) and reads the file every 2.5 s:
  what someone else wrote is taken when there is nothing unsaved here (and can be undone), else a bar asks "Load it"
  or "Keep mine". Closing saves what is not saved. An STL, 3MF or OBJ opens as a new design `NAME.3d.json` beside it,
  written at the first change; a new design is `design.3d.json` (`design-2` ...), in `hub/` in a project that syncs
  one folder.
- **Printers** (`printers.ts`): Bambu Lab P2S (the default), P1S/P1P, X1C/X1E, A1 (256 mm), A1 mini (180), H2S (340
  x 320 x 340), H2D with one nozzle (325 x 320 x 325) and a custom size - per design, the last choice remembered in
  the browser. The plate is drawn with a 10 mm grid; the status line gives the size and volume and says when it is
  larger than the plate, below it, not on it, or has a part that is not a closed solid.
- **Export**: the built solid and the loose meshes as one binary STL or a 3MF (core spec, millimetres, one object -
  Bambu Studio opens both), downloaded or saved in the folder beside the design.
- **For everyone (0.93.0).** Søren, with a person's chat where the model planned a design she could not open: "3D skal
  også være tilgængelig for brugere... lav gerne en knap ... (Make 3D model), samt tilføj den oppe i hjørnet ved
  brugerne ligesom ved admin. (knappen på forsiden skal være ved alle)".
  - **Make 3D model** under the new chat's welcome text, for the owner and for people: the chat is made at once (the
    owner's on the Hub - `POST /chats`, titled by its first message later; a person's in her device's store) and a new
    design opens beside it; on a project's new chat the design goes in the project's folder.
  - **The editor reads and writes through a `DesignFolder`** (`model3d/folder.ts`): the owner's is the Hub's folder
    API (`hubFolder`), a person's her chat's files in IndexedDB (`person/designs.ts`, `deviceFolder`) - read and
    write text, read bytes (meshes), list, put (uploads, exports "in this chat's files"), and a sandbox path as the
    folder's (a device turn's `/workspace/device/run_…/`). The editor, its import list and the 3D menu are the same
    code. Its 2.5 s look at the design's file works for both: a person's design changes when an answer's files come
    home, and the editor takes it then (or asks, with changes of her own unsaved).
  - **People's chats**: the 3D button at the top (with Files), the panel and Full width as the owner's, Open on a
    design or mesh under an answer and "3D editor" in the Files panel. Their files go with every message anyway; the
    request also names the design open in the editor (`design`, one of the files sent, a `.3d.json`), and the prompt
    says so (`device_folder_text`), as the owner's message carries it. A design an answer wrote opens when the answer
    is done (a device turn's files come home only then - not live, as the owner's do).
  - **Before a message goes** (both): `saveOpenDesign` asks the open editor to save what it has not yet
    (`slq:3d-save`), so the message carries the design as it is - a person's files are read at that moment.
  - The assistant's 3D section is in a person's prompt only with "May run code" (it needs `hub3d`); without, the
    editor is hers by hand.
- **Standing things (0.93.1).** Sanne's first tree (Gemma 4 31B, 0.93.0's dev time): three cones that ran into one
  smooth cone, the star lying flat on its point, the lowest tier's flat underside over a thin trunk - "READY", and
  nothing looked like a Christmas tree. Søren: "Er det her det bedste den kan lave?" The same format makes a far
  better one, so `hub3d format` says how: things that stand are built up from a wide flat foot, what makes them look
  like themselves is made big (tiers that step out, not one smooth cone), an underside that sticks out slopes 45
  degrees or more - a bottom chamfer as wide as it sticks out - and a star or sign on top stands up (an outline turned
  rotate [90, 0, 0]) overlapping what holds it. Its third example is that tree (`DESIGN_TREE`: a foot, four cone tiers
  with chamfered bottoms, a stem, an upright outline star, baubles repeated round it; 104 x 104 x 180 mm, one part,
  printable without supports), built by the image's self-test and by the parity test in both builders.
- **Outlines and repeats (0.88.0).** Chat 328: asked for a snowflake filling 80 % of the P2S's plate, Gemma 4 31B
  made 31 cylinders lying down (round rods, 1 mm below the plate, touching it in lines), "READY for the slicer".
  Søren: "Kan den laves mere advanced?" - he chose better models from the assistant. Two parts to the format:
  - `outline`: `points` (and `holes`), a flat shape drawn in mm around the part's own 0,0, extruded `size` z thick -
    OpenSCAD's `translate(at) rotate(r) linear_extrude(center = true) polygon(points)`, which models know. Unlike the
    other shapes `at` is where the points' 0,0 goes, so an arm drawn from 0,0 outwards turns about the snowflake's
    middle; `size` x and y of 0 keep the points' own size, others scale them about 0,0. EvenOdd fill: a hole is a
    hole whichever way round it runs, and a shape that crosses itself is filled as SVG's evenodd does.
  - `repeat` on any part or group: `{"count": 6}` copies turned about the up axis through the part's `at` (a group's
    0,0; `around` another point), evenly all round or over `angle` degrees; `{"count": 4, "step": [x, y, z]}` a row.
    Copies are joined to the part (a hole's cut) and keep its id, so a click on a copy picks the part. In the editor
    a repeated part moves, turns, sizes and mirrors with its copies (their `around` or `step` changes with it), its
    handles sit in the middle of the pattern, and the inspector has Pattern: copies, angle, around or step, remove -
    and Around / In a row to start one.
  - `hub3d format` says when to use them ("flat things are outlines and boxes lying flat, not cylinders lying down";
    "something that repeats round a centre is one of it, repeated") and has a snowflake as its second example, which
    the image's self-test builds. The prompt names outlines and repeats, and says `hub3d format` comes before the
    first design (Gemma had read `hub3d recipe`, the code guide, and guessed the format: `type`, `radius`, `position`).
  - The readers say keys the format does not use once, first ("31 parts have keys the format does not use (height,
    position, rotation, type) - run hub3d format: shape, size, at, rotate ..."), and more than three parts without a
    shape they know in one line - chat 328's first try got 31 lines of "no shape None - taken as a box".
- **What a solid stands on (0.88.0).** hub3d's check (every model, not only designs) slices the solid 0.1 mm above
  its lowest point - about the first layer - and compares that area with its shadow from above (manifold3d `slice`,
  `project`): under 40 % it is round or pointed underneath and the check says so, with what helps. `hub3d design` also
  says when the design's lowest point is below the plate (the slicer lifts it) or above it. The editor measures the
  same in its build and shows "stands on 15 % of its shadow", "below the plate" in its status line.
- **Every join and cut is worked out where it is made (0.88.0).** manifold merges a union into the union that takes it
  in when nothing else holds it - and Python frees objects at once while the browser keeps them until the build ends,
  so a design with a group of solids alone at the top built different triangles in the two (the same volume). Both now
  evaluate each level's join, its holes and each repeat as they are made; the parity test has such a group.
- **Text (0.89.0).** Chat 330: a 10 x 10 cm plate with "Søren Lyder" on two lines, centred. Gemma gave the text
  `size [0, 12, 2]` - "letter height 12", as the format said - and the plate came out with letters 4 mm tall: the
  build fitted the height of *all* the lines to it (two lines of Barlow are about 2.1 em high, its capitals 0.7 em),
  and nothing said so. "Teksten skal være større. Og skrifttypen skal være skråskrift": larger made 20 (capitals
  6.6 mm), italics did not exist - there was one font. Søren: "Jeg tror vi skal ha lavet noget ved text
  mulighederne også".
  - **Size.** A text's `size` stays its box, like every part's, but `hub3d format` says so ("the box all its lines
    fill, not one letter's height") and a width or a height of 0 follows the letters - `[70, 0, 2]` is 70 mm wide,
    the way to fill a plate. Both 0 is said and made 10 mm tall; a text without a size is `[0, 10, 2]`.
    `hub3d design` prints each text: "text name: 2 lines in Barlow SemiBold Italic, 80.0 x 68.4 x 2.0 mm - its
    capitals 22.7 mm tall".
  - **Fonts.** `font`: sans (Barlow, the default - the 0.87 font, so earlier texts keep their letters), serif
    (Bitter), rounded (Nunito), script (Pacifico), stencil (Saira Stencil One: cut through a plate, its letters keep
    their middles) and mono (JetBrains Mono), in weights that print - no hairlines (`tools/make_3d_font.py`
    FAMILIES). `bold` takes the family's bold (800, Nunito 900; script and stencil have none), `italic` its italic -
    a family without one is slanted by tan 9 degrees in both builds. All SIL OFL 1.1: `fonts/OFL.txt` has the
    licence and the copyright lines; Barlow and JetBrains Mono come from the frontend's own @fontsource packages,
    the others from packages installed for the script (pinned in its docstring). `fonts/index.json` names each
    family's files; the readers take a model's other names too - "Arial" (sans), "Times New Roman" (serif),
    "monospace", "cursive", OpenSCAD's "Liberation Sans:style=Bold Italic" - and say an unknown one, drawn in sans.
    The two readers' alias tables are the same (a test).
  - **Ten more (0.99.0).** Søren, with the Font box open: "Kan vi få nogle flere skrifttyper?" Sixteen now, in the
    box sans to serif to hand to display, mono last: sans (Barlow), **condensed** (Oswald 500/700: more letters in a
    width), **geometric** (Montserrat 600/800, italics), rounded (Nunito), serif (Bitter), **classic** (Cinzel
    600/900: Roman capitals), script (Pacifico), **handwriting** (Caveat 500/700), **marker** (Knewave), stencil
    (Saira Stencil One), **comic** (Bangers), **western** (Holtwood One SC: wood type, a wanted poster's),
    **blackletter** (Grenze Gotisch 600/800), **futuristic** (Oxanium 600/800), **pixel** (Pixelify Sans 500/700),
    mono (JetBrains Mono). Chosen with æøå (Orbitron has no ø) and a clean licence: `make_3d_font.py` stops unless a
    font is OFL 1.1 without a Reserved Font Name - the polygons are a Modified Version, which may not carry such a
    name (OFL condition 3) - so Permanent Marker (Apache 2.0), Rye, UnifrakturMaguntia, Audiowide and Press Start 2P
    (reserved names) are left out; asked for by name, the readers give the family like them ("Permanent Marker":
    marker, "Rye": western, "Orbitron": futuristic, "Press Start 2P": pixel; "handwriting" is Caveat now, "cursive"
    still Pacifico). Every font is written in thousandths of its em (some are 2048 units); its capitals' height is
    the font's own figure unless its flat-topped capitals (E F H I K L T Z) differ by more than 5 % (Pixelify Sans
    says 700 for 633, Caveat 610 for 661; Rye said 177) - the Size box's millimetres are the capitals'. The fonts before
    are byte for byte as they were. **The Font box** draws each name in its own letters from `fonts/previews.json`
    (each family's name's glyphs, 113 kB, fetched when the pointer comes to the box - not sixteen fonts, 3.4 MB), its
    list scrolling where it is taller than the window. Size: the fonts are 7.9 MB in each of the two folders (3.6
    before), each file fetched when a text first uses it; a rough font's outlines have many points (Caveat about 400
    a letter, Barlow 155), which builds slower in a long text.
  - **Layout** (`geometry.ts` textContours, hub3d `_text_contours`, the same arithmetic in the same order): each
    letter after the last by its advance, times `letter_spacing` between letters (OpenSCAD's `spacing`); each line
    `ascender - descender` (the font's own line height, Barlow's 1.2 em as before) times `line_spacing` below the
    last; lines aligned on their advance widths by `align` - centred unless "left" or "right". Texts before 0.89.0
    had their lines starting at the left; a design with one line looks as it did. No kerning (the fonts' GPOS is
    not read). Both spacings are 0.5 to 4.
  - **The browser** loads `fonts/index.json` with the editor and each font file the first time a design's text
    needs it (Vite asset URLs from `import.meta.glob`); the build waits for it, the default font comes with the
    engine. The inspector: Text, Font, bold, italic (a family without an italic says it is slanted), the lines'
    alignment, Letters (how tall the capitals are: setting it scales the text), Spacing and Lines, and what it is
    ("2 lines, Bitter SemiBold Italic. Its height follows the letters."). Changing the text, font, style or spacing
    keeps the capitals as tall as they were - the text grows around them - unless the text was stretched to a box
    of its own (a width and height that are not the letters'), which the new letters fill; "Width from the letters"
    undoes a stretch.
  - **Pictures of flat things.** From the front and the side a plate is a line, and at an angle from above its
    letters were small and skewed - Gemma could not see how big they were. A model no taller than a quarter of its
    width or depth is drawn straight down first ("top"), then at an angle and from the front; straight down, higher
    faces are lighter and a dark line marks every step in depth, so letters on a plate read.
- **The ribbon (0.90.0).** Søren, with a screenshot of the editor: "Jeg vil gerne have faner i toppen ligesom Solid
  Works. Så der ikke er nogen ting i siderne, da det i forvejen er trangt med pladsen i siderne" - and "jeg er ikke så
  meget for knapper uden text". The shape palette (left) and the inspector (right) are gone; the view is the panel's
  whole width, under a ribbon of tabs, each a row of groups with their names under them (`Grp`, `Big`: an icon over
  its name):
  - **Shapes**: box, cylinder, cone, sphere, wedge, text; hole, round hole; Import (from the folder or this computer).
  - **Part** (the part picked): name, solid or hole, colour; what its shape has of its own (a box's rounded edges and
    sides, a cylinder's sides, a cone's top, an outline's points, a mesh's file, a group's size); Duplicate, Hide,
    Delete. Several parts: Duplicate, Delete.
  - **Size and place**: size (keep proportions), centre ("its bottom at z ..."), turned; Onto the plate, Lay flat.
  - **Edges** (0.91.0, below; edges picked first since 0.92.0): fillets and chamfers on the part's own edges.
  - **Arrange**: Group, Ungroup; mirror left-right, front-back, up-down; align (two or more: left/middle/right,
    front/middle/back, bottom/middle/top); Pattern (Around, In a row - then copies, angle, the point or the step,
    Remove).
  - **Text**, a tab of its own colour while one text is picked - or several, every one a text (0.92.0): its letters
    and Letters apart, font (its full name under it), Bold, Italic, Capitals and Spacing (the size it comes out at under
    them), the lines' alignment and spacing; for several, each gets the change. A tab that goes (Text, when a box is
    picked) shows Part instead and comes back with the next text.
  - **Parts**, a menu at the right of the tabs: every part, nested in its groups, to pick, hide or show - since 0.96.1 a
    tree over the view, at its left (below).
  - **Over the view**, a heads-up bar as SolidWorks has: Move, Turn, Size, the snap, Fit, Top, Front, Right, Pick
    several (0.92.0), Point at (the pick hint under it) - since 0.96.0 two bars, Select first (below). **The status line**: size, volume, the printer (a menu: the printers and a custom size),
    the warnings, and "2 problems" (a menu with what the file's reader and the build said). The head: Undo, Redo,
    Export, Full width / Show the chat, Close - all with their words. With nothing picked, Part, Size and place and
    Arrange say how to pick. On a narrow panel the ribbon scrolls sideways; on a phone the tabs wrap.
  - **Three tabs since 0.94.0** (below): Insert, Part (with Size and place and Arrange in it), Lines.
  - **Office 2007's look since 0.96.0** (below), and Select.
- **Office 2007, and Select (0.96.0).** Søren, 12:36-12:47, after asking what "Snap 1 mm" means: "Jeg tænker at 1mm
  slatid skal være standard.. og 15 grader når man drejer er også fint.. så indstillingen kan vi fjerne"; "mangler der
  ikke en select ? så når select er valdt, så kan jeg kun vælge ting. Det er ikke så tit der skal flyttes noget"; the
  four views "højre til højre, med små pictogrammer ligesom i solidworks"; Select with a mouse pointer, Select, Move,
  Turn at the left; Pick several as "Select Multiple" and Point at as "Send to Chat" beside Select; and "Lines op
  menuerne ser lidt amatøragtigt ud... Jeg vil gerne have at hele top ribbon ligner Office 2007 i style. Når man
  indsætter en text, så skal valg af skrifttype komme frem, og størrelse osv... Ligesom i office.."
  - **Select** (an arrow; Q, or Esc with nothing picked) is the mode the editor opens in: a click picks a part or a
    line, no handles show, and a drag always turns the view. **Move, Turn, Size** (G, R, S) put their handles on what
    is picked; dragging a picked part on the plate moves it in Move only (it did in every mode). Moving goes in 1 mm,
    turning in 15° - the snap menu is gone (`SNAP`); the arrow keys move 1 mm, Shift 10. Two bars over the view: Select,
    Select multiple (Pick several), Send to chat (Point at) | Move, Turn, Size at the left; Fit, Top, Front, Right at
    the right (wrapped under, still at the right), each with SolidWorks' view picture - a cube seen from the front, the
    right and above, the face looked at filled; Fit's all three shaded (`ViewIcon`). Words stay beside the pictures.
  - **The ribbon as Office 2007's** (styles.css, `.panel-3d` variables with `light-dark()`: Blue in the light theme,
    Black in the dark one): the head as the title bar with its quick access buttons; the tabs on a light strip, the open
    one joined to the band; a contextual tab tinted gold (Text, as Office's "Text Box Tools"); groups as glossy panels,
    their names in a band under them; **big buttons** (`Big`: a 32 px icon over the name, which may take two lines) and
    **small ones** (`Small`: a 16 px icon before the name) three to a column (`Stack`), numbers as a name, a field, a
    unit in a row (`Field`); the golden hover, the orange pressed, the amber checked; icons in Office's blue, the solids
    orange, holes grey, Import green, Delete red, Text violet (`tone`). The band is 100 px high on every tab (the view
    no longer jumps); it folds as before and scrolls only where nothing more can fold (a phone).
  - **Text as Office has it**: adding a text, or clicking one, opens the Text tab. Its Font group: the **Font box**
    shows the font's name in its own letters (`FontFace`: the name laid out by `textGlyphs`, a path, its capitals as
    tall in every font) and lists all six so - their files loaded when the pointer comes to the box - then the **Size
    box**: how tall its capitals come out, mm, typed or one of 3-80 (`withCapitals`); Bold, Italic; letter Spacing.
    Lines: Left, Centre, Right, line Spacing, how many lines. Size: how big it comes out, and whether its width follows
    the letters (or "Stretched - undo"). Narrow, Size folds first, then Lines.
  - **Lines on the grid**: Pick lines; Top, Bottom, Vertical (a wedge's Slope, a cylinder's Both, an outline's Corners)
    and All in columns with Unpick all; Resize; Fillet, Chamfer, then Size and Take off in a column; the part's lines
    rounded or cut as a gallery, three rows high. **Part**: name, Solid or Hole, colour in a column; the table; the
    shape's own numbers as fields; Arrange; Duplicate, Hide, Delete.
  - Picking another part - in Parts, or a new part added - unpicks the lines picked (they stayed green on the last
    part, as his screenshot showed).
  - **On a face and Turn (0.97.0).** Søren, 13:30: "Når jeg sætter text ind, kan jeg så vælge hvilken flade den skal
    ligge på? Jeg kan heller ikke lige få den drejet til at sidde 90 grader, hvis jeg trækker den med musen". **On a
    face** (Part's Arrange and the Text tab; a new text starts it at once when the design has a solid - Esc leaves it
    where it was put): a click on a face puts the part on it (`onFace`): turned so its own Z looks out of the face -
    a text's letters lie on it - reading across it: upright on a wall (up x the face's normal), on a top or an
    underside the way the view's right points; its underside 0.2 mm into the face, so they print as one (the format's
    own advice), a hole sunk as deep as it is thick with its top 0.2 mm out, so it cuts; a group turns as one, its
    box's bottom on the face; mirrored no more (a text would read backwards). The face is the solid's under the
    pointer, not the part's own (`picks` skips it) - through a hole's ghost, the pocket's inside. **Turn** (a menu in
    Arrange, Office's Rotate): turn left or right 90° about Z, tip forward or back about X, left or right about Y -
    each part picked through its middle; one that stood on the plate still does (`turned90`). Dragging a Turn ring
    goes in 15° steps; inside the rings it turns freely - the menu and the Turned row are the exact ways.
  - **Keys after a click that took its button away** (0.97.0): Text in Insert (the Text tab opens) or a menu's item left
    the page focused, not the editor, so Esc did nothing; keys with nothing focused go to the editor when the last
    click was in it (not the chat's: there arrows still scroll the page).
  - **Parts as a tree over the view (0.96.1).** Søren, with an arrow from the Parts menu (at the right of the tabs) to the
    view's left under its bar: "Move parts". There now, where SolidWorks has its FeatureManager (`PartTree`): "Parts
    (n)" folds it (kept for next time; folded at first on a phone), Pick all; each part a row with its shape's
    picture (a hole's grey and dashed, a text's violet, a group's blue, its parts under it, indented), picked rows
    amber; a click picks it as a click on the model does - Shift or Select multiple: one more - and opens its tab (a
    text's: Text) unless Lines is open, where a part is picked for its lines by name; Hide or Show on the row (Show
    always shown on a hidden one, which is grey and slanted). The menu at the right of the tabs is gone.
- **Mates (0.101.0).** Søren, 22:34 (with the sketch): "Og så skal man også kunne mate i 3D"; asked whether a mate
  should be kept (SolidWorks) or done once (Tinkercad's Align), he wrote "Ok. Lav næste" and "Men ja til mates" -
  kept, as in SolidWorks, so the assistant can use them too.
  - **The format: `mates`**, a list on a part (not a group, not with `on` - `on` wins, said): `{"type":
    "coincident", "face": "bottom", "to": {"part": "box", "face": "top"}}` - the part's face against the other's
    (normals opposite), `"flip": true` flush instead (looking the same way); `"distance"` the same with `"mm"` between
    the planes, measured out along the other face's normal (less than 0: into it); `{"type": "concentric", "to":
    {"part": "hole"}}` - its axis on the other's, the same way (`flip`: the opposite way). `to` may be the part's id
    alone. A part's faces are its own box's before it is turned (`ownBox`, as `FACE_FRAMES` names them for `on`)
    whatever its shape - a cylinder's top, a sphere's front; its axis is its own Z through its box's middle - a
    cylinder's, a cone's, a round hole's. A text's side whose size follows its letters (size 0) is refused: settle()
    has no fonts. The type left out: concentric without faces, else coincident (distance with a non-zero mm). The
    writer puts each mate on one line, after at and rotate (which follow from them).
  - **The solver** (`solveMates`; hub3d `_solve_mates`, step for step): the part the mates are on moves - the parts
    they are to stay, placed first (a part mated, or on a face, is resolved before what is mated to it). Directions
    first, each mate in turn, about the part's middle: the first turns it the least way that puts its face's normal
    against the other's (or its axis along it) - half a turn about its own axis most across, when it points the
    other way - and leaves it free only to turn about that direction; a next one turns it about that axis if it can
    (the angle between its direction and the axis must be the target's: else "it would have to turn", skipped), and
    then it is fixed; a third only checks. Then where: each plane mate is one equation (the face's middle so far out
    along the other's normal), each concentric two (across the axis); taken in turn, each moves it the least within
    what the ones before left free (an orthonormal basis of free directions, the equation's direction projected on
    it; what it fixes leaves the basis) - so in what the mates leave free it stays where its at put it, and the order
    of mates does not change where it ends (the least move that meets all). An equation in no free direction is
    checked: more than 0.002 mm off, "so many mm off", skipped. A skipped mate is kept and said each time the design
    is placed - it may be met again when the others change. Turns under 1e-7 rad are not made, so a placed part placed
    again does not move (the stored angles are to a millionth of a degree).
  - **One piece.** A coincident face of a solid goes 0.00001 mm (`JOIN`) into the solid it is on - flush with a
    hole's face, into the solid round the hole - and a mated part's `at` is not rounded where it is placed: measured,
    a lid mated on a box turned askew came out as two pieces in half the turns when its `at` was rounded to a
    thousandth (a face 0.0003 mm off), and in half again with exact, perfectly parallel faces (manifold works in
    doubles: a 1e-15 offset decides); with the hair into it all of 40 turns are one piece, in hub3d's count too. The
    file keeps a thousandth; read, the part is placed again from there.
  - **Wrong**: a mate to a part not there, to itself, to a group, or round in a circle - through mates or `on`, the
    parts placed already as they are now - is left out, said (in a circle the first one placed loses it).
  - **In the editor** (`settle` with `before`): a part the edit did not touch whose first mate's part it moved or
    turned - not sized, not mirrored - goes with that part as one first (`followed`), as a part on a face goes with
    its box; then it is mated. Moved, turned or sized itself, it is mated from where it was put: dragged along a face
    it slides on it, turned about the face it keeps the turn, tipped it turns back. The drag shows parts mated to what
    is dragged going with it (`riders`, first mates too). Duplicated together, a copy's mate names the copy
    (`onCopies`). The file does not follow: an assistant that moves a part moves what is mated to it too (the guide
    says so) - reading it, the mated part only moves as its mates need.
  - **Mate** - in the Part tab's Mates group, and in a box face's Face tab (that face the first click): click a face
    of the part that moves - a round part's side picks its axis (`mateAt`: the face of its box the spot is on where
    the model is flat and square there, or a cylinder's, a cone's, a sphere's side; null on a slope or a rounded
    edge) - then the face of the part it goes against. Face to face makes coincident, flipped when they look the same
    way now (SolidWorks' nearest alignment); axis to axis concentric, flipped when they point opposite ways. A face
    and an axis, or a part placed by the moving one already (`placedBy`), is refused, said. One its other mates leave
    no room for is not made - a trial settle - and says why. The first mate of a part also puts it where the second
    click was: the first click's spot moved, after mating, onto the second's - across the face (along the axis) - in
    what the mate leaves free. Mate stays on for the next pair; Esc stops. "On a face" on a mated part takes its mates
    off, said; Mate on a part kept on a face frees it, said.
  - **Shown**: the first click's face (or axis) green; a picked part's mates - its faces green, the other parts' amber
    (`mateMark`: the box face's outline, or the axis a little longer than the part; `setMarks` tones). The Mates group:
    Mate, "N mates" - a menu, a row each: Coincident/Distance/Concentric, its face and the other's (any of the six, the
    hidden ones too), Apart (0: coincident, else a distance), Flip, Delete - Free it, and "N not met". The problems
    list shows the mates not met as the design is now (placed again in a memo), not as when the file was read.
  - **Not yet**: parallel, perpendicular, angle, tangent (a cylinder lying on a face), width, a mate to the plate or
    the origin planes, limits; dragging a mated part along what is free while it is dragged (it snaps on release);
    a mated part fixed, others moving to it (the one with the mates always moves).
- **The sketch (0.100.0).** Søren, 22:34: "Vi skal ha lavet en sketch sektion, ligesom i solid works, hvor man kan
  tegne en 2D tegning, og så boss extrude den. Kan det lade sig gøre? Så kan man tegne lidt i frihånd med streger og
  cirkler før man extruder... Og så skal man også kunne mate i 3D" (mates: 0.101.0, above).
  - **Planes** (`sketch.ts` planeFrame): the plate (Top: z = 0), the Front plane (y = 0, out toward the viewer: -Y),
    the Right plane (x = 0, out: +X) - Insert's Sketch menu - and a box's face, from Sketch in its Face tab (0.98.0's
    frame: its middle, across U, up V, out N). The view turns straight at it (`Viewport.lookFrom`: any direction,
    `view` now calls it); "Look at it" turns it back.
  - **Drawing** (a mode: the Sketch tab alone in the bar, the Pick/Line/Rectangle/Circle pill over the view instead
    of Select/Move, no parts tree): Line - click each corner, the first again closes it, the last again or Esc ends it
    open; Rectangle - two corners across; Circle - the middle, then the edge. Or drag (0.101.1, SolidWorks'
    click-drag): the press puts the point down, the release the next - a press on a line's end goes on from it, so a
    chain of drags is one line. The left button never turns the view in a sketch (Søren, 06:51: "if i hold in the
    mouse button, i then start to move turn the place... That is not efficient in 2D"): a drawing tool has it, Pick
    moves the view with it, the middle button turns it (as in SolidWorks), the right moves it, the wheel zooms
    (`Viewport.setLeft`). The empty design's "Add a shape from Insert above..." over the plate is gone (Søren: "remove
    the text on the plate.. it is in the way") - the status line says "Nothing to print yet". So is the blue bar of
    what to do next under the pill (0.105.0, Søren, 11:09: "fjern den blå bjælke med instruktioner"): the keys and
    typing are in Help - and in 0.105.1 the tools' bars too, Mate's, Pick edges', Lay flat's, On a face's and Point
    at's (Søren, 11:20: "alle blå bjælker skal fjernes"); Esc still stops each. The pointer's ray meets the plane
    (`rayOnPlane`); the point snaps to a corner, end or middle within 10 px (a face's corners, edge middles and middle
    too), else to the whole millimetre - on a face from its lower left corner, so distances from its edges come out
    whole. Typed while drawing, as SketchUp's Measurements box: a line's next length toward the pointer (a whole 15°
    when within 4), "width;height" (or "x", "*", a space - a comma is a decimal point), a diameter; Enter puts it
    down. Pick (no tool, Esc) picks the shape whose lines are within 8 px: Delete or Backspace takes it away; a
    rectangle's Width, Height and middle, a circle's Diameter and middle can be typed. Ctrl+Z undoes a shape; L, R
    and C pick the tools; the editor's other keys wait. Drawn: closed shapes blue, an open line amber, the picked one
    green, corners as dots, the one a click would take filled, lengths and sizes beside what is drawn - and what
    Extrude would make, filled, the rest faded (`setPreview`): flat on the plane (0.103.0, 0.05 mm - Søren, 09:38:
    "og når man har trykket extrude EN gang, og sletter parten igen, så er det som om den extrudere alt man tegner,
    inden man er færdig" - it stood as thick as Thickness, 50 mm in his picture, its walls showing in perspective;
    SolidWorks shades a sketch's closed contours, it does not extrude them before Extrude).
  - **Regions** (`sketchRegions`, SolidWorks' reading): a closed shape with every corner inside a bigger one lies in
    it - in an outline it is a hole, in a hole an island; shapes apart or crossing are a region each (as parts they
    join where they meet). An open line makes nothing.
  - **Extrude and Cut** (`sketchParts`): an `outline` per region, its points about the region's middle - "Sketch 1",
    "Sketch 1 (2)" (numbered on from the design's sketches). Extrude: so thick (Thickness) out of the plane - on the
    plate standing on it, on the front or right plane out toward you; Cut: a hole into what is there, through all or
    so deep (from 0.2 mm behind the plane; through all on a plane of the design: as far as the design reaches, both
    ways). Either way the view then goes to Fit, the whole design from the front, right and above (0.103.0 - Søren,
    09:36: "og når man trykker Extrude, så skal den skifte kamera vinkel til fit"; before, it stayed square to the
    sketch). On a box's face each part is kept on it (`on`, 0.98.0: so many mm from the face's edges - the middle stays
    the middle - its depth, through for a cut through the box), beside the box in the tree so a cut cuts what the box
    is in; its spot is the face's own (a mirrored box's own x runs the other way: U = V x N). Extruded parts take the
    box's colour. Nothing closed: said, the sketch stays. Cancel throws the sketch away (asked once when there is
    something drawn). The sketch is the editor's: the design gets outline parts, which hub3d reads and builds as it
    always has (the parity test: a turned, mirrored box's face cut and extruded).
  - **Distances (0.102.0, SolidWorks' Smart Dimension).** Søren, 06:52, with a circle in a freehand shape and two red
    lines from it to the shape's top and slanted left side: "i need to be able to set distances in mm (the red
    lines)". Dimension (D; the pill and the Draw group): click the shape that moves, then a line - a side of another
    shape (a line's or a rectangle's; a circle has none) or an edge of the face sketched on - and a distance is made
    and picked: red, square to the line (an extension along it when the line ends short of the foot), its mm at its
    middle; type a number and Enter (or the Distance field) and the shape moves square to the line. It is measured
    from the shape's nearest point - a circle's edge, as he drew them; a rectangle's or a line's nearest corner - or,
    "From its middle", from its middle. Set, it holds the latest other distance of the same shape that runs another
    way (a 2 x 2 solve: the edited normal's equation and the held one's at 0), so the second slides along the
    first's side and two fix the shape, as in SolidWorks; a third does not hold (along the same line both cannot).
    `sketch.ts`: `SketchDim` {shape, to: {shape, seg} | {edge}, middle}, `measure`, `setDim`, `sideAt`, `dimAt`,
    `dimsWithout` (a shape deleted: its distances go, the others re-numbered). Kept with the sketch (Undo goes back
    to shapes and distances); Pick picks one by its line or its mm (before the shapes), Delete takes it away (the
    shape stays). A distance is what the shapes are when it is set, not a constraint: a shape changed afterwards
    leaves the shape it was set for where it is (its mm shown as they are). The left button draws with Dimension,
    so a drag from the shape to the line makes one too. Being made (0.102.1 - Søren, 08:05: "Vis gerne en streg når
    man klikker første målepunkt i smart dimention, så man kan se at man er i gang med at måle"): after the first
    click a red line runs from the shape (a circle's edge toward the pointer, another shape's middle) to the pointer;
    over a side it can go to, the distance it would make is drawn instead, with its mm, and the side lights amber.
    The line to the pointer is gone since 0.103.1 (Søren, 10:22, his shape's top side clicked with 0.103.0, the
    line running from the shape's middle past the box: "den streg fra midten af skal ikke være der") - the side's
    size, drawn wide as it is set, shows the measuring now; the distance over a side it can go to stays.
    Marks are drawn in the order given, a later one over an earlier (`setMarks` renderOrder) - before, the
    see-through sort put a side's amber under its shape's blue. Found with it: the editor's fallback for keys with nothing
    focused (0.97.0) handled a key again when the editor's own handling took the focused button away - a Delete on a
    picked distance deleted its shape too; it now leaves keys the editor took (`defaultPrevented`).
  - **Sizes and the mm box (0.103.0).** Søren, 09:35, a line in his sketch: "Jeg burde kunne trykke på en linie, og
    så definere længden på linien i et inputfelt ved siden af linien, når dimention er valgt". With Dimension the
    first click is a side (`sideOf`: the shape's side nearest the click): its length - a circle's diameter - is drawn
    as SolidWorks draws one, red, beside the side 20 px out from the shape (a line from each end, the dimension line
    between, `dimLook`), a diameter up from the circle's top; and a box over its mm has them, focused and selected:
    type and Enter sets it (Esc closes it, nothing changed). Clicked next, another shape's side or the face's edge
    makes a distance from it instead (0.102.0 as before) - its box then. A distance or size clicked (by its line or
    its mm, with Dimension or Pick) gets the box too; the band's group says Distance, Length or Diameter.
    `SketchSize` {shape, side} - a `SketchDim` without `to` (`isDistance`); `setDim` sets one (`setSize`): a circle's
    radius about its middle; a rectangle's width (sides 0, 2) or height (1, 3) from its first corner, drawn either
    way; a line's side from the end no other size of the line holds - its second end, unless only that one is held -
    the next side going with it (SolidWorks moves a line's free end). Then the shape's distances as they were: it
    moves back to them, latest last (a rectangle drawn right to left keeps its distance from the left edge when made
    narrower). One size per side: a rectangle's width on its other side is the same one (`sameSize`), moved to the
    side clicked. The box is the page's - an input in the stage, kept over its 3D point as the view moves
    (`Viewport.pin`, placed with the labels); it takes the focus after the press that opened it has focused the view
    (a timeout: the press's own focusing comes after React's commit), and digits typed with the view focused go to
    it. No line runs to the pointer (0.103.1; 0.103.0 still drew 0.102.1's once the pointer left the shape).
  - **Not yet**: arcs, splines, relations (horizontal, parallel...), distances kept as constraints (a size or a
    distance holds what is set when it is set; another shape's distance to a side that moved is not re-solved),
    between two circles, an angle, editing the sketch after Extrude (the outline's points are what is kept),
    sketching on the faces of other shapes.
- **On a face of a box, kept there (0.98.0).** Søren, 13:57: "Hvad gør jeg hvis jeg gerne vil lave en 2D cirkel et sted
  på kassen, og derefter skære hullet ud hele vejen igennem kassen ? Ligesom i solid works ? Hvor jeg tegner en cirkel
  på den side jeg ønsker, og så låser afstandene til kanterne? Og så Boss Extrude ?" - and, asked whether the distances
  should stay locked and follow the box (14:05): "på Select, og jeg klikker på en flade ( ikke en linie), så skal
  muligheden komme frem oppe i menuen".
  - **The format: `on`** - `{"part": box, "face": "front", "from": {"left": 20, "top": 15}, "through": true}`, or
    `"depth": mm` (how far a hole goes in or a solid stands out), `"angle"` (degrees turned on the face). The face is
    the box's own (front its -Y side before it is turned); `from` names an edge by the face beyond it, one across the
    face and one up it (`FACE_FRAMES`: each face's normal n, across u, up v - u x v = n, so a text reads across it,
    upright on a wall - and the faces beyond its edges); an axis with neither is the middle. Neither depth nor through:
    as deep (or high) as the part's size z. A group cannot be put on a face (said); `on` names a box (else said, and the
    part left where it is - also for a box not there, or a circle of `on`s, whose first part is freed). The writer keeps
    `on` on one line, after `at` and `rotate`, which it decides - so a reader that knows nothing of `on` still gets the
    part where it is.
  - **Placed whenever the design is read or changed** (`settle`, hub3d's `_settle`, the same sums in the same order -
    the parity test compares to 1e-9 on a box turned 10/20/33° and mirrored, every face, a boss on a face with a hole
    on the boss): each part after the box it is on, `placeOn` turning it so its own Z is out of the face and its X across
    it (turned by `angle`; for a mirrored box U = V x N, so it stays a turn), unmirrored, its middle over the spot; a
    solid stands out as far as its depth with 0.2 mm in the face, a hole goes in as deep with its top 0.2 mm out, a
    through hole the box's depth plus 0.2 mm out on each side - its size z what that takes, its `at` to 0.001 mm as the
    file keeps it. So when the box moves, turns or grows, what is on it goes with it and the distances stay.
  - **The editor's edits** (`settle(parts, _, before)` in `commit`; `edited`): a part on a face moved (dragged, its
    Centre typed, the arrow keys) has its spot where its middle now is (`respot`: from the same edges; one in the
    middle stays there while it is there) - moved off the face, it goes back onto it; turned about the face's normal its
    `angle` follows, turned off the face it is freed; a new size z is a new depth (through: kept through). Its anchor
    typed, or nothing done to it, and it is placed by its anchor. Its box and it moved together keep their distances;
    the box gone, it stays where it is. Duplicate gives a copy on its box's copy, or 5 mm on across the same face
    (`onCopies`, `respot`); Letters apart puts each letter on the face where it is; while a box is dragged, what is on
    its faces is in the preview with it (`riders`; not while it is sized).
  - **The Face tab**: in Select, a click on a solid box's face - not by a line (that picks the line), not a hole, not
    one in a hole group, not a repeated box - picks the face (`faceAt`: the face whose normal the model's face there
    has, in the box's own frame, the spot on its outside) and the spot, from the nearer edges to 1 mm (`spotAt`); the
    box is picked as a click on it picks it and a gold contextual tab, Face, opens. On the model the face is outlined
    in the picked part's blue, with a circle or square where the spot is and a line from each measured edge to it, its
    millimetres written beside it as SolidWorks writes a sketch's dimensions (`faceMarks`; `Viewport.setLabels`: words
    over the view, placed each time it draws). Groups: **Face** (which, of which box, how big); **Where** (From left /
    right / Middle and the mm, up and across - changing which edge keeps the spot - and In the middle); **Shape**
    (Round or Square, its diameter or side); **Cut or add**: **Cut hole** (through all, or Depth), **Add boss**
    (Height; the box's colour), **Text here** (1 mm out; upright on a wall, along the view's right on a top - Text
    opens). Each puts the part beside the box in the tree - in its group, so a hole cuts what the box is in - kept on
    the face (`on`), picks it and opens its tab. The tab's settings stay from one face to the next.
  - **On the face** (the Part tab, for a part kept on a face): its distances as in Where, Through all and Depth (a hole)
    or Height (a solid), and **Free it**: placed by its own numbers again, where it is. Its distances show on the model
    while it is picked. Size, centre and turn folds first there (its centre and turn follow the face).
  - **On a face** (0.97.0) onto a box's face now keeps the part there as well (its depth its size z less the 0.2 mm in
    the face, as before; a text upright as the Face tab sets it); onto another shape's face it is placed as before, free.
- **Insert, Part, Lines (0.94.0).** Søren, with the editor beside the chat: "Shapes skal hedde 'Insert'. Når man klikker
  på en Part, så skal parts menuen komme frem. Parts menuen skal også inkludere Size, place, arrange. (alle på en tab).
  Hvis man klikker på en streg, så skal menuen Lines komme frem, (edges i dag). Under lines, skal jeg have mulighed for
  at trykke 'Resize' på en linie, og så skal der komme en input box op, hvor jeg kan taste den længde ind jeg vil have.
  Enter laver det om." So "resize" (0.92.0, read then as a fillet's size) means a line's length.
  - **A click picks what it is on**: right by one of a part's own lines - within 7 pixels, measured in the design
    (`nearestEdge` now to the lines `edgeLines` draws: a rim round, an outline's corners, every copy; `mmPerPx` at the
    spot) - the line, alone (Shift or Pick several: one more), and the Lines tab opens; elsewhere the part, the Part
    tab opens (the Text tab stays for a text). The line a click would pick is drawn amber as the pointer moves (not over
    the handles); picked lines are drawn green on any tab. A click on a part, or on nothing, unpicks the lines.
  - **Insert** is Shapes renamed. **Part** holds all a part has: name, solid or hole, colour; size, centre and turn as
    one small table (X, Y, Z across, keep ratio, its bottom's z); what its shape has of its own; Arrange - Onto the
    plate, Lay flat, Mirror (a menu: left-right, front-back, up-down), Pattern (a menu: Around, In a row, then its
    numbers); Duplicate, Hide, Delete. Several parts: Duplicate, Delete; Onto the plate; Group, Mirror; Align.
    **Lines** is Edges renamed, with Resize.
  - **The band folds** (`Band`, `Grp fold`): when a tab's groups do not fit, the ones marked to go first become one
    button each (a short name, an arrow), the group in its menu - Office's adaptive ribbon. Measured before paint: all
    open, then folded by their widths (a folded group counted 66 px, and one more folded while it still does not fit),
    again when the band's width or what it shows changes. Part at the editor's width beside the chat (834 px at 1440,
    741 at 1280) keeps its name and the table open and folds its shape's group, Arrange and Part.
  - **Menus in the ribbon are placed on the screen** (`MenuButton fixed`): the band scrolls sideways, so a menu in it
    was cut off at its bottom - Import's since 0.90.0 - and its place is shifted by left/right, not a transform, so a
    menu in a menu (Pattern in a folded Arrange) is placed by the screen too. They close when anything scrolls. Esc
    with a menu open closes the menu only (it unpicked the part too).
  - **Resize** (one line picked): a box over the view by the line's middle (a rim: its front), its length in it,
    selected - Enter sets it, Esc or a click away leaves it. `withEdgeLength`: a box's or wedge's straight line sets the
    part's size along it; a wedge's slope its run and rise alike (its angle kept); a cylinder's rim its diameter (an
    ellipse scaled alike), a cone's bottom rim its base keeping the top's own diameter, its top rim the top (not wider
    than the base); an outline's corners its thickness. The part keeps its bottom's z (it stays on the plate) and its
    middle across; X, Y and Z are its own, so a part lying on its side grows the way its line runs.
- **A hole's lines (0.95.0).** Søren, with his spare-parts box (a box, and a box hole "Innerum" 94 x 44 x 37 from 3 mm
  up, its top at the box's): "Jeg skulle gerne kunne vælge linierne inde i kassen også, så jeg kan lave fillet på dem".
  - **A hole's fillet rounds what it cut.** The cutter rounded on its upright edges leaves the pocket round inside
    corners, on its bottom edges a rounded floor edge - its edges inside the part. On its edges at the opening the
    cutter rounded cuts less there, so a lip is left round the opening (rounding the rim itself is a fillet where the
    hole meets the part: later). So a hole's lines are picked as a part's - clicked, by name, Resized - and Fillet
    and Chamfer go to those inside it only (`holeEdges`); the others are named in a toast. Take off takes off any.
  - **Inside or at an opening** (`holeEdges`; hub3d's `hole_edges`, the same): points 0.2 mm off the edge, out
    between its two faces (`edgeOutside`: along a straight edge at its eighths, round a rim at eight places, up each of
    an outline's corners - on the part and each copy). An edge is inside when on each of its lines one such point is
    inside the built solid (`insideMesh`: rays along +X, +Y and +Z, an odd number of crossings inside; the three vote,
    the point nudged off round numbers). A pocket's upright and bottom edges are inside, its top edges at the top face
    or above it are not; a shut-in void's are all inside; a slot across the top keeps only its long bottom edges; an
    outline cut out of a part's side has not every corner inside (its one name means them all). Whatever cuts is
    checked: a hole, or a part of a hole group.
  - **Clicking the lines inside a pocket.** The pointer's ray meets the hole's ghost first - it covers the opening -
    so `picks` gives that hit and the solid's own face behind it, the pocket's inside (its triangles the hole's, by
    `triPart`). Lines of the parts under the pointer (ghost and solid) and of every hole are looked at; one is under the
    pointer when the ray passes within 7 pixels of it on the screen (`nearestToRay`, over `mmPerPx` there - 0.94.0
    measured from the spot hit, which on a wall seen edge-on from above gave one pixel or two), and when it is not
    behind the solid (`seen`: a ray from the camera to it meets the solid no more than 1 mm - 2 pixels, when that is
    less - before it; a rounded or cut line its size more, its band counting too). An inside corner behind the front
    wall is not picked through it.
  - **hub3d**: `hub3d format` says a hole's fillet shapes what it cuts (a pocket's `{"vertical": 5, "bottom": 2}`, never
    its edges at the opening); `hub3d design` warns of a hole's fillet or chamfer at an opening - the lip - so the
    design is not READY.
- **Fillets and chamfers (0.91.0).** Søren: "Er det muligt at lave en funktion hvor man efterfølgende kan lave fillet
  på et kant/side?" - asked, he chose all three: the parts' own edges, also where parts meet, also on imported STLs.
  0.91.0 is the first: a part's own edges.
  - **The format**: `fillet` and `chamfer`, each `{edge: mm}`. A box's faces are top, bottom, front, back, left, right,
    a wedge's bottom, left, front, back, slope; a face's name means the edges round it, two faces' ("top-front") the
    edge between them, "vertical" the upright ones, "all" every edge; a cylinder's or cone's edges are top and bottom
    (its rims), an outline's "vertical" (or "corners") its points' corners. The readers take "Front_Top", "front top",
    "TOP-FRONT" for "top-front" and say names they do not know; spheres, text, meshes and groups have no edges of their
    own (said), and a box with a `radius` keeps it and drops them (said). Per edge the name that means it most exactly
    wins (the edge, then a face or "vertical", then "all"), then a fillet over a chamfer, then the larger size
    (`edgePlan`). `sides` makes a filleted box's, wedge's or outline's arcs rounder (default 32: 8 pieces to a quarter).
  - **The build** (`geometry.ts` edgePrisms, edgeProfile, roundCorners - hub3d's `_edge_prisms`... step for step):
    a box is the intersection of its outline seen along each axis, extruded, with the corners of the edges along that
    axis rounded or cut in 2D (only the axes that have one); where three fillets of one size meet, the cube of that size
    at the corner is cut away and a ball's eighth put there (a CAD corner - the prisms alone cross in creases); all
    twelve the same fillet is the box with a radius (the hull of eight balls). A wedge: its side triangle extruded,
    with its three corners treated, and slabs under its bottom, left end and slope with their front and back edges
    treated. A cylinder or cone: its half outline with its rims treated, revolved with its `sides` (scaled for an
    ellipse). An outline: every corner of its points and holes treated in 2D - a corner turning in rounds outwards.
    A fillet's arc has the 2D turn's share of a quarter's pieces; a size that does not fit (half a side where the other
    end is treated too, nearly all of it where not) is made smaller and said once. Every intersection is worked out
    where it is made, as the joins are; the parity test has 17 such designs.
  - **The editor**: an **Edges** tab - Fillet or Chamfer and a size; Top, Bottom, Vertical, All (a wedge's Slope, a
    cylinder's Both, an outline's Corners), which also drop the names they cover (All after "top-front" leaves "all");
    **Pick an edge**: click edges on the model - the spot is taken into the part's own frame (unmoved, unturned,
    unmirrored; a repeated part's copy found) and the nearest named edge gets the treatment, or loses it when it has
    that one; and the part's names now, each a button that takes it off. A box with All rounded (its radius, in Part)
    says to set that to 0; setting it clears the fillets. Holes' and meshes' edges say they cannot be rounded yet
    (a hole's can since 0.95.0, inside the part).
  - **Not yet**: edges where parts meet (the rim of a hole's opening, a wall on a base: on the built solid, a
    fillet's cutter or filler swept along the picked crease) and straight sharp edges of imported meshes.
- **Picking first (0.92.0).** Søren, 07:23: "Er det ikke muligt at vælge et enkelt bogstav og ændre på det ? altså ved
  at klikke på bogstavet ? Og hvis jeg så vil ændre på flere, så kan jeg vælge en mode for at vælge flere" - one letter
  bigger, or moved a little, or two of them - and at 07:25, with the Edges tab whose Pick an edge filleted at once: "jeg
  kunne også godt tænke mig at jeg FØRST vælger en streg, og så derefter vælger hvad der skal ske med den... (resize,
  fillet osv)". So, as in SolidWorks, what is changed is picked first, then what happens to it:
  - **Letters apart** (the Text tab, and Part's Text group): a text becomes a text part per letter, each just where it
    was - SolidWorks' Dissolve Sketch Text. `lettersApart` lays the text out as the build does (`textGlyphs`: each
    letter's outlines, placed), scales it as the build does (the whole text's ink box into its size), and gives each
    letter its ink box's centre - turned, mirrored and moved as the part is - as its `at`; its height as its size y, its
    width 0 (it follows the letter) unless the text was stretched (then the width it had); font, bold, italic, turn,
    mirror, colour, hole and hidden kept, a repeat's centre fixed where the text's was; named by its letter, all
    picked, the view focused (Esc, the arrow keys). Letters that touched (script) still do: the union is the same. In
    the file they are plain text parts - the assistant and hub3d need nothing new. The solid is the text's, to the
    file's 0.001 mm (tested: union with the text adds nothing, in seven designs).
  - **Picking several**: Pick several, over the view, makes every click add or take away a part, as Shift-click does
    (and in Parts too); Ctrl+A and Parts' Pick all pick every part. A click on a part that is one of several picked
    picks it alone (a drag moves them all). The Text tab for several texts changes each one: font, Bold, Italic,
    Capitals (each one's), spacing, lines. A new font or style keeps the capitals' height measured in the new font,
    so its file is loaded first (before 0.92.0 a font not yet loaded kept the size instead).
  - **Edges, picked first**: Pick edges (a tool: Esc stops it) - a click picks the edge nearest it (`nearestEdge`; an
    outline: its corners) or unpicks it, and the edge under the pointer is drawn amber as it moves; Top, Bottom,
    Vertical, All (a wedge's Slope, a cylinder's Both, an outline's Corners) pick or unpick those of the picked part.
    Picked edges are kept by part (several parts at once), drawn thick and green over everything (`edgeLines`:
    a box's or wedge's lines, rims round, an outline's corners upright, on every copy; `Viewport.setMarks`, three's
    screen-space lines) while the Edges tab is shown. Then **Fillet**, **Chamfer** or **Take off**, with the size beside
    them; a picked edge that has one puts its size in the field, and a new size **resizes** the picked edges that have
    one, each keeping its kind. The names the part had now are chips: a click picks their edges. `treatEdges` writes
    the part's names afresh (`compactEdges`): per kind and size the fewest names - "all", "vertical", a face, then
    single edges - none of two treatments meaning one edge, so the plan reads back the same whichever wins (tested on
    800 random plans, and by hub3d). Unpick all, or Esc twice, unpicks.
- **A mesh's own size, and cuts that go wrong (0.104.0).** Søren, 10:18, chat 335's export: "lav et hul i bunden, så
  der er plads til et fyrfadslys" - gemma 4 31B wrote the generated cone (43 x 43 x 100 mm) as a mesh part without
  `size`, both readers gave it every shape's 20 x 20 x 20, the cone was squeezed into a 20 mm cube, and every 38-40 mm
  hole cut it right across; it moved the hole up and down for 28 steps. "JA" to four changes:
  - **Its own size.** A mesh's `size` left out is [0, 0, 0], and a 0 there follows (`follows`: any of a mesh's three):
    `meshScale` / `mesh_scale` - a size given fills the file's own size there, a 0 takes the given ones' scale (their
    mean when they differ), none given: the file's own size. Three given fill that box as before, stretched if they
    are not its proportions. Read with the design's folder (`read_design(text, folder)`, `hub3d design` and
    `design`) or, in the editor, once the file is loaded (`readDesign(text, own)`; `ownSize` from the loaded meshes,
    `meshExtent`), the 0s are worked out into numbers before anything else uses the size - mates, faces, a left-out
    `at` (on the plate: z = its height / 2). Read without (the editor before its file has loaded, the tests), they
    stay 0 and both builds work them out the same. The editor reads the design's text again once its files are loaded
    (`fitLoaded`) when nothing has changed since, else fits just the sizes (`fitMeshes`); it writes them as numbers at
    its next save. A part's size from the file is its corners as 32-bit floats, as both builds read them.
  - **hub3d design says each mesh** (`_mesh_lines`): "mesh cone: cone_holes.stl, 43.2 x 43.3 x 100.0 mm - its own
    size" (or "1.5 x its own size"); stretched more than 1 % between axes, the line says by how much and a `!` line
    says how to keep its proportions ([0, 0, H], or no size).
  - **model3d_generate's result** has the design's part for what it made: `{"id": ..., "shape": "mesh", "file": ...,
    "size": [0, 0, H], "at": [0, 0, H / 2]}` - its height, proportions kept.
  - **Cuts that go wrong** (`cut_warnings`, from what `build_design` keeps of each list's solids and holes): a hole
    whose box covers a solid of its list in two of X, Y and Z ("hole candle_hole is wider than cone in X and Y (40 x
    40 mm over its 20 x 20): it cuts all of cone from z 0 to 10 - right to cut it flat, but for a hole in it one of
    their sizes is wrong"), or in all three (it cuts all of it away - said even when nothing is left to print); and
    holes that leave a solid in more pieces than it was ("hole candle_hole cuts cone into 2 pieces (z 0 to 8.6, z 15
    to 100)" - the same hole on the cone at its real size, through its tapering wall). At most three said. Only in
    `hub3d design` - in the editor a stretched part or a cut is the user's own doing.
- **A sketch on an imported mesh's flat face (0.107.0).** Søren, 11:41: "det skal være muligt at ændre en importeret
  stl fil til en part, så jeg kan redigere den... Tag lysestagen som et eksempel"; asked what editing, he chose a
  sketch on its faces (of: a sketch on its faces, a hole or boss dimensioned on a face, rounded edges, cutting it in a
  plane). In Select a click on an imported mesh (a solid, not a hole) that lands on a flat face opens the Face tab:
  `flatFaceAt(built, tri)` takes the clicked triangle (`Hit.tri`, the solid's own) and gathers the triangles of its
  part in its plane - normals within half a degree, corners within 0.02 mm - joined to it along their edges; at least
  4 mm2 (`MIN_FLAT`), else it is a curved surface's facet and the click picks the part as before. Its middle is the
  area-weighted one, N its outward normal, V world up on a wall (U = V x N), U world X on a floor or ceiling (V = N x
  U); its outline (the edges no other of its triangles has, chained) is drawn, and its straight edges - corner to
  corner, every point within 0.05 mm of the line, at least 1 mm - are the face's edges in the sketch (`PlaneFrame.edges`,
  `faceEdges`): snapped to with their middles and the face's middle, and measured to by Dimension. The Face tab
  (`FlatBand`) says its size and area and has Sketch: a `SketchPlane` of kind "flat" carries the frame and outline as
  picked, and the view turns straight at it (`lookFrom`). Extrude stands each region out of the face from 0.2 mm
  inside the mesh (one piece); Cut goes into the mesh from 0.2 mm outside, so deep or through all (`reach`). The parts
  are outlines placed where the face was - unlike a box face's, not kept on it (a mesh's face has no name to keep):
  the mesh moved, they stay; a change to the design lets a picked flat face go. To reach a face underneath, the
  plate's sheet is hidden while the camera is below it (`Viewport.render`), its lines left. The candle holder of chat
  335: its bottom is one flat face, 1,192 mm2, 40 x 40 mm (round: no straight edges), found in about 60 ms among its
  300,000 triangles.
- **The other parts' edges in a sketch, Undo back to the sketch, any part's face (0.108.0).** Søren, 17:13, a rectangle
  sketched in front of a box with a red line toward it: "Man skal kunne lave en dimention til den anden del"; 17:15:
  "Når jeg trykker undo efter jeg extruder, så skal den gå tilbage til sketchen"; 17:20, the Sketch menu's "On a box's
  face" greyed out over two parts made from sketches: "Hvorfor kan on a box surface ikke vælges her?".
  - *Edges of other parts.* When a sketch opens, `modelEdges(built, frame, ownEdges(frame))` takes the built solid's
    sharp edges (faces meeting at more than 20 degrees) and open ones, lays them into the plane along N, joins the
    bits on one line (direction to 0.1 degree, offset to 0.02 mm; spans 0.01 mm apart are one), drops those under
    3 mm (`REF_EDGE` - a round part's facets seen from above) and those on the face's own edges, and keeps the 400
    longest. They go in `PlaneFrame.refs`, after the face's own edges in `faceEdges`: Dimension measures to them as to
    a face's edge (`SketchDistance.to.edge` counts own edges first, then refs; the one under the pointer lights up
    with the distance it would make) and their ends snap. Not drawn on their own: the parts show - and from 0.109.0
    the sketch is seen square on, so a part's edge is where its ref is (with 0.108.0's perspective a box 20 mm deep in
    front of the plane showed its edge 2.4 mm off its ref - measured in the headless browser). Only straight edges: a cylinder seen from the side gives its top and bottom (its facets seen
    edge on are bits of one line - kept since a bit only has to be longer than 0.001 mm to have a direction), not its
    sides (smooth, no edge). Kept with the sketch: what the parts were when it opened.
  - *Undo back to the sketch.* `endSketch` keeps the sketch with the design it was made on (`sketchBefore`, a WeakMap
    keyed by that design object); `undo` landing on such a design opens the sketch again (`reopenSketch`: its shapes,
    distances and own undo list, nothing picked, the view turned at it - `lookAtSketch`, shared with Start and Look at
    it); `redo` from it closes the sketch (the parts come back). While sketching, the header's Undo is the sketch's
    own (as Ctrl+Z always was) and Redo works only to put back the Extrude or Cut undone (`redoesSketch`; Ctrl+Shift+Z
    and Ctrl+Y too - before, Ctrl+Shift+Z in a sketch undid).
  - *Any part's face.* The Face tab's flat face (0.107.0) is no longer only an imported mesh's: any solid part's
    (`solidPart`: not a hole, not a group), a text's excepted (its Text tab). A round part's round side is not a face:
    for a cylinder, a cone or a sphere of more than 12 sides a flat face whose outline has at most four corners
    (`outlineCorners`: turns of more than a degree, a point given twice counted once) is a facet - the click picks the
    part as before; their flat ends (64 corners) are faces. Insert, Sketch has "On a part's face": the Sketch button
    stays lit and the next click on a flat face starts a sketch there - a box's face as its Face tab does (kept on the
    box), any other flat face as kind "flat" (`sketchPlaneAt`, `flatPlane`); a round side says so, Esc stops.
  - *Zoomed to the face.* Søren, 17:32: "når man gør det, så skal den zoome up til den flade, og så skal man kunne
    tegne på den". A sketch on a face - a box's, any flat one - turns the view straight at it and fills the view with
    the face (`lookAtSketch`: the box round its corners or outline, `boxOfPoints`; at least 10 mm across, as
    `lookFrom` has it), not with its part; on the plate and the planes it is Top, Front or Right as before.
- **Extrude and Cut ask how far; on a face, one part (0.109.0).** Søren, 17:32: "Når man vælger Extrude, eller cut,
  så skal den spørge hvor meget den skal extrude. ... og så skal man kunne extrude /cutte den nye del... Bagefter så
  skal det hele ende med kun at være EN part".
  - *Asked.* Extrude and Cut in the sketch's band no longer use fields beside them (Thickness, Cut through all, Depth
    are gone from the band): pressed, they open a box over the sketch (`asking` {cut, mm, through}; `.v3d-askbox`,
    pinned with `Viewport.pin` at the far corner of what is closed, on the plane - the dimension box's pin, never open
    at the same time) holding the last thickness or depth (`sketchMake`, remembered when made). The view turns to look
    at the plane 40 degrees off straight, toward the Fit view's front, right and above (`angledFrom`), taking in the
    closed shapes and as far out of the plane (`regionsBox`) - looking straight at a plane an extrusion does not show,
    so SolidWorks turns too. Meanwhile the preview is what will be made, so thick or so deep (`sketchParts` as Extrude
    or Cut would call it, the rest faded; a cut grey); typing changes it. Enter or the box's Extrude/Cut makes it, Esc
    or Cancel goes back to the sketch as it was (its tool, looking straight at it); nothing draws while it is open (the
    tool is Pick; taking a tool closes the box, as does the sketch losing what is closed).
  - *One part.* On a part's face (a box's, or any flat face) what Extrude or Cut makes joins that part (`joinTo`):
    beside it in its group when it is in one - the group is the part - else the part and what is made go in a new
    group named as the part (`group`, its name `label(part)`), placed where the part was; that group is picked. A hole
    in a group cuts that group alone - so a Cut on a lid's top no longer cuts the box under it, as SolidWorks' cut is
    a feature of its part. What is extruded takes the part's colour as drawn (grey when it has none). On the plate and
    the planes nothing changes: new parts of their own, a cut cutting everything. hub3d builds the joined design the
    same (the test builds both).
  - *A group folded.* In the parts list a group's parts are folded under it - a chevron with their number (a button
    with text, as Søren wants buttons) unfolds them; a part inside picked while folded, the group's row is marked
    (dashed). The fold is the list's own state, all folded at first.
  - *Square on, onto lines, backwards.* Søren, 17:57, a front-plane sketch over a part with the pointer on its top edge
    and the point off it: "Jeg kan ikke ramme den eksisterende streg når jeg vil lave min sketch ovenpå den eksisterende
    part"; 17:58: "når man extruder skal man kunne taste et - tal ind hvis den skal extrudere bagud". While a sketch is
    open the camera's angle of view is 1.5 degrees instead of 38 (`Viewport.setFlat`; the camera moves along its line
    so what is seen keeps its size) - as good as orthographic, as SolidWorks draws: a part in front of or behind the
    plane shows its edges where they fall on it. A point within 10 px of a corner still takes the corner; else within
    8 px of a line - the face's edges, the other parts' (refs), the shapes' sides (`lineNear`) - it lands on it
    (`onLine`): across a level or upright line exactly on it, along it to the whole mm counted as the sketch counts
    them (a box face's from its lower left corner); on a slanted one square to it. Extrude's box takes a thickness below
    0 on the plate and the planes (`backOk`): `sketchParts` stands the part behind the plane (`back`); on a face it would
    only go into the part, so the box says Extrude stands out of a face and Cut goes in.
- **Mates to the plate and edge to edge; mates in the parts list (0.110.0).** Søren, 17:16, a part mated under another,
  floating: "Man skal kunne mate til pladen så den ikke hænger oppe i luften"; 17:20: "Man skal kunne mate streger ...
  streger på 2 forskellige parter"; 17:21: "Man skal kunne se i parts listen hvordan de er mated".
  - *The format* (both readers, `readMates`/`_read_mates`; the writer keeps them): `"to": {"plane": "plate"}` - or
    "front" (y 0, looking -Y, as a sketch on it) or "right" (x 0, looking +X) - with a face, coincident or a distance;
    no concentric or edge to a plane. `"edge": "top-front", "to": {"part": id, "edge": "bottom-front"}` - an edge of
    its own box (named by its two faces, either first, any case - `edgeIn`, BOX_EDGES' order kept), coincident only,
    no mm; flip: running the other way. A part and a plane in one "to": the part. Not a text's edge on a side that
    follows its letters. Said as the other mistakes are, the same in both.
  - *Placed* (`solveMates`/`_solve_mates`): a plane is a fixed normal and point (MATE_PLANES) in the turn and the move,
    with no JOIN (nothing to be one piece with); an edge is an axis that is not the middle - turned like concentric
    (its direction onto the other's, or the other way with flip), then its middle moved onto the other's line along
    the two directions square to it (`across`); along the line it stays. A plane mate as the first does not make the
    part follow anything (`followed` needs a part); planes are never "not there".
  - *The editor*: Mate's first click right by one of a part's own box edges - the click's spot within 8 px of it, so
    the model reaches its box there - picks the edge (`mateEdgeAt`, `mateEdges`), before a face; the second must be an
    edge too. With a face picked first, a click on the plate (no part there; the ray onto z 0) mates it to the plate -
    flush when the face looks up - without moving it across (a plate has no spot to put it on). Mates has On the plate:
    the face of its box looking most down onto the plate (`mateOnPlate`; off when it is on it already). The menu's
    rows read edge and plane mates (twelve edges, the three planes). The parts list shows each part's mates under it,
    in words (`mateWords`: "bottom on the plate", "bottom-front on Blue's top-front", "top 2 mm from Lid's bottom"),
    amber when not met (with why), a Delete on the line - a click picks the part. Seen in the headless Chrome: a box
    at z 25 On the plate, then another's bottom-front edge clicked onto its top-front edge - on its line, z and y
    exact, along it where the click was; both lines in the list.
  - *Not done*: the front and right planes cannot be clicked in the editor (no plane shown) - the menu's plane select
    and the assistant reach them; an edge of a part's real shape that is not its box's (a sketch's slanted side) is not
    an edge to mate.

### Workflows (0.67.0)

- **What.** The owner's own ComfyUI workflows (Settings → Models →
  Workflows, `app/workflows/`), run by the assistant with `workflow_run`.
  Upload the editor's JSON (as sites share them), the API format (also
  `{"prompt": ...}`), or a PNG/WebP ComfyUI saved (its "prompt", else its
  "workflow"). Stored in `data/workflows/<id>.json`: the graph in API format,
  the file it came from, where its model files come from, and its inputs.
  The owner's alone, like LoRAs: the routes refuse people, and the tool is
  only in turns without a device.
- **The editor's format to the API format** (`convert.py`): a port of what
  ComfyUI's own editor (frontend 1.55) does when it queues - subgraphs
  opened into "outer:inner" ids (a subgraph node's own values for the inputs
  that feed widgets inside, in the older files' order, or by inner widget
  with "proxyWidgets"), bypassed nodes passed through by type, muted ones and
  notes left out, reroutes followed, primitive nodes' values put in, dynamic
  combos' chosen options with their own widgets ("format.codec"), a seed's
  control and an upload button's value skipped, `widgetType` for inputs of
  several types, list values wrapped as `{"__value__": ...}`, missing widget
  values from their defaults. Widget values are matched to inputs with
  ComfyUI's own node list (`/object_info`). Checked against the real editor
  run headless on ComfyUI 0.42.3's 304 local templates: 246 identical, 7
  differ only where it does not matter (a 3D viewer's camera, ids the editor
  renumbers, nodes inside a bypassed subgraph that nothing uses), 50 need
  custom or paid nodes and are refused with their names. Ten of them are the
  tests' cases (`tests/fixtures/workflows.json.gz`). A file is checked for shape
  first; more than 5,000 nodes once subgraphs are opened is refused (a few
  KB of nested subgraphs can make millions).
- **What it needs and offers** (`inspect.py`): node kinds this ComfyUI lacks
  (refused at upload - the Hub runs only ComfyUI's own nodes: no custom
  nodes, no ComfyUI-Manager, no internet for ComfyUI); model files not on the
  disk (a COMBO value with a model extension that ComfyUI does not list),
  with their folder and a Hugging Face link when the editor's file names one
  (`properties.models`, as the templates have it) - Download files puts them
  in `models/comfy/<folder>/` through the same download queue as the models
  (`Downloads.enqueue_files`, under the name `workflow:<id>`); not where a
  catalog model's file goes unless it is the same file. What the assistant
  may set, on by default: pictures, sound and video (inputs with an upload
  button), the prompt and the negative (text a text encoder reads - or that
  reaches one through switches, a prompt-writing model's prompt), seeds, and
  width/height/length/seconds. The rest the owner opens with Show all.
- **Running** (`runner.py`): the call's values into the graph - text, numbers
  held to the node's limits and steps (integers stay integers: seeds go to
  2^64), choices among the node's, pictures/sound/video uploaded to ComfyUI's
  input folder (and deleted after); a seed not given is random, unless its
  author fixed it in the editor. Through the scheduler (`comfy`), then
  `Comfy.run_any` returns every file the nodes saved - pictures, video
  (animated), sound, 3D - with previews only when nothing was saved (many
  templates end in a preview). Saved under `workflows/` in the working
  folder; pictures are shown, video and sound play under the answer.

### Movies (0.72.0)

Søren asked how to make short family cartoon reels - at most 30 s each, four
characters from his LoRAs and a cartoon LoRA - then: "Does it make sense to
make a Movie workflow section that can do this? With checkpoints?" A chat
cannot do it well: the picture menu's LoRAs are the owner's (0.59.0), so the
assistant cannot switch them per shot, and an episode's 25 pictures, 6 clips
and the sounds would all go through the model's context. Movies is a page of
its own (the menu's Movies; `app/movies/`, `views/MoviesView.tsx`), the
owner's alone like LoRAs and training - until 0.111.0: everyone's, with
Characters (below).

- **A series** (`data/movies/<id>/series.json`, its files beside it) holds
  what every episode shares. Since 0.115.0 the new-series form asks for its
  style (`STYLES`: cartoon - the words it always had - or photo, "photo-real,
  natural light, realistic textures and colours, 35 mm photo") and its format
  first (Søren, 2026-12-04, at a cartoon living room he had described as
  real: "Hvorfor laver den cartoons? Kan man vælge det?"); an app that sends
  only a name gets the old defaults. Its look: the picture model (default Settings'),
  a style LoRA and its strength, style words (on every picture and clip),
  the format (portrait 720×1280 for reels, landscape, square), how many
  pictures to choose from (1-4), the video model and quality, the longest
  episode, the lines' language and the storyboard rules. Its cast (at most 8):
  name, looks, a LoRA and its strength, and a character sheet - the whole
  figure front on, on grey - chosen from pictures made with the character's
  LoRA and the style LoRA. Its sets (at most 12): a picture of each place,
  empty, made with the style LoRA.
- **An episode** goes through four checkpoints; each stops for the owner and
  goes on from there whenever he comes back, because every result is stored:
  1. *Storyboard*: the chat model (Settings' default, through the queue,
     without thinking, the answer held to a JSON schema) writes the shots
     from the premise, the cast's and the sets' names and looks, and the
     rules - each shot's seconds (1-10), set, characters, picture (the first
     frame, for the picture model), motion (for the video model), sound and
     lines in the series' language. Names not in the series are left out,
     and said. The owner edits, adds, moves and deletes shots, then
     approves; writing it again replaces the shots (asked first).
  2. *Keyframes* (only once approved): pictures to choose from for each
     shot. A shot with one character - "a new picture" - gets that
     character's LoRA and the style LoRA, the character's and the set's looks
     in words. A shot with two or more is combined (`image_edit`'s graph):
     the set's picture first (the result takes its shape) and the characters'
     sheets after it - FLUX.2 klein reads six - with the style LoRA only:
     LoRAs of several people in one picture blend their faces. A shot can be
     set to either way; combining without any picture yet falls back to a
     new picture, and the page names what still has none. A picture model
     that cannot change pictures (Z-Image, ERNIE, Chroma, SDXL) never
     combines: `image_edit` would hand the change to another model, without
     the series' LoRAs.
  3. *Clips*: each chosen keyframe animated (Wan, picture to video) with the
     shot's motion and the style words, at the shot's length; the owner keeps
     each, or makes it again - the three takes before stay a click away.
  4. *Preview*: the clips joined in order, silent, at the first clip's size
     and frame rate - ffmpeg in the sandbox (`join_command`: scaled and
     padded into one size, one frame rate, H.264), in
     `workspace/movies-tmp/<token>/`, removed afterwards. The series' own
     folder is out of the sandbox's reach.
- **What a result was made from is stamped on it** (a hash): a keyframe's -
  the picture model as it is now (Settings' when the look names none), the
  rest of the look, the shot's picture, characters, set and way, each
  character's looks, LoRA and (combined) sheet, the set's name, looks and
  (combined) picture; a clip's - its keyframe, motion, length, style words,
  video model (Settings' when none is named) and quality; a sheet's and a
  set's picture's likewise; the preview's - the clips in order, and it is
  out of date too while one of them is. A change makes only what depends on
  it "before a change" (a clip also when its keyframe is), and "Keep as it
  is" accepts a result for the change. Nothing is deleted by a change.
- **Jobs**: one per character, set, storyboard, the keyframes and clips of an
  episode (a queue of shots - a shot asked for while it works joins it) and
  its preview, in the background through the scheduler: owner `movies`,
  priority normal (chats go first), the storyboard interactive. Each job's
  progress (shot, picture, step) is on the page, which asks every 2 s while
  something works; Stop cancels it (ComfyUI's job too). A failed shot says
  why on the shot and the queue goes on; a stopped or failed job says so
  until it runs again. Nothing is half-stored: results are written under the
  series' lock together with the files they point at, and files nothing
  points at go (pictures beyond the newest 12 per shot, sheet or set, the
  chosen one always kept). A restart forgets running jobs; what they had
  finished stays. The picture pipeline stores what it makes as uploads; a
  movie job takes their bytes and forgets those uploads again (the series'
  copies are what count, and deleting a series frees them). A storyboard is
  held to the series as it is when it is stored (a character deleted while it
  was written is not in it), and shots added by hand meanwhile are not
  replaced unasked. Nothing is made from an episode while its storyboard is
  written; a shot cannot be deleted while it is being made; a shot asked for
  while a job stops gets a job of its own. Numbers that are not numbers
  (NaN, infinity) are refused. A restart clears what a cut-off preview left
  in the workspace.
- **Sound and the cut (0.73.0**, Søren: "Continue with the rest";
  `app/movies/sound.py` makes them, `app/movies/cut.py` says what goes
  where):
  - *Voices*: each character speaks with one of the speech model's own
    voices for the lines' language (Settings' Danish or other speech model -
    Røst for Danish), with an expression (Chatterbox only), or with a clip
    of a real voice: an uploaded recording converted by ffmpeg in the
    sandbox, offline, in a folder of its own (`voice_command`: local files
    only, the first 30 s as 24 kHz mono WAV, at least 3 s of sound) and kept
    as `voices/<character>-<token>.wav`. The narrator - anyone not in the
    cast - has a voice of the model's own (Look). The lines' language is now
    one of the speech models' (a list); a language they do not know is said.
  - *Lines* get an id (`l` + 6 hex; lines from 0.72.0 get one from what they
    are, kept on the next save). The "voices" job speaks each line not
    spoken or spoken before a change (the speech service, on the CPU, no
    queue), every line of a shot, or one line again; its queue holds
    `<shot>:<line id>`, so an edit that moves the lines while it waits gives
    no take to the wrong line, and a take for a line whose words changed
    meanwhile is thrown away. Lines edited in the text box: one kept word for
    word keeps its id, take and time; a changed one in the same place keeps
    its id and time, not its take; a failed line says why on itself.
  - *Effects*: each shot's sound text (the storyboard now writes effects
    only - "no music: the theme plays under every episode") made by the
    sound model (Stable Audio) as long as the shot, through the queue.
  - *The theme*: the series' music (ACE-Step, instrumental, 10-180 s,
    default 40 s - a longer episode plays it again), versions chosen like a
    sheet; the first one made is chosen until another is.
  - *Stamps*: a line's take - its words, the speaker's voice and expression
    (or clip), the speech model, the language; an effect - its words, the
    shot's length, the sound model; the theme - its words, length and the
    music model. "Keep as it is" works for lines and effects too, one or all
    of an episode's (a new speech model makes every line "before a change").
  - *The cut* (only with every shot's clip and every line spoken): a
    timeline on the cut's frame grid (the first clip's rate; each shot as
    long as its clip in whole frames, so clips of another rate do not move
    what follows), each line by itself 0.3 s into its shot and 0.25 s after
    the one before - or where the owner puts it ("at", within the shot) -
    each effect at its shot (faded out at the shot's end), the theme under
    everything (faded in and out, ducked by the speech with
    `sidechaincompress`), speech bubbles (a yellow narration box for the
    narrator) or captions while a line is heard and until the next one
    starts, and an end card (the title on the last keyframe, blurred and
    darkened). `render_overlays.py` draws the bubbles and the end card with
    Pillow and DejaVu in the sandbox - the Hub's own image has no font with
    æ, ø and å - and `cut_command` renders the film with ffmpeg (H.264 and
    AAC 48 kHz, `+faststart`) in `workspace/movies-tmp/<token>/`, removed
    afterwards; the result is read back without following a link. The cut's
    settings (text on screen, end card, theme on or off, three volumes) are
    the episode's. The film is up to date while it is made of everything the
    episode has now - every shot, effect and line, spoken or not - each of
    them up to date; the page says what dated it, and keeps the silent
    preview a click away.

### Characters (0.111.0)

Søren, with nine pictures of a nisse from a chat - nine different nisser in one costume (age, hair, freckles, the
hat's shape; one doll-sized in a boot; all in the same warm living room): "Er det muligt at lave en lora ud fra det,
som jeg kan bruge til at lave en video, med tale?" - "Skal der være en sektion i movies, hvor man kan oprette
karakterer måske med et enkelt prøvebillede først, og så hvis figur/personen/dyret er godkendt, så kan den lave
billeder nok til at lave en Lora?" - and Movies, with the LoRAs made there, for everyone on the Hub, other people's
too. Told him: a LoRA learns what its pictures share, so nine faces give an average that drifts from shot to shot,
and the room gets baked in; the pictures must be one character, made from one picture. "Ja byg det gerne".

Characters are Movies' library (the menu's Movies, tab Characters; `app/movies/characters.py`,
`character_routes.py`, `views/CharactersView.tsx`), `data/characters/<id>/character.json` and `pics/`, out of the
sandbox's reach. Four stages, each stopping for the owner, each result stored:

1. **The anchor.** Four pictures from the words (`CASTING`: the whole figure, front on, on light grey; 896x1152,
   portrait, so the face is big enough to keep) with the character's picture model (Settings' unless it names one),
   or a picture of one's own (turned upright, at most 1536 px, as PNG) - a drawing, a picture from a chat, a photo.
   One is chosen. Choosing another anchor gives it a new `anchor_id`: what was made from the one before is "old
   anchor" (not deleted), and "Make the missing" makes it again.
2. **The pictures** (`RECIPE`): 24 changes of the anchor - five turned round on grey (front, three-quarter both
   ways, profile, back), eight faces and expressions (laughing, talking with the mouth open, surprised, sad, grumpy,
   a face in profile, talking with a gesture), eight poses and places (waving, holding a present, on a chair,
   walking, running, on the floor, pointing, jumping) and three of light and camera (night, a summer garden, from
   above). Places are plain or ordinary: a LoRA learns the background too, so no place repeats, and grey and white
   ones carry the figure alone. Each is `image_edit`'s change with the anchor as its one picture (`pipe.edit`: a
   model that cannot change pictures hands it to one that can), prompt `SAME` - "The same character as in the
   picture: <name>, <looks>. Keep the face, age, proportions, clothes and colours exactly as in the picture." - then
   the recipe's words. Always from the anchor, never a change of a change (they drift). A job with a queue of slots,
   as Movies' keyframes; "Again" for one. A failed one says why on itself, and the queue goes on.
   **The check**: the chat model when it can see (Settings' default, as Training's captions) gets the anchor and one
   picture and answers `{"same", "why"}` (a JSON schema, no thinking, through the queue at priority normal); one it
   finds is not the same character is dropped - unless its owner kept or dropped it already (`keep_set`). Only
   pictures not checked yet. The owner keeps or drops any picture in the end.
3. **Training**: the kept pictures (10 at least - `MIN_KEEP`; 20 or more is better) as a training of the new kind
   `character` (Training's `KINDS`, category Characters, `content` like a person, lr 1e-4), each captioned with its
   recipe's words: `<trigger>, <words>` - the pose, the framing, the place, never the character itself, so the
   trigger word takes the character (better than a vision caption here: the words are what was asked for, and cost
   no card time). The trigger is made up from the name (`make_trigger`: "Nissen" -> "nissenq7k"). The base is the
   klein its picture model needs (`BASE_OF`: 4B, 9B - the 9B base too - or 9B uncensored, whose captions its own text
   encoder reads), or one chosen. Samples (`SAMPLES["character"]`): the whole figure on grey, talking in a close-up, a
   new place from the side. A new training replaces the one before (its LoRAs stay in the list).
   **Whose time**: the admin's starts at once (`Training.start`, the whole card through the queue). A person's waits
   for the admin - "Waiting for you" at the top of the admin's Characters: Train now, Tonight or Decline (a note).
   Tonight: `Characters.tick` every minute (a startup hook, as persona tasks) starts each between 01:00 and 06:00
   local time (`local_tz`); they queue for the card one after the other. One that does not start goes back to
   waiting, with why. Chat 251 waited 5 h 49 min behind a training: hence the admin's say. The owner can take a
   waiting one back (its training goes) or stop a running one (its checkpoints stay, to choose from).
4. **The LoRA**: a checkpoint chosen by its samples (`Training.use`) is the character's LoRA. The character's page
   serves the samples itself (`/characters/<id>/sample`): Training's routes are the admin's.

- **Whose**: a character is its maker's (`owner`, `owner_name`, `member`), shared with everyone by default - a
  character from an uploaded photo marked "a real person" starts private, with a word on sharing it. A person sees
  their own and the shared ones and changes only their own; the admin sees and changes all (to decide on a training,
  and to help). People's lists say "Shared by others", the admin's "Other people's".
- **In a series** (`studio.py`): Cast, "A character from Characters" adds a cast member with `character: <id>` - its
  name (the series can rename it), looks and LoRA, and the character's sheet (its recipe's front picture when kept
  and made from the anchor as it is now, else the anchor) copied into the series as a chosen variant (`from:
  character`). `Studio.load` gives a linked member the character's looks and LoRA each time, so a LoRA trained later
  reaches the series by itself (and makes what depended on it "before a change" - the stamps say so). Its looks and
  LoRA are not changed in the series (400); "Let go" keeps it there as it is, on its own. A character deleted from
  Characters is let go in every series first (`detach_character`): its LoRA, looks and sheet stay. A shared character
  made private stays in the series that have it.
- **Not verified on the card**: how well klein keeps a character over 24 changes of one picture (the likeness of the
  profile and back views especially), how often Qwen3.8's check is wrong, the training's time on klein 9B (4.4 s a
  step was klein 4B), and whether LoRAs trained on these synthetic pictures pull the model toward their grey
  backgrounds. The recipe's words are English (klein's text encoder reads English best); the places are ordinary on
  purpose. The list Søren got in the chat for doing it by hand had snow in five places, for a nisse; the recipe
  leaves the season out, to fit any character.

### Movies for everyone (0.111.0)

Movies was the owner's alone (0.72.0). Since 0.111.0 a person's app has Movies in its menu (`PersonApp`: the same
`MoviesView` and `CharactersView`, by the path) and the gate lets people reach `/hub/api/movies` and
`/hub/api/characters`:
- A series has an `owner` (a user id); one from before has none and is the admin's. Each user lists and opens only
  their own (`Studio.owns`, the routes' `_s`: another's is a 404 - the admin's included). A person's series lives on
  the Hub like the owner's (`data/movies/<id>`): its pictures and clips cannot live on a phone.
- LoRAs: a person picks only those people may use in Movies (`Studio.allowed_loras`) - the LoRAs the admin marks
  "People may use it in Movies" (Settings -> Models -> LoRAs, `movies` on the entry; meant for a style, not a real
  person's LoRA) and the LoRAs of the characters they may see. The options list only those; setting another is a
  400. The LoRA list and the chats' picture menu stay the admin's.
- **Whose time on the card**: `as_actor` (a dependency of both routers) sets `ACTOR` and, for a person,
  `gpu/scheduler.JOB_META` = `{"user_id": ...}` for the request; jobs it starts are asyncio tasks, which copy the
  context, so every GPU job of theirs - pictures, clips, the storyboard, the check - carries their user id: Settings
  -> Usage counts it as theirs and the queue shows them their own jobs. A person's character training gets it as
  `Training.start(meta=...)`. The owner's Movies jobs count as before ("movies").
- Not built: sharing a series, or the admin seeing people's series; a person's quota on the card.

### Talking shots (0.112.0)

The question that started Characters ended "... som jeg kan bruge til at lave en video, med tale?" A LoRA keeps a
face from shot to shot; it does not move a mouth. Until now the storyboard rules kept speakers off-screen or seen from
behind ("the video has no lip sync"). A talking shot's clip is made by Wan 2.2 S2V instead of the picture-to-video
model: the keyframe moved by the speaker's voice - the mouth, the face and the body.
- **The model** (`wan2.2-s2v-14b`, Settings -> Models -> Video models): Comfy-Org's repack - the 14B S2V model in 8-bit
  fp8_scaled weights (16.4 GB) and wav2vec2 large English in fp16 (631 MB, ComfyUI's `audio_encoders` folder, made by
  `start.sh`), with the umt5 text encoder, the Wan 2.1 VAE and the t2v high-noise lightx2v 4-step LoRA it shares with
  the 14B pair - beside those only the two files download. Ability `s2v`: `VideoPipeline.installed()` without an
  ability leaves a speech-only model out, so the assistant's video tool never sees it; Settings' video choices list
  models by `t2v`/`i2v`.
- **Why S2V**: it is in ComfyUI's own nodes (nothing to add to the image), its weights are the same family and format as
  the 14B pair the Hub already runs, and it makes the clip from the keyframe with the voice rather than painting a
  mouth onto a finished clip afterwards.
- **The graph** (`workflows.wan_s2v`, from ComfyUI's template `video_wan2_2_14B_s2v.json`, workflow_templates 0.11.93):
  `UNETLoader` -> (fast: `LoraLoaderModelOnly`, the LoRA at 1.0) -> `ModelSamplingSD3` shift 8; `CLIPLoader` (wan);
  `LoadAudio` -> `AudioEncoderEncode` (`AudioEncoderLoader`); `WanSoundImageToVideo` with the keyframe as
  `ref_image`, 77 frames -> `KSampler` (fast 4 steps cfg 1, full 20 steps cfg 6; uni_pc, simple). Each further chunk:
  `WanSoundImageToVideoExtend` on the latent so far (its length tells the node where in the voice it is) ->
  `KSampler` -> `LatentConcat` on t. The template's first-frame fix: the first latent frame doubled (`LatentCut` +
  `LatentConcat`) and the first three decoded frames dropped (`ImageFromBatch` from 3). n chunks make 80n - 2 frames at
  16 fps; a clip up to a quarter of a second short of its shot takes a chunk less (`s2v_chunks` - a chunk is minutes
  on the card) and the cut holds its last frame; when the chunks make more, the graph keeps the shot's frames. Decoded
  in tiles with the smaller-tile retry, as `generate()`; one progress bar over the chunks' samplers (`chunk_bar`).
- **The voice** (`Studio._talking`, `cut.voice_command`): the speaker is the first one in the picture with a line
  (`cut.talker`). Their lines' takes, each at its place in the shot (`cut.placed_lines` - the cut's timeline uses the
  same), are mixed by ffmpeg in the sandbox (offline, in a folder of the job's own) into one mono 16 kHz FLAC as long
  as the shot, silent where they do not speak; `VideoPipeline.speak` uploads it with the keyframe and both leave
  ComfyUI's input folder afterwards. The talking clip has no sound of its own: the cut lays every line in at the same
  times as before, so the lips meet the words; other characters' lines and the narrator's are heard over it.
- **A talking shot** (`shot.talk`, the shot's tick box). `talk_state`: off; no_model and no_speaker - a plain clip from
  the picture; unspoken - its speaker's lines are not all spoken; ready. A talking clip asked for before its lines are
  spoken is refused with why; Make the missing leaves such shots and makes the others (the page says which wait). The
  clip's stamp gains `talk_stamp` - the model, the speaker, each of their lines' id, take and place - only on a talking
  shot, so other clips' stamps are unchanged: a line spoken again or moved makes the talking clip "before a change".
- **The storyboard**: with an S2V model downloaded the prompt carries TALK_RULE (a speaker faces the camera, one
  speaker per talking shot) and asks for `talking` on each shot; a shot talks when the model says so and someone in its
  picture speaks. Without one, NO_TALK_RULE keeps speakers off-screen - the sentence that was in the default rules
  (`OLD_RULES`), now the prompt's: `Studio.load` takes it out of a series' rules, the owner's other changes kept.
- **Checked here**: the graph as the Hub builds it accepted at ComfyUI v0.42.3's `/prompt` with the real file names;
  run on CPU with stand-ins (a one-block S2V DiT from ComfyUI's own class, a full-size random wav2vec2 large, a random
  Wan 2.1 VAE, a rank-4 LoRA, a test node for umt5's conditioning): one, two and three chunks, fast and full, gave
  MP4s of 78, 96 (two chunks kept to the shot's frames), 158 and 238 frames at 16 fps; the Hub's client showed the two
  chunks as one bar and left nothing behind. Not with the real weights; see §13.

### Personas (0.74.0)

Søren: "If i need a 'virtual personality' that i can chat with ... always
have that personality answer me ... like a sports women, or a housewife. Can
that be done with skills?" - "Yes. Do that.. also with memory". A skill or a
project's instructions can only add to the assistant's system prompt: the
model still reads that it is the assistant in SLQ Hub with tools, a working
folder and rules for work, and it slides back into answering like one. A
persona replaces that prompt. Personas are a page of their own (the menu's
Personas; `app/personas/`, `views/PersonasView.tsx`), the owner's alone like
Movies - the gate keeps people off the routes, and the routes refuse them too.

- **A persona** (`data/personas/<id>/persona.json`, its files beside it):
  name, role ("a marathon runner from Aarhus"), personality, how they talk,
  lines in their voice (examples copy the tone better than words about it),
  a greeting, a language (any the speech models know, or the user's own),
  a chat model (default Settings') and Answers: at once or thinks first
  (quick or think; no Extra - there is nothing to review). Switches: memory
  (on), the web, pictures, read the answers aloud (off).
- **A chat with a persona** is an ordinary chat whose settings name it
  (`persona`, set only by `POST /personas/{id}/chat`, which reuses an empty
  chat of the persona's rather than piling them up; the chat routes drop
  `persona` and `persona_memory` from any other create or change, and a chat
  with a persona cannot move into a project or be continued with the
  hand-over - its next chat starts from the persona's notes).
  `Agent.system_for` gives it `personas/prompt.py`'s prompt instead of the
  assistant's: who they are and how they talk, the greeting it opened with
  (shown at the top of the chat, never stored as a message - some chat
  templates refuse a conversation that starts with the assistant), what they
  can and cannot do, then the date, their notes and the titles of their last
  six chats with the owner (newest first, not this one, none where nothing was
  said), then the chat's condensed notes. The prompt says they are a character
  played by an AI model and may say so when sincerely asked - not to pretend
  to be a person. `Agent.persona_turn` gives each turn the persona's model and
  level, whatever the message asks for; `persona_engine` its tools only
  (`Engine.only`): `remember` with memory on, `web_search`/`web_fetch` with
  the web, `image_generate` and `view_image` with pictures - no files, code,
  MCP or subagents. No NOTES.md reminder, no independent review, no hand-over
  to another model (a stronger model would have to become the same person;
  a stuck turn ends in an answer instead), no cloud. The troubleshooting
  export's "next turn" uses the same two.
- **What a chat starts from** (`persona_memory` on the chat): the notes and
  titles as they were at its first turn, kept until the chat is condensed. A
  note the persona writes during a chat would otherwise change the end of
  the system prompt at the next turn, and llama-server would read the whole
  conversation again (its cache is a prefix); the chat has what was said
  anyway, and the next chat starts from the new note. A long chat is
  condensed with a prompt of its own (what was talked about, what the owner
  told, plans, promises, the mood - not the work notes' headings), and no
  NOTES.md is written for it.
- **Memory**: `notes.md`, one note a line, at most 6000 characters, in every
  prompt of theirs. The persona keeps it with the `remember` tool: add,
  replace or forget one note of at most 300 characters (longer is refused,
  not cut; a list mark is no part of a note; a note matched by `old` in
  several places is refused with the candidates; a replacement that is there
  already stays once; full means replace or forget first). The owner reads
  and corrects it on the Memory tab - saved only over the notes the edit
  started from (409 when the persona wrote meanwhile; the page keeps the
  owner's text, and Save again keeps it over what it showed). With memory off
  the persona neither reads nor writes notes and gets no titles of earlier
  chats. The owner's own memory (`/memories`) is the assistant's and stays
  out.
- **The picture**: four portraits from the role and the looks ("Portrait of a
  marathon runner ... Head and shoulders ...") with Settings' picture model -
  or, for a LoRA made for another kind of model, a downloaded model of its
  kind (none: refused before the queue) - at priority normal, chosen like a
  series' sheet; or a picture of the owner's (any Pillow reads, turned upright
  by its EXIF, kept as a PNG of at most 1024 px). The pipeline's uploads are
  forgotten: the persona keeps its own copies. The chat shows the picture over
  each answer, in the header and in the chat list.
- **The voice**: one of the speech model's own (for the persona's language;
  Danish when it writes in the owner's) or a clip of a real voice, converted
  like Movies' characters (`audio/clips.py`, ffmpeg in the sandbox, offline;
  `sandbox_job.py` now runs both). An answer is read aloud on the CPU like
  `speech_generate` (no queue: the speech service is not on the card) - its
  text without code, links, Markdown marks or emoji, at most 2000 characters,
  from the answer's first message to the owner's next one - as a job: `say`
  answers `{"making": true}` until the file is there and the page asks again
  (a long answer takes minutes on the CPU; a proxy in front of the Hub would
  give up on a request that waits). The file is kept in `said/` under the
  first message's id and a stamp of the words, voice, expression, model and
  language - the newest 200 - so it plays at once the second time and a new
  voice makes it again. With "Read the answers aloud" the page plays each
  answer when its turn ends (not a stopped one); one voice plays at a time,
  Movies' play buttons included, and a tap or key press unlocks the page's
  one audio element (Safari on a phone plays sound only from one). "Hear it"
  speaks the greeting.
- Deleting a persona deletes its folder, and its chats become ordinary chats
  (`clear_persona`: the assistant's prompt from their next message on).
- Known limit: a persona with the web can be talked into a note by a page it
  reads, as the assistant can into its memory; the owner sees every note on
  the Memory tab.

### Persona tasks and posts (0.75.0)

Søren: "I need to be able to give my persona tasks... like: At 7PM every
monday, Prepare a social media post with a picture or video about
something.. a comment on the news, that resembles the personas opinions, an
exercise statement, a breakfast picture and quote.. and then list the posts
for me to review" - and "i have a lora for her". Nothing is published: the
Hub has no account on any network, and a post nobody has read should not go
out under anyone's name. The persona prepares; the owner reviews, copies or
downloads, and posts it himself. `app/personas/tasks.py` (a mixin of
`Personas`), `views/PersonaTasks.tsx`.

- **A task** (`tasks` in persona.json, at most 20 a persona): a title, what to
  do in the owner's words, the days (0 Monday) and the time (HH:MM in the
  household's time zone - `TZ`, default Europe/Copenhagen - summer time
  followed), what the post has (a picture, a video, either, or text only -
  refused when no model of that kind is downloaded, when it is set and again
  when it runs), whether the persona may look things up for it (the web for
  that task's runs only, and without the question when Internet for the
  assistant is "ask": nobody is there to answer it), on or off. The next time
  is worked out when the days, time or switch change; a change of words keeps
  a time that is due.
- **The schedule**: a startup hook looks every 30 s. A due task starts once.
  After the Hub was off, the newest missed time counts: made up for when it is
  less than six hours ago (`CATCH_UP`), else left out, and the task says so. A
  task whose last run still works waits for its next time (and says so); a
  task that cannot start does not hold up the others. A run that a restart
  cut off says so at the next start (`working` on the task).
- **A run** happens in the task's own chat with the persona - archived: not
  one of the owner's conversations, never reused by Chat, not among the titles
  a persona's prompt lists; the persona page lists it under the task's name.
  The Hub writes `Scheduled task "<title>" - Monday 9 November 2026, 19:00:`
  and the instruction as a user message and starts a turn: the persona's
  prompt with a "Scheduled tasks" section (nobody is there to answer: do it
  alone, hand it in with post_draft, say something new each time - the earlier
  posts are above in the same chat), its model and level, and the tools the
  task needs - the persona's own, the web if the task has it, `image_generate`
  `image_edit` `view_image` for a picture, `video_generate` for a video, and
  `post_draft`. Each run starts from the persona's notes as they are then (a
  week has gone by), not the chat's first snapshot. A chat the owner is
  talking in is not written into ("Not started: its chat is working on an
  answer"); a "Scheduled task" message a restart left without an answer is
  replaced, not stacked.
- **post_draft** (`agent/tools/persona.py`; only in a task's chat, not in
  subagents): the post's text (at most 5000 characters) and up to four files
  from the chat's folder - pictures (png, jpg, webp, gif; Pillow verifies them;
  50 MB) or videos (mp4, webm by their first bytes; 500 MB) - read without
  following a link and copied into the persona's `posts/`. A task that needs a
  picture or a video refuses a post without one, with what to do. Handed in
  again in the same run, the new post replaces the draft. Posts are kept in
  `posts.json`: the newest 500, drafts never dropped.
- **Pictures of the persona itself**: in a persona's chats `image_generate`
  gets `me` where such a picture can be made (`Personas.me_way`): with the
  persona's LoRA on a downloaded model of its kind (the model the portraits
  use, the trigger word and strength), else as an edit of the chosen portrait
  ("The person in the picture, with the same face, hair and build: ...") when
  an edit model is downloaded; neither, no `me` and no word of it in the
  prompt. The prompt says when to leave it out (a breakfast table, a view),
  and for a video of itself: the picture first, then the video from it. The
  Hub's list of LoRAs for the assistant stays out of a persona's prompt.
- **A task's own LoRAs** (0.79.0, Søren: "can we add a second lora to the
  tasks ? If i want to add filter or something like that"): up to three per
  task (`loras`: `[{id, strength}]`, strength in the LoRA's range or null for
  its own; each once; one not in the Hub's LoRAs refused). They go on every
  new picture the task's chat makes, after the persona's LoRA - pictures of
  her and the breakfast table alike, through the same `loras` the picture
  menu uses, so their trigger words join the prompt and one of another
  family is left out with a note under the picture. A picture of her made
  from her portrait (an edit) gets them too; an `image_edit` of a picture
  does not (it has the look already). The image tool's text tells the model
  the task's pictures get them, and to leave their look out of the prompt.
  The task form lists the LoRAs of the persona's LoRA's kind (all, when it
  has none), with their strength; the task's card shows them.
- **The review**: the Personas page lists the drafts of every persona ("Posts
  to review"), each persona's Posts tab all of its posts. A post shows its
  pictures or video and its text: change the text, Approve (or back to
  review), Copy the text, Download, Another (the task runs now), its chat,
  Discard (its files go). The Tasks tab: when it runs next, the last error or
  post, Make one now, Change, on/off, Delete (not while it works). A persona
  is not deleted while one of its tasks works (409).
- Known limits: weekdays and a time only (no "first Monday of the month");
  nothing is made while the Hub is off beyond the six hours; with "either"
  the model chooses.

### Persona posts on Instagram (0.76.0)

Søren: "Are there tools where i automatically can upload to platforms, like
Instagram, tiktok ... when i approve the post?" - then "have the Hub post there
directly ... Post to TikTok by hand with Download for now", and "the labling is
done in the profile text". `app/personas/instagram.py` (a mixin of `Personas`).

- **Why straight from the Hub**: no service in between, no fee. Meta's
  Instagram API with Instagram Login posts to a professional account that the
  owner's own app lists as a tester - Standard Access, no App Review. (TikTok's
  API posts only privately until TikTok audits the app: by hand, with
  Download.)
- **The app**: the owner's, in Meta's developer dashboard. Its Instagram app ID
  and secret are kept in Settings section `instagram` (the secret masked like
  the other secrets, in no export), set on a persona's Posts tab, once for all
  personas. Meta is given the return address
  `<HUB_PUBLIC_URL>/hub/api/personas/instagram/callback` (HTTPS).
- **Connecting**: Connect Instagram sends the browser to Instagram's sign-in
  (`force_reauth`: the persona's account, not the one the browser is signed in
  with). Instagram sends it back to the callback - public in the gate (the
  address on the internet may have no sign-in of the Hub's), vouched for by
  the state (random, used once, 15 minutes, made by the owner's signed-in
  Connect). The code is swapped for a token (api.instagram.com), that for one
  good for 60 days (`ig_exchange_token`), the account read (`/me`: user_id,
  username) and kept in `data/personas/<id>/instagram.json` (0600; never in
  persona.json, never sent to the page); the browser goes back to the
  persona's Posts tab at the address Connect was pressed at (its Origin). The
  schedule renews the token when it is five days old (`ig_refresh_token`); a
  run-out or withdrawn one is marked ("connect the account again") and the
  cards stop offering to post. A renewal or a failure that took a while writes
  only if the account still holds the token it had: it never brings back an
  account the owner disconnected meanwhile.
- **Unified login (0.76.1)**: in October 2026 Meta stopped offering
  Instagram login to new apps ("API setup with Instagram login is not
  available for newer apps") - Søren's app, made on 4 November, had only
  "API setup with Unified login". Such an app belongs to a business portfolio
  and has a configuration (Facebook Login for Business; his: a system-user
  access token that never expires, an Instagram account as its asset,
  instagram_basic and instagram_content_publish among its permissions). With a
  configuration ID in the settings the Hub signs in through Meta's dialog
  (`www.facebook.com/dialog/oauth`: the app's ID - not an Instagram app ID -,
  `config_id`, `response_type=code` with `override_default_response_type=true`
  as the dashboard's own Login URL has it (0.76.2), `prompt=login`: Instagram
  or Facebook), swaps the code at
  graph.facebook.com with the app's ID and secret for the system-user token,
  finds the account with `/me/assigned_instagram_accounts` (the first, when
  there are several - the box says so) and posts through graph.facebook.com:
  the same containers and publishing. That token is not renewed (it does not
  run out); a withdrawn one says to connect again. Without a configuration ID
  the Hub uses Instagram login as in 0.76.0 (apps from before October 2026).
- **Posting**: Approve and post (or Post to Instagram on an approved post -
  each asks once more) approves the post and starts a job. Instagram fetches
  the files itself, from a public address: a picture is made a JPEG between
  4:5 and 1.91:1 (a taller one loses mostly its bottom), 320 to 1440 wide, at
  most 8 MB; a video is re-encoded by ffmpeg in the sandbox (H.264 4:2:0, 30
  frames a second - the video models make 16 or 24 -, at least 3 s: a shorter
  one holds its last frame -, the moov atom first, no edit lists, AAC: its own
  sound or silence). Each is kept as `posts/<post>-ig-<n>` while it is posted
  and handed to Instagram as a signed link,
  `/hub/media/persona/<id>/<file>?exp&sig` (two hours, an HMAC with the Hub's
  secret, only such names). One picture is a post, one video a reel (in the
  feed too), more make a carousel. The containers are asked about with a
  growing pause (Meta: not more than once a minute).
- **Published once**: the container that is published is kept with the post
  before it is published. When anything goes wrong after that - an error, a
  lost answer, the Hub stopping - Instagram is asked about that container
  (at once, or at the next start, in the background): PUBLISHED is posted
  (its id and link found among the account's newest posts by the caption),
  FINISHED is published on Post again with no new upload, anything else says
  to look on Instagram before posting again - and Post again asks again first.
- **On Instagram**: its id and link kept, the card says On Instagram with the
  link. It is not changed, put back to review or posted again; Discard takes
  it off the Hub only (Instagram's API cannot delete a post).
- **Checked before**: a caption of at most 2,200 characters (in UTF-16, as
  Instagram counts), 30 hashtags and 20 @names; a picture or video. A task's
  prompt gives those limits; its pictures are 4:5 by themselves (0.80.0), and
  the prompts of earlier runs are not shown to it (0.80.2).
- The review list on the Personas page has the drafts and the posts on their
  way to Instagram or that did not get there (`?status=review`).
- httpx writes each request's address to the log, and Instagram's GET
  requests carry the token in theirs (as Meta's documentation sends it): a
  filter on the httpx logger masks `access_token`, `client_secret` and `code`.
- Not built: Facebook Pages (asked about - they need a Page, not a profile,
  and the app Live, or posts are seen by its roles only), TikTok, a post at a
  later time, Instagram's AI label (no API field for it; Søren labels the
  account in its profile).

---

## 9. Libraries (multimodal RAG)

- **Ingest** is a background job. PDF, images, DOCX, Markdown and text are
  read with PyMuPDF and python-docx. Each page is rendered to an image, and
  its text is extracted and chunked.
- **Index.** Text chunks are embedded with `embed-text` on the CPU. Page images
  are embedded with `embed-vl`, on the CPU by default (slow, but it never
  disturbs a chat), or on the GPU as a background queue job that gives the card
  back every 90 seconds. Vectors are stored in SQLite as float16 (numpy
  brute-force search is enough at this scale).
- **Query.** The question is embedded for both indexes. The results are merged
  (reciprocal rank fusion) and re-ranked by `rerank` on chunk text.
- **Answer.** `library_search` returns the best passages with file and page,
  plus up to two page images of the best visual matches for the vision model,
  and asks for citations as (file, page). What the re-ranker calls irrelevant
  goes below page-only hits (scanned pages, pictures), which it cannot judge.
- **Use.** A library can be attached to a project or a chat. The agent gets a
  `library_search` tool.

---

## 10. Web UI

The layout follows Claude; the look is a control cabinet: RAL 7035 grey
chrome, white paper for the work, engraved label plates (Barlow Semi
Condensed), and indicator lamps with their IEC 60073 meanings - green
running, amber waiting, blue your action is needed (a tool asks), red fault.

- **Sidebar.** New chat, search (titles and messages), projects, recent chats
  by date, libraries, settings, help, and the GPU plate (what is loaded, slot
  lamps, queue; it opens the queue).
- **Chat.** Streaming markdown with code, tables and KaTeX maths, collapsible
  thinking, tool calls as a terminal strip (one row per call, expandable to
  input and output), approvals inline, artifact cards, task lists, a summary
  line per answer, retry and edit-and-resend. Finished steps fold into one
  row that says what they did ("Wrote SKILL.md, read it, edited it 2x");
  the step under way stays open below it, and a thought is headed by what it
  decided (0.46.0).
- **Not finished** (0.22.0). An answer stopped at the step limit or by the
  user says so in an amber bar - in its files card, or alone - with Continue
  under the last answer; a pressed Continue shows as a "Continued" mark
  (section 6, "Not finished, and Continue").
- **Files from an answer** (0.12.0). A card under the answer lists the files
  it made or changed in the working folder, newest first, whatever made them
  (a tool or a command such as ffmpeg). Each file gets its kind, folder, size
  and "new" or "changed"; sounds and videos play in the card and pictures
  show. Open puts it in the side panel (a PDF opens in a new tab), Download
  saves it, and Add to chat puts it in the next message. Over six files, the
  rest folds away. A person's card reads the files from the device.
- **Composer.** Attach, paste or drop files, files of the project (or the
  chat's folder) to put in the message, the model, the picture model,
  thinking (off, a little, normal, hard), libraries; the Skills button and
  "/" in the message for the chat's skills (0.23.0, §6 "Skills").
- **Side panel.** Artifacts (sandboxed iframe, versions, source, save to the
  folder) or the folder's files, with a search and a + on each file that
  puts it in the next message. It shows pictures, plays sound and video, and
  shows PDFs (served without the `sandbox` CSP the other files get, which
  the browser's PDF viewer cannot run under).
- **Project page.** Chats, files (tree, CodeMirror editor, upload, history and
  restore per file), settings (with the repository, 0.84.0), revisions; the
  repository's sync in the top bar.
- **Libraries.** Documents with indexing progress and a search to try.

Settings: models (download with progress, load, free the GPU, rename, order,
server parameters; the sound models in their own group, each marked CPU or GPU),
queue, people, usage (0.24.0, §3 "Energy and cost"), apps and keys (with
connection examples and CORS), assistant (agent, libraries, web, sandbox,
images, sound: the model for music, for sound effects, the voice models for
Danish and for other languages, and the last speech self-test's samples with
players), memory, MCP servers (and the tools you always allow), cloud, tests (0.21.0, §12: the
model and the cases to run, a live panel while a run goes - which case, what
it does, Open the chat, Stop - and the runs with each case's result, checks,
time breakdown and answer, Export and Delete; a case's chat says "Test" by its
title), system (services - the speech service with its threads and loaded
models - VRAM, disk, logs, theme, password).

On mobile it shows one column, and the panels become overlays. It is an
installable PWA (manifest, icons, a service worker that caches only the app
shell).

**An open page across an update (0.13.6).** A page runs the code it loaded
until it is reloaded, and a phone's tab can stay open for days. On 2026-10-24
a jingle had no player under the answer on Søren's phone - most likely a tab
still on a build from before the files card (0.12.0): the current build shows
the card at phone width. Every answer to the UI (`ui` and
`public` paths) carries `X-Hub-Version`; `api()` remembers the first one it
sees, and a different one later puts "SLQ Hub was updated to … - Reload" in
the toast corner until the page is reloaded (or the notice put away). The page
asks again when it comes back into view and when its queue stream reconnects
after a restart.

**A turn's stream on a phone (0.13.6).** A phone that sleeps or loses its
network breaks the turn's event stream. The browser reconnects on its own,
resuming after the last event; when it gives up (an error answer from the
proxy while the Hub restarts, or no network), the page fetches the stored
turn - and without a connection it keeps what streamed in and tries again when
the network is back, when the page is in view again, or after 2-30 s, instead
of showing the chat as it was before the turn. If the turn is still at work,
it follows it again from the start of its events.

**Help (0.20.0).** Søren asked for a help section with everything one can ask
for, with examples, in sections. `/help/<section>` (Help in the sidebar, and
"What you can ask for" on a new chat): Chat, Documents and files, Images, Sound
and music, Video, Code and programs, Memory and skills, The Hub. Each item says
what it is, has example requests - Try puts one in a new chat's message box
(not sent: the user changes it, attaches what it says, and sends), Copy copies
it - and the steps or tips that go with it; a search runs over all of it. The
text is in `frontend/src/lib/help.ts`, each item naming the tools it is about
(a test fails when a tool is in no item, or an item names a tool that does not
exist). Whether an item works on this Hub now comes from `GET /hub/api/help`
(`backend/app/ui/help_routes.py`), with the same checks that decide which tools
a turn gets: the downloaded picture, sound and video models, the sandbox's
Windows support, the hand-over model, libraries, MCP servers, the internet
setting, and for a person her code permission. An item that cannot work says
what is missing - to the owner where to get it (Open Settings), to a person to
ask the owner - and its Try is off. A person gets the same page from her
sidebar, without the owner's items (projects, memory, libraries, Windows
programs, export) and with hers (chats kept on the device). The sections
are chips that wrap - all of them in view on a phone, the chosen one filled
(ink on paper inverted), its name and icon heading the section (0.20.1: on
Søren's phone the tab strip's scrollbar lay over the chosen tab's thin
underline, so it was hard to tell which was chosen). Tab strips elsewhere
(Settings, a project page) hide their scrollbar, tint the chosen tab with a
3 px line, and scroll it into view when it starts off-screen on a phone.

**The phone chat page (`/chat`)** is a second, small page for the rest of the
household: one column, a drawer of chats, and a composer with Picture (the
Settings picture model; square, portrait, landscape), Think, a photo button
when the model can see, and the model. It is one more app on the model API
with its own key (people with a login use the Hub's own chat, below): it
answers only on the LAN, follows
the key's address limit and priority (its requests show in the queue under
the key's name), and cannot reach chats, projects, files, memory or settings.
Its conversations live in the phone's IndexedDB, never on the Hub. The key
comes in the link (`/chat#key=…`: read, kept in the browser, removed from the
address; a fragment is never sent to a server) or is pasted. It has no agent:
no web search, tools or files - plain chat, photos and pictures. The owner's
signed-in browser needs no key (the gate accepts the owner's session on the
model API; a person's session is refused there).

**People (0.11.0).** Settings → People adds a person: a name (what the
assistant calls them), a user name, a password (10+ characters), where the
login works (at home: `HUB_LAN_CIDRS`; or at home and away: also through the
proxy) and "May run code". The list has New password (it signs them out
everywhere), Sign out everywhere and Remove. A person who signs in gets
`PersonApp` (`frontend/src/person/`): the owner's chat components (composer
with model, picture model, thinking levels and skills; the turn view; the
artifact panel; the queue plate; her Skills page) over IndexedDB (`slq-hub-<user name>`:
chats, per-chat data, files, pictures). Pictures are made by asking; there is
no Picture button. The account menu has Export all chats / Import chats (one
JSON file with pictures and files), Change password and Sign out. A Files
panel lists the chat's files (attachments in `.hub/attachments/`, what the
assistant made), each sent with every message. Since 0.93.0 the 3D editor
works on them too (§8, "The 3D editor", "For everyone"): Make 3D model on a
new chat, the 3D button at the top.

---

**When a part of the page cannot be drawn** (0.133.1, `components/Crash.tsx`).
React takes the whole page down for one error while drawing, so each part has a
guard of its own: every item of an answer, every message, the page and the side
panel, and one around everything. The part says what went wrong, with the error
to copy, and is tried again at another address. A page from before an update
that asks for a file which is gone says to reload.

## 11. Security

- **Links planted in the workspace** (0.27.0). Code in the owner's sandbox
  sees the whole workspace, and the Hub sees more of the disk than the
  sandbox: a symlink planted where a folder belongs (`chats/7 -> /data`,
  `.hub/skills -> /data`) would have the Hub read or delete its own files -
  the skills cleanup would empty the link's target, and read_file in a chat
  whose folder is a link would read settings and keys. Chat and project
  folders are made with `real_dir` (a link in the way is removed, never
  followed, and the folder must resolve inside the workspace), a working
  folder replaced by a link during a turn is refused on every path the
  tools resolve, the skills cleanup removes links instead of following
  them, and Continue in a new chat copies into a fresh folder.

- **The git server's token** (0.81.0, 0.82.0, §6 "Git: GitHub or Forgejo").
  Kept in Settings (masked, in no export), used only by git and the API
  calls the Hub makes itself, for the server's address alone - in git's
  environment, never in a file, a URL or a command line. The sandbox sees
  the Hub's copies of the repositories read-only and never the token; the
  Hub runs no git in a folder the sandbox can change, and reads a working
  copy's few files without following links. Pushes never go to the default
  branch and never force; each asks first unless the owner chose Always.
  The token's own limits (which repositories, which permissions) are the
  outer fence: the server enforces them. A Forgejo can also protect main
  itself; on GitHub Free a private repository's default branch cannot be
  protected (rulesets need Pro), so the Hub's refusal is the only thing
  between the assistant and `main` there. A Forgejo at an http:// address
  gets the token over the network unencrypted (Settings says so).
  0.83.0: Forgejo's admin token (`git.admin_token`, `write:admin`) can make
  and block users on the whole Forgejo, so it is kept like the other token
  and used only by Settings' Users on Forgejo - owner-only routes, never a
  tool - and it cannot block an administrator from there. The passwords it
  makes go to the owner's browser once and are not stored.

- **Login.** The owner and the people the owner adds use scrypt password
  hashes. Sessions are HttpOnly cookies that last 30 days, and are `Secure`
  behind HTTPS. Failed sign-ins are throttled per address.
- **People.** The gate lets a person's session reach only `MEMBER_ROUTES`
  (models, a few settings, skills, the queue and its events, their own
  password, their device turns, since 0.111.0 Movies and Characters, and
  since 0.132.0 one question at a time from their own app);
  everything else is 403, the sync API and
  the model API refuse it. A person limited to the home network is signed
  out anywhere else, and refused at sign-in from outside - in the same words
  and after the same work as a wrong password or a name nobody has (0.133.1),
  so that nothing says which names there are. Device turns are bound to their user; pictures are served to a
  person only from their own turns. Others' queue jobs show as "Another job".
  Movies' routes answer a series only to its owner (404 to anyone else, the
  admin included); Characters' answer a character to its owner, to everyone
  when it is shared, and to the admin; only its owner and the admin change
  it. A person sets only the LoRAs people may use in Movies (the admin's
  "movies" mark, the visible characters' LoRAs) - never the LoRA list itself.
- **People's code** (only with "May run code", and only where the sandbox
  reports Landlock) runs through `confine.py`: read and write beneath the
  turn folder (its home and `TMPDIR` are in it), read the system (`/usr`,
  `/etc`, `/opt`, `/proc`, ...), `/dev/null`-style devices - nothing else:
  not `/workspace`, `/home/sandbox`, `/tmp`, `/dev/shm` or terminals. With
  ABI 4+ it connects only to ports 53, 80 and 443 - and (0.15.0) a seccomp
  filter refuses MPTCP, TCP Fast Open and other socket kinds, which
  Landlock's rule does not see; with ABI 6+ it cannot signal processes or
  reach abstract sockets outside. Landlock also denies
  reading other processes' memory and environment, but `/proc/<pid>/cmdline`
  stays readable: the command lines of the owner's commands and MCP servers
  running at the same moment are visible to a person's code (so keep secrets
  out of MCP arguments; they belong in its environment). The daemon is not
  dumpable (its token), and kills whatever a confined command leaves running
  (its process group and anything carrying the command's mark).
- **Sign-ins** (0.133.1). A password is the only thing between the internet and
  the owner's account, so the owner can see what happens to it: each sign-in
  and each failed one goes into the log and the table `sign_ins` (the last
  1,000), with its address; a name nobody has is left out, as it may be a
  password typed in the wrong box. Settings → System lists the owner's own
  sessions, to sign out of, and the failures of 30 days; ten in a day from
  outside give a notice. Eight failures in ten minutes stop an address, each
  counted before its password is looked at, so a hundred sent at once are not
  all tried. A second factor is not built: it changes how Søren signs in, in
  SLQ Tools too, and is his to choose.
- **Keys and tokens.** API keys are stored only as hashes and shown once.
- **A project's repository** (0.84.0, section 7). git never works in the
  project's folder, which sandboxed code writes with the Hub's uid: it works in
  a copy only the Hub writes (`data/git/projects/<id>/`), and the folder is
  read and written from the workspace down with `O_NOFOLLOW` at every step - a
  link put in place of the folder, of a folder in it or of a file is refused or
  left alone, never followed, so neither the Hub's data nor anything outside
  the folder can reach the repository, and nothing from the repository lands
  outside the folder. git checks links out as plain files in the copy
  (`core.symlinks false`), and a link or submodule from the repository is not
  written into the folder. The token is git's for one command, as a header in
  its environment (gitserver `_env`) - never in `.git/config`, a URL or a file.
  The routes are the owner's (projects).
- **Sandbox.** The sandbox has:
  - no Docker socket;
  - uid 1000;
  - CPU, memory and pids limits;
  - its own network, dropped from private ranges by `DOCKER-USER` rules (a
    systemd unit re-applies them at boot);
  - public DNS servers (Docker's embedded DNS would otherwise forward to the
    LAN resolver).
- **Web fetch.** `web_fetch` and image URLs from apps refuse private and
  loopback addresses, the LAN's ranges (`HUB_LAN_CIDRS`, which may be public
  addresses) and Settings' blocked ranges (`app/netfetch.py`; before 0.15.0
  an app's image URL was checked against the private ranges only). It looks
  the name up once - as the connection names it (IDNA 2008, as httpx), so
  `straße.de` is not looked up as `strasse.de` - checks every address, and
  connects to a checked address (0.15.0: a pinned connection pool; TLS is
  still verified against the name), so a name server that answers
  differently the second time - DNS rebinding - cannot steer it into the LAN.
  Each of up to five redirects is checked and pinned the same way. No proxy
  from the environment (a proxy would look the name up itself).
- **Model containers** (0.15.0). llm, comfyui and speech are on `inner` only,
  and the VM's firewall drops new connections from them to anything outside
  it (section 2). They need nothing outside: the Hub downloads the models,
  and Hugging Face is offline in speech.
- **Internet for the assistant.** "Ask first" (section 6) makes web search,
  each site and code that goes online wait for the user's answer, and runs
  other code without TCP connections. HTML and React artifacts load nothing
  from the web then (their own policy; the page's `frame-src 'self'`).
- **Test runs** (0.21.0) answer their turns' questions themselves, as the
  owner who started them: Allow once (never Always or the chat) only for the
  web case's searches and pages, and for code the sandbox cannot keep offline
  when the call does not ask for the internet; anything else Deny. Each answer
  is in the case's result. The checks that open the turn's files or run its
  code run in the sandbox, offline where it can be; the Hub writes the check
  files into the case's folder without following links (`Workdir.write`) and
  reads them back for the export only from inside it.
- **Windows programs** (0.16.0). They run in the sandbox under Wine as the
  sandbox user, like any command (offline while asking first, the same
  firewall); Wine needs no privileges, and its X server listens on no TCP
  port. HubKeys, the typing helper (0.16.1), runs beside them the same way
  and talks only to winshot, through a pipe.
- **Speech service.** On `inner` only: not published, and the sandbox's
  network cannot reach it. It reads only files under `/models/speech`
  (resolved paths; the models folder is mounted read-only), a voice file only
  as `.wav` and at most 25 MB, a clip only as WAV bytes (users' audio is
  converted by ffmpeg in the sandbox first), at most 6,000 characters. Model
  files load with `torch.load(weights_only=True)` or safetensors; Hugging Face
  is offline; it writes nothing but its tmpfs `/tmp`.
- **Phone chat page.** A client of the model API like any app (LAN guard,
  key, address limit). It renders answers with the UI's sanitising Markdown
  renderer and runs on the Hub's origin, so a signed-in browser opening it
  acts as the Hub's owner.
- **Ports.** ComfyUI and llama-server are never published on the LAN.

---

## 12. Operations

**Install** (`docs/INSTALL.md`):

1. `proxmox/create-vm.sh` on the host.
2. `install.sh` in the VM. It installs the HWE kernel, amdgpu-dkms, Docker,
   the firewall unit, the secrets, the images, the models and the admin
   password, then runs the self-test (`python -m app.cli selftest`: every
   service, the sandbox's isolation, one answer from the model with its
   tokens/s).
3. Nginx Proxy Manager.
4. Point FamilyLog at the Hub.

**Update** (`update.sh`):

1. Fast-forward the clone.
2. Build the new images while the old ones serve.
3. Wait until nobody uses the Hub (0.26.0, below).
4. Stop the app and back up `data/` (not the logs, the sandbox's NuGet caches
   or .NET build output: they come back by themselves; "Backups" below).
5. Start the new version and wait for health.
6. On failure, roll back code, images and data automatically.
7. Install the firewall script and unit as the new version has them, and
   apply the rules (0.15.0; they are added only when missing), and the
   nightly backup's timer (0.133.0).

**Which images an update builds** (0.83.1, `to_build`). Only the services
whose build context - or `build:` section in the compose file, comments aside
- changed between the running commit and the new one, and any without an
image; the others keep theirs, and the update names them ("Unchanged since
0.80.2, kept as they are: llm, comfyui, speech, trainer"). The Hub's context is
the whole repository, so its image is built with every update. Services are
the ones `compose config --services` lists (the profiles in `.env`), as a plain
`compose build`. When the list cannot be made (compose or git cannot tell), or
with `--force` and nothing new to fetch, every image is built, as before. On
2026-11-25 Docker had lost the build cache of ComfyUI's and the trainer's
images (why is not known yet), so an update that changed only the Hub's and the
sandbox's built their PyTorch layers from scratch, in parallel, beside the old
images - and pip filled the disk to its last byte while the Hub ran. Building
what did not change would also have pulled newer versions of everything their
Dockerfiles do not pin. Not noticed: a change in `.env` or the override file
(the owner's - `--force`, or `update.sh compose build <service>`).

**The disk while building** (0.83.1, `watched`). The build runs with the disk
watched every 2 s (`HUB_UPDATE_WATCH`): with less than `MIN_FREE` (6 GB) left
for the Hub, compose is stopped (SIGTERM, then SIGKILL after 30 s; BuildKit
drops the step it was in), the tags and the code go back, the images built
before the stop are pruned, and the update says how much was left and where to
look - nothing was stopped, and the Hub kept its room. Before, only the room
before the update and after the build was checked (0.80.5).

**Waiting for a free Hub** (0.26.0). An update may be started at any time:
after the build it asks the running Hub, `GET /hub/api/internal/busy` (from
the VM with `HUB_INTERNAL_TOKEN` from `.env`; refused through the proxy,
`app/ui/update_routes.py`), what is going on - a job on the card or waiting
for it, a model being loaded, a chat turn between two steps or waiting for an
answer to its question, a person's turn and their device fetching its answer
(two minutes after it ended), a test run, a library reading a document, a
model download - and goes on only once the answer has been "nothing" for
`--quiet` seconds (60, asked every 5). A turn whose task has ended without
finishing, and queued downloads nothing is downloading, do not count: they
would keep it waiting for ever.

Started in a terminal, the waiting and installing run in a session of their
own (`start_new_session`; the resume file below, marked `detached`; output in
`/srv/slq-hub/update.log`, the previous one kept as `update.log.1`), and the
terminal shows that log until they end and returns their exit code: Ctrl+C or
closing the window stops only the showing, never a backup or a start halfway.
The update's own updater builds first, in the window (Ctrl+C there undoes it);
an updater that was handed over goes to its own session before the build,
because the old updater kills it a quarter of a second after a Ctrl+C - in
0.25.0's `subprocess.call`; from 0.26.0 on, `hand_over` waits and leaves the
Ctrl+C to the new one. Without a terminal (cron, `--yes`) or with `--here` it
all runs where it is.

`/srv/slq-hub/update.lock` names the update's process, written whole
(`os.replace`) with the boot id, the phase (building, waiting for the Hub to
be free, being installed), the old commit and version; a lock counts only
while its pid, in the same boot, is a `tools/hub_update.py` process.
`update.sh status` shows it, and another update is refused while it runs.
`update.sh cancel` stops an update that builds or waits - SIGTERM, which
SIGHUP and Ctrl+C equal there: the code and the images' tags go back as after
a failed build, nothing was stopped. So does any error before the install.
From the install on, SIGTERM, SIGHUP and SIGINT are ignored, as they are while
putting the code back. A lock whose process is gone (killed, the VM reset) is
dealt with by the next `update.sh`: cut off before the install, it puts the
code and the tags back first and carries on; cut off during it, it stops and
says what to do (`status`, `--force` to start this version again, or
`rollback`). `--now` skips the wait. A Hub older than 0.26.0 cannot answer
(its gate says 401), and then the card's own load decides
(`gpu_busy_percent` of 10 or more is busy), which does not see a turn between
its steps - so the update to 0.26.0 itself waits for the card only; a 403 (a
token that is not the Hub's) or a 5xx is said once and also falls back to the
card.

When the fast-forward changed the updater itself (`tools/hub_update.py` or
`update.sh`), the new updater does steps 2-7 (0.16.0): the old one writes what
it knows (`HUB_ROOT/update-resume.json`: the commits, versions and the images
tagged `:rollback`), starts `hub_update.py update --resume <file>` and waits.
The new one deletes the file as it takes over; a file still there afterwards
means it never started, and the old one puts the code back as after a failed
build. So a step new in a version runs in the update that brings it - from the
update after 0.16.0 on (0.16.0 itself arrives through 0.15.1's updater).

`update.sh status|backups|backup|rollback|firewall` exist too (`status` says
whether the installed firewall is the clone's, `firewall` installs and applies
it).
`status`, `firewall` and an update also try each model container's way out -
a connection to 1.1.1.1:443 from inside it, which the rules must stop - and
say what they found.
An update makes the folders the services mount when a new version adds one
(owned by uid 1000).

**Backups** (0.133.0). One is made by every update, one every night by a
systemd timer (`deploy/backup/`, 04:20 and up to ten minutes; put in place by
an update and by `install.sh`, turned off by `HUB_BACKUP_DAILY=0`), one before
every rollback and one by `update.sh backup`. Each kind has its own ending in
the name, and only the same kind pushes old ones out: three from updates, three
nights, and the other two stay until somebody deletes them. A night must not
push out the way back to the version before.

The nightly one is made while the Hub runs, because nobody would accept a Hub
that stops every night in the middle of a training or a film. The database is
copied with SQLite's own backup and checked (`quick_check`), and comes before
the files: what it names was stored before it named it. A file that grows
while it is read is cut at the length it had, one that shrinks is filled up,
one that goes is left out. It stops before the disk has less than `MIN_FREE`
left. The archive gets its name when it is whole, and both it and its `.json`
are for root alone: `settings.json` in it holds the sign-ins.

The Hub's container does not see the backups. The updater leaves word in
`data/backups.json` after each one, also of one that could not be made, and
Settings → System reads that.

A rollback finds out what it can while the Hub still runs: that the archive can
be read to its checksum and has a database, that there is room for it beside
the data and for a copy of what is there now, and that the old images are here
or can be built. Then it stops the Hub, makes its safety copy, unpacks beside
the data and swaps the two by renaming. Anything that fails before the swap
leaves the data as it was, and the version that ran is started again. Until
0.133.0 the data was deleted first and the archive unpacked in its place. Only
an update whose new version does not start may unpack over the data, when there
is no room beside it: that is the last way to a Hub that runs.

They are on the data's own disk unless `HUB_BACKUP_DIR` says otherwise, and the
Hub says which. Which other disk is Søren's choice, so nothing is set for him.

**Housekeeping** (0.133.0, `app/housekeeping.py`). Once a night, at three:

- A stored file that nothing names any more goes to `data/trash`, in one box a
  night with a list of the names, so it can be put back. Nothing counts
  references: the chats, the libraries, the history, Movies and the rest each
  name files their own way, and one forgotten counter would delete somebody's
  picture. Instead every 64 hex digits in the database and in every text file
  under `data/` count as a name - too many rather than too few - and if
  something there cannot be read, nothing goes that night. A file stored or
  used again in the last seven days stays in any case.
- What has been in the trash for 30 days is deleted; for what was there before
  the rule, 30 days from its first night. Things the Hub did not put there
  stay. A deleted project's history is forgotten once its folder has left the
  trash, and the files only it named follow the next night.

What the owner should hear of is at the top of the page (`GET
/hub/api/notices`, looked at every ten minutes), not in Settings alone: less
than 15 GB of the disk free, and in red below 6 GB, where no update can be
installed; a backup that failed, or none for three days; settings that could
not be read. Later puts one off until the next day, in that browser.

**settings.json** (0.133.0). Written whole, flushed to the disk before it gets
its name, for the Hub's user alone, with a copy beside it
(`settings.last-good.json`). One that cannot be read at the start is set aside
as `settings.damaged-<time>.json` and the copy is used. An edit by hand that
can be read becomes the copy.

**SearXNG** has no releases, only its newest state, and it has to follow the
search engines it reads, so it stays on `latest` and every update pulls it. The
image before is kept like the built ones (0.133.1). When the new one does not
answer the Hub within 90 s, the old one is put back and the update says so.

**Self-test.** `python -m app.cli selftest` checks every service, the
sandbox's isolation (since 0.15.0 also that a command run offline cannot
connect: "offline code"; since 0.16.0 "windows programs": a small Windows
Forms program built offline and run under Wine, its button found by its text
and clicked, which closes it - since 0.16.1 after "Søren: ÆØÅ æøå" is typed
into it, which must arrive exactly) and one answer with its tokens/s; `--images` makes a
picture, and `--speech` speaks the same sentence with each downloaded voice
model, reports the real-time factor with T3's and the decoder's share, and
saves each in `data/selftest/` (with `speech.json`), where Settings →
Assistant → Sound plays them.

**Logs.** `update.sh compose logs -f <service>`. The Hub keeps an error log
and per-model llama-server logs, viewable in Settings → System.

**ComfyUI's log** (0.77.0, Søren: "There are no ComfyUI log ?" - until then
it took SSH and `docker logs`, before an update restarted ComfyUI and lost
it). Its container runs ComfyUI under `services/comfyui/logpump.py`, which
passes everything ComfyUI prints on to docker logs and writes it to
`data/logs/comfyui/comfyui.log` (mounted at `/logs`): each line with the time
it began, a line at each start (with ComfyUI's flags) and exit (its code or
signal), and past 10 MB the file becomes `comfyui.log.1`. Settings → System →
Logs → ComfyUI shows the last 400 lines across both files, ComfyUI's colour
codes left out and a progress bar as it ended (`app/gpu/comfy_log.py`);
Download hands out all of it (`GET /hub/api/system/comfyui-log?download=1`,
the owner's like the rest of the System tab).
- *All of the output, not ComfyUI's own log file.* `--verbose LEVEL FILE`
  writes only Python's logging records. The lines that explained the decode
  of 2026-11-04 - `HIPCachingAllocator.cpp:3935] memory allocation failed
  with OOM ... 7247757312 bytes` - are PyTorch's C++ writing to stderr, and
  faulthandler's dump of a crash goes there too. ComfyUI's `/internal/logs`
  keeps 300 entries in memory, is gone after a restart and does not answer
  while ComfyUI does not (item 56's 300 s).
- *A file, read by the Hub.* It can be read while ComfyUI hangs, and it
  keeps the run before a crash or an update.
- *The pump is the container's first process, ComfyUI its child.* A reader
  beside ComfyUI as PID 1 (bash's `exec > >(tee ...)`) is killed with it when
  ComfyUI dies, perhaps before it read the last lines. As the parent it
  reads the pipe to the end, then leaves with ComfyUI's code, so docker's
  restart policy sees what it saw before. It stops reading 2 s after the
  output stops, or after 10 s, when something ComfyUI started still holds
  the pipe. The signals docker sends (TERM, INT, HUP, QUIT, USR1, USR2) are
  passed on. PID 1 gets only the signals it has a handler for
  (pid_namespaces(7)), and ComfyUI sets none for SIGTERM, so `docker stop`
  waited its 10 s and killed it. Now the SIGTERM reaches ComfyUI, which stops
  at once - read from the kernel's rules, not timed on the VM. A file that
  cannot be written (no folder mounted, a full disk) costs only the file,
  tried again after a minute; docker logs gets everything.

**A chat that behaves strangely.** Its ⋯ menu exports a troubleshooting ZIP
(`app/chats/export.py`): every stored message block and run (steps, timings,
tokens, errors), the live event log of runs still in memory (streamed pieces
joined), what the model would be sent next (system prompt, history after
condensing, tools, the request body), the settings that shape a turn (never a
key or token: cloud gives only whether a key is set, MCP only names and
status), the queue's jobs during the runs and the jobs that held the card when
a run came (0.66.0: jobs_log keeps clock times; it kept the queue's monotonic
seconds before, which start again with the VM, so chat 243's export showed
the install day's self-test and not the LoRA training its turn waited 5 h 49
min behind), the tail of llama-server's log, the chat's pictures and
attachments, and (0.13.5) the files its turns made or changed, as the folder
has them now - a song, a mix, a script that failed - newest turn first, up to
60 MB in all. The phone page exports its chats as JSON from the device.

**Tests** (0.21.0, Settings → Tests, `app/evals/`). The self-test says the
services answer; this says how well the assistant does the work. 24 cases, a
hard task in each area (`suite.py`): chat (a logic puzzle checked to have one
solution, a word problem in English, ten fields from an e-mail as JSON, Danish
under five rules), documents (a year of sales in Danish Excel format, a fact
a 12-page manual changes on a later page, a needle in a 3,600-line log, a Word
report, a budget with formulas), images (a poster with text, an edit, a
cut-out, reading and counting in a picture), sound (Danish speech, music, an
effect), video (from a description, from a picture), code (a Python module
against hidden tests, four bugs to find, a C# program, an interactive page)
and research and tasks (the web, a task in several steps). Their input files
are made the same way every time (`fixtures.py`, fixed seeds), and what a
right answer holds is worked out from them, not written by hand.

The cases run in the suite's order (0.22.1): the chat model's own work
first (chat, documents, code, research and tasks), then pictures and sound,
which take the card from it, and video last - so a failure of the heaviest
job cannot cost the others their run, as it did in the first run on the card.

What the second run taught the checks (0.22.2): a result is judged, not the
way to it - the edit and the cut-out judge the newest picture the turn left
in its folder, made by a tool or by its own code (Qwen3.8 turned the ball blue
with a hue shift in Python, pixel for pixel right, and failed a check that
wanted `image_edit`); the invitation is judged up to its "Venlig hilsen" and
signature, and anything after it (a ticked list of the rules, quoting
"hyggelig") is a check of its own; the poster's lines are read whole, one
letter in five off and the numbers exact ("ULI HALLEN" and "JUL ALLEN" were
right posters); the page's formula may be written `(c * 9) / 5`; and a video
must change smoothly from frame to frame (a good clip changes by a point or
two of 255, the broken one by 107).

Each case is a real chat (`chats.test_run` = the run: not in the chat list,
deleted with the run) and a real turn: the agent, the model the run chose
(thinking as in a chat, or on or off), the tools and the sandbox - nothing is
faked or shortened. Its turns queue as `tests` at background priority, so a
person's chats go first. A question the turn asks is answered as a careful
user would: Allow once for the web case's searches, and for code the sandbox
cannot keep offline unless the call asks for the internet; everything else is
answered Deny (recorded in the result). A case has a time limit (15 minutes to
an hour), and Stop ends the run after cancelling the turn at work.

Then the checks. The Hub checks the answer (`checks.py`: a line it was asked to
end with, numbers in Danish or English writing, JSON, Danish, bullet points,
the tools used). What the turn made is checked in the sandbox, offline where
it can be, in the case's folder (`check_lib.py`, copied to `.hub/tests/` with
the hidden tests and the pictures the tools made): the chart, the .docx and
.xlsx (python-docx, openpyxl), the pictures' colours and transparency, the
poster's text (Tesseract), the sound's length and loudness and the video's
length, size and motion (ffprobe, ffmpeg), hidden unittest tests on the
Python, `dotnet run` on a text the C# program has not seen. The Hub never opens
the model's files or runs its code itself. A check is a must (the case fails
without it), a should (it passes in part) or a measurement; each case also
says what only a person can judge. A result keeps the answer, the checks, the
tools, what was asked and answered, and where the time went (queue, loading,
the model's steps and tokens/s, the tools).

**Export** (`export.py`): `summary.md` (the run, a table, then each case: the
question, what a good answer does, the checks, the answer), `results.json`,
and per case its result, answer, the turn's events, what the sandbox's checks
got and the chat's troubleshooting export - for a closer look (by Claude) at
whether the work lives up to what is expected.

---

## 13. Risks and things not yet verified on the hardware

- **The git server** (0.81.0, 0.82.0). Tested against bare repositories and
  fake GitHub and Forgejo APIs only: a real token's clone, push and pull
  request on either server, the read-only `/hub-git` mount in the real
  compose and the whole images have not run on the VM. A large repository's
  first clone takes the disk twice (the mirror and the working copy, plus
  the working copy's files in the project's history); the game lobby is
  about 72 MB of history and 100 MB of files.
- **A project's repository** (0.84.0). Tested against bare repositories in a
  folder and a fake Forgejo API only; not against git.slq.dk, not on the VM.
  The Hub's copy holds the folder's files again (`data/git/projects/<id>/tree`,
  plus the repository's objects), so a linked folder takes its size about
  three times on the disk with the project's history. Not noticed by a sync: a
  change only in what the Hub always leaves out (a `*.bak` the repository
  tracks, say) - it is written into the folder but never taken back.
- **GPU hand-over.** The 7900 XTX has a known reset problem: handing it from
  VM 104 to the new VM, or a VM reboot, may need a Proxmox host reboot.
  `create-vm.sh` sets VM 104 to `onboot 0`, so a host reboot is a clean way
  out.
- **PCIe atomics.** gfx11 in a VM needs PCIe atomics, or recent MEC firmware.
  VM 104 already ran ROCm, so this is expected to be fine. `install.sh` checks
  `dmesg` and stops with a clear message if the GPU is rejected.
- **The llama.cpp ROCm image** is built upstream but "not tested by CI beyond
  being built". The image tag is pinned, and `.env` can switch it.
- **Qwen3-VL-Embedding through llama.cpp** may not match transformers exactly.
  The text index carries retrieval if the image index is weak, and the image
  index can be switched off.
- **ComfyUI int8 kernels on gfx1100** (`comfy-kitchen`) are new. The bf16
  checkpoints are the fallback; the DiT is 14 GB, which still fits without the
  LLM loaded.
- **Throughput.** Expect roughly 30–38 tok/s generation for Qwen3.8-27B Q4 on
  this card (community numbers). The self-test and every answer's summary
  line report the real numbers.
- **MCP stdio servers** run through the sandbox daemon's pipe API; tested
  against a fake server only.
- **Streaming through Nginx Proxy Manager** needs `proxy_buffering off` (in
  docs/INSTALL.md); the Hub also sends `X-Accel-Buffering: no`.
- **Landlock in the sandbox container** needs the kernel's LSM list to include
  it and Docker's seccomp profile to allow its three system calls. Without
  it people simply get no code (the self-test's "sandbox for people" line).
- **Speech on the CPU** runs on the VM at full weights: a real-time factor
  of about 4 for Røst v3 Turbo and 6 for Røst v3 (0.13.1-0.13.3 self-tests).
  8-bit weights were about twice as quick but said wrong words, so they are
  gone (0.13.4). Real time with full quality would need the card, at the
  price of a model swap per request. Heard so far: one sentence per model;
  longer texts (the sentence splitting and pauses) not yet.
- **The listening check** (0.118.0) was measured on two Xeon cores here, not
  on the VM: how often Turbo cuts Søren's lines, how often a name or a word
  the recognition does not know at the end of a sentence costs two needless
  takes and a "may be cut short", and the recognition model's memory in the
  speech container (about 1.3 GB in float32) are not seen yet.
- **VoxCPM2 on the VM** (0.119.0): measured only on two Xeon cores with
  native bf16 (AMX). The VM's Ryzen 9 5950X has no native bf16, and for
  Chatterbox bf16 was slower there, so its speed in bf16 and in float32
  (SPEECH_VOXCPM_DTYPE, about 10.5 GB) is for `selftest --speech` to show;
  the speech image with the `voxcpm` package (installed without its
  dependencies) is built on the VM only.
- **ACE-Step 1.5 and Stable Audio 3 on gfx1100** first ran on the card in
  chat 15 (2026-10-24), 10 s each: Stable Audio 3 Medium in 8 s, ACE-Step 1.5
  XL Turbo in 19 s (about 10 s of it loading, 8 s the planner), the LLM back
  in about 9 s. Still unknown: a 2-3 minute song's time and VRAM (XL is about
  20 GB with its planner), how they sound, and how well ACE-Step sings Danish.
- **The inner network and its firewall rules** (0.15.0) were tested with
  Docker 29.9.1 outside the VM, not yet on it. `update.sh status` shows
  whether the VM's firewall is current and tries each model container's way
  out; a model container that cannot load or answer after the update would be
  the sign of a rule too many.
- **Windows programs from the sandbox** (0.15.1, 0.16.0): Windows Forms and
  WPF build offline with the packs in the image and run under Wine - tried in
  the real image here (Docker 29.9.1, the default seccomp profile, offline),
  not yet on the VM. Typing through HubKeys (0.16.1) was tried under Wine 9.0
  with the image's packages, not in the built image: the self-test's
  "windows programs" line types Danish letters there. The packs and the Windows runtime come from conda-forge
  at the image build: if a pinned file is ever withdrawn there, the sandbox
  image does not build (and the update rolls back) until the pins are
  changed. Not known: whether an icon and version information get into an
  .exe built on Linux; whether `dotnet test` works offline and in people's
  chats (the classic test runner talks to its test host over TCP on
  localhost, which offline code and people's port rules refuse); how well the
  local models click by coordinates in screenshots (by text is the fallback),
  and programs with more than standard controls under Wine (DataGridView,
  owner-drawn controls, charts, DirectX).
- **Offline code** (internet asking first) needs Landlock ABI 4 and a nested
  seccomp filter in the sandbox; tested with ABI 7 here, also inside a Docker
  29.9.1 container with the default seccomp profile, not on the VM. The
  self-test's "offline code" line probes it there.
- **People's chats in the browser** depend on the browser keeping IndexedDB.
  The app asks for persistent storage, but Safari deletes a website's storage
  after seven days of use without a visit to it - except for a page added to
  the home screen, which is what to do on an iPhone. Export all chats is the
  backup.
- **Voices and remakes** (0.18.0, §8) ran only on a CPU ComfyUI with
  random-weight stand-ins. With the real weights nobody has heard them: how
  much of a voice a reference clip gives a song (ACE-Step learnt references
  from other parts of the same song - a speech clip is outside that), how
  well a remake keeps the song with a style clip, how clean Mel-Band RoFormer
  vocals are on the household's music, whether Seed-VC keeps the words and the
  tune, and the time and VRAM of each on the 7900 XTX. The Seed-VC and Kim
  checkpoints load with `weights_only` (tensors only): if one needs more, it
  fails with its name and the reason. The catalog's paths for them were not
  checked against Hugging Face from here. Seed-VC (April 2025) and its
  dependencies are pinned; MSST is pinned to the commit the node was written
  against (its import line is checked when loaded). The first remake heard
  (chat 24) did not follow its song; whether 0.20.2's own-sound timbre and
  keep 0.5 make remakes follow, and what the codes check says on the real
  weights, is not known yet.
- **Video** (0.19.0, §8): the test runs on the card (2026-10-25) measured
  the 5B at 720p and 121 frames - 28-41 s a step, 10-14 minutes a clip - and
  found its whole decode out of memory; in tiles (0.22.1) the second run's
  clip from a description came out right. Its clips from a picture did not
  (the 25 Oct run, and Movies' first three on 2026-11-03): the picture right
  only in the first 512-px decode tile, flat colours or black after, and
  nothing in ComfyUI's log. Explained on 2026-11-03 by measuring: ComfyUI
  0.42.3 turns on "dynamic VRAM" (weights paged in and out as they are
  needed) for AMD from ROCm 7.14 - the VM's - and with it only the picture's
  path breaks (a video from a description came out right in the same
  session). With `--disable-dynamic-vram` the decode ran out of memory
  instead: ComfyUI kept the 5B and its text encoder on the card and one 3D
  convolution of a 512-px tile asked for 6.75 GiB (MIOpen is off on AMD, so
  PyTorch builds it in one buffer; ComfyUI's estimate for the whole decode is
  3.9 GiB). With `--reserve-vram 6` too, the clip from a picture came out
  right (0.73.1: the default in `.env`, and the self-test warns without
  them). It was not enough on 2026-11-04: Laura's 2-s clips from a picture
  (the 5B Turbo, 864x1056) failed five times out of five in the decode -
  ComfyUI's log: the text encoder only partly unloaded for the 5B (2.7 GB of
  it left next to the 5B's 9.5 GB and the VAE's 1.3 GB), the decode given 4.7
  GB by ComfyUI's estimate, and its 3D convolution asking for 6.75 GiB in one
  piece with 6.4 GiB free. 0.76.3: a decode that runs out of memory is done
  again at once in 256-px tiles (same 64-px overlap, about a third of the
  room): after an out-of-memory ComfyUI unloads every model and keeps the
  outputs of the nodes that ran before (its cache - only `/free` with
  `free_memory` clears it, which the Hub sends before a chat model loads, not
  between the two tries), so the second graph - the same but for the
  decode's tile size - runs only the decode, with the card to itself. Twice
  short, or the sampling short, is an error as before. ComfyUI's log says the flag "will be removed soon": a ComfyUI
  update has to be checked with a video from a picture. 0.117.0 (files, not video): a page in a folder runs from
  a signed link in an opaque origin (CSP sandbox with scripts, without same-origin), so code a model wrote never
  runs as the Hub. 0.116.0: the episode page shows one shot at a time (tabs
  with a lamp each) and a grey button's reason under it; How it is cut lives on The cut tab with the film. 0.115.3: ComfyUI 0.42.3 also turns on pinned memory and two
  side streams for weight copies on AMD; twice it aborted while weights moved ("Memory access fault by GPU", the
  VM's kernel naming SDMA0, the copy engine, reading unmapped pages - 2026-11-07, 2026-12-04), so start.sh passes
  `--disable-pinned-memory --disable-async-offload`; and as a dying ComfyUI kept its socket open and silent for
  minutes, the Hub reads ComfyUI's own log whenever ComfyUI does not answer during a job and ends the job at once on
  a crash line. Those minutes were Ubuntu's apport reading the dying process's core (16:56-17:03): 0.115.4 runs the
  GPU containers with `ulimits: core: 1` - for a piped core_pattern the kernel's only "no dump" (0 is ignored). Unknown on the 7900 XTX:
  the 14B pair's time, fast and full, and whether it fits the VM's RAM; the fp8 experts on gfx1100; and the 14B pair's memory -
  ComfyUI loads the high-noise expert, then the low-noise one (14.3 GB each),
  which with the 6.7 GB text encoder is about 35 GB of weights for the VM's
  40 GB of RAM if ComfyUI keeps them all cached. If it swaps or runs out,
  `COMFY_ARGS` in `.env` is the knob (`--cache-none`, `--reserve-vram`). Also
  how the models do with Danish prompts (umt5 is multilingual; Wan learnt
  from English and Chinese captions).
- **Characters** (0.111.0, §8): not run on the card. Unknown: how well klein keeps one character over the recipe's 24
  changes of an anchor (the profile and the back most), how often Qwen3.8's check calls a right picture wrong or a
  wrong one right, a character training's time on klein 9B in 8 bit (4.4 s a step was measured on klein 4B), whether
  a LoRA from these pictures pulls pictures toward their plain grey and white backgrounds, and how two people's jobs
  share the card in practice (both at priority normal).
- **Qwen4 and llama.cpp b12973** (0.113.0, §4): not run on the card. b12973 ran here on the CPU only (command
  lines, reasoning control, the stream). Unknown: b12973 with ROCm on the 7900 XTX and Søren's other models (Qwen3.8
  27B, Qwen3.6 35B-A3B, gemma, the helpers), Qwen4-35B-A3B's speed and memory with the table on the disk (the VM's
  disk and page cache serve its rows), whether its tool calls and thinking parse as the Hub expects, and whether
  UD-IQ4_NL leaves enough room at 32K with the projector. If b12973 is worse on the card: LLAMA_IMAGE back to b11783.
  0.114.0's context plans are counted but the buffers are a rule of thumb: whether 256K in q4_0 and 1M with 13 layers'
  experts in RAM start on the card, how much slower the experts in RAM make it on the VM's CPU and memory, and how
  long a 1M prompt takes to read in - none measured.
- **Talking shots** (0.112.0, §8): not run on the card; the graph ran in a CPU ComfyUI with stand-ins only. Unknown:
  the S2V model's time and memory on the 7900 XTX (16.4 GB of 8-bit weights; whether a 10 s clip of two chunks at 480p
  fits beside the 6 GB ComfyUI keeps free, and whether the decode needs the smaller tiles), how well the English
  wav2vec2 follows Danish speech, how cartoon keyframes from klein and a LoRA's character take to it (the template's
  example is a photo), whether a chunk joins the next without a visible jump, and whether the storyboard model keeps
  to one speaker per talking shot.
- **Movies** (0.72.0, §8): not run on the card. Unknown: whether klein's
  combined shots keep the characters recognisable from their sheets (if not,
  a pass per character with its own LoRA over its part of the picture), how
  Wan's clips from cartoon keyframes look, the time per episode, and how well
  Qwen3.8 keeps to the storyboard rules (no lip sync - since 0.112.0 only
  without the speech-to-video model - and 30 s). Seen on
  2026-11-03: Søren's first clips from Movies came out as flat, saturated
  colours and as black - the picture-to-video failure of the second test run
  (HISTORY item 57) - and right once ComfyUI ran without dynamic VRAM and
  with 6 GB kept free (Video, above).
  Sound and the cut (0.73.0): not heard on the VM - Røst's voices for short
  cartoon lines, a clip of a real voice through the sandbox's ffmpeg, Stable
  Audio's effects for 2-10 s shots, ACE-Step's theme, how the ducking sounds
  at the default volumes, and the cut's time in the sandbox (here 2.5 s for
  8 s at 704×1280; the reviewer's 23 s with 144 bubbles peaked at 1.7 GB).
- **The check at Extra** (0.71.0, §8): not run on the card. Unknown: how
  often Qwen3.8 finds the broken bodies klein draws, and how often it calls a
  right picture wrong (each false alarm costs a try); fingers are the least
  likely to be seen. And the time: a check, and a new try's two switches
  (ComfyUI loading klein again after the chat model, and back) - the turn's
  `check` and `load` steps measure both.

---

## 14. Build order

All five parts are built (0.1.0); see docs/HANDOFF.md and docs/HISTORY.md for what has and has not
run on the real hardware.

1. Install path: VM script, `install.sh`, compose, images, `update.sh`, guide.
2. Hub core: settings, auth, scheduler, llm supervisor, the three API formats.
3. Web UI: login, chat, queue, settings, models.
4. Harness: tools, projects + sync, skills, memory, artifacts, subagents,
   compaction, MCP, escalation.
5. Images (ComfyUI) and libraries (RAG).
