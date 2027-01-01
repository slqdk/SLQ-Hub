// A folder's files: the tree, a viewer/editor, upload, and - in a project -
// each file's history with restore. Beside a chat, files can also be put in
// the next message (picked/onPick).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDownAZ, Box, Check, ChevronDown, ChevronRight, Clock, Download, File as FileIcon, FileArchive, FilePlus, Folder,
  FolderPlus, History, Link2, MessageSquarePlus, Pencil, Play, Plus, RefreshCw, Search, Trash2, Upload as UploadIcon } from "lucide-react";
import { api, RUNS_IN_TAB, runInTab, type FileData, type TreeData, type TreeEntry } from "../lib/api";
import { downloadZip } from "../lib/download";
import { OPENS_IN_3D } from "../model3d/files";
import { ago, bytes } from "../lib/format";
import { useApp } from "../state";
import { ConfirmButton, Modal } from "./ui";

export type Folder = { kind: "chat" | "project"; id: number };

interface Node { name: string; path: string; dir: boolean; size: number; modified: number; note?: string; children: Node[] }

/** The tree by name (folders first), or newest first (0.32.2) - a folder as new as the newest file in it. */
export type Order = "name" | "newest";
const ORDER_KEY = "slq.files.order";

function savedOrder(): Order {
  try {
    return localStorage.getItem(ORDER_KEY) === "newest" ? "newest" : "name";
  } catch {
    return "name";
  }
}

/** When a file last changed, short: the clock today, the day this year, the month before that. */
export function fileTime(sec: number, now: Date = new Date()): string {
  if (!sec) return "";
  const t = new Date(sec * 1000);
  if (t.toDateString() === now.toDateString()) return t.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  if (t.getFullYear() === now.getFullYear()) return t.toLocaleDateString(undefined, { day: "numeric", month: "short" });
  return t.toLocaleDateString(undefined, { month: "short", year: "numeric" });
}

function fullTime(sec: number): string {
  return sec ? new Date(sec * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
}

function buildTree(entries: TreeEntry[], by: Order = "name"): Node {
  const root: Node = { name: "", path: "", dir: true, size: 0, modified: 0, children: [] };
  const dirs = new Map<string, Node>([["", root]]);
  const sorted = [...entries].sort((a, b) => a.path.localeCompare(b.path));
  for (const e of sorted) {
    const parts = e.path.split("/");
    const name = parts[parts.length - 1];
    const parentPath = parts.slice(0, -1).join("/");
    let parent = dirs.get(parentPath);
    if (!parent) {                                   // a parent the listing skipped: make it
      parent = root;
      let acc = "";
      for (const p of parts.slice(0, -1)) {
        acc = acc ? `${acc}/${p}` : p;
        let d = dirs.get(acc);
        if (!d) {
          d = { name: p, path: acc, dir: true, size: 0, modified: 0, children: [] };
          parent.children.push(d);
          dirs.set(acc, d);
        }
        parent = d;
      }
    }
    const node: Node = { name, path: e.path, dir: e.dir, size: e.size, modified: e.modified, note: e.note, children: [] };
    parent.children.push(node);
    if (e.dir) dirs.set(e.path, node);
  }
  const newest = (n: Node): number => {               // a folder: as new as the newest thing in it
    if (n.dir) n.modified = Math.max(n.modified, ...n.children.map(newest));
    return n.modified;
  };
  newest(root);
  const cmp = (a: Node, b: Node) => (by === "newest" ? b.modified - a.modified : 0) || a.name.localeCompare(b.name);
  const order = (n: Node) => {
    n.children.sort((a, b) => (a.dir === b.dir ? cmp(a, b) : a.dir ? -1 : 1));
    n.children.forEach(order);
  };
  order(root);
  return root;
}

const base = (f: Folder) => `/hub/api/folders/${f.kind}/${f.id}`;

const MAX_MATCHES = 200;
const LOOK_MS = 6000;                 // how often the panel looks for changes

/** What a folder has more of than the list shows (0.132.1). */
const moreIn = (n: number): string => (n ? `${n.toLocaleString()} more here, not shown` : "Not looked into: the folder is too big");

export function Files({ folder, projectId, select, selectAt, picked, onPick, onOpen3d }: { folder: Folder;
  projectId?: number | null;
  select?: string;                   // a file to show (again, when selectAt changes)
  selectAt?: number;
  picked?: string[];                 // files in the next message
  onPick?: (path: string) => void;   // puts a file in the message, or takes it out
  onOpen3d?: (path: string) => void; // a design, STL, 3MF or OBJ into the 3D editor (0.87.0)
}) {
  const { toast } = useApp();
  const [tree, setTree] = useState<TreeData | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [sel, setSel] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [by, setBy] = useState<Order>(savedOrder);
  const [prompt, setPrompt] = useState<null | { title: string; label: string; value: string; action: (v: string) => Promise<void> }>(null);
  const upInput = useRef<HTMLInputElement>(null);
  const url = base(folder);
  const have = useRef("");            // the list on the screen: the Hub sends another only when something changed
  const failed = useRef("");          // the last look's error, said once and not at every look

  const refresh = useCallback(async () => {
    try {
      const t = await api<TreeData>(`${url}/tree`, { query: { have: have.current } });
      failed.current = "";
      if (t.same) return;
      have.current = t.sig;
      setTree(t);
    } catch (e) {
      const why = (e as Error).message;
      if (why !== failed.current) toast(why, "fault");
      failed.current = why;
    }
  }, [url, toast]);

  useEffect(() => {
    have.current = "";
    setTree(null);
    setSel(null);
    refresh();
    // Then a look every few seconds - later when one takes long (a folder of very many files), none while the page is
    // not seen.
    let timer = 0;
    let gone = false;
    const look = async () => {
      const t0 = performance.now();
      if (!document.hidden) await refresh();
      if (!gone) timer = window.setTimeout(look, Math.max(LOOK_MS, 10 * (performance.now() - t0)));
    };
    timer = window.setTimeout(look, LOOK_MS);
    return () => {
      gone = true;
      window.clearTimeout(timer);
    };
  }, [refresh]);

  // Select a file and open the folders above it.
  const reveal = useCallback((path: string) => {
    setSel(path);
    const parts = path.split("/");
    setOpen((o) => {
      const n = new Set(o);
      for (let i = 1; i < parts.length; i++) n.add(parts.slice(0, i).join("/"));
      return n;
    });
  }, []);

  // Asked to show a file (one named in a message).
  useEffect(() => {
    if (!select) return;
    reveal(select);
    setQ("");
  }, [select, selectAt, url, reveal]);

  const root = useMemo(() => buildTree(tree?.entries ?? [], by), [tree, by]);
  const pickedSet = useMemo(() => new Set(picked ?? []), [picked]);
  const matches = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) return null;
    const hits = (tree?.entries ?? []).filter((e) => !e.dir && terms.every((t) => e.path.toLowerCase().includes(t)));
    return by === "newest" ? [...hits].sort((a, b) => b.modified - a.modified) : hits;
  }, [q, tree, by]);
  const flip = () => setBy((o) => {
    const next: Order = o === "newest" ? "name" : "newest";
    try {
      localStorage.setItem(ORDER_KEY, next);
    } catch { /* the order is a convenience: without storage it lasts until the page is reloaded */ }
    return next;
  });
  // Which folders are not listed whole, in words ("assets has 1,200 more"), or "".
  const unlisted = useMemo(() => {
    const cut = Object.entries(tree?.cut ?? {});
    const name = ([path, n]: [string, number]) => `${path || "the top folder"} has ${n ? `${n.toLocaleString()} more` : "more"}`;
    return cut.slice(0, 3).map(name).join(", ") + (cut.length > 3 ? `, and ${cut.length - 3} more folders` : "");
  }, [tree]);
  const selected = tree?.entries.find((e) => e.path === sel) ?? null;
  const currentDir = selected ? (selected.dir ? selected.path : selected.path.split("/").slice(0, -1).join("/")) : "";

  const uploadFiles = async (files: FileList) => {
    const fd = new FormData();
    for (const f of Array.from(files)) fd.append("files", f, f.name);
    fd.append("dir", currentDir);
    try {
      const r = await api<{ saved: string[] }>(`${base(folder)}/upload`, { form: fd });
      const into = r.saved[0]?.includes("/") ? r.saved[0].slice(0, r.saved[0].lastIndexOf("/")) : "";
      toast(`Uploaded ${r.saved.length} file${r.saved.length === 1 ? "" : "s"}${into && into !== currentDir
        ? ` to ${into}/` : ""}`, "run");
      refresh();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  const zip = () => downloadZip(`${url}/zip`).catch((e) => toast((e as Error).message, "fault"));

  const ask = (title: string, label: string, value: string, action: (v: string) => Promise<void>) =>
    setPrompt({ title, label, value, action });

  const newFile = () => ask("New file", "Path", currentDir ? `${currentDir}/` : "", async (p) => {
    await api(`${base(folder)}/file`, { method: "PUT", body: { path: p, text: "" } });
    await refresh();
    setSel(p);
  });
  const newFolder = () => ask("New folder", "Path", currentDir ? `${currentDir}/` : "", async (p) => {
    await api(`${base(folder)}/mkdir`, { body: { path: p } });
    await refresh();
    setOpen((o) => new Set(o).add(p));
  });

  return (
    <div className={`files ${tree && tree.entries.length === 0 ? "single" : ""}`}>
      {tree && tree.entries.length === 0 ? (
        <div className="page" style={{ maxWidth: "40rem" }}>
          <p className="lead">The folder is empty. Upload files, or ask the assistant to make some.</p>
          <div className="row wrap">
            <button className="btn primary" onClick={() => upInput.current?.click()}><UploadIcon size={16} /> Upload files</button>
            <button className="btn" onClick={newFile}><FilePlus size={16} /> New file</button>
          </div>
        </div>
      ) : (
        <>
          <div className={`tree ${onPick ? "picking" : ""}`} aria-label="Files">
            <div className="row" style={{ padding: "0 4px 6px", gap: 2 }}>
              <button className="icon-btn small" onClick={() => upInput.current?.click()} aria-label="Upload files" title="Upload files"><UploadIcon size={15} /></button>
              <button className="icon-btn small" onClick={newFile} aria-label="New file" title="New file"><FilePlus size={15} /></button>
              <button className="icon-btn small" onClick={newFolder} aria-label="New folder" title="New folder"><FolderPlus size={15} /></button>
              <span className="grow" />
              <button className="icon-btn small" onClick={flip} aria-pressed={by === "newest"}
                aria-label={by === "newest" ? "Newest first: sort by name" : "Sorted by name: show the newest first"}
                title={by === "newest" ? "Newest first. Click to sort by name." : "Sorted by name. Click for the newest first."}>
                {by === "newest" ? <Clock size={15} /> : <ArrowDownAZ size={15} />}</button>
              <button className="icon-btn small" onClick={zip} aria-label="Download the folder as a ZIP"
                title="Download the folder as a ZIP"><FileArchive size={15} /></button>
              <button className="icon-btn small" onClick={refresh} aria-label="Refresh" title="Refresh"><RefreshCw size={14} /></button>
            </div>
            <label className="tree-find">
              <Search size={14} aria-hidden />
              <input value={q} placeholder="Find a file" aria-label="Find a file" onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Escape") setQ(""); }} />
            </label>
            {matches ? (
              <>
                {matches.slice(0, MAX_MATCHES).map((e) => {
                  const cut = e.path.lastIndexOf("/");
                  return (
                    <div className="tree-row" key={e.path}>
                      <button className="tree-item" aria-current={sel === e.path} title={`${e.path}, ${fullTime(e.modified)}`}
                        onClick={() => reveal(e.path)}>
                        <FileIcon size={14} />
                        <span className="ellipsis">{e.path.slice(cut + 1)}
                          {cut > 0 && <span className="faint"> {e.path.slice(0, cut)}</span>}</span>
                        <span className="tree-time">{fileTime(e.modified)}</span>
                      </button>
                      {onPick && !e.note && <PickButton path={e.path} on={pickedSet.has(e.path)} onPick={onPick} />}
                    </div>
                  );
                })}
                <div className="faint small" style={{ padding: "6px 10px" }}>
                  {matches.length === 0 ? "No file matches." : matches.length > MAX_MATCHES
                    ? `${MAX_MATCHES} of ${matches.length} files. Type more to narrow it down.` : null}
                  {unlisted && <p>Only listed files are searched here, and not all are: {unlisted}. The assistant can
                    search them all.</p>}
                </div>
              </>
            ) : (
              <>
                <TreeNodes nodes={root.children} depth={0} open={open} sel={sel} cut={tree?.cut ?? {}}
                  onToggle={(p) => setOpen((o) => { const n = new Set(o); n.has(p) ? n.delete(p) : n.add(p); return n; })}
                  onSelect={setSel} picked={pickedSet} onPick={onPick} />
                {tree?.cut[""] !== undefined && <div className="tree-more">{moreIn(tree.cut[""])}</div>}
              </>
            )}
          </div>
          <div className="file-view">
            {selected?.note ? (
              <div className="page" style={{ maxWidth: "36rem" }}><p className="lead">{selected.path}: {selected.note}.</p></div>
            ) : selected && !selected.dir ? (
              <FileView key={selected.path + selected.modified} folder={folder} entry={selected} projectId={projectId}
                picked={pickedSet.has(selected.path)} onPick={onPick} onOpen3d={onOpen3d}
                onChanged={refresh} onGone={() => { setSel(null); refresh(); }}
                onRename={() => ask("Rename or move", "New path", selected.path, async (p) => {
                  await api(`${base(folder)}/move`, { body: { src: selected.path, dst: p } });
                  await refresh();
                  setSel(p);
                })} />
            ) : (
              <div className="page faint" style={{ maxWidth: "36rem" }}>
                {tree && sel && !selected && <p className="notice">{sel} is not in the folder any more.</p>}
                {tree ? `${tree.files.toLocaleString()} file${tree.files === 1 ? "" : "s"}. Pick one to look at it or edit it.` : "Loading"}
                {unlisted && <p>Not all of them are listed: {unlisted}. The assistant can find and read those too, and
                  the ZIP has them all.</p>}
                {tree && <p><button className="btn small" onClick={zip}>
                  <FileArchive size={14} /> Download the folder as a ZIP</button></p>}
                {tree && onPick && <p>The + beside a file puts it in your next message: the assistant then has the file
                  as it is now, to change it or answer about it.</p>}
                {tree?.root && <div className="code-line">{tree.root}</div>}
              </div>
            )}
          </div>
        </>
      )}
      <input ref={upInput} type="file" multiple hidden onChange={(e) => { if (e.target.files?.length) uploadFiles(e.target.files); e.target.value = ""; }} />
      {prompt && <PromptModal {...prompt} onClose={() => setPrompt(null)} />}
    </div>
  );
}

function TreeNodes({ nodes, depth, open, sel, cut, onToggle, onSelect, picked, onPick }: { nodes: Node[]; depth: number;
  open: Set<string>; sel: string | null; cut: Record<string, number>; onToggle: (p: string) => void;
  onSelect: (p: string) => void; picked: Set<string>; onPick?: (p: string) => void }) {
  return (
    <>
      {nodes.map((n) => (
        <div key={n.path}>
          <div className="tree-row">
            <button className="tree-item" style={{ paddingLeft: 8 + depth * 14 }} aria-current={sel === n.path}
              title={n.note ?? (n.modified ? `${n.dir ? "Newest change inside" : "Changed"}: ${fullTime(n.modified)}` : undefined)}
              onClick={() => (n.dir ? (onToggle(n.path), onSelect(n.path)) : onSelect(n.path))}>
              {n.dir ? (open.has(n.path) ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span style={{ width: 13 }} />}
              {n.dir ? <Folder size={14} /> : n.note ? <Link2 size={14} /> : <FileIcon size={14} />}
              <span className="ellipsis">{n.name}</span>
              <span className="tree-time">{fileTime(n.modified)}</span>
            </button>
            {!n.dir && !n.note && onPick && <PickButton path={n.path} on={picked.has(n.path)} onPick={onPick} />}
          </div>
          {n.dir && open.has(n.path) && <TreeNodes nodes={n.children} depth={depth + 1} open={open} sel={sel} cut={cut}
            onToggle={onToggle} onSelect={onSelect} picked={picked} onPick={onPick} />}
          {n.dir && open.has(n.path) && cut[n.path] !== undefined && (
            <div className="tree-more" style={{ paddingLeft: 30 + (depth + 1) * 14 }}>{moreIn(cut[n.path])}</div>)}
        </div>
      ))}
    </>
  );
}

function PickButton({ path, on, onPick }: { path: string; on: boolean; onPick: (p: string) => void }) {
  const name = path.split("/").pop();
  return (
    <button className="icon-btn small tree-pick" aria-pressed={on} onClick={() => onPick(path)}
      aria-label={on ? `Take ${name} out of the message` : `Put ${name} in the message`}
      title={on ? "In your next message. Click to take it out." : "Put it in your next message"}>
      {on ? <Check size={14} /> : <Plus size={14} />}
    </button>
  );
}

function FileView({ folder, entry, projectId, picked, onPick, onOpen3d, onChanged, onGone, onRename }: { folder: Folder;
  entry: TreeEntry; projectId?: number | null; picked: boolean; onPick?: (path: string) => void;
  onOpen3d?: (path: string) => void; onChanged: () => void; onGone: () => void; onRename: () => void }) {
  const { toast } = useApp();
  const [file, setFile] = useState<FileData | null>(null);
  const [dirty, setDirty] = useState(false);
  const [history, setHistory] = useState(false);
  const host = useRef<HTMLDivElement>(null);
  const text = useRef("");
  const raw = `${base(folder)}/raw?path=${encodeURIComponent(entry.path)}`;
  const cut = entry.path.lastIndexOf("/");
  const isImage = /\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(entry.path);
  const isAudio = /\.(mp3|wav|ogg|oga|opus|m4a|aac|flac|weba)$/i.test(entry.path);
  const isVideo = /\.(mp4|webm|mov|m4v|ogv)$/i.test(entry.path);
  const isPdf = /\.pdf$/i.test(entry.path);
  const media = isImage || isAudio || isVideo || isPdf;          // shown from the file itself, not read as text

  const save = useCallback(async () => {
    try {
      await api(`${base(folder)}/file`, { method: "PUT", body: { path: entry.path, text: text.current } });
      setDirty(false);
      toast("Saved", "run");
      onChanged();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [folder, entry.path, toast, onChanged]);
  const saveRef = useRef(save);
  saveRef.current = save;

  useEffect(() => {
    let alive = true;
    if (media) return;
    api<FileData>(`${base(folder)}/file`, { query: { path: entry.path } }).then((f) => alive && setFile(f),
      (e) => toast((e as Error).message, "fault"));
    return () => {
      alive = false;
    };
  }, [folder, entry.path, media, toast]);

  useEffect(() => {
    if (!file || file.text == null || !host.current) return;
    text.current = file.text;
    let view: { destroy: () => void } | null = null;
    let cancelled = false;
    import("./editor").then(({ createEditor }) => {
      if (cancelled || !host.current) return;
      view = createEditor(host.current, file.text ?? "", entry.path, (t) => {
        text.current = t;
        setDirty(true);
      }, () => saveRef.current());
    });
    return () => {
      cancelled = true;
      view?.destroy();
    };
  }, [file, entry.path]);

  const remove = async () => {
    try {
      await api(`${base(folder)}/file`, { method: "DELETE", query: { path: entry.path } });
      toast(`Deleted ${entry.path}`, "run");
      onGone();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };

  return (
    <>
      <div className="file-bar">
        <span className="path" title={entry.path}>
          {cut > 0 && <span className="dir">{entry.path.slice(0, cut + 1)}</span>}
          <span className="name">{entry.path.slice(cut + 1)}</span>
        </span>
        <span className="faint small num meta">{bytes(entry.size)}, {ago(entry.modified)}</span>
        <span className="file-actions">
        {onPick && (
          <button className={`btn small ${picked ? "picked" : ""}`} aria-pressed={picked}
            onClick={async () => { if (dirty && !picked) await save(); onPick(entry.path); }}
            title={picked ? "In your next message. Click to take it out." : "Put this file in your next message"}>
            {picked ? <><Check size={14} /> In the message</> : <><MessageSquarePlus size={14} /> Add to chat</>}
          </button>
        )}
        {RUNS_IN_TAB.test(entry.path) && (
          <button className="btn small" title="Run the page with its scripts, in a tab of its own (it cannot reach the Hub)"
            onClick={() => runInTab(folder, entry.path, dirty ? save : undefined).catch((e) => toast((e as Error).message, "fault"))}>
            <Play size={14} /> Run in a new tab</button>
        )}
        {onOpen3d && OPENS_IN_3D.test(entry.path) && (
          <button className="btn small" onClick={async () => { if (dirty) await save(); onOpen3d(entry.path); }}
            title="Open it in the 3D editor beside the chat"><Box size={14} /> 3D editor</button>
        )}
        {file?.text != null && <button className="btn primary small" disabled={!dirty} onClick={save}>Save</button>}
        {projectId && <button className="icon-btn small" onClick={() => setHistory(true)} aria-label="History" title="History"><History size={15} /></button>}
        <button className="icon-btn small" onClick={onRename} aria-label="Rename or move" title="Rename or move"><Pencil size={15} /></button>
        <a className="icon-btn small" href={`${raw}&download=true`} aria-label="Download" title="Download"><Download size={15} /></a>
        <ConfirmButton className="icon-btn small" confirmText="Delete?" label="Delete" onConfirm={remove}><Trash2 size={15} /></ConfirmButton>
        </span>
      </div>
      {isImage ? (
        <div className="editor"><img className="preview-img" src={raw} alt={entry.path} /></div>
      ) : isAudio ? (
        <div className="editor media-view"><audio controls preload="metadata" src={raw} aria-label={`Play ${entry.path}`} /></div>
      ) : isVideo ? (
        <div className="editor media-view"><video className="preview-img" controls preload="metadata" src={raw} /></div>
      ) : isPdf ? (
        <div className="editor media-view pdf-view">
          <iframe className="preview-pdf" src={raw} title={entry.path} />
          <a className="btn small" href={raw} target="_blank" rel="noreferrer">Open in a new tab</a></div>
      ) : !file ? (
        <div className="page faint">Loading</div>
      ) : file.text == null ? (
        <div className="page"><p className="lead">{file.binary ? `A binary file (${file.mime}, ${bytes(file.size)}).`
          : `A text file of ${bytes(file.size)}: too big to edit here.`}</p>
          <a className="btn" href={raw} target="_blank" rel="noreferrer">Open</a></div>
      ) : (
        <div className="editor" ref={host} />
      )}
      {history && projectId && <FileHistory projectId={projectId} path={entry.path} onClose={() => setHistory(false)}
        onRestored={() => { setHistory(false); onChanged(); }} />}
    </>
  );
}

function FileHistory({ projectId, path, onClose, onRestored }: { projectId: number; path: string; onClose: () => void;
  onRestored: () => void }) {
  const { toast } = useApp();
  const [items, setItems] = useState<{ rev: number; author: string; origin: string; message: string; createdAt: string;
    deleted: boolean; size: number }[] | null>(null);
  const [preview, setPreview] = useState<{ rev: number; text: string } | null>(null);
  useEffect(() => {
    api<typeof items>(`/hub/api/projects/${projectId}/history`, { query: { path } }).then(setItems,
      (e) => toast((e as Error).message, "fault"));
  }, [projectId, path, toast]);
  const view = async (rev: number) => {
    try {
      const r = await api<{ text?: string } | string>(`/hub/api/projects/${projectId}/rev-file`, { query: { path, rev } });
      setPreview({ rev, text: typeof r === "string" ? r : r.text ?? "(binary)" });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const restore = async (rev: number) => {
    try {
      await api(`/hub/api/projects/${projectId}/restore`, { body: { path, rev } });
      toast(`Restored ${path} from revision ${rev}`, "run");
      onRestored();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <Modal title={`History of ${path}`} onClose={onClose} wide>
      {!items ? <div className="faint">Loading</div> : (
        <ul className="history" style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {items.map((h, i) => (
            <li key={h.rev}>
              <span className="tag num">r{h.rev}</span>
              <span className="grow">{h.deleted ? "Deleted" : h.message || "Changed"}
                <span className="faint small">, {h.author} via {h.origin}, {ago(h.createdAt)}</span></span>
              {!h.deleted && <button className="btn quiet small" onClick={() => view(h.rev)}>View</button>}
              {!h.deleted && i > 0 && <button className="btn small" onClick={() => restore(h.rev)}>Restore</button>}
            </li>
          ))}
        </ul>
      )}
      {preview && <><div className="label">Revision {preview.rev}</div><pre className="code-line" style={{ maxHeight: 360, whiteSpace: "pre-wrap" }}>{preview.text}</pre></>}
    </Modal>
  );
}

export function PromptModal({ title, label, value, action, onClose }: { title: string; label: string; value: string;
  action: (v: string) => Promise<void>; onClose: () => void }) {
  const { toast } = useApp();
  const [v, setV] = useState(value);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!v.trim()) return;
    setBusy(true);
    try {
      await action(v.trim());
      onClose();
    } catch (e) {
      toast((e as Error).message, "fault");
      setBusy(false);
    }
  };
  return (
    <Modal title={title} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={busy || !v.trim()} onClick={go}>{title}</button></>}>
      <label className="field"><span>{label}</span>
        <input className="input" value={v} autoFocus onChange={(e) => setV(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && go()} /></label>
    </Modal>
  );
}
