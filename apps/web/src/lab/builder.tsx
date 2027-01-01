import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Chips, Entry, Part, Select, type Mood } from "../admin/parts";
import { count, number } from "../lib/show";
import { Message } from "../ui/layout";
import { at, go, words, type View } from "./lab";
import { Master, Masters } from "./masters";
import { Empty, Figure, Warnings, Words } from "./parts";
import { Records } from "./records";
import { Download, FileField, Problems, Tabs, useSend, type Trouble } from "./send";
import { label, language, LANGUAGES, tally } from "./words";

/** What the builder allows, which does not change while a page is open. */
export interface Rules { domains: Record<string, string>; tasks: Record<string, string>; languages: string[]; entity_labels: string[]; categories: string[]; statuses: string[]; upload_formats: Record<string, string>; upload_accept: string; export_formats: string[]; conflict_policies: Record<string, string> }
export interface Corpus { id: number; name: string; domain: string; description: string; source: string | null; default_lang: string | null; tasks: string[]; state: string; review_note: string | null; reviewed_by: string | null; reviewed_at: string | null; last_edited_at: string | null; latest_snapshot: number | null; records: number; by_status: Record<string, number> }
interface OneCorpus extends Corpus {
  uploads: { id: number; filename: string | null; format: string; records: number; created_by: string | null; created_at: string }[];
  snapshots: { id: number; number: number; documents: number; sha256: string; approved_by: string | null; approval_note: string | null; created_at: string }[];
}
interface Kind { count: number; sample: { id: number }[] }
interface Quality {
  ready_for_approval: boolean; blockers: string[]; warnings: string[]; missing: Record<string, number | Kind>; invalid: Record<string, number | Kind>; duplicates: { groups: number; conflicting_groups: number };
  by_language: Record<string, number>; by_category: Record<string, number>; by_label: Record<string, number>; label_by_language: Record<string, Record<string, number>>;
}
interface Seen extends Trouble { valid: boolean; report: { records: number; annotated: number; unannotated: number; repeated_in_file: number; warnings: string[] } }

export const TASKS: Record<string, string> = { ner: "foods, conditions and the rest", classification: "kind of text", langid: "language" };
const MOOD: Record<string, Mood | undefined> = { in_review: "fair", approved: "good", rejected: "bad" };
const marked = (c: Corpus) => (c.by_status.annotated ?? 0) + (c.by_status.reviewed ?? 0);
const SPOKEN = Object.entries(LANGUAGES);

// ── one corpus ──────────────────────────────────────────────

function Checked({ ask, corpus, of: q, mayEdit, reload }: { ask: View["ask"]; corpus: Corpus; of: Quality; mayEdit: boolean; reload: () => Promise<void> }) {
  const { busy, note, send } = useSend();
  const kinds = [...Object.entries(q.missing), ...Object.entries(q.invalid)].filter((k): k is [string, Kind] => typeof k[1] === "object");
  const labels = Object.keys(q.by_label).sort();
  return (
    <div class="card">
      <h2>Is it ready?</h2>
      {q.ready_for_approval ? <p class="note note--ok">Yes. Nothing stands in the way of a review.</p> : <div class="warn"><b>Not yet:</b><ul class="plain">{q.blockers.map((b) => <li key={b}>{b}</li>)}</ul></div>}
      {kinds.length > 0 && <Words label="What is missing or wrong" head={["Problem", "Texts", "For example"]} rows={kinds.map(([k, v]) => [words(k), v.count, v.sample.slice(0, 8).map((s) => `#${s.id}`).join(", ")])} />}
      {q.duplicates.groups > 0 && (
        <>
          <p class="quiet">{count(q.duplicates.groups, "text")} came more than once{q.duplicates.conflicting_groups > 0 && `, and ${q.duplicates.conflicting_groups} of them marked differently`}.</p>
          {mayEdit && <div class="actions"><button type="button" class="btn btn--sm" disabled={busy} onClick={() => void send(async () => { await ask("POST", `/v1/cm/corpora/${corpus.id}/resolve-duplicates`); await reload(); })}>Keep the best copy of each</button></div>}
          <Message note={note} />
        </>
      )}
      {Object.keys(q.by_language).length > 0 && <Words label="Texts by language" head={["Language", "Texts", ...labels.map(label)]} rows={Object.entries(q.by_language).map(([l, n]) => [language(l), number(n), ...labels.map((k) => number(q.label_by_language[l]?.[k] ?? 0))])} />}
      {Object.keys(q.by_category).length > 0 && <p class="quiet">Kinds of text: {tally(q.by_category)}.</p>}
      <Warnings of={q.warnings} />
    </div>
  );
}

function Approval({ view: { ask, can }, corpus: c, ready, reload }: { view: View; corpus: Corpus; ready: boolean; reload: () => Promise<void> }) {
  const [why, setWhy] = useState("");
  const { busy, note, detail, send } = useSend();
  const act = (step: string, body?: object) => void send(async () => { await ask("POST", `/v1/cm/corpora/${c.id}/${step}`, { body }); await reload(); });
  const blockers = (detail as { blockers?: string[] } | null)?.blockers;
  const open = (c.state === "draft" || c.state === "rejected") && can("write:datasets");
  if (!open && c.state !== "in_review") return null;
  return (
    <div class="card">
      <h2>Review</h2>
      {open ? <div class="actions"><button type="button" class="btn btn--primary" disabled={busy || !ready} onClick={() => act("submit")}>Submit for review</button></div>
        : !can("approve:corpora") ? <p class="warn">Waiting for a clinical reviewer.</p> : (
          <form class="form" aria-label="Review" onSubmit={(e) => { e.preventDefault(); act("approve", { note: why.trim() }); }}>
            <p class="quiet">It must be approved by someone other than the person who last changed it. Approval freezes a copy.</p>
            <div class="field"><label for="why">What was checked, and by whom</label><textarea id="why" required minLength={5} maxLength={2000} rows={2} value={why} onInput={(e) => setWhy(e.currentTarget.value)} /></div>
            <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Approve</button><button class="btn btn--danger" type="button" disabled={busy || why.trim().length < 5} onClick={() => act("reject", { note: why.trim() })}>Reject</button></div>
          </form>
        )}
      <Message note={note} />
      {blockers && <ul class="plain">{blockers.map((b) => <li key={b}>{b}</li>)}</ul>}
    </div>
  );
}

function Add({ ask, corpus: c, rules, reload }: { ask: View["ask"]; corpus: Corpus; rules: Rules; reload: () => Promise<void> }) {
  const [file, setFile] = useState<File | null>(null);
  const [lang, setLang] = useState("");
  const [from, setFrom] = useState("");
  const [seen, setSeen] = useState<Seen | null>(null);
  const { busy, note, detail, send } = useSend();
  const post = <T,>(path: string) => {
    const body = new FormData();
    body.set("file", file!, file!.name);
    if (lang) body.set("lang", lang);
    if (from.trim()) body.set("source", from.trim());
    return ask<T>("POST", `/v1/cm/corpora/${c.id}/${path}`, { body });
  };
  const refused = (detail as Trouble | null) ?? seen;
  return (
    <form class="card form" aria-label="Add a file" onSubmit={(e) => { e.preventDefault(); void send(async () => setSeen(await post<Seen>("inspect"))); }}>
      <h2>Add a file</h2>
      <p class="quiet">It is looked at first, and nothing is stored until you add it. A file that identifies anybody is refused whole.{c.state === "approved" && " Adding one withdraws the approval."}</p>
      <FileField id="file" label="File" accept={rules.upload_accept} onPick={(f) => { setFile(f); setSeen(null); }} />
      <Select label="Texts without a language are in" options={[["", c.default_lang ? `${language(c.default_lang)}, as for all of these` : "Not known"], ...SPOKEN]} value={lang} onPick={(l) => { setLang(l); setSeen(null); }} />
      <div class="field"><label for="from">Where they came from</label><input id="from" type="text" maxLength={120} value={from} onInput={(e) => setFrom(e.currentTarget.value)} /></div>
      <details><summary>Kinds of file</summary><ul class="plain">{Object.entries(rules.upload_formats).map(([k, how]) => <li key={k}><b>{k}</b>: {how}</li>)}</ul></details>
      <Message note={note} />
      <Problems of={refused} />
      {seen && <><div class="tiles"><Figure label="Texts">{number(seen.report.records)}</Figure><Figure label="Marked">{number(seen.report.annotated)}</Figure><Figure label="Not marked">{number(seen.report.unannotated)}</Figure><Figure label="Repeated">{number(seen.report.repeated_in_file)}</Figure></div><Warnings of={seen.report.warnings} /></>}
      <div class="actions">
        <button class={`btn ${seen?.valid ? "" : "btn--primary"}`} type="submit" disabled={busy}>{busy && !seen ? "Looking…" : "Look at the file"}</button>
        {seen?.valid && <button class="btn btn--primary" type="button" disabled={busy} onClick={() => void send(async () => { await post("uploads"); await reload(); })}>{busy ? "Adding…" : "Add it"}</button>}
      </div>
    </form>
  );
}

function One({ view, rules }: { view: View; rules: Rules }) {
  const { ask, can, id } = view;
  const from = useLoaded(() => Promise.all([ask<OneCorpus>("GET", `/v1/cm/corpora/${id}`), ask<Quality>("GET", `/v1/cm/corpora/${id}/quality`)]), id, 86_400_000);
  const mayEdit = can("write:datasets");
  const mayRead = can("read:dataset_rows");
  return (
    <>
      <a class="link" href="#builder">All corpora</a>
      <Part from={from}>
        {([c, q]) => (
          <>
            <h1 style={{ fontSize: "30px" }}>{c.name}</h1>
            <p class="quiet"><span class={`pill ${MOOD[c.state] ? `pill--${MOOD[c.state]}` : ""}`}>{words(c.state)}</span> {words(c.domain)}{c.source && ` · from ${c.source}`}{c.default_lang && ` · ${language(c.default_lang)}`} · each text needs: {c.tasks.map((t) => TASKS[t] ?? t).join("; ")}</p>
            {c.description && <p class="lead">{c.description}</p>}
            {c.state === "rejected" && c.review_note && <p class="note note--err">Rejected by {c.reviewed_by ?? "a reviewer"}: {c.review_note}</p>}
            {c.state === "approved" && <p class="note note--ok">Approved by {c.reviewed_by ?? "a reviewer"}, {at(c.reviewed_at)}. Copy {c.latest_snapshot} is frozen. Any change here withdraws the approval, and master datasets keep their copy.</p>}
            <div class="tiles"><Figure label="Texts">{number(c.records)}</Figure><Figure label="Marked">{number(marked(c))}</Figure><Figure label="Not marked">{number(c.by_status.unannotated ?? 0)}</Figure><Figure label="Rejected">{number(c.by_status.rejected ?? 0)}</Figure></div>
            <Checked ask={ask} corpus={c} of={q} mayEdit={mayEdit} reload={from.reload} />
            <Approval view={view} corpus={c} ready={q.ready_for_approval} reload={from.reload} />
            {mayRead && c.records > 0 && <Records ask={ask} corpus={c.id} rules={rules} mayEdit={mayEdit} onChange={from.reload} />}
            {mayEdit && <Add key={c.uploads.length} ask={ask} corpus={c} rules={rules} reload={from.reload} />}
            {c.uploads.length > 0 && <><h2>Files, as they came</h2><div class="list">{c.uploads.map((u) => (
              <div key={u.id} class="entry">
                <Entry title={u.filename ?? "file"} mark={count(u.records, "text")}>{u.format} · {u.created_by ?? "unknown"}, {at(u.created_at)}</Entry>
                {mayRead && <Download view={view} path={`/v1/cm/corpora/${c.id}/uploads/${u.id}/original`} name={`corpus${c.id}-upload${u.id}-original.jsonl.gz`} label="Get the original" />}
              </div>))}</div></>}
            {c.snapshots.length > 0 && <><h2>Approved copies</h2><Words label="Approved copies" head={["Copy", "Texts", "Approved by", "Note", "When"]} rows={c.snapshots.map((s) => [s.number, number(s.documents), s.approved_by ?? "", s.approval_note ?? "", at(s.created_at)])} /></>}
          </>
        )}
      </Part>
    </>
  );
}

// ── all of them ─────────────────────────────────────────────

function Create({ ask, rules }: { ask: View["ask"]; rules: Rules }) {
  const [domain, setDomain] = useState(Object.keys(rules.domains)[0] ?? "");
  const [lang, setLang] = useState("");
  const [tasks, setTasks] = useState(Object.keys(rules.tasks));
  const { busy, note, send, say } = useSend();
  function create(event: Event) {
    event.preventDefault();
    if (!tasks.length) { say("Choose what each text needs."); return; }
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const typed = (name: string) => String(form.get(name)).trim();
    void send(async () => go(`builder/c${(await ask<{ id: number }>("POST", "/v1/cm/corpora", { body: { name: typed("name"), domain, description: typed("description"), source: typed("source") || null, default_lang: lang || null, tasks } })).id}`));
  }
  return (
    <form class="card form" aria-label="New corpus" onSubmit={create}>
      <h2>New corpus</h2>
      <div class="field"><label for="name">Name</label><input id="name" name="name" type="text" required minLength={2} maxLength={160} placeholder="e.g. Chichewa community talks, Zomba" /></div>
      <Select label="Kind" options={Object.entries(rules.domains)} value={domain} onPick={setDomain} />
      <Select label="Language of all its texts" options={[["", "Each text says its own"], ...rules.languages.map((l): [string, string] => [l, language(l)])]} value={lang} onPick={setLang} />
      <div class="field"><label for="source">Where the texts come from</label><input id="source" name="source" type="text" maxLength={300} /></div>
      <div class="field"><label for="description">Who collects and marks them</label><textarea id="description" name="description" rows={2} maxLength={2000} /></div>
      <fieldset class="columns"><legend>Each text needs its</legend>{Object.keys(rules.tasks).map((t) => <label key={t} class="check"><input type="checkbox" checked={tasks.includes(t)} onChange={(e) => setTasks(e.currentTarget.checked ? [...tasks, t] : tasks.filter((x) => x !== t))} />{TASKS[t] ?? t}</label>)}</fieldset>
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Create corpus</button></div>
    </form>
  );
}

function All({ view: { ask, can }, rules }: { view: View; rules: Rules }) {
  const [state, setState] = useState("");
  const from = useLoaded(() => ask<Corpus[]>("GET", `/v1/cm/corpora${state && `?state=${state}`}`), state);
  return (
    <>
      <h1 style={{ fontSize: "30px" }}>Corpus builder</h1>
      <p class="lead">Keep each kind of text in its own corpus. Add files, mark the texts, fix what the check finds, and have a reviewer approve it. Approved ones can be merged into a master dataset. Nothing is trained here.</p>
      <Chips label="State" options={[["", "All"], ["draft", "Draft"], ["in_review", "In review"], ["approved", "Approved"], ["rejected", "Rejected"]]} value={state} onPick={setState} />
      <Part from={from}>
        {(all) => all.length ? <div class="list">{all.map((c) => <Entry key={c.id} title={<a href={`#builder/c${c.id}`}>{c.name}</a>} mark={words(c.state)} mood={MOOD[c.state]}>{words(c.domain)} · {count(c.records, "text")}, {number(marked(c))} marked{c.last_edited_at && <><br />Changed {at(c.last_edited_at)}</>}</Entry>)}</div>
          : <Empty title="None here">{can("write:datasets") ? "Create one below, then add a file to it." : "A data scientist can create one."}</Empty>}
      </Part>
      {can("write:datasets") && <Create ask={ask} rules={rules} />}
    </>
  );
}

export function BuilderPage(view: View) {
  const from = useLoaded(() => view.ask<Rules>("GET", "/v1/cm/info"), null, 86_400_000);
  const [kind, id] = /^([cm])(\d+)$/.exec(view.id)?.slice(1) ?? [];
  const masters = kind === "m" || view.id === "masters";
  const one = { ...view, id: id ?? "" };
  return (
    <section>
      <Tabs label="Corpus builder" tabs={[["builder", "Corpora"], ["builder/masters", "Master datasets"]]} open={masters ? "builder/masters" : "builder"} />
      <Part from={from}>
        {(rules) => kind === "c" ? <One key={id} view={one} rules={rules} /> : kind === "m" ? <Master key={id} view={one} rules={rules} /> : masters ? <Masters view={one} rules={rules} /> : <All view={one} rules={rules} />}
      </Part>
    </section>
  );
}
