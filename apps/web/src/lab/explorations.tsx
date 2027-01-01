import { useState } from "preact/hooks";
import { count, number } from "../lib/show";
import { Rows } from "./charts";
import { JobList, JobPage, StartForm, type Job } from "./job";
import { fig, share, signed, words, type View } from "./lab";
import { Figure, Limits, Warnings, Words } from "./parts";
import { Columns, NumberField, numberIn, PickTable, Settings, useTable } from "./pick";

interface Group {
  cluster: number; size: number; share: number; suppressed?: boolean; note?: string;
  numeric?: { feature: string; mean: number; overall_mean: number; z: number }[]; categorical?: { feature: string; level: string; share: number; overall_share: number }[];
}
type Reason = { feature: string; kind: "numeric"; z: number; direction: string } | { feature: string; kind: "categorical"; share_of_rows: number };
interface Results {
  error?: string; notice: string; n_rows: number; n_used: number; sampled: boolean; features: { numeric: string[]; categorical: string[] }; warnings: string[]; limitations: string[];
  clustering?: { k: number; k_selected_by: string; quality: { silhouette: number; davies_bouldin: number }; stability: { adjusted_rand_mean: number }; reference: { silhouette: number }; structure: string; structure_summary: string; k_search: { k: number; silhouette: number; smallest_group_share: number }[]; groups: Group[] } | null;
  anomaly?: { flag_share: number; n_flagged: number; score_note: string; row_index_note: string; stability: { rank_correlation_between_seeds: number; flagged_set_overlap: number }; top: { rank: number; row_index: number; score: number; reasons: Reason[] }[]; flagged_profile?: { feature: string; mean_z_flagged: number }[]; by_cluster?: { cluster: number; size: number; flagged: number; flagged_share: number }[] } | null;
  projection?: { explained_variance: number[]; points: [number, number, number, number][]; note: string } | null;
  preset?: { marker_groups: Record<string, string[]>; not_recognised: string[]; notes: string[] } | null;
}
interface Row extends Job { summary: { error?: string; clustering?: { k: number; structure: string }; anomaly?: { flagged: number } } }
interface Exploration extends Job { results_json: Results; params_json: { dataset_id?: number; dataset_version?: number; note?: string; config?: { methods?: string[] } } }

const ALL = { page: "explorations", path: "/v1/explorations", allTitle: "All explorations" };
const NEVER = "An exploration is never a model. It can't be registered, deployed or sent to the registry. Groups and unusual rows are patterns in one dataset, not diagnoses.";

function says({ summary: s }: Row): string {
  return [s.clustering && `${count(s.clustering.k, "group")}, ${words(s.clustering.structure)}`, s.anomaly && `${count(s.anomaly.flagged, "unusual row")}`].filter(Boolean).join(" · ");
}

function NewExploration({ ask }: View) {
  const data = useTable(ask);
  const [exclude, setExclude] = useState<string[]>([]);
  const [groups, setGroups] = useState(true);
  const [odd, setOdd] = useState(true);
  const [preset, setPreset] = useState(false);
  function make(form: FormData): object | string {
    if (!data.table) return "Choose a dataset.";
    if (!groups && !odd) return "Look for groups, unusual rows, or both.";
    const body = { dataset_id: data.table.id, version: data.table.version, methods: [...(groups ? ["clustering"] : []), ...(odd ? ["anomaly"] : [])], preset: preset ? "cardiometabolic" : null,
      exclude: exclude.filter((c) => data.table!.columns.includes(c)), k_min: numberIn(form, "k_min"), k_max: numberIn(form, "k_max"), flag_share: numberIn(form, "flag_share") / 100,
      report_top: numberIn(form, "report_top"), seed: numberIn(form, "seed"), note: String(form.get("note")).trim(), ...(form.get("k") ? { k: numberIn(form, "k") } : {}) };
    return body.k_min > body.k_max ? "The fewest groups can't be more than the most." : body;
  }
  return (
    <StartForm ask={ask} {...ALL} title="New exploration" button="Start" make={make}>
      <PickTable of={data}>
        {(t) => (
          <>
            <p class="warn">Leave out columns that only name a row, and any outcome. Otherwise the groups just repeat that column.</p>
            <Columns legend="Columns to leave out" columns={t.columns} chosen={exclude} onChange={setExclude} />
          </>
        )}
      </PickTable>
      <div>
        <label class="check"><input type="checkbox" checked={groups} onChange={(e) => setGroups(e.currentTarget.checked)} />Look for groups of similar rows</label>
        <label class="check"><input type="checkbox" checked={odd} onChange={(e) => setOdd(e.currentTarget.checked)} />Look for unusual rows</label>
        <label class="check"><input type="checkbox" checked={preset} onChange={(e) => { const on = e.currentTarget.checked; setPreset(on); if (on) { setGroups(true); setOdd(false); } }} />Cardiometabolic: check for waist, BMI, blood pressure, glucose, lipids and diet</label>
      </div>
      <Settings>
        <div class="form form--inline">
          <NumberField name="k_min" label="Fewest groups to try" value={2} min={2} max={12} />
          <NumberField name="k_max" label="Most groups to try" value={8} min={2} max={12} />
          <NumberField name="k" label="Or exactly this many" value="" min={2} max={12} optional />
          <NumberField name="flag_share" label="Rows to mark as unusual, %" value={5} min={0.5} max={20} step={0.5} />
          <NumberField name="report_top" label="Unusual rows to list" value={20} min={5} max={100} />
          <NumberField name="seed" label="Random seed" value={42} min={0} max={2147483647} />
        </div>
        <div class="field"><label for="note">Why, in a few words</label><textarea id="note" name="note" rows={2} maxLength={500} placeholder="No names or ID numbers" /></div>
      </Settings>
    </StartForm>
  );
}

function Groups({ of: c }: { of: NonNullable<Results["clustering"]> }) {
  return (
    <>
      <h2>{count(c.k, "group")}</h2>
      <p class="warn"><b>{words(c.structure)}.</b> {c.structure_summary}</p>
      <div class="tiles">
        <Figure label="Silhouette" note={`${fig(c.reference.silhouette)} when shuffled`}>{fig(c.quality.silhouette)}</Figure>
        <Figure label="Same groups when repeated" note="1 is identical">{fig(c.stability.adjusted_rand_mean)}</Figure>
        <Figure label="Davies-Bouldin" note="lower is better">{fig(c.quality.davies_bouldin)}</Figure>
      </div>
      <p class="quiet">The number of groups was {c.k_selected_by}. A silhouette above about 0.5 is well separated, and below 0.25 there is no real structure.</p>
      <details>
        <summary>Other numbers of groups</summary>
        <Words label="Numbers of groups tried" head={["Groups", "Silhouette", "Smallest group"]} rows={c.k_search.map((s) => [`${s.k}${s.k === c.k ? " (chosen)" : ""}`, fig(s.silhouette), share(s.smallest_group_share)])} />
      </details>
      <div class="list">
        {c.groups.map((g) => (
          <article key={g.cluster} class="entry">
            <div class="entry__head"><h3>Group {g.cluster + 1}</h3><span class="pill">{count(g.size, "row")}, {share(g.share)}</span></div>
            {g.suppressed ? <p class="quiet">{g.note}</p> : (
              <ul class="plain">
                {g.numeric?.map((n) => <li key={n.feature}>{n.feature}: mean {fig(n.mean)}, against {fig(n.overall_mean)} for all (z {signed(n.z)})</li>)}
                {g.categorical?.map((n) => <li key={n.feature}>{n.feature} is {n.level}: {share(n.share)}, against {share(n.overall_share)} for all</li>)}
                {!g.numeric?.length && !g.categorical?.length && <li>Nothing stands out.</li>}
              </ul>
            )}
          </article>
        ))}
      </div>
    </>
  );
}

const why = (r: Reason) => (r.kind === "numeric" ? `${r.feature} is ${r.direction} (z ${signed(r.z)})` : `${r.feature} has a rare value (${share(r.share_of_rows)} of rows)`);

function Unusual({ of: a }: { of: NonNullable<Results["anomaly"]> }) {
  return (
    <>
      <h2>Unusual rows</h2>
      <div class="tiles">
        <Figure label="Rows marked" note={`${share(a.flag_share)}, as asked`}>{number(a.n_flagged)}</Figure>
        <Figure label="Marked again with another seed">{share(a.stability.flagged_set_overlap)}</Figure>
      </div>
      <p class="quiet">{a.score_note} {a.row_index_note}</p>
      <Words label="Unusual rows" head={["Row", "Score", "Why it stands out"]} rows={a.top.map((t) => [number(t.row_index), fig(t.score), t.reasons.map(why).join("; ") || "An unusual mix, not one extreme column"])} />
      {a.flagged_profile && a.flagged_profile.length > 0 && <p class="quiet">They differ most in {a.flagged_profile.slice(0, 4).map((p) => `${p.feature} (mean z ${signed(p.mean_z_flagged)})`).join(", ")}.</p>}
      {a.by_cluster && a.by_cluster.length > 0 && <Words label="Unusual rows by group" head={["Group", "Rows", "Marked", "Share"]} rows={a.by_cluster.map((g) => [`Group ${g.cluster + 1}`, number(g.size), g.flagged, share(g.flagged_share)])} />}
    </>
  );
}

function Found({ of: r }: { of: Results }) {
  const p = r.projection;
  return (
    <>
      <p class="warn">{r.notice}</p>
      <Warnings of={r.warnings} />
      <p class="quiet">{count(r.n_rows, "row")}{r.sampled && `, fitted on ${number(r.n_used)} of them`}. Columns: {[...r.features.numeric, ...r.features.categorical].join(", ")}.</p>
      {r.preset && (
        <div class="card">
          <h3>Cardiometabolic measurements</h3>
          <ul class="plain">{Object.entries(r.preset.marker_groups).map(([g, cols]) => <li key={g}>{words(g)}: {cols.join(", ")}</li>)}</ul>
          {r.preset.not_recognised.length > 0 && <p class="quiet">Used, but not recognised as one: {r.preset.not_recognised.join(", ")}.</p>}
          {r.preset.notes.map((n) => <p key={n} class="quiet">{n}</p>)}
        </div>
      )}
      {r.clustering && <Groups of={r.clustering} />}
      {p && p.points.length > 0 && <><h2>The rows, drawn flat</h2><div class="card"><Rows points={p.points} groups={r.clustering?.k ?? 0} across={`${share(p.explained_variance[0])} of the variation`} up={`${share(p.explained_variance[1])} of it`} /><p class="quiet">{p.note}</p></div></>}
      {r.anomaly && <Unusual of={r.anomaly} />}
      <Limits of={r.limitations} />
    </>
  );
}

export function ExplorationsPage(view: View) {
  if (view.id === "new" && view.can("write:explorations")) return <NewExploration {...view} />;
  if (view.id) {
    return (
      <JobPage<Exploration> key={view.id} view={view} path={ALL.path} all={ALL.page} allTitle={ALL.allTitle} title="Exploration" notes="exploration" wrong={(x) => x.results_json.error}
        about={({ params_json: p }) => `Dataset ${p.dataset_id}, version ${p.dataset_version}${p.note ? ` · ${p.note}` : ""}`}>
        {(x) => <Found of={x.results_json} />}
      </JobPage>
    );
  }
  return <JobList<Row> view={view} path={ALL.path} page={ALL.page} title="Exploration" write="write:explorations" start="New exploration" none="No explorations yet" warn={NEVER}
    lead="Groups of similar rows, and rows unlike the others, with no outcome to predict. For getting to know data and checking it." name={(x) => `Exploration ${x.id}`} says={says} />;
}
