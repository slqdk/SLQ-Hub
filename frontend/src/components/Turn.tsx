// An assistant turn: thinking, text, the strip of tool calls, artifacts.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { AppWindow, Brain, Check, ChevronDown, ChevronRight, Code2, Download, FileText, GitBranch, Image as ImageIcon, Shapes,
  Sparkles } from "lucide-react";
import { api, mediaUrl, type ArtifactRef, type MadeWith, type MediaCheck, type Skill, type SkillCardData,
  type SkillDraft } from "../lib/api";
import { bytes, seconds } from "../lib/format";
import { thoughtGist, toolAbout, toolLabel, toolOutcome, toolSummary, workSummary, type Decision, type Item,
  type ReviewItem, type ToolView } from "../lib/turns";
import { allAnswered, QuestionList } from "./QuestionCard";
import { useApp } from "../state";
import { Crash } from "./Crash";
import { Markdown } from "./Markdown";
import { ThinkingText } from "./ThinkingText";
import { Lamp, type LampState } from "./ui";

export interface TurnActions {
  runId?: string | null;                       // set while live: approvals go to this run
  openArtifact: (ref: ArtifactRef) => void;
  live?: boolean;
  /** Answer a call that waits for the user (a person's chat: its device turn); default: the run's approve. */
  approve?: (callId: string, decision: Decision) => Promise<unknown>;
  /** Answer ask_user's card (0.43.0; a person's chat: its device turn); default: the run's answer. */
  answer?: (callId: string, answers: string[][]) => Promise<unknown>;
  /** A new chat with this skill chosen (the skill card, once the skill is added). */
  chatWithSkill?: (ref: string) => void;
  /** End the thinking of the step that thinks now (0.30.0); resolves to whether it ended. */
  stopThinking?: () => Promise<unknown>;
}

/** A turn's steps between its words (0.46.0): runs of thinking and tool calls are one block, closed, that says what
 *  the steps did - the rows themselves one click away. While the turn works, the step under way stays open below it:
 *  the thinking (with Stop thinking), or the call that runs, headed by what the thought before it said it would do.
 *  A call that waits for the user is always shown. */
type Unit = { kind: "item"; it: Item; i: number } | { kind: "work"; items: Item[]; at: number };

const shownTools = (it: Item) => (it.kind === "tools"
  ? it.tools.filter((t) => t.name !== "todo_write" && !(t.name === "artifact" && t.display?.artifact)) : []);
const underWay = (it: Item) => it.kind === "tools" && it.tools.some((t) =>
  ["running", "streaming", "approval", "question"].includes(t.state));

function units(items: Item[], live: boolean): Unit[] {
  const out: Unit[] = [];
  let run: number[] = [];
  const flush = () => {
    if (!run.length) return;
    let done = run;
    const tail: number[] = [];
    while (live && done.length && done[done.length - 1] === items.length - 1
      && (items[done[done.length - 1]].kind === "thinking" || underWay(items[done[done.length - 1]]))) {
      tail.unshift(done[done.length - 1]);              // the step under way, shown as it is
      done = done.slice(0, -1);
      if (items[tail[0]].kind === "thinking") break;    // (a thought and the call it leads to stay together)
    }
    const calls = done.reduce((n, i) => n + shownTools(items[i]).length, 0);
    if (calls >= 1 && done.length >= 2) out.push({ kind: "work", items: done.map((i) => items[i]), at: done[0] });
    else done.forEach((i) => out.push({ kind: "item", it: items[i], i }));
    tail.forEach((i) => out.push({ kind: "item", it: items[i], i }));
    run = [];
  };
  items.forEach((it, i) => {
    if (it.kind === "thinking" || it.kind === "tools") run.push(i);
    else {
      flush();
      out.push({ kind: "item", it, i });
    }
  });
  flush();
  return out;
}

export function Items({ items, actions, flat = false }: { items: Item[]; actions: TurnActions; flat?: boolean }) {
  const lastText = [...items].reverse().find((i) => i.kind === "text");
  const plan: Unit[] = flat ? items.map((it, i) => ({ kind: "item" as const, it, i })) : units(items, !!actions.live);
  // Each on its own (0.133.1): one that cannot be drawn says so, and the rest of the chat stands.
  return <>{plan.map((u) => {
    const key = u.kind === "work" ? `w${u.at}` : u.i;
    return (
      <Crash key={key} kind="item" at={`${key}${actions.live ? "" : " done"}`}>
        {u.kind === "work" ? <WorkBlock items={u.items} actions={actions} />
          : <ItemView it={u.it} i={u.i} items={items} actions={actions} flat={flat} last={u.it === lastText} />}
      </Crash>
    );
  })}</>;
}

function ItemView({ it, i, items, actions, flat, last }: { it: Item; i: number; items: Item[]; actions: TurnActions;
  flat: boolean; last: boolean }) {
  const { auth } = useApp();
  switch (it.kind) {
    case "thinking": {
      const live = actions.live && i === items.length - 1;
      return <Thinking text={it.text} live={live} onStop={live ? actions.stopThinking : undefined} />;
    }
    case "text":
      return <Markdown text={it.text} live={actions.live && last && i === items.length - 1} remoteImages={!auth?.internetAsks} />;
    case "tools": {
      // The task list and finished artifacts show as their own blocks.
      const shown = shownTools(it);
      if (!shown.length) return null;
      const before = items[i - 1];
      const hint = !flat && before?.kind === "thinking" ? thoughtGist(before.text) : "";
      return <div className="strip">{shown.map((t) => <ToolRow key={t.id} tool={t} actions={actions}
        hint={t.state === "done" || t.state === "error" ? "" : hint} />)}</div>;
    }
    case "artifact":
      return <ArtifactCard refx={it.ref} onOpen={() => actions.openArtifact(it.ref)} />;
    case "skill":
      return <SkillCard card={it.card} onUse={actions.chatWithSkill} />;
    case "user":
      return null;
    case "todos":
      return (
        <ul className="todos" aria-label="Task list">
          {it.items.map((t, j) => (
            <li key={j} data-status={t.status}>
              <Lamp size="sm" state={t.status === "completed" ? "run" : t.status === "in_progress" ? "wait" : "off"} />
              <span>{t.content}</span>
            </li>
          ))}
        </ul>
      );
    case "notice":
      return <div className={`notice ${it.tone === "fault" ? "fault" : ""}`}>
        <Lamp state={it.tone === "fault" ? "fault" : it.tone === "wait" ? "wait" : "off"} />{it.text}</div>;
    case "review":
      return <div className="strip"><ReviewRow item={it} actions={actions} /></div>;
  }
  return null;
}

function Thinking({ text, live, onStop }: { text: string; live?: boolean; onStop?: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const [stopping, setStopping] = useState<"" | "asked" | "missed">("");
  const words = text.trim().split(/\s+/).length;
  const gist = useMemo(() => (live ? "" : thoughtGist(text)), [text, live]);   // what it decided (0.46.0)
  const ended = /\(That is enough thinking for this step[^)]*\)\s*$/.test(text);   // its budget, or Stop thinking
  // The model server says yes even when the stop came too late to change anything; if it still thinks a while
  // later, the button can be pressed again.
  useEffect(() => {
    if (stopping !== "asked") return;
    const t = window.setTimeout(() => setStopping((s) => (s === "asked" ? "missed" : s)), 8000);
    return () => window.clearTimeout(t);
  }, [stopping]);
  const stop = async () => {
    setStopping("asked");
    try {
      const r = (await onStop?.()) as { ok?: boolean } | undefined;
      if (r && r.ok === false) setStopping("missed");
    } catch {
      setStopping("missed");
    }
  };
  return (
    <div className="thinking">
      <div className="thinking-head">
        <button onClick={() => setOpen((o) => !o)} aria-expanded={open || !!live}>
          <Brain size={15} />
          <span className={`thinking-gist${!live && gist ? " said" : ""}`}>{live ? "Thinking"
            : gist ? `${gist}${ended ? " (stopped)" : ""}`
            : `Thought for ${words} words${ended ? ", then stopped" : ""}`}</span>
          {open || live ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        {live && onStop && (
          <button className="btn small thinking-stop" disabled={stopping === "asked"} onClick={stop}
            title="It stops thinking and goes on with what it has: a tool call, or its answer">
            {stopping === "asked" ? "Stopping..." : stopping === "missed" ? "Stop thinking (again)" : "Stop thinking"}
          </button>
        )}
      </div>
      {(open || live) && <ThinkingText text={text} live={live} />}
    </div>
  );
}

const REVIEW_SAID: Record<ReviewItem["state"], string> = { running: "checking the work", ok: "nothing to fix",
  problems: "found problems", failed: "did not finish" };
const REVIEW_LAMP: Record<ReviewItem["state"], LampState> = { running: "run", ok: "run", problems: "wait", failed: "fault" };
const LIST_ITEM = /^\s*([-*+]|\d+[.)])\s/;

/** A report's lines as written: a line after a list item that is not one itself (the reviewer's "Checked: ..." and
 * its verdict) starts a paragraph rather than running on inside the item. */
function reportMarkdown(text: string): string {
  const lines = text.split("\n");
  return lines.map((l, i) => (i > 0 && LIST_ITEM.test(lines[i - 1]) && l.trim() && !LIST_ITEM.test(l)
    && !/^\s/.test(l) ? "\n" + l : l)).join("\n");
}

/** Another model's check of the turn's work (0.30.0): its steps while it runs (its last answer is its report), the
 * report when the chat is opened again. */
function ReviewRow({ item, actions }: { item: ReviewItem; actions: TurnActions }) {
  const { auth } = useApp();
  const [open, setOpen] = useState(false);
  const busy = item.state === "running";
  const files = item.files?.length ?? 0, arts = item.artifacts?.length ?? 0;
  const what = files + arts === 1 ? (item.files?.[0] ?? item.artifacts?.[0] ?? "")
    : [files ? `${files} file${files > 1 ? "s" : ""}` : "", arts ? `${arts} artifact${arts > 1 ? "s" : ""}` : ""]
      .filter(Boolean).join(" and ");
  const steps = item.children && item.children.length > 0;
  const note = open && (item.error || item.changed?.length || (item.wrapped && item.limit));
  return (
    <div className="tool review">
      <button className="tool-head" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span className="row" style={{ gap: 8 }}>
          <Lamp state={REVIEW_LAMP[item.state]} size="sm" pulse={busy} />
          <span className="tool-name">Independent review</span>
        </span>
        <span className="tool-sum">{[REVIEW_SAID[item.state], item.model, what].filter(Boolean).join(" · ")}</span>
        <span className="tool-time">{item.seconds != null ? seconds(item.seconds) : busy ? "running" : ""}</span>
      </button>
      {steps && (open || busy) && (
        <div className="tool-body"><div className="sub-run"><Items items={item.children!} actions={{ ...actions }} /></div></div>
      )}
      {open && !steps && item.report && (
        <div className="tool-body review-report">
          <Markdown text={reportMarkdown(item.report)} remoteImages={!auth?.internetAsks} /></div>
      )}
      {note && (
        <div className="tool-body review-report">
          {item.error && <p className="small faint">It did not finish: {item.error}.</p>}
          {item.wrapped && item.limit && !item.error && <p className="small faint">It was asked to finish near its
            limit of {item.limit}, so it may not have checked everything.</p>}
          {item.changed?.length ? <p className="small faint">Changed in the folder while it ran (the reviewer may not
            change files): {item.changed.join(", ")}</p> : null}
        </div>
      )}
    </div>
  );
}

const STATE_LAMP: Record<string, LampState> = { streaming: "wait", running: "run", approval: "act", question: "act",
  done: "off", error: "fault" };

/** Finished steps as one closed row that says what they did; open, the steps themselves. */
function WorkBlock({ items, actions }: { items: Item[]; actions: TurnActions }) {
  const [open, setOpen] = useState(false);
  const tools = items.flatMap(shownTools);
  const sum = workSummary(tools);
  const images = tools.flatMap((t) => t.images ?? []);
  const checks = tools.flatMap((t) => t.display?.checked ? [t.display.checked] : []);
  const bad = sum.lastFailed && !actions.live;
  const note = sum.failed && !bad ? ` (${sum.failed} failed on the way)` : bad ? " - the last step failed" : "";
  return (
    <div className="strip work">
      <button className="tool-head" onClick={() => setOpen((o) => !o)} aria-expanded={open}
        title={open ? "Close the steps" : "Show the steps"}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Lamp state={bad ? "fault" : "run"} size="sm" pulse={false} />
        <span className={`tool-sum work-sum${bad ? " bad" : ""}`}>{sum.text}{note}</span>
        <span className="tool-time">{tools.length} step{tools.length === 1 ? "" : "s"}</span>
      </button>
      {open && <div className="work-body"><Items items={items} actions={{ ...actions, live: false }} flat /></div>}
      {!open && (images.length > 0 || checks.length > 0) && <div className="tool-body"><ToolImages images={images}
        made={tools.flatMap((t) => t.images?.length && t.display?.made_with ? [t.display.made_with] : [])}
        checks={checks} /></div>}
    </div>
  );
}

function ToolRow({ tool, actions, hint = "" }: { tool: ToolView; actions: TurnActions;
  hint?: string }) {   // hint (0.46.0): what the thought before a running call said it would do
  const [open, setOpen] = useState(false);
  const busy = tool.state === "running" || tool.state === "streaming";
  const lamp = tool.state === "done" ? "off" : STATE_LAMP[tool.state];
  const given = toolSummary(tool);
  // (0.42.0) While it runs: what it was given. Finished: what came of it - red when it failed. What the model said
  // the call is for ("about") heads the row, with that line under it.
  const finished = (tool.state === "done" || tool.state === "error") && tool.result != null;
  const summary = finished ? toolOutcome(tool) : given || (tool.state === "streaming" ? "..." : "");
  const about = tool.subagent ? "" : toolAbout(tool) || hint;
  const sum = <span className={`tool-sum${tool.state === "error" ? " bad" : ""}`}>{tool.subagent ? "" : summary}</span>;
  return (
    <div className="tool">
      <button className={`tool-head${about ? " two" : ""}`} onClick={() => setOpen((o) => !o)} aria-expanded={open}
        title={given ? `${toolLabel(tool.name)}: ${given}` : undefined}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span className="row" style={{ gap: 8 }}>
          <Lamp state={tool.state === "done" ? "run" : lamp} size="sm" pulse={busy} />
          {!about && <span className="tool-name">{tool.subagent ? `Subagent: ${tool.subagent.description}` : toolLabel(tool.name)}</span>}
        </span>
        {about ? <span className="tool-text"><span className="tool-name">{about}</span>{sum}</span> : sum}
        <span className="tool-time">{tool.state === "approval" || tool.state === "question" ? "waiting for you"
          : tool.seconds != null ? (tool.seconds >= 1 ? seconds(tool.seconds) : "")    // not "0 ms" (0.46.0)
          : busy ? (tool.progress ? progressText(tool.progress) : "running") : ""}</span>
      </button>
      {tool.state === "approval" && (actions.approve || actions.runId) && <Approval tool={tool}
        answer={actions.approve ?? ((callId, decision) => api(`/hub/api/runs/${actions.runId}/approve`,
          { body: { call_id: callId, decision } }))} />}
      {tool.state === "question" && tool.questions && (actions.answer || actions.runId) && <AskCard tool={tool}
        answer={actions.answer ?? ((callId, answers) => api(`/hub/api/runs/${actions.runId}/answer`,
          { body: { call_id: callId, answers } }))} />}
      {tool.children && tool.children.length > 0 && (open || busy) && (
        <div className="tool-body"><div className="sub-run"><Items items={tool.children} actions={{ ...actions }} /></div></div>
      )}
      {open && <ToolDetail tool={tool} />}
      {!open && ((tool.images?.length ?? 0) > 0 || tool.display?.checked) && (
        <div className="tool-body"><ToolImages images={tool.images ?? []}
          made={tool.display?.made_with ? [tool.display.made_with] : []}
          checks={tool.display?.checked ? [tool.display.checked] : []} /></div>
      )}
    </div>
  );
}

/** A running GPU job's progress: the sampler's steps, with what it does when it says (0.71.0: "checking", "try 2"). */
function progressText(p: { value: number; max: number; label?: string }): string {
  const steps = p.max > 0 ? `${p.value}/${p.max}` : "";
  return p.label ? `${p.label}${steps ? " " + steps : ""}` : steps;
}

function ToolImages({ images, made = [], checks = [] }: { images: { sha: string; caption?: string }[];
  made?: MadeWith[]; checks?: MediaCheck[] }) {
  return (
    <>
      {images.length > 0 && <div className="tool-images">
        {images.map((im) => (
          <a key={im.sha} href={mediaUrl(im.sha)} target="_blank" rel="noreferrer" title={im.caption}>
            <img src={mediaUrl(im.sha)} alt={im.caption ?? "image from the tool"} loading="lazy" />
          </a>
        ))}
      </div>}
      <MadeWithLines made={made} />
      {checks.map((c, i) => <CheckLine key={i} check={c} />)}
    </>
  );
}

/** What Extra's check of the pictures or the video found (0.71.0), as one line. */
function checkText(c: MediaCheck): { text: string; bad: boolean } {
  if (c.skipped) return { text: `Not checked: ${c.skipped}.`, bad: false };
  const by = c.by ?? "the model";
  if (c.frames) {
    const found = c.state === "ok" ? "no mistakes found" : c.state === "unclear" ? "no clear answer"
      : c.state === "mistakes" ? (c.mistakes ?? []).join("; ") : "not checked";
    return { text: `Checked ${c.frames.length} frames with ${by}: ${found}.`, bad: c.state === "mistakes" };
  }
  const pics = c.pictures ?? [];
  const parts = pics.map((p, i) => {
    const name = pics.length === 1 ? "" : `picture ${i + 1}: `;
    if (p.state === "ok") return name + "no mistakes found" + (p.tries > 1 ? ` on try ${p.try ?? p.tries}` : "");
    if (p.state === "mistakes") return name + (p.tries > 1 ? `still wrong after ${p.tries} tries - ` : "")
      + p.mistakes.join("; ");
    return name + (p.state === "unclear" ? "no clear answer" : "not checked");
  });
  return { text: `Checked by ${by}: ${parts.join(", ")}.${c.stopped ? ` (${c.stopped[0].toUpperCase()}${c.stopped.slice(1)}.)` : ""}`,
    bad: pics.some((p) => p.state === "mistakes") };
}

/** Under the pictures or the video (0.71.0): what the check found - and a click away the tries it threw away, or the
 *  frames it looked at, so you can see whether it was right. */
function CheckLine({ check }: { check: MediaCheck }) {
  const [open, setOpen] = useState(false);
  const { text, bad } = checkText(check);
  const thrown = check.rejected ?? [];
  const several = (check.pictures?.length ?? 0) > 1;
  const hands = (check.pictures ?? []).flatMap((p) => (p.hands ? [p.hands] : []));
  const what = thrown.length ? (thrown.length === 1 ? "the try it threw away" : `the ${thrown.length} tries it threw away`)
    : check.sheet ? "the frames it checked" : hands.length ? "the hands it looked at" : "";
  return (
    <div className="check-line small">
      <span className={bad ? "warn-text" : undefined}>{text}</span>
      {what && <> <button type="button" className="link-btn" onClick={() => setOpen((o) => !o)}>
        {open ? "Hide" : "Show"} {what}</button></>}
      {open && thrown.length > 0 && <div className="tool-images check-thrown">
        {thrown.map((r) => (
          <figure key={r.sha}>
            <a href={mediaUrl(r.sha)} target="_blank" rel="noreferrer">
              <img src={mediaUrl(r.sha)} alt={`Try ${r.try ?? ""}, thrown away`} loading="lazy" /></a>
            <figcaption>{several ? `Picture ${r.picture}, try` : "Try"} {r.try ?? "?"}: {r.mistakes.join("; ")}</figcaption>
            {r.hands && <a href={mediaUrl(r.hands)} target="_blank" rel="noreferrer">
              <img className="sheet" src={mediaUrl(r.hands)} alt="The hands it looked at in this try" loading="lazy" /></a>}
          </figure>))}
      </div>}
      {open && hands.length > 0 && <div className="tool-images check-thrown">
        {hands.map((sha) => <a key={sha} href={mediaUrl(sha)} target="_blank" rel="noreferrer">
          <img className="sheet" src={mediaUrl(sha)} alt="The hands it looked at" loading="lazy" /></a>)}
      </div>}
      {open && !thrown.length && check.sheet && <div className="tool-images check-thrown">
        <a href={mediaUrl(check.sheet)} target="_blank" rel="noreferrer">
          <img className="sheet" src={mediaUrl(check.sheet)} alt="The frames that were checked" loading="lazy" /></a>
      </div>}
    </div>
  );
}

/** Under a picture (0.59.0): what made it - the model, the LoRAs with their strength, any LoRA left out, and the
 * seeds (0.78.0) - one line for the calls that used the same, with all their seeds. */
function MadeWithLines({ made }: { made: MadeWith[] }) {
  const byKey = new Map<string, MadeWith & { seeds: number[] }>();
  for (const m of made) {
    const key = JSON.stringify({ ...m, seeds: undefined });
    const line = byKey.get(key) ?? { ...m, seeds: [] };
    for (const s of m.seeds ?? []) if (!line.seeds.includes(s)) line.seeds.push(s);
    byKey.set(key, line);
  }
  const lines = [...byKey.values()];
  return <>{lines.map((m, i) => (
    <div key={i} className="made-with small">
      <span>Made with <b>{m.model}</b>{m.loras.map((l) => (
        <span key={l.name}> · LoRA <b>{l.name}</b> {l.slider ? `${l.strength > 0 ? "+" : ""}${l.strength}`
          : `×${l.strength}`}</span>))}{m.seeds.length > 0 &&
          <span> · seed{m.seeds.length > 1 ? "s" : ""} {m.seeds.join(", ")}</span>}</span>
      {m.note && <span className="warn-text">{m.note.charAt(0).toUpperCase() + m.note.slice(1)}.</span>}
      {m.left_out.map((n) => <span key={n} className="warn-text">{n.charAt(0).toUpperCase() + n.slice(1)}.</span>)}
    </div>
  ))}</>;
}

function ToolDetail({ tool }: { tool: ToolView }) {
  const args = tool.args ? JSON.stringify(tool.args, null, 2) : tool.argsText;
  const hits = tool.display?.library_hits;
  return (
    <div className="tool-body">
      {args && args !== "{}" && <><div className="label">Input</div><pre>{args}</pre></>}
      {tool.result != null && <><div className="label">{tool.state === "error" ? "Error" : "Result"}</div>
        <pre>{tool.result.length > 20000 ? tool.result.slice(0, 20000) + "\n..." : tool.result}</pre></>}
      {hits && hits.length > 0 && <div className="small muted">
        {hits.map((h, i) => <div key={i}>[{i + 1}] {h.filename}{h.page ? `, page ${h.page}` : ""} <span className="faint">({h.via.join(" + ")})</span></div>)}
      </div>}
      {tool.images && tool.images.length > 0 && <ToolImages images={tool.images} />}
    </div>
  );
}

/** ask_user's card (0.43.0): the questions with their options as buttons, the user's own words allowed. */
function AskCard({ tool, answer }: { tool: ToolView; answer: (callId: string, answers: string[][]) => Promise<unknown> }) {
  const { toast } = useApp();
  const questions = (tool.questions ?? []).map((q) => ({ text: q.question, options: q.options, multi: q.multi }));
  const [answers, setAnswers] = useState<string[][]>(questions.map(() => []));
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      await answer(tool.id, answers);
    } catch (e) {
      toast((e as Error).message, "fault");
      setBusy(false);
    }
  };
  return (
    <div className="tool-body">
      <div className="qcard ask" role="group" aria-label="The assistant asks">
        <QuestionList questions={questions} answers={answers} onChange={setAnswers} own disabled={busy} />
        <div className="q-foot">
          <button className="btn primary small" disabled={busy || !allAnswered(questions, answers)} onClick={send}>
            Send the answer</button>
          <span className="faint small">or write it in a message</span>
        </div>
      </div>
    </div>
  );
}

const ASK_TEXT: Record<string, string> = {
  search: "wants to search the web",
  site: "wants to read a page from",
  code: "wants to run code with internet access",
  git: "wants to fetch a repository from",
};

function Approval({ tool, answer }: { tool: ToolView;
  answer: (callId: string, decision: Decision) => Promise<unknown> }) {
  const { toast } = useApp();
  const [busy, setBusy] = useState(false);
  const ask = tool.ask;
  const reply = async (decision: Decision) => {
    setBusy(true);
    try {
      await answer(tool.id, decision);
    } catch (e) {
      toast((e as Error).message, "fault");
      setBusy(false);
    }
  };
  return (
    <div className="tool-body">
      <div className="approval" role="alert">
        {ask ? <>
          <p>The assistant {ASK_TEXT[ask.what] ?? "wants to use the internet"}{ask.what === "site" || ask.what === "git"
            ? <> <b>{ask.host}</b></> : null}.
            {" "}You have it ask before it goes online{ask.unblockable ? " (code cannot be kept offline here, so every command asks)" : ""}.</p>
          {ask.detail && <pre>{ask.detail}</pre>}
        </> : <>
          <p><b>{toolLabel(tool.name)}</b> wants to run. It reaches outside the sandbox, so it asks first.</p>
          {tool.preview ? <pre>{tool.preview}</pre>
            : tool.args && Object.keys(tool.args).length > 0 && <pre>{JSON.stringify(tool.args, null, 2)}</pre>}
          {tool.sends && tool.sends.length > 0 && <p>The content of {tool.sends.length === 1 ? "this file" :
            `these ${tool.sends.length} files`} from the chat's folder goes with it: <span className="mono">
            {tool.sends.join(", ")}</span></p>}
        </>}
        <div className="row wrap">
          <button className="btn primary small" disabled={busy} onClick={() => reply("allow")}>Allow once</button>
          {tool.canChat && <button className="btn small" disabled={busy} onClick={() => reply("chat")}
            title="Until the chat is deleted, or you take it back in the chat's menu">Allow in this chat</button>}
          {(!ask || ask.can_always) && <button className="btn small" disabled={busy} onClick={() => reply("always")}>
            {ask ? ask.always : "Always allow this tool"}</button>}
          <button className="btn danger small" disabled={busy} onClick={() => reply("deny")}>Deny</button>
        </div>
      </div>
    </div>
  );
}

const KIND_ICON: Record<string, ReactNode> = {
  html: <AppWindow size={18} />, react: <AppWindow size={18} />, svg: <Shapes size={18} />,
  mermaid: <GitBranch size={18} />, markdown: <FileText size={18} />, code: <Code2 size={18} />,
};
const KIND_NAME: Record<string, string> = { html: "Web page", react: "React app", svg: "SVG drawing", mermaid: "Diagram",
  markdown: "Document", code: "Code" };

/** A skill the assistant made (skill_propose, 0.23.0): what it is, and Add skill - nothing is added until then. */
function SkillCard({ card, onUse }: { card: SkillCardData; onUse?: (ref: string) => void }) {
  const { toast } = useApp();
  const [state, setState] = useState<"ready" | "adding" | "added" | "gone">("ready");
  const [text, setText] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {                                   // an older card: added already, or gone after two weeks
    let stop = false;
    api<SkillDraft>(`/hub/api/skills/drafts/${card.draft}`).then(
      (d) => { if (!stop) { setText(d.text); if (d.added) setState("added"); } },
      () => { if (!stop) setState("gone"); });
    return () => { stop = true; };
  }, [card.draft]);
  const add = async () => {
    setState("adding");
    try {
      await api<{ ref: string; skill: Skill }>(`/hub/api/skills/drafts/${card.draft}/add`, { method: "POST" });
      setState("added");
      toast(`${card.title} is among your skills now`, "run");
      window.dispatchEvent(new Event("hub:skills"));     // the composer's list
    } catch (e) {
      setState("ready");
      toast((e as Error).message, "fault");
    }
  };
  const files = card.files.length + 1;
  return (
    <div className="skill-card" aria-label={`Skill ${card.title}`}>
      <div className="skill-card-head">
        <span className="kind"><Sparkles size={18} /></span>
        <span className="grow"><b>{card.title}</b>
          <span className="small muted">{card.replaces ? "A new version of your skill" : "A new skill"} · {files} file{files === 1 ? "" : "s"}
            , {bytes(card.size)}</span></span>
      </div>
      <p className="skill-card-desc">{card.description}</p>
      {open && (
        <div className="skill-card-files">
          <pre className="skill-card-text">{text ?? "Loading"}</pre>
          {card.files.length > 0 && <div className="small muted">Its other files: {card.files.join(", ")}</div>}
        </div>
      )}
      <div className="skill-card-actions">
        {state === "added" ? (
          <>
            <span className="tag ok"><Check size={13} /> Added to your skills</span>
            {onUse && <button className="btn small" onClick={() => onUse(card.ref)}>Use in a new chat</button>}
          </>
        ) : state === "gone" ? (
          <span className="small muted">This draft is gone - drafts are kept for two weeks. Ask for the skill again.</span>
        ) : (
          <button className="btn primary small" onClick={add} disabled={state === "adding"}>
            <Sparkles size={14} /> {card.replaces ? "Add skill (replaces the old one)" : "Add skill"}</button>
        )}
        {state !== "gone" && <>
          <button className="btn quiet small" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "Hide" : "Show"} SKILL.md</button>
          <a className="btn quiet small" href={`/hub/api/skills/drafts/${card.draft}/zip`} download={`${card.name}.zip`}>
            <Download size={14} /> .zip</a>
        </>}
      </div>
    </div>
  );
}

function ArtifactCard({ refx, onOpen }: { refx: ArtifactRef; onOpen: () => void }) {
  return (
    <button className="artifact-card" onClick={onOpen}>
      <span className="kind">{KIND_ICON[refx.type] ?? <ImageIcon size={18} />}</span>
      <span><b>{refx.title}</b><span className="small muted">{KIND_NAME[refx.type] ?? refx.type}, version {refx.version}</span></span>
      <span className="btn small">Open</span>
    </button>
  );
}
