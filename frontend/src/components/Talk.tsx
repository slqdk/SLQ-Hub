/** Talk (0.130.0): the bar above a chat's composer while you talk with the chat's model - what it is doing, hands-free
 *  or push to talk, its voice, and what each step of a turn took. 0.130.1: it gets the chat ready first - the
 *  chat's model onto the card and the chat read - so the first thing said is answered as fast as the rest.
 *  0.131.0: or with Haru (HaruBar) - a model that listens and speaks at the same time; the bar switches between them. */
import { useEffect, useRef, useState, type MutableRefObject } from "react";
import { api } from "../lib/api";
import { Mic, MicOff, Phone, PhoneOff, Square, Volume2, X } from "lucide-react";
import { HaruTalk, testSound, type HaruCard, type HaruSound, type HaruState, type HaruWait } from "../lib/haru";
import { linkProps } from "../lib/router";
import { Talk, talkStatus, type TalkMode, type TalkState, type TalkStatus, type TalkTimes, type TalkTurn } from "../lib/talk";
import { Lamp, type LampState } from "./ui";

const MODE_KEY = "slq.talk.mode";
const VOICE_KEY = "slq.talk.voice";
const OVER_KEY = "slq.talk.over";        // 0.130.2: talking stops its voice (a headset)
const WITH_KEY = "slq.talk.with";        // 0.131.0: "haru", or the chat's model
const HARU_MODEL_KEY = "slq.haru.model";
const HARU_CARD_KEY = "slq.haru.card";

const SAYS: Record<TalkState, [LampState, string]> = {
  starting: ["wait", "Starting the microphone"],
  readying: ["wait", "Getting ready"],
  listening: ["run", "Listening - just talk"],
  hearing: ["act", "Hearing you"],
  sending: ["act", "Getting your words"],
  thinking: ["wait", "Thinking"],
  speaking: ["run", "Speaking"],
};

/** Getting the chat ready (POST /hub/api/talk/ready): how far it has come. */
interface Ready { state: "starting" | "loading" | "reading" | "ready" | "skipped" | "failed"; detail?: string;
  seconds?: number; prompt_tokens?: number; cached_tokens?: number; model?: string }
const GETTING: Record<string, string> = {
  starting: "Getting ready",
  loading: "Getting ready - the model is being loaded",
  reading: "Getting ready - the model reads the chat",
};

function stored(key: string, fallback: string): string {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}

function store(key: string, value: string) {
  try { localStorage.setItem(key, value); } catch { /* private mode */ }
}

const secs = (s?: number) => (s === undefined ? "-" : `${s.toFixed(1)} s`);
/** A voice's name as it is shown: "bill_boerst" is Bill Boerst. */
const voiceName = (v: string) => v.split("_").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

interface TalkProps {
  engine: MutableRefObject<Talk | null>;           // the chat page feeds it the answers
  chatId: number;
  onHeard: (text: string, turn: TalkTurn) => Promise<string | null>;
  onClose: () => void;
  onError: (message: string) => void;
  onSaved: () => void;                             // Talk with Haru kept a conversation in the chat
  first?: { text: string; turn: TalkTurn };       // words heard on the page before (a new chat's first)
}

/** The bar: Talk with the chat's model, or with Haru (0.131.0) - the last one used. */
export function TalkBar(props: TalkProps) {
  const [haru, setHaru] = useState(() => stored(WITH_KEY, "") === "haru" && !props.first);
  const pick = (on: boolean) => {
    store(WITH_KEY, on ? "haru" : "chat");
    setHaru(on);
  };
  return haru
    ? <HaruBar chatId={props.chatId} onClose={props.onClose} onSaved={props.onSaved} onSwitch={() => pick(false)} />
    : <ChatTalkBar {...props} onSwitch={() => pick(true)} />;
}

/** Who Talk talks with: the chat's model, or Haru. */
function TalkWith({ haru, onSwitch, disabled }: { haru: boolean; onSwitch: () => void; disabled?: boolean }) {
  return (
    <div className="talk-modes talk-with" role="group" aria-label="Talk with">
      <button type="button" className={`btn small${haru ? "" : " on"}`} aria-pressed={!haru} disabled={disabled}
        onClick={haru ? onSwitch : undefined} title="The chat's own model hears you and answers aloud - with its tools">
        Chat model</button>
      <button type="button" className={`btn small${haru ? " on" : ""}`} aria-pressed={haru} disabled={disabled}
        onClick={haru ? undefined : onSwitch}
        title="Haru-4B: a model that listens and speaks at the same time - a conversation, no tools">
        Haru</button>
    </div>
  );
}

function ChatTalkBar({ engine, chatId, onHeard, onClose, onError, first, onSwitch }: TalkProps & {
  onSwitch: () => void }) {
  const [status, setStatus] = useState<TalkStatus | null>(null);
  const [state, setState] = useState<TalkState>("starting");
  const [mode, setMode] = useState<TalkMode>(() => (stored(MODE_KEY, "hands-free") === "push" ? "push" : "hands-free"));
  const [voice, setVoice] = useState(() => stored(VOICE_KEY, ""));
  const [overTalk, setOverTalk] = useState(() => stored(OVER_KEY, "") === "1");
  const [times, setTimes] = useState<TalkTimes>({});
  const [level, setLevel] = useState(-90);
  const [failed, setFailed] = useState("");
  const [ready, setReady] = useState<Ready | null>(null);
  const calls = useRef({ onHeard, onError });
  calls.current = { onHeard, onError };

  useEffect(() => {
    let gone = false;
    let talk: Talk | null = null;
    talkStatus().then(async (s) => {
      if (gone) return;
      setStatus(s);
      if (!s.ready || !s.voice) return;
      const voices = s.voice.voices;
      const v = voices.includes(voice) ? voice : voices[0] ?? "";
      setVoice(v);
      talk = new Talk({
        state: setState,
        heard: (text, turn) => calls.current.onHeard(text, turn),
        times: setTimes,
        error: (m) => calls.current.onError(m),
        level: setLevel,
      }, mode, v);
      talk.overTalk = overTalk;
      engine.current = talk;
      try {
        await talk.start();
        if (gone) return;
        talk.setReady(false);                        // what is said meanwhile waits for it, then goes at once
        void getReady(talk, () => gone);
        if (first) talk.continueWith(first.text, first.turn);
      } catch (e) {
        const name = (e as Error).name;
        setFailed(name === "NotAllowedError" ? "The browser was not allowed to use the microphone - allow it for this " +
          "site (the lock in the address bar) and start Talk again."
          : name === "NotFoundError" ? "No microphone was found." : (e as Error).message);
        talk.stop();
        engine.current = null;
      }
    }, (e) => setFailed((e as Error).message));
    return () => {
      gone = true;
      talk?.stop();
      if (engine.current === talk) engine.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /** The chat's model onto the card and the chat read now; the engine sends nothing before (a turn heard waits). */
  const getReady = async (talk: Talk, gone: () => boolean) => {
    let r: Ready;
    try {
      r = await api<Ready>("/hub/api/talk/ready", { body: { chat_id: chatId } });
      setReady(r);
      while (!gone() && ["starting", "loading", "reading"].includes(r.state)) {
        await new Promise((go) => setTimeout(go, 700));
        r = await api<Ready>("/hub/api/talk/ready", { query: { chat_id: String(chatId) } });
        setReady(r);
      }
    } catch (e) {
      r = { state: "failed", detail: (e as Error).message };
      setReady(r);
    }
    if (!gone()) talk.setReady(true);                // failed or skipped: the first turn reads the chat itself
  };

  // push to talk: Space, when no text field has the keyboard
  useEffect(() => {
    if (mode !== "push") return;
    const typing = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      return !!el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
    };
    const down = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.repeat || typing(e)) return;
      e.preventDefault();
      engine.current?.hold(true);
    };
    const up = (e: KeyboardEvent) => {
      if (e.code !== "Space" || typing(e)) return;
      e.preventDefault();
      engine.current?.hold(false);
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, [mode, engine]);

  const pickMode = (m: TalkMode) => {
    setMode(m);
    store(MODE_KEY, m);
    engine.current?.setMode(m);
  };
  const pickOverTalk = (on: boolean) => {
    setOverTalk(on);
    store(OVER_KEY, on ? "1" : "");
    if (engine.current) engine.current.overTalk = on;
  };
  const pickVoice = (v: string) => {
    setVoice(v);
    store(VOICE_KEY, v);
    if (engine.current) {
      engine.current.voice = v;
      engine.current.sample(`Hello, I'm ${voiceName(v)}. This is how I sound.`);
    }
  };

  if (status && !status.ready) {
    return (
      <div className="talk-bar">
        <div className="talk-row">
          <TalkWith haru={false} onSwitch={onSwitch} />
          <Lamp state="off" />
          <span className="talk-says">Talk needs two models first</span>
          <button type="button" className="btn small talk-end" onClick={onClose}><X size={14} /> Close</button>
        </div>
        {status.missing.map((m) => <div key={m} className="small">{m}</div>)}
        <div className="small"><a {...linkProps({ name: "settings", tab: "models" })}>Settings - Models</a>: under
          Sound, music and speech.</div>
      </div>
    );
  }
  if (failed) {
    return (
      <div className="talk-bar">
        <div className="talk-row">
          <TalkWith haru={false} onSwitch={onSwitch} />
          <Lamp state="fault" />
          <span className="talk-says">Talk could not start</span>
          <button type="button" className="btn small talk-end" onClick={onClose}><X size={14} /> Close</button>
        </div>
        <div className="small">{failed}</div>
      </div>
    );
  }
  const [lamp, says] = state === "readying" ? ["wait" as LampState, GETTING[ready?.state ?? "starting"] ?? SAYS.readying[1]]
    : mode !== "push" ? (state === "speaking" && overTalk ? ["run" as LampState, "Speaking - talk to stop it"]
      : SAYS[state])
    : state === "listening" ? ["run" as LampState, "Hold the button and talk"]
    : state === "speaking" ? ["run" as LampState, "Speaking - hold the button to talk over it"]
    : SAYS[state];
  const readyNote = !ready ? ""
    : ready.state === "ready" ? `Ready in ${secs(ready.seconds)}` + (ready.prompt_tokens
      ? ` - ${(ready.prompt_tokens - (ready.cached_tokens ?? 0)).toLocaleString("en")} of the chat's `
        + `${ready.prompt_tokens.toLocaleString("en")} tokens read now` : "")
    : ready.state === "failed" ? `Could not get the chat ready (${ready.detail ?? "?"}) - the first answer reads it`
    : "";
  const meter = Math.max(0, Math.min(1, (level + 70) / 55));
  const holdProps = {
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => {
      e.currentTarget.setPointerCapture(e.pointerId);
      engine.current?.hold(true);
    },
    onPointerUp: () => engine.current?.hold(false),
    onPointerCancel: () => engine.current?.hold(false),
  };
  return (
    <div className="talk-bar" aria-live="polite">
      <div className="talk-row">
        <TalkWith haru={false} onSwitch={onSwitch} />
        <Lamp state={lamp} pulse={state === "listening" || state === "speaking"} />
        <span className="talk-says">{says}</span>
        <span className="talk-meter" aria-hidden="true"><span style={{ width: `${Math.round(meter * 100)}%` }} /></span>
        {state === "speaking" && (
          <button type="button" className="btn small talk-stop" onClick={() => engine.current?.stopVoice()}
            title="Its voice stops here; the answer is still written in the chat"><Square size={12} /> Stop</button>
        )}
        <div className="talk-modes" role="group" aria-label="How you talk">
          <button type="button" className={`btn small${mode === "hands-free" ? " on" : ""}`} aria-pressed={mode === "hands-free"}
            onClick={() => pickMode("hands-free")} title="It hears when you pause, and stops when you talk over it">
            <Mic size={14} /> Hands-free</button>
          <button type="button" className={`btn small${mode === "push" ? " on" : ""}`} aria-pressed={mode === "push"}
            onClick={() => pickMode("push")} title="It hears only while you hold the button (or Space)">
            <MicOff size={14} /> Push to talk</button>
        </div>
        <button type="button" className="btn small talk-end" onClick={onClose}><X size={14} /> End talk</button>
      </div>
      {mode === "push" && (
        <button type="button" className={`btn talk-hold${state === "hearing" ? " held" : ""}`} {...holdProps}
          title="Or hold Space, on a keyboard">
          <Mic size={16} /> {state === "hearing" ? "Talking - let go to send" : "Hold to talk"}</button>
      )}
      <div className="talk-row small">
        {mode === "hands-free" && (
          <button type="button" className={`btn small${overTalk ? " on" : ""}`} aria-pressed={overTalk}
            onClick={() => pickOverTalk(!overTalk)}
            title="With a headset: talking stops its voice. From a speaker its own voice would stop it, so it does not listen while it speaks - use Stop">
            {overTalk ? "Talking stops it: on" : "Talking stops it: off"}</button>
        )}
        {status?.voice && (
          <label className="talk-voice"><Volume2 size={14} /> Voice
            <select value={voice} onChange={(e) => pickVoice(e.target.value)}>
              {status.voice.voices.map((v) => <option key={v} value={v}>{voiceName(v)}</option>)}
            </select>
          </label>
        )}
        <span className="faint talk-times" title="From the end of what you said">
          Words back {secs(times.heard)} · answer begins {secs(times.firstWords)} · first sound {secs(times.firstSound)}
        </span>
      </div>
      {readyNote && <div className="small faint">{readyNote}</div>}
      <div className="small faint">English. {mode === "push" ? "Pressing the button stops its voice."
        : overTalk ? "Talking stops its voice - with a headset; from a speaker its own voice would stop it."
        : "It does not listen while it speaks (Stop ends its voice). With a headset, turn on Talking stops it."}</div>
    </div>
  );
}

// ------------------------------------------------------------ Talk with Haru (0.131.0)

const HARU_SAYS: Record<HaruState, [LampState, string]> = {
  idle: ["off", "Talk with Haru - it listens and speaks at the same time"],
  starting: ["wait", "Starting the microphone"],
  waiting: ["wait", "Waiting for the card"],
  loading: ["wait", "Loading Haru onto the card"],
  talking: ["run", "Talking - just talk, as on the phone"],
  ending: ["wait", "Hanging up"],
  saving: ["wait", "Writing the conversation into the chat"],
  done: ["off", "The conversation has ended"],
  failed: ["fault", "Talk with Haru stopped"],
};
const HARU_BUSY: HaruState[] = ["starting", "waiting", "loading", "talking", "ending", "saving"];

interface HaruLine { who: "user" | "haru"; text: string; at: number }

/** Haru's card as stored on this device, over the Hub's defaults. */
function storedCard(defaults?: HaruCard): HaruCard {
  const base: HaruCard = defaults ?? { name: "Haru", gender: "female", persona: "", relationship: "", situation: "" };
  try {
    const raw = JSON.parse(localStorage.getItem(HARU_CARD_KEY) || "{}") as Partial<HaruCard>;
    return { ...base, ...Object.fromEntries(Object.entries(raw).filter(([, v]) => typeof v === "string" && v)) };
  } catch {
    return base;
  }
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function HaruBar({ chatId, onClose, onSaved, onSwitch }: { chatId: number; onClose: () => void; onSaved: () => void;
  onSwitch: () => void }) {
  const [status, setStatus] = useState<TalkStatus | null>(null);
  const [state, setState] = useState<HaruState>("idle");
  const [model, setModel] = useState(() => stored(HARU_MODEL_KEY, ""));
  const [card, setCard] = useState<HaruCard | null>(null);
  const [editing, setEditing] = useState(false);
  const [wait, setWait] = useState<HaruWait | null>(null);
  const [lines, setLines] = useState<HaruLine[]>([]);
  const [heard, setHeard] = useState(true);
  const [maxSeconds, setMaxSeconds] = useState(0);
  const [since, setSince] = useState(0);
  const [now, setNow] = useState(0);
  const [level, setLevel] = useState(-90);
  const [ended, setEnded] = useState<{ why: string; seconds: number } | null>(null);
  const [saved, setSaved] = useState<{ id: number | null; lines: number } | null>(null);
  const [failed, setFailed] = useState("");
  const [sound, setSound] = useState<HaruSound | null>(null);
  const engine = useRef<HaruTalk | null>(null);
  const lastWord = useRef(0);
  const sinceRef = useRef(0);
  sinceRef.current = since;
  const saidNow = useRef(onSaved);
  saidNow.current = onSaved;

  useEffect(() => {
    talkStatus().then(setStatus, (e) => setFailed((e as Error).message));
    return () => engine.current?.stop();
  }, []);
  useEffect(() => {
    if (state !== "talking") return;
    const t = window.setInterval(() => {
      setNow(performance.now());
      setSound(engine.current?.sound() ?? null);
    }, 500);
    return () => window.clearInterval(t);
  }, [state]);

  const haru = status?.haru;
  const installed = haru?.models.filter((m) => m.installed) ?? [];
  const chosen = installed.find((m) => m.id === model) ?? installed[0];
  const theCard = card ?? storedCard(haru?.card);
  const busy = HARU_BUSY.includes(state);

  const editCard = (change: Partial<HaruCard>) => {
    const next = { ...theCard, ...change };
    setCard(next);
    try { localStorage.setItem(HARU_CARD_KEY, JSON.stringify(next)); } catch { /* private mode */ }
  };
  const resetCard = () => {
    try { localStorage.removeItem(HARU_CARD_KEY); } catch { /* private mode */ }
    setCard(null);
  };

  const call = async () => {
    if (!chosen) return;
    setFailed("");
    setLines([]);
    setEnded(null);
    setSaved(null);
    setWait(null);
    setSound(null);
    setEditing(false);
    engine.current?.stop();
    const talk = new HaruTalk({
      state: setState,
      waiting: setWait,
      started: (info) => {
        const t = performance.now();
        sinceRef.current = t;                    // before the first frame's words, which come right after
        setHeard(info.heard);
        setMaxSeconds(info.maxSeconds);
        setSince(t);
        setNow(t);
      },
      text: (piece) => {
        const t = performance.now();
        const gap = t - lastWord.current > 1200;
        lastWord.current = t;
        setLines((ls) => {
          const last = ls[ls.length - 1];
          if (last && last.who === "haru" && !gap) return [...ls.slice(0, -1), { ...last, text: last.text + piece }];
          return [...ls, { who: "haru", text: piece, at: (t - sinceRef.current) / 1000 }];
        });
      },
      heard: (line) => setLines((ls) => [...ls, { who: "user", text: line.text, at: line.at }]),
      ended: (why, seconds) => setEnded({ why, seconds }),
      saved: (id, n) => {
        setSaved({ id, lines: n });
        if (id !== null) saidNow.current();
      },
      error: (m) => setFailed(m),
      level: setLevel,
    }, { chatId, model: chosen.id, card: theCard });
    engine.current = talk;
    try {
      await talk.start();
    } catch (e) {
      const name = (e as Error).name;
      setFailed(name === "NotAllowedError" ? "The browser was not allowed to use the microphone - allow it for this "
        + "site (the lock in the address bar) and call again."
        : name === "NotFoundError" ? "No microphone was found." : (e as Error).message);
      talk.stop();
      setState("failed");
    }
  };

  if (status && !haru?.ready) {
    return (
      <div className="talk-bar">
        <div className="talk-row">
          <TalkWith haru onSwitch={onSwitch} />
          <Lamp state="off" />
          <span className="talk-says">Talk with Haru needs Haru-4B first</span>
          <button type="button" className="btn small talk-end" onClick={onClose}><X size={14} /> Close</button>
        </div>
        <div className="small"><a {...linkProps({ name: "settings", tab: "models" })}>Settings - Models</a>: under
          Sound, music and speech, Haru-4B F16 (10.6 GB).</div>
      </div>
    );
  }
  const [lamp, says0] = HARU_SAYS[state];
  const says = state === "waiting" && wait?.busy.length ? `Waiting for the card - it is busy: ${wait.busy[0]}`
    : state === "talking" ? `Talking with ${theCard.name} - just talk, as on the phone` : says0;
  const meter = Math.max(0, Math.min(1, (level + 70) / 55));
  const talked = state === "talking" ? (now - since) / 1000 : 0;
  const shown = [...lines].sort((a, b) => a.at - b.at).slice(-6);
  return (
    <div className="talk-bar haru-bar" aria-live="polite">
      <div className="talk-row">
        <TalkWith haru onSwitch={onSwitch} disabled={busy} />
        <Lamp state={lamp} pulse={state === "talking"} />
        <span className="talk-says">{says}</span>
        {state === "talking" && <>
          <span className="talk-meter" aria-hidden="true"><span style={{ width: `${Math.round(meter * 100)}%` }} /></span>
          <span className="haru-clock" title="How long you have talked, and the most a conversation may last">
            {clock(talked)}{maxSeconds ? ` of ${clock(maxSeconds)}` : ""}</span>
          <button type="button" className="btn small" onClick={() => engine.current?.testSound()}
            title="Two beeps through the conversation's sound - if you do not hear them, the browser's sound goes elsewhere">
            <Volume2 size={14} /> Test sound</button>
        </>}
        <span className="haru-actions">
          {busy
            ? <button type="button" className="btn small haru-hangup" onClick={() => engine.current?.hangUp()}
              disabled={state === "ending" || state === "saving"}><PhoneOff size={14} /> Hang up</button>
            : <button type="button" className="btn small primary" onClick={() => void call()} disabled={!chosen}>
              <Phone size={14} /> {ended || saved ? "Call again" : `Call ${theCard.name}`}</button>}
          <button type="button" className="btn small talk-end" onClick={onClose} disabled={busy && state !== "waiting"}
            title={busy ? "Hang up first" : undefined}><X size={14} /> Close</button>
        </span>
      </div>
      {!busy && (
        <div className="talk-row small">
          {installed.length > 1 && (
            <label className="talk-voice">Model
              <select value={chosen?.id ?? ""} onChange={(e) => { setModel(e.target.value); store(HARU_MODEL_KEY, e.target.value); }}>
                {installed.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </label>
          )}
          <button type="button" className={`btn small${editing ? " on" : ""}`} aria-expanded={editing}
            onClick={() => setEditing(!editing)}>{editing ? "Hide the card" : `${theCard.name}'s card`}</button>
          <button type="button" className="btn small" onClick={() => testSound()}
            title="Two beeps: is the browser's sound in your headphones?"><Volume2 size={14} /> Test sound</button>
        </div>
      )}
      {editing && !busy && (
        <div className="haru-card">
          <label>Name <input value={theCard.name} maxLength={40} onChange={(e) => editCard({ name: e.target.value })} /></label>
          <label>Gender <select value={theCard.gender} onChange={(e) => editCard({ gender: e.target.value as HaruCard["gender"] })}>
            <option value="female">Female</option><option value="male">Male</option></select></label>
          <label className="wide">Who {theCard.name || "Haru"} is <textarea rows={2} maxLength={400} value={theCard.persona}
            onChange={(e) => editCard({ persona: e.target.value })} /></label>
          <label className="wide">How you two know each other <input maxLength={200} value={theCard.relationship}
            onChange={(e) => editCard({ relationship: e.target.value })} /></label>
          <label className="wide">Where and why you talk <input maxLength={200} value={theCard.situation}
            onChange={(e) => editCard({ situation: e.target.value })} /></label>
          <div className="row small faint">In English - Haru reads the card before it says a word.
            <button type="button" className="btn small" onClick={resetCard}>Back to the Hub's card</button></div>
        </div>
      )}
      {wait && state === "waiting" && wait.position > 0 && (
        <div className="small faint">Number {wait.position} in the queue for the card.</div>
      )}
      {shown.length > 0 && (
        <div className="haru-lines">
          {shown.map((ln, i) => (
            <div key={i} className={`haru-line ${ln.who}`}><b>{ln.who === "user" ? "You" : theCard.name}</b> {ln.text}</div>
          ))}
        </div>
      )}
      {sound && state === "talking" && <HaruSoundLine sound={sound} name={theCard.name} />}
      {failed && <div className="small talk-failed">{failed}</div>}
      {ended && (
        <div className="small">Ended after {clock(ended.seconds)}{ended.why && ended.why !== "hung up" && ended.why !== "ended"
          ? ` (${ended.why})` : ""}{saved ? saved.lines ? ` - kept in the chat, ${saved.lines} lines.` : " - nothing was said."
          : state === "saving" ? " - writing it into the chat." : "."}</div>
      )}
      {!heard && state === "talking" && (
        <div className="small faint">Your side is not written down: download Moonshine Streaming Small (Settings - Models)
          for that.</div>
      )}
      <div className="small faint">Use headphones: Haru hears what your speakers play and would answer itself. English
        - Haru speaks no Danish, and it chats rather than knows: no tools, no facts to rely on. It has the whole card
        while you talk; your next message loads the chat's model again.</div>
    </div>
  );
}

/** What the page does with Haru's sound (0.131.1, chat 369 heard none): received, played, how loud, the output. */
function HaruSoundLine({ sound, name }: { sound: HaruSound; name: string }) {
  const off = sound.state !== "running";
  const none = sound.framesIn === 0;
  const unplayed = sound.framesIn > 0 && sound.played === 0;
  return (
    <div className={`small ${off || none || unplayed ? "talk-failed" : "faint"}`}>
      {name}'s sound: {sound.framesIn} frames in, {sound.played} played{sound.late ? `, ${sound.late} late` : ""}
      {sound.dropped ? `, ${sound.dropped} dropped` : ""}, loudest {sound.peakDb} dB, now {sound.lastDb} dB - the
      page's sound is {sound.state} at {(sound.rate / 1000).toFixed(1)} kHz.
      {off ? " The browser has stopped the page's sound: click the page, or check that the tab is not muted."
        : none ? " Nothing has come from Haru yet." : unplayed ? " Nothing could be played." : ""}
    </div>
  );
}
