import { useState } from "preact/hooks";
import { problemOf, useLoaded } from "../admin/data";
import { Page, Part, Select } from "../admin/parts";
import { Dialog } from "../ui/dialog";
import { Message, type Note as Says } from "../ui/layout";
import { at, words, type View } from "./lab";

interface Note { id: number; subject_type: string; subject_id: string | null; kind: string; title: string; body: string; tags: string[]; pinned: boolean; created_by: string | null; created_at: string; updated_at: string | null; archived_at: string | null; edits: number }
interface Draft { kind: string; title: string; body: string; tags: string[]; pinned: boolean }
interface Earlier { title: string; body: string; at: string; by: string }

const KINDS = ["note", "decision", "finding", "lesson", "warning", "question"];
const SUBJECTS: Record<string, string> = { general: "Whole lab", dataset: "Dataset", dataset_version: "Dataset version", experiment: "Experiment", exploration: "Exploration", hotspot: "Hotspot analysis", model: "Model", model_version: "Model version" };
/** Pages that exist here. A subject without one is named, not linked. */
const PAGE_OF: Record<string, string> = { dataset: "datasets", experiment: "experiments", exploration: "explorations", hotspot: "hotspots", model_version: "registry" };

function NoteForm({ of, onSave, onClose }: { of?: Note; onSave: (draft: Draft) => Promise<void>; onClose: () => void }) {
  const [kind, setKind] = useState(of?.kind ?? "note");
  const [title, setTitle] = useState(of?.title ?? "");
  const [body, setBody] = useState(of?.body ?? "");
  const [tags, setTags] = useState(of?.tags.join(", ") ?? "");
  const [pinned, setPinned] = useState(of?.pinned ?? false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Says | null>(null);
  const id = (name: string) => `${name}-${of?.id ?? "new"}`;

  async function save(event: Event) {
    event.preventDefault();
    setBusy(true);
    try {
      await onSave({ kind, title, body, pinned, tags: tags.split(",").map((t) => t.trim()).filter(Boolean) });
      onClose();
    } catch (error) {
      setNote({ kind: "err", text: problemOf(error) });
      setBusy(false);
    }
  }
  return (
    <form class="card form" aria-label={of ? "Edit the note" : "New note"} onSubmit={save}>
      <div class="field"><label for={id("title")}>Title</label><input id={id("title")} type="text" required minLength={2} maxLength={160} value={title} onInput={(e) => setTitle(e.currentTarget.value)} /></div>
      <div class="field"><label for={id("kind")}>Kind</label><select id={id("kind")} value={kind} onChange={(e) => setKind(e.currentTarget.value)}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></div>
      <div class="field"><label for={id("body")}>What should the lab remember?</label><textarea id={id("body")} required maxLength={4000} rows={4} value={body} onInput={(e) => setBody(e.currentTarget.value)} /></div>
      <div class="field"><label for={id("tags")}>Tags, separated by commas</label><input id={id("tags")} type="text" maxLength={200} placeholder="e.g. leakage, data quality" value={tags} onInput={(e) => setTags(e.currentTarget.value)} /></div>
      <label class="check"><input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.currentTarget.checked)} />Pin it, so it comes first</label>
      <p class="quiet">Words only. No patient data, names, phone or ID numbers.</p>
      <Message note={note} />
      <div class="actions">
        <button class="btn btn--primary" type="submit" disabled={busy}>{of ? "Save changes" : "Save note"}</button>
        <button class="btn" type="button" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}

function History({ ask, of }: { ask: View["ask"]; of: Note }) {
  const from = useLoaded(() => ask<{ history: Earlier[] }>("GET", `/v1/notes/${of.id}`), of.updated_at);
  return <Part from={from}>{({ history }) => [...history].reverse().map((h) => <p key={h.at} class="quiet pre"><b>{h.title}</b><br />{h.body}<br />Until {at(h.at)}, changed by {h.by}</p>)}</Part>;
}

function NoteCard({ view, of, about, onChange }: { view: View; of: Note; about: boolean; onChange: () => Promise<void> }) {
  const { ask, me, can } = view;
  const [editing, setEditing] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const [history, setHistory] = useState(false);
  const [note, setNote] = useState<Says | null>(null);
  const mine = can("write:notes") && !of.archived_at && (me.role === "admin" || me.name === of.created_by);
  const change = async (method: string, body?: unknown) => { await ask(method, `/v1/notes/${of.id}`, { body }); await onChange(); };
  const press = (method: string, body?: unknown) => { setArchiving(false); void change(method, body).catch((error: unknown) => setNote({ kind: "err", text: problemOf(error) })); };
  if (editing) return <NoteForm of={of} onSave={(draft) => change("PATCH", draft)} onClose={() => setEditing(false)} />;
  const subject = `${SUBJECTS[of.subject_type] ?? of.subject_type}${of.subject_id ? ` ${of.subject_id}` : ""}`;
  return (
    <article class={`entry ${of.pinned ? "tile--act" : ""}`}>
      <div class="entry__head">
        <h3>{of.title}</h3>
        <span class="pills">
          <span class={`pill ${of.kind === "warning" ? "pill--fair" : ""}`}>{of.kind}</span>
          {of.pinned && <span class="pill">pinned</span>}{of.archived_at && <span class="pill pill--bad">archived</span>}
        </span>
      </div>
      <p class="pre">{of.body}</p>
      <p class="quiet">
        {of.created_by ?? "unknown"} · {at(of.created_at)}{of.edits > 0 && ` · edited ${at(of.updated_at)}`}
        {about && <> · {PAGE_OF[of.subject_type] ? <a href={`#${PAGE_OF[of.subject_type]}/${of.subject_id}`}>{subject}</a> : subject}</>}
        {of.tags.map((t) => ` #${t}`)}
      </p>
      {of.edits > 0 && <details onToggle={(e) => setHistory(e.currentTarget.open)}><summary>Earlier wording ({of.edits})</summary>{history && <History ask={ask} of={of} />}</details>}
      <Message note={note} />
      {mine && (
        <div class="actions">
          <button type="button" class="btn btn--sm" aria-label={`${of.pinned ? "Unpin" : "Pin"} ${of.title}`} onClick={() => press("PATCH", { pinned: !of.pinned })}>{of.pinned ? "Unpin" : "Pin"}</button>
          <button type="button" class="btn btn--sm" aria-label={`Edit ${of.title}`} onClick={() => setEditing(true)}>Edit</button>
          <button type="button" class="btn btn--sm" aria-label={`Archive ${of.title}`} onClick={() => setArchiving(true)}>Archive</button>
        </div>
      )}
      {archiving && <Dialog title="Archive this note?" confirm="Archive" onClose={() => setArchiving(false)} onConfirm={() => press("DELETE")}>It is kept, but shown only when archived notes are asked for.</Dialog>}
    </article>
  );
}

/** The notes about one thing, on that thing's page. */
export function Notes({ view, type, id }: { view: View; type: string; id: string }) {
  const { ask, can } = view;
  const from = useLoaded(() => ask<Note[]>("GET", `/v1/notes?subject_type=${type}&subject_id=${encodeURIComponent(id)}&limit=100`), `${type} ${id}`);
  const [adding, setAdding] = useState(false);
  return (
    <>
      <div class="page-head"><h2>Lab notes</h2>{can("write:notes") && !adding && <button type="button" class="btn btn--sm" onClick={() => setAdding(true)}>Add a note</button>}</div>
      {adding && <NoteForm onClose={() => setAdding(false)} onSave={async (draft) => { await ask("POST", "/v1/notes", { body: { ...draft, subject_type: type, subject_id: id } }); await from.reload(); }} />}
      <Part from={from}>
        {(notes) => notes.length ? <div class="list">{notes.map((n) => <NoteCard key={n.id} view={view} of={n} about={false} onChange={from.reload} />)}</div>
          : <p class="quiet">Nothing recorded yet. Decisions, warnings and lessons about this {words(type)} go here.</p>}
      </Part>
    </>
  );
}

export function NotesPage(view: View) {
  const { ask, can } = view;
  const [typed, setTyped] = useState("");
  const [sought, setSought] = useState("");
  const [kind, setKind] = useState("");
  const [subject, setSubject] = useState("");
  const [archived, setArchived] = useState(false);
  const [adding, setAdding] = useState(false);
  const from = useLoaded(() => {
    const q = new URLSearchParams({ limit: "200" });
    if (sought) q.set("q", sought);
    if (kind) q.set("kind", kind);
    if (subject) q.set("subject_type", subject);
    if (archived) q.set("include_archived", "true");
    return ask<Note[]>("GET", `/v1/notes?${q}`);
  }, [sought, kind, subject, archived].join("\n"));
  const top = (
    <>
      <p class="lead">What people decided, found and learned here. A note about one dataset or model is also on its own page.</p>
      {adding ? <NoteForm onClose={() => setAdding(false)} onSave={async (draft) => { await ask("POST", "/v1/notes", { body: { ...draft, subject_type: "general" } }); await from.reload(); }} />
        : can("write:notes") && <div class="actions"><button type="button" class="btn btn--primary" onClick={() => setAdding(true)}>New note</button></div>}
      <form class="form form--inline" role="search" onSubmit={(e) => { e.preventDefault(); setSought(typed.trim()); }}>
        <div class="field"><label for="q">Search</label><input id="q" type="search" maxLength={80} placeholder="Words in the title or text" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
        <Select label="Kind of note" options={[["", "All"], ...KINDS.map((k): [string, string] => [k, k])]} value={kind} onPick={setKind} />
        <Select label="About" options={[["", "Everything"], ...Object.entries(SUBJECTS)]} value={subject} onPick={setSubject} />
        <button class="btn" type="submit">Search</button>
      </form>
      <label class="check"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />Show archived notes too</label>
    </>
  );
  return (
    <Page title="Notes" from={from} choose={top}>
      {(notes) => notes.length ? <div class="list">{notes.map((n) => <NoteCard key={n.id} view={view} of={n} about onChange={from.reload} />)}</div> : <p class="quiet">No notes here.</p>}
    </Page>
  );
}
