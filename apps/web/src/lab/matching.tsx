import { useEffect, useState } from "preact/hooks";
import { problemOf, useLoaded, type Ask } from "../admin/data";
import { Part } from "../admin/parts";
import { Message, type Note } from "../ui/layout";
import { fig, go, type View } from "./lab";
import { MatchResult, type Matching } from "./match-result";
import { Warnings, Words } from "./parts";
import { guess, named, NumberField, numberIn, PickTable, Settings, useTable, type Table } from "./pick";

interface Suggested { model: { version: number }; results: { candidates: { food_code: string; similarity: number }[]; below_review_threshold: boolean }[] }
type Slot = [name: string, label: string, none: string | undefined, words: RegExp];
const QUERY: Slot[] = [["query_column", "Name as typed", undefined, /search|query|text/], ["food_code_column", "Right food code", undefined, /code|food/], ["group_column", "Group, such as language", "None", /^$/]];
const FOOD: Slot[] = [["registry_code_column", "Food code", undefined, /code/], ["registry_label_column", "Food name", undefined, /label|name|food$/], ["registry_aliases_column", "Other names, separated by ; or |", "None", /alias|local/]];
const SLOW = 180_000; // it is worked out while the page waits

const starting = (slots: Slot[], columns: string[]) => Object.fromEntries(slots.map(([name, , none, like]) => [name, guess(columns, like, none ? "" : columns[0])]));

function Slots({ slots, table, of, onChange }: { slots: Slot[]; table: Table; of: Record<string, string>; onChange: (of: Record<string, string>) => void }) {
  return (
    <div class="form form--inline">
      {slots.map(([name, label, none]) => <div key={name} class="field"><label for={name}>{label}</label><select id={name} required={!none} value={of[name] ?? ""} onChange={(e) => onChange({ ...of, [name]: e.currentTarget.value })}>{named(table.columns, none).map(([v, says]) => <option key={v} value={v}>{says}</option>)}</select></div>)}
    </div>
  );
}

function Try({ ask }: { ask: Ask }) {
  const from = useLoaded(() => ask<{ model: { version: number; approved_by: string | null } | null }>("GET", "/v1/matching/deployed"));
  const [typed, setTyped] = useState("");
  const [found, setFound] = useState<Suggested | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  async function suggest(event: Event) {
    event.preventDefault();
    setNote(null);
    try { setFound(await ask<Suggested>("POST", "/v1/matching/suggest", { body: { queries: [typed.trim()], top_k: 5 } })); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
  }
  const first = found?.results[0];
  return (
    <div class="card">
      <h2>Try the deployed matcher</h2>
      <Part from={from}>
        {({ model }) => !model ? <p class="quiet">None is deployed yet. Register one below, and have it reviewed.</p> : (
          <>
            <form class="form" onSubmit={suggest}>
              <div class="field"><label for="typed">Food name</label><input id="typed" type="text" required maxLength={120} placeholder="e.g. kapenta" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
              <div class="actions"><button class="btn" type="submit">Suggest codes</button></div>
            </form>
            <Message note={note} />
            {first && (first.candidates.length ? <Words label="Suggested foods" head={["Food code", "Similarity"]} rows={first.candidates.map((c) => [c.food_code, fig(c.similarity)])} /> : <p class="quiet">Nothing like it in the registry.</p>)}
            {first?.below_review_threshold && <p class="warn">The likeness is low. Check this one with care.</p>}
            <p class="quiet">Version {model.version}, approved by {model.approved_by ?? "unknown"}. A person confirms every suggestion. What you type is not stored.</p>
          </>
        )}
      </Part>
    </div>
  );
}

export function MatchingPage({ ask, can }: View) {
  const typed = useTable(ask);
  const foods = useTable(ask, 1);
  const [query, setQuery] = useState<Record<string, string>>({});
  const [food, setFood] = useState<Record<string, string>>({});
  const [use, setUse] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const [result, setResult] = useState<Matching | null>(null);
  const [q, f] = [typed.table, foods.table];
  useEffect(() => { if (q) setQuery(starting(QUERY, q.columns)); }, [q?.id, q?.version]);
  useEffect(() => { if (f) setFood(starting(FOOD, f.columns)); }, [f?.id, f?.version]);

  async function run(from: HTMLFormElement, register: boolean) {
    if (!q || !f || !from.reportValidity()) return;
    const form = new FormData(from);
    if (register && use.trim().length < 20) { setNote({ kind: "err", text: "Say what it is for, in 20 letters or more." }); return; }
    const columns = Object.fromEntries(Object.entries({ ...query, ...food }).map(([name, column]) => [name, column || null]));
    const body = { ...columns, queries_dataset_id: q.id, queries_version: q.version, registry_dataset_id: f.id, registry_version: f.version,
      test_size: numberIn(form, "test_size") / 100, top_k: numberIn(form, "top_k"), target_accuracy: numberIn(form, "target_accuracy") / 100, seed: numberIn(form, "seed") };
    setBusy(true);
    setNote(null);
    setResult(null);
    try {
      if (register) go(`registry/${(await ask<{ id: number }>("POST", "/v1/matching/candidates", { body: { ...body, intended_use: use.trim() }, wait: SLOW })).id}`);
      else setResult((await ask<{ results: Matching }>("POST", "/v1/matching/evaluations", { body, wait: SLOW })).results);
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }
  return (
    <section>
      <h1 style={{ fontSize: "30px" }}>Food names</h1>
      <p class="lead">How well food names as people type them, in English, Chichewa or local words, can be matched to the registry's codes, and whether learning from labelled names helps.</p>
      {can("predict:models") && <Try ask={ask} />}
      <form class="card form" aria-label="Evaluate matching" onSubmit={(e) => { e.preventDefault(); void run(e.currentTarget, false); }}>
        <h2>Evaluate</h2>
        <p class="quiet">The result is shown here and not kept, unless you register it.</p>
        <PickTable of={typed} label="Labelled names">{(t) => <Slots slots={QUERY} table={t} of={query} onChange={setQuery} />}</PickTable>
        <PickTable of={foods} label="Registry foods">{(t) => <Slots slots={FOOD} table={t} of={food} onChange={setFood} />}</PickTable>
        <Settings>
          <div class="form form--inline">
            <NumberField name="test_size" label="Names kept for the test, %" value={25} min={10} max={40} />
            <NumberField name="top_k" label="Suggestions to score" value={5} min={1} max={10} />
            <NumberField name="target_accuracy" label="Accuracy wanted without a check, %" value={95} min={50} max={99.9} step="any" />
            <NumberField name="seed" label="Random seed" value={42} min={0} max={2147483647} />
          </div>
        </Settings>
        {can("write:models") && (
          <details>
            <summary>Register it for review</summary>
            <div class="field"><label for="use">What it is for</label><textarea id="use" rows={3} maxLength={2000} placeholder="e.g. Help dietitians find the registry food when they enter survey data" value={use} onInput={(e) => setUse(e.currentTarget.value)} /></div>
            <p class="quiet">It is evaluated again and registered. A clinical reviewer or the owner of the food registry decides, and then an admin can deploy it.</p>
            <div class="actions"><button class="btn" type="button" disabled={busy} onClick={(e) => void run(e.currentTarget.form!, true)}>Evaluate and register</button></div>
          </details>
        )}
        <Message note={note} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Working…" : "Evaluate"}</button></div>
      </form>
      {result && <div role="status"><section><h2>Result</h2><Warnings of={result.warnings} /><MatchResult of={result} /></section></div>}
    </section>
  );
}
