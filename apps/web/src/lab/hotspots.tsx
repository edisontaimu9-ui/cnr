import { useEffect, useState } from "preact/hooks";
import type { Mood } from "../admin/parts";
import { count, number } from "../lib/show";
import { Line, Places } from "./charts";
import { JobList, JobPage, StartForm, type Job } from "./job";
import { fig, range, share, type View } from "./lab";
import { Figure, Limits, Warnings, Words } from "./parts";
import { guess, named, NumberField, numberIn, PickTable, Settings, useTable, type Table } from "./pick";

interface Area {
  rank: number; area: string; status: string; smoothed_prevalence: number; interval95?: [number, number] | null; smoothed_ratio: number; exceedance: number; low_precision: boolean; suppressed: boolean;
  cases?: number; examined?: number; centre?: [number, number] | null; cluster: string | null; trend?: { status: string; rate_ratio_per_unit?: number; direction?: string } | null;
}
interface Results {
  error?: string; notice: string; warnings: string[]; limitations: string[]; data: { areas: number; periods: number | null; total_examined: number }; overall: { prevalence: number };
  smoothing: { description: string; hotspot_rule: string }; hotspots: { area: string }[]; areas: Area[];
  trend?: { unit: string; model_choice: string; overall: { rate_ratio_per_unit: number; ci95: [number, number]; p_value: number; direction: string; rate_ratio_per_12_months?: number | null }; series: { period: string; prevalence: number | null; fitted: number | null }[]; heterogeneity?: { p_value: number } | null } | null;
  spatial?: { neighbours: string; note: string; global: { i: number; expected_under_no_clustering: number; p_value: number; permutations: number; verdict: string; summary: string } } | null;
}
interface Row extends Job { summary: { error?: string; areas?: number; hotspots?: number; trend?: { direction: string }; spatial?: { verdict: string } } }
interface Hotspot extends Job { results_json: Results; params_json: { dataset_id?: number; dataset_version?: number; note?: string } }

const ALL = { page: "hotspots", path: "/v1/hotspots", allTitle: "All hotspot analyses" };
const NEVER = "This is never a model and describes areas, not children. A hotspot is a place to look first, not a diagnosis.";
const MOOD: Record<string, Mood | undefined> = { hotspot: "bad", watch: "fair" };
/** The laboratory rounds p to four places, so 0 only means very small. */
const chance = (p: number) => (p < 0.0001 ? "under 0.0001" : String(p));
const two = (n: number | null | undefined) => (n == null ? "n/a" : n.toFixed(2));
const COLUMNS: [name: string, label: string, none: string | undefined, words: RegExp][] = [
  ["area_column", "Area", undefined, /district|facility|communit|area|^ta$/], ["cases_column", "Children with the condition", undefined, /case|count|malnour|stunt|wast|sam|mam/],
  ["denominator_column", "Children examined", undefined, /examin|screen|denom|total|children|pop/], ["period_column", "Month or other period", "None", /month|year|period|date|week/],
  ["latitude_column", "Latitude of the area's centre", "None", /^lat|latitude/], ["longitude_column", "Longitude of the area's centre", "None", /^lon|lng|longitude/]];

function says({ summary: s }: Row): string {
  if (s.areas == null) return "";
  return [count(s.hotspots ?? 0, "hotspot") + ` in ${count(s.areas, "area")}`, s.trend && s.trend.direction, s.spatial && (s.spatial.verdict === "clustering" ? "high areas sit together" : "no clear clustering")].filter(Boolean).join(" · ");
}

function NewHotspot({ ask }: View) {
  const data = useTable(ask);
  const [of, setOf] = useState<Record<string, string>>({});
  const table = data.table;
  useEffect(() => { if (table) setOf(Object.fromEntries(COLUMNS.map(([name, , none, like], i) => [name, guess(table.columns, like, none ? "" : table.columns[i])]))); }, [table?.id, table?.version]);
  function make(form: FormData): object | string {
    if (!table) return "Choose a dataset.";
    if (Boolean(of.latitude_column) !== Boolean(of.longitude_column)) return "Choose both a latitude and a longitude, or neither.";
    return { dataset_id: table.id, version: table.version, ...Object.fromEntries(COLUMNS.map(([name]) => [name, of[name] || null])), smoothing: form.get("smoothing"), rr_threshold: numberIn(form, "rr_threshold"),
      exceedance_cutoff: numberIn(form, "exceedance_cutoff") / 100, k_neighbours: numberIn(form, "k_neighbours"), permutations: numberIn(form, "permutations"), min_periods_trend: numberIn(form, "min_periods_trend"), seed: numberIn(form, "seed"), note: String(form.get("note")).trim() };
  }
  return (
    <StartForm ask={ask} {...ALL} title="New hotspot analysis" button="Start" make={make}>
      <p class="warn">Use one row for each area, or for each area and month: how many were examined, and how many had the condition. Never individual children.</p>
      <PickTable of={data}>
        {(t: Table) => (
          <div class="form form--inline">
            {COLUMNS.map(([name, label, none]) => <div key={name} class="field"><label for={name}>{label}</label><select id={name} required={!none} value={of[name] ?? ""} onChange={(e) => setOf({ ...of, [name]: e.currentTarget.value })}>{named(t.columns, none).map(([v, says_]) => <option key={v} value={v}>{says_}</option>)}</select></div>)}
          </div>
        )}
      </PickTable>
      <p class="quiet">A period gives a trend. Centre points let nearby areas steady each other, and show whether high areas sit together.</p>
      <Settings>
        <div class="field"><label for="smoothing">Steady small areas towards</label><select id="smoothing" name="smoothing"><option value="auto">Nearby areas if there are centre points</option><option value="global">The overall rate</option><option value="spatial">Nearby areas</option></select></div>
        <div class="form form--inline">
          <NumberField name="rr_threshold" label="A hotspot is above this many times the overall rate" value={1} min={0.5} max={5} step={0.05} />
          <NumberField name="exceedance_cutoff" label="With at least this probability, %" value={95} min={55} max={99.9} step="any" />
          <NumberField name="k_neighbours" label="Nearby areas to use" value={4} min={2} max={10} />
          <NumberField name="permutations" label="Shuffles for the clustering check" value={999} min={199} max={9999} />
          <NumberField name="min_periods_trend" label="Fewest periods for a trend" value={4} min={3} max={60} />
          <NumberField name="seed" label="Random seed" value={42} min={0} max={2147483647} />
        </div>
        <div class="field"><label for="note">What it is for</label><textarea id="note" name="note" rows={2} maxLength={500} placeholder="No names or ID numbers" /></div>
      </Settings>
    </StartForm>
  );
}

function Trend({ of: t }: { of: NonNullable<Results["trend"]> }) {
  const o = t.overall;
  return (
    <>
      <h2>Over time</h2>
      <p class="warn"><b>{o.direction}.</b> Each {t.unit} the rate is multiplied by {two(o.rate_ratio_per_unit)} (95% range {range(o.ci95, two)}, p {chance(o.p_value)}). Under 1 is falling. {t.model_choice}</p>
      <div class="card">
        <Line label="Overall rate, seen and fitted. The table below has the figures." points={t.series.map((s) => ({ name: s.period, seen: s.prevalence, fitted: s.fitted }))} />
        <details><summary>Figures</summary><Words label="Overall rate by period" head={["Period", "Seen", "Fitted"]} rows={t.series.map((s) => [s.period, s.prevalence == null ? "hidden" : share(s.prevalence), share(s.fitted)])} /></details>
      </div>
      {t.heterogeneity && <p class="quiet">{t.heterogeneity.p_value < 0.05 ? `Areas move differently (p ${chance(t.heterogeneity.p_value)}), so look at each area's own trend below.` : `There is no clear sign that areas move differently (p ${chance(t.heterogeneity.p_value)}).`}</p>}
    </>
  );
}

function Found({ of: r }: { of: Results }) {
  const s = r.spatial?.global;
  const t = r.trend?.overall;
  const hot = new Set(r.hotspots.map((h) => h.area));
  const moves = (a: Area) => (!a.trend ? "" : a.trend.status === "fitted" ? `${two(a.trend.rate_ratio_per_unit)}, ${a.trend.direction}` : a.trend.status);
  return (
    <>
      <p class="warn">{r.notice}</p>
      <Warnings of={r.warnings} />
      <div class="tiles">
        <Figure label="Hotspots" note={`of ${count(r.data.areas, "area")}`}>{hot.size}</Figure>
        <Figure label="Overall rate" note={`${number(r.data.total_examined)} examined`}>{share(r.overall.prevalence)}</Figure>
        {t && <Figure label="Trend" note={t.rate_ratio_per_12_months != null ? `${two(t.rate_ratio_per_12_months)} times in 12 months` : undefined}>{t.direction}</Figure>}
        {s && <Figure label="High areas sit together" note={`p ${chance(s.p_value)}`}>{s.verdict === "clustering" ? "yes" : "not clear"}</Figure>}
      </div>
      <h2>Where</h2>
      {hot.size ? (
        <Words label="Hotspots" head={["Area", "Steadied rate", "95% range", "Probability", "Each period"]} rows={r.areas.filter((a) => hot.has(a.area)).map((a) => [a.area, share(a.smoothed_prevalence), range(a.interval95, share), share(a.exceedance), moves(a)])} />
      ) : <p class="quiet">No area stands out. Either rates are alike, or there is too little data to tell.</p>}
      <p class="quiet">{r.smoothing.hotspot_rule} {r.smoothing.description}</p>
      {r.areas.filter((a) => a.centre).length > 1 && <div class="card"><Places of={r.areas.flatMap((a) => (a.centre ? [{ name: a.area, centre: a.centre, rate: a.smoothed_prevalence, ratio: a.smoothed_ratio, status: a.status, cluster: a.cluster }] : []))} /></div>}
      {r.trend && <Trend of={r.trend} />}
      {r.spatial && s && <><h2>Do high areas sit together?</h2><p class="warn">{s.summary}</p><p class="quiet">Moran's I is {fig(s.i)}, where about {fig(s.expected_under_no_clustering)} means no clustering, from {number(s.permutations)} shuffles. Neighbours: {r.spatial.neighbours}. {r.spatial.note}</p></>}
      <h2>All areas</h2>
      <Words label="All areas" head={["Area", "Status", "Steadied rate", "Against overall", "Probability", "Cases", "Each period", "Cluster"]} rows={r.areas.map((a) => [a.area, <span class={`pill ${MOOD[a.status] ? `pill--${MOOD[a.status]}` : ""}`}>{a.status}</span>,
        `${share(a.smoothed_prevalence)}${a.low_precision ? " (rough)" : ""}`, `${two(a.smoothed_ratio)}×`, share(a.exceedance), a.suppressed ? "hidden, too few" : `${number(a.cases)} of ${number(a.examined)}`, moves(a), a.cluster ?? ""])} />
      <p class="quiet">Counts under 5 are hidden. "Rough" means very few cases are expected there, so the rate leans on the overall one.</p>
      <Limits of={r.limitations} />
    </>
  );
}

export function HotspotsPage(view: View) {
  if (view.id === "new" && view.can("write:hotspots")) return <NewHotspot {...view} />;
  if (view.id) {
    return (
      <JobPage<Hotspot> key={view.id} view={view} path={ALL.path} all={ALL.page} allTitle={ALL.allTitle} title="Hotspot analysis" notes="hotspot" wrong={(x) => x.results_json.error}
        about={({ params_json: p }) => `Dataset ${p.dataset_id}, version ${p.dataset_version}${p.note ? ` · ${p.note}` : ""}`}>
        {(x) => <Found of={x.results_json} />}
      </JobPage>
    );
  }
  return <JobList<Row> view={view} path={ALL.path} page={ALL.page} title="Hotspots" write="write:hotspots" start="New analysis" none="No analyses yet" warn={NEVER}
    lead="Districts, facilities or communities where a condition is more common than expected, and how it changes." name={(x) => `Analysis ${x.id}`} says={says} />;
}
