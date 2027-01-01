# Changelog

## 0.133.1 - 2027-01-01

- One broken message no longer takes the whole Hub with it. A message, a
  page or a side panel that cannot be shown says so in its place, with the
  error to copy, and the rest stays. Before, the page went white until it
  was reloaded.
- Settings -> System shows where you are signed in, and signs you out of any
  of them. Sign-ins that failed are listed too, and after ten in a day from
  outside the home network the Hub tells you.
- From outside the home network every refused sign-in gets the same answer.
  Before, the answer gave away that a home-only person's name existed.
- A downloaded model file is checked before it is used. The Hub's own models
  now come in exactly the version the Hub was made with, and a download that
  was broken off goes on with the same version. Before, a file that changed
  on Hugging Face in between could become one of two halves.
- If a new SearXNG does not answer after an update, the one from before comes
  back by itself, so the web search goes on working.
- Long turns take less of the Hub's time while a page follows them.
- Beside the Files panel on a small screen, the Send button is in the message
  box again. Settings -> MCP servers fits a phone. The faint grey text is
  darker, and easier to read.
- Newer versions of three packages with known holes: dompurify and es-toolkit
  in the page, opentelemetry-api in the Hub.

## 0.133.0 - 2027-01-01

- A backup every night. Until now there was one only when you updated, so
  everything since the last update was at risk. At 04:20 the Hub's data is
  saved while it runs, and the last three nights are kept beside the ones
  from updates. `HUB_BACKUP_DAILY` in `.env` is how many, 0 for none;
  `sudo bash /opt/slq-hub/update.sh backup` makes one now.
- Settings -> System shows the backups: how old the newest is, where they
  are, and whether that is the same disk as the data - then they are lost
  with it. `docs/INSTALL.md`, Backups, says how to put them elsewhere.
- Only root can open the backups now. Before, anybody signed in on the VM
  could read the passwords and keys in them.
- Rolling back is safe to try. The backup is read through before anything is
  stopped, and is unpacked beside the data instead of over it. If something
  goes wrong the Hub starts again as it was. Before, a damaged backup would
  have cost the data that was there.
- Trash, in Settings -> System. A deleted chat's pictures and attachments
  stayed on the disk for good; now whatever nothing uses any more goes to
  the trash at night, where deleted projects already went. You can put files
  back or delete them at once. After 30 days they are deleted - what is in
  the trash today counts from the first night.
- The Hub says so at the top of the page when its disk runs low, when a
  backup was not made, and when its settings could not be read. Later puts a
  message off until the next day.
- A damaged `settings.json` no longer costs the settings. The Hub used to
  start with its defaults without a word, and the next change saved them over
  the file. Now it uses the last good copy, keeps the damaged file, and tells
  you.
- Settings -> System and `update.sh status` also show Talk with Haru's and
  the LoRA trainer's service, and status shows the free disk.

## 0.132.1 - 2027-01-01

Fixes from the full check of 2026-12-25.

- A page in a project's history can no longer act as you. An .html file that
  was not pure text, opened by its link, ran its scripts with your sign-in -
  in the check one made itself an API key and read the settings.
- The Files panel works in a project with a `.venv` (its list ended in an
  error), and does not hold the whole Hub up in one with `node_modules`:
  folders like those are no longer looked into at all. 20,000 files there
  took 1.7 s at every look, now a hundredth of a second.
- A folder with thousands of files no longer hides the others. The panel,
  and the assistant's file list and search, stopped after 2,000 files
  without a word, so a search could say "No matches" for a word that was
  there. The list now has room for 10,000, leaves files out of the biggest
  folders only, and says how many; a search goes through every text file,
  and says what it did not search.
- A file whose name is not proper text (an archive from an old Windows), or a
  link to a file elsewhere, no longer breaks the list or the project's
  history. Both are shown, with what is wrong; links are not followed.
- Attachments with a dash, a euro sign or an emoji in their name can be
  downloaded again.
- A family member's answer no longer hangs when the assistant wrote half an
  emoji into a page or a file; a chat opens whatever its files are called.
- An app that gives up on an answer (FamilyLog, a phone) leaves the queue at
  once, and an answer already being written for it stops. Before, the card
  wrote it for nobody, up to half an hour later.
- Files: a text file over 2 MB is called that, not "a binary file", and a big
  film or archive is no longer read whole to say what it is.

## 0.132.0 - 2026-12-28

- SLQ Tools, the Android app, has the Hub's chat: sign in with your own
  user, and the chats are kept on the phone, as a person's chats are kept in
  their browser. The Hub answers and keeps nothing.
- Your own chats in the app have your own skills - private and "internal"
  ones too - and may run code, as in the browser. Before, a chat from a phone
  got only what a person you added may use.
- An app on the phone can ask a model one question with the sign-in, without
  an API key: SLQ Tools uses it for Økonomi and for reading nameplates. The
  model API itself still takes keys only.

## 0.131.1 - 2026-12-06

- Talk with Haru: the microphone goes to Haru as it is - no echo
  cancellation, noise suppression or automatic gain, as speech.cpp's own
  page has it (Haru needs headphones anyway). Those settings put the
  system's audio in its call mode, which can quiet or move the page's sound.
- Talk with Haru: while you talk, the bar shows what the page does with
  Haru's sound - frames received and played, how loud, and whether the
  page's sound runs - and a Test sound button plays two beeps. The numbers
  are kept with the conversation, so a chat's export shows where the sound
  went.

## 0.131.0 - 2026-12-06

- Talk with Haru: in a chat's Talk bar, choose **Haru** and press **Call
  Haru** for a voice conversation with Haru-4B - a model that listens and
  speaks at the same time, so you can talk over it and it says "mm-hm"
  while you talk. It runs on the graphics card (speech.cpp through Vulkan, in
  a new container), has the whole card while you talk, and speaks English.
  Hang up, and the chat keeps the conversation - both sides - as one
  message, which the chat's model reads afterwards. Haru's card (who Haru
  is, how you know each other, where you talk) can be changed in the bar.
  Download Haru-4B F16 (or Q8_0) under Settings -> Models -> Sound, music
  and speech; the files the Haru test fetched are used as they are. Use
  headphones.
- An update gives the Haru files the test fetched (as root) to the Hub, so
  Settings -> Models can delete them.

## 0.130.7 - 2026-12-06

- `tools/haru-test.sh`: a run with F16 no longer hides the Q8_0 sample -
  each kind keeps its own in Settings -> Assistant -> Sound, so the two can
  be heard side by side.

## 0.130.6 - 2026-12-06

- `tools/haru-test.sh`: tries Haru-4B, the small model that listens and
  speaks at once, on the Hub's graphics card - through speech.cpp and
  Vulkan, in a throwaway container - and says whether it keeps up with a
  live conversation. Its reply is added to the speech samples in Settings
  -> Assistant -> Sound. While it runs, chats and pictures wait.

## 0.130.5 - 2026-12-06

- 3D: a group whose parts are all holes is now said to make and cut
  nothing, with how to make it cut: the group is the hole, its parts solid.
  Grooves made that way were left out without a word.
- 3D: checking a design no longer says a hole "cuts all of" a part when it
  cuts only some of it there - grooves under a sole were said to cut away
  its whole underside.
- Reading a web page, the pictures listed are its photos: not its header
  banner or trust marks, not small thumbnails, and each photo once.
- The 3D guide shows grooves as one group that is the hole, and says the
  slicer puts supports under the platform example's rising toe.

## 0.130.4 - 2026-12-06

- 3D: a part that must fit a thing of yours takes its shape as well as its
  sizes - the assistant looks at a picture of it, yours or one from its shop
  page. An even platform under a shoe now rises with the sole at the toe
  and the heel, instead of being a flat block with a gap under the toe.
- Reading a web page, the assistant now also gets the addresses of the
  pictures it shows, and can open one to see it.
- 3D: the assistant reads the whole design guide, examples included - if it
  reads only part of it, it is told how to read all of it - and lays designs
  out for the Hub's P2S unless you name another printer.

## 0.130.3 - 2026-12-06

- 3D: what the assistant makes to print is now a design you can open and go
  on with in the 3D editor. A shape whose height changes along it - a
  platform under a shoe, a ramp - is built from the editor's parts (an
  outline from above, cut along curves by outlines on their side); only a
  shape the parts cannot make is built in code, and it then comes into a
  design as a mesh part instead of as a bare STL.
- 3D: the assistant builds what you asked at your sizes - "4.5 cm higher" is
  45 mm all along, not a slope of its own - models a thing standing the way
  it is used, so a sole stands flat on the floor, and asks for the sizes of
  the thing a part must fit, or says which ones it guessed.
- `hub3d format` has a fourth worked example: a platform that makes a boot
  45 mm higher.

## 0.130.2 - 2026-12-06

- Talk speaks its answers from a speaker too: hands-free no longer listens
  while its voice plays, so its own voice coming back into the microphone no
  longer stops it after a fraction of a second. **Stop** in the bar ends its
  voice. With a headset, "Talking stops it" lets you stop it by talking.

## 0.130.1 - 2026-12-06

- Talk gets the chat ready when it opens: the chat's model is loaded and
  reads the chat - its system prompt, tools and history - while you start to
  talk, so the first answer comes as quickly as the rest. The bar says
  "Getting ready" until then, and what you say meanwhile is sent as soon as it
  is ready. On a new chat, Talk saves the chat first; End talk with nothing
  said deletes it again.
- A new chat's first answer no longer waits while the model reads the whole
  system prompt and tools again (16,000 tokens, 23 s with Gemma 4 31B): a
  chat's own folder is no longer named in its system prompt, so every chat of
  its own has the same one, and the model reads a new chat's from the chat
  before. Each existing chat reads its prompt again once.
- Talk: talking while it thinks no longer throws the answer away - a cough or
  noise in the room is not a turn, and words you say become the next message
  in place of the answer at work. Talking over its voice stops the voice; the
  answer is still written in the chat.
- Talk's ear no longer repeats itself: a phrase heard three or more times in
  a row is kept once.
- Settings -> Models: after changing a loaded model's server settings, "Load
  it again now" loads it with them. With one slot, the field says what that
  costs: a chat's title takes the chat's place on the card, and its next
  message is read again from the start.

## 0.130.0 - 2026-12-05

- Talk: talk with the chat's model, in English - the Talk button under the
  message box. It hears you (Moonshine Streaming, on the Hub's processor)
  and says the answer aloud as it is written, sentence by sentence (Kyutai's
  Pocket TTS, 21 voices, also on the processor - the graphics card keeps
  the chat model). Hands-free: it sends what you said when you pause, and
  talking over an answer stops it. Push to talk: hold the button, or Space.
  What you say goes into the chat as your message ("Said in Talk"), and the
  model answers in short spoken sentences, with its tools as in any chat.
  The bar shows what each step took. A headset keeps its voice out of the
  microphone. Open the Hub at its https address: browsers give the
  microphone only to a secure page (Talk says so).
- Settings -> Models -> Sound, music and speech: Moonshine Streaming Small
  and Medium (Talk's ear) and Pocket TTS (its voice). Settings -> Assistant
  -> Sound: which ear Talk uses.
- `selftest --speech` also measures Talk: its voice says two sentences, and
  its ear hears the second back.

## 0.129.1 - 2026-12-05

- Movies: a talking shot keeps its speaker in one place - the speech-to-
  video model cannot walk them across the picture. The storyboard's writer
  is told so (someone who walks while speaking is not in a talking shot:
  the line is heard over the clip), and so is the page: under Talking shot,
  and the note on a shot where someone speaks without it is no longer a
  warning.

## 0.129.0 - 2026-12-05

- Movies -> Characters: add pictures of your own - several at once, up to
  four, half good ones too (drawings, pictures from a chat, photos). Click
  one to use it as the anchor as it is, or Produce Now makes four clean
  pictures to choose from out of them all - the whole figure, upright,
  whatever their shapes. Remove one with its Remove. Photos of a real
  person keep the character private, and so does an anchor made from them.
- Movies -> Sets: Use a picture of your own - a photo of the place or a
  drawing, one a set. It is chosen at once, never "made before a change"
  by its words, and stays when new pictures are made.
- Shots combined from the pictures are made in the series' format, whatever
  the shape of the pictures they are made from.

## 0.128.0 - 2026-12-05

- Movies: a shot with one character who has no LoRA yet is combined from
  that character's sheet and the set's picture (Auto), so they look as on
  their sheet - not made from words, where a "nisse" became an old bearded
  one. Keyframes made before are from before a change: Produce Now makes
  them again. The shot's Keyframe from says what Auto means for it.
- The storyboard's writer calls the characters by name and no longer
  describes how they look (age, beard, clothes) - that comes from the cast.
- A shot where someone in the picture speaks, but that is not a talking
  shot, says so under Talking shot: their lips will not move.
- Spoken lines: the listening check hears numbers as words - "tyve" heard
  as "20" is no longer a mistake that speaks the line again.
- The episode export carries the sheets and set pictures its keyframes are
  combined from.

## 0.127.1 - 2026-12-05

- Movies -> Characters: a character's voice says which language it is
  made in - Danish or English, its accent - and the page says the lines
  are spoken in each series' own language (its Look tab). A voice made
  says which language it was made in.

## 0.127.0 - 2026-12-05

- Movies -> Characters: a character has its own voice, on its page under
  Voice - described in words and made by VoxCPM2 (Produce Now; again for
  another from the same words), or a real voice from a clip (a recording,
  a voice memo, a video). It speaks in that voice in every series it is
  in; how each line is said - its mood - is still set in the shot.
- In a series, a cast member from Characters shows its character's voice
  with a button to its page; the series cannot give it another. Lines it
  spoke before have to be spoken again once it has its voice.
- A shared character shares its voice too - a real one as well (the page
  says so). Letting go of the character, or deleting it, leaves the series'
  cast member with the voice as its own.
- The episode export carries a character's voice.

## 0.126.0 - 2026-12-05

- Movies: Produce Now at a shot's keyframe - and at a sheet or a set -
  makes new pictures in place of the ones not chosen: when the new ones are
  there, the others go (their files too) and the chosen one stays, after
  the new. Pictures that fail leave the list as it was.
- The pictures to choose from are shown in the series' format - landscape,
  portrait or square - each whole, as many to a row as fit.

## 0.125.0 - 2026-12-05

- Movies, talking shots: their own quality on the Look tab - Talking
  shots' quality: as the video quality, Fast or Full. Fast puts a 4-step
  speed LoRA made for text to video on the speech-to-video model, and the
  lips move much less with it; Full (20 steps) is many times slower. A
  change makes only the talking shots' clips out of date.
- A talking clip's words now say that its speaker talks ("Nissedreng is
  talking, the mouth moving clearly with every word"), whatever the shot's
  motion says; the storyboard is asked for the speaker's face towards the
  camera, never in profile or "mouth closed".
- Fixed: a talking shot with one line gave the model a voice 0.17 s short
  at the start - the line came that much early, so the lips ran ahead of
  the sound in the film.

## 0.124.0 - 2026-12-05

- Movies: Export for troubleshooting, at the top of an episode - a ZIP with
  everything the Hub knows about it: its shots, lines and takes, clips, the
  film, keyframes, effects, the theme and the voices made from words, the
  page's states, the models and their settings, where everything goes in
  the cut and ffmpeg's command for it, each talking shot's voice track and
  speech-to-video graph, and ComfyUI's recent log. The media are kept to
  about 28 MB, so it can be sent in a chat; what is left out is listed.
- The cut tab has its own Produce Now, right under How it is cut: a change
  of the volumes, the text on screen or the end card is heard only in a
  film made after it, and the film there was the one made before. The film
  now says which settings changed since it was made ("its settings changed
  (theme volume)").

## 0.123.1 - 2026-12-05

- Movies: a shot's Lines had two Produce Now - one for the shot's lines not
  spoken yet, one on each line. Now only each line has one: it speaks the
  line, or makes a new take of it, with what it is doing right under it
  (Stop included). What keeps all of them grey (a voice to make first) is
  said once above the lines. Step 5, Sound, still speaks every line of the
  episode not spoken yet in one go.

## 0.123.0 - 2026-12-05

- Every button that sets the Hub to work now looks the same and says the
  same: **Produce Now**, with the Hub's logo - its lamp lit while it can be
  pressed, grey while it cannot. Movies (pictures, voices, the theme, the
  storyboard, keyframes, clips, the preview, the sound, the cut, a shot's
  lines and effect, each line), Characters (pictures, training), Personas
  (portraits, posts) and LoRA training (captions, the training). Hover
  says what it makes.
- What a Produce Now set going shows right under it - how far it has come,
  with Stop, or "Waiting its turn" behind another - and the button is grey
  meanwhile. The episode's six steps each show their own; the list under
  them is gone.
- The episode's Sound step has one Produce Now for what of the sound can be
  made: the lines, the effects and the theme.

## 0.122.0 - 2026-12-05

- Movies: the tab The sound is gone - everything about a shot is on that
  shot's tab, its sound included. The sound is a bigger section at the
  bottom of the tab, in the order it is made: 1 Voices (who speaks in this
  shot, with their voice right there - describe it and Make the voice, or
  A real voice), 2 Lines (who says what, each line's mood, Speak the lines,
  and each take with play, Again and Keep), 3 Effect (what is heard, and
  Make it). Each part says what it is for; a tick shows it is done; what
  "before a change" means is said at the top.
- A shot's Speak the lines speaks only its lines not spoken yet or made
  before a change; Again on a line makes a new take of that one.
- The Sound step card says the sound is on each shot's tab; its buttons
  still do the whole episode at once.

## 0.121.0 - 2026-12-05

- Movies: a new tab, The sound, beside the shots: all of an episode's sound
  in one place, in the order it is made - 1 Voices (everyone who speaks in
  the episode, with their voice right there), 2 Lines (every line by shot,
  with its mood, play, Again and Keep), 3 Effects (what is heard in each
  shot, and its effect), 4 Theme music, 5 Hear it all. Each step says what
  it is for and what to press, and how-to steps head the tab; what
  "before a change" means is said there too.
- The Sound step links to it: "All the sound, step by step".

## 0.120.2 - 2026-12-05

- `selftest --speech` describes VoxCPM2 as it works - patches of 0.16 s,
  decoding included, and whether it runs in bfloat16 or float32 - instead
  of a T3 and a decoder it does not have.

## 0.120.1 - 2026-12-05

- The update to 0.120.0 did not start (the updater put the previous version
  back): a new release of a library FastAPI uses (opentelemetry-api 1.46.0,
  out the afternoon before) broke every request in the rebuilt Hub. FastAPI's
  own telemetry is now off - the Hub sends none - and every Python package of
  the Hub and of the speech service is pinned to the versions tested, so a
  rebuild cannot pick up such a release again.

## 0.120.0 - 2026-12-04

- Movies: a series chooses its own voice model on the Look tab (Settings'
  choice until then).
- With VoxCPM2, each character's voice - and the narrator's - is described in
  words ("a young mother, warm and quick") and made once with Make the
  voice: about ten seconds you can listen to, kept as the voice every line
  is said in. Not right? Make another. A real voice's clip still works.
- Each line has a mood ("heartfelt and slow", "sad, close to tears"); the
  storyboard writer gives every line one when the series speaks with
  VoxCPM2. A new mood makes that line's take "before a change".
- Speak the lines says whose voice is still to be made.

## 0.119.0 - 2026-12-04

- VoxCPM2 (OpenBMB, 30 languages with Danish, Apache 2.0) can be downloaded
  under Settings -> Models -> Sound, music and speech (4.9 GB). It makes a
  voice from a description of who speaks - "an old grandfather with a
  deep, warm voice" - and says the text in a mood - "heartfelt and slow",
  "sad, close to tears" - also in the voice of a clip.
- The assistant's speech has `describe` and `style` for it (in English:
  best in the listening test). VoxCPM2 makes a new voice each time it
  reads a description: make one, keep the file and give it as the voice.
  In a long text the later sentences keep the voice of the first ones.
- It runs on the processor like the other voice models, slower (about 6 s
  of work per second of speech on two cores where it was tried), and is
  loaded alone in the speech service (about 6 GB). `selftest --speech`
  measures it on your machine.

## 0.118.1 - 2026-12-04

- The listening check no longer takes a word the recognition hears with a
  letter changed ("Janne" for "Johanne", "har" for "her") for a sentence
  cut short: when the very end of the last word was heard, that is enough.
  0.118.0 said such sentences three times for nothing and marked the line
  "may be cut short".

## 0.118.0 - 2026-12-04

- Danish speech is heard back: with Røst v3 listening check downloaded
  (Settings -> Models -> Sound, music and speech; 631 MB, runs on the
  processor), each sentence is listened to after it is spoken, and said
  again with another seed when its end is cut short or much of it is
  missing - up to three times, the best kept. Røst v3 Turbo now and then
  stops early ("... og Johanne" came out "... og Joh").
- A sentence still cut short after three tries is named in the result, and
  in Movies the line says "may be cut short" with what was heard; a line
  said again says how many times.
- `selftest --speech` has a line for the check: a Danish sentence, what was
  heard and how long it took.

## 0.117.0 - 2026-12-04

- A web page in a chat's or a project's folder - a game, a small app - has
  Run (under the answer) and Run in a new tab (in Files): it opens with its
  scripts on and the files it links to beside it, in a tab of its own that
  cannot reach the Hub or keep anything in the browser. The link lasts 12
  hours.
- An update stops the Hub once it has had nothing to do for 10 seconds (it
  was a minute).

## 0.116.0 - 2026-12-04

- Movies: an episode's shots are tabs, one shot at a time, each with a
  lamp (green when its keyframe, kept clip and sound are there, blinking
  while it is worked on), and Add a shot after them.
- Movies: a grey button says why under it - what has to come first, that
  it is being made now, or that nothing is missing.
- Movies: How it is cut, the film and the preview have a tab of their own,
  The cut, with what each setting does; step 6 links to it.
- Buttons that cannot be pressed look it everywhere: grey, a dashed edge,
  no blue even on a main button.
- A shot's Earlier, Later and Delete buttons have words.

## 0.115.5 - 2026-12-04

- Settings -> Models: a download shows at once what it has on disk
  already (it showed 0 B until new bytes came), says while it tries again
  what went wrong, and says when it waits for another file (one download
  at a time).
- A long download no longer gives up after eight interruptions in all,
  even when each try brought data: only eight tries in a row without a
  byte end it.

## 0.115.4 - 2026-12-04

- The GPU containers (ComfyUI, llama.cpp, the trainer) leave no core
  dump when they crash. Ubuntu's crash reporter (apport) read the crashed
  ComfyUI's memory for seven minutes, and until it finished, the container
  could not end or restart and the card's memory stayed taken.

## 0.115.3 - 2026-12-04

- ComfyUI starts with `--disable-pinned-memory --disable-async-offload`.
  Twice it crashed on the card while it moved model weights between the
  card and RAM ("Memory access fault by GPU"; the VM's kernel named the
  copy engine). Model swaps take a little longer.
- When ComfyUI dies under a job, the job says so at once with the line
  from ComfyUI's log, instead of failing after 300 s with "ComfyUI has not
  answered" (a dying ComfyUI can stay silent for minutes).

## 0.115.2 - 2026-12-04

- Add from Hugging Face: for a model that needs a newer llama.cpp, the Hub
  asks the llm container which build it runs (the image it was built from).
  Before, it went by .env as the Hub saw it when it started, so after .env
  was changed and only llm rebuilt, the warning stayed up. The warning's
  first command now sets LLAMA_IMAGE with one `sed` line instead of an
  editor, so pasting it cannot join the lines of .env.

## 0.115.1 - 2026-12-04

- Add from Hugging Face: the warning for a model that needs a newer
  llama.cpp gives the rebuild command with update.sh's full path -
  `sudo bash /opt/slq-hub/update.sh compose up -d --build llm` - so it works
  from any folder.

## 0.115.0 - 2026-12-04

- Movies: a new series asks for its style - Cartoon or Photo-real - and its
  format - Portrait 9:16 (reels), Landscape 16:9 or Square - before it is
  made. The style's words go on every picture and clip; both can still be
  changed on the series' Look tab. Before, every series started as a
  cartoon in portrait.

## 0.114.0 - 2026-12-04

- Add from Hugging Face goes up to 512K and 1M of context, as far as the
  model goes, and has a KV cache choice (f16, q8_0, q4_0).
- It counts the context: for models whose cache the Hub can work out
  (Qwen 2-4, Llama) each quant's lamp is for the chosen context and cache,
  and a line says what goes on the card - weights, context, buffers.
- When a mixture of experts does not fit with that context, it says how
  many layers' experts have to stay in RAM to make room, and the model then
  starts that way (llama.cpp's --n-cpu-moe) - slower answers, the more
  there are. Qwen4-35B-A3B at UD-IQ4_XS: 256K on the card with a q4_0
  cache; 1M with 13 of its 40 layers' experts in RAM.
- Server settings: Experts in RAM (layers), to change it later.
- It starts at 128K when a quant fits with it, instead of 32K.

## 0.113.0 - 2026-12-04

- Qwen4 (Qwen4-35B-A3B from Hugging Face): llama-server keeps its 20.5B
  n-gram table off the card and reads its rows from the disk as they are
  needed, so a 4-bit Qwen4 takes about 20 GB of the card instead of 32.
- Add from Hugging Face shows what goes on the card: without a part that
  holds only that table, and with the vision projector, which goes on the
  card too. For Qwen4 on a 24 GB card the 4-bit files now fit.
- llama.cpp b12973 (3 December 2026), which Qwen4 needs. A Hub installed
  before keeps the version its .env names: set
  `LLAMA_IMAGE=ghcr.io/ggml-org/llama.cpp:server-rocm-b12973` in
  /srv/slq-hub/.env before updating (or afterwards, then
  `sudo bash update.sh compose up -d --build llm`). The dialog says so for a
  Qwen4 model while the .env names an older one.
- Qwen4's own sampling from its model card.

## 0.112.0 - 2026-12-04

- Movies: talking shots. Tick Talking shot on a shot and its clip moves the
  speaker's lips with their lines - Wan 2.2 14B speech to video (a new
  video model under Settings, Models; about 17 GB, sharing its text
  encoder, VAE and 4-step LoRA with the other 14B models). The speaker is
  the first one in the picture with a line; their lines, each at its time
  in the shot, become the voice the video follows. Other lines are heard
  over it in the cut as before.
- Speak a talking shot's lines before its clip: Make the missing leaves it
  until then and makes the others. A line spoken again or moved marks the
  talking clip as made before a change.
- With the speech-to-video model downloaded, the storyboard lets a speaker
  face the camera and marks those shots as talking. Without it speakers
  stay off-screen, as before. The sentence about that has left the series'
  storyboard rules (the storyboard's prompt says it now); your own changes
  to the rules stay.

## 0.111.0 - 2026-12-04

- Movies -> Characters: a figure made once and used in any series, with a
  LoRA of its own so it keeps one face from shot to shot. Describe it and
  make four pictures - or use a picture of your own - and choose the
  anchor. The Hub then makes 24 pictures of the same character from the
  anchor (turned round, close up with expressions, in poses, places and
  light), the chat model checks them against the anchor, and you keep,
  drop or make again what you like.
- Train the character's LoRA from the kept pictures, each captioned with
  its recipe's words; choose a checkpoint by its sample pictures and it is
  the character's LoRA.
- A series' Cast can add a character from Characters: its name, looks,
  LoRA and sheet come along, and its looks and LoRA follow it - a LoRA
  trained later reaches the series by itself. Let go keeps it in the
  series as it is.
- Movies is everyone's: each person on the Hub has series of their own
  (the menu's Movies in their app), and shared characters can be used by
  all. A character made from a photo of a real person starts private.
- A person's training waits for the admin, who starts it now or tonight
  (01:00-06:00) - Movies, Characters shows what waits. A person's work on
  the graphics card counts as theirs in Settings, Usage.
- Settings, Models, LoRAs: "People may use it in Movies" for a style
  LoRA their series can use. People never see the other LoRAs.

## 0.110.1 - 2026-11-30

- A project linked to a repository: the top bar and Settings name the
  empty folders the sync leaves out - git keeps no empty folder, so a
  folder made with nothing in it is not committed or pushed until a file
  is in it. The assistant is told so too.

## 0.110.0 - 2026-11-27

- 3D editor mates: a face can be mated to the plate - click it, then the
  plate, or On the plate in Mates - so a part stands on it and stays there.
- Edge to edge: click right by an edge of one part, then by an edge of
  another, and the two go on one line.
- The parts list shows each part's mates under it, in words, with Delete.
- The assistant's design format has the same: "to": {"plane": "plate"}
  and "edge" mates.

## 0.109.0 - 2026-11-27

- 3D editor sketch: Extrude and Cut ask how far. A box over the sketch
  has the mm (a cut: or Through all), the view turns so you see what it
  will make, and Enter makes it - Esc goes back to drawing.
- What you extrude or cut on a part's face becomes one part with it: a
  group named as the part. A cut on a face cuts only that part.
- The parts list folds a group's parts under it; the arrow with their
  number shows them.
- On the plate or a plane, a thickness below 0 extrudes backwards,
  behind the plane.
- While sketching the view is square on (no perspective), so the edges of
  parts in front of or behind the plane are where the sketch sees them,
  and a point near a line - an edge of a part, a side already drawn -
  lands on it.

## 0.108.0 - 2026-11-27

- 3D editor sketch: Dimension can measure to the edges of other parts as
  the sketch sees them - a box standing beside the plane, the top and
  bottom of a cylinder seen from the side - and their corners snap.
- Undo right after Extrude or Cut takes the new part away and opens the
  sketch again, as it was. In a sketch the Undo button undoes the
  sketch's own lines; Redo puts the part back.
- Sketch on any part's flat face, not only a box's or an imported
  mesh's: a part made from a sketch, a wedge, a cylinder's ends. Click
  the face in Select and Sketch in its Face tab - or Insert, Sketch, On a
  part's face, then click the face.
- A sketch on a face zooms in to that face.

## 0.107.0 - 2026-11-27

- 3D editor: sketch on an imported STL, 3MF or OBJ. Click a flat face of
  it and the Face tab opens with Sketch: draw on the face, then Extrude
  out of it or Cut into the mesh - so deep or through all. Distances can
  be measured to the face's straight edges.
- Seen from below, the plate shows only its lines, so you can click the
  underside of what stands on it.

## 0.106.0 - 2026-11-27

- Settings, Usage: how many chats each one started - you and each
  person - beside their answers, minutes on the card and cost in kr. Your
  chats from before are counted from the ones still in the Hub.
- Usage shows the time on the card in minutes, and has a Last month period
  beside Today, This month and All time.

## 0.105.1 - 2026-11-27

- 3D editor: the blue bars with instructions over the view are gone in
  every tool - Mate, Pick edges, Lay flat, On a face and Point at - as in
  the sketch. Esc still stops each tool.

## 0.105.0 - 2026-11-27

- The assistant is told when a check gives back exactly the same result
  as before its last change - the change made no difference. The second
  time it is asked to tell you what it found; the third time the turn is
  handed over, or it answers with what it has.
- `hub3d format` now reaches the model whole; before, a long middle part
  was cut away.
- A stuck turn is no longer handed over to a smaller model than the one
  working. Settings shows each model's size beside its name.
- Sketch: the blue bar with instructions over the drawing is gone (the
  keys and typing are in Help).

## 0.104.0 - 2026-11-27

- 3D designs: a mesh part written without a size now keeps the size of
  its file - before, it was squeezed into 20 x 20 x 20 mm. A size such as
  [0, 0, 150] makes it 150 mm tall and keeps its proportions. The editor
  and `hub3d design` read it the same way.
- `hub3d design` says each mesh's size compared with its file's own, and
  warns when a mesh is stretched, when a hole is wider than the part it
  cuts, and when holes cut a part into pieces.
- A 3D model made from a picture comes with a ready line for putting it
  into a design.

## 0.103.1 - 2026-11-27

- Fixed: Sketch, Dimension - after clicking a side, a red line no longer
  runs from the middle of the shape to the pointer. The side's length and
  its box show the measuring; over another shape's side the distance it
  would make is still shown.

## 0.103.0 - 2026-11-27

- Sketch, Dimension: click a line and a box appears beside it with its
  length - type the mm and press Enter (Esc closes it). Click a circle for
  its diameter, a rectangle's side for its width or height. Click a
  dimension again to change it. The shape's distances stay when its size
  changes.
- Clicking a shape and then another shape's side (or the face's edge)
  still makes a distance; its mm are typed in the same box.
- Extrude and Cut now switch the view to Fit, so you see the new part in
  3D.
- Fixed: while sketching, what Extrude would make is shown flat on the
  plane - it no longer looks extruded before you press Extrude.

## 0.102.1 - 2026-11-27

- Sketch, Dimension: after the first click a red line follows the pointer,
  so you can see a distance is being made; over a side it can be measured
  to, the distance it would make is shown with its mm and the side lights
  up.

## 0.102.0 - 2026-11-27

- Sketch: set distances in mm, as SolidWorks' Smart Dimension. Pick
  Dimension (D), click the shape that should move, then the line it is
  measured to - a side of another shape or the edge of the face - and type
  the distance and press Enter. The shape moves to it; a second distance
  keeps the first, so two place it exactly.
- Distances are measured from a circle's edge (or a shape's nearest
  corner); "From its middle" measures from its middle instead. Pick a
  distance to change or delete it; Undo brings it back.
- Fixed: Delete on a picked item could act twice when the button that had
  the focus went away.

## 0.101.1 - 2026-11-27

- Sketch: the view no longer turns when the mouse button is held. Line,
  Rectangle and Circle can be drawn by dragging (press at the first point,
  release at the next); with Pick a drag moves the view, and the middle
  button turns it, as in SolidWorks.
- The "Add a shape from Insert above..." text no longer sits on the plate
  of an empty design.

## 0.101.0 - 2026-11-26

- Mates, as in SolidWorks: put a part against another and it stays there.
  Coincident puts a face on a face (Flip: flush, level with it), Distance
  keeps the faces so many mm apart, and Concentric puts an axis on an axis
  (a pin in a round hole).
- Mate is in the Part tab and in a box face's Face tab: click a face of the
  part that moves (a cylinder's round side for its axis), then the face it
  goes against. Add more mates to fix it further - a lid on a box, flush
  with its sides.
- A mated part moves with the part it is mated to when that one is moved or
  turned. The Mates menu lists its mates - any of the six faces, the
  distance, Flip, Delete - and Free it takes them all off. A mate that
  cannot be met together with the others is refused, and says why.
- Faces mated on each other are joined into one piece for printing, however
  the parts are turned.
- The assistant can write mates in a design too (`hub3d format`).
- Fixed: a size or position a hair below zero showed as "-0".

## 0.100.0 - 2026-11-26

- Sketch, as in SolidWorks: draw lines, rectangles and circles on the plate,
  the front or right plane, or a box's face (Insert > Sketch, or Sketch in
  the Face tab), then Extrude them into a part or Cut them into what is
  there. A shape inside another becomes a hole.
- Points snap to whole millimetres and to nearby corners; type a length,
  width;height or diameter while drawing and press Enter for an exact one.
  Pick a shape to change its size or delete it.
- The view turns to look straight at the sketch, and a preview shows what
  Extrude will make. On a box's face the result stays on the face when the
  box moves or grows.

## 0.99.0 - 2026-11-26

- Ten more fonts for text in the 3D editor, sixteen in all: Oswald
  (condensed), Montserrat (geometric), Cinzel (classic Roman capitals),
  Caveat (handwriting), Knewave (marker), Bangers (comic), Holtwood One SC
  (western), Grenze Gotisch (blackletter), Oxanium (futuristic) and
  Pixelify Sans (pixel) - all with æ, ø and å. Most have a bold; Montserrat
  has italics too.
- The Font box shows every font's name in its own letters straight away,
  without loading all sixteen fonts.
- The assistant knows the new fonts (`hub3d format`), also by names like
  "Permanent Marker", "Rye" or "Orbitron", which give the closest one.

## 0.98.0 - 2026-11-26

- A hole, a boss or a text on a box's face, as in SolidWorks: in Select,
  click a box's face and the Face tab opens. The spot you clicked shows on
  the model with its distances from two of the face's edges; change them
  (From left, From right or Middle), choose round or square and its size,
  then Cut hole (through all of the box, or so deep), Add boss (so high) or
  Text here.
- What is put on a face stays there: move, turn or resize the box and it
  goes with it, the distances kept. Picked, its Part tab has On the face -
  its distances, depth or height, and Free it. Moved by hand, its distances
  follow.
- On a face onto a box's face now keeps the part there too.
- The assistant's design format has "on" for this (`hub3d format`).

## 0.97.0 - 2026-11-26

- On a face, in the 3D editor: click a face of the model and the picked
  part is put on it - a text's letters lie on the face, upright on a wall,
  slightly into it so they print as one piece. A hole text sinks in instead.
  A new text asks for its face straight away (Esc leaves it on the plate).
- Turn, in Arrange: turn what is picked exactly 90° - left or right, or
  tipped forward, back, left or right. A flat text stands up with Tip
  forward.
- Fixed: Esc did nothing right after adding a text, and after choosing from
  a menu, until you clicked the model.

## 0.96.1 - 2026-11-26

- The 3D editor's Parts list is now a tree at the left of the view, under
  the bar with Select - as in SolidWorks. Click a part to pick it (Shift:
  one more), hide or show it on its row, and fold the list away with its
  title.

## 0.96.0 - 2026-11-26

- The 3D editor's ribbon looks like Office 2007: tabs on a strip, groups
  with their names underneath, big and small buttons, the golden hover - in
  blue in the light theme and black in the dark one.
- Select is the editor's starting mode: a click only picks a part or a
  line, and dragging only turns the view. Move, Turn and Size put handles on
  what is picked; Esc (with nothing picked) goes back to Select.
- Over the view: Select, Select multiple, Send to chat (was Point at),
  Move, Turn and Size at the left; Fit, Top, Front and Right at the right,
  with SolidWorks-style pictures. Moving always goes in 1 mm steps and
  turning in 15° steps; the snap setting is gone.
- Adding or clicking a text opens the Text tab, as in Office: a Font box
  that shows each font in its own letters, a Size box (how tall the capitals
  are, in mm), Bold, Italic, spacing and the lines' alignment.
- Fixed: lines picked on one part stayed marked green after another part
  was picked from Parts or added.

## 0.95.0 - 2026-11-26

- The 3D editor picks the lines inside what a hole cuts: click an inside
  corner or a floor edge of a pocket (through the hole), or pick the hole's
  lines by name, and Fillet or Chamfer them to round the pocket inside.
  Lines at the rim of an opening stay sharp for now - rounding the hole
  there would leave a lip - and a message says which were left.
- Lines are easier to click when you look at a face edge-on, such as a
  pocket's wall from above: a click within a few pixels of a line on the
  screen picks it, but not one hidden behind the model.
- The assistant's 3D designs: `hub3d format` says how a hole's fillet
  rounds a pocket, and `hub3d design` warns when a hole's fillet or chamfer
  is at an opening.

## 0.94.0 - 2026-11-26

- The 3D editor's tabs are Insert (was Shapes), Part and Lines (was Edges).
  Part now holds everything for the picked part: name, solid or hole,
  colour, size, centre and turn in one small table, onto the plate, mirror,
  pattern, duplicate, hide and delete.
- Clicking a part opens the Part tab; clicking right by one of its lines
  picks that line and opens the Lines tab. The line under the pointer
  lights up before you click.
- Resize, in Lines: with one line picked, a box opens by the line - type
  how long it should be (a rim: how wide) and press Enter. The part stays on
  the plate.
- When the editor is narrow, a tab's groups fold into buttons that open
  them, instead of the tab scrolling sideways.
- Fixed: menus in the editor's tabs (Import) were cut off at the bottom;
  Esc with a menu open also unpicked the part.

## 0.93.1 - 2026-11-26

- The assistant's 3D designs of things that stand look and print better:
  `hub3d format` says to build them on a wide foot, to make what they are
  known by big (a Christmas tree's tiers stepping out), to slope what sticks
  out underneath so it prints without supports, and to stand a star or a
  sign up on top. Its new example is an 18 cm Christmas tree.

## 0.93.0 - 2026-11-26

- Make 3D model, under "What are we working on?" on every new chat - the
  owner's and the people's: it makes the chat and opens a new design in the
  3D editor beside it.
- People's chats have the 3D editor too: the 3D button at the top (next to
  Files) opens a new design or one of the chat's, an STL or 3MF opens there,
  and a design the assistant writes opens when its answer is done. Designs
  are the chat's files on that device, sent along with each message; the
  assistant is told which design is open.
- The editor saves what it has not yet before a message goes, so the
  assistant always gets the design as it is.

## 0.92.1 - 2026-11-26

- The model menus under the message box show only the models' names: the
  grey line under each (loaded or not, a picture model's description) is
  gone. The default picture model is named on its line ("The default:
  FLUX.2 [klein] 9B (U)").

## 0.92.0 - 2026-11-26

- Letters apart, in the 3D editor's Text tab: a text becomes one part per
  letter, each just where it was. Click a single letter to make it bigger,
  move it or turn it.
- Pick several, over the view: each click picks one more part or takes it
  away, as Shift-click does. Ctrl+A, and Pick all in Parts, pick every part.
  The arrow keys move what is picked a step.
- The Text tab works on several texts at once: font, bold, italic and the
  capitals' height are set for each of them.
- Edges are picked first, then rounded: click edges on the model (the one
  under the pointer lights up) or pick Top, Bottom, Vertical or All, then
  Fillet, Chamfer or Take off. Picked edges are drawn green. Change the size
  with edges picked and those edges are resized.
- Fixed: changing a text's font or turning on bold or italic kept the
  letters' height only when that font had been used before in the session.

## 0.91.0 - 2026-11-26

- Fillets and chamfers in 3D designs: a part's own edges can be rounded or
  cut off - a box's (any of its twelve), a wedge's, a cylinder's or cone's
  rims, and the corners of an outline. Three fillets of one size meet in a
  rounded corner, as in CAD.
- The editor's new Edges tab: choose Fillet or Chamfer and a size, then
  Top, Bottom, Vertical or All - or Pick an edge and click the edges on the
  model; a second click takes one off. What is rounded now is listed there,
  each with a button to take it off.
- The assistant knows them: `hub3d format` describes `fillet` and
  `chamfer`, and its example key tag has rounded corners and a cut top edge.
- Not yet: edges where two parts meet (a hole's rim, a wall on a base) and
  edges of imported STL files.

## 0.90.0 - 2026-11-26

- The 3D editor has its tools in tabs at the top, as in SolidWorks, and
  nothing at the sides: the model gets the whole width. Shapes adds parts
  and holes, Part names the picked part and makes it solid or a hole,
  Size and place sets its size, centre and turn, Arrange groups, mirrors,
  aligns and repeats parts, and a Text tab appears when a text is picked.
- A bar over the view has Move, Turn, Size, the snap, the camera views and
  Point at. Parts, at the right of the tabs, lists every part to pick or
  hide.
- Buttons in the editor have words on them, not only icons.
- The printer is chosen in the status line under the view, where the size
  is, and what the design's file or its build complains about opens from
  "1 problem" there.

## 0.89.0 - 2026-11-26

- Text in a 3D design comes in six fonts: sans (Barlow), serif (Bitter),
  rounded (Nunito), script (Pacifico), stencil (Saira Stencil) and mono
  (JetBrains Mono), most of them bold and italic too. A font without an
  italic is slanted instead. Lines of text can be centred, left or right,
  and the spacing of letters and lines can be changed.
- The editor's inspector has the font, bold, italic, the lines' alignment,
  Letters (how tall the capitals are), Spacing and Lines. Changing the
  text, font or style keeps the letters as tall as they were.
- Fixed: the design format called a text's height its "letter height", but
  it is the height of all its lines together, so two lines came out at a
  third of the size the assistant meant. `hub3d format` now says so, a
  width or height of 0 follows the letters (`[70, 0, 2]` is 70 mm wide),
  and `hub3d design` says how big each text came out and how tall its
  capitals are.
- Flat designs - plates, signs, coasters - are drawn straight down in the
  check picture, with their edges outlined, so the assistant can see the
  letters on a plate and how much of it they fill.
- Lines of text are now centred unless they say otherwise; texts made
  before 0.89.0 had their lines starting at the left.

## 0.88.0 - 2026-11-25

- Designs can have flat outlines of their own - any shape, with holes in it -
  and parts repeated round a centre or in a row. A snowflake is now one arm
  repeated six times, a star one point, a gear one tooth, a ring of holes one
  hole. In the editor, Pattern sets how many copies, the angle and the point
  they turn about; moving or turning the part takes its copies along.
- The assistant is told to build flat things - ornaments, signs, snowflakes,
  coasters - from outlines and boxes lying flat, not from cylinders lying
  down, and `hub3d format` shows a snowflake built that way.
- Checking a model now says when it stands on little of itself (round or
  pointed underneath, like rods lying down), and when a design goes below
  the plate or floats above it. The editor's status line shows the same.
- Keys the design format does not use are named once, with a pointer to
  `hub3d format`, instead of one line per part.
- Fixed: a design with a group of solids at the top level could come out of
  slightly different triangles in the editor and in the sandbox (the same
  shape and volume).

## 0.87.0 - 2026-11-25

- A 3D editor beside the chat. 3D at the top of a chat makes a new design or
  opens one from the folder; the Files panel and the file card open STL, 3MF
  and OBJ files in it too. Add boxes, cylinders, cones, spheres, wedges, text
  and holes. Move, turn and size them with the mouse or by the numbers. Group
  parts so a hole cuts only those parts, and align, mirror or lay a face flat
  on the plate. Undo and redo work for your changes and the assistant's.
- The plate is your printer's: a Bambu Lab P2S unless you choose another
  (P1S, X1, A1, A1 mini, H2S, H2D or a custom size). The editor warns when
  the model is larger than the plate or not on it.
- The assistant works on the same design. While the editor is open, every
  message carries the design as it is now, and the editor shows what the
  assistant writes within a few seconds. Point at puts a spot on the model
  into your message, so you can say what should change there.
- Export a 3MF or STL for Bambu Studio, as a download or into the folder.
- In the sandbox, `hub3d format` describes the design format and `hub3d
  design` checks a design, draws it and writes the slicer's file. A design
  builds to the same solid in the browser and in the sandbox.

## 0.86.0 - 2026-11-25

- Settings, MCP servers suggests five servers that work with the Hub and need
  no account: MDN (web documentation and browser support), Context7
  (library documentation), Microsoft Learn (C#, .NET, Windows Forms),
  DeepWiki (questions about a GitHub repository) and Hugging Face (models
  and datasets). Add puts one in; Context7 and Hugging Face take an optional
  key for higher limits.
- Paste a configuration: paste what a server's page gives - the JSON for
  Claude Desktop, Cursor or VS Code, a `claude mcp add` command, its URL or
  the npx or uvx command - and the Hub turns it into its own settings. It
  asks for the API key where the page has a placeholder, says what cannot
  run here (Docker, for one) and which servers are set up already.
- A key in a server's command line is kept in its environment, hidden in
  Settings like a header.

## 0.85.0 - 2026-11-25

- MCP servers no longer fill every request. The assistant gets two tools in
  place of all their tools: mcp_tools, which lists what the servers have and
  describes a tool with its arguments, and mcp_call, which calls one. A
  server's tools cost the same room however many it has, so MCP servers can
  stay on with a small context.
- A call through mcp_call is still that tool's call: it asks first in the
  same way, its "Always" and "Allow in this chat" are kept for the tool, and
  the chat shows the tool and its arguments.
- When a request still does not fit the model after the Hub has made it
  smaller, the error says what takes the room - the Hub's instructions,
  skills, the project's instructions, memory, tools, MCP tools, the
  conversation, in tokens - and what to do about it. Before, it was
  llama-server's "exceeds the available context size" alone.

## 0.84.0 - 2026-11-25

- A project's files folder can be a clone of a repository on the git
  server. Set it in the project's Settings, Repository, as owner/name, for
  example adminsorenlyder/SLQ-Game-Lobby, and the Hub clones it into the
  folder.
- The Hub pulls when the project opens and before each answer. It commits
  and pushes what changed after an answer, after a change in Files, or with
  the Sync button in the project's top bar.
- Each commit is titled after its chat. If the repository and the folder
  changed the same file, the folder's version goes to a branch
  slqhub/conflict-... on the server, and the folder takes the repository's
  version.
- Deleting many files waits for the Sync button. Files over 50 MB stay in
  the folder only.
- The token is the one in Settings, Assistant, Git server. It never lands in
  the folder or in git's config, and git never works in the folder itself.
- A folder that already has files links only to an empty repository (its
  files become the first commit), or to one it is a part of, file for file.
- SLQ Sync is gone: SLQSync.exe, its device tokens and the "Sync to a PC"
  tab. Clone the repository on the PC instead. Files, History keeps every
  version, as before.
- In a linked project the assistant is told about the repository, and its
  git_clone, git_fetch and git_push tools are not offered.

## 0.83.1 - 2026-11-25

- `update.sh` builds only the images whose files changed since the running
  version (and any that is missing); it names the ones it keeps. The Hub's
  image is built with every update. On 2026-11-25 Docker had lost the build
  cache, so an update that changed only the Hub and the sandbox rebuilt
  ComfyUI's and the trainer's PyTorch from scratch and filled the disk.
- The build stops when less than 6 GB of the disk is left for the Hub, before
  the running Hub runs short. The code and the images go back, and nothing
  is stopped.
- `update.sh --force` with nothing new still rebuilds every image.

## 0.83.0 - 2026-11-25

- Users on your Forgejo from the Hub. With Forgejo as the git server, add an
  admin token under Settings, Assistant, Git server (an administrator's token
  with admin: Read and write), and **Users on Forgejo** below it lists the
  accounts, adds one and blocks or allows a login.
- Add a user takes a user name, an e-mail address and a full name. The Hub
  makes the password, shows it once to copy, and keeps it nowhere; Forgejo has
  them choose their own at the first login and sends no mail.
- Administrators are not blocked from the Hub, and deleting a user is left to
  Forgejo's own Site Administration page.
- The admin token is never the assistant's: the git tools still use only the
  other token.

## 0.82.0 - 2026-11-25

- The assistant's git server can now be your own Forgejo as well as GitHub.
  Settings, Assistant, GitHub is now **Git server**: choose GitHub or Forgejo,
  give Forgejo's address as the Hub's VM reaches it (`https://git.example.com`,
  or `http://192.168.1.50:3000` on the LAN), and its token. On Forgejo the
  token needs the repository permission Read and write and user Read, for the
  repositories it may work on. Check it says whose the token is and which
  repositories it reaches.
- The tools, the push card and the answers name the server. Pull requests are
  opened with Forgejo's own API, and one that is open already is named.
- A working copy cloned from one server is not pushed to another: after a
  switch, clone the repository again from the new server.
- An http:// address works, and Settings warns that the token then goes over
  the network unencrypted.
- `GITHUB_TOKEN` in `.env` is no longer read: the token goes in Settings.

## 0.81.0 - 2026-11-25

- The assistant works on GitHub repositories. Add a GitHub token under
  Settings, Assistant, GitHub (a fine-grained token that reaches only the
  repositories it may work on, with Contents and Pull requests set to Read and
  write), and it gets three tools: `git_clone` clones a repository - a private
  one too - into the working folder, `git_fetch` gets what is new on GitHub,
  and `git_push` pushes a branch and can open a pull request for you to merge.
- It never pushes to a repository's default branch, and never forces. A push
  asks first (unless you choose Always), and the card shows the commits and the
  files changed.
- The token stays on the Hub. The Hub fetches and pushes itself, from its own
  copies of the repositories (`data/git`); the sandbox sees those copies
  read-only and never sees the token.
- The sandbox has Node.js 24. Ubuntu's Node.js 18 was too old for some code: a
  game's self-test failed on it.
- With the internet set to ask first, cloning and fetching ask for github.com.
- This update adds a layer to the Hub's image (git) and two to the sandbox's
  (Node.js 24), and fetches the official Node.js 24 image to copy it from:
  about 400 MB more on the disk.

## 0.80.6 - 2026-11-05

- The hand count now also looks at four overlapping parts of a picture. On the
  whole picture the detector found one hand of three when her arms were crossed
  and a third hand lay on her thigh. A hand found this way counts when two parts
  agree on it, so a shoulder taken for a hand by one part does not.

## 0.80.5 - 2026-11-05

- `update.sh` now checks the disk. It refuses to start with under 6 GB free for
  the Hub, and checks again after the build, before it stops anything. On
  2026-11-05 a full disk stopped the Hub: the update could still write as root,
  but the Hub could not, and neither the new version nor the old one started.

## 0.80.4 - 2026-11-05

- Check pictures now counts hands with a small hand detector as well, so a
  third hand is caught even when the chat model says there are two. More than
  two hands a person is a serious mistake, and the picture is made again. A
  picture with a mirror in it is left out of the count.
- The close look now gets every hand the detector found.
- The Hub's image grows by about 150 MB (MediaPipe, on the CPU), so this update
  takes a little longer.

## 0.80.3 - 2026-11-05

- A task's pictures now keep out what a post may not show. The chat model wrote
  "no nipples" in its prompts, and a picture model draws every word it reads.
  In a task that clause is now cut, and nipples and see-through fabric go in
  the negative prompt. FLUX.2 klein 9B base uses it; the fast klein models
  have no negative prompt, so there only the word goes.
- A persona now knows that words after "no" get drawn too, and puts what must
  not show in the negative prompt.

## 0.80.2 - 2026-11-05

- Fixed: a task's pictures kept the same pose, because the chat model copied
  its last prompt word for word, run after run. A task now writes each picture
  prompt from the start, and is told to show something new.
- A persona now says where its legs are in a picture prompt, in bed too, and a
  picture of it under a duvet asks for the shape of its legs under the duvet.
  Laura's torso rose out of a flat duvet once the prompts stopped mentioning
  her legs.
- Check pictures now also looks for a body that ends too soon, such as a torso
  rising straight out of a flat duvet.

## 0.80.1 - 2026-11-05

- Fixed: Check pictures called right hands wrong when two hands held the same
  thing, as round a phone: it added them up, picture after picture. It now
  takes one hand at a time, a grip is looked at as one crop, and "too many
  fingers" only counts with a count of six behind it.
- Fixed: a task could end without a post when every try was flagged - the
  persona offered to try again, and nobody answers in a task. A task now
  always hands in its post.
- A post now says what the check still found, so you can look for yourself.
- A chat's export now has what the check answered, word for word.

## 0.80.0 - 2026-11-05

- Fewer broken hands in a persona's pictures. A post's picture now comes out
  4:5 by itself - Laura's were square, because the chat model wrote the size
  in the prompt - and a picture of a persona, or for a task, is made at about
  2 megapixels on FLUX.2 klein: twice the pixels for the hands, and about
  twice the time.
- A persona now says what each hand does in its picture prompts, and keeps to
  simple poses where it can.
- FLUX.2 klein pictures above 1.1 megapixels keep their steps at high noise,
  where bodies are decided (the scheduler gave them far fewer than a 1024x1024
  picture).
- Check pictures (and Effort Extra) now also looks at each hand up close,
  finger by finger. Show under the picture has what it looked at.
- New: Settings → Images → Steps for FLUX.2 klein 9B base. It was always 20,
  whatever the klein steps said.
- A persona's Strength now says what is usually enough, and warns above 1.

## 0.79.1 - 2026-11-04

- Fixed: a persona task could make its picture and then hand in nothing,
  run after run ("There is no file ... in your folder"). The chat model had
  run two of its tool calls together, so the picture got a broken file name;
  the Hub now separates them, and a chat that had it no longer repeats it.

## 0.79.0 - 2026-11-04

- New: a persona's task can have LoRAs of its own - up to three, each with
  its strength (the task's form, "LoRAs on its pictures"). They go on every
  new picture the task makes, after the persona's own LoRA: a style or a
  filter for that task's posts.

## 0.78.0 - 2026-11-04

- New: a persona's "Check pictures" switch (its Who tab, What they can do).
  With it on, the chat model looks at each of its pictures before you get
  it - in a chat and in a task's post - and a picture with a serious mistake
  (an extra hand, things grown together) is made again with a new seed, as
  the Effort Extra does in other chats.
- New: the line under a picture shows its seed.

## 0.77.0 - 2026-11-04

- New: ComfyUI's log in Settings → System → Logs, next to the model server's -
  the last 400 lines, and Download for all of it. It holds everything ComfyUI
  prints (also the memory errors from below Python's own logging), each line
  with its time, and keeps the run before a crash or an update. It starts
  with this update: update.sh rebuilds ComfyUI's image.

## 0.76.3 - 2026-11-04

- Fixed: videos made from a picture could fail at the very end ("out of
  memory" in the decode), every time. The Hub now decodes such a video again
  at once in smaller pieces; only that last step runs again.

## 0.76.2 - 2026-11-04

- Instagram's Unified login asks Meta for its sign-in exactly as Meta's own
  login link does.

## 0.76.1 - 2026-11-04

- **Instagram with Unified login.** Meta no longer gives new apps "Instagram
  login" - an app made now has "Unified login" only. The Hub connects through
  it: give it the app's ID and secret and the login configuration's ID
  (Posts -> Instagram -> Meta app). Its sign-in does not run out. Apps from
  before keep working as they did.

## 0.76.0 - 2026-11-04

- **Post to Instagram when you approve.** Connect a persona's Instagram
  account on its Posts tab (once: an app of your own on Meta's developer site
  - the tab says what to do), and its posts get **Approve and post**: the
  picture, the pictures or the video go to Instagram as a post, a carousel or
  a reel, with the text as the caption. The card then says On Instagram, with
  the link. A post goes there once, also when the Hub restarts on the way.
- The Hub renews the Instagram sign-in by itself, and says when the account
  needs connecting again.
- Posts on their way to Instagram, or that did not get there, show under
  Posts to review too - with why, and Post again.
- A task's posts are asked for in Instagram's shape (4:5) and within its
  limits (2,200 characters, 30 hashtags).
- Fixed: a picture link with a strange signature gave an error page instead
  of "not found".

## 0.75.0 - 2026-11-04

- **Tasks for a persona.** Give a persona a task on its Tasks tab - "a post
  about your Monday run, with a picture of you running" - with the days and
  the time it is done. At that time the persona does it alone: looks things
  up if you let it, makes the picture or video, and writes the post in its
  own voice. Make one now tries it at once.
- **Posts to review.** Nothing is published. The posts wait on the Personas
  page under "Posts to review" and on the persona's Posts tab: change the
  text, approve it, copy it, download the picture or video, ask for another,
  or discard it.
- **Pictures of the persona itself**, in a task or in a chat: with its LoRA
  if it has one, otherwise made from its portrait - and without the persona
  when the picture is of something else (a breakfast table).

## 0.74.0 - 2026-11-03

- **Personas**, in the menu: someone to chat with instead of the assistant -
  a runner who coaches you, a home cook, a grumpy old sailor. Say who they
  are, how they talk, a few lines in their voice and how they greet you;
  choose their language and model. They answer as themselves, not as an
  assistant.
- **They remember you.** A persona keeps its own notes about you - your
  life, plans, what you agreed - and every chat with it starts from them and
  the titles of your last chats. Read and correct the notes on its Memory
  tab, or turn memory off.
- **A face and a voice.** Make portraits from how they look (with a LoRA if
  you have one) or use a picture of your own - it shows over their answers
  and in the chat list. Give them one of the speech model's voices or a clip
  of a real voice; the speaker under an answer reads it aloud, or every
  answer is read as it comes.
- A persona has only what you give it: the web and pictures are off until
  you turn them on.

## 0.73.1 - 2026-11-03

- **Videos from a picture work on the AMD card.** They came out as flat
  colours or black because ComfyUI's new "dynamic VRAM" loading breaks that
  path on this card. ComfyUI now runs without it and keeps 6 GB free for
  decoding videos. A new install sets this by itself, and the self-test warns
  when it is missing.

## 0.73.0 - 2026-11-03

- **Movies get their sound and the final cut.** Each character gets a voice:
  one of the speech model's own, or a clip of a real voice - 5-20 seconds of
  one person speaking, from a recording or a video. The narrator has a voice
  of their own too.
- **The lines are spoken** in their characters' voices, each with a play
  button on its shot. A line starts by itself just after the one before; set
  its time when it should wait. A line you edit keeps its place, and one you
  leave as it was keeps its take.
- **Each shot's sound becomes an effect** as long as the shot, and the series
  gets **theme music**: make versions, choose one, and it plays under every
  episode - quieter while someone speaks.
- **Cut it**: the film with each line at its time, speech bubbles (or
  captions) while it is heard, the theme under it and an end card with the
  title - then download it. The page says what made a cut out of date, and
  "Keep as it is" now works for lines and effects too (after a new speech
  model, say).
- The storyboard now writes sound effects only - the theme is the music.

## 0.72.0 - 2026-11-03

- **Movies**, in the menu: short films made shot by shot. A series keeps its
  look (the picture model, a style LoRA and words, portrait for reels), its
  cast (each character with their LoRA, their looks and a sheet you choose)
  and its sets (a picture of each place). An episode goes from what happens
  to a storyboard written by the chat model, to keyframes, clips and a
  silent preview of the clips joined.
- **Each stage stops for you**: approve the storyboard, choose a keyframe for
  each shot, keep each clip. Leave while it works - it goes on in the
  queue, and the page shows where it is when you come back.
- **The Hub sets each shot's LoRAs**: a shot with one character gets that
  character's LoRA and the style LoRA; a shot with several is combined from
  the set's picture and their sheets, with the style LoRA only, so faces do
  not blend.
- **A change marks only what depends on it**: a new picture description makes
  that shot's keyframe and clip "before a change", nothing else. Make it
  again, or keep it as it is. Earlier clips stay one click away.

## 0.71.0 - 2026-11-03

- **Pictures are checked before you get them, at the Effort Extra.** The
  chat's model looks at each picture it makes or changes: people and animals
  with an arm, hand or leg too many or missing, melted or merged shapes, a
  missing subject, text spelled wrong. A picture with a serious mistake is
  made again with another seed - up to 2 times by default - and you get the
  one that came out right. If none did, you get the best one, what is wrong
  with it, and suggestions for the prompt. Under the picture: what the check
  found, and "Show the try it threw away", so you can see whether it was
  right. Settings -> Assistant -> "Pictures and videos it makes (Extra)":
  more or fewer tries, check only, or off. A call with a seed is checked but
  not made again.
- **Videos are checked too**, from six frames across the clip - also for
  things that change shape between them. A video is not made again (it takes
  minutes): you are told what is wrong and how the prompt could help. "Show
  the frames it checked" shows them.

## 0.70.0 - 2026-11-03

- **LoRAs in categories.** The picture menu in a chat now lists LoRAs the
  way the Skills menu lists skills: those without a category first, then a
  folder for each category (it remembers which you opened, and says how many
  are on), and the LoRAs for other picture models in one last folder. Set a
  LoRA's category in its settings (Settings -> Models -> LoRAs) - People,
  Styles, or your own.
- **Trained LoRAs get their training's category**: People, Things or Styles
  by what it learns, or one you give it - in New training, or in the
  training's settings, where a change moves its LoRAs along. LoRAs you
  trained before are sorted in by their training when the Hub starts.

## 0.69.1 - 2026-11-02

- **FLUX.2 klein is back at 4 steps** for new pictures: 0.68.0's 8 gave no
  fewer broken bodies on this Hub's card, in twice the time. The setting
  stays (Settings -> Images -> Steps for FLUX.2 klein); FLUX.2 [klein] 9B
  base, the assistant's look at the bodies and the prompt hint stay too.

## 0.69.0 - 2026-11-02

- **Archive chats.** Point at a chat in the list and click the box beside it
  (on a phone or tablet it is always there), or Archive in the chat's ⋯ menu:
  it leaves the list without being deleted, and the note that says so has an
  Undo. **Archived**, at the top of the menu, lists them - open one to read
  it or go on with it (a new message puts it back in the list), or Unarchive
  it. The search in the list finds archived chats too, marked "archived".
- **Continue in a new chat archives the chat it continues** - the new chat
  links back to it. Chains already in the list ("Ret PL-liste fra NOTES"
  (2), (3) ...): Archived offers to archive them all at once.

## 0.68.0 - 2026-11-02

- **Fewer broken bodies from FLUX.2 klein** (an extra arm, a missing hand).
  klein's new pictures now take 8 steps instead of its own 4 - widely
  reported to give fewer of these, for about twice the time. Settings ->
  Images -> Steps for FLUX.2 klein changes it; changes to a picture keep 4.
- **FLUX.2 [klein] 9B base** (Settings -> Models -> Images, 9.6 GB, gated
  like klein 9B): the undistilled model, run as ComfyUI's own klein 9B
  text-to-image template runs it - 20 steps with CFG 5, about ten times the
  work, for fewer broken bodies and more varied pictures; a negative prompt
  works. Your klein 9B LoRAs are trained on this model and fit it. Choose it
  in a chat's picture menu.
- The assistant looks at the people in every picture it makes - arms, hands,
  legs - and says so when one is wrong, offering another seed. For klein it
  writes plainly how people stand or sit and what their hands do.

## 0.67.1 - 2026-11-02

- **3D models built in code work** (chat 255: an STL took the assistant an
  hour of guessing over two answers and came out broken - 13 edges where
  surfaces crossed). The sandbox has `hub3d` now. `hub3d recipe` shows the assistant
  manifold3d's real commands with two worked examples (they run when the
  sandbox is built, so they cannot go out of date). `hub3d.save` writes the
  STL or 3MF itself and checks it: a closed solid, its size, volume and
  parts, whether it fits the printer's bed - and refuses to write a model
  that is not closed. `hub3d.views` draws it from the front, the side and
  above for the assistant to look at before it says it is done. `hub3d
  check` and `hub3d views` do the same for any STL or 3MF, also one you
  attach (3MF files from Bambu Studio and PrusaSlicer included).
- **A link to a model on MakerWorld, Printables or Thingiverse**: the
  assistant points you to the designer's own file on that page - better
  than a remake, and its licence says what you may do with it - and offers
  to scale, split or convert it once you attach it.
- The skill maker has 3D skills use hub3d, and make things of a kind - any
  box, any vase, sizes as arguments - not the one thing of the chat they
  were made in. **A skill made before this** (such as an STL skill from
  chat 243) keeps its old instructions: delete it and make it again.
- Help has "A 3D part to measure".
- The sandbox's 3D libraries are pinned (manifold3d 3.5.4, trimesh 5.2.0,
  shapely 2.2.0), with networkx so trimesh reads 3MF files too.

## 0.67.0 - 2026-11-02

- **3D models to print from a picture** (Settings -> Models -> 3D:
  TRELLIS.2, about 8 GB). Attach a picture of a thing and ask for a 3D
  model, with how big it should be. The assistant gets an STL in
  millimetres, standing on the bed and ready for the slicer, the GLB as
  made, and a picture of it from the front, the side and above - with its
  size, whether it is closed (watertight), its volume and how many separate
  parts it has. ComfyUI makes it one closed solid first. Shape only, no
  colours.
- **Your own ComfyUI workflows** (Settings -> Models -> Workflows): upload
  the .json a site shares, ComfyUI's API format, or a picture ComfyUI saved
  with its workflow inside. The Hub reads it the way ComfyUI's own editor
  does, says what it needs - nodes this ComfyUI lacks (custom nodes are
  refused with their names: the Hub runs only ComfyUI's own), model files
  that are missing, with Download files for those the workflow links to -
  and lets you choose what the assistant may set: the picture, the prompt,
  the seed, the size, and anything else with Show all. Then ask for it in a
  chat. Only you can use them; they run through the queue like every
  picture.
- Help has a section for both.

## 0.66.0 - 2026-11-01

- **Skills that make files work better** (chats 243 and 251: a skill to make
  STL files for a 3D printer). The skill maker now has the assistant use a
  library made for the format instead of writing the file by hand, put the
  code in the skill's `scripts/` and tell the next chat the exact command to
  run - and check the result with something other than the script that
  made it (for a 3D model: closed, its size, that it fits the printer, and
  pictures of two or three sides).
- **3D models in the sandbox**: manifold3d, trimesh and shapely. Solids made
  with manifold3d come out closed (watertight), and trimesh checks them
  before they are handed over.
- **A skill gets only what belongs in it**: the assistant's notes and
  Python's cache are left out, the assistant is told what went into the
  skill and which loose files look like test output. `include` takes a file
  already in the skill without an error (chat 243 was refused five times).
- **Fix and run again is not a loop**: the assistant was stopped when it
  ran the same command three times, even when each run gave a new error
  after a fix. Now only the same step with the same results counts.
- **The troubleshooting export's queue log** shows the jobs of the chat's
  own time, and the job that held the card when it waited (chat 243's
  showed another day's jobs, not the LoRA training it waited behind).

## 0.65.0 - 2026-11-01

- **Settings -> Models in parts**: Language, Images, LoRAs, Sound, Video,
  Libraries and Sign-ins, as buttons under the tabs, so the page is no
  longer one long list. Each part has its own address
  (/settings/models/images), the part you opened last comes back, and a
  part with a download going on shows a light on its button. Help's "Open
  Settings" goes straight to the part that has what is missing.

## 0.64.0 - 2026-10-31

- **Sign-ins for downloads in Settings -> Models**: paste the Hugging Face
  token (gated models such as FLUX.2 [klein] 9B and its uncensored encoder)
  and the Civitai API key there instead of editing .env on the VM. They are
  kept on the Hub, shown masked, and used from the next download on - no
  restart. "Check it" asks Hugging Face whether it takes the token, and says
  when a fine-grained token may not read gated models.
- HF_TOKEN and CIVITAI_TOKEN in .env still work; a token saved in Settings
  is used instead. The messages about gated downloads point to Settings now.

## 0.63.0 - 2026-10-31

- **FLUX.2 [klein] 9B uncensored** (Settings -> Models -> Image models):
  klein 9B with ponpoke's uncensored text encoder, so prompts reach the
  model as they are written. It uses klein 9B's model and VAE (downloaded
  once for both) and klein 9B's LoRAs. The encoder only passes the prompt
  on: what klein never learned still needs a LoRA.
- **Train on "FLUX.2 klein 9B uncensored"**: klein 9B's base, with the
  captions read by the same uncensored encoder as its pictures. Its 16.4 GB
  file is shared with the picture model, not downloaded twice. The trainer
  is rebuilt with the update.
- Both are gated on Hugging Face (FLUX Non-Commercial licence): accept
  the licence on ponpoke's page too, with the account of HF_TOKEN.

## 0.62.0 - 2026-10-31

- **Upload models from your computer.** Settings -> Models has Upload for
  language models (a .gguf, with its vision projector) and image models (an
  SDXL checkpoint - Pony, Illustrious and the models built on them). A model
  in the Hub's list that is not downloaded has Upload beside Download, for
  its files (klein 9B without a Hugging Face token, say).
- Files go in 32 MiB pieces, so a 20 GB model also passes through
  hub.slq.dk, and a lost connection or a closed page loses little: choose the
  same file again and it goes on where it stopped. What a file is shows as
  soon as its start has arrived, so a wrong file is caught at once.
- **Train LoRAs on what you upload.** An uploaded SDXL model is listed under
  "Train on". A klein training's base model files can be uploaded instead of
  downloaded: Base model files, on the training.

## 0.61.0 - 2026-10-31

- **Train LoRAs on FLUX.2 klein 9B.** "Train on" offers klein 9B beside 4B.
  It is more than twice the size, so the trainer keeps it in 8 bit to fit
  the card, and it trains slower. The first start downloads about 35 GB. A
  copy made with Duplicate stays on 9B.
- **FLUX.2 [klein] 9B as a picture model** (Settings -> Models -> Image
  models), for new pictures and changes to a picture, with its LoRAs. A LoRA
  for klein 9B is no longer refused: 4B and 9B are two families now, because
  a LoRA works only with the size it was trained on.
- klein 9B is under the FLUX Non-Commercial licence and gated on Hugging
  Face: accept its licence there and put HF_TOKEN in the VM's .env first.
  The training page says so, and a training or download without it stops
  with the steps to take instead of "401".
- **SDXL trainings' sample pictures use the model's own quality tags and
  negative prompt**, as its pictures in a chat do - Pony's score tags above
  all. Only new trainings: one made before keeps its samples as they were.
  Pony Diffusion V6 XL is added like any SDXL model: Settings -> Models ->
  Add image model, with its Civitai link.
- A LoRA you upload for FLUX.2 klein is no longer taken for a Qwen-Image one
  when it has the model's MLP layers. Check the family of klein LoRAs you
  uploaded before (Settings -> Models -> LoRAs).

## 0.60.0 - 2026-10-31

- **Duplicate a training onto another model.** The Duplicate dialog has a
  "Train on" choice, so an SDXL training can become a FLUX.2 klein one (or
  the other way round) with its pictures and captions, without adding the
  pictures again. A klein LoRA works in new pictures and in changes to a
  picture; SDXL models only make new pictures.

## 0.59.5 - 2026-10-31

- **SDXL trainings say what their noisy samples mean.** The trainer's sample
  pictures for an SDXL training can show speckles of noise that the LoRA
  itself does not have: tried in a chat, the same step is clean. The training
  page now says so, and "Which step?" says to judge the faces and try a step
  in a chat. 0.59.4's new sampler did not remove the speckles.

## 0.59.4 - 2026-10-30

- **SDXL training's sample pictures without the speckles of noise.** They
  were made with a sampler (DDPM) that left noise in some pictures at some
  steps; the trainer's own code doubts that sampler. The samples now use
  DPM++ 2M Karras, as the Hub's own SDXL pictures do, so they show what the
  LoRA will look like in a chat. Only the samples change, not the training.

## 0.59.3 - 2026-10-30

- **SDXL LoRA training starts again.** 0.59.2's change stopped every SDXL
  training at the start ("Input type (float) and bias type (c10::BFloat16)
  should be the same") and is undone. Its reasoning was wrong: the trainer
  already reads the pictures in a precision that does not overflow. The
  speckles have another cause; rank 64 is the next suspect, so try rank 16.

## 0.59.2 - 2026-10-30

- **SDXL LoRA training: no more speckled photos.** The trainer read your
  training pictures through the SDXL VAE in half precision, which overflows,
  so the LoRA learned from broken pictures. Its photos came out speckled from
  the first checkpoint on, while "Before training" looked clean. The pictures
  are now read in full precision, and a training's old cached pictures are
  made again. Start an SDXL training over to get a clean LoRA.

## 0.59.1 - 2026-10-30

- **Changing a picture says which model did it, and why.** RealVisXL and the
  other SDXL models (and Z-Image, Chroma and ERNIE) only make new pictures
  from a description. A change to an attached or earlier picture is made by
  Qwen-Image or FLUX.2 klein, so a LoRA for the chat's model cannot be used.
  The line under the picture now says so. Ask for a new picture, without one
  attached, to use RealVisXL and its LoRA.

## 0.59.0 - 2026-10-30

- **Every picture says what made it.** Under each picture: the picture model,
  the LoRAs it used with their strength, and any LoRA that was left out and
  why (a LoRA works only with picture models of its family).
- **The picture menu decides.** The assistant can no longer pick another
  picture model or add LoRAs in its own call. It used to copy them from
  earlier pictures, so a chat set to RealVisXL could still draw with
  Qwen-Image and leave an SDXL LoRA out. Switch the model or the LoRAs in the
  menu at any time, also in the middle of a chat.
- The picture menu lists all your LoRAs. Those for another family are greyed
  out with the model they need. A LoRA that is on but does not fit the chat's
  model is struck through above the message box.

## 0.58.0 - 2026-10-30

- **Pause a LoRA training and go on later.** Stop is now a pause: the
  training keeps its checkpoints, and "Continue from step N" trains on from
  the last one (one is saved every 250 steps, so at most 249 steps are done
  again). A finished training can go on too: raise Steps and press Continue.
  "Train again" is now called "Start over" and still deletes the checkpoints.
- On a phone, the buttons at the bottom of a dialog wrap to a second line
  instead of being cut off.

## 0.57.1 - 2026-10-30

- **A clear message when the proxy refuses an upload.** Through hub.slq.dk a
  big file, such as a LoRA, could come back as Nginx Proxy Manager's raw
  "413 Request Entity Too Large" page. The Hub now says what happened and what
  to do. The proxy setup in docs/INSTALL.md (step 4) now allows 3200 MB, as a
  LoRA can be up to 3 GB; it said 600 MB.

## 0.57.0 - 2026-10-30

- **A chosen LoRA shows above the message box, with its trigger word.** A
  click on the word writes it into your message; the cross turns the LoRA off
  for the chat. The Hub still puts the trigger word in the picture's prompt by
  itself. The picture menu now shows a LoRA's trigger word next to its note.

## 0.56.0 - 2026-10-30

- **Train a LoRA on an SDXL model.** New training can now be based on one of
  your SDXL models (RealVisXL 5.0 and others added under Settings -> Models)
  instead of FLUX.2 klein 4B. SDXL trains quicker, its LoRAs are small, and
  they work with every SDXL model - best with the one they were trained on.
  The first SDXL training fetches a few small configuration files.
- Adding an image model from Hugging Face no longer repeats the repository's
  name in the suggested name ("RealVisXL V5.0", not "RealVisXL V5.0 RealVisXL
  V5.0 fp16").

## 0.55.0 - 2026-10-30

- **Slider LoRAs.** A slider LoRA moves one quality along a line - plus for
  more, minus for the opposite - and takes strengths like 4 or -3. Mark it
  in the LoRA's settings ("Slider LoRA"; a file with "slider" in its name is
  marked for you): its strength goes from -10 to 10, and the chat's slider
  follows. Plain LoRAs stay at 0-2.

## 0.54.0 - 2026-10-30

- **A strength slider for each LoRA in a chat.** Tick a LoRA in the picture
  menu and a slider shows under it (0-2); the chat keeps it, and Reset goes
  back to the LoRA's own strength (its settings). A strength named in a
  request still wins.
- **A LoRA for the wrong FLUX is caught.** A LoRA made for FLUX.2 klein 9B is
  refused with the reason - the Hub's klein is the 4B, and a LoRA works only
  with the size it was trained on. A FLUX.1 LoRA is no longer taken for a
  klein one; you say which models it is for.

## 0.53.1 - 2026-10-30

- **Trigger words: a warning when one has a real word or digits in it.**
  "waterx55" turned the watercolour sample into a lake at some steps - the
  model read "water". New training and Duplicate now say so as you type,
  and suggest letters only.
- "Which step?" explains a sample that shows something else at some steps
  (a landscape instead of the person): choose a step where all three show
  them, and the scribbles in a corner are the trigger word as a signature.

## 0.53.0 - 2026-10-30

- **Backups without the trainings' checkpoints.** A training's checkpoints,
  sample pictures and ai-toolkit's cache files are no longer in the update's
  backup - with three trainings it was 10.3 GB and kept the Hub stopped for
  ten minutes. Pictures, captions and the training settings are still backed
  up, and a rollback no longer deletes checkpoints.
- **Free space on a training.** Once you have added the LoRA you want,
  "Free ..." at the bottom of the training deletes its checkpoints (a few GB
  each); pictures, captions, sample pictures and the added LoRAs stay. The
  list shows how much each training takes.
- ai-toolkit's optimizer state (only for resuming a training, which the Hub
  does not do) is deleted when a training ends.

## 0.52.1 - 2026-10-29

- **Which pictures, by what it learns.** For a person, the training page
  now says the mix that works - about half close-ups of the face, a third
  head and shoulders, the rest full body - and what to leave out (other
  people, beauty filters, the same outfit again and again). A thing and a
  style get their own advice, and the captions advice follows the kind.
  "More tips" under the pictures opens the guide.

## 0.52.0 - 2026-10-29

- **The advice is on the training page.** "Which step?" explains how to
  choose a checkpoint by its sample pictures (too early, too late, what to do
  when it looks weaker in a chat); "Make it better" what to change for the
  next round - steps up or down, pictures, captions, rank, strength - and to
  keep the best step before training again. A "?" at Steps and Rank says
  what they do.
- **The first LoRA training runs on the card.** Without expandable
  segments (0.51.1) the memory ai-toolkit frees goes back to the card: it
  made its sample pictures and trains (about 4.4 s a step for FLUX.2 klein
  4B, a first estimate).
- The training page counted ai-toolkit's other progress bars as steps -
  "Step 35 of 35" while it cached 35 pictures, and the sample pictures'
  bars. Only the training's own steps count now.

## 0.51.1 - 2026-10-29

- **LoRA training ran out of memory at its first sample pictures** on the
  RX 7900 XTX. Measured: memory ai-toolkit gave back after its text encoder
  stayed in use on the card until the training ended. ai-toolkit now runs
  without PyTorch's "expandable segments" (set in the trainer's image), the
  likeliest cause - the next run shows whether that was it.
  `TRAINER_ALLOC_CONF` in `.env` can set PyTorch's allocator for the trainer.

## 0.51.0 - 2026-10-29

- **Duplicate a LoRA training** to try a v2: the copy gets the pictures,
  captions, steps and rank (the name counts up - "Rikke v2"), with a new
  trigger word or kind if you like - a new trigger word replaces the old one
  in every caption. The original keeps its checkpoints and sample pictures.
- Fixed: a picture removed and another added under the same name was trained
  from the old picture's cached data (ai-toolkit keys its cache by the file
  name). A removed picture's cache now goes with it.
- Fixed: a trigger word is matched as a word of its own - "lora" was found
  inside "explorative", so a caption or a picture prompt could be left
  without it.

## 0.50.1 - 2026-10-29

- **Turning the trainer on works with update.sh alone.** With
  `COMPOSE_PROFILES=training` added to `.env` and no new version to fetch,
  `update.sh` said "Already up to date" and did nothing; now it builds and
  starts a service whose profile was turned on since the last update (the
  trainer, Windows). Directly: `sudo bash update.sh compose up -d --build
  trainer`.
- An update waits for a LoRA training, also while it downloads its base
  model.

## 0.50.0 - 2026-10-29

- **Train your own LoRA - only for the admin.** Settings -> Models -> LoRAs
  -> Train a LoRA teaches FLUX.2 klein 4B a thing, a person or a style from
  your own pictures: add 15-40 pictures, let the chat model write the
  captions (or type them), choose a trigger word and start. The picture page
  shows how far it is, with the time left, and can stop it.
- **Choose by the sample pictures.** Every 250 steps it saves a checkpoint
  with three sample pictures made with the trigger word; Add as LoRA puts
  the step that looks right among your LoRAs.
- A training takes the whole card for a few hours, through the GPU queue:
  chats and pictures wait, and the GPU plate says "LoRA training". The first
  one downloads about 16 GB of model files.
- The trainer is optional: `COMPOSE_PROFILES=training` in `/srv/slq-hub/.env`
  and `update.sh` build and start it (Ostris' ai-toolkit on PyTorch for
  ROCm). Not yet run on the real card.

## 0.49.0 - 2026-10-29

- **LoRAs for the picture models - only for the admin.** Settings -> Models
  -> LoRAs adds a LoRA (a .safetensors file): which picture models it fits
  and its trigger word are read from the file when they can be, and can be
  changed, with a default strength and a note on what it is for.
- **Using one:** the picture chip under the message box turns LoRAs on for
  every picture in the chat, or ask for one by name. Its trigger word goes
  into the prompt by itself; a LoRA for another family of models is left out
  with a note.
- People's chats, their devices and apps on the model API never see or use
  a LoRA.

## 0.48.1 - 2026-10-29

- **SLQ Sync says why it was refused.** Instead of "sign in with a sync device
  token", the PC's sync app now shows which it is: no token arrived (a proxy
  may drop the Authorization header), it is not a device token, or the token
  is unknown to the Hub (removed - add the device again). The Hub's log notes
  each refusal, without the token.

## 0.48.0 - 2026-10-29

- **Import a whole set of skills at once.** A .zip with several skills side
  by side - one folder each, with its SKILL.md - brings them all in one go
  from Skills -> Import; the message names them. A single skill imports as
  before, also one with an example SKILL.md somewhere inside it.

## 0.47.0 - 2026-10-29

- **"internal" is the admin's alone.** Skills the admin puts in the category
  internal are never shown to, read by or used for anyone else - not in the
  family's skill lists, not in their chats, not even if they were shared
  before. Moving a skill into internal stops sharing it, and it stays
  private if it is moved out again. The family cannot make an internal
  category of their own.

## 0.46.0 - 2026-10-28

- **Working steps say what they did.** While the assistant works, the steps
  it has finished fold into one line that says what they did - "Wrote
  SKILL.md, read it, edited it 2x, ran 1 command (1 failed on the way)" -
  with the steps themselves one click away. The step under way stays open
  below it: the thinking as it comes, or the call that runs, headed by what
  the thought before it said it would do. The line turns red only when the
  last step failed.
- **A thought is headed by what it decided** - "Let me read the file to see
  the exact questions block." instead of "Thought for 74 words". Click it for
  the whole thought.
- **No more "0 ms".** Reading and editing a file takes no time worth showing;
  a step's time shows from one second.
- **Fewer red "old_string was not found".** An edit now finds its text when
  the model's copy has read_file's line numbers in it, tabs that came out as
  spaces, a lost indentation or a stray space - in one place only - and the
  new text gets the file's indentation. When the text really is not there,
  the model is shown the most similar lines exactly, to copy from on its next
  try. The row says "The text to change was not found in SKILL.md".
- **Windows line ends are kept.** Editing a file with CRLF line ends (as
  TwinCAT's files have) no longer turns every line end into LF.

## 0.45.1 - 2026-10-28

- **The Skills menu closes when you pick a skill.** Choosing (or taking off)
  a skill in the Skills menu by the message box closes the menu; the skill
  shows above the message box as before.

## 0.45.0 - 2026-10-28

- **Categories are folders.** In the Skills menu by the message box, on the
  Skills page and in a project's settings, a category is closed until you
  click its name; skills in no category are listed straight away, first.
  The folders you open are remembered in the browser. With a search on the
  Skills page they open by themselves.
- **"internal" comes last and opens on three quick clicks.** A category named
  internal is listed at the very bottom and opens only when its name is
  clicked three times in a row; it is closed again the next time.

## 0.44.0 - 2026-10-28

- **A skill can bring its own category.** A skill whose SKILL.md says
  `metadata:` / `category: Billeder` lands in that category when you import
  it - handy for a set of skills. Once you move it, your choice stands, also
  when you import a new version.
- **A long question card scrolls.** A skill with many questions no longer
  pushes the message box off a phone's screen: the card scrolls instead.

## 0.43.0 - 2026-10-28

- **Question cards.** When a choice is yours and there are real options, the
  assistant now asks on a card with buttons - one choice or several - and
  waits for your answer (the new `ask_user` tool, like Claude's own cards).
  You can also write your own answer on the card, or just write a message
  instead. The row then shows what you chose. It works in people's chats too.
- **Skills with fixed questions.** A skill can carry questions with their
  options - "How many elves? 0, 1, 2, 3" - in a `questions` block in its
  SKILL.md. When you choose the skill, they show as a card above the message
  box; pick the answers, add a picture, and send - no text needed. The
  answers go with the message (and show in it), stay for the next messages,
  and Change gives the card back. The format, one question a line:
  `How many elves? | 0 | 1 | *2 | 3` (`*` picks an option from the start,
  `+` in front of the question allows several). The skill maker knows it, so
  "Make a skill" can make such skills.

## 0.42.0 - 2026-10-28

- **A step says what came of it.** A finished step in an answer no longer
  shows only what it was given (`bash curl -s "https://www.linkedin.co...`).
  It shows what came of it: the last line a command printed, "Failed
  (exit 6): curl: (6) Could not resolve host ...", "Timed out", "An HTML page,
  45 KB", "Created fib.py (124 bytes, 8 lines)", "3 results - first: ...",
  the page a fetch read and its size. A failure is red. While a step runs it
  still shows its command, and the full input and result are one click
  away as before.
- **Commands say what they are for.** The assistant now gives every bash
  command a few words for you - "Run the tests", "Henter LinkedIn-profilen" -
  in the chat's language. They head the step's row, with the outcome under
  them. Pages and Windows programs it tries (web_app, windows_app) can have
  them too.

## 0.41.0 - 2026-10-28

- **Skills in categories.** As you make more skills, put each into a category
  from its ⋯ menu → Category: pick one you have or type a new one. Private and
  shared skills alike; the family sees your shared ones under your categories.
  The Skills page lists them by category - each can be folded away, and the
  pencil by a category renames it for all your skills in it at once - with a
  search over names, descriptions and categories once there are more than a
  few. The Skills button by the message box and a project's settings list
  them by category too. The Hub's own skills are under "SLQ Hub", the rest
  under "No category" until you place them.

## 0.40.0 - 2026-10-28

- **The PC gets one folder of a project, not all of it.** Before, the
  assistant's own files sat beside your TwinCAT files and SLQ Sync copied them
  to your PC (in chat 157: `src/`, `NOTES.md`, `FB_MC2_AxisControl/`). A new
  project now has two folders. The **synced folder** is yours: you name it
  when you make the project (the field is filled with the project's name, so
  you can just type e.g. `twincat`), and SLQ Sync keeps your PC's folder the
  same as it. The PC client is unchanged. **hub/** is the assistant's: its
  notes (`hub/NOTES.md`), working files and drafts, the pictures, sound and
  video it makes, your chat attachments (`hub/attachments/`) and what you
  upload in Files without picking a folder. None of it reaches the PC, and its
  history is kept like the rest. The assistant is told which folder is yours
  and where its own files go. Neither folder can be deleted or renamed in
  Files, and the synced folder keeps its name. Projects made before 0.40.0
  still sync as a whole. A chat moved into a project that has the two folders
  brings its files to `hub/`.

## 0.39.0 - 2026-10-27

- **Windows in a container on the Hub's VM (optional).** For Windows-only
  tools the Hub should use - such as a TwinCAT build server for checking PLC
  code with the real compiler. Turn it on with `COMPOSE_PROFILES=windows` in
  `.env`, then `sudo bash update.sh compose up -d windows`. It installs Windows
  10 LTSC by itself (or the version you choose) and logs its user on. You
  reach it with Remote Desktop on the VM's address. It gets the sandbox's
  firewall rules: internet yes, your LAN and the Hub's other containers no.
  The Hub reaches it at `172.31.250.30`. If `.env` has no
  `WINDOWS_PASSWORD`, update.sh writes a random one there and shows it. See
  INSTALL.md, section 12.

## 0.38.0 - 2026-10-27

- **Effort: Quick, Think or Extra.** One chip under the message box replaces
  the thinking chip, as you suggested. Quick answers straight away. Think thinks
  first, each step at most half the thinking budget. Extra thinks hardest and
  also gets the independent review. A model with thinking levels shows them in
  the same menu for Think. Settings → Assistant sets the default for plain
  chats (Quick) and for projects (Extra), instead of the two thinking switches
  and the review switch. A project can have its own in its settings. In chat
  145 the review took 12-14 minutes of each turn; now it runs only at Extra.
- **A video made in a person's chat is not lost when it fails to arrive.**
  Sanne's video disappeared because the phone did not get the file, and the Hub
  still deleted its copy. Now the phone tries three times, and the Hub keeps the
  answer's files for an hour until the phone has them. Opening the chat again
  fetches what is missing. A file the phone has but cannot play says "this
  browser cannot play it - download it" instead of "not there any more".
- **Files of up to 100 MB reach a person's device** (was 25 MB), 250 MB per
  answer. Files too big to send with every message stay on the phone, and the
  assistant is told which ones they are.

## 0.37.0 - 2026-10-27

You asked for these when the local model cannot finish on its own. Both work
in chats of projects with "Let hard tasks go to the cloud model" on, with a
cloud model set up in Settings → Cloud.

- **Continue in the cloud.** The last answer has a "Continue in the cloud"
  button. The cloud model takes the work over from there and finishes it - also
  when the local model gave an answer you are not happy with. The chat shows
  "Continued in the cloud".
- **The cloud model in the model menu.** The chat's model menu lists the cloud
  model, e.g. "claude-opus-5-5 (cloud)". Pick it, and the chat's turns run in
  the cloud from the first step: your card stays free. A turn in the cloud is
  not checked by the independent review (the review runs on your card).

## 0.36.0 - 2026-10-27

For checking TwinCAT code with a real compiler, as you asked in chat 139. Both
changes work for any MCP server, not only TwinCAT.

- **An MCP tool can get files from the chat's folder.** A server can mark an
  argument as "files in the working folder". The assistant then gives the
  paths, and the Hub sends the files along with the call. A build server on
  your TwinCAT PC gets the code without the assistant copying it into the call.
  Only files inside the chat's folder go, up to 20 MB a file and 50 MB a call.
  When the server asks first, the question lists the files.
- **The independent review can use your servers' checking tools.** A new switch
  on a server, "The independent review may use it", gives the review that
  server's tools that say they only look - a TwinCAT build, say - so it can
  compile what was made. Only for a trusted server, because the review should
  not stop and wait for you. Settings → MCP marks those tools "only looks", and
  tools that take files "gets files".
- A server whose tool list has a tool without a proper name or description no
  longer breaks Settings → MCP or the turn.

## 0.35.2 - 2026-10-27

- **The comparison comes first in the browser check's result.** In long
  turns the Hub shortens older tool results to their first lines. The
  comparison with the original came last, so it was cut away. In chat 138
  the assistant ended by saying it couldn't tell you its own figures. Now
  the figures are the first thing in the result.
- **A new attachment with a taken name is told apart.** You attached the
  new CM98 kit, but an older `cm98-reference.zip` was already in the
  project, so the new one was saved as `8ff2ac8d-cm98-reference.zip`. The
  message said to unpack `cm98-reference.zip`, and the assistant unpacked
  the old kit. Now the assistant is told that the older file has that name,
  and that a request naming it means the one just attached.

## 0.35.1 - 2026-10-26

- **A reference in the folder is used, not redone.** In chat 136 the CM98
  folder held a finished stylesheet and a page that already matched the
  original. The assistant borrowed the class names but wrote its own
  stylesheet with its own measures. Its squad screen matched 65%, against
  77% for the page it had been given. The assistant is now told to use such
  a reference as it is: link it, and copy its classes, places and values. It
  should compare its result with the reference's own result and not stop
  below it.

## 0.35.0 - 2026-10-26

- **The assistant can set its page beside the original.** In chat 135 you
  gave it three screenshots of Championship Manager 98 to copy. It made its
  own "reference" picture with image_generate, sampled single pixels, and
  rewrote game.js twice. It never compared its page with your screenshots.
  Now `web_app` takes a picture to compare with. The page opens at the
  picture's size, and the assistant gets:
  - how much of the page matches,
  - where it differs most, with the colour on each side,
  - a picture of the original and the page side by side, with the
    differences marked in red.

  It can compare one part only, like the title bar. That is useful when the
  original has a photo behind it that the page doesn't have.
- **A picture you give it is the reference.** The assistant is told:
  - never to make a reference with image_generate,
  - to measure your picture in one script (size, colours, where things are,
    text sizes),
  - to build at its size and compare until they match,
  - when the task is how it looks, to change the look and leave how it
    works alone.

## 0.34.0 - 2026-10-26

- **A project's total now includes chats moved into it.** CM98 said 2.04 kr
  while one of its chats alone said 2.72 kr. That chat had done its work
  before you moved it in, and its use stayed outside the project. A moved
  chat now takes its use along. Chats moved before this update are settled
  once when the Hub starts. Settings → Usage keeps the same totals.
- **More about each chat on a project's page.** Under each title you see:
  - its answers,
  - the models that worked, in order (e.g. "Qwen3.8 Fable (U) → Qwen3.8
    Standard" after a hand-over),
  - how long its turns took,
  - the card's energy,
  - tokens read and written,
  - whether the last turn didn't finish or failed, and what the last review
    found.
- **Docs get a folder of their own.** The assistant puts documentation and
  write-ups, such as a file format described or a report, in `docs/`.
  NOTES.md stays at the top.

## 0.33.0 - 2026-10-26

- **Files show when they changed.** Every file in the Files panel shows its
  time: the clock today, the date before that, and the full time on hover. A
  folder shows its newest change. The new clock button beside the ZIP button
  sorts the newest first. Click it again for by name. The choice is
  remembered.
- **The assistant keeps the folder in order.** A program, site or game of
  several files goes in a folder of its own, extracted data in `data/`, and
  the scripts that make it in `scripts/`. It follows the structure that is
  already there and doesn't move your own files unless you ask. Scratch and
  test files go in a hidden folder (`.hub/tmp/`) instead of between your
  files, like CM98's `test_data.js`. To tidy an existing folder, ask it to.
- **After a hand-over, the chat stays with the model that took over.** When
  Fable hands a turn over to Standard, the chat now uses Standard from then
  on, and the model chip says so at once. Before, your next message switched
  the card back to Fable: a model load first, and the work back with the
  model that got stuck. Pick another model in the chip to go back.

## 0.32.1 - 2026-10-26

- **"Change it again" now changes the picture it made, not your original.**
  In a chat outside a project, a picture the assistant made or edited was
  shown but never saved, and nothing named it. So the next "change it" went
  back to the picture you attached. Made and edited pictures are now saved
  in the chat's folder (`images/…`), shown under the answer with Open,
  Download and Add to chat, and the assistant is told to change that newest
  file.
- **Combining pictures puts the scene first.** The result keeps the
  proportions of the first picture, so the assistant is told to pass the
  picture whose scene should stay as the first one. For example, the sofa
  comes first in "put the dog from picture 2 on the sofa in picture 1".

## 0.32.0 - 2026-10-26

- **The check of the work always ends with a report.** In chat 126 the
  reviewer used all its 24 steps in 33 minutes and gave no verdict. It now
  has a time limit as well - Settings → Assistant → "Time for the check",
  15 minutes by default. Near the end (3 steps before its 24, or after 80 %
  of its time) it is told to stop checking and write its report, and its
  last step can only answer. You always get its report and verdict, with
  what it did not get to check. The review shows when it was asked to
  finish.
- **The reviewer checks the work, not the task all over again.** It is told
  not to redo the analysis: it checks the files and artifacts the turn made
  against your request, and checks claims about data with a few samples.
  NOTES.md is no longer one of the files it checks. It holds the notes, not
  the work.
- **The export shows what the reviewer did.** It lists every call and a bit
  of what each returned, under the review in the transcript.
- **A script copied with the Hub's "[shortened by …]" mark in it is not
  run.** In chat 128 such a script failed with a SyntaxError, and two file
  writes of the same copy were refused. Together that was three failures in
  a row, so the turn was handed over to Standard. The assistant is now told
  what is wrong, as it already was for files.
- **Half an emoji in a call no longer breaks the export or the live view.**

## 0.31.0 - 2026-10-26

- **The work's notes as a file: NOTES.md.** The chat's notes are written into
  NOTES.md in its folder when the chat is condensed, continued in a new chat
  or its notes corrected - so they are under Files, can be edited, and go
  with the folder. Once you or the assistant change the file, the Hub leaves
  it to you. In long work the assistant is reminded to write what it has
  found there (the answer shows it), and when the file is there it is told
  to read it first. Chat 126 went 54 steps without notes. Settings →
  Assistant turns it off.
- **Move to a project.** A chat outside a project can be moved into a new
  project or one you have, from its ⋯ menu. Its files go into the project's
  folder - nothing there is overwritten - and from its next answer on it
  works with the project's instructions, files and sync.

## 0.30.2 - 2026-10-26

- **"Pause" is respected by the review.** When you write while the assistant
  works ("kan du holde en pause?") and it answers that, its work is not
  checked and sent back to go on - the review runs when it ends the work
  itself.
- **Notes for Continue in a new chat give paths inside the folder.** Chat
  126's notes pointed at the old chat's folder and at two files that did not
  exist, and the new chat spent its first minutes looking for them and
  analysing the database files again.

## 0.30.1 - 2026-10-26

- **Settings → Tests judges the right cut-out.** "Remove a background" looked
  only at the newest picture the turn left. Qwen3.8 27B made its cut-out
  correctly and then a preview of it on a chessboard (opaque on purpose), so
  the case failed although the cut-out was right (94.8 % transparent). It now
  judges the newest picture with a transparent background at the original
  size.

## 0.30.0 - 2026-10-26

- **A limit on thinking, and Stop thinking.** One step now thinks at most
  8,000 tokens (Settings → Assistant → "Most thinking in one step"; 2,000 to
  16,000, or no limit); then it stops thinking and acts on what it has - a
  tool call to check something, or its answer. In chat 78 single steps
  thought for nine minutes. While it thinks, **Stop thinking** beside the
  thinking does the same at once, in your chats and in people's.
- **The work is checked by another model before the answer.** When a turn
  has made or changed code, pages, documents or an artifact, another model -
  by default the one a stuck turn is handed over to - checks it in a fresh
  context the way you would use it: it runs the program, opens the page or
  plays the game, and reports. With problems, the model that did the work
  goes on from the report and fixes what holds up. It shows in the answer as
  **Independent review**; Settings → Assistant turns it off or chooses who
  checks ("the model that did the work" avoids switching models). It takes
  a few minutes more, once a turn; test runs are not checked.

## 0.29.0 - 2026-10-26

- **The assistant can see and play what it makes for the browser.** A new
  tool opens a web page, a browser game or an HTML/React artifact in a
  browser in the sandbox, clicks, types and holds keys as a player would,
  and gets screenshots, what the page wrote to its console, errors with the
  file and line, and files that failed to load. In chat 79 the game was
  never opened; opened now, its data file has a broken line (an apostrophe
  in "Japhet N'Doram") that stops the team and player lists from working.
  Needs update.sh: it adds the browser to the sandbox. The self-test checks it.
- **New working rules for the assistant:** look for existing documentation
  and tools first, keep notes in a file during long work, check a result the
  way you will use it before calling it done, and say what it checked and
  what it could not check.
- **Download as ZIP.** "Download all" on the files under an answer gives
  them as one ZIP (a game's files and its data folder together), and Files
  has a button for the whole folder.
- **React artifacts work again.** Every React artifact showed a Babel error
  in the side panel instead of the app.
- The assistant can no longer write the Hub's "[shortened by N characters]"
  marks into a file - chat 79's game got one in its heading.

## 0.28.4 - 2026-10-25

- **Long thinking turns waste less time re-reading.** In chat 78 the stronger
  model read its whole conversation again at four steps in a row, about a
  minute each: the Hub trimmed a little at every step, and models like
  Qwen3.8 can only pick up from near the start after any change. Now the
  older steps' thinking - most of such a turn - is cleared in one go with
  old tool output, room is made well below the limit, and something cut once
  stays exactly as it was.
- No pointless condensing: a chat with almost nothing before the current
  turn (like a fresh continued chat) is no longer condensed.
- **Notes for Continue in a new chat** give the files with their paths and say
  which findings were checked and which are still guesses.

## 0.28.3 - 2026-10-25

- **A tidier "Working with ..." line on a phone.** The model's name and the
  figures (time, steps, tokens/s) each wrapped into two lines side by side;
  now the figures sit on their own line under the name. On a desktop they
  stay on one line. Also in people's chats.
- Less empty room between the last line of a chat and the message box on a
  phone.

## 0.28.2 - 2026-10-25

- **Live thinking reads like a terminal.** While a model thinks, its box
  follows the end: new lines appear at the bottom and nothing already on
  screen moves. It used to show the last 1500 characters from their start,
  so on a phone the words crept backwards while the newest ones were out of
  sight below the box. Scroll up in the box to read, and it stays where you
  are until you scroll back to the end. In the phone chat (/chat) too.

## 0.28.1 - 2026-10-25

- **Settings → Assistant → Video tells the truth about first-to-last videos.**
  The help under "Model for a video from a picture" named Wan 2.2 14B picture
  to video even when it was not downloaded. It now says which downloaded
  model makes a video from a first to a last picture - or that none does
  (the 5B models start from one picture only). The assistant is told the
  same, so it says so instead of trying.

## 0.28.0 - 2026-10-25

- **The same vocals, a new band - in one go.** Chat 76's second try split the
  song, remade the music and mixed the vocals back - but the assistant's own
  mix put the vocals 11 dB under the band. Now a remake can keep the song's
  own vocals itself: it splits the song, remakes only the band, lays the
  original vocals back over it at their own level, and saves the new band
  alone as well. Needs Mel-Band RoFormer vocals (Settings → Models).
- **Every remake says whether it kept the beat.** The assistant cannot hear,
  so the Hub measures it: the song's and the new version's tempo and key, and
  how many beats line up - and the assistant tells you before you listen
  when the beat was lost. On chat 76's six remakes: keep 0.6-0.85 kept the
  beat, 0.4-0.5 did not.
- **Keep is 0.6 by default** (0.5 lost the song's tempo and key in chat 76).
- update.sh rebuilds the ComfyUI image: it has a new node for the beat check.

## 0.27.1 - 2026-10-25

- **Remakes, after chat 76.** A remake plays the whole recording again, the
  voices too, and its one setting (keep) turned out to have a cliff: 0.75 and
  0.85 sounded like the original, 0.45 and 0.5 lost the rhythm. The assistant
  is now told what was measured, to try 0.6-0.7, and how to keep the voices
  exactly while only the band changes: split the song, remake the music
  alone, and lay the original vocals back on top.
- The sound tools find an attached file by its name, and the assistant is
  reminded that it cannot hear what it made: no more descriptions of guitars
  that are not there.

## 0.27.0 - 2026-10-25

- **Long chats stay sharp.** Older answers' tool output is kept short (the
  previous answer's stays whole), and in a long turn the old results are
  cleared in one go at half of the model's context, long before it runs out.
  When a chat is condensed, it now becomes structured notes - the goal,
  decisions and facts, files, what is done, open questions, what is next -
  that replace the old ones instead of piling up.
- **Notes** in a chat's ⋯ menu: read what the earlier part of the chat was
  condensed into, and correct it.
- **The assistant can look anything up in the whole chat**, also what was
  condensed or cleared, and in the chat it continues from - in people's chats
  too, where it searches the conversation their phone sent.
- **Continue in a new chat** (⋯ menu, or the hint under a long chat's last
  answer): the assistant writes notes from the chat, and a new chat starts
  from them with the same files and settings. The old chat stays as it was,
  and the new one links back to it.
- Big reads - many files, long logs, hex dumps - go to a helper that reads
  in its own context and reports back.
- **Delete files** for downloaded built-in models under Settings → Models:
  the disk space back, and Download fetches them again. Files another
  downloaded model uses stay.
- Security: links that code in the sandbox could plant in the workspace are
  no longer followed by the Hub (they could have let a cleanup delete the
  Hub's own data, or a chat read its settings).

## 0.26.0 - 2026-10-25

- **Updates wait until nobody uses the Hub.** `sudo bash update.sh` can be
  started at any time: it builds the new version while the Hub runs, then
  waits until the Hub has had nothing to do for a minute - no chat answering
  or waiting for an answer, no person's chat, picture, video, test run,
  library or download - before it stops it for the backup. The waiting and
  installing run on their own, and the window shows them: Ctrl+C or closing
  it does not stop the update, and never in the middle of a backup or a
  start. `sudo bash update.sh cancel` stops an update that still builds or
  waits (nothing has been stopped then), `--now` skips the wait, and an
  update that was cut off (the VM reset, say) is put right by the next
  `update.sh`. The update to 0.26.0 itself can only watch the card's load:
  the running 0.25.0 cannot say what it does.
- **Long chats no longer run out of room unnoticed.** The Hub estimated a
  request's size from its characters, and text such as hex dumps costs far
  more tokens than that: chat 74 was at 62,286 tokens where the Hub counted
  45,004, so it was never condensed and stopped with "request exceeds the
  available context size". Every step now measures the real count and
  condenses or shortens in time, and a request the model server still finds
  too long is shortened and sent again.
- **Context per chat** in Settings → Models → Settings, beside the context.
  Raising the context gave a chat no more room before: it kept the model
  card's 65,536. The dialog says what one chat may use now and what the model
  was trained for; whether a bigger context fits on the card shows when the
  model loads.
- Cancelling a download no longer leaves the other models' downloads waiting
  for ever, and a cancelled model can be downloaded again right away.
- The troubleshooting export's `context.json` has the measured token ratio.

## 0.25.0 - 2026-10-25

- **Faster video: Wan 2.2 5B Turbo.** A new video model under Settings →
  Models → Video models: the 5B in 4 steps instead of 20, without the second
  pass each step needed - a tenth of the work for the same 5-second 720p clip,
  which took about a quarter of an hour. Beside Wan 2.2 5B it is a 332 MB
  download (it uses the 5B's files). Once downloaded it is the default for
  video from a description and from a picture; ask for "the best quality" to
  have one clip made with the 5B's 20 steps, or choose Wan 2.2 5B under
  Settings → Assistant → Video. The Turbo is licensed for non-commercial use.

## 0.24.1 - 2026-10-25

- **The queue's times count up.** The GPU queue showed each job's running or
  waiting time as it was at the queue's last change - a turn that had worked
  for minutes said "running 0 ms". The times now count on while it is open.

## 0.24.0 - 2026-10-25

- **What it costs.** Under each answer: the energy the card used for it and
  what that cost, at 3.00 kr per kWh. A chat's ⋯ menu adds its answers up, and
  a project's page shows its total and each chat's cost. The energy is the
  graphics card's own power reading while it works for you, shared between the
  jobs on it at the time.
- **Settings → Usage**: for today, this month or all time, what you, each
  person, each app key and the tests used - answers, tokens read and written,
  time on the card, energy and cost - plus what the card drew while idle, and
  what the card draws right now. The electricity price is set here, and so is
  what the rest of the PC draws while the card works, if you know it (0
  counts the card only). Usage is kept per day, so a limit for a person can be
  added later.
- The help's "The Hub" section tells where to find the costs.

## 0.23.0 - 2026-10-25

- **Make your own skills.** Attach your material - PDF, Word, Excel,
  PowerPoint - and say what the skill should do: the assistant reads it all,
  writes the skill in the format Claude uses, tries it and shows a card with
  **Add skill**. Start one from the Skills button by the message box (Make a
  skill), the Skills page (New skill) or the help's examples. Excel files are
  read sheet by sheet, values and formulas, and PowerPoint files slide by
  slide, also in chats that run no code.
- **A Skills page** in the sidebar, by Projects: your skills, the ones the
  family shares and the Hub's own. Share a skill with the family or keep it
  to yourself, improve it with the assistant, edit its SKILL.md, download it
  as a .zip for Claude, import one from Claude (.zip, .skill or SKILL.md), or
  delete it. Everyone the owner added has their own skills too. Settings →
  Skills is gone; its address opens the new page.
- **You choose the skills for each chat.** The Skills button lists them, or
  type / and a skill's name in the message. The chosen ones show above the
  message and the assistant follows them; a project's settings can choose
  skills for all its chats. Before, the skills switched on in Settings were
  offered in every chat for the assistant to pick from.
- The help's "Memory and skills" section tells how to make, use and share
  skills.

## 0.22.3 - 2026-10-25

- **The video model you set is the one used.** The assistant now keeps to
  Settings → Assistant → Video unless you ask for a model by name, as it
  already did for pictures. In the second test run it chose the 14B pair for
  a picture on its own, and that job stalled for minutes.

## 0.22.2 - 2026-10-25

- **Edits and cut-outs at the original's size.** A picture you edit or cut
  out came back at the model's working size, about one megapixel - the test
  runs' 768×512 ball came back at 1248×832, and the assistant said it was the
  same size. It now comes back at the original's size (up to 2048×2048;
  a cut-out keeps clean edges), and the assistant is told the size.
- **A video job is followed to the end.** In the second test run the
  connection to ComfyUI closed during a 14B video, and the Hub gave the job
  up and stopped it. The Hub now keeps asking ComfyUI about the job instead,
  and if ComfyUI restarted and lost it, that is said at once rather than
  after five minutes.
- **Tests judge the result, not the way to it.** The second run's model
  turned the ball blue with its own code - exactly right - and failed because
  it did not use the edit tool; the edit and the cut-out now judge the picture
  the answer left, however it was made. Also: the invitation is checked up to
  its "Venlig hilsen" and signature, with anything after it as a check of its
  own; the poster's two lines are read whole (two right posters failed on a
  letter Tesseract dropped); the converter's formula is found when written
  `(c * 9) / 5`; and a video that jumps between flat colours fails a new
  check, "it moves smoothly".

## 0.22.1 - 2026-10-25

- **Video that ran out of memory at the very end.** In the first test run on
  the card, Wan 2.2 5B's 5-second 720p clip sampled for about 11 minutes and
  then ran out of memory turning the result into frames - four times. Video
  is now decoded in tiles (512 px, the whole clip at once in time), which
  needs a fraction of the memory.
- **The card after a failed job.** ComfyUI then stopped answering while it
  held the card, and no chat model could load after it: the last seven test
  cases failed in seconds. Before a chat model loads, the Hub now makes sure
  the card is empty - ComfyUI is told to stop its work, drop its queue and
  free the card - and a model that did not fit is loaded once more after
  that. A job the Hub gives up on is cancelled in ComfyUI, and a ComfyUI that
  is slow to answer while a job runs is waited for instead of failed.
- **No hand-over for a failure of the card.** Three failed picture, sound or
  video calls in a row no longer hand the turn to the stronger model, which
  would meet the same card; running out of memory tells the assistant not to
  repeat the call but to ask for less, or say so.
- **Tests.** The video cases run last, so a failure there cannot cost the
  others their run. The Danish invitation is checked for a wrong weekday
  (Qwen3.6 called Friday 20 November a Thursday). A passed "was made" check
  names the file instead of what a failure would say, and a word Tesseract
  read on the poster says how it was read.

## 0.22.0 - 2026-10-25

- **Not finished, and Continue.** An answer that reached the most steps one
  turn may take (Settings → Assistant, 60 by default), or that you stopped,
  now says so: "Not finished" in an amber bar in its files card - the files
  stay listed as "files so far", since they may be whole or half-written -
  or on its own when it made no files. **Continue** under the last answer
  goes on from there: the assistant is told why it stopped and to check what
  it has made instead of starting over, and the chat shows a small
  "Continued" mark rather than a message from you. The same in people's
  chats. In chat 21 the card showed the game's file as if it were done.

## 0.21.0 - 2026-10-25

- **Tests.** Settings → Tests gives the assistant 24 hard tasks in every
  area, each run as a real chat on your Hub - the same models, queue, tools
  and sandbox as your own chats, at a lower priority so your chats go first:
  a logic puzzle, a word problem, JSON from an e-mail, Danish under strict
  rules, a year of sales figures in Danish number format, a fact a manual
  changes on a later page, a needle in a server log, a Word report, a budget
  with formulas, a poster with text, a picture to edit, one to cut out, a
  sign to read, Danish speech, music, a sound effect, two videos, a Python
  module, four bugs to find, a C# program, an interactive page, research on
  the web and a task in several steps. Choose the chat model, thinking and
  the tests; tests whose model is not downloaded say what they need.
- Each answer is checked where a machine can: the answer's numbers and
  wording, the tools it used, and - in the sandbox - what it made: the chart,
  the Word and Excel files, the pictures' colours and transparency, the
  poster's text, the sound's length and loudness, the video's motion, and
  hidden tests run on its code. A result shows passed, in part or failed,
  with every check, where the time went and what to look at yourself.
  **Export** makes a ZIP with an overview, every answer and file, and each
  test chat's troubleshooting export - send it to Claude for a closer look.
  The test chats are not in the chat list; open them from the results. A run
  is kept until you delete it, with its chats and files.
- **A file written in parts is not replaced by mistake.** In chat 21 the
  model twice sent the next part of the game without adding it to the end,
  replaced the whole file with it, and spent 12 of its 60 steps building it
  again. That call is now refused with an explanation, unless the model says
  it wants to start over.

## 0.20.2 - 2026-10-25

- **Remakes stay closer to the original.** Chat 24's live remake of "Breakfast
  at Tiffany's" came back in another key and tempo - a new song. Now a remake
  without a style clip keeps the song's own sound (the model hears 10 s of
  its start, middle and end) and starts from the recording itself by default
  (keep 0.5; ask for more or less of the original). The result says how well
  the song's melody codes were read, and warns when they were not.
- **The same recording, only live.** Ask to keep the exact recording but make
  it sound live, and the assistant adds a big hall and a cheering crowd with
  effects - the recording itself stays as it is. In Help under Sound and
  music.

## 0.20.1 - 2026-10-25

- **Easier to see which help section you are in.** The sections are now
  buttons that wrap onto several lines - all of them show on a phone - and
  the chosen one is filled; its name heads the section below.
- Tabs in Settings and on a project page show the chosen tab more clearly (a
  tinted tab with a thicker line), no longer have a scrollbar lying over it on
  a phone, and scroll to it when it starts off the edge of the screen.

## 0.20.0 - 2026-10-25

- **Help.** A new page - Help in the sidebar, or "What you can ask for" on a
  new chat - with everything you can ask the assistant for, in sections:
  Chat, Documents and files, Images, Sound and music, Video, Code and
  programs, Memory and skills, and The Hub. Each part has examples: **Try**
  puts one in a new chat for you to change and send, and Copy copies it.
  Search finds anything on the page ("karaoke", "PDF", "video").
- It shows what works on your Hub right now: a part whose model is not
  downloaded says which one it needs and where to get it (Open Settings), and
  its examples wait until it is there. People you have added get the same
  help in their chats, with what applies to them.

## 0.19.0 - 2026-10-24

- **Video.** Ask for a video in any chat: from a description ("a red fox runs
  through fresh snow at dawn, low tracking shot"), from a picture you attach
  or one the assistant just made ("make this picture move - the camera slowly
  pushes in"), or from a first to a last picture. It is saved as an MP4 in the
  chat's folder (in a project under `video/`) and plays under the answer.
  Clips are 5 s by default (up to 10), without sound - the assistant can put
  music or sound effects under them with ffmpeg. It takes minutes on the card.
- Three models under Settings → Models → Video models, none downloaded by
  default: **Wan 2.2 5B** (description and picture, 720p, 24 fps; 16.9 GB)
  and the larger **Wan 2.2 14B** pair - one for pictures (and first-to-last
  pictures), one for descriptions (480p by default, 16 fps; 35.4 GB each,
  6.5 GB of it shared). The 14B models run fast with 4-step LoRAs, or at full
  quality when asked. Settings → Assistant → Video chooses which model is
  used for a description and for a picture.
- **Add from Hugging Face** now says when a search matches a model in the
  Hub's own list, such as Seed-VC or Wan, and where to download it - that
  dialog adds chat models (GGUF files) only.

## 0.18.0 - 2026-10-24

- **Another voice on a recording.** Attach a song or a recording and a 5-30 s
  clip of a voice, and the assistant makes it sound as if that person sang or
  spoke it (`voice_convert`, Seed-VC): the words, timing and melody stay. In
  a song the vocals are separated from the music, converted and mixed back;
  a clip cut from another song works as the voice. The melody moves by whole
  octaves to fit the voice (a man's song in a woman's voice goes up an octave
  and stays in key), or by the semitones you ask for.
- **Re-make a song in another sound.** `music_remake` re-performs a song with
  its melody, rhythm and structure - in a style you describe and/or the sound
  of a clip from another song: a live recording's audience, room, reverb and
  feel. Give the lyrics to keep the words; `keep` stays closer to the
  original recording.
- **Songs that take on a clip's sound.** `music_generate` takes a reference
  clip - a singer, another song's sound. It steers the sound; for a song in a
  particular person's voice, make the song and then convert its singing.
- **Stems.** `audio_separate` gives a song's vocals and its accompaniment
  (karaoke, remixes, an a cappella).
- Two new models under Settings → Models → Sound, music and speech: Mel-Band
  RoFormer vocals and Seed-VC (not downloaded by default). The ComfyUI image
  gets the Hub's own nodes for this, so the update rebuilds it (a few minutes
  longer than usual).

## 0.17.0 - 2026-10-24

- **Models in your own order.** Settings → Models has arrows on each language
  and picture model: move them up or down, and the chat's model menu (and
  the picture menu, people's chats and the phone page) lists them in that
  order. A model added later goes last.

## 0.16.2 - 2026-10-24

- **A tool call cut off at the end of the context no longer breaks the chat.**
  In chat 21 the assistant wrote a whole game into one file; after 13
  minutes the context was full in the middle of it, and the next step failed
  with "Failed to parse tool call arguments as JSON" - as every later message
  in that chat would have. Now the assistant is told the call was cut off,
  where and why, and a file it was writing keeps what was written, so it adds
  the rest instead of starting over. A broken tool call never goes back to the
  model server, so chat 21 itself can go on.
- `write_file` can append, and the assistant is told to write long files in
  parts.

## 0.16.1 - 2026-10-24

- **Typing into Windows programs is exact.** In 0.16.0 `windows_app` typed
  through the X server, and under Wine that lost the first key, turned Æ Ø Å
  (every Latin-1 letter) into "�", put "�" for every letter into WPF, and gave
  a busy program the wrong letters. Now a small Windows helper in the sandbox
  (HubKeys) types each text with SendInput, as Windows' on-screen keyboard
  does: Danish letters, accents, other scripts and emoji arrive as typed,
  however busy the program is, and a text typed after a click waits until the
  program has taken the click. `\n` in a text is Return, `\t` Tab.
- The self-test's "windows programs" line also types "Søren: ÆØÅ æøå" into its
  program, and passes only if exactly that arrives.
- The sandbox image builds HubKeys with its Wine prefix (seconds, nothing to
  download).

## 0.16.0 - 2026-10-24

- **The assistant sees Windows programs.** A Windows Forms or WPF program it
  builds runs under Wine on a virtual screen in the sandbox (`windows_app`):
  it gets screenshots when the window is up and after the steps it gives -
  clicks (by position, or by the text on the screen: "OK", "Start"), typing,
  keys, dragging a slider, scrolling - so it can check what a form looks like
  and that its buttons, lists, menus and dialogs work before it hands the
  program over. The screenshots show in the tool's row. Wine is close to
  Windows, not the same: try the program on a PC too. Owner's chats only.
- **Windows projects build offline.** The Windows packs are in the sandbox
  image now, so Windows Forms and WPF projects build without NuGet, and the
  program is handed over as a folder with its .exe (`dotnet publish -p:DefaultAppHostRuntimeIdentifier=win-x64`)
  for a PC with the .NET 10 Desktop Runtime.
- **Allow in this chat.** In your own chats, a question - a search, a site,
  code online, an MCP tool - also offers **Allow in this chat**: the same kind
  of call goes ahead without asking for the rest of the chat (its subagents
  too), and the chat's ⋯ menu lists what was allowed there, each with Take
  back. It ends with the chat.
- **A question no longer holds the card.** While the chat waits for your
  answer, pictures, music and other chats can use the GPU; after the answer
  the chat waits its turn if it must (it says so), then goes on.
- **Artifacts load nothing from the web while asking first.** Web pages and
  apps the assistant makes (HTML, React, SVG, diagrams) may use only their own
  code and the Hub's own libraries then - no pictures, scripts, fonts or
  connections from other sites, no pop-ups, and their frame cannot navigate
  away (reload the page after switching to Ask first). Allowed, as before.
- **Add from Hugging Face**: a repository with each quantisation twice (with
  and without MTP, like JonathanColetti's Qwen3.8 27B Uncensored) showed both
  with the same name - now `Q5_K_M` and `noMTP-Q5_K_M`; a vision file not
  named mmproj (`...-vision-f16.gguf`) is offered as vision instead of as a
  0.9 GB model; MTP heads and draft models are left out; and a parameter
  count that describes such a small file (HauhauCS's "1.9B") is not shown.
- **The updater finishes with its new version.** When an update changes the
  updater itself, the new one does the rest of the update (build, backup,
  start, firewall), so a new step works in the update that brings it - from
  the next update on (this one still runs 0.15.1's updater).
- The self-test has a new line, "windows programs": a small Windows Forms
  program built offline and run under Wine, its button found and clicked.
- The sandbox gets an init process, which collects what commands leave
  behind (Wine's background processes after each run).
- The UI's page is never served from the browser's cache (a new version, and
  the internet setting, apply at the next load).
- The sandbox image grows by about 1 GB (Wine, the Windows .NET runtime and
  packs); the update downloads about 320 MB more while building it.

## 0.15.1 - 2026-10-24

- **C# in the sandbox.** The assistant can write, build and run C# with the
  .NET 10 SDK: console programs, libraries, ASP.NET, tests.
- **Windows Forms and WPF** build in the sandbox but cannot run there
  (Windows only, no screen). The assistant builds them to catch errors and
  hands you the program as one .exe (`publish/` in the chat's or project's
  folder, in the files card): small, for a PC with the .NET 10 Desktop
  Runtime - or, if you ask, self-contained (about 150 MB). It writes the
  forms in code; there is no designer here.
- Build output (`bin/`, `obj/`) stays out of the folder - in `.hub/dotnet` -
  so a build is not synced to your PC and does not mix with Visual Studio's.
  Nothing of a build keeps running in the sandbox afterwards.
- With the internet asking first, a build that needs NuGet packages asks the
  first time (a Windows program always does); after that it builds offline.
- The self-test's sandbox line shows the .NET version.
- Update backups leave out the sandbox's NuGet packages and .NET build
  output, which come back by themselves.
- The sandbox image grows by about 600 MB.

## 0.15.0 - 2026-10-24

- **The internet can ask first.** Settings → Assistant → Web → **Internet
  for the assistant**: Allowed (as before) or **Ask first**. Asking first,
  the chat stops at the step and asks - like Claude does - with what it
  wants: the search, the page or the command. **Allow once**, **Always**
  (per kind: "Always allow web search", "Always allow www.dr.dk" per site,
  "Always allow internet for code"), or **Deny**, which the assistant hears
  and works around (a no is not a reason to hand the turn to a stronger
  model). A subagent's question shows inside its row.
- Asking first, code runs **without the network** (no connections, no DNS)
  unless the assistant says a command needs it (`pip install`, `git clone`),
  which asks. Allowed once, whatever the command leaves running is stopped
  with it. Where the sandbox cannot keep code offline, every command asks.
  The self-test has a new line for it: "offline code".
- A page that redirects to another site is not followed without asking, and
  pictures from the web in answers show as links instead of loading by
  themselves (a picture's address can carry data out).
- What you always allow is listed under **Always allowed online** in the Web
  section; **Ask again** takes it back.
- People are asked in their own chats, once each time (no "always": their
  chats leave nothing on the Hub, and your answers are yours).
- **web_fetch cannot be steered into the LAN.** It already refused local
  addresses, but looked the name up twice: a name server could answer with a
  public address for the check and a local one for the connection (DNS
  rebinding). Now it connects to the address it checked, every redirect too.
  Pictures that apps send by address are refused on the home network's
  addresses too, not only the private ranges (30.11.0.x is public address
  space).
- **The model containers have no way out.** llm, comfyui and speech now sit
  on their own network, and the VM's firewall stops them from connecting to
  the internet, the LAN or the VM itself. They need nothing outside - the Hub
  downloads the models - so a model file, a ComfyUI node or a library in them
  cannot phone home. **Once, after this update:** `sudo bash
  /opt/slq-hub/update.sh firewall` (the update runs the old updater, which
  does not know the new rules). From the next update on, the updater keeps
  the firewall current by itself.
- `update.sh status` and `update.sh firewall` (and every update from now on)
  try each model container's way out and say "no way out" - or which one
  still reaches the internet.
- Fixed: when a person's chat was handed over to the stronger model, that
  model got your system prompt - your name and the list of your memory files
  with their first lines - instead of hers.
- Fixed: the picture text tool (OCR) put file names into its command with
  the wrong quoting; a name with `$(...)` in it would have run as a command.

## 0.14.0 - 2026-10-24

- **Rename models.** Settings → Models → Rename gives a chat model or a
  picture model your own name. It shows everywhere a name is read: the
  composer, under each answer, the picture menu, hand-over notices, tool
  results, Settings, the queue, people's chats and the phone page. "Use
  Qwen3.8 27B" (its own name) goes back. Apps are not affected: they keep
  using the model's id (`qwen3.8-27b`). Two models cannot share a name.
- The model itself is told both names ("You run as Store hjerne (Qwen3.8
  27B)"), so it still knows what it is.
- A picture's result names the model by its shown name instead of its id.
- An added picture model is renamed from the list now, like the others,
  instead of in its Settings.

## 0.13.6 - 2026-10-24

- **An open page notices an update.** A page keeps running the version it
  loaded until it is reloaded, and a phone's tab can stay open for days -
  the missing player under the jingle on Søren's phone was most likely a tab
  from before the files card (0.12.0). Every answer from the Hub to the page
  now carries its version; when it changes, the page says "SLQ Hub was
  updated to … - Reload". It also checks when the page comes back into view.
- **A lost connection no longer loses the answer.** When a phone lost its
  network or slept as a turn ended, the chat stayed as it was before the
  turn until a reload. Now the page keeps what came in and fetches the
  finished turn when the connection is back. If the stream breaks while the
  turn still works, the page picks it up again.
- The design text no longer lists the speech speed under Settings.

## 0.13.5 - 2026-10-24

- **Music in one piece.** In the first real music chat the assistant made a
  "guitar solo" with the sound-effect model and a band with the music model,
  then mixed them - two pieces with their own key, tempo and beat, which
  cannot fit together. It now knows that one music call makes the whole
  arrangement, with the solo described in its prompt. Speech or an effect
  over music still works, and the assistant now has an ffmpeg command for
  that mix that works (Ornith needed three tries and a hand-over).
- When it mixes, it keeps the parts, so the mix can be changed without
  making them again.
- Pictures and sound files no longer carry ComfyUI's prompt and workflow
  inside (an MP3 had the whole graph as a tag, and ffmpeg copied it into
  the mix).
- ffmpeg and ffprobe in the sandbox leave out their banner: 2 KB of build
  flags on every call, in front of the actual error.
- The troubleshooting export now includes the files the chat's turns made
  or changed - a song, a mix, a script - as they are in the folder now,
  within the 60 MB.

## 0.13.4 - 2026-10-24

- **Full-quality speech only.** In the second listening test Røst v3 Turbo
  said wrong words with 8-bit weights even when only its MLP layers were in
  8 bits. Speed is worth nothing if the words are wrong, so the **Speech
  speed** setting is gone: every voice model runs with its full weights and
  its own decoder. A saved speed setting is simply dropped.
- **Røst v3 Turbo first for Danish.** It sounded best in the listening test
  and is the quicker one (about 4 seconds of work per second of speech on the
  VM, Røst v3 about 6). With both downloaded and no choice made in Settings →
  Assistant → Sound, Danish goes to Røst v3 Turbo; Røst v3 is still there to
  choose.
- Chatterbox Multilingual V3 is for the other languages: its Danish keeps an
  English accent, which is how the model speaks, not a setting.
- `selftest --speech` speaks one sample per voice model again, and Settings
  lists those.

## 0.13.3 - 2026-10-23

- **After the first listening test.** Røst v3 Turbo at Best sounded best (and
  is 1.5 times faster than Røst v3); every Chatterbox sample sounded like an
  English speaker trying Danish; with every layer in 8 bits Røst v3 Turbo
  skipped a word and Røst v3 slurred its first word. So:
  - **Faster** now puts only the MLP layers in 8 bits. The attention layers,
    which keep the speech in step with the text, stay full - to be heard.
  - **Fastest** is every layer in 8 bits (and Turbo's decoder for Røst v3 and
    Chatterbox), and Settings says what the test heard.
  - The texts no longer say Røst v3 sounds best or that Turbo is three times
    faster, and they say Chatterbox's Danish has an English accent (Danish
    goes to Røst).
- Speech that would clip is turned down as a whole before it is encoded.

## 0.13.2 - 2026-10-23

- **Listen to the speech samples in Settings.** Settings → Assistant → Sound
  now plays the last speech self-test's samples - the same sentence and seed
  with each voice model in each speed setting - with what each cost. No more
  copying files off the VM.
- **Speech speed, reordered by what the VM measured.** On the Ryzen 9 5950X
  the token part is two thirds of the time, and 8-bit weights make it 2.3-2.5
  times faster (Røst v3 Turbo then makes its tokens faster than real time);
  Turbo's decoder only shortens the remaining third. So **Faster** is now
  8-bit weights with each model's own decoder, and **Fastest** adds Turbo's
  decoder for Røst v3 and Chatterbox. One sentence on the VM: Røst v3 5.75
  seconds of work per second of speech at Best, 2.28 at Fastest; Røst v3
  Turbo 3.75 and 1.82.
- The 8-bit weights get a scale per output channel: as fast, and closer to the
  full weights.
- Chatterbox stops by itself again with Resemble's repetition penalty (79
  tokens in both full-weight runs); it ran to its limit once with 8-bit
  weights, which the self-test warns about.

## 0.13.1 - 2026-10-23

- **Faster speech, your choice.** The first self-test on the VM measured Røst
  v3 at about six times slower than real time (3.4 s of speech in 20 s).
  Settings → Assistant → Sound → **Speech speed**:
  - **Best**: as before.
  - **Faster**: Røst v3 and Chatterbox use Turbo's two-step decoder (it comes
    with Røst v3 Turbo) - the part that turns speech tokens into sound, a
    quarter of the work.
  - **Fastest**: also 8-bit weights for the token part, every voice model.

  `selftest --speech` now speaks the same sentence in every setting, shows
  where the time goes (the tokens and the decoder), times the token part on
  half the threads too, and saves each sample in `/srv/slq-hub/data/selftest/`
  so you can listen before you choose.
- Chatterbox Multilingual V3 uses Resemble's own repetition penalty (1.2, not
  Røst's 2.0): in the self-test it most likely talked on to its length limit.
  When a piece runs to the limit, the result and the self-test now say so.
- Like upstream, the Røst v3 and Chatterbox output no longer ends in the last
  token's 40 ms of noise.
- Settings → System shows the speech service's CPU.

## 0.13.0 - 2026-10-23

- **Speech, music and sound effects.** The assistant makes sound itself: an
  announcement read aloud, a song with your lyrics, a horn or a crowd. Each is
  an audio file in the chat's folder, played in the card under the answer.
  Download the models under Settings → Models → Sound, music and speech:
  - **Speech** runs on the server's CPU in a new container, so the chat model
    stays on the card and a sentence costs seconds instead of a model swap.
    Røst v3 speaks Danish - the CoRal project's voices Mic and Nic, or any
    voice from a 10-20 s clip you give it; Røst v3 Turbo is about three times
    faster; Chatterbox Multilingual V3 speaks 23 languages and can sound
    livelier.
  - **Songs**: ACE-Step 1.5 (XL Turbo, or the lighter Turbo) sings your
    lyrics, or plays an instrumental, up to five minutes.
  - **Sound effects**: Stable Audio 3 Medium - effects, ambience, loops and
    instrumental pieces.

  Settings → Assistant → Sound chooses the model for each, and `selftest
  --speech` speaks a sentence with each voice model and says how fast. In a
  person's chat ComfyUI keeps no copy of the sound and the speech service
  keeps nothing of her voice. From chat 12, where an announcement had to go
  through a cloud voice (edge-tts) in bash.
- Settings → System and `update.sh status` show the speech service.
- An update makes the folders the services mount when a new version adds
  one.
- Fixed: for the first five minutes after the VM started, people's chats
  could get no code (the Landlock check was skipped while the clock since boot
  read under five minutes).

## 0.12.0 - 2026-10-23

- **The files an answer made, in a card under it.** Whatever the assistant
  made or changed in the working folder - with a tool or a command such as
  ffmpeg - is listed under its answer: name, folder, size, new or changed.
  Sounds and videos play right in the card, and pictures show. Open shows the
  file in the side panel (a PDF opens in the browser's viewer), Download
  saves it, and Add to chat puts it in your next message. People get the same
  card, read from their device. From chat 12, where an MP3 was only "in this
  chat's folder".
- The Files panel plays sound and video and shows PDFs.
- The model is told about the card: it names the file instead of pasting it,
  and removes scratch files it does not mean to hand over.

## 0.11.2 - 2026-10-23

- **Long chats keep their place on the card.** llama-server is started with
  `--no-cache-idle-slots`. By default it moves every idle conversation into
  its RAM cache, and clears it from the card, whenever another request
  starts. A conversation too big for that cache (4 GB for Qwen3.8 27B,
  reached at about 20K tokens) was simply dropped. In chat 11 the new chat's
  title, made on the other slot, threw away a 30K-token conversation, so its
  next message would have read it all again: about half a minute. Idle
  conversations now stay on the card until the room is needed. A model's own
  extra flags can still say `--cache-idle-slots`.

## 0.11.1 - 2026-10-23

- **The assistant knows the time of day.** Each of your messages reaches the
  model with the local time it was sent (`[Fri 23 Oct 2026 06:57]`). It goes
  in the message, not the system prompt, so the cached prompt still works
  from turn to turn. From chat 10: asked about electricity prices "for the
  next 24 hours" at 06:57, the model only knew the date and had to read the
  time off a web page.
- The short notes between tool calls are in your language too (chat 10 had
  one in English).

## 0.11.0 - 2026-10-23

- **People: others in the household get the Hub's chat with their own
  login.** Settings -> People -> Add a person: their name (what the assistant
  calls them), a user name and a password, where the login works - at home
  (the LAN and WireGuard) or at home and away (also through hub.slq.dk) -
  and whether they may run code. New password, Sign out everywhere and Remove
  are in the list.
- **The same chat as yours**: the model, the picture model, thinking levels
  (Think hard with Qwen3.8), web search, pictures made and edited by asking
  for them, attachments and photos, artifacts in the side panel, the files
  the assistant makes, subagents, and the skills you have switched on
  (read-only). No Settings, libraries, projects, memory, MCP servers or
  cloud, and their sign-in does not open the model API (apps use keys).
  They can change their own password.
- **Their chats live on their own device.** Chats, pictures, files and
  artifacts are kept in the browser (IndexedDB). Each message takes the chat
  and its files to the Hub, which answers in a temporary folder; once the
  device has the answer, the Hub deletes the folder, the run and the
  pictures, and ComfyUI keeps no copy either. Chats do not sync between
  devices: Export all chats and Import chats (the account menu) move them in
  one file. Clearing the browser's data deletes them.
- **Code for people, confined.** With "May run code" on, bash runs only in
  the answer's temporary folder (Linux Landlock): it cannot see your files,
  other chats, `/tmp` or `/dev/shm`, connects only to web ports, and nothing
  it starts outlives the command. Without Landlock in the sandbox, people get
  no code; the self-test says which ("sandbox for people").
- **The queue** shows their jobs with their name and no chat title. They see
  yours as "Another job", and can stop only their own.
- ComfyUI's input and output folders are now mounted in the Hub (`/comfy`),
  so the copies of people's pictures can be deleted there; the self-test
  checks them ("comfyui folders"). The update recreates the containers.

## 0.10.1 - 2026-10-23

- **Phone chat page: a clear way back from Picture.** When Picture is on,
  the button becomes a highlighted "Picture ×" chip, labelled even on the
  smallest phones. Tapping it goes back to chat, and the start text says so.
  It was a plain toggle before, marked only by its colour.
- **Phone chat page: thinking levels.** With Qwen3.8 27B the Think button
  becomes a choice: No thinking, Think a little, Think or Think hard (sent as
  `reasoning_effort`). Models that can only think or not, like Qwen3.6
  35B-A3B and the 9B models, keep the on/off button; their chat templates
  have no levels. A "Think on" saved earlier becomes Think.
- `/v1/models` lists each chat model's thinking levels (`efforts`).

## 0.10.0 - 2026-10-22

- **A stuck model hands over to a stronger one.** Settings -> Assistant ->
  "When the model gets stuck, hand over to" (default Qwen3.8 27B). A turn is
  stuck when the model repeats itself, three tool calls in a row fail, or it
  asks for help (the escalate tool). The turn then goes on with the stronger
  model: the card switches within the turn, and the chat says "Handed over
  from Ornith 1.5 9B to Qwen3.8 27B: ...". In projects with cloud escalation
  the cloud comes after that. With nobody to hand over to, the model answers
  with what it has, as in 0.9.1.
- **Each model's own thinking and sampling.** Settings -> Models -> Settings
  (the dialog that had the server settings). "Thinking in chats": follow the
  chat and Settings, always think first, or never. Sampling with and without
  thinking (temperature, top P, top K, min P, presence penalty), filled in
  from the model card. "Use the model's own sampling" goes back to the card.
- **Add from Hugging Face searches by name.** Type "Ornith 1.5 9B" and pick a
  repository from the list (GGUF only, most downloaded first). owner/name or
  a link still works. Q8_0 is preselected where it fits the card easily; a
  16-bit file says that it is twice the size of Q8_0.
- **Keys that work away from home.** Settings -> Apps and keys: each key works
  "At home" or "At home and away". An away key also works through
  hub.slq.dk, from anywhere. The phone link of an away key uses that address,
  which is HTTPS, so the page can be installed as an app. Turning a key that
  was limited to the home network into an away key removes that limit. The
  other keys stay on the LAN. "Allow the model API from outside the LAN" is
  now "Allow every key from outside the LAN"; like away keys, it works only
  through the proxy.
- **The phone page says why it is refused**: only at home, or not through
  this address, plus the address the Hub sees the phone at. A key opened from
  a link is kept even when the Hub refuses it, so "Try again" works once the
  key is allowed.
- **More in the troubleshooting export.** Each model step records what was
  sent (sampling, thinking, effort, max tokens, how many tools and messages,
  the estimated prompt size) and why it stopped. The system prompt and the
  tools are kept when they change: at the start, at a hand-over, after
  condensing. Each distinct prompt is stored once. The model server's log
  leaves out the vision models' "non-consecutive token position" warnings,
  which hid everything else; they are counted instead.
- **From chat 9:**
  - The assistant answers in the language of your latest message.
  - It makes one picture unless you ask for more.
  - A picture made with another model than the chat's says so in the result.

## 0.9.1 - 2026-10-22

- **A model stuck in a loop is stopped.** Chat 7, exported from the
  Hub, showed why this matters. Ornith 1.5 9B fetched the same two pages
  52 times in a row, with the same words each time, until the 60-step limit.
  That took 15 minutes. Now:
  - A look-up (web search, web fetch, reading or searching files, OCR, a
    library search) repeated with nothing changed in between is not run
    again. The model is told it already has that result. A failed look-up may
    be retried once.
  - After three refused repeats, or the same step three times, the model has
    to answer without tools, with what it has. The chat shows a short note
    saying so.
- **Long chats can always be condensed.** The request that condenses a long
  chat now fits the model's context. Without that, chat 7 (100K tokens on a
  64K model) would have failed on the next message. A long single turn also
  stays inside the context: the tool definitions are counted, and older
  answers and their tool calls are shortened too when results alone are not
  enough. "Condensed" is shown only when it really was.
- **Sampling for models added from Hugging Face.** Qwen3-family models (Qwen3,
  Qwen3.5 and fine-tunes such as Ornith) get Qwen's recommended sampling, as
  the bundled models do, including presence penalty 1.5 against endless
  repetition. Until now they got none, so llama-server's own defaults applied.
  The architecture is read from the model file. Sampling flags under
  Settings -> Models -> extra flags (`--temp`, `--presence-penalty`, ...) now
  win over the model card's values for every model.

## 0.9.0 - 2026-10-22

- **Export a chat** (the chat's ⋯ menu):
  - **Export as Markdown**: the conversation to read or keep, with the thinking
    folded away and tool calls and results shortened.
  - **Export for troubleshooting**: a ZIP with everything the Hub knows about
    the chat, to find out why it behaved as it did. It holds every message
    block (with full tool results) and the runs (steps, timings, tokens,
    errors). It also has the live event log of runs from the last hour and
    what the model would be sent next (system prompt, history after
    condensing, tools). Then the queue around the runs, the model server's
    recent log, and the chat's pictures and attachments. No keys or tokens.
- The phone chat page: **Export this chat** in its menu saves the open chat as
  a file (photos and pictures included).

## 0.8.0 - 2026-10-22

- **Chat page for phones** (`http://<hub>:8080/chat`): a simple chat for the
  rest of the household on the home network. It uses the model API with its
  own key, so it works only on the LAN and cannot see your chats, projects or
  settings. It streams answers, can think first, takes photos from the phone
  (with a model that can see them) and makes pictures (**Picture**, with the
  picture model from Settings, square, portrait or landscape). Its chats are
  kept on the phone, not on the Hub. Add it to the home screen to use it like
  an app.
- **Settings -> Apps and keys**: the new-key dialog gives a phone link with the
  key in it, and a button that limits the key to the home network.
- Ollama apps that check the server with `HEAD /` (Enchanted on the iPhone)
  no longer say "Server unreachable".
- `/v1/models` also tells what each model is (name, chat, embedding or image,
  vision, thinking, default, loaded). Other clients ignore the extra fields.

## 0.7.0 - 2026-10-22

- **Write to the assistant while it works**: a message sent during a turn
  waits (shown as waiting in the chat) and the model reads it after the step
  it is on, so you can correct or add something without stopping it. If it
  had already finished, or you press Stop, the message starts the next turn.
  While it works, the square stops it and the arrow sends.

## 0.6.0 - 2026-10-22

- **Z-Image Turbo** (Alibaba, 6B, Apache 2.0): fast photorealistic pictures in
  8 steps, text in English and Chinese. It shares its text encoder with FLUX.2
  klein. Download it in Settings -> Models.
- **Chroma1-HD** (8.9B, built on FLUX.1 schnell, Apache 2.0): released
  without a safety filter, so any subject and style. Uses a negative prompt.
- **Add image model** (Settings -> Models): paste a Civitai or Hugging Face
  link to an SDXL checkpoint: SDXL itself, Pony, Illustrious, NoobAI and the
  many models built on them. The Hub checks the file before it downloads
  anything (Civitai's base model; on Hugging Face the file's own header). It
  picks settings for the kind of model (quality tags, sampler, clip skip,
  negative prompt), which you can change later under the model's Settings.
  Remove takes the file too. Civitai files that need a signed-in user need
  `CIVITAI_TOKEN` in `.env`.
- The assistant is told which picture model the chat uses and how to write
  its prompt (tags for Pony and Illustrious, sentences for the others). It
  only offers models that are downloaded.
- A chat that chose a picture model that was later removed uses the one from
  Settings.

## 0.5.2 - 2026-10-22

- Phones: the row under the text field stays on one line. The send button
  no longer slides off the screen. The picture and thinking buttons show
  their icon only (blue while thinking is on), and the model name shortens.
- Phones: the menu (sidebar) and the side panel take the visible height, so
  the GPU plate under Libraries and Settings is no longer cut off by
  Chrome's address bar.
- Menus near the edge of the screen move back into view.

## 0.5.1 - 2026-10-22

- Fixed: an icon button's "Delete?" question (files, library documents) was
  cut off; the button now widens for it.

## 0.5.0 - 2026-10-22

- **Put project files in a message**, to have them changed or to ask about
  them: in Files beside the chat, the + on a file (or Add to chat on an open
  file), or + -> Project files under the text field. The assistant gets the
  file's text as it is when you send (as much as fits in about a third of
  the model's context; bigger files, PDFs and Word files it reads with its
  tools) and sees pictures. The files show on the message; a click opens one.
- Files has a search box above the tree.
- The chat column is wider (58rem instead of 46rem).
- The Files button is there in a new project chat before the first message,
  and the panel stays open when that first message creates the chat.
- Fixed: a UTF-8 text file with a non-ASCII character across byte 8000 was
  taken for a binary file (`read_file` refused it).
- Fixed: the sidebar could keep showing a finished new chat as "New chat",
  still running (an older list refresh arriving last).

## 0.4.0 - 2026-10-22

- Choose the picture model per chat (a picture button under the text field,
  shown when more than one picture model is downloaded) and per project
  (project Settings). Settings -> Assistant -> Images stays the default.

## 0.3.0 - 2026-10-22

- **ERNIE-Image and ERNIE-Image Turbo** (Baidu, 8B, Apache 2.0) as optional
  picture models: download them in Settings -> Models, choose them under
  Settings -> Assistant -> Images. Photorealistic; generation only (edits go
  to Qwen-Image or FLUX.2 klein).
- **ERNIE's prompt enhancer**: a 3B model in the same image job turns the
  prompt into a detailed description before the picture is made. The chat
  shows what it wrote. On by default, a switch under Images.
- The image tools only offer what the downloaded models can do (editing
  needs Qwen-Image or FLUX.2 klein, cutting out needs Qwen-Image).

## 0.2.0 - 2026-10-22

- **Add from Hugging Face** (Settings -> Models): paste a GGUF repository or
  its link; the Hub lists its sizes (split files together, the vision
  projector apart), says which fit the card, suggests names, reads from the
  chat template whether tools and thinking work, and downloads the files with
  its own queue. Added models can be loaded, tuned under Server settings, used
  in chats and by apps, and removed with their files. Gated repositories need
  `HF_TOKEN` in `.env`.
- Projects: the New chat button sits with the chats.
- The Think button works for models that switch thinking on and off without
  effort levels.

## 0.1.6 - 2026-10-22

- Settings -> Assistant -> Images: choose the model for pictures (Qwen-Image
  2.1 or FLUX.2 klein, when downloaded).
- The tab rows (projects, settings) no longer show a small vertical scrollbar
  on Windows.
- The welcome text mentions that you can ask for a picture.

## 0.1.5 - 2026-10-22

- Self-test: the chat line says whether the model was already loaded (the Hub
  preloads the default model, so "incl. loading" was wrong) and how much VRAM
  is in use after the answer.
- `install.sh`: no curl error lines while it waits for the Hub to start.
- `docs/HANDOFF.md`: the first install on the real hardware - the machine as
  installed, what went wrong on the way, what is still open.

## 0.1.4 - 2026-10-22

- `install.sh`: the GPU check rounds the VRAM it reports (a 24 GB card showed
  as 23 GB).

## 0.1.3 - 2026-10-22

- `install.sh`: the GPU check reads `/proc/modules` instead of `lsmod | grep
  -q`. Under `set -o pipefail` that pipe can fail when the match is found
  early (SIGPIPE), so it could report amdgpu as not loaded when it was. The
  same fix for the dkms and PCIe-atomics checks, and in `create-vm.sh`. The
  "not loaded" message now says what to check.

## 0.1.2 - 2026-10-22

- `install.sh` keeps the passed-through card awake: it puts
  `amdgpu.runpm=0` on the VM's kernel command line, and the GPU check says so
  if it is not in effect. The VM check shows the card's power state.
- `docs/INSTALL.md`: a VM made by hand gets Ubuntu installed without the card;
  the card goes in after `amdgpu.runpm=0` is set. Troubleshooting for a VM that
  stops by itself (`kvm run failed Bad address`, `stuck in D3`).

## 0.1.1 - 2026-10-22

- `install.sh` checks the VM before it installs anything: the AMD card is
  there, the machine type is q35, Secure Boot is off, and there is room for
  the models and images (on LVM it prints the command that grows `/`). It
  warns about legacy BIOS and a CPU type without AVX2.
- `docs/INSTALL.md`: how to make the VM by hand in the Proxmox UI and install
  Ubuntu from the ISO, as an alternative to `create-vm.sh`.

## 0.1.0 - 2026-10-22

The first version.

- Install path: `proxmox/create-vm.sh` (a q35/OVMF VM with the GPU moved from
  VM 104), `install.sh` (HWE kernel, amdgpu, Docker, firewall, images, models,
  self-test), `update.sh` (backup and automatic rollback).
- One GPU queue for everything: priorities, aging, same-model grouping, two
  slots per model, leases for agent turns.
- Model API for other apps in three formats (Ollama, OpenAI, Anthropic) with
  per-app keys, LAN guard and CORS.
- The assistant: web search and fetch, files, a sandbox for code, images
  (see, generate, edit, cut out, OCR), artifacts, memory, skills, subagents,
  task lists, MCP servers, compaction, cloud escalation where allowed.
- Projects with revision history and SLQ Sync (works with SLQSync.exe).
- Libraries: search documents by text and by what their pages show.
- Web UI: chats, projects, files, libraries, settings, the GPU plate and
  queue; responsive and installable.
