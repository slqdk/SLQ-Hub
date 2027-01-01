// Settings: models, the queue, apps and keys, the agent, memory, MCP, cloud, system (skills have their own page).
import { LEVEL_OPTIONS } from "../lib/effort";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp, ClipboardPaste, Copy, Download, Menu, Plus, RefreshCw, Upload, X } from "lucide-react";
import { api, type ApiKey, type Person, type HFChoice, type HFLookup, type HFSearchHit, type ImageLookup, type McpCatalogEntry, type McpFound,
  type McpServerConfig, type McpStatus,
  type MemoryFile, type ModelEntry, type Sampling, type SdxlChoices, type SdxlSettings, type Settings, type UsageData,
  type UsageRow } from "../lib/api";
import { ago, bytes, energy, money, residencyName, tokens, worked } from "../lib/format";
import { navigate } from "../lib/router";
import { useApp, type Theme } from "../state";
import { QueueModal, plateState } from "../components/Queue";
import { ConfirmButton, Empty, Lamp, Modal, Switch, SwitchRow, Tabs, copyText, useInterval, type LampState } from "../components/ui";
import { TestsTab } from "../components/TestsTab";
import { LorasSection } from "../components/Loras";
import { WorkflowsSection } from "../components/Workflows";
import { UploadImageModel, UploadLanguageModel, UploadModelFiles } from "../components/ModelUpload";
import { presetSettings, SdxlFields } from "../components/SdxlFields";
import { forgetSettings } from "./ChatView";

const TABS = [
  { id: "models", label: "Models" }, { id: "queue", label: "Queue" }, { id: "people", label: "People" },
  { id: "usage", label: "Usage" }, { id: "apps", label: "Apps and keys" },
  { id: "agent", label: "Assistant" }, { id: "memory", label: "Memory" },
  { id: "mcp", label: "MCP servers" }, { id: "cloud", label: "Cloud" }, { id: "tests", label: "Tests" },
  { id: "system", label: "System" },
];

function useSettings() {
  const { toast, refreshAuth } = useApp();
  const [data, setData] = useState<{ settings: Settings; defaults: Settings } | null>(null);
  const load = useCallback(async () => {
    try {
      setData(await api("/hub/api/settings"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const save = useCallback(async (section: string, values: Record<string, unknown>) => {
    try {
      const r = await api<{ settings: Settings }>("/hub/api/settings", { method: "PUT", body: { section, values } });
      setData((d) => (d ? { ...d, settings: r.settings } : d));
      forgetSettings();
      if (section === "web") refreshAuth();           // whether the internet asks first shapes how answers show
      toast("Saved", "run");
      return r.settings;                               // what was saved, as the Hub shows it (secrets masked)
    } catch (e) {
      toast((e as Error).message, "fault");
      return null;
    }
  }, [toast, refreshAuth]);
  return { data, save, reload: load };
}

export function SettingsView({ tab, sub }: { tab: string; sub?: string }) {
  const { setSidebarOpen } = useApp();
  const current = TABS.some((t) => t.id === tab) ? tab : "models";
  const s = useSettings();
  return (
    <div className="main">
      <div className="topbar">
        <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label="Open the menu"><Menu size={18} /></button>
        <h1>Settings</h1>
      </div>
      <div className="scroll">
        <div className="page">
          <Tabs tabs={TABS} value={current} onChange={(tab) => navigate({ name: "settings", tab }, true)} />
          {current === "models" && <ModelsTab s={s} part={sub} />}
          {current === "queue" && <QueueTab s={s} />}
          {current === "people" && <PeopleTab />}
          {current === "usage" && <UsageTab s={s} />}
          {current === "apps" && <AppsTab s={s} />}
          {current === "agent" && <AgentTab s={s} />}
          {current === "memory" && <MemoryTab />}
          {current === "mcp" && <McpTab s={s} />}
          {current === "cloud" && <CloudTab s={s} />}
          {current === "tests" && <TestsTab />}
          {current === "system" && <SystemTab />}
        </div>
      </div>
    </div>
  );
}

type S = ReturnType<typeof useSettings>;

// ------------------------------------------------------------ a small form for one settings section

interface FieldSpec { key: string; label: string; type: "number" | "text" | "bool" | "select" | "password";
  help?: ReactNode; options?: { value: string; label: string }[]; min?: number; max?: number; step?: number }

function SectionForm({ s, section, fields, title, intro, onSaved, children }: { s: S; section: string;
  fields: FieldSpec[]; title?: string; intro?: ReactNode; onSaved?: () => void; children?: ReactNode }) {
  const saved = s.data?.settings[section] ?? {};
  const [values, setValues] = useState<Record<string, unknown>>(saved);
  const key = JSON.stringify(saved);
  useEffect(() => setValues(JSON.parse(key)), [key]);
  if (!s.data) return <div className="faint">Loading</div>;
  const dirty = JSON.stringify(values) !== key;
  return (
    <section className="stack" style={{ marginBottom: 28 }}>
      {title && <h3 style={{ margin: 0 }}>{title}</h3>}
      {intro && <p className="muted" style={{ margin: 0, maxWidth: "62ch" }}>{intro}</p>}
      <div className="form-grid">
        {fields.filter((f) => f.type !== "bool").map((f) => (
          <label className="field" key={f.key}><span>{f.label}</span>
            {f.type === "select" ? (
              <select className="select" value={String(values[f.key] ?? "")} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}>
                {f.options!.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : (
              <input className="input" type={f.type === "number" ? "number" : f.type === "password" ? "password" : "text"}
                value={values[f.key] == null ? "" : String(values[f.key])} min={f.min} max={f.max} step={f.step}
                autoComplete="off"
                onChange={(e) => setValues({ ...values, [f.key]: f.type === "number" ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value })} />
            )}
            {f.help && <small>{f.help}</small>}
          </label>
        ))}
      </div>
      {fields.filter((f) => f.type === "bool").map((f) => (
        <SwitchRow key={f.key} checked={!!values[f.key]} onChange={(v) => setValues({ ...values, [f.key]: v })} title={f.label}>{f.help}</SwitchRow>
      ))}
      {children}
      <div><button className="btn primary" disabled={!dirty} onClick={async () => {
        const now = await s.save(section, values);
        if (now) {
          setValues(now[section] ?? {});   // a secret saved again shows the same mask: the form would stay "changed"
          onSaved?.();
        }
      }}>Save changes</button></div>
    </section>
  );
}

// ------------------------------------------------------------ models

interface TokenState { from: "settings" | "env" | "";
  check?: { ok: boolean; error?: string; name?: string; role?: string; gated?: boolean } }

/** Sign-ins for downloads (0.64.0): the Hugging Face token gated models need (FLUX.2 klein 9B and its uncensored
 *  encoder) and a Civitai API key - kept on the Hub, shown masked, used from the next download on. HF_TOKEN and
 *  CIVITAI_TOKEN in .env still work; one saved here wins. Hugging Face is asked whether it takes its token. */
function DownloadSignIns({ s }: { s: S }) {
  const [state, setState] = useState<Record<"huggingface" | "civitai", TokenState> | null>(null);
  const [checking, setChecking] = useState(false);
  const look = useCallback(async (check: boolean) => {
    setChecking(check);
    try {
      setState(await api(`/hub/api/tokens${check ? "?check=true" : ""}`));
    } catch {
      setState(null);
    } finally {
      setChecking(false);
    }
  }, []);
  useEffect(() => { look(false); }, [look]);
  const hf = state?.huggingface;
  const c = hf?.check;
  return (
    <SectionForm s={s} section="tokens" title="Sign-ins for downloads" onSaved={() => look(true)}
      intro={<>Some models download only for a signed-in account: gated ones on Hugging Face (FLUX.2 [klein] 9B and
        its uncensored encoder), some files on Civitai. Kept on the Hub and shown masked; only you see them.</>}
      fields={[
        { key: "huggingface", label: "Hugging Face token", type: "password",
          help: <>A Read token: huggingface.co, Settings, Access Tokens. A gated model's licence is accepted on its
            page with the same account.</> },
        { key: "civitai", label: "Civitai API key", type: "password",
          help: <>civitai.com, Account settings, API keys.</> },
      ]}>
      {state && <div className="stack sign-ins">
        <small className={c && !c.ok ? "warn-text" : "muted"}>
          Hugging Face: {!hf?.from ? "no token yet - gated models cannot be downloaded."
            : checking ? "asking Hugging Face..."
              : c ? (c.ok ? `it takes the token${c.name ? ` - ${c.name}'s` : ""}${c.role ? ` ${c.role === "fineGrained"
                ? "fine-grained" : c.role} token` : ""}${hf.from === "env" ? " (HF_TOKEN in .env)" : ""}.` : c.error)
                : <>{hf.from === "env" ? "HF_TOKEN in .env on the VM is used; a token saved here is used instead."
                  : "saved."} <button type="button" className="link-btn" onClick={() => look(true)}>Check it</button></>}
        </small>
        {c?.ok && c.gated === false && <small className="warn-text">This fine-grained token may not read gated
          repositories: on Hugging Face, tick "Read access to contents of all public gated repos you can access" in its
          permissions, or make a Read token instead.</small>}
        <small className="muted">Civitai: {state.civitai.from === "settings" ? "saved."
          : state.civitai.from === "env" ? "CIVITAI_TOKEN in .env on the VM is used; a key saved here is used instead."
            : "no key - files that want a signed-in user cannot be downloaded."}</small>
      </div>}
    </SectionForm>
  );
}

// Models in parts (0.65.0, Søren: "Can you make sub menus for the models section? It is a pretty long section now"):
// each part has its own address (/settings/models/images), and the one last opened comes back.
const MODEL_PARTS = [
  { id: "language", label: "Language" }, { id: "images", label: "Images" }, { id: "loras", label: "LoRAs" },
  { id: "sound", label: "Sound" }, { id: "video", label: "Video" }, { id: "3d", label: "3D" },
  { id: "workflows", label: "Workflows" }, { id: "libraries", label: "Libraries" },
  { id: "sign-ins", label: "Sign-ins" },
] as const;
type ModelPart = typeof MODEL_PARTS[number]["id"];
const PART_KEY = "hub.settings.models.part";

function rememberedPart(): string {
  try {
    return localStorage.getItem(PART_KEY) ?? "";
  } catch {
    return "";
  }
}

function ModelsTab({ s, part: asked }: { s: S; part?: string }) {
  const { models, refreshModels, toast, queue, modelNames } = useApp();
  // Sound, Video and 3D only when the catalog has such models
  const parts = MODEL_PARTS.filter((p) => (p.id !== "sound" || !!models?.audio?.length)
    && (p.id !== "video" || !!models?.video?.length) && (p.id !== "3d" || !!models?.model3d?.length));
  const want = asked || rememberedPart();
  const part: ModelPart = (parts.find((p) => p.id === want) ?? parts[0]).id;
  useEffect(() => {
    try {
      localStorage.setItem(PART_KEY, part);
    } catch { /* a private window: the address still says it */ }
  }, [part]);
  const [busy, setBusy] = useState<string | null>(null);
  const [advanced, setAdvanced] = useState<ModelEntry | null>(null);
  const downloading = !!models && [...models.llm, ...models.aux, ...models.comfy, ...(models.audio ?? []),
    ...(models.video ?? []), ...(models.model3d ?? [])]
    .some((m) => m.downloads.some((d) => d.status === "downloading" || d.status === "queued"));
  useInterval(refreshModels, downloading ? 2000 : 15000);

  const act = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label);
    try {
      await fn();
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setBusy(null);
      refreshModels();
    }
  };
  const download = (id: string) => act(`dl-${id}`, () => api(`/hub/api/models/${id}/download`, { method: "POST" }));
  const cancel = (id: string) => act(`cancel-${id}`, () => api(`/hub/api/models/${id}/cancel-download`, { method: "POST" }));
  const load = (id: string) => act(`load-${id}`, () => api(`/hub/api/models/${id}/load`, { method: "POST" }));
  const unload = () => act("unload", () => api("/hub/api/models/unload", { method: "POST" }));
  const remove = (m: ModelEntry) => act(`rm-${m.id}`, async () => {
    await api(`/hub/api/models/${m.id}`, { method: "DELETE" });
    toast(`Removed ${m.name} and its files`, "run");
  });
  // A downloaded model from the Hub's own list (0.27.0): its files go, the entry stays to download again.
  const deleteFiles = (m: ModelEntry) => act(`del-${m.id}`, async () => {
    const r = await api<{ freed: number; kept: string[] }>(`/hub/api/models/${encodeURIComponent(m.id)}/files`,
      { method: "DELETE" });
    toast(`Deleted ${m.name}'s files: ${bytes(r.freed)} free again`
      + (r.kept.length ? ` (kept ${r.kept.length} that other models use)` : ""), "run");
  });
  // own_files (0.63.0): a file linked to a LoRA training's copy frees nothing, but is still its own to delete
  const deleteButton = (m: ModelEntry) => !m.installed || m.custom ? null : m.own_files === 0 ? (
    <button className="btn quiet small" disabled title="Its files are used by another downloaded model">Delete files</button>
  ) : (
    <ConfirmButton className="btn quiet small" disabled={!!busy || m.loaded}
      confirmText={`Delete its files${m.freeable ? ` (${bytes(m.freeable)})`
        : " - no space comes free: a LoRA training's copy shares them"}? Download gets them back.`}
      onConfirm={() => deleteFiles(m)}>Delete files</ConfirmButton>);
  // The owner's order (0.17.0): the chat's model choices, people's chats and the phone page list them so.
  const move = (group: "llm" | "comfy", items: ModelEntry[], i: number, by: -1 | 1) => act(`move-${group}`, async () => {
    const ids = items.map((m) => m.id);
    [ids[i], ids[i + by]] = [ids[i + by], ids[i]];
    await api("/hub/api/models/order", { method: "PUT", body: { group, ids } });
  });
  const [addingHF, setAddingHF] = useState(false);
  const [addingImage, setAddingImage] = useState(false);
  // 0.62.0: from this computer - a language model, an image model, or a listed model's missing files
  const [uploadingLlm, setUploadingLlm] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [uploadingFiles, setUploadingFiles] = useState<ModelEntry | null>(null);
  const [imageSettings, setImageSettings] = useState<ModelEntry | null>(null);
  const [renaming, setRenaming] = useState<ModelEntry | null>(null);
  const renameButton = (m: ModelEntry) => <button className="btn quiet small" onClick={() => setRenaming(m)}>Rename</button>;
  if (!models) return <div className="faint">Loading</div>;
  const installedLlms = models.llm.filter((m) => m.installed);
  // a part with a download going on says so on its pill
  const groups: Partial<Record<ModelPart, ModelEntry[]>> = { language: models.llm, images: models.comfy,
    sound: models.audio ?? [], video: models.video ?? [], "3d": models.model3d ?? [], libraries: models.aux };
  const fetching = (id: ModelPart) => (groups[id] ?? []).some((m) => m.downloads.some((d) =>
    d.status === "downloading" || d.status === "queued"));

  return (
    <div>
      <Tabs sub tabs={parts.map((p) => ({ id: p.id, label: <>{p.label}{fetching(p.id)
        && <Lamp state="act" size="sm" pulse title="Downloading" />}</> }))}
        value={part} onChange={(id) => navigate({ name: "settings", tab: "models", sub: id }, true)} />
      <div className="callout row wrap" style={{ marginBottom: 20 }}>
        <Lamp state={plateState(queue).lamp} pulse={plateState(queue).lamp === "run"} />
        <span className="grow">On the card now: <b>{residencyName(queue?.current, modelNames)}</b></span>
        <button className="btn small" disabled={busy === "unload" || !queue?.current} onClick={unload}>Free the GPU</button>
      </div>
      {part === "language" && <SectionForm s={s} section="models" title="Defaults" fields={[
        { key: "default", label: "Model for chats", type: "select",
          options: installedLlms.length ? installedLlms.map((m) => ({ value: m.id, label: m.name })) : [{ value: String(s.data?.settings.models?.default ?? ""), label: "No model downloaded" }] },
        { key: "fallback_alias", label: "Unknown model names from apps go to", type: "select",
          options: [{ value: "", label: "Refuse them" }, ...models.llm.map((m) => ({ value: m.id, label: m.name }))],
          help: "An app asking for llama3 or gpt-4o gets this model instead of an error." },
        { key: "preload", label: "Load the chat model when the Hub starts", type: "bool" },
      ]} />}
      {part === "sign-ins" && <DownloadSignIns s={s} />}
      {part === "language" && <ModelGroup title="Language models" items={models.llm} busy={busy} onDownload={download}
        onCancel={cancel}
        onUpload={setUploadingFiles} onMove={(i, by) => move("llm", models.llm, i, by)}
        note="In this order in the chat's model choices. Move them with the arrows."
        action={<span className="row" style={{ gap: 6 }}>
          <button className="btn small" onClick={() => setUploadingLlm(true)}><Upload size={14} /> Upload</button>
          <button className="btn small" onClick={() => setAddingHF(true)}><Plus size={14} /> Add from Hugging Face</button></span>}
        extra={(m) => <>
          {m.installed && (m.loaded ? <span className="tag"><Lamp state="run" size="sm" /> Loaded</span>
            : <button className="btn small" disabled={!!busy} onClick={() => load(m.id)}>{busy === `load-${m.id}` ? "Loading" : "Load"}</button>)}
          {renameButton(m)}
          {m.installed && <button className="btn quiet small" onClick={() => setAdvanced(m)}>Settings</button>}
          {m.custom && <ConfirmButton className="btn quiet small" confirmText="Remove it and its files?"
            disabled={!!busy || m.loaded} onConfirm={() => remove(m)}>Remove</ConfirmButton>}
          {deleteButton(m)}
        </>} />}
      {part === "libraries" && <ModelGroup title="Helpers for libraries" items={models.aux} busy={busy}
        onDownload={download} onCancel={cancel} onUpload={setUploadingFiles}
        note="Run on the CPU (the image embedder can use the GPU, see Assistant, Libraries)." extra={deleteButton} />}
      {part === "images" && <ModelGroup title="Image models (ComfyUI)" items={models.comfy} busy={busy}
        onDownload={download} onCancel={cancel}
        onUpload={setUploadingFiles} onMove={(i, by) => move("comfy", models.comfy, i, by)}
        action={models.sdxl && <span className="row" style={{ gap: 6 }}>
          <button className="btn small" onClick={() => setUploadingImage(true)}><Upload size={14} /> Upload</button>
          <button className="btn small" onClick={() => setAddingImage(true)}><Plus size={14} /> Add image model</button></span>}
        extra={(m) => <>
          {renameButton(m)}
          {m.custom && m.sdxl && <button className="btn quiet small" onClick={() => setImageSettings(m)}>Settings</button>}
          {m.custom && <ConfirmButton className="btn quiet small" confirmText="Remove it and its file?" disabled={!!busy}
            onConfirm={() => remove(m)}>Remove</ConfirmButton>}
          {deleteButton(m)}
        </>} />}
      {part === "loras" && <LorasSection />}
      {part === "sound" && !!models.audio?.length && <ModelGroup title="Sound, music and speech" items={models.audio}
        busy={busy}
        onDownload={download} onCancel={cancel} onUpload={setUploadingFiles}
        note="Speech runs on the CPU, so the chat model stays loaded; music, sound effects, stems and other voices run on the card through ComfyUI. Once one is downloaded, ask for it in any chat - with a sound file attached for a remake, stems or another voice."
        extra={(m) => <><span className="tag">{m.engine === "speech" ? "CPU" : "GPU"}</span>{deleteButton(m)}</>} />}
      {part === "video" && !!models.video?.length && <ModelGroup title="Video models" items={models.video} busy={busy}
        onDownload={download} onCancel={cancel} onUpload={setUploadingFiles}
        note="Run on the card through ComfyUI and take minutes per clip. Once one is downloaded, ask for a video in any chat - from a description, or with a picture attached to start from. Choose which one is used in Assistant, Video."
        extra={(m) => <><span className="tag">GPU</span>{deleteButton(m)}</>} />}
      {part === "3d" && !!models.model3d?.length && <ModelGroup title="3D models" items={models.model3d} busy={busy}
        onDownload={download} onCancel={cancel} onUpload={setUploadingFiles}
        note="A 3D model to print from one picture of a thing: runs on the card through ComfyUI and takes minutes. The Hub saves an STL in millimetres (Z up, on the bed), the GLB as made, and a picture of it from three sides. Once one is downloaded, attach a picture in any chat and ask for a 3D model - say how big it should be."
        extra={(m) => <><span className="tag">GPU</span>{deleteButton(m)}</>} />}
      {part === "workflows" && <WorkflowsSection />}
      {advanced && <ModelSettings model={advanced} thinkingInChats={(s.data?.settings.agent?.level_chats ?? "quick") !== "quick"}
        onClose={() => setAdvanced(null)} onSaved={() => { setAdvanced(null); refreshModels(); }} />}
      {addingHF && <AddFromHF onClose={() => setAddingHF(false)} onAdded={() => { setAddingHF(false); refreshModels(); }} />}
      {addingImage && models.sdxl && <AddImageModel choices={models.sdxl} onClose={() => setAddingImage(false)}
        onAdded={() => { setAddingImage(false); refreshModels(); }} />}
      {imageSettings && models.sdxl && <ImageModelSettings model={imageSettings} choices={models.sdxl}
        onClose={() => setImageSettings(null)} onSaved={() => { setImageSettings(null); refreshModels(); }} />}
      {renaming && <RenameModel model={renaming} onClose={() => setRenaming(null)}
        onSaved={() => { setRenaming(null); refreshModels(); }} />}
      {uploadingLlm && <UploadLanguageModel onClose={() => setUploadingLlm(false)}
        onAdded={() => { setUploadingLlm(false); refreshModels(); }} />}
      {uploadingImage && models.sdxl && <UploadImageModel choices={models.sdxl} onClose={() => setUploadingImage(false)}
        onAdded={() => { setUploadingImage(false); refreshModels(); }} />}
      {uploadingFiles && <UploadModelFiles model={uploadingFiles} onClose={() => setUploadingFiles(null)}
        onDone={refreshModels} />}
    </div>
  );
}

function ModelGroup({ title, items, busy, onDownload, onCancel, onUpload, extra, note, action, onMove }: { title: string;
  items: ModelEntry[]; busy: string | null; onDownload: (id: string) => void; onCancel: (id: string) => void;
  /** 0.62.0: a model that is not all here - its files from this computer instead of a download */
  onUpload?: (m: ModelEntry) => void;
  extra?: (m: ModelEntry) => ReactNode; note?: string; action?: ReactNode; onMove?: (index: number, by: -1 | 1) => void }) {
  return (
    <section style={{ marginBottom: 26 }}>
      <div className="row" style={{ marginBottom: 8 }}><h3 className="grow" style={{ margin: 0 }}>{title}</h3>{action}</div>
      {note && <p className="muted small" style={{ marginTop: -4 }}>{note}</p>}
      <div className="list">
        {items.map((m, i) => {
          const size = m.files.reduce((a, f) => a + (f.size ?? 0), 0);
          const active = m.downloads.filter((d) => d.status === "downloading" || d.status === "queued");
          const failed = m.downloads.find((d) => d.status === "failed");
          const done = active.reduce((a, d) => a + d.done, 0);
          const total = active.reduce((a, d) => a + (d.total || 0), 0);
          const rate = active.reduce((a, d) => a + (d.rate || 0), 0);
          // 0.115.5: why it stands still - a retry's error, or one file at a time and another model's file first
          // (Søren's Qwen4, 2026-12-04: "0 B of 11.6 GB" and nothing else)
          const retrying = active.find((d) => d.error)?.error;
          const waiting = active.length > 0 && !active.some((d) => d.status === "downloading");
          return (
            <div className="list-row" key={m.id} style={{ alignItems: "flex-start", flexWrap: "wrap" }}>
              <Lamp state={m.installed ? (m.loaded ? "run" : "off") : active.length ? "wait" : "off"} pulse={!!active.length} />
              <div className="grow" style={{ minWidth: 220 }}>
                <b>{m.name}</b>{m.name_card && <span className="muted small"> ({m.name_card})</span>} {m.custom && m.source
                  ? m.source.site === "upload"
                    ? <span className="tag" title={m.source.file ? `From ${m.source.file}` : undefined}>Uploaded</span>
                    : <><a className="tag" href={m.source.url} target="_blank" rel="noreferrer">
                      {m.source.site === "civitai" ? "Civitai" : "Hugging Face"}</a>
                    {m.source.nsfw && <span className="tag" title="Civitai marks this model NSFW">NSFW</span>}</>
                  : m.default ? null : <span className="tag">optional</span>}
                <div className="meta">{m.description}{size ? ` ${bytes(size)}.` : ""}</div>
                {active.length > 0 && <div style={{ marginTop: 6 }}>
                  <div className="bar wait"><span style={{ width: `${total ? (done / total) * 100 : 2}%` }} /></div>
                  <div className="meta num">{bytes(done)} of {bytes(total)}{rate ? `, ${bytes(rate)}/s` : ""}
                    {waiting ? " - waiting: one download at a time, another file is first"
                      : active.some((d) => d.checking) ? " - checking the file" : ""}</div>
                  {retrying && <div className="meta" style={{ color: "var(--wait)" }}>{retrying}</div>}</div>}
                {failed && !active.length && <div className="meta" style={{ color: "var(--fault)" }}>Download failed: {failed.error}</div>}
              </div>
              <div className="row">
                {onMove && items.length > 1 && <span className="row model-order">
                  <button className="icon-btn small" disabled={!!busy || i === 0} onClick={() => onMove(i, -1)}
                    aria-label={`Move ${m.name} up`} title="Move up"><ChevronUp size={16} /></button>
                  <button className="icon-btn small" disabled={!!busy || i === items.length - 1} onClick={() => onMove(i, 1)}
                    aria-label={`Move ${m.name} down`} title="Move down"><ChevronDown size={16} /></button>
                </span>}
                {extra?.(m)}
                {!m.installed && !active.length && onUpload && <button className={`btn small ${m.source?.site === "upload"
                  ? "" : "quiet"}`} onClick={() => onUpload(m)} title="Its files from this computer instead of a download">
                  <Upload size={14} /> Upload</button>}
                {!m.installed && m.source?.site !== "upload" && (active.length
                  ? <button className="btn small" onClick={() => onCancel(m.id)}>Stop download</button>
                  : <button className="btn small" disabled={busy === `dl-${m.id}`} onClick={() => onDownload(m.id)}><Download size={14} /> Download</button>)}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

const SAMPLING_FIELDS: { key: keyof Sampling; label: string; step: number; min: number; max: number }[] = [
  { key: "temperature", label: "Temperature", step: 0.05, min: 0, max: 2 },
  { key: "top_p", label: "Top P", step: 0.05, min: 0, max: 1 },
  { key: "top_k", label: "Top K", step: 1, min: 0, max: 500 },
  { key: "min_p", label: "Min P", step: 0.01, min: 0, max: 1 },
  { key: "presence_penalty", label: "Presence penalty", step: 0.1, min: -2, max: 2 },
];
type SamplingForm = Record<"instruct" | "thinking", Record<string, string>>;

function samplingForm(m: ModelEntry): SamplingForm {
  const one = (mode: "instruct" | "thinking") => Object.fromEntries(SAMPLING_FIELDS.map((f) => {
    const v = m.sampling?.[mode]?.[f.key];
    return [f.key, v == null ? "" : String(v)];
  }));
  return { instruct: one("instruct"), thinking: one("thinking") };
}

/** One model's settings: how it answers (thinking, sampling - sent with every request) and how llama-server runs it. */
function ModelSettings({ model, thinkingInChats, onClose, onSaved }: { model: ModelEntry; thinkingInChats: boolean;
  onClose: () => void; onSaved: () => void }) {
  const { toast } = useApp();
  const server = (model.server ?? {}) as Record<string, unknown>;
  const canThink = (model.capabilities ?? []).includes("thinking");
  const [thinkingMode, setThinkingMode] = useState<string>(model.thinking_mode ?? "follow");
  const firstSampling = useMemo(() => samplingForm(model), [model]);
  const [sampling, setSampling] = useState<SamplingForm>(firstSampling);
  const [ctx, setCtx] = useState(String(server.ctx ?? ""));
  const [perChat, setPerChat] = useState(String(server.per_request ?? ""));
  const [parallel, setParallel] = useState(String(server.parallel ?? ""));
  const [cache, setCache] = useState(String(server.cache_type ?? "q8_0"));
  const [cpuMoe, setCpuMoe] = useState(String(server.cpu_moe ?? "0"));
  const firstExtra = ((server.extra as string[] | undefined) ?? []).join(" ");
  const [extra, setExtra] = useState(firstExtra);
  const serverChanged = ctx !== String(server.ctx ?? "") || perChat !== String(server.per_request ?? "")
    || parallel !== String(server.parallel ?? "") || cpuMoe !== String(server.cpu_moe ?? "0")
    || cache !== String(server.cache_type ?? "q8_0") || extra !== firstExtra;
  const samplingChanged = JSON.stringify(sampling) !== JSON.stringify(firstSampling);
  const setValue = (mode: "instruct" | "thinking", key: string, v: string) =>
    setSampling((s) => ({ ...s, [mode]: { ...s[mode], [key]: v } }));

  const put = async (body: Record<string, unknown>, done: string) => {
    try {
      const r = await api<{ reloadNeeded: boolean }>(`/hub/api/models/${model.id}`, { method: "PUT", body });
      // 0.130.1: chat 361 ran on with the old slots - the model is loaded again here, at once if asked
      if (r.reloadNeeded) {
        toast("Saved. The model runs with the new server settings once it is loaded again.", "run", {
          label: "Load it again now",
          run: () => {
            void (async () => {
              try {
                await api("/hub/api/models/unload", { method: "POST" });
                await api(`/hub/api/models/${model.id}/load`, { method: "POST" });
                toast(`${model.name ?? model.id} is loaded with the new server settings.`, "run");
              } catch (e) {
                toast((e as Error).message, "fault");
              }
            })();
          },
        });
      } else {
        toast(done, "run");
      }
      onSaved();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const save = () => {
    const body: Record<string, unknown> = {};
    if (canThink && thinkingMode !== (model.thinking_mode ?? "follow")) body.thinking_mode = thinkingMode;
    if (samplingChanged) {
      const clean = (vals: Record<string, string>) => Object.fromEntries(Object.entries(vals).filter(([, v]) => v.trim() !== "")
        .map(([k, v]) => [k, Number(v)]));
      body.sampling = canThink ? { instruct: clean(sampling.instruct), thinking: clean(sampling.thinking) }
        : { instruct: clean(sampling.instruct) };
    }
    if (serverChanged) body.server = { ctx: Number(ctx), parallel: Number(parallel), cache_type: cache,
      per_request: perChat.trim() ? Number(perChat) : 0, cpu_moe: Number(cpuMoe) || 0,
      extra: extra.trim() ? extra.trim().split(/\s+/) : [] };
    if (!Object.keys(body).length) {
      onClose();
      return;
    }
    put(body, "Saved");
  };
  const source = model.sampling_own ? "set here"
    : model.custom ? (model.sampling ? `the ${model.architecture ?? "model"} family's recommendation` : "none: llama-server decides")
    : "the model card";
  const modes: { mode: "instruct" | "thinking"; title: string }[] = canThink
    ? [{ mode: "instruct", title: "Without thinking" }, { mode: "thinking", title: "With thinking" }]
    : [{ mode: "instruct", title: "Sampling" }];

  return (
    <Modal wide title={`${model.name}: settings`} onClose={onClose} footer={<>
      {model.sampling_own && <button className="btn quiet" style={{ marginRight: "auto" }}
        onClick={() => put({ reset_sampling: true }, "Back to the model's own sampling")}>Use the model's own sampling</button>}
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" onClick={save}>Save</button></>}>
      <h3 style={{ margin: 0 }}>Answers</h3>
      {canThink && (
        <label className="field"><span>Thinking in chats</span>
          <select className="select" value={thinkingMode} onChange={(e) => setThinkingMode(e.target.value)} style={{ maxWidth: "28rem" }}>
            <option value="follow">Like the assistant setting (now: {thinkingInChats ? "think" : "answer straight away"})</option>
            <option value="on">Always think first</option>
            <option value="off">Answer straight away</option>
          </select>
          <small>For chats with no Think choice of their own. Reasoning models (they start with a think block) usually answer
            better thinking.</small></label>
      )}
      {modes.map(({ mode, title }) => (
        <fieldset key={mode} className="sampling-set">
          <legend>{title}</legend>
          <div className="sampling-grid">
            {SAMPLING_FIELDS.map((f) => (
              <label key={f.key} className="field"><span>{f.label}</span>
                <input className="input" type="number" inputMode="decimal" step={f.step} min={f.min} max={f.max}
                  value={sampling[mode][f.key]} placeholder="default"
                  onChange={(e) => setValue(mode, f.key, e.target.value)} aria-label={`${title}: ${f.label}`} /></label>
            ))}
          </div>
        </fieldset>
      ))}
      <p className="muted small" style={{ margin: 0 }}>Sampling now: {source}. Empty: llama-server's default. A flag such as
        <code className="mono">--temp</code> under Extra llama-server flags wins over these.</p>
      <h3 style={{ margin: "6px 0 0" }}>Server</h3>
      <p className="muted" style={{ margin: 0 }}>How llama-server runs this model. The context is shared by the slots
        (unified KV cache); more context or slots need more VRAM.</p>
      <div className="form-grid">
        <label className="field"><span>Context (tokens, all slots)</span><input className="input" type="number" value={ctx} onChange={(e) => setCtx(e.target.value)} /></label>
        <label className="field"><span>Context per chat (tokens)</span><input className="input" type="number" min={4096}
          value={perChat} placeholder={model.context_per_chat ? String(model.context_per_chat) : "the model card's"}
          onChange={(e) => setPerChat(e.target.value)} /></label>
        <label className="field"><span>Slots (parallel requests)</span><input className="input" type="number" min={1} max={8} value={parallel} onChange={(e) => setParallel(e.target.value)} />
          {parallel === "1" && <small>One slot: a chat's title, a summary or a review then takes the chat's place
            on the card, and the chat's next message is read again from the start. Two slots that share the context
            cost almost no memory.</small>}</label>
        <label className="field"><span>KV cache type</span><select className="select" value={cache} onChange={(e) => setCache(e.target.value)}>
          {["f16", "q8_0", "q4_0"].map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
        <label className="field"><span>Experts in RAM (layers)</span><input className="input" type="number" min={0} max={256}
          value={cpuMoe} onChange={(e) => setCpuMoe(e.target.value)} />
          <small>A mixture of experts only: the first layers' experts stay in RAM, which leaves room on the card for
            a longer context. Slower answers, the more there are. 0: all on the card.</small></label>
      </div>
      <p className="muted small" style={{ margin: 0 }}>
        {model.context_per_chat ? <>One chat may use {model.context_per_chat.toLocaleString("en")} tokens now. </> : null}
        {model.context_native ? <>The model was trained for up to {model.context_native.toLocaleString("en")}. </> : null}
        Context per chat is at most the context; empty: the model card's. With two slots, leave the other some room
        (titles, a second chat). The cache is reserved when the model loads: if it does not fit on the card, the model
        will not start (the System tab shows the VRAM in use). Long chats are slower - reading one that is not in the
        cache can take minutes.</p>
      <label className="field"><span>Extra llama-server flags</span><input className="input mono" value={extra} onChange={(e) => setExtra(e.target.value)}
        placeholder="--temp 0.6" /><small>For experiments. The Hub sets <code className="mono">--host</code> and{" "}
        <code className="mono">--port</code>; <code className="mono">--api-key</code> is not allowed (the model server is
        reachable only on the Hub's internal network).</small></label>
    </Modal>
  );
}

/** The name the Hub shows for a chat or picture model: in chats, the model choices, Settings and on the phone page.
 * Its id - what apps, keys and settings use - stays. */
function RenameModel({ model, onClose, onSaved }: { model: ModelEntry; onClose: () => void; onSaved: () => void }) {
  const { toast } = useApp();
  const own = model.name_card ?? model.name;
  const [name, setName] = useState(model.name);
  const save = async (value: string) => {
    try {
      await api(`/hub/api/models/${encodeURIComponent(model.id)}/name`, { method: "PUT", body: { name: value } });
      toast(value.trim() && value.trim() !== own ? `Now called ${value.trim()}` : `Called ${own} again`, "run");
      onSaved();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <Modal title={`Rename ${model.name}`} onClose={onClose} footer={<>
      {model.name_card && <button className="btn quiet" style={{ marginRight: "auto" }} onClick={() => save("")}>
        Use {model.name_card}</button>}
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={!name.trim()} onClick={() => save(name)}>Save</button></>}>
      <label className="field"><span>Name</span>
        <input className="input" value={name} maxLength={60} autoFocus placeholder={own}
          onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && name.trim()) save(name); }} />
        <small>Shown in chats, the model choices, Settings and on the phone page.{model.custom ? "" : ` Its own name is ${own};`}
          {" "}apps keep using its id, <code className="mono">{model.id}</code>.</small></label>
    </Modal>
  );
}

// ------------------------------------------------------------ add from Hugging Face

const GiB = 1024 ** 3;
const CONTEXTS = [8192, 16384, 32768, 65536, 131072, 262144, 524288, 1048576];
const ctxLabel = (n: number) => n >= 1048576 ? `${n / 1048576}M` : `${n / 1024}K`;
// 0.113.0: bytes per KV cache element (q8_0 and q4_0: blocks of 32 with a 16-bit scale)
const CACHE_BYTES: Record<string, number> = { f16: 2, q8_0: 34 / 32, q4_0: 18 / 32 };
const CACHE_TYPES = ["f16", "q8_0", "q4_0"];
const MARGIN = GiB / 2;

/** What a choice puts on the card: its weights without what llama.cpp reads from the disk (0.113.0: Qwen4's n-gram
 *  table), and the vision projector, which goes on the card too. */
function onCard(c: HFChoice, projector: number): number {
  return c.size - (c.disk ?? 0) + projector;
}

/** 0.113.0: how a choice runs with a context - on the card, or with some layers' experts in RAM for room - when the
 *  model's numbers say what a token adds to the KV cache. The buffers (compute, the runtime, the attention mask that
 *  grows with the context) are a rule of thumb; the rest is counted. */
interface Plan { lamp: LampState; text: string; cpuMoe: number; weights: number; context: number; buffers: number;
  inRam: number; total: number }

function planOf(c: HFChoice, projector: number, ctx: number, cache: string, r: HFLookup): Plan {
  const weights = onCard(c, projector);
  const per = r.meta.kv_per_token;
  if (!per) {
    const f = fitOf(weights, r.vram);
    return { ...f, cpuMoe: 0, weights, context: 0, buffers: 0, inRam: 0, total: weights };
  }
  const context = per * ctx * (CACHE_BYTES[cache] ?? CACHE_BYTES.q8_0);
  const buffers = GiB + ctx * 1024;
  const total = weights + context + buffers;
  const base = { weights, context, buffers, inRam: 0, total, cpuMoe: 0 };
  const k = ctxLabel(ctx);
  if (!r.vram) return { ...base, lamp: "off", text: "" };
  const room = r.vram - MARGIN;
  if (total <= room) return { ...base, lamp: "run", text: `Fits with ${k} of context` };
  const moe = r.meta.moe;
  if (moe) {
    const perLayer = (c.size - (c.disk ?? 0)) * moe.share / moe.layers;
    const n = Math.ceil((total - room) / perLayer);
    const inRam = n * perLayer;
    if (n <= moe.layers && (!r.ram || inRam <= r.ram - 8 * GiB)) {
      return { ...base, lamp: "wait", cpuMoe: moe.first + n, inRam, total: total - inRam,
        text: `${k}: ${n} of ${moe.layers} layers' experts in RAM - slower` };
    }
  }
  return { ...base, lamp: "fault", text: `Too big with ${k} of context` };
}

/** Whether the weights leave room on the card for the context and compute buffers (a model whose cache the Hub
 *  cannot count). */
function fitOf(size: number, vram: number): { lamp: LampState; text: string } {
  if (!vram) return { lamp: "off", text: "" };
  const left = vram - size;
  if (left > 6 * GiB) return { lamp: "run", text: "Fits, with room for a long context" };
  if (left > 2.5 * GiB) return { lamp: "wait", text: "Fits with a shorter context" };
  return { lamp: "fault", text: "Too big for the card" };
}

/** owner/name or a huggingface.co / hf.co link - anything else is searched for. */
function looksLikeRepo(text: string): boolean {
  const t = text.trim().replace(/^(https?:\/\/)?(www\.)?(huggingface\.co|hf\.co)\//i, "").split(/[?#]/)[0];
  return /^[A-Za-z0-9][\w.-]*\/[A-Za-z0-9][\w.-]*(\/.*)?$/.test(t) && !/\s/.test(text.trim());
}

// A model in the Hub's own list that matches the search: downloaded from its section, not from here.
interface InHub { id: string; name: string; group: string; section: string; installed: boolean }

function AddFromHF({ onClose, onAdded }: { onClose: () => void; onAdded: () => void }) {
  const { toast } = useApp();
  const [repo, setRepo] = useState("");
  const [looking, setLooking] = useState(false);
  const [error, setError] = useState("");
  const [found, setFound] = useState<HFLookup | null>(null);
  const [hits, setHits] = useState<HFSearchHit[] | null>(null);
  const [inHub, setInHub] = useState<InHub[]>([]);
  const [file, setFile] = useState("");
  const [mmproj, setMmproj] = useState("");
  const [name, setName] = useState("");
  const [id, setId] = useState("");
  const [ctx, setCtx] = useState(32768);
  const [cache, setCache] = useState("q8_0");
  const [tools, setTools] = useState(true);
  const [thinking, setThinking] = useState(false);
  const [adding, setAdding] = useState(false);

  const search = async () => {
    setLooking(true);
    setError("");
    setFound(null);
    try {
      const r = await api<{ results: HFSearchHit[]; in_hub?: InHub[] }>("/hub/api/models/hf/search", { query: { q: repo.trim() } });
      setHits(r.results);
      setInHub(r.in_hub ?? []);
      if (!r.results.length && !(r.in_hub ?? []).length) setError(`No GGUF model on Hugging Face matches "${repo.trim()}". Try fewer words.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLooking(false);
    }
  };

  const submit = () => {
    if (!repo.trim()) return;
    if (looksLikeRepo(repo)) lookUp(repo);
    else search();
  };

  const lookUp = async (which: string) => {
    setLooking(true);
    setError("");
    setFound(null);
    setInHub([]);
    try {
      const r = await api<HFLookup>("/hub/api/models/hf", { query: { repo: which.trim() } });
      setHits(null);
      const proj = r.mmproj.find((m) => /^F16$/i.test(m.label)) ?? r.mmproj[0];
      const limit = r.meta.context_length ?? 262144;
      const most = CONTEXTS.filter((c) => c <= limit).pop() ?? 8192;
      let pick: HFChoice | undefined;
      let start = Math.min(32768, most);
      if (r.meta.kv_per_token) {
        // 0.113.0: the cache can be counted - 128K when a quant fits with it on the card (else 32K): Q8_0, else
        // Q4_K_M, else the largest that fits; then one with experts in RAM
        for (const want of [Math.min(131072, most), Math.min(32768, most)]) {
          const plans = r.choices.map((c) => ({ c, plan: planOf(c, proj?.size ?? 0, want, "q8_0", r) }));
          const green = plans.filter((x) => x.plan.lamp === "run").map((x) => x.c);
          pick = green.find((c) => /^Q8_0$/i.test(c.label)) ?? green.find((c) => /(^|-)Q4_K_M\b/i.test(c.label))
            ?? green[green.length - 1];
          if (pick) { start = want; break; }
        }
        pick = pick ?? r.choices.find((c) => planOf(c, proj?.size ?? 0, start, "q8_0", r).lamp === "wait");
      } else {
        // Q8_0 when it fits with room (nearly the answers of 16-bit at half the size and faster), else Q4_K_M.
        const roomy = r.choices.filter((c) => fitOf(onCard(c, proj?.size ?? 0), r.vram).lamp === "run");
        const fitting = r.choices.filter((c) => fitOf(onCard(c, proj?.size ?? 0), r.vram).lamp !== "fault");
        pick = roomy.find((c) => /^Q8_0$/i.test(c.label)) ?? fitting.find((c) => /(^|-)Q4_K_M\b/i.test(c.label))
          ?? fitting[fitting.length - 1];
      }
      pick = pick ?? r.choices[0];
      setFound(r);
      setFile(pick?.key ?? "");
      setMmproj(proj?.path ?? "");
      setName(r.suggested.name);
      setId(r.suggested.id);
      setCache("q8_0");
      setCtx(start);
      setTools(r.meta.tools ?? true);
      setThinking(r.meta.thinking ?? false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLooking(false);
    }
  };

  const choice = found?.choices.find((c) => c.key === file);
  const mm = found?.mmproj.find((m) => m.path === mmproj);
  const total = (choice?.size ?? 0) + (mm?.size ?? 0);
  const plan = found && choice ? planOf(choice, mm?.size ?? 0, ctx, cache, found) : null;
  const idOk = /^[a-z0-9][a-z0-9._-]{0,62}$/.test(id);
  const add = async () => {
    if (!found || !choice) return;
    setAdding(true);
    try {
      await api("/hub/api/models/hf", { method: "POST", body: { repo: found.repo, file: choice.key, mmproj: mm?.path ?? null,
        id, name, ctx, tools, thinking, cache_type: cache, cpu_moe: plan?.cpuMoe ?? 0 } });
      toast(`Downloading ${name || id}. It appears under Language models when it is ready.`, "run");
      onAdded();
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setAdding(false);
    }
  };

  const meta = found?.meta ?? {};
  const facts = found ? [meta.architecture, meta.parameters ? `${(meta.parameters / 1e9).toFixed(1)}B parameters` : null,
    meta.context_length ? `${Math.round(meta.context_length / 1024)}K context` : null].filter(Boolean) : [];
  return (
    <Modal wide title="Add a model from Hugging Face" onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={!choice || !idOk || adding} onClick={add}>
        <Download size={14} /> {adding ? "Adding" : `Add and download${total ? ` (${bytes(total)})` : ""}`}</button></>}>
      <form className="row" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input className="input grow" autoFocus value={repo} onChange={(e) => setRepo(e.target.value)}
          placeholder="Search (Ornith 1.5 9B), or owner/name, or a link" aria-label="Hugging Face model" />
        <button className="btn" type="submit" disabled={looking || !repo.trim()}>
          {looking ? "Looking" : !repo.trim() || looksLikeRepo(repo) ? "Look up" : "Search"}</button>
      </form>
      {!found && !hits && !error && <p className="muted small" style={{ margin: 0 }}>Search for a model by name, or give a
        GGUF repository (the Hub runs models with llama.cpp); unsloth, bartowski and ggml-org publish most models that
        way. One language model is on the card at a time; the Hub switches when a chat or an app asks for another.</p>}
      {error && <div className="callout" style={{ color: "var(--fault)" }}>{error}</div>}
      {inHub.length > 0 && !found && (
        <div className="callout" aria-label="Already in the Hub">
          {inHub.map((m) => <div key={m.id}><b>{m.name}</b> is in the Hub's own list under <b>{m.section}</b>
            {m.installed ? " - it is downloaded already." : " - download it there, not here."}</div>)}
          {inHub.every((m) => m.group !== "llm") && <div className="muted small">This dialog adds chat models
            (GGUF files) only.</div>}
        </div>
      )}
      {hits && hits.length > 0 && !found && (
        <div className="list" aria-label="Models found" style={{ maxHeight: 320, overflow: "auto" }}>
          {hits.map((h) => (
            <button key={h.repo} type="button" className="list-row hf-hit" disabled={looking}
              onClick={() => { setRepo(h.repo); lookUp(h.repo); }}>
              <span className="grow" style={{ minWidth: 0 }}><b className="ellipsis" style={{ display: "block" }}>{h.repo}</b>
                <span className="meta num">{h.downloads.toLocaleString("en")} downloads · {h.likes} likes
                  {h.updated ? ` · ${h.updated.slice(0, 10)}` : ""}{h.gated ? " · needs a token (gated)" : ""}</span></span>
            </button>
          ))}
        </div>
      )}
      {found && (<>
        <div className="muted small"><a href={found.url} target="_blank" rel="noreferrer">{found.repo}</a>
          {facts.length > 0 && <> · {facts.join(" · ")}</>}</div>
        {!!meta.llama_needs && !!meta.llama_build && meta.llama_build < meta.llama_needs && (
          <div className="callout small" style={{ color: "var(--fault)" }}>{meta.architecture} needs llama.cpp
            b{meta.llama_needs} or newer, and {meta.llama_from === "llm" ? <>the Hub's llm container runs b{meta.llama_build}</>
              : <>the Hub's .env named b{meta.llama_build} when the Hub started</>}. Until it runs a newer one the model
            does not load. On the VM, one line at a time:
            <div className="code-line">sudo sed -i 's|^LLAMA_IMAGE=.*|LLAMA_IMAGE=ghcr.io/ggml-org/llama.cpp:server-rocm-b{meta.llama_needs}|' /srv/slq-hub/.env</div>
            <div className="code-line">sudo bash /opt/slq-hub/update.sh compose up -d --build llm</div></div>)}
        <div className="list" role="radiogroup" aria-label="Size" style={{ maxHeight: 260, overflow: "auto" }}>
          {found.choices.map((c) => {
            const fit = planOf(c, mm?.size ?? 0, ctx, cache, found);
            return (
              <label key={c.key} className="list-row choice-row">
                <input type="radio" name="hf-file" checked={file === c.key} onChange={() => setFile(c.key)} />
                <span className="choice-main"><b>{c.label}</b>{c.split && <span className="meta"> · in {c.files.length} parts</span>}
                  {!!c.disk && <span className="meta"> · {bytes(c.size - c.disk)} on the card, its n-gram table ({bytes(c.disk)}) read from the disk</span>}
                  {/^(BF16|F16|F32)$/i.test(c.label) && <span className="meta"> · twice the size of Q8_0 and slower, for nearly the same answers</span>}</span>
                <span className="meta num">{bytes(c.size)}</span>
                <span className="row choice-state" style={{ minWidth: 230 }}><Lamp state={fit.lamp} size="sm" /><span className="meta">{fit.text}</span></span>
              </label>
            );
          })}
        </div>
        <div className="form-grid">
          <label className="field"><span>Name</span><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label className="field"><span>Name for apps</span><input className="input mono" value={id} onChange={(e) => setId(e.target.value.toLowerCase())} />
            <small style={idOk ? undefined : { color: "var(--fault)" }}>{idOk ? "Apps ask for the model by this name." : "a-z, 0-9, dots, dashes; starts with a letter or digit."}</small></label>
          <label className="field"><span>Context (tokens)</span><select className="select" value={ctx} onChange={(e) => setCtx(Number(e.target.value))}>
            {CONTEXTS.filter((c) => c <= (meta.context_length ?? 262144)).map((c) => <option key={c} value={c}>{ctxLabel(c)}</option>)}</select>
            <small>More context needs more VRAM. Changeable later under Server settings.</small></label>
          <label className="field"><span>KV cache</span><select className="select" value={cache} onChange={(e) => setCache(e.target.value)}>
            {CACHE_TYPES.map((c) => <option key={c} value={c}>{c === "q8_0" ? "q8_0 (the default)" : c === "q4_0" ? "q4_0 - half the room of q8_0" : "f16 - twice the room of q8_0"}</option>)}</select>
            <small>What the context is kept in on the card.</small></label>
          {found.mmproj.length > 0 && <label className="field"><span>Pictures (vision)</span>
            <select className="select" value={mmproj} onChange={(e) => setMmproj(e.target.value)}>
              <option value="">No vision</option>
              {found.mmproj.map((m) => <option key={m.path} value={m.path}>{m.label} ({bytes(m.size)})</option>)}</select></label>}
        </div>
        <SwitchRow checked={tools} onChange={setTools} title="Tool calls">
          {meta.tools == null ? "Unknown for this model." : meta.tools ? "Its chat template supports tools." : "Its chat template mentions no tools; the assistant may not manage files, web or code with it."}</SwitchRow>
        <SwitchRow checked={thinking} onChange={setThinking} title="Thinking">
          {meta.thinking ? "Its chat template can switch thinking on and off." : "Shows the Think button for this model. Only for models that support it."}</SwitchRow>
        {plan && !!meta.kv_per_token && <div className="muted small" aria-label="On the card">On the card: {bytes(plan.weights)}
          {" "}weights{mm ? " and vision" : ""} + {bytes(plan.context)} for {ctxLabel(ctx)} of context ({cache}; {meta.kv_layers} of
          {" "}{meta.layers} layers keep a cache) + about {bytes(plan.buffers)} of buffers
          {plan.inRam > 0 ? <>, less {bytes(plan.inRam)} of experts kept in RAM ({plan.cpuMoe} layers, slower answers)</> : null}
          {" "}= {bytes(plan.total)} of the card's {bytes(found.vram)}.</div>}
        <div className="muted small">Download {bytes(total)} · {bytes(found.freeDisk)} free on the disk</div>
      </>)}
    </Modal>
  );
}

// ------------------------------------------------------------ picture models from a link

function AddImageModel({ choices, onClose, onAdded }: { choices: SdxlChoices; onClose: () => void; onAdded: () => void }) {
  const { toast } = useApp();
  const [link, setLink] = useState("");
  const [looking, setLooking] = useState(false);
  const [error, setError] = useState("");
  const [found, setFound] = useState<ImageLookup | null>(null);
  const [name, setName] = useState("");
  const [id, setId] = useState("");
  const [named, setNamed] = useState(false);              // name or id typed by hand: keep them
  const [settings, setSettings] = useState<SdxlSettings | null>(null);
  const [tuned, setTuned] = useState(false);              // settings changed by hand: keep them
  const [adding, setAdding] = useState(false);
  const [checking, setChecking] = useState<string | null>(null);   // the file being checked, shown as chosen

  const lookUp = async (pick?: string) => {
    if (!link.trim()) return;
    setLooking(true);
    setChecking(pick ?? null);
    setError("");
    if (!pick) {
      setFound(null);
      setNamed(false);
      setTuned(false);
    }
    try {
      const r = await api<ImageLookup>("/hub/api/models/images/lookup", { query: { link: link.trim(), pick } });
      // Each lookup checks only the picked file: keep what earlier ones found out about the others.
      setFound((prev) => {
        if (!pick || !prev) return r;
        const known = new Map(prev.options.map((o) => [o.key, o]));
        return { ...r, options: r.options.map((o) => {
          const k = known.get(o.key);
          return o.supported === null && k && k.supported !== null ? { ...o, supported: k.supported, reason: k.reason, vpred: k.vpred } : o;
        }) };
      });
      if (!pick || !named) {
        setName(r.suggested.name);
        setId(r.suggested.id);
      }
      if (!pick || !tuned) setSettings(presetSettings(choices, r.suggested.preset));
    } catch (e) {
      if (pick) toast((e as Error).message, "fault");
      else setError((e as Error).message);
    } finally {
      setLooking(false);
      setChecking(null);
    }
  };

  const chosen = found?.options.find((o) => o.key === found.pick);
  const idOk = /^[a-z0-9][a-z0-9._-]{0,62}$/.test(id);
  const add = async () => {
    if (!found || !chosen || !settings) return;
    setAdding(true);
    try {
      await api("/hub/api/models/images", { method: "POST", body: { link: link.trim(), pick: chosen.key, id, name, settings } });
      toast(`Downloading ${name || id}. It appears under Image models when it is ready.`, "run");
      onAdded();
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setAdding(false);
    }
  };

  return (
    <Modal wide title="Add an image model" onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={!chosen || chosen.supported !== true || !idOk || !settings || adding || looking}
        onClick={add}><Download size={14} /> {adding ? "Adding" : `Add and download${chosen?.size ? ` (${bytes(chosen.size)})` : ""}`}</button></>}>
      <form className="row" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); lookUp(); }}>
        <input className="input grow" autoFocus value={link} onChange={(e) => setLink(e.target.value)}
          placeholder="https://civitai.com/models/..., or a Hugging Face link" aria-label="Link to the model" />
        <button className="btn" type="submit" disabled={looking || !link.trim()}>{looking && !found ? "Looking" : "Look up"}</button>
      </form>
      {!found && !error && <p className="muted small" style={{ margin: 0 }}>An SDXL checkpoint: SDXL itself, Pony,
        Illustrious, NoobAI and the many models built on them. Paste its page on Civitai, or a Hugging Face repository
        or file with one .safetensors checkpoint (about 7 GB). The Hub checks that it can run it before anything is
        downloaded.</p>}
      {error && <div className="callout" style={{ color: "var(--fault)" }}>{error}</div>}
      {found && settings && (<>
        <div className="muted small"><a href={found.url} target="_blank" rel="noreferrer">{found.title}</a>
          {found.creator && <> · by {found.creator}</>}
          {found.nsfw && <> <span className="tag" title="Civitai marks this model NSFW">NSFW</span></>}</div>
        <div className="list" role="radiogroup" aria-label="Version" style={{ maxHeight: 240, overflow: "auto" }}>
          {found.options.map((o) => (
            <label key={o.key} className="list-row choice-row">
              <input type="radio" name="image-option" checked={(checking ?? found.pick) === o.key} disabled={looking}
                onChange={() => lookUp(o.key)} />
              <span className="choice-main"><b className="ellipsis" style={{ display: "block" }}>{o.label}</b>
                {o.base && <span className="meta">{o.base}</span>}
                {o.supported === false && <div className="meta" style={{ color: "var(--fault)" }}>{o.reason}</div>}</span>
              <span className="meta num">{o.size ? bytes(o.size) : ""}</span>
              <span className="row choice-state">
                <Lamp state={o.supported ? "run" : o.supported === false ? "fault" : "off"} size="sm" />
                <span className="meta">{checking === o.key ? "Checking" : o.supported ? "The Hub can run it"
                  : o.supported === false ? "Not usable" : "Pick it to check"}</span></span>
            </label>
          ))}
        </div>
        {chosen?.vpred && <p className="muted small" style={{ margin: 0 }}>A v-prediction model: ComfyUI reads that from the file.</p>}
        <div className="form-grid">
          <label className="field"><span>Name</span><input className="input" value={name}
            onChange={(e) => { setName(e.target.value); setNamed(true); }} /></label>
          <label className="field"><span>Name for apps</span><input className="input mono" value={id}
            onChange={(e) => { setId(e.target.value.toLowerCase()); setNamed(true); }} />
            <small style={idOk ? undefined : { color: "var(--fault)" }}>{idOk ? "Chats and apps pick the model by this name."
              : "a-z, 0-9, dots, dashes; starts with a letter or digit."}</small></label>
        </div>
        <SdxlFields value={settings} choices={choices} onChange={(v) => { setSettings(v); setTuned(true); }} />
        {found.site === "civitai" && !found.tokens.civitai && <p className="muted small" style={{ margin: 0 }}>Many
          Civitai models download only for signed-in users. If this one does, the download says so: create an API key
          at civitai.com (Account settings, API keys) and add it under Sign-ins for downloads, on this page.</p>}
        <div className="muted small">Download {chosen?.size ? bytes(chosen.size) : "-"} · {bytes(found.freeDisk)} free on the disk</div>
      </>)}
    </Modal>
  );
}

function ImageModelSettings({ model, choices, onClose, onSaved }: { model: ModelEntry; choices: SdxlChoices;
  onClose: () => void; onSaved: () => void }) {
  const { toast } = useApp();
  const [settings, setSettings] = useState<SdxlSettings>(model.sdxl ?? presetSettings(choices, "sdxl"));
  const save = async () => {
    try {
      await api(`/hub/api/models/images/${model.id}`, { method: "PUT", body: { settings } });
      toast("Saved", "run");
      onSaved();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <Modal title={`${model.name}: settings`} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" onClick={save}>Save</button></>}>
      <p className="muted" style={{ margin: 0 }}>How the Hub makes pictures with this model. The next picture uses the
        new settings. Rename it from the list.</p>
      <SdxlFields value={settings} choices={choices} onChange={setSettings} />
    </Modal>
  );
}

// ------------------------------------------------------------ queue

function QueueTab({ s }: { s: S }) {
  const { queue } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <div>
      <div className="callout row wrap" style={{ marginBottom: 20 }}>
        <Lamp state={plateState(queue).lamp} />
        <span className="grow">{queue ? `${queue.running.length} working, ${queue.pending.length} waiting.` : "Connecting."}</span>
        <button className="btn small" onClick={() => setOpen(true)}>Show the queue</button>
      </div>
      <SectionForm s={s} section="queue" title="How the queue decides" intro={<>
        Web chats go first, then apps, then background work (library indexing). Requests for the model that is loaded
        share its slots; a request for another model waits until the card can switch.</>} fields={[
          { key: "affinity_window_s", label: "Let same-model work go first for (seconds)", type: "number", min: 0, max: 600,
            help: "While a request for another model waits less than this, requests for the loaded model keep the card. Saves model switches." },
          { key: "aging_s", label: "Raise a waiting request's priority every (seconds)", type: "number", min: 0, max: 3600,
            help: "So background work never waits forever. 0 turns it off." },
          { key: "max_wait_s", label: "An app's request gives up after (seconds)", type: "number", min: 30, max: 7200 },
        ]} />
      {open && <QueueModal onClose={() => setOpen(false)} />}
    </div>
  );
}

// ------------------------------------------------------------ people

function PeopleTab() {
  const { toast } = useApp();
  const [people, setPeople] = useState<Person[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [password, setPassword] = useState<Person | null>(null);
  const load = useCallback(async () => {
    try {
      setPeople(await api<Person[]>("/hub/api/people"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const patch = async (p: Person, body: Partial<Person> & { password?: string }, done?: string) => {
    try {
      await api(`/hub/api/people/${p.id}`, { method: "PATCH", body });
      if (done) toast(done, "run");
      load();
      return true;
    } catch (e) {
      toast((e as Error).message, "fault");
      return false;
    }
  };
  const signOut = async (p: Person) => {
    try {
      const r = await api<{ sessions: number }>(`/hub/api/people/${p.id}/sign-out`, { method: "POST" });
      toast(r.sessions ? `${p.display_name} is signed out on ${r.sessions} device${r.sessions === 1 ? "" : "s"}` :
        `${p.display_name} was not signed in anywhere`, "run");
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const remove = async (p: Person) => {
    try {
      await api(`/hub/api/people/${p.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <div>
      <p className="lead">Others in the household can use the Hub with their own login: the same chat as yours, with
        models, pictures, thinking and tools. Their chats and files are kept on their own device, not on the Hub, and
        they see nothing of yours: no Settings, libraries, MCP servers, projects or memory.</p>
      <div className="row" style={{ marginBottom: 8 }}><h3 style={{ margin: 0 }} className="grow">People</h3>
        <button className="btn small" onClick={() => setAdding(true)}><Plus size={14} /> Add a person</button></div>
      <div className="list" style={{ marginBottom: 24 }}>
        {people === null ? <Empty>Loading</Empty> : people.length === 0 ? <Empty>Nobody yet.</Empty> : people.map((p) => (
          <div className="list-row" key={p.id} style={{ flexWrap: "wrap" }}>
            <span className="grow" style={{ minWidth: 180 }}><b>{p.display_name}</b>
              <div className="meta"><span className="mono">{p.username}</span>, {p.last_seen ? `seen ${ago(p.last_seen)}` : "not signed in yet"}</div></span>
            <select className="select" style={{ width: 170 }} value={p.away ? "away" : "home"} aria-label={`Where ${p.display_name} can sign in`}
              onChange={(e) => patch(p, { away: e.target.value === "away" }, e.target.value === "away"
                ? `${p.display_name} can use the Hub away from home too` : `${p.display_name} can use the Hub only at home`)}>
              <option value="home">At home</option><option value="away">At home and away</option>
            </select>
            <label className="row small" style={{ gap: 6 }} title="Lets the assistant run code (bash, Python) in their chats, kept inside the chat's temporary folder">
              <Switch checked={p.may_run_code} onChange={(v) => patch(p, { may_run_code: v })} label={`${p.display_name} may run code`} />
              May run code</label>
            <button className="btn quiet small" onClick={() => setPassword(p)}>New password</button>
            <button className="btn quiet small" onClick={() => signOut(p)}>Sign out everywhere</button>
            <ConfirmButton onConfirm={() => remove(p)} confirmText="Remove the login?">Remove</ConfirmButton>
          </div>
        ))}
      </div>
      <div className="callout"><b>How it works for them</b>: they sign in at {location.host} with the user name and password
        you give them, and add the page to their phone's home screen. <b>At home</b> means the LAN and WireGuard;
        <b> At home and away</b> also lets them in through hub.slq.dk. A new password signs them out everywhere. Their chats
        stay in the browser they use, so they move between devices with Export and Import in their account menu.
        <div className="small muted" style={{ marginTop: 6 }}>Code runs inside the answer's temporary folder and cannot see
          your files (Linux Landlock, checked by the self-test); it can see the command lines of your own commands running
          at the same moment. Without Landlock, nobody's chat gets code.</div></div>
      {adding && <AddPerson onClose={() => setAdding(false)} onAdded={() => { setAdding(false); load(); }} />}
      {password && <NewPassword person={password} onClose={() => setPassword(null)}
        onSave={async (pw) => { if (await patch(password, { password: pw }, `New password for ${password.display_name}; signed out everywhere`)) setPassword(null); }} />}
    </div>
  );
}

function AddPerson({ onClose, onAdded }: { onClose: () => void; onAdded: () => void }) {
  const { toast } = useApp();
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [away, setAway] = useState(false);
  const [code, setCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const add = async () => {
    setBusy(true);
    try {
      await api("/hub/api/people", { body: { display_name: name, username, password, away, may_run_code: code } });
      toast(`${name || username} can sign in now`, "run");
      onAdded();
    } catch (e) {
      toast((e as Error).message, "fault");
      setBusy(false);
    }
  };
  return (
    <Modal title="Add a person" onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={busy || !username.trim() || password.length < 10} onClick={add}>Add</button></>}>
      <label className="field"><span>Name</span><input className="input" autoFocus value={name}
        onChange={(e) => { setName(e.target.value); if (!username || username === slugName(name)) setUsername(slugName(e.target.value)); }}
        placeholder="Maria" /><small>What the assistant calls them.</small></label>
      <label className="field"><span>User name</span><input className="input mono" value={username} autoCapitalize="off"
        onChange={(e) => setUsername(e.target.value)} placeholder="maria" /></label>
      <label className="field"><span>Password</span><input className="input" value={password} type="text" autoComplete="off"
        onChange={(e) => setPassword(e.target.value)} /><small>At least 10 characters. They can change it themselves.</small></label>
      <label className="field"><span>Where they can sign in</span>
        <select className="select" value={away ? "away" : "home"} onChange={(e) => setAway(e.target.value === "away")}>
          <option value="home">At home: the LAN and WireGuard</option>
          <option value="away">At home and away: also through hub.slq.dk</option></select></label>
      <SwitchRow checked={code} onChange={setCode} title="May run code">The assistant may run bash and Python in their chats,
        inside each answer's temporary folder.</SwitchRow>
    </Modal>
  );
}

function slugName(name: string): string {
  return name.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/æ/g, "ae").replace(/ø/g, "oe")
    .replace(/å/g, "aa").replace(/[^a-z0-9._-]+/g, "").slice(0, 40);
}

function NewPassword({ person, onClose, onSave }: { person: Person; onClose: () => void; onSave: (pw: string) => void }) {
  const [pw, setPw] = useState("");
  return (
    <Modal title={`New password for ${person.display_name}`} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={pw.length < 10} onClick={() => onSave(pw)}>Save</button></>}>
      <label className="field"><span>New password</span><input className="input" autoFocus value={pw} type="text"
        autoComplete="off" onChange={(e) => setPw(e.target.value)} />
        <small>At least 10 characters. They are signed out on every device and sign in again with this.</small></label>
    </Modal>
  );
}

// ------------------------------------------------------------ usage (0.24.0)

const PERIODS = [{ id: "today", label: "Today" }, { id: "month", label: "This month" },
  { id: "last_month", label: "Last month" }, { id: "all", label: "All time" }] as const;

/** Who starts chats (0.106.0): the owner, each person, Settings -> Tests - not apps, indexing or the card itself. */
const CHATTERS = new Set<UsageRow["kind"]>(["owner", "person", "tests"]);

function work(r: UsageRow): string {
  const parts: string[] = [];
  if (r.turns) parts.push(`${r.turns} answer${r.turns === 1 ? "" : "s"}`);
  if (r.jobs && r.kind !== "idle") parts.push(`${r.jobs} ${r.kind === "app" ? "call" : "job"}${r.jobs === 1 ? "" : "s"}`);
  return parts.join(", ") || (r.kind === "idle" ? "" : "-");
}

function UsageTab({ s }: { s: S }) {
  const { toast } = useApp();
  const [period, setPeriod] = useState<UsageData["period"]>("month");
  const [data, setData] = useState<UsageData | null>(null);
  const load = useCallback(async () => {
    try {
      setData(await api<UsageData>("/hub/api/usage", { query: { period } }));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [period, toast]);
  useEffect(() => {
    load();
  }, [load]);
  useInterval(load, 15000);
  const rows = data?.rows ?? [];
  const sum = (k: keyof UsageRow) => rows.reduce((a, r) => a + (Number(r[k]) || 0), 0);
  return (
    <div>
      <p className="lead">What each one used of the card: chats started, answers, tokens, minutes on the card, its energy
        and what that cost. Each answer shows its own share under it, a chat its total in its ⋯ menu, a project on its
        page.</p>
      <div className="callout row wrap" style={{ marginBottom: 18 }}>
        <Lamp state={data?.power ? "run" : "off"} />
        <span className="grow">{data?.power
          ? <>The card draws <b className="num">{Math.round(data.power.now_w)} W</b> now
            {data.power.cap_w ? <> (its limit: {Math.round(data.power.cap_w)} W)</> : null}.</>
          : data ? "The card gives no power reading, so no energy is counted." : "Reading the card."}</span>
        {data && <span className="muted small">{data.price_per_kwh.toFixed(2)} kr per kWh</span>}
      </div>
      <div className="row wrap" role="tablist" aria-label="Period" style={{ gap: 6, marginBottom: 12 }}>
        {PERIODS.map((p) => (
          <button key={p.id} role="tab" aria-selected={period === p.id} className="help-chip" onClick={() => setPeriod(p.id)}>
            {p.label}</button>
        ))}
      </div>
      <div className="table-scroll">
        <table className="table usage-table">
          <thead><tr><th>Who</th><th className="r">Chats</th><th>Work</th><th className="r">Tokens read</th>
            <th className="r">Written</th><th className="r">On the card</th><th className="r">Energy</th>
            <th className="r">Cost</th></tr></thead>
          <tbody>
            {data === null ? <tr><td colSpan={8} className="faint">Loading</td></tr> : rows.map((r) => (
              <tr key={r.who} className={r.kind === "idle" ? "faint" : undefined}>
                <td><b>{r.label}</b>{r.kind === "owner" ? <span className="muted"> (you)</span> : null}
                  {r.kind === "app" ? <span className="muted"> (app key)</span> : null}</td>
                <td className="r num" data-label="Chats">{CHATTERS.has(r.kind) ? r.chats ?? 0 : ""}</td>
                <td data-label="Work">{work(r)}</td>
                <td className="r num" data-label="Tokens read">{r.kind === "idle" ? "" : tokens(r.tokens_in)}</td>
                <td className="r num" data-label="Written">{r.kind === "idle" ? "" : tokens(r.tokens_out)}</td>
                <td className="r num" data-label="On the card">{r.seconds ? worked(r.seconds) : ""}</td>
                <td className="r num" data-label="Energy">{energy(r.energy_wh)}</td>
                <td className="r num" data-label="Cost">{money(r.cost)}</td>
              </tr>
            ))}
            {rows.length > 0 && <tr className="usage-total"><td><b>All</b></td>
              <td className="r num" data-label="Chats">{sum("chats")}</td><td />
              <td className="r num" data-label="Tokens read">{tokens(sum("tokens_in"))}</td>
              <td className="r num" data-label="Written">{tokens(sum("tokens_out"))}</td>
              <td className="r num" data-label="On the card">{worked(sum("seconds"))}</td>
              <td className="r num" data-label="Energy">{energy(sum("energy_wh"))}</td>
              <td className="r num" data-label="Cost"><b>{money(sum("cost"))}</b></td></tr>}
          </tbody>
        </table>
      </div>
      <p className="muted small" style={{ maxWidth: "70ch" }}>Energy is the card's own power reading (amdgpu's PPT,
        read every two seconds while it works), shared between the jobs on it at the time, plus the rest of the PC as set
        below - not the whole PC measured at the socket. Tokens read leave out the part of the prompt the model had kept
        from before. "The card, idle" is what it drew while nobody used it. Counted since 0.24.0; chats - each counted
        at its first answer - since 0.106.0, the owner's earlier ones from the chats still here.</p>
      <SectionForm s={s} section="costs" title="Price" intro={<>Each answer keeps the cost at the price of its day.</>} fields={[
        { key: "price_per_kwh", label: "Electricity price (kr per kWh)", type: "number", min: 0, max: 100, step: 0.01,
          help: "A fixed price for all hours." },
        { key: "other_watts", label: "The rest of the PC while the card works (W)", type: "number", min: 0, max: 2000,
          help: "What the processor, memory, disks and fans draw on top of the card while it works, if you know it (a "
            + "power meter at the socket, less the card's reading). 0 counts the card only." },
      ]} />
    </div>
  );
}

// ------------------------------------------------------------ apps and keys

function AppsTab({ s }: { s: S }) {
  const { toast } = useApp();
  const [keys, setKeys] = useState<ApiKey[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [made, setMade] = useState<NewKeyMade | null>(null);
  const [origins, setOrigins] = useState("");
  const [conn, setConn] = useState<Connection | null>(null);
  const load = useCallback(async () => {
    try {
      setKeys(await api<ApiKey[]>("/hub/api/keys"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
    api<Connection>("/hub/api/connection").then(setConn, () => undefined);
  }, [load]);
  const cors = s.data?.settings.api?.cors_origins as string[] | undefined;
  useEffect(() => setOrigins((cors ?? []).join("\n")), [cors]);
  const patch = async (k: ApiKey, body: Record<string, unknown>): Promise<boolean> => {
    try {
      await api(`/hub/api/keys/${k.id}`, { method: "PATCH", body });
      load();
      return true;
    } catch (e) {
      toast((e as Error).message, "fault");
      return false;
    }
  };
  // Away from home = also through the proxy, from anywhere. A limit to the home network contradicts that, so it goes.
  const setWhere = async (k: ApiKey, away: boolean) => {
    const body: Record<string, unknown> = { away };
    let note = away ? `${k.name} works away from home too now, through ${publicHost || "the proxy"}.`
      : `${k.name} works only at home now.`;
    if (away && k.allowed_ips.trim()) {
      if (conn?.homeNetwork && k.allowed_ips.trim() === conn.homeNetwork) {
        body.allowed_ips = "";
        note += " Its limit to the home network is removed.";
      } else {
        note += ` It is still limited to ${k.allowed_ips}.`;
      }
    }
    if (await patch(k, body)) toast(note, "run");
  };
  const del = async (k: ApiKey) => {
    try {
      await api(`/hub/api/keys/${k.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const lanHost = conn?.lanHost || location.hostname;
  const uiPort = conn?.uiPort ?? 8080;
  const ollamaPort = conn?.ollamaPort ?? 11434;
  const example = made ? made.key : "slqhub_...";
  const phonePage = `http://${lanHost}:${uiPort}/chat`;
  const publicUrl = (conn?.publicUrl || "").replace(/\/+$/, "");
  const publicHost = hostOf(publicUrl);
  const awayPage = publicUrl ? `${publicUrl}/chat` : "";
  return (
    <div>
      <p className="lead">Other apps use the models through the Hub, in the same queue as everything else. Each app gets
        its own key. The model API answers only on the LAN and WireGuard, unless a key is set to work away from home
        too (through {publicHost || "the proxy"}).</p>
      <div className="row" style={{ marginBottom: 8 }}><h3 style={{ margin: 0 }} className="grow">Keys</h3>
        <button className="btn small" onClick={() => { setAdding(true); setMade(null); }}><Plus size={14} /> New key</button></div>
      <div className="list" style={{ marginBottom: 24 }}>
        {keys === null ? <Empty>Loading</Empty> : keys.length === 0 ? <Empty>No keys yet. Make one per app.</Empty> : keys.map((k) => (
          <div className="list-row" key={k.id} style={{ flexWrap: "wrap" }}>
            <Switch checked={!!k.enabled} onChange={(v) => patch(k, { enabled: v })} label={`${k.name} enabled`} />
            <span className="grow" style={{ minWidth: 180 }}><b>{k.name}</b>
              <div className="meta"><span className="mono">{k.prefix}...</span>, {k.last_used ? `used ${ago(k.last_used)}` : "never used"}
                {k.allowed_ips ? `, only from ${k.allowed_ips}` : ""}</div></span>
            <select className="select" style={{ width: 170 }} value={k.away ? "away" : "home"}
              onChange={(e) => setWhere(k, e.target.value === "away")} aria-label={`Where ${k.name} works`}>
              <option value="home">At home</option><option value="away">At home and away</option>
            </select>
            <select className="select" style={{ width: 150 }} value={k.priority} onChange={(e) => patch(k, { priority: e.target.value })}
              aria-label="Priority">
              <option value="interactive">Interactive</option><option value="normal">Normal</option><option value="background">Background</option>
            </select>
            <ConfirmButton onConfirm={() => del(k)} confirmText="Delete the key?">Delete</ConfirmButton>
          </div>
        ))}
      </div>

      <h3>Connecting an app</h3>
      <div className="stack" style={{ maxWidth: "52rem" }}>
        <div className="callout"><b>Phones and tablets</b>: the Hub's chat page, made for a phone. Open it on the home Wi-Fi
          and add it to the home screen; it asks for a key once, and the chats stay on the phone.
          <div className="code-line">{phonePage}</div>
          <div className="small muted" style={{ marginTop: 6 }}>Make a key per person: the key dialog gives a link with the key
            in it, ready to send to the phone.</div>
          {awayPage && <div className="small muted" style={{ marginTop: 6 }}>A key set to <b>At home and away</b> also works
            at <span className="mono">{awayPage}</span>, from anywhere. That address is HTTPS, so a phone can install the
            page as an app. A phone keeps its chats per address: use one of the two.</div>}</div>
        <div className="callout"><b>Ollama apps</b> (FamilyLog, Enchanted and others). Apps without a key field take the key in
          the address:
          <div className="code-line">http://{lanHost}:{ollamaPort}/k/{example}</div>
          <div className="small muted" style={{ marginTop: 6 }}>Apps with a key field (Enchanted calls it Bearer Token) use
            http://{lanHost}:{ollamaPort} and the key there.</div>
          <div className="small muted" style={{ marginTop: 6 }}>Use the Hub's model names (qwen3.8-27b, qwen3.6-35b-a3b) or any
            name: unknown names go to the fallback model. Settings like "free ComfyUI first" in the app are not needed: the Hub's queue does that.</div></div>
        <div className="callout"><b>OpenAI-compatible apps</b>
          <div className="code-line">base URL  http://{lanHost}:{uiPort}/v1{"\n"}API key   {example}</div></div>
        <div className="callout"><b>Anthropic-compatible apps</b>
          <div className="code-line">base URL  http://{lanHost}:{uiPort}{"\n"}x-api-key {example}</div></div>
      </div>

      <h3>Browser apps</h3>
      <p className="muted" style={{ marginTop: 0, maxWidth: "62ch" }}>A web page on another address (a browser app calling the Hub
        directly) needs its origin listed here, one per line, like https://app.example.dk.</p>
      <textarea className="textarea mono" rows={3} value={origins} onChange={(e) => setOrigins(e.target.value)} style={{ maxWidth: "36rem" }} />
      <div className="row" style={{ marginTop: 8, marginBottom: 20 }}>
        <button className="btn primary" onClick={() => s.save("api", { cors_origins: origins.split(/\s+/).map((x) => x.trim()).filter(Boolean) })}>Save origins</button>
      </div>
      <SectionForm s={s} section="api" fields={[
        { key: "allow_external", label: "Allow every key from outside the LAN", type: "bool",
          help: `Through the proxy (${publicHost || "hub.slq.dk"}), for all keys. To let one person in from outside, set ` +
            "that key to At home and away instead. Off keeps the other keys on the LAN and WireGuard." }]} />

      {adding && <NewKey onClose={() => setAdding(false)} made={made} onMade={(m) => { setMade(m); load(); }}
        phonePage={phonePage} awayPage={awayPage} publicHost={publicHost} homeNetwork={conn?.homeNetwork} />}
    </div>
  );
}

interface Connection { lanHost: string; uiPort: number; ollamaPort: number; publicUrl?: string; homeNetwork?: string }
interface NewKeyMade { name: string; key: string; away?: boolean }

function hostOf(url: string): string {
  try {
    return url ? new URL(url).host : "";
  } catch {
    return "";
  }
}

function NewKey({ onClose, made, onMade, phonePage, awayPage, publicHost, homeNetwork }: { onClose: () => void;
  made: NewKeyMade | null; onMade: (m: NewKeyMade) => void; phonePage: string; awayPage: string; publicHost: string;
  homeNetwork?: string }) {
  const { toast } = useApp();
  const [name, setName] = useState("");
  const [priority, setPriority] = useState("normal");
  const [ips, setIps] = useState("");
  const [away, setAway] = useState(false);
  const create = async () => {
    try {
      const k = await api<NewKeyMade>("/hub/api/keys", { body: { name, priority, allowed_ips: ips, away } });
      onMade(k);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const copy = async (text: string) => toast((await copyText(text)) ? "Copied" : "Copying failed", "run");
  const anywhere = !!made?.away && !!awayPage;
  return (
    <Modal title="New key" onClose={onClose} footer={made ? <button className="btn primary" onClick={onClose}>Done</button>
      : <><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!name.trim()} onClick={create}>Make the key</button></>}>
      {made ? (
        <>
          <p style={{ margin: 0 }}>The key for <b>{made.name}</b> is shown only now.</p>
          <div className="code-line">{made.key}</div>
          <div className="row wrap">
            <button className="btn small" onClick={() => copy(made.key)}><Copy size={14} /> Copy the key</button>
            <button className="btn small" onClick={() => copy(`${anywhere ? awayPage : phonePage}#key=${made.key}`)}>
              <Copy size={14} /> Copy the phone link</button>
            {anywhere && <button className="btn small" onClick={() => copy(`${phonePage}#key=${made.key}`)}>
              <Copy size={14} /> Copy the home-only link</button>}
          </div>
          <p className="small muted" style={{ margin: 0 }}>The phone link opens the chat page with this key in it. Send it to the
            phone (Messages, mail) and open it {anywhere ? `anywhere: it goes through ${publicHost}` : "on the home Wi-Fi"}. On
            an iPhone, add the page to the home screen and open it from there; if it asks for the key, paste the link.</p>
        </>
      ) : (
        <>
          <label className="field"><span>App</span><input className="input" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="FamilyLog" /></label>
          <label className="field"><span>Priority in the queue</span><select className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="interactive">Interactive: like a web chat</option><option value="normal">Normal: most apps</option>
            <option value="background">Background: batch work</option></select></label>
          <label className="field"><span>Where it works</span><select className="select" value={away ? "away" : "home"}
            onChange={(e) => setAway(e.target.value === "away")}>
            <option value="home">At home: the LAN and WireGuard</option>
            <option value="away">At home and away: also through {publicHost || "the proxy"}</option></select>
            <small>{away ? `From anywhere on the internet, with this key. For a person's phone; keep app keys at home.`
              : "The usual choice for apps and for phones that stay at home."}</small></label>
          <label className="field"><span>Only from these addresses</span><input className="input" value={ips} onChange={(e) => setIps(e.target.value)}
            placeholder="30.11.0.20, 10.8.0.0/24" /><small>Empty: no limit beyond the choice above.</small></label>
          {!away && homeNetwork && ips.trim() !== homeNetwork && (
            <button type="button" className="btn small" style={{ alignSelf: "flex-start" }} onClick={() => setIps(homeNetwork)}>
              Only the home network ({homeNetwork})</button>)}
        </>
      )}
    </Modal>
  );
}

// ------------------------------------------------------------ assistant

function AgentTab({ s }: { s: S }) {
  const { models } = useApp();
  const current = String(s.data?.settings.images?.model ?? "qwen-image-2.1");
  // A turbo checkpoint that needs its base model (Qwen) is used for fast drafts, not chosen here.
  const imageModels = (models?.comfy ?? []).filter((m) => m.installed && !(m.requires ?? []).length);
  const imageOptions = imageModels.length ? imageModels.map((m) => ({ value: m.id, label: m.name }))
    : [{ value: current, label: "No image model downloaded" }];
  const soundModels = (models?.audio ?? []).filter((m) => m.installed);
  const soundOptions = (ability: string, language?: "da" | "other") => {
    const fit = soundModels.filter((m) => (m.abilities ?? []).includes(ability)
      && (language !== "other" || (m.languages ?? []).some((l) => l !== "da")));
    return [{ value: "", label: fit.length ? `The first downloaded (${fit[0].name})` : "None downloaded" },
      ...fit.map((m) => ({ value: m.id, label: m.name }))];
  };
  const listens = soundModels.some((m) => (m.abilities ?? []).includes("listen") && (m.languages ?? []).includes("da"));
  const videoModels = (models?.video ?? []).filter((m) => m.installed);
  const videoOptions = (ability: string) => {
    const fit = videoModels.filter((m) => (m.abilities ?? []).includes(ability));
    return [{ value: "", label: fit.length ? `The first downloaded (${fit[0].name})` : "None downloaded" },
      ...fit.map((m) => ({ value: m.id, label: m.name }))];
  };
  // A first-to-last video takes the chosen model when it can, else the first downloaded one that can - and the
  // 5B models cannot (0.28.1: the text named the 14B after Søren had deleted it).
  const canEnds = (m: { abilities?: string[] }) => (m.abilities ?? []).includes("flf2v");
  const endsWith = videoModels.filter(canEnds);
  const endsCould = (models?.video ?? []).filter(canEnds).map((m) => m.name);
  const endsHelp = endsWith.length
    ? `A video from a first to a last picture uses it when it can, otherwise ${endsWith[0].name}.`
    : "No downloaded model makes a video from a first to a last picture"
      + (endsCould.length ? `; ${endsCould.join(", ")} can (the Models tab).` : ".");
  return (
    <div>
      <SectionForm s={s} section="agent" title="The assistant" fields={[
        { key: "user_name", label: "Your name, as the assistant uses it", type: "text" },
        { key: "effort", label: "Thinking effort when thinking is on", type: "select",
          options: [{ value: "low", label: "A little" }, { value: "medium", label: "Normal" }, { value: "xhigh", label: "Hard" }] },
        { key: "thinking_budget", label: "Most thinking in one step", type: "select",
          options: [{ value: "0", label: "No limit" }, { value: "2000", label: "2,000 tokens (about 1½ minutes at 25 tokens/s)" },
            { value: "4000", label: "4,000 tokens (about 3 minutes)" }, { value: "8000", label: "8,000 tokens (about 5 minutes)" },
            { value: "16000", label: "16,000 tokens (about 11 minutes)" }],
          help: "When a step has thought this much, it stops thinking and acts on what it has: a tool call to check or " +
            "measure, or its answer. While it thinks, Stop thinking beside the thinking does the same at once." },
        { key: "max_steps", label: "Most steps in one turn", type: "number", min: 5, max: 300,
          help: "A step is one answer from the model; tool calls each take one." },
        { key: "compact_at", label: "Condense the chat at this share of the context", type: "number", min: 0.3, max: 0.95, step: 0.05 },
        { key: "tool_output_chars", label: "Longest tool output shown to the model (characters)", type: "number", min: 2000, max: 100000,
          help: "Longer output is saved to a file the model can read in parts." },
        { key: "level_chats", label: "Effort in plain chats", type: "select", options: LEVEL_OPTIONS,
          help: "The Effort button under the message box changes it for a chat. Think and Extra: for models that think." },
        { key: "level_projects", label: "Effort in projects", type: "select", options: LEVEL_OPTIONS,
          help: "A project can have its own (its settings), a chat its own. Extra: when a turn has made or changed code, " +
            "pages or documents, another model checks the work in a fresh context the way you would use it - runs it, " +
            "opens pages and plays games - and reports; with problems, the model goes on from the report. Pictures " +
            "and videos are checked before you get them (below)." },
        { key: "escalate_to", label: "When the model gets stuck, hand over to", type: "select",
          options: [{ value: "", label: "Nobody: it answers with what it has" },
            ...(models?.llm ?? []).filter((m) => m.installed).map((m) => ({ value: m.id,
              label: m.parameter_size ? `${m.name} · ${m.parameter_size}` : m.name }))],
          help: "Stuck: it repeats itself, three tool calls in a row fail, it gets the same result after each change, or " +
            "it asks for help. The turn goes on with this model (the card switches, which takes a moment) and the chat " +
            "says so. Not when this model is the one working, and not from a bigger one (the sizes are beside the " +
            "names; a mixture such as 35B-A3B counts as about 10B): that turn answers with what it has." },
        { key: "review_model", label: "Who checks the work (Extra)", type: "select",
          options: [{ value: "", label: "The model it hands over to (else the model that did it)" },
            { value: "same", label: "The model that did the work" },
            ...(models?.llm ?? []).filter((m) => m.installed).map((m) => ({ value: m.id, label: m.name }))],
          help: "Another model sees other mistakes than the one that made them; switching models takes a moment." },
        { key: "review_minutes", label: "Time for the check", type: "select",
          options: [{ value: "5", label: "5 minutes" }, { value: "10", label: "10 minutes" },
            { value: "15", label: "15 minutes" }, { value: "20", label: "20 minutes" }, { value: "30", label: "30 minutes" },
            { value: "0", label: "No time limit (only its 24 steps)" }],
          help: "Near the end - or 3 steps before its 24 - the reviewer is asked to finish, and its last step can only " +
            "answer: you always get its report and verdict, with what it did not get to check. The time is looked at " +
            "between its steps, so a slow model can go a few minutes over." },
        { key: "check_media", label: "Pictures and videos it makes (Extra)", type: "select",
          options: [{ value: "off", label: "Not checked" }, { value: "0", label: "Checked, never made again" },
            { value: "1", label: "Checked, a picture with a mistake made again once" },
            { value: "2", label: "Checked, a picture with a mistake made again up to 2 times" },
            { value: "3", label: "Checked, a picture with a mistake made again up to 3 times" },
            { value: "4", label: "Checked, a picture with a mistake made again up to 4 times" }],
          help: "The chat's model looks at each picture before you get it - arms, hands and legs too many or missing, " +
            "melted or broken shapes, text that was asked for - and one with a serious mistake is made again with " +
            "another seed; if every try has one, you get the best and suggestions for the prompt. The tries it threw " +
            "away are under the picture. A video is checked from six frames but not made again (it takes minutes). " +
            "The model must see pictures; each new try switches the card to ComfyUI and back." },
        { key: "notes_file", label: "Keep the work's notes in NOTES.md", type: "bool",
          help: "A file in the chat's or project's folder: the Hub writes the chat's notes there when it condenses the " +
            "chat or continues it in a new one, reminds the assistant to write what it found in long work, and tells " +
            "it to read the file first. Once you or the assistant change the file, the Hub leaves it as it is." },
      ]} />
      <SectionForm s={s} section="libraries" title="Libraries" fields={[
        { key: "page_images", label: "Page images for visual search", type: "select", options: [
          { value: "cpu", label: "On the CPU (slow, never disturbs chats)" }, { value: "gpu", label: "On the GPU (fast, unloads the chat model while indexing)" },
          { value: "off", label: "Off (text only)" }] },
        { key: "results", label: "Hits per search", type: "number", min: 1, max: 20 },
        { key: "images_in_results", label: "Page images shown to the model per search", type: "number", min: 0, max: 6 },
        { key: "rerank", label: "Re-rank the hits", type: "bool", help: "Better order, a little slower." },
      ]} />
      <SectionForm s={s} section="web" title="Web" fields={[
        { key: "access", label: "Internet for the assistant", type: "select", options: [
          { value: "allow", label: "Allowed" }, { value: "ask", label: "Ask first" }],
          help: "Ask first: a web search, a page from a site and code that goes online wait for your answer in the chat - " +
            "allow once, always, or deny. Code runs without the network unless it asks, and pictures from the web in " +
            "answers show as links. People are asked in their own chats, once each time." },
        { key: "search_results", label: "Results per web search", type: "number", min: 1, max: 20 },
        { key: "fetch_max_chars", label: "Longest page text read (characters)", type: "number", min: 2000, max: 200000 },
      ]} />
      <InternetAllowed asking={s.data?.settings.web?.access === "ask"} />
      <SectionForm s={s} section="sandbox" title="Sandbox" intro="Where the assistant runs code: no access to your LAN, internet allowed." fields={[
        { key: "timeout_s", label: "Default time limit for a command (seconds)", type: "number", min: 5, max: 3600 },
        { key: "max_timeout_s", label: "Longest a command may run (seconds)", type: "number", min: 10, max: 7200 },
      ]} />
      <GitServerSection s={s} />
      {soundModels.length > 0 && <SectionForm s={s} section="sound" title="Sound" fields={[
        { key: "music_model", label: "Model for music", type: "select", options: soundOptions("music"),
          help: "Songs, instrumentals and remakes (music_generate, music_remake). The assistant can still use another downloaded model if you name it." },
        { key: "sound_model", label: "Model for sound effects", type: "select", options: soundOptions("sound") },
        { key: "speech_model_da", label: "Voice model for Danish", type: "select", options: soundOptions("speech", "da"),
          help: "Røst v3 Turbo is the faster. VoxCPM2 makes a voice from a description and says a text in a mood, " +
            "slower and alone in memory. Chatterbox speaks Danish with an English accent. Listen to each under Speech " +
            "samples. " + (listens
              ? "Each Danish sentence is heard back by the listening check and said again when its end is cut short."
              : "Download Røst v3 listening check (Models) to have each Danish sentence heard back and said again when " +
                "its end is cut short.") },
        { key: "speech_model", label: "Voice model for other languages", type: "select", options: soundOptions("speech", "other"),
          help: "Used when it speaks the language; otherwise a model that does." },
        ...(soundModels.some((m) => (m.abilities ?? []).includes("hear")) ? [
          { key: "hear_model", label: "Talk: hearing what you say", type: "select" as const, options: soundOptions("hear"),
            help: "Talk in a chat (the Talk button under the message box) hears your English with this model, on the " +
              "CPU. Small is about three times faster; Medium makes fewer mistakes." }] : []),
      ]} />}
      {soundModels.some((m) => (m.abilities ?? []).includes("speech")) && <SpeechSamples />}
      <SectionForm s={s} section="images" title="Images" fields={[
        { key: "model", label: "Model for pictures", type: "select", options: imageOptions,
          help: "Ask for a picture in any chat. The assistant can still use the other model if you name it." },
        { key: "steps", label: "Steps for a normal image", type: "number", min: 4, max: 80,
          help: "Qwen-Image, ERNIE-Image and Chroma1-HD. Models added from a link have their own (Settings, Models)." },
        { key: "turbo_steps", label: "Steps for a fast image", type: "number", min: 2, max: 20,
          help: "The turbo models: Qwen-Image Turbo, ERNIE-Image Turbo, Z-Image Turbo." },
        { key: "klein_steps", label: "Steps for FLUX.2 klein", type: "number", min: 2, max: 20,
          help: "New pictures with klein 4B, 9B and 9B uncensored. klein is made for 4 - 8 was tried here and gave no " +
            "fewer extra arms or missing hands, in twice the time. Changes to a picture keep 4." },
        { key: "klein_base_steps", label: "Steps for FLUX.2 klein 9B base", type: "number", min: 8, max: 50,
          help: "New pictures with klein 9B base. ComfyUI's own template has 20; each step costs two passes of the " +
            "model, so 30 takes half as long again." },
        { key: "default_size", label: "Default size (pixels, the long side)", type: "number", min: 512, max: 2048, step: 64 },
        { key: "enhance_prompts", label: "ERNIE-Image: let its prompt enhancer expand the prompt", type: "bool",
          help: "A 3B model in the image workflow turns the prompt into a detailed description first. The chat shows what it wrote." },
      ]} />
      {videoModels.length > 0 && <SectionForm s={s} section="video" title="Video" fields={[
        { key: "t2v_model", label: "Model for a video from a description", type: "select", options: videoOptions("t2v"),
          help: "Wan 2.2 5B Turbo is the fast one: the 5B in 4 steps instead of 20. Wan 2.2 5B takes several times "
            + "longer for a little more detail and motion - ask for the best quality to use it for one clip." },
        { key: "i2v_model", label: "Model for a video from a picture", type: "select", options: videoOptions("i2v"),
          help: `${endsHelp} The assistant can still use another downloaded model if you name it.` },
      ]} />}
    </div>
  );
}

interface GitState { server: "github" | "forgejo"; ready: boolean; plain_http: boolean; admin: boolean;
  problem?: string;
  check?: { ok: boolean; error?: string; server?: string; login?: string; kind?: string; repos?: string[]; more?: boolean } }

/** The assistant's git server (0.81.0 GitHub, 0.82.0 GitHub or Forgejo): git_clone, git_fetch and git_push use its
 *  token - kept on the Hub, shown masked, never given to the sandbox. The server is asked whose the token is and
 *  which repositories it reaches. With Forgejo, an administrator's token as well lists its users below (0.83.0). */
function GitServerSection({ s }: { s: S }) {
  const [state, setState] = useState<GitState | null>(null);
  const [checking, setChecking] = useState(false);
  const [saves, setSaves] = useState(0);              // a new admin token: the users are asked for again
  const look = useCallback(async (check: boolean) => {
    setChecking(check);
    try {
      setState(await api<GitState>(`/hub/api/git${check ? "?check=true" : ""}`));
    } catch {
      setState(null);
    } finally {
      setChecking(false);
    }
  }, []);
  useEffect(() => { look(false); }, [look]);
  const c = state?.check;
  const name = state?.server === "forgejo" ? "Forgejo" : "GitHub";
  const reach = (c?.repos ?? []).length ? `reaching ${c!.repos!.join(", ")}${c!.more ? " and more" : ""}`
    : "reaching no repository yet";
  return (<>
    <SectionForm s={s} section="git" title="Git server" onSaved={() => { setSaves((n) => n + 1); look(true); }}
      intro={<>With a token the assistant clones repositories from your git server - private ones too - works on
        them with git in the sandbox, pushes a branch of its own and opens a pull request for you to merge. It never
        pushes to a repository's default branch, and asks before it pushes, showing the commits and the files. The
        token stays on the Hub: code in the sandbox never sees it.</>}
      fields={[
        { key: "server", label: "Server", type: "select", options: [{ value: "github", label: "GitHub" },
          { value: "forgejo", label: "Forgejo (your own)" }] },
        { key: "url", label: "Forgejo's address", type: "text",
          help: <>Only for Forgejo: as the Hub's VM reaches it, e.g. https://git.example.com or
            http://192.168.1.50:3000.</> },
        { key: "token", label: "Token", type: "password",
          help: <>GitHub: a fine-grained token (Settings, Developer settings, Personal access tokens) with only the
            repositories it may work on, and Contents and Pull requests: Read and write. Forgejo: Settings,
            Applications, Generate new token - Specific repositories, and the permissions repository: Read and write
            and user: Read.</> },
        { key: "admin_token", label: "Forgejo admin token (optional)", type: "password",
          help: <>Only for Users on Forgejo below, where you add people and block a login: an administrator's token
            with admin: Read and write. The assistant never gets it.</> },
      ]}>
      {state && <div className="stack sign-ins">
        <small className={(c && !c.ok) || state.problem ? "warn-text" : "muted"}>
          {state.problem ? state.problem
            : !state.ready ? "Not set up yet - the assistant has no git tools."
              : checking ? `Asking ${name}...`
                : c ? (c.ok ? `${name} takes it: ${c.login ? `${c.login}'s ` : ""}${c.kind === "fine-grained"
                  ? "fine-grained " : ""}token, ${reach}.` : c.error)
                  : <>Saved. <button type="button" className="link-btn" onClick={() => look(true)}>Check it</button></>}
        </small>
        {state.plain_http && <small className="warn-text">The address is http://, so the token goes over your network
          unencrypted. Fine on a LAN you trust; https:// (through Nginx Proxy Manager, say) is better.</small>}
        {c?.ok && c.kind === "classic" && <small className="warn-text">A classic token reaches every repository you
          can reach. A fine-grained token limited to the repositories the assistant may work on is safer.</small>}
      </div>}
    </SectionForm>
    {state?.server === "forgejo" && state.admin && <ForgejoUsers key={saves} url={String(s.data?.settings.git?.url ?? "")} />}
  </>);
}

interface GitUser { login: string; full_name: string; email: string; admin: boolean; blocked: boolean; active: boolean;
  last_login: string; created: string }

/** Forgejo's 1970 for "never" (a zero time) shows as no time at all. */
const forgejoWhen = (iso: string) => (iso && Date.parse(iso) > Date.UTC(2000, 0, 1) ? iso : "");

/** Users on the owner's Forgejo (0.83.0), with the admin token: add a person with a password made by the Hub (shown
 *  once, changed at the first login), block a login or allow it again. Administrators, and deleting a user with
 *  what they own, are left to Forgejo's own Site Administration. */
function ForgejoUsers({ url }: { url: string }) {
  const { toast } = useApp();
  const [users, setUsers] = useState<GitUser[] | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const load = useCallback(async () => {
    try {
      setUsers((await api<{ users: GitUser[] }>("/hub/api/git/users")).users);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  const login = async (u: GitUser, blocked: boolean) => {
    try {
      await api(`/hub/api/git/users/${encodeURIComponent(u.login)}`, { method: "PATCH", body: { blocked } });
      toast(blocked ? `${u.login} cannot log in to Forgejo now` : `${u.login} can log in to Forgejo again`, "run");
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <section className="stack" style={{ marginBottom: 28 }}>
      <div className="row"><h3 style={{ margin: 0 }} className="grow">Users on Forgejo</h3>
        <button className="btn quiet small" onClick={load} aria-label="Ask Forgejo again"><RefreshCw size={14} /></button>
        <button className="btn small" onClick={() => setAdding(true)}><Plus size={14} /> Add a user</button></div>
      <p className="muted" style={{ margin: 0, maxWidth: "62ch" }}>The accounts on {url ? hostOf(url) || url : "your Forgejo"},
        with the admin token. Blocking stops their login and their tokens; their repositories stay. Administrators, and
        deleting a user with what they own, are done on Forgejo's own Site Administration page.</p>
      {error ? <small className="warn-text">{error}</small> : (
        <div className="list">
          {users === null ? <Empty>Loading</Empty> : users.length === 0 ? <Empty>No users.</Empty> : users.map((u) => (
            <div className="list-row" key={u.login} style={{ flexWrap: "wrap" }}>
              <span className="grow" style={{ minWidth: 180 }}><b className="mono">{u.login}</b>
                {u.full_name && <> {u.full_name}</>}
                {u.admin && <> <span className="tag">admin</span></>}
                {u.blocked && <> <span className="tag fault">blocked</span></>}
                {!u.active && <> <span className="tag">not activated</span></>}
                <div className="meta">{u.email}{u.email ? ", " : ""}{forgejoWhen(u.last_login)
                  ? `last logged in ${ago(u.last_login)}` : "not logged in yet"}</div></span>
              {u.admin ? null : u.blocked
                ? <button className="btn quiet small" onClick={() => login(u, false)}>Allow login</button>
                : <ConfirmButton onConfirm={() => login(u, true)} confirmText="Block their login?">Block</ConfirmButton>}
            </div>
          ))}
        </div>)}
      {adding && <AddForgejoUser url={url} onClose={() => setAdding(false)} onAdded={load} />}
    </section>
  );
}

function AddForgejoUser({ url, onClose, onAdded }: { url: string; onClose: () => void; onAdded: () => void }) {
  const { toast } = useApp();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<{ login: string; password: string } | null>(null);
  const add = async () => {
    setBusy(true);
    try {
      const r = await api<{ user: GitUser; password: string }>("/hub/api/git/users",
        { body: { username: username.trim(), email: email.trim(), full_name: name } });
      setMade({ login: r.user.login || username.trim(), password: r.password });
      onAdded();
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setBusy(false);
    }
  };
  const copy = async (text: string) => toast((await copyText(text)) ? "Copied" : "Copying failed", "run");
  return (
    <Modal title="Add a user to Forgejo" onClose={onClose} footer={made
      ? <button className="btn primary" onClick={onClose}>Done</button>
      : <><button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn primary" disabled={busy || !username.trim() || !email.trim()} onClick={add}>Add</button></>}>
      {made ? (
        <>
          <p style={{ margin: 0 }}>The password for <b>{made.login}</b> is shown only now.</p>
          <div className="code-line">{made.password}</div>
          <div className="row wrap">
            <button className="btn small" onClick={() => copy(made.password)}><Copy size={14} /> Copy the password</button>
          </div>
          <p className="small muted" style={{ margin: 0 }}>They log in at {url || "your Forgejo"} with the user name
            and this password, and Forgejo has them choose their own before anything else. Forgejo sent them no
            mail, so pass it on yourself.</p>
        </>
      ) : (
        <>
          <label className="field"><span>User name</span><input className="input mono" autoFocus value={username}
            autoCapitalize="off" autoComplete="off" onChange={(e) => setUsername(e.target.value)} placeholder="anna" />
            <small>Up to 40 letters, digits, - _ and ., with a letter or digit first and last. It is part of
            their repositories' addresses.</small></label>
          <label className="field"><span>E-mail</span><input className="input" type="email" value={email}
            autoComplete="off" onChange={(e) => setEmail(e.target.value)} placeholder="anna@example.com" />
            <small>Forgejo needs one; nothing is sent to it now.</small></label>
          <label className="field"><span>Full name (optional)</span><input className="input" value={name}
            autoComplete="off" onChange={(e) => setName(e.target.value)} placeholder="Anna Hansen" /></label>
          <p className="small muted" style={{ margin: 0 }}>The Hub makes a password for them, shown once; Forgejo has
            them change it at the first login.</p>
        </>
      )}
    </Modal>
  );
}

/** What "always" answers allow while the assistant asks before it goes online: web search, sites, code. */
function InternetAllowed({ asking }: { asking: boolean }) {
  const { toast } = useApp();
  const [perms, setPerms] = useState<{ tool: string; created_at: string }[] | null>(null);
  const load = useCallback(async () => {
    try {
      const all = await api<{ tool: string; created_at: string }[]>("/hub/api/tool-permissions");
      setPerms(all.filter((p) => p.tool.startsWith("internet:")));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load, asking]);
  if (!perms || (!asking && !perms.length)) return null;
  const label = (key: string) => key === "internet:search" ? "Web search" : key === "internet:code" ? "Internet for code"
    : key.replace(/^internet:site:/, "");
  const forget = async (tool: string) => {
    try {
      await api(`/hub/api/tool-permissions/${encodeURIComponent(tool)}`, { method: "DELETE" });
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <section className="stack" style={{ marginTop: -12, marginBottom: 28 }}>
      <h3 style={{ margin: 0 }}>Always allowed online</h3>
      <div className="list">
        {perms.length === 0 ? <Empty>Nothing yet. When the assistant asks and you choose Always, it appears here.</Empty>
          : perms.map((p) => (
            <div className="list-row" key={p.tool}><span className="grow">{label(p.tool)}
              {p.tool.startsWith("internet:site:") && <span className="muted small"> (site)</span>}</span>
              <span className="meta">{ago(p.created_at)}</span>
              <button className="btn quiet small" onClick={() => forget(p.tool)}>Ask again</button></div>
          ))}
      </div>
      {!asking && <p className="muted small" style={{ margin: 0 }}>Internet is allowed now, so these are not used.</p>}
    </section>
  );
}

// ------------------------------------------------------------ skills

// ------------------------------------------------------------ memory

function MemoryTab() {
  const { toast } = useApp();
  const [files, setFiles] = useState<MemoryFile[] | null>(null);
  const [edit, setEdit] = useState<{ path: string; content: string; isNew?: boolean } | null>(null);
  const load = useCallback(async () => {
    try {
      setFiles(await api<MemoryFile[]>("/hub/api/memory"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const open = async (path: string) => {
    try {
      const r = await api<{ content: string }>("/hub/api/memory/file", { query: { path } });
      setEdit({ path, content: r.content });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const save = async () => {
    if (!edit) return;
    try {
      await api("/hub/api/memory/file", { method: "PUT", body: { path: edit.path, content: edit.content } });
      setEdit(null);
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const del = async (path: string) => {
    try {
      await api("/hub/api/memory/file", { method: "DELETE", query: { path } });
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <div>
      <p className="lead">What the assistant remembers across chats: short Markdown files it writes when you tell it
        something worth keeping. You can read, correct and delete them here. A project has its own memory as well.</p>
      <div className="row" style={{ marginBottom: 10 }}>
        <button className="btn" onClick={() => setEdit({ path: "/memories/", content: "", isNew: true })}><Plus size={15} /> New file</button></div>
      <div className="list">
        {files === null ? <Empty>Loading</Empty> : files.length === 0 ? <Empty>Nothing remembered yet.</Empty> : files.map((f) => (
          <div className="list-row" key={f.path}>
            <div className="grow"><b className="mono">{f.path}</b><div className="meta">{f.title}, {bytes(f.size)}</div></div>
            <button className="btn quiet small" onClick={() => open(f.path)}>Open</button>
            <ConfirmButton onConfirm={() => del(f.path)} confirmText="Forget it?">Delete</ConfirmButton>
          </div>
        ))}
      </div>
      {edit && <Modal title={edit.isNew ? "New memory file" : edit.path} onClose={() => setEdit(null)} wide footer={<>
        <button className="btn" onClick={() => setEdit(null)}>Cancel</button><button className="btn primary" onClick={save}>Save</button></>}>
        {edit.isNew && <label className="field"><span>Path</span><input className="input mono" value={edit.path}
          onChange={(e) => setEdit({ ...edit, path: e.target.value })} /><small>Under /memories/, ending in .md.</small></label>}
        <textarea className="textarea" rows={16} value={edit.content} onChange={(e) => setEdit({ ...edit, content: e.target.value })} />
      </Modal>}
    </div>
  );
}

// ------------------------------------------------------------ MCP

const NEW_SERVER: McpServerConfig = { name: "", transport: "http", url: "", headers: {}, command: "", env: {}, enabled: true, trusted: false };

function McpTab({ s }: { s: S }) {
  const { toast } = useApp();
  const [status, setStatus] = useState<McpStatus[]>([]);
  const [perms, setPerms] = useState<{ tool: string; created_at: string }[]>([]);
  const [edit, setEdit] = useState<{ cfg: McpServerConfig; index: number } | null>(null);
  const [adding, setAdding] = useState<{ title: string; items: McpFound[]; paste?: boolean } | null>(null);
  const [catalog, setCatalog] = useState<McpCatalogEntry[]>([]);
  const [reloading, setReloading] = useState(false);
  const servers = (s.data?.settings.mcp?.servers ?? []) as McpServerConfig[];
  const load = useCallback(async () => {
    try {
      setStatus(await api<McpStatus[]>("/hub/api/mcp"));
      setPerms((await api<{ tool: string; created_at: string }[]>("/hub/api/tool-permissions"))
        .filter((p) => !p.tool.startsWith("internet:")));         // those are listed under Assistant -> Web
      setCatalog(await api<McpCatalogEntry[]>("/hub/api/mcp/catalog"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  useInterval(load, status.some((x) => x.status === "starting") ? 2000 : 15000);

  const write = async (list: McpServerConfig[]) => {
    if (await s.save("mcp", { servers: list })) {
      setReloading(true);
      try {
        setStatus(await api<McpStatus[]>("/hub/api/mcp/reload", { method: "POST" }));
      } catch (e) {
        toast((e as Error).message, "fault");
      } finally {
        setReloading(false);
      }
      load();
    }
  };
  const forget = async (tool: string) => {
    try {
      await api(`/hub/api/tool-permissions/${encodeURIComponent(tool)}`, { method: "DELETE" });
      load();
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <div>
      <p className="lead">MCP servers give the assistant more tools. An HTTP server is reached at its URL; a command server
        runs inside the sandbox (no LAN access), for example <span className="mono">npx -y @modelcontextprotocol/server-memory</span>.
        Their tools ask before they run, unless you trust the server. A tool may take files from the chat's folder (the
        Hub sends them along). You can let the independent review use a trusted server's tools that only look - a build
        on another PC, say. The assistant looks a server's tools up when it needs them, so many servers or tools do not
        take room in every request.</p>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <button className="btn primary" onClick={() => setEdit({ cfg: { ...NEW_SERVER }, index: -1 })}><Plus size={15} /> Add a server</button>
        <button className="btn" onClick={() => setAdding({ title: "Paste a server's configuration", items: [], paste: true })}>
          <ClipboardPaste size={14} /> Paste a configuration</button>
        <button className="btn" disabled={reloading} onClick={async () => { setReloading(true); try { setStatus(await api("/hub/api/mcp/reload", { method: "POST" })); } catch (e) { toast((e as Error).message, "fault"); } finally { setReloading(false); } }}>
          <RefreshCw size={14} /> {reloading ? "Connecting" : "Reconnect all"}</button>
      </div>
      <div className="list" style={{ marginBottom: 24 }}>
        {servers.length === 0 ? <Empty>No MCP servers.</Empty> : servers.map((cfg, i) => {
          const st = status.find((x) => x.name === cfg.name);
          return (
            <div className="list-row" key={cfg.name + i} style={{ alignItems: "flex-start" }}>
              <Lamp state={!cfg.enabled ? "off" : st?.status === "ready" ? "run" : st?.status === "error" ? "fault" : "wait"} />
              <div className="grow">
                <b>{cfg.name}</b> <span className="tag">{cfg.transport === "stdio" ? "command" : "HTTP"}</span>
                {cfg.trusted && <span className="tag">trusted</span>}
                <div className="meta mono ellipsis">{cfg.transport === "stdio" ? cfg.command : cfg.url}</div>
                {st?.error && <div className="meta" style={{ color: "var(--fault)" }}>{st.error}</div>}
                {st && st.tools.length > 0 && <div className="meta">{st.tools.length} tools: {st.tools.map((t) =>
                  t.name + (t.only_looks ? " (only looks)" : "") + (t.files?.length ? " (gets files)" : "")).join(", ")}</div>}
                {st && cfg.trusted && cfg.review && <div className="meta">{st.tools.some((t) => t.only_looks)
                  ? "The independent review may use the tools that only look."
                  : "None of its tools says it only looks, so the review gets none of them."}</div>}
              </div>
              <Switch checked={cfg.enabled} label={`${cfg.name} enabled`} onChange={(v) => write(servers.map((x, j) => (j === i ? { ...x, enabled: v } : x)))} />
              <button className="btn quiet small" onClick={() => setEdit({ cfg: { ...cfg }, index: i })}>Edit</button>
            </div>
          );
        })}
      </div>
      {catalog.length > 0 && <>
        <h3>Suggested servers</h3>
        <p className="muted">Hosted by others and free to use; each answered the Hub when last checked
          ({catalog[0].checked}). What the assistant looks up there goes to them.</p>
        <div className="list" style={{ marginBottom: 24 }}>
          {catalog.map((e) => (
            <div className="list-row" key={e.id}>
              <div className="grow">
                <b>{e.name}</b> <a className="meta" href={e.docs} target="_blank" rel="noreferrer">about it</a>
                <div className="meta">{e.about}</div>
              </div>
              {e.added ? <span className="tag">{e.added === e.name ? "added" : `added as ${e.added}`}</span>
                : <button className="btn small" onClick={() => setAdding({ title: `Add ${e.name}`, items: [e.found] })}>
                  <Plus size={13} /> Add</button>}
            </div>
          ))}
        </div>
      </>}
      <h3>Tools you always allow</h3>
      <div className="list">
        {perms.length === 0 ? <Empty>None. When a tool asks and you choose "Always allow this tool", it appears here.</Empty> : perms.map((p) => (
          <div className="list-row" key={p.tool}><span className="grow mono">{p.tool}</span><span className="meta">{ago(p.created_at)}</span>
            <button className="btn quiet small" onClick={() => forget(p.tool)}>Ask again</button></div>
        ))}
      </div>
      {adding && <McpAdd title={adding.title} initial={adding.items} paste={adding.paste} onClose={() => setAdding(null)}
        onAdd={(list) => { write([...servers, ...list]); setAdding(null); }} />}
      {edit && <McpEditor cfg={edit.cfg} existing={edit.index >= 0} onClose={() => setEdit(null)}
        onDelete={() => { write(servers.filter((_, j) => j !== edit.index)); setEdit(null); }}
        onSave={(cfg) => { write(edit.index >= 0 ? servers.map((x, j) => (j === edit.index ? cfg : x)) : [...servers, cfg]); setEdit(null); }} />}
    </div>
  );
}

/** A found server with the user's values where its page left them open (0.86.0). An optional value left empty takes
 *  its header or variable away. */
function filled(f: McpFound, name: string, values: string[]): McpServerConfig {
  const c: McpServerConfig = { ...f.config, name: name.trim(), headers: { ...(f.config.headers ?? {}) },
    env: { ...(f.config.env ?? {}) } };
  f.needs.forEach((n, i) => {
    const v = (values[i] ?? "").trim();
    if (n.where === "url") {
      if (n.placeholder) c.url = (c.url ?? "").split(n.placeholder).join(v);
      return;
    }
    const bag = (n.where === "header" ? c.headers : c.env) as Record<string, string>;
    if (!v) {
      if (n.optional) delete bag[n.key];
      return;
    }
    bag[n.key] = n.placeholder ? (bag[n.key] ?? n.placeholder).split(n.placeholder).join(v) : v;
  });
  return c;
}

/** Servers to add (0.86.0): from the catalog, or read from what a server's page gives - with the values it leaves
 *  open, what will not work here, and the ones set up already left out. */
function McpAdd({ title, initial, paste, onClose, onAdd }: { title: string; initial: McpFound[]; paste?: boolean;
  onClose: () => void; onAdd: (list: McpServerConfig[]) => void }) {
  const { toast } = useApp();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [items, setItems] = useState<McpFound[]>(initial);
  const [picked, setPicked] = useState<boolean[]>(initial.map((f) => !f.problem && !f.same_as));
  const [names, setNames] = useState<string[]>(initial.map((f) => f.config.name));
  const [values, setValues] = useState<string[][]>(initial.map((f) => f.needs.map(() => "")));
  const read = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api<{ servers: McpFound[]; error: string | null }>("/hub/api/mcp/read-config", { body: { text } });
      setItems(r.servers);
      setPicked(r.servers.map((f) => !f.problem && !f.same_as));
      setNames(r.servers.map((f) => f.config.name));
      setValues(r.servers.map((f) => f.needs.map(() => "")));
      setError(r.error ?? "");
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setBusy(false);
    }
  };
  const chosen = items.map((_, i) => i).filter((i) => picked[i] && !items[i].problem);
  const complete = (i: number) => !!names[i]?.trim()
    && items[i].needs.every((n, j) => n.optional || (values[i]?.[j] ?? "").trim());
  const ok = chosen.length > 0 && chosen.every(complete);
  const set = (i: number, j: number, v: string) => setValues(values.map((row, k) => (k === i ? row.map((x, m) => (m === j ? v : x)) : row)));
  return (
    <Modal wide title={title} onClose={onClose} footer={<>
      <span className="grow" />
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={!ok} onClick={() => onAdd(chosen.map((i) => filled(items[i], names[i], values[i] ?? [])))}>
        {chosen.length > 1 ? `Add ${chosen.length} servers` : "Add and connect"}</button></>}>
      {paste && <div className="stack" style={{ gap: 8, marginBottom: 14 }}>
        <p className="muted" style={{ margin: 0 }}>Paste what the server's page gives: the JSON for Claude Desktop, Cursor or
          VS Code (with mcpServers or servers), a <span className="mono">claude mcp add</span> command, its URL, or the npx
          or uvx command that starts it. The Hub only reads it.</p>
        <textarea className="textarea mono" rows={8} value={text} aria-label="Configuration"
          placeholder={'{ "mcpServers": { "docs": { "url": "https://example.com/mcp" } } }'}
          onChange={(e) => setText(e.target.value)} />
        <div><button className="btn" disabled={busy || !text.trim()} onClick={read}>{busy ? "Reading" : "Read it"}</button></div>
        {error && <p style={{ margin: 0, color: "var(--fault)" }}>{error}</p>}
      </div>}
      {items.length > 0 && <div className="list">
        {items.map((f, i) => (
          <div className="list-row" key={i} style={{ alignItems: "flex-start" }}>
            <input type="checkbox" aria-label={`Add ${names[i]}`} checked={!!picked[i] && !f.problem} disabled={!!f.problem}
              style={{ marginTop: 9, accentColor: "var(--act)", width: 16, height: 16 }}
              onChange={(e) => setPicked(picked.map((x, k) => (k === i ? e.target.checked : x)))} />
            <div className="grow stack" style={{ gap: 6, minWidth: 0 }}>
              <div className="row">
                <input className="input" aria-label="Name" value={names[i] ?? ""} style={{ maxWidth: "16rem" }}
                  onChange={(e) => setNames(names.map((x, k) => (k === i ? e.target.value : x)))} />
                <span className="tag">{f.config.transport === "stdio" ? "command" : "HTTP"}</span>
              </div>
              <div className="meta mono ellipsis">{f.config.transport === "stdio" ? f.config.command : f.config.url}</div>
              {f.same_as && <div className="meta">Set up already, as {f.same_as}.</div>}
              {f.problem && <div className="meta" style={{ color: "var(--fault)" }}>{f.problem}</div>}
              {f.notes.map((n, j) => <div className="meta" key={j}>{n}</div>)}
              {f.needs.map((n, j) => (
                <label className="field" key={j} style={{ margin: 0 }}>
                  <span>{n.label}</span>
                  <input className="input mono" type={n.secret ? "password" : "text"} autoComplete="off"
                    value={values[i]?.[j] ?? ""} onChange={(e) => set(i, j, e.target.value)} />
                  <small>{n.optional ? "Optional. " : ""}{n.help ? `${n.help} ` : ""}{n.where === "url" ? "It goes into the URL."
                    : n.where === "header" ? <>Sent as the header <span className="mono">{n.key}</span>.</>
                      : <>Given to the command as <span className="mono">{n.key}</span>.</>}</small>
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>}
      {items.length > 0 && <p className="muted">Its tools ask before they run. Edit a server afterwards to trust it.</p>}
    </Modal>
  );
}

function KeyValues({ value, onChange, keyLabel }: { value: Record<string, string>; onChange: (v: Record<string, string>) => void;
  keyLabel: string }) {
  const rows = Object.entries(value);
  return (
    <div className="stack" style={{ gap: 6 }}>
      {rows.map(([k, v], i) => (
        <div className="row" key={i}>
          <input className="input mono" value={k} placeholder={keyLabel} onChange={(e) => {
            const next = rows.map(([a, b], j) => (j === i ? [e.target.value, b] : [a, b]));
            onChange(Object.fromEntries(next));
          }} />
          <input className="input mono" value={v} placeholder="value" onChange={(e) => onChange({ ...value, [k]: e.target.value })} />
          <button className="icon-btn" aria-label="Remove" onClick={() => { const n = { ...value }; delete n[k]; onChange(n); }}><X size={15} /></button>
        </div>
      ))}
      <div><button className="btn small" onClick={() => onChange({ ...value, "": "" })}><Plus size={13} /> Add</button></div>
    </div>
  );
}

function McpEditor({ cfg, existing, onClose, onSave, onDelete }: { cfg: McpServerConfig; existing: boolean; onClose: () => void;
  onSave: (c: McpServerConfig) => void; onDelete: () => void }) {
  const [c, setC] = useState<McpServerConfig>(cfg);
  const valid = c.name.trim() && (c.transport === "stdio" ? (c.command ?? "").trim() : /^https?:\/\//.test(c.url ?? ""));
  return (
    <Modal title={existing ? `Edit ${cfg.name}` : "Add an MCP server"} onClose={onClose} footer={<>
      {existing && <ConfirmButton onConfirm={onDelete} confirmText="Remove the server?">Remove</ConfirmButton>}
      <span className="grow" />
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={!valid} onClick={() => onSave({ ...c, name: c.name.trim() })}>Save and connect</button></>}>
      <div className="form-grid">
        <label className="field"><span>Name</span><input className="input" value={c.name} onChange={(e) => setC({ ...c, name: e.target.value })} /></label>
        <label className="field"><span>Kind</span><select className="select" value={c.transport} onChange={(e) => setC({ ...c, transport: e.target.value as "http" | "stdio" })}>
          <option value="http">HTTP (a URL)</option><option value="stdio">Command in the sandbox</option></select></label>
      </div>
      {c.transport === "http" ? (
        <>
          <label className="field"><span>URL</span><input className="input mono" value={c.url ?? ""} placeholder="https://example.com/mcp"
            onChange={(e) => setC({ ...c, url: e.target.value })} /></label>
          <div className="field"><span>Headers (an API key, for example)</span>
            <KeyValues value={c.headers ?? {}} keyLabel="Authorization" onChange={(headers) => setC({ ...c, headers })} /></div>
        </>
      ) : (
        <>
          <label className="field"><span>Command</span><input className="input mono" value={c.command ?? ""}
            placeholder="npx -y @modelcontextprotocol/server-memory" onChange={(e) => setC({ ...c, command: e.target.value })} /></label>
          <div className="field"><span>Environment variables</span>
            <KeyValues value={c.env ?? {}} keyLabel="NAME" onChange={(env) => setC({ ...c, env })} /></div>
        </>
      )}
      <SwitchRow checked={!!c.trusted} onChange={(v) => setC({ ...c, trusted: v, review: v && c.review })}
        title="Trust this server">
        Its tools run without asking first.</SwitchRow>
      <SwitchRow checked={!!c.review} disabled={!c.trusted} onChange={(v) => setC({ ...c, review: v })}
        title="The independent review may use it">
        The review that checks the assistant's work before you see it gets this server's tools that only look - a build
        or a test run, say. Only for a trusted server: the review does not stop to ask.</SwitchRow>
    </Modal>
  );
}

// ------------------------------------------------------------ cloud

function CloudTab({ s }: { s: S }) {
  const provider = String(s.data?.settings.cloud?.provider ?? "anthropic");
  return (
    <div>
      <p className="lead">A cloud model can take over a turn the local model cannot finish. It is used only in web chats,
        only in projects where you switch it on (project settings), and never for calls from other apps.</p>
      <SectionForm s={s} section="cloud" fields={[
        { key: "provider", label: "Provider", type: "select", options: [{ value: "anthropic", label: "Anthropic (Claude)" },
          { value: "openai", label: "OpenAI-compatible (DeepSeek, OpenRouter, ...)" }] },
        { key: "model", label: "Model", type: "text", help: provider === "anthropic" ? "For example claude-sonnet-5-5." : "As the provider names it." },
        { key: "api_key", label: "API key", type: "password", help: "Stored on the Hub; shown masked." },
        { key: "base_url", label: "Base URL (OpenAI-compatible only)", type: "text", help: "For example https://api.deepseek.com/v1" },
        { key: "max_tokens", label: "Longest answer (tokens)", type: "number", min: 1000, max: 128000 },
      ]} />
    </div>
  );
}

// ------------------------------------------------------------ system

interface SystemData { version: string; services: Record<string, any>; gpu: { vram_total?: number; vram_used?: number };
  disk: Record<string, { total?: number; used?: number; free?: number }>; lastLoadError: string | null;
  backups: Backups | null }

/** What the updater left word of (0.133.0): the Hub does not see the backups themselves. */
interface Backups { dir: string; same_disk: boolean; count: number; keep_daily: number; problem: string;
  newest: { name: string; kind: string; version: string | null; size: number; at: number } | null }

interface SignIns { sessions: { id: string; created_at: string; last_seen: string | null; agent: string; ip: string; current: boolean }[];
  failed: number; failures: { at: string; username: string; ip: string; away: boolean; agent: string }[] }

/** "Chrome on Windows", "okhttp on Android": what a browser or an app says of itself, shortened. */
function deviceName(ua: string): string {
  const os = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
    : /Windows/.test(ua) ? "Windows" : /Macintosh/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "";
  const app = /Edg\w*\//.test(ua) ? "Edge" : /SamsungBrowser/.test(ua) ? "Samsung Internet" : /OPR\//.test(ua) ? "Opera"
    : /Firefox|FxiOS/.test(ua) ? "Firefox" : /Chrome|CriOS/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari"
      : ua.split(/[\s/]/)[0].slice(0, 30);
  return [app || "Unknown", os].filter(Boolean).join(" on ");
}

/** Where the owner is signed in, and the sign-ins that failed (0.133.1). */
function SignInsSection() {
  const { toast } = useApp();
  const [data, setData] = useState<SignIns | null>(null);
  const [all, setAll] = useState(false);
  const load = useCallback(async () => {
    try {
      setData(await api<SignIns>("/hub/api/auth/sessions"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const signOut = async (id?: string) => {
    try {
      const r = await api<{ signed_out: number }>("/hub/api/auth/sessions", { method: "DELETE", query: { id } });
      toast(`Signed out${id ? "" : ` of ${r.signed_out}`}`, "run");
    } catch (e) {
      toast((e as Error).message, "fault");
    }
    load();
  };
  if (!data) return null;
  const others = data.sessions.filter((s) => !s.current).length;
  return (
    <section style={{ marginTop: 20 }}>
      <h3>Where you are signed in</h3>
      <div className="list" style={{ marginBottom: 10 }}>
        {data.sessions.slice(0, all ? undefined : 8).map((s) => (
          <div className="list-row" key={s.id}><Lamp state={s.current ? "run" : "off"} />
            <span className="grow"><b>{deviceName(s.agent)}</b>
              <div className="meta">{s.current ? "This one" : `Used ${ago(s.last_seen)}`}, signed in {ago(s.created_at)}{s.ip ? ` from ${s.ip}` : ""}</div></span>
            {!s.current && <button className="btn quiet small" onClick={() => signOut(s.id)}>Sign out</button>}</div>
        ))}
        {!all && data.sessions.length > 8 && <div className="list-row"><button className="btn quiet small"
          onClick={() => setAll(true)}>Show {data.sessions.length - 8} more</button></div>}
      </div>
      {others > 1 && <ConfirmButton className="btn small" confirmText={`Sign out of ${others}?`} onConfirm={() => signOut()}>Sign out everywhere else</ConfirmButton>}
      {data.failed === 0 ? <p className="muted small">No sign-in has failed in the last 30 days.</p> : (
        <details className="small" style={{ marginTop: 10 }}>
          <summary>{data.failed === 1 ? "One sign-in" : `${data.failed} sign-ins`} failed in the last 30 days</summary>
          <ul className="plain" style={{ margin: "8px 0 0" }}>
            {data.failures.map((f, i) => <li key={i} className="muted">{ago(f.at)}: {f.username || "a name nobody has"} from {f.ip}
              {f.away ? " (outside the home network)" : ""}, {deviceName(f.agent)}</li>)}
          </ul>
          {data.failed > data.failures.length && <p className="faint">The {data.failures.length} newest are shown.</p>}
        </details>)}
    </section>
  );
}

const HARU: Record<string, string> = { idle: "answering, no conversation", loading: "loading the model",
  ready: "the model is loaded" };
const haruDetail = (h: { state?: string; error?: string; version?: string } | undefined) =>
  `${h?.state === "failed" ? `the last load failed: ${h.error}` : HARU[h?.state ?? ""] ?? h?.state ?? "answering"}${h?.version ? ` (${h.version})` : ""}`;

function BackupsRow({ b }: { b: Backups | null }) {
  const old = !!b?.newest && Date.now() / 1000 - b.newest.at > 3 * 86400;
  const lamp: LampState = !b ? "off" : b.problem ? "fault" : !b.newest || (old && b.keep_daily > 0) ? "act" : "run";
  return (
    <div className="list-row"><Lamp state={lamp} /><span className="grow"><b>Backups</b>
      {!b ? <div className="meta">None known here yet: the next update makes one, and from then on there is one every night.</div> : <>
        {b.problem && <div className="meta">The last one was not made: {b.problem}</div>}
        <div className="meta">{b.newest ? <>The newest is from {ago(b.newest.at)} ({b.newest.kind}, version {b.newest.version ?? "?"},{" "}
          {bytes(b.newest.size)}), {b.count} in all in {b.dir}.</> : <>None in {b.dir}.</>}{" "}
          {b.keep_daily > 0 ? `One is made every night; the last ${b.keep_daily} are kept.` : "None is made at night (HUB_BACKUP_DAILY=0 in .env)."}</div>
        {b.same_disk && <div className="meta">They are on the same disk as the data, so they are lost with it if it fails.
          HUB_BACKUP_DIR in .env puts them on another (docs/INSTALL.md, Backups).</div>}
      </>}</span></div>
  );
}

interface TrashEntry { name: string; kind: "project" | "chat" | "files" | "other"; holds: string[]; files: number;
  bytes: number; goes: number | null }
interface TrashData { entries: TrashEntry[]; bytes: number; days: number;
  last: { at: number; files?: number; bytes?: number; deleted?: number; error?: string } | null }

const TRASH_WORDS = { project: "A deleted project's folder", chat: "A chat's folder from before it moved into a project",
  files: "Pictures and attachments that nothing uses any more", other: "Put there by hand" };

/** data/trash (0.133.0): what the night's tidying and deleted projects put there, and out of it again. */
function Trash() {
  const { toast, refreshNotices } = useApp();
  const [data, setData] = useState<TrashData | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setData(await api<TrashData>("/hub/api/trash"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const act = async (fn: () => Promise<string>) => {
    setBusy(true);
    try {
      toast(await fn(), "run");
    } catch (e) {
      toast((e as Error).message, "fault");
    } finally {
      setBusy(false);
      load();
      refreshNotices();
    }
  };
  const remove = (e?: TrashEntry) => act(async () => {
    await api("/hub/api/trash", { method: "DELETE", query: e ? { name: e.name } : undefined });
    return `Deleted: ${bytes(e ? e.bytes : data?.bytes)} free again`;
  });
  const putBack = (e: TrashEntry) => act(async () => {
    const r = await api<{ files: number }>(`/hub/api/trash/${encodeURIComponent(e.name)}/back`, { method: "POST" });
    return `${r.files} ${r.files === 1 ? "file is" : "files are"} back`;
  });
  if (!data) return null;
  const day = (t: number) => new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  return (
    <section style={{ marginBottom: 20 }}>
      <h3>Trash</h3>
      <p className="muted small" style={{ marginTop: 0, maxWidth: "62ch" }}>Deleted projects come here, and every night the
        pictures and attachments that nothing uses any more: those of a deleted chat, for example. Each thing is deleted for
        good after {data.days} days.</p>
      {data.last?.error && <p className="small"><Lamp state="fault" /> The last night's tidying stopped: {data.last.error}</p>}
      {data.entries.length === 0 ? <div className="faint">Empty.</div> : <>
        <div className="list" style={{ marginBottom: 10 }}>
          {data.entries.map((e) => (
            <div className="list-row wrap" key={e.name}><Lamp state="off" /><span className="grow" style={{ minWidth: 200 }}>
              <b>{e.kind === "other" ? e.name : TRASH_WORDS[e.kind]}</b>
              <div className="meta">{bytes(e.bytes)}, {e.files} {e.files === 1 ? "file" : "files"}
                {e.holds.length > 0 && <>: {e.holds.join(", ")}{e.files > e.holds.length ? " ..." : ""}</>}</div>
              <div className="meta">{e.goes ? `To be deleted for good on ${day(e.goes)}` : "Stays until you delete it"}</div></span>
              {e.kind === "files" && <button className="btn quiet small" disabled={busy} onClick={() => putBack(e)}>Put back</button>}
              <ConfirmButton className="btn quiet small" disabled={busy} confirmText="Delete for good?"
                onConfirm={() => remove(e)}>Delete now</ConfirmButton></div>
          ))}
        </div>
        {data.entries.length > 1 && <ConfirmButton disabled={busy} confirmText={`Delete all of it for good (${bytes(data.bytes)})?`}
          onConfirm={() => remove()}>Empty the trash ({bytes(data.bytes)})</ConfirmButton>}
      </>}
    </section>
  );
}

interface SpeechSample { file: string; model?: string; name?: string; text?: string; seconds?: number; compute?: number;
  factor?: number; capped?: boolean }

/** The last speech self-test's samples: the same sentence and seed with each voice model, what each cost, and a
 * player - to choose the voice models above by ear. */
function SpeechSamples() {
  const [data, setData] = useState<{ at?: string; cpu?: string; threads?: number; samples: SpeechSample[] } | null>(null);
  useEffect(() => {
    api<{ at?: string; cpu?: string; threads?: number; samples: SpeechSample[] }>("/hub/api/sound/samples")
      .then(setData).catch(() => setData({ samples: [] }));
  }, []);
  if (!data) return null;
  return (
    <section className="stack" style={{ marginBottom: 28 }}>
      <h3 style={{ margin: 0 }}>Speech samples</h3>
      {!data.samples.length ? (
        <p className="muted" style={{ margin: 0, maxWidth: "62ch" }}>None yet. The self-test speaks the same sentence with each
          voice model and puts the samples here: on the VM,{" "}
          <code className="mono">sudo bash /opt/slq-hub/update.sh compose exec hub python -m app.cli selftest --speech</code></p>
      ) : (
        <>
          <p className="muted" style={{ margin: 0, maxWidth: "62ch" }}>From the self-test of {data.at}
            {data.threads ? ` (${data.threads} threads${data.cpu ? ` on ${data.cpu}` : ""})` : ""}: “{data.samples[0].text}”, the same
            seed in each. The real-time factor is the seconds of work for one second of speech.</p>
          <div className="list">
            {data.samples.map((s) => (
              <div className="list-row" key={s.file}>
                <span className="grow"><b>{s.name ?? s.model ?? s.file}</b>
                  <div className="meta">{s.seconds != null && s.compute != null
                    ? `${s.seconds.toFixed(1)} s of speech in ${s.compute.toFixed(1)} s, real-time factor ${s.factor?.toFixed(2)}` : s.file}
                    {s.capped ? " - it did not stop by itself, so the end is probably noise" : ""}</div>
                  <audio controls preload="none" src={`/hub/api/sound/samples/${encodeURIComponent(s.file)}`}
                    style={{ width: "100%", maxWidth: 420, marginTop: 6 }} />
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

/** The speech service's /health in a line: its CPU threads (and CPU), the voice models in memory, whether it is
 * speaking. */
function speechDetail(h?: { threads?: number; cpu?: string; loaded?: string[]; busy?: boolean }): string {
  if (!h) return "answering";
  const loaded = h.loaded?.length ? `loaded: ${h.loaded.join(", ")}` : "no voice model loaded";
  return `${h.threads ?? "?"} CPU threads${h.cpu ? ` on ${h.cpu}` : ""}, ${loaded}${h.busy ? ", speaking" : ""}`;
}

/** A log in a box that opens at its end - the newest lines are what one looks for. */
function LogText({ text }: { text: string }) {
  const ref = useRef<HTMLPreElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [text]);
  return <pre ref={ref} className="code-line" style={{ maxHeight: "65vh", whiteSpace: "pre-wrap" }}>{text || "(empty)"}</pre>;
}

function SystemTab() {
  const { toast, theme, setTheme, auth, refreshAuth } = useApp();
  const [sys, setSys] = useState<SystemData | null>(null);
  const [log, setLog] = useState<{ title: string; text: string; download?: string } | null>(null);
  const [pw, setPw] = useState({ current: "", next: "" });
  const load = useCallback(async () => {
    try {
      setSys(await api<SystemData>("/hub/api/system"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  useInterval(load, 10000);
  const showLog = async (name: string) => {
    try {
      const r = await api<{ text: string }>(`/hub/api/system/logs/${name}`, { query: { tail: 400 } });
      setLog({ title: `Log: ${name}`, text: r.text });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  // ComfyUI's (0.77.0): the file its container writes, so it can be read while ComfyUI does not answer
  const showComfyLog = async () => {
    try {
      const r = await api<{ text: string; exists: boolean }>("/hub/api/system/comfyui-log", { query: { tail: 400 } });
      setLog({ title: "Log: ComfyUI", text: r.text, download: r.exists ? "/hub/api/system/comfyui-log?download=1" : undefined });
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const changePw = async () => {
    try {
      await api("/hub/api/auth/password", { body: { current: pw.current, new: pw.next } });
      setPw({ current: "", next: "" });
      toast("Password changed", "run");
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  const signOut = async () => {
    await api("/hub/api/auth/logout", { method: "POST" }).catch(() => undefined);
    refreshAuth();
  };
  const procs = useMemo(() => Object.keys((sys?.services.llm?.processes ?? {}) as Record<string, unknown>), [sys]);
  const svc = (name: string, ok: boolean | undefined, detail: string) => (
    <div className="list-row" key={name}><Lamp state={ok ? "run" : ok === false ? "fault" : "off"} />
      <span className="grow"><b>{name}</b><div className="meta">{detail}</div></span></div>
  );
  const gpu = sys?.gpu ?? {};
  return (
    <div>
      <h3 style={{ marginTop: 0 }}>Services</h3>
      {!sys ? <div className="faint">Loading</div> : (
        <div className="list" style={{ marginBottom: 20 }}>
          {svc("Model server", !sys.services.llm?.error, sys.services.llm?.error ?? `${procs.length} process${procs.length === 1 ? "" : "es"}: ${procs.join(", ") || "none"}`)}
          {svc("ComfyUI", !sys.services.comfyui?.error, sys.services.comfyui?.error ?? `torch ${sys.services.comfyui?.system?.pytorch_version ?? "?"}`)}
          {svc("Speech (CPU)", sys.services.speech?.ok, sys.services.speech?.ok ? speechDetail(sys.services.speech.health) : sys.services.speech?.error ?? `HTTP ${sys.services.speech?.status}`)}
          {svc("Talk with Haru", sys.services.dialogue?.ok && sys.services.dialogue.health?.state !== "failed",
            sys.services.dialogue?.ok ? haruDetail(sys.services.dialogue.health) : sys.services.dialogue?.error ?? "not answering")}
          {svc("LoRA training", sys.services.trainer?.ok || undefined, sys.services.trainer?.ok ? (sys.services.trainer.health?.busy ? "training" : "answering")
            : "not running - only needed to train LoRAs (COMPOSE_PROFILES=training in .env)")}
          {svc("Web search (SearXNG)", sys.services.searxng?.ok, sys.services.searxng?.ok ? "answering" : sys.services.searxng?.error ?? `HTTP ${sys.services.searxng?.status}`)}
          {svc("Sandbox", sys.services.sandbox?.ok, sys.services.sandbox?.ok ? "answering" : sys.services.sandbox?.error ?? `HTTP ${sys.services.sandbox?.status}`)}
          <div className="list-row"><Lamp state="off" /><span className="grow"><b>GPU memory</b>
            <div className="meta">{gpu.vram_total ? `${bytes(gpu.vram_used)} of ${bytes(gpu.vram_total)} in use` : "not reported"}</div>
            {gpu.vram_total ? <div className="bar" style={{ marginTop: 6, maxWidth: 360 }}><span style={{ width: `${((gpu.vram_used ?? 0) / gpu.vram_total) * 100}%` }} /></div> : null}</span></div>
          {Object.entries(sys.disk).map(([k, d]) => (
            <div className="list-row" key={k}><Lamp state={d.free && d.total && d.free / d.total < 0.08 ? "fault" : "off"} />
              <span className="grow"><b>Disk ({k})</b><div className="meta">{bytes(d.free)} free of {bytes(d.total)}</div></span></div>
          ))}
          <BackupsRow b={sys.backups} />
          {sys.lastLoadError && <div className="list-row"><Lamp state="fault" /><span className="grow"><b>Last load error</b><div className="meta">{sys.lastLoadError}</div></span></div>}
        </div>
      )}
      <Trash />
      <h3>Logs</h3>
      <div className="row wrap" style={{ marginBottom: 20 }}>
        {(procs.length ? procs : ["main"]).map((p) => <button key={p} className="btn small" onClick={() => showLog(p)}>{p}</button>)}
        <button className="btn small" onClick={showComfyLog}>ComfyUI</button>
      </div>
      <h3>Look</h3>
      <div className="row" style={{ marginBottom: 20 }}>
        <select className="select" style={{ maxWidth: 260 }} value={theme} onChange={(e) => setTheme(e.target.value as Theme)} aria-label="Colour theme">
          <option value="auto">Follow the device</option><option value="light">Light</option><option value="dark">Dark</option>
        </select>
      </div>
      <h3>Account</h3>
      <div className="form-grid" style={{ maxWidth: "40rem" }}>
        <label className="field"><span>Current password</span><input className="input" type="password" autoComplete="current-password"
          value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></label>
        <label className="field"><span>New password</span><input className="input" type="password" autoComplete="new-password"
          value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /><small>At least 10 characters.</small></label>
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <button className="btn" disabled={!pw.current || pw.next.length < 10} onClick={changePw}>Change password</button>
        <button className="btn quiet" onClick={signOut}>Sign out {auth?.user?.username}</button>
      </div>
      <SignInsSection />
      <p className="faint small" style={{ marginTop: 24 }}>SLQ Hub {sys?.version ?? auth?.version}</p>
      {log && <Modal title={log.title} onClose={() => setLog(null)} wide footer={log.download ? <>
        <span className="faint small grow">The last 400 lines. Download has all of it, to send when something failed.</span>
        <a className="btn small" href={log.download} download><Download size={14} /> Download</a></> : undefined}>
        <LogText text={log.text} />
      </Modal>}
    </div>
  );
}

