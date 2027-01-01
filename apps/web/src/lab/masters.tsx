import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Entry, Part, Select } from "../admin/parts";
import { count, number } from "../lib/show";
import { Message } from "../ui/layout";
import { TASKS, type Corpus, type Rules } from "./builder";
import { at, go, words, type View } from "./lab";
import { Empty, Figure, Warnings, Words } from "./parts";
import { NumberField, numberIn, Tick } from "./pick";
import { keep, useSend } from "./send";
import { language, tally } from "./words";

interface Clash { fields: string[]; corpora: string[]; records: [number, number][] }
interface Report { records_in: number; records_out: number; duplicates_merged: number; conflicts: number; conflict_policy: string; records_left_out_for_conflict: number; conflict_sample: Clash[]; by_language: Record<string, number>; by_category: Record<string, number>; by_label: Record<string, number>; by_domain: Record<string, number>; task_ready: Record<string, number> }
interface Row { id: number; name: string; version: number; records: number; sha256: string; note: string | null; sources: { corpus_id: number; name: string; snapshot_number: number; snapshot_sha256: string }[]; created_by: string | null; created_at: string }
interface Split { records: number; excluded_total: number; excluded: Record<string, number>; classes: Record<string, number>; by_split: Record<string, number>; warnings: string[] }

const Clashes = ({ of }: { of: Clash[] }) => <Words label="Texts marked differently" head={["What differs", "Corpora", "Texts"]} rows={of.map((c) => [c.fields.join(", "), c.corpora.join(", "), c.records.map(([corpus, id]) => `${corpus}:${id}`).join(", ")])} />;

function ReportView({ of: r }: { of: Report }) {
  return (
    <>
      <div class="tiles"><Figure label="Texts" note={`from ${number(r.records_in)}`}>{number(r.records_out)}</Figure><Figure label="Repeats merged">{number(r.duplicates_merged)}</Figure><Figure label="Marked differently" note={`${number(r.records_left_out_for_conflict)} texts left out`}>{number(r.conflicts)}</Figure></div>
      <p class="quiet">Languages: {tally(r.by_language, language)}. Kinds: {tally(r.by_category)}. Marks: {tally(r.by_label)}.<br />Ready to teach: {Object.entries(r.task_ready).map(([t, n]) => `${TASKS[t] ?? t} ${number(n)}`).join("; ")}.</p>
      {r.conflicts > 0 && <Clashes of={r.conflict_sample} />}
    </>
  );
}

function Merge({ ask, rules, ready }: { ask: View["ask"]; rules: Rules; ready: Corpus[] }) {
  const [chosen, setChosen] = useState<number[]>([]); // in the order they were ticked: the first wins
  const [policy, setPolicy] = useState(Object.keys(rules.conflict_policies)[0] ?? "");
  const [seen, setSeen] = useState<Report | null>(null);
  const { busy, note, detail, send } = useSend();
  const clashes = (detail as { conflicts?: Clash[] } | null)?.conflicts;
  function run(form: HTMLFormElement, build: boolean) {
    if (!form.reportValidity()) return;
    const typed = new FormData(form);
    const body = { name: String(typed.get("name")).trim(), corpus_ids: chosen, on_conflict: policy, note: String(typed.get("note")).trim() || null };
    setSeen(null);
    void send(async () => {
      if (build) go(`builder/m${(await ask<{ id: number }>("POST", "/v1/cm/masters", { body, wait: 120_000 })).id}`);
      else setSeen((await ask<{ report: Report }>("POST", "/v1/cm/masters/preview", { body, wait: 120_000 })).report);
    });
  }
  if (!ready.length) return <Empty title="Nothing to merge yet">A corpus must be approved by a reviewer first.</Empty>;
  return (
    <form class="card form" aria-label="Merge" onSubmit={(e) => { e.preventDefault(); run(e.currentTarget, false); }}>
      <h2>Merge approved corpora</h2>
      <fieldset class="columns">
        <legend>Corpora, the most trusted first</legend>
        {ready.map((c) => { const i = chosen.indexOf(c.id); return <label key={c.id} class="check"><input type="checkbox" checked={i >= 0} onChange={(e) => { setSeen(null); setChosen(e.currentTarget.checked ? [...chosen, c.id] : chosen.filter((x) => x !== c.id)); }} />{i >= 0 && `${i + 1}. `}{c.name} ({number(c.records)})</label>; })}
      </fieldset>
      <div class="field"><label for="name">Name. A name in use gets a new version</label><input id="name" name="name" type="text" required minLength={2} maxLength={120} defaultValue="cnr-nutrition-master" /></div>
      <Select label="When they marked a text differently" options={Object.entries(rules.conflict_policies)} value={policy} onPick={(p) => { setPolicy(p); setSeen(null); }} />
      <div class="field"><label for="note">Why it is built</label><input id="note" name="note" type="text" maxLength={2000} /></div>
      <Message note={note} />
      {clashes && <Clashes of={clashes} />}
      {seen && <><h3>What it would hold</h3><ReportView of={seen} /></>}
      <div class="actions">
        <button class={`btn ${seen ? "" : "btn--primary"}`} type="submit" disabled={busy || !chosen.length}>{busy ? "Working…" : "Try it first"}</button>
        <button class={`btn ${seen ? "btn--primary" : ""}`} type="button" disabled={busy || !chosen.length} onClick={(e) => run(e.currentTarget.form!, true)}>Build it</button>
      </div>
    </form>
  );
}

export function Masters({ view: { ask, can }, rules }: { view: View; rules: Rules }) {
  const from = useLoaded(() => Promise.all([ask<Row[]>("GET", "/v1/cm/masters"), ask<Corpus[]>("GET", "/v1/cm/corpora?state=approved")]));
  return (
    <>
      <h1 style={{ fontSize: "30px" }}>Master datasets</h1>
      <p class="lead">Each one merges the approved copies of the corpora you choose. A text in several of them becomes one row. Nothing is trained, and the corpora do not change.</p>
      <Part from={from}>
        {([all, ready]) => (
          <>
            {all.length ? <div class="list">{all.map((m) => <Entry key={m.id} title={<a href={`#builder/m${m.id}`}>{m.name}, version {m.version}</a>} mark={count(m.records, "text")}>{m.sources.map((s) => s.name).join(", ")}<br />{m.created_by ?? "unknown"}, {at(m.created_at)}</Entry>)}</div> : <p class="quiet">None built yet.</p>}
            {can("write:datasets") && <Merge ask={ask} rules={rules} ready={ready} />}
          </>
        )}
      </Part>
    </>
  );
}

// ── one of them, to take away ───────────────────────────────

function Export({ view, of: m, rules }: { view: View; of: Row; rules: Rules }) {
  const [format, setFormat] = useState(rules.export_formats[0] ?? "csv");
  const { busy, note, send } = useSend();
  return (
    <form class="card form" aria-label="Get all of it" onSubmit={(e) => {
      e.preventDefault();
      const safe = new FormData(e.currentTarget).has("safe");
      void send(async () => keep(await view.file("GET", `/v1/cm/masters/${m.id}/export?format=${format}${safe ? "&spreadsheet_safe=true" : ""}`), `${m.name}-v${m.version}.${format}`));
    }}>
      <h2>Get all of it</h2>
      <Select label="File format" options={rules.export_formats.map((f) => [f, f.toUpperCase()])} value={format} onPick={setFormat} />
      {format === "csv" && <Tick name="safe" label="Safe to open in a spreadsheet. Puts an apostrophe before texts that start like a formula" on={false} />}
      <Message note={note} />
      <div class="actions"><button class="btn" type="submit" disabled={busy}>{busy ? "Getting it…" : "Download"}</button></div>
    </form>
  );
}

function ForTask({ view, of: m, rules }: { view: View; of: Row; rules: Rules }) {
  const [task, setTask] = useState("ner");
  const [format, setFormat] = useState("jsonl");
  const [seen, setSeen] = useState<Split | null>(null);
  const { busy, note, send } = useSend();
  function run(form: HTMLFormElement, take: boolean) {
    if (!form.reportValidity()) return;
    const typed = new FormData(form);
    const q = new URLSearchParams({ test_size: String(numberIn(typed, "test_size")), val_size: String(numberIn(typed, "val_size")), seed: String(numberIn(typed, "seed")), include_mixed: String(typed.has("include_mixed")) });
    const path = `/v1/cm/masters/${m.id}/tasks/${task}`;
    void send(async () => {
      if (take) keep(await view.file("GET", `${path}/export?format=${format}&${q}`), `${m.name}-v${m.version}-${task}.${format}`);
      else setSeen(await view.ask<Split>("GET", `${path}/summary?${q}`));
    });
  }
  return (
    <form class="card form" aria-label="Get it for one task" onSubmit={(e) => { e.preventDefault(); run(e.currentTarget, false); }}>
      <h2>Get it for one task</h2>
      <p class="quiet">Split for training, choosing and testing. The same settings always give the same file. A file of marks in JSONL can be uploaded under <a href="#corpora">Text training</a>.</p>
      <Select label="To teach" options={Object.keys(rules.tasks).map((t) => [t, TASKS[t] ?? t])} value={task} onPick={(t) => { setTask(t); setSeen(null); }} />
      <Select label="As" options={rules.export_formats.map((f) => [f, f.toUpperCase()])} value={format} onPick={setFormat} />
      <div class="form form--inline">
        <NumberField name="test_size" label="Share for the test" value={0.1} min={0} max={0.5} step="any" />
        <NumberField name="val_size" label="Share for choosing" value={0.1} min={0} max={0.5} step="any" />
        <NumberField name="seed" label="Random seed" value={42} min={0} max={2147483647} />
      </div>
      {task === "langid" && <Tick name="include_mixed" label="Keep texts in more than one language" on={false} />}
      <Message note={note} />
      {seen && <>
        <div class="tiles">{Object.entries(seen.by_split).map(([name, n]) => <Figure key={name} label={words(name)}>{number(n)}</Figure>)}<Figure label="left out">{number(seen.excluded_total)}</Figure></div>
        <p class="quiet">By class: {tally(seen.classes, (c) => language(words(c)))}.{seen.excluded_total > 0 && ` Left out: ${tally(seen.excluded)}.`}</p>
        <Warnings of={seen.warnings} />
      </>}
      <div class="actions"><button class="btn" type="submit" disabled={busy}>See the split</button><button class="btn btn--primary" type="button" disabled={busy} onClick={(e) => run(e.currentTarget.form!, true)}>Download</button></div>
    </form>
  );
}

export function Master({ view, rules }: { view: View; rules: Rules }) {
  const from = useLoaded(() => view.ask<Row & { report: Report }>("GET", `/v1/cm/masters/${view.id}`), view.id, 86_400_000);
  return (
    <>
      <a class="link" href="#builder/masters">All master datasets</a>
      <Part from={from}>
        {(m) => (
          <>
            <h1 style={{ fontSize: "30px" }}>{m.name}, version {m.version}</h1>
            <p class="quiet">{m.created_by ?? "unknown"}, {at(m.created_at)}{m.note && ` · ${m.note}`} · <code>{m.sha256.slice(0, 12)}…</code></p>
            <ReportView of={m.report} />
            <h2>Made from</h2>
            <Words label="Made from" head={["Corpus", "Approved copy", "Fingerprint"]} rows={m.sources.map((s) => [<a href={`#builder/c${s.corpus_id}`}>{s.name}</a>, s.snapshot_number, <code>{s.snapshot_sha256.slice(0, 12)}…</code>])} />
            {view.can("read:dataset_rows") && <><Export view={view} of={m} rules={rules} /><ForTask view={view} of={m} rules={rules} /></>}
          </>
        )}
      </Part>
    </>
  );
}
