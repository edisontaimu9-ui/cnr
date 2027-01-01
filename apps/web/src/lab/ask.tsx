import { useEffect, useRef, useState } from "preact/hooks";
import { problemOf, useLoaded } from "../admin/data";
import { Chips, Page, Select } from "../admin/parts";
import { took } from "../lib/show";
import { words, type View } from "./lab";
import { Warnings } from "./parts";

interface Rules { notice: string; identifiers: { default: string; max_chars: number }; limits: { per_minute_per_key: number } }
interface Source { id: number; source: string | null; title: string | null; cited: boolean }
interface Answer { answer: string; intent: string; context: string; grounded: boolean; citations: Source[]; answer_withheld: boolean; warnings: string[]; masked_question?: string; latency_ms: number | null }
interface Passages { count: number; chunks: { rank: number; source: string | null; title: string | null; context: string | null; score: number | null; snippet: string; truncated: boolean }[]; warnings: string[]; masked_question?: string; latency_ms: number }
type Turn = { who: "me"; text: string } | { who: "answer"; of: Answer } | { who: "passages"; of: Passages } | { who: "refused"; text: string } | { who: "waiting" };
type Scope = "both" | "clinical" | "general";

const PATIENCE = 90_000;
const WAITING: Turn = { who: "waiting" };

/** The answer, with each [1] that names a listed source made into a link to it. */
function Cited({ of: a, turn }: { of: Answer; turn: number }) {
  const listed = new Set(a.citations.map((c) => c.id));
  return (
    <p class="pre">
      {a.answer.split(/(\[\d{1,3}\])/).map((part, i) => {
        const id = Number(/^\[(\d+)\]$/.exec(part)?.[1]);
        return listed.has(id) ? <button key={i} type="button" class="cite" aria-label={`Show source ${id}`} onClick={() => { const s = document.getElementById(`source-${turn}-${id}`); s?.scrollIntoView({ block: "center" }); s?.focus(); }}>{id}</button> : part;
      })}
    </p>
  );
}

const Hidden = ({ text }: { text: string | undefined }) => (text ? <p class="quiet">What identifies a person was hidden. This was sent: {text}</p> : null);

function Shown({ of: t, turn }: { of: Turn; turn: number }) {
  if (t.who === "me") return <p class="said pre">{t.text}</p>;
  if (t.who === "waiting") return <p class="quiet" role="status">Looking for it…</p>;
  if (t.who === "refused") return <p class="note note--err">{t.text}</p>;
  if (t.who === "passages") {
    return (
      <article class="entry">
        <p class="quiet">{t.of.count ? `${t.of.count} passages` : "Nothing found"}, {took(t.of.latency_ms)}</p>
        {t.of.chunks.map((c) => <div key={c.rank}><h3>{c.rank}. {c.title || c.source || "Source"}</h3><p class="quiet">{[c.title && c.source, c.context, c.score !== null && `likeness ${c.score}`].filter(Boolean).join(" · ")}</p><p class="pre">{c.snippet}{c.truncated && " …"}</p></div>)}
        <Warnings of={t.of.warnings} /><Hidden text={t.of.masked_question} />
      </article>
    );
  }
  const a = t.of;
  return (
    <article class="entry">
      <div class="pills"><span class={`pill pill--${a.grounded ? "good" : "fair"}`}>{a.grounded ? "has sources" : "no source behind it"}</span><span class="pill">{words(a.intent)}</span>{a.latency_ms !== null && <span class="pill">{took(a.latency_ms)}</span>}</div>
      <Cited of={a} turn={turn} />
      <Warnings of={a.warnings} /><Hidden text={a.masked_question} />
      {a.citations.length > 0 && <><h3>Sources</h3><ol class="sources">{a.citations.map((c) => <li key={c.id} id={`source-${turn}-${c.id}`} tabIndex={-1} value={c.id}>{c.title || c.source || "Source"}{c.title && c.source && `, ${c.source}`}{!c.cited && <span class="quiet"> (not used in the answer)</span>}</li>)}</ol></>}
    </article>
  );
}

export function AskPage({ ask }: View) {
  const from = useLoaded(() => ask<Rules>("GET", "/v1/llm/contract"), null, 86_400_000);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [typed, setTyped] = useState("");
  const [scope, setScope] = useState<Scope>("both");
  const [wanted, setWanted] = useState("ask");
  const [strict, setStrict] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (turns.length) end.current?.scrollIntoView({ block: "nearest" }); }, [turns]);

  async function send(identifiers: string) {
    const text = typed.trim();
    if (!text || busy) return;
    // Chakudya needs the last few turns to know what "it" means. They are kept only on this page.
    const history = turns.flatMap((t) => (t.who === "me" ? [{ role: "user", text: t.text }] : t.who === "answer" && !t.of.answer_withheld ? [{ role: "assistant", text: t.of.answer.slice(0, 4000) }] : [])).slice(-6);
    setBusy(true);
    setTyped("");
    setTurns([...turns, { who: "me", text }, WAITING]);
    let reply: Turn;
    try {
      reply = wanted === "ask" ? { who: "answer", of: await ask<Answer>("POST", "/v1/llm/ask", { body: { question: text, context: scope, top_k: 6, history, identifiers }, wait: PATIENCE }) }
        : { who: "passages", of: await ask<Passages>("POST", "/v1/llm/retrieve", { body: { query: text, context: scope, top_k: 5, identifiers }, wait: PATIENCE }) };
    } catch (error) { reply = { who: "refused", text: problemOf(error) }; }
    setTurns((now) => now.map((t) => (t === WAITING ? reply : t)));
    setBusy(false);
  }
  return (
    <Page title="Ask" from={from}>
      {(rules) => {
        const identifiers = strict || (rules.identifiers.default === "mask" ? "mask" : "reject");
        return (
          <>
            <p class="lead">Questions about criteria, guidelines, foods and formulas. Answers come from Chakudya's documents and foods, each with its sources.</p>
            <p class="warn">{rules.notice}</p>
            {turns.length > 0 && <div class="talk" role="log" aria-label="Questions and answers">{turns.map((t, i) => <Shown key={i} of={t} turn={i} />)}<div ref={end} /></div>}
            <form class="card form" aria-label="Ask a question" onSubmit={(e) => { e.preventDefault(); void send(identifiers); }}>
              <div class="field"><label for="question">Your question, with no names or contact details</label><textarea id="question" required rows={3} maxLength={rules.identifiers.max_chars} value={typed} onInput={(e) => setTyped(e.currentTarget.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void send(identifiers); } }} /></div>
              <Chips label="Where to look" options={[["both", "Everything"], ["clinical", "Clinical"], ["general", "General"]]} value={scope} onPick={setScope} />
              <div class="form form--inline">
                <Select label="Give me" options={[["ask", "An answer with its sources"], ["retrieve", "Only the passages"]]} value={wanted} onPick={setWanted} />
                <Select label="If it identifies somebody" options={[["reject", "Refuse to send it"], ["mask", "Hide that and send it"]]} value={identifiers} onPick={setStrict} />
              </div>
              <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Asking…" : "Ask"}</button>{turns.length > 0 && <button class="btn" type="button" disabled={busy} onClick={() => setTurns([])}>Start again</button>}</div>
              <p class="quiet">Kept on this page only, and gone when you leave it. Up to {rules.limits.per_minute_per_key} questions a minute.</p>
            </form>
          </>
        );
      }}
    </Page>
  );
}
