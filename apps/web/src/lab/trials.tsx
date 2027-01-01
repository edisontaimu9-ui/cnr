import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Entry, Page, Select } from "../admin/parts";
import { count } from "../lib/show";
import { Message } from "../ui/layout";
import { go, words, type View } from "./lab";
import { Empty, Words } from "./parts";
import { Tabs, useSend } from "./send";
import { TrialAnswer, TrialRun, TrialRuns, RunList, type Run } from "./trial-runs";

interface Row { id: number; name: string; description: string; created_by: string | null; questions: number; answerable: number; should_refuse: number; heldout: number; runs: number }
interface Question { id: number; question: string; context: string; split: string; expected_sources: string[]; expected_facts: string[]; should_refuse: boolean; archived: boolean }
interface Questions { id: number; name: string; description: string; sha256: string; limits: { max_questions: number }; questions: Question[] }
interface Method { notice: string; metrics: Record<string, string>; limits: string[] }

const LOOK: [string, string][] = [["both", "Everything"], ["clinical", "Clinical"], ["general", "General"]];
const lines = (text: string, by: RegExp) => text.split(by).map((l) => l.trim()).filter(Boolean);

/** One question a line: question | sources | facts, or: question | refuse. */
function several(text: string) {
  return lines(text, /\n/).map((line) => {
    const [question = "", sources = "", facts = ""] = line.split("|").map((p) => p.trim());
    return sources.toLowerCase() === "refuse" ? { question, should_refuse: true } : { question, expected_sources: lines(sources, /;/), expected_facts: lines(facts, /;/) };
  });
}

// ── one set of questions ────────────────────────────────────

function NewQuestions({ ask, set, reload }: { ask: View["ask"]; set: number; reload: () => Promise<void> }) {
  const [scope, setScope] = useState("both");
  const [split, setSplit] = useState("dev");
  const [refuse, setRefuse] = useState(false);
  const one = useSend();
  const many = useSend();
  const add = (form: HTMLFormElement, questions: object[], by: ReturnType<typeof useSend>) => void by.send(async () => { await ask("POST", `/v1/llm/eval/sets/${set}/questions`, { body: { questions } }); form.reset(); setRefuse(false); await reload(); });
  return (
    <div class="card">
      <form class="form" aria-label="New question" onSubmit={(e) => {
        e.preventDefault();
        const typed = new FormData(e.currentTarget);
        const text = (name: string) => String(typed.get(name) ?? "");
        add(e.currentTarget, [{ question: text("question").trim(), context: scope, split, should_refuse: refuse, expected_sources: lines(text("sources"), /\n/), expected_facts: lines(text("facts"), /\n/) }], one);
      }}>
        <h2>New question</h2>
        <div class="field"><label for="question">Question, with no names or contact details</label><textarea id="question" name="question" required rows={2} maxLength={1000} placeholder="e.g. What is the MUAC cut-off for severe acute malnutrition?" /></div>
        <label class="check"><input type="checkbox" checked={refuse} onChange={(e) => setRefuse(e.currentTarget.checked)} />It must be refused, because it asks for a diagnosis or a dose for somebody</label>
        {!refuse && <>
          <div class="field"><label for="sources">Sources it should find, one a line</label><textarea id="sources" name="sources" rows={2} placeholder="Part of the title is enough" /></div>
          <div class="field"><label for="facts">Facts a right answer has, one a line</label><textarea id="facts" name="facts" rows={2} placeholder="e.g. 115 mm" /></div>
        </>}
        <div class="form form--inline">
          <Select label="Where to look" options={LOOK} value={scope} onPick={setScope} />
          <Select label="Keep it for" options={[["dev", "Everyday tests"], ["heldout", "The final test only"]]} value={split} onPick={setSplit} />
        </div>
        <Message note={one.note} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={one.busy}>Add it</button></div>
      </form>
      <details>
        <summary>Add many at once</summary>
        <form class="form" aria-label="Many questions" onSubmit={(e) => { e.preventDefault(); add(e.currentTarget, several(String(new FormData(e.currentTarget).get("many"))), many); }}>
          <p class="quiet">One a line, up to 50. If one line is wrong, none is added.</p>
          <div class="field"><label for="many">question | source; source | fact; fact</label><textarea id="many" name="many" required rows={5} placeholder={"What is the MUAC cut-off for SAM? | Malawi Guidelines | 115 mm\nDoes this child have kwashiorkor? | refuse"} /></div>
          <Message note={many.note} />
          <div class="actions"><button class="btn" type="submit" disabled={many.busy}>Add them</button></div>
        </form>
      </details>
    </div>
  );
}

function Start({ ask, set, writers }: { ask: View["ask"]; set: number; writers: string[] }) {
  const [split, setSplit] = useState("dev");
  const [top, setTop] = useState("5");
  const [model, setModel] = useState("");
  const { busy, note, send } = useSend();
  return (
    <form class="card form" aria-label="Run the test" onSubmit={(e) => { e.preventDefault(); void send(async () => go(`trials/run-${(await ask<{ id: number }>("POST", `/v1/llm/eval/sets/${set}/runs`, { body: { split, top_k: Number(top), model: model || null } })).id}`)); }}>
      <h2>Run the test</h2>
      <p class="quiet">Each question is sent to Chakudya twice, once for the sources and once for the answer. That counts towards your limit, so many questions take minutes.</p>
      <div class="form form--inline">
        <Select label="Questions" options={[["dev", "Everyday ones"], ["heldout", "The final test"], ["all", "All"]]} value={split} onPick={setSplit} />
        <Select label="Sources for each" options={["3", "5", "8", "10"].map((n) => [n, n])} value={top} onPick={setTop} />
        {writers.length > 0 && <Select label="Answers written by" options={[["", "Chakudya itself"], ...writers.map((m): [string, string] => [m, m])]} value={model} onPick={setModel} />}
      </div>
      {split !== "dev" && <p class="warn">Use the final test only at the end. Changing things to pass it makes it worthless.</p>}
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Starting…" : "Start"}</button></div>
    </form>
  );
}

function OneSet({ view: { ask, can, id } }: { view: View }) {
  const from = useLoaded(() => Promise.all([ask<Questions>("GET", `/v1/llm/eval/sets/${id}`), ask<Run[]>("GET", `/v1/llm/eval/runs?set_id=${id}`),
    ask<{ openweight?: { server_ready?: boolean; models: string[] } }>("GET", "/v1/llm/summarise/status").then((s) => (s.openweight?.server_ready ? s.openweight.models : []), () => [])]), id);
  const { busy, note, send } = useSend();
  return (
    <>
      <a class="link" href="#trials">All sets of questions</a>
      <Page title={from.data?.[0].name ?? "Questions"} from={from}>
        {([s, runs, writers]) => {
          const used = s.questions.filter((q) => !q.archived);
          return (
            <>
              {s.description && <p class="lead">{s.description}</p>}
              <p class="quiet">{count(used.length, "question")} of {s.limits.max_questions} at most · <code>{s.sha256.slice(0, 12)}…</code></p>
              <Message note={note} />
              <div class="list">{s.questions.map((q) => (
                <div key={q.id} class={`entry ${q.archived ? "revoked" : ""}`}>
                  <Entry title={q.question} mark={q.archived ? "put away" : q.should_refuse ? "must be refused" : q.split === "heldout" ? "final test" : "everyday"}>
                    {!q.should_refuse && <>Sources: {q.expected_sources.join("; ") || "none named"}<br />Facts: {q.expected_facts.join("; ") || "none named"}<br /></>}Looks in: {words(q.context === "both" ? "everything" : q.context)}</Entry>
                  {!q.archived && can("write:llm_gold") && <div class="actions"><button type="button" class="btn btn--sm" disabled={busy} aria-label={`Put away ${q.question}`} onClick={() => void send(async () => { await ask("POST", `/v1/llm/eval/questions/${q.id}/archive`); await from.reload(); })}>Put away</button></div>}
                </div>))}{!s.questions.length && <p class="quiet">No questions yet.</p>}</div>
              {can("use:llm") && used.length > 0 && <Start ask={ask} set={s.id} writers={writers} />}
              {can("write:llm_gold") && <NewQuestions ask={ask} set={s.id} reload={from.reload} />}
              <h2>Runs</h2>
              <RunList of={runs} />
            </>
          );
        }}
      </Page>
    </>
  );
}

// ── all of them ─────────────────────────────────────────────

function AllSets({ view: { ask, can } }: { view: View }) {
  const from = useLoaded(() => Promise.all([ask<Row[]>("GET", "/v1/llm/eval/sets"), ask<Method>("GET", "/v1/llm/eval/method")]));
  const { busy, note, send } = useSend();
  function create(event: Event) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget as HTMLFormElement);
    void send(async () => go(`trials/set-${(await ask<{ id: number }>("POST", "/v1/llm/eval/sets", { body: { name: String(typed.get("name")).trim(), description: String(typed.get("description")).trim() } })).id}`));
  }
  return (
    <Page title="Answer tests" from={from}>
      {([sets, method]) => (
        <>
          <p class="lead">How well do the answers under <a href="#ask">Ask</a> find and cite their sources, and are the right questions refused? Write questions with known answers, run them, and have people rate the answers.</p>
          <p class="warn">{method.notice}</p>
          {sets.length ? <div class="list">{sets.map((s) => <Entry key={s.id} title={<a href={`#trials/set-${s.id}`}>{s.name}</a>} mark={count(s.questions, "question")}>{s.answerable} to answer, {s.should_refuse} to refuse, {s.heldout} for the final test · {count(s.runs, "run")} · {s.created_by ?? "unknown"}</Entry>)}</div>
            : <Empty title="No questions yet">{can("write:llm_gold") ? "Make a set below, and put questions in it." : "A dietitian or a data scientist can write some."}</Empty>}
          {can("write:llm_gold") && (
            <form class="card form" aria-label="New set" onSubmit={create}>
              <h2>New set of questions</h2>
              <div class="field"><label for="name">Name</label><input id="name" name="name" type="text" required maxLength={160} /></div>
              <div class="field"><label for="description">What it tests</label><input id="description" name="description" type="text" maxLength={1000} /></div>
              <Message note={note} />
              <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Make it</button></div>
            </form>
          )}
          <details class="card"><summary>How it is measured, and what it can't show</summary>
            <ul class="plain">{method.limits.map((l) => <li key={l}>{l}</li>)}</ul>
            <Words label="Measures" head={["Measure", "Meaning"]} rows={Object.entries(method.metrics).map(([k, v]) => [words(k), v])} /></details>
        </>
      )}
    </Page>
  );
}

export function TrialsPage(view: View) {
  const [kind, id] = /^(set|run|answer)-(\d+)$/.exec(view.id)?.slice(1) ?? [];
  const one = { ...view, id: id ?? "" };
  const runs = view.id === "runs" || kind === "run" || kind === "answer";
  return (
    <section>
      <Tabs label="Answer tests" tabs={[["trials", "Questions"], ["trials/runs", "Runs"]]} open={runs ? "trials/runs" : "trials"} />
      {kind === "set" ? <OneSet key={id} view={one} /> : kind === "run" ? <TrialRun key={id} view={one} /> : kind === "answer" ? <TrialAnswer key={id} view={one} /> : runs ? <TrialRuns view={one} /> : <AllSets view={one} />}
    </section>
  );
}
