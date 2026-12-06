/** Talk with Haru (0.131.0): a voice conversation with Haru-4B, a model that listens and speaks at the same time.
 *  The microphone goes to the Hub over a WebSocket as 24 kHz 16-bit PCM, 40 ms at a time; the Hub relays it to Haru on
 *  the card, and Haru's frames (133 ms each) come back and are played as they come, a little ahead in a queue, with
 *  the text it begins to say in each. When it ends, the chat keeps both sides (the Hub hears the user's words).
 *  0.131.1: the microphone as it is, as speech.cpp's own page takes it (Haru needs headphones anyway): no echo
 *  cancellation, noise suppression or automatic gain - those put the system's audio in its call mode. Chat 369 had no
 *  sound of Haru's; the page now counts what it receives and plays (sound()), and the hang-up sends it to the Hub. */
import { Resampler, WORKLET } from "./talk";

export const HARU_RATE = 24000;
const PIECE = 960;                       // samples sent at a time: 40 ms
const LEAD = 0.15;                       // s: Haru's sound is played this far ahead of now (a gap when it is late)
const AHEAD_MAX = 1.0;                   // s: queued further ahead than this, a frame is dropped (after a stall)

export type HaruState = "idle" | "starting" | "waiting" | "loading" | "talking" | "ending" | "saving" | "done"
  | "failed";
/** What the page did with Haru's sound (0.131.1): frames received and played, how loud, and the output's state. */
export interface HaruSound { framesIn: number; played: number; dropped: number; late: number; peakDb: number;
  lastDb: number; state: string; states: string[]; rate: number; outputLatency: number | null }
export interface HaruCard { name: string; gender: "female" | "male"; persona: string; relationship: string;
  situation: string }
export interface HaruWait { position: number; loading: boolean; busy: string[] }

interface Events {
  state(s: HaruState): void;
  waiting(w: HaruWait): void;
  started(info: { name: string; model: string; maxSeconds: number; heard: boolean }): void;
  text(piece: string): void;                            // Haru's words as they come
  heard(line: { text: string; at: number }): void;      // the user's, heard by the Hub
  ended(why: string, seconds: number): void;
  saved(messageId: number | null, lines: number): void;
  error(message: string): void;
  level?(db: number): void;
}

const db = (x: number) => (x > 0 ? Math.max(-120, 20 * Math.log10(x)) : -120);

/** Two short beeps on `ctx` (a context of its own when none is given): does the page's sound reach the ears? */
export function testSound(ctx?: AudioContext | null): void {
  const own = !ctx;
  const c = ctx ?? new AudioContext();
  void c.resume();
  const gain = c.createGain();
  gain.gain.value = 0.25;
  gain.connect(c.destination);
  [440, 660].forEach((hz, i) => {
    const o = c.createOscillator();
    o.frequency.value = hz;
    o.connect(gain);
    o.start(c.currentTime + 0.05 + i * 0.25);
    o.stop(c.currentTime + 0.25 + i * 0.25);
  });
  if (own) window.setTimeout(() => void c.close().catch(() => undefined), 1200);
}

export class HaruTalk {
  late = 0;                              // times Haru's sound came after its turn to play (a gap was heard)
  private framesIn = 0;
  private played = 0;
  private dropped = 0;
  private peak = 0;                      // the loudest sample of Haru's, of the whole call
  private recent: number[] = [];         // the peaks of its last 8 frames (about a second)
  private states: string[] = [];
  private ev: Events;
  private opts: { chatId: number; model: string; card: HaruCard };
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private nodes: AudioNode[] = [];
  private ws: WebSocket | null = null;
  private resampler: Resampler | null = null;
  private out = new Int16Array(PIECE);
  private filled = 0;
  private state: HaruState = "idle";
  private talking = false;               // "started" came and no hang-up yet: the microphone goes to Haru
  private playAt = 0;
  private playing = new Set<AudioBufferSourceNode>();
  private rate = HARU_RATE;
  private frames = 0;
  private closed = false;

  constructor(ev: Events, opts: { chatId: number; model: string; card: HaruCard }) {
    this.ev = ev;
    this.opts = opts;
  }

  async start(): Promise<void> {
    this.set("starting");
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error("The browser gives the microphone only to a page opened over https: open the Hub at its https "
        + "address.");
    }
    this.ctx = new AudioContext();
    const ctx = this.ctx;
    this.states.push(ctx.state);
    ctx.onstatechange = () => {
      if (this.states[this.states.length - 1] !== ctx.state) this.states.push(ctx.state);
      if (this.states.length > 8) this.states.splice(1, this.states.length - 8);
      if (ctx.state !== "running" && ctx.state !== "closed" && this.talking) void ctx.resume().catch(() => undefined);
    };
    await ctx.resume();
    // As it is (0.131.1), as speech.cpp's page has it: the model hears the voice unprocessed, and the system's audio
    // stays out of its call mode (headphones keep Haru from hearing itself)
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false,
      autoGainControl: false, channelCount: 1 } });
    if (this.closed) return this.stop();
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.resampler = new Resampler(this.ctx.sampleRate, HARU_RATE);
    const take = (x: Float32Array) => this.samples(x);
    const mute = this.ctx.createGain();       // a node runs only when the speakers pull it: through a muted gain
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
      const node = this.ctx.createScriptProcessor(2048, 1, 1);
      node.onaudioprocess = (e) => take(new Float32Array(e.inputBuffer.getChannelData(0)));
      src.connect(node).connect(mute);
      this.nodes = [src, node, mute];
    }
    if (this.closed) return this.stop();
    this.connect();
  }

  /** End the conversation: Haru hears the hang-up, and the chat keeps what was said. Before it started: the wait for
   *  the card is given up. */
  hangUp(): void {
    if (this.closed) return;
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "hang_up", sound: this.sound(), agent: navigator.userAgent.slice(0, 200) }));
      this.talking = false;
      this.set("ending");
    } else {
      this.stop();
      this.set("idle");
    }
  }

  /** What the page did with Haru's sound so far. */
  sound(): HaruSound {
    const lat = this.ctx && "outputLatency" in this.ctx ? Number(this.ctx.outputLatency) : NaN;
    return { framesIn: this.framesIn, played: this.played, dropped: this.dropped, late: this.late,
      peakDb: Math.round(db(this.peak)), lastDb: Math.round(db(Math.max(0, ...this.recent))),
      state: this.ctx?.state ?? "closed", states: [...this.states], rate: this.ctx?.sampleRate ?? 0,
      outputLatency: Number.isFinite(lat) ? Math.round(lat * 1000) / 1000 : null };
  }

  /** Two beeps through the conversation's own sound. */
  testSound(): void {
    testSound(this.ctx);
  }

  stop(): void {
    this.closed = true;
    this.talking = false;
    for (const s of this.playing) {
      try { s.stop(); } catch { /* over */ }
    }
    this.playing.clear();
    for (const n of this.nodes) n.disconnect();
    this.nodes = [];
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.ctx?.close().catch(() => undefined);
    this.ctx = null;
    if (this.ws && this.ws.readyState <= WebSocket.OPEN) this.ws.close();
    this.ws = null;
  }

  // ------------------------------------------------------------ the Hub
  private connect() {
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/hub/api/talk/haru`);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    let opened = false;
    ws.onopen = () => {
      opened = true;
      ws.send(JSON.stringify({ type: "start", chat_id: this.opts.chatId, model: this.opts.model, card: this.opts.card }));
      this.set("waiting");
    };
    ws.onmessage = (e) => {
      if (e.data instanceof ArrayBuffer) return this.play(e.data);
      let m: Record<string, unknown>;
      try { m = JSON.parse(String(e.data)); } catch { return; }
      switch (m.type) {
        case "waiting":
          this.set(m.loading ? "loading" : "waiting");
          this.ev.waiting({ position: Number(m.position ?? -1), loading: !!m.loading,
            busy: Array.isArray(m.busy) ? m.busy.map(String) : [] });
          break;
        case "started":
          this.rate = Number(m.sample_rate) || HARU_RATE;
          this.talking = true;
          this.set("talking");
          this.ev.started({ name: String(m.name ?? "Haru"), model: String(m.model ?? ""),
            maxSeconds: Number(m.max_seconds) || 0, heard: !!m.heard });
          break;
        case "text":
          this.ev.text(String(m.text ?? ""));
          break;
        case "heard":
          this.ev.heard({ text: String(m.text ?? ""), at: Number(m.at) || 0 });
          break;
        case "ended":
          this.talking = false;
          this.ev.ended(String(m.why ?? ""), Number(m.seconds) || 0);
          this.set("saving");
          this.closeMic();
          break;
        case "saved":
          this.ev.saved(typeof m.message_id === "number" ? m.message_id : null, Number(m.lines) || 0);
          this.set("done");
          break;
        case "error":
          this.ev.error(String(m.message ?? "Talk with Haru failed"));
          break;
      }
    };
    ws.onclose = () => {
      this.talking = false;
      if (this.closed) return;
      if (this.state !== "done") {
        if (!opened) {
          this.ev.error("The Hub did not take the conversation. Behind a proxy (Nginx Proxy Manager), turn on "
            + "Websockets Support for the Hub's host.");
        }
        this.set(this.state === "saving" || this.state === "ending" ? "done" : "failed");
      }
      this.stop();
    };
  }

  private closeMic() {
    this.stream?.getTracks().forEach((t) => t.stop());
  }

  // ------------------------------------------------------------ the microphone
  private samples(x: Float32Array) {
    if (!this.resampler || this.closed) return;
    const y = this.resampler.push(x);
    let sum = 0;
    for (let i = 0; i < y.length; i++) sum += y[i] * y[i];
    if (y.length && ++this.frames % 8 === 0) this.ev.level?.(10 * Math.log10(sum / y.length + 1e-10));
    if (!this.talking) {
      this.filled = 0;
      return;
    }
    for (let i = 0; i < y.length; i++) {
      const s = Math.max(-1, Math.min(1, y[i]));
      this.out[this.filled++] = s < 0 ? s * 0x8000 : s * 0x7fff;
      if (this.filled === PIECE) {
        if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(this.out.slice().buffer);
        this.filled = 0;
      }
    }
  }

  // ------------------------------------------------------------ Haru's voice
  private play(data: ArrayBuffer) {
    this.framesIn++;
    if (!this.ctx || data.byteLength < 2) return;
    const pcm = new Int16Array(data, 0, data.byteLength >> 1);
    const buf = this.ctx.createBuffer(1, pcm.length, this.rate);
    const ch = buf.getChannelData(0);
    let peak = 0;
    for (let i = 0; i < pcm.length; i++) {
      ch[i] = pcm[i] / 32768;
      peak = Math.max(peak, Math.abs(ch[i]));
    }
    this.peak = Math.max(this.peak, peak);
    this.recent.push(peak);
    if (this.recent.length > 8) this.recent.shift();
    const now = this.ctx.currentTime;
    if (this.playAt - now > AHEAD_MAX) {                  // after a stall: catch up rather than lag
      this.dropped++;
      return;
    }
    if (this.playAt < now + 0.01) {
      if (this.playAt > 0) this.late++;
      this.playAt = now + LEAD;
    }
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.ctx.destination);
    src.onended = () => this.playing.delete(src);
    this.playing.add(src);
    src.start(this.playAt);
    this.playAt += buf.duration;
    this.played++;
  }

  private set(s: HaruState) {
    if (this.state === s) return;
    this.state = s;
    this.ev.state(s);
  }
}
