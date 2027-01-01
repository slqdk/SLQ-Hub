# Handoff

The state of SLQ Hub for whoever works on it next (a person or Claude).
Read `docs/DESIGN.md` for the decisions; this file says what exists, what
has been checked, and - honestly - what has not.

## Next session - start here (written 2027-01-01, at 0.133.0)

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

**0.132.0 (2026-12-28): the chat in SLQ Tools - the owner's device turns, and one question with a sign-in - not yet
installed.** SLQ Tools (Søren's Android app, its own code, not in this repo) got the Hub's chat, its chats kept on the
phone. Built here (DESIGN "People's chats: device turns", the 0.132.0 paragraphs): `DeviceInfo.owner` - the owner's own
device turn has his skills (private and internal too), code where the sandbox can confine it, his name from Settings, and
counts as the owner's; `POST /hub/api/device/ask` - the model API's chat for an app that is signed in, no tools, no
address fetched, two at a time, in MEMBER_ROUTES. The model API still refuses a member's sign-in. Tested: test_people's
three new tests, the whole suite; the app against `tests.devserver`. **Not verified**: anything on the VM - bash in an
owner's device turn there, the app through hub.slq.dk. The app says so itself when the Hub is older than 0.132.0. Next:
install, sign in from the app, a chat with one of his private skills and one that runs code, and Økonomi without a key.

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

**0.130.7 (2026-12-06): Haru-4B keeps up on the card - F16 to be heard next; the test keeps both.** Søren ran
`tools/haru-test.sh` (0.130.6) on the VM: RADV saw "AMD Radeon RX 7900 XTX (RADV NAVI31)" (Mesa 25.2.8, beside
llvmpipe); speech.cpp's devices: Vulkan0, 25.8 GB, 25.7 GB free with llm/ComfyUI/trainer stopped; haru-4b:q8_0
fetched in 81 s at 82 MB/s, SHA-256 checked, loaded on Vulkan0 in 2.29 s; 20.13 s of audio in 151 frames computed
in 7.046 s, RTFx 2.86 - about 47 ms a step against 133 (the RTX 2080's 34 in speech.cpp's own measurement); what it
said, speaking first into silence, rambled (a base model with nothing to answer). The average says nothing of single
late steps: a live conversation will. The services came back. His answers to what Talk should do with it: "Prøv F16
først" (hear F16 against Q8_0 before building), "Begge sider" (the chat keeps both sides - Moonshine writes his,
Haru's text its own), "Modellens egen" (no voice clip). 0.130.7: the test's sample replaces only its own type's
(haru-4b:q8_0 or haru-4b:f16), so the two stand side by side in Settings -> Assistant -> Sound. Next: his ears on
F16 vs Q8_0, then the Haru mode in Talk as DESIGN ("Haru-4B, measured first") plans it, with both sides kept.

**0.130.6 (2026-12-06): a test of Haru-4B on the card - pushed, not yet run.** Chat 368 (0.130.4, Talk): "Hello, how
are you?" answered in 2 s, 16,282 of 16,298 tokens cached - Talk with Gemma 4 31B works as 0.130.1 meant. Then
Søren: "Vi skal måske se om vi kan få den lille 4B model til at virke? På amd". Found (DESIGN "Talk", "Haru-4B,
measured first"): Haru's own PyTorch is for NVIDIA, unmeasured on ROCm; speech.cpp 0.12.0 runs the whole model from
one GGUF through Vulkan, Q8_0 in 34 ms a step on an RTX 2080 (the limit is 133 ms). Built `tools/haru-test.sh`: on
the VM, as root, it stops llm/ComfyUI/the trainer, runs speech.cpp's Linux Vulkan release in a throwaway Ubuntu 24.04
container with /dev/dri and the render group, Haru-4B (q8_0 unless f16 etc. is given; kept in models/speechcpp)
speaking first to 20 s of silence (or hearing a .wav), says the RTFx and ms a step, adds the reply to Settings ->
Assistant -> Sound (speech.json, speech-haru-4b-TYPE.mp3, owned like the folder), and starts the services again.
Checked here: shellcheck (the script and the container script it writes), the silence file, the verdict and the
samples merge on fake output, the release's archive and SHA256SUMS (HTTP 200). Not run here: the installer (refused:
untrusted code), Vulkan, the model, docker. **Not verified**: everything on the VM - that RADV sees the 7900 XTX in a
container, the speed, the sound. Next: his output decides - RTFx well above 1 -> a dialogue service and a Haru mode
in Talk (DESIGN says how); below -> PyTorch on ROCm, or not at all.

**0.130.5 (2026-12-06): 3D grooves, true cut warnings, a page's photos - pushed, not yet installed.** Chat 367
(0.130.4 installed, qwen4-35b-a3b, the same words, no picture): all four of 0.130.4's checks passed - `hub3d format`
read whole, the shop's two photos fetched (curl) and looked at, the format's platform example scaled to 184 x 69
with the toe rising, `bambu-p2s`. 27 steps, 502 s: its own scaling broke a polygon's closing edge (the piece-count
line led it there), and grooves under the sole - a group of hole boxes - cut nothing, silently, with hole: true on
the group as well; as solids in a hole group they cut, and were then said to "cut all of sole from z 0 to 1" (the
check went by boxes; the model drew the underside itself to see). `web_fetch`'s list from the real page: the
e-maerket header banner first, each photo as .webp and .png, 80 x 80 thumbnails of other colours. Its answer said
"no supports" for a toe underside sloping ~15 degrees. Built (DESIGN §8, the 0.130.5 paragraph): `build_design`'s
`level` says when a group's parts are all holes; `cut_warnings` says "all of" only when `takes_all`; the guide's
hole-group sentence and the platform example's supports (the slicer's - Søren: "Det gør sliceren");
`page_pictures` without banners, trust marks and
thumbnails, one photo once (.png over .webp). Tested: test_design3d (both group-of-holes forms said, the solid
untouched; grooves in a hole group cut without a ! line; a flat cut and a bigger-every-way hole still said),
test_internet (the dansk.dk forms), `hub3d selftest`; chat 367's own design now reports READY. **Not verified**: on
the VM; other shops' HTML; the language drift (Danish to an English message) is still not addressed.

**0.130.4 (2026-12-06): 3D - read all of the format, look at the thing it must fit - pushed, not yet installed.**
Chat 366 (0.130.3 installed, qwen4-35b-a3b, the same words as chat 363 but no picture): it fetched the shop page,
asked how much (4.5 cm, typed), what (the platform only) and even or wedge (even), wrote a design, 45 mm, flat on the
plate, and said its 185 x 68 mm were guesses - what 0.130.3 was for. But: it ran `hub3d format 2>&1 | head -120` and
read 120 of the guide's 221 lines - the new paragraph, not one example; it never looked at the boot (the page's
pictures went with its HTML), so the platform is a flat block, the boot's toe spring rising over it; it laid the
design out for an A1 mini (too short), then a P1S; its notes and answer were Danish to an English message. Built
(DESIGN §8, the 0.130.4 paragraph under "The design is what the assistant hands over"): the bash tool's note for a
reference read in part, the prompt's "read all of `hub3d format`", `web_fetch`'s "Pictures on the page",
`PRINT3D_FIT`'s "a thing it must fit gives its shape: look at a picture of it", the guide's even platform that rises
with the sole and its printer (the P2S unless the user names another). Tested: test_agent_guards (the note: head,
grep, cd before it; not on its own, not for hub3d design), test_internet (a fake shop page: share picture first,
www. once, no logo/badge/SVG/icon, after cut text; the picture fetched reaches the model), test_hub3d,
test_design3d, `hub3d selftest`; the dense-text budget to 15,900. **Not verified**: real shop pages (dansk.dk's
HTML was not seen here - only its og:image name); that the model fetches a picture and models the toe spring
from it; that it now runs `hub3d format` whole. The language drift (Danish notes to an English message) is not
addressed.

**0.130.3 (2026-12-06): 3D - the design is what the assistant hands over - pushed, not yet installed.** Chat 363
(0.130.2, qwen4-35b-a3b): "Make a 3D model of this shoe in size 27. focus on the bottom part, as i need to make the
shoe higher" with a product photo of a teddy boot; asked, he chose "a wedge/platform sole that attaches UNDER the
boot" and typed "4,5 cm". The model took a height that changes along a thing for something a design cannot make,
built it in Python and handed over two STLs and a script; it made the heel 45 mm and the toe 12 of its own accord
("a wedge is more comfortable"), the slope underneath and the top flat - measured on its STL: it stands on its rear
55 mm, the toe 33 mm in the air - and it read hub3d's "stands on 27% of its shadow" as print orientation and turned
a copy over. Søren: "Den skulle have lavet en 3D model jeg kunne arbejde videre i... I øvrigt, så er den forkert".
Built (DESIGN §8 "The design is what the assistant hands over"): the prompt's 3D section names the design first and
as what the user goes on with, code only for what parts cannot make and then as a mesh part, and `PRINT3D_FIT` (the
user's sizes as given, standing as it is used, a fitted thing's sizes asked for or named as guesses); `hub3d format`:
a paragraph on heights that change along a thing and a fourth example, `DESIGN_PLATFORM`; `hub3d.save` names the
mesh part (not for `hub3d design`'s own files); the "stands on" line says what it means in use. Tested: test_hub3d
(the prompt, save's note), test_design3d (the platform alike in geometry.ts and hub3d, the chat's wedge said to
rock, the platform READY without a ! line), `hub3d selftest`. Søren got the platform for his boot as a design made
here (boot-platform-27.3d.json: a 140-point outline, the toe spring and heel rounding measured from the product
photo, 190 x 72 mm guessed for size 27 - he is to measure the sole). **Not verified**: that qwen4-35b-a3b (or Gemma
4 31B) now writes a design for such a request - the same words and picture in a new chat, then look for a .3d.json
with outlines turned on their side and a flat underside; that the platform example does not make the model build
soles where none was asked; the editor showing three outline holes on their side (geometry.ts builds the example in
the parity test; not seen in a browser).

**0.130.2 (2026-12-06): Talk speaks from a speaker - pushed, not yet installed.** Chat 362 (0.130.1 installed): the
speed is fixed - "Good morning" answered in 1 s with 16,040 of 16,053 tokens cached, slot 1 took the title, a news turn
with two tools in 11 s (49,103 of 50,845 cached) - but "jeg syntes ikke den snakker til mig". Diagnosis (asked him to
confirm with Push to talk; not confirmed yet): from a speaker its voice comes back into the microphone - Chrome cancels
only RTCPeerConnection audio, not the page's own Web Audio - and hands-free counted it as talking over it and stopped
the voice in ~0.3 s; the answer stayed written. Built (DESIGN "Talk", "Its own voice"): hands-free ignores the
microphone while its voice plays and 0.4 s after; Stop in the bar; "Talking stops it" (off by default) for a headset;
`echoCancellation: "all"` asked for. Seen in the dev server with a looping microphone: off - the whole answer said
over the room's speech, then listening again; on - talking stops it. **Not verified**: that he now hears it on his
phone (if it is still silent or very quiet there, Android may route a page's sound to the earpiece while an
echo-cancelled microphone is open - measure with the voice sample in the bar); what `echo` his Chrome reports.

**0.130.1 (2026-12-06): Talk's first answer, and every new chat's - pushed, not yet installed.** Søren, after
installing 0.130.0: "Jeg syntes den tænker for længe". His exports, chat 360 (Talk) and chat 361: (1) ComfyUI had the
card - Gemma 4 31B loaded for 20 s, then read 16,700 tokens of system prompt and 38 tools (~700 tokens/s: 17-24 s);
meanwhile he (and his kids) went on talking, and each new piece stopped the turn before (`interrupt` at the first
sound). (2) His Gemma ran with **one slot** (`n_slots = 1`): the title after the first answer took the only slot, the
chat's 2.8 GB state was over the 2 GB RAM cache ("exceeds cache size limit ... skipping"), and the next turn read all
16,811 tokens again (24 s, 1 cached). He set Slots to 2 at 07:17 but the server was not loaded again (chat 361's log
is the same process, still slot 0 only) - told him to press Free the GPU; Settings now offers "Load it again now".
(3) A new chat never reused the chat before: the system prompt named `/workspace/chats/<id>` ~800 tokens in, before
the rest and the tools, and llama-server reuses a slot only at >= 10 % similarity - chat 361's first turn: 16,060
tokens, 1 cached, 23 s. Built (DESIGN §7 and "Talk"): `Agent.warm` + `/hub/api/talk/ready` (Talk reads the chat when
it opens; a test checks the request equals the next spoken turn's but for its words), a new chat saved when Talk
opens (deleted again if nothing is said), talking while it thinks no longer drops the answer (words replace the turn
at work; talking over the voice stops only the voice), `unloop()` in the speech service (his "I don't know what to
say." x6), the folder not named for chats of their own ("pwd shows where it is"), the reload toast and a one-slot
note. Seen in the dev server with a fake microphone: getting ready (loading, reading, ready) with a turn heard
meanwhile and sent after, a cough while it thinks (the answer still said), words while it thinks (Stop, then the
message), talking over the voice, a new chat from the home page used and unused (deleted), 1280 and 390 px. **Not
verified on the VM**: that a new chat's first request now reuses ~16,000 tokens from the chat before (look at
`cached_tokens` in an export: two new chats in a row at the same level); Gemma 4's `<|think|>` sits at the top of the
system turn, so Quick (Talk) and Think (typed chats by default) share nothing - Talk's warm-up covers its first turn,
but switching levels in a chat re-reads it once. Whether he pressed Free the GPU (2 slots). Haru 4B: still later.

**0.130.0 (2026-12-05): Talk - a spoken conversation with the chat's model, in English - pushed, not yet installed.**
Søren, 20:40: "Haru 4B er det rigtigt at jeg kan snakke med en model lige som den her nærmst live?", then (English only)
"Vi kører med den klogeste løsning så", and of the ways to talk "1 og 2": hands-free AND push to talk, the chat's own
model now AND Haru 4B later if it runs on his AMD card (not started: test it on the card first). Built: see DESIGN
"Talk (0.130.0)" - Moonshine Streaming Small/Medium and Pocket TTS on the CPU in the speech service (own lane), the
page's VAD and push to talk, sentences said as the answer streams, SPOKEN with the message, talking over it, a new
chat's first words carried to its page. Tested: test_talk.py (status, hear, say, `speakable`, a spoken message and its
note, the self-test), test_help.py (`sound.talk`); the speech service with the real models in the sandbox (both ears
heard the page's own 48->16 kHz resampling of a Pocket sentence correctly; Pocket RTF 0.5-0.6 on two Xeon threads);
the whole page in headless Chrome against the dev server with a fake microphone (a WAV): hands-free (a turn, the
answer's four sentences said in order, two fetched ahead), talking over the answer (a looping microphone), push to
talk with the button and with Space, a new chat from the home page, the voice list and its sample, at 1280 and 390 px.
Found that way: an AudioWorklet that nothing pulls never runs, and the first resampler read one sample before each
block (NaN) - both fixed. **Installed 2026-12-06; `selftest --speech` on the VM** (10 threads of the 5950X): Pocket 3.5 s
of speech in 1.43 s (RTF 0.41), Moonshine Small heard 3.5 s in 0.78 s, correctly. For comparison, measured in the
sandbox the same morning: Pocket RTF 0.43-0.45 at both 1 and 2 threads (its speed is in the steps, not the arithmetic),
the ear 3.9 s in 0.51 s on 2 threads and 0.85 s on 1 - faster on 2 slow Xeon threads than on the VM's 10. So Talk's
models may run faster on fewer threads there: measure 1/2/4/10 on the VM before changing it. **Not verified on the
VM**: the latency of a whole turn with Gemma 4 31B at Quick, echo and talking over the answer with speakers instead of a
headset (thresholds: 12 dB over the room's floor to start a turn, 18 dB while it answers), his microphone's level,
Android Chrome and Firefox/Safari (Firefox's MediaStream rates, Safari's AudioContext without a click are untried).
To try it: download Moonshine Streaming Small and Pocket TTS (Settings -> Models -> Sound, music and speech), update
(the speech image is rebuilt), `selftest --speech`, then Talk under a chat's message box.

**0.129.1 (2026-12-05): a talking shot stays in one place - pushed, not yet installed.** Søren, 20:17, with the export
of "Nisserier" (series GV38, made with 0.129.0): "Kan du se noget galt her? Jeg syntes nogen gange den ikke gør helt
hvad jeg ber om". One shot, a wide talking shot of "Ung nisse" walking across his own set photo (Nissetrappen), a
whispered line: three speech-to-video takes, the nisse walked on the spot or crawled in place each time. See DESIGN
"A talking shot stays in one place". **Seen on the VM** (0.129.0's unverified points): the combined keyframe was made
square (1024x1024, the series' format) from his 1536x1152 set photo and a 1264x843 sheet, the place kept as in the
photo (he had added "keep the set picture as it is" to the shot's picture); the own set picture's state "fresh".
**Also in the log, not diagnosed**: 19:32:45-19:54:20 (local) one FLUX.2 klein 9B prompt took 21:54 - its text encoder
(qwen_3_8b_uncensored_f16, 16 GB) loaded in 5 min, the model (9 GB) in 16 min, after the S2V 14B (11.6 GB on the GPU,
4 GB offloaded); Søren stopped it at 19:49:10, the same prompt again loaded in 12 s and 15 s (cached). Asked for
`free -h` - measure before deciding (RAM pressure? the disk?).

**0.129.0 (2026-12-05): pictures of one's own - several for a character, one for a set - pushed, not yet
installed.** Søren, 18:45, with a screenshot of a new character's anchor step ("Use a picture of your own", "It is a
photo of a real person"): "Hvis nu jeg har et par halvdårlige billeder af en person/dyr/nisse jeg gerne vil bruge i
den her sammenhæng.. Er det så muligt? Altså at vælge mere end et billede [fra] computeren?" - and 18:49, with the
Sets tab of his series GV38 (Nissetrappen, "No picture chosen"): "Jeg skal også kunne indsætte billeder her. altså et
billede pr sæt". Built: see DESIGN "Pictures of one's own"; the picture change takes a size. Tested: test_characters.py
(three of different shapes, the limit, a picture that is none, the four made from all three at 896x1152, one used as
it is, removing, a real person's photo), test_movies.py (a set's own picture, its state, Produce Now keeping it, one a
set; combined keyframes at the series' format), test_images_fit.py (the graphs with and without a size). Seen on the
dev server at 1100 and 390 px. **Not verified on the VM**: how FLUX.2 klein 9B makes one clean figure from three or four
half good photos (whether it keeps the face of a real person or an animal), and a combined keyframe at a size other
than its first picture's.

**0.128.0 (2026-12-05): a lone character without a LoRA is combined from its sheet - pushed, not yet installed.**
Søren, 18:09, with a phone screenshot of Julelandet's Cast (Gammel nisse from Characters, his sheet a young nisse,
no LoRA, voice "Made from: Young boy") and the export of "En præsentation af nissen" (made with 0.127.0): "Jeg syntes
ikke den brugte den nisse jeg havde castet? Kan du finde andre fejl? Jeg lod stort set den bestemme det hele". Found
in the export: all four shots' keyframes (4 pictures each) were method "new" - from words: an old bearded nisse,
different in each, rooms that differ - because Auto combined only shots with two or more characters, and a lone
character without a LoRA got neither its LoRA nor its sheet. Behind the words: the writer's picture texts ("a tiny
gnome", "photorealistic skin and beard textures"), the name itself ("Gammel" is "old") and the look in Danish ("en
lille nisse på 20 år"). Also: shots 1-2 have his lines but are not talking shots (wide/medium, he walks and looks at
the lens) - his lips do not move there; shot 3's line was spoken three times ("again": 2) because the listening check
heard "tyve" as "20"; Talking shots' quality was never set (Fast); the talking clips are 848x480 at 16 fps, the others
1280x704 at 24 fps (the cut scales them - by design); ComfyUI ran out of memory at 17:43:50 in the 5B's decode and
the Hub decoded again with 256-px tiles (0.76.3's fallback, item 57) - the clip was made. Built: see DESIGN "One
character without a LoRA is combined". Tested: test_movies.py (the plan for a lone character with and without a
sheet, `method_auto`), test_talking.py (`silent`, the export's pictures), test_audio.py (`da_number`, "20" heard for
"tyve"). **Not verified on the VM**: whether Flux 2's combine keeps the nisse as on his sheet in a close-up (the sheet
is the whole figure), and how the existing keyframes look made again. Asked Søren to Produce Now the keyframes and
remove "beard" from shot 3's picture text.

**0.127.1 (2026-12-05): the language a character's voice is made in - pushed, not yet installed.** Søren, 16:50, with
a phone screenshot of 0.127.0 on the VM (Gammel nisse's Voice: "Young boy", "Making Gammel nisse's voice - about ten
seconds of speech" under the grey Produce Now): "Hvad med hvilket sprog der skal tales?" Answered: the lines are
spoken in the series' language (Look); the voice was made from a Danish sample. Built: "Made in" (Danish/English) on
the character's Voice, saying so on the page; see DESIGN. Tested in the character-voice test.

**0.127.0 (2026-12-05): a character's voice on its page - pushed, not yet installed.** Søren, 16:12, with a phone
screenshot of Movies -> Characters: "Definition af stemmen på en karakter skal ligge her. Man skal kunne uploade sin
egen, som den så kan gemme og bruge. (Det samme som er i shot). Mood og stemning osv skal stadig være i shot, men
karakterens generelle stemme skal kunne gemmes/genereres her. Har du spørgsmål?" Asked four questions (tappable);
his answers: a series may NOT give a character another voice; series-only cast keep their voices in the series;
existing series voices are NOT moved (start afresh - Nissedreng's "Male 9 years old" voice from the series is not
used while he is a character's, and his lines go "before a change" until his character has a voice and they are
spoken again); a shared character's voice - a real one too - follows the character. Built: see DESIGN "A
character's voice is the character's". Tested: test_movies_sound.py
`test_a_characters_voice_is_made_on_its_page_and_used_in_every_series` (words, VoxCPM2 needed, the request, the
series' view, four refusals, a line spoken with the character's clip, the export, a real voice making the line
stale, letting go keeping the voice). Seen on the dev server at 390 px. **Not verified on the VM.**

**0.126.0 (2026-12-05): new pictures replace the ones not chosen; the grid in the series' format - pushed, not yet
installed.** Søren, 14:18, with a phone screenshot (0.125.0 on the VM: shot 2's keyframe being made, "Keyframes for
shot 2 - step 2 of 4" under the grey Produce Now; thirteen square thumbnails of landscape pictures): "Når jeg beder
den om at producere nye keyshots, så skal den slette de andre i listen.(Lad den der er valgt blive). Og den skal
vise dem som landscape, portrait eller square, alt efter hvad indstillingen er for videoen." Built: see DESIGN "New
pictures replace the ones not chosen" - also for sheets and sets (one grid, one rule; tell him if he objects).
Tested: test_movies.py (shot 3's unchosen picture 200 before, 404 after; 3 left: two new and the chosen). Seen on the
dev server at 390 px, portrait (three to a row) and landscape (two). Not verified on the VM. Still waiting from 0.125.0:
his test of a talking shot at Full with a face-to-camera keyframe, and a new export.

**0.125.0 (2026-12-05): talking shots - their own quality, a talking cue, the voice's start - pushed, not yet
installed.** Søren's export (12:50) of "Jule nissens hilsen" (0.124.0 installed on the VM): shot 3 is the talking one
- 5 s, Nissedreng: "Kære Alberte og Johanne, glædelig jul til jer begge!" (2.78 s, at 0.3 s), keyframe "Close-up
shot of Nissedreng from the side, his face partially obscured by his large red hat. He is looking at the scroll, his
mouth closed.", motion "nods his head slightly while reading the scroll", quality fast. ComfyUI's log of the run
(11:03 local): 4 steps at 49.7 s each, S2V 14B fp8 loaded partly (4.1 GB offloaded on the 24 GB card), 259 s in all,
no LoRA key warnings. Measured here: the clip 78 frames at 16 fps (4.875 s) and the cut place it right; the mouth
(crops of every frame, /home/claude/export1/vis/shot3-mouth.png) opens about three times - 0-0.25 s (before the line),
0.8-1.0 s, 2.4-2.75 s - in a 17-syllable line; the voice track the Hub built was 4.828 s and the line in it 0.17 s
early (reproduced with any LAME mp3, one line only). Fixed and built: see DESIGN "Talking shots: what the export
showed". **Not verified on the VM** - asked Søren to set Talking shots' quality to Full, give shot 3 a keyframe with
his face towards the camera (the picture text without "from the side" and "mouth closed"), make its clip again and
send a new export. Full's time is an estimate from the log: 20 steps, each with CFG (twice the work), so roughly half
an hour for 5 s on his card - not measured.

**0.124.0 (2026-12-05): an episode's troubleshooting export, and the cut's Produce Now on The cut tab - pushed, not
yet installed.** Søren, 11:07, with a phone screenshot of How it is cut (speech 1, effects 0,2, theme 0,1): "Jeg
syntes ikke volume kontrollen virker. (0.1) Osv...". Measured here before changing anything: the cut's graph
(`cut_command`) with a tone for each part, at 1/1/1 and 1/0.2/0.1, through ffmpeg 6.1.1 - the version the sandbox
image (Ubuntu 24.04) has - each part measured by its band in final.mp4: effect -14.0 dB, theme -20.1 dB, speech 0.0
(now `test_the_volumes_reach_the_mix`). The final file's name changes with each cut (`final-<hex>.mp4`), so no cache
plays an old one. So the likely cause - not confirmed with him: the film on The cut tab was the one made before the
change, and the cut's button was only in step 6 at the top. Built: Produce Now and its status under How it is cut
(`CutPanel` children); `final["cut"]` keeps the settings a film was made with and `final_state` names the ones changed
since (`C.CUT_NAMES`: "its settings changed (on screen and theme volume)"); the tab says so under the film.
Søren, 11:11: "Og den scene hvor læberne skulle følge talen, der virker det som om at læberne snakker meget
langsomt... Måske du kan lave en export til troubleshooting, ligesom i chats.. så kan jeg sende den til dig". The lip
sync is **not diagnosed**: waiting for his export. Built: `movies/export.py` and `GET .../episodes/{eid}/export`
(see DESIGN); the button "Export for troubleshooting" beside the episode's title. Tested in test_talking.py (the ZIP's
files, the talking clip byte for byte, talking.json's 160 frames wanted / 2 chunks / 158 made, the graph's seed) and
on the dev server (438 KB for the fake episode). Things to look at in his export: the talking clip's frames and fps
against its voice track (talking.json's voice lines and starts), the S2V settings (fast: 4 steps with the lightx2v
LoRA), and ComfyUI's log of that run.

**0.123.1 (2026-12-05): one Produce Now to a line - pushed, not yet installed.** Søren, 10:35, with a phone
screenshot of 0.123.0 on the VM (so 0.123.0 is installed; the Produce Now buttons show as built - lit, grey and
dashed when they cannot be pressed): "Hvorfor er der 2 produce now knapper i den her sektion?" - a shot's 2 Lines
had one for the shot's lines not spoken yet (grey: "Every line here is spoken") and one on the line. Now only the
line's: `LineRow` shows the voices job under itself while it speaks that line (`JobLine` with Stop) or while the
line waits in the queue (the amber form); `ShotSound` says once above the lines what keeps them all grey (`blocked`:
`sw.line` unless that is "Being spoken now" or "Waiting its turn"). The backend's `missing` (0.122.0) is kept, no
longer sent by the page. Seen on the dev server at 390 px, dark, idle and with the jobs faked.

**0.123.0 (2026-12-05): Produce Now - pushed, not yet installed.** Søren, 10:06, with a phone screenshot of 0.122.0
on the VM (so 0.122.0 is installed: a shot's Sound with Nissedreng's voice made from "Male 9 years old" - Make
another, Made from these words - and his line "Hvor er Alberte og Johanne?" spoken, 1.88 s): "Action knapperne der
får huben til at arbejde skal have samme logo og text. "Produce Now" Det gælder over det hele." And 10:11: "Lav
status neden under knappen for den funtion der er igang. (Og gør knappen grå når den er i gang i den sektion)".
Built: `ProduceButton` in components/ui.tsx (the Hub's `Logo` - its lens grey while disabled - "Produce Now",
`.btn.produce` green edge, amber when it asks for the second press; `what` for title/aria-label, `reason`,
`confirmText`, `large`). Used for every production button: Movies (set/sheet pictures, `MadeVoice`, the theme,
the six steps, a shot's keyframe pictures, clip, lines, each line, effect), Characters (anchor's four, the 24, one
picture, admin's Train now and the LoRA training; a non-admin's "Ask the admin to train it" keeps its words), Personas
(portraits, a task's post now, a post's Another), LoRA training (captions, start/continue; Start over and Rewrite all
keep their words). Left as they were: chat, checks/tests, running code, downloads, Keep/Approve/Choose/Stop.
Status: MoviesView `Status` under each button (`JobLine` - now with a `waiting` form, amber lamp, "Waiting its turn
- now: ..." - while the job works on that section or it waits in its queue; else the grey reason; else the last
error); `Stage` takes `status` and the list of JobLines under the six steps is gone; the Sound step has one Produce
Now that calls voices, sounds and theme/make for those whose reasons are empty, grey while any of them runs; a line
shows "Being spoken now"/"Waiting its turn" in its row; Characters' cells, persona tasks and posts, and the training
start/captions show theirs under the button too (the training's start row now stays while it works, grey). Seen in
headless Chrome on the dev server at 1280 and 390 px (dark too), the running state faked in the page (jobs injected
into the series' JSON): every status under its button, 8 of 12 buttons grey. **Not verified on the VM.**

**0.122.0 (2026-12-05): the tab The sound is gone; each shot's tab has its sound - installed on the VM by 10:06 (Søren's screenshot: a voice made from words with VoxCPM2, its line spoken in a shot's Sound).**
Søren, 08:40, with screenshots of 0.121.0's tab The sound and a shot's small sound section (boxed in red): "No this
is not good.. I need everything that has to do with shot 1 to be under Shot one ! and the same with the shots.
that includes sound.. But you just have to include it better on the shots pages... And right now, there are sounds
on both the sound tab and in the shots tab.. Remove that sounds tab, and move the advanced sound selection into the
shots tabs ." Built: `SoundTab`/`SoundStep` and the tab removed (tabs are the shots and The cut again); `ShotSound`,
a full-width section at the bottom of each `ShotCard` (grey band under the two columns): a head (Sound, "x of y
lines spoken · effect made/not made/no effect"), a how-to line (the order; the theme is Look's; what "before a
change" means), and three parts that tick when done - 1 Voices (the shot's speakers, "n lines here", `VoiceRow`/
`NarratorVoice` compact), 2 Lines ("Who says what" moved here from the left column, the mood hint, Speak the lines,
its reason, Keep the n from before a change, `LineRow`s), 3 Effect ("What is heard" moved here, `EffectRow`). Three
columns on a wide screen, two at <=1100 px (Lines spans two rows), one at <=760 px. The shot's Speak sends
`{"shots": [id], "missing": true}`: `make_voices` takes only that shot's lines not "fresh" and says "Every line
there is spoken - Again on a line makes a new take." when there are none; reasons now point to "the shot's Sound,
1 Voices" (`voicesFirst`: "(in the shots' Sound)", shown in a shot as "(1 Voices, above)"). The Sound step card
keeps its episode-wide buttons and says the sound is on each shot's tab. Seen in headless Chrome (dev server,
VoxCPM2 faked) at 1280 and 390 px. **Not verified on the VM**: all of it - 0.121.0 and 0.122.0 are not installed.

**0.121.0 (2026-12-05): the tab The sound - pushed, not installed; replaced by 0.122.0.** Søren, 08:12, with screenshots of the
episode "Jule nissens hilsen" (Sound step: "Lines 0 of 4 spoken", Speak the lines grey with "make Nissedreng's
voice first (Cast)"; a line "before a change" from Røst after he switched the series to VoxCPM2): "Jeg skal bruge
flere instruktioner på skærmen angående hvordan jeg laver lyden... Så jeg kan huske det... Lav sound sektionen
større, og lav det bedre..". Built (frontend only): `SoundTab` with `SoundStep`s 1 Voices (the episode's speakers
in order of their first line, with `VoiceRow`/`NarratorVoice` in `compact` form), 2 Lines (`LineRow` by shot;
Speak the lines; Keep the n from before a change), 3 Effects (each shot's words as a field, `EffectRow`), 4 Theme
music (`ThemeSection bare`), 5 Hear it all (to The cut); a how-to callout at the top; the tab has a lamp (run when
all sound is made, blinking while any sound job runs); the Sound step's link "All the sound, step by step".
`soundWhy` gives the shot card and the tab the same reasons; the line's and the effect's rows are components now.
Seen in headless Chrome (dev server, VoxCPM2 faked) at 1280 and 390 px. Also from his 08:12 self-test (0.120.1):
**the listening check runs on the VM** - "roest-v3-turbo said 'Hvor er mon Alberte og Johanne?', heard back as
'vormon ar bærde og janne'; said again 0x; 2.1 s of speech in 19.7 s" (the check passed it: the end was heard);
VoxCPM2 again 7.97, Røst v3 8.32 this time.

**On the card, 2026-12-05 07:43: 0.120.1 installed and running** (`selftest --speech`: "SLQ Hub 0.120.1",
all checks passed, one warning - the default model qwen3.8-27b not downloaded). So 0.115.5-0.120.1 run on the VM
now, and the speech image with `voxcpm` built and speaks. Speech on 10 threads of the Ryzen 9 5950X (avx2),
torch 2.11.0+cpu, the sentence "Og her kommer en sætning mere, så farten kan måles." (seed 1):
- Røst v3 Turbo: 2.9 s of speech in 11.8 s, real-time factor 4.05 (T3 97 tokens 10.3 s, decoder 1.6 s; loading 17 s)
- Røst v3: 3.4 s in 23.0 s, factor 6.78 (loading 22 s)
- Chatterbox Multilingual V3: 2.7 s in 19.8 s, factor 7.38 (loading 19 s)
- **VoxCPM2, bf16 (no native bf16 on Zen 3)**: 2.3 s in 18.3 s, factor **7.93**, 15 patches (loading 23 s) - here,
  on 2 Xeon cores with AMX, it was about 6. float32 (`SPEECH_VOXCPM_DTYPE=float32`, about 10.5 GB, `SPEECH_MEM=16g`)
  is not tried; RAM in the container not seen (`docker stats`).
- The speech check: skipped - Røst v3 listening check not downloaded yet.
0.120.2 only words the self-test's VoxCPM2 line (patches, decoding included, its dtype from the service's
/health `voxcpm_dtype`) - its old line said "T3 15 tokens ... decoder 0.0 s".

**0.120.1 (2026-12-05): 0.120.0 did not start on the VM - fixed, pushed, not yet installed.** Søren updated at
06:45 from **0.115.4** (so 0.115.5 to 0.120.0 never ran on the VM: every "pushed, not yet installed" below still
holds). `update.sh` built 0.120.0, started it, got no answer in 300 s and put 0.115.4 back. The hub log
(`/srv/slq-hub/update.log`): every request, /hub/api/health included, failed in `fastapi/telemetry/_asgi.py` with
"TypeError: get_logger() takes 1 positional argument but 3 positional arguments (and 1 keyword-only argument) were
given". Cause, reproduced here: FastAPI 0.159.1 (pinned) requires `opentelemetry-api>=1.44.0` (not pinned); 1.46.0
(PyPI 2026-12-04 17:20 UTC) made `get_logger`'s arguments after the name keyword-only, and FastAPI's native
telemetry - on by default - calls it with three positional ones whenever it takes the logger provider for a
configured one, which with 1.46.0 it does. 1.46.1 (21:25 UTC) put the positional arguments back; the VM's build
got 1.46.0. Fixed twice: `FastAPI(telemetry=TELEMETRY_OFF)` (tracing, metrics, logs, operation spans off - with
1.46.0 installed that answers 200 here, the default raised the same TypeError), and `backend/requirements.lock`
(every package pinned, `uv pip compile` for Python 3.12 / manylinux x86_64; opentelemetry-api 1.45.0, as tested)
which the Dockerfile installs; the whole suite ran in a fresh environment made from the lock (857 passed, 23
skipped - after one disk-dependent Qwen4 test was made independent of this machine's free disk). The speech image's
requirements.txt gained the 20 dependencies it left to pip (typer, httpx, sympy, ...; `uv pip compile` adds only
torch, which the Dockerfile installs). `tests/test_lock.py` checks the Dockerfile, the lock against
requirements.txt, and the telemetry. Søren also grew the VM's disk by 100 GB (07:07). Seen 07:29: the root is
**LVM** - `/dev/mapper/ubuntu--vg-ubuntu--lv`, 715G, 632G used, 77G free - not the cloud image's plain sda1 (my
growpart/resize2fs advice was a guess; `growpart /dev/sda 1`: "NOCHANGE: partition 1 is size 2201600", the 1.1 GB
EFI partition). `lsblk`: sda 830G = sda1 1G /boot/efi, sda2 2G /boot, sda3 726.9G LVM (`ubuntu-vg`, one PV, VFree
0). Grown 07:31 with `growpart /dev/sda 3`, `pvresize /dev/sda3`, `lvextend -r -l +100%FREE
/dev/ubuntu-vg/ubuntu-lv` (online, ext4): the root is now 813G, 632G used, **176G free**.

**0.120.0 (2026-12-04): Movies - voices made from words, a mood per line - pushed, not yet installed.** Step 2 of
the VoxCPM2 work. Built: `style.speech_model` (validated against the downloaded speech models; `audio_env` and
`audio_info` use it while it is downloaded, else Settings' choice; `audio_info` gains `designs`, `model`,
`models` - those speaking the language - and `default`); a cast member's `voice_words`, the style's
`narrator_words`; `POST /hub/api/movies/{sid}/voices/make {"who": cast id | "narrator"}` (job `voice:<who>`,
`_make_voice`: `speak(describe=words, text=C.VOICE_SAMPLE[code], fmt="wav")`, stored under `voices/`, the member
gets `voice="clip"`, `voice_clip`, `voice_made`; the narrator `narrator_voice="clip"`, `narrator_clip`,
`narrator_made`; `C.voice_of` gives the narrator's clip); `make_voices` refuses lines whose speaker has no clip
while the model designs ("Make Mor's and the narrator's voices first (Cast; the narrator's on Look)"); a line's
`mood` (the line endpoint takes `mood` beside `at` - only what the request gives changes; `_edited_lines` keeps a
line's mood when the lines come back without one, as from the text box) goes as `style`; `line_stamp` adds the mood
only when the model designs and there is one; the writer's prompt and schema ask for a mood per line when it
designs (`storyboard_schema(moods)`). UI: Look has Voice model and, with VoxCPM2, the narrator's words with Make
the voice (`MadeVoice`); Cast shows the words, Make the voice / Make another, Play, and A real voice; each line
has a Mood field; Speak's reasons name whose voice to make (`unvoiced`, `voicesFirst`). Uploading a real clip
drops `voice_made`. Tests: `test_with_voxcpm2_each_voice_is_made_once_from_words_and_each_line_has_a_mood`. Seen
in headless Chrome on the dev server (VoxCPM2 faked as downloaded): Look, Cast, a line's Mood and the reasons at
1280 and 390 px. **Not verified**: a real voice made and its lines spoken on the VM (needs 0.119.0's download
and selftest first); whether ten seconds of sample is a good reference for VoxCPM2's cloning in Danish (here 9.8 s
of Røst's Mic cloned well).

**0.119.0 (2026-12-04): VoxCPM2 as a speech model - pushed, not yet installed.** Søren, 22:33, after the listening
test: "VoxCPM2 lyder dansk. Beskrivelse på engelsk tror jeg virker bedst Ja'". Step 1 of 2 (step 2: Movies - a
character's voice made once from a description and kept as its clip, a mood per line). Built: catalog `voxcpm2`
(openbmb/VoxCPM2: model.safetensors 4,580,080,592, audiovae.pth 376,951,122, config.json, tokenizer.json,
tokenizer_config.json, special_tokens_map.json under `speech/voxcpm2/`; not the repo's tokenization_voxcpm2.py -
LlamaTokenizerFast reads the folder without it, as the package's own loader does; `designs: true`, 30 languages,
sampling cfg_value 2.0, timesteps 10). Speech service: family `voxcpm2` (files `{"dir"}`), `style` in the body
(`clean_style`: at most 300 characters, brackets to commas), DEFAULTS/LIMITS cfg_value and timesteps; built in bf16
and filled weight by weight (`SPEECH_VOXCPM_DTYPE`, compose and env.example), KV caches 2048, streaming decode,
48 -> 24 kHz (soxr), Perth watermark; a clip's reference encoded from the array (the package's `_encode_wav` reads a
file with librosa); a designed voice's later pieces clone the earlier ones (`adopt`, up to 10 s). Model slots:
VoxCPM2 takes all (`slots`), the Speaker drops the others. Image: `voxcpm==2.0.3` with `--no-deps` (it declares
gradio, funasr, modelscope, datasets ...), pydantic pinned (it came in through typer before), the build's import
check imports it. Hub: `speak(describe=, style=)` -> one style (a clip leaves the description out, with a note; a
describe to Røst is refused, a style left out with a note); the tool's `describe`/`style`; `selftest --speech`
speaks with VoxCPM2 in "A calm adult voice, clear and natural". Measured here (2 Xeon cores with AMX, bf16, the
service's code): load 20 s (225 s once under memory pressure), a designed 3-sentence greeting 8.6 s of speech in
52 s, a clone of Mic with "sad and quiet" 2.9 s in 17.7 s plus 4.8 s encoding the 9.8 s clip, peak 5.95 GiB in a
bare process - the service with Perth went over this machine's 6.3 GiB on the clip and was killed (the VM's
container has 12g). Recognition: the designed greeting and the clone heard whole (0.97); a second piece cloned
from a 2.4 s first piece garbled its end with one seed of two ("livedsgård") - hence the growing reference; the
package's continuation mode read the description aloud. **Not verified**: the speech image build with voxcpm on
the VM (the local environment mirrors requirements.txt + the --no-deps installs and imports it), the speed on the
5950X in bf16 (no native bf16) and in float32, RAM in the container. Next: he updates, downloads VoxCPM2, runs
`selftest --speech` and sends the voxcpm2 line.

**0.118.1 (2026-12-04): the check took a changed letter for a cut - pushed, not yet installed.** Five more lines
through the service for part 2's comparison (Mic and Nic) showed false alarms: "... at I er her" heard "... er har"
(tail 0.67) and Nic's "... og Johanne" heard "janne"/"hjanne" (0.71) on all three takes - said three times and
marked unsure, though nothing was missing at the end. `heard_against` now also returns `end` (letters after the
last one matched) and passes `tail >= TAIL_END` (0.5) when `end <= 1`. Checked: those five lines pass on the first
take; seed 1004's cut ("... og i") is still said again (once; the second take, "hjanne", passes - 18.4 s); "... og
joh" (Søren's) fails with tail 0.43 and 4 letters missing; "jo e" (a stray letter) fails.

**0.118.0 (2026-12-04): Danish speech heard back and said again when cut short - pushed, not yet installed.**
Søren, 20:15, to the proposal below: "ja så igang med del 1 og del 2". Part 1 built: the catalog's
`roest-v3-check` ("Røst v3 listening check", CoRal-project/roest-v3-wav2vec2-315m, 7 files under
`speech/roest-v3-check/`, model.safetensors 631,024,476 bytes in 16 bit; engine `speech`, ability `listen`,
languages `da`, role `check`; not a voice - `installed("speech")` and the self-test's voice list skip it).
`AudioPipeline.listener(language)` and `speak()` add `"check": {"key", "dir": "<speech_models>/speech/roest-v3-check"}`
for Danish; the result carries `check` and a note when a piece is still unsure or the check could not run. The
service (services/speech/server.py): `Listener` (Wav2Vec2ForCTC from the folder, `.float()` - the weights are
16 bit -, soxr 24 -> 16 kHz, greedy CTC), `heard_against` (letters only: `whole` = difflib ratio >= 0.7, `tail` =
the last word's letters heard in order >= 0.8, a last word under 3 letters with the one before), `best_take` (up
to `CHECK_TRIES` = 3 takes, seeds `seed + i` as before then `+ attempt * 10007`, the best by (ok, tail, whole); an
NDJSON `again` line per retake; `done.check` = {pieces, again, heard, unsure, error}); a check model that cannot
load or listen is logged and costs the check, not the speech. Movies: a line's audio keeps `heard` (still unsure)
and `again`; the shot card shows "may be cut short" with what was heard, or "said again Nx". Settings' Voice
model for Danish says whether the check is on; a help tip; `selftest --speech` adds a "speech check" line (the
first Danish voice model says "Hvor er mon Alberte og Johanne?" with the check: what was heard, retakes, time).
Measured here (2 Xeon cores, the service on chatterbox 5de7a54 with the Hub's Turbo sampling, voice Mic): his
sentence with seeds 1000-1005 - 1004 cut ("hvor mon al berte og i": whole 0.76, tail 0.0), 1003 "janne" (tail
0.71), the four others tail 1.0, whole 0.79-1.0; recognition 0.4-0.6 s per 2 s take, loading 1.3 s. Through the
service with the check, seed 1004: said again twice (the cut take, then "hjanne"), the third passed - 2.34 s of
speech, 43.7 s of compute with Turbo's loading (13.2 s); a folder that is no model gave speech with `check.error`.
Tests: the comparison on the measured texts, `best_take` with fakes (fine at once, his three takes, never right,
the check failing), the Hub's request and notes, a Movies line, the self-test line. **Not verified on the VM**:
the speech image with the check (same requirements.txt - transformers 5.2.0, soxr 1.1.0 - as the local test, not
built here), its RAM (about 1.3 GB more in float32, under `SPEECH_MEM` 12g), the time on 10 threads, how often
Turbo cuts his lines, and false alarms: a name or word the recognition does not know at the end of a sentence
could cost two needless takes and a "may be cut short". To see it: download the check under Settings -> Models,
`selftest --speech`, then speak lines in Movies.
**Part 2 (2026-12-04): VoxCPM2 listening test - 18 takes made, waiting for Søren's ears.** VoxCPM2 (openbmb/VoxCPM2:
model.safetensors 4,580,080,592 bytes, audiovae.pth 376,951,122; pip `voxcpm`; bf16) on 2 Xeon cores here (AMX,
avx512_bf16). The stock `from_local` builds the model in float32 before casting (about 9 GB) and was killed at 8
GB; built with the default dtype set to bf16 and filled tensor by tensor from the safetensors (KV caches cut to
2048 positions): 5.47 GiB loaded, 5.91-5.96 GiB peak per take with the streaming (chunked) VAE decode - the
one-shot decode was killed at 6.3 GiB. Speed: 5.6-6.5 s per second of speech for a voice from a description,
7.9-8.3 cloning Røst's Mic voice file with a mood, plus 24-45 s loading. Five lines (reading aloud, a heartfelt
Christmas greeting from a grandfather, sad young woman, excited girl of seven, his "Hvor er mon ...") x Røst v3
Turbo (Mic/Nic, first take with the check), VoxCPM2 with an English description, with a Danish one, and for three
lines Mic cloned with a mood; seed 11, nothing picked. Published as the artifact "Lytteprøve: danske stemmer"
(https://claude.ai/artifact/4BMfwfVeouG9o5AMn4y8SN; waveforms, players, what the recognition heard). Røst v3
wav2vec2 heard VoxCPM2 (English descriptions) more exactly than Røst v3 Turbo in 4 of 5 lines (whole 0.94-1.0
against 0.84-0.98) and equally in the fifth; the Danish description made "Hvor er mon ..." unclear (0.62).
Accent, naturalness and whether gender, age and mood land: not judged - his ears. Not run: VoxCPM2 on his 5950X
(no bf16 there; float32 would be about 9 GB RAM, speed unknown) or on ROCm. The scripts are scratch, outside the
repo (`work/listen/scripts/vox.py` loader, `hear.py`, `build.py`). If he wants it: a speech family for VoxCPM2
in the speech service (bf16 build as above or float32), a voice description or clip per character and a mood per
line in Movies, measured on the VM first.

**0.117.0 (2026-12-04): Run a page from a folder in a new tab; the updater waits 10 s - pushed, not yet installed.**
Søren, 20:17: Qwen4 made a Wolfenstein clone (`wolfenstein/index.html`, 24 KB, raycasting, WebAudio, pointer lock)
- "Jeg mangler en måde at kunne starte spillet på i browseren". The raw route serves every file with a bare
`Content-Security-Policy: sandbox`, which stops scripts, and its `?path=` breaks relative links. Built
(projects/routes.py): `GET /hub/api/folders/{kind}/{fid}/site` (owner's, like every folder route) gives a signed
base `/hub/media/site/{kind}/{fid}/{exp}/{sig}/` (HMAC of the secret key over kind, id and expiry, 12 h); the
`/hub/media/` class needs no session, as an opaque page sends no cookie with its own requests. A file: through
`open_inside` (no link followed), a folder is its index.html, at most 200 MB, web MIME types (`WEB_TYPES`), and
`sandbox allow-scripts allow-pointer-lock allow-forms allow-modals allow-popups allow-downloads` - no
`allow-same-origin`, no top navigation - with `Referrer-Policy: no-referrer`, `no-store`, `nosniff` and
`Access-Control-Allow-Origin: *` (an opaque page's module scripts and fetches come from origin null). UI:
`runInTab` (api.ts) opens the tab on the click (no pop-up blocker), cuts its opener, then sends it on; Files has
Run in a new tab for .html (saving first), the answer's card has Run (ChatView's handlers). Tests
(`tests/test_site.py`): the page and its JS/CSS without a session, the policy's tokens, a folder's index, a forged
or other folder's or expired link refused, a symlink and `..` refused, the link route needs sign-in. Seen in
headless Chrome on the dev server: a test page's classic script and ES module ran, `localStorage` and
`document.cookie` threw SecurityError, `self.origin` was null and a fetch of the Hub's API failed; **his own
game ran** (start, walk, a shot; no page errors). Known limit: a page that saves in localStorage fails there.
And `tools/hub_update.py` QUIET 60 -> 10 s (Søren: "10 sekunder er nok"); the busy question already names
every job, chat, upload, download and training.

**Seen on the card (2026-12-04 20:01-20:07, his chat export, Hub 0.115.4): Qwen4-35B-A3B UD-IQ4_XS runs on llama.cpp
b12973 with ROCm.** 128K, q8_0 cache, 2 slots, mmproj F16 ("Qwen4 Fable"). llama-server: loading began 0.00.26,
warnings for every `blk.40.*` tensor ("unused ... ignoring" - the MTP/nextn layer, as the KV count assumed), threads
at 0.51.2, the mmproj at 0.52.0, listening at 0.52.1: about 51 s for the 20.5 GB part (≈ 400 MB/s from the VM's
disk; whether the second load comes from the page cache now that ComfyUI pins no RAM, not seen). The chat's job
waited 144 s in all (queue.json: enqueued 19:01:41 UTC, started 19:04:06) - about 92 s before llama-server started;
what for is not in the export (a Movies talking clip was running at 19:47 local). Prompt 16,256 tokens (system
prompt and tools of a new chat) at 2,742 tokens/s, 184 tokens at 61 tokens/s; a later answer 2,300+ tokens at
53-62 tokens/s. No `per_layer_token_embd` or buffer-size lines at the default verbosity. VRAM (20:15, Settings -> Services and his
`awk` over `/sys/class/drm/card*/device/mem_info_vram_used`): 23.3 GiB of 24.0 in use (his 25.0 GB is the same in
10^9 bytes) with Qwen4 loaded, where the Hub's plan said 22.7 - 0.6 GiB more than planned; whether that is
ComfyUI's idle share or llama.cpp's buffers is not seen (per process: `/sys/class/kfd/kfd/proc/*/vram_*`, not
asked yet). llama.cpp also says Qwen-VL grounding wants
`--image-min-tokens 1024`.

**0.116.0 (2026-12-04): Movies' episode page - shots as tabs, grey buttons say why, The cut - pushed, not yet
installed.** Søren, 19:45-19:48: "det fremgår hvis en knap er grå, inden man trykker på den" (a screenshot of the
six steps: Make the missing x2, Speak the lines grey, Cut it half-blue), "faner, så jeg ikke skal scrolle så meget
... hvilken scene jeg er ved", and "How it is cut" folded away - "jeg ved ikke helt hvad det er". Built
(MoviesView.tsx): `reasonOf(...[when, why])` gives each button its first reason; `Stage` takes `why` and shows them
under its buttons (also as title); ShotCard's buttons (pictures, clip, effect, a line's Speak, Delete) show theirs
beside them (`Why`); the old "Waiting its turn" texts are those reasons now. The shots are `.tabs.sub` pills
(`mv-shot-tabs`) with `shotLamp` (wait+pulse while a keyframes/clips/voices/sounds job is on the shot, fault on an
error, run when keyframe fresh + clip kept and fresh + lines spoken + effect made or unwanted); the selection is by
shot id (state; a new shot is selected once it is there; EpisodePage keyed by episode). The cut is the last tab:
the film and its Download, `CutPanel` (no longer a `<details>`) with a line under each field, and the preview;
step 6's detail sums the settings (`cutSummary`) and links to it, step 4 has Watch it. `.btn:disabled` everywhere:
dashed, not-allowed, grey even for `.primary`. Seen in headless Chrome (dev server, talk_seed.py): the reasons
("First: shot 1 has no clip, ..." under Cut it; "Speak Lille Bo's lines first (Sound, below)" under shot 4's Make
the clip), the tabs at 1280 and 390 px, The cut. Not seen on his phone.

**Speech: his "Hvor er mon Alberte og Johanne?" came out "Hvor mon Alberth og Joh" (19:59).** The series speaks
with Røst v3 Turbo (Settings -> Models -> Sound: "The first downloaded (Røst v3 Turbo)"), which ends with three
silence tokens and is not cut by the Hub (Multilingual's last-token cut, 40 ms, is not it): Turbo stopped early
and skipped "er". The speech service runs chatterbox at a commit without 0.1.7's alignment analyser (it failed on
texts of a word or two, services/speech/Dockerfile), and Turbo has none upstream. Proposed to him (waiting for a
yes): each piece checked by Danish recognition (CoRal-project/roest-v3-wav2vec2-315m on the CPU), spoken again with
another seed when words are missing (3 tries, the best kept); and for gender, age and mood a test of VoxCPM2
(OpenBMB, 2B, Apache 2.0, Danish among its 30 languages, voices from a description in parentheses, cloning with a
style) against Røst on the same lines before building anything - not run on AMD or in Danish here. He said yes to
both (20:15): the check is 0.118.0 (above), the VoxCPM2 test is part 2.

**0.115.5 (2026-12-04): downloads say how far they are and why they stand still - pushed, not yet installed.**
Søren, 19:38: Qwen4's row stood at "0 B of 11.6 GB" with Stop download ("Jeg kan ikke downloade den"). Measured
(19:41): part 1 `Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` 20,516,282,464 bytes, done 17:38 (begun 15:39 - about
2.9 MB/s); part 2 `.part` 10,317,987,840 bytes, written that minute; the Hub's log: the resolve `302` at 19:34:39
and `us.aws.cdn.hf.co/xet-bridge-us/...` `206 Partial Content` at 19:34:42 - a resumed download, working. Disk: 63 GB
free of 715 (96 GB at 17:42). The row's faults: a file's `done` stayed 0 until the first new 4 MiB came (a .part
did not count), retry errors were never shown while active, and "queued behind another file" looked the same as
stuck. And `for attempt in range(1, 9)` counted every interruption of a file, even tries that fetched hundreds of
MB - on his line an 11 GB file can see more than eight. Built: `_part_size` counts a .part when queued and at each
try; a try that brings no byte counts toward 8 in a row (`gave up: 8 tries in a row brought nothing (<why>)`), one
that brings any resets it; `st.error` says the class and the message (`RemoteProtocolError: peer closed ... - trying
again`, `(n of 8 without a byte)`); the row shows it under the bar and "waiting: one download at a time, another
file is first" when none of the model's files is downloading. `_pause` between tries (tests make it nothing).
Tests (`tests/test_downloads.py`): twelve tries with drops completing a 48 MiB file, eight empty tries ending
one, a .part counted queued and while asking. Not seen: why his download stopped before 19:34 (the old Hub gave up
after 8 interruptions, or the update) - the old log is gone with the container.

**0.115.4 (2026-12-04): no core dumps from the GPU containers - pushed, not yet installed.** Søren, 17:42, his
`journalctl` after 16:56:02 (without amdgpu lines, last 30) and `ls -la /var/lib/apport/coredump /var/crash; df -h /`:
everything at 17:03:19 - the comfyui container's scope deactivated ("Consumed 4h 22min CPU time"), dockerd
`restarting container ... exitCode=134` (SIGABRT) `restartCount=1 restartPolicy={unless-stopped 0}`, the network
torn down and set up again. `/var/crash/_usr_bin_python3.12.1000.crash` (418,781 bytes, 17:03; the folder's own time
16:56) and `/var/lib/apport/coredump/core._usr_bin_python3_12.1000.<boot id>.2754171.78133377` (0 bytes, 17:03) -
so the host's apport took the container's python for the host's /usr/bin/python3.12 and read its core from 16:56
to 17:03; the process could not end before. Disk: 96 GB free of 715 (87 %), nothing kept. Built: `ulimits: core: 1`
in compose's x-gpu anchor (llm, comfyui, trainer). For a piped core_pattern the kernel ignores RLIMIT_CORE except
1 (fs/coredump.c: "RLIMIT_CORE is set to 1, aborting core" - its guard against a crashing helper; LLVM's
sanitizers use it the same way, llvm-project#83701; Ubuntu's core(5): RLIMIT_CORE is ignored for a pipe), so 0
would not have helped. Checked: `docker compose config` (v5.7.1) gives the three services `ulimits: core: 1`; a
test parses compose. Not seen on the VM: asked him, after the update, for `docker exec slq-hub-comfyui sh -c
'ulimit -c; sleep 60 & kill -ABRT $!; wait $!; echo exit $?'` (1, exit 134) and `ls -la /var/crash` (no new
_usr_bin_sleep report). The old report can go (`sudo rm /var/crash/_usr_bin_python3.12.1000.crash`).

**0.115.3 (2026-12-04): ComfyUI without pinned memory and side streams; a crash said at once - pushed, not yet
installed.** Søren, 17:15, a phone screenshot of Jule nissens hilsen, shot 2: "The clip failed: ComfyUI has not
answered for 300 s (... ReadTimeout)", and ComfyUI's log (from Settings -> System -> Logs). The log: 16:54 the Wan
2.2 5B decode's 512-px tile asked for 6.75 GiB and ran out (item 57, expected); the 256-px decode that follows worked
(16:55:45). 16:56:01, the next clip, at "Requested to load WanVAE" / "Unloaded partially: 1720 MB freed" (the VAE's
"loaded completely" never came): `Memory access fault by GPU node-1 (Agent handle: ...) on address 0x727c54901000.
Reason: Page not present or supervisor privilege.` -> `Fatal Python error: Aborted`. The process took 7 min to end
(logpump: `===== stopped by SIGABRT` at 17:03:19, then the container's restart), so the Hub's request waited its 300 s.
**The same fault on 2026-11-07 15:30:30**, at "Requested to load Flux2" right after klein's 15.6 GB text encoder ran
(2 min 45 s to end). 2 crashes in 390 prompts since 2026-11-04. **The VM's kernel (17:28, his `journalctl`):**
`amdgpu 0000:01:00.0: [gfxhub] page fault (src_id:0 ring:24 vmid:8 pasid:590)`, process python, the same address,
`GCVM_L2_PROTECTION_FAULT_STATUS:0x00801A31`, **`Faulty UTCL2 client ID: SDMA0 (0xd)`**, `PERMISSION_FAULTS: 0x3`,
`MAPPING_ERROR: 0x0`, `RW: 0x0` - the copy engine reading - and again for each next 4 KB page (…902000, …903000, ...).
So a weight copy read memory no longer mapped for the card, not a kernel's calculation. ComfyUI 0.42.3 on AMD turns
on, by itself, async weight offloading (2 side streams) and pinned memory (`model_management`: `hipHostRegister` on
its CPU copies, up to `Enabled pinned memory 31846` of the VM's 40,039 MB; 8 GB of swap counted). Built: start.sh
passes `--disable-pinned-memory --disable-async-offload` before the owner's `COMFY_ARGS` (no .env change - his last
one went wrong); the Hub's ComfyUI client marks ComfyUI's log (inode, size) before queueing and, whenever ComfyUI
does not answer during the job, reads what came since (`comfy_log.mark`/`crash_since`: `Memory access fault by GPU`,
`Fatal Python error`, `Segmentation fault`, `===== stopped by`, `===== exited with code`; a log moved aside read from
the start; links not followed) - a crash ends the job with the line and "starts again by itself ... try again"
(`comfy.crashed`), on the polling and the websocket paths. Tests (`tests/test_comfy_log.py`): the mark and an old
crash before it, his 16:56 lines found, rotation, a link; the fake ComfyUI dying under a job (its log written,
then 503s) - said in under 10 s; a ComfyUI busy for 3 s with an old crash in its log still waited for; start.sh's
flags before the owner's. **Not seen on the card:** that the fault stays away (about once in 200 jobs - weeks to
tell), what the two flags cost (compare "Prompt executed": a klein picture 18 s, a set's first 30-60 s; a 5B clip
about 45 s plus its decode), and whether ComfyUI's RAM use changes for Qwen4's table. **Why ending took minutes:
apport (0.115.4 above)** - `core_pattern` is apport (`|/usr/share/apport/apport -p%p -s%s -c%c -d%d -P%P -u%u -g%g -F%F -- %E`);
asked him for the journal after 16:56:02 without amdgpu lines and `ls -la /var/lib/apport/coredump /var/crash; df
-h /` (a core of a python with tens of GB would also fill the disk). If apport writes them: perhaps `ulimits: core: 0`
for comfyui in compose (whether apport then skips the core is to be checked). Also seen: after the OOM at 17:11:08 "unloading all
loaded models" took until 17:12:59 (111 s; at 16:54:10, 1 s) - the first unload after a fresh start; why, not known.

**0.115.2 (2026-12-04): the llm container says which llama.cpp it runs - pushed, not yet installed.** After his .env
was put right and llm rebuilt (below), the Hub's own environment still said b11783: it reads `.env` (`env_file`)
only when its container is made, and `compose up -d --build llm` leaves it alone - so the Qwen4 dialog's warning
would have stayed up. Told him `sudo bash /opt/slq-hub/update.sh compose up -d hub` (and that a Hub restart stops a
running training: `runs.resume_after_restart`). Built: the llm Dockerfile hands `LLAMA_IMAGE` on as
`ENV HUB_LLAMA_IMAGE`, the supervisor's `/status` gives it as `image`, the HF lookup asks (`system_routes.
_llama_running`, 5 s) and says where the build came from (`meta.llama_from`: `llm`, or `env` - an older llm image,
one without a build tag, or none answering). The warning names its source and sets the line with
`sudo sed -i 's|^LLAMA_IMAGE=.*|LLAMA_IMAGE=...|' /srv/slq-hub/.env` - no editor, so a paste cannot join lines
(tried on a copy: mode 600 kept, a quoted hash untouched). Tests in `tests/test_qwen4.py`: the supervisor's
`image` from the environment and the Dockerfile's ARG/ENV in the stage; the dialog with b12973 from the container
over b11783 in the Hub's .env, a tag-less image and a supervisor away falling back to the Hub's own. Seen in
headless Chrome: the warning with both lines. The supervisor deliberately does not run `llama-server --version`:
its format changed (b12973 prints `version: 1.1.0-dev (build 12973, commit 59b716523)`), and the image tag needs no
process on the card.

**0.115.1 (2026-12-04): the rebuild command with update.sh's full path - pushed.** Søren, 15:17, a terminal screenshot:
`sudo bash update.sh compose up -d --build llm` from his home folder - "No such file or directory": the repository
is /opt/slq-hub, and my instructions and the Qwen4 dialog's warning (0.113.0) gave the command without the path. Also,
he had pasted the whole block at once, so the lines after `sudo nano /srv/slq-hub/.env` went into nano - into the .env
if saved. Told him (one line at a time): a backup, `grep` for lines that are not settings and for LLAMA_IMAGE (no
secrets shown), `sed` to drop non-settings lines and set every LLAMA_IMAGE to b12973, then the rebuild with the full
path and the version check. **What came of it (15:21-15:33):** his terminal sends a multi-line paste's newlines
so that nano took them as ^J (Justify) and bash glued lines - the .env had settings joined on one line
(`...--build llmHUB_ROOT=/srv/slq-hub TZ=Europe/Copenhagen RENDER_GID=993`, `LLAMA_IMAGE=...b12973 COMFYUI_REF=
v0.42.3`), and `.env.bak` was made after. The `sed` would have deleted those lines; stopped him. Restored instead
from the running Hub's environment (`docker inspect slq-hub` `.Config.Env` - the Hub's `env_file` is the whole
.env) with one line of Python: the names in the broken file, in its order, their values from the container,
LLAMA_IMAGE set to b12973, single quotes where a value has `$`, `#`, a quote, a backslash or a space (as install.sh
writes the hash), mode 600, to `.env.new`; it printed only names. 25 settings (install.sh's 24 + COMPOSE_PROFILES);
its "in the file, not in the Hub" check named `DX3Q` - the tail of a base64 secret ending in `=`, not a setting.
The broken file is kept as `/srv/slq-hub/.env.broken` (worth deleting once the Hub has run a while). Then
`compose up -d --build llm` (built, started), `compose up -d hub` (started), and
`docker exec slq-hub-llm /app/llama-server --version`: `version: 1.1.0-dev (build 12973, commit 59b716523)`, `built
with GNU 13.3.0 for Linux x86_64` - no device lines, so `--version` does not touch the card. **Seen: the b12973 ROCm
image builds and starts on the VM.** Not yet seen: his models answering on it, Qwen4 loading.

**0.115.0 (2026-12-04): a new series asks for its style and format - pushed, not yet installed.** Søren, 12:35, with a
screenshot of Julenissen's set "Julestuen" ("A nice an cozy real Danish Livingroom ...") drawn as a cartoon: "Hvorfor
laver den cartoons? Kan man vælge det? Kan man også vælge om billedet skal være portrait eller landscape?" Told him: the
series' Look tab - Style words (the cartoon words every series started with) and Format; offered asking at creation,
"Ja gør det". Built: `studio.STYLES` (cartoon, photo), `create(style, format)` checked, `options.styles`, the form's
Style and Format choices (labelled buttons; New series waits for both). Test: `test_a_new_series_starts_with_the_style_
and_format_chosen` (photo + landscape; a name alone gives the old defaults; others refused). Seen in headless Chrome:
the choices appear with the name, the button waits for both, the made series' Look tab has the photo words and
landscape. Not seen on the card: how photo-real the words make klein's pictures.

**0.114.0 (2026-12-04): the context counted, experts in RAM for a long one - pushed, not yet installed.** Søren,
12:08: "32k context er jo aaalt for lidt.. Qwen 4 understøtter op til 1 mill"; told him what fits (256K in q4_0 at
UD-IQ4_XS; 1M only at 2-bit or with experts in RAM) and offered the dialog. 12:15 "Ja gør det"; 12:17, with a
screenshot of my "Du har ikke brug for det trick": "det har jeg jo hvis jeg vil have en stor context" - right, and said
so. Built (DESIGN §4 "The context, counted"): `gguf.header` (keys and the tensor list from a file's start),
`gguf.kv_shape`, `gguf.moe_shape`, `hf._model_header`/`_shape` (one quant's first file, read as far as needed),
`meta.kv_per_token`/`kv_layers`/`layers`/`moe`, the route's `ram` (/proc/meminfo), the dialog's 512K/1M, KV cache
choice, `planOf` per quant (fits / N layers' experts in RAM / too big), the "On the card" line, the start at 128K,
`cache_type` and `cpu_moe` sent and checked (`HFAdd`), `server.cpu_moe` -> `--n-cpu-moe N`, Server settings' Experts in
RAM. Tests: `tests/test_qwen4.py` - Qwen4's 12,800 elements a token (32K in q8_0 = 425 MiB, the post's 340 + 85),
Qwen3.5's hybrid, a plain llama, gemma and a hybrid without its layout not counted, a header read short; the experts'
share; the lookup's numbers from a first part whose tensor list lies past 256 KB (only that quant's first part read
further); 1M with a q4_0 cache and 12 layers in RAM through the dialog's POST, Server settings' changes, the owner's
`--cpu-moe` winning, bad values refused. The fake Hugging Face now serves a range of a big file without making all of
it. b12973 started here with all the flags together (`-c 1048576 ... -ot ... --n-cpu-moe 12`). Seen in headless Chrome
(dev server; its machine's memory replaced by 64 GB): the first pick UD-IQ4_XS at 128K (22.7 of 24.0 GB), 256K in q4_0
fitting (22.9), 1M in q4_0 with 13 of 40 layers' experts in RAM (5.8 GB; 23.2 on the card), the 2-bit quants fitting
1M on the card. Not verified on the card: the buffers rule of thumb (1 GiB + 1 KiB a token), anything at 256K or 1M,
the speed with experts in RAM on his VM, the VM's memory (the dialog refuses a plan that leaves it under 8 GB), the
expert cache in VRAM (not built: `--moe-cache-mib` under Extra flags).

**0.113.0 (2026-12-04): Qwen4 - its n-gram table off the card, llama.cpp b12973 - pushed, not yet installed.**
Søren, 11:31, a screenshot of Add from Hugging Face with unsloth/Qwen4-35B-A3B-GGUF (released that day; "qwen4exp ·
56.4B parameters · 1024K context"), only the 1-bit files lit as fitting: "Kan jeg køre den her?" Told him: not yet -
b11783 is older than Qwen4's llama.cpp support (#33626, 3 December) - and not that file: 20.5B of the parameters are an
n-gram table llama.cpp reads from the disk, so UD-IQ4_XS (about 20.5 GB on the card) fits a 24 GB card. 11:36, a
screenshot of a post running it on an 8 GB laptop with mainline b12973 (experts in RAM, the table on the SSD, 36-42
t/s) - told him that trick is for small cards. "ja, gå igang". Built (DESIGN §4 "Qwen4 and llama.cpp b12973"):
`hf._disk_parts`/`_table_only` (each split choice's later parts' headers read with a 256 KB range; a part holding only
`per_layer_token_embd` is `choice.disk`), `gguf.tensor_names`, the dialog's size on the card without it and with the
projector (`onCard`), its warning when the .env's llama.cpp is older than the architecture needs (`hf.LLAMA_NEEDS`,
`hf.llama_build` from `LLAMA_IMAGE` in the Hub's environment), `catalog.DISK_TABLES` (`--load-mode mmap --lazy-mode
on -ot per_layer_token_embd=CPU` for qwen4exp unless the owner's extra flags set one), `QWEN4_SAMPLING`, and
`LLAMA_IMAGE` b12973 in the Dockerfile, compose, env.example and install.sh. **His .env still names b11783** (install.sh
wrote it): he was told to change that line before update.sh - the llm image is rebuilt with the update anyway
(services/llm changed), from whatever the .env names; afterwards it takes `sudo bash /opt/slq-hub/update.sh compose up
-d --build llm`. Back: the same line with b11783. Tests: `tests/test_qwen4.py` - a part's tensor names (and a header cut short,
not a GGUF), the lookup of unsloth's tree shape (table parts found in every quant, BF16's middle part not, only later
parts' first 256 KB read, never a download; another architecture reads nothing), the warning's numbers, the added
model's sampling and llama-server flags, the owner's own flags winning. Checked with b12973 built from source on the
CPU (the table under "What has been checked"): every command line parses; reasoning control (Stop thinking) with
Qwen3.5's and Qwen4's templates; the stream's end, /tokenize, /metrics, /v1/embeddings. Seen in headless Chrome on the
dev server (now with unsloth's Qwen4 tree): the warning, each quant's size on the card and its table "read from the
disk", the lamps (IQ4_XS and IQ4_NL wait, Q4_K_S and up too big on 24 GB), UD-IQ4_NL picked. Not checked: anything on
the card - b12973 on ROCm with his models, Qwen4's speed and memory, its tool calls and thinking through the Hub, the
rerank helper's answer shape on b12973, Qwen4's MTP head (not used). Ask him first, after the update: does the llm
container run b12973 (`sudo docker exec slq-hub-llm /app/llama-server --version`), do Qwen3.8 27B and the libraries
still answer, then Qwen4 at UD-IQ4_XS or UD-IQ4_NL with 32K.

**0.112.0 (2026-12-04): talking shots in Movies (Wan 2.2 S2V) - pushed, not yet installed.** The second half of what
Søren asked at 09:51 ("... som jeg kan bruge til at lave en video, med tale?"; "Ja byg det gerne" to "først
karakterbiblioteket ..., derefter talende shots"). Built (DESIGN §8 "Talking shots (0.112.0)"): the catalog's
`wan2.2-s2v-14b` (ability `s2v`; the S2V model and wav2vec2 large English beside the 14B pair's shared text encoder,
VAE and 4-step LoRA; `start.sh` makes `models/audio_encoders`), `workflows.wan_s2v` (the template's graph, chunks of
77 frames with the extend node, the first-frame fix, `s2v_chunks`/`s2v_made`), `VideoPipeline.speak` (keyframe and
voice up, the graph, the smaller-tile retry, both files out of ComfyUI's input folder), `cut.talker`/`talk_lines`/
`talk_stamp`/`talk_state`/`voice_command` and `placed_lines` (the cut's timeline uses it too, unchanged output),
`Studio._talking` (the speaker's line takes copied to a job folder, mixed into a 16 kHz mono FLAC in the sandbox),
`shot.talk` with the shot's tick box and its hint, a talking clip refused until its lines are spoken (Make the
missing makes the others; the Clips stage names the shots that wait), TALK_RULE/NO_TALK_RULE in the storyboard's
prompt by whether S2V is downloaded and the schema's `talking`, the old no-lip-sync sentence taken out of series' rules
on load. Tests: `tests/test_talking.py` - the graph node by node (one chunk, two, full without the LoRA), the chunk
count around the quarter-second rule, the voice of one speaker among a narrator and another character (their places,
the ffmpeg command), the whole flow with the fakes (no model: no talking shots and the old rule in the prompt; with
it: TALK_RULE, shot 2 talking with Mor as speaker, refused before her line is spoken, Make the missing makes shot 1's
plain clip and leaves shot 2, the voice made by the real ffmpeg - 10 s, mono, 16 kHz - the S2V graph with the
keyframe's shape and two chunks, nothing left in ComfyUI's input, the clip "talk", her line spoken again making it
stale, the tick taken off giving a plain clip), the rules' migration with the owner's changes kept. In a CPU ComfyUI
v0.42.3 here (torch 2.15 CPU in a venv outside the repo, stand-ins from ComfyUI's own classes - see the table under
"What has been checked"): the graph as built accepted at `/prompt`, then run to MP4s of 78/96/158/238 frames (one,
two and three chunks, fast and full), the Hub's client with the chunks as one progress bar. Seen in headless Chrome
on the dev server (it now has the S2V model and a storyboard with two talking shots): the Clips stage's "talking shot
4 waits for the lines (Sound)", shot 3 ticked with Mor as speaker and its clip tagged Lip sync after her line was
spoken, shot 4's hint in the warning colour with Make the clip greyed, the Look tab naming the model, the rules
without the old sentence. Not verified on the card: the S2V
model's time and memory on the 7900 XTX (16.4 GB of 8-bit weights), the decode at 480p and 720p, Danish speech through
the English wav2vec2, cartoon keyframes, the join between chunks, the storyboard model keeping one speaker per talking
shot. To try it on the VM: Settings -> Models -> Video models -> Wan 2.2 14B speech to video (about 17 GB more beside
the 14B pair), then a shot with one character speaking - tick Talking shot, speak the line, make the clip.

Seen on the VM, 11:10 (Søren's screenshot while 0.112.0 was built): 0.111.0 is installed. His character "Nissedreng"
has its 24 recipe pictures - in the 15 visible, by eye, one boy: the same face, hat with a bell, grey scarf and red
sweater, from behind, from the side, from above, sitting, jumping, in a street and by a Christmas tree - with the
recipe's captions under them (trigger `nissedrengz3k`). Its training (1500 steps, rank 16, FLUX.2 klein 9B uncensored)
was fetching the base: "3.7 GB of 16.9 GB" - `black-forest-labs/FLUX.2-klein-base-9B`'s transformer (the bar is one
repository at a time: the VAE and ponpoke's text encoder follow, the encoder linked from the picture model when its
copy is the same file - not seen). He asked which base model it fetches; told him (and corrected a first answer that
read the 16.9 GB as proof of the link). Not yet seen: the training's time and the LoRA's samples.

**0.111.0 (2026-12-04): Movies -> Characters, and Movies for everyone - pushed, now installed (above).** Søren, 09:51,
with a screenshot of nine nisse pictures from a chat (FLUX.2 [klein] 9B (U), nine seeds) and of Movies: "Er det muligt
at lave en lora ud fra det, som jeg kan bruge til at lave en video, med tale? ... Måske vi kan indkorporere at vi i
movies sektionen kan bygge lora´er (som alle brugere har adgang til) ... Skal der være en sektion i movies, hvor man
kan oprette karaktere måske med et enkelt prøvebillede først, og så hvis figur/personen/dyret er godkendt, så kan den
lave billeder nok til at lave en Lora?" Told him (claude.ai chat): the nine are nine nisser in one costume, so a LoRA
would learn an average and the room; pick one (#2) as the anchor and make the rest from it; a LoRA gives keyframes,
not speech - lip sync is a step of its own (Wan2.2-S2V, next); people's trainings need the admin's say (chat 251
waited 5 h 49 min behind one). "Ja byg det gerne". Built (DESIGN §8 "Characters", "Movies for everyone"):
`app/movies/characters.py` + `character_routes.py` (the anchor from four pictures of the words or an upload; the
recipe's 24 changes of the anchor; the vision check; a training of the new kind `character` with the recipe's words
as captions; a person's training waits for the admin - now, tonight 01:00-06:00 by `Characters.tick`, or declined;
a checkpoint as the LoRA), `views/CharactersView.tsx`, Cast's "A character from Characters" (linked: looks and LoRA
follow the character, "Let go"), series owned per user, the gate's MEMBER_ROUTES, `PersonApp`'s Movies, LoRAs'
"People may use it in Movies", `gpu/scheduler.JOB_META` (a person's jobs carry their user id). He also got the
recipe as a list to do it by hand in a chat meanwhile (image_edit, #2 attached, then Train a LoRA, kind person).
Tests: `tests/test_characters.py` - the whole flow with the fakes (casting graph and size, 24 edit graphs with the
identity sentence, keep/drop, the check's two pictures and its drop that leaves a hand-kept choice alone, a picture
made again, the training with the recipe's captions on klein 4B through the fake trainer, the samples route, the
LoRA under Characters, the character in a series, its looks following it, deleted and let go); a person's own series
(404 both ways), only the "movies" LoRAs, a shared character to use and not to change, a photo anchor making it
private, their pictures' jobs carrying their user id, a request taken back and asked again, the admin's Tonight, the
tick at noon and at 02:00; enough kept pictures; a new anchor making the old pictures stale. Seen in headless Chrome
on the dev server: Movies' Series/Characters tabs, the new-character form, a character page (the anchor, 24 cells
with Drop/Again, a dropped cell faded, the training form), a series' Cast with a linked Nissen ("From Characters"),
Maria's app with Movies in its menu and Nissen under "Shared by others", the admin's "Waiting for you" with Train now,
Tonight and Decline, and a person's training running (progress bar, samples, Use this step). Not verified on the card:
klein's likeness over 24 changes of one anchor (profile and back views most), how often Qwen3.8's check is wrong, a
character training's time on klein 9B, whether LoRAs from these pictures pull toward grey backgrounds. Next, as
agreed: talking shots (Wan2.2-S2V) - 0.112.0.

**0.110.1 (2026-11-30): empty folders named by a project's sync - pushed, not yet installed.** Søren, with three
screenshots (the project TwinCAT3-FB-Collection linked to adminsorenlyder/TwinCAT3-FB-Collection on git.slq.dk, "synced
just now"; a chat where gemma 4 31B made `TwinCAT3-FB-Collection/PLC/BASE/Eventhandler` and could not find "the default
SLQ event handler" to put in it; Forgejo without the folder): "jeg kan ikke få hubben til at comitte og pushe
ændringen". Not a fault in the sync: the folder was empty, and git keeps no empty folder - the sync had nothing to commit
("Nothing new." in its status). Now the status names such folders (`CopiedIn.empty`, `_empty_said`; the top bar "N
empty folders not in git", Settings' list) and the system prompt tells the assistant (repo_text). Test: an empty
`PLC/BASE/Eventhandler/` and `PLC/Empty/Inner/` named, not pushed; a file in the first - pushed, only the second named.
Not looked at: why the assistant did not find the SLQ event handler - Søren keeps his "SLQ style (kernel)" files for a
skill; whether his Hub has that skill installed is not known here (he was told: a skill, or attach the files). Also
told him (TwinCAT, not the Hub's to know): a folder and its POUs show in the PLC project only when the .plcproj has
them (`<Folder Include="BASE\Eventhandler" />`, `<Compile Include=...>`) - a job for the TwinCAT skill.

**0.110.0 (2026-11-27): mates to the plate, edge to edge, and in the parts list - pushed, not yet installed.** Søren,
17:16-17:21: "Man skal kunne mate til pladen så den ikke hænger oppe i luften"; "Man skal kunne mate streger ... streger
på 2 forskellige parter"; "Man skal kunne se i parts listen hvordan de er mated". Built (DESIGN §8 "The 3D editor",
Mates to the plate and edge to edge): `to: {plane}` (plate, front, right) and `edge`/`to.edge` mates in both readers
and the writer, placed alike (`MATE_PLANES`, `mateEdge`, `edgeOwn`/`_edge_own`); Mate picks an edge near the click and
the plate as the second click; Mates' On the plate; each part's mates under it in the list (`mateWords`, Delete).
Tests: five parts - on the plate, on the front plane and the plate, 12 mm up and on the right plane, an edge on
another's (straight and with the other turned 30 degrees), an outline's edge flipped onto that one's - placed and built
the same in both, written and read back the same; the mistakes said the same. Seen in the headless Chrome: On the plate
for a floating box; another box's bottom-front edge clicked onto its top-front edge - exact; both mates in the list. Not
seen: the plate clicked as Mate's second click (only On the plate), the list's Delete, the menu's new rows. Told him in
the help: mate the lowest part to the plate and the others onto it (a part mated under another and to the plate is one
mate too many - the second is "N mm off").

**0.109.0 (2026-11-27): Extrude and Cut ask how far; on a face, one part; groups folded in the parts list - pushed, not
yet installed.** Søren, 17:32: "Når man vælger Extrude, eller cut, så skal den spørge hvor meget den skal extrude ...
Bagefter så skal det hele ende med kun at være EN part". Built (DESIGN §8 "The 3D editor", Extrude and Cut ask how
far; on a face, one part): the band's Extrude/Cut open a box over the sketch (`asking`, `askMake`, `makeAsked`,
`stopAsking`, `.v3d-askbox`) with the last mm, the view turned 40 degrees off the plane (`angledFrom`, `regionsBox`),
the preview what will be made as typed; on a part's face what is made joins it (`joinTo`: beside it in its group, or a
new group named as the part - a cut there cuts that part alone); the parts list folds groups (`PartTree`, chevron with
the count). Tests: a lid on a box - a cut 15 deep from the lid's top joined to it takes 1,000 mm3 (loose: 1,500, into
the box), the group named Lid and picked, hub3d's build the same; a part in a group joined beside it; the box round
what is closed and out of / into the plane; the angle's 40 degrees from the plate and the front plane. Not seen in a
browser: the box over the sketch (where it sits, its focus, Enter and Esc), the view turning, the live preview, the
folded list. Also in 0.109.0, from 17:57-17:58 ("Jeg kan ikke ramme den eksisterende streg ..."; "... taste et - tal
ind hvis den skal extrudere bagud"): the sketch is seen square on (`Viewport.setFlat`, 1.5 degree view), a point
near a line lands on it (`lineNear`, `onLine`), and a thickness below 0 on a plane extrudes backwards. Seen in a
headless Chrome (the editor alone on a page of its own, files in memory - outside the repo): a box face's sketch
zoomed to it, a rectangle, Extrude asking (5 mm in the box, focused, the view turned), 12 typed + Enter - the group
"Lid" picked and folded in the list; Ctrl+Z back in the sketch with the rectangle, Ctrl+Z in it, Ctrl+Y the part back;
a plate part's face sketched on through Insert -> On a part's face, a circle cut through all - one group; Esc back to
drawing with the tool kept, "7,5" taken; a rectangle snapped onto a box's top edge from the front plane and extruded
-15: its bottom at the edge's z, behind the plane. 0.108.0's dimensions to another part were found not to work in
perspective (the box's edge seen 2.4 mm off its ref) - the square-on view fixes it. Changed for him: the band has no
Thickness/Depth fields any more. Still next: mates (to the plate, edge to edge, shown in the parts list) - 0.110.0.

**0.108.0 (2026-11-27): dimensions to other parts, Undo back to the sketch, a sketch on any part's face - pushed, not
yet installed.** Søren, 17:13-17:20, with 0.107.0 on the card: "Man skal kunne lave en dimention til den anden del..
der hvor feks den røde streg er" (a rectangle sketched in front of a box); "Når jeg trykker undo efter jeg extruder, så
skal den gå tilbage til sketchen"; "Hvorfor kan on a box surface ikke vælges her?" (Sketch, On a box's face - a greyed
hint - over two parts made from sketches). Built (DESIGN §8 "The 3D editor", The other parts' edges in a sketch...):
`modelEdges` lays the built solid's sharp edges into the sketch's plane (`PlaneFrame.refs`; Dimension, drawing and
snapping take them as face edges); `sketchBefore`/`reopenSketch`/`lookAtSketch` - Undo after Extrude or Cut opens the
sketch again, Redo closes it, the header's Undo/Redo are the sketch's while sketching (Ctrl+Shift+Z in a sketch used
to undo); any solid part's flat face opens the Face tab (`solidPart`, `flatAt`, a round side's facet excepted by
`outlineCorners`), and Insert, Sketch, On a part's face waits for the face's click (tool "sketchon",
`sketchPlaneAt`); a sketch on a face fills the view with the face (17:32: "så skal den zoome up til den flade").
Tests: a box, a 40 mm cylinder and a small box in a group - the edges from the front, from above and
on the box's own front face; a distance of 10 to the box's side set to 15; the cylinder's cap as a flat face (64
corners) and a side facet (4); `flatPlane`; the box round the cap to zoom to. Not seen in a browser: the reference edges drawn
and snapped to, the Undo/Redo round trip, the Face tab on a sketch part, the Sketch button lit while waiting for the
face. Next, as told to him: mate to the plate ("Man skal kunne mate til pladen så den ikke hænger oppe i luften"),
edge to edge mates between two parts ("Man skal kunne mate streger ... streger på 2 forskellige parter") and the
mates shown in the Parts list ("Man skal kunne se i parts listen hvordan de er mated") - 0.109.0.

**0.107.0 (2026-11-27): a sketch on an imported mesh's flat face - pushed, not yet installed.** Søren, 11:41: "det
skal være muligt at ændre en importeret stl fil til en part, så jeg kan redigere den... Tag lysestagen som et
eksempel"; asked (sketch on its faces / a hole or boss dimensioned on a face / rounded edges / cutting it in a plane),
he chose a sketch on its faces. Built (DESIGN §8 "The 3D editor", A sketch on an imported mesh's flat face): a click
on a mesh's flat face in Select opens the Face tab with Sketch (`flatFaceAt`, `Hit.tri`, `FlatBand`, `SketchPlane`
"flat"); Extrude stands out of the face, Cut goes into the mesh; the face's straight edges are snapped and measured
to; from below the plate only its lines show. Checked on chat 335's candle holder STL in node: its bottom is one flat
face (1,192 mm2, 40 x 40, found in ~60 ms of its 300k triangles). Tests: a 20 x 20 x 10 block's top - frame, area, four
20 mm edges - a cut, a cut through all, a boss (volumes), a wall's frame, a sphere's facet not flat, a distance to the
face's edge, hub3d building the same. Not seen in a browser: clicking the face, the view turning to it, the plate from
below. The parts are not kept on the face: moving the mesh leaves them (told in Help).


**0.106.0 (2026-11-27): chats started in Settings -> Usage; minutes; last month - pushed, not yet installed.** Søren,
11:03: "Bagefter skal vi lave noget statistik over brugere i hubben. (antal chats started, antal minutter, og kosten i
kr)". Settings -> Usage had the owner and every person as rows already, with their time on the card and cost; built
(DESIGN §3 Chats started): `usage_daily.chats` (migration 9), counted at a chat's first answer - the owner's by its
run count, a person's when the conversation from her device has no answer yet; a moved chat takes it along; the
owner's chats from before counted once at start from those still here (`count_old_chats`, `once_done`). The page:
a Chats column, the time on the card in minutes (`worked`), and a Last month period. Tests: the owner's two chats
(one with two answers) and her first answer counted, not her second; last month apart from this month; the page's
period; the old chats counted once. Not seen: the page in a browser; the count from his real database at start.
Open to him: whether "minutter" should be the card's time (shown) or the time the turns took.


**0.105.1 (2026-11-27): no blue bars in the 3D editor - pushed, not yet installed.** Søren, 11:20, asked whether the
tools' bars should go as the sketch's did: "alle blå bjælker skal fjernes". Built: the bar over the view is gone for
Mate, Pick edges, Lay flat, On a face and Point at (`mateHint` and `.v3d-hint` with it); the ribbon's own tips and
the status line stay. Checks: tsc, vite build, pytest, shellcheck. Not seen in a browser (removed elements only).

**0.105.0 (2026-11-27): the same after a change; hub3d format whole; no hand-over to a smaller model; no blue bar in
the sketch - pushed, not yet installed.** Søren, 11:03, to the rest of chat 335's findings: "ja gør det.." - and 11:09,
a screenshot of the sketch: "og fjern den blå bjælke med instruktioner". Built (DESIGN §6 Loop guard, The same after
a change, References whole; Hand-over): a look (`bash`, `view_image`, `read_file`) giving back exactly what an earlier
look gave back, with a successful write_file/edit_file between (paths in its call and a command's seconds left out,
images by hash), is told so at the end of its result; the second time to tell the user and ask; the third time the
turn is stuck. `hub3d format`/`hub3d recipe` come through whole up to 24,000 characters (`ToolResult.whole`). A stuck
turn is not handed to a smaller model (`Catalog.strength`: a mixture counts as the geometric mean of all and active
parameters, so Qwen3.6 35B-A3B still hands over to Qwen3.8 27B); Settings shows sizes beside the names - his
escalate_to (Qwen3.5 Special, 9B) is now ignored under gemma 4 31B: he should pick another there. The sketch's
instruction bar is gone (the keys and typing are in Help); the tools' bars went in 0.105.1. Tests:
test_agent_guards.py (the reference whole and another command shortened, the note twice and the third time an answer,
a smaller target not offered, the sizes). Not seen: a real model getting the note; the editor without the bar in a
browser (a removed element; tsc, build).


**0.104.0 (2026-11-27): a mesh keeps its own size; hub3d design says meshes and wrong cuts - pushed, not yet
installed.** Søren, 10:18, chat 335's export (gemma 4 31B (U), "lav et hul i bunden, så der er plads til et
fyrfadslys" on a cone from model3d_generate): the model wrote the mesh part without `size`, both readers gave it 20 x 20
x 20, the 43 x 43 x 100 mm cone came out a 20 mm cube-shaped cone, every 38-40 mm hole cut it right across, and it
moved the hole for 28 steps until he stopped it (reproduced: all seven of its builds, the same sizes and triangle
counts). Four changes proposed, his answer at 10:37: "JA..". Built (DESIGN §8 "The 3D editor", A mesh's own size):
a mesh without `size` is its file's own size, a 0 follows the sizes given ([0, 0, 150]: 150 tall, proportions kept),
in both readers and both builds (`mesh_scale`/`meshScale`; worked out at reading when the file can be read - the
editor once it is loaded, `fitLoaded`); `hub3d design` says each mesh's size against its own, warns of a stretched one,
of a hole wider than a solid in two axes (or all three - said even when nothing is left) and of holes that cut a solid
into pieces (`cut_warnings`); model3d_generate's result has a ready part line. On chat 335's files: its v2 design now
says its own 43.2 x 43.3 x 100 and "hole candle_hole cuts cone into 2 pieces"; with an explicit [20, 20, 20], the
stretch and "wider than cone in X and Y"; the right design (size [0, 0, 150], a D42 x 7 hole) READY with no ! line.
Tests: both readers and builds on no size, [0, 0, H], one size, a mean of two, three; the report's lines; the part line
in model3d_generate's result. Not seen: the editor in a browser opening an assistant-written design whose mesh has no
size (`fitLoaded` re-reading it once the STL is loaded) - only its pieces, in node. `hub3d format` is now ~13.8k
characters: the Hub's 12,000-character tool output cuts ~2.4k from its middle (Flat things, Things that stand, the key
tag) - told him, not changed.

**0.103.1 (2026-11-27): no line to the pointer in Dimension - pushed, not yet installed.** Søren, 10:22, with 0.103.0
on the card - a four-cornered shape, its top side clicked, "114 mm" in the box, and a red line from the shape's middle
up past the box to the pointer: "Så snart jeg trykker Dimention, og vælger en side så sker det her... 2 streger.. den
streg fra midten af skal ikke være der". It was 0.102.1's line to the pointer, which 0.103.0 kept for when the pointer
leaves the shape. Built: that line is gone (`Editor.tsx`, the marks' "Being made"); the side's size and its box show
the measuring; over another shape's side the distance it would make is still drawn, amber side and mm. Checks: tsc,
vite build, pytest, shellcheck. Not seen in the dev server - a branch of the drawing taken out, nothing added.

**0.103.0 (2026-11-27): a line's length in a box beside it; Fit after Extrude; a flat preview - pushed, not yet
installed.** Søren, 09:35-09:38, three screenshots of 0.102.1: "Jeg burde kunne trykke på en linie, og så definere
længden på linien i et inputfelt ved siden af linien, når dimention er valgt"; "og når man trykker Extrude, så skal
den skifte kamera vinkel til fit"; "og når man har trykket extrude EN gang, og sletter parten igen, så er det som om
den extrudere alt man tegner, inden man er færdig". Built (DESIGN §8 "The sketch", Sizes and the mm box): with
Dimension a click on a side draws its length (a circle: its diameter) and opens a box over its mm, focused - type,
Enter; a second click on another side still makes a distance, typed in the same box; a dimension clicked again gets
the box; sizes keep the shape's distances. Extrude and Cut go to Fit. The preview of what Extrude makes is 0.05 mm,
flat (it stood Thickness high - 50 in his picture - its walls showing in perspective). Seen in the dev server (light
and dark): a 87 x 77 rectangle's bottom side - box "87", typed 40; a circle's edge - "Ø 17.03", then the
rectangle's left side - the distance 34.98, typed 15; the circle again, typed 12 - the 15 kept; a line's first side
50 typed with the view focused; the 40 clicked - its box, Esc - nothing changed; Extrude - Fit; the part deleted, a
new sketch - flat; a box's top face: a side typed 12, turned - flat, no flicker; Cut - Fit. No console errors.
Tests: lengths (a held end), widths and heights drawn either way, diameters, the distance kept, how each is drawn
and picked. Not seen: his mouse and screen; a size at a zoom where 20 px is less than a mm crowds its side.

**0.102.1 (2026-11-27): you see a distance being made - pushed, not yet installed.** Søren, 08:05, with 0.102.0 on
the card (a Ø20.59 circle at 40 and 70 from his shape's sides): "Vis gerne en streg når man klikker første målepunkt i
smart dimention ... så man kan se at man er i gang med at måle". Built: after Dimension's first click a red line runs
from the shape to the pointer; over a side it can go to, the distance it would make shows with its mm and the side
lights amber (marks now drawn in the order given - the amber was under the shape's blue). Seen in the dev server:
the line on the way, then "22" over the top side, the side amber, the click making it - no console errors.

**0.102.0 (2026-11-27): distances in a sketch - pushed, not yet installed.** Søren, 06:52, a circle in a freehand
shape with two red lines to its sides: "i need to be able to set distances in mm (the red lines)". Built (DESIGN §8
"The sketch", Distances): Dimension (D) - click the shape that moves, then a line (another shape's side or the face's
edge), type the mm and Enter; the shape moves square to the line, holding its other distance, so two fix it. From the
circle's edge as he drew them, "From its middle" switchable; Pick picks a distance, Delete takes it away, Undo brings
it back. Found and fixed with it: a key the editor took could be taken again by its no-focus fallback (0.97.0) - one
Delete on a picked distance deleted the circle too. Seen in the dev server: his picture - a five-cornered shape with
a slanted left side, a Ø4 circle near its top left - top distance typed 5, left typed 4 (the top stayed 5), picked by
its mm, From its middle (7), Delete, Undo, Extrude: the part with its hole - no console errors; tests: the
distances, the hold along a slanted side, a rectangle on a face's edges, a line moved as one. Not seen: his mouse;
a distance's mm over a tiny one at the plate's zoom crowd each other (zoom in).

**0.101.1 (2026-11-27): a sketch stays flat - pushed, not yet installed.** Søren, trying the sketch on the card
(06:50-06:52): "remove the text on the plate.. it is in the way" (the empty design's hint, over his drawing); "if i
hold in the mouse button, i then start to move turn the place... That is not efficient in 2D"; and "i need to be able
to set distances in mm (the red lines)" - his red lines from a circle to the edges of the shape around it: next,
0.102.0, SolidWorks' Smart Dimension. Built: the hint is gone; in a sketch the left button never turns the view -
Line, Rectangle and Circle draw with a drag too (press: a point, release: the next; a chain of drags is one line),
Pick moves the view, the middle button turns it (DESIGN §8 "The sketch", Drawing). Seen in the dev server: a square
dragged side by side and closed, a rectangle and a circle dragged, a clicked line still ended on its last corner,
Pick's drag moving the view square to the sketch, the middle button turning it - no console errors.

**0.101.0 (2026-11-26): mates - pushed, not yet installed.** Søren, 22:34: "... Og så skal man også kunne mate i 3D";
asked kept or once, he wrote "Ok. Lav næste" and "Men ja til mates" - built kept, as in SolidWorks (DESIGN §8 "Mates
(0.101.0)"): a part's `mates` - coincident (face on face, Flip: flush), distance (mm apart), concentric (axis on axis)
- in both readers, placed by one solver (turns first, then the least move within what is free), each mate that
cannot be met said and kept; in the editor a mated part goes with the part of its first mate when that one is moved
or turned. Mate is in the Part tab (Mates) and in a box face's Face tab (that face first): click a face of the part
that moves - a round side for its axis - then the face it goes against; the first mate lands it where you clicked.
The Mates menu lists them: its face and the other's (all six, the hidden ones too), Apart, Flip, Delete; Free it.
A coincident face of a solid goes 0.00001 mm into the other and a mated part's position is kept exact, so faces
mated on parts turned askew are one piece (measured: rounded, half came out as two). Seen in the dev server (light,
dark, narrow): a lid's top clicked (Face tab, Mate) then the box's top - flush, at the spot clicked; in the menu its
face made bottom and Flip off - on the box; its front and its right made flush with the box's - fully placed; the box
moved 10 mm and turned 90° - the lid with it; Undo; a pin lying down mated to a round hole's ghost - standing in it;
the picked part's mates drawn green and amber - no console errors. Tests: both readers place and build the same (a
lid, a hole on the box's axis, a pin in it 3 mm up, a plate, a text - on a box plain and turned askew), every face on
its plane and axis on its line, the editor's follow, slide, spin and tip, a mate that cannot be met, wrong mates said
the same in both. Not seen: his mouse; a thin face in Select picks its line first (Mate in the Part tab picks faces
only); printed.

**0.100.0 (2026-11-26): the sketch - pushed, not yet installed.** Søren, 22:34: "Vi skal ha lavet en sketch sektion,
ligesom i solid works, hvor man kan tegne en 2D tegning, og så boss extrude den. Kan det lade sig gøre? Så kan man
tegne lidt i frihånd med streger og cirkler før man extruder... Og så skal man også kunne mate i 3D". Built (DESIGN §8
"The sketch (0.100.0)", `frontend/src/model3d/sketch.ts`): Insert's Sketch (on the plate, the front or the right
plane) or Sketch in a box face's Face tab turns the view straight at the plane and opens a Sketch tab: Line,
Rectangle, Circle, snapping to whole mm and to corners near the pointer, a typed length / width;height / diameter with
Enter, Pick to change a shape's size or delete it, Undo; Extrude (a Thickness) or Cut (through all or a Depth) makes
the closed shapes into outline parts - a shape inside another a hole - kept on the face (`on`) when drawn on one;
Cancel throws it away. Seen in the dev server (light and dark): a rectangle, a circle typed 10 inside it and a
triangle on the plate (two regions), the rectangle picked and typed 40 x 30, the preview standing 6 mm, Extrude -
"Sketch 1" with its hole and "Sketch 1 (2)"; a box's front picked, Sketch there, a circle typed 8 in its middle, Cut
through - kept in the face's middle, through the box - no console errors; tests: regions, every plane, faces of a
turned and mirrored box, and hub3d reading and building the parts the same. **Mates not built**: asked him to choose
(see item 119). Not seen: his mouse and a real drawing - snapping feel, a long line of many corners, drawing on the
front plane; editing a sketch after Extrude (not there: the parts keep the outline's points).

**0.99.0 (2026-11-26): ten more fonts - pushed, not yet installed.** Søren, 15:54, with the Font box open: "Kan vi få
nogle flere skrifttyper?" Built (DESIGN §8 "Text", "Ten more (0.99.0)"): sixteen families - condensed (Oswald),
geometric (Montserrat), classic (Cinzel), handwriting (Caveat), marker (Knewave), comic (Bangers), western (Holtwood
One SC), blackletter (Grenze Gotisch), futuristic (Oxanium) and pixel (Pixelify Sans) beside the six - in both readers
(the same aliases: "Permanent Marker", "Rye", "Orbitron", "Press Start 2P" give the family like them), in
`hub3d format`, and in the Font box, which now draws every name from one small `previews.json` instead of fetching
every font. Chosen for æøå and a clean licence: `make_3d_font.py` now stops on a font that is not OFL 1.1 or has a
Reserved Font Name (Permanent Marker is Apache, Rye, UnifrakturMaguntia, Audiowide and Press Start 2P reserve their
names - the polygons are a modified version), and on one without æ, ø and å (Orbitron); it writes every font in
thousandths of its em and corrects a capitals' height a font states wrongly (Pixelify Sans, Caveat). The six
fonts before are byte for byte the same. Seen in the dev server (light and dark): a plate with "Søren æøå" in each new
font (each its own ø), the Font box's sixteen names each in its own letters with only `previews.json` fetched, Western
picked for a text - no console errors; tests: every new font built the same in both, bold where it has one. Not seen:
printed - Caveat, Knewave and Grenze Gotisch at small sizes (thin strokes?), Pixelify Sans' pixel steps on the plate;
a long text in Caveat (about 400 points a letter: the build's time).

**0.98.0 (2026-11-26): a hole, a boss or a text on a box's face, kept there - pushed, not yet installed.** Søren, 13:57:
"Hvad gør jeg hvis jeg gerne vil lave en 2D cirkel et sted på kassen, og derefter skære hullet ud hele vejen igennem
kassen ? Ligesom i solid works ? Hvor jeg tegner en cirkel på den side jeg ønsker, og så låser afstandene til kanterne?
Og så Boss Extrude ?" - and at 14:05, to the distances being locked to the box: "på Select, og jeg klikker på en flade
( ikke en linie), så skal muligheden komme frem oppe i menuen". Built (DESIGN §8 "On a face of a box, kept there
(0.98.0)"): a part's `on` - the box, its face, mm from two of its edges (or the middle), through or a depth, an angle -
placed by both readers the same way (`settle`, hub3d's `_settle`), so it goes with the box when the box moves, turns or
grows. In Select a click on a box's face opens a gold **Face** tab: the spot's distances on the model (SolidWorks-style
labels), From left/right/Middle and the mm, Round or Square and its size, **Cut hole** (Through all or a Depth), **Add
boss** (a Height), **Text here**. A part kept on a face has **On the face** in its Part tab (distances, depth or height,
Free it) and shows its distances while picked; moved by hand its distances follow, turned on the face its angle, turned
off it it is freed, sized in Z its depth. On a face (0.97.0) onto a box's face keeps the part there too. `hub3d format`
describes `on`; its key tag's ring hole uses it. Seen in the dev server (his box 100 x 50 x 50, light and dark, 1440
and 700 px): the front face clicked (Face tab, distances 49 and 19), 25 from the left and 15 from the top typed, Ø10,
Cut hole through (at x -25, z 35, 50.4 long); the box made 140 wide (the hole 25 from its left still), moved 10 mm with
the arrow keys (the hole along); the hole picked (On the face, its distances on the model); a boss 8 mm on the top, a
text on the right face (upright); a hollow box turned 30° - its front picked, In the middle, an 8 mm hole through both
walls (301 mm³ gone, two 3 mm walls: 302), Undo and Redo; a new text clicked onto the turned front (kept there,
upright); the box dragged in Move with its hole and text in the preview, both following - no console errors; tests: the
two readers to 1e-9 and the same solid on all six faces of a box turned and mirrored, the editor's moves, turns,
sizes, typing, box gone, a copy, problems said alike. Not seen: his mouse on a real design (his box has a pocket that is
not on a face - it does not follow the box; group them); a box with fillets (a click on the round band picks no face:
the Part tab opens); faces of other shapes (a cylinder's top) - only boxes so far.

**0.97.0 (2026-11-26): On a face, and Turn 90° - pushed, not yet installed.** Søren, 13:30, with a text standing
crooked in his spare-parts box and the box turned -90° in X: "Når jeg sætter text ind, kan jeg så vælge hvilken flade
den skal ligge på? Jeg kan heller ikke lige få den drejet til at sidde 90 grader, hvis jeg trækker den med musen".
Built (DESIGN §8 "On a face and Turn (0.97.0)"): **On a face** - a new text asks for its face at once (Esc leaves it on
the plate), and Part's Arrange and the Text tab have the button: the part is put on the face clicked, its letters on
it, upright on a wall, 0.2 mm in so they join (a hole text sinks in); **Turn** in Arrange: 90° about Z, X or Y, a part
on the plate staying on it (a flat text stands up with Tip forward). Fixed on the way: Esc did nothing after Insert's
Text (its button went away with the tab, the page kept the focus) - keys with nothing focused now go to the editor
when the last click was in it. Seen in the dev server (his box, 100 x 50 x 50): a new text, the hint, the front face
clicked - the text upright on it (turned 90° in X, 0.2 mm in), On a face again on the right face, a second text and
Esc (left on the plate), Turn's menu and Tip forward (standing, on the plate), arrows in the chat not moving the box -
no console errors; tests for the front, right, top, underside, a slope, a hole, a group and the six turns. Not seen:
his mouse; a text on a curved face (a cylinder's side: a facet's direction, flat letters).

**0.96.1 (2026-11-26): Parts as a tree over the view - pushed, not yet installed.** Søren, 13:22, with an arrow from
the Parts menu (right of the tabs) to the view's left under the bar: "Move parts" - and "hvad gør Hole / Solid?"
(answered: a solid adds material and joins the others; a hole cuts what it overlaps, drawn as a grey ghost; H
switches; in a group it cuts only the group's parts). Built (DESIGN §8 "Parts as a tree over the view (0.96.1)"): the
tree at the view's left under the bar, where SolidWorks has its FeatureManager - shape pictures, groups indented,
picked rows amber, a click picks (Shift: one more) and opens the part's tab (Lines stays), Hide/Show on the row, "Parts
(n)" folds it and is remembered, Pick all; the menu at the right of the tabs is gone. Seen in the dev server (a cloud
of ten parts with a group and a hole, light and dark): rows and their pictures, a click, a Shift-click, the text
opening Text, Lines kept, Cloud Bottom hidden (the file says so, its row "Show"), folded and opened (kept in
localStorage) - no console errors. Not seen: his screens; a design with 40 parts (the tree scrolls past 55% of the
window's height).

**0.96.0 (2026-11-26): the ribbon in Office 2007's look, Select, the views at the right - pushed, not yet installed.**
Søren, 12:27-12:47: what is "Snap 1 mm" (answered: moving in 1 mm steps, turning in 15°, the arrow keys' step); then 1 mm
and 15° always, the setting gone; a Select that only picks ("Det er ikke så tit der skal flyttes noget") with a mouse
pointer, at the left with Move and Turn, Pick several as "Select Multiple" and Point at as "Send to Chat" beside it;
Fit/Top/Front/Right at the right with SolidWorks' pictures; and "hele top ribbon ligner Office 2007 i style", a text's
font and size coming up when one is added, "Ligesom i office". Built (DESIGN §8 "Office 2007, and Select (0.96.0)"):
Select is the mode the editor opens in (a click picks, no handles, a drag turns the view; Q, or Esc with nothing
picked), Move/Turn/Size show handles and only Move drags a part on the plate; two bars over the view; the head, tabs
and band in Office 2007 Blue (light) and Black (dark) - glossy groups with their names in a band, big 32 px buttons,
small ones three to a column, the golden hover, orange pressed, amber checked, toned icons; the Text tab opens when a
text is added or clicked, with a Font box showing each font in its own letters, a Size box (capitals, mm, typed or
3-80), Bold, Italic, spacing, and Lines; the Lines tab on the same grid (names in columns, Size and Take off in a
column, the part's treated lines as a gallery). Fixed on the way: lines picked on one part stayed green when another
part was picked from Parts or added (his screenshot). Seen in the dev server (1440 light and dark, 1280, 390): every
tab, the Font and Size lists (Pacifico picked, then 20 mm), the folded Box group's menu, Import's menu, two parts and
their Align grid, Letters apart then the Text tab for three letters, Select keeping the box still while the view turned
(Move moved it 15 mm), Esc twice back to Select, G/S/Q, Send to chat putting the spot in the message - no console
errors. Not seen: his screens (Segoe UI there, so closer to Office than here), whether this is the Office 2007 he means.
**Asked, not built**: Resize of one line alone - "Når jeg resizer en streg, så følger alle 4 med.. kan vi kun justere
den side jeg har valgt?" A box's four parallel lines are its size; one changing alone makes a free block of 8 corners
(SketchUp: a corner raised, a top sloping, sides tapering) that loses Fillet. Asked again at 0.98.0; waiting for his
answer.

**0.95.0 (2026-11-26): a hole's lines - picked inside a pocket and filleted - pushed, not yet installed.** Søren, 11:30,
with his spare-parts box (`reservedels_kasse.3d.json`: a box and a box hole "Innerum" 94 x 44 x 37 from 3 mm up, the
hole picked): "Jeg skulle gerne kunne vælge linierne inde i kassen også, så jeg kan lave fillet på dem". Built (DESIGN
§8 "A hole's lines (0.95.0)"): a hole's lines are a part's in Lines - clicked (through the hole's ghost, on the
pocket's inside), by name, Resized; Fillet and Chamfer go only to those inside the part (the pocket's upright corners
and floor edges: rounding the cutter there rounds the pocket), those at the opening are left sharp and named in a
toast (rounded there the cutter leaves a lip - the rim itself waits for fillets where parts meet). Inside or not is
measured on the built solid (`holeEdges`: points just off the edge, inside the solid or not). A line is now under the
pointer when the pointer's ray passes within 7 px of it on the screen and nothing of the solid hides it (0.94.0
measured from the spot hit, which gave a pixel or two on a wall seen edge-on from above). `hub3d format` says what a
hole's fillet does; `hub3d design` warns of one at an opening (a lip), hub3d's `hole_edges` the same as the editor's.
Seen in the dev server with his box (1440 beside the chat and full width): an inside corner hovered (amber) and clicked
from his angle (Lines, "Pick: box p2 (hole)", 37 mm), the long and short floor edges, a corner and the rim clicked
looking down into it (94, 44, 37, 94 mm), the floor's middle picking the hole, an inside corner behind the front wall
not picked through it (the box's own edge 7 px off picked instead, zoomed out), Vertical filleted 5 and Bottom 2 (the
file: `"fillet": {"vertical": 5, "bottom": 2}`, 48.0 cm3), All chamfered 1 (the four top lines named in the toast, the
eight chamfered), Undo; 0.94.0's checks again - no console errors. Not seen: his mouse and screens; printed (a 5 mm
inside corner in PLA); a real model using `{"vertical": 5, "bottom": 2}` on a hole.

**0.94.0 (2026-11-26): Insert, Part, Lines - and Resize a line - pushed, not yet installed.** Søren, 10:28, with the
editor's ribbon: "Shapes skal hedde 'Insert'. Når man klikker på en Part, så skal parts menuen komme frem. Parts
menuen skal også inkludere Size, place, arrange. (alle på en tab). Hvis man klikker på en streg, så skal menuen Lines
komme frem, (edges i dag). Under lines, skal jeg have mulighed for at trykke 'Resize' på en linie, og så skal der komme
en input box op, hvor jeg kan taste den længde ind jeg vil have. Enter laver det om." Built (DESIGN §8 "Insert, Part,
Lines (0.94.0)"): three tabs; a click right by a line picks it and opens Lines, elsewhere on a part opens Part (the
line a click would pick lights amber); Part holds name, a size/centre/turn table, the shape's own, Arrange (plate,
Mirror menu, Pattern menu) and Duplicate/Hide/Delete; the ribbon folds groups into buttons when narrow; Resize opens a
box by the line - Enter sets the length (a rim: its diameter), the part keeping its bottom. Fixed on the way: menus in
the ribbon were cut off at the band's bottom (Import's since 0.90.0) - they are placed on the screen now; Esc with a
menu open unpicked the part. Seen in the dev server (1440 beside the chat, full width, 1280, 390): the tabs, a box
clicked on its face (Part), by its top edge (Lines, 20 mm), Resize to 50 (the box 50 x 20 x 20, still on the plate),
Vertical picked (Resize off for four), the table setting X 33, folding at 834 and 741 (name and table open), a
folded Arrange's Pattern menu adding six copies, Esc closing a menu only - no console errors. Not seen: his mouse -
is 7 px the right reach for a line, and is the amber line enough; a rim or a slope resized on his designs.


**0.93.1 (2026-11-26): standing things in `hub3d format` - pushed, not yet installed.** Søren, 08:47, with Sanne's
tree (Gemma 4 31B, 6 min: three cones running into one, a star lying flat on the point, a thin trunk under the flat
bottom of the lowest tier): "Er det her det bedste den kan lave? når man spørger efter et juletræ?" No - the format
made a far better one here (DESIGN §8 "Standing things (0.93.1)": four tiers stepping out with chamfered undersides,
an upright outline star on a stem, baubles repeated, a foot; one part, 180 mm, READY), and `hub3d format` now says how
and has that tree as its third example (self-test and parity test build it). Not seen: whether Gemma - or Qwen3.8 -
designs better with it; ask him for the next tree's views (and an export if it is still poor). An overhang check in
`hub3d design` (faces down steeper than 45 degrees above the plate, by connected area so small baubles pass) would
catch the flat undersides; not built.

**0.93.0 (2026-11-26): the 3D editor for people too, and Make 3D model on every new chat - pushed, not yet
installed.** Søren, 08:33, with Sanne's chat (a person's: "lav en 3D model af et juletræ med en stjerne på toppen.
Højde: 18cm" - the model planned a `.3d.json` she had no way to open) and the owner's empty new chat: "3D skal også
være tilgængelig for brugere... faktisk så lav gerne en knap ved den røde firkant med teksten (Make 3D model), samt
tilføj den oppe i hjørnet ved brugerne ligesom ved admin. (knappen på forsiden skal være ved alle)". Built (DESIGN §8
"The 3D editor", "For everyone (0.93.0)"): **Make 3D model** under the welcome text for the owner and people (the chat
made at once, a new design open; a project's new chat: in the project's folder); people get the **3D** button at the
top and the editor panel, working on the chat's files on their device through a `DesignFolder` (`model3d/folder.ts`
`hubFolder` for the owner, `person/designs.ts` `deviceFolder`); Open on a design under an answer and "3D editor" in
their Files panel; a design an answer wrote opens when the answer is done; the request names the open design and
the prompt says it (`device_folder_text`); before any message the open editor saves (`saveOpenDesign`). Seen in the
dev server: the owner's button making /c/1 with design.3d.json and a box saved in its folder; a person (made through
the API) - the button, a cylinder saved in IndexedDB, Save 3MF in this chat's files, the 3D menu listing both,
reopened, the Files panel's 3D editor, "Make me a name plate" opening plate.3d.json when the answer came home, a box
added just before the next message kept, both turns' requests naming the open design, the phone layout - no console
errors. Not seen: on the VM, Sanne's real chat (her model with "May run code" running `hub3d` in her confined
folder), her phone.


**0.92.1 (2026-11-26): the model menus without their grey lines - pushed, not yet installed.** Søren, 08:12, with
screenshots of the picture and chat model menus: "Fjern den grå text under hver model navn. Den forvirre bare." The
chat model menu (Composer) shows only the names (no "Loaded now" / "Switching to it takes a moment" / the cloud note),
the picture menu only the names (no description's first sentence), its first line "The default: <name>", the menu
wide enough (320 px) to keep that on one line. The LoRAs' lines (trigger word, strength, slider) are left as they were.
Seen in the dev server at 1280 px; not on his screens.

**0.92.0 (2026-11-26): pick first, then change - single letters, several parts, edges - pushed, not yet installed.**
Søren, 07:23, on the Part tab of the name plate: "Er det ikke muligt at vælge et enkelt bogstav og ændre på det ? altså
ved at klikke på bogstavet ? Og hvis jeg så vil ændre på flere, så kan jeg vælge en mode for at vælge flere eller noget
? Hvis jeg nu vil lave det ENE bogstav større, eller flytte det en smule. eller 2 af dem"; 07:25, on the Edges tab,
whose Pick an edge filleted at once: "jeg kunne også godt tænke mig at jeg FØRST vælger en streg, og så derefter
vælger hvad der skal ske med den... (resize, fillet osv)". Built (DESIGN §8 "Picking first (0.92.0)"): **Letters
apart** (Text tab, and Part's Text group) - a text part per letter, each where it was, the solid the same; **Pick
several** over the view (each click adds or takes away; Parts too), **Ctrl+A** / Parts' Pick all, a click on one of
several picked picks it alone; the **Text tab for several texts** (font, bold, italic, capitals, spacing, lines: each
one); **Edges picked first** - Pick edges (click; the edge under the pointer amber; again to unpick) or Top, Bottom,
Vertical, All, picked edges drawn green, then Fillet, Chamfer, Take off; the size field shows a picked edge's size and
a new size resizes the picked edges that have one; chips pick their edges. Fixed on the way: a new font or bold kept
the capitals only when its font file was loaded already - it is loaded first now. Seen in the dev server ("name
plate", 1440 and 1280 px, a phone's 390): the name taken apart into 10 letters, the S clicked from the top and its
capitals made 30 mm (the others kept), S and L picked with Pick several and made bold (the S kept 30 mm) and moved a
step with the arrow key, Ctrl+A, a click on S picking it alone; on the plate Vertical picked (green), filleted 2,
resized to 5, unpicked, the top left edge hovered (amber) and clicked from the top, chamfered 1, the vertical chip
picking the 4 edges with their size, Take off - no console errors; the band fits a 741 px panel with two chips. Not
seen: on his screens, a real mouse's feel of the hover and the pick, a design with many letters (40 parts: the build
time), letters apart on a text inside a group.

**Next: mates (0.101.0), as he chooses (item 119); then fillets where parts meet and on imported meshes** - unchanged from 0.91.0's plan below, now on the
pick-first Lines tab: crease chains on the built mesh picked and hovered like the part's own edges (`setMarks`), then
Fillet or Chamfer. The rim of a hole's opening is the first case (0.95.0 leaves it sharp and says so).

The paragraphs below were written at 0.91.0 and before.

**0.91.0 (2026-11-26): fillets and chamfers on a part's own edges - pushed, not yet installed.** The first of the three
fillet scopes Søren chose (below). Built (DESIGN §8 "The 3D editor", "Fillets and chamfers (0.91.0)"): `fillet` and
`chamfer` `{edge: mm}` on boxes (12 edges, faces, "vertical", "all"), wedges, cylinders and cones (rims) and outlines
(corners), built the same in both - prisms intersected, ball corners where three equal fillets meet, all twelve equal
as the radius box, revolved profiles, 2D corners; an **Edges** tab with Fillet/Chamfer, a size, Top/Bottom/Vertical/All
and Pick an edge (click edges on the model, again to take off); `hub3d format` describes them and its key tag uses
them. Seen in the dev server ("name plate"): the plate's vertical edges filleted, its top chamfered, an edge picked from
the top view and picked off again, a chip taken off, a text saying it has no edges - no console errors. Not seen: with a
real model ("rund kanterne" - does it use `fillet`?), on his screens, printed.

**Next (planned as 0.92.0, then 0.95.0 to 0.100.0; after mates now): fillets where parts meet and on imported meshes** - the other two of the three Søren chose ("Er det
muligt at lave en funktion hvor man efterfølgende kan lave fillet på et kant/side?": the parts' own edges - done in
0.91.0 -, also where parts meet - a hole's rim, a wall on a base -, also on imported STLs - straight sharp edges). The
design so far: picked edges `edges: [{fillet|chamfer, path, closed, face, sides, part}]` on a group or the design (mm,
after that level's joins and cuts) - a chain of mesh edges along a crease, the flat face on its left seen from outside,
each piece's other face's normal; a cutter (convex) or filler (concave) per piece - the fillet's 2D profile extruded
along it - and a revolved corner piece at each turn about the flat face's normal; checked to lie on the surface
(0.05 mm, samples) or said and left out when parts have moved; on a mesh part in its own frame as shares of its size.
The editor: crease detection on the built mesh, chains cut at turns over 35 degrees, a hover highlight
(`Viewport.setMarks`).

The paragraphs below were written at 0.90.0 and before.

**0.90.0 (2026-11-26): the 3D editor's tools in tabs at the top - pushed, not yet installed.** Søren, 06:05, with a
screenshot of the editor: "Editor/vieweren skal laves lidt om.. Jeg vil gerne have faner i toppen ligesom Solid Works.
Så der ikke er nogen ting i siderne, da det i forvejen er trangt med pladsen i siderne", and at 06:09: "jeg er ikke så
meget for knapper uden text. Så lav gerne text på så mange knapper som muligt i editoren". Built (DESIGN §8 "The 3D
editor", "The ribbon (0.90.0)"): tabs Shapes, Part, Size and place, Arrange and - while a text is picked - Text, each
a row of named groups of buttons with words; Parts as a menu right of the tabs; a heads-up bar over the view (Move,
Turn, Size, snap, Fit, Top, Front, Right, Point at); the printer and the problems in the status line; the head's
buttons with words. The view is the panel's whole width. Seen in the dev server ("name plate"): every tab at 1440,
1280 (a 742 px panel), full width and a phone's 390 px; a box added, named, made a hole, rounded, sized, centred and
put onto the plate; the text's font, bold, left, capitals 12, spacing, three lines; a pattern of three, removed, a
mirror; two parts picked (Align); G after Turn; Top and Point at (the mark in the message); the printer changed to A1
mini; an unknown font from outside shown as "1 problem"; undo and redo - no console errors. Not seen on his screens.
To try after the update: the plate from chat 330 - is the ribbon the way he wanted it, are the words clear, does
anything he uses often take a tab change too many?

The paragraphs below were written at 0.89.0 and before.

**0.89.0 (2026-11-26): text options in designs - six fonts, bold, italic, aligned and spaced lines - and text that
comes out the size meant - pushed, not yet installed.** Chat 330 (Gemma 4 31B, 0.88.0): "Lav en 3D plade på 10x10cm
med en extruseret text centreret i midten. Text: Søren Lyder. I 2 linier" - the text came out 24 x 20 mm, capitals
6.6 mm: the format called a text's size y "letter height", the build fitted all the lines' height to it, and nothing
said how big the letters were; "Teksten skal være større. Og skrifttypen skal være skråskrift" - there was one font.
Søren, with the export: "Jeg tror vi skal ha lavet noget ved text mulighederne også". Built (DESIGN §8 "The 3D
editor", "Text (0.89.0)"): six font families (sans Barlow - the old one -, serif Bitter, rounded Nunito, script
Pacifico, stencil Saira Stencil One, mono JetBrains Mono; OFL, `fonts/` in both places, made by
`tools/make_3d_font.py`), `bold`, `italic` (real italics, or slanted), `align` (centred by default - multi-line texts
of 0.87/0.88 were left-aligned), `letter_spacing`, `line_spacing`; a width or height of 0 follows the letters;
`hub3d format` says what size is; `hub3d design` prints each text's size and capitals' height; flat designs are drawn
straight down first, edges outlined. The inspector has Font, B, I, alignment, Letters (capitals' height), Spacing,
Lines; text edits keep the capitals. Seen in the dev server ("name plate" there): the plate in italic Bitter, the font
changed to script (Pacifico loaded then, bold greyed out), back to sans bold left-aligned, Letters 15, spacing 1.3 and
0.8, new text - the file each time, no console errors. Not tried with a real model; the sandbox image must be rebuilt
(update.sh: `fonts/` replaces `hub3d-font.json`, the self-test draws every font). To try after the update: chat 330's
two messages again - does Gemma make the text big at once (a width of most of the plate), and italic when asked?

The paragraphs below were written at 0.88.0 and before.

**0.88.0 (2026-11-25): outlines and repeats in designs, and checks for what a model stands on - pushed, not yet
installed.** Søren updated to 0.87.0 and tried it at once (chat 328, Gemma 4 31B): "Lav er snefnug i 3D der fylder 80%
af printpladen på en bambulab P2S" - he got 31 round cylinders lying down, 1 mm below the plate, which `hub3d design`
called READY; the model had read `hub3d recipe` and guessed the design format first. His question, with the export:
"Kan den laves mere advanced?"; asked, he chose "Assistentens modeller". Built (DESIGN §8 "The 3D editor", from
"Outlines and repeats"): an `outline` shape (points and holes, OpenSCAD's polygon + linear_extrude), `repeat` on any
part or group (round a centre, over an angle, in a row) with a Pattern section in the editor, `hub3d format` with a
snowflake example and the rule "flat things are outlines and boxes lying flat", the check of what a solid stands on
(slice 0.1 mm up against its shadow) and of a design leaving the plate - chat 328's file now gets "it stands on 15%"
and "below the plate" - and guessed keys said once. Found on the way and fixed: a group of solids alone at the top
built different triangles in the browser and the sandbox (manifold merges unshared joins; Python frees at once).
Seen in the dev server ("snowflake" there): the snowflake, its arm group's Pattern set to 8, moved and undone, the
spine outline's inspector, chat 328's file with both warnings. Not tried with a real model. To try after the update:
the same message as in chat 328 - does Gemma read `hub3d format` this time, use an outline arm and a repeat, keep it
flat on the plate, and make it 205 mm? Then "make the arms more detailed" with the editor open.

The paragraphs below were written at 0.87.0 and before.

**0.87.0 (2026-11-25): a 3D editor beside the chat - pushed, not yet installed.** Søren changed his mind after 0.86.0:
"Jeg vil virkelig gerne ha en stl editor i bruwseren sammen med hub, der kan hjælpe mig"; asked, he chose "Bygget ind i
Hubben" and "Tinkercad-niveau", and "Min printer er en P2S fra bambulab. Men det skal man kunne vælge". Built (DESIGN
§8 "The 3D editor"): a design is `NAME.3d.json` in the folder; the panel (`frontend/src/model3d/`, a lazy chunk with
three.js and manifold-3d's WebAssembly) builds it with the same geometry as `hub3d design` in the sandbox (a parity
test runs both); the assistant gets the open design with every message, writes it with edit_file/write_file, reads
`hub3d format`, checks with `hub3d design --views`; "Point at" puts `[3D point: ...]` into the message. Seen in the
dev server ("key tag" and "bigger hole" there): the panel opening on the assistant's write, its edit shown, a box
added, dragged by its face and by a handle, undone, turned by the number, made a hole with H, grouped with Ctrl+G, an
STL uploaded into it, an STL opened from Files and saved as a design at the first change, the printer changed to A1
mini, a 3MF downloaded, dark theme, a phone's width; no console errors but the expected 404s. Not on the VM: the
sandbox image must be rebuilt for `hub3d format`/`design` and its font (update.sh does it; `hub3d selftest` now also
builds the format's example), and nothing has been tried with a real model or a real mouse on his screens. To try
after the update: in a chat, "Lav en nøglering med mit navn som 3D-design, 50 x 22 mm, med hul til ringen" - does the
model read `hub3d format`, write a design that builds, look at the views? Then change it with the mouse, "gør hullet
større", Point at a face and ask for something there; Export -> Download 3MF into Bambu Studio on the P2S.

The paragraphs below were written at 0.86.0 and before.

**0.86.0 (2026-11-25): more MCP servers - five suggested in Settings, and any other pasted from its page - pushed,
not yet installed.** Søren's first wish of the day ("Jeg kunne godt tænke mig at have nogle flere mcp servere til brug
i chatten.. Jeg har kigget på mcpservers.org men jeg ved ikke rigtigt hvad jeg skal gøre"), picked again after 0.85.0
as "Flere MCP-servere". Built (DESIGN §6 "More servers"): Settings -> MCP servers -> Suggested servers (MDN, Context7,
Microsoft Learn, DeepWiki, Hugging Face - each answered `initialize`, `tools/list` and a call through the Hub's own
`McpManager` from the build machine on 2026-11-25; Context7 without a key said "Monthly quota exceeded" there, so its
free key is offered) and Paste a configuration (`mcp_import.read_config`: JSON, TOML, `claude mcp add`, a URL, an
npx/uvx command - the key it needs asked for, Docker and the like refused with why). Seen in the dev server: the paste
dialog, a key filled in and stored, the docker server left out, Context7 added from the list. Not on the VM: whether the
Hub container reaches the five hosts from his network, and how a local model chooses among 15 more tools. To try
after the update: add MDN and Context7 (with a key from context7.com/dashboard), then in a SLQ-Game-Lobby chat "Look
up on MDN ..." / "Use Context7 to find how three.js ... works". Forgejo issues and pull requests (forgejo-mcp, Go, its
own HTTP mode) need a container next to Forgejo - not built; the paste dialog takes its config once one runs.

The paragraphs below were written at 0.85.0 and before.

**0.85.0 (2026-11-25): MCP tools on demand, and an error that says what fills a request - pushed, not yet
installed.** Søren's turn in SLQ-Game-Lobby with Gemma 4 31B (U) ended in llama-server's "request (48158 tokens)
exceeds the available context size (32768 tokens), try increasing it". Measured here: the Hub's own part of a request
is about 7,000 tokens (system prompt 7,425 characters, its 22 tools 14,614) - the rest was the MCP servers' tool
schemas; he turned MCP off and it worked ("Det virkede at slå mcp fra. så ja..."). Built (DESIGN §6 "MCP tools on
demand", §6 "The real token count"): two tools, `mcp_tools` and `mcp_call`, in place of every server's tools; the
loop unwraps `mcp_call` into the tool's own call (its approval, its "Always", its card). A request still too big after
the refit ends with its parts in tokens and what to do. Seen only in the tests and the dev server, not with a real
model: whether Gemma 4 31B and the Qwen models find their way through `mcp_tools` before `mcp_call` (or guess
arguments and learn from the schema that comes with the first failure) is the open question. To try after the
update: MCP servers on again (Settings -> MCP servers), the same SLQ-Game-Lobby chat - the servers' schemas are no
longer in the request, two small tools are; a question that needs a server's tool (the export shows the `mcp_tools`
and `mcp_call` steps).

The paragraphs below were written at 0.84.0 and before.

**0.84.0 (2026-11-25, 13:51): a project's folder is a clone of its repository on the git server, and SLQ Sync is
gone - pushed, not yet installed.** Søren: "Hvert projekt kan kobles til et repo på https://git.slq.dk (fx
adminsorenlyder/SLQ-Game-Lobby). Projektets filmappe er så en git-clone af repoet. Hubben laver git pull ved åbning
og commit + git push når filer ændres, eller via en knap. Login sker med Forgejo-brugeren slqhub og et token ...
Tokenet gemmes ét sted i hubbens indstillinger. Projektindstillinger får et felt Repo." Four minutes later: "Det skal
så erstatte den eksisterende git sync (slq sync)". Asked which feature to replace (SLQ Sync, the assistant's git
tools, or both), he answered with the model again ("the hub should clone the git project.. and then have project
files as working folder... and then push commit aso") - read as: SLQ Sync goes, the git tools stay (but are not
offered in a linked project), Files -> History stays. Told him before building: the token goes as a header per
command, not in `.git/config` as `https://slqhub:<token>@...` would put it; git's own folder lives outside the
project folder; the files folder (not `hub/`) is the clone; a folder with files links only to an empty repository;
a conflict keeps the folder's version on a branch `slqhub/conflict-...`. Built (DESIGN §7 "A project's repository"):
git never works in the folder - a copy only the Hub writes (`data/git/projects/<id>/`), the folder read and written
with `O_NOFOLLOW` from the workspace down; pull on open, before each answer, after an answer (its title in the
commit), 20 s after a change through the Hub, and the Sync button; a rebase onto the server's commits; many deletes
wait for the button; 50 MB files stay out. Seen in the dev server (bare repositories as the server): Settings ->
Repository, Link, the top bar's "synced just now", an edit and Sync, the commit on the "server". Not against
git.slq.dk, not on the VM. To try after the update: Settings -> Assistant -> Git server is Forgejo at
`https://git.slq.dk` with slqhub's token (repository Read and write on the repositories); a new project, Settings ->
Repository `adminsorenlyder/SLQ-Game-Lobby`, Link; a chat that changes a file; the commit on git.slq.dk, titled
after the chat. Projects that used SLQ Sync (the TwinCAT ones): an empty repository on Forgejo each, linked - the
Hub pushes the folder as the first commit - and `git clone` on the PC.

The paragraphs below were written at 0.83.1 and before.

**0.83.1 (2026-11-25, from 11:43): the update to 0.83.0 filled the disk; the VM's disk is bigger now, and the
updater builds only what changed - pushed, not yet installed.** Søren's `update.sh` (0.80.2 on the VM, as on
2026-11-05) stopped in the build: "No space left on device" while ComfyUI's PyTorch layer (`[comfyui 4/13]`, ROCm
7.14's `rocm-sdk-device-*` wheels for every GPU) and the trainer's (its torch-constraints.txt step) were built at
the same time; the updater put the
code and tags back, nothing was stopped. Neither Dockerfile had changed since 0.77.0/0.75.0, so Docker's build cache
for them was gone - why is not known: `sudo docker system df` was asked for and has not come yet (a full or nearly
full disk since 2026-11-05 and BuildKit's own cache cleanup is a guess, not a finding). After the failure `df` said
617G, 608G used, 2.5G free; `vgs`: VFree 0. He grew the VM's disk in Proxmox to 730G and in the VM `growpart /dev/sda
3`, `pvresize`, `lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv`: the root filesystem is 726.95 GiB, about 100 GB
free. `docker image ls` (Docker's new list: DISK USAGE and CONTENT SIZE columns): comfyui 31.1 GB, llm 30.7, trainer
24.7, sandbox 5.86, speech 2.63, hub 1.31, searxng 0.4 - `:latest` and `:rollback` the same image for each, so nothing
old to delete. 0.83.1: `update.sh` builds only the services whose build context or compose `build:` section changed
since the running commit, or that have no image (DESIGN §12 "Which images an update builds"), and stops the build
below 6 GB free for the Hub ("The disk while building"). From 0.80.2 that is hub and sandbox; llm, comfyui, speech and
trainer are kept - the update should say "Building: hub, sandbox" and "Unchanged since 0.80.2, kept as they are:
llm, comfyui, speech, trainer". Rehearsed here with the real git history and `docker compose config` (6fa1544 ->
HEAD); not yet on the VM. Ask for `docker system df` and `docker version` when the cause matters again: if the cache
keeps vanishing, every Dockerfile change rebuilds its image from scratch.

**0.83.0 (2026-11-25, same chat, 10:28): Forgejo at git.slq.dk, and its users from Settings - pushed, not yet
installed.** Søren, with the README of his Forgejo kit (made in the other claude.ai project): "SLQ hub's
git-integration skal skifte fra GitHub til Forgejo på https://git.slq.dk. ... Ny bruger-oprettelse sker via
admin-API'et (POST /api/v1/admin/users)." Read as: the switch is 0.82.0's settings (Forgejo, `https://git.slq.dk`, a
token), and new is making Forgejo users from the Hub, with an admin token of its own that the assistant never gets.
Built: `git.admin_token` and **Users on Forgejo** under Settings → Assistant → Git server - the list, Add a user (the
Hub makes the password, shown once, changed at the first login), Block / Allow login; an administrator is not
blocked from there, and deleting is left to Forgejo (DESIGN §6 "Users on Forgejo"). To try: update; on git.slq.dk two
tokens - for the assistant, as the account it works as, Specific repositories with repository Read and write and user
Read; for Settings, as the administrator, admin Read and write; in the Hub, Git server: Forgejo,
`https://git.slq.dk`, both tokens, Check it; add a test user and log in as them. The Hub's VM must resolve
git.slq.dk to the proxy on the LAN (an AdGuard Home rewrite, or NAT loopback on the router):
`curl -sI https://git.slq.dk/api/v1/version` on the VM tells. Nothing here has met a real Forgejo: git.slq.dk was not
reached from where this was built (the request waited for his approval while he was away).

The paragraphs below were written at 0.82.0 and 0.81.0.

**0.82.0 (2026-11-25, same chat): the git server is GitHub or Forgejo - pushed, not yet installed.** At 08:05 Søren
said: "Vi laver noget andet i stedet for github.. Jeg har et andet project her i claude til at sætte en Forgejo
container på min proxmox op... så skifter vi til den". Asked where SLQ-Game-Lobby lives then (Claude Code in the cloud
works only against GitHub), he chose **"Forgejo er master"**: the Hub pushes to Forgejo, Forgejo mirrors to GitHub,
which Claude Code then only reads. He sets Forgejo up in that other claude.ai project; its address is not known here.
Built: Settings → Assistant → **Git server** (GitHub | Forgejo, Forgejo's address, the token; DESIGN §6 "Git: GitHub
or Forgejo"). To try once Forgejo runs: install (`sudo bash /opt/slq-hub/update.sh`, the disk first); in Forgejo,
Settings → Applications → a token for the repositories the Hub may touch (repository Read and write, user Read); in
the Hub, Git server: Forgejo, the address as the VM reaches it, the token, Check it; then "Clone <owner>/SLQ-Game-Lobby
from Forgejo, ... on a new branch, run npm test and open a pull request". Worth telling him with the Forgejo setup:
a push mirror to GitHub with "sync when commits are pushed" keeps GitHub's main current, so the lobby's `lobby-update`
(which pulls from GitHub) can stay as it is - or it pulls from Forgejo with a read token; and a push mirror replaces
what is on GitHub, so nothing should be pushed there any more. Not verified: a real Forgejo.

The paragraph below was written at 0.81.0, before the switch; Settings → Assistant → GitHub there is Git server now,
and `GITHUB_TOKEN` in `.env` is no longer read.

**0.81.0 (2026-11-25): GitHub for the assistant, and Node.js 24 in the sandbox - pushed, not yet installed.** In the
claude.ai project chat of 2026-11-25 Søren asked about more MCP servers, wants the Hub to develop details in
SLQ-Game-Lobby (github.com/slqdk/SLQ-Game-Lobby, private, ~85,000 lines of JS, three.js, Node with no packages) and
said "Det kunne også være RIGTIG fedt hvis hub også kan skubbe til Git" - then "Ja gør det" to: clone, pull and push
to a branch with a pull request, never main, push asks first, and Node 24 in the sandbox. Built: `git_clone`,
`git_fetch`, `git_push` and the token in Settings → Assistant → GitHub (DESIGN §6 "Git and GitHub", §11). To try,
with him: install (`sudo bash /opt/slq-hub/update.sh` - the disk first: about 400 MB more of images); on github.com a
fine-grained token (Repository access: only SLQ-Game-Lobby; Permissions: Contents and Pull requests, Read and write);
save it, press Check it (it should name slqdk/SLQ-Game-Lobby); then in a project chat "Clone slqdk/SLQ-Game-Lobby,
change <a detail> on a new branch, run npm test and open a pull request". Not verified: anything against the real
GitHub, the read-only `/hub-git` mount, the Node 24 layers in the real image. Told him in that chat, not built (his
choice): GitHub's own MCP server (`https://api.githubcopilot.com/mcp/`, headers `Authorization: Bearer <token>` and
`X-MCP-Tools`) works in the MCP tab without code, but a commit through it carries whole files through the model
(the game's hunt.js alone is ~330 KB); Context7 (`https://mcp.context7.com/mcp`) for current library docs; the game
repo has no short AGENTS.md, and its HANDOFF.md is ~790 KB (about 200k tokens, three times the 64K context) - the
Hub has to grep it, never read it whole.

**The Hub was down from 13:03 to about 13:28 on 2026-11-05: the VM's disk was full, and nearly still is.** `df`: 617 G, 589
used, 0 available (28 G was ext4's reserve for root). `docker system df`: images 99.56 GB (3.6 reclaimable), build cache 106.1 GB (10.7 reclaimable, the
rest shared with images). The update to 0.80.4 built and backed up as root, then neither 0.80.4 nor 0.80.2 could open
hub.db as uid 1000 ("disk I/O error" at `PRAGMA journal_mode=WAL`); the data was restored, the backup is
2026-11-05_130245_0.80.2. `sudo tune2fs -m 1 /dev/mapper/ubuntu--vg-ubuntu--lv` (nothing deleted) gave 21 GB, and the Hub
came back by itself on 0.80.2, healthy. NOT `docker builder prune -af`: it frees 10.7 GB and could force a rebuild of
every image (up to 100 GB). Still open: what `du` says took the disk, and what to delete with him - 21 GB is thin (one
picture model is 9 GB or more, a training several).

**Chat 299 ran on 0.80.2 at 14:06, after the outage**: the update had not gone in, so it shows neither the negative
prompt (0.80.3) nor the hand count (0.80.4, no "hand count" step). Gemma 4's prompt followed the task; all three tries
came out sitting and in shorts, with Strength still ×1.1, and the kept one with a third hand, which Gemma 4 called this time.
**One thing is not to be worked on.** The task "Selfpleasure photi" asks for a naked, sexual picture of Laura, and Søren
said of chat 299 "The instructions are not followed". Claude told him it will not tune the Hub, the prompts or the
models for a sexually explicit picture, of a fictional adult as well. That should have been said at chat 298; it was
said at chat 299. `POST_NEGATIVE` stays, and a task that asks for nudity does not lift it. The check and the hand count
are general, and are to be tried on her ordinary tasks, not on this one.

The chat of 2026-10-31 to 2026-11-04 built 0.75.0-0.79.1, the one of 2026-11-04/05 0.80.0-0.80.6; each version's
paragraph under "State" says what and why. On VM 222 the Hub ran 0.80.2 at 11:49 on 2026-11-05 and he called its bed
picture "much better"; **0.80.3-0.80.6 are pushed, not yet installed** (`sudo bash /opt/slq-hub/update.sh`, the disk first). How Søren works: Danish or English, short technical answers; he
sends screenshots, chat exports (⋯ → Export for troubleshooting) and now ComfyUI's log (Settings → System → Logs →
ComfyUI → Download) - ask for those before theorising.

Waiting for his result on the card, newest first:
1. **0.80.4, 0.80.6** - the hand count (item 100): a third hand thrown away, "hand count" steps in the export.
   **0.80.3** - nothing showing through her top in a task's picture (item 100), on klein 9B base.
   **0.80.2** - seen 11:49: bare legs and a new pose in the bed picture, "Much better". No export of it has reached here.
2. **0.80.1** - the check on Laura's hands (item 100). Check pictures is on since that morning; 0.80.1 got chat 292 its
   post. Chat 298's export has the raw `answer`s: five digits on two right hands, and two hands counted where there are three.
3. **Her Strength** was still ×1.1 at 09:04 (0.5-0.8 was asked of him); not known for 10:52.
4. **0.79.0** - a task's own LoRAs (item 99). He put amateur_selfie at ×1.4 on that task; 0.6-1.0 was suggested.
5. **Settings → Images is on FLUX.2 [klein] 9B base** since his test (68-86 s a picture on the card). It was
   suggested he go back to 9B (U) now that the check exists; his choice. Chat 288's cleanest hands were 9B (U)'s
   (one picture, ×0.5, 30 steps).
6. **0.76.x** - Laura's Instagram (item 96): the Meta app, its Unified-login configuration and the Hub's fields were
   set up with him (App ID 1093705243490654, Configuration ID 1816854056024329); whether the connect went through
   and a post was published is not known here.

Seen working on the card on 2026-11-05 (chat 292): 0.79.1 - the runs since hand in at the first post_draft; Check pictures
on, 1280x1600 pictures in about 100-120 s each, Gemma 4 31B's hand boxes right in all three tries.
Seen working on the card on 2026-11-04: the video decode retry (0.76.3; Lørdag aften's clip decoded in 256-px tiles in
79 s), ComfyUI's log with "stopped by SIGTERM" at each update (0.77.0, item 97 mostly done), Gemma 4 31B at context
32768 after it would not load at 256K (its global layers' KV cache).

Offered, not asked for - do not build unasked: a boomerang loop for clips under Instagram's 3 s; ComfyUI's lines in
a chat's troubleshooting export; a picture model of a persona's own (only if base proves better for her); LoRA
training on Qwen-Image or Z-Image (the pinned ai-toolkit lists both; disk first); a colour-grade filter after the
picture (if "filter" meant that rather than a LoRA); finding where the VM's disk went (17 GB free before klein base's
8.9 GB); faulthandler on SIGUSR1 for item 56's hang; repairing a hand in place (item 100: only if the crops show the check
finds them and fingers still come out wrong). Decided: no Facebook posting (he cancelled it); TikTok by hand.

Known flake: tests/test_training.py::test_the_trainer_stops_a_job fails now and then in a full run and passes alone.

## State (0.100.0, 2026-11-26)

Everything in the design is built: the install path, the Hub core (scheduler,
llama-server supervisor, the Ollama/OpenAI/Anthropic APIs), the agent harness
with all its tools, projects (their folders clones of git repositories since 0.84.0; SLQ Sync until 0.83.x),
images through ComfyUI, libraries
(multimodal RAG), MCP, cloud escalation, the web UI (responsive, PWA) and the
command line self-test. Since 0.8.0 there is also a chat page for phones
(`/chat`) on the model API, for the rest of the household. A chat that behaves
strangely can be exported from its ⋯ menu ("Export for troubleshooting": a ZIP
with messages, runs, live events, the next turn's context, the queue and the
model server's log, since 0.10.0 what each model step was sent and the system
prompts used, and since 0.13.5 the files its turns made) - ask for that first.
A small model that gets stuck hands the turn over to a stronger one on the
server (Settings → Assistant). A key can be set to work away from home, so the
phone page works at `https://hub.slq.dk/chat`. Since 0.11.0 the owner can add
**people** (Settings → People): the same chat with their own login, at home or
also away, with their chats kept in their own browser - the Hub answers each
message in a temporary folder and keeps nothing of it (DESIGN §6 "People's
chats", §11). Code for people runs only where the sandbox has Landlock. Since
0.13.0 the assistant makes **sound** (DESIGN §8 "Sound"): speech on the CPU in
a new `speech` container (Røst v3 for Danish, Chatterbox Multilingual V3 for
23 languages), so the chat model stays on the card; music (ACE-Step 1.5) and
sound effects (Stable Audio 3) on the card through ComfyUI and the queue. No
sound model is downloaded by default (Settings → Models → Sound, music and
speech). On VM 222 the speech container runs Røst v3, Røst v3 Turbo and
Chatterbox. Søren's two listening tests (below): Røst v3 Turbo at full weights
sounds best - about 4x slower than real time - and 8-bit weights said wrong
words even in the MLP layers only, so 0.13.4 removed the speed setting (full
weights only) and puts Røst v3 Turbo first for Danish. Chatterbox speaks
Danish with an English accent: other languages only. Music and sound effects
first ran on the card in chat 15 (10 s each, below); the assistant mixed a
separately made "solo" over a band, so 0.13.5 tells it that one music call
makes the whole piece. Since 0.15.0 the **internet can ask first** (Settings
→ Assistant → Web → Internet for the assistant; DESIGN §6): web search, each
site and code that goes online wait for Allow once / Always / Deny in the
chat, and other code runs without TCP connections (Landlock). `web_fetch`
connects to the address it checked (no DNS rebinding), and the model
containers (llm, comfyui, speech) sit on their own `inner` network that the
VM's firewall keeps from reaching anything outside it (DESIGN §2). After the
0.15.0 update, run `sudo bash /opt/slq-hub/update.sh firewall` once (the old
updater does the update and does not know the new rules). 0.15.0 also fixes an
older bug found by its review: a hand-over in a person's chat gave the
stronger model the owner's system prompt, memory index included. Since
0.15.1 the sandbox has the **.NET 10 SDK** (C#; DESIGN §6 "C# in the
sandbox"): build output goes to `.hub/dotnet`. Since 0.16.0 Windows Forms/WPF
build offline (the Windows packs are in the image) and the assistant **sees
Windows programs** with `windows_app`: Wine on a virtual screen in the
sandbox, screenshots, clicks by position or by text, typing (DESIGN §6
"Windows programs on a virtual screen"). 0.16.0 also brings "Allow in this
chat" for every question, the card given up while a question waits (DESIGN
§3), HTML/React artifacts that load nothing from the web while the internet
asks first, an updater that lets its new version finish the update (DESIGN
§12), and fixes for Add from Hugging Face (MTP/noMTP twins with the same
name, a vision file not named mmproj, a parameter count from an MTP head).
0.16.1 fixes typing into Windows programs, found while checking 0.16.0's
typing under real Wine 9.0 before it reached the VM: typing through X lost
the first key, turned Æ Ø Å into U+FFFD (WPF: every letter) and scrambled
text for a busy program. HubKeys, a small Windows helper built into the Wine
prefix, now types with `SendInput`, behind a barrier that keeps a text from
overtaking an earlier click (DESIGN §6 "Typing"); the self-test's "windows
programs" line types "Søren: ÆØÅ æøå" and passes only if it arrives exactly.
0.16.2 fixes what broke chat 21 (below): a `write_file` the end of the context
cut off made llama-server refuse the next request, and so the chat. Such a
call is now explained to the model, a cut-off `write_file` keeps what it had
written, arguments that are not valid JSON never go back to the model server
(chat 21 can go on), `write_file` can append, and the system prompt says to
write long files in parts (DESIGN §6 "Cut-off calls"). 0.17.0 lets the owner
order the chat and picture models (Settings → Models, arrows); the chat's
menus and the phone page follow it (DESIGN §4 "Order"). 0.18.0 brings
**voices and remakes** (DESIGN §8 "Voices and remakes"): `music_generate`
takes a reference clip whose sound the song takes on, `music_remake`
re-performs a song with the sound of a prompt and/or a clip (a live recording's
audience and room), `audio_separate` gives vocals and accompaniment (Mel-Band
RoFormer), and `voice_convert` puts the voice of a 5-30 s clip on speech or
singing (Seed-VC; with music the vocals are separated, converted and mixed
back) - through four nodes of the Hub's own in the ComfyUI image
(`services/comfyui/nodes/slq_audio`). Two new catalog entries, not downloaded
by default. All of it ran here only on a CPU ComfyUI with random weights:
nobody has heard it yet (items 45-48). 0.19.0 brings **video** (DESIGN §8
"Video"): `video_generate` makes an MP4 from a description, from a picture,
or from a first to a last picture, with Wan 2.2 through ComfyUI's own nodes
and the queue - the 5B (both, 720p, 24 fps) or the 14B pair (picture or
description, 480p, 16 fps, 4-step LoRAs or full quality). Three catalog
entries under Settings → Models → Video models, none downloaded by default,
and Settings → Assistant → Video to choose. The graphs ran here only on a CPU
ComfyUI with stand-ins: nobody has seen a real video from it yet (items
49-51). The Hugging Face dialog now says when a search matches a model in the
Hub's own list (Søren searched "Seed-VC" there). 0.20.0 adds **Help**
(DESIGN §10 "Help"): every kind of request, by section, with examples that
Try puts in a new chat, and for each whether it works on this Hub now and
what is missing; 0.20.1 makes the chosen section (and the chosen tab in
Settings) easy to see on a phone. Chat 24 (below) was the first remake heard:
it did not sound like the song at all, and measured it had another key and
tempo - so 0.20.2 gives a remake without a clip the song's own sound, starts
it from the recording (keep 0.5), checks the song's codes on the card and
says what it found, and tells the assistant how to make the same recording
sound live with effects (item 52). The VM runs 0.20.2 (chat 21's export of
2026-10-25 says so). 0.21.0 adds **Tests** (Settings → Tests, DESIGN §12
"Tests"): 24 hard cases in every area, each run as a real chat through the
agent, the queue (background priority) and the sandbox, checked by the Hub
(the answer) and in the sandbox (what the turn made: files, pictures, sound,
video, hidden tests on its code), with an export for a closer look - the way
to measure the assistant on the card instead of asking chat by chat (items
53-54). It also stops a `write_file` without `append` from replacing a file
the turn is writing in parts: chat 21's last turn did that twice, spent 12 of
its 60 steps rebuilding the game and stopped at the step limit unfinished
(below). 0.22.0 marks such an answer "Not finished" (step limit or Stop) in
its files card or on its own, with Continue, which tells the model why it
stopped and goes on (DESIGN §6 "Not finished, and Continue"). The first test
run on the card (0.21.0, below) passed every case before video; the video ran
out of memory while decoding, four times after 10-13 minutes each, then ComfyUI
held the card and every chat model load after it failed - the last seven
cases with it. 0.22.1 decodes video in tiles, clears the card before a chat
model loads (and loads it once more when it did not fit), cancels in ComfyUI
a job the Hub gives up on, waits for a busy ComfyUI instead of failing, does
not hand a turn over for a failure of the card, and runs the video cases last
(DESIGN §3, §6, §8, §12; item 56). The second run (0.22.1, Qwen3.8 27B,
below) had no errors: 19 passed, 3 in part, 2 failed - the video from a
description came out right in tiles, but the one from a picture came out as
flat colours after a 14B job the Hub had given up on (item 57). 0.22.2 follows
a job by asking when ComfyUI's websocket closes (no more keepalive pings; a
job ComfyUI no longer has ends at once), gives edits and cut-outs back at the
original's size, and makes the checks judge results rather than the way to
them (DESIGN §3, §7, §12). ComfyUI's log of that run shows the 14B job going
on for almost five minutes after the Hub gave it up, loading its second
expert with both staged in RAM (item 51); 0.22.3 keeps the video model to
Settings → Assistant → Video unless the user names one. 0.23.0 brings
**skills** (DESIGN §6 "Skills"): everyone makes skills with the assistant from
their own files (PDF, Word, Excel, PowerPoint) - the built-in skill maker
writes the skill in Claude's format and shows a card with **Add skill** -,
imports them from Claude and downloads them for Claude, keeps them private or
shares them with the family, and chooses them per chat (the Skills button by
the message box, or "/" and a name). A Skills page sits in the sidebar by
Projects; Settings → Skills is gone. A chat now uses only the skills chosen
for it and its project - before, the owner's switched-on skills were offered
in every chat (item 58). 0.24.0 shows **what the card's work costs** (DESIGN
§3 "Energy and cost"): the card's own power reading (`power1_average`, read
by the supervisor; 337 W on VM 222 while it built code), split between the
jobs on the card, at a fixed price (3.00 kr per kWh, Settings → Usage) -
under each answer, in a chat's ⋯ menu, on a project's page and per chat
there, and in Settings → Usage per person, for the owner, per app key, for
the tests and for the card while idle, with tokens read and written and the
time on the card, per day (a limit for the children can build on it). Not
the PC at the socket: a "rest of the PC" setting in watts adds that if known
(item 59). 0.24.1 makes the queue dialog's running and waiting times count up
(they stayed at the queue's last change: "running 0 ms" in Søren's screenshot
of a working turn). 0.25.0 adds **Wan 2.2 5B Turbo** (DESIGN §8 "Video"): the
5B in 4 steps at cfg 1 through a 332 MB LoRA on its own files - 4 model
passes instead of 40 for a clip that took 15.5 minutes - as the default video
model once downloaded, with "the best quality" handing a clip to the 5B's 20
steps (item 60). 0.26.0 makes **`update.sh` wait until nobody uses the Hub**
(DESIGN §12 "Waiting for a free Hub"): it builds while the Hub serves, asks
the Hub what is going on and stops it only after a quiet minute; the waiting
and installing run in a session of their own while the terminal shows them,
so Ctrl+C or a closed window cannot cut an update off (`update.sh cancel`
stops one that still builds or waits).
It also **counts tokens as the model server does** (DESIGN §6 "The real
token count"): chat 74's hex dumps cost 1.38 tokens for each one the
estimate counted, so it was never condensed, its answer was cut at the end
of the context and the next request was refused. And the **context per
chat** is a setting beside the context (Settings → Models → Settings; DESIGN
§4): chat 74 ran with Søren's 128,000 and still had the card's 65,536 per
chat (items 61-63). The VM runs 0.26.0 (Søren's screenshots, 2026-10-25
18:17: the new Context per chat field, and "trained for up to 262,144" read
from the real GGUF header). 0.27.0 is about **long chats** (DESIGN §6 "A lean
context", "chat_history", "Continue in a new chat"): condensing writes
structured notes that replace the old ones and that the user can read and
correct (the ⋯ menu, Notes); older turns' tool output is kept short and a
long turn's old results are cleared at half the context; the assistant can
search the whole chat (`chat_history`), also in people's chats; Continue in a
new chat starts a fresh chat from notes, with the same files and settings,
offered under a long chat's last answer; and the main agent is told to give
big reads to a subagent. It also adds **Delete files** for downloaded
built-in models (DESIGN §4; Søren's disk had 28 GB free of 518, and the two
14B video models take 62 GB) and closes two older holes an independent review
found: links planted in the workspace by code in the sandbox were followed by
the Hub (the skills cleanup could empty `/data`; a chat folder turned into a
link let read_file reach the Hub's settings) - DESIGN §11 (items 64-65). 0.27.1 follows chat 76 (below): a remake
"rock instead of pop, the voices as they are" sounded like the original at
keep 0.75-0.85 and lost its rhythm at 0.45-0.5 (measured); the remake tool
now says so, and how to keep the vocals and change only the band (stems, a
remake of the accompaniment, the vocals mixed back) - item 66. 0.28.0 follows
Søren's try of that (chat 76 again, below): the new band was exactly in time,
but the model's own mix put the vocals 11 dB under it and the band had
changed little. `music_remake` now keeps the song's own vocals in one call
(`vocals: "original"`: separation, a remake of the band only, the vocals
added back at their level, the band saved too), every remake measures
whether it kept the song's tempo, key and beat (`SLQBeatCheck`, a new node in
the ComfyUI image), and keep defaults to 0.6 - item 67. 0.28.1: Settings → Assistant →
Video named Wan 2.2 14B picture to video for first-to-last videos after Søren
had deleted it; the help text and the video tool's description now follow
what is downloaded (no first-to-last video without the 14B picture to video). 0.28.2: live thinking (Søren's phone, chat 78: "the text is spooling backwards
when the screen is full") showed the last 1500 characters from their start in
a 340-px box, so the front was cut off token by token and the newest text was
below the box; it now follows the end like a terminal (`ThinkingText`, whole
lines, the box pinned to its end until the reader scrolls up). The dev server's
fake model now streams for real (`StreamingASGITransport`), so this can be
watched there ("long thinking"). 0.28.3: on a phone the "Working with ..." line's name
and figures wrapped side by side, and 28 px of room sat above the composer;
the figures now go under the name below 860 px, and the room is 10 px
(Chromium, 11 checks at 360, 412 and 1440 px). 0.28.4 follows chat 78 (the first
Continue in a new chat on the VM, below): the request hovered at the 75%
budget and the Hub trimmed a little at every step, which a hybrid model
(Qwen3.8 27B) pays for by reading almost everything again; older steps'
thinking is now cleared with old tool output, cuts go down to 60%, a cut
stays as it is, tiny condensing is skipped, and the notes give paths and
mark guesses - item 68. 0.29.0 answers Søren's "what is missing compared with
your own way of working?" and his chat 79 (below). The assistant **sees web
pages and games** with `web_app` (DESIGN §6 "Web pages in a browser"):
Chromium's headless shell with Playwright in the sandbox image, the page's
folder served at `http://page.local/` (its own `fetch()`es work, offline
too), clicks, keys held as in a game, JavaScript evaluated, and back come
screenshots, the console, errors with file and line, failed requests - for
artifacts too, run as the side panel runs them. The base prompt gets four
working rules (documentation and existing tools first, a notes file in long
work, check it the way the user will use it, say what was not checked). The
files card has **Download all** (one ZIP) and Files a ZIP button for the whole
folder (DESIGN §7). Opening the first artifact this way showed that **every
React artifact failed to compile** in the panel (the bundled Babel 8 dropped
two options the panel passed) - fixed. And the file tools refuse text with the
Hub's own "[shortened by N characters]" marks in it, which a 9B model had
copied into chat 79's index.html. An independent review (two passes) found
ten problems in the first cut - among them a race that could have put the
Hub's database in a ZIP, and pageshot hanging on a page that never finishes -
all fixed and tested. Item 69 lists what only the VM can show.
0.30.0 does items 5 and 6 of that list. A **thinking budget**: one step
thinks at most Settings → Assistant's "Most thinking in one step" (8,000
tokens to begin with), then the Hub ends the thinking through llama-server's
control route and the model acts on what it has; **Stop thinking** beside the
live thinking does the same at once (DESIGN §6 "A thinking budget, and Stop
thinking"). The Hub counts the budget itself: the server's own budget,
measured, forces its message into an answer that contains `<think>`. And an
**independent review**: a turn that made or changed code, pages or documents
(files or artifacts) is checked before it ends by another model - the
hand-over model by default - in a fresh context, with tools that only look,
run and open; with problems the model that did the work gets the report,
fenced as the reviewer's words, and goes on - once a turn, with at least 12
more steps (DESIGN §6 "An independent review"). Two code reviews by a
separate agent found ten problems each - among them condensing that took the
review for the user's latest message, test runs reviewed by another model,
the server's budget re-arming inside answers, and the loop guard refusing
the fix's re-reading of what it had read before - all fixed and tested.
Item 70 lists what only the VM can show.
0.30.1 comes from Søren's two Settings → Tests runs (below): the cut-out case
judged the newest picture, and Qwen3.8 27B's newest was a preview of its
correct cut-out on a chessboard; it now judges the newest picture with
transparency at the original size.
0.30.2 comes from Søren's chat 126 (the TURBO model on the game, below): no
review after an answer to what the user wrote while the turn worked (his
"kan du holde en pause?"), and the notes of Continue in a new chat give paths
relative to the folder, only files that exist.
0.31.0 does what Søren asked after chat 126 went 54 steps without a notes
file: the Hub writes the chat's notes into **NOTES.md** in the folder
(condensing, Continue in a new chat, corrected notes) unless the user or the
assistant keeps that file, reminds the model to write it after 15 steps of
work, and points the system prompt at it; and a chat outside a project can be
**moved into a project** from its ⋯ menu - its files merged into the
project's folder without overwriting anything (DESIGN §6 "NOTES.md", §7 "Move
to a project"). Item 71 lists what only the VM can show.
0.32.0 makes the independent review end with a report every time: chat
126's reviewer used all 24 steps in 33 minutes and gave none. It has a time
limit now too (Settings → Assistant → "Time for the check", 15 minutes),
is told near its end - 3 steps before its 24, or at 80 % of its time - to
stop checking and report, and its last step has no tools; its prompt keeps
it on what the turn made and the request rather than redoing the work, and
NOTES.md is no longer reviewed (DESIGN §6 "A review always ends with a
report"). The export lists what the reviewer did. From Søren's chat 128:
`bash` no longer runs a command with the Hub's "[shortened by ...]" mark in
it (DESIGN §6, 0.29.0's note), and his question whether three failed calls
in a row is too few before a hand-over is answered in DESIGN §6
"Hand-over" (it stays three). A code review by a separate agent found four
defects, fixed. Item 72 lists what only the VM can show.
0.32.1 comes from Søren: after an edit, "change it" again without the
picture attached edited his original once more. In a chat outside a project
an edit was shown but not saved, and its result named no file - the
attachment was the only picture the model could name. Made and edited
pictures are now saved in plain chats too (`images/...`, under the answer)
and the result says a further change starts from that file; `image_edit`'s
text says so, and to put the scene first when combining (DESIGN §8
"Outputs"). Item 73.
0.33.0 does three things Søren asked for on the same day: the Files panel
shows when each file changed and can sort the newest first (DESIGN §7); the
base prompt has a fifth rule, keeping the folder in order (folders by
purpose, the user's files left where they are, scratch files in `.hub/tmp/`,
DESIGN §6 "How it works"); and a local hand-over becomes the chat's model, so
the next message does not switch the card back to the model that got stuck
(DESIGN §6 "Hand-over"). Item 74.
0.34.0, from Søren's look at CM98's page: the project's total left out a chat
moved into it (2.04 kr for the project, 2.72 kr for that one chat) - a moved
chat now takes its usage rows along, and chats moved before are settled once
at start (DESIGN §3 "Counting it"); each chat on the project's page shows its
answers, models, time, energy, tokens and how its last turn ended (§3 "Where
it shows"); and the folder rule names `docs/` for documentation. Item 75.
0.35.0, from chat 135 (CM98 "exactly like the original", three screenshots):
`web_app` compares the page with a picture of the original - how much matches,
where it differs most with the colours on each side, and the two side by side
with the differences in red - whole or one part (`compare_area`), and the base
prompt has a sixth rule: the user's picture is the reference (never an
image_generate one), measure it in one script, build at its size, compare, and
leave the logic alone when the task is the look (DESIGN §6 "Web pages in a
browser", "How it works"). Søren got a measured kit for CM98 outside the repo.
Item 76.
0.35.1, from chat 136: the sixth rule goes on - a reference already in the
folder is used as it is and the result is not left below it. Item 76.
0.35.2, from chat 138: `web_app`'s comparison opens its result (clearing kept
only the start), and an attachment saved under another name because an older
file had its name says so to the model (`context.renamed`). Item 76.
0.36.0, for TwinCAT (Søren, chat 139: skills for TwinCAT 3 and Motion, and a way
to have the work verified): two generic MCP additions. A tool argument with
`"format": "slq-hub-file"` names files in the working folder; the Hub reads
them (inside the folder - a link only when it stays inside; each file once,
at most 1,000 files, 20 MB a file, 50 MB a call) and sends them in
`params._meta["slq-hub/files"]`, so a server on another machine gets the code
without the model copying it into the call; a server that asks first lists the
files on its approval card. And the independent review may use the tools that
say they only look (`readOnlyHint`) of trusted servers the owner lets it use
(the server's new switch, off by default): a build on the user's PC is how PLC
code gets checked (DESIGN §6 "MCP tools and the working folder", "An
independent review"). An independent review of the first version found that
such tools were refused when repeated (a build after a file changed on the PC
would have been refused), that every trusted read-only tool reached the review
(a memory server's too) and that the docs promised "no links": fixed before
the release. Nothing TwinCAT-specific is in the repo: the skills (twincat3-plc
with its checker and file tools, twincat3-motion) and the TwinCAT build server
(an MCP server for the Windows PC with XAE 4026) were delivered to Søren outside
it. Item 77.
0.37.0, from Søren the same morning ("how can I ask the assistant to give the
job to the cloud?" - only the model could, by `escalate`, and from Fable that
reached Qwen3.8 Standard first): **Continue in the cloud** under the last answer
and the **cloud model in the chat's model menu**, both where a hand-over to the
cloud is allowed. Such a turn never takes the card (DESIGN §6 "The cloud from a
turn's start"). Item 78.
0.38.0, from Søren's evening messages: **Effort - Quick / Think / Extra**
replaces the thinking chip, the two thinking switches and the review switch
(Extra is the only level with the review; Think has half the thinking
budget); chat 145 (79 minutes over two turns, 26 of them in reviews, two
single steps of 6 minutes thinking at the budget) was the measurement. A
person's video that failed to reach her phone is no longer deleted on the
Hub before it arrives, and files up to 100 MB reach a person's device. Item
79.
0.39.0: the optional **Windows container** (dockur/windows, profile
`windows`) on the sandbox's network and firewall rules, for the TwinCAT build
server on the Hub's own VM - Søren wants everything on the Ubuntu VM. VM 222
got +100 GB (617 GB, `ubuntu-lv` grown) and has `/dev/kvm` (CPU type host, 12
`svm`). Item 80. On 2026-10-28 Søren decided not to go on with the Windows VM:
the container stays behind its profile, off, and nothing on VM 222 uses it.
0.40.0, from Søren's look at project 4's Files (the assistant's `src/`,
`NOTES.md` and `FB_MC2_AxisControl/` beside his TwinCAT solution, and all of it
synced to his PC): a new project has a **synced folder** - named when it is
made, the name filled from the project's - that is the PC's folder, and
**hub/** beside it for the assistant's notes, working files, made media, the
attachments (`hub/attachments/`) and uploads to no folder; it never reaches the
PC. The mapping is Hub-side (`sync_routes.py`), so SLQSync.exe is unchanged;
older projects (no `sync_folder`, or ".") sync as a whole as before. Søren's
answers: uploads and attachments both to hub/, the name chosen at creation,
always on for new projects; no migration of project 4 - he makes a new
project. DESIGN §7 "The synced folder". Item 81.
0.41.0, Søren: "inddele skills i kategorier.. både private og delte" - he
will make many. A skill's owner puts it into a category (`.categories.json`
in the owner's folder of skills, beside `.shared.json`/`.disabled.json`), so a
shared skill shows in its owner's category for everyone; the Skills page, the
composer's Skills menu and a project's settings list by category (the Hub's
own under "SLQ Hub", the rest under "No category"), the page with a search,
folding and renaming a category for all one's skills in it. Seen in a browser
here (dev server); not yet on the VM.
0.42.0, from Søren's phone screenshot of chat 158 (rows of "bash curl -s
https://www.linkedin.co..."): a finished step's row shows what came of it
(`toolOutcome` in `lib/turns.ts`, from the stored result: bash's last line of
output or why it failed, a fetch's page and size, a search's count, the file
tools' own first line), red when it failed; bash, web_app and windows_app take
an `about` the chat shows at the head of the row (`tools/base.py` ABOUT; bash
requires it, so llama-server's grammar should make Qwen write it - not seen on
the card yet). Old chats get the outcome line too; the about only where the
model gave one.
0.43.0, Søren: question cards "ligesom du har, men kun hvis der er
deciderede valgmuligheder", and fixed skills ("Billede med Juletema": a fixed
instruction plus questions with options, the user uploads a picture without
text). `ask_user` (tools/ask.py) waits on `Run.ask_questions` (30 minutes; a
message written meanwhile answers it: `Run.queue`); `/runs/{id}/answer` and
the device turn's `/answer`. A skill's ```questions block (skills.py
`parse_questions`, not inside another fence) is shown by the composer as a
card; answers travel as an `answers` block (context.py renders it for the
model; people's devices may send it). Seen in a browser on the dev server;
not on the VM - whether Qwen uses ask_user only for real options is the thing
to watch (export a chat where it asks too much or not at all).
0.44.0: a skill's `metadata.category` places it on import (`Skills._category_from`, only when its owner has not
placed it), and the composer's question card scrolls past 46% of the screen. Made with it, outside the repo: four
picture skills for Søren, in English as the app is (picture-animals/-christmas/-halloween/-easter, category
Pictures; the Danish billede-med-* drafts replaced): seven questions each,
image_edit with qwen-image-2.1 on an attached picture, else image_generate with the chat's model (not Chroma1-HD).
0.45.0, Søren: categories are folders, closed until their name is clicked (composer menu, Skills page, project
settings; `useFolders` in `lib/skills.ts`, remembered per browser), skills in none first; his category "internal" is
listed last and opens on three clicks within 1.5 s of each other, never remembered. Seen on the dev server.
0.45.1, Søren: the Skills menu closes as soon as a skill is picked.
0.46.0, Søren on a working chat ("Det giver ikke super meget mening.. og den røde kommer jævnligt. Og der står
altid 0ms"): runs of thinking and calls fold into one closed block (Turn.tsx `units()`/`WorkBlock`, `workSummary` in
turns.ts) that names what the steps did, red only when the last step failed; while the turn works, the step under
way stays outside it - the thinking (with Stop thinking), or the running call headed by `thoughtGist` of the thought
before it (its last sentence of intent, "Let me ...", else its first). A finished thought is headed by its gist.
Times under 1 s are hidden: file tools take ~1 ms and `round(..., 2)` made it 0.0 - the "0 ms". edit_file
(tools/files.py): read_file's line numbers are taken out of old_string (and new_string); else a line-wise match
with whitespace ignored, used only where it is the one place, with new_string re-indented through the table of
old's indentations to the file's (`_fit_indent`; `_step` converts deeper levels, e.g. four spaces to a tab); else
the error shows the most similar lines (`_closest`, difflib, 0.6 at least). A CRLF file stays CRLF (`read_text`
had translated it, and every edit wrote it back with LF). Seen on the dev server (scenario "work steps", phone
width). NOT seen: why Søren's edits failed - the screenshot did not show the calls (item 82).
0.47.0, Søren: "internal mappen skal ALTID kun være tilgænglig for admin". In skills.py: the owner's skills in a
category named internal (`is_internal`, any case) are left out of a person's `visible()` and refused by `may_see()`
- so the list, the skill's text, files and .zip, the skill tool and a device turn's chosen skills all lose them,
shared before or not. Into internal unshares (`set_category`, `rename_category`, a skill's own metadata category);
`set_shared` refuses while it is there; the entry says `admin_only` and `shared: false`, and the Skills page shows
"Only you - internal is never shared" without the switch. A person cannot name a category internal (400), and one
named so before 0.47.0 reads as no category. Tested here (unit and API, the phone side included); the admin's
Skills page seen on the dev server.
0.48.0: `Skills.install_all` - a .zip whose SKILL.md files lie in folders side by side (none inside another's
folder; `_skill_folders`) installs each of them; POST /hub/api/skills answers `refs`/`names` as well, and the Skills
page's toast names them. Made for the set of 18 skills Søren asked for ("Lav alle"), delivered as one zip. Tested
here (unit and API).
0.48.1, Søren's screenshot: SLQ Sync 2.65.0 against https://hub.slq.dk answered "401 sign in with a sync device
token" on whoami (Test and save) and on projects (Link) - while the Link dialog's project list (loaded with the saved
token when the settings window opened) showed project #7. The Hub refuses only when no bearer arrives or its token
is not in `sync_tokens` (removed from a project's Sync page; nothing else deletes one), so the cause was NOT seen.
`gate._sync_refusal` now names which (no token / not slqsync_ / unknown token, each under 64 characters for the
tray's window) and logs it with the address. Asked Søren to add the device again, and if that fails, to read the new
message after the update.
0.49.0, Søren: LoRAs for pictures, "LoRa is Admin only! also for using". `app/images/loras.py` keeps the list
(`data/loras.json`; files in `models/comfy/loras/hub/<id>.safetensors`, ComfyUI's `hub/<id>.safetensors`), reads a
file's header (must be a LoRA; `guess_base` from tensor names and metadata - img_mlp → Qwen-Image, lora_te1_ → SDXL,
noise_refiner → Z-Image, double/single blocks → FLUX.2 klein, which FLUX.1 LoRAs also look like) and resolves a
call's LoRAs for the model family actually used. `workflows.with_loras` puts LoraLoaderModelOnly (LoraLoader for SDXL
checkpoints, text encoders too) after the model's loader and rewires its users. Routes `/hub/api/loras` (owner only;
not in MEMBER_ROUTES). The chat setting `image_loras` (not a device setting) and the tools' `loras` parameter exist
only in the owner's turns. Tested here against the fake ComfyUI and on the dev server (Settings, the picture menu).
NOT seen on the card (item 83).
0.50.0, Søren: "Og så skal træningen også bygges ind" - LoRA training, admin only like the LoRAs. `app/training/`:
a run is `data/training/<id>/` (run.json, images/ with a caption .txt beside each JPEG - ai-toolkit's layout -
output/). Pictures are turned upright, at most 2048 px, refused under 256 px. Captions: the chat model when it can see
(through the queue, owner "training", one picture per call, thinking off; empty answers are counted and named) or
typed; the trigger word is put first. Training: the Hub fetches the base into Hugging Face's cache layout in
`models/hf` (the trainer is on `inner`, offline like the other model containers) - only what ai-toolkit reads,
checked in its source at b69b983 (2026-10-27): `flux-2-klein-base-4b.safetensors` from black-forest-labs/
FLUX.2-klein-base-4B (not its diffusers folders, which would double it), `ae.safetensors` from ai-toolkit/flux2_vae,
all of Qwen/Qwen3-4B (the text encoder, a class attribute in `flux2_klein_model.py`, not a config key). Then the
residency "train" (GpuBackend clears the card; nothing of ours loads) as a background job with `meta.cancel`, so
the queue's Stop works too. `services/trainer/traind.py` (stdlib HTTP on 7300) runs `python run.py
<dir>/config.json` and parses tqdm's bar for step, ETA and loss; a cancel is SIGINT, SIGTERM, SIGKILL, and the job
says "stopping" until ai-toolkit has exited - the Hub keeps the card until then. A job the trainer no longer knows
(it restarted) or a minute without an answer fails the run with the reason. After a Hub restart a leftover job is
told to stop first, then the Hub holds the card until the trainer is idle. The config keys were checked against the same commit (`diffusion_trainer`,
arch `flux2_klein_4b`, `cache_text_embeddings` so the 8 GB text encoder leaves the card, `timestep_type`
"weighted" as ai-toolkit's UI default for klein; no quantisation, AdamW - quanto and bitsandbytes are the least
sure on AMD). The image follows ai-toolkit's own AMD install (`manager/spec.py`: torch 2.13.0 / torchvision 0.28.0
/ torchaudio 2.11.0 from the rocm7.1 index, held by a constraint while its requirements go in) - not ComfyUI's
torch 2.14.1+rocm7.14. Checkpoints `<id>_000000250.safetensors` (the last `<id>.safetensors`) and samples
`samples/<time>__<step>_<n>.jpg`, as in BaseSDTrainProcess. Tested here against a fake trainer, traind against a
fake run.py, and the UI on the dev server (captions, start, progress, stop, Add as LoRA). NOT built or run on the
card (item 84).
0.50.1, Søren's screenshot: 12 pictures with captions, "The trainer is not running". My 0.50.0 note said "add the
profile, run update.sh" - but with nothing new to fetch the updater stopped at "Already up to date". Now
`start_new_services` (in that branch) builds and starts services in `compose config --services` that have no
container in `compose ps -a --services` (made folders first). Whether Compose takes COMPOSE_PROFILES from
`--env-file` for `config`/`build`/`up` without the service named is NOT verified on the VM (naming it -
`update.sh compose up -d --build trainer` - starts it either way). The updater's busy check names a training and
counts a base-model download.
0.51.0, Søren ("ja gør det" to a Duplicate button, after his first real run started: "Rikke", 35 pictures, the base
download showing 7.2 GiB - the klein-base single file is the same size as the distilled one's): `Training.duplicate`
copies a run's JPEGs and captions (not output/, not ai-toolkit's caches) into a new run with the same steps and rank,
named "<name> v2/v3...", with a new trigger word replacing the old one in the captions as a word (`loras.has_word`,
now also used by `set_captions` and `with_triggers`: the substring test found "lora" in "explorative"). Read in
ai-toolkit's dataloader_mixins.py: `images/_latent_cache/<stem>_<md5>.safetensors` is keyed by file name and crop,
not content (`_t_e_cache` hashes the caption), so `remove_image` and `add_images` drop a name's cache files - before,
a new picture under a removed one's name trained on the old latents. The editor closes while the Duplicate dialog
is open (one modal at a time; Escape closed both). Tested here and on the dev server.
0.51.1, the first real training ("Rikke", 35 pictures, rank 16) failed twice at the first sample: torch OOM in the
FLUX.2 VAE decoder (`toolkit/models/v2/vae/flux2_kl.py`), "Tried to allocate 4.50 GiB ... 23.98 GiB of which 4.01 GiB
is free ... 8.82 GiB allocated by PyTorch" - after "Free the GPU". Measured with a loop every 5 s on the VM (sysfs
`mem_info_vram_used` against each process's `/sys/class/kfd/kfd/proc/<pid>/vram_*`): only ComfyUI (0.1 GB) and
`run.py` on the card; while the text encoder loaded the card matched run.py (15.4 / 15.2 GB); then run.py fell to
3.4 GB but the card stayed at 15.5, and with the transformer back (8.8 GB) the card held 15.6 - about 6.7 GB in use
that no process accounted for, until run.py died (card 0.2 GB). So nothing else held the card (the Hub's clearing
logged nothing: the card was empty at the start); memory freed inside ai-toolkit was not given back. The image sets
`PYTORCH_HIP_ALLOC_CONF=expandable_segments:True` (my addition, not ai-toolkit's); with expandable segments PyTorch
maps and unmaps physical memory (HIP's VMM) - the likeliest place for it to stay mapped. `traind.toolkit_env` now
leaves it out (the Dockerfile line stays, so the built layers are reused; `TRAINER_ALLOC_CONF` sets one). NOT yet
known whether that was it: the next run with the same loop tells (the card should fall with run.py). If not: keep
the text encoder on the card (no `cache_text_embeddings`), or sample at 768 px.
0.52.0, measured on the card with 0.51.1 (the same loop): the card now follows run.py - 19.0 → 11.5 → 9.5 GB for
run.py with the card at 19.2 → 11.8 → 9.8 (ComfyUI 0.2) - so expandable segments WERE the cause. The baseline samples
were made and training started: "Step 1 of 1500 · 1 h 49 min left" (about 4.4 s a step; tqdm's first estimate),
loss 0.776, the card at about 12 GB while it trains. Also seen: the page showed "Step 35 of 35" while ai-toolkit
cached 35 pictures - traind took every tqdm bar for the training's. Now only the bar with the job's name counts
(ai-toolkit: `ToolkitProgressBar(desc=self.job.name)` in BaseSDTrainProcess); the caching and sampling bars are
dropped. Søren asked for the advice I had given in the chat to be in the interface ("ellers ka jeg ikke huske det"):
the training editor has "Which step?" and "Make it better" (a guide panel under the info line, `GuideText` in
`Training.tsx`) and a "?" at Steps and Rank - click, not hover, so they work on a phone. 0.52.1 (asked for after
"is it only the face?"): the picture mix and caption advice per kind (`PICTURES`, `CAPTIONS`, `PICTURE_HINT`), for a
person with a check against the café sample; the links further down scroll to the guide.
0.53.0, Søren's update on 2026-10-30 "hung" ten minutes at "Backing up the data..." - the backup was 10.3 GB
(normally under a minute). Measured on the VM: disk 617 GB, 478 used, 109 free; `/srv/slq-hub`: models 281 GB,
backups 23 GB, data 13 GB of which training 11 GB - three trainings overnight (rikke, rosanna, stine), output/
4.9 + 2.8 + 2.8 GB, pictures 100-206 MB each; Docker: images 132 GB (36 reclaimable), build cache 35 GB (all
reclaimable). Now `hub_update.BACKUP_EXCLUDE_RE` leaves out `training/<id>/output` and `training/<id>/images/_*`
(ai-toolkit's caches), and `restore_data` keeps `training/` (RESTORE_KEEP), extracting the backed-up pictures,
captions and run.json over it - a rollback never deletes checkpoints. `Training.free_space` (route `/free`, the
"Free <size>" button) deletes a run's *.safetensors, optimizer.pt and caches; the samples stay (without Add as
LoRA). optimizer.pt is deleted when a run ends. NOT measured: how much of each run's output was optimizer.pt and
how much checkpoints - `ls -lh` of one output folder would say.
0.53.1, Søren's screenshot of a 3000-step training (trigger "waterx55"): the portrait and café samples looked like
the person at 2250-3000, the watercolour showed her at 2250 and 2750 but a lake or field at 2500 and 3000, with
scribbled "signatures". Read as: the prompt "waterx55 as a watercolour painting" tips between two pictures (same
seed at every step), "water" in the trigger pulls towards water, the digits get written as text. `triggerWarning`
in Training.tsx (a short list of known words, and digits) warns in New training and Duplicate; "Which step?" has
a bullet on it. NOT tested: whether a letters-only trigger fixes the watercolour (a v2 would show it).
0.54.0, Søren: "can I get a slider when I choose it" - the chat setting `image_lora_strength` (id -> 0..2; at the
LoRA's own strength nothing is saved) and `LoraStrength` in Composer.tsx, saved on release; `tools.images._loras`
passes it on, a strength the call names wins. The slider row is at most the menu's narrowest width - the menu is
placed on the screen when it opens, and a wider row pushed it off a phone's edge. Also asked: downloading others'
LoRAs. `loras.flux_size` tells klein 4B (hidden 3072, 5 double / 20 single blocks), klein 9B (4096, 8 / 24) and
FLUX.1 (3072, 19 / 38) apart by block numbers and lora_A widths - sizes read in ai-toolkit's flux2/src/model.py;
a 9B LoRA is refused at upload, a FLUX.1-shaped one gets no family (the admin says - Chroma perhaps). NOT checked
against real downloaded LoRAs: their key names may differ (BFL's double_blocks, diffusers' transformer_blocks and
kohya's underscores are all matched).
0.55.0, Søren found "natural-beauty-slider-zit" on Civitai (Z-Image Turbo, strength 4 - the page itself could not
be fetched from here): a LoRA's `slider` flag (set on upload when "slider" is in its file name or metadata, or in
its settings) widens its strength to -10..10 (`loras.strength_range`); `resolve` clamps per LoRA, `_strength` takes
-10..10 from a chat and leaves the clamping to the LoRA; turning the flag off brings the strength into 0-2. The
tool's LoRA list tells the assistant a slider's range and direction. NOT seen on the card: a slider LoRA on Z-Image
Turbo (LoRAs on Z-Image are not verified either, item 83).
0.56.0, Søren adds RealVisXL V5.0 (its card: "Can produce sfw and nsfw images of decent quality") and wants LoRA
training on it. A run has a base: "flux2-klein-4b" or "sdxl" with `checkpoint`, `checkpoint_name` and
`checkpoint_path` (one of `Training.sdxl_checkpoints()`: installed comfy entries of family sdxl, their file under
models/comfy/checkpoints). `_sdxl_config`: ai-toolkit's arch "sdxl" on `/models/comfy/checkpoints/<path>` (the
trainer mounts that folder read-only; compose and FOLDERS), its own SDXL defaults from ui.tsx (no quantising, ddpm
scheduler and sampler, guidance 6, no timestep type), text encoders kept (small), LoRA saved fp16, samples with
RealVisXL's negative. ai-toolkit loads a single file with `StableDiffusionXLPipeline.from_single_file`, so the Hub
fetches only SDXL base's config files (.json/.txt/.model of stabilityai/stable-diffusion-xl-base-1.0) into the HF
cache. The LoRA is family sdxl. `loras.flux_size` now looks only at FLUX-shaped LoRAs (double/single blocks), so an
SDXL LoRA's transformer_blocks never read as klein 9B. The image-model lookup no longer repeats the repository's
name in the suggestion. NOT run on the card: SDXL training with ai-toolkit on ROCm, diffusers finding the configs
offline, ComfyUI loading ai-toolkit's SDXL LoRA (item 84).
0.57.0, Søren: the trigger word should be at hand when a LoRA is chosen. The composer's pending row shows each
LoRA on in the chat (name, trigger word, strength, a cross to turn it off); a click on the trigger word writes it
into the message at the caret (`insertWord`). The picture menu showed the note instead of the trigger word when a
LoRA had one (his trained LoRAs all have one) - now both.
0.57.1, Søren's LoRA upload through hub.slq.dk came back as Nginx Proxy Manager's own page, "413 Request Entity
Too Large" (openresty), shown raw as the error. The proxy refused it, not the Hub: INSTALL.md step 4 said
`client_max_body_size 600m` while the Hub takes a LoRA of up to 3 GB - now 3200m, plus `proxy_request_buffering off`
(an upload goes straight on instead of onto the proxy's disk first). `api.ts` turns an HTML error page into a
sentence (413: raise the limit or use the LAN address; 502-504: the Hub did not answer the proxy); the phone chat
says a 413 message is too large for the connection. NOT known: the file's size and what NPM's Advanced field holds
- only that its limit is below the file.
0.58.0, Søren: "kan jeg pause træningen og fortsætte?" - Stop is now a pause. ai-toolkit resumes by itself
(BaseSDTrainProcess at b69b983: the newest `<name>*.safetensors` in the output folder by ctime, its step from the
metadata's training_info, `optimizer.pt` when it is there, no baseline samples past step 1), so `Training.start(rid,
resume=True)` (POST `/runs/{rid}/continue`) leaves the folder as it is; Start over still empties it. ai-toolkit saves
nothing on SIGINT, so a pause loses the steps since the last checkpoint (at most 249). `optimizer.pt` is kept while a
run is cancelled or failed, deleted when one is done. A finished run goes on once Steps are raised: run.json
`trained` keeps the step of `<id>.safetensors`, which Continue renames to `<id>_<step:09d>.safetensors` (so it stays,
and is ai-toolkit's newest); `trained_rank` blocks Continue after a rank change (another rank cannot be loaded).
`resume_step` in the detail drives "Continue from step N". The fake trainer now resumes like ai-toolkit and writes
the last file only when done. Also `.modal-foot` wraps (on a phone the training editor's footer cut "Delete training"
off). Søren's report the same day: an SDXL training of a person (RealVisXL) runs on the card, past step 1000 - so
`from_single_file` found SDXL base's configs offline; its samples show the person in all three (klein's run had a
lake or a field in the watercolour), but less like her than klein at that point. NOT run on the card: Continue.
0.59.0, Søren: "det kunne være rart at man kan se OM en model bruger lora'en.. og også hvilken billedmodel" and
"man kan ikke skifte billedmodel midt i en chat... eller Lora"; he had not got a downloaded LoRA to work. His
screenshot of the call: `"model": "qwen-image-2.1", "loras": [{"id": "titcupv2-sdxl"...` in a chat set to
RealVisXL - the model wrote the model and the LoRA into its call itself (copying earlier calls), the call won over
the chat's menu, and the SDXL LoRA was left out on Qwen-Image (the assistant: "noted but not applied"). Now the
tools have no `model` or `loras` parameter: `_picture_model(ctx)` is the chat's, else the project's, else Settings';
`_loras(ctx)` the chat's ticked ones with its strengths; a call naming them anyway gets "was not used" in its
result. The description names only the chat's model (with its prompt hint) and which LoRAs are on, off, or on but
not fitting. `resolve` also returns what was used (name, strength, slider), and `display.made_with` puts "Made with
<model> · LoRA <name> ×1" and any "left out" note under each picture (Turn.tsx `MadeWithLines`). The picture menu
lists every LoRA: another family's greyed with the model it needs (or that none is downloaded, or no family set);
one that is on but does not fit is struck through above the message box ("not with ERNIE-Image Turbo"). Not on
the card: whether his SDXL LoRAs load in RealVisXL's graph (LoraLoader) - the next picture's line will say.
0.59.1, Søren after updating: "den vælger stadig qwen, i en helt ny chat", also with RealVisXL as Settings'
default. His screenshot: the call was image_edit with `images: [".hub/attachments/generated-hub_00217_.png"]` (a
picture he had put in the new chat), result "Edited image(s) ready with Qwen-Image 2.1 ... left out: it is for SDXL
models". Working as built: an edit needs an edit model, and RealVisXL only generates (`pipeline.edit` takes the
first installed edit model). `_made_with(pipe, item, ctx)` now adds `note` for an edit made by another family than
the chat's model ("RealVisXL V5.0 only makes new pictures from a description, so Qwen-Image 2.1 made this change"),
shown under the picture and in the result. Not built: SDXL img2img (an edit redrawn by RealVisXL with its LoRA from
a full description) - offered to Søren.
0.59.2 (WRONG, undone in 0.59.3), Søren's SDXL training ("Rikke", RealVisXL, rank 64, 3000 steps), phone
screenshots: "Before training" clean in all three samples; from the first checkpoint (250) on, the two photo samples
full of green and yellow speckles and horizontal streaks, the watercolour clean; likeness only around 3000. I read
`ModelConfig.dtype`'s default (float16) and set `vae_dtype: fp32` for SDXL, believing the VAE overflowed in fp16.
It did not run in fp16: BaseSDTrainProcess sets `model_config['dtype'] = train dtype` (line 117 at b69b983, so the
VAE is bf16, which does not overflow), and `run()` casts the VAE to the train dtype again (line 1881) before the
latent cache, while `encode_images` casts the pictures to `vae_torch_dtype` - fp32 pictures into a bf16 VAE:
"RuntimeError: Input type (float) and bias type (c10::BFloat16) should be the same" on Søren's next start ("Stine
v2", rank 16). 0.59.3 removes `vae_dtype` and the cache dropping, and the SDXL test asserts the model config has no
`vae_dtype`. The speckles' cause is open. Next suspect: rank 64 with alpha 64 at lr 1e-4 - with alpha = rank, a
LoRA's weight change grows with the rank (about twice rank 16's at the same step), on SDXL's small attention weights;
klein runs at rank 16 were clean. Not a suspect: `timestep_type` (TrainConfig default sigmoid) only applies to
flowmatch. Stine v2 at rank 16 tells: clean photo samples at 250-500 would point at the rank.
Measured 2026-10-30 17:26 (Søren's screenshot, 0.59.3): Stine v2, rank 16, same base and settings - step 250's photo
samples clean, close to "Before training" (the rank-64 run was speckled at 250). Points at rank 64 with alpha 64;
not yet seen whether rank 16 stays clean at 1000+. If it does: halve alpha for high ranks on SDXL, or leave 64 out
for SDXL bases, and say so at the Rank field.
0.59.4, Stine v2 (rank 16) at 17:53: noise only in the café sample at 750 and 1750, clean at 500 and 1000-1500,
park and watercolour clean throughout - on and off, not growing with the steps as burning does. Read as the preview
sampler: ai-toolkit's "ddpm" (stochastic, 30 steps; `# ddpm is not supported ?` in toolkit/sampler.py) leaves
undenoised latent noise when the LoRA shifts the model's low-noise predictions a little - more at rank 64. The
SDXL samples now use "k_dpmsolver++" (DPMSolverMultistep, karras sigmas = DPM++ 2M Karras, as the Hub's own
sdxl_t2i); `generate_images` takes `sample.sampler` apart from the training's ddpm scheduler. NOT verified: the LoRA
in a chat (the decisive test, asked of Søren), and whether rank 64's speckles were only the sampler too.
Measured 2026-10-31 00:24 (Søren): "Louise" (SDXL, rank 16, 3000 steps; 17+ pictures) - its step-1500 portrait
sample speckled, café and watercolour clean; the LoRA added and used in a chat with RealVisXL (ComfyUI,
LoraLoader, dpmpp_2m karras): a clean picture, "Made with RealVisXL V5.0 SDXL · LoRA Louise ×1" - but not yet like
her. So an ai-toolkit SDXL LoRA loads and works in the Hub's graph, and the speckles are in ai-toolkit's sample
pictures only. Not known: whether Louise started on 0.59.4 (DPM++ samples) - if it did, the noise is elsewhere in
ai-toolkit's sampling (its bf16 pipeline?), not the scheduler.
0.59.5: it did - Søren updated to 0.59.4 before starting Louise, so DPM++ samples are speckled too: the scheduler
is ruled out, like the VAE dtype (bf16 already) and the LoRA weights (clean in ComfyUI). Left: ai-toolkit's own
sampling path - the LoRA as forward hooks in bf16 on ROCm (ComfyUI patches the weights), CFG/negative. Not chased:
the LoRAs are fine, so the training page now says SDXL samples can show noise the LoRA does not have, and
"Which step?" says to judge the faces and try a step in a chat. Two wrong guesses today (0.59.2, 0.59.4): measure
in ai-toolkit itself (a sample with the LoRA merged, or in fp32) before changing the trainer again.
0.60.0, Søren finds RealVisXL weak for likeness (Louise at 1500 clean in a chat but not like her) and wants LoRA
pictures changed too - FLUX.2 klein does both (it edits, and the pipeline applies a klein LoRA to klein edits), and
his klein Rikke was closer at the same steps. `Training.duplicate(..., base=)` and DuplicateIn `base` train the copy
on another model (validated by `_base_fields`; without it the copy keeps the source's); the dialog has "Train on"
when there is more than one base, starting at the source's. Not seen on the card: a klein copy of an SDXL training.
0.61.0, Søren: "udvid mit lora træningsværktøj til at understøtte Flux1 klein 9B" (FLUX.2 klein 9B - there is no
FLUX.1 klein; the trainer offered only 4B). `runs.KLEIN` holds both sizes; a run's base is "flux2-klein-4b" or
"flux2-klein-9b" (or sdxl), `Training.klein(run)` its entry (runs without a base: 4B). Read in ai-toolkit at b69b983
(flux2_klein_model.py, flux2/src/model.py): arch `flux2_klein_9b`, the single file `flux-2-klein-base-9b.safetensors` of
black-forest-labs/FLUX.2-klein-base-9B (18,157,185,168 bytes, bf16; gated "auto", FLUX Non-Commercial licence), the
text encoder Qwen/Qwen3-8B (a class attribute; all of it, 16.4 GB; Qwen3TextEncoder registers no ComfyUI weights, so
it loads from the repo as 4B's does), the same VAE repo; hidden 4096, 8 double / 24 single blocks. bf16 cannot fit:
the transformer alone is 18.2 GB, and while captions are encoded Qwen3-8B (16.4) sits beside it (4B measured 15.4 GB
there and about 12 GB training). So 9B quantises both on load with quanto's qfloat8 - ai-toolkit's own UI default for
this arch. Read in optimum-quanto 0.2.4 (ai-toolkit's pin): fp8 weights with per-channel scales; `qbytes_mm`
dequantises to bf16 and uses torch.matmul (the CUDA impl only takes the int8 path for int8 activations; the compiled
extension is for int4/AWQ, not qfloat8) - so no fp8 maths, only fp8 storage and casts. Estimated, NOT measured: about
17 GB once both are loaded (then ai-toolkit parks the transformer in RAM while it encodes the captions -
set_device_state_preset("cache_text_encoder") - so the peak is right after loading, as 4B's 15.4 GB was), about 9 GB
plus the training after. `low_vram` stays off (it would park both in the VM's RAM, about 25 of 40 GB). Gated: Hugging
Face lists the repo's files to anyone (tree 200) and serves them with 401 without a token and with a token it does not
take (both checked 2026-10-31), 403 for an account that has not accepted (not seen); `gated_help(repo, token, status)`
says which, before anything is fetched and not when the files are all here. The overview has `hf_token`; each klein base `lora_for`, `ready` (its
picture model downloaded), `download_gb`, `licence` and `gated` (its page) for the page's hints (`BaseHint`).
The picture model: catalog `flux2-klein-9b` (family `flux2-klein-9b`) with the files of ComfyUI's official template
image_flux2_klein_image_edit_9b_distilled.json (workflow_templates main, read 2026-10-31):
`flux-2-klein-9b-fp8.safetensors` of black-forest-labs/FLUX.2-klein-9b-fp8 (gated, 9.43 GB) and `qwen_3_8b_fp8mixed.safetensors` of
Comfy-Org/Flux-2-Klein-9B (8.66 GB, not gated - Comfy-Org has no 9B diffusion model); the graph is 4B's (cfg 1,
Flux2Scheduler 4 steps, euler): `workflows.KLEIN_FILES` per family, `klein_t2i`/`klein_edit(files=)`. The template's
VAE is BFL's small decoder; the Hub keeps the shared flux2-vae. LoRAs: family `flux2-klein-9b` ("FLUX.2 klein 9B";
4B's label is now "FLUX.2 klein 4B"); `guess_base` tells it by `flux_size` or by ai-toolkit's metadata
("flux2_klein_9b"); the refusal at upload is gone. Found by an independent review: `guess_base` took any LoRA with
img_mlp/txt_mlp for Qwen-Image - but FLUX's double blocks have them too (double_blocks.N.img_mlp.0), so an uploaded
klein LoRA with MLP layers was filed as Qwen-Image (4B since 0.49.0; trained ones were not affected, `use` names the
family). FLUX block names now win over that check. `downloads.hf_login` explains a gated catalog file's 401/403 (under
the 300 characters the queue keeps).
Søren also asked whether Pony Diffusion V6 XL can be added and fits the card. The Hub's own `sources.lookup` against
the real Civitai API found version 290640 "V6 (start with this one)": base Pony, 6.9 GB fp16, preset pony, and the
download redirects to storage without a login - an SDXL checkpoint like RealVisXL, added from its link, no code. What
changed for it: an SDXL run keeps its checkpoint's quality tags and negative prompt (`sample_prefix`,
`sample_negative`, from `sdxl_checkpoints`, when it is made) and `_sdxl_config` puts them on the samples, joined as
`sdxl_t2i` joins them (Pony: score tags and no negative), as its pictures in a chat get them. Runs made before have
neither and keep SDXL_NEGATIVE, so a Continue does not change a run's samples halfway; a new RealVisXL run's samples
use its preset's negative now. NOT run on the card: anything of 9B (item 84), a Pony training.
0.62.0, Søren: "Kan du lave så jeg selv kan uploade modeller fra min pc?" - asked which (all three: SDXL picture
models, .gguf language models, a listed model's own files), then "og jeg skal gerne kunne træne lora på dem jeg
uploader". `app/uploads.py`: an upload is `models/.uploads/<id>.part` + `.json` (name, size, the file's date);
`POST /hub/api/model-uploads` gives back the unfinished one of the same name, size and date (resume), `PUT
/hub/api/model-uploads/{id}?offset=` writes one piece only where the copy ends (409 otherwise, with the right offset; past
the end or over 128 MiB: refused whole), what arrives before a broken connection is kept, `take` renames it into
place (same disk), `give_back` undoes that when the catalog refuses the entry, three days untouched: deleted. The
browser (`lib/upload.ts`) sends 32 MiB pieces and retries a 409, no answer or a 5xx (the proxy while the Hub
restarts) for up to 30 tries with a growing pause, resyncing with GET. `inspect` reads the file's own header from
what has arrived: `gguf.describe` (new: reads all metadata, skipping the tokenizer's long lists - the old reader
gave up past 4,096 strings, before the chat template - and sums the tensors' shapes for the parameters; "clip" or
general.type "mmproj" is a vision projector), or the safetensors header with `sources.classify` (a LoRA says so).
Routes in `ui/upload_routes.py` (owner only; not in MEMBER_ROUTES): `/hub/api/models/local` (language model: files in
`llm/upload/<id>/`, `hf.make_local_entry`, source site "upload"; Remove now also deletes under llm/upload),
`/hub/api/models/images/local` (`sources.make_local_entry`, family sdxl - so `Training.sdxl_checkpoints` lists it as
a base), `POST /hub/api/models/{id}/files` (a listed model's missing file: size within 3% of the catalog's - some are
rounded - a .safetensors header or GGUF magic, SHA-256 when the entry has one; refused while that file downloads).
`Downloads.enqueue` refuses an uploaded model's file (nothing to fetch it from). The model list marks each missing
file `here`. Training: `GET/POST /hub/api/training/bases/{base}/files` lists a klein base's files from Hugging
Face's API (the commit and exact sizes; it lists gated repos without a token) and places an upload in the HF cache
snapshot where `fetch` would have put it (exact size, refs/main written); `fetch` skips files that are there, and
its gated check fires only for missing ones, so a 9B training starts without HF_TOKEN once the base file is
uploaded. The updater's busy check names an upload that got a piece in the last two minutes. UI: Upload buttons in
Language and Image models, Upload beside Download on listed models (alone for an uploaded model), "Uploaded" tag,
`components/ModelUpload.tsx` (UploadField, the dialogs), `components/SdxlFields.tsx` (moved out of SettingsView),
"Base model files" on a klein training (its own dialog; the editor closes meanwhile). Clicked through on the dev
server in Chromium: a 70 MB GGUF in three pieces with its projector (facts after the second piece, added, listed as
Uploaded), a LoRA refused in the image dialog, an SDXL checkpoint added, klein 9B's files dialog, a training's base
files. NOT tried on the VM: a 5-30 GB file through hub.slq.dk (Nginx Proxy Manager with `proxy_request_buffering off`
from INSTALL.md step 4; 32 MiB per request is far under its 3200m limit, but its timeouts were not looked at), the
speed on the LAN, resuming after a real Hub restart, and the disk while a big file is both in `.uploads` and
checked (a rename, so no second copy).
0.63.0, Søren: "How can i get https://huggingface.co/ponpoke/flux2-klein-9b-uncensored-text-encoder or
https://huggingface.co/darknight9121/FLUX.2-klein-base-9B-bucket-uncensored in my hub?" Neither could be added: an
added picture model can only be SDXL, and klein 9B's text encoder was fixed per family. What they are, read through
Hugging Face's API (2026-10-31): ponpoke's is Qwen3-8B abliterated (its card: refusal directions of layers 14-24
projected out of o_proj and down_proj, no fine-tuning; cosine similarity to the official encoder's output 0.97 for
harmless prompts, 0.91 for extreme ones), gated "auto", flux-non-commercial-v2.1: `model.safetensors` 16,381,516,808
bytes F16, config.json, tokenizer.json and tokenizer_config.json (393 bytes - saved by transformers 5), chat_template
.jinja, and GGUFs (F16, Q8_0, Q6_K, Q4_K_M). Its own card says the encoder only passes prompts on: what the DiT never
learned "will likely collapse or result in noise" - a LoRA is the way. darknight's is BFL's klein base 9B in its
diffusers layout plus the single file (18,157,185,200 bytes: BFL's plus `{"format":"pt"}` metadata - re-saved; whether
the weights changed cannot be seen, BFL's file is gated) and a `text_encoder/model.safetensors` of exactly ponpoke's
size, F16, 399 tensors in Hugging Face's names with `format: pt` - almost certainly ponpoke's file (its hash cannot be
compared: Hugging Face hides a gated repo's LFS ids). Not gated on Hugging Face, though its card (BFL's, copied) asks
for the licence. So the Hub uses ponpoke's, the original, for both: (1) catalog `flux2-klein-9b-uncensored` (family
flux2-klein-9b): klein 9B's fp8 model and the VAE (shared files - `file_users` keeps them for the other), and the
encoder as `comfy/text_encoders/qwen_3_8b_uncensored_f16.safetensors`. `workflows.klein_files(entry)` takes the
loaders' names from the entry's files (unet/clip/vae by folder), so the graph follows the model chosen, not its
family. Read in ComfyUI v0.42.3 (sd.py, text_encoders/flux.py, hunyuan_video.py): Hugging Face's key names with
q_norm and a 4096-wide post_attention_layernorm are TEModel.QWEN3_8B, CLIPLoader type flux2 makes it klein_te
qwen3_8b with `dtype_llama` = the file's own dtype - so it runs in fp16 (Comfy-Org's qwen_3_8b is bf16). (2) training
base `flux2-klein-9b-uncensored` in `runs.KLEIN`: the same base file, `te_repo` ponpoke's, `te_config` puts
`te_name_or_path` in the model config. ai-toolkit (b69b983) takes klein's encoder from a class attribute only, so the
trainer image patches `Flux2KleinModel.load_te` when it is built (`services/trainer/patch_aitk.py`: the block must be
there word for word - another AI_TOOLKIT_REF is left alone with a warning rather than failing the build, which would
stop the whole update; the log then says "Loading Qwen3 from <repo>"); `/health` has `klein_te`, and
`start` refuses this base on a trainer without it rather than let it train with Qwen3-8B. Read in ai-toolkit and
transformers 5.5.3 (ai-toolkit's pin): `Qwen3TextEncoder.load(repo)` registers no ComfyUI weights, so a repo id goes
to from_pretrained as Qwen/Qwen3-8B does; v5's Qwen2Tokenizer builds itself from tokenizer.json alone
(`convert_to_native_format`), and the encoding uses the chat template (chat_template.jinja). Of the repo only
`te_files` is fetched (model weights in one file or shards, root JSON and .txt files, the chat template): no GGUF,
and no other precision ponpoke may add later. The 16.4 GB file is one file on disk for both: `Training.fetch` links
a picture model's copy (same repo and path, exactly Hugging Face's size) into the HF snapshot before its gated
check, and `Downloads._download` links a training's copy into comfy/ (hard links of the resolved file - Linux would
link a symlink itself, and Hugging Face's own cache layout is snapshot symlinks to blobs/; same file system:
/srv/slq-hub/models is one bind mount; a failed link falls back to downloading). `base_files` counts a picture
model's copy as here; `place_base_file` refuses an upload only when the cache itself has the file, so a link that
fails still leaves the upload. `_size_of` counts a file linked elsewhere as nothing, for "freeable" and for what
Delete files says it freed; the row's `own_files` decides whether Delete files is there (freeable 0 used to mean
"all shared"). Through the link the trainer, which mounts models/hf read-write, can now write into a file ComfyUI
reads - safetensors are data, and ai-toolkit does not write its inputs. bases' `gated` is a list now (9B
uncensored: BFL's base and ponpoke's), plus a `note`. An independent review found the Delete files, freed, symlink
and upload cases above (fixed, with tests) and nothing blocking. Once downloaded, people's chats can choose the
uncensored model too, as they can Chroma (no content filter) - picture models are not the owner's alone as LoRAs
are; Søren was told, nothing restricts it. A test that had passed for months failed in whole runs
from here on (test_usage: the card's idle energy 2.014-2.024 Wh against < 2.01): a ~0.3 s garbage collection fell
inside it - a gcprobe plugin found gen-2 collections of 0.28 s in that file - so it freezes the meter's clock now.
NOT tried on the card (item 84): any of it.
0.64.0, Søren (a screenshot of klein 9B uncensored's failed download, from his phone): "Can i somehow put in the
token in the ui in stead?" Settings section `tokens` (`huggingface`, `civitai`) in DEFAULTS, in SECRET_SETTINGS (masked
as the cloud API key is; the mask sent back keeps the value), not in the export's SAFE_SECTIONS, not in `_for_people`,
and PUT /hub/api/settings is the owner's (not in MEMBER_ROUTES). `app/tokens.py`: `use(settings)` in build_hub,
`hf()`/`civitai()` - Settings first, then .env - read at each request by hf.py `_headers`, downloads.py `_source` and
`hf_login`, images/sources.py, the training's fetch and overview, so no restart; tests reset it after each test
(conftest `_tokens_forget_the_hub`). `GET /hub/api/tokens` says where each comes from ("settings", "env", "") and,
with check=true, asks Hugging Face's `/api/whoami-v2` with the token: name, role, and for a fine-grained token
`canReadGatedRepos` - that field and the reply's shape (auth.accessToken.role) are from memory of the API, NOT seen
in a real reply here (no token in this sandbox; a different shape only loses the name/role/warning, not the check).
UI: "Sign-ins for downloads" under Defaults in Settings -> Models (SectionForm got `onSaved` and children), the
status under it; the gated-download, training and upload hints point there. tools/models.py (the installer) still
reads HF_TOKEN only. NOT tried on the VM: a real token saved in the UI and a gated download with it.
0.65.0, Søren: "Can you make sub menus for the models section? It is a pretty long section now". Settings -> Models
is in parts (`MODEL_PARTS` in SettingsView: language - Defaults and the language models -, images, loras - LoRAs and
Train a LoRA -, sound, video, libraries, sign-ins); Sound and Video only when the catalog has such models. The route
`{ name: "settings", tab, sub }` (`/settings/models/images`); without a part, the one last opened (localStorage
`hub.settings.models.part`, read in try/catch) or Language; an unknown one is Language. `Tabs` got `sub` (pills that
wrap - all of them show on a phone - `.tabs.sub` in styles.css) and ReactNode labels: a part whose models have a
download queued or running shows a lamp. Help's NEEDS name the part (`tab: "models/images"`), the queue's Models
button opens Language. The modals stay at the tab's end, so they open from any part. Clicked through on the dev
server at phone width in Chromium (dark and light): the parts, the address, a reload keeping the part, an unknown
part, the lamp on Images while a download goes on (the models list answered with one).
0.66.0, Søren (chat 243's export, with chat 251's inside it): "i wanted to try to get my app to make a STL file from
looking at a link and at a picture.. I does not really work... can you debug this workflow ?" - a skill made with
hub/skill-creator by Qwen3.5 9B Uncensored (HauhauCS Aggressive, BF16, thinking off, 38-40 tokens/s), then used in
chat 251. Read from the exports: (1) the turn waited 5 h 49 min in the queue - a LoRA training held the card - and
the export's queue log showed the install day's self-test instead, because jobs_log kept the scheduler's monotonic
seconds (they start again with the VM) and the export turned them into clock times with the current boot's offset; `state._log_job` writes clock times now,
`export._queue_around` takes the jobs queued during the runs and those queued before that ended after a run started
(rows from before 0.66.0 are monotonic, under a billion, and never match). (2) skill_propose's `include` was given the
skill's own files by their path inside the skill (`assets/...`) and refused five times, then the same call three
times stopped the turn; a file in the skill's folder is in the skill anyway now, a path is tried from the working
folder's top and then from the skill's folder, and the error says which. (3) The skill took NOTES.md, scripts'
`__pycache__` and 18 test STLs along (26 files, 2.2 MB): the store leaves notes and caches out (`_not_skill`), and
skill_propose's result lists what is in it and names loose non-Markdown files at the top with what to do. (4) The STL
code wrote triangles by hand (holes, wrong normals) and SKILL.md never said to run the script: chat 251's model
wrote new code, fixed it twice, and at the third run of the same `python ...` was stopped by the same-step guard
though each run gave a new error - the guard compares what came back now (`Engine._came_back`: a sha1 per result, the
"exit code N, X s" seconds taken out; a REPEATED refusal counts as the result it stands for). (5) skill-creator's
SKILL.md has "Skills that make a file with code" (library per format, `scripts/` with arguments, the exact command
in SKILL.md, check with something else - for a solid trimesh's watertight/size/bed and a matplotlib render looked at
with view_image -, test output to `out/`). The sandbox image gets trimesh, manifold3d and shapely (pip in /opt/py as
the sandbox user, an import check in the build). Proven here only, in a venv: a revolved, hollowed solid with
manifold3d - 2048 triangles, watertight, 76.2 cm3, 124x124x45 mm - saved and reloaded with trimesh, rendered with
matplotlib's Poly3DCollection; the same again under Python 3.12 (the image's) with the wheels pip picks today
(manifold3d 3.5.4, trimesh 5.2.0, shapely 2.2.0). The model he tried was asked of a real product's design (a Kreaværket candle
holder); nothing here copies it, the test shapes are generic. Søren was advised to make such skills with Qwen3.8 27B
(30-33 tokens/s here against the 9B's 38-40, chat 243's largest request 39K of the 27B's 65K, thinking on) and to
delete stl-creator and make it again after the update. The refit test's budget went to 15,200 tokens (bash's
description is longer). NOT run on the VM: item 85.
0.67.0, Søren (after he asked how downloaded ComfyUI workflows would give him more options, and was told what
ComfyUI 0.42.3 already ships): "can we do both ? so i can test it ?" - a hand-picked feature (a 3D model from a
picture, for his STL wish) and a Workflows page. **Measured first**: ComfyUI v0.42.3 (the Hub's) was run here on
the CPU (torch 2.15 cpu, Python 3.12) for its real /object_info (681 nodes), and its own frontend 1.55.18 was run
headless (Playwright) as the oracle: `app.loadGraphData` + `app.graphToPrompt` on the 304 local templates of
comfyui-workflow-templates-json 0.1.119 (618 in all; 314 are Comfy's paid API templates). The Python converter
(app/workflows/convert.py) gives 246 identical, 7 differing only in a 3D viewer's camera, ids the editor renumbers
(a migration on load) and nodes inside a bypassed subgraph that nothing uses; 50 need custom or paid nodes. Every
converted template was posted to that ComfyUI's /prompt: all rejected only for missing model and example files,
except one whose own link is broken (the editor sends the same). The TRELLIS.2 graph passes /prompt validation;
its tail (Load3DAdvanced -> Get3DComponents -> RemeshMesh solid -> DecimateMesh -> SaveGLB) ran on the CPU and came
back through the Hub's own Comfy.run_any as a 3d output, a closed mesh after mesh.for_print. Licences, from
Hugging Face's API: TRELLIS.2 MIT, Pixal3D MIT, MoGe MIT, BiRefNet MIT, DINOv3 Meta's DINOv3 Licence (no
military/weapons use, worldwide); Hunyuan3D 2.0/2.1's licence does not apply in the EU (not in the catalog; its
templates can still be uploaded - Søren was told). An independent review found six must-fix problems, all fixed
with tests: nested subgraphs that opened into 262,144 nodes from 4.6 KB (now refused above 5,000, and an upload is
read in a thread), damaged files that gave 500s (shapes checked first), PrimitiveInt values and other non-seeds
randomized as seeds (only seed/noise_seed or what feeds one; a seed its author fixed stays), text keyed "prompt"
that was a math expression (the prompt is what reaches a text encoder, through switches), the page saying a
downloaded file was missing (a file on the disk counts), and node titles from the file going uncapped into the
tool's description (one line, 60 characters); and minor ones (integers through floats, the size check, a workflow
link taking a catalog model's file path, a token for fixed-revision links, the store re-read each turn). trimesh
5.2.0 is new in the Hub's image (requirements.txt). The UI was clicked through on the dev server in Chromium,
desktop dark and phone light: the 3D part, an upload with its missing file and inputs, Show all, a refused custom
node. NOT run on the VM: item 86.
0.67.1, Søren (chat 255's export: "i tried to use the new skill for stl creating... it does now really work that
well.."). **What the export showed**: the chat used the old stl-creator skill (chat 243's, made before 0.66.0's
guidance; its text says "like the candle holder example") with a Qwen3.8 27B fine-tune ("...-heretic-uncensor").
The message was a MakerWorld link (model 3338545) and a photo of a commercial product (Kreaværket's "Spiral" candle
holder - recognised by the model from the photo; it never fetched the page). Turn 1 (32 model steps, 18 minutes):
generate_spiral_stl.py written 14 times, manifold3d's API guessed (17 errors over both turns: `Cylinder`, `.union`,
`.to_stl`, `Mesh.from_stl`, `.intersect`, a module-level `batch_boolean`, `transform` with a 4x4, `backside`,
`run_index` ...), bash's 120 s limit hit by a Python STL writer, and "validated" said of a file checked only by its
header, face count and box - Bambu Studio: "The file does not contain any geometry data." Turn 2 (58 steps, 42
minutes, escalated to Qwen3.8 Standard after the same write_file three times, prompts up to 88K, still running at
the export): the STL in made/ is 13,680 triangles, 152x152x162.5 mm, with 13 edges shared by four to eight
triangles - not a solid. **Fixed, generically** (nothing here copies that design; the recipe's examples are a pen
cup and a name plate): `services/sandbox/hub3d.py` (DESIGN §6 "Skills", "hub3d"): `hub3d recipe` (the API as
manifold3d 3.5.4 has it - each name and argument checked against the library here, under Python 3.12 with the
pinned wheels - plus two whole programs that `hub3d selftest` runs in the image's build), `hub3d.save` (own binary
STL and 3MF writers, read back, strict), the check (counted, as a slicer reads the file), `hub3d.views` (the Hub's
renderer, a parity test), `hub3d.solid`, `hub3d.load` (STL, 3MF with components and `p:path`, others through
trimesh); a "3D models to print" section in the system prompt (a link to MakerWorld, Printables or Thingiverse:
point the user to the designer's own file on that page; building: `hub3d recipe` first, save, views); bash's
description names hub3d; skill-creator's code section uses hub3d and says a skill makes things of a kind; Help has
"A 3D part to measure"; the 3D wheels are pinned, networkx added. Chat 255's STL through `hub3d check`: "13 edges
belong to more than two triangles ... NOT READY". The dense-text test's budget went to 14,900 tokens (the system
prompt is longer). Søren was told to delete stl-creator and make it again with the skill maker after the update,
to get that design's file from its MakerWorld page, and to test with his own designs. NOT run on the VM: item 87.
0.68.0, Søren: "Often when i use the flux2 klein 9b in text to image, it makes 3 arms, or a hans is missing... What
can be the reason?" - and, asked for an export, "is there something you can do without getting a export from a chat
?". **Measured in the code and templates, not on the card**: the Hub's klein text-to-image graph was ComfyUI's
*edit* template's distilled settings (BFL's fp8 9B, Qwen3-8B fp8mixed, euler, CFG 1, Flux2Scheduler 4 steps, the
size the assistant asks for up to 2048), while ComfyUI's own klein 9B *text-to-image* template
(image_flux2_text_to_image_9b.json in comfyui-workflow-templates-json 0.1.119, read here) runs the undistilled base
model: 20 steps, CFG 5, an empty CLIPTextEncode negative. Community reports (r/StableDiffusion "Flux Klein gives me
SD3 vibes", Jan 2026; knowledge-space.pages.dev's klein pages) say the distilled model gives body horror in anything
but simple poses at 4 steps, fewer at 6-8, and base fewer still but much slower. Changed: Settings -> Images
`klein_steps` (8 by default; 2-20 in the form, 1-50 accepted) for new klein pictures, edits keep 4; catalog
`flux2-klein-9b-base` (black-forest-labs/FLUX.2-klein-base-9b-fp8, 9,567,278,472 bytes from Hugging Face's API,
gated "auto", FLUX Non-Commercial) in family flux2-klein-9b with `settings: {steps: 20, cfg: 5}` -
`pipeline.klein_sampling`, `workflows._klein_negative` (CFG 1 keeps ConditioningZeroOut, so the distilled graph is
byte for byte what it was); image_generate's result asks the assistant to look at arms, hands and legs and say so
(`images.BODIES`); klein's prompt hint asks for plain poses and hands. Søren's chats were not seen: which model,
size, LoRA and prompt gave his three arms is not known. NOT run on the card: item 88.
0.69.0, Søren (with a screenshot of his sidebar: chains like "Ret PL-liste fra NOTES" (2) to (6), several
"New chat"): "i need an archive chat function... So it remains somewhere hidden, and i can pull it up if i want.. so
they dont float around in the chats list all the time on the left." The `chats.archived` column was in the first
schema and `list_chats` already filtered on it; nothing set it. Archive and Unarchive (PATCH `archived`, the place in
the list kept), the Archived page, archived chats in the sidebar's search, a chat worked in again unarchived,
Continue in a new chat archiving the old chat, and archiving the continued chains in one go (DESIGN §6 "Archived
chats"). Tests: tests/test_archive.py (4: the lists, the project's page, the search with and without, opened as it
was, back with a title change in the same PATCH; a message brings it back; Continue archives the old one; the chains -
not the newest, not one alone, not one working). In Chromium against the dev server (desktop dark, phone light): the
box on hover, the toast and its Undo, the menu's Archive and Unarchive, the tag, the search's "archived" marks, the
page with the chain offer, Unarchive there, the phone's sidebar (the boxes always shown) and page; no console errors.
NOT seen on the VM: how the sidebar feels with his few hundred chats (the list still loads 300).
0.69.1, Søren, after trying 0.68.0's 8 steps for klein on the card: "8 steps did not work. I put it back to 4". The
default is 4 again (config.py, `pipeline.klein_sampling`); the setting, klein 9B base, the look at the bodies and
the prompt hint stay. What he compared (prompts, seeds, model, LoRAs) was not seen. Left to try for the broken
bodies: klein 9B base with the same prompt and seed; a chat without LoRAs; an export of a chat with a bad picture.
0.70.0, Søren: "i need trained loras to be in categories in the selection list(chat)." LoRAs have a category, shown
in the chat's picture menu as folders the way the Skills menu shows skills (DESIGN §8 "Categories" under LoRAs);
trainings have one (People, Things, Styles by kind unless set) that their LoRAs get and follow; a start-up hook gives
LoRAs trained before their training's. Tests: tests/test_lora_categories.py (4). In Chromium against the dev server
(desktop light, phone dark): the menu's folders, a LoRA turned on inside one with its slider, "For other picture
models", the LoRA list sorted by category with its tag, the category field with suggestions, New training's
category following the kind, the training's category saved from its editor. NOT seen on the VM: item 89.
0.71.0, Søren: "When i create a picture or a video, and the thinking is set on Extra.. i would like it to verify the
picture. Like check for extra or missing bodyparts on humans, animals or just out of shape stuff before delivering
the result to me.. if it cant make it right, then suggest improvements to my prompt." At Extra the picture tools
show each picture to the turn's model in a request of its own (a checklist, JSON held to a schema, no thinking),
make one with a serious mistake again with a new seed up to Settings -> Assistant's tries (2), give the best and
tell the model to suggest prompt changes when none came out right; the tries thrown away are kept under the
picture and in the export. A video is checked from six frames (ffmpeg in the sandbox), not made again (DESIGN §8
"Checked at Extra"). Tests: tests/test_media_check.py (16). Measured here: the frames command with the real ffmpeg
on a 1280x704 H.264 test clip (6 frames in 1.3 s on this CPU) and the contact sheet. In Chromium against the dev
server (desktop light, phone dark): "checking 1/1" and "checking try 2 1/1" in the tool row, the check's line under
the picture and the thrown-away try behind its link, the video's line in the warning colour and its frames sheet,
the export's lines and pictures; no console errors. NOT seen on the VM: item 90.
0.72.0, Søren (after asking how to make 30-s family cartoon reels with four LoRA characters): "Does it make sense to
make a Movie workflow section that can do this? With checkpoints?" Movies (DESIGN §8 "Movies"): a series' look, cast
and sets; an episode from a premise to a storyboard (the chat model), keyframes (the Hub sets each shot's LoRAs; group
shots combined from the set's picture and the sheets), clips and a silent preview, each stage a checkpoint, each result
stamped with what it was made from. Sound and the cut are the next version. Tests: tests/test_movies.py (10). An
independent review (a separate agent, the whole feature, with probe tests) found 12 problems, all fixed and tested: the
preview shown up to date while its clips were not; group shots on a model that cannot change pictures handed to
another model; the storyboard stored onto the series as it was when it started (a deleted character back in, shots
added meanwhile replaced); every picture also kept as an upload, never freed; a failed or timed-out ffmpeg taken as the
preview; a shot asked for while a job stopped lost; the pictures' and the clip's failures in one field; two quick chip
taps losing one; the set's name and Settings' default models not in the stamps; NaN and infinity taken as numbers; jobs
started from a storyboard being rewritten; the armed "Write it again" spilling out of its card. In
Chromium against the dev server (klein 4B, two LoRAs and a storyboard added to its fakes; the preview joined by the
real ffmpeg): the whole episode through the page - the look, three characters, a sheet made and chosen, the set, the
episode, the storyboard written and approved, keyframes made and chosen, clips made and kept, the preview joined
(20 s, playing), a changed shot marked before a change with Keep as it is; the phone (no sideways scroll); no page
errors. NOT seen on the VM: item 91.
0.73.0, Søren: "Continue with the rest" - Movies' sound and cut (DESIGN §8 "Movies", "Sound and the cut"): each
character's voice (one of the speech model's, or a clip of a real voice converted in the sandbox), the lines spoken
(a queue by line id; takes kept through edits), an effect for each shot, the series' theme in versions, "Keep as it
is" for lines and effects, and the cut: the clips on the first clip's frame grid, each line at its time, the theme
ducked under the speech, speech bubbles (a narration box for the narrator) or captions, an end card, drawn by
`render_overlays.py` (Pillow and DejaVu, in the sandbox: the Hub's image has no æ, ø, å) and rendered by ffmpeg in
the sandbox; the film downloads. Tests: tests/test_movies_sound.py (6) - one runs the real cut (python3 and ffmpeg
here) and probes the film (two streams, 21.625 s as the timeline says); tests/test_movies.py updated. Measured here
with the real ffmpeg 6.1 (the sandbox image's): the cut of 3 clips, 3 lines, an effect, a looped theme and 3 bubbles
in 2.5 s; bubbles, the narration box, captions and the end card looked at (æ, ø, å drawn). An independent review (a
separate agent: the filter graph run with real ffmpeg in six shapes, up to 144 bubbles) found 9 problems, fixed and
tested: a cut shown up to date with a line added after it; lines queued by position (an edit could give a take to the
wrong line); the narrator's voice stuck on a voice the new model lacks; no way back from "before a change" for lines and
effects after a model change; the preview hidden once there is a cut; a line's error cleared by the next line's
success; clips of another frame rate moving the lines after them (now whole frames on the cut's grid); the sandbox's
result read through a possible link (now `open_inside`); the docs. In Chromium against the dev server (the voice
clip and the cut through the real ffmpeg): a voice chosen and a clip given through the page, the theme made twice and
chosen, the lines spoken, the effects made, a line moved to 1.2 s, the cut (22.67 s, playing, download named after
the episode), captions dating it, a voice change dating it with its reason, "Keep the lines as they are"; the phone
(no sideways scroll); no page errors. Also on 2026-11-03 Søren's first Movies clips on the card came out as flat,
saturated colours and as black - item 57's failure; the measurements are asked for (item 57). NOT seen on the VM:
item 92.
0.73.1, item 57 explained with Søren on the VM (2026-11-03): videos from a picture broke because of ComfyUI's
"dynamic VRAM", which 0.42.3 turns on for AMD from ROCm 7.14 (the VM's) - a video from a description was right in the
same session. `COMFY_ARGS=--disable-dynamic-vram --reserve-vram 6` in `/srv/slq-hub/.env` (set by hand on the VM;
`install.sh` and `deploy/env.example` now write it) made shot 1's clip right; the self-test's new "comfyui memory" line
warns without the two flags (`app/cli.py comfy_memory`, tests/test_comfy_memory.py). NOT seen yet: item 93.
0.74.0, Søren: "If i need a 'virtual personality' that i can chat with ... like a sports women, or a housewife. Can
that be done with skills?" - "Yes. Do that.. also with memory". Personas (DESIGN §8 "Personas"): a persona's own
system prompt instead of the assistant's (a skill only adds to it), only the tools it is given (`remember`; the web
and pictures when turned on), its model and level each turn, notes about the owner it keeps itself (`remember`; the
Memory tab), the titles of the last chats, portraits or a picture of the owner's, a voice (one of the speech model's
or a clip), answers read aloud as a job the page asks after. Shared with Movies now: `app/sandbox_job.py` (a command
in the sandbox) and `app/audio/clips.py` (a voice clip). Tests: tests/test_personas.py (6), test_help (the new
tool). An independent review (a separate agent, 17 probe tests and a simulation of the player) found 17 problems
and 4 suspicions, fixed and tested: the Memory tab saving over a note written meanwhile (now 409 against the notes
the edit started from); every note changing the next prompt's end, so llama-server read the whole chat again (now
the chat keeps what it started from until it is condensed); condensing with the work notes' prompt and a NOTES.md
(now a conversation's own); one answer playing twice after Stop; each Chat click a new empty chat, listed to the
persona as a conversation; a phone photo stored on its side; `remember` hitting the first of several matching
notes, doubling list marks and duplicates, cutting long notes silently; the hand-over route making persona chats;
a deleted persona's chats kept from projects (now ordinary chats); a stopped answer read aloud; a folder made again
for a deleted persona; `said/` never pruned; libraries in a persona chat's + menu; Movies' play buttons and Hear it
playing together; the export describing the assistant's next turn; "Søren" making English answers Danish; the
chat list not following a new name or picture; read-aloud requests waiting minutes (now a job); Safari's rule on
sound. In Chromium against the dev server (its fake model answers in character and notes what follows "husk"):
a persona made through the page, portraits made and chosen, a voice chosen and heard, a chat with the greeting,
the name and picture over each answer, a note written, the answers read aloud as they came, the speaker under an
answer, the Memory tab refusing to save over a new note and saving on the second Save, the chat list's picture, the
phone (no sideways scroll); no page errors. NOT seen on the VM: item 94.
0.75.0, Søren: "I need to be able to give my persona tasks... like: At 7PM every monday, Prepare a social media
post with a picture or video about something.. a comment on the news, that resembles the personas opinions, an
exercise statement, a breakfast picture and quote.. and then list the posts for me to review" - and "i have a lora
for her". Persona tasks and posts (DESIGN §8 "Persona tasks and posts"): a task's days and time, its own archived
chat with the persona, the tools the task needs and `post_draft`, the post kept as a draft for the owner (the
Personas page's "Posts to review", the persona's Posts tab: change, approve, copy, download, another, discard).
Nothing is published. `image_generate` got `me` in persona chats: a picture of the persona with its LoRA, else an
edit of its portrait. Tests: tests/test_persona_tasks.py (15). The independent review (a separate agent) was
stopped part-way by Søren; the problems its probe tests had shown were fixed, each with a test that fails without
the fix: after days off the oldest missed time was taken, so nothing was made up for (now the newest); a task chat
kept the persona's notes from its first run for good (now each run starts from the notes as they are); a task with
the web waited for the internet question nobody was there to answer; one task that failed to start stopped the
others that minute, and Make one now could race the schedule; a run a restart cut off left its question in the chat
and the task silent; `me` was offered with no model that edits; a run started in a chat the owner was talking in;
a second post_draft in one run made two posts; a video task was accepted with no video model; a persona could be
deleted while its task worked; changing a task's words moved a due time a week on; a handed-in video was read on the
event loop. The review's remaining checks did not run - nobody has gone over this as a whole with fresh eyes. In
Chromium against the dev server (its fake model makes a picture of itself and hands in a post when it reads
"Scheduled task"): a task made through the page, Make one now, the post with its picture made from the portrait,
the review list, the text changed, approved, the task's chat, the phone (no sideways scroll); no page errors. NOT
seen on the VM: item 95.
0.75.0 on the VM, Søren: it worked, once Gemma 4 31B's context was lowered from 256K (its 10 global layers keep
42.5 KiB a token at q8_0: 10.6 GiB at 256K, which did not fit beside the 17.4 GiB of weights). His screenshot: the
news task done alone by Gemma 4 31B (U) - a picture of Laura and a Danish post in her voice, handed in and approved
(part of item 95). 0.76.0, Søren: "Are there tools where i automatically can upload to
platforms, like Instagram, tiktok ... when i approve the post?" - "have the Hub post there directly ... Post to
TikTok by hand with Download for now", "the labling is done in the profile text". Persona posts on Instagram (DESIGN
§8 "Persona posts on Instagram"): the owner's Meta app (ID and secret on a persona's Posts tab), the persona's account
connected through Instagram's sign-in (the callback public, vouched for by its state), the token in
data/personas/<id>/instagram.json and renewed by the schedule, Approve and post: the files made ready (JPEG 4:5 to
1.91:1; a video re-encoded for Reels by ffmpeg in the sandbox) and fetched by Instagram through two-hour signed links,
a post, a reel or a carousel - published once (the container kept before it is published and asked about when
anything goes wrong after, also at the next start). Tests: tests/test_persona_instagram.py (11) against a fake of
Instagram's API that fetches the links from the Hub. An independent review (a separate agent) found a post could be
published twice (a stop or a lost answer after media_publish, then Post again), a renewal in flight undoing a
disconnect, a 500 for a signed link with a non-ASCII signature (media.py had it too), reels under 3 s, /me possibly
in a data list, edit lists in the reel and polling faster than Meta recommends: all fixed, each with a test that fails
without the fix (the reel's length and edit lists checked with a real ffmpeg 6/7: 2 s and 1.5 s clips come out 3.27 s,
no elst, moov first, 30 fps, AAC). In Chromium against the dev server (--public-url https://hub.test; Instagram's
sign-in page stood in for by a redirect to the callback): the app saved, Connect and back to the Posts tab, Approve
and post asks once more, Posting, On Instagram with its link, the phone (no sideways scroll), dark; no page errors.
Søren also asked "What about facebook ?": answered (a Page, not a profile; the app must be Live or the posts are seen
by its roles only); not built. NOT seen against Meta: item 96.
0.76.1: setting up his Meta app (made 4 November), Søren's dashboard said "API setup with Instagram login is not
available for newer apps - Your app uses API setup with Unified login instead" - 0.76.0's sign-in could not work for
it. Unified login (DESIGN §8, "Unified login (0.76.1)"), after Meta's "Get started with the Instagram API with Unified
Login" page: with a configuration ID in the settings, Meta's dialog (config_id, prompt=login), the code swapped at
graph.facebook.com for a system-user token, /me/assigned_instagram_accounts, posting through graph.facebook.com; no
renewal for that token. Seen on his screenshot of the dashboard: the configuration's token is a "System-user access
token (SUAT)", expiration "Never", assets an Instagram account (an ad account optional), permissions ads_management,
ads_read, instagram_basic, instagram_manage_messages, instagram_manage_comments, instagram_content_publish; the
redirect URL https://hub.slq.dk/hub/api/personas/instagram/callback saved. Tests: tests/test_persona_instagram.py (12);
in Chromium against the dev server the same check as 0.76.0's with a configuration ID (the dialog stood in for). Not
reviewed by a separate agent (the posting is 0.76.0's, reviewed; the new part is the sign-in and the API's host).
tests/test_training.py::test_the_trainer_stops_a_job failed in two full runs that day and passes on its own (three
runs of the file): the fake ai-toolkit was still "stopping" 10 s after SIGINT under the suite's load - not looked into.
0.76.2: Søren's configuration made (ID 1816854056024329, "Instagram Login Compatible", the token "System-user access
token (SUAT)", expiration "Never"); the dashboard's own Login URL begins
`https://www.facebook.com/dialog/oauth?client_id=1093705243490654&config_id=1816854056024329&display=popup&override_default_response_type=true&re...`
(the rest cut off in his screenshot): the Hub's dialog URL now sends override_default_response_type=true as well
(display=popup is left out - the Hub's page goes to the dialog itself, not a popup).
0.76.3, Søren: "i cant seem to get this video made" - Laura's task "Lørdag aften påklædning" (a 2-s video). His chat
293 export and ComfyUI's log (`docker logs slq-hub-comfyui`, 13:15-13:17): every 2-s clip from her picture (the 5B
Turbo, 864x1056) sampled its 4 steps and then ran out of memory in VAEDecodeTiled - five times - "Tried to allocate
6.75 GiB ... 6.42 GiB is free ... 15.16 GiB is allocated by PyTorch"; the log shows why: the text encoder unloaded only
partly for the 5B ("Unloaded partially: 1936.48 MB freed, 4483.00 MB remains loaded"), again for the VAE (2723 MB
left), the 5B (9536 MB) kept, the VAE given "4658.41 MB usable" by ComfyUI's estimate, the allocator's two tries at
7,247,757,312 bytes with 3.26 and then 6.89 GB free; after it "Got an OOM, unloading all loaded models". His first
run's 5-s clip, made right after a picture of hers, decoded. Twice the next try found ComfyUI not answering for 300 s,
and once the model supervisor too (10:49-11:04 and 11:44-11:53; their logs not seen). The fix (DESIGN §8 Video): a
decode short of memory is done again at once in 256-px tiles - ComfyUI v0.42.3's executor (execution.py read at the
tag: `unload_all_models()` on an OOM, outputs kept in `caches.outputs`; only `free_memory` resets them) re-runs only
the decode for the same graph with the decode changed. Tests: tests/test_video.py (the fake ComfyUI fails a given
prompt and checks a LoadImage's file is still there), each part failing without the fix. NOT seen on the card: that the
second try decodes (the cache and the room after the unloading), and how long a 256-px decode takes; why ComfyUI stopped
answering after an OOM (item 56's question again).
Seen on the card 2026-11-04 17:17-17:19 (0.79.0, ComfyUI's log from the System tab's Download): Lørdag aften's 2-s clip
sampled its 4 steps in 10 s, the 512-px decode ran out of memory as before (7,247,757,312 bytes, 6.4 GiB free), and the
Hub's second graph 3 s later loaded only the VAE ("16752.00 MB usable") and decoded in 256-px tiles: "Prompt executed
in 79.33 seconds" - the cache held, the clip was made. ComfyUI answered at once after the OOM this time.
0.77.0, Søren (to "I can also add ComfyUI's log to the System tab next to "main", so you don't need SSH next time"):
"yes do that". ComfyUI's log in Settings -> System -> Logs, with Download (DESIGN §12 "ComfyUI's log"): its container runs
ComfyUI under services/comfyui/logpump.py (PID 1, ComfyUI its child), which passes all of its output on to docker logs
and writes it, each line stamped, to data/logs/comfyui/comfyui.log (.1 past 10 MB); the Hub reads the file
(app/gpu/comfy_log.py). All of the output and not ComfyUI's `--verbose LEVEL FILE` log, because his log of 13:15-13:17
showed the decisive lines - `HIPCachingAllocator.cpp:3935 ... OOM` - are not logging records (read in ComfyUI
v0.42.3's app/logger.py and main.py at the tag). The folder: install.sh and the updater's FOLDERS (uid 1000, before
the containers start); the compose mount; the image copies logpump.py, so update.sh's build makes a new ComfyUI image
(its last layers). Tests: tests/test_comfy_log.py (11) - the pump run for real with a stand-in ComfyUI (colour, a bar
redrawn with carriage returns, a C++-style line to fd 2): docker logs gets all of it in order and the exit code is
ComfyUI's; a crash's last lines (3000 lines, then abort) are all in the file with "stopped by SIGABRT"; SIGTERM
reaches ComfyUI, also with the pump as PID 1 in its own PID namespace (`unshare --pid`); something left holding the
pipe does not keep it up (out in about 2 s); a log that cannot be written (no folder; /dev/full) costs only the file;
the cap and the reading across both files; the route (none yet, the last lines, the download, a person refused); a
link or a pipe put in the folder is not read, nor more than 16 MB of a file. Each part failed without it (10
mutations). A separate agent reviewed it (and ran the pump as PID 1, with a full disk, a root-owned /logs, a 13 MB
line): one finding - the reader followed links, so code inside ComfyUI could have put one to the Hub's
/proc/self/environ into a download - fixed (O_NOFOLLOW, plain files only, 16 MB at most). The real start.sh run here
as PID 1 (`unshare`) with a stand-in main.py: the flags with COMFY_ARGS reach it, its exit code comes back, the log as
above. In Chromium against the dev server (his log replayed through
the pump, both files): the button beside "main", the box opening at its end, Download (a .log of both files,
688 lines), no Download before there is a log, desktop dark and phone light; no console errors. NOT seen on the VM:
item 97.
0.78.0, Søren: "there are often issues with her hands in the pictures i make in persona... Mostly small details, but
enough to make it seem unreliable", then two of Laura's pictures (klein 9B (U), her LoRA instalorry at 0.7,
1024x1280): "the glass in her hand looks off" - enlarged here, the glass she holds has a second stem down to a foot on
the table (two glasses grown into one); "the door id blocked by a window" - the doorway behind the open door is glass,
with its own handle. Her hands themselves were right in both. Measured on the card the same afternoon, in a chat:
the same prompt and seed with klein 9B (the standard text encoder) gave practically the same picture, the glass
wrong again - so not the uncensored encoder; with klein 9B base (downloaded for it; 20 steps, CFG 5) the glass was
right but she had a third hand (item 88's question, one picture); then at Effort Extra the check by Gemma 4 31B (U)
said "woman has an extra hand resting on the table next to the strawberries" - caught. A persona never runs at
Extra, so: Check pictures, a persona's switch (DESIGN §8 "A persona's pictures checked"; `media_check.persona_checks`),
and the seeds on the line under a picture (`made_with.seeds`; he could not find the seed - it was only in the step's
result). Tests: tests/test_media_check.py (a persona chat at At once with the switch on: the picture checked, made
again, the second shown with its seed; off: not checked), tests/test_loras.py (the line's seeds); each part failed
without it (4 mutations). In Chromium against the dev server: the switch in the Who tab, saved; "Made with Qwen-Image
2.1 Turbo · seed 1971709615"; no console errors. NOT seen on the VM: item 98.
0.79.0, Søren: "should i train my lora on base instead ?" (it is: every klein 9B training uses klein 9B base), then
"can we add a second lora to the tasks ? If i want to add filter or something like that". A task's own LoRAs (DESIGN
§8 "A task's own LoRAs"): up to three with their strength, on every new picture its chat makes after the persona's
LoRA (agent/tools/images.py `_task_loras`; personas/tasks.py `_task_loras` checks them). Tests:
tests/test_persona_tasks.py (refused: an unknown LoRA, four, a strength that is no number; kept once each and in
range; kept when a change does not send them; the task's run: her picture with her LoRA and then the task's, both
trigger words, a picture without her with the task's, the model told; her chat outside the task without it), each
part failing without it (6 mutations). In Chromium against the dev server (its LoRAs Far and Tegneserie, Far hers):
the form offers Tegneserie alone, the strength, Save; the card's "Tegneserie ×0.5", desktop light and phone dark; no
console errors. NOT seen on the VM: item 99.
0.79.1, Søren: "I could not make the bed picture" - his ComfyUI log (Download, 17:50) and chat 292's export. ComfyUI
made the picture both times (klein 9B base, 17:07 and 17:46, no error); the post was never handed in. Gemma 4 31B's
call `image_generate` had `save_as`: 'sunday_morning_news_vibe.jpg`}<tool_call|><|tool_call>call:post_draft{media:['
(a backtick where Gemma 4 closes a string with <|"|>, so llama-server read on into the next call); the picture was saved
under that name, post_draft asked for sunday_morning_news_vibe.jpg three times, the loop guard ended the turn. The
16:46 run, with the 16:07 call in its history, made the same slip with the same text (its context.json carries both).
The ten runs before, 09:35-12:03 UTC in the same chat, were right. Fix (DESIGN §6 "Another call's start leaked into an
argument"): cut at Gemma 4's markers in what the model sends, and in the history it is sent. Tests:
tests/test_leaked_calls.py (his strings; the run of chat 292 again hands in its post; the stored chat's history comes
back clean), each part failing without it (4 mutations). NOT seen on the card: the next run of that task (in chat
292, whose history still holds the two broken calls - sent clean now); whether Gemma 4 slips like this elsewhere - the
model server's log says "a call's start leaked into its arguments - cut" each time.
0.80.0, Søren: "There are just way to many anatomi errors on the generated pictures" - a screenshot of Laura's post and
chat 288's export (Hub 0.79.1). Its three pictures, enlarged here: autumn_cozy (9B (U), ×0.5, 30 steps - `klein_steps`
stood at 30, above the field's 20): both hands right; walking_autumn (base, 20 steps, CFG 5, ×0.6): one hand right, the
other's fingers fused to about three; recovery_morning (base, ×1.1): five fingers in a row on the mug and a thumb,
thighs too big, speckled fabric. What the export showed: Check pictures off in all three runs (the result still has
the BODIES line, which only a turn without a check gets; Gemma 4 said nothing and handed in); all three 1024x1024,
because Gemma 4 ended the prompt "1024x1280 portrait." and gave no width or height; both mug pictures both hands round a
mug, the last seated, and the prompts never said what the hands do (the persona's description had dropped the
families' hint); `klein_steps` 30 reaching only the distilled model; strength 0.5, 0.6, 1.1 from one post to the next.
Read in ComfyUI v0.42.3: above 4300 tokens BFL's shift is no longer raised for few steps (nodes_flux.py, DESIGN §8 "The
shift above 1.1 MP"), so 1024x1280 ran at mu 1.32 where 1024x1024 has 2.20. Notes on klein from the web (anecdotes, not
measurements): about 2 MP helps three-fingered hands, LoRA strength 0.4-0.75 and coherence lost above 1, seated poses
fail more than standing, an inpaint pass with the same prompt fixes most. So (DESIGN §8 "A picture with room for its
hands", "The hands up close"): 4:5 by itself and a size written in the prompt read, about 2 MP on klein for a picture
of the persona or for a task, the shift kept, what each hand does in the persona's description, the check's close look
at each hand, `klein_base_steps`, a word by Strength. Tests: tests/test_persona_tasks.py (a task's sizes: written,
wide, bare, square, big, a picture without her; her chat; only klein), tests/test_media_check.py (a hand with too many
fingers made again, what the close look was sent, right hands, no close look when the first found something, one that
stops leaves the first verdict; the boxes, the answers, the crops), tests/test_loras.py (the shift against ComfyUI's
numbers; the steps setting); each part failed without it (25 mutations). The crops on his three pictures with boxes
read off them here: five nails plain to see in crop 1. In Chromium against the dev server with those pictures through
two real turns: "Show the hands it looked at", the thrown try with its sheet, the warning at ×1.1, desktop dark and
phone light; no console errors. Not reviewed by a separate agent. NOT seen on the card: item 100.
Read but not acted on: `--reserve-vram 6` (0.73.1) keeps klein in fp8 in ComfyUI - `unet_dtype` converts only when twice
the model's parameters fit in 0.88 of the card less the reserve and 0.8 GB, 14.3 GB here against about 19 - and a
LoRA on fp8 weights goes through `stochastic_rounding` (model_patcher.py): a small change moves a weight a whole fp8
step or not at all, noise that grows with the strength. A lead for the speckled fabric at ×1.1, not for the bodies
(the complaints of 0.68.0 are older than the reserve). ComfyUI's log says which ("model weight dtype"); not measured.
0.80.1, Søren, on 0.80.0: "I dont think the latest picture is wrong. But it was flagged wrong" - a screenshot of "No post
was handed in." and chat 292's export. He is right. The run of 07:56 UTC (Hub 0.80.0, Check pictures on, ×1.1): three tries
of two hands round a phone, the first look "ok" each time, the close look "mistakes" each time, each with the one sentence
"more than five fingers and thumb together" - word for word the first item of 0.80.0's list, whose "together" reads as
both hands. Enlarged here from the 1280x1600 original, the kept try has four fingers and a thumb on each hand; the
two thrown tries' crops look right too. So 3 of 3 false, and the Hub's own "more than five is serious" could only
make it worse. Then the result said "offer to make it again", Gemma 4 did - "Skal jeg give det et skud til?" - and the
turn ended: "No post was handed in." What the run did show: its hand boxes are good (every crop shows the hands), the close
look took 3.7-6.3 s, a whole try about 100 s, the first picture 123 s with the switch to ComfyUI. Fixed: a hand at a
time and a grip as one crop (`which`, `_joined`, crops at 1024 px and tighter), six counts and seven or more does not
(two hands added up), "too many fingers" only with a six behind it, and the list no longer offers its own sentence
(DESIGN §8 "The hands up close"); a task's result says to hand in (`IN_TASK`, `BODIES_IN_TASK`), and the post carries
what the check found (`check`; DESIGN §8 "A task's post is never held back"); each `check` step keeps the model's
answer (1500 characters) - the export could only show the sentence, not the count, so what Gemma 4 counted on those
three is not known. Tests: tests/test_media_check.py (his sentence on two hands, one crop, not made again; the rules; a grip and
hands apart; the answer kept), tests/test_persona_tasks.py (all tries flagged: the post goes in with its note; no
offer without a check), each part failing without it (10 mutations). The joined crop on his kept picture looked at
here. In Chromium against the dev server: the note on the post's card, desktop dark and phone light; no console
errors. Not reviewed by a separate agent. NOT seen on the card: item 100.
0.80.2, Søren: "for the last many pictures, i seems like her torso just looms up from the bed... Her legs are not present,
even under the blanket" - a screenshot of the post from 10:52 and an export of chat 288, the Monday task, still running at
09:55 UTC; the bed pictures are chat 292's, read from its export of that morning. All 22 of its prompts, against small
sheets of its pictures: runs 6-8 say "one leg exposed", "a hint of her leg" and show legs; from run 9 "collarbones and
cleavage" and nothing below, and it is an upright torso on a flat duvet from then on, at base ×0.6, base ×1.1 and 9B (U)
×0.7 - neither the model nor the strength decides it, though the prompts all say "lying". Those 14 prompts differ by a
word or two: "say something new each time" did nothing for them. And chat 288's newest, on 0.80.1, ends "1024x1280
portrait." like its elders, with POSES in its tools (context.json shows it) and "never write a size in the prompt" in its
system prompt: Gemma 4 copies, so 0.80.0's hint never took. Fixed (DESIGN §8 "A task writes each picture prompt anew",
"Legs"): the prompts of a task's earlier runs are left out of what the model gets, the task's prompt and POSES ask for
something new and for the legs, a picture of the persona under a cover with no word of its legs gets a sentence that
asks for them, the check's list has a body that ends too soon. Tests: tests/test_persona_tasks.py (two runs of a task: the old
prompt gone, the post's words there, its own turn's kept, context.json the same; which calls; the placeholder refused;
the sentence, of her only, and when it stays out), tests/test_media_check.py; each part failing without it (12
mutations). Not reviewed by a separate agent. NOT seen on the card: item 100.
0.80.3, Søren, of 0.80.2's bed picture: "Much better... Can we do anything about her nipples that are visible though the
fabric ... They are slightly of center." Read from chat 292's export of that morning (none of the 11:49 run): all 14
prompts since run 9 hold the word, because the task says "no nipples"; none of the 22 passed `negative`. So the answer
given was that they should not show at all, as his task and Instagram say; placement is not a thing a prompt controls.
Built (DESIGN §8 "What a post may not show"): a task's picture loses the clause and has `POST_NEGATIVE`, `POSES` says
what must not show goes in negative. Tests: tests/test_persona_tasks.py (the clause gone, the negative in klein 9B
base's graph, the model's own kept, a chat untouched; the cut); each part failing without it (7 mutations). Not
reviewed by a separate agent. NOT seen on the card: item 100.
0.80.4, Søren, of chat 298 (Hub 0.80.2, task "Selfpleasure photi"): "the 3rd hand here is not good... Otherwise very
good picture for the subject". One hand on the bed, one on her stomach, one on her thigh. The export has the check's
words at last: first look `"arms": 2, "hands": 2`, two boxes, verdict ok; close look five digits on both, both right.
It counted what a person has, and the close look saw only what the first look pointed at. MediaPipe's HandLandmarker,
tried here on all 26 pictures that had reached this chat, found 3 on exactly the two with a third hand (this one, and
chat 292's generated-hub_00647, which he had discarded), 2 on 17, 1 on 6, 0 on 1. A first try at removing doubles by
overlap alone took a hand off the second of those; same side and overlap keeps it, and still removes the one real double.
Built: DESIGN §8 "The hands are counted". The image's new layers were built in Docker here from python:3.12-slim with
the same commands (apt over HTTPS and the session's CA only for the build), and hand_count.py run in it as uid 1000
with no network on two of his pictures: the same boxes, 0.44 s. Site-packages grew by 129 MB. The full image, frontend
stage included, was not built. Tests: tests/test_media_check.py (a third hand found and made again, no close look on that try, the
detector's boxes in the close look, nothing to say changes nothing, the rule, each hand once; no model, no JSON, an
abort, a hang; the real thing where MediaPipe and the model are, run here); each part failing without it (11 mutations).
Not reviewed by a separate agent. NOT seen on the card: item 100.
0.80.5, the outage above: tools/hub_update.py refuses to start with under 6 GB free for the Hub (`shutil.disk_usage` is
f_bavail, without root's reserve), checks again after the build and the wait, before anything is stopped, and then
puts the code back and prunes what the build left; a start that fails on a full disk says so. tests/test_hub_update.py;
NOT seen on the VM. The Hub does not warn of a low disk itself: Settings shows the free space where models are chosen.
0.80.6, chat 299: the detector, run here on its three pictures, found one hand on the kept one, which has three (one on each
arm, one on a thigh). The opposite of chat 298: there Gemma 4 missed the third hand and the detector found it; here Gemma 4
said "hands": 3. Four overlapping parts found all three, and one part took a shoulder in chat 292's generated-hub_00610
for a hand, seen on a crop of it. A stricter confidence on the parts (0.7) and a second part agreeing gave the same
counts; the second part needs no second detector. Counted the way the Hub counts, with the real worker in its own
process, on the 35 different pictures here: none on 2, one on 7, two on 23, three on 3, the three with a third hand. A
small sample with few positives. tests/test_media_check.py (chat 299's and chat 292's boxes as measured, a grip, a part's
box in the whole picture, the parts overlap); each part failing without it (10 mutations). `test_the_hand_count_itself`
needs MediaPipe and did not run under pytest here; the worker was run by hand instead, 0.56 s a picture with start-up.
Not reviewed by a separate agent. NOT seen on the card: item 100.
0.81.0, the claude.ai project chat of 2026-11-25 (above): GitHub for the assistant. The token never enters the sandbox:
the Hub keeps a bare mirror per repository in data/git (it alone writes there; git in the Hub's image now), runs git
only there and in throwaway repositories of its own, with the token as `http.https://github.com/.extraheader` in git's
environment; the sandbox mounts data/git read-only at /hub-git and clones from it, so a working copy's origin is the
mirror. git_push reads the branch's commit from the working copy's files without following links (`open_inside`),
pushes it from a scratch repository that borrows the working copy's objects, refuses the default branch, a
non-fast-forward and nothing-to-push before asking, and the card shows the commits and the diffstat (`Tool.preview`,
new: run before a tool asks; an error there asks nothing). A clone's files go into the turn's before-snapshot, so the
files card and the review show only what the turn changed. Node.js 24 copied from node:24-bookworm-slim into the
sandbox in layers at the end (the archive's 18 stays in /usr/bin): the game's self-test fails on 18
(`performance.now` read-only), 1,885 checks pass on 22 - run here. Built in Docker here: the sandbox's new layers on
ubuntu:24.04 with the archive's nodejs - `node` v24.22.3 from /usr/local/bin, npm and npx 11.19.1, corepack, the
archive's v18.19.1 left in /usr/bin - and the game's self-test in it as uid 1000 with no network: 1,885 checks OK in
1 min 46 s; the Hub's git layer on python:3.12-slim (Debian 13: git 2.47.3), the config in the environment and
`protocol.allow=never` refusing file://; a mirror mounted read-only clones and fetches as uid 1000 there, `git push`
in the clone prints the push-with-the-git_push-tool path, and a mirror owned by root is refused ("dubious ownership")
- so data/git must be uid 1000's, which the updater makes it (FOLDERS). It leaves data/git out of the backups and
keeps it in a restore. Tests: tests/test_git.py (10, against bare repositories as GitHub and a fake API, with a
sandbox that runs its commands for real), each safety rule failing its test when taken out (6 mutations); the full
suite passes (744). The approval card and Settings → Assistant → GitHub seen in the dev server (tests/devserver.py,
"push the game": a faked plan and push). Not reviewed by a separate agent. NOT seen on the VM: anything of it, nor
anything against the real GitHub.
0.82.0, the same chat, at 08:05: Forgejo on his Proxmox instead of GitHub, "Forgejo er master". The git module is
`app/agent/gitserver.py` now (github.py is gone): a `Server` (github | forgejo, its address, the token) from Settings →
Assistant → Git server (section `git`: server, url, token; `GET /hub/api/git[?check=true]`), mirrors per host in
data/git/<host>/<owner>/<name>.git, the tools' texts naming the server (`Tool.dynamic`), Forgejo's API (`/api/v1`,
`Authorization: token`, `limit`, a pull request open already found by `head.ref`), http allowed only for an http
Forgejo address (Settings warns), a clone from the other server refused, ask-first keyed on the server's host. The env
fallback (GITHUB_TOKEN) is gone. Forgejo's API was read in its docs and source (token scopes: repository covers pull
requests; a second identical pull request is 422 "pull request already exists for these targets"); no real Forgejo
here. Tests: tests/test_git.py (14; the whole way, an open pull request and ask-first on both servers). The dev server
fakes a Forgejo for the card. NOT seen on the VM, and no real Forgejo yet.
0.83.0, the same chat, at 10:28: Forgejo's users from Settings (his Forgejo is at git.slq.dk). `gitserver.admin()`
(Forgejo, a valid address and `git.admin_token`; None otherwise, and never used by a tool) and `list_users`,
`create_user`, `block_user` behind `/hub/api/git/users` (GET, POST, PATCH `{username}`; owner-only: gate.py's
MEMBER_ROUTES do not list them), with `AdminError` carrying the page's status (400 not set up or a bad name, 404,
409 for Forgejo's 422, 502 for its refusals - 401 the token, 403 the scope). The password: 24 characters from
`secrets` with every class, `must_change_password` and `send_notify: false`, in the answer only. Block looks the user
up first (`GET /users/{name}`) and refuses an administrator: a blocked account's tokens stop working, the Hub's admin
token included. `GET /hub/api/git` has `admin`. Settings: the admin token field, ForgejoUsers and AddForgejoUser.
Forgejo's API from its documentation and source only. Tests: tests/test_git.py (17: users listed, made, a name taken,
blocked and allowed, an administrator not blocked, the admin token in no tool call or model request, a person's
login 403 on the git routes). The dev server fakes the admin API (three users): the panel, Block, Add a user with its
password, and a name taken (Forgejo's message in a toast) seen there. NOT seen on the VM; no real Forgejo.
0.84.0, the same day at 13:51: a project's repository, and SLQ Sync out ("Next session" above; DESIGN §7).
`app/projects/repo.py` (`Repos` in hub.extras["repos"]: link, unlink, forget, sync, the timers; `copy_in`, `copy_out`
and `open_folder` doing the folder with dir file descriptors and `O_NOFOLLOW`), `repo_routes.py`
(`/hub/api/projects/{id}/repo`, `/repo/sync`), `store.CHECKIN_HOOKS` (Workdir.checkin calls them; the startup hook
`bind_repos` puts `Repos.changed` there), `store.set_settings`, gitserver.git's `work_tree` and `env`. The agent:
`before_turn` before the turn's snapshot, `turn_ended` in its `finally`; `prompt.repo_text` in the folder's lines;
tools/git.py's `_available` says no in a linked project. Out: `projects/sync_routes.py`, the sync-token and
sync-client routes, auth's sync tokens (the table stays for a step back), syncstore's `checkin`, `changes_since`,
`in_view`; the gate answers `/api/sync/*` 410. UI: Settings -> Repository and the top bar's `RepoBar` in
ProjectView, the "Sync to a PC" tab gone, the new-project dialog's folder text, the help page. Tests:
tests/test_repo.py (13), tests/test_history.py (was test_sync.py, 6 left), test_people's person checks; 8 mutations
of repo.py caught (the folder or a link in it followed, the delete guard, the conflict branch, a changed file
overwritten, a link from the repository written, a big file taken in, a link on the way of a write). The dev server's
git server has bare repositories (`data/dev-remotes`: adminsorenlyder/SLQ-Game-Lobby with a game, and an empty one):
Link, edit, Sync and the commit seen there with Chromium. NOT seen on the VM; no real Forgejo.
0.83.1, the same day: the update to 0.83.0 filled the VM's disk (above, "Next session"). tools/hub_update.py:
`to_build(old)` - per service from `compose config --services`, its `build:` section read from the compose file
(`build_block`, comments left out) and its context's paths (`build_paths`, relative to deploy/; the Hub's is the
repository), built when the section differs from `git show old:deploy/docker-compose.yml`, `git diff --quiet old HEAD
-- <paths>` says changed, or it has no `:latest` image; None (build all) when compose or git cannot tell, and
`build_all` in the update's state for --force with nothing new. `run(..., watch=True)` runs the build through
`watched`: Popen, a look at the disk every 2 s, SIGTERM (SIGKILL after 30 s) and `LowDisk` below MIN_FREE, which
`_finish_update` answers like a failed build plus `docker image prune -f`. Tests: tests/test_hub_update.py (+4:
what each image is built from, read from the real compose file; only changed images built; a build argument
changed; a missing image; a profile off; --force and the cases it cannot tell; the build stopped at the first look
under 6 GB, exit codes passed on, an unreadable disk, Ctrl+C killing it; the update answering a stop), 7 mutations
caught. Rehearsed: `to_build` against this repository's history with the real `docker compose config` (0.80.2 ->
0.83.0: hub and sandbox built, llm, comfyui, speech, trainer kept), and `watched` with real processes (a `sleep`
stopped at 4 GB, an exit code of 3 passed on, Ctrl+C killing the child). NOT seen on the VM.

**It runs on the real hardware since 2026-10-22**: VM 222 on Søren's Proxmox
host, installed with `install.sh` 0.1.3. The self-test passed: database, GPU
(24.0 GB VRAM), all default models on disk, sandbox (Python 3.12.3, Node
18.19.1, tesseract 5.3.4) with its isolation (no Hub, no LAN) and internet,
web search (38 results), ComfyUI (`cuda:0 AMD Radeon RX 7900 XTX : native`,
torch 2.14.1+rocm7.14), Qwen3.8-27B answering at 33 tokens/s (a short reply),
text embeddings (1024 dimensions). Web UI on the LAN:
`http://30.11.0.222:8080`, admin user `adminsorenlyder`. Since then:
hub.slq.dk serves the UI through Nginx Proxy Manager, and pictures are made
and edited on the card (chat 9, below). Not done yet: FamilyLog, and days of
uptime (see "The D3 problem").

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

## What has been checked, and how

| Area | Checked by |
|---|---|
| Real hardware | VM 222 (above): `install.sh` 0.1.3 end to end - stages `vm`, `config`, `system`, `gpu`, `build`, `models`, `start`, `selftest` - and every self-test line passed (image generation skipped). So the VM check's sysfs reads work on a real q35/OVMF VM with the card, amdgpu-dkms 31.60 builds and loads on 7.0.0-38, ROCm sees the card (`/dev/kfd`), the llama.cpp ROCm image and the ComfyUI torch build use it, and the sandbox firewall holds. |
| Scheduler | 14 unit tests: priorities, aging, slots, affinity, leases with in-lease switching (two leases that both want ComfyUI, a full residency), cancellation, preload, a crashed model server noticed and loaded again. |
| Model APIs | 29 tests against a fake llama-server: Ollama (chat, generate, show, tags, embed, key in the path, `HEAD /`), OpenAI (chat, stream, tools, images, the extra fields of `/v1/models`), Anthropic (messages, stream, tools, thinking), LAN guard, CORS, key priority, the `/chat` route, the home network for keys, keys that work away from home (through the proxy only - not from a direct outside peer or the sandbox; a wrong key from outside gets the same 403; an address list still applies; last used only once let in; switched back), every key from outside still only through the proxy. |
| Agent | 62 tests: plain turns, the files a turn made or changed (by a tool and by a command; scratch files removed again, `.hub` and untouched files left out; newest first) as a run step, served for the card (a range for the player, a download, PDFs without the sandbox CSP), the folder snapshot's ignores (node_modules, `.pyc`, links) and its limit, the local time each user message was sent (in the message, the same text in later turns; summer and winter time, `TZ`), tools in chat and project folders, revisions, stopping (in a tool and while writing), retry/edit, SSE replay, messages sent while a turn works (read after a tool step, while the last answer is written, after the end, with Stop), attachments, project files put in a message (text inline and fenced, too big or binary as pointers, pictures as images, refused paths, the pointer once the message is old), image generation switching the card and back, MCP over HTTP (approval, always-allow, masked secrets) and over stdio in the sandbox, MCP on demand (0.85.0: only mcp_tools and mcp_call in the request, their listing, description and errors, mcp_call's arguments three ways, the schema with a tool's first failure, a call by the tool's own name), the error that says what fills a request too big after the refit, escalation (explicit and automatic), subagents, compaction (and a summary request that fits the context: 40 big results before the new question, 8K context), a long single turn that stays inside a 14K context (12 results of 9,000 characters, tool definitions counted), the loop guard (the same search refused, a failing read retried once then refused, the forced answer without tools and its notice, repeats with new words, the same bash step three times, a read after an edit running again), hand-over to the stronger local model (a loop, three failed calls, the escalate tool; the card switches within the lease; its own system prompt and note, no reasoning of the other model; nobody to hand over to; local first, then the cloud), what each step was sent and why it stopped, a model's own thinking and sampling, system prompts stored once and removed with the chat, the note when a picture call names another model than the chat's, skills, memory, artifacts. |
| MCP import | 19 tests (0.86.0): one remote server in seven clients' words (Cursor, Windsurf, Gemini CLI, Codex's TOML, `claude mcp add`, amp, a README block with a comment and a trailing comma), a key in a command line moved into the environment (four forms), VS Code's inputs and settings fragment, Zed, a bare URL, `add-json`, what cannot run (Docker, Go), `/sse` and `localhost` notes, a path on another computer, a host to fill in, `mcp-remote` replaced by its URL, unique names and servers set up already, the command line run through bash with `$HOME`, backticks and quotes left as text, the catalog, the routes (no secret in their answers). |
| 3D editor (0.87.0 - 0.95.0) | 20 tests (`tests/test_design3d.py`; geometry.ts runs in node 22.6 or newer, the builds need manifold3d in the venv and manifold-3d in frontend/node_modules - skipped without): the font the same in both places and in the sandbox image, both readers' defaults and problems, the same solid from the editor and from hub3d (triangle count, volume to 1e-9, box to 1e-4 mm) for five designs with every shape, æøå, nested holes, meshes that are and are not closed, and `hub3d format`'s example; mirroring, turning and scaling keep the shape (a text's auto width too); `hub3d design`'s report and files; Point at's words equal the prompt's and the format's; sandbox paths read as the Hub reads them. 0.88.0: outlines
(holes, scaled, turned, mirrored, either way round, crossing themselves) and repeats (round, an angle, a row, of a hole,
nested) built alike in both - with the snowflake and a group of solids alone at the top -; a repeated part or group
moved, turned, grown and mirrored keeps its solid; what a solid stands on (rods 15 %, a flat plate 100 %, the editor's
numbers equal hub3d's) and a design below or above the plate; guessed keys and shapes said once. 0.89.0: the fonts the
same in both places, every file in the index and the index's families both readers' (and their alias tables); text
in every family, bold and italic, aligned, spaced, standing up, mirrored and cut through a plate built alike (the
measured width, height and capitals too); odd text options read alike (OpenSCAD's font names, unknown fonts, align,
spacing out of range, no width and no height) and written back; left, right and centred lines and the spacings
measured in font units, Python's contours equal to the last bit; Letters, a new text keeping the capitals, a stretched
box kept; a flat design drawn straight down with its letters showing, and its report's text line. 0.91.0: 17 designs
with fillets and chamfers built alike (boxes with mixed edges, ball corners, all as the radius box, wedges turned and
mirrored, cylinders round and elliptic, cones, outlines with holes and repeats, sizes too big, names it does not know)
and their readers' problems; edge names as written, which name wins (ties too), the nearest edge on a turned, mirrored
and repeated part; the two edge tables equal. 0.92.0: edges treated as picked (a face's, all, none, one taken off, a
resize keeping the rest; a wedge's slope, rims, corners), 800 random plans written by `compactEdges` reading back the
same, hub3d reading them as planned, `edgeLines` where the edges are drawn (turned, mirrored, a repeat's copies);
Letters apart in seven designs (two lines aligned and spaced, bold italic, stretched, turned and mirrored, joined
script, repeated, a hole) - the same volume and box, nothing more in union with the text, the saved letters built alike
by hub3d. 0.95.0: a hole's lines inside or at an opening alike in both for ten designs (a pocket, one far out of the
top, a shut-in void, turned and mirrored, a slot across the top, drilled holes in a row, a ramp, outline pockets
inside and out of the side, a hole group); the inside ones filleted keep less than the lip a fillet on all leaves; the
point-in-solid test against 3000 points worked out by hand; the ray's nearest point of a line; `hub3d design`'s lip
warning; the spare-parts box and drilled holes, a ramp and a hole group's slot with fillets built alike. In the dev
server ("key tag", "bigger hole", "snowflake", "name plate", the spare-parts box) with headless Chromium: the whole
flow, see "Next session". |
| SLQ Sync (gone in 0.84.0; tests/test_history.py keeps the history's 6) | 8 tests (one: writes never follow a symlink planted in the folder), including a round trip with the real `slq_sync.py` client from the SLQ Companion repo against a live server (clone, both-way edits, a conflict, its release). Skipped when that file is not next to this repo. |
| Libraries | 5 tests with keyword-hashing fake embedders: text and page-image indexing, fused search, re-ranking, replacing and deleting documents, GPU indexing through the queue, broken files. |
| Web UI | `tsc` + `vite build`; every page and the main flows clicked through in Chromium (Playwright) against `python -m tests.devserver` (the Hub with fake services): sign-in, chat with markdown/maths/code, tool strip, artifact panel, approvals, subagent, image tool, projects (files, editor, settings, sync), libraries, all settings tabs, dark mode, phone width. |
| Files card (0.12.0) | In Chromium against the dev server ("jingle": its fake sandbox writes a real 1.2 s WAV and a PDF, then notes are written) (14 checks): three files listed newest first with folder and "new", the sound playing in the card (duration 1.2 s), Download saving `jingle.wav`, the PDF's Open aiming at the raw file served as a PDF without the sandbox CSP (headless Chromium has no PDF viewer), Open showing a file in the side panel, Add to chat putting it in the composer, the panel's player, the card after a reload, no sideways scroll at phone width, the buttons moving under the name when the chat is narrow beside the panel; a person's card (her `fib.py`): listed, downloaded from the device's store, Open showing the chat's files, no Add to chat. |
| Shell scripts | `shellcheck`. `create-vm.sh --dry-run` prints every command. `install.sh`'s VM check: 12 cases against fake `/sys` and `/proc` trees (card present or not, its audio function alone, a card asleep in D3hot, i440fx, bare metal, Secure Boot on, legacy BIOS, no AVX2, low space with and without LVM). The `amdgpu.runpm=0` GRUB drop-in, sourced the way `grub-mkconfig` does, appends to the existing command line. The `qm config ... hostpci` one-liner in INSTALL.md against a fake `qm`. |
| Self-test | Against `tests.devserver`: the chat line says "incl. loading" on a cold card and "already loaded" after a preload. |
| Add from Hugging Face | 6 tests (`tests/test_models_hf.py`), one of them the search by name (`/api/models` faked: words matched in the repo id, GGUF only, by downloads), against a fake huggingface.co built from the real tree of `unsloth/Qwen3.8-27B-GGUF` (fetched 2026-10-22: directories, a split BF16, an MTP draft, imatrix, two mmproj, LFS sizes) and the model-info `gguf` block: repo names and links, quant labels, grouping, the API (lookup, add with the context capped to the model's, download through the queue, the llama-server command line for a single file and a split, survives a restart, listed by `/api/tags`, removal of files and folders, refusals: gated, unknown, no GGUF, bad names, taken names, disk space). The dialog clicked through in Chromium against the dev server's fake repository. |
| Files in a message | Clicked through in Chromium at 1920, 1280 and 390 px against the dev server: + -> Project files opens the panel, the search finds a file, its + and the file bar's Add to chat put files in the message (chips in the composer, a count in the panel), sending creates the chat with the panel still open, the message shows the files and a click opens one; the project page's Files tab has no + buttons. |
| Image models from links | 5 tests (`tests/test_images_models.py`) against a fake Hugging Face (real safetensors headers, Range requests) and a fake Civitai (model and version API, a login-only download, the redirect to its storage): link parsing, the checkpoint check (SDXL, v-prediction, no text encoders, no VAE, refiner, SD 1.5, FLUX, LoRA), presets and their limits, lookup and add from both sites, the 401 that names `CIVITAI_TOKEN`, the token kept from the storage host, settings changes, removal (not while it is the Settings model), a chat with its own SDXL model (the graph, clip skip, tags, the SDXL size) and the tool description it gets. The dialog clicked through in Chromium at 1440 and 390 px. The three download tests, deselected in the 0.16.0 session for lack of disk (the guard needs ~12 GB), passed again on 2026-10-24 with 31 GB free, with the other two. |
| Phone chat page | 0.10.1: 20 more checks on iPhone SE and iPhone 13 (the Picture chip with its way back and the start text, four thinking levels for Qwen3.8 with an old "Think on" becoming Think, Think hard sent as `reasoning_effort: xhigh`, the on/off button for Qwen3.6, the level remembered per choice when switching back). Before: 34 checks in Chromium (Playwright) with iPhone 13 and iPhone SE (dark) emulation against the dev server: Settings (the page's address, Only the home network, Copy the phone link); connecting (a wrong paste, an unknown key, the link - the key is kept and leaves the address); a streamed answer (Bearer key, thinking off by default, the system prompt, the default model, the title); Think on; the history sent; a photo (shrunk to JPEG, sent as `image_url`); a picture (portrait size, kept as data); the viewer's Save link; Stop and Try again; two chats kept over a reload, with their photo and picture; delete; copy; away from home (a 403 from the LAN guard); a key switched off (said in the chat, then the key screen after a reload); the composer at 320 px. The requests Enchanted (`HEAD /`, Bearer, `/api/tags`, `/api/chat`) and Reins (key in the path, `GET` of the base address) make, replayed with curl; read from their sources (Enchanted 2026-07 and its OllamaKit fork, Reins 2026-10). |
| Sampling for added models | 2 tests (`tests/test_models_sampling.py`) and one more check in the Hugging Face test: the architecture read from a GGUF header (skipping a number and a string list before it; not a GGUF; missing), Qwen3-family values for a model added before 0.9.1 (from its file), with and without thinking; none for a llama model; an entry's own values kept; `--temp` and `--presence-penalty=` among the extra flags leave those values out. |
| Chat export | 7 tests (`tests/test_export.py`), one of them the model server's log without the vision models' position warnings: Markdown (thinking, tool calls and results, one section per turn, the turn line), the ZIP (every part; full tool arguments; the model card and safe settings - a cloud API key set in Settings appears nowhere in it; the picture as a file and linked in the transcript; context.json with the system prompt, history, tools and request, the picture left out; the event log with streamed pieces joined; the queue job of the run), 404/400/401, joining events, file names. Both menu items and the phone page's Export this chat clicked through in Chromium (downloads named after the chat, unzipped, the phone file has no whole key). |
| Settings 0.10.0 | In Chromium against the dev server (12 checks): the hand-over setting (Qwen3.8 27B by default), a model's Settings dialog (sampling prefilled from the card, thinking "Always think first" and a new temperature saved, "Use the model's own sampling" back to the card with thinking kept, the composer of a new chat following the model's thinking), Add from Hugging Face searching "Ornith 1.5 9B" (two repositories listed, a click looks one up, Q8_0 preselected for 9B, BF16 "twice the size of Q8_0"), and a live hand-over (Qwen3.6 35B-A3B repeats a web search, refused twice, Qwen3.8 27B answers; the notice live and after a reload; the footer names both models). |
| Keys away from home | In Chromium against the dev server started as if behind a proxy (`--proxy 127.0.0.1 --public-url https://hub.example.test --lan-host 192.168.1.10`; uvicorn without its own proxy handling, as in production) (16 checks): the Apps page and dialog text, "Where it works" hiding "Only the home network" when away, the phone link through the public address and the home-only link, the list's per-key choice, switching a home-network key to away removing that limit (and back), the phone page from outside (`X-Forwarded-For: 203.0.113.9`) with a home key ("not through ...", "The Hub sees this phone at 203.0.113.9"), Try again after the key was switched (the key from the link was kept), an answer from outside, an away key connecting straight away. |
| Real hardware, chat 15 (2026-10-24) | Søren's export, 0.13.4: "a 10-second intro to SLQ-HUB with a wild guitar solo of high quality". Ornith 1.5 9B called `sound_generate` (Stable Audio 3 Medium, kind instrument, a "wild electric guitar solo", 10 s) and `music_generate` (ACE-Step 1.5 XL Turbo, a band at 128 BPM in E minor, instrumental, 10 s) and mixed them with ffmpeg - two pieces with their own key, tempo and beat. The first music and sound on the card: Stable Audio 10 s in 8.5 s (6.5 s to the first step: the LLM out, the model in, the encoder; 8 steps 0.4 s; decode and save 1.6 s; 44.1 kHz); ACE-Step 10 s in 18.8 s (9.8 s to load after Stable Audio, the planner about 8 s, 8 steps 0.6 s; 48 kHz). Ornith back in about 9 s (6.7K tokens, no cache). Three ffmpeg calls failed on `-map "[0]"` (an unlabelled filter output; the error sat under 2 KB of banner and the graph JSON that ComfyUI writes into each MP3); the hand-over to Qwen3.8 27B worked - its first step 24 s (7.4 s to load, 10.8K tokens at about 1,000/s) - and it labelled the output. Then it deleted both parts, right before offering to change the mix. VRAM is not in the export, and the MP3 neither (the export had only pictures and attachments - 0.13.5 adds the turns' files). How it sounded: not reported. Hence 0.13.5. |
| Listening test, 0.13.3 (2026-10-23/24) | Søren played the 0.13.3 samples in Settings: Røst v3 Turbo with only its MLP layers in 8 bits ("Faster") and with every layer in 8 bits ("Fastest") both said wrong words; every Chatterbox sample still sounds English. Hence 0.13.4: no 8-bit weights and no borrowed decoder - every model at full weights with its own decoder - and Røst v3 Turbo first for Danish. Røst v3's 0.13.3 Faster/Fastest samples got no comment. |
| Listening test, 0.13.2 (2026-10-23) | Søren played the self-test's samples in Settings → Assistant → Sound (the same Danish sentence, seed 1). Røst v3 Turbo at Best (factor 3.92) "clearly best", Røst v3 at Best (5.82) next. Every Chatterbox sample sounds like an English speaker trying to speak Danish. Røst v3 Turbo with every layer in 8 bits (2.10) skipped a word; Røst v3 with every layer in 8 bits, with its own decoder (3.11) and with Turbo's (1.95), pronounced the first word oddly and sounded clipped, otherwise correct. Hence 0.13.3: 8-bit MLP layers only as "Faster" (the attention layers keep the speech aligned with the text), every layer as "Fastest" with the warning, and the advice to use Røst v3 Turbo at Best for Danish. |
| Real hardware, 0.13.1 self-test (2026-10-23) | `selftest --speech` on VM 222 (AMD Ryzen 9 5950X, AVX2 only, 10 threads), the same Danish sentence with seed 1, one line per setting (best / Turbo's decoder / Turbo's decoder + 8-bit, as 0.13.1 ordered them). Røst v3: 3.4 s of speech in 19.6 s, factor 5.75, T3 91 tokens at 6.4/s (14.2 s) and decoder 5.3 s; Turbo's decoder: T3 15.4 s, decoder 1.4 s (factor 6.16 - but only 2.7 s of sound came out of the same 91 tokens: listen); + 8-bit: 3.2 s in 7.4 s, factor 2.28, T3 85 tokens at 15.7/s, decoder 1.9 s. Røst v3 Turbo: factor 3.75, T3 11.0/s; 8-bit: 1.82, T3 26.4/s (faster than real time). Chatterbox Multilingual V3 with Resemble's repetition penalty: stopped by itself at 79 tokens (2.7 s) in both full-weight runs - factor 7.46, decoder 6.2 s, and 5.62 with Turbo's decoder (1.2 s); with 8-bit weights it ran to the ceiling (228 tokens, 9.0 s, the self-test's WARN). T3 on 5 threads as fast as on 10 (15.8 vs 15.7, 25.5 vs 26.4, 14.3 vs 12.9 tokens/s). So T3 is two thirds of the time on this CPU and 8-bit weights the big lever: 0.13.2 made 8-bit "faster" and the decoder "fastest". Samples not heard yet (`scp` without a destination, then the samples moved into Settings). |
| Real hardware, 0.13.0 self-test (2026-10-23) | `selftest --speech` on VM 222, every line passed: GPU 24.0 GB (11.1 GB in use with Ornith 1.5 9B loaded); the sandbox, its isolation and internet; **Landlock ABI 8** for people's code ("people's code stays in its folder"); web search; ComfyUI (torch 2.14.1+rocm7.14) and its folders; the speech service - the image built, torch 2.11.0+cpu on 10 threads; Røst v3: 3.4 s of speech in 20.4 s, a real-time factor of 5.95 (the first sentence 27 s with loading), with its Mic voice file (a float WAV, read by the new reader); Chatterbox Multilingual V3: 9.0 s of speech in 46.6 s (factor 5.18) for a 51-character Danish sentence - 9.0 s is exactly that sentence's token ceiling, so it most likely did not stop by itself (0.13.1: Resemble's repetition penalty 1.2 instead of Røst's 2.0, and the self-test says when a piece ran to the ceiling); Ornith answering at 60 tokens/s; embeddings. |
| Real hardware, chat 9 (2026-10-22) | Søren's troubleshooting export: FLUX.2 klein 4B made 3 pictures at 1024² in ~17 s (about 10 s to swap Ornith out and klein in, then ~0.45 s per step, 4 steps), Qwen-Image 2.1 edited one in 76 s (including the swap from klein), the LLM was back in 5-7 s each time. Ornith 1.5 9B (`ornith-1.5-9b-2`, probably Q8_0) generated 63-65 tokens/s, Qwen3.5 9B BF16 41 tokens/s; prompt processing ~2,000-3,250 tokens/s; a 1024² picture costs ~1,026 tokens for these vision models; the prompt cache reused 7,550 of 7,578 tokens between turns (none after a picture: the LLM was unloaded). |
| Tab rows | In Chromium: the old CSS gave `.tabs` 1px of vertical overflow (scrollHeight 42, clientHeight 41 - a scrollbar with Windows' classic scrollbars, reported by Søren); the inset-shadow rule gives none. |
| Compose | `docker compose config` (v2.40.3) with a `.env` written the way `install.sh` writes it: renders, and the admin password hash arrives intact. |
| llama.cpp | b11783 built from source (CPU): every command line the Hub builds parses; `--no-cache-idle-slots` (0.11.2) measured with that binary and a tiny model: a 3,997-token conversation whose state (1.02 MiB) was bigger than a 1 MiB RAM cache was dropped when a short request ran on the other slot (its next message reused 0 tokens and read 4,005), while with the flag - or with a cache big enough - all 3,997 were reused; the server's trace shows the idle slot saved to the RAM cache and cleared; the real supervisor started the real llama-server through the Hub's scheduler, runner and client with a tiny random model - load, streaming (the real chunk format), a killed server noticed and reloaded, unload. Embeddings (strings and `content` arrays) and `/v1/rerank` answer in the shapes the Hub expects. |
| llama.cpp b12973 (0.113.0) | Built from source on the CPU here (commit 59b7165, 3 December 2026; the ROCm image `server-rocm-b12973` exists on ghcr.io): every command line the Hub builds - Qwen3.8 27B, Qwen3.6 35B-A3B, the three helpers on the CPU and on the card, a Qwen4 model with the table flags and one with the owner's own - parses and stops only at the missing file (a misspelt flag is caught: "invalid argument"). With a tiny random llama model (two layers, Qwen3's special tokens, ASCII favoured by a logit bias) and llama.cpp's own Qwen3.5-4B and Qwen4-35B-A3B templates: Stop thinking through the Hub's `LlmClient.end_reasoning` after 20 pieces - `True`, the thinking ends with the Hub's budget message, the answer follows (both templates); without it the thinking runs to max_tokens; thinking off gives content only; an unknown completion `False`. The stream ends as the fake says (an empty finish chunk, then usage with cached_tokens and timings in one without choices); `/tokenize`, `/metrics` and `/v1/embeddings` (OpenAI shape) answer. Not checked: `/v1/rerank`, a real model, ROCm. On the VM (2026-12-04): the `server-rocm-b12973` image builds and starts, `--version` says `1.1.0-dev (build 12973, commit 59b716523)`; no model run on it yet. |
| ComfyUI | v0.42.3 on CPU with placeholder model files: all workflow graphs (Qwen-Image 2.1 generate, turbo, edit with 1 and 3 images, background removal, FLUX.2 klein generate and edit, ERNIE-Image and Turbo each with and without the prompt enhancer, Z-Image Turbo, Chroma1-HD with the default and a given negative, SDXL with clip skip 2 and tags and plain, and SDXL with every sampler and scheduler the settings offer: 41 in all) pass ComfyUI's own validation. Z-Image, Chroma and SDXL follow `image_z_image_turbo.json`, `image_chroma_text_to_image.json` and `image_sdxl_simple.json` (fetched 2026-10-22), including `TextGenerate`'s dynamic `sampling_mode.*` inputs. The ERNIE graphs follow the official templates (`Comfy-Org/workflow_templates`: `image_ernie_image.json`, `image_ernie_image_turbo.json`, fetched 2026-10-22). Tests: the graph shapes, and an agent turn with only Turbo downloaded (the enhancer's text comes back through `PreviewAny` into the tool result), the enhancer switched off, an edit with ERNIE chosen going to Qwen-Image. |
| MCP over stdio | A real stdio MCP server through the real sandbox daemon (`execd.py`): initialize, a server-to-client ping, tools, an 18 KB result. |
| Sound (0.13.0) | 18 tests (`tests/test_audio.py`) against a fake speech service and a fake ComfyUI: the catalog and downloads; no sound tools until a model is downloaded, then the voices with their labels read from float WAV samples (as the Røst files are); a Danish sentence spoken and saved (the request, the result, the card, the next free name); English going to Chatterbox with expressiveness and a voice memo converted by the sandbox's ffmpeg (the command, the copy removed, the voice kept for the owner); Røst Turbo's accent note and tokenizer folder; every error (unknown voice, missing or unreadable clip, bad extension, model not downloaded, the service's error, a 400, the service down); a song's graph; a song in a project under `audio/`, the Settings model, `save_as` as a sandbox path and as a folder; Stable Audio 3's prompt tags and FLAC; missing nodes; a person's sound and speech (the clip converted confined to her turn, ComfyUI's copy and history deleted, her voice not kept, a 300 s FLAC refused); a file too big for her device said so; both WAV readers (PCM of 8-32 bits, float 32/64, extensible, stereo, a LIST chunk, a stream's data size, refusals); the service's text pieces, limits, paths and voice cache; the compose service (no GPU, `models/` read-only, no CPU cap). The speech service itself (`server.py` in a venv with the pinned packages; torch 2.11.0 from PyPI on the CPU where the image has the CPU build of the same version) against random-weight models of both real architectures on 2 threads, 23 checks: MP3, WAV, FLAC and Opus that decode at the length it reports; the built-in voice; voice files as 16-bit WAV and as float WAV written by libsndfile (80-byte header) and by ffmpeg; a 48 kHz stereo clip resampled; a clip's voice kept only with `cache_voice`; a non-WAV clip refused; two paragraphs as pieces with progress; every refusal (empty, too long, format, a path outside the models, a model file as a voice, unknown family, a language it does not speak, a 0.5 s clip, Turbo's five seconds); a client that leaves (stopped after the piece in hand, free again); `/free`; a dropped model's memory handed back (4.4 GB loaded, 1.9 GB after `gc`, 0.84 GB after `malloc_trim`). ComfyUI v0.42.3 (CPU, placeholder files): all 26 sound graphs pass its validation (both ACE-Step models in each format, an instrumental waltz in an unknown language, Stable Audio 3 for every kind and format, 380 s); the Hub's client on real audio jobs (`EmptyAudio` → `SaveAudioAdvanced`) gets MP3, FLAC and Opus that decode at the right length, and `keep=False` deletes the file and the history entry. ffmpeg 6.1.1 with the clip command: an AAC voice memo (its first 30 s), an MP3 and a video's sound become 24 kHz mono WAV; a text file named `.mp3` and a playlist pointing to the web are refused. The updater's `ensure_folders` in a temporary root. In Chromium (19 checks): the models page's sound group with CPU/GPU tags, Settings → Assistant → Sound, the speech service in Settings → System, speech, a song and a horn in a chat with the card playing each, the tool rows, phone width. An independent review (a separate agent, the whole diff) found seven issues, all fixed: the Røst voice samples are 32-bit float WAVs (their sizes are exactly an 80-byte libsndfile header plus float samples), which Python's `wave` cannot read - every Danish request would have failed; a person's voice kept in the service's cache; `save_as` with a sandbox path landing in a nested folder; a long FLAC never reaching a person's device; a voice path read before its size was checked; the speech service missing from the status views; the docs. |
| Real hardware, chat 21 (2026-10-24) | Søren's export, 0.16.0: recreate an old game (Atomic Bomberman) from its .exe, with Qwen3.8 27B (Adv. NL) - JonathanColetti's Uncensored noMTP-Q5_K_M with its F16 vision file, a 65,536-token pool on two slots (unified KV). Step 14 of the turn: 48,596 tokens in (7,281 cached, after the turn's own trimming), about 2,800 words of thinking, then the whole game as one `write_file`: 16,940 tokens at 22.7 t/s (797 s) until the context was full (llama-server: `n_tokens = 65535, truncated = 1`), 31,400 characters into the file's content. The Hub answered that step ("not valid JSON") and compacted - its 1,239-token summary ran on slot 1, which first found the shared KV pool full and purged slot 0 - and at step 15 llama-server refused the request with a 500, `Failed to parse tool call arguments as JSON ... column 31400`: the cut-off call was still in the history. The run failed, and the next message in the chat would have failed the same way (the export's context.json still carries the call). The Hub's prompt estimate was 7% low (45,159 for 48,596), so it asked for 20,377 tokens where 16,940 fitted - not the cause: llama-server stops at the context's end either way. Hence 0.16.2. |
| Cut-off calls (0.16.2) | 18 tests (`tests/test_cut_off.py`) against the fake llama-server, which now refuses a history with a tool call whose arguments are not a JSON object, as the real one did in chat 21: chat 21's flow (a `write_file` cut off with 48,596 + 16,940 tokens of the context used keeps its first characters, the model appends the rest and the file is whole; the next request carries a readable stand-in; the result names the context's end and its numbers, shows the last characters in a fence and says to append; the chat's next message goes through, with the stored call readable); a bash call cut off at the limit for one answer does not run; arguments that are not JSON without a cut; `write_file` with append (to a missing file, to a folder); the prompt and the tool's text; `valid_arguments`; what a cut-off write keeps (an escape or half a `\u` at the cut, a split surrogate pair, append, a cut path, other keys); a stored 0.16.0 chat sent back readable. With the old history building, four of them fail on the fake's 500. Not tried against the real llama-server (no model file here) or on the VM. |
| Model order (0.17.0) | 4 tests (`tests/test_models_order.py`): the order through the API (the catalog's first: bundled, then added), `/hub/api/models`, `/v1/models` and `/api/tags` among the downloaded models, after a restart (the overrides file), a model added later last, a partial order (the rest after, as before), a removed model leaving the order, renaming and model settings keeping it; picture models too, apart from the language models; refusals (an unknown id, one twice, the aux group, another group's model, a bad body - nothing stored); a person sees the owner's order and gets 403 changing it. In Chromium 153 (`@sparticuz/chromium` from npm, with playwright-core: Playwright's own download is blocked here) against the dev server (9 checks): the arrows and the note, the first's up and the last's down disabled, Move up putting the second first, the Hub's stored order, a new chat's model menu in that order, Move down at 390 px, no sideways scroll, no page errors. Not on the VM. |
| Voices and remakes (0.18.0), the Hub's side | 11 tests (`tests/test_voices.py`) against the fake ComfyUI (now with several saving nodes named as ComfyUI names them, the new nodes in `/object_info`, SLQSeedVC's text output and a failing node) and a fake sandbox ffmpeg/ffprobe: a song with a reference clip (the FLAC conversion command, the upload, `LoadAudio` → `VAEEncodeAudio` → `SLQAceStepReference` with the planner still on, the clip's copy gone from ComfyUI's input folder in the owner's chat, the "only the first 0:30" note, a missing file); a remake (song and clip uploaded, the cover source and timbre, `SLQAceStepEncode` with unknown metadata left out and known metadata in, denoise 1 − keep, no empty latent, the 5-minute cut, "no lyrics given"); stems (the RoFormer's model and config paths inside the models folder, both saves, one number for both names when taken, vocals only as FLAC under a given name, a wrong `keep`); singing in another voice (two separations, every SLQSeedVC input - the catalog's files as paths inside the models folder, steps 40 - `AudioMerge` onto the accompaniment, the mix and the vocals saved, the octave the node reports in the result); speech (the 22 kHz model, no RMVPE, no separation); refusals (music without the separation model before anything is queued, a ComfyUI image without the Hub's nodes named as such, a node's own error reaching the model); a person's conversion confined, with nothing left in ComfyUI; the FLAC length reader (and a FLAC from ffmpeg); the graph builders' clamps; the nodes' names against the graphs; the catalog, the nodes' defaults and the Dockerfile's pins agreeing. One real bug found on the way: the first draft passed a loader-style name (`MelBandRoformer.ckpt`) where the Hub's nodes take a path inside the models folder (`separation/MelBandRoformer.ckpt`). In Chromium against the dev server: Settings → Models lists both new models with the new note, at 1440 and 390 px, no sideways scroll, no page errors. |
| Voices and remakes (0.18.0), the nodes | In this build container (no GPU, no Docker, no Hugging Face): ComfyUI v0.42.3 on CPU with torch 2.14.1 and torchvision 0.29.1 from conda-forge (the VM's versions), ComfyUI's requirements and the image's new pins from PyPI (transformers 5.20.2, librosa 1.0.0), Seed-VC at `51383ef`, MSST at `6fdad13`. Random-weight stand-ins built from the real code: a small ACE-Step 1.5 DiT (the detection reads its sizes; the encoder must stay 2048 wide), a full-size ACE 1.5 VAE (337.4 MB in fp16, the real file's size), a small RoFormer, small Seed-VC models for both configs, small whisper and BigVGAN, a full RMVPE. Queued through the HTTP API exactly as `app.audio.workflows` builds them (the text encoder replaced by a test node of the same output shapes): a song with a reference clip (6.02 s out), the timbre without planner codes refused with its reason, remakes with keep 0 and a clip and with keep 0.5, stems (both 6.0 s), singing in another voice with separation, mix and vocals (6.03 s; the node's JSON in the history), speech (22.05 kHz Opus, 4.0 s), a 75-s song (four chunks, crossfaded, 75.05 s with `pitch` 3). What reaches ACE-Step's forward, through real sampling: timbre only - the clip (750 of 900 frames) and the planner's codes, `is_covers` unset; cover with a clip - the song's codes (equal to the tokenizer's own in float32), `is_covers`, the clip; cover alone - ComfyUI's silence reference. `SLQAceStepEncode` with the real ACE15 tokenizer: N/A for an unknown bpm, key and time signature, the values when known, the planner off. The Kaldi filterbank port equal to TorchAudio 2.11's own (0 difference, three lengths); the overlap-add giving back its input for an identity model (five lengths, overlap 2-8); the octave choice, the F0 of 130 s in 60-s pieces (exact frame count), the voiced-parts trimming (10 s half silence → 5.9 s). MSST's RoFormer against Kim's own code: the same 684 tensors and shapes, outputs within 2·10⁻⁴. The real configs build: Kim's RoFormer 228.2M parameters (his 913 MB file), Seed-VC singing 196.4M, speech 103.0M. Found and fixed on the way: ComfyUI's bf16 FSQ index (wrong codes, out of range), a random test VAE with uninitialised parameters (NaN latents - the node now refuses a non-finite latent with its reason), chunks without overlap losing their faded edges (overlap is now at least 2). Not with real weights, not on ROCm. |
| Video (0.19.0), the Hub's side | 11 tests (`tests/test_video.py`) against the fake ComfyUI (now with the Wan and video nodes in `/object_info`, SaveVideo saving and reporting as ComfyUI v0.42.3 does - its file among "images", marked animated, under `video/` with ComfyUI's `_00001_.mp4` names - and a failing node of any name): the three catalog entries (abilities, every file under `comfy/` with its repository path, the templates' totals, the 14B pair's shared files queued once); no tool and no system prompt section until a model is downloaded, then the models with what they make, their default size and frame rate, and which one is used; the 5B from a description (every node input against the template, Wan's negative prompt first, the MP4 saved and named from the prompt, a free name the next time, 30 s capped at 10 and said) and from a picture (uploaded as PNG, its portrait shape kept at 768x1152, deleted from ComfyUI's input folder; not a picture, a missing one); the 14B picture pair fast (the LoRAs on both experts, shift 5, high noise 0-2 with leftover noise, low noise 2-end), full (no LoRAs, 20 steps split at 10, cfg 3.5) and first to last (both pictures, shift 8 and cfg 4); the 14B text pair chosen in Settings, portrait at 480x832, in a project under `video/`, `hd`, a named model, `save_as`; what the downloaded models cannot do; a person's video with her picture: the file to her device, ComfyUI's history, output and input gone, and a file too big for her device said so; errors (a missing node, no video saved, a node's own error, a bad quality); frames and sizes; the two experts as one progress bar; the Hugging Face dialog naming the Hub's own models (also when Hugging Face cannot be reached). In Chromium against the dev server ("video": its fake ComfyUI hands out ffmpeg's test pattern as a real MP4), at 1440 and 390 px: the video plays in the files card (5 s, its metadata loaded), named from the prompt, with the tool row; Settings → Models lists the three with the note, the GPU tag and Settings' sizes; Assistant → Video has both choices; the Hugging Face dialog's note for "Seed-VC" without the "No GGUF model" error; no sideways scroll, no page errors. |
| Video (0.19.0), the graphs | ComfyUI v0.42.3 on CPU (as for 0.18.0) with stand-ins built from ComfyUI's own classes: one-block Wan DiTs (dim 128; 48→48 channels for the 5B, 36→16 and 16→16 for the 14B pairs - detected as WAN22 and WAN21 as the real files are), rank-4 LoRAs on their attention (applied, no unmatched keys), a random Wan 2.1 VAE (dim 32) and a full-size random Wan 2.2 VAE (1,409.4 MB in bf16 - the real file's size), a test node for umt5-xxl's conditioning ([1, 12, 4096]). Each graph exactly as `app.video.workflows` builds it, with the real text encoder name: accepted at `/prompt`, stopping at `CLIPLoader` on the placeholder file. With the stand-ins: 5B text and picture (64x64, 25 frames at 24 fps), 14B picture fast and full, first to last, text fast and full (64x48, 17 frames at 16 fps) - each an MP4 with exactly those frames, size and rate, H.264 High, yuv420p, no prompt or workflow in its metadata. The Hub's own client (`Comfy.run_job`, kind video) on a 14B job: websocket progress per expert (1/2, 2/2 on node 14, then on node 15), the MP4's bytes, and nothing left in ComfyUI's output folder after `keep=False`. The catalog's twelve files checked on Hugging Face's pages (names and sizes). Not with real weights, not on ROCm. |
| Talking shots (0.112.0), the graph | ComfyUI v0.42.3 on CPU in this build container (torch 2.15 CPU in a venv, outside the repo) with stand-ins from ComfyUI's own classes: a one-block `WanModel_S2V` (dim 128 - detected as model type s2v by its `casual_audio_encoder`), a full-size random wav2vec2 large (the loader fixes its size by `embed_dim` 1024; 630.9 MB in fp16, the real file 631.0), a random Wan 2.1 VAE (dim 32), a rank-4 LoRA on the block's attention (all keys taken) and a test node for umt5-xxl's conditioning ([1, 12, 4096]). The graph exactly as `workflows.wan_s2v` builds it, with the real file names: accepted at `/prompt`, running LoadImage, LoadAudio (a FLAC uploaded through `/upload/image`), the wav2vec2 encode and the VAE load before stopping at `CLIPLoader` on the placeholder. With the test node for the text: 80 frames fast (one chunk, LoRA) -> 78 frames; 96 full -> two chunks kept to 96; 160 fast -> 158; 240 full -> three chunks, 238 - each an MP4, H.264 High, yuv420p, 16 fps, at the asked 128x64. At 64x48 the second chunk fails in the motion packer (its 8x8 kernel is larger than a 6x8 latent) - the Hub's sizes are far above that. The Hub's own client (`Comfy.run_job`, kind video, keep False) on two chunks: `chunk_bar`'s one bar (1/8 and 4/8 on node 13, 5/8 and 8/8 on node 34), the MP4's bytes, nothing left in ComfyUI's input or output. Not with the real weights, not on ROCm. |
| Energy and cost (0.24.0) | 14 tests (`tests/test_usage.py`): the supervisor's reading from a fake sysfs (Søren's values: `power1_average` 337 W, cap 339 W, no `power1_input`; a card with only `power1_input`; none); the meter's split (one job, two jobs sharing, a finished job's run and seconds taken once, the rest of the PC added, a fresh reading for the interval just ended, idle apart and handed on without the rest of the PC, a waiting job's model load, no reading counts nothing, a hung reading at most 30 s); an answer's energy and cost (3 kr per kWh) in its run, the day's row (answer, tokens read 9 = 12 - 3 from the cache, written 7), Settings → Usage's rows and the card's reading now, the queue log's energy; a project's total and each chat's (not in the sidebar's list), kept when the chat is deleted; the price and the rest of the PC as settings (a string number, a refusal, not below zero; the next answer at 2.50 kr); an app's four calls (OpenAI plain and streamed, Ollama, Anthropic) under its key with their tokens; a person's answer (its usage on her device, her row, a removed person's row kept, her 403 on the page, `who_total` for a limit); idle and loading rows; who each kind of job counts for. In Chromium against the dev server (24 checks; its fake card draws 280 W, "slow" answers take 5 s): under an answer "0.4 Wh (0.1 øre)", the chat's ⋯ menu total, a project's line and its chat's cost, Settings → Usage after People (the card's draw and limit, you with two answers, the total row, Today, the price saved and shown), at 390 px each one a block with every figure named and nothing off the side, a person's answer and chat total (after a reload, from her device), her 403, her row on the owner's page, the help's two items (hers without Who used how much). |
| Wan 2.2 5B Turbo (0.25.0) | 2 tests (`tests/test_video.py`) and the catalog test: the entry first in the list, its files the 5B's and the LoRA (with the 5B there only the LoRA queues), its licences; it is the default, from a description and from a picture - `LoraLoaderModelOnly` (the LoRA at strength 1) between the `UNETLoader` and `ModelSamplingSD3` (shift 5), `KSampler` 4 steps, cfg 1, uni_pc_bh2, simple - and says its name; full quality makes the 5B's own graph (20 steps, cfg 5, uni_pc, shift 8, no LoRA); the owner's choice of the 5B stands; the tool's texts. ComfyUI v0.42.3 on CPU with the tiny 5B stand-in and a stand-in LoRA in the formats a LoRA extracted from a full fine-tune carries (lora_down/lora_up with alpha on every 2-D weight, `.diff` on the 1-D, modulation and 5-D weights, `.diff_b` on the biases, all under `diffusion_model.`): both graphs accepted and run to an MP4 (25 frames, 64×64, 24 fps), no "lora key not loaded" in ComfyUI's log, and the frames differ from the same graph without the LoRA (applied, not only accepted). Not seen: Kijai's real file (the shell here cannot reach Hugging Face). |
| Waiting for a free Hub (0.26.0) | 14 tests (`tests/test_hub_update.py`): the Hub's answer; a Hub before 0.26.0 (401 or 404) and one cut off mid-answer left to the card's own load (`gpu_busy_percent`, the busiest card, 10 % or more), a 403 said once, `cancel` while it asks still cancels; the quiet minute (a fake clock: busy, free, busy again starts it over, what it waits for said when it changes); with nobody using the Hub it waits its quiet time and updates with SIGTERM, SIGHUP and SIGINT ignored, `--now` does not wait; in a terminal it builds, then hands the rest to an updater in its own session (resume file, flags, `--now` passed on, the log) and shows its log and exit code, one that never takes over puts the code back; handed over in a terminal it goes to its own session before the build; Ctrl+C only stops showing the log; the background updater waits where it is (the lock: phase, pid, boot, old commit, written whole); cancelled while building or waiting, or any error before the install, puts code and tags back with the signals ignored during the undo; one update at a time, `cancel` while building or waiting, not while installing; a lock counts only for a running `tools/hub_update.py` in the same boot; a cut-off update put back by the next one before the install, or stopped with what to do after it (`--force` goes on); the old updater's hand-over waits through a Ctrl+C. 6 tests (`tests/test_update_wait.py`): only the internal token from the VM gets an answer (through the proxy 403); a job on the card and one waiting for it, a model being loaded, a chat between steps or waiting for an approval (said once when its job is on the card), a turn whose task died (not waited for), a person's chat and her device fetching the answer for two minutes, a test run, a library reading a document, downloads only while something downloads them. 1 test (`tests/test_downloads.py`, fails on 0.25.0): Cancel on the file being downloaded lets the next model's download go on, and the cancelled model downloads again when asked. An independent review (a separate agent, the whole diff, with its own rehearsals) found ten problems - Ctrl+C during a handed-over wait killing the new updater halfway through its undo (0.25.0's `subprocess.call`), an updater killed while waiting leaving the clone ahead of the running Hub ("Already up to date"), a stranded queued download keeping the wait going for ever, a raised context per chat refused by the still-running server and refitted to the same size, Ctrl+C live during the install, lock gaps (no handler yet, the undo cut short, a pid used again, a lock written in parts), a forced answer losing its instruction in a refit, the summary request's room dropping to nothing, an emptied Slots field saved as 0, CPU library indexing not seen - all fixed and tested. A rehearsal with real processes (a git origin with 0.25.0 and this updater as 0.26.0, fake `docker` and `systemctl`, a stand-in Hub answering busy, `script` for a terminal): 0.25.0's updater fast-forwarded and handed over; the new one went to its own session before the build and the terminal showed its log; Ctrl+C to the terminal's processes left the old updater with 130 and the new one saying "No longer shown here", while the background updater (parent init, no terminal) kept waiting; killed with SIGKILL, `status` said "cut off", and the next `update.sh` put the code back at 0.25.0, handed over again and finished at 0.26.0 after a quiet minute (backup, start, health, firewall), all shown in the terminal; `cancel` while waiting put back the clone and the five images' tags, shown in the terminal with exit 1; a plain update to 0.26.1 built in the window, Ctrl+C there put the code back, and run again it finished. |
| The real token count (0.26.0) | 5 tests (`tests/test_agent.py`) against the fake llama-server, which now counts like the real one (`usage.prompt_tokens` from a given ratio, hex dumps costlier) and refuses a request longer than its context in llama-server's words: ten dense tool results at 1.6 real tokens per estimated - every request fits, from the second step on each with `token_ratio` 1.6; three hex dumps in one step - the next request refused, a `refit` step with the real size, sent again shortened with the newest dump whole; a chat whose last step measured 2.0 - condensed before its first request is sent, not refused first; Settings saying 30,000 while the server has 14,000 - one refusal, then every request fits the server's size; a summary that leaves no room - not extended, the history left alone. Each test fails with its part of the fix taken out. Chat 74's export: ratios 0.89-0.91 on its first steps (prose), up to 1.38 on its last (hex dumps); its last step's 45,004 estimated ×1.342 measured one step before is 60,395 - over the 49,152 at which it condenses. 3 tests (`tests/test_models_context.py`): the context per chat set, kept in the overrides, sent to llama-server as `--kv-unified-per-slot` (none when it is the whole context), told to apps (`/api/show`), refused above the context or below 4,096, back to the card's when emptied, capped by a smaller context and by a slot's share without a unified cache; zero slots refused, null back to the card's; `context_length` read from GGUF headers (uint32 and uint64, missing, not a GGUF). In Chromium (8 checks): the field with the card's value as placeholder, what one chat may use, saved and shown again, too much refused with the reason, emptied, the phone width. |
| Real hardware, chat 76 (2026-10-25) | Søren's export, 0.26.0: "Re-make this song with a rock theme instead of the pop theme. Don't change the voices" with Backstreet Boys' "I Want It That Way" (214 s), then "a more heavy version", "the original rhythm but heavy metal". Four remakes (ACE-Step 1.5 XL Turbo, its own sound, codes 82.7-83.9 % in agreement - each with the warning), two models (Qwen3.8 27B, then Qwen3.5 9B uncensored). Measured here against the song (mono 22 kHz, 64-band mel spectra, onset strength): keep 0.75 "Rock" and 0.85 "Heavy Metal" - spectra 0.970 and 0.976 alike, onsets correlated 0.66 and 0.68 at lag 0 and locked in every 30-s window, the same tempo; keep 0.5 "Hard Rock" and 0.45 "Heavy Metal 2" - onsets 0.055 and 0.024, unlocked, another tempo (about 152 against 65 by the onset autocorrelation). Søren heard exactly that: the original twice, the rhythm way off once (the fourth not yet commented). Also: the 27B thought itself into a loop recalling the lyrics before it searched them; the tool refused the attachment's bare name, so each turn copied it out and deleted it again (one turn failed on the deleted copy); and every answer described guitars and drums it could not hear. The mix recipe ran here on the remake and the song with ffmpeg 6.1.1 (the sandbox's): 213.7 s in, 213.7 s out. Hence 0.27.1. |
| Chat 76's fixes (0.27.1) | 1 test (`tests/test_voices.py`): an attachment found by its name in `.hub/attachments/`, keep written as given (0.75), the result saying the model cannot hear it, the description's measured keep and the vocals-and-band recipe, a missing file still refused. |
| Real hardware, chat 76 again (2026-10-25) | Søren's second export, still 0.26.0, with the message he was given: "split the song with audio_separate, remake only the music as heavy metal without lyrics at keep 0.7 and 0.6, lay the original vocals over each with ffmpeg". Qwen3.5 9B uncensored did it in 15 steps (the attachment's bare name refused once, so it copied the file out; one ffmpeg command refused for `normalize=0.9`), mixed with `[0:a]volume=1.2[music];[1:a]volume=0.3[vocal];[music][vocal]amix=inputs=2:duration=first:normalize=true` and deleted the two backings. "It did not work." Measured here, the vocal stem least-squares taken out of each mix: the vocals in it at a gain of 0.143-0.144 (-16.9 dB), the new band 6.3-6.5 dB under the original accompaniment - the vocals 10.8-11.1 dB under the band where they sing, against -0.4 dB in the song. The new band in time: 97 BPM and F# minor like the song (librosa), 98-100 % of its beats within 70 ms of the accompaniment's, the onsets best aligned at lag 0 (one 23-ms frame) in 13 of 14 15-s windows (the 14th barely better elsewhere). Its long-term spectrum 1.1-1.4 dB (rms over 1/3-octave bands) from the accompaniment's - as far as the 0.75 and 0.85 remakes - "a lot like the original", "almost exactly like the original", Søren said - moved from the song (1.1-1.4 dB; 0.45-0.5: 2.0-2.4 dB) - and no more sustained 1-5 kHz energy (distorted guitars would add it); what that sounds like was not heard here. The first export's four, measured with the new beat check's code: 0.75 and 0.85 97 BPM, F# minor, 91 % on the song's beats; 0.5 and 0.45 about 150 BPM, F# major and C# major, 24-25 % (chance 23 %). The cliff lies between 0.5 and 0.6. Hence 0.28.0. |
| Remakes (0.28.0) | 3 new tests and 3 changed (`tests/test_voices.py`): the band-only graph (the song separated, its accompaniment encoded and its own sound the timbre, `[Instrumental]` for lyrics given anyway, the new band and the original vocals through `AudioMerge` at unity, the mix and the band saved), both files in the working folder and shown, the result (the separation named, keep 0.6, the beat check that follows, is lost - "the vocals will not sit on this band" - or holds only in part); the option offered, and the system prompt's line given, only with the separation model, refused without it before anything is queued, a wrong value refused; `SLQBeatCheck` in every remake graph (the song, or its accompaniment, against the result); keep 0.6 by default; the graph builder (a clip for the band's sound, Opus for both files); `MIX_RECIPE` run with ffmpeg 6.1.1 - 44.1-kHz vocals over a 48-kHz band: as long as the band, nothing clipping, the vocals within 1 dB of their own level (chat 76's command: 17 dB down). The beat check's analysis (`rhythm.py`) run here with librosa 1.0.0, the image's pin, on chat 76's files: 91-100 % on the beat for the six in time, 24-25 % for the two that were not, the song against itself 100 %, about 5 s a pair on this CPU. On the CPU ComfyUI v0.42.3 with the 0.18.0 stand-ins (text encoder replaced as before): the band-only remake of the 8-s song ran to its two files (separation, remake, AudioMerge; 48 kHz stereo, 8.04 s each) with the beat check's JSON in the job's history, and a whole remake with its beat check. Not on the card: the real models in the band-only remake (it is chat 76's stems way in one graph, so the beat should hold at 0.6), how the band sounds, the beat check on ROCm's ComfyUI, and whether bpm and key or a style clip let the sound move further. |
| Real hardware, chat 78 (2026-10-25) | Søren's export, 0.28.0, the first Continue in a new chat on the VM (from chat 74, Championship Manager 97/98's DOS database to a browser game): the notes were written in 54 s from 40,690 tokens (1,053 tokens of notes, the headings as designed), the new chat started at 12,619 tokens. Then "Du bestemmer" - one turn, still running at the export after 61 minutes and 34 steps. Qwen3.5 9B: 12 steps in 3.5 min, the first failing because the notes named the files without their folder (`.hub/attachments/`), three failing on the same hex-dump bug, so the turn went to Qwen3.8 27B (Adv): 21 steps in 52.7 min on the card - 45.9 min writing (69,360 tokens, nearly all thinking; one step 13,354 tokens, 10 minutes) and 6.4 min reading, 5.3 of them re-reading after changes to older messages: 48,503 tokens from scratch after a condensing that folded only the new chat's notes (59,457 tokens estimated before, 60,522 after), then 33-36,000 tokens at each of steps 30-33 (cached 12,432 each time: the end of the system prompt and tools). Replaying steps 16-33 here with the real token ratios reproduced the request sizes within 3% and showed the cause: the budget trims ran at every step from 30 on, and re-cutting changed an older answer's count (33 to 32). The work itself moved on - header layout, a reference database found on GitHub (baskeyx/cm9798), 215-byte player records, the field types - no step repeated another, except the 9B's three tries of one command and one dump of record 1 labelled record 2. Hence 0.28.4. |
| Thinking turns and condensing (0.28.4) | 3 tests: cutting again changes nothing (answers, call arguments with quotes and Danish letters, unreadable arguments) unless it cuts deeper, the newest two steps keep their thinking (`tests/test_long_chats.py`); a 16-step thinking turn on a 40,000-token context - older messages change only at the clearings, each freeing at least 15%, at least three steps apart, the newest two steps' thinking kept; a turn with almost nothing before it is trimmed, never condensed (`tests/test_agent.py`). Both turn tests fail with their part taken out (all thinking kept: changes at two steps in a row and no clearing; no threshold: a condensing request). The replay of chat 78 (scratch tooling, the Hub's own `to_model_messages` and trims): older messages changed at 4 of steps 17-33 instead of 5, and no longer at every step from 30; about 134,000 tokens read instead of 177,000. Not on the card: the real model's answers with fewer steps' thinking kept. |
| Real hardware, chat 79 (2026-10-25) | Søren's export, 0.28.4: "Kan du gøre det til et browserspil? (3)" - Qwen3.5 9B (Uncensored, aggressive) with Qwen3.8 27B, 50 steps in 21 min, four files (`index.html`, `style.css`, `data.js`, `game.js`). Its only test: `python3 -m http.server 8080 &` in the sandbox and `ls`. Played here with pageshot (offline under `confine.py`, 412x860): the home screen loads; `data.js` line 78 has `'Japhet N'Doram'` (a name with an apostrophe in a single-quoted string, from the model's own generator script), so the whole data file fails ("Unexpected identifier 'Doram' at data.js:78:33") and "Vælg Hold" and "Se Spillere" throw `TEAMS is not defined` / `TOP_PLAYERS is not defined`; the heading reads "Brow... [shortened by 24 characters]" - in the model's own `write_file` call (message 1806, at character 367, not at any cut the Hub makes), so copied, not cut by the Hub. Only one such call in seven exports (chats 21-79). Søren asked for the project as a ZIP. |
| Web pages in a browser (0.29.0) | 26 tests (`tests/test_web_app.py`). The Hub's side against the fake sandbox: offered only where `/health` says `browser`, not in a person's chat; the prompt's pointer; the request (the page's folder as root, or `root`; steps, screen, timeout, out, online) and the report (steps, failed steps, screenshots, errors with stacks, console with counts, failed requests, dialogs, the page's text for a model without vision); every refusal before the sandbox (not a page, missing, outside, a root that does not hold it, both or neither target, bad steps, a bad timeout); an artifact written as the panel builds it with its runtime, `allow-popups` only while the internet is allowed, the offline policy while asking; asking first runs offline, and where code cannot be kept offline the question shows the JavaScript; nothing left in `.hub/web`, old runs swept. pageshot itself: what it serves (links out of the folder, a folder's index.html that leads out, `%2e%2e`, a NUL), names escaped, key names, bad requests answered before the browser starts. In a real Chromium (Playwright 1.63, headless shell 1243): a game that fetches its level, a held key that repeats, an uncaught error with its stack, a script that does not parse with file, line and column, a 404, the console with lines, an alert; offline the web is blocked and named; a sandboxed page has no storage (as the panel); a page that never answers and an eval that never settles give what came before with the step; a long wait cut to the time left; "spil #1.html". `artifact_doc` equals `artifactDoc` run with node for six pages, with and without the offline policy. The self-test's web line (pass, typing, fetch, errors, misses). |
| ZIP downloads (0.29.0) | 4 tests (`tests/test_zip.py`): a chat folder (subfolders kept; `.hub`, `node_modules`, `*.bak` and a link out left out; named after the chat), an answer's files (their common folder taken off), a file gone since left out, none there a 404, outside a 400, a project's folder named after the project (also from its chat), the `check=true` preflight; and the race: after the listing a file swapped for a link to a stand-in database, a folder for a link, a file for a FIFO, the chat folder itself for another chat's, a file that grew - none followed, nothing hangs, no more than listed is read. |
| Trim marks in files (0.29.0) | 2 tests (`tests/test_long_chats.py`): `write_file`, `edit_file` and `artifact` refuse chat 79's mark and a cleared-result mark, a file that has the mark already may keep it; every mark the Hub makes (`cut_text`, `shorten_result` with every reason found in the code, `clip`) is caught, and look-alikes ("[12 characters - letters; digits]") are not. |
| React artifacts (0.29.0) | Found by opening one with pageshot: "[BABEL] /artifact.tsx: @babel/preset-typescript: The .allExtensions and .isTSX options have been removed" with the bundled @babel/standalone 8.0.7 - the same in node. With the options gone, TSX compiles (from the `.tsx` name) in node and in Chromium. |
| Web pages, artifacts, ZIPs in the UI (0.29.0) | In Chromium against the dev server with a real sandbox daemon (`execd.py` here, its `/health` saying `browser: true`) and pageshot laid out as in the image (`/opt/pageshot`, `/opt/ms-playwright`, `/usr/local/bin/pageshot`), 24 checks at 1440 and 412 px: a React artifact compiles in the panel and counts clicks; `web_app` opens it through the daemon ('value: "Snow 2"'); "web game" writes a game and plays it (the level fetched, the paddle moved by a held key, no errors, two screenshots, "game (3 steps)" on the row); Download all on the card's head line gives the answer's three files without their folder; Files' ZIP button gives the whole folder without `.hub`. The self-test's probe page through the real pageshot, online and offline: PASS. |
| Independent review (0.29.0) | A separate agent read the diff and ran its own scripts, twice. First pass, ten findings: the ZIP followed a link swapped in after the listing (the stand-in database ended up in the ZIP; `/dev/urandom` grew the file without end), pageshot hung on an endless page, artifacts lacked the panel's offline policy, the guard missed `clip`'s mark and refused look-alikes, a folder's index.html could lead out, a NUL in an address ended the run, the listing ran on the event loop, `"30s"` left files behind, `#` and `%` in names, the question hid the JavaScript. Second pass: all held; three new - a long wait taken for a hang, odd `steps` could end a turn in the question, the chat folder itself swapped for a link - fixed. |
| NOTES.md, Move to a project (0.31.0) | 13 tests (`tests/test_notes_file.py`): the Hub's copy written, written again, left alone once changed (by hand, as `notes.md`) and by another chat of a project, written over by the chat that continues it, a link in its place replaced and its target untouched, a FIFO not read, a working folder that is a link left alone, cleared notes taking the chat's own copy away; Continue in a new chat writes NOTES.md into the new folder and the next turn's prompt points at it, a NOTES.md the model keeps is copied and left alone (and corrected notes do not touch it); condensing and corrected notes write it, the setting turns it off; a 17-step turn gets one reminder at step 15 (the message, the event, the notice), none when it wrote the file first, none in a test run or with the setting off; condensing at the turn's start does not stop the step-15 reminder; a chat moved into a new project (files, attachments and outputs, a link as a link, an executable's mode, an empty folder; not skills or a FIFO; the old folder in the trash; checked in; the next prompt names the project and the old folder); nothing overwritten (409 before anything is copied, the same content counted as there, a name alike but for case refused, a non-UTF-8 name refused); an attachment by the same name renamed and the message pointed at it; refused: no project named, unknown, archived, a link in the way, working, a test case's chat; while a chat moves no message, retry, edit, Continue, notes or Files panel; a failed copy puts the folder back and removes the new project; a name taken between plan and copy is not replaced and what the move made goes again. Mutations of the guards caught. In Chromium against the dev server (23 checks, 1440 and 412 px; "long work"): the reminder live and after a reload, NOTES.md among the answer's files, Move to a project in the menu, the dialog (a new project named after the chat) within the width, the chat in the project with the project's files shown, no Move afterwards, the setting, the help. |
| Code review (0.31.0) | A separate agent read the diff and ran its own scripts: the first cut's move could lose files written into the chat's folder while it moved (a Files-panel save, verified) or by a turn that started while the size was measured (verified), could follow a link swapped in after its checks to write outside the workspace (verified by simulation), and two moves into one project at once kept only one `index.html` (verified); a condensing at a turn's start kept the step-15 reminder away (verified), a non-UTF-8 name half-moved and broke the project's history (verified), links, modes and empty folders were lost (verified), another project chat wrote over the Hub's notes, notes were written through a working folder swapped for a link (verified), a hand-over dropped the reminder's notice (verified), and retry, edit, Continue and notes did not wait for a move. The move was rewritten (`app/projects/move.py`: renamed away first, folder handles with O_NOFOLLOW, hard links that never replace, the sync lock, the trash) and the rest fixed, each with a test. Left: the reminder is not stored, so with thinking off the next turn's prompt cache ends there. |
| Review wrap-up (0.32.0) | 9 new tests in `tests/test_review.py` (24 in all) and one in `tests/test_long_chats.py`: a reviewer that keeps reading is told at step 3 of 5 "you have 3 steps left" (once), its fifth request has no tools and the Hub's last-step message, and its answer counts (problems, `wrapped: steps`, `limit: 5 steps`, the work's model told it may not have checked everything); the prompt states "5 steps and about 15 minutes" and "Do not do the work again"; the run's steps keep `wrap_up` records and the reviewer's calls with `call`, `result` and the review's id, the main turn's tool steps none; the events nest under the review; the export lists its steps and the wrap-up; the chat view's runs leave `call`/`result` out. Nothing given when asked: `failed`, "it gave no report when the Hub asked for it". Time on a turned clock (Settings value "10" as the form saves it): told at 8.4 minutes, last step at 10.5 (`wrapped: time`); half an hour waiting for the user's answer to a question does not count; time up and the report cut at the length limit: one last step, its cut report counted, nothing asked for after it. A looping reviewer gets the report message, and a report without VERDICT counts as problems. NOTES.md alone is not reviewed and is left out of the list. Half an emoji in its call: the chat opens, the Markdown and ZIP export and the event stream work ("?"); a page's `<style>` stays in code in the transcript. `bash` refuses a command with the Hub's mark and does not send it to the sandbox. `WrapUp` and the setting's parsing ("inf", "nan", a day at most; 576 s of 600 reads "9 minutes"). Mutations of each part and each fix caught (21). In Chromium against the dev server (15 checks, 1440 and 412 px; "slow review"): the two notices live among the reviewer's 23 reads, problems found and fixed, after a reload "It was asked to finish near its limit of 24 steps", the setting at 15, the help; the 0.30.0 review check again (24 checks). |
| Code review (0.32.0) | A separate agent read the diff and ran its own scripts: a lone surrogate in a reviewer's call, now stored in the run's steps, made the chat fail to open for good (verified: `UnicodeEncodeError` on every `GET /chats/{id}` and the export); the transcript put the reviewer's raw results - a page's `<style>`, `</details>` - into the Markdown (verified with marked); after the time was up a report cut at the length limit got "continue where you stopped" and the last-step message together, a second last step, and only its last part stored (verified); a looping reviewer's report without VERDICT was thrown away while the same at the limits counted (verified); also the steps' size in every chat view, "inf" minutes ending the turn in an error, "10 of your 10 minutes" from rounding, the help naming 15 minutes whatever the setting. All fixed and tested; the ZIP export and the event stream also failed on such a surrogate in the live events (found while testing the first fix; older than 0.32.0), now "?". Left: the model switch counts toward the review's time (8-11 s on VM 222). |
| Pictures in plain chats (0.32.1) | 2 tests (`tests/test_images_chain.py`): an attachment edited in a plain chat is saved as `images/<time>-<prompt>.png` (blue, as the edit gave it), on the card under the answer, the result saying "edit that file"; `image_edit`'s description names the newest file and the scene first; in the next turn the history holds the path, and an edit of it sends ComfyUI the blue picture, not the red original, saved as a second file with the first kept; a picture made in a plain chat is a file too. A person's chat still saves none (the device test's card is unchanged). Mutations caught (4, the person's chat among them). In Chromium against the dev server (6 checks, 1440 and 412 px; "picture", then "darker"): the picture under the answer with its thumbnail, the edit's call naming `images/...-a-red-fox-in-the-snow.png` and its result "edit that file". |
| Files' times, the folder rule, the chat after a hand-over (0.33.0) | Tests: a hand-over's event carries `chat_model`, the chat's settings name the model that took over, the notice says "The chat goes on with Qwen3.8 27B.", and the next message (the default still the fast model) runs on the 27B with no switch; the chip's PATCH takes it back and a later hand-over works again; a Settings → Tests run hands over without keeping the model; a person's hand-over test unchanged; the base prompt's folder rule. In Chromium against the dev server (14 checks, 1440 and 412 px): a project with `alpha.txt`, `game/index.html` and `zeta.txt` written a second apart - each row's time, by name with the folder first, newest first after the button (`game`, `zeta.txt`, `alpha.txt`) with `aria-pressed`, the folder's title "Newest change inside", the order kept after a reload, no sideways scroll on the phone. And (10 checks; "hand it over"): a chat on Qwen3.6 35B-A3B hands over, the chip shows Qwen3.8 27B while the turn still works, the notice says the chat goes on with it, the next message runs on the 27B with no second hand-over, and the chip's menu takes it back (saved). |
| Usage of moved chats, the project's overview (0.34.0) | 3 tests (`tests/test_usage.py`): a chat with two turns moved into a new project - the project's total has both and agrees with the chat's own (cost and energy), the owner's rows without a project are empty, Settings → Usage's owner total unchanged, a turn after the move counts once more, settling finds nothing more; a chat moved as 0.31.0 did (no usage moved, the move's revision between its turns) - settled at start: the two turns before the revision go to the project, the one after stays, once only; a project's chats with a hand-over (models in order), the step limit (`unfinished: limit`), a review (`review: ok`, two answers) and none at all, and the sidebar's list without the new fields. The folder rule's `docs/` in the base-prompt test. In Chromium against the dev server (10 checks, 1440 and 412 px): a project with a handed-over chat ("Qwen3.6 35B-A3B → Qwen3.8 27B", 1 answer, the time, tokens), a reviewed game ("review: problems found") and an empty chat ("No answers yet"), no sideways scroll on the phone. Not seen: the settling of Søren's chat 126 on the VM (its revision's title must match the chat's title). |
| Windows container (0.39.0) | `docker compose config` (Docker 29 here) with a test `.env`: without the profile the services are the six; with `COMPOSE_PROFILES=windows` in the env file the `windows` service appears, on `sbx` at 172.31.250.30, with `/dev/kvm`, `/dev/net/tun`, `NET_ADMIN`, the public resolvers, RDP published and the web viewer on loopback. The firewall script against a fake `iptables`: eight DROP rules for .30 (seven ranges with the LAN, and INPUT) next to the sandbox's. Tests: `ensure_windows_password` writes a random password only with the profile on and none set, and keeps it; the compose and firewall text (`tests/test_hub_update.py`). Not run: the container itself (no KVM here) - item 80. |
| Effort and people's files (0.38.0) | Tests: `Agent.level_of` and `resolve` (`tests/test_thinking.py`): Settings' defaults for plain chats and projects, the chat's and the project's own level, a pre-0.38.0 `thinking` true/false read as think/quick, a message's level; Quick no thinking, Think the model's default level or the one chosen, Extra its highest whatever was chosen; a model that never thinks by default thinks when the chat says Think. Think halves the budget a step (8,000 → 4,000 sent), Extra keeps it. A turn that wrote a file is reviewed at Extra and not at Think, the chat's choice over Settings'. `left_on_device` and the prompt line for files kept on the device, the 100 MB limit (`tests/test_people.py`). The suite moved from `agent.review` to the levels: 494 passed. In Chromium against the dev server (16 checks, 1440 and 412 px): the Effort chip starts at Settings' Quick, its menu has Quick/Think/Extra with what they do and, for a model with levels, how hard Think thinks; Extra chosen and saved as the chat's `level`; Settings → Assistant has the two defaults and no old switches; a project's Effort select; no sideways scroll. Not seen: the person app's fetch-again path and the "cannot play" label on a real iPhone (item 79). |
| The cloud from a turn's start (0.37.0) | 2 tests (`tests/test_agent.py`): Continue in the cloud refused in a plain chat and before anything was said; under a finished turn it stores `{continue, reason: done, cloud: true}`, the turn runs on the fake cloud with no request to the card and no `queued` or `escalated` event, `started` names `openai:big-model`, the cloud gets "# Escalated" and "pressed Continue in the cloud … They do not think the local model will get the work done", no `escalate` tool, a `cloud` step. The cloud as the chat's model: the turn runs in the cloud, no request to the card (no title), "# Cloud model" in the prompt; with the project's switch off the local default answers and the answer's notice says it cannot use the cloud now. Plain Continue's wording unchanged (`tests/test_continue.py`). In Chromium against the dev server (16 checks, 1440 and 412 px; the dev server's fake cloud at cloud.test): no button in a plain chat; in a cloud project the button under the answer, pressed - "Continued in the cloud", the fake cloud's answer, its footer naming `openai:big-model`; the model menu lists "big-model (cloud)" with "your card stays free, no review", chosen and saved as `cloud`, the button gone, the next message answered in the cloud; no sideways scroll. Not seen: a real Anthropic call from the VM (item 78). |
| MCP files and the review's tools (0.36.0) | Tests: the fake MCP server got a `build` tool (`readOnlyHint`, a `files` array with `format: slq-hub-file`); Settings' status shows it as only looking and taking files, and the server's `trusted` and `review`; a call with a file named twice (`src/Axis.st`, `./src/Axis.st`) arrives once in `_meta["slq-hub/files"]` (param, arg, path, name, size, base64 content) with the arguments unchanged; the same call again reaches the server again (not refused as a repeat); a missing file and one outside the folder are the model's errors and never reach the server; the tool's description says the Hub sends the files. `read_files` alone: a file for two arguments goes for each, a link inside the folder is sent as its file (`arg` the link, `path` the file), a link out of the folder is refused, `MAX_COUNT` holds. A server that asks first: the approval event lists the files (`sends`), an add call has none. A tool list with a number for a name, a dict for a description, a blank name and a string: the one usable tool, its description dropped (`tests/test_agent.py`). The reviewer gets the build tool only from a server that is trusted and lets the review use it (not trusted, or the switch off: none), the one working gets all, and the reviewer's prompt mentions such tools only when it has them (`tests/test_review.py`). Mutations caught (11: the repeat refusal back, no dedupe, no count cap, no `arg`, the switch ignored, trust ignored, tools that change things let in, the prompt line always, no `sends`, the tool list unchecked, `review` missing from the status). The whole suite: 488 passed. The TwinCAT build server (outside the repo) in its fake mode against the Hub's own `HttpConnection`: initialize, tools/list (`file_params` and `_only_looks` read its schema), a build with files read by `read_files`, a call without files, a bad file name, a wrong token (401). Not run: the server against a real XAE (item 77); the new switch and the approval card's file list not seen in a browser. |
| Compared with the original (0.35.0) | Tests (`tests/test_web_app.py`): the picture against itself (100%, "No area differs much"); a blue title bar where the original's is red (85-95%, the six worst cells named with "original #aa020f, page #0120da", the cells that match left out; the picture 1936x480 with red only where it differs); a page twice the size (scaled, the note with the screen to use); a page 12 off everywhere (100%, and no red in the picture); `compare_area` parsed from "0,0,640,60", a list, "[0, 0, 640, 60]" and spaces, clipped at the picture's edge, refused for 3 numbers, words, outside the picture and 1x1; a page with the right bar but no photo (under 15% whole, 100% in the bar's area, its strip picture 640x166 one above the other); places in an area at x 100 reported as the original's pixels (20x20 cells); a small area shown 4x. Through the tool with the sandbox faked: the page opened at 640x480, the report under "The last screenshot against .hub/attachments/original.png", three pictures; an area's report; no such picture, `compare_area` without `compare` and "the top" refused before the browser runs. The base prompt's sixth rule. By hand in the real Chromium and fonts here: CM98's squad and player search screens rebuilt part for part from Søren's screenshots and compared with the module (the whole squad screen 75% without the game's photo, its rows of buttons 89-94%, its title bar 82%; the search screen 58%, its photo larger). The first version's difference picture was red almost everywhere - JPEG noise under the 24 limit tinted it - now red only where a pixel counts. Mutations caught (6: the area's offset, the tint, the area dropped, the screen not the picture's, the strip side by side, no zoom). |
| Real hardware, chat 138 (2026-10-27) | Søren's export, 0.35.0 (not yet updated), CM98, 45 minutes, 136 tool calls, the Fable model. The prompt (mine) said to unpack `.hub/attachments/cm98-reference.zip`; the new kit had been saved as `8ff2ac8d-cm98-reference.zip`, because chat 136's first kit had that name, so it unpacked the old kit. It saw that cm98.js, the photos and `.cm-dim` were missing, wrote its own cm98.js and decided the photos could not be had, and never looked at the attached file. It linked cm98.css, put the parts at the document's places and called `compare` (whole 47-52%, title bar 50%, bottom buttons 52% - the kit's own page gets 84% and 94%), and then explained the gap away by the different players. Three clearings cut its results to 400 characters, and its last answer said it could not state its figures. 0.35.2: the comparison first in the result, and the renamed attachment told apart. |
| Real hardware, chat 136 (2026-10-26) | Søren's export, 0.35.0, CM98 with the first kit (cm98.css, squad.html, search.html, docs/cm98-ui.md, the screenshots). 56 minutes, 150 tool calls, Qwen3.8 27B and the Fable model. It unpacked the kit, tidied the folder as asked (the generated picture and debug_test.html deleted, the test scripts in `.hub/tmp/`), called `web_app` with `compare` five times (with `compare_area` twice) and passed a review. But it did not link cm98.css: it wrote its own style.css with the kit's class names and its own measures (Verdana, a 48-pixel title bar at y 4-52, the bottom buttons every 128 pixels), and stopped at 65% for the squad screen and 54% for its title bar, where the kit's own page reaches 77% and 84%. Its condensed summary kept those measures as "decisions". 0.35.1: the rule to use a reference in the folder as it is. Søren's next chat: a new one, with a prompt that links the kit and names the reference page's figures as the bar. |
| Real hardware, chat 135 (2026-10-26) | Søren's export and the CM98 folder: "make the graphics exactly like the original" with three screenshots (squad 640x479 - its top row missing, the player search 640x480, a player's profile scaled to 488x366). The assistant made a picture with image_generate ("Championship Manager 1998 video game screenshot style reference: dark green background...") and kept it in `images/`, sampled single pixels with ImageMagick (18 calls), wrote a NOTES.md table of guessed colours and a Windows-95 grey frame the game does not have, rewrote index.html and style.css, game.js twice and then six edits, left a `debug_test.html`, and spent its last steps on the data; it never set its page beside a screenshot. 0.35.0 is the answer: `compare`, `compare_area` and the sixth working rule. |
| Real hardware, chat 126 moved, chat 128 (2026-10-26) | Søren moved chat 126 into the new project "CM98" on 0.31.0; his export after the move: project 3, `moved_from` `/workspace/chats/126`, the next prompt names the project, the old folder and NOTES.md. Chat 128 in CM98 ("Ret PL-liste fra NOTES", Fable, 42 minutes, 83 calls): its first call was `read_file NOTES.md` (item 71); the review by Standard took 11 steps and 8.4 minutes and found real faults (empty squads shown as "undefined", the positions coarser than claimed), and Fable checked each finding, opened the game with `web_app` and kept NOTES.md; then three failures in a row - a Python script copied from its own shortened call (SyntaxError) and two `write_file`s of the same copy refused - handed the turn to Standard, which wrote the file at once. Fable left `test_data.js` in the project folder (a scratch file). |
| Real hardware, chat 126 (2026-10-26) | Søren's export, 0.29.0: "Kan du gøre det til et browserspil? (5)", continued from chat 80, DavidAU's TURBO 735-882 with thinking. Its notes from chat 80 gave chat 80's folder (`/workspace/chats/80/...`) and two files that were in neither folder (a parser script, a trainers JSON - the Hub copies the whole folder). Then 42 model steps and 41 tool calls (19 bash, 6 read_file, 5 write_file, 5 web_app, 5 edit_file, one failed) in 21.8 min, 26,827 tokens out, 1.24 M of 1.38 M prompt tokens from the cache, 24-29 tokens/s, prompts read at 600-950 tokens/s, the model loaded in 10.3 s. The first 14 steps (3.4 min) analysed the DB1 files again although players_ref.json and teams_ref.json held them parsed. It opened the game with `web_app` on its own, found chat 79's `N'Doram` line and fixed it; it rewrote game.js three times. Søren asked for a pause; its status said tested, no JavaScript errors, Manchester United selected - for a game.js it had not opened since the last rewrite. Opened here (Chromium, offline): it stays on the loading screen (TypeError: no `#matchload` element), data.js holds 10 teams and 102 players, "Manchester United" against the players' "Man Utd", and the League Table and Fixtures stay empty. 0.30.2: no review after an answer to the user's words (it would have sent the work back during his pause); the notes' paths. |
| Real hardware, two test runs (2026-10-26) | Søren's exports of Settings → Tests on 0.29.0, the same 22 cases, thinking on: Qwen3.8 27B (unsloth UD-Q4_K_M, effort low, presence penalty 0) 19 pass / 3 fail in 38 min 38 s; DavidAU's Qwen3.8-27B TURBO Fable Cold Fusion 735-882 (Q4_K_M; no effort sent - its card has no effort list - and presence penalty 1.5, the Qwen3 values for an added model) 18 pass / 3 partial / 1 fail in 27 min 18 s. The TURBO model wrote 26,784 tokens against 52,122 and 31,706 characters of thinking against 99,324, at 29.5 against 31.8 tokens/s, 135 against 203 Wh; the 27B's longest cases were code (6 min for the module with tests, 23,000 characters of thinking). The model's own misses, two each: the 27B a key typo in the JSON case ("stykprik") and the Danish invitation without a bullet list and with an explanation after it; the TURBO model a wrong weekday ("torsdag den 20. november", a Friday) and temperatures down to 14.7 where 15-25 were asked. The TURBO model's poster text and music clipping are the picture and music models' (its prompts were shorter); it left seven attempts in the cut-out folder. The 27B's cut-out "fail" was the check's (0.30.1, measured on its files: all five checks hold). One run each at temperature 1.0: a difference of one or two cases is within chance. |
| Thinking budget, Stop thinking (0.30.0) | 5 tests (`tests/test_thinking.py`) against the fake llama-server, whose control route now answers as b11783's does (yes for any streaming completion with reasoning control, thinking or not; the reasoning ends with the request's message): the request carries `reasoning_control` and the message, not `reasoning_budget_tokens`; a turn at a budget of 20 pieces sends one control call and its thinking ends with the message (`sent.thinking_budget` 20, `thinking_ended: budget`), a thinking that ends sooner sends none however long the answer, no limit sends none, thinking off has no control; Stop thinking ends it (`thinking_ended: stopped`), 404 for a finished run, `ok: false` and nothing sent once the answer is being written (the fake now writes the answer slowly too, and the forced message a piece at a time); a stopped thinking that the message takes past the budget is not ended a second time. Mutations caught: no clearing of `run.thinking` when the answer starts, no check of the user's stop before the budget's call. On the real llama-server b11783 (CPU, a tiny random model with Qwen3's special tokens and the Qwen3.5 chat template, `Engine._model_step` itself with a tool): budgets of 40 and 200 ended there - the budget's pieces, then the forced message (42 pieces in one run, 36-37 in the code review's) - Stop at about 30 pieces at 31 + 42, a stop after the step `false`, 150 tokens without a budget as 146-150 pieces; with a `<think>` pushed into the answer by a logit bias, the server's own `reasoning_budget_tokens` (25 and 8) put its message into the answer 4 and 6 times, the Hub's counting none. |
| Independent review of the work (0.30.0) | 15 tests (`tests/test_review.py`): a turn that wrote a game is reviewed by the hand-over model with only looking tools in a fresh context of two messages (the request, the files with sizes, the answer as claims), the queue names the reviewer while it works and the work's model after; with problems the report goes back fenced and the turn fixes it (one review a turn), stored as a user-role `review` row of the run with nested events and a run step, read by later turns as history, in the export, not taken for the user's message by condensing, and the next turn's token ratio is not the reviewer's; nothing to fix ends the turn; not reviewed: a plain answer, a picture, a file that came while the turn only answered, the setting off, a Settings → Tests run; an artifact reviewed from its source in `.hub/review/` (the prompt names `web_app`); a reviewer that only repeats itself "did not finish" and sends nothing back; files changed or deleted during the review named without blame; a review at the step limit (2 steps) still gets its fix; the fix may read again what was read before the answer; a reviewer whose last answer is empty, or that reaches its step limit, did not finish; only the turn's own files go to the reviewer (all changed files when it ran bash); an artifact's source is not written through a link at the file (replaced) or at `.hub/review` (no source); Retry and Edit skip the review; the parts (verdicts, finished or not, a report that cannot close the fence or speak as the Hub in any case, the request after a Continue, the report still the task when its own turn is rebuilt). Mutations of each fix caught. |
| Thinking and review in the UI (0.30.0) | In Chromium against the dev server (24 checks at 1440 and 412 px): Stop thinking beside the live thinking, the head within the width, it stops at once and says "then stopped"; a budget of 25 pieces ends a long thinking by itself (70 words instead of about 600); the review row live with its nested steps, "found problems", the fix; after a reload its report in the turn, not as the user's bubble, the reviewer's "Checked: ..." line not run into its list; an artifact's review naming it, its reviewer reading `.hub/review/pump-status.html` (on the phone the artifact panel is closed first); the settings, 8,000 by default. |
| Code review (0.30.0) | A separate agent read the diff and ran scripts against b11783 and the tests: ten findings - condensing after a review lost the fix instruction (the review taken for the latest user message), Settings → Tests runs reviewed by another model (its steps in the tested model's figures), a reviewer that looped counted as "problems", any change in the folder blamed on the reviewer and a sync starting a review, the report spliced unquoted into a Hub note, the next turn's token ratio from the reviewer, the server's budget forcing its message into answers that contain `<think>`, Stop races and a fake that answered unlike b11783, the queue naming the reviewer's model after a question, the live report shown twice, `chat_history` missing reviews, a review near the step limit leaving the fix one step - all fixed and tested. A third pass on the fixes, ten more: the loop guard refused the fix's re-reading of what it had read before the answer (three refusals forced an answer, verified), the stored report loaded remote images while the internet asks first, a reviewer ending with an empty answer counted as "problems" with an earlier line as its report, a condensing during the fix rebuilt the report without its instruction, files synced in meanwhile handed to the reviewer as the turn's work, the request after a Continue taken from a message written while the earlier turn worked, a link at `.hub/review/<id>` turning the source's write onto a file of the folder, case-sensitive fence escaping, untested guards (the answer phase, a stop then the budget) - fixed and tested; the new chat's title made by the reviewer's model when the review came last is left as it is (DESIGN). |
| Live thinking (0.28.2), video help (0.28.1) | In Chromium against the dev server, whose fake model now streams for real (the "long thinking" message: 45 lines in about 11 s), at 390 and 1440 px, 16 checks, passed in four runs in a row: the box filled and stayed at its end, every line the same from one look to the next except the last, which only grew; scrolled up with the wheel it stayed there while the text went on, back at the end it followed again; afterwards "Thought for N words", opened from the start; no sideways scroll. The 0.28.1 code failed the following check (the newest text up to 356 px below the box on the phone). An earlier version of the check that scrolled by setting scrollTop failed once in five: a token rendered before the scroll event pulled the box back - scrolling up now stops the following at once (wheel, a finger moving down). The video help in Chromium (8 checks, desktop and phone, the dev server with only Wan 2.2 5B). Not on the real hardware: a touch swipe on Søren's phone. |
| Long chats (0.27.0) | 13 tests (`tests/test_long_chats.py`): a condensed chat looks up what its notes leave out (search ranked, read whole, nothing found, a bad id, no query); the tool offered only when there is more than the model sees; BM25 ranking (both words first, Danish letters, a snippet around the match); a person's turn finds a message her device sent that was left out of the model's context; notes that replace the old ones (given to the condensing request) and that the user corrects (400 above 20,000 characters; read from the next answer on); Continue in a new chat (title "(2)", settings, `continued_from`, the folder copied without `.hub/skills` but with `.hub/outputs`, no copy left over, the handover block, the notes written from the old chat without tools or thinking, the old chat as it was, the next turn's handover text and notes, the old chat searchable); in a project ("New chat (2)", "(3)"), refused when empty or working; the chat's context figures; a message sent while the notes are written is answered after them, retry writes the notes again, options from the browser cannot start a handover; planted links (the next chat's `.hub`, a chat folder, `.hub/skills`) removed and never followed; shortening that stays the same when repeated and keeps its pointer; the last step's results kept whole except as the last resort; subagent guidance for the main agent only. 4 more in `tests/test_agent.py`: older turns' output shortened the same way every turn (the previous turn whole); old results cleared once at half the context and only when it frees 15% (the newest four whole); a server with less context than Settings say believed from its refusal; a summary that leaves no room not extended. 3 tests (`tests/test_models_delete.py`): Delete files keeps the files other downloaded models use (Wan's text encoder, the 2.1 VAE while the other 14B is there), refuses what is in use, and keeps all of Qwen-Image 2.1's files while its Turbo (which requires it) is downloaded. 1 test (`tests/test_downloads.py`). Each new test fails with its part of the fix taken out. An independent review (a separate agent, the whole diff, with probe tests) found 13 problems in the first version - among them a message sent during the notes answered with the notes again, clearing that cut results the model had not read (and the loop guard then refusing the re-read), Delete files ignoring `requires`, retry under the notes losing them, the hint showing in a fresh chat, shortening that changed a shortened result again (losing its pointer and the prompt cache), the copy's destination following a planted link - and, outside the diff, the skills cleanup following `.hub/skills -> /data`; all fixed and tested. In Chromium (17 checks, the dev server's "long chat" makes a 70 %-full answer): the hint under a long chat's last answer, the menu (Continue in a new chat; Notes once there are notes), Notes shown with headings, corrected, saved and stored, Continue from the hint (the "Continued from" mark, the notes streaming in, the title "(2)", in the sidebar, no hint in the fresh chat, the link back to the old chat), the phone width (the hint, Notes), Delete files (asks with the size, Download again, the chat model's files refused). |
| Skills (0.23.0) | 7 tests (`tests/test_skills.py`): the store - who sees what (one's own, the others' shared ones, the Hub's; a person's private skill hidden from the owner and from another person), sharing, only the maker changes or deletes, the old switched-off list read as not shared, a removed person's skills gone; Claude's format - a .zip and a .skill with one top folder, one with SKILL.md at its root, a bare SKILL.md, export and import back, a replace that keeps the sharing, the name and description rules (length, characters, "claude", XML tags, the folder's name); `read_file` on an Excel workbook (every sheet, values and formulas) and a PowerPoint file (slides, a table, notes); only the chosen skills reach the model (the system prompt, the `skill` tool, `.hub/skills/` and its removal, a project's skills); a long skill named instead of put in the prompt; the skill maker's flow (a bad name refused with the reason, then fixed; `include` into `assets/`; the draft's card, text and .zip; Add skill; a replace); a person's skills (made in a device turn, her draft not the owner's to add, shared "by Maria", used in her chat, gone with her). In Chromium against the dev server (58 checks; "make a skill" makes the fake model write a skill and propose it): Skills in the sidebar by Projects; the page's sections; a SKILL.md imported (private), shared, edited and saved, downloaded as a .zip; Use opens a new chat with it chosen; "/" lists the skills that match, Enter chooses one and takes the /word out, a chip's x and the Skills menu take it out again; Make a skill chooses the skill maker and starts the message; the card (name, files, description, Show SKILL.md, its other file), nothing added before Add skill, then among yours, in the composer's list at once, the card after a reload, Use in a new chat; Improve (the skill maker and the skill, the message); Delete; `/settings/skills` opens the page and Settings has no Skills tab; a project's skills saved by ref; at 390 px the page and the composer fit, the / list in view; a person's page (Yours, the family's "By Soren" without switch or Delete), Use, Make a skill in her device chat, Add skill, private until she shares it, then "By Maria" on the owner's page; no page errors, no refused requests. The help checks (47) and the Tests checks (39) passed again. |
| Help (0.20.0) | 4 tests (`tests/test_help.py`): what `/hub/api/help` tells the owner (code, memory, projects; Qwen-Image's three abilities; no sound or video until downloaded, then the 5B's two abilities, speech and music; Windows when the sandbox says so, asked again; the internet asking; the hand-over model, and none when unset) and a person (no code unless allowed - and then only with Landlock in the sandbox; no memory, projects, libraries, Windows or MCP); every tool named in some help item and no item naming a tool that does not exist; every Need in the help a field of the endpoint with its text. In Chromium against the dev server (41 checks), at 1440 and 390 px: the welcome link and the sidebar's Help (marked as the page); the eight sections; Make a picture and video from a description Ready, first-to-last "Needs Wan 2.2 14B picture to video" with where to get it and its Try off, Another voice "Needs Seed-VC"; the search ("karaoke" finds Vocals and music apart; nothing found said so); Open Settings to Settings, Models; Try putting the example in a new chat's message box, and an example with a file saying what to attach; a person's help (her eight sections with Skills for Memory and skills, her chats on the device and no export, no libraries or projects, code not allowed - ask the owner - without Open Settings, Try into a new chat); no sideways scroll, no page errors. |
| The chosen section and tab (0.20.1) | Søren's phone screenshot (Chrome on Android, `hub.slq.dk/help/documents`): the tab strip's grey scrollbar thumb lay over the chosen tab's 2 px underline, and the chosen tab's text was only slightly darker. In Chromium against the dev server: the help's sections as chips - one chosen, filled (background and text both differ from the others), every chip inside the 390 px screen, the section's name heading it, and the rest of the help checks as before (47 at 1440 and 390 px, a person's included); dark mode looked at (the chosen chip inverted). Settings at `/settings/system`, `cloud` and `models`, at 1440 and 390 px: the chosen tab in view (System and Cloud start off-screen on a phone and are scrolled to), tinted, a 3 px line, the strip's `scrollbar-width: none`. Not tried on an Android phone: whether Chrome there hides the strip's scrollbar as the CSS asks (`scrollbar-width: none` and `::-webkit-scrollbar { display: none }`). |
| Real hardware, chat 24 (2026-10-25) | Søren's export, 0.20.0: "Re-make this song as a live concert with a cheering audience and a big hall" with Deep Blue Something's "Breakfast at Tiffany's" (MP3, 4:18) attached; Qwen3.8 27B (Uncensored) fetched the lyrics from Genius and called `music_remake` (keep 0 by default, no clip, a rich 1990s alt-rock live prompt): ACE-Step 1.5 XL Turbo made 259 s in 40 s on the card (8 steps, about 0.6 s each). "It does not sound like the original at all - not even the same genre." Measured here on both files (librosa, 22.05 kHz): key D major → E major, tempo about 112 → 152 BPM, chroma similarity at the same moment 0.779 against 0.766-0.776 for the two songs 20-60 s apart (no relation in time), loudness flat where the song has a quiet 45-s intro and a drop at 2:10, spectral centroid 2,409 → 1,587 Hz. Its timbre encoder had heard silence (no clip). Hence 0.20.2. |
| Remakes (0.20.2) | Tests: without a clip the song's own sound (three 10-s `TrimAudioDuration` parts of its start, middle and end, two `AudioConcat`, `VAEEncodeAudio`, as the timbre - a song under 30 s whole), keep 0.5 by default, "with its own sound" and the codes check in the result, a warning that tells the user when the codes disagree, the live-effects recipe in the description and the system prompt, the recipe run with this ffmpeg (6.1.1, as in the sandbox image) on generated sound - as long as the song, nothing clipping. On the CPU ComfyUI v0.42.3 with the 0.18.0 stand-ins: the remake with a clip, without (the 6-s song whole) and with three parts of an 8-s song (2-s parts - 10-s parts of a 40-s song did not fit this container's 8 GB with the full-size VAE on the CPU): each ran to its file, and the node's check reached the job's history ("agree": 1.0); the check in bfloat16 too (100 %, random and structured latents). The hall's level measured by hand on chat 24's song: about 5 dB under it with `wet=10,volume=2` (inaudible, 31 dB under, with afir's defaults). Not on the card: whether remakes now follow their song, and the check on the real weights. |
| Tests (0.21.0) | 15 tests (`tests/test_evals.py`): the puzzle has exactly one solution (every arrangement tried against the clues as the prompt words them), the fixtures hold clear answers (Q2 region 13.5 % and the best month 32 % ahead of the next, the manual's facts on their pages, the log's three September failures, no tie at the fifth word in either text, ties that sort alike in any culture), every case complete and every sandbox case in `check_lib.py`, reading answers (Danish and English numbers, the SVAR line, language, bullets, JSON), every Hub-side check on a good and a bad answer, the sandbox's checks on real files with this machine's python3, ffmpeg and Tesseract (a .docx and an .xlsx made with python-docx and openpyxl, a cut-out, an "edit" that changed nothing, a tone, a zooming MP4 made from the boat picture), a run through the agent (chats hidden from the list but there by id, `tests` jobs at background priority, a skipped case, thinking off as asked), questions answered as the case allows (web search allowed for the web case, denied for another), the sandbox's checks through the fake sandbox running the real command (code.debug: the fixed module passes 5 + 5 tests; unfixed it fails; run offline in the case's folder), Stop and the time limit, the export (README, summary, results, each case's files and its chat's bundle; the temporary ZIP deleted once sent), deleting a run (chats and folders gone), a run cut short by a restart, and a person refused. End to end against the dev server with the real sandbox daemon (`execd.py` here: Landlock ABI 7, offline commands): a fake model answering each case as a good model would (`tests/dev_evals.py`, real tools) - all 24 cases ran in 31 s; the 17 whose work is real passed (the chart from pandas, rapport.docx and budget.xlsx, roman.py against the hidden tests, the four bugs, the C# word counter built and run with `dotnet run` offline on the hidden text, the artifact, the folder task), and the 7 that got the fake services' pictures, silent sound and test-pattern video failed or passed in part on exactly the checks that should catch that (not blue, no transparency, -91 dB, 3.0 s instead of 25-40, the video's first frame not the picture). The export read through: summary, every case's chat bundle. In Chromium (desktop and phone, 39 checks): the areas and cases, choosing, the live panel, the counts, the results opened with a failed case's crosses, the details with the time breakdown, Export downloading the ZIP, the case's chat marked Test and not in the sidebar, the tag back to Tests, Delete; no sideways scroll, no page errors. |
| Not finished, and Continue (0.22.0) | 3 tests (`tests/test_continue.py`): a turn at the step limit (4 here) keeps a `limit` step, emits `step_limit` and ends with the new note; Continue adds only the continue block, the model is told the step limit and not to start over, a finished turn is not continued (409), the transcript says both; a turn still working is not continued, a stopped one is ("They stopped your last turn"); a person's device turn with a continue block - extra keys dropped, an odd reason and steps made safe. In Chromium against the dev server ("endless": a file each step; 19 checks, desktop and phone): the card's amber bar with "4 files so far" and Continue, the Continued mark (not a message), the turn going on, the old card keeping its note without the button; a turn stopped in its second step marked the same and continued; no sideways scroll, no page errors. |
| Real hardware, first test run (2026-10-25) | Søren's export of Settings → Tests, 0.21.0: Qwen3.6 35B-A3B (Normal), every case, 1 h 0 min. The 16 cases before video passed every check in 10 min (6-94 s each; the chat model at 71-81 tokens/s; 11 s waiting for the card in all): the puzzle, the word problem, JSON, Danish under rules, the CSV in Danish number format, the manual's later page, the log's needle, the Word report, the budget with formulas, the poster (Qwen-Image 2.1, 800×1408: "JUL I HALLEN" and "12. DECEMBER" spelled right - Tesseract read them only from its enlarged and inverted copies), the edit and the cut-out (1 min 13-14 s in the tool), the sign, Danish speech (Røst v3 Turbo: 11.4 s in 47 s on the CPU), music (ACE-Step 1.5 XL Turbo: 30 s in 23 s) and a sound effect (Stable Audio 3 Medium: 6 s in 7 s). Read by hand: the invitation called Friday 20 November "torsdag" (now a check), and two Danish slips ("echte", "indtasting"). Video from a description: the 5B at 1280×704 and 121 frames sampled at 28-41 s a step (20 steps; 10-13.5 minutes a try, the first the slowest), then ran out of memory in `VAEDecode` ("Tried to allocate 18.56 GiB ... 9.30 GiB is free", 4.94 GiB allocated and 8.90 GiB reserved by PyTorch) - four times, the model asking again each time; then the 14B, whose node list ComfyUI did not send in time (ReadTimeout). After three failures in a row the turn was handed to Qwen3.8 27B, whose load ran out of memory (ComfyUI still held the card), as did every chat model load after it: the seven remaining cases ended in 2-22 s with that error. Hence 0.22.1. Not known: why ComfyUI stopped answering and kept the card (its log, item 56). |
| The card after a failed job (0.22.1) | 8 tests (`tests/test_card_recovery.py`): with stubs, a chat model that did not fit (llama-server's "out of memory") loads after ComfyUI is told to interrupt, clear its queue and free the card, and other load failures are not retried; a card in use is cleared before a chat model loads, an empty one left alone; a ComfyUI whose `/free` leaves the card in use is interrupted and cleared. Through the scheduler against the fakes (the fake supervisor now reports the VRAM in use and fails a start that would not fit; the fake ComfyUI records interrupts and queue edits and can be too busy to list its nodes): a chat turn after ComfyUI held 22 GB loads its model once, after the clearing; a card that stays full ends the turn with the out-of-memory error after two starts; a video out of memory three times (different prompts) is not handed over, says not to repeat it, and each job is interrupted and deleted from ComfyUI's queue; a busy ComfyUI lends its last node list. Both graphs end in `VAEDecodeTiled`. ComfyUI v0.42.3 on CPU with the stand-ins: every video graph as the Hub builds it runs to the end (MP4s with the frames, size and rate it reports); the 5B's decode in small tiles (64 px, to make it tile at 192×128) with one time tile differs from the whole decode by 1.1 of 255 on every frame, with time tiles of 8 frames by 1.5 and up to 2.0 after the first tile - random weights, so plumbing, not looks. ComfyUI's own fall-back read in its code (`comfy/sd.py`): it sizes the tiles from its estimate of the whole decode (`8000·h·w·256` bytes in bf16 for this VAE: 13.4 GiB at 720p), which allows 1024-px tiles. |
| Real hardware, second test run (2026-10-25) | Søren's export, 0.22.1: Qwen3.8 27B ("Qwen3.8 (Adv)", thinking effort low), every case, 1 h 7 min, no errors - 19 passed, 3 in part, 2 failed; the chat model at 30-33 tokens/s. Video from a description: the 5B, 40.5 s a step, then the tiled decode and saving in 86 s - 15.5 minutes, a right clip (`VAEDecodeTiled` works on the card; no seam across the tile edges in the sky), but of a red origami *dragon*: the model wrote the prompt in English and took "papirdrage" (a paper kite) for a paper dragon. Video from a picture: the model chose the 14B picture pair; its first step came after 65 s, then nothing for 162 s, then the websocket closed (`ConnectionClosedError`) and the Hub gave the job up and cancelled it; loading the chat model again took 300 s (about what the clearing's two waits take if the card stays in use); the 5B then made a clip in 801 s (35 s a step) that keeps the picture only in the top-left corner of its first frame and is flat colours after (white, yellow, black, a new one every four frames) - the check "it starts from the picture" caught it (45.9 of 255). The edit "failed": the model turned the ball blue with a hue shift in Python, pixel for pixel right, and the check wanted `image_edit` (fixed: results are judged). The cut-out passed, after 3.5 minutes of its own checking and taking the shadow away - and both runs' cut-out came back at 1248×832 for a 768×512 ball, which the model called the original's size (fixed). The invitation was right, followed by a ticked list of the rules quoting "hyggelig" (now its own check); the page's formula was written `(c * 9) / 5` (now read); the poster was right ("ULI HALLEN" to Tesseract; now read whole). Danish slips throughout: "invite jer", "effulgt", "nest størst", "Seksktion", "nulstøtning", "Klaret", "tømrer", "Tempoforfaget", "så den er medtaget" for one it left out - more than Qwen3.6 35B-A3B's in the first run, at the same temperature 1.0. |
| Following a job, sizes, checks (0.22.2) | Tests: a job ComfyUI no longer has (neither in `/history` nor in `/queue`) ends at once, one still in the queue is waited for (the fake ComfyUI now has `GET /queue`, running and lost jobs and a chosen picture); a cut-out scaled to the original keeps its transparency and its edge colour, an edit keeps the original's size, a 6 MP original keeps the model's, the tools say the size; the invitation with a list after it fails only "nothing after the invitation"; the page with `(c * 9) / 5`; a picture the turn's own code made is judged; a clip jumping between flat colours fails "it moves smoothly". The poster check on both runs' posters: both read whole ("JUL ALLEN", "ULI HALLEN"; "13 DECEMBER" refused). Frame jumps measured on the second run's clips: the kite 1.3 of 255 at most, the broken clip 107, ffmpeg's test pattern 2.4. ComfyUI v0.42.3 on CPU (a slow graph of its own nodes): the websocket made to close after two messages - the Hub's client asked instead and got the job's six pictures; ComfyUI killed and started under a job - the socket closed ("no close frame received or sent"), the client waited through the refused connections and said the job was lost 13 s after it began, as soon as ComfyUI answered. |
| Real hardware, chat 21 again (2026-10-25) | Søren's export, 0.20.2: "can you try again to make the game?" - Qwen3.8 27B (Uncensored), thinking on, effort low; handed over to Qwen3.8 27B after three failed calls in a row. 60 model steps in 47 minutes (2,843 s of model time, median 25.9 tokens/s, prompts growing from 23K to 45K tokens of the 64K; the tools 3 s in all), then "Stopped after 60 steps". Steps 9 and 17 sent the next part without `append` and replaced the file (18 KB and 22 KB written), and steps 10-21 rebuilt it. The game it left, run here headless (a DOM stub, frames by hand): the file is whole and its script parses, but Start freezes it - level 1 has no empty cell (`:` read as a brick everywhere), so no enemies, the level counts as cleared, and `spawnPortal()` throws on null in the first frame; levels 2, 9 and 12 alike, the other eight start with two enemies. The model had found the cause and was one of four fixes in when the limit came. Hence 0.21.0's guard against replacing a file written in parts; the step limit is Settings → Assistant → "Most steps in one turn" (60; up to 300). |
| Real hardware, chat 17 (2026-10-24) | Søren's phone screenshot (Chrome on Android, `hub.slq.dk/c/17`): "a radio tech jingle for SLQ HUB, about 10 seconds" - one `music_generate` call (no mixing), Qwen3.8 27B, 1 min 9 s; the answer and its stats line, but no files card. The same flow against the dev server with the current build in Chromium as a Pixel 7 and an iPhone 13 shows the card, live and after a reload, also with the page offline for 4 s, frozen (Android's background tab) until the turn ended, reloaded mid-turn, or another page opened meanwhile. The screenshot matches a build from before 0.12.0 exactly (the header's Files button since 0.5.0, the card since 0.12.0; an unknown tool's row shows its first argument), so most likely a tab loaded before yesterday's updates and never reloaded - not confirmed (ask whether a pull-to-refresh shows it). Found on the way: offline as the turn ended, the page never showed the answer (fixed in 0.13.6). |
| Internet for the assistant, pinned fetch, the inner network (0.15.0) | 12 tests (`tests/test_internet.py`): Allowed is as before (no question, the old prompt text); asking first, a search asks with its query - allow once, deny (the model hears it was declined), always (kept; the next search goes ahead) - and the prompt no longer says the sandbox has internet access; three declined calls hand nothing over (they counted as three failures: a stronger model or the cloud would have taken the turn); a page asks per site (the same host in capitals does not ask again, another site does; once leaves nothing); a redirect within the site (dr.dk → www.dr.dk) is followed, one to another site stops with the new address for the model, unless the owner always allows that site, and every redirect is followed when the internet is allowed; code runs offline (`offline` sent to the sandbox, the result's note) unless it says `internet: true` (also "true" and 1), which asks - allowed once with `end_leftovers`, and `approval_answered` in the events; always for code, taken back in Settings; without offline code (no Landlock ABI 4, or the daemon's `offline: false`) every command asks; a person is asked without "always" (refused by her approve route) even where the owner always allows; the setting saved through the API and `internetAsks` in the auth status (signed in only); a file name with `$(...)` stays a name in the OCR command (it ran in the shell before: `!r` quoting); the compose file's networks and the firewall's addresses agree. 7 tests (`tests/test_netfetch.py`): only public addresses (IPv4 first), the connection to the checked address with no second lookup (a name that resolves only for the check still reaches the server), HTTPS on the pinned address with SNI and the certificate verified against the name (a certificate for another name refused), every redirect checked and pinned, an app's picture URL on the LAN's public range (30.11.0.0/20) refused (before, the Hub fetched it), IDN names looked up as the connection names them (`xn--strae-oqa.de`, not `strasse.de`). 6 tests (`tests/test_sandbox_daemon.py`, real Landlock): the owner's offline command cannot connect (not even to localhost: "Permission denied") while it writes its files as usual, a person's confined command with `offline` cannot either; MPTCP, TCP Fast Open by `sendto` and `sendmsg`, and UDP all open without limits, all refused offline (Unix sockets stay), a person's online command keeps UDP but not MPTCP or Fast Open - without the seccomp filter the same test finds all of them open offline; the daemon reports `offline: true`; the socket filter builds for x86_64 and arm64; the self-test's "offline code" line (PASS through the real daemon, FAIL when the daemon ignores `offline`, WARN without ABI 4); a command allowed online once leaves nothing running (background, `setsid`, `nohup`); where Landlock cannot limit connections (ABI 3) offline is refused, not run unlimited. 1 test (`tests/test_people.py`): a hand-over in her chat gives the stronger model her prompt (it gave it the owner's: his name and memory index - an older bug found by the review). By hand with ABI 7: every way out under `confine.py --offline` and a person's limits, and inside a Docker 29.9.1 container with the default seccomp profile as uid 1000 (as the sandbox runs): TCP, MPTCP, Fast Open, UDP and ping sockets open without the filter, refused with it; listening, Unix sockets, netlink and `localhost` from /etc/hosts still work. Docker 29.9.1 here with the compose file's networks and the real firewall script (30 checks): before the rules a model container reaches the internet, the LAN and the VM; after them none of the three, the Hub reaches the models by name, the internet, the LAN and the sandbox, SearXNG and the sandbox keep the internet, the sandbox loses the LAN, the models and the VM, both published ports answer, a second run adds no rule; the Hub's default route through `core`; 0.14.0's containers moved to `inner` by `compose up`; the updater's way-out probe (`update.sh status`/`firewall`) through real `compose exec`: "open" before the rules, "no way out" after, "not running" for a stopped one. The firewall sync (copy, daemon-reload, restart; nothing copied when unchanged) with a fake systemctl. In Chromium against the dev server (21 checks): the setting, the empty always-allowed list, a search asking with its query and "Waiting for your answer", allow once, a subagent's search asking inside its row with the turn waiting for you, a picture from the web shown as a link and not loaded, always (the next search does not ask), code with internet denied (the call says so), a site asking with its host, Settings listing Web search and www.dr.dk, Ask again, the MCP tab without them, a person on a Pixel 7 asked without Always, her answer going through, no page errors, and the picture loading again once the internet is allowed. An independent review (a separate agent, the whole diff) found: offline code could still connect by MPTCP (and, found while checking, TCP Fast Open); "Allow once" left background processes online; redirects reached other sites unasked; three declines handed the turn over; IDN names resolved to another domain; long commands cut without a sign; the buttons staying after an answer and a subagent's question not shown as waiting; docs promising more; app picture URLs not checked against the LAN's ranges; and the older hand-over bug in people's chats - all fixed, and HTML artifacts loading from the web in the browser documented as not covered. A second pass of the same review confirmed every fix by running it; of its remaining low findings, a remote `srcset` candidate after the first is now dropped (every `srcset` goes while asking), the seccomp filter is required wherever Landlock limits connections (a person's online command no longer runs without it), and ptrace was tried: a uid-1000 process can attach to another unconfined, but offline code gets "Operation not permitted" (Landlock's domain rule), so it cannot drive an online process that way. The remote-load filter in Chromium against crafted HTML (13 checks): https, protocol-relative, backslash and tab-split addresses become links; the Hub's own and `data:` pictures stay; `srcset`, picture sources, video, SVG images and style backgrounds lose their web addresses; links stay; no request left the page. Not on the VM. |
| Windows programs (0.16.0) | 16 tests (`tests/test_windows.py`): `windows_app` only where the sandbox's `/health` says `windows` (asked again after the cache) and not in a person's chat, the system prompt's two texts; a run's request (the target as a sandbox path, the steps as given, the default screen and timeout, `ocr` for a model without vision, `ArtifactsPath`, the build's own time), its screenshots read only from the folder it was given and deleted after, the steps, windows and console output in the result, a failed step as news not a failed call; steps as a JSON string, a screen size, the timeout capped, bad steps and targets refused before the sandbox; no answer from the sandbox; asking first it runs offline without a question, online where internet for code is always allowed, asks where code cannot be kept offline. winshot's parts without Wine: PE kinds (x64, x86, .NET Framework, arm64, not a program) and the refusals, the build's program or its errors (paths and the project suffix stripped), the program's windows parsed from `xwininfo` (Wine's own, 1x1 and unmapped ones left out, a title with quotes), coordinates relative to the first window and off-screen or non-finite ones refused, finding text (whole words, a word's start, inside one word, case), the prefix settings, `--check` and its refusal. dotnet_windows: the versions read from `BundledVersions.props`, pinned files, a `.conda` unpacked by member and one that climbs out refused. `test_a_real_run_under_wine` (opt-in, `SLQ_TEST_WINE=1`) passed here: a WinForms program built, "Søren" typed, Greet found by its text, the dialog in the shot, closed by Return. By hand, the real image (`docker build` of `services/sandbox` on a clean Ubuntu 24.04 base, Docker 29.9.1 with the default seccomp profile, as uid 1000): the packs placed as 10.0.13 and the offline build proved during the build; `/health` with `windows: true`; through the real daemon, offline as the owner: a WinForms project built and run (11 s), "Søren" typed, Greet and OK found by their text, a drop-down list's "Pump 3" and File → Exit clicked by text (the program ended, exit code 0), OCR text per window for a model without vision; a slider dragged (980 → 357 rpm), WPF shown and clicked, a startup crash reported with its .NET exception; the self-test's "windows programs" line PASS (10 s); without an init, ten zombies per run, with `init: true` none. The dev Hub wired to that container in Chromium (4 checks): the fake model wrote a project and called `windows_app`; the row "Tester (6 steps)", its steps and three real screenshots. Measured on the way (winshot's notes): Wine 9's virtual desktop drew a self-moved window at twice its position; managed windows without a window manager waited 2 s per dialog; as Windows 10 a WinForms menu ended the program; Tesseract on the whole screen missed a drop-down list's rows. **Typing**: 0.16.0's path (libX11/libXtst by code point: a spare key code remapped to each character, then XTEST) was checked only against an X client that records what it receives (python-xlib); under real Wine it failed - see the 0.16.1 row. Not on the VM. |
| Typing into Windows programs (0.16.1) | In this build container, not in the built image (no Docker daemon or Docker Hub here): Ubuntu 24.04.5, kernel 6.18, the image's packages from Ubuntu's archive (wine64 9.0~repack-4build3, xvfb, xdotool, x11-utils, zstd, tesseract with dan, dotnet-sdk-10.0 10.0.113), the Windows packs and runtime 10.0.12 placed by `dotnet_windows.py` (the offline WinForms build proved), a prefix from `winshot --setup` as uid 1000, `LANG=C.UTF-8`, as the sandbox runs. A WinForms program that writes what its text box holds, and each KeyPress, on Return. **0.16.0's typing, measured:** "Hello ÆØÅ æøå" gave "ello �� ���" (the first key lost; every Latin-1 letter U+FFFD); letters, digits and spaces ("Hello World ABC xyz 123") arrived after the lost first key; in WPF "Søren ÆØÅ æøå — 😀" gave U+FFFD for every letter, "—" and "😀" right; a program busy 120 ms per change got "br5." of 43 characters. Wine's `+key,+event` trace: the first key reached Wine as `VK_NONAME` (its MappingNotify was processed only after that KeyPress) and `ToUnicodeEx` found no key for it; later keys got a virtual key. Tried and dropped: legacy (Latin-1) keysyms fixed the letters only; 250 ms between keys, a remap 0.3 s before the first key and 50 ms between remap and press did not bring the first key back; a real key (Shift, space) before it did; a busy program scrambled regardless (one remapped key code, read late). **HubKeys** (SendInput, checked with `ToUnicode`; Wine's `VkKeyScanW` gave c for č and ? for Ж before the check), each exact: Danish idle; 43 characters with the program busy 120 ms per change; WPF; "a—b €c čd Łe Жf 中g ✓h 😀i"; every printable ASCII character; no click before typing; a multiline box with Return and Tab over two type steps; a click on a second box between two texts with the first box busy 150 ms per change - without the barrier the second text landed in the first box, with it each in its own (the second barrier waited 741 ms; idle 0 ms). The helper starts in 0.1-0.2 s. `winshot --setup` builds it with no package source and starts it under Wine (the whole setup 19.5 s; the prefix stays 19 MB) - started first with setup's Wine environment it failed (`mscoree` disabled: Wine could not load `System.Runtime.dll`), so it runs with the programs' environment. The self-test's probe through the real winshot: PASS, 10.5 s; through 0.16.0's winshot: FAIL, "arrived as "�ren: ��� ���"". Tests: 11 new cases in `tests/test_windows.py` (the protocol against a fake helper - barrier order, the note when the program is busy, five failures; `check` needs the helper; the source; an offline build with the real SDK; the self-test's verdict), and the two opt-in real ones (0.16.0's, now checking that Danish letters and an emoji arrive exactly through a WinForms program; new: a click between two texts on a busy program) pass here as uid 1000 and fail against 0.16.0's winshot ("a:sss|b:second ���"). Not on the VM, not in the built image. |
| Allow in this chat, the card while asking (0.16.0) | Tests: a search answered "Allow in this chat" (no second question in the chat or its subagent, the next chat asks, listed in the chat's `allowed`, taken back with `DELETE .../allowed?tool=`, gone with the chat; a bad decision 400); an MCP tool the same way (not kept as "always"); a person is not offered it (`can_chat` false, her route refuses `chat`). The scheduler: a paused lease frees the card (an image job switches to ComfyUI and runs, `resume()` waits, switches back, the same ticket; job meta `resumed`), a turn stopped while queuing again leaves nothing. The agent: while a question waits nothing holds the card, background jobs take every slot, the answer's `approval_answered` comes at once, then `queued` until a slot frees, then `started` and the tool; and Stop while the question waits leaves the card with the other jobs and never re-queues (no `approval_answered`, nothing pending) - before, `_ask` resumed in its `finally` even on cancel, so a stopped turn took the card back only to let it go. In Chromium against the dev server (6 checks): the four buttons, no second question, the chat menu's "Allowed in this chat - Web search", the dialog, Take back, asked again. |
| Artifacts while asking, the updater's hand-over, Hugging Face (0.16.0) | In Chromium against the dev server (9 checks, "remote page": an artifact with a picture, a stylesheet, a script and a fetch from the web, and a link): asking first, the page has `frame-src 'self'`, the fetch is rejected, nothing reaches the web (each blocked by the policy, the browser says why), no `allow-popups`, the link leaves the frame on Chrome's error page without a request; allowed, the page has no `frame-src`, the artifact loads all four as before. A guard script in the page also removes WebRTC (which Chromium does not gate by connect-src) and strips any frame a script adds, so neither a direct `RTCPeerConnection` nor a nested `srcdoc` frame reaches a STUN server - checked with a separate Playwright harness built for it (0 packets by either route across direct/dynamic/static/document.write, normal scripts still run), not through the dev server's "remote page". The page's `Cache-Control: no-cache` matters: with the first page cached, the link's request did go out. The updater: 7 tests (`tests/test_hub_update.py`) - a changed updater hands over after the fast-forward (the state written), the new one takes over (the file gone, its flags), one that does not start puts the code back, its own failure is the result, a resumed update continues from the build without starting over, a resume file it cannot use is left in place (so the old updater rolls back as "did not start"), `--resume` hidden from `--help`; `update --resume` of the real script against a scratch `HUB_ROOT` (it reports and stops at the build). Add from Hugging Face: the trees of `JonathanColetti/Qwen3.8-27B-Uncensored-GGUF` (MTP and noMTP twins, a draft model, `vision-f16`) and `HauhauCS/Qwen3.8-27B-Uncensored-HauhauCS-Aggressive-MTP-GGUF` (a FastMTP sidecar; Hugging Face's 1.86B parameters are the sidecar's) as Søren saw them (2026-10-24): twins labelled `Q4_K_M` / `noMTP-Q4_K_M`, the draft and the sidecar left out, `vision-f16` as the projector, a big "Vision" model kept as a model, the parameter count dropped when the smallest file has more than 40 bits per weight (F32 is 32, so a real F32 repo keeps its count), and two projector files that would read the same label told apart by their folder. |
| C# in the sandbox (0.15.1) | 3 tests (`tests/test_dotnet.py`): the image installs `dotnet-sdk-10.0` without recommends and sets no telemetry, banner or build servers - and not `EnableWindowsTargeting` (with it set for every project, even a plain console app's restore fetched `Microsoft.WindowsDesktop.App.Ref` 10.0.13 from NuGet, so nothing built offline); bash sends `ArtifactsPath=<working folder>/.hub/dotnet`, a person's inside her turn; the system prompt and the bash description tell the model about C#, Windows programs and the publish command, and a person without code hears nothing of it. The real SDK (Ubuntu's 10.0.113, runtime 10.0.13) installed here: a console app made, built and run (8 s, then 2.7 s), with `ArtifactsPath` the project folder keeps only its sources (bin/obj under `.hub/dotnet`, several projects side by side), `dotnet publish -o publish` puts the program in the folder; no MSBuild or compiler server left running; built and run through the real daemon as the owner offline, as a person online and as a person offline (Landlock and the seccomp filter: 7 s each). The WinForms template's build got past the Windows check and stopped only at NuGet, which this build environment cannot reach. The updater's backup leaves out NuGet caches and `.hub/dotnet` (a tar of a fake data folder). The image's new layer, copied from the Dockerfile, built with Docker 29.9.1 on a clean Ubuntu 24.04 base with the official image's package sources: SDK 10.0.113 without the AOT packs (546 MB); in a container with no network at all, as uid 1000 with a fresh home, a console app made, built and run in 7.6 s, its output in `.hub/dotnet`, no build server left. The full sandbox image not built here (Docker Hub is not reachable). Not on the VM. |
| Model names (0.14.0) | 4 tests (`tests/test_models_names.py`): a chat model renamed (spaces tidied) shows in `/hub/api/models` with `name_card`, in `/v1/models`' `name`, not in `/api/tags` (ids), and in the system prompt as "Store hjerne (Qwen3.8 27B)", while the request goes to the id; it survives a new catalog (restart); "" or its own name goes back and leaves no override; its thinking setting keeps the name; a name another model has (any case) is refused, 60 characters at most, helpers and unknown ids 404, a person may not rename (403) but sees the name; the hand-over: the small model reads "Store hjerne (Qwen3.8 27B), a stronger model", the big one "handed over to you by Lynet (Qwen3.6 35B-A3B)", the notice "Handed over from Lynet to Store hjerne"; a picture model: the image tool lists "qwen-image-2.1: Billedmaskinen (Qwen-Image 2.1)" and the result says "with Billedmaskinen"; an added model's name changes in its own entry ("" = its id). In Chromium against the dev server (12 checks): Rename in Settings → Models for a chat and a picture model, the list with the model's own name beside, the Defaults choice, the composer, the answer's footer, the picture menu, "Use Qwen3.8 27B", a taken name refused in a toast; on a Pixel 7 the dialog and no sideways scroll. Not on the VM. |
| Open page across an update, lost stream (0.13.6) | A test: `X-Hub-Version` on the UI's answers (auth status, chats, health), not on the model API's. In Chromium as a Pixel 7 against the dev server (9 checks): no notice while the version stays; a newer version (the answers rewritten in the browser) after the page comes back into view gives "SLQ Hub was updated to 9.9.9" with Reload, and Reload loads the page without it; offline for 12 s while the turn ends - what streamed stays, and back online the answer, the files card and the stats come; the first stream cut without an end and the reconnect answered 502 - the page follows the turn again (3 streams) to the answer and the card. The same two connection checks fail with 0.13.5's chat view. Not tried: a real phone, a real proxy. |
| Music in one piece, metadata, export (0.13.5) | Tests: the system prompt's sound section (one music call makes the whole piece only when a music model is there; the ffmpeg mix command; "makes" for one tool), the music and sound tool texts (a solo in the music prompt; with no music model the sound tool says separately made music does not fit), the export's `made/` (the newest turn's version of a file, a file gone from the folder and one too big said so, subfolders kept). ComfyUI v0.42.3 on the CPU with `--disable-metadata`: an MP3 from `SaveAudioAdvanced` and a PNG from `SaveImage` without the prompt (without the flag both carry it). The mix command run with ffmpeg 6.1.1 (the sandbox's version) on a 48 kHz stereo and a 24 kHz mono MP3; the wrapper: no banner, `-version` still answers, ffprobe works. The sandbox and ComfyUI images themselves not rebuilt here. |
| Sound, full weights only (0.13.4) | 22 tests in `tests/test_audio.py`: the request carries only key, family and files (no speed knobs) and a capped piece is named in the result; a `settings.json` from 0.13.3 with `sound.speech_speed` loads without it and the whole Sound section saves (the key is still refused when sent); the samples list skips 0.13.2-0.13.3 speed runs, missing files and bad names; with both Røst models downloaded Danish goes to Røst v3 Turbo and the tool says so, the Sound setting still picks Røst v3. The real speech service (random weights, 2 threads) with the self-test's speech lines: one sample per model, speech.json without settings, the WARN for a piece that ran to the ceiling. In Chromium against the dev server started with a 0.13.3 settings file (27 checks): Turbo first on the models page, no speed choice, the Danish choice and its help, Save over the old file (the stale key gone from the file), one sample per model playing, speech in a chat by Røst v3 Turbo, phone width. Not on the VM yet. |
| People (0.11.0) | 21 tests (`tests/test_people.py`; 0.93.0: the design open in her 3D editor named to the model, and only a `.3d.json` she sent): adding, changing, signing out and removing a person (user names, case, passwords); home only (refused from outside before the password; a session taken outside is signed out) and away; every owner route 403 for a person, the sync API and the model API (`/v1`, `/api`) 401; settings reduced to three defaults with no secrets; a device turn (her name and no memory in the system prompt, no bash/memory/library tools, the photo seen, no chat/run/prompt rows left, folder and photo gone after `/done`, the queue log with her name and "Chat"); pictures, files and artifacts back to the device, an artifact changed in the next turn; bash only when allowed and Landlock present, sent confined; turns private between people and bad requests refused (paths out of the folder, `.hub/home`); the queue as a person sees it; swept turns and ledgers (a list written into the folder by her code is ignored); the run dropped and deleted files reported; ComfyUI's history entries and output/input pictures deleted for her and kept for the owner; a picture the owner or another turn stores meanwhile kept; her skills (since 0.23.0 in `tests/test_skills.py`); at most four turns waiting for a device; the time each message was sent, from the device. 5 tests (`tests/test_sandbox_daemon.py`, real Landlock, skipped without it): a confined command reads and writes its folder only (not a sibling file, another turn's folder, `/root`; `TMPDIR` inside), `/dev/null`, `/dev/urandom`, process substitution and child processes work, `/dev/shm` and `/dev/pts` do not; background, `setsid` and `nohup` processes are killed when it ends, the owner's are not; bad confine settings refused. By hand on this build machine (kernel 6.18, ABI 7) as uid 1000: Landlock denies a confined process another process's `environ`, `mem` and `maps`, while `cmdline` stays readable (documented). The Hub's ComfyUI client against real ComfyUI v0.42.3 (CPU, a LoadImage → SaveImage graph): with `keep=False` the output file, the input file and the history entry are gone; with `keep=True` they stay. In Chromium (Playwright, 19 checks): Settings → People (add, list, the user name from the name), her chat at phone size (her sidebar, the thinking levels, no libraries), a title, a picture shown from the device's store, an artifact, an attachment and a file the assistant wrote in the Files panel, both chats and the picture after a reload with the Hub's copies gone, the owner seeing none of it, Export all chats → Import on a second browser with the picture, her session refused by the owner API, and not one refused request from her pages. An independent review (a separate agent, the whole diff) found five issues - `/dev/shm` writable, disabled skills readable, abandoned turns unbounded, the model API open to her session, `/proc/<pid>/cmdline` visible - the first four are fixed, the last is documented. |

## Not verified - check these on the real system

1. **create-vm.sh** on the real Proxmox host: storage names, the hostpci copy
   from VM 104, cloud-init snippets on `local`, the guest agent IP wait. (The
   first VM was made by hand.)
2. **llama.cpp on the card beyond the self-test**: VRAM with Qwen3.8-27B and
   its 80K pool (~21 GiB expected; the Hub had preloaded the model, so the
   self-test's 0.3 GB was before the load - from 0.1.5 it prints the VRAM in
   use after its chat), tokens/s on long answers, two parallel requests,
   Qwen3.6-35B-A3B, switching between them.
3. **Qwen3.8 templates**: tool calls parsed by llama-server (`--jinja`),
   `reasoning_content` passed back within a turn, `reasoning_effort`
   (low/medium/xhigh), `enable_thinking`. The Hub also parses text tool calls
   (Qwen3-Coder XML and Hermes JSON) as a fallback.
4. **ComfyUI on the card**: FLUX.2 klein 4B generates and Qwen-Image 2.1
   edits on the card (chat 9, above), and the LLM loads again after it.
   Qwen-Image 2.1 generated in the first test run (an 800×1408 poster with
   its text right, 39 s in the tool with the swap; an edit and a cut-out
   1 min 13-14 s each). Not seen yet: whether its int8 kernels or the bf16
   fallback ran (ComfyUI's log says), the self-test's image line (`sudo bash
   /opt/slq-hub/update.sh compose exec hub python -m app.cli selftest
   --images`).
   ERNIE-Image is untried too: whether the prompt enhancer answers in English
   for English requests, how long enhancer plus the 16 GB model take on
   gfx1100, and RAM with three large files in ComfyUI's cache. New in 0.6.0
   and untried on the card: Z-Image Turbo (bf16), Chroma1-HD with the
   template's fp8 files (RDNA3 has no fp8 maths; ComfyUI should dequantize to
   bf16 - if it fails, the same repository has the bf16 `Chroma1-HD.safetensors`,
   17.8 GB, and `comfyanonymous/flux_text_encoders` has `t5xxl_fp16`), and any
   SDXL checkpoint.
5. **Embeddings and re-ranking**: text embeddings answer (1024 dimensions);
   the Qwen3-VL-Embedding chat format in `app/rag/library.py` and the
   re-ranker's score scale (log-odds or probability: both handled) wait for
   the first library upload.
6. **Nginx Proxy Manager**: hub.slq.dk works from Søren's phone (2026-10-22:
   signed in, the start page with his models). Not confirmed through it yet:
   SSE streaming of a long answer (`proxy_buffering off`), uploads
   (`client_max_body_size`): 2026-10-30 a LoRA upload got NPM's 413 (INSTALL.md said 600m, now
   3200m) - not yet seen to go through after the change.
7. **PWA** install on a phone through hub.slq.dk.
8. **FamilyLog** against the Hub's Ollama API with its real settings, and
   TwinCAT Coagent (format still unknown; all three formats and CORS exist).
9. **Days of uptime with the card**: no `kvm run failed Bad address` or
   `stuck in D3` (see "The D3 problem"); whether stopping and starting the VM
   (not a reboot inside it) needs a host reboot.
10. **PCIe atomics**: the guest has none, likely because the card is passed
    with all its functions (QEMU 8.2+ enables AtomicOps on the root port only
    for a single-function device). KFD, llama.cpp and torch work without.
    Passing only `0000:0a:00.0` should give them - not tried, only worth it if
    something needs them.
11. **Add from Hugging Face against the real site**: it works there - Søren added `ornith-ai/Ornith-1.5-9B-GGUF` and `HauhauCS/Qwen3.5-9B-Uncensored-HauhauCS-Aggressive` (both the BF16 file, 18.0 and 17.5 GB): looked up, downloaded by the Hub's own queue (so `app/downloads.py` has moved real multi-GB files), and Ornith loaded on the card (qwen35 architecture, llama.cpp b11783). Not tried: the tree API's pagination, a gated repository with and without `HF_TOKEN`. The VRAM rating is a rule of thumb (weights vs. card), not a KV-cache calculation.
12. **Files in a message with the real model**: whether Qwen3.8 edits a file
    it was given in the message with `edit_file` straight away (the text is
    exact, without `read_file`'s line numbers), and whether 30% of the
    context for file text is the right share in long project chats.
13. **Civitai against the real site**: the API shapes come from Civitai's
    own source (github.com/civitai/civitai: `src/pages/api/v1/models/[id].ts`,
    `src/pages/api/download/models/[modelVersionId].ts`, read 2026-10-22);
    the real API could not be reached from where this was built. Not tried:
    a real lookup, which models need `CIVITAI_TOKEN`, a resumed download on
    its storage, models hidden by region.

14. **The phone chat page on real phones**: built and checked only in
    Chromium with phone emulation. On an iPhone: whether a link opened in
    Safari carries the key into the home-screen app (home-screen web apps
    keep their own storage; if not, the page asks and the whole link can be
    pasted), whether Save or a long press saves a picture, the keyboard over
    the composer. On Android: Chrome with `interactive-widget=resizes-content`.
    Real phone photos (HEIC on the iPhone, 48 MP) through the shrink step.
15. **Phone apps against the real Hub**: Enchanted's requests were replayed,
    not run from the app. Chatbox on phones fetches from its WebView unless
    its provider setting "improve network compatibility" is on (its own
    `docs/technical/provider-networking.md`), so it probably needs that
    switch for a plain-http LAN address - not tried.
16. **The loop guard and the new sampling with Ornith 1.5 9B on the card**:
    chat 7 (its export: the same two web_fetch calls and the same 354-token
    text 52 times, then a second loop, 60 steps, 15.5 minutes, prompts from
    4K to 62K tokens, thinking off, no sampling values sent) is the case. Not
    yet seen: whether presence penalty 1.5 alone stops it repeating, how the
    9B model answers when it is made to answer, and whether chat 7 can now
    be continued (its next message condenses 100K tokens on a 64K context).
    Ornith is a reasoning model (its card: it opens with a think block); with
    "Think" off in plain chats it runs without one.
17. **Hand-over on the card**: how long the switch from a small model
    (Ornith, Qwen3.6) to Qwen3.8 27B takes within a turn, and whether Qwen3.8
    makes good use of a smaller model's steps. With a 9B model as the chat
    default, a hand-over also means the next turn starts on the small model
    again (the hand-over is per turn).
18. **Search on Add from Hugging Face against the real site**: built from the
    documented `/api/models` parameters (`search`, `filter=gguf`,
    `sort=downloads`, `direction=-1`, `limit`) and checked against a fake;
    this build environment could not reach huggingface.co.
19. **Keys away from home through the real proxy**: what client address
    Nginx Proxy Manager passes on. From outside it should be the phone's
    public address. A phone at home that uses hub.slq.dk goes out and back
    in through the router (hairpin NAT), so the Hub may see the router's LAN
    address (then even a home-only key works there) or the public address
    (then it needs "At home and away") - the refusal now says which address
    the Hub saw. Not tried: the page installed from hub.slq.dk on Android,
    and a picture request through the proxy (it is not streamed, so
    `proxy_read_timeout` in the Advanced block must be long).
20. **The size of the step records**: each model step now stores a small
    `sent` record, and every turn a `run_prompts` row (the prompt text itself
    once per distinct text). Expected to stay small; worth a look at
    `data/hub.db` after some weeks.
21. **Landlock in the real sandbox container**: seen on VM 222 (the 0.13.0
    self-test: ABI 8, and the probe's confined command could not read the
    file next to its folder). Not yet seen: a person's real chat with code.
22. **ComfyUI's folders in the Hub**: the update adds two mounts
    (`HUB_ROOT/comfy/input` and `output` at `/comfy`); the self-test's
    "comfyui folders" line checks they are there and writable by uid 1000.
    Not seen: the deletion after a real picture on the card.
23. **People on real phones and through the proxy**: built and checked in
    Chromium only. Not tried: IndexedDB on an iPhone (Safari and the
    home-screen app; storage kept or asked to persist), a chat with big
    attachments sent with every message over mobile data and through Nginx
    Proxy Manager (`client_max_body_size`; the Hub takes 120 MB per message),
    the address NPM passes on for a home-only person at home through
    hub.slq.dk (hairpin NAT, as in 19), a reload or a lost connection in the
    middle of an answer on a phone (the answer should be picked up again).
24. **People with the real models**: whether Qwen3.8 uses the temporary
    folder sensibly (attachments in `.hub/attachments/`), and how a long
    chat behaves when its oldest messages are left out (no summary for
    people's chats).
25. **The time stamp on user messages with the real models** (0.11.1):
    chat 11 (Qwen3.8 27B) got `[Fri 23 Oct 2026 09:55]` and wrote no stamp
    of its own; not yet seen with the 9B models or a question that needs the
    time.
26. **The RAM prompt cache for Qwen3.8 27B**: a 30K-token conversation's
    state was 5,635 MiB (chat 11), above the 4,096 MiB `cache_ram_mib`. With
    0.11.2 an idle conversation stays on the card, but switching to another
    chat and back still needs the RAM cache. A bigger one (`--cache-ram
    12288` in the model's extra flags) only after `free -h` with the model
    loaded shows the room.
27. **The files card on the real machine**: the snapshot before and after a
    turn in a big project folder (time, and the 20,000-file limit), a PDF in
    Safari and Chrome, an MP3 from the sandbox playing in Safari on an iPhone
    (the player asks for byte ranges), and whether Qwen3.8 now names the
    file and cleans up scratch files as the system prompt asks.
28. **The speech image**: built on VM 222 by the 0.13.0 update and running
    (torch 2.11.0+cpu); Røst v3 Turbo's files downloaded and loaded in the
    0.13.1 self-test. Not seen: the 0.13.4 image (only code removed).
29. **The real voice models**: all three spoke on the VM, one sentence each
    with seed 1, and were heard in Settings (Røst v3 Turbo best, Røst v3 next,
    Chatterbox English-accented). Not yet heard: a longer text through this
    service's sentence splitting and pauses, a cloned voice, and whether Mic
    and Nic come out as "male voice" and "female voice" from their pitch (the
    tool description shows it).
30. **Faster speech with full quality**: 8-bit weights are out (0.13.4: they
    said wrong words, even with the attention layers full), as are bf16 and
    weight-only int8 (both slower on this CPU). T3 is as fast on 5 threads as
    on 10, so overlapping the next sentence's T3 with this sentence's decoder
    could save 15-20% on longer texts (estimated; not built - the two would
    share torch's global random generator, which breaks the seed's
    repeatability). Beyond that, full quality faster means the card: a speech
    residency would swap the chat model out per request (or sit beside a
    small one, which the scheduler cannot do yet). Offered to Søren, not
    asked for.
31. **Memory with sound**: two voice models in the speech container (about
    4 GB each, a 12 GB limit) while ComfyUI reads ACE-Step XL's 20 GB of files
    and the LLM's file is mapped, in a 40 GB VM. Watch `free -h` and the
    kernel log for OOM kills the first time both run.
32. **ACE-Step 1.5 and Stable Audio 3 on the card**: both ran in chat 15,
    10 s each (8.5 s and 18.8 s, mostly loading and ACE-Step's planner); in
    the first test run XL Turbo made 30 s of music in 23 s and Stable Audio 3
    Medium 6 s of a sound effect in 7 s (after 11 and 6 s of loading).
    Not seen: VRAM (XL Turbo with its 4B planner about 20 GB), a 2-3 minute
    song's time (the planner's share grows with the length), how they sound,
    how Danish lyrics sound. ACE-Step 1.5 Turbo is the lighter choice if XL
    does not fit or is slow. Whether the models now make one piece instead of
    mixing parts (0.13.5's texts) is for the next music chat.
33. **A person's voice clip in the real sandbox**: ffmpeg confined by
    Landlock to her turn folder - tried with a fake sandbox and with the real
    ffmpeg separately, not together.
34. **Chinese, Japanese, Hebrew and Russian in Chatterbox Multilingual**:
    their optional text helpers are not in the image (the Chinese one would
    download a table from Hugging Face; the service runs offline), so these
    languages are spoken from the plain text and probably worse - Chinese
    likely badly. Danish, English and the other European languages need none.
35. **Chatterbox stopping by itself**: with Resemble's repetition penalty
    (0.13.1) it stopped at 79 tokens in both full-weight runs (it ran to the
    ceiling once with 8-bit weights, which are gone). Watch the self-test's
    WARN lines and the "did not stop by itself" note in results.
36. **The inner network and its firewall on the VM** (0.15.0): tested with
    Docker 29.9.1 and the real script outside the VM, not on VM 222 (Docker
    29.9.2, kernel 7.0). After the update and the one-time `sudo bash
    /opt/slq-hub/update.sh firewall`, its output (and `update.sh status`)
    should say "no way out" for llm, comfyui and speech. Then a chat answer, a
    picture and a spoken sentence prove the Hub still reaches all three. If the
    `inner` subnet (172.31.251.0/24) collides with another network on the VM,
    `compose up` fails and the update rolls back - its log would say "Pool
    overlaps".
37. **Offline code on the VM** (0.15.0): the VM's sandbox has Landlock ABI 8
    (the 0.13.0 self-test), so asking first should run code offline; the
    self-test's new "offline code" line probes it (Landlock and the seccomp
    filter inside the real sandbox container). Not seen: a real `pip install`
    asking and running with "Allow once", whether Qwen3.8 and Ornith set
    `internet: true` when a command needs it (or retry after the "ran without
    the network" note), whether a tool the agent uses breaks without UDP when
    offline, and how often asking first interrupts a normal research chat.
38. **`web_fetch` on the pinned connection against real sites**: tested with
    local HTTP and HTTPS servers (SNI and the certificate by name); this build
    environment intercepts outbound TLS, so no real site was fetched through
    it. A site whose IPv4 address does not answer is tried on its next
    address (IPv6 last).
39. **C# on the VM** (0.15.1): the sandbox image with `dotnet-sdk-10.0` built by
    the update (about 600 MB more); the self-test's sandbox line shows the
    .NET version. Not seen: whether the published .exe gets its icon and
    version information when built on Linux, whether it runs on Søren's PC
    with the .NET 10 Desktop Runtime, whether `dotnet test` works offline and
    in people's chats (the classic test runner uses TCP on localhost), and how
    Qwen3.8 and Ornith write forms without a designer.
40. **Windows programs on the VM** (0.16.0): the update builds the new sandbox
    layers there (Wine from the archive, about 120 MB to download and 735 MB
    on disk; 200 MB from conda-forge, unpacked to 256 MB; the build proves
    the offline WinForms build and stops if it fails). Then the self-test's
    "windows programs" line should PASS. Not seen: Wine on kernel 7.0 and
    Docker 29.9.2 (here: kernel 6.18, Docker 29.9.1), how long a run takes on
    the 5950X (11 s here: build 6 s, Wine 2 s), whether Qwen3.8 and Ornith
    give good click coordinates from the screenshots (their vision encoders
    see the picture at their own resolution) or need clicks by text, and
    programs beyond standard controls. Typing (0.16.1, HubKeys) passed under
    Wine 9.0 with the image's packages in this build container, not in the
    built image: the update builds HubKeys with the prefix (offline, seconds;
    if it fails the sandbox image does not build and the update rolls back),
    and the self-test's "windows programs" line types "Søren: ÆØÅ æøå" - its
    PASS on the VM settles it, a FAIL shows what arrived. Also not seen: the
    barrier on a slow VM (5 s at most per text before it types anyway).
41. **The updater's hand-over** (0.16.0): tested with fakes and the script's
    resume path only. It runs only when an update's fast-forward changes the
    updater itself (`tools/hub_update.py` or `update.sh`) - 0.16.1 and 0.16.2
    do not; its output then starts a second header "update, continued by the
    new updater".
42. **Allow in this chat and the card while asking with real models**: a
    question left waiting while a picture or another chat uses the card, then
    answered: the turn queues and goes on (the model may have to load again -
    its prompt cache is gone then).
43. **Artifacts while asking on real phones**: the policy and `frame-src`
    tried in Chromium only (Safari and Firefox honour both; not tried). The
    WebRTC/frame guard was checked in Chromium with a separate harness; its
    worth is Chromium-specific (that is the engine the household uses), and it
    is untried on a phone.
44. **Cut-off calls on the card** (0.16.2): whether Qwen3.8 continues a kept
    file cleanly from its last characters with `append`, and writes long files
    in parts when the prompt and the result say so; that chat 21 goes on after
    the update. A larger context helps too (Settings → Models → Settings): by
    the model shapes, Qwen3.8 27B Q4_K_M should take a 128K pool (34 MB of
    q8_0 KV per 1K tokens) and the Q5_K_M stays at 64K - estimates, check the
    VRAM in Settings → System after a change.
45. **The ComfyUI image with the Hub's nodes** (0.18.0): the update rebuilds it -
    Seed-VC and MSST fetched by commit (GitHub must allow fetching a commit
    that is not a branch head; it did here), librosa, munch, matplotlib,
    beartype and rotary-embedding-torch at the tested versions on top of
    ComfyUI's requirements. Then ComfyUI's log should list `slq_audio` under
    "Import times for custom nodes" and `/object_info` the four SLQ nodes;
    a tool says "its image is older than this Hub" when they are missing.
46. **The new downloads** (0.18.0): Settings → Models → Sound, music and
    speech → Mel-Band RoFormer vocals and Seed-VC. Their Hugging Face paths
    are the ones the projects' code uses (`KimberleyJSN/melbandroformer`,
    `Plachta/Seed-VC` with the v2 singing checkpoint, `openai/whisper-small`'s
    `model.safetensors`, NVIDIA's two BigVGAN v2 repos,
    `lj1995/VoiceConversionWebUI`'s `rmvpe.pt`); a wrong one shows as
    "Hugging Face answered 404" on that file. The sizes are estimates.
47. **The real weights loading** (0.18.0): Kim's checkpoint must fit the
    RoFormer exactly (it is loaded strictly; it did in shape here); the
    Seed-VC, BigVGAN, CAMPPlus and RMVPE files load with `weights_only`
    (tensors and plain data only - an error names the file); whisper-small
    through transformers 5. If a Seed-VC checkpoint is refused, the error
    says which; the fix is an allow-listed type, not unsafe loading.
48. **How it sounds, how long it takes** (0.18.0) - a test plan: (1)
    `audio_separate` on a song you know (are the vocals clean, does the
    accompaniment keep the backing vocals?); (2) `voice_convert` speech with
    a 10-s clip of yourself (`singing: false`); (3) `voice_convert` on a song
    with a sung clip, music on (the octave it reports, the words, the mix);
    (4) `music_remake` with a live clip ("live concert recording, cheering
    audience, arena reverb", lyrics given), then with `keep` 0.4; (5)
    `music_generate` with a voice clip as reference, then the same song
    through `voice_convert`. Note the seconds each took (the result says)
    and the VRAM in Settings → System; ask for the export when something is
    off. Expected limits: a reference clip steers a song's sound, it does not
    copy a voice; separated vocals carry some bleed, and Seed-VC hears it.
49. **The video downloads** (0.19.0): Settings → Models → Video models. The
    paths are the official templates' and were checked on Hugging Face's
    pages (2026-10-24). Settings shows 35.4 GB for each 14B entry (the second
    one is 28.9 GB more: the text encoder and VAE are shared) and 16.9 GB for
    the 5B - binary units; Hugging Face's pages say 38.0 and 18.2 GB. No
    ComfyUI image change: the Wan nodes are ComfyUI's own (v0.42.3).
50. **Video on the card** (0.19.0) - the test runs measured (1) below:
    28-41 s a step, 10-14 minutes, and since 0.22.1 it finishes (second run:
    15.5 minutes with the tiled decode, a right clip). A test plan, one at a
    time, noting the seconds the result gives and the VRAM in Settings →
    System: (1) the 5B from a description at its default 720p, 5 s - done;
    (2) the 5B from a picture (item 57 first; attach one:
    "make this picture move - the camera slowly pushes in"); (3) the 14B
    picture model fast, then `quality: full` (several times longer); (4) a
    first and a last picture; (5) the 14B text model. Then: does it look
    right, does the motion follow the prompt, Danish prompt vs English.
51. **The 14B pair and the VM's memory** (0.19.0) - the second test run's
    ComfyUI log (12:05-12:30 UTC) and kernel log: ComfyUI's dynamic VRAM
    staged both experts ("13630MB Staged" each; "0 models unloaded" before
    the second) beside the text encoder (6419 MB). The first expert's first
    step took 51 s with its loading; the second expert's loading had run
    3 min 16 s without a step when the job stopped, and the job ended 510 s
    after it began - 4 min 43 s after the Hub's interrupt (ComfyUI honours an
    interrupt between steps), with no restart, no out-of-memory kill and no
    GPU reset. The kernel's only line: `amdgpu_amdkfd_restore_userptr_worker
    hogged CPU` at 12:14:36 - the driver restoring host memory registered for
    the card, which ComfyUI's "pinned memory" is on AMD (`hipHostRegister`;
    up to 40-90 % of RAM by its own rule). Likely the VM's RAM - about 34 GB
    of staged weights in 40 GB - but not measured. To measure: `vmstat 5` in
    a second SSH window during a 14B job (si/so, free). To try, one at a
    time: `COMFY_ARGS=--disable-pinned-memory`, then `--cache-none`, in
    `.env` and `update.sh`; ComfyUI's start-up log says its pinned limit
    ("Enabled pinned memory").
52. **Remakes after 0.20.2** - a test plan with chat 24's song: (1) the same
    request ("Re-make this song as a live concert with a cheering audience
    and a big hall"): the result should say "with its own sound", "keep 0.5"
    and "Check: the song's codes agree with ACE-Step's own tokenizer for
    ...%" - note that number; does it sound like the song now? (2) the same
    with "keep 0.7" and with "keep 0.3"; (3) "Keep this exact recording, but
    make it sound live" (the effects version: a hall and a crowd). Send the
    export after (1): I measure key, tempo and harmony against the original
    again. If the check says under 90 %, the codes are the problem.
53. **Tests on the card** (0.21.0) - two runs (2026-10-25; rows above):
    Qwen3.6 35B-A3B (16 passed before video took the card) and Qwen3.8 27B (no
    errors). Seen: every case's checks on the real sandbox - `dotnet run`
    offline, the hidden tests, web research on python.org - Tesseract on real
    posters, the time limits holding (the longest case 23 minutes of the
    video's 60). Next, after 0.22.2: every case again with Qwen3.6, to compare
    the two models with the corrected checks. Runs are kept until deleted,
    with their chats and files.
54. **The guard against replacing a file written in parts** (0.21.0) with
    the real models: whether Qwen3.8 reads the refusal and sends the part
    again with `append: true` (expected), and whether a model that really
    means to start over uses `replace: true`. Chat 21 can go on: "fortsæt",
    best with the diagnosis (its row above) - since 0.22.0 Continue under its
    last answer does the same, without the diagnosis.
55. **Continue with the real models** (0.22.0): whether Qwen3.8 checks the
    files before it changes them and goes on rather than starting over, and
    how a continued chat behaves when its history passes the context's
    condensing point (chat 21's last prompts were 45K of 64K tokens).
56. **The card after a failed job** (0.22.1). (a) The tiled decode on the
    card: done in the second run - 86 s for the decode and saving, no seam in
    the kite clip's sky; not seen: its peak VRAM (Settings → System during
    it). (b) Why ComfyUI stopped
    answering and kept the card in the first run - not explained yet; ask for
    its log of 2026-10-25 09:05-10:00 UTC (`sudo bash /opt/slq-hub/update.sh
    compose logs --since 2026-10-25T09:05:00Z --until 2026-10-25T10:00:00Z
    comfyui > comfyui.log`) and the kernel's (`sudo journalctl -k --since
    "2026-10-25 09:00 UTC" --until "2026-10-25 10:05 UTC" > kernel.log`): an
    out-of-memory kill, a GPU reset or a hang. (c) The clearing itself: a
    chat after a video should load at once; the Hub's log (`compose logs
    hub`, logger `hub.gpu`) says "... GB in use on the card before a model
    loads: stopping ComfyUI's work and freeing it", "the card still has ...
    GB in use after ComfyUI was asked to free it" or "... did not fit on the
    card (...); clearing ComfyUI and trying once more" when it had to. If a
    chat model still fails to load after a failed video, send both logs
    before changing more. Seen in the second run: after the 14B job the chat
    model loaded after 300 s, as long as the card staying in use through both
    of the clearing's two-minute waits would take; the Hub's log says whether
    it did.
57. **The clip from a picture that came out broken - EXPLAINED 2026-11-03** (with Søren, one change at a time on
    the VM): Movies' three clips (the 5B Turbo, 704x1280, 5 s) - shot 1 right only in the first 512-px decode tile
    (about 450x470 px) and flat colours after, shots 2 and 3 black; ComfyUI's log without a warning, every model
    "prepared for dynamic VRAM loading" (and shot 1's four steps in 3 s against 57-63 s). A video from a description
    with the same model in the same session: right. `--disable-dynamic-vram`: the decode out of memory (the 5B and
    its text encoder kept on the card, 18.8 GiB; one conv3d of a 512-px tile asking for 6.75 GiB - MIOpen is off
    on AMD, so PyTorch's own 3D convolution unrolls the tile; ComfyUI's estimate for the decode is 3.9 GiB).
    `--disable-dynamic-vram --reserve-vram 6`: the text encoder unloaded before the 5B, the decode had its room
    (the allocator failed once at 7.25 GB with 6.17 GB free, then got it after freeing its cache), and the clip was
    right. The 25 Oct clip was the plain 5B at 20 steps, so the Turbo is not involved. Kept in `.env`; the
    self-test checks it (0.73.1). First seen in the second test run: the 5B, right after a 14B job the Hub had
    cancelled, made a clip that kept the picture only in the top-left corner of its first frame and was flat
    colours after - 13 min 20 s, nothing amiss in ComfyUI's log; the 14B job before it was not the cause.
58. **Skills with the real models** (0.23.0): whether Qwen3.8 follows the
    skill maker - reads all of a long PDF or a big workbook (`read_file`
    gives 2,000 rows a sheet), writes a SKILL.md that passes the checks the
    first or second time, keeps the user's language, puts long material in
    `references/` and tries the skill before `skill_propose` - and how a
    chosen skill changes its answers. A test: attach a manual (PDF) and an
    Excel sheet, "Make a skill that ...", Add skill, then a new chat with the
    skill and a question the manual answers. Not seen either: a skill
    downloaded here imported in Claude, one from Claude imported here, and
    the composer's "/" list with a phone's keyboard.
59. **Energy on the card** (0.24.0): (a) seen: the supervisor reads hwmon
    inside the `llm` container - Settings → Usage on Søren's phone said "The
    card draws 5 W now (its limit: 339 W)" (2026-10-25 16:09). (b) The idle
    draw, two readings that do not agree yet: 65 W on the VM at 16:00, right
    after the 0.24.0 update (the default chat model loading or just loaded),
    which Søren called idle - about 4.68 kr a day - and 5 W at 16:09, a minute
    before his queue showed a web chat holding the card (perhaps between two
    model steps, with the model loaded). Next: Settings → Usage after a minute
    with nothing running, with the model loaded (the sidebar's plate names
    it), then after Settings → Models, Free the GPU. The "The card, idle" row
    gives the day's real figure either way. (c) How quickly
    `power1_average` follows the load (the SMU's averaging): a short answer
    may be counted at the draw from just before it; long turns, pictures and
    videos are what the numbers are for. (d) Two jobs on the card at once
    share its draw equally - an estimate. (e) The rest of the PC: 0 W until
    someone measures it at the socket.
60. **Wan 2.2 5B Turbo on the card** (0.25.0): (a) that Kijai's LoRA loads
    in ComfyUI's own `LoraLoaderModelOnly` without "lora key not loaded" in
    ComfyUI's log (`compose logs comfyui`) - its keys were not seen here;
    (b) the time for a 5-s 720p clip: 4 steps at cfg 1 should take about a
    tenth of the 5B's 10-14 minutes of sampling, plus the 1.5 minutes of
    decoding and saving - say 3 minutes in all, to be measured (Settings →
    Tests, "Video from a description" and "Make a picture move", with Settings
    → Assistant → Video on the Turbo); (c) the look next to the 5B's 20 steps
    - Civitai's Turbo merges mention oversaturation (their fix: the latent
    times 0.8); if it shows, `lora_strength` below 1 in the catalog's settings
    is the first thing to try.
61. **Waiting for a free Hub on the VM** (0.26.0): seen - the VM runs 0.26.0
    (Søren's screenshots), so that update went through; not reported -
    whether it waited, and how. (a) the update to 0.26.0
    itself is finished by its own updater, but the running 0.25.0 Hub
    cannot say what it does (401), so the card's `gpu_busy_percent` decides -
    not seen on the VM: what it reads with the model loaded and idle, and
    while a turn runs a tool between two steps (a tool that runs for over a
    minute with the card under 10 % would let this one update go on during
    the turn); (b) from 0.26.0 on the Hub answers - run `sudo bash update.sh`
    while a chat answers: the terminal shows "waiting: a chat is working on
    the card (…)", and the update goes on by itself a minute after the
    answer; (c) the background updater after the SSH window closes on the
    VM (here it survived a closed terminal and Ctrl+C in its own session;
    systemd-logind's `KillUserProcesses` is off on Ubuntu by default), and
    `status`, `cancel` there; (d) a chat started during the backup and
    restart is cut off, as before - the wait makes that unlikely, not
    impossible.
62. **The real token count with the real models** (0.26.0): a long turn
    should show `token_ratio` in its steps' `sent` (the export) and be
    condensed or shortened before the end of the context - chat 74 can go
    on ("fortsæt"). The refit depends on llama-server's words "request (N
    tokens) exceeds the available context size" (b11783, chat 74); a later
    llama.cpp that words it otherwise leaves only the ratio.
63. **A bigger context on the card** (0.26.0): measured (Søren's
    screenshots, 18:17) - "Qwen3.8 (Adv. NL)", a 27B he added from Hugging
    Face, at 65,536 (two slots, q8_0) while it worked: GPU memory 22.1 GB of
    24.0, so about 1.9 GB free; by DESIGN §4's numbers 128,000 with q8_0
    would just not fit (about 24.2), with a q4_0 cache about where it is
    now, and 262,144 not at all. Also measured, chat 74's log -
    the 27B started and served with Søren's 128,000 (q8_0, two slots) and
    read 57K tokens at about 820 a second; not measured: the VRAM in use with
    it (Settings → System), and whether 262,144 fits - by DESIGN §4's numbers
    about 4.4 GiB more cache than 128,000, so likely not with q8_0 and the
    vision file loaded; a q4_0 cache halves it. Also not seen: answers at
    200K+ (slower to read and to write, and models follow very long contexts
    less well).
64. **Long chats with the real models** (0.27.0): whether Qwen3.8 writes
    useful structured notes - and carries over the old ones, now that they
    are replaced rather than appended; whether it reaches for chat_history
    when a detail is gone, and for a subagent on big reads; whether the
    cleared results make it re-read files more often; the handover notes'
    quality in a real long chat (chat 74 is a good one to try: ⋯ menu,
    Continue in a new chat); and whether the clearing at half the context
    keeps llama-server's cache useful (`cached_tokens` per step in the
    export). The 0.6 threshold of the hint is a guess.
66. **Chat 76: the band changed, the voices kept** (0.27.1): whether keep
    0.6-0.7 changes a pop song's sound and keeps its rhythm, and whether the
    stems way (a remake of the accompaniment, the original vocals mixed back)
    gives "the same voices, a heavier band" - Søren was given a message to
    try. Whether the models follow the new description, and stop describing
    sound they cannot hear. Tried on 0.26.0 (chat 76 again, in the table):
    the rhythm held at 0.6-0.7, the band changed little, the model's own mix
    put the vocals 11 dB under - followed by 67.
68. **Long thinking turns** (0.28.4): in a long turn of Qwen3.8 27B with
    thinking (chat 78's kind), the steps' `cached_tokens` should stay close
    to the prompt except at a clearing every several steps, and the model
    should keep its thread with only the newest two steps' thinking. Also:
    whether the notes of the next Continue in a new chat give paths and mark
    guesses. Left as it is: the 27B's thinking itself (up to 13,000 tokens,
    10 minutes, for one step) - thinking off in the chat makes it much faster.
69. **Web pages in a browser on the VM** (0.29.0): update.sh rebuilds the
    sandbox image with a new layer - Playwright 1.63.0 in `/opt/pageshot` and
    `playwright install --with-deps --only-shell chromium` (Ubuntu 24.04's
    libraries from the archive, the headless shell from Playwright's CDN: the
    build needs both) - not built here (no Docker daemon). Measured here: the
    headless shell 261 MB, Playwright with its driver 140 MB; its libraries
    from the archive not measured. Then: the daemon's log line "web pages in a browser
    possible" and the self-test's "web pages" line PASS (offline). Not seen on
    the VM: Chromium as the `sandbox` user under the real `confine.py --offline`
    (only here, as root), its memory beside Wine and the models (measured
    here: about 370 MB PSS at the peak of a run on chat 79's game, Python,
    Playwright's driver and Chromium together; 590 MB summed RSS), how long a
    run takes there (2-5 s here), two runs at once.
    Whether the models use it - and the four new working rules: does Qwen3.8
    look for existing tools, keep NOTES.md, play its game before it says done,
    and say what it did not check? A chat 79 again ("play the game and fix what
    is broken") would show it: the export's `web_app` calls and their reports.
    Also: Download all on Søren's phone (Chrome on Android saves the ZIP), a
    whole-folder ZIP of chat 79's folder (some 30 MB of DB1 files and JSON).
81. **0.40.0's synced folder with the real SLQSync.exe** (moot since 0.84.0 - SLQ Sync is gone): tested here with
    `slq_sync.py` (the Python client) in a round trip against both layouts,
    and the API by hand - not with the Windows tray app. Check on the PC: a
    new project (say `TwinCAT HUB Project 2`, synced folder `twincat`), link an
    empty PC folder, copy the TwinCAT solution in, sync - the files land in
    `twincat/` on the Hub, nothing in `hub/` reaches the PC. Then a chat in
    the project: the assistant's notes and work files in `hub/`, its change
    to a POU in `twincat/` (and on the PC after a sync), attachments in
    `hub/attachments/`. Not seen anywhere: the New project dialog with its
    synced-folder field in a browser (built and type-checked only).
82. **edit_file's tolerance on the VM** (0.46.0): which case made Søren's red
    "old_string was not found" - line numbers copied, tabs as spaces, a lost
    indentation, or text that is not in the file (an older version, a guess,
    a shortened read). An export of a chat with a failed edit shows the call
    and the file. Also whether a re-indented new_string is what the model
    meant (in ST the result is only cosmetic; in Python it would matter), and
    the work block and thought gists on a real turn with Qwen3.8's thinking.
83. **LoRAs on the card** (0.49.0): a real LoRA per family through ComfyUI - FLUX.2 klein 4B (bf16 weights, the
    likeliest to work; a LoRA trained on klein-base-4B used on the 4-step model), Qwen-Image 2.1 (its weights are
    int8 "convrot": whether ComfyUI patches a LoRA into them at all is the open question), Z-Image, SDXL. ComfyUI's
    log says "lora key not loaded" when a LoRA does not fit; the Hub does not read that yet, so a wrong family shows
    only as a picture without the LoRA's effect. Also: an upload of a few hundred MB through hub.slq.dk (Nginx Proxy
    Manager's body size limit).
84. **LoRA training on the card** (0.50.0) - none of it has run on the real hardware:
    - **The image**: `COMPOSE_PROFILES=training` in `.env`, then `sudo bash update.sh compose up -d --build
      trainer` (or plain `update.sh` from 0.50.1). With the profile on, a full update builds the trainer with the
      rest, and a failed trainer build undoes the update like any failed build - turn the profile off to update
      without it. Does ai-toolkit's
      requirements install go through with the rocm7.1 torch held by the constraint (a package wanting another
      torch fails the build - read which), and does `import torch` see the card in the container
      (`sudo bash update.sh compose exec trainer python -c "import torch; print(torch.cuda.is_available())"`)?
      ai-toolkit calls its AMD support "experimental and largely untested".
    - **Memory (0.51.1, solved in 0.51.2)**: the first two runs ran out at the first sample (expandable
      segments kept freed memory on the card); without them it trains at about 12 GB. Still to see: the whole
      1500 steps, the time it really takes, and the samples at 250, 500, ... looking like the person.
    - **The first run**: a thing with 15-25 pictures, 1000 steps. The download (about 16 GB - an estimate: 7.75
      GB is the distilled klein-4B's single file on Hugging Face, the base repo's was not looked at, and Qwen3-4B's
      bf16 weights are about 8 GB) lands in `models/hf/hub`; ai-toolkit then
      loads offline (HF_HUB_OFFLINE) - if it asks for a file the Hub did not fetch, the run fails with ai-toolkit's
      own message in the trainer's last lines. Watch: the memory (bf16 + cached text embeddings is meant to fit
      in 24 GB; `rocm-smi` while it trains), the speed (the time left after the first steps), and whether the
      progress bar is parsed (step and time left on the page).
    - **The result**: does a checkpoint load in ComfyUI on the 4-step klein (item 83: "lora key not loaded" in
      ComfyUI's log means the keys do not fit), and does the trigger word bring the thing?
    - **Stop and restart**: Stop during training (the card is free within about 90 s, after ai-toolkit has
      exited); a Hub restart while it trains (the leftover job is stopped before anything loads).
    - **SDXL (0.56.0)**: trains on the card (Søren, 2026-10-30: past step 1000 on RealVisXL V5.0, so the configs
      were found offline). Its photos were speckled from step 250 at rank 64 (cause open - see 0.59.2/0.59.3).
      In a chat with RealVisXL an ai-toolkit SDXL LoRA (rank 16) gives clean pictures (2026-10-31); the speckles
      are only in ai-toolkit's samples. Not seen: the time per step, likeness after 3000 steps.
    - **Continue (0.58.0)**: after Stop, "Continue from step N" - ai-toolkit's log should say "RESUMING FROM ..."
      and "Loading optimizer state"; the progress should start at that step. A finished run with more steps.
    - **klein 9B (0.61.0)** - none of it has run. In order: HF_TOKEN set, the licence accepted for
      FLUX.2-klein-base-9B by the token's account, and room on the disk (`df -h /srv`: about 35 GB to fetch). Then
      ai-toolkit's log should say "Quantizing (qfloat8)" for the transformer and again for the text encoder - a
      float8 error there means fp8 storage does not work in this torch on gfx1100: set KLEIN's 9B `qtype` to "qint8"
      (quanto's int8 weights, the same dequantising path). Measure as in 0.51.1: the card once both are loaded,
      before the captions are encoded (estimated 17 GB), and while it trains, and the VM's RAM (`free -g`: the 18 GB
      base file is read into RAM before it is quantised). Then the time per step, samples that look like the person, and a checkpoint as a LoRA in a
      chat with FLUX.2 [klein] 9B (ComfyUI's log: no "lora key not loaded"). The picture model is untried too: fp8
      weights and the fp8mixed text encoder on RDNA3 (ComfyUI should dequantise them; if not, BFL's bf16
      `flux-2-klein-9b.safetensors`, 18.2 GB in black-forest-labs/FLUX.2-klein-9B, and Comfy-Org's
      `qwen_3_8b.safetensors`, 16.4 GB, are the fallback).
    - **klein 9B uncensored (0.63.0)** - none of it has run. The picture model: accept the licence on
      huggingface.co/ponpoke/flux2-klein-9b-uncensored-text-encoder with the HF_TOKEN's account (granted at once),
      download it (16.4 GB more when klein 9B is there). Its encoder is F16 and 16.4 GB: with the 9.4 GB model it
      does not fit the card at once, so ComfyUI has to move the encoder off before it samples - watch the first
      picture's time against klein 9B's, ComfyUI's log, and the VM's RAM (`free -g`). Black or noise-only pictures
      for ordinary prompts would mean fp16 overflow in Qwen3-8B (ComfyUI runs the file in its own dtype): then a bf16
      copy of the file would be the fix, not a setting. ponpoke's Q8_0 GGUF (8.7 GB) would need the ComfyUI-GGUF
      nodes, which the image does not have. Training: after the update, the trainer's /health should say
      `"klein_te": true` (`sudo bash update.sh compose exec trainer curl -s http://127.0.0.1:7300/health`); a run's log should say
      "Loading Qwen3 from ponpoke/flux2-klein-9b-uncensored-text-encoder", and its model.safetensors should be a link
      to the picture model's (`stat -c %h` gives 2) - no second 16.4 GB download.
85. **Skills that make files (0.66.0)** - none of it has run on the VM:
    - **The sandbox image**: update.sh rebuilds it with trimesh, manifold3d and shapely from PyPI (wheels for
      x86-64 Linux - not built against the VM's image here); the build prints "3d ok" after an import check, and a
      failed build undoes the update. Check: `sudo bash update.sh compose exec sandbox /opt/py/bin/python -c "import
      manifold3d, trimesh; print(manifold3d.__version__, trimesh.__version__)"`.
    - **A skill made again with Qwen3.8 27B** ("Make a skill that makes STL files ..."): does the script land in
      `scripts/` with arguments, does it check with trimesh and look at a render, does skill_propose's "In it:" list
      only the skill, and does a new chat with the skill run the script with arguments instead of writing new code?
      The export shows each.
    - **The loop guard**: a model that repeats a step whose output changes every time (a timestamp, a random name)
      is no longer stopped by the same-step guard - only the REPEATED refusals and the step limit bound it. Not seen
      yet; an export of such a turn would tell whether the guard needs to look at more than the hash.
    - **The queue log after a reboot**: an export of a chat after the VM restarted should show only that chat's
      jobs and the one that held the card. The rows logged before 0.66.0 stay in jobs_log, in monotonic seconds,
      and are never shown.
86. **3D models and workflows (0.67.0)** - none of it has run on the VM:
    - **The Hub's image** gets trimesh 5.2.0 (pure Python) with update.sh; a failed build undoes the update.
    - **TRELLIS.2 on the card**: download it (Settings -> Models -> 3D, about 8 GB), then a chat: a photo of one
      thing on a plain background, "make a 3D model of this, 8 cm tall". Watch the time, the card's memory at
      detail standard (1024) and high (1536) - Trellis2UpsampleStage's tooltip says higher needs more - and
      ComfyUI's log for the int8 "convrot" weights (the same kind as Qwen-Image 2.1's). Which way up the STL comes
      (ComfyUI says it turns TRELLIS.2's Z up into glTF's Y up; the Hub turns it back): the views show it, a slicer
      too. RemeshMesh "solid" at 768 is untried on the card (here it ran at 128 on the CPU).
    - **A workflow on the card**: upload one of ComfyUI's own templates that needs only a small model, e.g.
      utility-gan_upscaler.json (Real-ESRGAN, from github.com/Comfy-Org/workflow_templates, or ComfyUI's template
      browser through the SSH tunnel), Download files, then "use the upscaler on this video" in a chat. The
      converter's cases are ComfyUI 0.42.3's own templates; files from other sites (Civitai, OpenArt) are
      untried - an export is the way to see what went wrong. When COMFYUI_REF changes, the editor's format may
      too: tools/workflow_oracle/ (convert.js, compare.py) is how the converter was checked - run it again.
122. **Sketch: sizes, the mm box, Fit after Extrude (0.103.0)** - in the tests and the dev server's headless Chromium:
    - **His hand**: a click on a side opens the box at once, focused (SolidWorks opens its Modify box once the
      dimension is placed, a click later) - right for him? Is 20 px out from the side a good place for the length and
      its box, at his zoom?
    - **Which end moves**: a line's side moves its free end (the end no other size holds), a rectangle's width its
      second corner - does he expect the middle to stay instead? A shape's distances are kept; another shape's
      distance to a side that moved is not.
    - **Fit**: Extrude and Cut now show the whole design - or would he rather see the part made, zoomed on it?
121. **Sketch: drag, flat view, distances (0.101.1, 0.102.0)** - in the tests and the dev server's headless Chromium:
    - **His hand**: does drawing by dragging (SolidWorks' click-drag) feel right, and Pick moving the view with the left
      button, the middle button turning it? A click with a little jitter (over 4 px) with a drawing tool now draws a
      short segment instead of nothing - too eager?
    - **Distances**: is the circle's edge the right default (SolidWorks measures to the middle; his red lines started at
      the edge)? Does he want them kept as constraints (the circle following when the shape changes) - not now: the
      sketch's shapes cannot be changed after drawing, except a rectangle's and a circle's size and place.
120. **Mates (0.101.0)** - in the tests and the dev server's headless Chromium:
    - **His hand**: does two clicks - a face of the part that moves, then the one it goes against - feel like
      SolidWorks' Mate? Is it right that the first mate lands the part where he clicked (SolidWorks leaves it beside),
      and that Mate stays on for the next pair? A thin face (a lid's side) in Select picks its line, not the face - is
      Mate from the Part tab (faces only) found, or should a face click win over a line when Mate is wanted?
    - **Which moves**: the part with the mates always moves, the other stays; does he expect to drag the base and have
      the mated parts follow (they do: first mate), and to be refused dragging a fully mated part (it snaps back on
      release instead)?
    - **Printed**: a lid mated on a box is one piece (0.00001 mm into it) - in Bambu Studio one object, no seam?
    - **The assistant**: does a model write `mates` from `hub3d format`, and move the mated parts along when it moves
      their base (the file does not follow; the guide says so)?
119. **The sketch (0.100.0)** - in the tests and the dev server's headless Chromium:
    - **His hand**: drawing with his mouse - is snapping to whole mm and to corners within 10 px right, is the typed
      length (SketchUp's way) found without being told, does Esc/Enter end a line as he expects?
    - **Mates** - decided ("Men ja til mates"): kept, as in SolidWorks - built in 0.101.0 (item 120).
    - **Edit sketch**: does he need a sketch back after Extrude (the outline's points as lines, circles as many corners)?
118. **Ten more fonts (0.99.0)** - in the tests and the dev server's headless Chromium: printed at 6-10 mm capitals -
    which of the sixteen hold up on the P2S (Caveat's and Grenze Gotisch's thin strokes, Knewave's spatters)? The Font
    box on his phone: the list of sixteen scrolls.
117. **On a face of a box, kept there (0.98.0)** - in the tests and the dev server's headless Chromium:
    - **His box**: a hole through its side and a boss on its lid with his mouse; does the Face tab opening on every
      click on a box suit him, or should the Part tab stay (one click to Face)? Does Through all mean what he wants on
      the hollow box (both walls - a hole through one wall is a Depth of the wall's thickness)?
    - **Printed**: a through hole's size (Ø10 typed: is it 10 on the print?), a boss joined to the face (0.2 mm in).
    - **The assistant**: does a model use `on` from `hub3d format` ("lav et hul 20 mm fra venstre kant") - and keep it
      when it changes a design?
116. **On a face and Turn (0.97.0)** - in the tests and the dev server's headless Chromium: a text on his box's sides
    and lid with his mouse; does a new text asking for its face at once suit him, or should it only come from the
    button? Embossed 0.2 mm in and 1.8 mm out (the default 2 mm text) - printed, readable?
115. **Parts as a tree (0.96.1)** - in the dev server's headless Chromium: where he wants it - always open over the
    view's left, or folded by default? It covers the model's left on a narrow editor.
114. **Office 2007 and Select (0.96.0)** - only in the dev server's headless Chromium:
    - **His screens**: the ribbon at his zoom with Segoe UI (here the fallback font), light and dark; is it the Office
      2007 he has in mind, and are the toned icons right?
    - **Select first**: does a click that only picks - and a drag that only turns the view - suit him, and does he find
      Move when he does want to move something? Esc twice is back to Select.
    - **The Font box** loads all six fonts (1.3 MB) when the pointer first comes to it - over his line, fine?
    - **Resize one line alone** (asked, above): his answer decides a free 8-corner block.
113. **A hole's lines (0.95.0)** - in the tests and the dev server's headless Chromium:
    - **His box with his mouse**: the lines inside the pocket picked from the angles he looks from; is a line within
      7 px on the screen right now that a wall seen edge-on counts as fully as one seen square on?
    - **Printed**: the pocket's rounded inside corners and floor edges (`{"vertical": 5, "bottom": 2}`) on the P2S.
    - **Speed**: Fillet on a hole checks its lines against the built solid - 14 ms for twelve lines on 25,000
      triangles here; a big text design on his PC, not tried.
    - **A model** asked for "rounded inside corners": does it give the hole `{"vertical": r, "bottom": r}` (the
      format says so), and does `hub3d design`'s lip warning turn it from `"all"`?
112. **Insert, Part, Lines (0.94.0)** - in the tests and the dev server's headless Chromium:
    - **Picking a line by a click**: within 7 px of it, measured at the spot - right on his mouse and zoom? Too far
      and a click on a small part's face picks a line; too near and lines are hard to hit. The amber line shows it.
    - **Resize on his designs**: a rim (diameter), a cone's top, a wedge's slope, a part turned on its side - the
      part keeps its bottom on the plate; is that what he expects, or should the line's one end stay put?
    - **The folded groups** at his widths and zoom; nested menus (Pattern in a folded Arrange) placed by the screen.
111. **The 3D editor for people (0.93.0)** - in the dev server's headless Chromium:
    - **Sanne's chat again** after the update: Make 3D model, then "lav et juletræ med en stjerne på toppen, 18 cm" -
      with "May run code" her model reads `hub3d format` and checks with `hub3d design` in her confined folder (the
      fonts in /opt/hub3d are readable to it?); the design opens when the answer is done. Without code the
      assistant gets no 3D section - the editor is hers by hand.
    - **A design changed in the editor while her answer runs** is replaced by the answer's version when its files
      come home (the device takes the turn's copy; the owner's editor merges through the Hub's file). Not tried.
    - **Big meshes**: an imported STL is one of her files - sent with every message (60 MB per message at most).
    - **Her phone**: the 3D button and the editor full-screen on a phone; IndexedDB kept (S.askToKeep on the first
      chat).
110. **Pick first (0.92.0)** - in the tests and the dev server's headless Chromium:
    - **His mouse and screens**: is the amber edge under the pointer the one he means, are the green picked edges
      clear beside the part's blue outline, does the Edges band fit beside the chat at his zoom?
    - **Letters apart on a long text**: 30-40 letters are 30-40 parts - the build after each change, the Parts menu,
      Ctrl+A; a letter inside a group (Letters apart replaces it in its group - not tried).
    - **Undo**: Letters apart is one step back (one commit) - tried only in code.
109. **Fillets and chamfers (0.91.0)** - in the tests and the dev server:
    - **A real model**: "rund de lodrette kanter 4 mm og fas toppen 0,6 mm" on a box - does it write `fillet` and
      `chamfer` with the names from `hub3d format`? The key tag example has them.
    - **Printed**: a filleted box and a chamfered bottom edge on the P2S - a chamfer 0.6 mm stops elephant's foot;
      do the ball corners print smoothly at 8 pieces a quarter (`sides` 32)?
    - **Pick an edge with a real mouse**: the edge nearest the click is the one meant? (0.92.0 shows it as you hover.)
108. **The ribbon (0.90.0)** - only in the dev server's headless Chromium:
    - **His screens**: the tabs and the heads-up bar on his PC (at his zoom), with the chat beside it and at full width;
      on his phone the tabs wrap and the ribbon scrolls sideways - usable?
    - **What moved**: the Part and Size and place split, the printer in the status line, the parts list as a menu -
      does he find them? The keyboard (G, R, S, Delete, Ctrl+D, Ctrl+G, arrows) is as before.
107. **Text options (0.89.0)** - in the tests and the dev server, not with a real model:
    - **The sandbox image**: update.sh rebuilds it - `COPY fonts/ /opt/hub3d/fonts/` (18 fonts, 3.7 MB) in place of
      hub3d-font.json, and `hub3d selftest` measures text in every font and style. Check `hub3d selftest` and
      `hub3d design` on a design with `"font": "script"` in the container.
    - **Chat 330 again**: "Lav en 3D plade på 10x10cm med en extruseret text centreret i midten / center. Text: Søren
      Lyder. I 2 linier", then "Teksten skal være større. Og skrifttypen skal være skråskrift" - does the model use
      `[80, 0, 2]`-like sizes from the format, read the "text name: ... capitals" line and the straight-down picture,
      and set `italic: true`?
    - **His browser**: the fonts load on first use (130-330 kB each, from /hub/assets/); the Font list, B and I, the
      alignment buttons, Letters on his screens; a design with several fonts.
    - **Bambu Studio**: script (Pacifico) and stencil at small sizes - do they print (thin joins between script
      letters at 5 mm capitals)? Text before 0.89.0 with several lines is centred now - check an old design.
106. **Outlines and repeats (0.88.0)** - in the tests and the dev server, not with a real model:
    - **Chat 328 again** after the update, with Gemma 4 31B and with Qwen3.8 27B: `hub3d format` before the design,
      an outline arm repeated six times, 205 mm across, flat on the plate, no "!" lines. The export shows the steps.
    - **The stand-on check on real files**: `hub3d check` on a TRELLIS.2 figurine and on STLs from MakerWorld - is
      40 % of the shadow a fair line, or does it warn about models that print fine (then raise it, or say less)?
    - **Repeats in the editor with a real mouse**: dragging a repeated part, its handles in the pattern's middle, the
      Pattern fields; a design with 100 copies of a detailed part (every change rebuilds it all).
105. **The 3D editor (0.87.0)** - only in the dev server's headless Chromium (SwiftShader WebGL), not on the VM:
    - **The sandbox image**: update.sh rebuilds it (hub3d.py and hub3d-font.json are copied in; `hub3d selftest` builds
      the format's example and a plate with text). Check: `sudo bash update.sh compose exec sandbox hub3d format | head`
      and `hub3d selftest`.
    - **A real model**: does Qwen3.8 27B (or Gemma 4 31B) read `hub3d format` before its first design, keep ids when
      it edits, use the `[3D point: ...]` marks, and check with `hub3d design --views`? The chat export shows it.
    - **His browser and mouse**: WebGL on his PC and phone, the handles' feel, dragging a part by its face, the
      speed of a design with an imported STL of 100,000+ triangles (every change rebuilds the whole design).
    - **Bambu Studio**: the downloaded 3MF and STL open on the P2S plate at the right size (millimetres).
104. **More MCP servers (0.86.0)** - the catalog's servers answered from the build machine, not from the VM:
    - **The suggested servers on the VM**: Add MDN, Context7, Microsoft Learn, DeepWiki, Hugging Face - each "ready" with
      its tools (the Hub container must reach mcp.mdn.mozilla.net, mcp.context7.com, learn.microsoft.com,
      mcp.deepwiki.com and huggingface.co over HTTPS). Context7 with and without a key.
    - **Paste a configuration** with what real pages give: a block from mcpservers.org, a README with prose around the
      code, a server that needs a key - the key asked for, stored masked, the server connecting.
    - **A local model with 20 tools on demand**: does it pick MDN for a web question and Context7 for three.js?
103. **MCP tools on demand (0.85.0)** - only in the tests and the dev server:
    - **With a real model**: MCP servers on, Gemma 4 31B in SLQ-Game-Lobby - the turn starts (no "exceeds the
      available context size"); a task that needs a server's tool: does it call `mcp_tools` first, or `mcp_call`
      with guessed arguments? Chat export -> each step's tools and the calls. The Qwen models the same.
    - **The approval card** of an `mcp_call` to a server that is not trusted: the tool's name ("github: ..."), its
      arguments, Always - and the next call of that tool not asked; the card after a reload of the chat the same.
    - **The error** when a request does not fit (a model with a small context per chat, many skills): the parts and
      the advice read right, and the numbers add up to about the request's size.
102. **A project's repository (0.84.0)** - not on the VM, not against git.slq.dk:
    - **Linking**: Settings -> Repository with `adminsorenlyder/SLQ-Game-Lobby` - the folder fills with the game, the
      top bar says "synced"; `data/git/projects/<id>/` owned by uid 1000; the token in no file there
      (`sudo grep -rl <token> /srv/slq-hub/data/git` finds nothing).
    - **Both ways**: a chat that changes a file - the commit on git.slq.dk 3 s after the answer, titled after the chat,
      by "SLQ Hub" with slqhub's address; a push from the PC - in the folder when the project opens, and in Files ->
      History as "from <repo>"; both at once on different files - one line of history; the same file - the branch
      `slqhub/conflict-...` on git.slq.dk, the folder the server's.
    - **Forgejo's push mirror** carrying the Hub's commits to GitHub, so Claude Code sees them.
    - **The TwinCAT projects** that used SLQ Sync: an empty repository each, linked (the folder as the first commit),
      cloned on the PC. A big file (a TwinCAT boot image over 50 MB?) is named in the status and stays out.
101. **Git and Forgejo (0.81.0-0.83.0)** - none of it has run on the VM or against a real server:
    - **The update**: the Hub's git layer and the sandbox's Node.js 24 layers (about 400 MB more), `data/git` made as
      uid 1000 and mounted read-only in the sandbox (`sudo bash update.sh compose exec sandbox ls -ld /hub-git`;
      `node -v` in a chat's bash says v24).
    - **The VM reaches git.slq.dk**: `curl -sI https://git.slq.dk/api/v1/version` on the VM - the name resolving to the
      proxy on the LAN (AdGuard Home rewrite, or NAT loopback), with a certificate Python trusts.
    - **The assistant's token**: Check it names the account and the repositories; then a clone, a branch, a push with
      its card (commits, files) and a pull request in a project chat; the pull request on git.slq.dk; Forgejo's push
      mirror carrying the merge to GitHub.
    - **Users on Forgejo (0.83.0)**: with the admin token the list matches Site Administration's; a user added logs
      in with the password shown and must change it first; Block stops their login and a token of theirs, Allow login
      undoes it. Forgejo's answers here come from its API documentation and source, not a real server.
100. **Hands (0.80.0, 0.80.1)**:
    - **2 MP**: seen 2026-11-05, 1280x1600 on klein 9B base with her LoRA at ×1.1: about 100 s a try, 123 s for the
      first with the switch to ComfyUI, no failure (chat 292). Not checked: "retrying with tiled" in ComfyUI's log. Does
      she still look like herself at that size (the LoRA was trained at about 1 MP)?
    - **Fewer broken hands?** Not measured: the same prompts and seeds at 1024x1024, 1024x1280 and 1280x1600, and at
      ×0.6 against ×1.1, would say which part helps. Base against 9B (U) too: chat 288's cleanest was 9B (U), one picture.
    - **The boxes**: seen 2026-11-05: Gemma 4 31B's `hands_at` put the hands in every crop of three tries.
    - **The counting**: 0.80.0 called three right pictures wrong (a grip counted as one hand). With 0.80.1, each `check`
      step's `answer` in the export shows the count: does it still flag a grip, and does it name six fingers or fused
      ones, or answer five regardless (Vo et al., 2025)? A false alarm costs a try; if flags stay false, take the close
      look out of the re-makes and keep it as the post's note only. Chat 288's recovery_morning.jpg is the case to
      catch: five nails and a thumb.
    - **The shift**: 1280x1600 now runs at mu 2.22 where ComfyUI's node has 1.81 (20 steps). Does it lose fine detail
      (the last sigma before 0 is 0.33, would be 0.24)? Steps for klein 9B base at 30 would answer that.
    - **If fingers still come out wrong and the check sees them**: repair in place instead of a whole new try - crop the
      hand, redraw it at 1 MP with `pipe.edit` or a masked low-denoise pass, paste it back feathered. The `hands_at`
      boxes give the place; not built.
    - **A task's post**: seen 2026-11-05, 0.80.1 brought chat 292's post at 10:52. With every try flagged it should
      still come, with the note on its card.
    - **The hand count (0.80.4)**: does `update.sh` build the image? Does a third hand get made again; do "hand count"
      steps show in the export? False alarms: hands of someone the model did not count, a mirror the prompt does
      not name, and since 0.80.6 something two parts take for a hand. A hand it misses counts for nothing, and
      fingers are not its business.
    - **What a post may not show (0.80.3)**: does `POST_NEGATIVE` at CFG 5 keep them from showing through the fabric?
      Does it make the fabric or the picture worse (a real negative replaces the empty one the template has)? On a
      distilled klein it does nothing.
    - **Legs (0.80.2)**: seen once, 11:49: bare legs and a new pose. Does a task's prompt change from run to run, and
      does the pose follow? Does "a body that ends too soon" flag right pictures of someone in bed (a false alarm costs two tries
      and a warning on the post; if it does, take it out of MISTAKES)? `PROMPT_LEFT_OUT` copied into a call would show as
      an error step.
99. **A task's own LoRAs (0.79.0)** - with a real style LoRA for klein 9B (one he trains as a style, or uploads):
    - **The look**: does a filter-like LoRA at 0.5-1 change the colours and grain without changing her face (her LoRA
      and the style together - the strengths may need lowering, hers or the style's)? The line under the picture in
      the task's chat says what was used.
    - **With the check on**: does a heavy style make the check call a right picture wrong?
98. **Check pictures for a persona (0.78.0)** - turn it on for Laura (Personas -> Laura -> Who -> What they can do):
    - **Her task's post**: does the post's picture come checked - in the task's chat (Its chat) the note under the
      picture ("Checked by gemma 4 31B (U): ...") and any try thrown away - and how much longer a post takes (a look,
      and a new try's two switches of the card)?
    - **What it misses and what it invents**: the subtle ones (a glass grown into another, a door onto a window) as
      against a third hand; a right picture called wrong costs a try. The tries thrown away show under the picture.
    - **The seed line**: "Made with ... · seed N" under each picture, also after a new try (the shown picture's seed).
97. **ComfyUI's log (0.77.0)** - seen working on 2026-11-04 (his Download of 17:50, 615 lines over three runs):
    stamped lines, the start lines with the flags, "===== stopped by SIGTERM" at both updates (so docker's stop
    reached ComfyUI through the pump), the C++ HIPCachingAllocator lines in their place. Still to see:
    - **After the update**: `/srv/slq-hub/data/logs/comfyui` exists, owned by uid 1000 (the updater makes it before the
      start), and Settings -> System -> Logs -> ComfyUI shows ComfyUI's start - "===== start: python main.py ...
      --reserve-vram 6" and its first lines. If it says "No ComfyUI log yet", `sudo bash /opt/slq-hub/update.sh compose
      logs comfyui | grep logpump` says why ("cannot write ...").
    - **docker logs unchanged**: `compose logs comfyui` still shows everything, progress bars included.
    - **A stop**: an update's `compose up` (or `compose restart comfyui`) should stop ComfyUI at once, not after 10 s
      (the log's "===== stopped by SIGTERM").
    - **A crash or a hang**: its last lines in the log after the restart (the run before stays in the file). For item
      56's hang: with `--debug-hang` added to COMFY_ARGS in `.env`, `sudo docker kill -s INT slq-hub-comfyui` makes
      ComfyUI dump every thread's stack into the log before it stops - unless its main thread is stuck where Python
      cannot run its handler (then faulthandler registered on SIGUSR1 by a node would be the next step; not built).
96. **Persona posts on Instagram (0.76.0, Unified login 0.76.1)** - none of it has run against Meta:
    - **Unified login** (his app has only that): does Meta's dialog take `state` and send it back (Meta's page lists
      client_id, config_id, redirect_uri, response_type, display, prompt), does the code exchange take the
      `redirect_uri` the Hub sends with it, must Laura's account be an Instagram Tester (the dashboard says so for its
      own token generation), does /me/assigned_instagram_accounts list her account, and do the containers and
      media_publish work on graph.facebook.com with the system-user token?
    - **The setup in Meta's dashboard** (the menus' names may differ from the Posts tab's words): an app with
      Instagram's API (Instagram login), Laura's account a professional one and an Instagram tester accepted in
      Instagram, the return address `https://hub.slq.dk/hub/api/personas/instagram/callback`, the Instagram app ID
      and secret given to the Hub. Does Standard Access really publish publicly for a tester's account in development
      mode (Meta's docs say so for Instagram; for Facebook Pages it is not so)?
    - **Connect**: does Instagram take `force_reauth` (the sign-in asks for Laura's account, not Søren's), does the
      browser reach hub.slq.dk from where he connects (at home: NAT loopback or DNS), does `/me` answer flat?
    - **Posting**: does Instagram fetch the two-hour signed link through Nginx Proxy Manager (no access list on
      hub.slq.dk), are the containers FINISHED within the waits, does media_publish answer with an id, the permalink;
      a carousel; a reel from a Wan clip (16 fps re-encoded to 30, a silent AAC track) - and the Hub log: no token in
      it.
    - **Renewal** after five days (the schedule, hourly look), and Instagram's rate limits on a new account.
95. **Persona tasks and posts (0.75.0)** - none of it has run on the VM:
    - **The schedule on the real clock**: a task at the next whole minute or two (Change, then wait) - does it start
      by itself, at the household's time, and does the next time move a week on? The Hub's log says "persona
      tasks" when the schedule fails.
    - **The model alone**: does Gemma 4 31B (or Qwen3.8) do the whole task without anyone there - look things up
      (with the web on the task), make the picture, then call `post_draft` with the text and the path - or does it
      answer in prose without handing in ("No post was handed in" on the task)? The task's chat (Its chat) shows
      each step. Is the text in her voice and language, and different from last week's?
    - **Pictures of her**: with Laura's LoRA, does `me: true` look like her on the model the portraits use, and
      does the model leave `me` out for the breakfast table? Without a LoRA: an edit of the portrait (Qwen-Image 2.1
      edit) - does she keep her face?
    - **Video posts**: a video task - the picture first, then the video from it, on the card through the queue; how
      long one post takes, and whether a short Wan 2.2 clip is what a post wants.
    - **The review on the phone**: Copy and Download (a picture or an mp4) on the iPhone through hub.slq.dk.
94. **Personas (0.74.0)** - none of it has run with the real models:
    - **In character**: does Qwen3.8 27B stay the persona over a long chat (no "How can I help you today?", no
      bullet lists), in Danish with "Always write in Danish", and with the user's language? The persona's prompt is
      in the export ("next turn"), the chat's prompts in its runs.
    - **Its notes**: does it call `remember` for what matters and not for small talk, and do the notes read well in
      the next chat? The Memory tab shows them; `data/personas/<id>/notes.md` on the VM.
    - **The cache**: a chat's second turn after a note should not read the whole chat again (the turn's prompt
      tokens in the export: cached vs. read).
    - **Read aloud**: Røst v3 Turbo for a 2-4 sentence answer - how long before it plays (here at once: the fakes),
      and through hub.slq.dk (the page asks every 1.5 s, so the proxy's timeout does not matter). On the iPhone:
      does the answer play by itself after Send, and the speaker under an answer?
    - **Portraits**: the default picture model from a role and looks (a photo), and with a character LoRA.
93. **ComfyUI without dynamic VRAM (0.73.1)** - only one clip from a picture seen right so far:
    - **Shots 2 and 3** of the test episode made again (Again on each: their broken clips count as made).
    - **Pictures**: klein 9B with its 15.6 GB text encoder and 6 GB kept free - does the text encoder still load
      whole ("loaded completely" in the log), and a picture's time against the 3.4 s it took with dynamic VRAM?
    - **The 14B pair** (fp8 experts, Wan 2.1 VAE) - never run with these flags; its decode may need more room.
    - **ComfyUI updates**: its log says `--disable-dynamic-vram` "will be removed soon" - before COMFYUI_REF is
      raised, a video from a picture has to be checked; telling ComfyUI (GitHub) what happened here is what the
      warning asks for.
92. **Movies' sound and cut (0.73.0)** - none of it has been heard on the VM:
    - **Voices**: Røst's mic and nic for short cartoon lines in Danish; a clip of a real voice (a phone recording,
      5-20 s) through the sandbox's ffmpeg - does Røst keep the voice? Time per line on the CPU.
    - **Effects**: Stable Audio for 2-10 s shots from the storyboard's sound text - useful, or music where effects
      were asked for? The storyboard now asks for effects only.
    - **The theme**: ACE-Step's 40 s instrumental from the default words - and its loop when an episode is longer.
    - **The cut**: its time in the sandbox for a 30 s portrait episode (here 2.5 s for 8 s at 704x1280 on this CPU),
      how the ducking sounds (threshold 0.05, ratio 4) at the default volumes (speech 1.0, effects 0.8, theme 0.3),
      the bubbles' size on a phone, and the download on the phone (`download` keeps the episode's title as its name).
91. **Movies (0.72.0)** - none of it has run on the card:
    - **A series**: Movies in the menu; the look on the klein size his LoRAs were trained for, with the cartoon LoRA;
      the four characters with their LoRAs; their sheets - does a sheet look like the person, in the cartoon style
      (LoRA strengths: character 1.0, style 0.8 to begin with)?
    - **Group shots**: a shot with two or three characters is combined from the set's picture and their sheets
      (klein's edit with up to six pictures). Are the characters recognisable? If not: a pass per character with its
      LoRA over its part of the picture is the next step - measure first, with the export of a series' files.
    - **The storyboard**: does Qwen3.8 keep to the rules (speakers off-screen, 30 s, one or two characters a shot) and
      write useful picture and motion text? The rules are in the series' Look.
    - **Clips**: Wan 2.2 5B Turbo from cartoon keyframes - do the characters stay themselves for 5 s? Time per clip.
    - **The preview**: ffmpeg in the sandbox in workspace/movies-tmp (offline, Landlock ABI 8 on the VM).
    - **Disk**: data/movies/<series> - pictures (about 1-2 MB each, at most 12 per shot) and clips (a few MB each).
90. **The check at Extra (0.71.0)** - none of it has run on the card:
    - **Does it see what is wrong?** In a chat at Extra with klein 9B: prompts that broke before (several people,
      hands holding things, "3 arms, or a hand is missing"). Under each picture: "Checked by ...", and "Show the try
      it threw away" - were the thrown-away ones really wrong (false alarms cost a try each), and does the kept one
      look right? Fingers are the least likely to be seen. An export has the check's lines and every try as a
      picture. If it misses too much: thinking for the check, or a look at each figure cut out bigger, are the next
      levers - measure first.
    - **The time**: the turn's `check` steps (seconds per check) and `load` steps (the switches: ComfyUI loading
      klein again after Qwen3.8, and back) in the export - a new try costs both. Settings -> Assistant -> "Pictures
      and videos it makes (Extra)" lowers the tries, or checks only.
    - **A video at Extra**: the frames come from ffmpeg in the sandbox (`.hub/tmp/check-*`, removed after - the Hub
      and the sandbox are both uid 1000, so the Hub can delete them; not seen on the VM). Does Qwen3.8 see a limb
      that changes between six frames at 896 px?
    - **The JSON schema** (`response_format`) on llama-server b11783 with a vision request and thinking off: the
      fake server ignores it. If the check's answers come back unreadable ("no clear answer" under every picture),
      look at the model step in the export.
89. **LoRA categories (0.70.0)**: after the update, Settings -> Models -> LoRAs should show his trained LoRAs with
    People/Things/Styles (from their trainings, at start-up - the log says nothing; check the tags), and the picture
    menu their folders. A LoRA he later clears stays without one (only LoRAs without the key are sorted in).
88. **klein's steps and klein 9B base (0.68.0)** - none of it has run on the card:
    - **8 steps against 4**: tried by Søren on the card (2026-11-02): "8 steps did not work" - the default is 4 again
      (0.69.1). Not known: whether 8 was no better or worse, and on which prompts.
    - **klein 9B base**: accept its licence on its own page first (huggingface.co/black-forest-labs/
      FLUX.2-klein-base-9b-fp8 - another repository than klein 9B's and the training's), download it (9.6 GB), then
      the same prompts and seeds in a chat with it chosen in the picture menu. Its time per picture (40
      model passes at 1 MP) and memory with the 8 GB text encoder; a person LoRA trained on klein 9B on it.
      Seen on 2026-11-04 (0.78.0's paragraph): downloaded, it ran with Laura's LoRA - one picture, the glass the
      4-step model broke right, a third hand instead. Time on the card (ComfyUI's log, 6 pictures at about
      1 MP): 20 steps in 34-46 s (1.74-2.30 s/it), the whole prompt 68-86 s with loading and the decode.
    - **The look at the bodies**: does Qwen3.8 27B notice an extra arm in its own picture, and does it then offer
      a new seed instead of calling the picture fine? An export of such a turn shows it.
87. **hub3d (0.67.1)** - none of it has run on the VM:
    - **The sandbox image**: update.sh rebuilds it from the 3D layer on (pinned wheels: manifold3d 3.5.4, trimesh
      5.2.0, shapely 2.2.0, networkx 3.6.1), then copies hub3d and runs `hub3d selftest` as the sandbox user - it
      prints "hub3d selftest: ok (manifold3d 3.5.4, trimesh 5.2.0, numpy ...)"; a failure stops the build and the
      update is undone. Proven here only in a Python 3.12 venv with the same wheels (and the newest numpy, as /opt/py
      has whatever pip picked when its first layer was built - not pinned). Check: `sudo bash update.sh compose exec
      sandbox hub3d selftest`, and `hub3d recipe | head`.
    - **The assistant with it**: a new chat with Qwen3.8 27B (no skill chosen): "Make an STL of a box with a lid for
      my A1 mini, 80 x 60 x 40 mm inside, 2 mm walls". The export should show `hub3d recipe` read first, no guessed
      names, hub3d.save's READY, views looked at - and how many steps. Then a MakerWorld link alone: does it point
      to the page's file instead of building one?
    - **3MF from Bambu Studio**: `hub3d check` on a real project file (plates, painted parts, modifiers) - the
      reader was tried only on files made here to the spec, with components in 3D/Objects/.
    - **People's chats with code**: hub3d runs under Landlock (it reads /opt and /usr, writes only the folder).
80. **Not pursued (Søren, 2026-10-28)** - kept here in case it is taken up again; if it stays unused, remove
    the `windows` service, `.30` from `SANDBOX_IPS`, `windows/*` from `FOLDERS` and INSTALL.md section 12.
    **0.39.0's Windows container on VM 222**: `COMPOSE_PROFILES=windows` in
    `.env`, `sudo bash update.sh compose up -d windows`; the password is shown
    once. Check: Windows 10 LTSC installs by itself (logs; web viewer through
    the SSH tunnel), RDP from the LAN works, Windows reaches the internet but
    not the LAN (`ping` a LAN address fails), and - the unverified part -
    the Hub reaches a port of Windows other than RDP: with the TwinCAT build
    server running in Windows, `sudo bash update.sh compose exec hub curl -s
    -X POST http://172.31.250.30:8765/mcp -d '{"jsonrpc":"2.0","id":1,"method":"ping"}'`
    answers (dockur forwards the container's ports to the Windows VM; if this
    port is not forwarded, that is the thing to fix).
79. **0.38.0 on the VM**: Sanne makes a short video in her chat on her iPhone.
    Check: the file card plays it - or says "this browser cannot play it"
    (then the codec, not the transfer, is the problem: look at the file's
    `ffprobe`). Turn the phone's network off while a video is made, on again
    after the answer: the toast says it is not on the device yet, and opening
    the chat again fetches it (within the hour). In Søren's chats: the Effort
    chip; a CM98 turn at Extra still gets the review, at Think it does not;
    Settings → Assistant shows Quick for plain chats and Extra for projects.
78. **0.37.0 on the VM**: in a CM98 chat (the project's cloud switch on, Settings
    → Cloud with Søren's Anthropic key, claude-opus-5-5): press Continue in the
    cloud under an answer - the turn should start at once (no wait for the
    card), the answer's footer name `anthropic:claude-opus-5-5`, the work go on
    from where the local model stood. Then pick the cloud model in the menu and
    send a message. Look at what Settings → Usage shows for such a turn (not
    checked here: the card's energy should be 0, the cloud's tokens counted).
77. **0.36.0 with the TwinCAT build server**: not run anywhere real yet. On
    the TwinCAT PC: `python tc_build_server.py --selftest` (both builds should
    fail with only the deliberate C0046 error - the first time the XAE's
    import of the skill's PLCopen XML and TwinCAT files is seen); then the
    server with `--token`, added in Settings -> MCP (HTTP, the header,
    trusted, "The independent review may use it"). Check in a chat with the
    twincat3-plc skill: the tool shows as `mcp__<name>__twincat_build` with
    "(only looks)" and "(gets files)" in Settings, the model passes paths (not
    the XML text), the build's errors come back, a second build after a fix
    runs, and the review calls the build too. A server that does not know
    `_meta` sees only the paths - harmless.
76. **0.35.0 and 0.35.1 on the VM**: chat 136 showed `compare` used and the kit's stylesheet not (above). Now: a new chat in CM98 with Søren's kit
    (`docs/cm98-ui.md`, `reference/` with cm98.css, squad.html, search.html,
    the title font and the screenshots) and the prompt he got. Check: is
    `web_app` called with `compare` (and `compare_area` for the parts the
    photo leaves free), does the page open at 640x480, are the reports and the
    picture readable for Qwen3.8 (the vision models should see the red), does
    it leave game.js's logic alone and make no image_generate "reference"?
    Open `reference/squad.html` with `compare: reference/screenshots/
    squad-640x480.png` as a first call: about 75% whole, 89-94% in the rows of
    buttons, as measured here - fonts in the sandbox are Liberation Sans and
    the bundled DejaVu Sans Bold, as here, so the figures should agree.
75. **0.34.0 on the VM**: after the update, CM98's page should say about
    4.77 kr (2.04 + 2.72) with chat 126's answers included -
    if it still says 2.04 kr, the move's revision did not match the chat's
    title (the Hub's log says "was moved into project ... but not when"). Each
    chat's line: the models (Fable, then Standard where it handed over), the
    time, and "not finished" where a turn stopped at the step limit.
74. **0.33.0 on the VM**: the next chat in CM98 - does the assistant put new
    files in folders, and test scripts in `.hub/tmp/`? Ask it once to tidy
    CM98 ("organise the project folder: the game in game/, the DB1 files and
    JSON in data/, the scripts in scripts/; fix the paths; delete
    test_data.js") and check that SLQ Sync moves the files on the PC too and
    that the game still opens. A hand-over: the model chip should turn to
    Standard during the turn, and the next message should start without a
    model load (the export's `load` steps).
73. **Picture changes in a row on the VM** (0.32.1): attach a photo in a
    plain chat, "make it brighter", then "now add a hat" without the photo:
    the second `image_edit` should name `images/...` (the export's call), not
    `.hub/attachments/...`. Also: two pictures combined with the scene first,
    and the 5 dog photos as references (how close the dog comes out) - before
    Subjects (saved reference pictures) is built.
72. **The review's wrap-up on the VM** (0.32.0): whether Qwen3.8 Standard
    reports when told "this review is nearly over" or only at its last step
    without tools; how long reviews take now on the card (the export's
    review `seconds`, its `wrap_up` steps and their `minutes`) - 15 minutes
    plus the step under way and the last one, which with the 27B's long
    steps may be several minutes; whether reports made at the limit still
    find real faults, and say what they did not check; whether the prompt's
    "do not do the work again" keeps it off re-analysing DB1 (the
    transcript now lists its calls). If 15 minutes is too short for a
    browser game, Settings → Assistant → "Time for the check". Also whether
    `bash` refusing a copied "[shortened by ...]" mark leads Fable to write
    the part in full rather than fail again (chat 128 needed the hand-over).
71. **NOTES.md and Move to a project on the VM** (0.31.0): whether Fable
    and Standard write NOTES.md when reminded at step 15 (the export's
    notices and the file under Files), whether they read it at the start of
    the next chat - its first call should be `read_file NOTES.md` - and
    whether what they write keeps checked facts apart from guesses. Move
    chat 126 into a new project "CM98" (its 22 MB of DB1 and JSON): the
    project's Files and History, SLQ Sync on the PC picking it up, the next
    answer working in `/workspace/projects/<id>` - and the old paths
    (`/workspace/chats/126/...`) in its history not confusing it. Seen
    since: the move itself (Søren's export after it), and chat 128 in CM98
    began with `read_file NOTES.md` and kept the file through its turn.
    Still open: the reminder at step 15 on the card, SLQ Sync on the PC,
    and whether the notes keep checked facts apart (chat 126's NOTES.md had
    the PL 97/98 list wrong - chat 128 was about fixing it).
70. **Thinking budget and the review on the VM** (0.30.0): measured only on
    llama-server b11783 with a tiny random model on the CPU. With Qwen3.8
    27B: does a step stop thinking at about 8,000 tokens (the export's
    `sent.thinking_ended: budget`, the thinking ending with "(That is enough
    thinking for this step ...") - is a piece of its stream still about a
    token there (`completion_tokens` against the budget) - and does the
    model then act rather than think on in its answer? Stop thinking on
    Søren's phone and PC. The review: how long it takes on the card (a 35B
    turn reviewed by the 27B costs two model switches, plus up to 24 steps -
    since 0.32.0 about 15 minutes, a few more with long steps, item 72);
    whether the 27B's reports find real faults and the fixes hold (chat 79's
    kind: a browser game in a project); whether the working model fixes or
    argues. If it is too slow: Settings → Assistant → "Who checks the work"
    → the model that did the work (no switch), or off.
67. **The same vocals, a heavier band, in one call** (0.28.0): after
    update.sh (it rebuilds the ComfyUI image for `SLQBeatCheck`), in a new chat
    with the song attached, e.g. "Lav en heavy metal-version af sangen med den
    originale vokal (vocals original), keep 0.6". Expected: the mix and the
    band saved, keep 0.6, a beat check that follows (about 97 BPM, F# minor,
    90 % or more). Søren listens: the vocals at their level? How much did the
    band change? Then the two untried ways, each with its beat check: keep 0.5
    with bpm 97 and key F# minor (does the tempo hold now?), and keep 0.6 with
    a 30-s heavy metal instrumental from music_generate as the reference (is
    the band heavier?). The export tells which held. Also: the beat check's
    time on the VM's CPU (about 5 s a pair here) and that its verdicts match
    what Søren hears.
65. **Delete files on the VM** (0.27.0): with the real catalog and files
    (the two 14B video models, 62 GB) - which Søren may have deleted by hand
    before this update with the commands he was given; Download should then
    offer them again. Not seen: a model whose files another model shares
    being deleted while that one downloads (counted as a user - tested only
    against the fakes).

## Where things are

| Path | What |
|---|---|
| `backend/app/gpu/scheduler.py` | The queue. Everything that uses the card goes through `acquire()`. |
| `backend/app/gpu/backend.py`, `runner.py`, `aux.py` | Loading/unloading on the card; the llama-server supervisor client; CPU helper servers. |
| `backend/app/api/` | Ollama, OpenAI, Anthropic formats. |
| `backend/app/catalog.py`, `hf.py`, `downloads.py` | The model catalog (bundled + `data/models.custom.json` + overrides), Hugging Face lookups for Add from Hugging Face, the in-app download queue. |
| `backend/app/agent/loop.py` | The agent loop (`Engine`) and turns (`Agent`). |
| `backend/app/chats/export.py` | A chat as Markdown, or as the troubleshooting ZIP (`GET /hub/api/chats/{id}/export?format=md|zip`). |
| `backend/app/agent/tools/` | The tools; `meta_tools.py` has `task` and `escalate`; `mcp.py` the MCP client. |
| `backend/app/projects/` | Projects, folders, the sync store and the `/api/sync` protocol. |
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
| `deploy/firewall/`, `tools/hub_update.py` | The VM's firewall (the sandbox off the LAN, the model containers off everything outside `inner`); the updater, which installs and applies it and tries the model containers' way out. |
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
