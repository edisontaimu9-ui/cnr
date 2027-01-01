import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Entry, Part, Select } from "../admin/parts";
import { count, day, number } from "../lib/show";
import { Message } from "../ui/layout";
import { at, go, type View } from "./lab";
import { NlpModel, NlpModels } from "./nlp-models";
import { NlpRun, NlpRuns } from "./nlp-runs";
import { Empty, Figure, Warnings, Words } from "./parts";
import { NumberField, numberIn, Settings, Tick } from "./pick";
import { Download, FileField, keep, Problems, Tabs, useSend, type Trouble } from "./send";
import { label, language, LANGUAGES, tally } from "./words";

interface Report { source_format: string; documents: number; entities: number; duplicates_removed: number; by_language: Record<string, number>; by_label: Record<string, number>; by_category: Record<string, number>; label_by_language: Record<string, Record<string, number>>; warnings: string[] }
interface Version { version: number; documents: number; entities: number; sha256: string; approval_ref: string; created_by: string | null; created_at: string; report: Report }
interface Corpus { id: number; name: string; description: string; created_by: string | null; versions: Version[] }
interface Formats { formats: Record<string, string>; rules: string[] }
interface Limits { minimums: { examples_per_label: number; documents: number; trial_examples_per_label: number; trial_documents: number; documents_per_class_text_models: number } }

const SPOKEN = Object.entries(LANGUAGES);

function ReportView({ of: r, name }: { of: Report; name: string }) {
  const kinds = Object.keys(r.by_label).sort();
  return (
    <>
      <div class="tiles"><Figure label="Texts">{number(r.documents)}</Figure><Figure label="Things marked">{number(r.entities)}</Figure>{r.duplicates_removed > 0 && <Figure label="Repeats removed">{number(r.duplicates_removed)}</Figure>}</div>
      <Words label={`Languages in ${name}`} head={["Language", "Texts", ...kinds.map(label)]} rows={Object.entries(r.by_language).map(([l, n]) => [language(l), number(n), ...kinds.map((k) => number(r.label_by_language[l]?.[k] ?? 0))])} />
      {Object.keys(r.by_category).length > 0 && <p class="quiet">Kinds of text: {tally(r.by_category)}.</p>}
      <Warnings of={r.warnings} />
    </>
  );
}

// ── tools for the people who mark the texts ─────────────────

function Tools({ view }: { view: View }) {
  const [file, setFile] = useState<File | null>(null);
  const [lang, setLang] = useState("");
  const [done, setDone] = useState("");
  const { busy, note, send } = useSend();
  const guess = async () => {
    const body = new FormData();
    body.set("file", file!, file!.name);
    if (lang) body.set("lang", lang);
    const made = await view.file("POST", "/v1/nlp/corpora/prelabel", body);
    const hidden = ((await made.text()).match(/identifiers removed:/g) ?? []).length;
    keep(made, "cnr-nlp-prelabel.csv");
    setDone(hidden ? `Done. Something that identifies a person was replaced in ${count(hidden, "line")}. Search the notes column for "identifiers removed" and check those.` : "Done. Nothing in it identifies a person.");
  };
  return (
    <div class="card">
      <h2>Prepare a file</h2>
      <p class="quiet">A blank sheet with example rows, for speakers to fill in. Delete the examples before you upload it.</p>
      <Download view={view} path="/v1/nlp/corpora/template" name="cnr-nlp-annotation-template.csv" label="Get the blank sheet" />
      {view.can("run:nlp") && (
        <form class="form" aria-label="Mark a first guess" onSubmit={(e) => { e.preventDefault(); setDone(""); void send(guess); }}>
          <p class="quiet">Or give it plain texts or a document, and get a sheet with the engine's guesses to correct. What identifies a person is replaced. Nothing is stored.</p>
          <FileField id="plain" label="Text or document" accept=".txt,.csv,.docx,.pptx,.odt,.pdf,.html,.htm,.md" onPick={setFile} />
          <Select label="Language of the text" options={[["", "Guess it"], ["en+ny", "English and Chichewa, by sentence"], ...SPOKEN]} value={lang} onPick={setLang} />
          <Message note={note ?? (done ? { kind: "ok", text: done } : null)} />
          <div class="actions"><button class="btn" type="submit" disabled={busy}>{busy ? "Marking…" : "Get a first guess"}</button></div>
        </form>
      )}
    </div>
  );
}

// ── upload: look first, then store ──────────────────────────

function Upload({ view: { ask }, corpus, onDone }: { view: View; corpus?: Corpus; onDone: (id: number) => void }) {
  const guide = useLoaded(() => ask<Formats>("GET", "/v1/nlp/corpora/format"), null, 86_400_000);
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState("auto");
  const [lang, setLang] = useState("");
  const [names, setNames] = useState("");
  const [seen, setSeen] = useState<(Trouble & { valid: boolean; report: Report }) | null>(null);
  const { busy, note, detail, send } = useSend();

  function form(): FormData {
    const body = new FormData();
    body.set("file", file!, file!.name);
    body.set("format", format);
    if (lang) body.set("lang", lang);
    if (names.trim()) body.set("label_map", names.trim());
    return body;
  }
  const look = () => send(async () => setSeen(await ask("POST", "/v1/nlp/corpora/inspect", { body: form() })));
  function store(event: Event) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget as HTMLFormElement);
    const body = form();
    for (const name of ["name", "description", "approval_ref"]) if (typed.has(name)) body.set(name, String(typed.get(name)).trim());
    void send(async () => onDone((await ask<{ id: number }>("POST", corpus ? `/v1/nlp/corpora/${corpus.id}/versions` : "/v1/nlp/corpora", { body })).id));
  }
  return (
    <div class="card">
      <h2>{corpus ? "Add a version" : "Upload marked texts"}</h2>
      <form class="form" aria-label="Look at the file" onSubmit={(e) => { e.preventDefault(); void look(); }}>
        <p class="quiet">Step 1 only looks at the file. Nothing is stored.</p>
        <FileField id="marked" label="Marked file" accept=".jsonl,.ndjson,.json,.csv,.bio,.iob,.iob2,.conll,.spacy,.zip" onPick={(f) => { setFile(f); setSeen(null); }} />
        <Select label="Texts without a language are in" options={[["", "Nothing. Refuse the file"], ...SPOKEN]} value={lang} onPick={(l) => { setLang(l); setSeen(null); }} />
        <Settings>
          <Select label="Format" options={[["auto", "Tell it from the file name"], ...Object.keys(guide.data?.formats ?? {}).map((f): [string, string] => [f, f])]} value={format} onPick={(f) => { setFormat(f); setSeen(null); }} />
          <div class="field"><label for="names">Rename labels from another dataset</label><textarea id="names" rows={2} spellcheck={false} placeholder='{"FOOD_ITEM": "FOOD", "PER": ""}' value={names} onInput={(e) => { setNames(e.currentTarget.value); setSeen(null); }} /></div>
          {guide.data && <ul class="plain">{Object.entries(guide.data.formats).map(([f, how]) => <li key={f}><b>{f}</b>: {how}</li>)}{guide.data.rules.map((r) => <li key={r}>{r}</li>)}</ul>}
        </Settings>
        <div class="actions"><button class={`btn ${seen?.valid ? "" : "btn--primary"}`} type="submit" disabled={busy}>{busy && !seen ? "Looking…" : "Look at the file"}</button></div>
      </form>
      <Message note={note} />
      <Problems of={(detail as Trouble | null) ?? (seen && !seen.valid ? seen : null)} />
      {seen?.valid && (
        <form class="form" aria-label="Store it" onSubmit={store}>
          <h3>Step 2: store it</h3>
          <ReportView of={seen.report} name="the file" />
          {!corpus && <>
            <div class="field"><label for="name">Name</label><input id="name" name="name" type="text" required minLength={2} maxLength={160} placeholder="e.g. Clinical notes, Zomba pilot" /></div>
            <div class="field"><label for="description">Where the texts came from, and who marked them</label><textarea id="description" name="description" rows={2} maxLength={2000} /></div>
          </>}
          <div class="field"><label for="approval_ref">Approval reference</label><input id="approval_ref" name="approval_ref" type="text" required minLength={5} maxLength={300} placeholder="Ethics approval or data-sharing agreement" /></div>
          <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Storing…" : "Store it"}</button></div>
        </form>
      )}
    </div>
  );
}

// ── training ────────────────────────────────────────────────

function Train({ ask, corpus, limits: { minimums: m } }: { ask: View["ask"]; corpus: Corpus; limits: Limits }) {
  const [task, setTask] = useState("ner");
  const [version, setVersion] = useState(String(corpus.versions[0]!.version));
  const { busy, note, send } = useSend();
  function start(event: Event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const body = { task, corpus_id: corpus.id, version: Number(version), trial: form.has("trial"), test_size: numberIn(form, "test_size"), val_size: numberIn(form, "val_size"), seed: numberIn(form, "seed"), ...(task === "ner" && { n_iter: numberIn(form, "n_iter"), dropout: numberIn(form, "dropout") }) };
    void send(async () => go(`corpora/run-${(await ask<{ id: number }>("POST", "/v1/nlp/training", { body })).id}`));
  }
  return (
    <form class="card form" aria-label="Train on it" onSubmit={start}>
      <h2>Train on it</h2>
      <p class="quiet">The model is scored on texts kept apart, beside the rule engine on the same texts.</p>
      <Select label="Learn to" options={[["ner", "Find foods, conditions and the rest"], ["langid", "Tell the language"], ["classify", "Tell the kind of text"]]} value={task} onPick={setTask} />
      <Select label="Version" options={corpus.versions.map((v) => [String(v.version), `${v.version} (${number(v.documents)} texts)`])} value={version} onPick={setVersion} />
      <p class="quiet">{task === "ner" ? `It needs ${m.documents} texts, and ${m.examples_per_label} examples of every label in them.` : `It needs ${m.documents} texts, and ${m.documents_per_class_text_models} of every class.`}</p>
      <Tick name="trial" label={`Only try it out, with ${m.trial_documents} texts or more. The result can't be used`} on={false} />
      <Settings>
        <div class="form form--inline">
          {task === "ner" && <><NumberField name="n_iter" label="Passes over the texts" value={30} min={5} max={100} /><NumberField name="dropout" label="Dropout" value={0.2} min={0} max={0.5} step="any" /></>}
          <NumberField name="test_size" label="Share kept for the test" value={0.2} min={0.1} max={0.4} step="any" />
          <NumberField name="val_size" label="Share for choosing the best pass" value={0.1} min={0} max={0.3} step="any" />
          <NumberField name="seed" label="Random seed" value={1} min={0} max={2147483647} />
        </div>
      </Settings>
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Starting…" : "Start training"}</button></div>
    </form>
  );
}

/** Training on a machine with a graphics card, then bringing the results back. */
function Elsewhere({ view, corpus }: { view: View; corpus: Corpus }) {
  const [version, setVersion] = useState(String(corpus.versions[0]!.version));
  const [results, setResults] = useState<File | null>(null);
  const [model, setModel] = useState<File | null>(null);
  const { busy, note, send } = useSend();
  function bring(event: Event) {
    event.preventDefault();
    const body = new FormData();
    body.set("corpus_id", String(corpus.id));
    body.set("version", version);
    body.set("results", results!, results!.name);
    if (model) body.set("model", model, model.name);
    void send(async () => go(`corpora/run-${(await view.ask<{ id: number }>("POST", "/v1/nlp/training/import", { body })).id}`));
  }
  return (
    <details class="card">
      <summary>Train on another machine</summary>
      <form class="form" aria-label="Bring results back" onSubmit={bring}>
        <p class="quiet">For large models. Get the texts, run <code>training/train_ner_gpu.py</code> on a machine with a graphics card, and bring the results back. They must name this version, and the verdicts are worked out again here.</p>
        <Select label="Version to train on" options={corpus.versions.map((v) => [String(v.version), String(v.version)])} value={version} onPick={setVersion} />
        <Download view={view} path={`/v1/nlp/training/export/${corpus.id}?version=${version}`} name={`corpus${corpus.id}-v${version}.jsonl.gz`} label="Get the texts" />
        <FileField id="results" label="results.json" accept=".json" onPick={setResults} />
        <FileField id="model-file" label="ner_model.zip, needed to register the model" accept=".zip" onPick={setModel} optional />
        <Message note={note} />
        <div class="actions"><button class="btn" type="submit" disabled={busy}>{busy ? "Bringing…" : "Bring them back"}</button></div>
      </form>
    </details>
  );
}

// ── pages ───────────────────────────────────────────────────

function OneCorpus({ view }: { view: View }) {
  const { ask, can, id } = view;
  const from = useLoaded(() => Promise.all([ask<Corpus>("GET", `/v1/nlp/corpora/${id}`), can("write:experiments") ? ask<Limits>("GET", "/v1/nlp/training/limits") : null]), id);
  return (
    <>
      <a class="link" href="#corpora">All marked texts</a>
      <Part from={from}>
        {([c, limits]) => (
          <>
            <h1 style={{ fontSize: "30px" }}>{c.name}</h1>
            {c.description && <p class="lead">{c.description}</p>}
            {c.versions.map((v, i) => (
              <details key={v.version} class="card" open={i === 0}>
                <summary>Version {v.version}: {count(v.documents, "text")}</summary>
                <p class="quiet">{v.created_by ?? "unknown"}, {at(v.created_at)} · Approval: {v.approval_ref} · <code>{v.sha256.slice(0, 12)}…</code></p>
                <ReportView of={v.report} name={`version ${v.version}`} />
              </details>
            ))}
            {limits && c.versions.length > 0 && <><Train ask={ask} corpus={c} limits={limits} /><Elsewhere view={view} corpus={c} /></>}
            {can("write:datasets") && <Upload key={c.versions.length} view={view} corpus={c} onDone={() => void from.reload()} />}
          </>
        )}
      </Part>
    </>
  );
}

function AllCorpora({ view }: { view: View }) {
  const from = useLoaded(() => view.ask<{ id: number; name: string; versions: number; created_by: string | null; created_at: string }[]>("GET", "/v1/nlp/corpora"));
  return (
    <>
      <h1 style={{ fontSize: "30px" }}>Text training</h1>
      <p class="warn">Texts that people have marked, to train and test models. A file that identifies anybody is refused whole.</p>
      <Part from={from}>
        {(all) => all.length ? <div class="list">{all.map((c) => <Entry key={c.id} title={<a href={`#corpora/${c.id}`}>{c.name}</a>} mark={count(c.versions, "version")}>{c.created_by ?? "unknown"}, {day(c.created_at)}</Entry>)}</div>
          : <Empty title="No marked texts yet">{view.can("write:datasets") ? "Get the blank sheet, have speakers fill it in, and upload it below." : "A data scientist can upload them."}</Empty>}
      </Part>
      <Tools view={view} />
      {view.can("write:datasets") && <Upload view={view} onDone={(id) => go(`corpora/${id}`)} />}
    </>
  );
}

export function CorporaPage(view: View) {
  const [kind, id] = /^(?:(run|model)-)?(\d+)$/.exec(view.id)?.slice(1) ?? [];
  const one = { ...view, id: id ?? "" };
  const tabs: [string, string][] = [["corpora", "Marked texts"], ...(view.can("read:experiments") ? [["corpora/runs", "Training runs"] as [string, string]] : []), ...(view.can("read:models") ? [["corpora/models", "Models"] as [string, string]] : [])];
  const open = kind === "run" || view.id === "runs" ? "corpora/runs" : kind === "model" || view.id === "models" ? "corpora/models" : "corpora";
  return (
    <section>
      <Tabs label="Text training" tabs={tabs} open={open} />
      {kind === "run" ? <NlpRun key={id} view={one} /> : kind === "model" ? <NlpModel key={id} view={one} /> : view.id === "runs" ? <NlpRuns view={one} /> : view.id === "models" ? <NlpModels view={one} />
        : id ? <OneCorpus key={id} view={one} /> : <AllCorpora view={view} />}
    </section>
  );
}
