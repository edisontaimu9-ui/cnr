import { useState } from "preact/hooks";
import { problemOf, useLoaded } from "../admin/data";
import { Page } from "../admin/parts";
import { count, day, number } from "../lib/show";
import { Message, type Note } from "../ui/layout";
import { at, go, words, type View } from "./lab";
import { Notes } from "./notes";
import { Empty, Words } from "./parts";

interface Dataset { id: number; name: string; description: string; sensitivity: string; created_by: string | null; created_at: string; version_count: number }
interface Column { name: string; kind: string; missing_pct?: number; unique?: number; min?: number | string | null; max?: number | string; mean?: number | null; top?: { value: string; count: number }[] }
interface Report {
  dropped?: { column: string }[]; pseudonymised?: string[]; generalised?: { column: string }[]; duplicates_removed?: number; empty_rows_removed?: number;
  coerced_to_missing?: Record<string, number>; warnings?: string[]; k_anonymity?: { k_min?: number | null; columns?: string[]; rows_in_small_groups?: number };
}
interface Version { id: number; version: number; row_count: number; column_count: number; sha256: string; file_format: string | null; deidentified: boolean; approval_ref: string | null; created_by: string | null; created_at: string; schema_info: { columns?: Column[] }; report_json: Report }
type Action = "keep" | "drop" | "pseudonymise" | "year_only";
interface Finding { name: string; kind: string; category: string; reason: string | null; suggested: Action; can_keep: boolean; profile: { hidden?: boolean; missing_pct?: number } }
interface Inspection { rows: number; warnings: string[]; pseudonymisation_available: boolean; date_assumptions: Record<string, string>; columns: Finding[] }

const MAX_MB = 20;
const DOES: Record<Action, string> = { keep: "Keep", drop: "Drop", pseudonymise: "Replace with a code", year_only: "Keep the year only" };

// ── one version ─────────────────────────────────────────────

const spread = (c: Column) => (c.kind === "numeric" || c.kind === "date" ? (c.min == null ? "" : `${c.min} to ${c.max}${c.mean != null ? `, mean ${c.mean}` : ""}`) : (c.top ?? []).map((t) => `${t.value} (${t.count})`).join(", "));

function changes(r: Report): string[] {
  const k = r.k_anonymity;
  const unread = Object.entries(r.coerced_to_missing ?? {});
  return [
    r.dropped?.length ? `Dropped: ${r.dropped.map((d) => d.column).join(", ")}` : "",
    r.pseudonymised?.length ? `Replaced with a code: ${r.pseudonymised.join(", ")}` : "",
    r.generalised?.length ? `Reduced to the year: ${r.generalised.map((g) => g.column).join(", ")}` : "",
    r.duplicates_removed ? `${count(r.duplicates_removed, "duplicate row")} removed` : "",
    r.empty_rows_removed ? `${count(r.empty_rows_removed, "empty row")} removed` : "",
    unread.length ? `Could not be read, so set to missing: ${unread.map(([c, n]) => `${c} (${n})`).join(", ")}` : "",
    k?.k_min != null ? `Smallest group with the same ${(k.columns ?? []).join(", ")}: ${k.k_min}. Rows in groups under 5: ${k.rows_in_small_groups ?? 0}` : "",
  ].filter(Boolean);
}

function VersionCard({ view: { ask, can }, dataset, of }: { view: View; dataset: number; of: Version }) {
  const [rows, setRows] = useState<{ columns: string[]; rows: unknown[][] } | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  async function preview() {
    setNote(null);
    try { setRows(await ask("GET", `/v1/datasets/${dataset}/versions/${of.version}/preview?rows=20`)); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
  }
  return (
    <article class="card">
      <div class="entry__head"><h3>Version {of.version}</h3><span class={`pill pill--${of.deidentified ? "good" : "bad"}`}>{of.deidentified ? "de-identified" : "not de-identified"}</span></div>
      <p class="quiet">{count(of.row_count, "row")}, {count(of.column_count, "column")} · {of.file_format?.toUpperCase()} · {of.created_by ?? "unknown"} · {at(of.created_at)}<br />Approval: {of.approval_ref ?? "none"} · <code>{of.sha256.slice(0, 12)}…</code></p>
      <ul class="plain">{changes(of.report_json).map((c) => <li key={c}>{c}</li>)}</ul>
      {of.report_json.warnings?.map((w) => <p key={w} class="warn">{w}</p>)}
      <details>
        <summary>Columns</summary>
        <Words label={`Columns of version ${of.version}`} head={["Column", "Type", "Missing", "Different values", "Range or most common"]} rows={(of.schema_info.columns ?? []).map((c) => [c.name, c.kind, `${c.missing_pct ?? 0}%`, c.unique ?? "", spread(c)])} />
      </details>
      <Message note={note} />
      {rows ? <Words label={`First rows of version ${of.version}`} head={rows.columns} rows={rows.rows.map((r) => r.map((v) => (v === null ? "" : String(v))))} />
        : can("read:dataset_rows") && <div class="actions"><button type="button" class="btn btn--sm" onClick={preview}>See 20 rows</button></div>}
    </article>
  );
}

// ── a new version, in two steps ─────────────────────────────

function Review({ ask, dataset, file, found, onDone, onBack }: { ask: View["ask"]; dataset: number; file: File; found: Inspection; onDone: () => void; onBack: () => void }) {
  const [plan, setPlan] = useState<Record<string, Action>>(() => Object.fromEntries(found.columns.map((c) => [c.name, c.suggested])));
  const [why, setWhy] = useState<Record<string, string>>({});
  const [approval, setApproval] = useState("");
  const [once, setOnce] = useState(true);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const risky = (c: Finding) => plan[c.name] === "keep" && c.category !== "none";

  function choices(c: Finding): Action[] {
    return [...(c.can_keep ? ["keep" as const] : []), "drop", ...(found.pseudonymisation_available && c.kind !== "date" && c.kind !== "text" ? ["pseudonymise" as const] : []), ...(c.kind === "date" ? ["year_only" as const] : [])];
  }
  async function create(event: Event) {
    event.preventDefault();
    const body = new FormData();
    body.set("file", file, file.name);
    body.set("approval_ref", approval.trim());
    body.set("plan", JSON.stringify({ drop_duplicates: once, columns: found.columns.map((c) => ({ name: c.name, action: plan[c.name], override_reason: risky(c) ? (why[c.name] ?? "").trim() : null })) }));
    setBusy(true);
    setNote(null);
    try { await ask("POST", `/v1/datasets/${dataset}/versions`, { body }); onDone(); } catch (error) {
      setNote({ kind: "err", text: problemOf(error) });
      setBusy(false);
    }
  }
  const dates = Object.entries(found.date_assumptions);
  return (
    <form class="card form" aria-label="Review the columns" onSubmit={create}>
      <h2>Step 2: review each column</h2>
      <p class="quiet">{count(found.rows, "row")} in {file.name}. Nothing is stored yet. Columns that may identify a person are dropped unless you say otherwise, and their values are not shown.</p>
      {found.warnings.map((w) => <p key={w} class="warn">{w}</p>)}
      {dates.length > 0 && <p class="quiet">Dates read as: {dates.map(([c, how]) => `${c} (${how})`).join(", ")}.</p>}
      <div class="list">
        {found.columns.map((c, i) => (
          <div key={c.name} class="entry">
            <div class="entry__head"><h3>{c.name}</h3>{c.category !== "none" && <span class="pill pill--bad">{c.category === "value_pii" ? "personal data" : words(c.category)}</span>}</div>
            <p class="quiet">{c.kind}{!c.profile.hidden && `, ${c.profile.missing_pct ?? 0}% missing`}{c.reason && `. ${c.reason}`}</p>
            <div class="field"><label for={`do-${i}`} class="hidden">What to do with {c.name}</label><select id={`do-${i}`} value={plan[c.name]} onChange={(e) => setPlan({ ...plan, [c.name]: e.currentTarget.value as Action })}>{choices(c).map((a) => <option key={a} value={a}>{DOES[a]}</option>)}</select></div>
            {risky(c) && <div class="field"><label for={`why-${i}`}>Why {c.name} must be kept</label><input id={`why-${i}`} type="text" required minLength={10} maxLength={300} value={why[c.name] ?? ""} onInput={(e) => setWhy({ ...why, [c.name]: e.currentTarget.value })} /></div>}
          </div>
        ))}
      </div>
      <div class="field"><label for="approval">Approval reference</label><input id="approval" type="text" required minLength={5} maxLength={300} placeholder="Ethics approval or data-sharing agreement" value={approval} onInput={(e) => setApproval(e.currentTarget.value)} /></div>
      <label class="check"><input type="checkbox" checked={once} onChange={(e) => setOnce(e.currentTarget.checked)} />Remove duplicate rows</label>
      <p class="quiet">Missing values stay missing. They are filled in during training, where the test rows can't leak into it.</p>
      <Message note={note} />
      <div class="actions">
        <button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Storing…" : "Create version"}</button>
        <button class="btn" type="button" onClick={onBack}>Choose another file</button>
      </div>
    </form>
  );
}

function NewVersion({ ask, dataset, onDone }: { ask: View["ask"]; dataset: number; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [found, setFound] = useState<Inspection | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);

  async function inspect(event: Event) {
    event.preventDefault();
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) { setNote({ kind: "err", text: `That file is over ${MAX_MB} MB.` }); return; }
    const body = new FormData();
    body.set("file", file, file.name);
    setBusy(true);
    setNote(null);
    try { setFound(await ask<Inspection>("POST", "/v1/datasets/inspect", { body })); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }
  if (file && found) return <Review ask={ask} dataset={dataset} file={file} found={found} onDone={onDone} onBack={() => { setFile(null); setFound(null); }} />;
  return (
    <form class="card form" onSubmit={inspect}>
      <h2>Upload a new version</h2>
      <p class="quiet">CSV, or the first sheet of an Excel file, up to {MAX_MB} MB. Step 1 only looks at it. Nothing is stored.</p>
      <div class="field"><label for="file">File</label><input id="file" type="file" required accept=".csv,.xlsx" onChange={(e) => setFile(e.currentTarget.files?.[0] ?? null)} /></div>
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Looking…" : "Look at the file"}</button></div>
    </form>
  );
}

// ── pages ───────────────────────────────────────────────────

function OneDataset({ view }: { view: View }) {
  const { ask, can, id } = view;
  const from = useLoaded(() => ask<Dataset & { versions: Version[] }>("GET", `/v1/datasets/${id}`), id);
  return (
    <>
      <a class="link" href="#datasets">All datasets</a>
      <Page title={from.data?.name ?? "Dataset"} from={from}>
        {(d) => (
          <>
            <p class="lead">{d.description || "No description."}</p>
            <p class="quiet">{d.sensitivity} · made by {d.created_by ?? "unknown"}, {day(d.created_at)}</p>
            <h2>Versions</h2>
            {d.versions.length ? <div class="list">{d.versions.map((v) => <VersionCard key={v.id} view={view} dataset={d.id} of={v} />)}</div> : <p class="quiet">None yet.{can("write:datasets") && " Upload a file to make version 1."}</p>}
            {can("write:datasets") && <NewVersion key={d.versions.length} ask={ask} dataset={d.id} onDone={from.reload} />}
            {can("read:notes") && <Notes view={view} type="dataset" id={id} />}
          </>
        )}
      </Page>
    </>
  );
}

function NewDataset({ ask }: { ask: View["ask"] }) {
  const [name, setName] = useState("");
  const [about, setAbout] = useState("");
  const [sensitivity, setSensitivity] = useState("restricted");
  const [note, setNote] = useState<Note | null>(null);
  async function create(event: Event) {
    event.preventDefault();
    try { go(`datasets/${(await ask<Dataset>("POST", "/v1/datasets", { body: { name: name.trim(), description: about.trim(), sensitivity } })).id}`); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
  }
  return (
    <form class="card form" onSubmit={create}>
      <h2>New dataset</h2>
      <div class="field"><label for="name">Name</label><input id="name" type="text" required minLength={2} maxLength={160} value={name} onInput={(e) => setName(e.currentTarget.value)} /></div>
      <div class="field"><label for="about">Description</label><input id="about" type="text" maxLength={2000} value={about} onInput={(e) => setAbout(e.currentTarget.value)} /></div>
      <div class="field"><label for="sensitivity">Sensitivity</label><select id="sensitivity" value={sensitivity} onChange={(e) => setSensitivity(e.currentTarget.value)}>{["restricted", "confidential", "internal"].map((s) => <option key={s}>{s}</option>)}</select></div>
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit">Create dataset</button></div>
    </form>
  );
}

function AllDatasets({ view: { ask, can } }: { view: View }) {
  const from = useLoaded(() => ask<Dataset[]>("GET", "/v1/datasets"));
  return (
    <Page title="Datasets" from={from}>
      {(all) => (
        <>
          <p class="warn">A file is read in memory, and only the de-identified table is stored. De-identified is not anonymous, so keep access restricted.</p>
          {all.length ? <Words label="Datasets" head={["Name", "Sensitivity", "Versions", "Added"]} rows={all.map((d) => [<a href={`#datasets/${d.id}`}>{d.name}</a>, d.sensitivity, number(d.version_count), day(d.created_at)])} />
            : <Empty title="No datasets yet">{can("write:datasets") ? "Create one below, then upload a CSV or Excel file to it." : "A data scientist or an admin can create the first one."}</Empty>}
          {can("write:datasets") && <NewDataset ask={ask} />}
        </>
      )}
    </Page>
  );
}

export const DatasetsPage = (view: View) => (view.id ? <OneDataset key={view.id} view={view} /> : <AllDatasets view={view} />);
