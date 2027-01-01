import { useState } from "preact/hooks";
import { problemOf, useLoaded, type Ask } from "../admin/data";
import { Page, Part, Select } from "../admin/parts";
import { number } from "../lib/show";
import { Message, type Note } from "../ui/layout";
import { share, words, type View } from "./lab";
import { Figure, Warnings, Words } from "./parts";
import { useSend } from "./send";
import { cut, label, language, LANGUAGES } from "./words";

interface Info { notice: string; engine: string; languages: { code: string; name: string; support: string }[]; lexicon_file_errors: string[]; limits: { chars_per_text: number }; lexicon: { terms: number; clinically_reviewed: number }; labels: Record<string, string> }
interface Entity { start: number; end: number; label: string; norm: string; value?: number | null; unit?: string | null; attributes?: { negated?: boolean; uncertain?: boolean; historical?: boolean; family?: boolean } }
interface Term { term: string; count: number }
interface Sides { present: Term[]; negated: Term[]; uncertain: Term[] }
interface Found {
  language: { overall: string; code_switching: boolean }; entities: Entity[]; warnings: string[]; identifiers: { found: number; types: Record<string, number> };
  record: { conditions: Sides; symptoms: Sides; foods: Term[]; food_groups: Term[]; interventions: Term[]; nutrients: Term[]; populations: Term[]; measurements: Record<string, { value: number; unit: string | null; text: string; food?: string; plausible?: boolean }[]> };
  classification: { document_type: { label: string }; topics: { topic: string; strength: string; evidence: string[] }[] };
}
interface Score { expected: number; found: number; precision: number | null; recall: number | null; f1: number | null }
interface Slip { sentence: string; label: string; text: string }
interface Benchmark { sentences: number; notice: string; overall: { f1: number }; context_flag_accuracy: number; per_label: Record<string, Score>; missed: Slip[]; extra: Slip[] }

const SAMPLES: [string, string][] = [
  ["Clinical note", "A 14 month old child presented with severe acute malnutrition. MUAC 10.8 cm, weight 6.2 kg and bilateral pitting oedema. No fever, denies vomiting. Hb 7.9 g/dL. Started F-75 and RUTF. Plan: nutrition counselling for the mother."],
  ["English and Chichewa", "The child was admitted with swelling of the feet. Mwana sakudya nsima, amadya phala ndi mkaka wa m'mawere, akutsegula m'mimba kwa masabata awiri. Palibe kusanza. Mother says he has had no fever."],
  ["Diet record", "24-hour recall: breakfast was 2 cups of porridge with sugar and 1 egg. Lunch: 3 plates of nsima with beans and pumpkin leaves. Supper: nsima with usipa. Drank tea and water. No milk."],
];
const OVERALL: Record<string, string> = { ...LANGUAGES, mixed: "More than one", unknown: "Too few words" };

// ── what was found ──────────────────────────────────────────

/** The text again, with what was found marked and named. An identifier is never shown. */
function Marked({ text, entities }: { text: string; entities: Entity[] }) {
  const parts = [];
  let at = 0;
  for (const e of entities) {
    if (e.start < at) continue;
    const how = (["negated", "uncertain", "historical", "family"] as const).filter((k) => e.attributes?.[k]);
    parts.push(cut(text, at, e.start), <mark key={e.start} class={e.label === "PHI" ? "mark--hide" : how.includes("negated") ? "mark--not" : ""}>
      <span>{e.label === "PHI" ? "hidden" : cut(text, e.start, e.end)}</span> <small>{[label(e.label), ...how].join(", ")}</small></mark>);
    at = e.end;
  }
  return <p class="marked">{parts}{cut(text, at, Infinity)}</p>;
}

const list = (terms: Term[]) => terms.map((t) => `${t.term}${t.count > 1 ? ` ×${t.count}` : ""}`).join(", ");

function Result({ text, of: r }: { text: string; of: Found }) {
  const { record, classification: kind } = r;
  const lines: [string, string][] = ([["Conditions", record.conditions.present], ["Conditions ruled out", record.conditions.negated], ["Conditions in doubt", record.conditions.uncertain], ["Symptoms", record.symptoms.present], ["Symptoms ruled out", record.symptoms.negated],
    ["Symptoms in doubt", record.symptoms.uncertain], ["Foods", record.foods], ["Food groups", record.food_groups], ["Interventions", record.interventions], ["Nutrients", record.nutrients], ["Patient groups", record.populations]] as [string, Term[]][])
    .filter(([, t]) => t.length).map(([name, t]) => [name, list(t)]);
  const measured = Object.entries(record.measurements).flatMap(([name, all]) => all.map((m) => [words(name), `${m.value}${m.unit ? ` ${m.unit}` : ""}`, m.text, [m.food && `of ${m.food}`, m.plausible === false && "check it, not plausible"].filter(Boolean).join(", ")]));
  return (
    <div role="status">
      <section>
        {r.identifiers.found > 0 && <p class="note note--err"><b>It identifies a person</b> ({Object.keys(r.identifiers.types).join(", ").toLowerCase()}). That is hidden below and was not stored. Take it out before you use the text again.</p>}
        <div class="tiles">
          <Figure label="Language" note={r.language.code_switching ? "switches between them" : undefined}>{OVERALL[r.language.overall] ?? r.language.overall}</Figure>
          <Figure label="Looks like">{words(kind.document_type.label)}</Figure>
          <Figure label="Things found">{r.entities.filter((e) => e.label !== "PHI").length}</Figure>
        </div>
        <div class="card"><h3>In the text</h3><Marked text={text} entities={r.entities} /></div>
        {lines.length > 0 && <><h3>As a record</h3><dl class="does">{lines.map(([name, what]) => <div key={name}><dt>{name}</dt><dd>{what}</dd></div>)}</dl></>}
        {measured.length > 0 && <Words label="Measurements" head={["Measurement", "Value", "In the text", "Note"]} rows={measured} />}
        {kind.topics.length > 0 && <><h3>Topics</h3><ul class="plain">{kind.topics.map((t) => <li key={t.topic}><b>{words(t.topic)}</b>, {t.strength}{t.evidence.length > 0 && `: ${t.evidence.join(", ")}`}</li>)}</ul></>}
        <Warnings of={r.warnings} />
      </section>
    </div>
  );
}

function Analyse({ ask, most }: { ask: Ask; most: number }) {
  const [text, setText] = useState("");
  const [strict, setStrict] = useState("mask");
  const [found, setFound] = useState<{ text: string; of: Found } | null>(null);
  const { busy, note, send } = useSend();
  return (
    <>
      <form class="card form" aria-label="Read a text" onSubmit={(e) => { e.preventDefault(); setFound(null); void send(async () => setFound({ text, of: (await ask<{ results: Found[] }>("POST", "/v1/nlp/analyze", { body: { texts: [text], identifiers: strict } })).results[0]! })); }}>
        <h2>Read a text</h2>
        <div class="chips" role="group" aria-label="Samples">{SAMPLES.map(([name, sample]) => <button key={name} type="button" onClick={() => setText(sample)}>{name}</button>)}</div>
        <div class="field"><label for="text">Text without names or numbers of people</label><textarea id="text" required rows={7} maxLength={most} spellcheck={false} value={text} onInput={(e) => setText(e.currentTarget.value)} /></div>
        <Select label="If it identifies somebody" options={[["mask", "Hide that and go on"], ["reject", "Refuse the text"]]} value={strict} onPick={setStrict} />
        <Message note={note} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Reading…" : "Read it"}</button></div>
        <p class="quiet">The text is not stored.</p>
      </form>
      {found && <Result text={found.text} of={found.of} />}
    </>
  );
}

// ── the engine itself ───────────────────────────────────────

function Check({ ask }: { ask: Ask }) {
  const [b, setB] = useState<Benchmark | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  return (
    <div class="card">
      <h2>Check the engine</h2>
      <p class="quiet">Runs it on a few made-up sentences, to notice when a change breaks something. It says nothing about real notes.</p>
      <div class="actions"><button type="button" class="btn" onClick={() => void ask<Benchmark>("GET", "/v1/nlp/benchmark").then(setB, (error: unknown) => setNote({ kind: "err", text: problemOf(error) }))}>Run the check</button></div>
      <Message note={note} />
      {b && (
        <>
          <div class="tiles"><Figure label="F1" note={`${b.sentences} sentences`}>{share(b.overall.f1)}</Figure><Figure label="Right about no, maybe and family">{share(b.context_flag_accuracy)}</Figure></div>
          <Words label="Results of the check" head={["Kind", "Expected", "Found", "Precision", "Recall"]} rows={Object.entries(b.per_label).map(([k, s]) => [label(k), s.expected, s.found, share(s.precision), share(s.recall)])} />
          {b.missed.length + b.extra.length > 0 ? <Words label="Mistakes" head={["Text", "Kind", "Mistake", "Sentence"]} rows={[...b.missed.map((m) => [m.text, label(m.label), "missed", m.sentence]), ...b.extra.map((m) => [m.text, label(m.label), "should not be there", m.sentence])]} /> : <p class="quiet">Nothing missed and nothing extra.</p>}
          <p class="quiet">{b.notice}</p>
        </>
      )}
    </div>
  );
}

function Terms({ ask, kinds }: { ask: Ask; kinds: string[] }) {
  const [typed, setTyped] = useState("");
  const [sought, setSought] = useState("");
  const [kind, setKind] = useState("");
  const [lang, setLang] = useState("");
  const from = useLoaded(() => ask<{ total: number; terms: { term: string; norm: string; label: string; group: string; lang: string }[] }>("GET", `/v1/nlp/lexicon?${new URLSearchParams({ limit: "500", ...(sought && { q: sought }), ...(kind && { label: kind }), ...(lang && { lang }) })}`), `${sought}\n${kind}\n${lang}`, 86_400_000);
  return (
    <>
      <form class="form form--inline" role="search" onSubmit={(e) => { e.preventDefault(); setSought(typed.trim()); }}>
        <div class="field"><label for="term">Term</label><input id="term" type="search" maxLength={60} value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
        <Select label="Kind" options={[["", "All"], ...kinds.map((k): [string, string] => [k, label(k)])]} value={kind} onPick={setKind} />
        <Select label="Language" options={[["", "All"], ...Object.entries(LANGUAGES).filter(([c]) => c !== "mixed")]} value={lang} onPick={setLang} />
        <button class="btn" type="submit">Search</button>
      </form>
      <Part from={from}>
        {(d) => <><p class="quiet">{number(d.total)} terms{d.total > d.terms.length && `, the first ${d.terms.length} shown`}.</p><Words label="Terms" head={["Term", "Means", "Kind", "Group", "Language"]} rows={d.terms.map((t) => [t.term, t.norm, label(t.label), words(t.group ?? ""), t.lang === "both" ? "English and Chichewa" : language(t.lang)])} /></>}
      </Part>
    </>
  );
}

export function NlpPage({ ask, can }: View) {
  const from = useLoaded(() => ask<Info>("GET", "/v1/nlp/info"), null, 86_400_000);
  const [terms, setTerms] = useState(false);
  return (
    <Page title="Text" from={from}>
      {(info) => (
        <>
          <p class="lead">Turns notes, reports and diet records into a list of foods, conditions, symptoms, treatments and measurements.</p>
          <p class="warn">{info.notice}</p>
          {can("run:nlp") ? <Analyse ask={ask} most={info.limits.chars_per_text} /> : <p class="quiet">Your role can see the terms and the check, but can't read a text.</p>}
          <h2>Languages</h2>
          <dl class="does">{info.languages.map((l) => <div key={l.code}><dt>{l.name}</dt><dd>{l.support}</dd></div>)}</dl>
          {info.lexicon_file_errors.length > 0 && <p class="warn">Some rows in the term files were skipped: {info.lexicon_file_errors.slice(0, 5).join("; ")}</p>}
          <Check ask={ask} />
          <details class="card" onToggle={(e) => setTerms(e.currentTarget.open)}>
            <summary>The {number(info.lexicon.terms)} terms it knows, {number(info.lexicon.clinically_reviewed)} of them clinically reviewed</summary>
            {terms && <Terms ask={ask} kinds={Object.keys(info.labels).filter((k) => k !== "MEASUREMENT" && k !== "PHI")} />}
          </details>
        </>
      )}
    </Page>
  );
}
