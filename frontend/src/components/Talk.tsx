/** Talk (0.130.0): the bar above a chat's composer while you talk with the chat's model - what it is doing, hands-free
 *  or push to talk, its voice, and what each step of a turn took. 0.130.1: it gets the chat ready first - the
 *  chat's model onto the card and the chat read - so the first thing said is answered as fast as the rest. */
import { useEffect, useRef, useState, type MutableRefObject } from "react";
import { api } from "../lib/api";
import { Mic, MicOff, Square, Volume2, X } from "lucide-react";
import { linkProps } from "../lib/router";
import { Talk, talkStatus, type TalkMode, type TalkState, type TalkStatus, type TalkTimes, type TalkTurn } from "../lib/talk";
import { Lamp, type LampState } from "./ui";

const MODE_KEY = "slq.talk.mode";
const VOICE_KEY = "slq.talk.voice";
const OVER_KEY = "slq.talk.over";        // 0.130.2: talking stops its voice (a headset)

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

export function TalkBar({ engine, chatId, onHeard, onClose, onError, first }: {
  engine: MutableRefObject<Talk | null>;           // the chat page feeds it the answers
  chatId: number;
  onHeard: (text: string, turn: TalkTurn) => Promise<string | null>;
  onClose: () => void;
  onError: (message: string) => void;
  first?: { text: string; turn: TalkTurn };       // words heard on the page before (a new chat's first)
}) {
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
