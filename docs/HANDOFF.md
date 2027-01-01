# Handoff

The state of SLQ Hub for whoever works on it next (a person or Claude): what is on main and on the VM, what waits, and -
honestly - what has not been seen on the real hardware. `docs/DESIGN.md` has the decisions and why. `docs/HISTORY.md`
has everything that was here before, one entry a version: search it, nobody has to read it to start.

Keep this file short. An entry moves to the top of HISTORY's entries, word for word, when its version is installed and
what it waited for is known.

## Next session - start here (written 2027-01-01, at 0.133.1)

**Where it stands.** main is 0.133.1. The VM ran 0.132.0 on 2027-01-01 (`https://hub.slq.dk/hub/api/health` says which).
0.132.1, 0.133.0 and 0.133.1 come with the next `sudo bash /opt/slq-hub/update.sh`. They are what the full check of
2026-12-25 found (the project doc `claude/check-0.131.1.md`), and that list is done but for what is under "Left" below.

**Waits for Søren**
- Where the backups go. They are on the data's own disk until `HUB_BACKUP_DIR` is set (docs/INSTALL.md, Backups).
- Haru without sound (0.131.1, below): PC or phone and which browser, Bluetooth or wired headphones, whether Haru's words
  showed in the bar, whether Talk with the chat's model sounds on the same device - and an export of a call.
- The boot platform (3D): the sole's length and width, or a photo with a ruler. `boot-platform-27.3d.json` has a guess
  for EU 27 (190 x 72 mm).
- Whether Talk speaks from his phone's speaker and waits while it does (0.130.2).
- `free -h` from the VM: one klein 9B prompt took 22 minutes to load after S2V (0.129.x).

**Left from the check**
- A second factor for the owner's sign-in from the internet: not built, his to choose (DESIGN §11, Sign-ins).
- The speech image keeps transformers 5.2.0, diffusers 0.29.0, filelock 4.2.4 and setuptools 81.0.0, which have known
  holes. Chatterbox was tried with these, the watermark (resemble-perth) imports `pkg_resources`, which setuptools no
  longer has in 84.1.0, and nothing here can hear whether a voice still sounds right. The holes need a model repository
  an attacker controls or a service the container does not run: its files are pinned by SHA-256 now, it is offline, and
  it has no way out. Move them together with a listening test on the VM.
- Pillow 13.0.0 has CVE-2026-137940 (a crash in ImageMath, which the Hub does not use) and no fixed release yet.

**0.133.1 (2027-01-01): the rest of the check's list - pushed, not yet installed.** Guards around each part of the page
(DESIGN §10), sign-ins written down, listed and refused in the same words (§11), the catalog's 142 files pinned and every
download compared with a SHA-256 (§4, `tools/pin_models.py`), SearXNG's image from before kept (§12), `Run.stream`
without going through every event, the message box by its own width, MCP servers on a phone, `--ink-3` at 4.5:1, four
packages newer (vite too), test_media_check the same with and without the hand model, and this file split in two. Tested:
test_sign_ins, test_downloads (two versions of a file, a commit that is gone, a part of another version), test_backups,
the suite in a fresh environment from the lock; in Chrome a broken message, a broken page, the System page, and the
message box at twelve widths. The pins came from Hugging Face's API; four small files were fetched from the real
Hugging Face here and checked, one of them broken off and gone on with. **Not verified on the VM**: how long the check of
a big file takes (some 10 s for 16 GB is an estimate), SearXNG's way back with the real docker. SLQ Tools signs in at the same address: a home-only person away from home now
gets a 401 where it was a 403.

**0.133.0 (2027-01-01): backups every night, a rollback that is safe to try, the trash, notices - pushed, not yet
installed.** The check's points 8 and 9, and from its "Also" list: a damaged settings.json, the files deleted chats left,
no word when the disk runs low, and `status` without dialogue and trainer. DESIGN §12 "Backups", "Housekeeping" and
"settings.json" say how and why. `tools/hub_update.py`: `backup` (SQLite's own copy of the database, the rest read while
the Hub runs), `timer` and `deploy/backup/`, `check_archive`, `restore_data` beside the data, `cmd_rollback` starting the
Hub again after any failure. `app/housekeeping.py`: `named`, `sweep`, `notices`. Tested: test_backups (the rollback's
failures one by one with a stand-in docker), test_housekeeping, the suite; four real `hub_update.py backup` runs against
`tests.devserver` while it ran, unpacked and compared with its data; the System page, the trash and a notice in Chrome,
also at 390 px. **Not verified on the VM**: the timer (`systemctl list-timers slq-hub-backup.timer` after the update),
how long a night's backup takes and how big it is with the real data, a rollback with the real docker, and the steps for
a new VM in docs/INSTALL.md. **For Søren to decide**: where the backups go. They are on the data's own disk until
`HUB_BACKUP_DIR` is set (docs/INSTALL.md, Backups). The first night of housekeeping is the second one after the update,
so the trash in Settings → System shows something from then on.

**0.132.1 (2027-01-01): the check's first seven faults - pushed, not yet installed.** The full check of 2026-12-25 (on
0.131.1, in the project doc `claude/check-0.131.1.md`) listed nine things to fix first; 1-7 are fixed here, each
reproduced before and tested after (DESIGN §7 "Looking through a folder", §5 "A caller that hangs up" and "Any text"):
(1) `rev-file` sent an .html with a NUL in it as a page with the owner's origin - now `routes._harmless`, tried again in
Chrome (no script ran, no key was made); (2-4) one link-safe walk (`projects/walk.py`) under the Files panel,
list_files, search_files, the history, the ZIP and a turn's files: a .venv, 2,100 files in one folder, node_modules
(20,000 files: 1.69 s -> 0.01 s here), a check-in of 22,000 files (1.2 s -> 0.15 s) and off the event loop; (5) download
names as `filename*`; (6) half an emoji in a person's stream and result - and in any JSON answer (`app/wire.py`); (7) a
caller that hangs up takes its job along, for all three API formats, pictures and `/hub/api/device/ask`, tried against a
real uvicorn (`test_hang_up.py`). Found on the way and fixed: the history read through links, and one file name that is
not UTF-8 ended every later write of its project. **Not verified on the VM**: that llama-server and ComfyUI stop at once
when the Hub drops a request that is not streamed (the fakes do), and that a proxy in between passes the hang-up on.

**0.132.0 (2026-12-28): the chat in SLQ Tools - the owner's device turns, and one question with a sign-in -
installed.** SLQ Tools (Søren's Android app, its own code, not in this repo) got the Hub's chat, its chats kept on the
phone. Built here (DESIGN "People's chats: device turns", the 0.132.0 paragraphs): `DeviceInfo.owner` - the owner's own
device turn has his skills (private and internal too), code where the sandbox can confine it, his name from Settings, and
counts as the owner's; `POST /hub/api/device/ask` - the model API's chat for an app that is signed in, no tools, no
address fetched, two at a time, in MEMBER_ROUTES. The model API still refuses a member's sign-in. Tested: test_people's
three new tests, the whole suite; the app against `tests.devserver`. **Not verified**: bash in an owner's device turn on
the VM, the app through hub.slq.dk. Next: sign in from the app, a chat with one of his private skills and one that runs
code, and Økonomi without a key.

**0.131.1 (2026-12-06): Haru without sound - measured from now on, the raw microphone - not yet installed.** Chat 369
(0.131.0 installed): Talk with Haru worked - Gemma off the card, Haru-4B F16 loaded, 18.5 s, "My name is Soren" heard
by Moonshine, Haru's lines ("Oh yeah." ... "All right, thank you. You're back."), both sides kept - but Søren: "Det
virkede... Men jeg havde ingen lyd". Here the page's playback works: in Chrome against the dev server's fake Haru, 31
sources started 0.15 s ahead with the context running, and an analyser on them read the tone's level throughout. So
where the sound went on his device is not known: which device, browser and headphones he used, whether Haru's lines
showed in the bar while he talked, and whether Talk with the chat's model is heard there were asked. Built (DESIGN
"Talk with Haru", the 0.131.1 paragraph): the microphone raw for Haru, as speech.cpp's own page takes it
(echoCancellation, noiseSuppression, autoGainControl false - 0.131.0 had "all", which puts the system's audio in its
call mode); the page counts what it receives and plays, its levels and the AudioContext's state, shows that line under
the lines while talking with a Test sound button (and one beside the card when idle), and sends it with the hang-up;
the Hub keeps it with its own frames made/sent in the `dialogue` block (`frames`, `sent`, `page`), and the export
prints a "sound:" line. Tested: test_haru (the hang-up's numbers kept within bounds, the agent cut, unknown keys
dropped; the export's line, and its words when the page did not hang up), the suite; in Chrome: the line, both Test
sound buttons, the export. **Not verified**: anything on his device. Next: his answers, and an export of a call with
0.131.1 - its "sound:" line says whether the page got Haru's frames, played them, and at what level.

**0.131.0 (2026-12-06): Talk with Haru - built, not yet installed.** Søren ran `tools/haru-test.sh f16`: loaded in
3.24 s, RTFx 4.25, ~31 ms a step (Q8_0: 47 ms). With his answers (F16, both sides kept, the model's own voice) Talk got
its Haru mode (DESIGN "Talk", "Talk with Haru (0.131.0)"): a new container `dialogue` (Ubuntu 24.04, RADV, speech.cpp
0.12.0's Vulkan zip pinned by SHA-256, `dialogued.py` starting/stopping `speech serve` on port 7401), the residency
`dialogue:<id>` taking the whole card through the queue, the catalog's `haru-4b-f16` / `haru-4b-q8` in speech.cpp's own
folder layout (the test's files count as downloaded; the update gives them to uid 1000), the Hub's first WebSocket
`/hub/api/talk/haru` relaying the page's 24 kHz microphone to /v1/dialogue and Haru's frames and text back, the user's
side heard by Moonshine while it goes on, and both sides kept as one `dialogue` message (a card in the chat, a
transcript for the chat's model joined with his next message, a list in the export). The bar: Chat model | Haru,
Call Haru / Hang up, the model, Haru's card, the lines as they come, a clock of 30 minutes. Help page: "Talk with
Haru". Tested here: test_haru (a whole conversation through a real WebSocket server standing in for speech.cpp -
the start message, the audio counted, frames and text relayed, the ear's piece, the message and title kept;
reloaded when its container lost it; hang up while it loads; load failure, refusal, its 30-minute limit, no ear;
the owner only, not from another site; the transcript and what the chat's model gets; the export; files kept while
it is on the card), dialogued with a stand-in `speech` (paths, arguments, ready, kept, unload, speech.cpp's own
error line, the token), test_hub_update (built, mounted, its way out tried, the files given to uid 1000),
test_internet (the firewall's .15), test_help; the whole suite but test_sandbox_daemon's two (they fail the same on
0.130.7 in this sandbox: its kernel, not the Hub); the frontend built and, in Chrome with a fake microphone against
the dev server's fake Haru, a call: switch, card, Call Haru, the lines, Hang up, the card in the chat.
**Not verified** (nothing of it has run on the VM): the image build (the zip's download, unzip keeping speech's mode,
`speech --version` with no GPU), RADV for uid 1000 with the render group in that container (the test ran as root),
`speech serve` taking a .gguf path and listening on 0.0.0.0, the load through the queue (Gemma off the card first),
a live conversation's feel - latency (133 ms frame + ~31 ms + the 150 ms lead + the network), late frames, Haru's
English with a card, echo without headphones, the gate's thresholds with his microphone, Moonshine on the pieces,
Gemma's reload after. **Søren must turn on Websockets Support for the Hub's host in Nginx Proxy Manager** (the page
says so if it is off). Next: install, download nothing (the test's F16 and Q8_0 are there), open Talk in a chat,
Haru, Call Haru - with headphones - and send the chat's export.

Older entries, the state at 0.100.0, what was checked and how, and the numbered list of what has not been seen on the
card (items 1-122) are in `docs/HISTORY.md`.

## The machine, as installed

- **Host** TX82PVE: Proxmox VE 8.4.19 (its support ended 2026-08-31, the UI
  says), kernel 6.8.12-37-pve, AMD CPU, GRUB, `quiet iommu=pt`.
- **Host passthrough config** (changed 2026-10-22): `/etc/modprobe.d/vfio.conf`
  = `options vfio-pci ids=1002:744c,1002:ab30,1002:73bf,1002:ab28
  disable_idle_d3=1` and `softdep radeon|amdgpu|snd_hda_intel pre: vfio-pci`.
  Before, the IDs were only those of a Navi 21 card (73bf/ab28, kept in case
  that card is still in the machine), so nothing bound the 7900 XTX at boot:
  the host's snd_hda_intel took its audio function and the card was the
  host's boot console. amdgpu and radeon are blacklisted. `vreset.service`
  (it only ran `echo device_specific > .../0000:0a:00.0/reset_method`, which
  the kernel rejects for this card) is disabled. `/etc/modules` still lists
  `vfio_virqfd` (gone since kernel 6.2; a harmless warning).
- **The card**: Sapphire NITRO+ RX 7900 XTX Vapor-X, host `0000:0a:00.0`
  `[1002:744c]` (rev c8) and `.1` HDMI audio `[1002:ab30]`, IOMMU groups 18
  and 19. No reset method (`Inappropriate ioctl for device` on reset).
- **VM 222** `Ubuntu-SLQHub`, made by hand (not `create-vm.sh`): q35, OVMF
  with `pre-enrolled-keys=0`, `cpu: host`, 12 cores, 40960 MB, `balloon: 0`,
  530G on `VMDisc01`, `hostpci0: 0000:0a:00,pcie=1` (all functions, no
  `x-vga`), default display, agent on, `onboot: 1`. Ubuntu 24.04 from the
  24.04.2 ISO, hostname `slq-hub`, Linux user `adminsorenlyder`, IP
  30.11.0.222, `/` on LVM with the whole disk (526.95g). HWE kernel
  7.0.0-38-generic with `amdgpu.runpm=0`, amdgpu-dkms `7.1.9-2407772.24.04`
  (31.60), Docker 29.9.2. In the guest the card is `01:00.0`: `CP RS64
  enable`, `PCIE atomic ops is not supported` (KFD accepts it anyway - GFX11
  RS64 firmware), `BAR=256M`, 24560M VRAM.
- **VM 104** `OllamaWebui` (the old GPU VM): `onboot: 0`, kept as a fallback.
  35000 MB, 470G. The top of its config (bios, machine, hostpci) not seen.

## What happened on the first install

Kept for diagnosis - the error strings are what to search for next time.

1. **Card moved from VM 104 without a host reboot**: VM 222 would not start -
   `error writing '1' to '/sys/bus/pci/devices/0000:0a:00.0/reset':
   Inappropriate ioctl for device`, then `kvm: ../hw/pci/pci.c:1654:
   pci_irq_handler: Assertion '0 <= irq_num && irq_num < PCI_NUM_PINS'
   failed` (the card answered config reads with 0xFF). A host reboot fixed it.
2. **The Ubuntu installer with the card, idle ~34 minutes**: `QEMU[4519]:
   error: kvm run failed Bad address` - amdgpu reading register 0x5466
   (`mov r12d,[r12]`, R12 = rmmio + 0x15198) and the host unable to satisfy
   it. The console froze. A reset from the UI then logged `kvm: vfio: Unable
   to power on device, stuck in D3` and `vfio_bar_restore: reset recovery -
   restoring BARs`, leaving `qmpstatus: prelaunch` (no "running" overlay in
   the tree).
3. **A false stop in `install.sh`**: "the amdgpu module is not loaded" while
   `/proc/modules` listed it - `lsmod | grep -q` under pipefail (SIGPIPE).
   Fixed in 0.1.3.

### The D3 problem

Working explanation, not proven: amdgpu's runtime power management (BACO, on
by default for Navi 31) put the idle card into D3, and it did not come back;
the read at step 2 was the next access. Step 1 fits too (the card left in a
low-power state after VM 104). The alternative is QEMU issue #2574 ("kvm run
failed Bad address" with Navi 31 and guest kernels 6.7+, no cause found
there). In place now: `amdgpu.runpm=0` in the guest (`install.sh` writes it,
the GPU check reports it), `disable_idle_d3=1` and early vfio-pci binding on
the host, and Ubuntu installed without the card (`docs/INSTALL.md`). Since
then the VM rebooted once with the card (`install.sh`'s reboot) and came
back. Watch for the two error strings above in `journalctl -b | grep QEMU` on
the host if the VM ever stops by itself.

## Where things are

| Path | What |
|---|---|
| `backend/app/gpu/scheduler.py` | The queue. Everything that uses the card goes through `acquire()`. |
| `backend/app/gpu/backend.py`, `runner.py`, `aux.py` | Loading/unloading on the card; the llama-server supervisor client; CPU helper servers. |
| `backend/app/api/` | Ollama, OpenAI, Anthropic formats. |
| `backend/app/catalog.py`, `hf.py`, `downloads.py` | The model catalog (bundled, pinned in `catalog/pins.json` by `tools/pin_models.py`, + `data/models.custom.json` + overrides), Hugging Face lookups for Add from Hugging Face, the in-app download queue. |
| `backend/app/agent/loop.py` | The agent loop (`Engine`) and turns (`Agent`). |
| `backend/app/chats/export.py` | A chat as Markdown, or as the troubleshooting ZIP (`GET /hub/api/chats/{id}/export?format=md|zip`). |
| `backend/app/agent/tools/` | The tools; `meta_tools.py` has `task` and `escalate`; `mcp.py` the MCP client. |
| `backend/app/projects/` | Projects, folders, the history (`syncstore.py`), a project's repository (`repo.py`), and `walk.py` (0.132.1): every look through a folder goes through it. |
| `backend/app/images/` | ComfyUI workflows, the image pipeline (by family), `sources.py` (SDXL checkpoints from Civitai and Hugging Face links). |
| `backend/app/audio/`, `backend/app/agent/tools/audio.py` | Sound: the ACE-Step and Stable Audio 3 graphs (`workflows.py`), the pipeline (models, routing, ComfyUI through the queue, speech), the speech service's client and voice labels (`speech.py`), the WAV reader (`wavfile.py`); the three tools. |
| `frontend/src/lib/help.ts`, `frontend/src/components/Help.tsx`, `backend/app/ui/help_routes.py` | Help (0.20.0): the text, by section, with the tools each item is about; the page (owner: `views/HelpView.tsx`, a person: in `PersonApp`); what works on this Hub now. |
| `backend/app/evals/`, `frontend/src/components/TestsTab.tsx` | Tests (0.21.0): the cases (`suite.py`), their input files and answers (`fixtures.py`), the Hub's checks (`checks.py`), the sandbox's checks (`check_lib.py`, run in the sandbox only), the runner and its storage (`runner.py`, table `test_runs`), the export (`export.py`), the API (`routes.py`); the Settings tab. `backend/tests/dev_evals.py` answers each case for the dev server. |
| `backend/app/video/`, `backend/app/agent/tools/video.py` | Video (0.19.0): the Wan 2.2 graphs (`workflows.py`), the pipeline (models, sizes, ComfyUI through the queue), the `video_generate` tool. Speech to video (0.112.0): `wan_s2v` and `VideoPipeline.speak`, used by Movies' talking shots only. |
| `services/speech/server.py` | The speech service (Chatterbox on the CPU): text pieces, voices, the two model families, NDJSON over aiohttp. |
| `services/dialogue/`, `backend/app/gpu/dialogue.py`, `backend/app/audio/haru.py` | Talk with Haru (0.131.0): the dialogue container (speech.cpp's `speech serve` with Haru-4B on the card through Vulkan, started and stopped by `dialogued.py`), its client and the `dialogue:<id>` residency, and the Hub's WebSocket that relays a conversation and keeps both sides in the chat. |
| `services/comfyui/nodes/slq_audio/` | The Hub's own ComfyUI nodes (0.18.0): ACE-Step timbre and cover source, the planner-free text encoder, Mel-Band RoFormer stems, Seed-VC voice conversion (README.md there; the image installs them with Seed-VC and MSST at pinned commits). |
| `backend/app/rag/` | Libraries: extraction, indexing, search, the `library_search` tool. |
| `backend/app/movies/`, `frontend/src/views/MoviesView.tsx`, `frontend/src/views/CharactersView.tsx` | Movies (0.72.0): series, cast, sets, episodes and their jobs (`studio.py`), the sound and the cut (`sound.py`, `cut.py`, `render_overlays.py`). Characters (0.111.0): the library, the recipe, the check, training and tonight's starts (`characters.py`, `character_routes.py`); `common.py`'s `ACTOR` and `as_actor` (whose request, a person's user id on their jobs). Talking shots (0.112.0): `cut.py`'s talker, voice and stamp, `studio.py`'s `_talking` and the talk rules. |
| `backend/app/personas/`, `backend/app/agent/tools/persona.py`, `frontend/src/views/PersonasView.tsx`, `frontend/src/views/PersonaTasks.tsx` | Personas (0.74.0): the personas and their files, memory, portraits and voice (`store.py`), their system prompt and condensing (`prompt.py`), the `remember` tool; the page, the player (`lib/personas.ts`). Tasks and posts (0.75.0): the schedule, a task's run and the posts (`tasks.py`), `post_draft`; the Tasks and Posts tabs and the review list (`PersonaTasks.tsx`). Instagram (0.76.0): the app, the account, posting (`instagram.py`); the Posts tab's Instagram box and the cards' Approve and post. |
| `backend/app/sandbox_job.py`, `backend/app/audio/clips.py` | A command in the sandbox for the Hub's own jobs (Movies' preview and cut, voice clips); a clip of a real voice as the speech models take it. |
| `backend/app/cli.py` | `selftest`, `set-password`, `create-key`, `keys`. |
| `frontend/src/` | The UI: `views/` (chat, project, libraries, settings), `components/`, `lib/turns.ts` (the turn view model for history and live runs). |
| `frontend/src/model3d/`, `services/sandbox/hub3d.py` | The 3D editor (0.87.0): `Editor.tsx` (the panel), `geometry.ts` (the format and the build with manifold-3d, no three.js - node runs it in the tests), `Viewport.ts` (three.js: the plate, the solid, ghosts, the handles), `tree.ts`, `printers.ts`, `meshio.ts` (STL/3MF/OBJ in), `files.ts` and `DesignMenu.tsx` (light: the chat and Files use them); hub3d's design section builds the same in the sandbox (`hub3d format`, `hub3d design`); `tools/make_3d_font.py` writes both copies of the font. |
| `frontend/src/chat/`, `frontend/chat.html` | The phone chat page (`/chat`): its own entry, on the model API with a key (`hub.ts`), chats in IndexedDB on the device (`store.ts`). |
| `backend/app/agent/device.py`, `backend/app/ui/people_routes.py` | People's chats (device turns: the temporary folder, the result, what is deleted) and the People settings API. `backend/app/gate.py` has `MEMBER_ROUTES`. |
| `frontend/src/person/` | The chat a person gets (`PersonApp.tsx`), their IndexedDB store (`store.ts`), the device-turn flow (`turns.ts`). |
| `services/sandbox/confine.py` | Landlock confinement for people's commands, and `--offline` (no TCP connections) for code while the internet asks first (used by `execd.py`). |
| `services/sandbox/winshot.py`, `dotnet_windows.py`, `backend/app/agent/tools/windows.py` | Windows programs on a virtual screen: the runner in the sandbox (Wine, Xvfb, xdotool, OCR; HubKeys, the typing helper, is its `HUBKEYS_PROGRAM`; `--setup` makes the prefix and builds HubKeys into it at the image build), the Windows .NET parts for the image (packs, runtime), the `windows_app` tool. |
| `backend/app/agent/internet.py`, `backend/app/netfetch.py` | Internet for the assistant (what asks, what "always" keeps); the fetch guard with its pinned connections. |
| `deploy/firewall/`, `deploy/backup/`, `tools/hub_update.py` | The VM's firewall (the sandbox off the LAN, the model containers off everything outside `inner`); the nightly backup's timer; the updater, which installs both, tries the model containers' way out, and makes and restores the backups. |
| `backend/app/housekeeping.py`, `backend/app/wire.py`, `frontend/src/components/Crash.tsx` | The night's tidying, the trash and the notices (0.133.0); text and file names on their way out (0.132.1); what stands in for a part of the page that stopped (0.133.1). |
| `services/` | The llm supervisor, the ComfyUI image, the sandbox daemon, the speech service, the dialogue service. |

## Working on it

    # backend tests (Python 3.12+)
    cd backend && pip install -r requirements.txt -r requirements-dev.txt
    python -m pytest -q -p no:cacheprovider

    # the Hub with fake services, for UI work (soren / correct horse battery)
    cd frontend && npm install && npx vite build
    cd ../backend && python -m tests.devserver --port 8080
    #   or run `npm run dev` in frontend/ (port 5173, proxies to :8080)

    # windows_app for real: Wine, Xvfb, xdotool, ImageMagick, Tesseract and dotnet on
    # this machine, the Windows runtime from `dotnet_windows.py runtime DIR`, then a
    # prefix from `winshot.py --setup DIR` (it builds HubKeys into it; both scripts in
    # services/sandbox). Run as the prefix's owner (Wine refuses another user's)
    SLQ_TEST_WINE=1 HUB_WINE_PREFIX=DIR HUB_DOTNET_WINDOWS=DIR python -m pytest tests/test_windows.py -k real

    # the dev Hub against a real sandbox container that mounts its data/workspace
    # as /workspace (token "tok"); the fake model's "window" uses windows_app
    python -m tests.devserver --port 8080 --data DIR --sandbox http://IP:7000

    # Settings -> Tests end to end without Docker: the sandbox daemon on this
    # machine (its python3 needs numpy, Pillow, python-docx, openpyxl, pandas,
    # matplotlib; ffmpeg, Tesseract and dotnet for those cases), /workspace a
    # link to the dev Hub's workspace; the fake model answers each case well
    ln -sfn DIR/data/workspace /workspace
    EXECD_ROOT=/workspace EXECD_TOKEN=tok python3 ../services/sandbox/execd.py &
    python -m tests.devserver --port 8080 --data DIR --sandbox http://127.0.0.1:7000

    # checks before a push
    cd frontend && npx tsc --noEmit && npx vite build
    shellcheck install.sh update.sh proxmox/create-vm.sh deploy/firewall/*.sh tools/*.sh

## Known limits (by design, for now)

- One owner. People the owner adds use the chat with their chats on their
  own device: no sync between devices (Export/Import moves them), every
  message carries the chat's files, no projects, libraries or memory. API
  keys for apps. Movies is theirs too (0.111.0): their series and characters
  live on the Hub; a series is seen by its owner alone (not shared, not seen
  by the admin); a person's LoRA training waits for the admin.
- Talking shots (0.112.0): one speaker per shot (the first in the picture
  with a line); the others' lines are heard over the clip without moving a
  mouth. 16 frames a second, made in pieces of about 5 s; no lip sync in a
  chat's videos (the assistant's tool has no speech-to-video).
- A person's code shares the sandbox container with the owner's commands:
  it cannot read their files, environment or memory, but it can see their
  command lines while they run. No shared memory (`/dev/shm`) for it, so
  Python multiprocessing does not work there.
- Tool calls in a turn run one after another, not in parallel.
- Approvals wait up to ten minutes (then: deny). Meanwhile the turn gives the
  card up; after the answer it queues again, and if the card was switched to
  other work, its model loads again (without its prompt cache).
- Offline code (internet asking first) has no network at all - no TCP
  connections, not even to a server it starts on localhost, and no UDP, so no
  DNS. Unix sockets remain, so it can still talk to a process that is online
  already (one a command allowed "always" left running).
- While the internet asks first, artifacts load nothing from the web; a page
  of the Hub loaded before switching to "Ask first" keeps letting an
  artifact's frame navigate away until it is reloaded.
- Windows programs run under Wine: 64-bit only, close to Windows but not
  identical, one at a time, each call from the start; not in people's chats.
  A typed character that is not on the (US) keyboard reaches the program as
  a Unicode packet: its KeyDown sees `VK_PACKET`, as on Windows.
- Skills are chosen by hand for each chat or project; nothing is picked on
  its own. A skill's scripts run only where code may run (the owner's chats,
  a person's with "May run code"). The chosen skills' SKILL.md texts share
  40,000 characters of the prompt; a longer one is read when needed.
- Costs count the card's own power reading (plus a fixed number of watts for
  the rest of the PC, if set) at one fixed price - not the PC at the socket,
  not hourly prices. Answers from before 0.24.0 have no energy.
- The independent review sees the working folder's files (not `.git`,
  `node_modules` and the like, nothing outside the folder) and the turn's
  artifacts; it names files that changed while it ran but undoes nothing.
  Once a turn; not in people's chats, on the cloud or in test runs.
- Move to a project: only a chat outside a project, into one project; a file
  the project has by the same name with other content (or a name alike but
  for case) stops the move until one of the two is renamed or deleted
  (attachments excepted: renamed); FIFOs and sockets stay behind; the old
  folder is kept in `data/trash`, which nothing empties yet. A background
  job a turn left running and that writes by the old absolute path makes
  `chats/<id>` again - an orphan folder.
- NOTES.md: the reminder is not stored with the turn, so with thinking off
  the next turn's prompt cache ends where it was; the turn after the file
  first appears reads its prompt again once (the line in the system prompt).
- The run's live events are kept in memory for an hour; the stored messages
  are permanent.
- No custom ComfyUI workflows yet: pictures, sound and video come from the
  Hub's own graphs. Speech, music, sound effects and video are one file per
  call (a video 10 s at most); a remake re-performs a song from its start
  (5 minutes at most), not a chosen part of it; ffmpeg in bash mixes and
  cuts.
