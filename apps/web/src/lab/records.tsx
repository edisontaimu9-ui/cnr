import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Part, Select } from "../admin/parts";
import { number } from "../lib/show";
import { Message } from "../ui/layout";
import type { Rules } from "./builder";
import { words, type View } from "./lab";
import { useSend } from "./send";
import { cut, label, language, place } from "./words";

interface Mark { start: number; end: number; label: string }
interface Item { id: number; text: string; lang: string | null; category: string | null; entities: Mark[] | null; status: string; issues: { code: string; problem: string }[] }
const PAGE = 25;
const marks = (i: Item) => (i.entities === null ? "not marked yet" : i.entities.map((e) => `${cut(i.text, e.start, e.end)} (${label(e.label)})`).join(", ") || "nothing to mark");

/** Every whole word like `typed` in the text that is not already inside a mark. */
function find(text: string, typed: string, taken: Mark[]): { start: number; end: number }[] {
  const word = new RegExp(`(?<![\\p{L}\\p{N}_])${typed.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}\\p{N}_])`, "giu");
  return [...text.matchAll(word)].map((m) => ({ start: place(text, m.index), end: place(text, m.index + m[0].length) })).filter((m) => !taken.some((t) => m.start < t.end && m.end > t.start));
}

function Editor({ ask, corpus, rules, of: item, onDone, onClose }: { ask: View["ask"]; corpus: number; rules: Rules; of: Item; onDone: () => Promise<void>; onClose: () => void }) {
  const [lang, setLang] = useState(item.lang ?? "");
  const [category, setCategory] = useState(item.category ?? "");
  const [found, setFound] = useState<Mark[] | null>(item.entities);
  const [typed, setTyped] = useState("");
  const [kind, setKind] = useState(rules.entity_labels[0] ?? "");
  const { busy, note, send, say } = useSend();

  function mark() {
    if (!typed.trim()) return;
    const more = find(item.text, typed.trim(), found ?? []);
    if (!more.length) { say("It is not in the text, or is already marked."); return; }
    setFound([...(found ?? []), ...more.map((m) => ({ ...m, label: kind }))].sort((a, b) => a.start - b.start));
    setTyped("");
  }
  const save = (status: string) => void send(async () => {
    // Marks that nobody has looked at stay unsaid, so they still show as missing
    const body = { status, lang: lang || null, ...(category ? { category } : item.category ? { clear_category: true } : {}), ...(found ? { entities: found } : {}) };
    await ask("PATCH", `/v1/cm/corpora/${corpus}/records/${item.id}`, { body });
    await onDone();
  });
  return (
    <form class="form" aria-label={`Mark text ${item.id}`} onSubmit={(e) => { e.preventDefault(); save("annotated"); }}>
      {item.issues.map((i) => <p key={i.code} class="warn">{i.problem}</p>)}
      <div class="form form--inline">
        <Select label="Language" options={[["", "Not said"], ...rules.languages.map((l): [string, string] => [l, language(l)])]} value={lang} onPick={setLang} />
        <Select label="Kind of text" options={[["", "Not said"], ...rules.categories.map((c): [string, string] => [c, words(c)])]} value={category} onPick={setCategory} />
      </div>
      {found === null ? <p class="quiet">Nothing marked yet.</p> : found.length ? (
        <ul class="marks">{found.map((m) => <li key={m.start}><span><b>{cut(item.text, m.start, m.end)}</b> {label(m.label)}</span><button type="button" class="link" aria-label={`Unmark ${cut(item.text, m.start, m.end)}`} onClick={() => setFound(found.filter((x) => x !== m))}>Remove</button></li>)}</ul>
      ) : <p class="quiet">Nothing in this text needs a mark.</p>}
      {found === null && <label class="check"><input type="checkbox" onChange={() => setFound([])} />There is nothing to mark in this text</label>}
      <div class="form form--inline">
        <div class="field"><label for="word">Word or phrase</label><input id="word" type="text" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); mark(); } }} /></div>
        <Select label="Mark it as" options={rules.entity_labels.map((l) => [l, label(l)])} value={kind} onPick={setKind} />
        <button type="button" class="btn" onClick={mark}>Mark it</button>
      </div>
      <Message note={note} />
      <div class="actions">
        <button class="btn btn--primary" type="submit" disabled={busy}>Save</button>
        <button class="btn" type="button" disabled={busy} onClick={() => save("reviewed")}>Save as reviewed</button>
        <button class="btn btn--danger" type="button" disabled={busy} onClick={() => save("rejected")}>Leave this text out</button>
        <button class="btn" type="button" onClick={onClose}>Close</button>
      </div>
    </form>
  );
}

export function Records({ ask, corpus, rules, mayEdit, onChange }: { ask: View["ask"]; corpus: number; rules: Rules; mayEdit: boolean; onChange: () => Promise<void> }) {
  const [status, setStatus] = useState("");
  const [problem, setProblem] = useState("");
  const [lang, setLang] = useState("");
  const [typed, setTyped] = useState("");
  const [sought, setSought] = useState("");
  const [from, setFrom] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const query = new URLSearchParams({ limit: String(PAGE), offset: String(from), ...(status && { status }), ...(problem && { problem }), ...(lang && { lang }), ...(sought && { q: sought }) }).toString();
  const found = useLoaded(() => ask<{ total: number; records: Item[] }>("GET", `/v1/cm/corpora/${corpus}/records?${query}`), query, 86_400_000);
  const pick = (set: (v: string) => void) => (v: string) => { set(v); setFrom(0); setOpen(null); };
  return (
    <>
      <h2>Texts</h2>
      <form class="form form--inline" role="search" onSubmit={(e) => { e.preventDefault(); pick(setSought)(typed.trim()); }}>
        <Select label="Status" options={[["", "All"], ...rules.statuses.map((s): [string, string] => [s, words(s)])]} value={status} onPick={pick(setStatus)} />
        <Select label="Problem" options={[["", "With or without"], ["any", "Any problem"], ["missing", "Something missing"], ["invalid", "Something wrong"], ["duplicate", "Repeated"]]} value={problem} onPick={pick(setProblem)} />
        <Select label="In" options={[["", "All languages"], ...rules.languages.map((l): [string, string] => [l, language(l)])]} value={lang} onPick={pick(setLang)} />
        <div class="field"><label for="words">Words in the text</label><input id="words" type="search" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
        <button class="btn" type="submit">Search</button>
      </form>
      <Part from={found}>
        {({ total, records }) => (
          <>
            <div class="list">
              {records.map((i) => (
                <article key={i.id} class="entry">
                  <div class="entry__head"><h3 class="whole">#{i.id}</h3><span class="pills">{i.issues.map((x) => <span key={x.code} class="pill pill--fair">{words(x.code)}</span>)}<span class={`pill ${i.status === "rejected" ? "pill--bad" : ""}`}>{words(i.status)}</span></span></div>
                  <p class="pre">{open === i.id || i.text.length <= 240 ? i.text : `${i.text.slice(0, 240)}…`}</p>
                  {open === i.id ? <Editor ask={ask} corpus={corpus} rules={rules} of={i} onClose={() => setOpen(null)} onDone={async () => { setOpen(null); await Promise.all([found.reload(), onChange()]); }} /> : (
                    <>
                      <p class="quiet">{i.lang ? language(i.lang) : "no language"} · {i.category ? words(i.category) : "no kind"} · {marks(i)}</p>
                      {mayEdit && <div class="actions"><button type="button" class="btn btn--sm" aria-label={`Mark text ${i.id}`} onClick={() => setOpen(i.id)}>Mark</button></div>}
                    </>
                  )}
                </article>
              ))}
              {!total && <p class="quiet">No texts like that.</p>}
            </div>
            {total > PAGE && (
              <div class="actions">
                <button type="button" class="btn btn--sm" disabled={from === 0} onClick={() => setFrom(Math.max(0, from - PAGE))}>Before</button>
                <span class="quiet">{number(from + 1)} to {number(Math.min(from + PAGE, total))} of {number(total)}</span>
                <button type="button" class="btn btn--sm" disabled={from + PAGE >= total} onClick={() => setFrom(from + PAGE)}>Next</button>
              </div>
            )}
          </>
        )}
      </Part>
    </>
  );
}
