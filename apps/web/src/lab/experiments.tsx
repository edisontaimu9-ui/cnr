import { useEffect, useState } from "preact/hooks";
import { problemOf } from "../admin/data";
import { Select } from "../admin/parts";
import { Message, type Note } from "../ui/layout";
import { JobList, JobPage, StartForm, type Job } from "./job";
import { fig, go, type View } from "./lab";
import { Limits, Warnings } from "./parts";
import { Columns, named, NumberField, numberIn, PickTable, Settings, Tick, useTable, type Table } from "./pick";
import { algorithm, Details, Result, type Metrics } from "./report";

interface Row extends Job { model_slug: string | null; framework: string; summary: { metric?: string; test?: number; baseline?: number; error?: string; algorithm?: string; vs_xgboost?: { verdict: string } } }
interface Experiment extends Job { model_name?: string | null; model_slug: string | null; metrics_json: Metrics; params_json: { dataset_id?: number; dataset_version?: number; config?: { target?: string; n_estimators?: number; max_depth?: number } } }
interface Model { slug: string; name: string; task_type: string }
interface Feed { slug: string; available: boolean; dataset_name?: string; target?: string; exclude?: string[] }
type Algorithm = "xgboost" | "mlp" | "logistic";

const ALL = { page: "experiments", path: "/v1/experiments", allTitle: "All experiments" };
const AGAINST: Record<string, string> = { mlp_better: "better than XGBoost", logistic_better: "better than XGBoost", xgboost_better: "XGBoost was better", no_clear_difference: "no clear gap to XGBoost" };

const says = ({ summary: s, framework }: Row) => `${algorithm(s.algorithm ?? framework)}${s.test == null ? "" : `. ${s.metric} ${fig(s.test)}, baseline ${fig(s.baseline)}`}${s.vs_xgboost ? `, ${AGAINST[s.vs_xgboost.verdict] ?? s.vs_xgboost.verdict}` : ""}`;

// ── a new one ───────────────────────────────────────────────

function Algorithms({ value, onPick }: { value: Algorithm; onPick: (a: Algorithm) => void }) {
  return (
    <>
      <Select label="Algorithm" options={[["xgboost", "XGBoost"], ["mlp", "Neural network"], ["logistic", "Logistic regression, which can be explained"]]} value={value} onPick={onPick} />
      {value === "xgboost" && <div class="form form--inline">
        <NumberField name="n_estimators" label="Trees" value={200} min={10} max={1000} />
        <NumberField name="max_depth" label="Depth" value={4} min={1} max={10} />
        <NumberField name="learning_rate" label="Learning rate" value={0.1} min={0.01} max={0.5} step={0.01} />
      </div>}
      {value === "mlp" && <div class="form form--inline">
        <div class="field"><label for="hidden_layers">Hidden layers, up to 3</label><input id="hidden_layers" name="hidden_layers" type="text" required defaultValue="64, 32" pattern="\s*\d+(\s*,\s*\d+){0,2}\s*" title="Up to 3 whole numbers, such as 64, 32" /></div>
        <NumberField name="alpha" label="Weight penalty" value={0.001} min={0.000001} max={1} step="any" />
        <NumberField name="max_iter" label="Most iterations" value={500} min={50} max={1000} />
      </div>}
      {value === "logistic" && <>
        <div class="form form--inline">
          <NumberField name="logistic_c" label="C, where smaller holds back more" value={1} min={0.001} max={100} step="any" />
          <div class="field"><label for="calibration">Recalibrate its percentages</label><select id="calibration" name="calibration"><option value="none">No</option><option value="sigmoid">Sigmoid</option><option value="isotonic">Isotonic, for 1,000 rows or more</option></select></div>
        </div>
        <p class="quiet">Only for models that choose a class. For percentages that match real frequencies, turn off "Weigh classes equally".</p>
      </>}
      {value !== "xgboost" && <Tick name="compare_xgboost" label="Compare it with XGBoost on the same rows" />}
    </>
  );
}

function NewExperiment({ ask, can }: View) {
  const data = useTable(ask);
  const [models, setModels] = useState<Model[]>([]);
  const [feeds, setFeeds] = useState<Feed[]>([]);
  const [note, setNote] = useState<Note | null>(null);
  const [model, setModel] = useState("");
  const [target, setTarget] = useState("");
  const [exclude, setExclude] = useState<string[]>([]);
  const [kind, setKind] = useState<Algorithm>("xgboost");
  useEffect(() => {
    ask<Model[]>("GET", "/v1/catalog").then((all) => setModels(all.filter((m) => m.task_type !== "matching")), (error: unknown) => setNote({ kind: "err", text: problemOf(error) }));
    // Rows that came from the registry have a known target. Without it the form still works.
    if (can("read:integration")) ask<{ models: Feed[] }>("GET", "/v1/sync/training").then((s) => setFeeds(s.models), () => undefined);
  }, [ask, can]);

  const table = data.table;
  const feed = feeds.find((f) => f.slug === model && f.available && f.dataset_name && f.dataset_name === table?.name && table?.columns.includes(f.target ?? ""));
  const key = `${table?.id} ${table?.version} ${feed?.slug}`;
  useEffect(() => { setTarget(feed?.target ?? ""); setExclude(feed?.exclude ?? []); }, [key]);

  function make(form: FormData): object | string {
    if (!table) return "Choose a dataset.";
    const body: Record<string, unknown> = { model_slug: model, dataset_id: table.id, version: table.version, target, exclude: exclude.filter((c) => c !== target && table.columns.includes(c)), algorithm: kind, balance_classes: form.has("balance_classes") };
    for (const name of ["test_size", "seed", "n_estimators", "max_depth", "learning_rate", "alpha", "max_iter", "logistic_c"]) if (form.has(name)) body[name] = numberIn(form, name);
    if (kind === "mlp") {
      body.hidden_layers = String(form.get("hidden_layers")).split(",").map(Number);
      if ((body.hidden_layers as number[]).some((n) => n < 2 || n > 256)) return "Each hidden layer needs 2 to 256 units.";
    }
    if (kind === "logistic") body.calibration = form.get("calibration");
    if (kind !== "xgboost") body.compare_xgboost = form.has("compare_xgboost");
    return body;
  }
  return (
    <StartForm ask={ask} {...ALL} title="New experiment" button="Start training" make={make}>
      <Message note={note} />
      <div class="field"><label for="model">What to predict</label><select id="model" required value={model} onChange={(e) => setModel(e.currentTarget.value)}><option value="">Choose a model</option>{models.map((m) => <option key={m.slug} value={m.slug}>{m.name} ({m.task_type})</option>)}</select></div>
      <PickTable of={data}>
        {(t: Table) => (
          <>
            <div class="field"><label for="target">Column with the answer</label><select id="target" required value={target} onChange={(e) => setTarget(e.currentTarget.value)}>{named(t.columns, "Choose a column").map(([v, name]) => <option key={v} value={v}>{name}</option>)}</select></div>
            {feed && <p class="note note--ok">Filled in from the registry's rows: the answer is {feed.target}, and the columns it is worked out from are left out.</p>}
            <p class="warn">Leave out every column that the answer is worked out from. For a nutrition status that is MUAC, weight-for-height and z-scores. Left in, they give a near-perfect score that means nothing.</p>
            <Columns legend="Columns to leave out" columns={t.columns.filter((c) => c !== target)} chosen={exclude} onChange={setExclude} />
          </>
        )}
      </PickTable>
      <Settings>
        <Algorithms value={kind} onPick={setKind} />
        <div class="form form--inline">
          <NumberField name="test_size" label="Share of rows kept for the test" value={0.2} min={0.1} max={0.4} step="any" />
          <NumberField name="seed" label="Random seed" value={42} min={0} max={2147483647} />
        </div>
        <Tick name="balance_classes" label="Weigh classes equally" />
      </Settings>
    </StartForm>
  );
}

// ── one that is done ────────────────────────────────────────

function Register({ ask, id }: { ask: View["ask"]; id: number }) {
  const [use, setUse] = useState("");
  const [note, setNote] = useState<Note | null>(null);
  async function register(event: Event) {
    event.preventDefault();
    try { go(`registry/${(await ask<{ id: number }>("POST", "/v1/models/versions", { body: { experiment_id: id, intended_use: use.trim() } })).id}`); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
  }
  return (
    <details class="card">
      <summary>Register it as a model version</summary>
      <form class="form" onSubmit={register}>
        <p class="quiet">This keeps a frozen copy of the model and its results. Nobody can use it until a different person has reviewed it and an admin has deployed it.</p>
        <div class="field"><label for="use">What it is for, and where</label><textarea id="use" required minLength={20} maxLength={2000} rows={3} placeholder="e.g. Screening support for children under five at district clinics. Not a diagnosis." value={use} onInput={(e) => setUse(e.currentTarget.value)} /></div>
        <Message note={note} />
        <div class="actions"><button class="btn btn--primary" type="submit">Register</button></div>
      </form>
    </details>
  );
}

function about(e: Experiment): string {
  const { config: c = {}, dataset_id, dataset_version } = e.params_json;
  const s = e.metrics_json.model_settings;
  const how = s?.hidden_layers ? `${s.hidden_layers.join("-")}, ${s.iterations_used} iterations` : s?.C != null ? `C ${s.C}` : `${c.n_estimators} trees, depth ${c.max_depth}`;
  return `${e.model_name ?? e.model_slug} · dataset ${dataset_id}, version ${dataset_version} · predicts ${c.target} · ${algorithm(e.metrics_json.algorithm)} (${how})`;
}

export function ExperimentsPage(view: View) {
  if (view.id === "new" && view.can("write:experiments")) return <NewExperiment {...view} />;
  if (view.id) {
    return (
      <JobPage<Experiment> key={view.id} view={view} path={ALL.path} all={ALL.page} allTitle={ALL.allTitle} title="Experiment" notes="experiment" wrong={(e) => e.metrics_json.error} about={about}>
        {(e) => (
          <>
            <Warnings of={e.metrics_json.warnings} />
            <h2>The test</h2>
            <Result of={e.metrics_json} />
            {view.can("write:models") && <Register ask={view.ask} id={e.id} />}
            <Details of={e.metrics_json} />
            <Limits of={e.metrics_json.limitations} />
          </>
        )}
      </JobPage>
    );
  }
  return <JobList<Row> view={view} path={ALL.path} page={ALL.page} title="Experiments" write="write:experiments" start="New experiment" none="No experiments yet"
    lead="Each one trains a model on a de-identified dataset, and tests it on rows it never saw, beside a trivial baseline." name={(e) => `${e.id}. ${e.model_slug ?? "model"}`} says={says} />;
}
