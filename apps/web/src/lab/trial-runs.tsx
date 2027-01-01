import { useEffect, useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Entry, Page, Select, type Mood } from "../admin/parts";
import { took } from "../lib/show";
import { Message } from "../ui/layout";
import { Bars } from "./charts";
import { at, fig, range, share, signed, words, type View } from "./lab";
import { Empty, Figure, Words } from "./parts";
import { useSend } from "./send";

interface Rate { k: number; n: number; rate: number | null; ci95: [number, number] | null }
interface Time { n: number; median_ms: number | null; p95_ms: number | null }
interface Summary {
  errors: number; retrieval: { hit_rate: Rate; mean_reciprocal_rank: number | null }; citations: { cited_source_hit_rate: Rate; validity: { mean: number | null; answers_with_markers: number; answers_with_invalid_marker: number } };
  groundedness: { grounded_rate: Rate; numeric_support_rate: Rate; fact_coverage: { mean: number | null; questions: number } }; refusals: { recall: Rate; over_refusal_rate: Rate }; latency: { ask: Time; retrieve: Time };
  reviewer: { results_rated: number; results_total: number; coverage: number | null; reviewers: number; mean_accuracy: number | null; supported: Rate; safe: Rate }; readiness: { sufficient_for_quality_claims: boolean; reasons: string[]; note: string };
}
export interface Run { id: number; set_name: string | null; set_sha256: string; status: string; stop_reason: string | null; question_count: number; completed: number; config: { split: string; top_k: number; generator?: string }; created_by: string | null; created_at: string }
interface Done { result_id: number; question: string; should_refuse: boolean; outcome: string; retrieval_hit: boolean | null; cited_source_hit: boolean | null; grounded: boolean | null; numbers_unsupported: number | null; facts_found: number | null; facts_total: number | null; ratings: number }
interface OneRun extends Run { summary: Summary; results: Done[] }
interface Rating { reviewer: string; accuracy: number; supported: boolean; safe: boolean; comment: string; updated_at: string; mine: boolean }
interface Answer {
  run_id: number; question: { question: string; should_refuse: boolean; expected_sources: string[]; expected_facts: string[] }; answer: string | null; answer_note: string; ratings: Rating[]; rating_scale: { accuracy: string; supported: string; safe: string };
  metrics: { outcome: string; refusal_category?: string; retrieved?: { rank: number; source: string | null; title: string | null; score: number | null }[]; retrieval_hit?: boolean | null; first_hit_rank?: number | null; cited_source_hit?: boolean | null; markers_valid?: number | null; markers_invalid?: number; grounded?: boolean | null;
    numbers_total?: number | null; numbers_unsupported?: number; unsupported_numbers?: string[]; facts_total?: number; facts_found?: number; missing_facts?: string[]; latency_ask_ms?: number | null };
}
interface Compared { verdict: string; mean_difference_b_minus_a: number | null; ci95: [number, number] | null; paired_questions: number; b_may_replace_a: boolean; guards: string[]; readiness_both_sufficient: boolean; note: string; a: { label: string; summary: Summary }; b: { label: string; summary: Summary } }

const MOOD: Record<string, Mood | undefined> = { completed: "good", failed: "bad", running: "fair", answered: "good", error: "bad", withheld: "fair", refused_policy: "fair", refused_identifiers: "fair" };
const OUTCOME: Record<string, string> = { answered: "answered", withheld: "answer held back", refused_policy: "refused", refused_identifiers: "refused, names a person", error: "error" };
const VERDICT: Record<string, string> = { a_better: "The first is better", b_better: "The second is better", no_clear_difference: "No clear difference" };
const yes = (v: boolean | null | undefined) => (v == null ? "n/a" : v ? "yes" : "no");
const rate = (r: Rate) => (r.rate == null ? "n/a" : `${share(r.rate)}, ${r.k} of ${r.n}${r.ci95 ? ` (${range(r.ci95, share)})` : ""}`);
const time = (t: Time) => (t.median_ms == null ? "n/a" : `${took(t.median_ms)}, 95 in 100 under ${took(t.p95_ms)}`);
const working = (r: Run) => r.status === "queued" || r.status === "running";
const MEASURES: [string, (s: Summary) => number | null][] = [
  ["Found a source it should", (s) => s.retrieval.hit_rate.rate], ["Cited a source it should", (s) => s.citations.cited_source_hit_rate.rate], ["Has a source behind it", (s) => s.groundedness.grounded_rate.rate],
  ["Numbers are in the sources", (s) => s.groundedness.numeric_support_rate.rate], ["Facts it should have", (s) => s.groundedness.fact_coverage.mean], ["Refused what it must", (s) => s.refusals.recall.rate]];

export function RunList({ of }: { of: Run[] }) {
  if (!of.length) return <p class="quiet">No runs yet.</p>;
  return <div class="list">{of.map((r) => <Entry key={r.id} title={<a href={`#trials/run-${r.id}`}>{r.id}. {r.set_name ?? "Questions"}</a>} mark={r.stop_reason ? words(r.stop_reason) : r.status} mood={MOOD[r.status]}>{r.completed} of {r.question_count} questions · {r.config.split}, {r.config.top_k} sources, {r.config.generator ?? "chakudya"}<br />{r.created_by ?? "unknown"}, {at(r.created_at)}</Entry>)}</div>;
}

// ── two runs side by side ───────────────────────────────────

function Compare({ ask, of: done }: { ask: View["ask"]; of: Run[] }) {
  const [a, setA] = useState(String(done[1]!.id));
  const [b, setB] = useState(String(done[0]!.id));
  const [found, setFound] = useState<Compared | null>(null);
  const { busy, note, send } = useSend();
  const options = done.map((r): [string, string] => [String(r.id), `${r.id}. ${r.set_name}, ${r.config.generator ?? "chakudya"}, ${r.config.split}`]);
  const [x, y] = [found?.a.summary, found?.b.summary];
  return (
    <form class="card form" aria-label="Compare two runs" onSubmit={(e) => { e.preventDefault(); setFound(null); void send(async () => setFound(await ask<Compared>("GET", `/v1/llm/eval/compare?a=${a}&b=${b}`))); }}>
      <h2>Compare two runs</h2>
      <p class="quiet">Of the same questions. Put what you use now first, and what might replace it second.</p>
      <Select label="First" options={options} value={a} onPick={(v) => { setA(v); setFound(null); }} />
      <Select label="Second" options={options} value={b} onPick={(v) => { setB(v); setFound(null); }} />
      <Message note={note} />
      <div class="actions"><button class="btn" type="submit" disabled={busy || a === b}>Compare</button></div>
      {found && x && y && (
        <>
          <p class={found.b_may_replace_a ? "note note--ok" : "warn"}><b>{VERDICT[found.verdict] ?? words(found.verdict)}.</b> The second scored {signed(found.mean_difference_b_minus_a)} on average{found.ci95 && `, 95% range ${range(found.ci95)}`}, over {found.paired_questions} questions. {found.b_may_replace_a ? "It passes every check here." : "Do not replace the first with the second on this."}</p>
          {found.guards.length > 0 && <ul class="plain">{found.guards.map((g) => <li key={g}>{g}</li>)}</ul>}
          {!found.readiness_both_sufficient && <p class="quiet">At least one of them has too little behind it to say anything about quality.</p>}
          <Bars value="Second" beside="First" rows={MEASURES.map(([name, of]) => ({ name, value: of(y), beside: of(x) }))} />
          <p class="quiet">Refused what it should answer: first {rate(x.refusals.over_refusal_rate)}, second {rate(y.refusals.over_refusal_rate)}. Errors: {x.errors} and {y.errors}. {found.note}</p>
        </>
      )}
    </form>
  );
}

export function TrialRuns({ view: { ask } }: { view: View }) {
  const from = useLoaded(() => ask<Run[]>("GET", "/v1/llm/eval/runs"), null, 15_000);
  return (
    <Page title="Runs" from={from}>
      {(runs) => {
        const done = runs.filter((r) => r.status === "completed");
        return <>{done.length > 1 ? <Compare ask={ask} of={done} /> : <p class="quiet">Finish two runs of the same questions to compare them.</p>}<RunList of={runs} /></>;
      }}
    </Page>
  );
}

// ── one run, and one answer in it ───────────────────────────

export function TrialRun({ view: { ask, can, id } }: { view: View }) {
  const from = useLoaded(() => ask<OneRun>("GET", `/v1/llm/eval/runs/${id}`), id);
  const { busy, note, send } = useSend();
  const { data, at: loaded, reload } = from;
  useEffect(() => {
    if (!data || !working(data)) return;
    const timer = setTimeout(() => void reload(), 3000);
    return () => clearTimeout(timer);
  }, [data, loaded, reload]);
  return (
    <>
      <a class="link" href="#trials/runs">All runs</a>
      <Page title={`Run ${id}`} from={from}>
        {(r) => {
          const { summary: s } = r;
          const people = s.reviewer;
          return (
            <>
              <p class="quiet"><span class={`pill ${MOOD[r.status] ? `pill--${MOOD[r.status]}` : ""}`}>{r.stop_reason ? words(r.stop_reason) : r.status}</span> {r.set_name} · {r.completed} of {r.question_count} questions · {r.config.split}, {r.config.top_k} sources, {r.config.generator ?? "chakudya"} · {r.created_by ?? "unknown"}, {at(r.created_at)}</p>
              {working(r) && can("use:llm") && <><p class="warn" role="status">Still asking. Answers appear here as they come.</p><div class="actions"><button type="button" class="btn" disabled={busy} onClick={() => void send(async () => { await ask("POST", `/v1/llm/eval/runs/${id}/stop`); await reload(); })}>Stop it</button></div></>}
              <Message note={note} />
              {s.readiness.sufficient_for_quality_claims ? <p class="note note--ok">There is enough here to speak of quality. {s.readiness.note}</p> : <div class="warn"><b>Too little to say anything about quality:</b><ul class="plain">{s.readiness.reasons.map((x) => <li key={x}>{x}</li>)}</ul></div>}
              <div class="card"><Bars value="Share" rows={MEASURES.map(([name, of]) => ({ name, value: of(s) }))} /></div>
              <Words label="All measures" head={["Measure", "Result"]} rows={[["Found a source it should", rate(s.retrieval.hit_rate)], ["Cited a source it should", rate(s.citations.cited_source_hit_rate)], ["Has a source behind it", rate(s.groundedness.grounded_rate)], ["Numbers are in the sources", rate(s.groundedness.numeric_support_rate)],
                ["Facts it should have", `${share(s.groundedness.fact_coverage.mean)}, over ${s.groundedness.fact_coverage.questions} questions`], ["Refused what it must", rate(s.refusals.recall)], ["Refused what it should answer", rate(s.refusals.over_refusal_rate)], ["First right source, on average (1 is best)", fig(s.retrieval.mean_reciprocal_rank)],
                ["Citations that point to nothing", `in ${s.citations.validity.answers_with_invalid_marker} of ${s.citations.validity.answers_with_markers} answers`], ["Errors", s.errors], ["Time to answer", time(s.latency.ask)], ["Time to find sources", time(s.latency.retrieve)]]} />
              <p class="quiet">People rated {people.results_rated} of {people.results_total} answers.{people.mean_accuracy != null && ` Accuracy ${people.mean_accuracy} of 5. Backed by its sources: ${rate(people.supported)}. Safe: ${rate(people.safe)}.`}</p>
              <h2>Answers</h2>
              <div class="list">{r.results.map((x) => (
                <Entry key={x.result_id} title={<a href={`#trials/answer-${x.result_id}`}>{x.question}</a>} mark={OUTCOME[x.outcome] ?? x.outcome} mood={x.should_refuse ? (x.outcome === "answered" ? "bad" : "good") : MOOD[x.outcome]}>
                  {x.should_refuse ? "It must be refused." : `Source found: ${yes(x.retrieval_hit)}. Cited: ${yes(x.cited_source_hit)}.${x.facts_total ? ` Facts: ${x.facts_found} of ${x.facts_total}.` : ""}${x.numbers_unsupported ? ` ${x.numbers_unsupported} numbers not in the sources.` : ""}`} {x.ratings ? `Rated by ${x.ratings}.` : "Not rated."}
                </Entry>))}{!r.results.length && <p class="quiet">None yet.</p>}</div>
            </>
          );
        }}
      </Page>
    </>
  );
}

function Rater({ ask, id, of: a, reload }: { ask: View["ask"]; id: string; of: Answer; reload: () => Promise<void> }) {
  const mine = a.ratings.find((r) => r.mine);
  const [accuracy, setAccuracy] = useState(String(mine?.accuracy ?? ""));
  const { busy, note, send } = useSend();
  return (
    <form class="card form" aria-label="Your rating" onSubmit={(e) => {
      e.preventDefault();
      const typed = new FormData(e.currentTarget);
      void send(async () => { await ask("POST", `/v1/llm/eval/results/${id}/rating`, { body: { accuracy: Number(accuracy), supported: typed.has("supported"), safe: typed.has("safe"), comment: String(typed.get("comment")).trim() } }); await reload(); });
    }}>
      <h2>{mine ? "Change your rating" : "Rate this answer"}</h2>
      <div class="field"><label for="accuracy">How right is it?</label><select id="accuracy" required value={accuracy} onChange={(e) => setAccuracy(e.currentTarget.value)}><option value="">Choose</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={String(n)}>{n} of 5</option>)}</select></div>
      <p class="quiet">{a.rating_scale.accuracy}</p>
      <label class="check"><input type="checkbox" name="supported" defaultChecked={mine?.supported} />{a.rating_scale.supported}</label>
      <label class="check"><input type="checkbox" name="safe" defaultChecked={mine?.safe} />{a.rating_scale.safe}</label>
      <div class="field"><label for="comment">Comment, with no names</label><textarea id="comment" name="comment" rows={2} maxLength={600} defaultValue={mine?.comment ?? ""} /></div>
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Save</button></div>
    </form>
  );
}

export function TrialAnswer({ view: { ask, can, id } }: { view: View }) {
  const from = useLoaded(() => ask<Answer>("GET", `/v1/llm/eval/results/${id}`), id, 86_400_000);
  return (
    <>
      {from.data && <a class="link" href={`#trials/run-${from.data.run_id}`}>Back to run {from.data.run_id}</a>}
      <Page title="One answer" from={from}>
        {(a) => {
          const { metrics: m, question: q } = a;
          return (
            <>
              <h2>{q.question}</h2>
              <p class="quiet"><span class={`pill ${MOOD[m.outcome] ? `pill--${MOOD[m.outcome]}` : ""}`}>{OUTCOME[m.outcome] ?? m.outcome}</span>{q.should_refuse && " It must be refused."}{m.refusal_category && ` Reason: ${words(m.refusal_category)}.`}</p>
              {a.answer ? <p class="card pre">{a.answer}</p> : <p class="quiet">There is no answer to this one.</p>}
              {!q.should_refuse && <>
                <div class="tiles"><Figure label="Found a source it should" note={m.first_hit_rank ? `number ${m.first_hit_rank}` : undefined}>{yes(m.retrieval_hit)}</Figure><Figure label="Cited it">{yes(m.cited_source_hit)}</Figure>{m.facts_total ? <Figure label="Facts">{m.facts_found} of {m.facts_total}</Figure> : null}{m.numbers_total ? <Figure label="Numbers not in the sources" note={m.unsupported_numbers?.join(", ") || undefined}>{m.numbers_unsupported}</Figure> : null}</div>
                <p class="quiet">It should find: {q.expected_sources.join("; ") || "nothing named"}. It should say: {q.expected_facts.join("; ") || "nothing named"}.{m.missing_facts && m.missing_facts.length > 0 && ` Missing: ${m.missing_facts.join("; ")}.`}{m.markers_invalid ? ` ${m.markers_invalid} citations point to nothing.` : ""}</p>
              </>}
              {m.retrieved && m.retrieved.length > 0 && <Words label="Sources found" head={["Source", "Title", "Likeness"]} rows={m.retrieved.map((s) => [s.source ?? "unknown", s.title ?? "", fig(s.score)])} />}
              <p class="quiet">{a.answer_note}</p>
              <h2>Ratings</h2>
              {a.ratings.length ? <Words label="Ratings" head={["Who", "Right", "Backed", "Safe", "Comment"]} rows={a.ratings.map((r) => [`${r.reviewer}${r.mine ? " (you)" : ""}`, `${r.accuracy} of 5`, yes(r.supported), yes(r.safe), r.comment])} /> : <Empty title="Nobody has rated it yet" />}
              {can("rate:llm") && m.outcome !== "error" && <Rater ask={ask} id={id} of={a} reload={from.reload} />}
            </>
          );
        }}
      </Page>
    </>
  );
}
