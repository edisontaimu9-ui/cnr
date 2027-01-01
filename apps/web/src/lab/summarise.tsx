import { useState } from "preact/hooks";
import { useLoaded, type Ask } from "../admin/data";
import { Entry, Page, Select, type Mood } from "../admin/parts";
import { CopyButton, Message } from "../ui/layout";
import { words, type View } from "./lab";
import { Warnings } from "./parts";
import { useSend } from "./send";

interface Writer { ready: boolean; problem: string | null; models: string[]; default_model: string }
interface Status { summarisation: Writer; openweight: Writer; limits: { max_note_chars: number }; notice: string }
interface Fact { id: string; kind: string; term: string; status: string; value?: number | null; unit?: string | null; plausible?: boolean; unit_guessed?: boolean; evidence: string }
interface Summary {
  text: string; generated_by: { model: string }; sentences: { text: string; facts: string[]; flags?: { detail: string; words: string[] }[] }[];
  rejected: { count: number; reasons: Record<string, number> }; coverage?: { not_mentioned: string[] };
}
interface Result { request_id: string; warnings: string[]; masked_note?: string; extraction: { facts: Fact[]; limits: string[] }; summary: Summary | null; review: { expires_in_s: number; checklist: string[] } }

const MOOD: Record<string, Mood | undefined> = { uncertain: "fair" };
const SAYS: Record<string, string> = { negated: "not there", historical: "in the past" };
const WHY: Record<string, string> = { NUMBER: "a number that is not in the note", MEASUREMENT: "a measurement that does not match", ENTITY: "a term that is not one of the facts", NEGATION: "yes where the note says no, or the reverse", SCREEN: "a diagnosis or a prescription", IDENTIFIER: "something that identifies a person", NO_FACT: "no fact behind it", FORMAT: "the wrong form" };
const value = (f: Fact) => `${f.value} ${f.unit ?? ""}${f.plausible === false ? ", not plausible" : ""}${f.unit_guessed ? ", unit guessed" : ""}`;

function Written({ of: s }: { of: Summary | null }) {
  if (!s) return <p class="quiet">Only the facts were asked for.</p>;
  return (
    <div class="card">
      {s.sentences.length ? <ol class="sources">{s.sentences.map((x) => (
        <li key={x.text}>{x.text} {x.facts.map((id) => <button key={id} type="button" class="cite" aria-label={`Show fact ${id}`} onClick={() => { const f = document.getElementById(`fact-${id}`); f?.scrollIntoView({ block: "center" }); f?.focus(); }}>{id}</button>)}
          {x.flags?.map((f) => <span key={f.detail} class="warn-line">Check {f.words.join(", ")}: {f.detail}</span>)}</li>))}</ol>
        : <p class="note note--err">No sentence passed the checks, so there is no summary.</p>}
      {s.rejected.count > 0 && <p class="warn">{s.rejected.count} sentence{s.rejected.count === 1 ? " was" : "s were"} thrown away for: {Object.keys(s.rejected.reasons).map((r) => WHY[r] ?? r).join("; ")}.</p>}
      {s.coverage && s.coverage.not_mentioned.length > 0 && <p class="quiet">Facts it leaves out: {s.coverage.not_mentioned.join(", ")}.</p>}
      <p class="quiet">Written by {s.generated_by.model}, which was shown the facts and never the note.</p>
    </div>
  );
}

/** The summary can be copied only once a clinician has said what was checked. */
function Review({ ask, of: r }: { ask: Ask; of: Result }) {
  const [facts, setFacts] = useState(false);
  const [numbers, setNumbers] = useState(false);
  const [done, setDone] = useState<{ decision: string; says: string } | null>(null);
  const [text, setText] = useState(r.summary?.text ?? "");
  const { busy, note, send } = useSend();
  const decide = (decision: string) => void send(async () => setDone({ decision, says: (await ask<{ detail: string }>("POST", "/v1/llm/summarise/review", { body: { request_id: r.request_id, decision, facts_checked: facts, numbers_checked: numbers } })).detail }));
  return (
    <form class="card form" aria-label="Clinician's check" onSubmit={(e) => { e.preventDefault(); decide("accepted"); }}>
      <h2>A clinician must check it</h2>
      {done ? (
        <>
          <p class={`note note--${done.decision === "rejected" ? "err" : "ok"}`}>{done.says}</p>
          {done.decision !== "rejected" && text && <><div class="field"><label for="checked">The summary</label><textarea id="checked" rows={6} readOnly={done.decision === "accepted"} value={text} onInput={(e) => setText(e.currentTarget.value)} /></div><div class="actions"><CopyButton text={text} label="Copy it" primary /></div></>}
        </>
      ) : (
        <>
          <p class="quiet">This helps a decision and is not a record. {r.summary && "The summary can be copied after you have checked it. "}You have {Math.round(r.review.expires_in_s / 60)} minutes.</p>
          <label class="check"><input type="checkbox" checked={facts} onChange={(e) => setFacts(e.currentTarget.checked)} />{r.review.checklist[0]}</label>
          <label class="check"><input type="checkbox" checked={numbers} onChange={(e) => setNumbers(e.currentTarget.checked)} />{r.review.checklist[1]}</label>
          <p class="quiet">{r.review.checklist[2]}</p>
          <Message note={note} />
          <div class="actions">
            <button class="btn btn--primary" type="submit" disabled={busy || !facts || !numbers}>Accept</button>
            {r.summary && <button class="btn" type="button" disabled={busy || !facts || !numbers} onClick={() => decide("accepted_with_edits")}>Accept, and change it</button>}
            <button class="btn btn--danger" type="button" disabled={busy} onClick={() => decide("rejected")}>Reject</button>
          </div>
        </>
      )}
    </form>
  );
}

function Form({ ask, can, of: s }: { ask: Ask; can: View["can"]; of: Status }) {
  const { summarisation: groq, openweight: own } = s;
  const ready = groq.ready || own.ready;
  const [note, setNote] = useState("");
  const [strict, setStrict] = useState("reject");
  const [write, setWrite] = useState(ready);
  const [provider, setProvider] = useState<"groq" | "openweight">(groq.ready || !own.ready ? "groq" : "openweight");
  const writer = provider === "groq" ? groq : own;
  const [model, setModel] = useState(writer.default_model);
  const [found, setFound] = useState<Result | null>(null);
  const { busy, note: says, send } = useSend();
  function read(event: Event) {
    event.preventDefault();
    setFound(null);
    void send(async () => setFound(await ask<Result>("POST", "/v1/llm/summarise", { body: { note: note.trim(), identifiers: strict, use_model: write, model: write ? model : null, provider }, wait: 120_000 })));
  }
  return (
    <>
      <form class="card form" aria-label="The note" onSubmit={read}>
        <div class="field"><label for="note">Note, without names, numbers or addresses of people</label><textarea id="note" required rows={8} maxLength={s.limits.max_note_chars} spellcheck={false} value={note} onInput={(e) => setNote(e.currentTarget.value)} /></div>
        <Select label="If it identifies somebody" options={[["reject", "Refuse the note"], ["mask", "Hide that and go on"]]} value={strict} onPick={setStrict} />
        <label class="check"><input type="checkbox" disabled={!ready} checked={write} onChange={(e) => setWrite(e.currentTarget.checked)} />Also write a short summary from the facts</label>
        {!ready && <p class="quiet">No model is set up to write one: {groq.problem} The facts still work.</p>}
        {write && (
          <div class="form form--inline">
            {groq.ready && own.ready && <Select label="Written on" options={[["groq", "Groq"], ["openweight", "Your own server"]]} value={provider} onPick={(p) => { setProvider(p); setModel((p === "groq" ? groq : own).default_model); }} />}
            <Select label="Model" options={writer.models.map((m) => [m, m])} value={model} onPick={setModel} />
          </div>
        )}
        <Message note={says} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Reading…" : "Read the note"}</button>{(note || found) && <button class="btn" type="button" disabled={busy} onClick={() => { setNote(""); setFound(null); }}>Clear everything</button>}</div>
        <p class="quiet">Nothing is stored. It is gone when you leave this page.</p>
      </form>
      {found && (
        <>
          <Warnings of={found.warnings} />
          {found.masked_note && <details class="card"><summary>The note, with what identifies a person hidden</summary><p class="pre">{found.masked_note}</p></details>}
          <h2>Summary</h2>
          <Written of={found.summary} />
          <h2>Facts</h2>
          {found.extraction.facts.length ? <div class="list">{found.extraction.facts.map((f) => (
            <div key={f.id} id={`fact-${f.id}`} tabIndex={-1}>
              <Entry title={`${f.id}. ${f.term}${f.value == null ? "" : `: ${value(f)}`}`} mark={SAYS[f.status] ?? words(f.status)} mood={MOOD[f.status]}>{words(f.kind)} · in the note: "{f.evidence}"</Entry>
            </div>))}</div> : <p class="quiet">None found.</p>}
          <ul class="plain">{found.extraction.limits.map((l) => <li key={l}>{l}</li>)}</ul>
          {can("review:llm") && <Review key={found.request_id} ask={ask} of={found} />}
        </>
      )}
    </>
  );
}

export function SummarisePage({ ask, can }: View) {
  const from = useLoaded(() => ask<Status>("GET", "/v1/llm/summarise/status"), null, 86_400_000);
  return (
    <Page title="Summarise a note" from={from}>
      {(s) => <><p class="lead">Lists the facts in a clinical note and, if you want, writes a short summary of them. Every number and term in it is checked against the note.</p><p class="warn">{s.notice}</p><Form ask={ask} can={can} of={s} /></>}
    </Page>
  );
}
