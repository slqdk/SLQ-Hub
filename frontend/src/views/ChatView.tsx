// A chat: history, the live turn, and the composer.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { Archive, ArchiveRestore, Box, Cloud, Copy, Download, FileText, FolderInput, FolderOpen, Menu, MessageSquarePlus, Mic, MoreHorizontal, NotebookPen, Pencil, Phone, RotateCcw, ShieldCheck, Sparkles, Square, Trash2, Volume2 } from "lucide-react";
import { archiveWithUndo, unarchive } from "../lib/archive";
import { api, mediaUrl, runInTab, type ArtifactRef, type Block, type ChatData, type ChatSettings, type Library, type Message, type ModelEntry, type ProducedFile, type RunEvent, type RunRecord, type Settings, type Lora, type LoraList, type Skill, type Upload, type AnswersBlock, type DialogueBlock, answeredIn } from "../lib/api";
import { clearDraftSkills, peekDraftSkills, setDraft as setMessageDraft } from "../lib/draft";
import { levelOf } from "../lib/effort";
import { energy, money, seconds, tokens } from "../lib/format";
import { answerKey, playAnswer, stopPlaying, unlockAudio, usePlaying } from "../lib/personas";
import { linkProps, navigate } from "../lib/router";
import { buildTurns, isContinue, liveSegments, newLive, reduceLive, toolLabel, unfinished, waitsForAnswer, type AssistantTurn, type Item,
  type LiveRun } from "../lib/turns";
import { useApp } from "../state";
import { Avatar } from "../components/Avatar";
import { Crash } from "../components/Crash";
import { Composer, type ComposerSettings } from "../components/Composer";
import { TalkBar } from "../components/Talk";
import type { Talk, TalkTurn } from "../lib/talk";
import { FilesCard, producedFiles, UnfinishedNote, type FileHandlers } from "../components/FilesCard";
import { Items } from "../components/Turn";
import { Markdown } from "../components/Markdown";
import { MoveToProject } from "../components/MoveToProject";
import { copyText, Lamp, MenuButton, Modal } from "../components/ui";
import { download, downloadZip } from "../lib/download";
import type { PanelState } from "../App";
import type { Folder } from "../components/Files";
import { DesignMenu } from "../model3d/DesignMenu";
import { DESIGN_FILE, inFolder, OPENS_IN_3D } from "../model3d/files";
import { hubFolder, saveOpenDesign } from "../model3d/folder";

let settingsCache: Settings | null = null;
async function loadSettings(): Promise<Settings> {
  if (!settingsCache) settingsCache = (await api<{ settings: Settings }>("/hub/api/settings")).settings;
  return settingsCache;
}
export function forgetSettings() {
  settingsCache = null;
}

/** Talk on a new chat (0.130.1): the chat is saved when Talk opens - its model can read it before anything is said -
 *  and Talk goes on on the chat's own page, a new ChatView. made: the chat was made for Talk (End talk with nothing
 *  said deletes it again); text/turn: words heard on the page before. */
let talkHandOver: { chat: number; at: number; made?: boolean; text?: string; turn?: TalkTurn } | null = null;

export function ChatView({ chatId, projectId, openPanel, refs, onRefs, keepPanel, pinned }: { chatId?: number; projectId?: number;
  openPanel: (p: PanelState) => void;
  refs: string[];                                   // files of the folder picked for the next message
  onRefs: Dispatch<SetStateAction<string[]>>;
  keepPanel: () => void;                            // a new chat was saved: keep the panel on its page
  pinned?: string | null;                           // the design open in the 3D editor: in every message (0.87.0)
}) {
  const { models, queue, refreshLists, toast, setSidebarOpen, modelNames, projects } = useApp();
  const [data, setData] = useState<ChatData | null>(null);
  const [missing, setMissing] = useState(false);
  const [live, setLive] = useState<LiveRun | null>(null);
  const liveRef = useRef<LiveRun | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const [settings, setSettings] = useState<Settings | null>(settingsCache);
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [loras, setLoras] = useState<Lora[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  // A new chat's settings until it is saved; the Skills page's Use and New skill start it with skills chosen.
  const [draft, setDraft] = useState<Partial<ChatSettings>>(() => {
    const picked = chatId ? null : peekDraftSkills();
    return picked ? { skills: picked } : {};
  });
  const [editing, setEditing] = useState<number | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [showAllowed, setShowAllowed] = useState(false);
  const [showNotes, setShowNotes] = useState(false);
  const [showMove, setShowMove] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  // Talk (0.130.0): the bar is open; a new chat's first words, said on the page before
  const [handOver] = useState(() => (talkHandOver && talkHandOver.chat === chatId && Date.now() - talkHandOver.at < 30_000
    ? talkHandOver : null));
  const [talking, setTalking] = useState(!!handOver);
  const talk = useRef<Talk | null>(null);
  useEffect(() => {
    if (handOver && talkHandOver === handOver) talkHandOver = null;
  }, [handOver]);
  const seenArtifacts = useRef(0);
  const seenDesigns = useRef(new Set<string>());

  const project = data?.project ?? (projectId ? projects.find((p) => p.id === projectId) ?? null : null);
  // The folder the assistant works in: the project's, or this chat's own (once the chat exists).
  const folder: Folder | null = project ? { kind: "project", id: project.id } : chatId ? { kind: "chat", id: chatId } : null;
  const folderKey = folder ? `${folder.kind}/${folder.id}` : "";
  const fileSrc = useCallback((f: ProducedFile) => (folderKey ? `/hub/api/folders/${folderKey}/raw?path=${encodeURIComponent(f.path)}`
    : null), [folderKey]);

  useEffect(() => {
    loadSettings().then(setSettings, () => undefined);
    api<{ libraries: Library[] }>("/hub/api/libraries").then((r) => setLibraries(r.libraries), () => undefined);
    const loadSkills = () => api<Skill[]>("/hub/api/skills").then(setSkills, () => undefined);
    loadSkills();
    api<LoraList>("/hub/api/loras").then((r) => setLoras(r.loras), () => undefined);     // 0.49.0: the admin's
    if (!chatId) clearDraftSkills();                   // taken by this new chat (above)
    window.addEventListener("hub:skills", loadSkills);   // one was added, shared or changed
    return () => window.removeEventListener("hub:skills", loadSkills);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const detach = useCallback(() => {
    esRef.current?.close();
    esRef.current = null;
  }, []);

  // 0.69.0: archived from the list or the Archived page while this chat is open - its tag follows
  useEffect(() => {
    const on = (e: Event) => {
      const { id, archived } = (e as CustomEvent<{ id: number; archived: boolean }>).detail;
      if (id === chatId) setData((d) => (d ? { ...d, chat: { ...d.chat, archived: archived ? 1 : 0 } } : d));
    };
    window.addEventListener("hub:archived", on);
    return () => window.removeEventListener("hub:archived", on);
  }, [chatId]);

  const load = useCallback(async () => {
    if (!chatId) return null;
    try {
      const d = await api<ChatData>(`/hub/api/chats/${chatId}`);
      setData(d);
      return d;
    } catch (e) {
      if ((e as { status?: number }).status === 404) setMissing(true);
      else toast((e as Error).message, "fault");
      return null;
    }
  }, [chatId, toast]);

  // The stored turn once a run's stream has ended. Without a connection (a phone that lost its network as the turn
  // ended) it waits and tries again - when the network is back, the page is in view again, or after a while - and
  // keeps what streamed in meanwhile, instead of leaving the chat as it was before the turn.
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  const loadAgain = useCallback(async (runId: string): Promise<ChatData | null> => {
    for (let wait = 2000; ; wait = Math.min(wait * 2, 30000)) {
      try {
        const d = await api<ChatData>(`/hub/api/chats/${chatId}`);
        setData(d);
        return d;
      } catch (e) {
        const status = (e as { status?: number }).status;
        if (status !== 0) {
          if (status === 404) setMissing(true);
          else toast((e as Error).message, "fault");
          return null;
        }
        if (!mounted.current || liveRef.current?.runId !== runId) return null;
        await new Promise<void>((resolve) => {
          const done = () => {
            window.clearTimeout(timer);
            window.removeEventListener("online", done);
            document.removeEventListener("visibilitychange", seen);
            resolve();
          };
          const seen = () => { if (document.visibilityState === "visible") done(); };
          const timer = window.setTimeout(done, wait);
          window.addEventListener("online", done);
          document.addEventListener("visibilitychange", seen);
        });
      }
    }
  }, [chatId, toast]);

  // 0.74.0: a persona's answers read aloud as they come, when it is set so (its page)
  const autoSay = useRef<(d: ChatData, runId: string) => void>(() => undefined);
  autoSay.current = (d, runId) => {
    const p = d.persona;
    if (!p?.read_aloud || !p.speech || !chatId) return;
    const last = [...buildTurns(d.messages, d.runs)].reverse()
      .find((t) => t.type === "assistant" && t.runId === runId && t.text) as AssistantTurn | undefined;
    if (last) playAnswer(p.id, chatId, last.firstMessageId).catch(() => undefined);
  };
  useEffect(() => () => stopPlaying(), [chatId]);

  const attach = useCallback((runId: string) => {
    if (esRef.current && liveRef.current?.runId === runId) return;
    detach();
    liveRef.current = newLive(runId);
    seenArtifacts.current = 0;
    setLive(liveRef.current);
    stick.current = true;
    const es = new EventSource(`/hub/api/runs/${runId}/events`);
    esRef.current = es;
    let ended = false;
    es.onmessage = (m) => {
      let ev: RunEvent;
      try {
        ev = JSON.parse(m.data);
      } catch {
        return;
      }
      if (!liveRef.current || liveRef.current.runId !== runId) return;
      liveRef.current = reduceLive(liveRef.current, ev);
      setLive(liveRef.current);
      if (ev.type === "title") refreshLists();
      const kept = ev.type === "escalated" ? ev.data?.chat_model : undefined;   // the chat goes on with it (0.33.0)
      if (typeof kept === "string") {
        setData((d) => (d ? { ...d, chat: { ...d.chat, settings: { ...d.chat.settings, model: kept } } } : d));
      }
      if (ev.type === "done" || ev.type === "error" || ev.type === "cancelled") ended = true;
    };
    const finish = async () => {
      es.close();
      if (esRef.current === es) esRef.current = null;
      const err = liveRef.current?.status === "error" ? liveRef.current.error : null;
      const answered = liveRef.current?.status === "done";      // not stopped: a persona reads it aloud
      const d = await loadAgain(runId);
      if (liveRef.current?.runId !== runId) return;           // another turn or another chat by now
      if (d?.run?.id === runId) {
        // The stream broke while the turn still works (a phone that slept or lost its network): follow it again.
        liveRef.current = null;
        window.setTimeout(() => attachRef.current?.(runId), 1000);
        return;
      }
      const spoken = !!talk.current?.owns(runId);              // Talk says it (a persona does not read it too)
      talk.current?.feed(runId, answerOf(liveRef.current?.items ?? []), true);    // the rest of a spoken answer
      liveRef.current = null;
      setLive(null);
      refreshLists();
      if (err) toast(err, "fault");
      else if (d && answered && !spoken) autoSay.current(d, runId);
      // A message that came after the turn's last step (or with Stop) has started the next turn.
      if (d?.run && d.run.id !== runId) attachRef.current?.(d.run.id);
    };
    es.addEventListener("end", () => finish());
    es.onerror = () => {
      // A finished run's stream closes; a lost connection is retried by the browser.
      if (ended || es.readyState === EventSource.CLOSED) finish();
    };
  }, [detach, loadAgain, refreshLists, toast]);
  const attachRef = useRef(attach);
  attachRef.current = attach;

  useEffect(() => {
    setData(null);
    setMissing(false);
    setLive(null);
    liveRef.current = null;
    detach();
    if (!chatId) return;
    load().then((d) => d?.run && attach(d.run.id));
    return detach;
  }, [chatId, load, attach, detach]);

  // New artifacts made during a live turn open in the panel.
  useEffect(() => {
    if (!live || !chatId) return;
    const arts = live.items.filter((i) => i.kind === "artifact");
    if (arts.length > seenArtifacts.current) {
      seenArtifacts.current = arts.length;
      const last = arts[arts.length - 1];
      if (last.kind === "artifact") openPanel({ kind: "artifact", chatId, id: last.ref.id, version: last.ref.version });
    }
  }, [live, chatId, openPanel]);

  // A design the assistant writes during a live turn opens in the 3D editor (0.87.0) - and what it writes next shows
  // there, as the editor follows its file.
  useEffect(() => {
    if (!live || !folder) return;
    for (const item of live.items) {
      if (item.kind !== "tools") continue;
      for (const t of item.tools) {
        const p = typeof t.args?.path === "string" ? t.args.path : "";
        if (t.state !== "done" || !DESIGN_FILE.test(p) || (t.name !== "write_file" && t.name !== "edit_file")
          || seenDesigns.current.has(t.id)) continue;
        seenDesigns.current.add(t.id);
        openPanel({ kind: "model3d", folder, path: inFolder(p, folder), at: Date.now() });
      }
    }
  }, [live, folder, openPanel]);

  // Keep the newest text in view unless the reader scrolled up.
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  });

  const llms = useMemo(() => (models?.llm ?? []).filter((m) => m.installed), [models]);
  // The cloud model (0.37.0): in the model menu and as Continue in the cloud, where a turn may go to the cloud -
  // a project that lets hard tasks go there, with Settings -> Cloud set up.
  const cloudCfg = settings?.cloud ?? {};
  const cloudOk = !!project?.settings.cloud_escalation && !!cloudCfg.api_key
    && (cloudCfg.provider === "anthropic" || !!cloudCfg.base_url);
  const chatModels = useMemo(() => cloudOk ? [...llms, { id: "cloud", name: `${cloudCfg.model || "Cloud model"} (cloud)`,
    kind: "cloud", installed: true, downloads: [], files: [] } as ModelEntry] : llms, [llms, cloudOk, cloudCfg.model]);
  // Picture models: downloaded, and not a turbo that needs its base (that one is for fast drafts).
  const pictureModels = useMemo(() => (models?.comfy ?? []).filter((m) => m.installed && !(m.requires ?? []).length), [models]);
  const pictureDefault = project?.settings.image_model ?? (settings?.images?.model as string | undefined) ?? "qwen-image-2.1";

  const effective: ComposerSettings = useMemo(() => {
    const cs = { ...(data?.chat.settings ?? {}), ...draft } as Partial<ChatSettings>;
    const ps = project?.settings;
    const agent = settings?.agent ?? {};
    const def = settings?.models?.default ?? models?.defaults?.default ?? llms[0]?.id ?? "";
    const model = cs.model ?? ps?.model ?? def;
    // The chat's choice, the project's, the model's own (Settings -> Models), then Settings -> Assistant.
    const entry = llms.find((m) => m.id === model);
    // Effort (0.38.0): the chat's, the project's, then Settings -> Assistant (a model's own thinking mode only
    // changes whether a default level thinks - as the Hub reads it).
    const level = levelOf(cs, ps, project ? agent.level_projects : agent.level_chats);
    const chosen = cs.level != null || typeof cs.thinking === "boolean";
    const mode = entry?.thinking_mode;
    const thinking = !chosen && (mode === "on" || mode === "off") ? mode === "on" : level !== "quick";
    return { model, thinking, level, effort: cs.effort ?? entry?.thinking?.default_effort ?? agent.effort ?? "medium",
      skills: cs.skills ?? [], libraries: cs.libraries ?? [], image_model: cs.image_model ?? null,
      image_loras: cs.image_loras ?? [], image_lora_strength: cs.image_lora_strength ?? {} };
  }, [data, draft, project, settings, models, llms]);

  const changeSettings = async (patch: Partial<ComposerSettings>) => {
    const p: Partial<ChatSettings> = { ...patch };
    if (!chatId) {
      setDraft((d) => ({ ...d, ...p }));
      return;
    }
    try {
      const chat = await api<ChatData["chat"]>(`/hub/api/chats/${chatId}`, { method: "PATCH", body: { settings: p } });
      setData((d) => (d ? { ...d, chat } : d));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const send = async (text: string, uploads: Upload[], answers: AnswersBlock[] = []): Promise<boolean> =>
    !!(await post(text, uploads, answers));

  /** A message sent: the turn that answers it ("" when it went into the turn at work; null when it failed). */
  const post = async (text: string, uploads: Upload[], answers: AnswersBlock[] = [],
    spoken = false): Promise<string | null> => {
    if (data?.persona?.read_aloud && !spoken) unlockAudio();   // the answer is read aloud later, from this key press
    try {
      await saveOpenDesign();                          // the open design as it is now (0.93.0)
      let id = chatId;
      if (!id) {
        const created = await api<{ id: number }>("/hub/api/chats", { body: { project_id: projectId ?? null,
          settings: draft } });
        id = created.id;
      }
      // Talk (0.130.0): said aloud - the model answers as speech, without thinking first (it is waited for)
      const r = await api<{ message: Message | null; run_id: string; queued?: string }>(`/hub/api/chats/${id}/messages`, {
        body: { text, attachments: uploads.map((u) => u.sha), refs, answers, ...(spoken
          ? { spoken: true, options: { level: "quick" } } : {}) } });
      onRefs(pinned ? [pinned] : []);                 // the open design goes with the next one too
      if (r.queued || !r.message) {                    // the turn at work reads it after the step it is on
        stick.current = true;
        return "";
      }
      if (!chatId) {
        refreshLists();
        keepPanel();
        navigate({ name: "chat", id }, true);
        return r.run_id;
      }
      const message = r.message;
      const wasArchived = !!data?.chat.archived;      // a new message puts it back in the list (0.69.0)
      setData((d) => (d ? { ...d, messages: [...d.messages, message], chat: { ...d.chat, archived: 0 } } : d));
      if (wasArchived) refreshLists();
      attach(r.run_id);
      return r.run_id;
    } catch (e) {
      toast((e as Error).message, "fault");
      return null;
    }
  };

  /** Talk: a turn heard. A turn still at work was talked over - it is stopped first, and the new one answers. */
  const sendSpoken = async (text: string, _turn: TalkTurn): Promise<string | null> => {
    if (!chatId) return null;                        // (Talk opens on a chat's own page)
    const busy = liveRef.current;
    if (busy) {
      await api(`/hub/api/runs/${busy.runId}/stop`, { method: "POST" }).catch(() => undefined);
      for (let i = 0; i < 50 && liveRef.current?.runId === busy.runId; i++) {
        await new Promise((ok) => window.setTimeout(ok, 100));
      }
    }
    return (await post(text, [], [], true)) || null;
  };
  /** Talk opened: on a new chat the chat is saved first and Talk opens on its own page (see talkHandOver). */
  const openTalk = async () => {
    if (chatId) {
      setTalking(true);
      return;
    }
    try {
      const created = await api<{ id: number }>("/hub/api/chats", { body: { project_id: projectId ?? null,
        settings: draft } });
      talkHandOver = { chat: created.id, at: Date.now(), made: true };
      refreshLists();
      keepPanel();
      navigate({ name: "chat", id: created.id }, true);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  /** End talk. A chat made for Talk in which nothing was said is deleted again. */
  const endTalk = async () => {
    setTalking(false);
    if (handOver?.made && chatId && !liveRef.current && (data?.messages.length ?? 0) === 0) {
      const fresh = await api<ChatData>(`/hub/api/chats/${chatId}`).catch(() => null);
      if (fresh && fresh.messages.length === 0) await remove();
    }
  };
  // the answer as it streams, for Talk to say
  useEffect(() => {
    if (live && talk.current) talk.current.feed(live.runId, answerOf(live.items), false);
  }, [live]);

  const stop = async () => {
    if (!live) return;
    try {
      await api(`/hub/api/runs/${live.runId}/stop`, { method: "POST" });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const retry = async (messageId?: number) => {
    try {
      const r = await api<{ run_id: string }>(`/hub/api/chats/${chatId}/retry`, { body: { message_id: messageId ?? null } });
      await load();
      attach(r.run_id);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const continueTurn = async (cloud = false) => {
    try {
      const r = await api<{ run_id: string }>(`/hub/api/chats/${chatId}/continue`, { body: cloud ? { cloud: true } : {} });
      await load();
      attach(r.run_id);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const saveEdit = async (messageId: number, text: string) => {
    try {
      const r = await api<{ run_id: string }>(`/hub/api/chats/${chatId}/edit`, { body: { message_id: messageId, text } });
      setEditing(null);
      await load();
      attach(r.run_id);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const rename = async (title: string) => {
    setRenaming(false);
    if (!chatId || !title.trim() || title === data?.chat.title) return;
    try {
      const chat = await api<ChatData["chat"]>(`/hub/api/chats/${chatId}`, { method: "PATCH", body: { title } });
      setData((d) => (d ? { ...d, chat } : d));
      refreshLists();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  // Continue in a new chat (0.27.0): the new chat's first answer is the notes, written while it opens.
  const handover = async () => {
    if (!chatId) return;
    if (data?.persona) {                              // 0.74.0: a persona's next chat starts from its notes about you
      try {
        const r = await api<{ chat: { id: number } }>(`/hub/api/personas/${data.persona.id}/chat`, { method: "POST" });
        refreshLists();
        navigate({ name: "chat", id: r.chat.id });
      } catch (e) {
        toast((e as Error).message, "fault");
      }
      return;
    }
    try {
      const r = await api<{ chat: ChatData["chat"]; run_id: string; archived?: number }>(`/hub/api/chats/${chatId}/handover`, { body: {} });
      refreshLists();
      navigate({ name: "chat", id: r.chat.id });
      const old = chatId;                               // 0.69.0: the chat it continues is archived
      if (r.archived) toast("The chat it continues is archived - its first message links to it.", "info", {
        label: "Keep it in the list", run: () => { unarchive(old, refreshLists, toast); } });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const remove = async () => {
    if (!chatId) return;
    try {
      await api(`/hub/api/chats/${chatId}`, { method: "DELETE" });
      refreshLists();
      navigate(project ? { name: "project", id: project.id } : "/", true);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const openArtifact = (ref: ArtifactRef) => chatId && openPanel({ kind: "artifact", chatId, id: ref.id, version: ref.version });
  // The skill card's "Use in a new chat": a new chat with that skill chosen.
  const chatWithSkill = (ref: string) => {
    setMessageDraft("", [ref]);
    navigate(project ? { name: "project-new-chat", id: project.id } : "/");
  };
  const turns = useMemo(() => (data ? buildTurns(data.messages, data.runs, live?.runId) : []), [data, live?.runId]);
  // A note written while a turn worked splits it in parts: the run's summary goes under the last part.
  const lastPart = useMemo(() => {
    const m = new Map<string, number>();
    turns.forEach((t, i) => { if (t.type === "assistant" && t.runId) m.set(t.runId, i); });
    return m;
  }, [turns]);
  const lastAssistant = [...turns].reverse().find((t) => t.type === "assistant") as AssistantTurn | undefined;
  const running = !!live && live.status !== "done" && live.status !== "error" && live.status !== "cancelled";

  if (missing) {
    return (
      <div className="main">
        <div className="topbar"><h1>Chat not found</h1></div>
        <div className="page"><p className="lead">This chat was deleted, or the link is wrong.</p>
          <a className="btn" {...linkProps("/")}>Start a new chat</a></div>
      </div>
    );
  }

  const title = data?.chat.title ?? (project ? `New chat in ${project.name}` : "New chat");
  const persona = data?.persona ?? null;                 // 0.74.0: a chat with a persona
  const showFiles = (select?: string) => folder && openPanel({ kind: "files", folder, select, at: Date.now() });
  // The 3D editor (0.87.0): a design to open, or a new one - in hub/ in a project that syncs one folder.
  const syncs = project?.settings.sync_folder;
  const own = syncs && syncs !== "." ? "hub/" : "";
  const open3d = (path?: string) => folder && openPanel({ kind: "model3d", folder, path: path ?? "", create: !path, own,
    at: Date.now() });
  // Make 3D model, on a new chat (0.93.0): the chat is made now - its folder keeps the design - with a new design open.
  const make3d = async () => {
    if (folder) {                                    // a project's new chat: the project's folder is there already
      open3d();
      return;
    }
    try {
      const created = await api<{ id: number }>("/hub/api/chats", { body: { project_id: projectId ?? null, settings: draft } });
      refreshLists();
      keepPanel();
      openPanel({ kind: "model3d", folder: { kind: "chat", id: created.id }, path: "", create: true, own: "", at: Date.now() });
      navigate({ name: "chat", id: created.id }, true);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const fileHandlers: FileHandlers = {
    src: fileSrc,
    download: (f) => download(`${fileSrc(f)}&download=true`, f.path.split("/").pop()),
    downloadAll: (fs) => {
      if (folderKey) downloadZip(`/hub/api/folders/${folderKey}/zip?` + fs.map((f) => `path=${encodeURIComponent(f.path)}`)
        .join("&")).catch((e) => toast((e as Error).message, "fault"));
    },
    open: (f) => (OPENS_IN_3D.test(f.path) ? open3d(f.path) : showFiles(f.path)),
    run: folder ? (f) => { runInTab(folder, f.path).catch((e) => toast((e as Error).message, "fault")); } : undefined,
    add: (f) => onRefs((r) => (r.includes(f.path) ? r.filter((x) => x !== f.path) : [...r, f.path])),
    added: (f) => refs.includes(f.path),
  };

  return (
    <div className="main">
      <div className="topbar">
        <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label="Open the menu"><Menu size={18} /></button>
        {persona && <a className="persona-chip" {...linkProps({ name: "personas", id: persona.id })}
          title={`${persona.name}${persona.role ? `, ${persona.role}` : ""} - the persona's page`}>
          <Avatar persona={persona} size={26} /><span className="hide-narrow">{persona.name}</span></a>}
        {renaming ? (
          <input className="input" autoFocus defaultValue={data?.chat.title} style={{ maxWidth: 420 }}
            onBlur={(e) => rename(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") rename((e.target as HTMLInputElement).value); if (e.key === "Escape") setRenaming(false); }} />
        ) : (
          <h1 className="ellipsis" onDoubleClick={() => chatId && setRenaming(true)}>{title}</h1>
        )}
        {project && <a className="tag" {...linkProps({ name: "project", id: project.id })}>{project.name}</a>}
        {data?.chat.test_run && <a className="tag" {...linkProps({ name: "settings", tab: "tests" })}
          title="A test case's chat: not in the chat list, deleted with its run">Test</a>}
        {!!data?.chat.archived && <a className="tag" {...linkProps({ name: "archived" })}
          title="Out of the chat list, kept under Archived. A new message puts it back, or Unarchive in the ⋯ menu">Archived</a>}
        <span className="grow" />
        {folder && <button className="btn quiet small" onClick={() => showFiles()}>
          <FolderOpen size={15} /> Files</button>}
        {folder && (
          <MenuButton right className="btn quiet small" title="The 3D editor: models to print, made with the assistant"
            label={<><Box size={15} /> 3D</>} menuClassName="wide">
            {(close) => <DesignMenu store={hubFolder(folder)} onNew={() => { close(); open3d(); }} onOpen={(p) => { close(); open3d(p); }} />}
          </MenuButton>
        )}
        {chatId && (
          <MenuButton right className="icon-btn" label={<MoreHorizontal size={18} />} title="More">
            {(close) => (
              <>
                <ChatSpent runs={data?.runs ?? []} />
                <button className="menu-item" onClick={() => { close(); setRenaming(true); }}><Pencil size={15} /> Rename</button>
                {data && data.artifacts.length > 0 && data.artifacts.map((a) => (
                  <button key={a.id} className="menu-item" onClick={() => { close(); openPanel({ kind: "artifact", chatId, id: a.id }); }}>
                    <span className="tag">artifact</span> {a.title}</button>
                ))}
                {(data?.allowed?.length ?? 0) > 0 && <button className="menu-item" onClick={() => { close(); setShowAllowed(true); }}>
                  <ShieldCheck size={15} /><span>Allowed in this chat<small>{data!.allowed!.map((p) => allowedLabel(p.tool)).join(", ")}</small></span></button>}
                {!!(data?.chat.summary || data?.chat.summary_upto) && <button className="menu-item" onClick={() => { close(); setShowNotes(true); }}>
                  <NotebookPen size={15} /><span>Notes<small>What the earlier part of the chat was condensed into</small></span></button>}
                {(data?.messages.length ?? 0) > 0 && <button className="menu-item" disabled={running}
                  onClick={() => { close(); handover(); }}>
                  <MessageSquarePlus size={15} />{persona
                    ? <span>New chat with {persona.name}<small>It starts from {persona.name}'s notes about you</small></span>
                    : <span>Continue in a new chat<small>A fresh chat with notes from this one, and its files</small></span>}</button>}
                {data && !project && !data.chat.test_run && !persona && <button className="menu-item" disabled={running}
                  onClick={() => { close(); setShowMove(true); }}>
                  <FolderInput size={15} /><span>Move to a project<small>Its files go into the project, and it works there from now on</small></span></button>}
                {data && !data.chat.test_run && (data.chat.archived
                  ? <button className="menu-item" onClick={() => { close(); unarchive(chatId, refreshLists, toast); }}>
                    <ArchiveRestore size={15} /><span>Unarchive<small>Back in the chat list</small></span></button>
                  : <button className="menu-item" onClick={() => { close(); archiveWithUndo(chatId, data.chat.title, refreshLists, toast); }}>
                    <Archive size={15} /><span>Archive<small>Out of the chat list, kept under Archived</small></span></button>)}
                <div className="menu-sep" />
                <button className="menu-item" onClick={() => { close(); download(`/hub/api/chats/${chatId}/export?format=md`); }}>
                  <FileText size={15} /> Export as Markdown</button>
                <button className="menu-item" onClick={() => { close(); download(`/hub/api/chats/${chatId}/export?format=zip`); }}>
                  <Download size={15} /><span>Export for troubleshooting<small>Everything about the chat, as a ZIP</small></span></button>
                <div className="menu-sep" />
                <button className="menu-item" style={{ color: "var(--fault)" }} onClick={() => { close(); remove(); }}>
                  <Trash2 size={15} /> Delete chat</button>
              </>
            )}
          </MenuButton>
        )}
      </div>

      {showAllowed && chatId && <AllowedInChat chatId={chatId} allowed={data?.allowed ?? []}
        onChange={(allowed) => setData((d) => (d ? { ...d, allowed } : d))} onClose={() => setShowAllowed(false)} />}
      {showNotes && chatId && data && <ChatNotes chatId={chatId} notes={data.chat.summary ?? ""}
        onSaved={(chat) => setData((d) => (d ? { ...d, chat } : d))} onClose={() => setShowNotes(false)} />}
      {showMove && chatId && data && <MoveToProject chatId={chatId} title={data.chat.title} onClose={() => setShowMove(false)}
        onMoved={(r) => {
          setShowMove(false);
          refreshLists();
          load();
          openPanel({ kind: "files", folder: { kind: "project", id: r.project.id }, at: Date.now() });   // where they went
          toast(`Moved into the project ${r.project.name}`);
        }} />}

      <div className="scroll" ref={scroller} onScroll={(e) => {
        const el = e.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 90;
      }}>
        <div className="column">
          {!chatId && (
            <div className="welcome">
              <h2>{project ? project.name : "What are we working on?"}</h2>
              <p>{project
                ? "This chat works in the project's files. Everything the assistant changes is kept in the project's history."
                : "Ask, attach files or pictures, ask for a picture, or have it build something. It runs on your own card."}
                {" "}<a {...linkProps("/help")}>What you can ask for</a></p>
              <div className="welcome-actions">
                <button type="button" className="btn" onClick={() => void make3d()}
                  title="A new design in the 3D editor beside the chat: shapes, holes and text on the printer's plate - the assistant can work on it too">
                  <Box size={16} /> Make 3D model</button>
              </div>
            </div>
          )}
          <div className="messages">
            {persona?.greeting && (
              <div className="msg-assistant">
                <PersonaName persona={persona} />
                <Markdown text={persona.greeting} />
              </div>
            )}
            {turns.map((t, i) => t.type === "user" ? (
              <UserMessage key={`u${t.message.id}`} message={t.message} editing={editing === t.message.id}
                canEdit={!running} onEdit={() => setEditing(t.message.id)} onCancel={() => setEditing(null)}
                onSave={(text) => saveEdit(t.message.id, text)} onOpenFile={folder ? showFiles : undefined} />
            ) : (
              <div className="msg-assistant" key={t.key}>
                {persona && <PersonaName persona={persona} />}
                <Items items={t.items} actions={{ openArtifact, chatWithSkill }} />
                {(!t.runId || lastPart.get(t.runId) === i) && (() => {
                  const files = folder ? producedFiles(t.run) : [];
                  const why = unfinished(t.run);
                  const go = why && !running && t === lastAssistant ? () => continueTurn() : undefined;
                  return files.length ? <FilesCard files={files} handlers={fileHandlers} unfinished={why} onContinue={go} />
                    : why ? <UnfinishedNote why={why} onContinue={go} /> : null;
                })()}
                <TurnFoot turn={t} names={modelNames} canRetry={!running && t === lastAssistant}
                  stats={!t.runId || lastPart.get(t.runId) === i} onRetry={() => retry()}
                  say={persona?.speech && chatId && t.text ? { pid: persona.id, chatId, messageId: t.firstMessageId } : undefined}
                  onCloud={cloudOk && !running && t === lastAssistant && effective.model !== "cloud"
                    ? () => continueTurn(true) : undefined} />
                {!running && t === lastAssistant && isLong(data?.context) && <LongChatHint onContinue={handover}
                  label={persona ? `New chat with ${persona.name}` : undefined} />}
              </div>
            ))}
            {live && (() => {
              const segs = liveSegments(live.items);
              const tail = segs.length && segs[segs.length - 1].kind === "assistant" ? segs.length - 1 : -1;
              const state = <LiveState live={live} queueCurrent={queue?.current ?? null} names={modelNames} />;
              return <>
                {segs.map((seg, i) => seg.kind === "user" ? (
                  <UserMessage key={`lu${seg.id}`} message={seg.message} editing={false} canEdit={false}
                    onEdit={() => undefined} onCancel={() => undefined} onSave={() => undefined}
                    onOpenFile={folder ? showFiles : undefined} />
                ) : (
                  <div className="msg-assistant" key={`la${i}`}>
                    {persona && <PersonaName persona={persona} />}
                    <Items items={seg.items} actions={{ openArtifact, chatWithSkill, runId: live.runId, live: true,
                      stopThinking: () => api(`/hub/api/runs/${live.runId}/stop-thinking`, { method: "POST" }) }} />
                    {i === tail && state}
                  </div>
                ))}
                {tail < 0 && <div className="msg-assistant">{state}</div>}
                {live.pending.map((n) => <PendingNote key={n.id} content={n.content} />)}
              </>;
            })()}
          </div>
        </div>
      </div>

      <div className="composer-wrap">
        <div className="column">
          {talking && chatId && <TalkBar engine={talk} chatId={chatId} onHeard={sendSpoken}
            first={handOver?.text && handOver.turn ? { text: handOver.text, turn: handOver.turn } : undefined}
            onClose={() => void endTalk()} onError={(m) => toast(m, "fault")}
            onSaved={() => { void load(); refreshLists(); }} />}
          <Composer running={running} onSend={send} onStop={stop} settings={effective} onSettings={changeSettings}
            simple={!!persona} showLibraries={!persona}
            answered={answeredIn(data?.messages ?? [])}
            models={chatModels} pictureModels={pictureModels} pictureDefault={pictureDefault} libraries={libraries} skills={skills} autoFocus
            loras={loras}
            placeholder={running ? "Add something while it works" : persona ? `Write to ${persona.name}`
              : project ? `Ask about ${project.name}, or give it a task` : undefined}
            refs={folder ? refs : []} onRemoveRef={(p) => onRefs((r) => r.filter((x) => x !== p))} onOpenRef={(p) => showFiles(p)}
            onBrowseFiles={folder ? () => showFiles() : undefined} browseLabel={project ? "Project files" : "This chat's files"}
            onManageSkills={() => navigate({ name: "skills" })} />
          <div className="hint hint-row">
            <span>{running ? "What you send now is read after the step it is working on. The square stops it."
              : <>Enter sends, Shift+Enter makes a new line. Paste or drop files to attach them
              {folder ? <>, or put {project ? "project" : "the chat's"} files in the message from <b>Files</b>.</> : "."}</>}</span>
            {!talking && <button type="button" className="btn small talk-open" onClick={() => void openTalk()}
              title="Talk in English - with the chat's model, which hears you and answers aloud, or with Haru, which listens and speaks at the same time">
              <Mic size={14} /> Talk</button>}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Talk: the answer's text in a live turn - after the last message written into it. */
function answerOf(items: Item[]): string {
  let out: string[] = [];
  for (const it of items) {
    if (it.kind === "user") out = [];
    else if (it.kind === "text") out.push(it.text);
  }
  return out.join("\n\n");
}

/** Long enough that a fresh chat would answer better (0.27.0): condensed, or its last request over 60 % full. */
export function isLong(ctx: ChatData["context"]): boolean {
  return !!ctx && (ctx.condensed || (ctx.limit > 0 && ctx.used >= 0.6 * ctx.limit));
}

function LongChatHint({ onContinue, label = "Continue in a new chat" }: { onContinue: () => void; label?: string }) {
  return (
    <div className="long-hint" role="note">
      <span>This chat is getting long - a fresh chat answers better.</span>
      <button className="btn small" onClick={onContinue}><MessageSquarePlus size={14} /> {label}</button>
    </div>
  );
}

/** The notes the earlier part of the chat was condensed into (0.27.0): read, and corrected by the user. */
function ChatNotes({ chatId, notes, onSaved, onClose }: { chatId: number; notes: string;
  onSaved: (chat: ChatData["chat"]) => void; onClose: () => void }) {
  const { toast } = useApp();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(notes);
  const save = async () => {
    try {
      const chat = await api<ChatData["chat"]>(`/hub/api/chats/${chatId}/notes`, { method: "PUT", body: { text } });
      onSaved(chat);
      setEditing(false);
      toast("Notes saved - the assistant reads them from the next answer on", "run");
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <Modal wide title="Notes on this chat" onClose={onClose} footer={editing ? <>
      <button className="btn" onClick={() => { setEditing(false); setText(notes); }}>Cancel</button>
      <button className="btn primary" onClick={save}>Save</button></> : <>
      <button className="btn" onClick={() => setEditing(true)}><Pencil size={14} /> Edit</button>
      <button className="btn primary" onClick={onClose}>Close</button></>}>
      <p className="small muted" style={{ marginTop: 0 }}>The earlier part of this chat was condensed into these notes to
        make room; the assistant reads them with every answer, and can still look up anything from before. Correct them if
        something is wrong or missing.</p>
      {editing
        ? <textarea className="input mono notes-edit" value={text} onChange={(e) => setText(e.target.value)} autoFocus
            aria-label="Notes" />
        : <div className="notes-text"><Markdown text={notes} /></div>}
    </Modal>
  );
}

interface UserMessageProps { message: Message; editing: boolean; canEdit: boolean; onEdit: () => void;
  onCancel: () => void; onSave: (text: string) => void; onOpenFile?: (path: string) => void }

export function UserMessage(props: UserMessageProps) {
  return <Crash kind="item" at={String(props.message.id)}><UserMessageBody {...props} /></Crash>;
}

function UserMessageBody({ message, editing, canEdit, onEdit, onCancel, onSave, onOpenFile }: UserMessageProps) {
  const text = message.content.filter((b) => b.type === "text").map((b) => (b as { text: string }).text).join("\n\n");
  const files = message.content.filter((b) => b.type === "image" || b.type === "file" || b.type === "file_ref");
  const answers = message.content.filter((b): b is AnswersBlock => b.type === "answers");
  const whileWorking = message.content.some((b) => b.type === "text" && b.while_working);
  const spoken = message.content.some((b) => b.type === "text" && b.spoken);
  const [value, setValue] = useState(text);
  if (isContinue(message)) return <div className="msg-continued" role="note">
    {message.content.some((b) => b.type === "continue" && b.cloud) ? "Continued in the cloud" : "Continued"}</div>;
  const talked = message.content.find((b): b is DialogueBlock => b.type === "dialogue");
  if (talked) return <DialogueCard block={talked} />;
  const from = message.content.find((b) => b.type === "handover") as { chat_id: number; title: string } | undefined;
  if (from) return (
    <div className="msg-continued msg-handover" role="note">
      <span>Continued from <a {...linkProps({ name: "chat", id: from.chat_id })}>{from.title}</a></span>
    </div>
  );
  return (
    <div className="msg-user">
      {whileWorking && <div className="msg-note">Sent while it worked</div>}
      {spoken && <div className="msg-note"><Mic size={12} /> Said in Talk</div>}
      {files.length > 0 && (
        <div className="attachments">
          {files.map((b, i) => b.type === "image" ? (
            <a key={i} className="thumb" href={mediaUrl(b.sha)} target="_blank" rel="noreferrer" title={b.ref ? b.path : b.name}>
              <img src={mediaUrl(b.sha)} alt={b.name ?? "attached image"} loading="lazy" /></a>
          ) : b.type === "file" ? (
            <a key={i} className="file-chip" download={b.name}
              href={mediaUrl(b.sha).startsWith("blob:") ? mediaUrl(b.sha) : `${mediaUrl(b.sha)}?download=1`}>{b.name}</a>
          ) : b.type === "file_ref" ? (
            <button key={i} className="file-chip" disabled={!onOpenFile} onClick={() => onOpenFile?.(b.path)}
              title={`Show ${b.path}`}>
              <FileText size={14} /><span className="ellipsis">{b.path}</span></button>
          ) : null)}
        </div>
      )}
      {answers.map((b, i) => (
        <div key={`a${i}`} className="msg-answers">
          <div className="label"><Sparkles size={13} /> {b.title || b.skill}</div>
          {b.items.map((it, j) => <div key={j} className="item">{it.q} <b>{it.a.join(", ")}</b></div>)}
        </div>
      ))}
      {editing ? (
        <div className="stack" style={{ width: "min(640px, 80vw)" }}>
          <textarea className="textarea" value={value} autoFocus onChange={(e) => setValue(e.target.value)} rows={4} />
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button className="btn small" onClick={onCancel}>Cancel</button>
            <button className="btn primary small" onClick={() => onSave(value)} disabled={!value.trim()}>Send again</button>
          </div>
        </div>
      ) : (
        text && <div className="bubble">{text}</div>
      )}
      {!editing && (
        <div className="tools">
          <button className="icon-btn small" onClick={() => copyText(text)} aria-label="Copy"><Copy size={14} /></button>
          {canEdit && <button className="icon-btn small" onClick={onEdit} aria-label="Edit and send again"><Pencil size={14} /></button>}
        </div>
      )}
    </div>
  );
}

/** Talk with Haru (0.131.0): a voice conversation kept in the chat - both sides, the user's as heard. */
function DialogueCard({ block }: { block: DialogueBlock }) {
  const [all, setAll] = useState(block.lines.length <= 10);
  const lines = all ? block.lines : block.lines.slice(0, 8);
  const m = Math.floor(block.seconds / 60);
  const length = m ? `${m} min ${Math.round(block.seconds % 60)} s` : `${Math.round(block.seconds)} s`;
  const text = block.lines.map((ln) => `${ln.who === "user" ? "You" : block.with}: ${ln.text}`).join("\n");
  return (
    <div className="msg-dialogue">
      <div className="msg-note"><Phone size={12} /> Talked with {block.with} for {length} ({block.model})</div>
      <div className="dialogue-lines">
        {lines.map((ln, i) => (
          <div key={i} className={`dialogue-line ${ln.who}`}>
            <span className="who">{ln.who === "user" ? "You" : block.with}</span>
            <span className="said">{ln.text}</span>
          </div>
        ))}
      </div>
      <div className="row small">
        {!all && <button type="button" className="btn small" onClick={() => setAll(true)}>
          Show all {block.lines.length} lines</button>}
        <button type="button" className="btn small" onClick={() => copyText(text)}><Copy size={14} /> Copy</button>
        {!block.heard && <span className="faint">Your side was not written down (no speech recognition downloaded).</span>}
      </div>
    </div>
  );
}

/** A message sent while the turn works, before the model has read it. */
function PendingNote({ content }: { content: Block[] }) {
  const text = content.filter((b) => b.type === "text").map((b) => (b as { text: string }).text).join("\n\n");
  const files = content.filter((b) => b.type === "image" || b.type === "file" || b.type === "file_ref");
  return (
    <div className="msg-user pending-note">
      <div className="msg-note"><Lamp state="wait" size="sm" /> Waiting: it reads this after the step it is on</div>
      {files.length > 0 && (
        <div className="attachments">
          {files.map((b, i) => b.type === "image" ? (
            <span key={i} className="thumb"><img src={mediaUrl(b.sha)} alt={b.name ?? "attached image"} /></span>
          ) : <span key={i} className="file-chip">{b.type === "file_ref" ? b.path : b.name}</span>)}
        </div>
      )}
      {text && <div className="bubble">{text}</div>}
    </div>
  );
}

export function runStats(run: RunRecord | undefined, names: Record<string, string>): string {
  if (!run) return "";
  const parts: string[] = [];
  const models = Array.from(new Set(run.steps.filter((s) => s.type === "model").map((s) => s.model ?? "")));
  if (models.length) parts.push(models.map((m) => names[m] ?? m).join(" and "));
  const secs = run.steps.reduce((a, s) => a + (s.depth ? 0 : Number(s.seconds ?? 0)), 0);
  if (secs >= 0.05) parts.push(seconds(secs));
  const out = run.usage?.completion_tokens;
  if (out) parts.push(`${tokens(out)} tokens`);
  const tps = run.steps.filter((s) => s.type === "model" && s.tps).map((s) => s.tps!);
  if (tps.length) parts.push(`${Math.round(tps.reduce((a, b) => a + b, 0) / tps.length)} tokens/s`);
  if (run.usage?.energy_wh != null) parts.push(`${energy(run.usage.energy_wh)} (${money(run.usage.cost)})`);   // 0.24.0
  if (run.status === "cancelled") parts.push("stopped");
  if (run.status === "error") parts.push("failed");
  return parts.join(", ");
}

/** What a chat's answers used of the card (0.24.0): answers counted from 0.24.0 on carry their energy. */
export function chatTotals(runs: RunRecord[]) {
  let wh = 0, kr = 0, read = 0, written = 0, counted = 0;
  for (const r of runs) {
    const u = r.usage ?? {};
    read += Math.max(0, (u.prompt_tokens ?? 0) - (u.cached_tokens ?? 0));
    written += u.completion_tokens ?? 0;
    if (u.energy_wh != null) {
      wh += u.energy_wh;
      kr += u.cost ?? 0;
      counted++;
    }
  }
  return { wh, kr, read, written, counted, answers: runs.length };
}

/** The head of a chat's ⋯ menu: what the chat used so far. */
export function ChatSpent({ runs }: { runs: RunRecord[] }) {
  if (!runs.length) return null;
  const t = chatTotals(runs);
  return (
    <div className="menu-head menu-spent" title="The card's own power reading while it answered this chat, at the price in Settings">
      {t.counted ? <>This chat: {energy(t.wh)}, {money(t.kr)}</> : "This chat: from before costs were counted"}
      <small>{t.answers} answer{t.answers === 1 ? "" : "s"} · {tokens(t.read)} tokens read, {tokens(t.written)} written
        {t.counted < t.answers ? ` · ${t.answers - t.counted} earlier answer${t.answers - t.counted === 1 ? "" : "s"} not measured` : ""}</small>
    </div>
  );
}

export function TurnFoot({ turn, names, canRetry, onRetry, stats = true, onCloud, say }: { turn: AssistantTurn;
  names: Record<string, string>; canRetry: boolean; onRetry: () => void; stats?: boolean; onCloud?: () => void;
  say?: { pid: string; chatId: number; messageId: number } }) {      // 0.74.0: a persona's answer, read aloud
  const { toast } = useApp();
  return (
    <div className="msg-foot">
      {say && <SayButton {...say} />}
      {turn.text && <button className="icon-btn small" aria-label="Copy the answer"
        onClick={async () => toast((await copyText(turn.text)) ? "Copied" : "Copying failed", "run")}><Copy size={14} /></button>}
      {canRetry && <button className="icon-btn small" aria-label="Answer again" onClick={onRetry}><RotateCcw size={14} /></button>}
      <span className="stats">{stats ? runStats(turn.run, names) : ""}</span>
      {stats && turn.run?.status === "error" && turn.run.error && <span className="notice fault" style={{ fontSize: 13 }}>{turn.run.error}</span>}
      {onCloud && <button className="btn quiet small" onClick={onCloud}
        title="The cloud model takes the work over from here (Settings, Cloud)"><Cloud size={14} /> Continue in the cloud</button>}
    </div>
  );
}

/** A persona's name and picture over its answers (0.74.0). */
function PersonaName({ persona }: { persona: { id: string; name: string; picture: string } }) {
  return <div className="persona-name"><Avatar persona={persona} size={24} /><b>{persona.name}</b></div>;
}

/** A persona's answer read aloud in its voice: made the first time (the speech model works on the CPU), then kept. */
function SayButton({ pid, chatId, messageId }: { pid: string; chatId: number; messageId: number }) {
  const { toast } = useApp();
  const p = usePlaying();
  const mine = p?.key === answerKey(chatId, messageId) ? p.state : null;
  const label = mine === "making" ? "Reading it aloud - a moment" : mine ? "Stop" : "Read aloud";
  return (
    <button className={`icon-btn small say-btn${mine ? " on" : ""}`} aria-label={label} title={label}
      onClick={() => {
        if (mine) {
          stopPlaying();
          return;
        }
        unlockAudio();
        playAnswer(pid, chatId, messageId).catch((e) => toast((e as Error).message, "fault"));
      }}>
      {mine === "making" ? <Lamp state="wait" size="sm" /> : mine ? <Square size={12} /> : <Volume2 size={14} />}
    </button>
  );
}

/** A lamp, what is happening and its figures: side by side when they fit, else the figures on their own line under
 *  it (0.28.3: on a phone both halves wrapped into two lines side by side). */
function RunLine({ lamp, what, figures }: { lamp: ReactNode; what: string; figures: string }) {
  return (
    <div className="run-state">{lamp}
      <span className="run-what"><span>{what}</span><span className="faint num">{figures}</span></span>
    </div>
  );
}

export function LiveState({ live, queueCurrent, names }: { live: LiveRun; queueCurrent: string | null; names: Record<string, string> }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => tick((x) => x + 1), 1000);
    return () => window.clearInterval(t);
  }, []);
  const secs = (Date.now() - live.started) / 1000;
  if (live.status === "queued") {
    const loading = live.position === 0 || (live.position == null && queueCurrent !== null);
    return (
      <RunLine lamp={<Lamp state="wait" />} figures={seconds(secs)} what={live.position && live.position > 0
        ? `Waiting for the card, ${live.position} job${live.position === 1 ? "" : "s"} ahead`
        : loading ? "Getting the card ready" : "Waiting for the card"} />
    );
  }
  if (live.status === "running") {
    const waiting = waitsForAnswer(live.items);
    return (
      <RunLine lamp={<Lamp state={waiting ? "act" : "run"} pulse={!waiting} />}
        what={waiting ? "Waiting for your answer" : `Working${live.model ? ` with ${names[live.model] ?? live.model}` : ""}`}
        figures={`${seconds(secs)}${live.steps ? `, ${live.steps} step${live.steps === 1 ? "" : "s"}` : ""}`
          + `${live.tps ? `, ${Math.round(live.tps)} tokens/s` : ""}`} />
    );
  }
  if (live.status === "error") return <div className="run-state"><Lamp state="fault" />{live.error ?? "The turn failed"}</div>;
  return null;
}


/** What an "Allow in this chat" answer allows, in words. */
export function allowedLabel(key: string): string {
  if (key === "internet:search") return "Web search";
  if (key === "internet:code") return "Internet for code";
  if (key.startsWith("internet:site:")) return `Pages from ${key.slice("internet:site:".length)}`;
  return toolLabel(key);
}

function AllowedInChat({ chatId, allowed, onChange, onClose }: { chatId: number;
  allowed: { tool: string; created_at: string }[]; onChange: (a: { tool: string; created_at: string }[]) => void;
  onClose: () => void }) {
  const { toast } = useApp();
  const takeBack = async (tool?: string) => {
    try {
      const r = await api<{ allowed: { tool: string; created_at: string }[] }>(`/hub/api/chats/${chatId}/allowed`,
        { method: "DELETE", query: tool ? { tool } : {} });
      onChange(r.allowed);
      if (!r.allowed.length) onClose();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <Modal title="Allowed in this chat" onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Close</button>
      <button className="btn danger" onClick={() => takeBack()} disabled={!allowed.length}>Take all back</button></>}>
      <p className="small muted" style={{ marginTop: 0 }}>You answered these with "Allow in this chat": the assistant does
        them in this chat without asking. They end when the chat is deleted.</p>
      <div className="perm-list">
        {allowed.map((p) => (
          <div key={p.tool} className="row" style={{ justifyContent: "space-between", padding: "6px 0" }}>
            <span>{allowedLabel(p.tool)}</span>
            <button className="btn quiet small" onClick={() => takeBack(p.tool)}>Take back</button>
          </div>
        ))}
      </div>
    </Modal>
  );
}
