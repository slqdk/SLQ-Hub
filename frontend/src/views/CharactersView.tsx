// Movies -> Characters (0.111.0): a figure made once, with a LoRA of its own, for any series. Four stages, each
// stopping for you: choose the anchor (from pictures of the words, or a picture of your own), the recipe's 24
// pictures made from it (checked by the chat model; keep, drop or make one again), the training, and a checkpoint
// chosen by its samples as the LoRA. Shared characters can be used by everyone on the Hub.
import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, CircleStop, Menu, Plus, ScanSearch, Trash2, Upload, UserRound } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { characterFile, characterJobText, characterSample, STAGE_LABEL, trainingText, type Character,
  type CharacterItem, type CharacterJob, type CharacterList, type CharacterOptions, type RecipeEntry } from "../lib/movies";
import { linkProps, navigate } from "../lib/router";
import { useApp } from "../state";
import { ConfirmButton, Empty, Lamp, ProduceButton } from "../components/ui";
import { Draft, NumberDraft, PlayButton } from "../components/fields";
import { MoviesTabs, reasonOf } from "./MoviesView";

type Act = (call: () => Promise<unknown>, done?: string) => Promise<unknown>;
const TRAINING_WORKS = ["queued", "preparing", "training"];

export function CharactersView({ id }: { id?: string }) {
  const { setSidebarOpen, toast } = useApp();
  const [list, setList] = useState<CharacterList | null>(null);
  const [c, setC] = useState<Character | null>(null);
  const [gone, setGone] = useState(false);

  const loadList = useCallback(async () => {
    try {
      setList(await api<CharacterList>("/hub/api/characters"));
    } catch (e) {
      toast((e as Error).message, "fault");
    }
  }, [toast]);
  const loadOne = useCallback(async () => {
    if (!id) return;
    try {
      setC(await api<Character>(`/hub/api/characters/${id}`));
      setGone(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setGone(true);
      else toast((e as Error).message, "fault");
    }
  }, [id, toast]);
  useEffect(() => { loadList(); }, [loadList, id]);
  useEffect(() => { setC(null); loadOne(); }, [loadOne]);

  // while something is made or trained: what it does, every two seconds (five while it trains)
  const jobs = !!c && Object.keys(c.jobs).length > 0;
  const training = !!c?.training_view && TRAINING_WORKS.includes(c.training_view.run_state);
  useEffect(() => {
    if (!jobs && !training) return;
    const t = window.setInterval(loadOne, jobs ? 2000 : 5000);
    return () => window.clearInterval(t);
  }, [jobs, training, loadOne]);
  const listWorks = !id && !!list && [...list.mine, ...list.others].some((x) => x.working);
  useEffect(() => {
    if (!listWorks) return;
    const t = window.setInterval(loadList, 4000);
    return () => window.clearInterval(t);
  }, [listWorks, loadList]);

  const act: Act = useCallback(async (call, done) => {
    try {
      const r = await call();
      if (r && typeof r === "object" && "recipe" in r) setC(r as Character);
      if (done) toast(done, "run");
      return r ?? true;
    } catch (e) {
      toast((e as Error).message, "fault");
      return null;
    }
  }, [toast]);

  return (
    <div className="main">
      <div className="topbar">
        <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label="Open the menu"><Menu size={18} /></button>
        {id && <a className="icon-btn" {...linkProps("/movies/characters")} aria-label="Back to Characters"><ChevronLeft size={18} /></a>}
        <h1 className="grow ellipsis">{id ? c?.name ?? "Characters" : "Movies"}</h1>
      </div>
      <div className="scroll"><div className="page stack mv">
        {!id ? (list ? <ListPage list={list} act={act} reload={loadList} /> : <div className="faint">Loading</div>)
          : gone ? <Empty>There is no such character.</Empty>
          : !c || !list ? <div className="faint">Loading</div>
          : <CharacterPage c={c} options={list.options} act={act} reload={loadOne} />}
      </div></div>
    </div>
  );
}

// ---------------------------------------------------------------- the list

function Card({ item }: { item: CharacterItem }) {
  return (
    <a className="mv-series-card" {...linkProps(`/movies/characters/${item.id}`)}>
      {item.picture ? <img className="ch-card-pic" src={characterFile(item.id, item.picture)} alt="" loading="lazy" />
        : <div className="mv-cover-empty ch-card-pic"><UserRound size={28} /></div>}
      <div className="mv-series-meta">
        <b className="ellipsis">{item.name}</b>
        {!item.mine && <span className="faint small ellipsis">{item.owner_name}'s</span>}
        <span className="row" style={{ gap: 4, flexWrap: "wrap" }}>
          <span className={`tag${item.stage === "ready" ? " ok" : ""}`}>{STAGE_LABEL[item.stage]}</span>
          {!item.shared && <span className="tag">private</span>}
          {item.working && <span className="tag ok">working</span>}
        </span>
      </div>
    </a>
  );
}

function ListPage({ list, act, reload }: { list: CharacterList; act: Act; reload: () => void }) {
  const [name, setName] = useState("");
  const [look, setLook] = useState("");
  const admin = list.options.admin;
  const create = async () => {
    const r = await act(() => api<Character>("/hub/api/characters", { body: { name, look } }));
    if (r && typeof r === "object" && "id" in r) navigate(`/movies/characters/${(r as Character).id}`);
  };
  const decide = async (cid: string, when: string) => {
    if (await act(() => api(`/hub/api/characters/${cid}/decide`, { body: { when } }),
      when === "now" ? "The training is queued" : when === "tonight" ? "It starts tonight" : "Declined")) reload();
  };
  return (
    <>
      <MoviesTabs current="characters" />
      <p className="lead">A character is made once and used in any series: a person, an animal, a nisse. One picture
        is its anchor; the Hub makes 24 more of the same character from it and trains a LoRA on them, so it keeps one
        face from shot to shot. Shared characters can be used by everyone on the Hub.</p>
      {admin && list.requests.length > 0 && (
        <div className="stack ch-requests">
          <h3>Waiting for you</h3>
          <p className="small faint">People's trainings. Each holds the graphics card for an hour or more - start it
            now, or tonight ({list.options.night}) when nobody chats.</p>
          <div className="list">
            {list.requests.map((r) => (
              <div key={r.id} className="list-row" style={{ flexWrap: "wrap" }}>
                <div className="grow" style={{ minWidth: 200 }}>
                  <a {...linkProps(`/movies/characters/${r.id}`)}><b>{r.name}</b></a>
                  <div className="meta">{r.by_name} · {r.pictures} pictures{r.state === "tonight" ? " · tonight" : ""}</div>
                </div>
                <div className="row" style={{ flexWrap: "wrap" }}>
                  <ProduceButton what={`${r.name}'s training, now - the graphics card is busy for an hour or more`}
                    onClick={() => decide(r.id, "now")} />
                  {r.state !== "tonight" && <button className="btn small" onClick={() => decide(r.id, "tonight")}>Tonight</button>}
                  <ConfirmButton className="btn small quiet" confirmText="Decline it?" onConfirm={() => decide(r.id, "decline")}>
                    Decline</ConfirmButton>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      <h3>New character</h3>
      <label className="field"><span>Name</span>
        <input className="input" value={name} maxLength={60} onChange={(e) => setName(e.target.value)}
          placeholder="Nissen" /></label>
      <label className="field"><span>How it looks</span>
        <textarea className="textarea" rows={3} value={look} maxLength={600} onChange={(e) => setLook(e.target.value)}
          placeholder="a little Christmas nisse boy, pointed elf ears, red felt hat with a bell, grey knitted scarf, red sweater - photo-real" />
        <small>Its look and its style (photo-real, a 2D cartoon ...). You can also start from pictures of your own on
          its page - a few, half good ones too.</small></label>
      <div className="row"><button className="btn primary" disabled={!name.trim()} onClick={create}><Plus size={15} /> New character</button></div>
      <h3>Yours</h3>
      {list.mine.length === 0 ? <Empty>No characters of yours yet.</Empty>
        : <div className="mv-series-list">{list.mine.map((x) => <Card key={x.id} item={x} />)}</div>}
      {list.others.length > 0 && <>
        <h3>{admin ? "Other people's" : "Shared by others"}</h3>
        <div className="mv-series-list">{list.others.map((x) => <Card key={x.id} item={x} />)}</div>
      </>}
    </>
  );
}

// ---------------------------------------------------------------- a character

function JobLine({ job, error, onStop }: { job?: CharacterJob; error?: string; onStop?: () => void }) {
  if (job) {
    return (
      <div className="mv-job row small">
        <Lamp state="run" size="sm" pulse />
        <span className="grow">{characterJobText(job)}{job.queued.length > 0 ? ` - ${job.queued.length} more waiting` : ""}</span>
        {onStop && <button className="btn quiet small" onClick={onStop}><CircleStop size={14} /> Stop</button>}
      </div>
    );
  }
  return error ? <div className="mv-job small warn-text">{error}</div> : null;
}

function CharacterPage({ c, options, act, reload }: { c: Character; options: CharacterOptions; act: Act;
  reload: () => void }) {
  const base = `/hub/api/characters/${c.id}`;
  const patch = (body: Record<string, unknown>) => act(() => api(base, { method: "PATCH", body }));
  const stop = (key: string) => act(() => api(`${base}/jobs/cancel`, { body: { key } }));
  const edit = c.can_edit;
  const t = c.training_view;
  const stages: { title: string; done: boolean; detail: string }[] = [
    { title: "The anchor", done: !!c.anchor, detail: c.anchor ? "Chosen" : "Make pictures, or use your own" },
    { title: "Pictures", done: c.kept >= c.min_keep, detail: `${c.made} of 24 made · ${c.kept} kept` },
    { title: "Training", done: t?.run_state === "done" || !!c.lora, detail: t ? trainingText(t, options.night) : "Not started" },
    { title: "The LoRA", done: !!c.lora, detail: c.lora ? c.lora_name || "Chosen" : "A checkpoint, chosen by its samples" },
  ];
  return (
    <>
      <div className="row mv-head">
        {edit ? <Draft className="input mv-title-input" value={c.name} maxLength={60}
          onSave={(v) => v.trim() && patch({ name: v })} /> : <h2 className="grow" style={{ margin: 0 }}>{c.name}</h2>}
        {edit && <ConfirmButton className="btn quiet small" confirmText="Delete the character? Series that have it keep it."
          disabled={Object.keys(c.jobs).length > 0}
          onConfirm={async () => {
            if (await act(() => api(base, { method: "DELETE" }))) navigate("/movies/characters");
          }}><Trash2 size={14} /> Delete</ConfirmButton>}
      </div>
      <div className="small faint">{c.mine ? "Yours" : `${c.owner_name}'s`} · {c.shared ? "shared with everyone on the Hub" : "private"}
        {c.trigger ? <> · trigger word <b>{c.trigger}</b></> : null}</div>
      {edit && (
        <label className="check">
          <input type="checkbox" checked={c.shared} onChange={(e) => patch({ shared: e.target.checked })} />
          Shared - everyone on the Hub can put it in their series
        </label>
      )}
      {edit && c.photo && c.shared && <div className="callout small">It is made from a photo of a real person: share it
        only if that person is happy with it.</div>}
      <div className="form-grid">
        <label className="field"><span>How it looks</span>
          {edit ? <Draft multiline rows={2} value={c.look} maxLength={600} onSave={(v) => patch({ look: v })}
            placeholder="a little Christmas nisse boy, pointed elf ears, red felt hat ..." />
            : <div className="small">{c.look || "No description"}</div>}</label>
        {edit && (
          <label className="field"><span>Picture model</span>
            <select className="select" value={c.model} onChange={(e) => patch({ model: e.target.value })}>
              <option value="">Settings' ({options.default_model.name || "none"})</option>
              {options.models.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
            <small>It must change pictures (FLUX.2 klein, Qwen-Image): the 24 pictures are made from the anchor.</small></label>
        )}
      </div>
      <VoiceSection c={c} options={options} act={act} edit={edit} onStop={() => stop("voice")} />
      <div className="mv-stages ch-stages">
        {stages.map((s, i) => (
          <div key={s.title} className={`mv-stage${s.done ? " done" : ""}`}>
            <div className="mv-stage-head"><span className="mv-stage-n">{s.done ? <Check size={13} /> : i + 1}</span><b>{s.title}</b></div>
            <div className="small faint">{s.detail}</div>
          </div>
        ))}
      </div>
      <AnchorSection c={c} act={act} edit={edit} onStop={() => stop("cast")} />
      {c.anchor && <PicturesSection c={c} options={options} act={act} edit={edit} onStop={stop} />}
      {c.anchor && <TrainingSection c={c} options={options} act={act} edit={edit} reload={reload} />}
    </>
  );
}

/** 0.127.0, Søren: "Definition af stemmen på en karakter skal ligge her. Man skal kunne uploade sin egen, som den så
 *  kan gemme og bruge ... Mood og stemning osv skal stadig være i shot". The character's voice, in every series it is
 *  in: made from words (VoxCPM2), or a real voice from a clip. */
function VoiceSection({ c, options, act, edit, onStop }: { c: Character; options: CharacterOptions; act: Act;
  edit: boolean; onStop: () => void }) {
  const base = `/hub/api/characters/${c.id}`;
  const input = useRef<HTMLInputElement>(null);
  const [sending, setSending] = useState(false);
  const job = c.jobs.voice;
  const why = reasonOf([!!job, "Being made now"],
    [!options.voice_model, "A voice from words needs VoxCPM2 (Settings -> Models) - or give a real voice"],
    [!c.voice_words.trim(), `Describe ${c.name}'s voice first`]);
  const upload = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setSending(true);
    await act(() => api(`${base}/voice`, { form }), `${c.name} speaks with the clip's voice`);
    setSending(false);
  };
  const lang = (code: string) => options.voice_languages.find((l) => l.code === code)?.name ?? code;
  const what = c.voice_clip ? (c.voice_made ? (c.voice_made === c.voice_words ? "Made from these words"
    : `Made from: ${c.voice_made}`) + (c.voice_made_in ? `, in ${lang(c.voice_made_in)}` : "")
    : `A real voice (${c.voice_clip_seconds} s)`) : "No voice yet";
  return (
    <section className="stack ch-voice">
      <div><b>Voice</b> <span className="small faint">- {c.name}'s voice in every series it is in. How each line is said -
        its mood - is set in the shot.</span></div>
      {edit ? (
        <label className="field"><span>{c.name}'s voice in words (English)</span>
          <Draft value={c.voice_words} maxLength={300} onSave={(v) => act(() => api(base, { method: "PATCH", body: { voice_words: v } }))}
            placeholder="Who speaks: gender, age, character - e.g. a boy of nine, bright and quick" />
          <small>{options.voice_model ? `${options.voice_model} makes the voice once from these words. Not right? Produce `
            + "Now again - the same words give a new voice each time." : "A voice from words needs VoxCPM2 (Settings -> Models)."}</small></label>
      ) : c.voice_words ? <div className="small">{c.voice_words}</div> : null}
      {edit && options.voice_model && (
        <label className="field"><span>Made in</span>
          <select className="select" value={c.voice_language}
            onChange={(e) => act(() => api(base, { method: "PATCH", body: { voice_language: e.target.value } }))}>
            {options.voice_languages.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
          <small>The language the voice is made in - its accent. The lines are spoken in each series' own language
            (its Look tab): {c.name} speaks Danish in a Danish series, English in an English one, in this voice.</small></label>
      )}
      <div className="row mv-tools">
        {edit && <ProduceButton what={c.voice_made ? `another voice for ${c.name}, from the words` : `${c.name}'s voice, from the words`}
          reason={why} onClick={() => act(() => api(`${base}/voice/make`, { method: "POST" }))} />}
        {c.voice_clip && <PlayButton src={characterFile(c.id, c.voice_clip)} label={`${c.name}'s voice`} />}
        <span className="small faint">{what}</span>
      </div>
      {edit && (job ? <JobLine job={job} onStop={onStop} />
        : <>{why && !why.startsWith("A voice from words") && <div className="mv-why small">{why}</div>}
          <JobLine error={c.errors.voice} /></>)}
      {edit && (
        <div className="row mv-tools"><span className="small faint grow">Or a real person's voice - 5-20 seconds of one
          person speaking: a recording, a voice memo, a video:</span>
          <button type="button" className="btn small" disabled={sending || !!job} onClick={() => input.current?.click()}>
            <Upload size={14} /> {sending ? "Reading the clip" : c.voice_clip && !c.voice_made ? "Another clip" : "A real voice"}</button>
          <input ref={input} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) upload(f);
          }} />
        </div>
      )}
      {edit && c.shared && c.voice_clip && !c.voice_made && <div className="callout small">Shared: everyone who puts
        {" "}{c.name} in a series speaks with this voice - share a real voice only if that person is happy with it.</div>}
    </section>
  );
}

function AnchorSection({ c, act, edit, onStop }: { c: Character; act: Act; edit: boolean; onStop: () => void }) {
  const base = `/hub/api/characters/${c.id}`;
  const input = useRef<HTMLInputElement>(null);
  const [photo, setPhoto] = useState(false);
  const [sending, setSending] = useState(false);
  const own = c.own ?? [];
  const room = c.own_max - own.length;
  // 0.129.0: pictures of one's own - several at once, up to own_max; one used as it is, or four made from them all
  const add = async (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("photo", photo ? "true" : "false");
    setSending(true);
    await act(() => api(`${base}/own`, { form }), files.length > 1 ? "Your pictures are added" : "Your picture is added");
    setSending(false);
  };
  const pick = (file: string) => act(() => api(`${base}/anchor`, { body: { file } }));
  const castWhy = c.jobs.cast ? "Being made now"
    : c.look.trim() || own.length ? "" : "Describe how it looks first, or add pictures of your own";
  const from = own.length > 1 ? `your ${own.length} pictures` : "your picture";
  return (
    <div className="stack ch-section">
      <h3>1. The anchor</h3>
      <p className="small faint">One picture everything after it is made from - the whole figure, the face clearly seen.
        Make four from the words and choose one - or add pictures of your own (drawings, pictures from a chat, photos;
        up to {c.own_max}, half good ones too): use one as it is, or make four clean ones from them.</p>
      <div className="ch-anchor-row">
        {c.anchor ? <a href={characterFile(c.id, c.anchor)} target="_blank" rel="noreferrer">
          <img className="ch-anchor" src={characterFile(c.id, c.anchor)} alt={`${c.name}'s anchor`} /></a>
          : <div className="mv-pic-empty ch-anchor">No anchor yet</div>}
        {edit && (
          <div className="stack" style={{ gap: 8 }}>
            <ProduceButton what={own.length ? `four pictures to choose the anchor from, made from ${from}`
              : c.candidates.length ? "four more pictures to choose the anchor from" : "four pictures to choose the anchor from"}
              reason={castWhy} onClick={() => act(() => api(`${base}/cast`, { method: "POST" }))} />
            {c.jobs.cast ? <JobLine job={c.jobs.cast} error={c.errors.cast} onStop={edit ? onStop : undefined} />
              : castWhy ? <span className="mv-why small">{castWhy}</span>
              : own.length > 0 && <span className="small faint">Made from {from}{c.look.trim() ? " and the words" : ""}</span>}
            <button className="btn small" disabled={sending || room <= 0} onClick={() => input.current?.click()}
              title={room <= 0 ? `${c.own_max} pictures of your own at most - remove one first` : undefined}>
              <Upload size={14} /> {sending ? "Reading the pictures" : "Add pictures of your own"}</button>
            {room <= 0 && <span className="mv-why small">{c.own_max} at most - remove one first</span>}
            <label className="check small"><input type="checkbox" checked={photo} onChange={(e) => setPhoto(e.target.checked)} />
              They are photos of a real person (keeps it private)</label>
            <input ref={input} type="file" accept="image/*" multiple hidden onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              e.target.value = "";
              if (files.length) add(files);
            }} />
          </div>
        )}
      </div>
      {!c.jobs.cast && <JobLine error={c.errors.cast} />}
      {own.length > 0 && (
        <div className="stack ch-own">
          <div className="small"><b>Your pictures</b> <span className="faint">{own.length} of {c.own_max} - Produce
            Now makes four from them all; click one to use it as it is.</span></div>
          <div className="mv-pics">
            {own.map((v, i) => (
              <div key={v.file} className="ch-own-item">
                <button type="button" className={`mv-pic${v.file === c.anchor ? " chosen" : ""}`}
                  disabled={!edit} aria-pressed={v.file === c.anchor}
                  onClick={() => v.file !== c.anchor && pick(v.file)}
                  title={v.file === c.anchor ? "The anchor" : "Use it as it is: make it the anchor"}>
                  <img src={characterFile(c.id, v.file)} alt={`Your picture ${i + 1}`} loading="lazy" />
                  {v.file === c.anchor && <span className="mv-pic-mark"><Check size={13} /></span>}
                </button>
                {edit && <button type="button" className="link-btn small" disabled={!!c.jobs.cast}
                  onClick={() => act(() => api(`${base}/own/remove`, { body: { file: v.file } }))}>Remove</button>}
              </div>
            ))}
          </div>
        </div>
      )}
      {c.candidates.length > 0 && (
        <>
          {own.length > 0 && <div className="small"><b>Made to choose from</b></div>}
          <div className="mv-pics">
            {c.candidates.map((v) => (
              <button key={v.file} type="button" className={`mv-pic${v.file === c.anchor ? " chosen" : ""}`}
                disabled={!edit} aria-pressed={v.file === c.anchor}
                onClick={() => v.file !== c.anchor && pick(v.file)}
                title={v.file === c.anchor ? "The anchor" : "Make this the anchor"}>
                <img src={characterFile(c.id, v.file)} alt="" loading="lazy" />
                {v.file === c.anchor && <span className="mv-pic-mark"><Check size={13} /></span>}
              </button>
            ))}
          </div>
        </>
      )}
      {edit && c.candidates.length > 0 && <div className="small faint">Click a picture to make it the anchor.</div>}
    </div>
  );
}

function RecipeCell({ c, e, edit, busy, act }: { c: Character; e: RecipeEntry; edit: boolean; busy: boolean; act: Act }) {
  const base = `/hub/api/characters/${c.id}`;
  const p = e.picture;
  const making = c.jobs.pictures?.slot === e.slot;
  const waiting = !!c.jobs.pictures?.queued.includes(e.slot);
  return (
    <div className={`ch-cell${p && !p.keep ? " dropped" : ""}${e.state === "stale" ? " stale" : ""}`}>
      {p ? <a href={characterFile(c.id, p.file)} target="_blank" rel="noreferrer">
        <img src={characterFile(c.id, p.file)} alt={e.label} loading="lazy" /></a>
        : <div className="ch-cell-empty">Not made</div>}
      <div className="ch-cell-label" title={e.words}>{e.label}</div>
      <div className="row ch-cell-tags">
        {e.state === "stale" && <span className="tag mv-warn">old anchor</span>}
        {p?.check?.same === true && <span className="tag ok" title={p.check.why}>same</span>}
        {p?.check?.same === false && <span className="tag mv-warn" title={p.check.why}>not the same</span>}
        {p && !p.keep && <span className="tag">dropped</span>}
      </div>
      {e.error && <div className="small warn-text">{e.error}</div>}
      {edit && (
        <div className="row ch-cell-tools">
          {p && e.state === "fresh" && <button className="btn small quiet"
            onClick={() => act(() => api(`${base}/keep`, { body: { slot: e.slot, keep: !p.keep } }))}>
            {p.keep ? "Drop" : "Keep"}</button>}
          <ProduceButton what={p ? `a new "${e.label}"` : `"${e.label}"`}
            reason={making ? "Being made now" : waiting ? "Waiting its turn" : busy ? "Not now" : ""}
            onClick={() => act(() => api(`${base}/pictures`, { body: { slots: [e.slot] } }))} />
        </div>
      )}
      {(making || waiting) && <div className="mv-job row small"><Lamp state={making ? "run" : "wait"} size="sm" pulse={making} />
        <span>{making ? "Being made now" : "Waiting its turn"}</span></div>}
    </div>
  );
}

function PicturesSection({ c, options, act, edit, onStop }: { c: Character; options: CharacterOptions; act: Act;
  edit: boolean; onStop: (key: string) => void }) {
  const base = `/hub/api/characters/${c.id}`;
  const missing = c.recipe.filter((e) => e.state !== "fresh").length;
  const unchecked = c.recipe.some((e) => e.state === "fresh" && !e.picture?.check?.model);
  return (
    <div className="stack ch-section">
      <h3>2. Pictures</h3>
      <p className="small faint">24 pictures of the same character, each made from the anchor: turned round, up close with
        expressions (talking among them, for lip sync later), in poses, places and light. The training learns the
        character from what they share - drop any that is not the same character.</p>
      {edit && (
        <div className="row" style={{ flexWrap: "wrap" }}>
          <ProduceButton what={missing === 24 ? "the 24 pictures" : `the ${missing} missing pictures`}
            reason={c.jobs.pictures ? "Being made now" : missing ? "" : "All 24 are made"}
            onClick={() => act(() => api(`${base}/pictures`, { body: {} }))} />
          <button className="btn small" disabled={!options.can_check || !unchecked || !!c.jobs.check || !!c.jobs.pictures}
            title={options.can_check ? "The chat model compares each with the anchor" : "The chat model cannot see pictures"}
            onClick={() => act(() => api(`${base}/check`, { method: "POST" }))}>
            <ScanSearch size={14} /> Check them</button>
          <span className="small faint">{c.made} made · {c.kept} kept · {c.min_keep} at least, 20 or more is better</span>
        </div>
      )}
      <JobLine job={c.jobs.pictures} error={c.errors.pictures} onStop={edit ? () => onStop("pictures") : undefined} />
      <JobLine job={c.jobs.check} error={c.errors.check} onStop={edit ? () => onStop("check") : undefined} />
      <div className="ch-grid">
        {c.recipe.map((e) => <RecipeCell key={e.slot} c={c} e={e} edit={edit} busy={false} act={act} />)}
      </div>
    </div>
  );
}

function TrainingSection({ c, options, act, edit, reload }: { c: Character; options: CharacterOptions; act: Act;
  edit: boolean; reload: () => void }) {
  const base = `/hub/api/characters/${c.id}`;
  const t = c.training_view;
  const fitting = options.bases.filter((b) => b.ready);
  const [basePick, setBasePick] = useState("");
  const [steps, setSteps] = useState(1500);
  const works = !!t && TRAINING_WORKS.includes(t.run_state);
  const waiting = !!t && ["requested", "tonight"].includes(t.state);
  const train = () => act(() => api(`${base}/train`, { body: { base: basePick || null, steps } }),
    options.admin ? "The training is queued" : "Sent to the admin");
  const decide = async (when: string) => {
    if (await act(() => api(`${base}/decide`, { body: { when } }))) reload();
  };
  return (
    <div className="stack ch-section">
      <h3>3. Training and the LoRA</h3>
      {!options.training && <div className="callout small">This Hub has no LoRA training.</div>}
      <p className="small faint">The kept pictures, each with its recipe words as the caption, train a LoRA that answers to
        the trigger word. {options.admin ? "It holds the graphics card for an hour or more." :
        `The admin says when it runs - now, or tonight (${options.night}): it holds the graphics card for an hour or more.`}</p>
      {t && <div className="row small"><Lamp state={works ? "run" : t.run_state === "failed" ? "fault" : "off"} pulse={works} />
        <span className="grow">{trainingText(t, options.night)}</span></div>}
      {t && works && t.progress?.step && t.progress.total ? (
        <div className="ch-progress"><div style={{ width: `${Math.round((100 * t.progress.step) / t.progress.total)}%` }} /></div>
      ) : null}
      {options.admin && waiting && (
        <div className="row" style={{ flexWrap: "wrap" }}>
          <ProduceButton what="the training, now - the graphics card is busy for an hour or more" onClick={() => decide("now")} />
          {t?.state !== "tonight" && <button className="btn small" onClick={() => decide("tonight")}>Tonight</button>}
          <ConfirmButton className="btn small quiet" confirmText="Decline it?" onConfirm={() => decide("decline")}>Decline</ConfirmButton>
        </div>
      )}
      {edit && (works || waiting || t?.state === "declined") && (
        <div className="row"><ConfirmButton className="btn small quiet"
          confirmText={works ? "Stop the training?" : "Take it back?"}
          onConfirm={() => act(() => api(`${base}/training/stop`, { method: "POST" }))}>
          <CircleStop size={14} /> {works ? "Stop the training" : "Take it back"}</ConfirmButton></div>
      )}
      {edit && !works && !waiting && (
        <div className="row mv-lora-row">
          <label className="field grow"><span>Train on</span>
            <select className="select" value={basePick} onChange={(e) => setBasePick(e.target.value)}>
              <option value="">The one its picture model needs</option>
              {fitting.map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </select></label>
          <label className="field mv-strength"><span>Steps</span>
            <NumberDraft value={steps} min={250} max={6000} step={250} onSave={setSteps} /></label>
          {options.admin
            ? <ProduceButton what={`the LoRA${t ? " again" : ""}, trained on the kept pictures`} onClick={train}
              reason={reasonOf([c.kept < c.min_keep, `Keep at least ${c.min_keep} pictures first`],
                [!options.training, "This Hub has no LoRA training"], [!!c.jobs.pictures || !!c.jobs.check, "Not while pictures are made or checked"])} />
            : <button className="btn small primary" disabled={c.kept < c.min_keep || !options.training || !!c.jobs.pictures || !!c.jobs.check}
              title={c.kept < c.min_keep ? `Keep at least ${c.min_keep} pictures first` : undefined} onClick={train}>
              Ask the admin to train it{t ? " again" : ""}</button>}
        </div>
      )}
      {t && t.samples.length > 0 && (
        <div className="stack ch-samples">
          <div className="small faint">Sample pictures by step - choose the step where it looks most like {c.name},
            before it starts to copy the pictures (stiff poses, the same background).</div>
          {t.samples.map((s) => (
            <div key={s.step} className="ch-sample-row">
              <div className="ch-sample-step"><b>Step {s.step}</b>
                {edit && t.checkpoints.includes(s.step) && (
                  <button className="btn small" onClick={() => act(() => api(`${base}/use`, { body: { step: s.step } }),
                    `${c.name}'s LoRA is the one from step ${s.step}`)}>Use this step</button>)}
              </div>
              <div className="mv-pics">
                {s.files.map((f) => <a key={f} href={characterSample(c.id, f)} target="_blank" rel="noreferrer" className="mv-pic">
                  <img src={characterSample(c.id, f)} alt={`Step ${s.step}`} loading="lazy" /></a>)}
              </div>
            </div>
          ))}
        </div>
      )}
      {c.lora && <div className="callout small">{c.name}'s LoRA: <b>{c.lora_name || c.lora}</b> - add {c.name} to a series' cast
        (Movies, a series, Cast).</div>}
    </div>
  );
}
