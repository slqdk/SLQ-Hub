// Movies (0.72.0): short films made shot by shot - the shapes /hub/api/movies returns, and small helpers.
// 0.73.0: the sound (voices, the lines spoken, effects, the theme) and the cut.

export type ResultState = "none" | "fresh" | "stale";

export interface MovieStyle {
  model: string; lora: string; strength: number; words: string; format: string; variants: number;
  video_model: string; quality: string; talk_quality: string; max_seconds: number; language: string; rules: string;
  narrator_voice: string;
  // 0.120.0: the series' own voice model ("" Settings' choice), and the narrator's voice made from words
  speech_model: string; narrator_words: string; narrator_clip: string; narrator_clip_seconds?: number;
  narrator_made?: string;
}
export interface Variant { file: string; stamp: string; seed?: number; made: number; method?: string; notes?: string[];
  own?: boolean }                                   // 0.129.0: a set's picture of one's own
export interface CastMember { id: string; name: string; look: string; lora: string; strength: number; sheet: string;
  sheet_state: ResultState; variants: Variant[];
  voice: string; voice_clip?: string; voice_clip_seconds?: number; expressiveness: number;
  voice_words: string;      // 0.120.0: the voice in words (VoxCPM2 makes it once into the clip)
  voice_made?: string;      // the words the clip was made from (none: a real voice)
  /** 0.111.0: a character from Characters - its looks and LoRA follow it; 0.127.0: and its voice */
  character?: string;
  character_voice?: { file?: string; seconds?: number; made?: string; words: string };
  character_info?: { name: string; stage: CharacterStage; owner_name: string; mine: boolean; lora: string }
    | { gone: true } }
export interface MovieSet { id: string; name: string; look: string; picture: string; picture_state: ResultState;
  variants: Variant[] }
export interface Clip { file: string; seed: number; seconds: number; width: number; height: number; fps: number;
  model: string; kept: boolean; made: number;
  talk?: boolean }          // 0.112.0: made with lip sync (speech to video)
export interface LineAudio { file: string; seconds: number; voice: string; made: number;
  heard?: string;           // 0.118.0: what the listening check heard when it still sounded cut short
  again?: number }          // how many times the check had it said again
export interface Line {
  id: string; who: string; name: string; text: string;
  at: number | null;        // where the owner put it in its shot; null: right after the line before
  start: number;            // where it starts in its shot
  seconds: number;          // its take's length, or how long it would take to say
  over: number;             // seconds past the shot's end
  audio: LineAudio | null; state: ResultState;
  error?: string;           // why its last take failed
  mood: string;             // 0.120.0: how it is said ("heartfelt and slow"), for a voice model that says moods
}
/** 0.112.0, a talking shot's state: off; no_model (no speech-to-video model downloaded); no_speaker (nobody in the
 *  picture has a line); unspoken (the speaker's lines are not all spoken); ready. */
export type TalkState = "off" | "silent" | "no_model" | "no_speaker" | "unspoken" | "ready";
export interface Shot {
  id: string; seconds: number; set: string; characters: string[]; method: string; picture: string; motion: string;
  sound: string; lines: Line[]; variants: Variant[]; keyframe: string; keyframe_state: ResultState;
  clip: Clip | null; clip_state: ResultState; takes: Clip[];
  method_used: string; method_wanted: string; method_auto: string; missing: string[];
  keyframe_error?: string; clip_error?: string;     // why the pictures or the clip failed (until they are made)
  sfx: { file: string; seconds: number; made: number } | null;
  sfx_state: ResultState | "unwanted";                // unwanted: no sound written
  sfx_error?: string;
  seconds_used: number;                               // its clip's length, else its own
  talk: boolean; talk_state: TalkState;               // 0.112.0: a talking shot - its clip moves the speaker's lips
  speaker: string;                                    // who speaks in the picture ("" for nobody)
}
export type TextStyle = "bubbles" | "captions" | "none";
export interface CutSettings { music: boolean; music_volume: number; effects_volume: number; speech_volume: number;
  text: TextStyle; end_card: boolean }
export interface Episode {
  id: string; title: string; premise: string; approved: boolean; notes: string[]; shots: Shot[];
  preview: { file: string; seconds: number; made: number } | null;
  final: { file: string; seconds: number; made: number; width: number; height: number } | null;
  cut: CutSettings;
  progress: { shots: number; seconds: number; approved: boolean; keyframes: number; clips: number; kept: number;
    preview: ResultState; lines: number; spoken: number; effects: number; effects_made: number; final: ResultState;
    final_why: string; cut_missing: string[]; total: number };
}
export interface ThemeVersion { file: string; seconds: number; seed: number; made: number; bpm?: number; key?: string }
export interface Theme { prompt: string; seconds: number; file: string; state: ResultState; variants: ThemeVersion[] }
export interface AudioInfo {
  language: string;         // the speech models' code for the lines' language; "" when they do not know it
  speech: string; voices: { id: string; description: string }[]; note: string; expressive: boolean;
  sound: string; music: string;
  designs: boolean;         // 0.120.0: the voice model makes voices from words and says lines in a mood (VoxCPM2)
  model: string;            // its id
  models: { id: string; name: string; designs: boolean }[];   // the downloaded ones that speak the language
  default: string;          // Settings' choice for the language (its name)
}
export interface MovieJob { what?: string; name?: string; shot?: string; number?: number; line?: number; done?: number;
  total?: number; value?: number; max?: number; chars?: number; model?: string; seconds?: number; queued: string[];
  talk?: boolean }
export interface Series {
  id: string; name: string; style: MovieStyle; cast: CastMember[]; sets: MovieSet[]; episodes: Episode[];
  theme: Theme; audio: AudioInfo;
  jobs: Record<string, MovieJob>; errors: Record<string, string>; new_episode?: string;
}
export interface SeriesItem { id: string; name: string; episodes: number; cast: number; cover: string; updated: number;
  working: boolean }
export interface MovieOptions {
  models: { id: string; name: string; family: string; combine: boolean }[];
  default_model: { id: string; name: string; family: string };
  loras: { id: string; name: string; base: string; base_label: string; trigger: string; strength: number;
    slider: boolean; category: string }[];
  video_models: { id: string; name: string }[];
  default_video: string;
  talk_model: string;       // 0.112.0: the speech-to-video model for talking shots ("" for none downloaded)
  writer: string;
  formats: string[];
  styles?: Record<string, string>;   // 0.115.0: the words a new series starts with, by style (cartoon, photo)
  languages: string[];
  defaults: MovieStyle;
}

export const movieFile = (sid: string, path: string) =>
  `/hub/api/movies/${sid}/file?path=${encodeURIComponent(path)}`;

// ---------------------------------------------------------------- Characters (0.111.0)

export type CharacterStage = "casting" | "pictures" | "training" | "ready";
export interface CharacterItem {
  id: string; name: string; owner_name: string; mine: boolean; shared: boolean; photo: boolean;
  stage: CharacterStage; picture: string; lora: string;
  training: string;                         // "", requested, tonight, started, declined
  updated: number; working: boolean;
}
export interface CharacterRequest extends CharacterItem { by_name: string; requested: number; pictures: number;
  state: string }
export interface Check { same: boolean | null; why: string; model?: string }
export interface RecipePicture { file: string; seed?: number; made?: number; check: Check | null; keep: boolean }
export interface RecipeEntry { slot: string; label: string; words: string; picture: RecipePicture | null;
  state: ResultState; error?: string }
export interface TrainingView {
  run: string; state: string; requested?: number; by_name: string; error: string; note: string; base: string;
  base_label: string; steps: number; pictures: number;
  run_state: string;                        // the training's own: draft, queued, preparing, training, done, ...
  progress?: { what?: string; step?: number; total?: number; eta_s?: number; done?: number } | null;
  checkpoints: number[]; samples: { step: number; files: string[] }[];
}
export interface CharacterJob { what?: string; name?: string; slot?: string; label?: string; done?: number;
  total?: number; value?: number; max?: number; model?: string; own?: number; queued: string[] }
export interface Character extends CharacterItem {
  look: string; model: string; anchor: string;
  candidates: { file: string; seed?: number; made: number; from?: string; photo?: boolean }[];
  /** 0.129.0: pictures of one's own (only to whoever may change it), up to own_max */
  own: { file: string; photo: boolean; made: number }[]; own_max: number;
  recipe: RecipeEntry[]; made: number; kept: number; min_keep: number; trigger: string; lora_name: string;
  can_edit: boolean; training_view: TrainingView | null;
  jobs: Record<string, CharacterJob>; errors: Record<string, string>;
  /** 0.127.0: its voice - in words, and the clip made from them or a real voice (voice_made "") */
  voice_words: string; voice_clip: string; voice_clip_seconds: number; voice_made: string;
  voice_language: string; voice_made_in: string;   // 0.127.1: the language it is made in ("da"), and was
}
export interface CharacterBase { id: string; label: string; family: string; ready: boolean; download_gb?: number;
  licence?: string; note?: string; gated?: string[] }
export interface CharacterOptions {
  models: { id: string; name: string; family: string }[]; default_model: { id: string; name: string };
  bases: CharacterBase[]; recipe: { slot: string; label: string }[]; min_keep: number; night: string;
  admin: boolean; can_check: boolean; training: boolean;
  voice_model: string;      // 0.127.0: the speech model that makes a voice from words (VoxCPM2), "" when none
  voice_languages: { code: string; name: string }[];   // 0.127.1: what a voice can be made in
}
export interface CharacterList { mine: CharacterItem[]; others: CharacterItem[]; requests: CharacterRequest[];
  options: CharacterOptions }

export const characterFile = (cid: string, path: string) =>
  `/hub/api/characters/${cid}/file?path=${encodeURIComponent(path)}`;
export const characterSample = (cid: string, path: string) =>
  `/hub/api/characters/${cid}/sample?path=${encodeURIComponent(path)}`;

export const STAGE_LABEL: Record<CharacterStage, string> = {
  casting: "Choose the anchor", pictures: "Pictures", training: "Training", ready: "Ready",
};

/** What a character's training is doing, in words. */
export function trainingText(t: TrainingView, night: string): string {
  if (t.state === "requested") return t.error ? `Waiting for the admin - it did not start: ${t.error}` : "Waiting for the admin to say when";
  if (t.state === "tonight") return `The admin said yes: it starts tonight (${night})`;
  if (t.state === "declined") return `The admin said no${t.note ? `: ${t.note}` : ""}`;
  const p = t.progress;
  switch (t.run_state) {
    case "queued": return p?.what === "queue" ? "Waiting for the graphics card" : "Queued";
    case "preparing": return "Fetching the base model";
    case "training": {
      if (!p?.step) return "Training";
      const eta = p.eta_s ? ` - about ${Math.max(1, Math.round(p.eta_s / 60))} min left` : "";
      return `Training: step ${p.step} of ${p.total ?? t.steps}${eta}`;
    }
    case "done": return "Trained - choose a checkpoint by its samples";
    case "cancelled": return "Stopped - choose one of its checkpoints, or train again";
    case "failed": return `It failed: ${t.error || "the trainer stopped"}`;
    case "gone": return "Its training is gone";
    default: return t.run_state || t.state;
  }
}

/** A character job's line. */
export function characterJobText(job: CharacterJob): string {
  const steps = job.max ? ` - step ${job.value ?? 0} of ${job.max}` : "";
  const of = job.total && job.total > 1 ? ` (${(job.done ?? 0) + 1} of ${job.total})` : "";
  switch (job.what) {
    case "cast": return `Making pictures of ${job.name}${job.own ? ` from your ${job.own > 1 ? `${job.own} pictures` : "picture"}` : ""}${steps}`;
    case "pictures": return `Making "${job.label}"${of}${steps}`;
    case "check": return `${job.model ?? "The chat model"} is checking "${job.label ?? "the pictures"}"${of}`;
    case "voice": return `Making ${job.name}'s voice - about ten seconds of speech`;
    default: return "Waiting for the graphics card";
  }
}

/** A shot's lines as the text field shows them: "Name: what is said", one a line. */
export function linesToText(lines: Line[]): string {
  return lines.map((l) => `${l.name}: ${l.text}`).join("\n");
}

/** And back: a line without "Name:" is the narrator's. */
export function textToLines(text: string): { who: string; text: string }[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
    const m = l.match(/^([^:]{1,60}):\s*(.+)$/);
    return m ? { who: m[1].trim(), text: m[2].trim() } : { who: "Narrator", text: l };
  });
}

/** Whether a shot's queued work includes it: a shot's id, or one of its lines ("<shot>:<line>"). */
export function queuedFor(job: MovieJob | undefined, shot: string): boolean {
  return !!job?.queued.some((q) => q === shot || q.startsWith(`${shot}:`));
}

/** What a job does now, for the line under what it works on. */
export function jobText(job: MovieJob): string {
  const steps = job.max ? ` - step ${job.value ?? 0} of ${job.max}` : "";
  const of = job.total && job.total > 1 ? ` (${(job.done ?? 0) + 1} of ${job.total})` : "";
  switch (job.what) {
    case "sheet": return `Making ${job.name}'s sheet${steps}`;
    case "set": return `Making the picture of ${job.name}${steps}`;
    case "storyboard": return `${job.model ?? "The chat model"} is writing the storyboard${job.chars ? ` (${job.chars.toLocaleString()} characters)` : ""}`;
    case "keyframes": return `Keyframes for shot ${job.number}${of}${steps}`;
    case "clips": return `The ${job.talk ? "talking clip" : "clip"} for shot ${job.number}${of}${steps}`;
    case "preview": return `Joining ${job.total} clip${job.total === 1 ? "" : "s"}`;
    case "voices": return `Speaking line ${job.line} of shot ${job.number}${of}`;
    case "voice": return `Making ${job.name}'s voice - about ten seconds of speech`;
    case "sounds": return `The effect for shot ${job.number}${of}${steps}`;
    case "theme": return `Making a version of the theme${steps}`;
    case "cut": return `Cutting the episode - ${job.seconds} s of film`;
    default: return "Waiting for the graphics card";
  }
}

/** 0.120.0: who of these speakers (cast ids, anything else the narrator) has no voice made yet, when the series'
 *  voice model makes voices from words (VoxCPM2) - it would make a new voice for each line. */
export function unvoiced(series: Series, whos: string[]): string[] {
  if (!series.audio.designs) return [];
  const names: string[] = [];
  for (const who of whos) {
    const c = series.cast.find((x) => x.id === who);
    const has = c?.character ? !!c.character_voice?.file          // 0.127.0: a character's, on its page
      : c ? c.voice === "clip" && !!c.voice_clip
      : series.style.narrator_voice === "clip" && !!series.style.narrator_clip;
    const name = c ? c.name : "the narrator";
    if (!has && !names.includes(name)) names.push(name);
  }
  return names;
}

/** "Make Mor's and the narrator's voices first (in the shots' Sound)" - 0.122.0: each shot's Sound has the voices of
 *  who speaks in it (also under Cast and Look). */
export function voicesFirst(names: string[]): string {
  return `Make ${andList(names.map((n) => `${n}'s`))} voice${names.length > 1 ? "s" : ""} first (in the shots' Sound)`;
}

/** Why lines cannot be spoken yet for want of a voice - 0.127.0: a character from Characters gets its voice on its
 *  page ("give Nisse a voice first (on its page under Characters)"), the others in the shots' Sound. "" when none. */
export function voicesFirstFor(series: Series, whos: string[]): string {
  const names = unvoiced(series, whos);
  const there = names.filter((n) => series.cast.some((c) => c.name === n && c.character));
  const here = names.filter((n) => !there.includes(n));
  const parts: string[] = [];
  if (here.length) parts.push(voicesFirst(here));
  if (there.length) parts.push(`${here.length ? "give" : "Give"} ${andList(there)} a voice first (on `
    + `${there.length > 1 ? "their pages" : "its page"} under Characters)`);
  return parts.join("; ");
}

/** 1 / 1 and 2 / 1, 2 and 3. */
export function andList(items: (string | number)[]): string {
  const words = items.map(String);
  return words.length < 2 ? (words[0] ?? "") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/** What a talking shot's clip will be (0.112.0), for the line under its tick box. */
export function talkText(sh: Shot): string {
  switch (sh.talk_state) {
    case "silent": return `${sh.speaker} speaks in this shot; the lips do not move. Talking shot moves them, but keeps `
      + `${sh.speaker} in one place - close or medium, facing the camera. For a walk or a wide shot, leave it off.`;
    case "no_model": return "No speech-to-video model is downloaded (Settings -> Models): the clip is made without lip sync.";
    case "no_speaker": return "Nobody in the picture has a line: the clip is made without lip sync.";
    case "unspoken": return `Speak ${sh.speaker}'s lines first - the clip moves the lips with them.`;
    case "ready": return `The clip moves ${sh.speaker}'s lips with their lines`
      + (sh.lines.some((l) => l.name !== sh.speaker) ? "; the other lines are heard over it." : ".");
    default: return "";
  }
}
