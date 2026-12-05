// Movies (0.72.0): short films made shot by shot. A series keeps its look, its cast and its sets; an episode goes
// from what happens to a storyboard, keyframes, clips and a preview - each stage stops for you (approve, choose,
// keep) and goes on from there whenever you come back. The Hub sets each shot's LoRAs.
// 0.73.0: the sound - each character's voice, the lines spoken, an effect for each shot, the series' theme - and the
// cut: the film with the lines at their times, the theme under them, speech bubbles and an end card.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Check, ChevronLeft, CircleStop, Clapperboard, Download, Menu, Mic, Plus,
  Scissors, Trash2, Upload, UserRound, Volume2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { andList, characterFile, jobText, linesToText, movieFile, queuedFor, STAGE_LABEL, talkText, textToLines,
  unvoiced, voicesFirstFor, type CastMember, type Line,
  type CharacterItem,
  type CharacterList, type CutSettings, type Episode, type MovieJob, type MovieOptions, type MovieSet, type MovieStyle,
  type Series, type SeriesItem, type Shot, type Variant } from "../lib/movies";
import { linkProps, navigate } from "../lib/router";
import { useApp } from "../state";
import { ConfirmButton, Empty, Lamp, ProduceButton, Tabs } from "../components/ui";
import { Draft, NumberDraft, PlayButton } from "../components/fields";

type Act = (call: () => Promise<unknown>, done?: string) => Promise<unknown>;
type Overview = { series: SeriesItem[]; options: MovieOptions };

/** Movies' two lists (0.111.0): the series, and the characters any series can have. */
export function MoviesTabs({ current }: { current: "series" | "characters" }) {
  return (
    <div className="tabs" role="tablist">
      <a className="tab" role="tab" aria-selected={current === "series"} {...linkProps("/movies")}>Series</a>
      <a className="tab" role="tab" aria-selected={current === "characters"} {...linkProps("/movies/characters")}>Characters</a>
    </div>
  );
}

export function MoviesView({ id, episode }: { id?: string; episode?: string }) {
  const { setSidebarOpen, toast } = useApp();
  const [overview, setOverview] = useState<Overview | null>(null);
  const [series, setSeries] = useState<Series | null>(null);
  const [gone, setGone] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      setOverview(await api<Overview>("/hub/api/movies"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  const loadSeries = useCallback(async () => {
    if (!id) return;
    try {
      setSeries(await api<Series>(`/hub/api/movies/${id}`));
      setGone(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setGone(true);
      else toast((e as Error).message, "fault");
    }
  }, [id, toast]);
  useEffect(() => {
    loadOverview();
  }, [loadOverview, id]);
  useEffect(() => {
    setSeries(null);
    loadSeries();
  }, [loadSeries]);
  const working = !!series && Object.keys(series.jobs).length > 0;
  useEffect(() => {                                // while something is made: what it does, every two seconds
    if (!working) return;
    const t = window.setInterval(loadSeries, 2000);
    return () => window.clearInterval(t);
  }, [working, loadSeries]);

  const act: Act = useCallback(async (call, done) => {
    try {
      const r = await call();
      if (r && typeof r === "object" && "episodes" in r) setSeries(r as Series);
      if (done) toast(done, "run");
      return r;
    } catch (e) {
      toast((e as Error).message, "fault");
      return null;
    }
  }, [toast]);

  const ep = series && episode ? series.episodes.find((e) => e.id === episode) : undefined;
  const title = !id ? "Movies" : ep ? ep.title : series?.name ?? "Movies";
  return (
    <div className="main">
      <div className="topbar">
        <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label="Open the menu"><Menu size={18} /></button>
        {id && <a className="icon-btn" {...linkProps(episode ? `/movies/${id}` : "/movies")}
          aria-label={episode ? "Back to the series" : "Back to Movies"}><ChevronLeft size={18} /></a>}
        <h1 className="grow ellipsis">{title}</h1>
      </div>
      <div className="scroll"><div className="page stack mv">
        {!id ? (overview ? <SeriesList overview={overview} /> : <div className="faint">Loading</div>)
          : gone ? <Empty>There is no such series.</Empty>
          : !series || !overview ? <div className="faint">Loading</div>
          : episode ? <EpisodePage key={episode} series={series} eid={episode} act={act} />
          : <SeriesPage series={series} options={overview.options} act={act} />}
      </div></div>
    </div>
  );
}

// ---------------------------------------------------------------- small parts

/** Pictures to choose from; the chosen one is marked. 0.126.0: in the series' format - landscape, portrait or
 *  square, as the video (Søren: "den skal vise dem som landscape, portrait eller square"), each whole. */
function Pictures({ sid, variants, chosen, format, onPick }: { sid: string; variants: Variant[]; chosen: string;
  format: string; onPick: (file: string) => void }) {
  return (
    <div className={`mv-pics fmt fmt-${format}`}>
      {variants.map((v) => (
        <button key={v.file} type="button" className={`mv-pic${v.file === chosen ? " chosen" : ""}`}
          onClick={() => v.file !== chosen && onPick(v.file)} aria-pressed={v.file === chosen}
          title={(v.own ? "Your own picture - " : "") + (v.file === chosen ? "chosen" : "choose this one")}>
          <img src={movieFile(sid, v.file)} alt="" loading="lazy" />
          {v.file === chosen && <span className="mv-pic-mark"><Check size={13} /></span>}
          {v.own && <span className="mv-pic-own">Yours</span>}
        </button>
      ))}
    </div>
  );
}

function JobLine({ job, error, onStop, waiting }: { job?: MovieJob; error?: string; onStop?: () => void;
  waiting?: boolean }) {
  if (job) {
    return (
      <div className="mv-job row small">
        <Lamp state={waiting ? "wait" : "run"} size="sm" pulse={!waiting} />
        <span className="grow">{waiting ? `Waiting its turn - now: ${jobText(job)}` : jobText(job)}
          {job.queued.length > 0 ? ` - ${job.queued.length} more waiting` : ""}</span>
        {onStop && !waiting && <button className="btn quiet small" onClick={onStop}><CircleStop size={14} /> Stop</button>}
      </div>
    );
  }
  return error ? <div className="mv-job small warn-text">{error}</div> : null;
}

/** 0.123.0, Søren: "Lav status neden under knappen for den funktion der er igang. (Og gør knappen grå når den er i
 *  gang i den sektion)" - right under a Produce Now button: the job it set going, while it works on this (how far,
 *  Stop) or while this waits its turn in it; else why the button is grey; else how the last one ended. The button is
 *  grey meanwhile: its reason says "Being made now" or "Waiting its turn", and this line says how far. */
function Status({ job, here, waiting, reason, error, onStop }: { job?: MovieJob; here?: boolean; waiting?: boolean;
  reason?: string; error?: string; onStop?: () => void }) {
  if (job && here) return <JobLine job={job} onStop={onStop} />;
  if (job && waiting) return <JobLine job={job} waiting />;
  return <>{reason && <Why reason={reason} />}{error && <div className="mv-job small warn-text">{error}</div>}</>;
}

function StateTag({ state, kept, fresh = "chosen" }: { state: string; kept?: boolean; fresh?: string }) {
  if (state === "stale") return <span className="tag mv-warn">before a change</span>;
  if (state === "fresh") return <span className="tag ok">{kept === false ? "to look at" : kept ? "kept" : fresh}</span>;
  return null;
}

function Stale({ onKeep }: { onKeep: () => void }) {
  return <div className="small warn-text">Made before a change. <button type="button" className="link-btn"
    onClick={onKeep}>Keep as it is</button></div>;
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function family(series: Series, options: MovieOptions): string {
  return options.models.find((m) => m.id === series.style.model)?.family ?? options.default_model.family;
}

// ---------------------------------------------------------------- the list

// 0.115.0: what a new series asks for - its style and its format (both on the Look tab afterwards)
const END_CARD_SECONDS = 2.5          // the end card (END_SECONDS in backend/app/movies/cut.py)
const STYLE_CHOICES = [{ id: "cartoon", label: "Cartoon" }, { id: "photo", label: "Photo-real" }];
const FORMAT_CHOICES = [{ id: "portrait", label: "Portrait 9:16 (reels)" }, { id: "landscape", label: "Landscape 16:9" },
  { id: "square", label: "Square" }];

function SeriesList({ overview }: { overview: Overview }) {
  const { toast } = useApp();
  const [name, setName] = useState("");
  const [style, setStyle] = useState("");
  const [format, setFormat] = useState("");
  const ready = !!name.trim() && !!style && !!format;
  const create = async () => {
    try {
      const s = await api<Series>("/hub/api/movies", { body: { name, style, format } });
      navigate(`/movies/${s.id}`);
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  };
  return (
    <>
      <MoviesTabs current="series" />
      <p className="lead">Short films made shot by shot. A series keeps its look, its cast (each character with
        their LoRA and voice), its sets and its theme. An episode goes from what happens to a storyboard, keyframes,
        clips, its sound and the cut - each stage stops for you: approve the storyboard, choose a keyframe for each
        shot, keep each clip, listen to the lines. Make a character with its own LoRA under Characters.</p>
      <div className="mv-new-series">
        <div className="row mv-new">
          <input className="input grow" placeholder="Name of a new series" value={name} maxLength={60}
            onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ready && create()} />
          <button className="btn primary" disabled={!ready} onClick={create}
            title={ready ? undefined : "Give it a name, and choose its style and format"}><Plus size={15} /> New series</button>
        </div>
        {name.trim() && <>
          <div className="field"><span>Style</span>
            <div className="mv-chips" role="radiogroup" aria-label="Style">
              {STYLE_CHOICES.map((c) => <button key={c.id} type="button" role="radio" aria-checked={style === c.id}
                className={`mv-chip${style === c.id ? " on" : ""}`} onClick={() => setStyle(c.id)}>{c.label}</button>)}
            </div>
            {style && overview.options.styles?.[style] && <small>On every picture and clip: {overview.options.styles[style]}</small>}
          </div>
          <div className="field"><span>Format</span>
            <div className="mv-chips" role="radiogroup" aria-label="Format">
              {FORMAT_CHOICES.map((c) => <button key={c.id} type="button" role="radio" aria-checked={format === c.id}
                className={`mv-chip${format === c.id ? " on" : ""}`} onClick={() => setFormat(c.id)}>{c.label}</button>)}
            </div>
            <small>Both can be changed later on the series' Look tab.</small>
          </div>
        </>}
      </div>
      {!overview.options.models.length && <div className="callout">No picture model is downloaded yet (Settings,
        Models).</div>}
      {overview.series.length === 0 ? <Empty>No series yet.</Empty> : (
        <div className="mv-series-list">
          {overview.series.map((s) => (
            <a key={s.id} className="mv-series-card" {...linkProps(`/movies/${s.id}`)}>
              {s.cover ? <img src={movieFile(s.id, s.cover)} alt="" loading="lazy" />
                : <div className="mv-cover-empty"><Clapperboard size={28} /></div>}
              <div className="mv-series-meta">
                <b className="ellipsis">{s.name}</b>
                <span className="faint small">{s.cast} character{s.cast === 1 ? "" : "s"} · {s.episodes} episode{s.episodes === 1 ? "" : "s"}</span>
                {s.working && <span className="tag ok">working</span>}
              </div>
            </a>
          ))}
        </div>
      )}
    </>
  );
}

// ---------------------------------------------------------------- a series

type SeriesTab = "episodes" | "cast" | "sets" | "look";

function SeriesPage({ series, options, act }: { series: Series; options: MovieOptions; act: Act }) {
  const [tab, setTab] = useState<SeriesTab>(series.cast.length ? "episodes" : "cast");
  const base = `/hub/api/movies/${series.id}`;
  return (
    <>
      <div className="row mv-head">
        <Draft className="input mv-title-input" value={series.name} maxLength={60}
          onSave={(v) => v.trim() && act(() => api(base, { method: "PATCH", body: { name: v } }))} />
        <ConfirmButton className="btn quiet small" confirmText="Delete the series with its pictures and clips?"
          disabled={Object.keys(series.jobs).length > 0}
          onConfirm={async () => {
            if (await act(() => api(base, { method: "DELETE" }))) navigate("/movies");
          }}><Trash2 size={14} /> Delete</ConfirmButton>
      </div>
      <Tabs<SeriesTab> value={tab} onChange={setTab} tabs={[
        { id: "episodes", label: `Episodes (${series.episodes.length})` },
        { id: "cast", label: `Cast (${series.cast.length})` },
        { id: "sets", label: `Sets (${series.sets.length})` },
        { id: "look", label: "Look" },
      ]} />
      {tab === "episodes" && <EpisodesTab series={series} act={act} />}
      {tab === "cast" && <Members series={series} options={options} kind="cast" act={act} />}
      {tab === "sets" && <Members series={series} options={options} kind="sets" act={act} />}
      {tab === "look" && <LookTab series={series} options={options} act={act} />}
    </>
  );
}

function stagesText(e: Episode): string {
  const p = e.progress;
  if (!p.shots) return "No storyboard yet";
  return `${p.shots} shot${p.shots === 1 ? "" : "s"}, ${p.seconds} s · storyboard ${p.approved ? "approved" : "to approve"}`
    + ` · keyframes ${p.keyframes}/${p.shots} · clips ${p.kept}/${p.shots} kept`
    + (p.lines ? ` · lines ${p.spoken}/${p.lines} spoken` : "")
    + (p.final === "fresh" ? " · cut" : p.preview === "fresh" ? " · preview" : "");
}

function EpisodesTab({ series, act }: { series: Series; act: Act }) {
  const [title, setTitle] = useState("");
  const [premise, setPremise] = useState("");
  const add = async () => {
    const r = await act(() => api<Series>(`/hub/api/movies/${series.id}/episodes`, { body: { title, premise } }));
    const id = (r as Series | null)?.new_episode;
    if (id) navigate(`/movies/${series.id}/${id}`);
  };
  return (
    <>
      {series.episodes.length > 0 && (
        <div className="list">
          {series.episodes.map((e) => (
            <a key={e.id} className="list-row mv-ep-row" {...linkProps(`/movies/${series.id}/${e.id}`)}>
              <div className="grow"><b>{e.title}</b><div className="meta">{stagesText(e)}</div></div>
              {Object.keys(series.jobs).some((k) => k.endsWith(`:${e.id}`)) && <span className="tag ok">working</span>}
            </a>
          ))}
        </div>
      )}
      <h3>New episode</h3>
      {!series.cast.length && <div className="callout">Add the cast first (Cast): the storyboard uses their names.</div>}
      <label className="field"><span>Title</span>
        <input className="input" value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className="field"><span>What happens</span>
        <textarea className="textarea" rows={4} value={premise} onChange={(e) => setPremise(e.target.value)}
          placeholder="Far sneaks to the fridge at night for the last slice of cake - and the others have had the same idea." /></label>
      <div className="row"><button className="btn primary" disabled={!premise.trim()} onClick={add}><Plus size={15} /> Add the episode</button></div>
    </>
  );
}

function Members({ series, options, kind, act }: { series: Series; options: MovieOptions; kind: "cast" | "sets";
  act: Act }) {
  const [name, setName] = useState("");
  const [chars, setChars] = useState<CharacterItem[] | null>(null);
  const [pick, setPick] = useState("");
  const items: (CastMember | MovieSet)[] = kind === "cast" ? series.cast : series.sets;
  useEffect(() => {                                 // 0.111.0: the characters this user may put in a series
    if (kind !== "cast") return;
    api<CharacterList>("/hub/api/characters").then((l) => setChars([...l.mine, ...l.others]), () => setChars([]));
  }, [kind]);
  const add = async () => {
    if (await act(() => api(`/hub/api/movies/${series.id}/${kind}`, { body: { name } }))) setName("");
  };
  const inCast = new Set(series.cast.map((c) => c.character).filter(Boolean));
  const free = (chars ?? []).filter((c) => !inCast.has(c.id));
  const addCharacter = async () => {
    if (await act(() => api(`/hub/api/movies/${series.id}/cast`, { body: { character: pick } }))) setPick("");
  };
  return (
    <>
      <p className="small faint">{kind === "cast"
        ? "Each character's sheet - the whole figure, front on - is what its shots are combined from: shots with several characters, and its own until it has a LoRA. A character with a LoRA gets it in every shot of their own."
        : "A picture of each place, empty - made from its words, or one of your own (a photo of the place, a drawing): shots combined from the characters' sheets are made in it."}</p>
      {items.map((it) => <MemberCard key={it.id} series={series} options={options} kind={kind} item={it} act={act} />)}
      {kind === "cast" && (
        <div className="row mv-new">
          <select className="select grow" value={pick} onChange={(e) => setPick(e.target.value)}
            aria-label="A character from Characters">
            <option value="">{chars === null ? "Loading the characters" : free.length ? "A character from Characters"
              : chars.length ? "Every character is in the cast" : "No characters yet - make one under Characters"}</option>
            {free.map((c) => <option key={c.id} value={c.id}>{c.name}{c.mine ? "" : ` (${c.owner_name}'s)`} -
              {" "}{STAGE_LABEL[c.stage].toLowerCase()}</option>)}
          </select>
          <button className="btn" disabled={!pick} onClick={addCharacter}><Plus size={15} /> Add to the cast</button>
          <a className="btn quiet" {...linkProps("/movies/characters")}>Characters</a>
        </div>
      )}
      <div className="row mv-new">
        <input className="input grow" value={name} maxLength={60} onChange={(e) => setName(e.target.value)}
          placeholder={kind === "cast" ? "Or a character of this series only - its name" : "Name of a set (Kitchen, Car ...)"}
          onKeyDown={(e) => e.key === "Enter" && name.trim() && add()} />
        <button className="btn" disabled={!name.trim()} onClick={add}><Plus size={15} /> Add</button>
      </div>
    </>
  );
}

function MemberCard({ series, options, kind, item, act }: { series: Series; options: MovieOptions;
  kind: "cast" | "sets"; item: CastMember | MovieSet; act: Act }) {
  const sid = series.id;
  const key = `${kind}:${item.id}`;
  const base = `/hub/api/movies/${sid}/${kind}/${item.id}`;
  const c = kind === "cast" ? (item as CastMember) : null;
  const chosen = c ? c.sheet : (item as MovieSet).picture;
  const state = c ? c.sheet_state : (item as MovieSet).picture_state;
  const fam = family(series, options);
  const fitting = options.loras.filter((l) => l.base === fam);
  const notes = item.variants[0]?.notes ?? [];
  const linked = !!c?.character;                     // 0.111.0: from Characters - its looks and LoRA follow it
  const info = c?.character_info && !("gone" in c.character_info) ? c.character_info : null;
  const loraName = c?.lora ? options.loras.find((l) => l.id === c.lora)?.name ?? c.lora : "";
  // 0.129.0: a set's picture of one's own (Søren: "Jeg skal også kunne indsætte billeder her. altså et billede pr sæt")
  const input = useRef<HTMLInputElement>(null);
  const [sending, setSending] = useState(false);
  const upload = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setSending(true);
    await act(() => api(`/hub/api/movies/${sid}/sets/${item.id}/picture`, { form }), `${item.name}'s picture is yours now`);
    setSending(false);
  };
  return (
    <div className="mv-member">
      <div className="mv-member-pic">
        {chosen ? <a href={movieFile(sid, chosen)} target="_blank" rel="noreferrer"><img src={movieFile(sid, chosen)} alt={item.name} /></a>
          : <div className="mv-pic-empty">{c ? "No sheet chosen" : "No picture chosen"}</div>}
        {state === "stale" && <Stale onKeep={() => act(() => api(`${base}/pick`, { body: { keep: true } }))} />}
      </div>
      <div className="stack mv-member-fields">
        <div className="row">
          <Draft className="input mv-name" value={item.name} maxLength={60}
            onSave={(v) => v.trim() && act(() => api(base, { method: "PATCH", body: { name: v } }))} />
          <ConfirmButton className="btn quiet small" confirmText={`Remove ${item.name}?`} label={`Remove ${item.name}`}
            onConfirm={() => act(() => api(base, { method: "DELETE" }))}><Trash2 size={14} /></ConfirmButton>
        </div>
        {linked && (
          <div className="row small" style={{ flexWrap: "wrap", gap: 6 }}>
            <span className="tag ok">From Characters</span>
            {info ? <a {...linkProps(`/movies/characters/${c!.character}`)}>{info.name}
              {info.owner_name && !info.mine ? ` (${info.owner_name}'s)` : ""} - {STAGE_LABEL[info.stage].toLowerCase()}</a>
              : <span className="faint">It is no longer in Characters.</span>}
            <button type="button" className="link-btn" title="Keep it in this series as it is now, on its own"
              onClick={() => act(() => api(base, { method: "PATCH", body: { character: "" } }))}>Let go</button>
          </div>
        )}
        <label className="field"><span>{c ? "Looks" : "What it looks like"}</span>
          {linked ? <div className="small">{item.look || "No description"} <span className="faint">- changed in Characters</span></div>
            : <Draft multiline rows={2} value={item.look} maxLength={600}
              placeholder={c ? "tall, short brown hair, glasses, green jumper" : "a small Danish kitchen, white cupboards, a big fridge"}
              onSave={(v) => act(() => api(base, { method: "PATCH", body: { look: v } }))} />}</label>
        {c && (
          <div className="row mv-lora-row">
            {linked ? (
              <div className="field grow"><span>LoRA</span>
                <div className="small">{c.lora ? loraName : "Not trained yet - it comes by itself when it is"}</div></div>
            ) : (
              <label className="field grow"><span>LoRA</span>
                <select className="select" value={c.lora}
                  onChange={(e) => act(() => api(base, { method: "PATCH", body: { lora: e.target.value } }))}>
                  <option value="">None - from the words</option>
                  {fitting.map((l) => <option key={l.id} value={l.id}>{l.name}{l.trigger ? ` (${l.trigger})` : ""}</option>)}
                  {c.lora && !fitting.some((l) => l.id === c.lora) && <option value={c.lora}>
                    {options.loras.find((l) => l.id === c.lora)?.name ?? c.lora} - not for this picture model</option>}
                </select></label>
            )}
            <label className="field mv-strength"><span>Strength</span>
              <NumberDraft value={c.strength} min={0} max={2} step={0.05}
                onSave={(v) => act(() => api(base, { method: "PATCH", body: { strength: v } }))} /></label>
          </div>
        )}
        {c && <VoiceRow series={series} c={c} base={base} act={act} />}
        {notes.map((n) => <div key={n} className="small warn-text">{cap(n)}.</div>)}
        <div className="row mv-member-tools">
          <ProduceButton what={item.variants.length ? "new pictures in place of the ones not chosen"
            : c ? `${c.name}'s sheet` : "the picture of the set"}
            reason={series.jobs[key] ? "Being made now" : ""}
            onClick={() => act(() => api(`${base}/make`, { method: "POST" }))} />
          {!c && <>
            <button type="button" className="btn small" disabled={sending} onClick={() => input.current?.click()}>
              <Upload size={14} /> {sending ? "Reading the picture" : "Use a picture of your own"}</button>
            <input ref={input} type="file" accept="image/*" hidden onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) upload(f);
            }} />
          </>}
        </div>
        <Status job={series.jobs[key]} here error={series.errors[key]}
          onStop={() => act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key } }))} />
        {item.variants.length > 0 && <Pictures sid={sid} variants={item.variants} chosen={chosen}
          format={series.style.format} onPick={(file) => act(() => api(`${base}/pick`, { body: { file } }))} />}
      </div>
    </div>
  );
}

/** 0.120.0: a voice in words, made once into a clip by the series' voice model (VoxCPM2) - for a character or the
 *  narrator. */
function MadeVoice({ series, who, name, words, made, clip, onWords, act, compact }: { series: Series; who: string;
  name: string; words: string; made?: string; clip?: string; onWords: (v: string) => void; act: Act;
  compact?: boolean }) {
  const key = `voice:${who}`;
  const job = series.jobs[key];
  const why = reasonOf([job, "Being made now"], [!words.trim(), `Describe ${name}'s voice first`]);
  return (
    <div className="stack mv-voice">
      <label className="field"><span>{cap(name)}'s voice in words (English)</span>
        <Draft value={words} maxLength={300} onSave={onWords}
          placeholder="Who speaks: gender, age, character - e.g. a young mother, warm and quick" />
        {!compact && <small>{series.audio.speech} makes the voice once from these words; every line is then said in it, in
          the line's own mood. Not right? Produce Now again - the same words give a new voice each time.</small>}</label>
      <div className="row mv-tools">
        <ProduceButton what={made ? `another voice for ${name}, from the words` : `${name}'s voice, from the words`}
          reason={why} onClick={() => act(() => api(`/hub/api/movies/${series.id}/voices/make`, { body: { who } }))} />
        {clip && <PlayButton src={movieFile(series.id, clip)} label={`${name}'s voice`} />}
        <span className="small faint">{made ? (made === words ? "Made from these words" : `Made from: ${made}`)
          : clip ? "A real voice (the clip)" : "No voice made yet"}</span>
      </div>
      <Status job={job} here reason={why} error={series.errors[key]}
        onStop={() => act(() => api(`/hub/api/movies/${series.id}/jobs/cancel`, { body: { key } }))} />
    </div>
  );
}

/** A character's voice: one of the speech model's own, or a clip of a real voice (5-20 s of one person); with a model
 *  that makes voices from words (VoxCPM2, 0.120.0), the words and the voice made from them. */
function VoiceRow({ series, c, base, act, compact }: { series: Series; c: CastMember; base: string; act: Act;
  compact?: boolean }) {
  if (c.character) return <CharacterVoice series={series} c={c} base={base} act={act} compact={compact} />;
  return <OwnVoice series={series} c={c} base={base} act={act} compact={compact} />;
}

/** 0.127.0, Søren: "Definition af stemmen på en karakter skal ligge her ... Mood og stemning osv skal stadig være i
 *  shot". A cast member from Characters speaks in the character's own voice, set on its page - the same in every
 *  series; here it is heard, and the way to its page. */
function CharacterVoice({ series, c, base, act, compact }: { series: Series; c: CastMember; base: string; act: Act;
  compact?: boolean }) {
  const v = c.character_voice ?? { words: "" };
  const audio = series.audio;
  return (
    <div className="stack mv-voice">
      <div className="row mv-tools">
        {v.file && <PlayButton src={characterFile(c.character!, v.file)} label={`${c.name}'s voice`} />}
        <span className="small faint grow">{v.file ? (v.made ? `Made from: ${v.made}` : `A real voice (${v.seconds} s)`)
          : audio.designs ? "No voice yet - its lines wait for one" : `No voice yet - ${audio.speech || "the speech model"}'s own`}</span>
        <a className="btn small" {...linkProps(`/movies/characters/${c.character}`)}>
          <UserRound size={14} /> {v.file ? "Change it" : "Give it a voice"} on {c.name}'s page</a>
      </div>
      {!compact && <small className="faint">{c.name}'s voice is set on its page under Characters - the same in every
        series. How each line is said - its mood - is set in the shot.</small>}
      {audio.speech && audio.expressive && !audio.designs && (
        <label className="field mv-strength"><span>Expression</span>
          <NumberDraft value={c.expressiveness} min={0.25} max={2} step={0.05}
            onSave={(n) => act(() => api(base, { method: "PATCH", body: { expressiveness: n } }))} /></label>)}
    </div>
  );
}

/** A cast member's voice of its own (one not from Characters). */
function OwnVoice({ series, c, base, act, compact }: { series: Series; c: CastMember; base: string; act: Act;
  compact?: boolean }) {
  const audio = series.audio;
  const input = useRef<HTMLInputElement>(null);
  const [sending, setSending] = useState(false);
  const upload = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setSending(true);
    await act(() => api(`${base}/voice`, { form }), `${c.name} speaks with the clip's voice`);
    setSending(false);
  };
  const voices = audio.voices.filter((v) => v.id !== "default");
  const clipButton = (
    <>
      <button type="button" className="btn small" disabled={sending} onClick={() => input.current?.click()}
        title="5-20 seconds of one person speaking: a recording, a voice memo, a video">
        <Upload size={14} /> {sending ? "Reading the clip" : c.voice_clip && !c.voice_made ? "Another clip" : "A real voice"}</button>
      <input ref={input} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        if (f) upload(f);
      }} />
    </>
  );
  if (audio.designs) {
    return (
      <div className="stack">
        <MadeVoice series={series} who={c.id} name={c.name} words={c.voice_words} made={c.voice_made}
          clip={c.voice === "clip" ? c.voice_clip : undefined} act={act} compact={compact}
          onWords={(v) => act(() => api(base, { method: "PATCH", body: { voice_words: v } }))} />
        <div className="row mv-tools"><span className="small faint grow">Or a real person's voice, in the lines' moods:</span>
          {clipButton}</div>
      </div>
    );
  }
  return (
    <div className="row mv-lora-row">
      {audio.speech ? (
        <label className="field grow"><span>Voice</span>
          <select className="select" value={c.voice}
            onChange={(e) => act(() => api(base, { method: "PATCH", body: { voice: e.target.value } }))}>
            <option value="">{audio.speech}'s default</option>
            {voices.map((v) => <option key={v.id} value={v.id}>{cap(v.id)}{v.description ? ` - ${v.description}` : ""}</option>)}
            {c.voice && c.voice !== "clip" && !voices.some((v) => v.id === c.voice) && <option value={c.voice}>
              {cap(c.voice)} - not one of {audio.speech}'s</option>}
            {c.voice_clip && <option value="clip">{c.voice_made ? "The voice made from words" : "A real voice - the clip"} ({c.voice_clip_seconds} s)</option>}
          </select></label>
      ) : <div className="grow small faint">{audio.note ? `${cap(audio.note)}.` : "No speech model is downloaded."}</div>}
      {audio.speech && audio.expressive && (
        <label className="field mv-strength"><span>Expression</span>
          <NumberDraft value={c.expressiveness} min={0.25} max={2} step={0.05}
            onSave={(v) => act(() => api(base, { method: "PATCH", body: { expressiveness: v } }))} /></label>)}
      {c.voice_clip && <PlayButton src={movieFile(series.id, c.voice_clip)} label={`${c.name}'s clip`} />}
      {clipButton}
    </div>
  );
}

/** The narrator's voice: one of the speech model's own, or (VoxCPM2, 0.120.0) a voice made from words. */
function NarratorVoice({ series, act, compact }: { series: Series; act: Act; compact?: boolean }) {
  const st = series.style;
  const save = (change: Partial<MovieStyle>) =>
    act(() => api(`/hub/api/movies/${series.id}`, { method: "PATCH", body: { style: change } }));
  if (series.audio.designs) {
    return <MadeVoice series={series} who="narrator" name="the narrator" words={st.narrator_words} made={st.narrator_made}
      clip={st.narrator_voice === "clip" ? st.narrator_clip : undefined} act={act} compact={compact}
      onWords={(v) => save({ narrator_words: v })} />;
  }
  return (
    <label className="field"><span>The narrator's voice</span>
      <select className="select" value={st.narrator_voice} onChange={(e) => save({ narrator_voice: e.target.value })}>
        <option value="">{series.audio.speech}'s default</option>
        {series.audio.voices.filter((v) => v.id !== "default").map((v) => <option key={v.id} value={v.id}>
          {cap(v.id)}{v.description ? ` - ${v.description}` : ""}</option>)}
        {st.narrator_voice && st.narrator_voice !== "clip" && !series.audio.voices.some((v) => v.id === st.narrator_voice) && (
          <option value={st.narrator_voice}>{cap(st.narrator_voice)} - not one of {series.audio.speech}'s</option>)}
        {st.narrator_clip && <option value="clip">The voice made from words ({st.narrator_clip_seconds} s)</option>}
      </select></label>
  );
}

function LookTab({ series, options, act }: { series: Series; options: MovieOptions; act: Act }) {
  const st = series.style;
  const save = (change: Partial<MovieStyle>) =>
    act(() => api(`/hub/api/movies/${series.id}`, { method: "PATCH", body: { style: change } }));
  const fam = family(series, options);
  const model = options.models.find((m) => m.id === (st.model || options.default_model.id));
  const fitting = options.loras.filter((l) => l.base === fam);
  return (
    <div className="stack">
      <div className="form-grid">
        <label className="field"><span>Picture model</span>
          <select className="select" value={st.model} onChange={(e) => save({ model: e.target.value })}>
            <option value="">Settings' ({options.default_model.name || "none"})</option>
            {options.models.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
          {model && !model.combine && <small className="warn-text">It cannot combine pictures: shots with several
            characters become new pictures from the words.</small>}</label>
        <label className="field"><span>Style LoRA</span>
          <select className="select" value={st.lora} onChange={(e) => save({ lora: e.target.value })}>
            <option value="">None</option>
            {fitting.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            {st.lora && !fitting.some((l) => l.id === st.lora) && <option value={st.lora}>
              {options.loras.find((l) => l.id === st.lora)?.name ?? st.lora} - not for this picture model</option>}
          </select></label>
        <label className="field"><span>Its strength</span>
          <NumberDraft value={st.strength} min={0} max={2} step={0.05} onSave={(v) => save({ strength: v })} /></label>
        <label className="field"><span>Format</span>
          <select className="select" value={st.format} onChange={(e) => save({ format: e.target.value })}>
            <option value="portrait">Portrait 9:16 (reels)</option>
            <option value="landscape">Landscape 16:9</option>
            <option value="square">Square</option>
          </select></label>
        <label className="field"><span>Pictures to choose from</span>
          <select className="select" value={st.variants} onChange={(e) => save({ variants: Number(e.target.value) })}>
            {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}</option>)}
          </select></label>
        <label className="field"><span>Video model</span>
          <select className="select" value={st.video_model} onChange={(e) => save({ video_model: e.target.value })}>
            <option value="">Settings' ({options.default_video || "none downloaded"})</option>
            {options.video_models.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select></label>
        <label className="field"><span>Video quality</span>
          <select className="select" value={st.quality} onChange={(e) => save({ quality: e.target.value })}>
            <option value="fast">Fast</option>
            <option value="full">Full - several times slower</option>
          </select>
          <small>{options.talk_model ? `${options.talk_model} makes the talking shots (lip sync).`
            : "Talking shots (lip sync) need a speech-to-video model: Settings -> Models."}</small></label>
        {/* 0.125.0: the talking shots' own - fast's speed LoRA is not made for speech to video, and the lips suffer */}
        {options.talk_model && <label className="field"><span>Talking shots' quality</span>
          <select className="select" value={st.talk_quality || ""} onChange={(e) => save({ talk_quality: e.target.value })}>
            <option value="">As the video quality ({st.quality === "full" ? "Full" : "Fast"})</option>
            <option value="fast">Fast - 4 steps with a speed LoRA; the lips move less</option>
            <option value="full">Full - 20 steps, many times slower; the lips follow the words better</option>
          </select>
          <small>Only the talking shots: a change makes just their clips out of date.</small></label>}
        <label className="field"><span>Longest episode (seconds)</span>
          <NumberDraft value={st.max_seconds} min={5} max={120} step={1} onSave={(v) => save({ max_seconds: v })} /></label>
        <label className="field"><span>Language of the lines</span>
          <select className="select" value={st.language} onChange={(e) => save({ language: e.target.value })}>
            {options.languages.map((l) => <option key={l} value={l}>{l}</option>)}
            {!options.languages.includes(st.language) && <option value={st.language}>{st.language}</option>}
          </select>
          {series.audio.note && <small className="warn-text">{cap(series.audio.note)}{/[.!?]$/.test(series.audio.note) ? "" : "."}</small>}</label>
        {series.audio.models.length > 0 && (
          <label className="field"><span>Voice model</span>
            <select className="select" value={st.speech_model} onChange={(e) => save({ speech_model: e.target.value })}>
              <option value="">Settings' ({series.audio.default || "none for this language"})</option>
              {series.audio.models.map((m) => <option key={m.id} value={m.id}>{m.name}{m.designs ? " - voices from words, moods" : ""}</option>)}
            </select>
            <small>{series.audio.designs ? `${series.audio.speech} makes each voice from words (Cast; the narrator's below) ` +
              "and says each line in its mood (the shots' Sound)." : "Changing it makes the lines spoken before it \"before a change\"."}</small></label>)}
        {series.audio.speech && !series.audio.designs && <NarratorVoice series={series} act={act} />}
      </div>
      {series.audio.designs && <NarratorVoice series={series} act={act} />}
      <label className="field"><span>Style words - on every picture and clip</span>
        <Draft multiline rows={2} value={st.words} maxLength={600} onSave={(v) => save({ words: v })} /></label>
      <label className="field"><span>Rules for the storyboards</span>
        <Draft multiline rows={4} value={st.rules} maxLength={1500} onSave={(v) => save({ rules: v })} />
        <small>{options.writer ? `${options.writer} writes the storyboards.` : "No chat model is downloaded to write storyboards."}</small></label>
      <p className="small faint">A change here makes the pictures made before it "before a change": make new ones, or keep
        them as they are.</p>
      <ThemeSection series={series} act={act} />
    </div>
  );
}

/** The series' theme: its words and length, the versions made, the chosen one under every episode. */
function ThemeSection({ series, act, bare }: { series: Series; act: Act; bare?: boolean }) {
  const th = series.theme;
  const base = `/hub/api/movies/${series.id}`;
  const save = (theme: Record<string, unknown>) => act(() => api(base, { method: "PATCH", body: { theme } }));
  return (
    <div className="stack mv-theme">
      {!bare && <h3>Theme music</h3>}
      <p className="small faint">{bare ? "" : "Plays under every episode, quieter while someone speaks."}
        {series.audio.music ? ` ${series.audio.music} makes it.` : " No music model is downloaded (Settings, Models)."}</p>
      <div className="mv-shot-row">
        <label className="field grow"><span>What it sounds like</span>
          <Draft multiline rows={2} value={th.prompt} maxLength={600} onSave={(v) => save({ prompt: v })} /></label>
        <label className="field mv-seconds"><span>Seconds</span>
          <NumberDraft value={th.seconds} min={10} max={180} step={1} onSave={(v) => save({ seconds: v })} /></label>
      </div>
      {th.state === "stale" && <Stale onKeep={() => act(() => api(`${base}/theme/pick`, { body: { keep: true } }))} />}
      <div className="row">
        <ProduceButton what={th.variants.length ? "another version of the theme" : "the theme"}
          reason={reasonOf([series.jobs.theme, "Being made now"], [!series.audio.music, "No music model is downloaded (Settings -> Models)"])}
          onClick={() => act(() => api(`${base}/theme/make`, { method: "POST" }))} />
      </div>
      <Status job={series.jobs.theme} here error={series.errors.theme}
        onStop={() => act(() => api(`${base}/jobs/cancel`, { body: { key: "theme" } }))} />
      {th.variants.length > 0 && (
        <div className="list">
          {th.variants.map((v, i) => (
            <div key={v.file} className="list-row mv-version">
              <PlayButton src={movieFile(series.id, v.file)} label={`version ${th.variants.length - i}`} />
              <span className="grow small">Version {th.variants.length - i} · {v.seconds} s{v.bpm ? ` · ${v.bpm} bpm` : ""}</span>
              {v.file === th.file ? <span className="tag ok">chosen</span>
                : <button className="btn small quiet" onClick={() => act(() => api(`${base}/theme/pick`, { body: { file: v.file } }))}>Choose</button>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- an episode

/** 0.116.0: the first reason a button cannot be pressed now, or "" when it can. Søren: a grey button should say why
 * before it is pressed - under it, not only on hover (a phone has none). */
export function reasonOf(...pairs: [unknown, string][]): string {
  for (const [when, why] of pairs) if (when) return why;
  return "";
}

/** Why the button before it is grey - nothing when it is not. */
function Why({ reason }: { reason: string }) {
  return reason ? <span className="mv-why small">{reason}</span> : null;
}

/** One of an episode's six steps: its Produce Now (and what else it has), and under them what it set going (0.123.0:
 *  here, not in a list under all six). */
function Stage({ n, title, done, detail, status, children }: { n: number; title: string; done: boolean; detail: string;
  status?: ReactNode; children: ReactNode }) {
  return (
    <div className={`mv-stage${done ? " done" : ""}`}>
      <div className="mv-stage-head"><span className="mv-stage-n">{done ? <Check size={13} /> : n}</span><b>{title}</b></div>
      <div className="small faint">{detail}</div>
      <div className="row mv-stage-actions">{children}</div>
      {status}
    </div>
  );
}

/** A shot's lamp on its tab: working on now, a fault, all there, or still to do. */
function shotLamp(series: Series, e: Episode, sh: Shot): { state: "run" | "wait" | "fault" | "off"; pulse: boolean; title: string } {
  const busy = (["keyframes", "clips", "voices", "sounds"] as const).some((w) => series.jobs[`${w}:${e.id}`]?.shot === sh.id);
  if (busy) return { state: "wait", pulse: true, title: "Being worked on now" };
  if (sh.keyframe_error || sh.clip_error || sh.sfx_error || sh.lines.some((ln) => ln.error))
    return { state: "fault", pulse: false, title: "Something went wrong - see the shot" };
  const done = sh.keyframe_state === "fresh" && !!sh.clip?.kept && sh.clip_state === "fresh"
    && sh.lines.every((ln) => ln.audio && ln.state !== "stale") && (sh.sfx_state === "unwanted" || sh.sfx_state === "fresh");
  return done ? { state: "run", pulse: false, title: "Keyframe, kept clip and sound all there" }
    : { state: "off", pulse: false, title: "Still something to make" };
}

function EpisodePage({ series, eid, act }: { series: Series; eid: string; act: Act }) {
  const e = series.episodes.find((x) => x.id === eid);
  // 0.116.0: the shots as tabs, one at a time (Søren: scrolling through them all, he lost track of which shot he was
  // at), and the cut's settings and the film in a tab of their own instead of folded away below
  const [tab, setTab] = useState<string>(() => (e?.final ? "cut" : e?.shots[0]?.id) || "cut");
  const added = useRef(false);
  const count = e?.shots.length ?? 0;
  useEffect(() => {                                     // a shot just added: show it
    if (added.current && e?.shots.length) { added.current = false; setTab(e.shots[e.shots.length - 1].id); }
  }, [count]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!e) return <Empty>There is no such episode.</Empty>;
  const sid = series.id;
  const base = `/hub/api/movies/${sid}/episodes/${eid}`;
  const p = e.progress;
  const key = (what: string) => `${what}:${eid}`;
  const job = (what: string) => series.jobs[key(what)];
  const stop = (what: string) => act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key: key(what) } }));
  const patch = (body: Record<string, unknown>) => act(() => api(base, { method: "PATCH", body }));
  const over = p.seconds > series.style.max_seconds;
  const writing = !!job("storyboard");
  const audio = series.audio;
  const soundDone = p.spoken === p.lines && p.effects_made === p.effects && (!e.cut.music || series.theme.state === "fresh");
  const staleLines = e.shots.some((sh) => sh.lines.some((ln) => ln.state === "stale"));
  const staleEffects = e.shots.some((sh) => sh.sfx_state === "stale");
  const keep = (what: "lines" | "effects") => act(() => api(`${base}/keep`, { body: { what } }));
  // 0.112.0: talking shots whose clips wait for their speaker's lines to be spoken
  const waiting = e.shots.flatMap((sh, n) => sh.talk_state === "unspoken" ? [n + 1] : []);
  // 0.120.0: speakers of unspoken lines without a voice made from words (VoxCPM2)
  const unvoicedAll = voicesFirstFor(series, e.shots.flatMap((sh) => sh.lines.filter((ln) => ln.state !== "fresh").map((ln) => ln.who)));
  const written = "the storyboard is being written";
  const why = {
    write: reasonOf([job("storyboard"), "Being written now"], [!e.premise.trim(), "Write what happens first"]),
    again: reasonOf([job("storyboard"), "Being written now"]),
    frames: reasonOf([job("keyframes"), "Being made now"], [!p.approved, "Approve the storyboard first"],
      [writing, cap(written)], [p.keyframes === p.shots, "Nothing missing: every shot has its keyframe"]),
    clips: reasonOf([job("clips"), "Being made now"], [!p.keyframes, "Choose keyframes first"],
      [writing, cap(written)], [p.clips >= p.keyframes, p.keyframes < p.shots
        ? "Every chosen keyframe has its clip: choose the other keyframes first"
        : "Nothing missing: every shot has its clip"]),
    preview: reasonOf([job("preview"), "Being joined now"], [!e.shots.some((s) => s.clip), "No clip yet"],
      [writing, cap(written)]),
    speak: reasonOf([job("voices"), "Lines: being spoken now"], [!p.approved, "Lines: approve the storyboard first"],
      [writing, `Lines: ${written}`], [!audio.speech, "Lines: no speech model is downloaded (Settings -> Models)"],
      [!p.lines, "Lines: no shot has lines"],
      [p.spoken === p.lines, `Lines: all ${p.lines} are spoken - Produce Now on a line makes a new take`],
      [!!unvoicedAll, `Lines: ${unvoicedAll.charAt(0).toLowerCase()}${unvoicedAll.slice(1)}`]),
    effects: reasonOf([job("sounds"), "Effects: being made now"], [!p.approved, "Effects: approve the storyboard first"],
      [writing, `Effects: ${written}`], [!audio.sound, "Effects: no sound-effect model is downloaded (Settings -> Models)"],
      [!p.effects, "Effects: no shot has anything written under What is heard"],
      [p.effects_made === p.effects, `Effects: all ${p.effects} are made`]),
    theme: reasonOf([series.jobs.theme, "Theme: being made now"],
      [!audio.music, "Theme: no music model is downloaded (Settings -> Models)"]),
    cut: reasonOf([job("cut"), "Being cut now"], [!p.shots, "No shots yet"], [writing, cap(written)],
      [p.cut_missing.length > 0, `First: ${p.cut_missing.join(", ")}`]),
  };
  // 0.123.0: Sound's one Produce Now makes what of the sound can be made now - the lines not spoken, the effects not
  // made, the theme when there is none - and is grey while any of it is being made
  const soundCalls: (() => Promise<unknown>)[] = [];
  if (!why.speak) soundCalls.push(() => api(`${base}/voices`, { body: {} }));
  if (!why.effects) soundCalls.push(() => api(`${base}/sounds`, { body: {} }));
  if (!series.theme.file && !why.theme) soundCalls.push(() => api(`/hub/api/movies/${sid}/theme/make`, { method: "POST" }));
  const soundBusy = !!job("voices") || !!job("sounds") || !!series.jobs.theme;
  const soundWhyNot = reasonOf([soundBusy, "Being made now"], [!soundCalls.length, "Nothing of it can be made now - see why below"]);
  const stopTheme = () => act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key: "theme" } }));
  const status = (w: string, reason: string) =>
    <Status job={job(w)} here reason={reason} error={series.errors[key(w)]} onStop={() => stop(w)} />;
  const shotTab = e.shots.find((sh) => sh.id === tab);
  const shown = tab === "cut" ? "cut" : (shotTab ?? e.shots[0])?.id ?? "cut";
  const addShot = async () => {
    added.current = true;
    if (!await act(() => api(`${base}/shots`, { body: { after: e.shots[e.shots.length - 1]?.id } }))) added.current = false;
  };
  return (
    <>
      <div className="row mv-head">
        <Draft className="input mv-title-input" value={e.title} maxLength={80}
          onSave={(v) => v.trim() && patch({ title: v })} />
        {/* 0.124.0, Søren: "Måske du kan lave en export til troubleshooting, ligesom i chats" */}
        <a className="btn quiet small" href={`${base}/export`} download
          title="Everything the Hub knows about the episode, as a ZIP to send when something looks wrong">
          <Download size={14} /> Export for troubleshooting</a>
        <ConfirmButton className="btn quiet small" confirmText="Delete the episode with its pictures and clips?"
          onConfirm={async () => {
            if (await act(() => api(base, { method: "DELETE" }))) navigate(`/movies/${sid}`);
          }}><Trash2 size={14} /> Delete</ConfirmButton>
      </div>
      <label className="field"><span>What happens</span>
        <Draft multiline rows={3} value={e.premise} maxLength={1500} onSave={(v) => patch({ premise: v })} /></label>
      <div className="mv-stages">
        <Stage n={1} title="Storyboard" done={p.approved}
          detail={p.shots ? `${p.shots} shot${p.shots === 1 ? "" : "s"}, ${p.seconds} s${over ? ` - over ${series.style.max_seconds} s` : ""}` : "Not written yet"}
          status={status("storyboard", e.shots.length ? why.again : why.write)}>
          {!e.shots.length
            ? <ProduceButton what="the storyboard - the shots, from what happens" reason={why.write}
              onClick={() => act(() => api(`${base}/storyboard`, { body: {} }))} />
            : <ProduceButton what="a new storyboard, in place of these shots" reason={why.again}
              confirmText="Replace the shots?"
              onClick={() => act(() => api(`${base}/storyboard`, { body: { replace: true } }))} />}
          {e.shots.length > 0 && (p.approved
            ? <button className="btn small quiet" onClick={() => patch({ approved: false })}>Unapprove</button>
            : <button className="btn small primary" onClick={() => patch({ approved: true })}><Check size={14} /> Approve</button>)}
        </Stage>
        <Stage n={2} title="Keyframes" done={p.shots > 0 && p.keyframes === p.shots}
          detail={`${p.keyframes} of ${p.shots} chosen`} status={status("keyframes", why.frames)}>
          <ProduceButton what="the missing keyframes" reason={why.frames}
            onClick={() => act(() => api(`${base}/keyframes`, { body: {} }))} />
        </Stage>
        <Stage n={3} title="Clips" done={p.shots > 0 && p.kept === p.shots}
          detail={`${p.kept} of ${p.shots} kept` + (waiting.length ? ` · talking shot${waiting.length > 1 ? "s" : ""} ${andList(waiting)} ${waiting.length > 1 ? "wait" : "waits"} for the lines (Sound)` : "")}
          status={status("clips", why.clips)}>
          <ProduceButton what="the missing clips" reason={why.clips}
            onClick={() => act(() => api(`${base}/clips`, { body: {} }))} />
        </Stage>
        <Stage n={4} title="Preview" done={p.preview === "fresh"}
          detail={p.preview === "none" ? "The clips joined, no sound" : p.preview === "stale" ? "Made before a change" : `${e.preview?.seconds} s, no sound`}
          status={status("preview", why.preview)}>
          <ProduceButton what="the preview - the clips joined, no sound" reason={why.preview}
            onClick={() => act(() => api(`${base}/preview`, { method: "POST" }))} />
          {e.preview && <button type="button" className="link-btn small" onClick={() => setTab("cut")}>Watch it</button>}
        </Stage>
        <Stage n={5} title="Sound" done={p.shots > 0 && soundDone}
          detail={!audio.speech && p.lines ? "No speech model is downloaded"
            : `Lines ${p.spoken} of ${p.lines} spoken · effects ${p.effects_made} of ${p.effects} · `
              + (series.theme.file ? (series.theme.state === "stale" ? "the theme is from before a change" : "theme chosen") : "no theme yet")}
          status={<>
            {status("voices", why.speak)}
            {status("sounds", why.effects)}
            {(!series.theme.file || series.jobs.theme) && <Status job={series.jobs.theme} here reason={why.theme}
              error={series.errors.theme} onStop={stopTheme} />}
            <span className="small faint">Each shot's tab has its own sound at the bottom: the voices, the lines and
              the effect.</span>
          </>}>
          <ProduceButton what="the missing sound - the lines, the effects, the theme" reason={soundWhyNot}
            onClick={() => act(async () => {
              let r: unknown = null;
              for (const call of soundCalls) r = await call();
              return r;
            })} />
          {staleLines && <button type="button" className="link-btn small" onClick={() => keep("lines")}
            title="Lines spoken before a change of voice or speech model: keep them as they are">Keep the lines as they are</button>}
          {staleEffects && <button type="button" className="link-btn small" onClick={() => keep("effects")}
            title="Effects made before a change: keep them as they are">Keep the effects as they are</button>}
        </Stage>
        <Stage n={6} title="Cut" done={p.final === "fresh"}
          detail={p.final === "fresh" ? `${e.final?.seconds.toFixed(1)} s with sound` : p.final === "stale" ? `Made before a change: ${p.final_why}`
            : `${p.total.toFixed(1)} s with sound · ${cutSummary(e.cut)}`}
          status={status("cut", why.cut)}>
          <ProduceButton what={e.final ? "the film again, with sound" : "the film, with sound"} reason={why.cut}
            onClick={() => act(() => api(`${base}/cut`, { method: "POST" }))} />
          <button type="button" className="link-btn small" onClick={() => setTab("cut")}>
            {e.final ? "Watch it, and how it is cut" : "How it is cut"}</button>
        </Stage>
      </div>
      {e.notes.length > 0 && <div className="callout small">{e.notes.map((n) => <div key={n}>{cap(n)}.</div>)}</div>}
      <div className="tabs sub mv-shot-tabs" role="tablist" aria-label="The shots, and the cut">
        {e.shots.map((sh, i) => {
          const lamp = shotLamp(series, e, sh);
          return (
            <button key={sh.id} type="button" className="tab" role="tab" aria-selected={shown === sh.id} onClick={() => setTab(sh.id)}>
              <Lamp state={lamp.state} pulse={lamp.pulse} title={lamp.title} />Shot {i + 1}<span className="faint">{sh.seconds} s</span>
            </button>
          );
        })}
        <button type="button" className="tab" role="tab" aria-selected={shown === "cut"} onClick={() => setTab("cut")}>
          <Scissors size={14} aria-hidden /> The cut{e.final ? " and the film" : ""}</button>
        <button type="button" className="btn small quiet" onClick={addShot}><Plus size={14} /> Add a shot</button>
      </div>
      {shown === "cut" ? (
        <div className="stack mv-cut-tab">
          {e.final && (
            <div className="stack mv-final">
              <video className="mv-preview" src={movieFile(sid, e.final.file)} controls playsInline preload="metadata" />
              <div className="row">
                <a className="btn small" href={movieFile(sid, e.final.file)} download={`${e.title}.mp4`}><Download size={14} /> Download</a>
                <StateTag state={p.final} fresh="up to date" />
              </div>
              {p.final === "stale" && <div className="small warn-text">This film was made before a change - {p.final_why}:
                Produce Now under How it is cut makes it again.</div>}
            </div>
          )}
          {e.shots.length > 0 && <CutPanel e={e} onChange={(cut) => patch({ cut })}>
            <div className="row mv-tools">
              <ProduceButton what={e.final ? "the film again, with these settings" : "the film, with these settings"}
                reason={why.cut} onClick={() => act(() => api(`${base}/cut`, { method: "POST" }))} />
            </div>
            {status("cut", why.cut)}
          </CutPanel>}
          {e.preview && <div className="stack">
            <div className="small"><b>The preview</b> - the clips joined, no sound</div>
            <video className="mv-preview" src={movieFile(sid, e.preview.file)} controls playsInline preload={e.final ? "none" : "metadata"} />
          </div>}
          {!e.final && !e.preview && !e.shots.length && <div className="small faint">No shots yet: write the storyboard first.</div>}
        </div>
      ) : e.shots.map((sh, i) => sh.id === shown
        && <ShotCard key={sh.id} series={series} e={e} sh={sh} i={i} act={act} />)}
    </>
  );
}

/** What the cut's settings come to, in a few words (step 6). */
function cutSummary(c: CutSettings): string {
  return [c.text === "bubbles" ? "speech bubbles" : c.text === "captions" ? "captions" : "no text on screen",
    c.music ? "the theme under it" : "no theme", c.end_card ? "an end card" : "no end card"].join(", ");
}

/** How the episode is cut: the text on screen, the end card, the theme under it, the volumes - each with what it
 * does (0.116.0: Søren found them folded away and did not know what they were for). */
/** How the film is cut, and (0.123.2) its Produce Now right under the settings: a change here is heard only in a film
 *  made after it - Søren took the volumes for broken while the film above was the one made before. */
function CutPanel({ e, onChange, children }: { e: Episode; onChange: (cut: Partial<CutSettings>) => void;
  children?: ReactNode }) {
  const c = e.cut;
  return (
    <section className="stack mv-cut">
      <div><b>How it is cut</b> <span className="small faint">- the clips joined, with the lines, the effects and the
        theme. A change here is heard once the film is made again: Produce Now at the bottom.</span></div>
      <div className="form-grid">
        <label className="field"><span>On screen while a line is heard</span>
          <select className="select" value={c.text} onChange={(ev) => onChange({ text: ev.target.value as CutSettings["text"] })}>
            <option value="bubbles">Speech bubbles</option>
            <option value="captions">Captions at the bottom</option>
            <option value="none">Nothing</option>
          </select>
          <small className="faint">A bubble with the words by the speaker, or the words at the bottom like subtitles</small></label>
        <label className="field"><span>Speech volume</span>
          <NumberDraft value={c.speech_volume} min={0} max={2} step={0.05} onSave={(v) => onChange({ speech_volume: v })} />
          <small className="faint">The spoken lines. 1 is as they were spoken, 0.5 half, up to 2</small></label>
        <label className="field"><span>Effects volume</span>
          <NumberDraft value={c.effects_volume} min={0} max={2} step={0.05} onSave={(v) => onChange({ effects_volume: v })} />
          <small className="faint">The sound effects - what each shot has under Sound</small></label>
        <label className="field"><span>Theme volume</span>
          <NumberDraft value={c.music_volume} min={0} max={2} step={0.05} onSave={(v) => onChange({ music_volume: v })} />
          <small className="faint">The theme music: low under the film, and lower still while someone speaks</small></label>
      </div>
      <div className="row mv-checks">
        <label className="check"><input type="checkbox" checked={c.music} onChange={(ev) => onChange({ music: ev.target.checked })} />
          The theme under it <span className="small faint">- the series' theme (Look, Theme music) under the whole episode</span></label>
        <label className="check"><input type="checkbox" checked={c.end_card} onChange={(ev) => onChange({ end_card: ev.target.checked })} />
          An end card with the title <span className="small faint">- {END_CARD_SECONDS} s at the end with the episode's title</span></label>
      </div>
      {children}
    </section>
  );
}

/** Why a shot's effect and its lines cannot be made now (0.116.0), for the shot card and its Sound section (0.122.0). */
function soundWhy(series: Series, e: Episode, sh: Shot) {
  const writing = !!series.jobs[`storyboard:${e.id}`];
  const voices = series.jobs[`voices:${e.id}`];
  const sounds = series.jobs[`sounds:${e.id}`];
  const speaking = voices?.shot === sh.id;
  const sounding = sounds?.shot === sh.id;
  const unvoicedHere = voicesFirstFor(series, sh.lines.map((ln) => ln.who));  // 0.120.0; 0.127.0 characters' pages
  const written = "The storyboard is being written";
  return {
    speaking, sounding,
    effect: reasonOf([sounding, "Being made now"], [queuedFor(sounds, sh.id), "Waiting its turn"], [!e.approved, "Approve the storyboard first"],
      [writing, written], [!series.audio.sound, "No sound-effect model is downloaded (Settings -> Models)"]),
    line: reasonOf([speaking, "Being spoken now"], [queuedFor(voices, sh.id), "Waiting its turn"], [!e.approved, "Approve the storyboard first"],
      [writing, written], [!series.audio.speech, "No speech model is downloaded (Settings -> Models)"],
      [!!unvoicedHere, unvoicedHere]),
  };
}

/** A shot's sound effect: play it, make it (again), keep it - and under it what is being done. */
function EffectRow({ series, e, sh, i, reason, act }: { series: Series; e: Episode; sh: Shot; i: number;
  reason: string; act: Act }) {
  const sid = series.id;
  const base = `/hub/api/movies/${sid}/episodes/${e.id}`;
  const job = series.jobs[`sounds:${e.id}`];
  const sounding = job?.shot === sh.id;
  return (
    <>
            {sh.sfx_state === "unwanted" ? <div className="small faint">No effect: nothing written under Sound.</div> : (
              <div className="row mv-sound-row">
                {sh.sfx ? <PlayButton src={movieFile(sid, sh.sfx.file)} label={`shot ${i + 1}'s effect`} />
                  : <span className="small faint">{sounding ? "Making the effect" : "No effect yet"}</span>}
                <span className="grow small ellipsis">{sh.sfx ? `The effect, ${sh.sfx.seconds} s` : ""}</span>
                <StateTag state={sh.sfx_state} fresh="made" />
                {sh.sfx_state === "stale" && <button type="button" className="link-btn small"
                  onClick={() => act(() => api(`${base}/keep`, { body: { what: "effects", shot: sh.id } }))}>Keep</button>}
                <ProduceButton what={sh.sfx ? `a new effect for shot ${i + 1}` : `shot ${i + 1}'s effect`} reason={reason}
                  onClick={() => act(() => api(`${base}/sounds`, { body: { shots: [sh.id] } }))} />
              </div>)}
            {sh.sfx_state !== "unwanted" && <Status job={job} here={sounding} waiting={queuedFor(job, sh.id)} reason={reason}
              onStop={() => act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key: `sounds:${e.id}` } }))} />}
            {sh.sfx_error && <div className="small warn-text">{sh.sfx_error}</div>}
            
    </>
  );
}

/** One line: play its take, its time in the shot, its mood (VoxCPM2), speak it (again), keep it. */
function LineRow({ series, e, sh, ln, k, reason, act }: { series: Series; e: Episode; sh: Shot; ln: Line; k: number;
  reason: string; act: Act }) {
  const sid = series.id;
  const base = `/hub/api/movies/${sid}/episodes/${e.id}`;
  const sbase = `${base}/shots/${sh.id}`;
  const job = series.jobs[`voices:${e.id}`];
  const now = job?.shot === sh.id && job.line === k + 1;              // 0.123.0: this line is being spoken
  const waiting = !now && !!job?.queued.includes(`${sh.id}:${ln.id}`);
  return (
              <div className="mv-line">
                <div className="small"><b>{ln.name}:</b> {ln.text}</div>
                <div className="row mv-line-tools">
                  {ln.audio ? <PlayButton src={movieFile(sid, ln.audio.file)} label={`${ln.name}'s line`} />
                    : <Mic size={14} className="faint" aria-hidden />}
                  <span className="small faint">{ln.audio ? `${ln.audio.seconds} s` : "not spoken"}</span>
                  {ln.audio?.heard !== undefined
                    ? <span className="tag mv-warn" title={`The listening check heard: "${ln.audio?.heard ?? ""}"`}>may be cut short</span>
                    : (ln.audio?.again ?? 0) > 0 && <span className="small faint"
                      title="The listening check heard the end cut short and had it said again">said again {ln.audio?.again}x</span>}
                  {ln.state === "stale" && <><span className="tag mv-warn">before a change</span>
                    <button type="button" className="link-btn small" title="Keep the take as it is"
                      onClick={() => act(() => api(`${base}/keep`, { body: { what: "lines", shot: sh.id, line: ln.id } }))}>Keep</button></>}
                  <span className="grow" />
                  <label className="mv-at small faint" title="Where it starts in the shot - by itself right after the line before">at
                    <NumberDraft value={ln.at ?? ln.start} min={0} max={sh.seconds_used} step={0.1}
                      onSave={(v) => act(() => api(`${sbase}/line`, { body: { line: ln.id, at: v } }))} /> s</label>
                  {ln.at !== null && <button type="button" className="link-btn small" title="Right after the line before"
                    onClick={() => act(() => api(`${sbase}/line`, { body: { line: ln.id, at: null } }))}>by itself</button>}
                  <ProduceButton what={ln.audio ? "a new take of this line" : "this line"} reason={reason}
                    onClick={() => act(() => api(`${base}/voices`, { body: { shots: [sh.id], line: ln.id } }))} />
                </div>
                {job && (now || waiting) && <JobLine job={job} waiting={waiting}
                  onStop={() => act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key: `voices:${e.id}` } }))} />}
                {series.audio.designs && (
                  <label className="mv-mood small"><span className="faint">Mood</span>
                    <Draft value={ln.mood} maxLength={120} placeholder="how it is said, in English: heartfelt and slow"
                      onSave={(v) => act(() => api(`${sbase}/line`, { body: { line: ln.id, mood: v } }))} /></label>)}
                {ln.over > 0 && <div className="small warn-text">Runs {ln.over} s past the end of the shot.</div>}
                {ln.error && <div className="small warn-text">{ln.error}</div>}
                {ln.audio?.heard !== undefined && <div className="small warn-text">After {1 + (ln.audio.again ?? 0)} tries
                  the listening check heard {ln.audio.heard ? `"${ln.audio.heard}"` : "nothing"} - the end may be cut
                  short or words missing. Listen to it; Produce Now on the line tries new seeds.</div>}
              </div>
  );
}

function ShotCard({ series, e, sh, i, act }: { series: Series; e: Episode; sh: Shot; i: number; act: Act }) {
  const sid = series.id;
  const writing = !!series.jobs[`storyboard:${e.id}`];
  const base = `/hub/api/movies/${sid}/episodes/${e.id}`;
  const sbase = `${base}/shots/${sh.id}`;
  const patch = (body: Record<string, unknown>) => act(() => api(sbase, { method: "PATCH", body }));
  const frames = series.jobs[`keyframes:${e.id}`];
  const clips = series.jobs[`clips:${e.id}`];
  const making = frames?.shot === sh.id;
  const framesWait = !!frames?.queued.includes(sh.id);
  const clipping = clips?.shot === sh.id;
  const clipWait = !!clips?.queued.includes(sh.id);
  const voices = series.jobs[`voices:${e.id}`];
  const sounds = series.jobs[`sounds:${e.id}`];
  const speaking = voices?.shot === sh.id;
  const sounding = sounds?.shot === sh.id;
  const notes = sh.variants[0]?.notes ?? [];
  const sw = soundWhy(series, e, sh);
  const stop = (what: string) =>
    act(() => api(`/hub/api/movies/${sid}/jobs/cancel`, { body: { key: `${what}:${e.id}` } }));
  // 0.116.0: why a button is grey, under it
  const written = "The storyboard is being written";
  const why = {
    pictures: reasonOf([making, "Being made now"], [framesWait, "Waiting its turn"], [!e.approved, "Approve the storyboard first"],
      [writing, written]),
    clip: reasonOf([clipping, "Being made now"], [clipWait, "Waiting its turn"],
      [sh.keyframe_state === "stale", "Its keyframe is from before a change: choose a new one, or keep it as it is"],
      [sh.keyframe_state !== "fresh", "Choose its keyframe first"], [writing, written],
      [sh.talk_state === "unspoken", `Speak ${sh.speaker}'s lines first (Sound, below)`]),
    effect: sw.effect,
    line: sw.line,
    remove: reasonOf([making || clipping || speaking || sounding, "Not while it is being worked on"]),
  };
  return (
    <div className="mv-shot">
      <div className="mv-shot-head row">
        <b>Shot {i + 1}</b>
        <span className="faint small">{sh.seconds} s</span>
        <span className="grow" />
        {i > 0 && <button className="btn quiet small" onClick={() => patch({ move: -1 })}><ArrowUp size={14} /> Earlier</button>}
        {i < e.shots.length - 1 && <button className="btn quiet small" onClick={() => patch({ move: 1 })}><ArrowDown size={14} /> Later</button>}
        <ConfirmButton className="btn quiet small" confirmText="Delete the shot?" disabled={!!why.remove}
          onConfirm={() => act(() => api(sbase, { method: "DELETE" }))}><Trash2 size={14} /> Delete</ConfirmButton>
        <Why reason={why.remove} />
      </div>
      <div className="mv-shot-body">
        <div className="stack mv-shot-words">
          <div className="mv-shot-row">
            <label className="field mv-seconds"><span>Seconds</span>
              <NumberDraft value={sh.seconds} min={1} max={10} step={0.5} onSave={(v) => patch({ seconds: v })} /></label>
            <label className="field grow"><span>Set</span>
              <select className="select" value={sh.set} onChange={(ev) => patch({ set: ev.target.value })}>
                <option value="">None</option>
                {series.sets.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
              </select></label>
            <label className="field grow"><span>Keyframe from</span>
              <select className="select" value={sh.method} onChange={(ev) => patch({ method: ev.target.value })}>
                <option value="auto">Auto ({sh.method_auto === "combine" ? "combined" : "a new picture"})</option>
                <option value="new">A new picture</option>
                <option value="combine">The set and the sheets combined</option>
              </select></label>
          </div>
          <div className="field"><span>Who is in it</span>
            <div className="mv-chips">
              {series.cast.map((c) => {
                const on = sh.characters.includes(c.id);
                return <button key={c.id} type="button" className={`mv-chip${on ? " on" : ""}`} aria-pressed={on}
                  onClick={() => patch({ toggle_character: c.id })}>{c.name}</button>;
              })}
              {!series.cast.length && <span className="small faint">No cast yet</span>}
            </div>
          </div>
          <label className="field"><span>Picture - the first frame</span>
            <Draft multiline rows={3} value={sh.picture} maxLength={1500} onSave={(v) => patch({ picture: v })}
              placeholder="Who is where, doing what; close-up, medium or wide; the light" /></label>
          <label className="field"><span>Motion</span>
            <Draft multiline rows={2} value={sh.motion} maxLength={1500} onSave={(v) => patch({ motion: v })}
              placeholder="What moves, and how the camera moves - small and simple" /></label>
          <div className="mv-talk">
            <label className="check small"><input type="checkbox" checked={sh.talk} disabled={clipping}
              onChange={(ev) => patch({ talk: ev.target.checked })} />
              <span>Talking shot - the clip moves the speaker's lips with the lines; the speaker stays in one place</span></label>
            {(sh.talk || sh.talk_state === "silent") && <div className={`small ${sh.talk_state === "ready" || sh.talk_state === "silent" ? "faint" : "warn-text"}`}>{talkText(sh)}</div>}
          </div>
        </div>
        <div className="stack mv-shot-media">
          <div className="mv-media">
            <div className="row small"><b>Keyframe</b><span className="grow" /><StateTag state={sh.keyframe_state} /></div>
            {sh.keyframe
              ? <a href={movieFile(sid, sh.keyframe)} target="_blank" rel="noreferrer"><img className="mv-keyframe" src={movieFile(sid, sh.keyframe)} alt={`Shot ${i + 1}`} /></a>
              : <div className="mv-pic-empty">{making ? "Making the pictures" : sh.variants.length ? "Choose one below" : "None yet"}</div>}
            {sh.keyframe_state === "stale" && <Stale onKeep={() => act(() => api(`${sbase}/pick`, { body: { keep: true } }))} />}
            {sh.method_wanted === "combine" && sh.missing.length > 0 && <div className="small faint">Combined once these
              have a picture: {sh.missing.join(", ")}. Until then a new picture from the words.</div>}
            {sh.method_wanted === "combine" && sh.method_used === "new" && !sh.missing.length && <div className="small faint">
              The series' picture model cannot combine pictures: a new picture from the words.</div>}
            {sh.keyframe_error && <div className="small warn-text">{sh.keyframe_error}</div>}
            {notes.map((n) => <div key={n} className="small warn-text">{cap(n)}.</div>)}
            <div className="row mv-tools">
              <ProduceButton what={sh.variants.length ? `new pictures for shot ${i + 1}, in place of the ones not chosen`
                : `pictures for shot ${i + 1}`}
                reason={why.pictures} onClick={() => act(() => api(`${base}/keyframes`, { body: { shots: [sh.id] } }))} />
            </div>
            <Status job={frames} here={making} waiting={framesWait} reason={why.pictures} onStop={() => stop("keyframes")} />
            {sh.variants.length > 0 && <Pictures sid={sid} variants={sh.variants} chosen={sh.keyframe}
              format={series.style.format} onPick={(file) => act(() => api(`${sbase}/pick`, { body: { file } }))} />}
          </div>
          <div className="mv-media">
            <div className="row small"><b>Clip</b>{sh.clip?.talk && <span className="tag">Lip sync</span>}<span className="grow" />
              <StateTag state={sh.clip_state} kept={sh.clip ? sh.clip.kept : undefined} /></div>
            {sh.clip
              ? <video className="mv-clip" src={movieFile(sid, sh.clip.file)} controls playsInline preload="metadata" loop />
              : <div className="mv-pic-empty">{clipping ? "Making the clip" : "None yet"}</div>}
            {sh.clip_error && <div className="small warn-text">{sh.clip_error}</div>}
            {sh.clip && sh.clip_state === "stale" && (sh.keyframe_state === "fresh"
              ? <Stale onKeep={() => act(() => api(`${sbase}/clip`, { body: { accept: true } }))} />
              : <div className="small faint">Its keyframe comes first: choose a new one, or keep it as it is.</div>)}
            <div className="row mv-tools">
              {sh.clip && sh.clip_state === "fresh" && (sh.clip.kept
                ? <button className="btn small" onClick={() => act(() => api(`${sbase}/clip`, { body: { kept: false } }))}><Check size={14} /> Kept</button>
                : <button className="btn small primary" onClick={() => act(() => api(`${sbase}/clip`, { body: { kept: true } }))}>Keep</button>)}
              <ProduceButton what={sh.clip ? `a new clip for shot ${i + 1}` : `shot ${i + 1}'s clip`} reason={why.clip}
                onClick={() => act(() => api(`${base}/clips`, { body: { shots: [sh.id] } }))} />
            </div>
            <Status job={clips} here={clipping} waiting={clipWait} reason={why.clip} onStop={() => stop("clips")} />
            {sh.takes.length > 0 && <div className="small faint mv-takes">Earlier takes:{" "}
              {sh.takes.map((t, k) => <span key={t.file}>{k > 0 && ", "}<button type="button" className="link-btn"
                onClick={() => act(() => api(`${sbase}/clip`, { body: { take: t.file } }))}>{k === 0 ? "the one before" : `${k + 1} before`}</button></span>)}</div>}
          </div>
        </div>
      </div>
      <ShotSound series={series} e={e} sh={sh} i={i} act={act} />
    </div>
  );
}

/** 0.122.0, Søren: "I need everything that has to do with shot 1 to be under Shot one ... that includes sound ...
 *  Remove that sounds tab, and move the advanced sound selection into the shots tabs." A shot's sound as a section of
 *  its own, the width of the card, in the order it is made - the voices of who speaks in it, its lines (who says
 *  what, their moods, their takes), what is heard and its effect - each part saying what to do. */
function ShotSound({ series, e, sh, i, act }: { series: Series; e: Episode; sh: Shot; i: number; act: Act }) {
  const sid = series.id;
  const base = `/hub/api/movies/${sid}/episodes/${e.id}`;
  const sbase = `${base}/shots/${sh.id}`;
  const patch = (body: Record<string, unknown>) => act(() => api(sbase, { method: "PATCH", body }));
  const audio = series.audio;
  const sw = soundWhy(series, e, sh);
  const speakers: { who: string; lines: number }[] = [];
  for (const ln of sh.lines) {
    const s = speakers.find((x) => x.who === ln.who);
    if (s) s.lines += 1; else speakers.push({ who: ln.who, lines: 1 });
  }
  const unmade = unvoiced(series, speakers.map((s) => s.who));
  const spoken = sh.lines.filter((ln) => ln.state === "fresh").length;
  const stale = sh.lines.filter((ln) => ln.state === "stale").length;
  const here = (r: string) => r.replace(/ \((Cast|Look|Cast; the narrator's on Look|in the shots' Sound)\)/g, " (1 Voices, above)");
  const lineWhy = here(sw.line);
  // 0.123.1: what keeps the lines from being spoken, said once above them - that one is being spoken or waits, each
  // line says itself (Søren: two Produce Now in one section; a line's own is the one left)
  const blocked = sw.line === "Being spoken now" || sw.line === "Waiting its turn" ? "" : lineWhy;
  const effectDone = sh.sfx_state === "unwanted" || sh.sfx_state === "fresh";
  const linesDone = spoken === sh.lines.length;
  return (
    <section className="mv-shot-sound" aria-label={`Shot ${i + 1}'s sound`}>
      <div className="mv-shot-sound-head">
        <Volume2 size={18} aria-hidden /><h3>Sound</h3>
        <span className="small faint">{sh.lines.length ? `${spoken} of ${sh.lines.length} line${sh.lines.length === 1 ? "" : "s"} spoken` : "No lines"}
          {" · "}{sh.sfx_state === "unwanted" ? "no effect" : sh.sfx_state === "fresh" ? "effect made" : "effect not made"}</span>
      </div>
      <p className="small mv-sound-how">In this order: <b>1</b> a voice for each one who speaks, <b>2</b> the lines
        {audio.designs ? " - each with a mood -" : ""} spoken and listened to, <b>3</b> what is heard, made into an effect.
        The theme plays under the whole episode by itself (Look). <b>Produce Now</b> sets the Hub to work; what it does
        shows under it, and the button is grey meanwhile. A take marked <i>before a change</i> was made before its
        voice, text or mood changed: <b>Produce Now</b> makes it anew, <b>Keep</b> keeps it.</p>
      <div className="mv-shot-sound-parts">
        <div className={`mv-sound-part${speakers.length && !unmade.length ? " done" : ""}`}>
          <h4><span className="mv-stage-n">{speakers.length && !unmade.length ? <Check size={13} /> : 1}</span> Voices</h4>
          {!speakers.length && <p className="small faint">Nobody speaks in this shot. Write the lines under 2.</p>}
          {speakers.length > 0 && <p className="small faint">{audio.designs
            ? `Describe each voice in English - gender, age, character - and Produce Now; listen, and Produce Now again until it is right.`
            : `One of ${audio.speech || "the speech model"}'s voices, or a clip of a real voice.`}{" "}
            A voice is the same in every shot and episode; a character from Characters has its own, set on its
            page and the same in every series.</p>}
          {speakers.map(({ who, lines }) => {
            const c = series.cast.find((x) => x.id === who);
            return (
              <div key={who} className="mv-sound-voice">
                <div className="small"><b>{c ? c.name : "The narrator"}</b> <span className="faint">- {lines} line{lines === 1 ? "" : "s"} here</span></div>
                {c ? <VoiceRow series={series} c={c} base={`/hub/api/movies/${sid}/cast/${c.id}`} act={act} compact />
                  : <NarratorVoice series={series} act={act} compact />}
              </div>
            );
          })}
        </div>
        <div className={`mv-sound-part${sh.lines.length && linesDone && !stale ? " done" : ""}`}>
          <h4><span className="mv-stage-n">{sh.lines.length && linesDone && !stale ? <Check size={13} /> : 2}</span> Lines</h4>
          <label className="field"><span>Who says what</span>
            <Draft multiline rows={2} value={linesToText(sh.lines)} onSave={(v) => patch({ lines: textToLines(v) })}
              placeholder="Name: what is said - one a line; empty when nobody speaks" /></label>
          {sh.lines.length > 0 && <>
            <p className="small faint">{audio.designs ? "Give each line a Mood - how it is said, in English: \"heartfelt and slow\", \"excited\", \"whispering\". Then " : ""}
              Produce Now on a line speaks it - listen to it; Produce Now again makes a new take. At is where a line
              starts in the shot. Step 5, Sound, at the top speaks every line of the episode not spoken yet.</p>
            <Why reason={blocked} />
            {stale > 0 && <button type="button" className="link-btn small"
              onClick={() => act(() => api(`${base}/keep`, { body: { what: "lines", shot: sh.id } }))}>
              Keep the {stale} from before a change</button>}
            {sh.lines.map((ln, k) => <LineRow key={ln.id || k} series={series} e={e} sh={sh} ln={ln} k={k} reason={lineWhy} act={act} />)}
          </>}
        </div>
        <div className={`mv-sound-part${sh.sound.trim() && effectDone ? " done" : ""}`}>
          <h4><span className="mv-stage-n">{sh.sound.trim() && effectDone ? <Check size={13} /> : 3}</span> Effect</h4>
          <label className="field"><span>What is heard</span>
            <Draft value={sh.sound} maxLength={1500} onSave={(v) => patch({ sound: v })}
              placeholder="A door creaks, snow crunches - empty: no effect" /></label>
          <p className="small faint">Produce Now turns the words into a sound under this shot; empty means none - the theme
            plays by itself.</p>
          <EffectRow series={series} e={e} sh={sh} i={i} reason={sw.effect} act={act} />
        </div>
      </div>
    </section>
  );
}
