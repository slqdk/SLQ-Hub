// The Hub's UI API: one fetch wrapper and the shapes it returns.
import type { PersonaBrief } from "./personas";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Opts = { method?: string; body?: unknown; form?: FormData; signal?: AbortSignal; query?: Record<string, unknown>;
  /** Raw bytes (a piece of a file being uploaded, 0.62.0). */
  raw?: Blob };

// The Hub's version as this page first heard it (every answer to the UI carries X-Hub-Version). An answer with
// another one means the Hub was updated after the page loaded: the page runs the old code until it is reloaded -
// on a phone a tab can stay open for days.
let loadedVersion: string | null = null;
let newerVersion: string | null = null;

function noteVersion(v: string | null): void {
  if (!v) return;
  if (loadedVersion === null) loadedVersion = v;
  else if (v !== loadedVersion && v !== newerVersion) {
    newerVersion = v;
    window.dispatchEvent(new CustomEvent("hub:updated", { detail: v }));
  }
}

export async function api<T = unknown>(path: string, opts: Opts = {}): Promise<T> {
  let url = path;
  if (opts.query) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(opts.query)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
    const s = q.toString();
    if (s) url += (url.includes("?") ? "&" : "?") + s;
  }
  const init: RequestInit = { method: opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET"),
    credentials: "same-origin", signal: opts.signal, headers: {} };
  if (opts.form) init.body = opts.form;
  else if (opts.raw) {
    init.body = opts.raw;
    (init.headers as Record<string, string>)["Content-Type"] = "application/octet-stream";
  } else if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "The Hub does not answer. Check the connection.");
  }
  noteVersion(res.headers.get("x-hub-version"));
  if (res.status === 401 && !path.startsWith("/hub/api/auth/")) {
    window.dispatchEvent(new CustomEvent("hub:signed-out"));
  }
  const type = res.headers.get("content-type") ?? "";
  const data = type.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError(res.status, errorText(data, res.status));
  return data as T;
}

function errorText(data: unknown, status: number): string {
  if (data && typeof data === "object" && "detail" in data) {
    const d = (data as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? String(x)).join("; ");
  }
  if (typeof data === "string" && /<html|<!doctype/i.test(data)) return proxyText(data, status);
  if (typeof data === "string" && data.trim()) return data.slice(0, 300);
  return `The Hub answered ${status}.`;
}

// The Hub answers errors in JSON: an HTML page comes from the proxy in front of it (Nginx Proxy Manager).
function proxyText(html: string, status: number): string {
  if (status === 413) {
    return `Too large for the proxy in front of the Hub (${location.host} answered 413). Raise client_max_body_size ` +
      "under Advanced for the Hub in Nginx Proxy Manager (docs/INSTALL.md, step 4), or use the Hub's LAN address.";
  }
  const title = /<title>([^<]*)<\/title>/i.exec(html)?.[1]?.trim() || String(status);
  if (status >= 502 && status <= 504) {
    return `The proxy in front of the Hub answered "${title}": the Hub did not answer it (restarting?). Try again in a moment.`;
  }
  return `The proxy in front of the Hub answered "${title}".`;
}

export async function upload(file: File | Blob, name?: string): Promise<Upload> {
  const fd = new FormData();
  fd.append("file", file, name ?? (file as File).name ?? "file");
  return api<Upload>("/hub/api/uploads", { form: fd });
}

// A person's chats keep their pictures on the device: a resolver gives those a local URL.
let localMedia: ((sha: string) => string | undefined) | null = null;
export function setLocalMedia(fn: ((sha: string) => string | undefined) | null): void {
  localMedia = fn;
}
export const mediaUrl = (sha: string) => localMedia?.(sha) ?? `/hub/media/blob/${sha}`;

// ------------------------------------------------------------ shapes

/** role "member": a person the owner added (Settings, People); their chats live on their device. */
export interface User { id: number; username: string; role?: "admin" | "member"; display_name?: string; away?: boolean;
  may_run_code?: boolean }
export interface Person { id: number; username: string; display_name: string; away: boolean; may_run_code: boolean;
  created_at: string; last_seen: string | null }
export interface AuthStatus { signedIn: boolean; user: User | null; version: string; setupNeeded: boolean;
  internetAsks?: boolean }                     // Settings -> Web: the internet asks first

export type Block =
  | { type: "text"; text: string; while_working?: boolean; spoken?: boolean }   // while_working: sent while a turn
                                                                             // worked; spoken: said in Talk (0.130.0)
  | { type: "thinking"; text: string }
  | { type: "notice"; text: string }          // a note from the Hub in an answer (shown, never sent to the model)
  | { type: "image"; sha: string; mime?: string; name?: string; path?: string; size?: number; ref?: boolean }
  | { type: "file"; sha: string; mime?: string; name?: string; path?: string; size?: number }
  /** A file of the chat's working folder put in the message (its text then, when "inline"). */
  | { type: "file_ref"; path: string; name?: string; size?: number; mime?: string; sha?: string; lines?: number;
      inline?: boolean }
  | { type: "tool_call"; id: string; name: string; arguments: string }
  | { type: "tool_result"; tool_call_id: string; name: string; text: string; images?: ImageRef[]; is_error?: boolean;
      display?: Display | null }
  /** Continue under an unfinished turn (0.22.0): the model is told why it stopped. */
  | { type: "continue"; reason: "limit" | "stopped" | "done"; steps?: number; cloud?: boolean }
  /** The first message of a chat that continues another (0.27.0, Continue in a new chat). */
  | { type: "handover"; chat_id: number; title: string }
  /** The independent review of a turn's work (0.30.0): stored as the Hub's message in the turn, shown in it.
   * wrapped/limit (0.32.0): it was told to finish near its limit of steps or time ("24 steps", "15 minutes"). */
  | { type: "review"; id: string; model: string; verdict: "ok" | "problems" | "failed"; report: string; files: string[];
      artifacts?: string[]; seconds?: number; changed?: string[]; error?: string; wrapped?: "steps" | "time";
      limit?: string }
  /** The user's answers to a chosen skill's questions (0.43.0), sent with the message. */
  | AnswersBlock
  /** A voice conversation with Haru (0.131.0): both sides, kept as one message of the user's. */
  | DialogueBlock;

export interface DialogueBlock { type: "dialogue"; with: string; model: string; model_id: string; seconds: number;
  ended: string; heard: boolean; lines: { who: "user" | "haru"; text: string; at: number }[] }

export interface AnswerItem { q: string; a: string[] }
export interface AnswersBlock { type: "answers"; skill: string; title: string; items: AnswerItem[] }
/** One of a skill's fixed questions (its ```questions block): chosen = picked from the start. */
export interface SkillQuestion { text: string; options: string[]; chosen: string[]; multi: boolean }

export interface ImageRef { sha: string; mime?: string; caption?: string }
export interface ArtifactRef { id: string; version: number; title: string; type: string; language?: string | null }
export interface MadeWith { model: string; loras: { name: string; strength: number; slider: boolean }[];
  left_out: string[];
  /** The pictures' seeds (0.78.0). */
  seeds?: number[];
  /** An edit made by another model than the chat's, and why (the chat's only makes new pictures). */
  note?: string }
/** Extra's check of made pictures or a video (0.71.0). A picture's state: ok, mistakes (serious ones, still there),
 * unclear (no answer the Hub could read) or unchecked (the check stopped). */
export interface MediaCheck {
  skipped?: string;                    // not checked, and why
  by?: string;                         // the model that checked
  seconds?: number;
  stopped?: string;
  pictures?: { state: string; tries: number; try?: number; mistakes: string[]; minor: string[]; hands?: string }[];
  rejected?: { sha: string; seed?: number; picture: number; try?: number; mistakes: string[]; hands?: string }[];
  seeded?: boolean;                    // not made again: the call gave a seed
  only?: boolean;                      // not made again: Settings, check only
  // a video: its frames' times, a picture of them, and what was found
  frames?: number[];
  sheet?: string;
  state?: string;
  mistakes?: string[];
  minor?: string[];
}
export interface Display {
  artifact?: ArtifactRef;
  todos?: Todo[];
  images?: ImageRef[];
  subagent?: { description: string; tool_calls: number };
  library_hits?: { doc_id: number; filename: string; page: number; score: number; image: string | null; via: string[]; text: string }[];
  sources?: { title: string; url: string }[];
  mcp?: { server: string; tool: string };
  audio?: { path: string; seconds: number; model: string }[];
  /** A picture tool's result (0.59.0): the model that made it, the LoRAs used and any left out. */
  made_with?: MadeWith;
  /** At the Effort Extra (0.71.0): what the check of the pictures or the video found, and the tries thrown away. */
  checked?: MediaCheck;
  answers?: string[][];          // ask_user (0.43.0): what the user chose, per question
  video?: { path: string; seconds: number; model: string }[];
  skill?: SkillCardData;
  [k: string]: unknown;
}
export interface Todo { content: string; status: "pending" | "in_progress" | "completed" }

export interface Message { id: number; chat_id: number; role: "user" | "assistant" | "tool"; content: Block[];
  run_id: string | null; created_at: string }

export interface ChatSettings { model: string | null; thinking: boolean | null; effort: string | null; skills: string[];
  libraries: number[]; image_model: string | null; level?: string | null;
  image_loras?: string[];        // 0.49.0: the admin's LoRAs on every picture in the chat
  image_lora_strength?: Record<string, number>;   // 0.54.0: their strength in this chat
  persona?: string | null }                        // 0.74.0: the persona the chat is with
export interface Chat { id: number; project_id: number | null; title: string; settings: ChatSettings; summary?: string;
  summary_upto?: number;
  created_at: string; updated_at: string; test_run?: string | null;
  archived?: number }                                    // 0.69.0: out of the chat lists (1), kept as it is
export interface ChatListItem { id: number; project_id: number | null; title: string; updated_at: string;
  created_at: string; project_name: string | null; running: boolean; archived?: number;
  persona?: { id: string; name: string; picture: string } | null;     // 0.74.0: a chat with a persona
  energy_wh?: number | null; cost?: number | null;        // a project's chats: what each used of the card (0.24.0)
  // and for the project's overview (0.34.0): answers, tokens, the time its turns took, the models that worked (ids;
  // a cloud model by its name) and how the last turn ended
  turns?: number | null; tokens_in?: number | null; tokens_out?: number | null; seconds?: number | null;
  models?: string[];
  last?: { status?: string; unfinished?: "limit" | "stopped"; review?: "ok" | "problems" | "failed" } }

/** A file an answer made or changed in the working folder (a person's: on the device). */
export interface ProducedFile { path: string; size: number; mime: string; new?: boolean; skipped?: string }
export interface Step { type: string; step?: number; steps?: number; depth?: number; model?: string; name?: string; ok?: boolean;
  seconds?: number; prompt_tokens?: number | null; completion_tokens?: number | null; cached_tokens?: number | null;
  tps?: number | null; prompt_tps?: number | null; reason?: string; files?: ProducedFile[] }
export interface RunRecord { id: string; chat_id: number; status: string; model: string; started_at: string;
  ended_at: string | null; steps: Step[]; usage: RunUsage; error: string | null }
/** A turn's tokens and, since 0.24.0, the card's energy for it and what that cost (kr, at the price of the day). */
export interface RunUsage { prompt_tokens?: number; completion_tokens?: number; cached_tokens?: number; energy_wh?: number;
  cost?: number; gpu_seconds?: number }
export interface RunInfo { id: string; chat_id: number; status: string; started: number; events: number }
export interface Artifact { id: string; chat_id: number; version: number; title: string; type: string; content: string;
  created_at: string; latest: number }
export interface ArtifactListItem { id: string; title: string; type: string; version: number; updated: string }

export interface ChatData { chat: Chat; messages: Message[]; artifacts: ArtifactListItem[]; runs: RunRecord[];
  run: RunInfo | null; project: Project | null;
  /** How full the last request was, and whether the chat was condensed (0.27.0: the long-chat hint). */
  context?: { used: number; limit: number; condensed: boolean };
  allowed?: { tool: string; created_at: string }[];      // "Allow in this chat" answers
  persona?: PersonaBrief | null }                        // 0.74.0: the persona the chat is with

export interface ProjectSettings { model: string | null; cloud_escalation: boolean; skills: string[]; libraries: number[];
  thinking: boolean | null; image_model: string | null; level?: string | null;
  sync_folder?: string | null;    // 0.40.0: the project's own files, hub/ beside it; "." or none = all of it
  repo?: RepoLink | null }        // 0.84.0: the repository that folder is a clone of
/** A project's repository (0.84.0): owner/name on the git server, its branch, and the server's address. */
export interface RepoLink { repo: string; branch: string; server: string }
/** The last sync of a project's folder with its repository: ok, syncing, error, conflict (the folder's version kept on
 *  `branch` on the server), waiting (many files deleted: the Sync button decides). */
export interface RepoStatus { state?: "ok" | "syncing" | "error" | "conflict" | "waiting"; at?: string; since?: string;
  message?: string; pulled?: number; pushed?: number; big?: { path: string; size: number }[]; left?: string[];
  branch?: string; files?: string[]; deleted?: number; pending?: boolean;
  /** Folders with nothing in them (0.110.1): git keeps no empty folder, so they are not in the repository. */
  empty?: string[] }
export interface RepoView { linked: boolean; server: string; ready: boolean; folder: string; whole: boolean;
  repo?: string; branch?: string; status?: RepoStatus; history?: string; web?: string }
export interface Project { id: number; name: string; instructions: string; settings: ProjectSettings; created_at: string;
  updated_at: string; archived?: number; chats?: number; head?: number; usage?: UsageTotals }
/** What was used of the card (0.24.0): answers, other jobs, tokens read / written / from the cache, energy (Wh), cost
 *  (kr), seconds on the card; since: the first day counted. */
export interface UsageTotals { turns: number; jobs: number; tokens_in: number; tokens_out: number; tokens_cached: number;
  energy_wh: number; cost: number; seconds: number; since: string | null;
  /** Chats started (0.106.0): a chat's first answer counts it. */
  chats?: number }
export interface UsageRow extends UsageTotals { who: string; label: string;
  kind: "owner" | "person" | "app" | "tests" | "library" | "system" | "idle" | "other" }
export interface UsageData { period: "today" | "month" | "last_month" | "all"; since: string | null; until?: string | null;
  price_per_kwh: number;
  other_watts: number; power: { now_w: number; cap_w: number | null; source: string | null } | null; rows: UsageRow[] }

export interface RunEvent { seq: number; type: string; t: number; data: Record<string, any> }

export interface Upload { sha: string; name: string; mime: string; size: number; width: number | null;
  height: number | null; url: string }

export interface QueueJob { id: number; owner: string; kind: string; need: string; priority: string; label: string;
  lease: boolean; state: string; position: number | null; waited_s: number; running_s: number | null;
  switching_to: string | null; meta: { chat_id?: number; model?: string; user_id?: number } }
export interface QueueSnapshot { current: string | null; switching: string | null; last_error: string | null;
  running: QueueJob[]; pending: QueueJob[];
  received?: number }          // when the page got it (Date.now()): the times in it count on from there

export interface DownloadState { model: string; dest: string; status: string; done: number; total: number; rate: number;
  error: string | null;
  /** All of it came, and its SHA-256 is being compared (0.133.1). */
  checking?: boolean }
/** An SDXL picture model's own settings (added from a link). */
export interface SdxlSettings { preset: string; steps: number; cfg: number; sampler: string; scheduler: string;
  clip_skip: number; prefix: string; negative: string }
export interface SdxlChoices { presets: Record<string, SdxlSettings & { label: string }>; samplers: string[];
  schedulers: string[] }

/** name: what the Hub shows (the owner may rename chat and picture models); name_card: the model's own name, when
 * a bundled model was renamed. */
/** A LoRA for the picture models (0.49.0) - the admin's alone. base: the family of the models it fits. */
export interface Lora { id: string; name: string; base: string; base_label: string; trigger?: string; strength: number;
  /** A slider LoRA (0.55.0): strength -10 to 10, plus for more of its quality, minus for the opposite. */
  slider?: boolean;
  note?: string; size: number; added: string; source?: { kind: string; file?: string; run?: string };
  /** 0.70.0: the heading it is listed under in a chat's picture menu ("" for none). */
  category?: string;
  /** 0.111.0: people may use it in Movies (a style for their series) */
  movies?: boolean;
  fits: { id: string; name: string }[] }
export interface LoraList { loras: Lora[]; families: Record<string, string> }

/** The owner's ComfyUI workflows (0.67.0, Settings -> Models -> Workflows). */
export type WorkflowInputKind = "image" | "audio" | "video" | "text" | "seed" | "number" | "boolean" | "choice";
export interface WorkflowInput { key: string; node: string; input: string; kind: WorkflowInputKind; title: string;
  default: unknown; on: boolean; label: string; description: string; min?: number; max?: number; step?: number;
  integer?: boolean; options?: (string | number)[] }
export interface WorkflowMissing { node: string; class_type: string; input: string; file: string; folder: string | null;
  url: string | null; dest: string | null; can_download: boolean; download: DownloadState | null }
export interface Workflow { id: string; name: string; description: string; created: number; updated: number;
  source: { file: string; format: "editor" | "api" }; inputs: WorkflowInput[];
  /** null: ComfyUI did not answer, so what it needs is not known now */
  ready: boolean | null; unknown: string[]; missing: WorkflowMissing[];
  wrong: { node: string; class_type: string; input: string; value: unknown; choices: string[] }[];
  outputs: { node: string; class_type: string; title: string }[] }
export interface WorkflowList { workflows: Workflow[]; comfy: boolean }

/** LoRA training (0.50.0): a run, as the list and the editor see it. */
export type TrainingState = "draft" | "captioning" | "preparing" | "queued" | "training" | "done" | "failed" | "cancelled";
export interface TrainingProgress { what: "captions" | "download" | "queue" | "training" | "stopping"; done?: number;
  total?: number; repo?: string; step?: number; loss?: number | null; eta_s?: number | null; log?: string[] }
export interface TrainingRun { id: string; name: string; trigger: string; kind: "person" | "thing" | "style";
  steps: number; rank: number; base: string; state: TrainingState; error: string; created: number; started?: number;
  ended?: number; lora: string | null; images?: number; log?: string[]; progress?: TrainingProgress | null;
  /** Bytes on disk (the list). */
  size?: number;
  /** What it trains on (0.56.0): "FLUX.2 klein 4B" or "9B" (0.61.0), or an SDXL model such as "RealVisXL V5.0
   *  (SDXL)". */
  base_label?: string; checkpoint?: string; checkpoint_name?: string;
  /** 0.70.0: the category its LoRAs get (absent: made before, by what it learns). */
  category?: string }
export interface TrainingDetail extends TrainingRun {
  images_list: { name: string; caption: string; v: number }[];
  checkpoints: { step: number; file: string; size: number }[];
  samples: { step: number; n: number; path: string }[];
  /** What Free space gives back: checkpoints, ai-toolkit's optimizer state and caches. */
  freeable: number;
  /** The checkpoint Continue goes on from (a stopped run, or a finished one given more steps); null when it cannot. */
  resume_step: number | null }
export interface TrainingOverview { service: { ok: boolean; busy: boolean; toolkit: boolean; ref: string } | null;
  runs: TrainingRun[]; base: { model: string; family: string; label: string; repo: string }; kinds: string[];
  /** What a new training can be based on: FLUX.2 klein 4B and 9B (0.61.0), then the SDXL models the Hub has
   *  (0.56.0). A klein base says the picture model its LoRA is used with, what a first start downloads and its
   *  licence; gated: the Hugging Face pages to accept it on (it needs a Hugging Face token too). */
  bases: TrainingBase[];
  min_images: number; max_images: number; can_caption: boolean;
  /** A Hugging Face token is set (0.61.0; Sign-ins for downloads or HF_TOKEN, 0.64.0): klein 9B is gated. */
  hf_token?: boolean }
export interface TrainingBase { id: string; label: string; family: string; lora_for?: string; download_gb?: number;
  licence?: string;
  /** The Hugging Face pages whose licences its training needs accepted (0.63.0: a list - 9B uncensored has two). */
  gated?: string[];
  /** What else to know about it (9B uncensored: its text encoder). */
  note?: string;
  /** Its picture model (lora_for) is downloaded, so the LoRA can be used. */
  ready?: boolean }

export interface ModelEntry { id: string; name: string; name_card?: string; description?: string; default?: boolean; installed: boolean;
  loaded?: boolean; downloads: DownloadState[]; capabilities?: string[]; kind?: string;
  files: { repo?: string; path?: string; url?: string; dest: string; size?: number; role?: string;
    /** Not installed yet: whether this file is here (0.62.0 - the others can be uploaded). */
    here?: boolean }[];
  server?: Record<string, unknown>; thinking?: { efforts?: string[]; default_effort?: string; default?: boolean };
  context_per_request?: number;
  /** Language models: what one chat may use now (Settings or the card), and what the model was trained for. */
  context_per_chat?: number; context_native?: number | null; parameter_size?: string;
  /** A downloaded model from the Hub's own list: the bytes Delete files gives back (files no other model uses). */
  freeable?: number; quantization?: string; aliases?: string[]; requires?: string[];
  /** How many of its files no other downloaded model uses (0.63.0: freeable is 0 for files a training links too). */
  own_files?: number;
  custom?: boolean; family?: string; abilities?: string[]; sdxl?: SdxlSettings; architecture?: string;
  /** Sound models: where they run (the card through ComfyUI, or the CPU speech service) and what they speak. */
  engine?: "comfy" | "speech" | "dialogue"; languages?: string[];
  /** Sampling per mode (instruct = without thinking): the card's, the family's, or set in Settings (sampling_own). */
  sampling?: Partial<Record<"instruct" | "thinking", Sampling>>; sampling_card?: Partial<Record<"instruct" | "thinking", Sampling>>;
  sampling_own?: boolean; thinking_mode?: "on" | "off";
  source?: { repo?: string; url?: string; file?: string; added?: string; site?: "huggingface" | "civitai" | "upload";
    nsfw?: boolean; base?: string; version_id?: number } }

export interface Sampling { temperature?: number; top_p?: number; top_k?: number; min_p?: number; presence_penalty?: number;
  repeat_penalty?: number }

/** GET /hub/api/models/hf/search: GGUF repositories matching some words. */
export interface HFSearchHit { repo: string; downloads: number; likes: number; updated: string | null; gated: boolean }

/** GET /hub/api/models/images/lookup: what an SDXL link points at. */
export interface ImageOption { key: string; label: string; size: number; supported: boolean | null; reason: string;
  base: string; preset: string; vpred?: boolean; file?: { name: string; url: string; sha256: string } }
export interface ImageLookup { site: "hf" | "civitai"; url: string; title: string; nsfw: boolean | null;
  creator: string | null; options: ImageOption[]; pick: string | null;
  suggested: { id: string; name: string; preset: string }; freeDisk: number; tokens: { hf: boolean; civitai: boolean } }

/** GET /hub/api/models/hf: a Hugging Face repository's GGUF files, grouped. */
export interface HFChoice { key: string; label: string; split: boolean; size: number; files: { path: string; size: number }[];
  /** 0.113.0: bytes of its parts llama.cpp reads from the disk, not the card (Qwen4's n-gram table) */
  disk?: number }
export interface HFLookup { repo: string; url: string; choices: HFChoice[];
  mmproj: { path: string; size: number; label: string }[];
  meta: { architecture?: string | null; context_length?: number | null; parameters?: number | null;
    tools?: boolean | null; thinking?: boolean | null;
    /** 0.113.0: the llama.cpp build the architecture needs, and the one the Hub's .env names (null: unknown) */
    llama_needs?: number; llama_build?: number | null;
    /** where llama_build comes from (0.115.2): the running llm container, or the Hub's .env as it was when it started */
    llama_from?: "llm" | "env";
    /** 0.113.0: what one token adds to the KV cache (elements of its type), in how many of the layers */
    kv_per_token?: number; kv_layers?: number; layers?: number;
    /** 0.113.0: a mixture of experts - the layers with routed experts, the first of them, their share of the weights */
    moe?: { layers: number; first: number; share: number } };
  suggested: { id: string; name: string }; freeDisk: number; vram: number;
  /** 0.113.0: the VM's memory, for experts kept in RAM (0: unknown) */
  ram?: number }
export interface ModelsData { llm: ModelEntry[]; aux: ModelEntry[]; comfy: ModelEntry[]; audio?: ModelEntry[];
  video?: ModelEntry[]; /** 3D models from a picture (0.67.0) */ model3d?: ModelEntry[]; current: string | null;
  defaults: { default: string; fallback_alias: string; preload: boolean }; sdxl?: SdxlChoices }

export interface ApiKey { id: number; name: string; prefix: string; priority: string; allowed_ips: string;
  away: number; created_at: string; last_used: string | null; enabled: number }

/** A skill (0.23.0): yours, one the family shared, or the Hub's own; named by its ref ("<name>", "@<id>/<name>",
 *  "hub/<name>"). */
export interface Skill { ref: string; name: string; title: string; description: string; files: string[]; size: number;
  kind: "owner" | "person" | "hub"; owner_id: number | null; mine: boolean; shared: boolean; builtin: boolean;
  updated: string; by: string;
  category?: string;     // 0.41.0: as its owner set it; "" or none = no category
  admin_only?: boolean;  // 0.47.0: the owner's skill in "internal" - never shared, never seen by anyone else
  questions?: SkillQuestion[] }   // 0.43.0: asked on a card in the message box when the skill is chosen
/** What skill_propose shows in the chat: a skill the assistant made, to add with Add skill. */
export interface SkillCardData { draft: string; name: string; title: string; description: string; files: string[];
  size: number; replaces: boolean; ref: string }
export interface SkillDraft extends SkillCardData { text: string; added: number | null; expires: number }
export interface MemoryFile { path: string; title: string; size: number }
export interface McpStatus { name: string; transport: string; enabled: boolean; trusted: boolean; review?: boolean;
  status: string; error: string; server: { name?: string; version?: string };
  tools: { name: string; agent_name: string; description: string; only_looks?: boolean; files?: string[] }[] }
export interface McpServerConfig { name: string; transport: "http" | "stdio"; url?: string; headers?: Record<string, string>;
  command?: string; env?: Record<string, string>; enabled: boolean; trusted?: boolean; review?: boolean; timeout_s?: number }
/** A value a server's page leaves to the reader (0.86.0): the placeholder in a header, the environment or the URL -
 *  or, with placeholder null, the whole value. */
export interface McpNeed { where: "header" | "env" | "url"; key: string; placeholder: string | null; label: string;
  optional?: boolean; secret?: boolean; help?: string }
/** A server read from a pasted configuration, or one from the catalog (0.86.0). */
export interface McpFound { config: McpServerConfig; needs: McpNeed[]; notes: string[]; problem: string | null;
  same_as: string | null }
export interface McpCatalogEntry { id: string; name: string; about: string; docs: string; checked: string;
  added: string | null; found: McpFound }

export interface Library { id: number; name: string; description: string; docs: number; ready: number; busy: number;
  errors: number; bytes: number; pages: number; created_at: string }
export interface LibraryDoc { id: number; library_id: number; filename: string; sha: string; mime: string; size: number;
  pages: number; chunks: number; status: string; progress: number; error: string | null; created_at: string;
  indexed_at: string | null }
export interface LibraryHit { doc_id: number; filename: string; page: number; text: string; score: number;
  image: string | null; via: string[] }

/** note (0.132.1): why the Hub does not open it - a link, a name that is not UTF-8. */
export interface TreeEntry { path: string; dir: boolean; size: number; modified: number; note?: string }
/** cut: a folder ("" the whole) -> how many more are in it than are listed (0: it was not looked into); files: how many
 *  there are in all. Asked with have=sig, only { same: true } comes back while nothing has changed. */
/** What the owner should hear of (0.133.0): a disk that runs low, a backup that was not made, damaged settings. */
export interface Notice { id: string; level: "fault" | "act"; text: string }

export interface TreeData { root: string; projectId: number | null; entries: TreeEntry[]; cut: Record<string, number>;
  files: number; sig: string; same?: boolean }
/** text null and not binary: text too big to show. */
export interface FileData { path: string; size: number; mime: string; text: string | null; binary: boolean }
export interface Revision { rev: number; author: string; origin: string; message: string; createdAt: string;
  fileCount: number; files: { path: string; deleted: boolean }[] }

export type Settings = Record<string, Record<string, any>>;

/** A project's own files' folder (0.40.0; a clone of its repository since 0.84.0), or "" for a project from before
 *  that keeps everything in one folder. */
export const syncFolderOf = (p: Project): string => {
  const f = p.settings?.sync_folder;
  return f && f !== "." ? f : "";
};

/** The files folder's name the Hub makes from a project's name: letters, digits, _ - and . (a space becomes -). */
export const folderFromName = (s: string): string =>
  s.trim().replace(/\s+/g, "-").replace(/[^\p{L}\p{N}_.-]/gu, "").replace(/^[.-]+|[.-]+$/g, "").slice(0, 60)
    .replace(/[.-]+$/g, "");

/** The latest answers to each skill's questions in a chat's messages (0.43.0): skill ref -> its answers. */
export function answeredIn(messages: { role: string; content: Block[] }[]): Record<string, AnswerItem[]> {
  const out: Record<string, AnswerItem[]> = {};
  for (const m of messages) {
    if (m.role !== "user") continue;
    for (const b of m.content) if (b.type === "answers" && b.skill) out[b.skill] = b.items;
  }
  return out;
}

/** 0.117.0: a page from a chat's or a project's folder, run in a new tab with its scripts on - through a signed link
 * that serves the folder as a site in an opaque origin (no cookie, no storage, no Hub API: code a model wrote runs as
 * nobody). The tab opens on the click itself, so no pop-up blocker stops it, and is sent on once the link is there. */
export const RUNS_IN_TAB = /\.html?$/i;
export async function runInTab(folder: { kind: string; id: number }, path: string, before?: () => Promise<unknown>) {
  const w = window.open("", "_blank");
  if (w) w.opener = null;
  try {
    if (before) await before();
    const { base } = await api<{ base: string }>(`/hub/api/folders/${folder.kind}/${folder.id}/site`);
    const url = base + path.split("/").map(encodeURIComponent).join("/");
    if (w) w.location.href = url;
    else window.open(url, "_blank", "noopener");
  } catch (e) {
    w?.close();
    throw e;
  }
}
