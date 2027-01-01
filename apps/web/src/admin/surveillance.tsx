import { useState } from "preact/hooks";
import { count, number, percent } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, Part, Select, Tile, type Mood } from "./parts";

interface Reference {
  population_groups: Record<string, { label: string }>;
  indicators: Record<string, { label: string; population_groups: string[] }>;
}
interface Insight {
  id: string; type: "hotspot" | "rising" | "trend" | "data_gap"; priority: "critical" | "high" | "medium" | "info"; title: string; detail: string;
  district?: string | null; region?: string | null; confidence?: string; suggested_actions: string[]; research_questions: string[];
}
type Shown = number | string; // small counts come as "<10"
interface Insights { available: boolean; note?: string; summary: Record<"critical" | "high" | "medium" | "info" | "insights" | "shown", number>; insights: Insight[] }
interface Figures { n: number; prevalence_pct: number; ci95_pct: [number, number] | null; who_band?: string }
interface Summary {
  available: boolean; note?: string; window: { from: string; to: string }; data_caveat: string;
  national: (Figures & { population_group: string; indicator: string; label: string })[];
  data_quality: { records: Shown; by_setting: Record<string, Shown>; districts_reporting: number; districts_total: number; districts_without_enough_data: string[]; districts_reporting_in_under_half_of_months: string[]; months_in_window: number; notes: string[] };
}
interface District { district: string; region: string; classification: string; priority?: string; n?: number; prevalence_pct?: number; ratio_to_national?: number }
interface Hotspots { available: boolean; note?: string; results: { label: string; national: Figures; districts_compared: number; hotspots: unknown[]; districts: District[] }[] }
interface Month { month: string; n?: number; prevalence_pct?: number; suppressed?: boolean }
interface Trends { available: boolean; results: { series: Month[]; trend: { direction: string; slope_pp_per_month?: number; note?: string }; vs_same_month_last_year?: { prevalence_pct: number; same_month_last_year_pct: number } }[] }

type Window = "3" | "6" | "12" | "24";
const SLOWLY = 10 * 60_000; // these change slowly and take work to answer
const TYPE = { hotspot: "Hotspot", rising: "Rising", trend: "Trend", data_gap: "Data gap" };
const MOOD: Record<string, Mood | undefined> = { critical: "bad", high: "bad", medium: "fair", hotspot: "bad", watch: "fair", below_national: "good" };
const CLASS: Record<string, string> = { hotspot: "hotspot", watch: "watch", typical: "typical", below_national: "below national", insufficient_data: "too few to compare", suppressed: "hidden" };
const short = (label: string) => label.replace(/\s*\(.*$/, "");
const say = (n: Shown) => (typeof n === "number" ? number(n) : n);
const month = (m: string) => new Date(`${m}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" });
const range = (ci: [number, number] | null) => (ci ? `${ci[0]} to ${ci[1]}%` : "n/a");

function InsightCard({ of }: { of: Insight }) {
  const lists: [string, string[]][] = [["Consider", of.suggested_actions], ["Check before acting", of.research_questions]];
  return (
    <article class="entry">
      <div class="pills">
        <span class={`pill ${MOOD[of.priority] ? `pill--${MOOD[of.priority]}` : ""}`}>{of.priority}</span>
        <span class="pill">{TYPE[of.type]}</span>
        {of.confidence && <span class="pill">{of.confidence} confidence</span>}
      </div>
      <h3>{of.title}</h3>
      <p class="quiet">{of.detail}</p>
      {lists.some(([, items]) => items.length) && (
        <details>
          <summary>What to do and what to check</summary>
          {lists.map(([name, items]) => items.length > 0 && <div key={name}><p class="quiet">{name}:</p><ul>{items.map((i) => <li key={i}>{i}</li>)}</ul></div>)}
        </details>
      )}
    </article>
  );
}

function Months({ series }: { series: Month[] }) {
  const most = Math.max(1, ...series.map((s) => s.prevalence_pct ?? 0));
  return (
    <div class="months" tabIndex={0} role="region" aria-label="Rate by month">
      <ul class="trend">
        {series.map((s) => (
          <li key={s.month}>
            <b>{s.prevalence_pct !== undefined ? percent(s.prevalence_pct) : s.suppressed ? "hidden" : "none"}</b>
            <i style={{ height: `${s.prevalence_pct !== undefined ? Math.max(2, Math.round((s.prevalence_pct / most) * 110)) : 1}px` }} />
            <span>{month(s.month)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Districts({ rows }: { rows: District[] }) {
  return (
    <div class="scroll" tabIndex={0} role="region" aria-label="Rate by district">
      <table>
        <thead><tr><th scope="col">District</th><th scope="col">Rate</th><th scope="col">Screened</th><th scope="col">Against national</th><th scope="col">Status</th></tr></thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.district}>
              <th scope="row">{d.district}</th>
              <td>{d.prevalence_pct === undefined ? "hidden" : percent(d.prevalence_pct)}</td>
              <td>{d.n === undefined ? "too few" : number(d.n)}</td>
              <td>{d.ratio_to_national === undefined ? "" : `${d.ratio_to_national}×`}</td>
              <td><span class={`pill ${MOOD[d.classification] ? `pill--${MOOD[d.classification]}` : ""}`}>{CLASS[d.classification] ?? d.classification}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function direction(t: Trends["results"][number]): string {
  const { trend, vs_same_month_last_year: year } = t;
  if (trend.direction === "insufficient_data") return trend.note ?? "Too few records for a trend.";
  const slope = trend.slope_pp_per_month ?? 0;
  return `Trend: ${trend.direction} (${slope > 0 ? "+" : ""}${slope} points a month).${year ? ` The latest month is ${year.prevalence_pct}%, against ${year.same_month_last_year_pct}% a year earlier.` : ""}`;
}

function Explorer({ ask, about, months, group, indicator, onGroup, onIndicator }: {
  ask: Ask; about: Reference; months: Window; group: string; indicator: string; onGroup: (g: string) => void; onIndicator: (i: string) => void;
}) {
  const of = `indicator=${indicator}&population_group=${group}&months=${months}`;
  const from = useLoaded(() => Promise.all([
    ask<{ data: Hotspots }>("GET", `/surveillance/hotspots?${of}`).then((r) => r.data),
    ask<{ data: Trends }>("GET", `/surveillance/trends?${of}`).then((r) => r.data)]), of, SLOWLY);
  const indicators = Object.entries(about.indicators).filter(([, i]) => i.population_groups.includes(group));
  return (
    <div class="card">
      <div class="form form--inline">
        <Select label="Group" options={Object.entries(about.population_groups).map(([id, g]) => [id, g.label])} value={group} onPick={onGroup} />
        <Select label="Indicator" options={indicators.map(([id, i]) => [id, short(i.label)])} value={indicator} onPick={onIndicator} />
      </div>
      <Part from={from}>
        {([hot, trends]) => {
          const found = hot.results?.[0];
          const over = trends.results?.[0];
          if (!found) return <p class="quiet">{hot.note ?? "No records for this group and indicator in this period."}</p>;
          return (
            <>
              <p class="quiet">{found.label}. {count(found.hotspots.length, "hotspot")} among {count(found.districts_compared, "district")} with enough records to compare.</p>
              <div class="tiles">
                <div class="tile"><b>{percent(found.national.prevalence_pct)}</b><span>National rate ({range(found.national.ci95_pct)})</span></div>
                <Tile label="Screened" value={found.national.n} />
                {found.national.who_band && <div class="tile"><b>{found.national.who_band}</b><span>WHO level, indicative</span></div>}
              </div>
              {over && <><h3>By month, all districts</h3><Months series={over.series} /><p class="quiet">{direction(over)}</p></>}
              <h3>By district</h3>
              <Districts rows={found.districts} />
            </>
          );
        }}
      </Part>
    </div>
  );
}

function National({ rows, about }: { rows: Summary["national"]; about: Reference }) {
  if (!rows.length) return <p class="quiet">No group has enough records to show national figures.</p>;
  return (
    <div class="card">
      {Object.entries(about.population_groups).map(([id, g]) => {
        const own = rows.filter((r) => r.population_group === id);
        return own.length > 0 && (
          <details key={id}>
            <summary>{g.label} ({count(own.length, "indicator")})</summary>
            <div class="scroll" tabIndex={0} role="region" aria-label={`National figures, ${g.label}`}>
              <table>
                <thead><tr><th scope="col">Indicator</th><th scope="col">Rate</th><th scope="col">95% range</th><th scope="col">Screened</th><th scope="col">WHO level</th></tr></thead>
                <tbody>{own.map((r) => <tr key={r.indicator}><th scope="row">{short(r.label)}</th><td>{percent(r.prevalence_pct)}</td><td>{range(r.ci95_pct)}</td><td>{number(r.n)}</td><td>{r.who_band ?? ""}</td></tr>)}</tbody>
              </table>
            </div>
          </details>
        );
      })}
    </div>
  );
}

export function SurveillancePage({ ask }: { ask: Ask }) {
  const [months, setMonths] = useState<Window>("12");
  const [only, setOnly] = useState("");
  const [group, setGroup] = useState("under5");
  const [indicator, setIndicator] = useState("stunting");
  const from = useLoaded(() => Promise.all([
    ask<{ data: Reference }>("GET", "/surveillance/reference").then((r) => r.data),
    ask<{ data: Insights }>("GET", `/surveillance/insights?months=${months}${only && `&population_group=${only}`}`).then((r) => r.data),
    ask<{ data: Summary }>("GET", `/surveillance/summary?months=${months}`).then((r) => r.data)]), `${months} ${only}`, SLOWLY);

  function pickGroup(next: string, about: Reference) {
    setGroup(next);
    if (!about.indicators[indicator]?.population_groups.includes(next)) {
      setIndicator(Object.entries(about.indicators).find(([, i]) => i.population_groups.includes(next))?.[0] ?? "");
    }
  }

  return (
    <Page title="Surveillance" from={from} choose={<Chips label="Period" options={[["3", "3 months"], ["6", "6 months"], ["12", "12 months"], ["24", "24 months"]]} value={months} onPick={setMonths} />}>
      {([about, found, sum]) => {
        if (!found.available || !sum.available) return <p class="warn">{found.note ?? sum.note}</p>;
        const q = sum.data_quality;
        const gaps = q.districts_without_enough_data;
        const thin = q.districts_reporting_in_under_half_of_months;
        return (
          <>
            <p class="warn">{sum.data_caveat}</p>
            <div class="tiles">
              <div class="tile"><b>{say(q.records)}</b><span>Records, {month(sum.window.from)} to {month(sum.window.to)}</span></div>
              <div class="tile"><b>{q.districts_reporting} of {q.districts_total}</b><span>Districts with enough data</span></div>
              <Tile label="Critical" value={found.summary.critical} act />
              <Tile label="High priority" value={found.summary.high} act />
              <Tile label="Medium" value={found.summary.medium} />
            </div>
            <h2>What needs attention</h2>
            <Select label="For" options={[["", "All groups"], ...Object.entries(about.population_groups).map(([id, g]): [string, string] => [id, g.label])]} value={only} onPick={setOnly} />
            <Long items={found.insights} step={6} none="Nothing stands out. A district needs about 30 records to be compared, so with few records a problem can go unseen.">
              {(i) => <InsightCard key={i.id} of={i} />}
            </Long>
            {found.summary.insights > found.summary.shown && <p class="quiet">Only the {found.summary.shown} most urgent of {found.summary.insights} are listed.</p>}
            <h2>Explore</h2>
            <Explorer ask={ask} about={about} months={months} group={group} indicator={indicator} onGroup={(g) => pickGroup(g, about)} onIndicator={setIndicator} />
            <h2>National figures</h2>
            <National rows={sum.national} about={about} />
            <h2>Data quality</h2>
            <Entry title={`${say(q.records)} records over ${count(q.months_in_window, "month")}`} mark={gaps.length ? `${gaps.length} districts short` : "complete"} mood={gaps.length ? "fair" : "good"}>
              {Object.keys(q.by_setting).length > 0 && <>From: {Object.entries(q.by_setting).map(([name, n]) => `${name} ${say(n)}`).join(", ")}.<br /></>}
              {gaps.length > 0 && <>Too little data: {gaps.join(", ")}.<br /></>}
              {thin.length > 0 && <>Reporting in under half of the months: {thin.join(", ")}.<br /></>}
              {q.notes.join(" ")}
            </Entry>
          </>
        );
      }}
    </Page>
  );
}
