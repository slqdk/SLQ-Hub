/** Talk (0.130.0): a live conversation in a chat, in English. The microphone is heard here - when you pause
 *  (hands-free) or while you hold the button (push to talk) - each turn goes to the Hub to be heard (speech
 *  recognition on its CPU), its words are sent as the chat's next message, and the answer is said sentence by
 *  sentence as it streams in (Pocket TTS, also on the CPU). Talking over its voice stops the voice; words heard
 *  while it is still thinking become the next message, which the chat page sends in place of the turn at work
 *  (0.130.1: a cough, a click or the room no longer throws an answer away). */
import { api } from "./api";

export type TalkState = "starting" | "readying" | "listening" | "hearing" | "sending" | "thinking" | "speaking";
export type TalkMode = "hands-free" | "push";
export interface TalkTimes {
  heard?: number;          // the turn's words back from the Hub, seconds after it ended
  firstWords?: number;     // the answer's first words streaming in
  firstSound?: number;     // the first sentence playing
}
export interface TalkStatus { ready: boolean; missing: string[]; ear: { id: string; name: string } | null;
  voice: { id: string; name: string; voices: string[] } | null;
  /** Talk with Haru (0.131.0): its models and whether one is downloaded, and Haru's card as the Hub has it. */
  haru?: { ready: boolean; missing: string; models: { id: string; name: string; installed: boolean }[];
    card: { name: string; gender: "female" | "male"; persona: string; relationship: string; situation: string } } }
/** A turn heard: when it ended (performance.now) and what its words took - carried to a new chat's page. */
export interface TalkTurn { ended: number; times: TalkTimes }

interface Events {
  state(s: TalkState): void;
  heard(text: string, turn: TalkTurn): Promise<string | null>;  // send it as the chat's next message (in place
                                                                // of a turn still at work): the turn that answers
                                                                // it (null: none to say here)
  times(t: TalkTimes): void;
  error(message: string): void;
  level?(db: number): void;                // the microphone's loudness, for the meter
}

const RATE = 16000;
const FRAME = 320;                         // 20 ms at 16 kHz
const PREROLL = 20;                        // frames kept before speech starts (0.4 s)
const START = 4;                           // loud frames in a row that start a turn (80 ms)
const BARGE = 13;                          // ... while it speaks (0.26 s, louder too): you spoke over it
const TAIL_MS = 400;                       // after its voice: its last syllable may still be in the room
const MIN_VOICED = 15;                     // a turn with less than 0.3 s of voice is a cough or a click
const MAX_FRAMES = 30 * 50;                // a turn is at most 30 s
const SAY_CHARS = 220;                     // a sentence longer than this is said in parts
const SAY_FIRST = 100;                     // ... the answer's first one sooner: the first sound comes quicker

/** The worklet that hands the microphone's samples to the page (an AudioWorklet from a Blob; a ScriptProcessor
 *  where that is refused). */
export const WORKLET = `class SlqTalk extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("slq-talk", SlqTalk);`;

/** A low-pass filter for `rate` that keeps speech (below 7 kHz) and takes away what 16 kHz cannot hold (a windowed
 *  sinc, Blackman): without it, sounds above 8 kHz would come back as noise in the speech. */
export function lowpassTaps(rate: number, cutoff = 7000, n = 63): Float32Array {
  const t = new Float32Array(n);
  const m = (n - 1) / 2;
  const fc = Math.min(cutoff, rate / 2) / rate;
  let sum = 0;
  for (let i = 0; i < n; i++) {
    const k = i - m;
    const sinc = k === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * k) / (Math.PI * k);
    const w = 0.42 - 0.5 * Math.cos((2 * Math.PI * i) / (n - 1)) + 0.08 * Math.cos((4 * Math.PI * i) / (n - 1));
    t[i] = sinc * w;
    sum += t[i];
  }
  for (let i = 0; i < n; i++) t[i] /= sum;
  return t;
}

/** The microphone's samples at its own rate, as 16 kHz samples (or `target`'s: Haru takes 24 kHz, 0.131.0): filtered,
 *  then read in between (linearly). Fed block by block; what one block leaves over is used with the next. */
export class Resampler {
  private step: number;
  private taps: Float32Array;
  private hist: Float32Array;              // the last samples before this block, for the filter
  private last = 0;                        // the previous block's last filtered sample
  private pos = 0;                         // where the next output sample is, in this block (-1 to 0: before it)

  constructor(rate: number, target = RATE) {
    this.step = rate / target;
    this.taps = rate > target ? lowpassTaps(rate, 7000 * target / RATE) : new Float32Array([1]);
    this.hist = new Float32Array(this.taps.length - 1);
  }

  push(x: Float32Array): Float32Array {
    const n = this.taps.length;
    const buf = new Float32Array(this.hist.length + x.length);
    buf.set(this.hist);
    buf.set(x, this.hist.length);
    const y = new Float32Array(x.length);
    for (let i = 0; i < x.length; i++) {
      let acc = 0;
      for (let k = 0; k < n; k++) acc += this.taps[k] * buf[i + k];
      y[i] = acc;
    }
    this.hist = buf.slice(buf.length - (n - 1));
    const out: number[] = [];
    let pos = this.pos;
    while (pos <= y.length - 1) {
      const i = Math.floor(pos);
      const a = i < 0 ? this.last : y[i];
      const b = i + 1 < y.length ? y[i + 1] : a;
      out.push(a + (b - a) * (pos - i));
      pos += this.step;
    }
    this.pos = pos - y.length;
    if (y.length) this.last = y[y.length - 1];
    return Float32Array.from(out);
  }
}

/** 16-bit PCM mono WAV of 16 kHz samples. */
export function wavOf(samples: Float32Array): Blob {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const w = (at: number, s: string) => { for (let i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVEfmt "); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}

/** The part of an answer that is said: fenced code left out (and anything after a fence that is still open). */
export function sayable(text: string): string {
  let out = "";
  let rest = text;
  for (;;) {
    const open = rest.indexOf("```");
    if (open < 0) return out + rest;
    out += rest.slice(0, open) + " ";
    const close = rest.indexOf("```", open + 3);
    if (close < 0) return out;                     // still open: wait for the rest
    rest = rest.slice(close + 3);
  }
}

/** A full stop that ends an abbreviation or an initial, not a sentence ("Dr. Hansen", "e.g. this", "J. R."). */
const ABBREVIATION = /(?:^|[\s(])(?:mr|mrs|ms|dr|st|jr|sr|prof|vs|etc|approx|ca|e\.g|i\.e)\.$/i;
const INITIAL = /(?:^|[\s(])[A-Z]\.$/;
const notAnEnd = (text: string, i: number) => text[i] === "."
  && (ABBREVIATION.test(text.slice(Math.max(0, i - 7), i + 1)) || INITIAL.test(text.slice(Math.max(0, i - 2), i + 1)));

/** Whole sentences in `text` from `from`: [sentences, where the next one starts]. `done`: the rest is one too.
 *  A sentence longer than SAY_CHARS (the answer's first: SAY_FIRST) is cut at a comma, else at a space. */
export function sentences(text: string, from: number, done: boolean): [string[], number] {
  const out: string[] = [];
  let pos = from;
  const end = /[.!?…;](?=\s)|\n/g;
  for (;;) {
    const limit = from === 0 && !out.length ? SAY_FIRST : SAY_CHARS;
    end.lastIndex = pos;
    let m = end.exec(text);
    while (m && notAnEnd(text, m.index)) m = end.exec(text);
    let cut = m ? m.index + 1 : -1;
    if (cut < 0 || cut - pos > limit) {            // a long one: at a comma or a space within reach
      if (text.length - pos <= limit) break;
      const part = text.slice(pos, pos + limit);
      const comma = part.lastIndexOf(", ");
      const space = part.lastIndexOf(" ");
      cut = pos + (comma > 40 ? comma + 1 : space > 40 ? space + 1 : limit);
    }
    const s = text.slice(pos, cut).trim();
    pos = cut;
    if (/[\p{L}\p{N}]/u.test(s)) out.push(s);
  }
  if (done) {
    const s = text.slice(pos).trim();
    if (/[\p{L}\p{N}]/u.test(s)) out.push(s);
    pos = text.length;
  }
  return [out, pos];
}

type Clip = { text: string; audio?: Promise<AudioBuffer | null> };

export class Talk {
  mode: TalkMode;
  voice: string;
  private ev: Events;
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private nodes: AudioNode[] = [];
  private stopped = false;
  private state: TalkState = "starting";
  // the microphone, at 16 kHz
  private resampler: Resampler | null = null;
  private pending = new Float32Array(0);   // samples not yet a whole frame
  private ring: Float32Array[] = [];       // the frames before a turn starts
  private turn: Float32Array[] = [];
  private loud = 0;                        // loud frames in a row
  private quiet = 0;                       // quiet frames in a row, inside a turn
  private voiced = 0;
  private inTurn = false;
  private floor = -60;                     // the room's noise, dB
  private holding = false;                 // push to talk: the button is held
  // 0.130.2: talking stops its voice (hands-free) only when asked - a headset. Chrome takes only a call's audio out
  // of the microphone, not the page's own sound: from a speaker its voice came back and stopped it in 0.3 s (chat
  // 362), so without this it does not listen while it speaks (Stop ends its voice).
  overTalk = false;
  echo = "";                               // what the browser says it cancels (echoCancellation: "all" from Chrome 141)
  private quietUntil = 0;                  // performance.now() until which its voice's tail may still be heard
  private frames = 0;
  private hearing = false;                 // a turn's words are on their way back from the Hub
  // the chat (0.130.1): read by the model before anything is said (TalkBar asks the Hub; a turn waits for it)
  private isReady = true;
  private readyWaiters: (() => void)[] = [];
  // the answer
  private runId = "";
  private said = 0;                        // where the next sentence starts in the answer's sayable text
  private queue: Clip[] = [];
  private playing: AudioBufferSourceNode | null = null;
  private pumping = 0;                     // the gen whose next() waits for its sound (0: none)
  private answerDone = false;
  private posting = false;                 // the words are being sent as the chat's next message
  private gen = 0;                         // a new answer or an interruption makes older sound stale
  private times: TalkTimes = {};
  private turnEnded = 0;                   // when the last turn ended (performance.now)
  private wordsAt = 0;

  constructor(ev: Events, mode: TalkMode, voice: string) {
    this.ev = ev;
    this.mode = mode;
    this.voice = voice;
  }

  async start(): Promise<void> {
    this.set("starting");
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error("The browser gives the microphone only to a page opened over https: open the Hub at its https "
        + "address.");
    }
    this.ctx = new AudioContext();
    await this.ctx.resume();
    // "all": the browser takes everything it plays out of the microphone, the page's voice too (Chrome 141; true
    // elsewhere - a boolean constraint takes a non-empty string as true)
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: "all", noiseSuppression: true,
      autoGainControl: true, channelCount: 1 } as unknown as MediaTrackConstraints });
    if (this.stopped) return this.stop();
    const got = this.stream.getAudioTracks()[0]?.getSettings() as Record<string, unknown> | undefined;
    this.echo = String(got?.echoCancellation ?? "");
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.resampler = new Resampler(this.ctx.sampleRate);
    const take = (x: Float32Array) => this.samples(x);
    // A node is only run when the speakers pull it: it goes to them through a muted gain (it adds no sound).
    const mute = this.ctx.createGain();
    mute.gain.value = 0;
    mute.connect(this.ctx.destination);
    try {
      const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
      await this.ctx.audioWorklet.addModule(url);
      URL.revokeObjectURL(url);
      const node = new AudioWorkletNode(this.ctx, "slq-talk");
      node.port.onmessage = (e) => take(e.data as Float32Array);
      src.connect(node).connect(mute);
      this.nodes = [src, node, mute];
    } catch {
      const node = this.ctx.createScriptProcessor(2048, 1, 1);    // (deprecated, but everywhere)
      node.onaudioprocess = (e) => take(new Float32Array(e.inputBuffer.getChannelData(0)));
      src.connect(node).connect(mute);
      this.nodes = [src, node, mute];
    }
    this.update();
  }

  stop(): void {
    this.stopped = true;
    this.silence();
    for (const n of this.nodes) n.disconnect();
    this.nodes = [];
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.ctx?.close().catch(() => undefined);
    this.ctx = null;
  }

  setMode(mode: TalkMode): void {
    this.mode = mode;
    this.resetTurn();
    this.resume();
  }

  /** Whether the chat has been read by its model (0.130.1): until then a turn heard waits before it is sent. */
  setReady(ready: boolean): void {
    this.isReady = ready;
    if (ready) this.readyWaiters.splice(0).forEach((go) => go());
    this.update();
  }

  /** Push to talk: the button is pressed (its voice stops) or let go (the turn is sent). */
  hold(down: boolean): void {
    if (this.mode !== "push" || this.stopped) return;
    if (down && !this.holding) {
      this.holding = true;
      if (this.playing) this.dropAnswer();
      this.resetTurn();
      this.inTurn = true;
      this.update();
    } else if (!down && this.holding) {
      this.holding = false;
      void this.endTurn();
    }
  }

  /** The answer of a turn so far (its text, as streamed); done: the turn has ended. Only the turn that answers
   *  what was said is said aloud - not one started by writing. */
  feed(runId: string, text: string, done: boolean): void {
    if (this.stopped || !runId || runId !== this.runId || this.answerDone) return;
    const say = sayable(text);
    if (say.trim() && !this.wordsAt) {
      this.wordsAt = performance.now();
      this.times.firstWords = (this.wordsAt - this.turnEnded) / 1000;
      this.ev.times({ ...this.times });
    }
    const [parts, next] = sentences(say, this.said, done);
    this.said = next;
    for (const p of parts) this.enqueue(p);
    if (done) this.answerDone = true;
    this.update();
  }

  /** A turn heard on the page before (a new chat's first words: sending them opened the chat's own page). */
  continueWith(text: string, turn: TalkTurn): void {
    if (this.stopped) return;
    this.turnEnded = turn.ended;
    this.times = { ...turn.times };
    this.wordsAt = 0;
    this.ev.times({ ...this.times });
    void this.answer(text);
  }

  /** Whether the answer of this turn is said here (it is not also read aloud another way). */
  owns(runId: string): boolean {
    return !!runId && runId === this.runId;
  }

  /** Say a sentence now, outside a turn (the voice's sample). */
  sample(text: string): void {
    this.silence();
    this.runId = "";
    this.answerDone = true;
    this.enqueue(text);
  }

  // ------------------------------------------------------------ hearing
  private samples(x: Float32Array) {
    if (this.stopped || !this.resampler) return;
    const out = this.resampler.push(x);
    const all = new Float32Array(this.pending.length + out.length);
    all.set(this.pending);
    all.set(out, this.pending.length);
    let at = 0;
    for (; at + FRAME <= all.length; at += FRAME) this.frame(all.slice(at, at + FRAME));
    this.pending = all.slice(at);
  }

  private frame(f: Float32Array) {
    let sum = 0;
    for (let i = 0; i < f.length; i++) sum += f[i] * f[i];
    const db = Number.isFinite(sum) ? 10 * Math.log10(sum / f.length + 1e-10) : -100;
    if (++this.frames % 5 === 0) this.ev.level?.(db);    // ten times a second is enough for a meter
    if (this.mode === "push") {
      if (this.holding && this.inTurn) {
        this.turn.push(f);
        if (this.turn.length >= MAX_FRAMES) this.hold(false);
      }
      return;
    }
    // hands-free: while its voice plays (and just after), the microphone may hear it - not a turn, unless talking over
    // it was asked for (a headset)
    const speaking = this.playing !== null;
    if (!this.inTurn && (speaking && !this.overTalk || performance.now() < this.quietUntil)) {
      this.loud = 0;
      this.ring = [];
      return;
    }
    // the room's noise floor follows quiet frames down fast and up slowly
    if (!this.inTurn) this.floor = db < this.floor ? db : Math.min(this.floor + 0.05, -20);
    const threshold = speaking ? Math.max(this.floor + 18, -40) : Math.max(this.floor + 12, -52);
    const isLoud = db > threshold;
    if (!this.inTurn) {
      this.ring.push(f);
      if (this.ring.length > PREROLL) this.ring.shift();
      this.loud = isLoud ? this.loud + 1 : 0;
      if (this.loud >= (speaking ? BARGE : START)) {
        if (speaking) this.dropAnswer();          // talked over: the voice stops (the chat keeps the answer)
        this.inTurn = true;
        this.turn = [...this.ring];
        this.voiced = this.loud;
        this.quiet = 0;
        this.ring = [];
        this.update();
      }
      return;
    }
    this.turn.push(f);
    if (isLoud) {
      this.voiced++;
      this.quiet = 0;
    } else {
      this.quiet++;
    }
    if (this.quiet >= 40 || this.turn.length >= MAX_FRAMES) this.endTurn();     // 0.8 s of quiet ends a turn
  }

  private resetTurn() {
    this.inTurn = false;
    this.turn = [];
    this.ring = [];
    this.loud = this.quiet = this.voiced = 0;
  }

  private async endTurn() {
    const frames = this.turn;
    const voiced = this.mode === "push" ? frames.length : this.voiced;
    this.resetTurn();
    if (voiced < MIN_VOICED) {                       // a cough or a click: the answer at work goes on
      this.resume();
      return;
    }
    const all = new Float32Array(frames.length * FRAME);
    frames.forEach((f, i) => all.set(f, i * FRAME));
    const ended = performance.now();
    this.hearing = true;
    this.update();
    const form = new FormData();
    form.append("file", wavOf(all), "turn.wav");
    try {
      const r = await api<{ text: string }>("/hub/api/talk/hear", { form });
      this.hearing = false;
      if (this.stopped) return;
      const text = r.text.trim();
      if (!/[\p{L}\p{N}]/u.test(text)) {          // no words in it: as a cough
        this.resume();
        return;
      }
      this.turnEnded = ended;
      this.times = { heard: (performance.now() - ended) / 1000 };
      this.wordsAt = 0;
      this.ev.times({ ...this.times });
      await this.answer(text);
    } catch (e) {
      this.hearing = false;
      this.ev.error((e as Error).message);
      this.resume();
    }
  }

  /** The words of a turn go to the chat - once it has been read (setReady) - and the turn that answers them is said.
   *  An answer not yet said is not said any more: the chat page sends the words in place of its turn. */
  private async answer(text: string) {
    this.dropAnswer();
    this.posting = true;
    this.update();
    if (!this.isReady) await new Promise<void>((go) => this.readyWaiters.push(go));
    if (this.stopped) return;
    const run = await this.ev.heard(text, { ended: this.turnEnded, times: { ...this.times } });
    this.posting = false;
    if (this.stopped) return;
    if (run) {
      this.runId = run;                         // its answer is fed from the start: nothing streamed is lost
      this.said = 0;
      this.answerDone = false;
    }
    this.update();
  }

  /** The person is talking, or their words are on their way back: nothing is said meanwhile. */
  private userTalking(): boolean {
    return this.inTurn || this.hearing;
  }

  /** A turn that came to nothing (a cough, no words): what was held back is said now. */
  private resume() {
    this.update();
    if (!this.playing && this.queue.length && this.pumping !== this.gen) void this.next();
  }

  // ------------------------------------------------------------ speaking
  /** The answer at work is not said (any more): its voice stops, and its later sentences are not fetched. */
  private dropAnswer() {
    this.silence();
    this.answerDone = true;
    this.runId = "";
    this.update();
  }

  /** Stop what is said and forget the sentences still to come. */
  private silence() {
    this.gen++;
    this.queue = [];
    if (this.playing) {
      this.playing.onended = null;
      try { this.playing.stop(); } catch { /* already over */ }
      this.playing = null;
      this.quietUntil = performance.now() + TAIL_MS;
    }
  }

  /** Stop: its voice ends here (the answer goes on being written in the chat). */
  stopVoice(): void {
    if (this.playing || this.queue.length) this.dropAnswer();
  }

  private enqueue(text: string) {
    const clip: Clip = { text };
    this.queue.push(clip);
    this.fetchAhead();
    if (!this.playing && this.pumping !== this.gen && !this.userTalking()) void this.next();   // one at a time
  }

  private fetchAhead() {
    for (const c of this.queue.slice(0, 2)) if (!c.audio) c.audio = this.fetch(c.text, this.gen);
  }

  private async fetch(text: string, gen: number): Promise<AudioBuffer | null> {
    try {
      const res = await fetch("/hub/api/talk/say", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, voice: this.voice }) });
      if (!res.ok) {
        let why = `HTTP ${res.status}`;
        try { why = (await res.json()).detail ?? why; } catch { /* not JSON */ }
        if (gen === this.gen && res.status !== 400) this.ev.error(String(why));
        return null;
      }
      const data = await res.arrayBuffer();
      if (gen !== this.gen || !this.ctx) return null;
      return await this.ctx.decodeAudioData(data);
    } catch (e) {
      if (gen === this.gen) this.ev.error((e as Error).message);
      return null;
    }
  }

  private async next(): Promise<void> {
    const clip = this.queue[0];
    if (!clip) {
      this.playing = null;
      this.pumping = 0;
      this.update();
      return;
    }
    const gen = this.gen;
    this.pumping = gen;
    clip.audio ??= this.fetch(clip.text, gen);
    const buf = await clip.audio;
    if (gen !== this.gen || this.stopped) return;     // stale: silence() began a new gen (and maybe a new next())
    this.pumping = 0;
    if (this.userTalking()) return;                   // held back until the turn is heard (resume() or dropped)
    this.queue.shift();
    this.fetchAhead();
    if (!buf || !this.ctx) return this.next();
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.ctx.destination);
    src.onended = () => {
      if (this.playing === src) {
        this.playing = null;
        this.quietUntil = performance.now() + TAIL_MS;
        void this.next();
      }
    };
    this.playing = src;
    this.update();
    if (this.times.firstSound === undefined && this.turnEnded) {
      this.times.firstSound = (performance.now() - this.turnEnded) / 1000;
      this.ev.times({ ...this.times });
    }
    src.start();
  }

  /** What the bar shows, from what is going on. */
  private update() {
    if (this.stopped || this.state === "starting" && !this.ctx) return;
    const answering = this.posting || (!!this.runId && !this.answerDone) || this.queue.length > 0;
    this.set(this.inTurn ? "hearing"
      : this.hearing ? "sending"
      : this.playing ? "speaking"
      : answering ? (this.posting && !this.isReady ? "readying" : "thinking")
      : this.isReady ? "listening" : "readying");
  }

  private set(s: TalkState) {
    if (this.state === s) return;
    this.state = s;
    this.ev.state(s);
  }
}

export function talkStatus(): Promise<TalkStatus> {
  return api<TalkStatus>("/hub/api/talk");
}
