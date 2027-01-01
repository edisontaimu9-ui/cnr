import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { problemOf, useLoaded, type Ask } from "../admin/data";
import { Entry, Page, type Mood } from "../admin/parts";
import { Message, type Note } from "../ui/layout";
import { at, go, type View } from "./lab";
import { Notes } from "./notes";
import { Empty } from "./parts";

export interface Job { id: number; status: string; created_by: string | null; created_at: string }
const MOOD: Record<string, Mood | undefined> = { completed: "good", failed: "bad", running: "fair" };
const working = (job: Job) => job.status === "queued" || job.status === "running";
const ONCE = 86_400_000;

/** One run that the worker does: its page waits for it, then shows `children`. */
export function JobPage<T extends Job>({ view, path, all, allTitle, title, notes, wrong, about, children }: {
  view: View; path: string; all: string; allTitle: string; title: string; notes?: string; wrong: (job: T) => string | undefined; about: (job: T) => ComponentChildren; children: (job: T) => ComponentChildren;
}) {
  const from = useLoaded(() => view.ask<T>("GET", `${path}/${view.id}`), view.id, ONCE);
  const { data, at: loaded, reload } = from;
  useEffect(() => {
    if (!data || !working(data)) return;
    const timer = setTimeout(() => void reload(), 2500);
    return () => clearTimeout(timer);
  }, [data, loaded, reload]);
  return (
    <>
      <a class="link" href={`#${all}`}>{allTitle}</a>
      <Page title={`${title} ${view.id}`} from={from}>
        {(job) => (
          <>
            <p class="quiet"><span class={`pill ${MOOD[job.status] ? `pill--${MOOD[job.status]}` : ""}`}>{job.status}</span> {about(job)} · {job.created_by ?? "unknown"}, {at(job.created_at)}</p>
            {working(job) ? <p class="warn" role="status">{job.status === "queued" ? "Waiting for its turn." : "Working on it."} This page shows the result by itself.</p>
              : job.status === "failed" ? <p class="note note--err">{wrong(job) ?? "It failed."}</p> : children(job)}
            {notes && view.can("read:notes") && <Notes view={view} type={notes} id={view.id} />}
          </>
        )}
      </Page>
    </>
  );
}

/** All runs of one kind, newest first. */
export function JobList<T extends Job>({ view: { ask, can }, path, page, title, lead, warn, write, start, none, name, says, link = (job) => `${page}/${job.id}` }: {
  view: View; path: string; page: string; title: string; lead: string; warn?: string; write?: string; start?: string; none: string; name: (job: T) => string; says: (job: T) => string; link?: (job: T) => string;
}) {
  const from = useLoaded(() => ask<T[]>("GET", path), path, 15_000);
  return (
    <Page title={title} from={from}>
      {(jobs) => (
        <>
          <p class="lead">{lead}</p>
          {warn && <p class="warn">{warn}</p>}
          {write && can(write) && <div class="actions"><a class="btn btn--primary" href={`#${page}/new`}>{start}</a></div>}
          {jobs.length ? (
            <div class="list">
              {jobs.map((j) => <Entry key={j.id} title={<a href={`#${link(j)}`}>{name(j)}</a>} mark={j.status} mood={MOOD[j.status]}>{says(j)}<br />{j.created_by ?? "unknown"}, {at(j.created_at)}</Entry>)}
            </div>
          ) : <Empty title={none}>{!write ? "" : can(write) ? "It starts with a dataset." : "A data scientist or an admin can start the first one."}</Empty>}
        </>
      )}
    </Page>
  );
}

/** A form that starts a run and then opens it. `make` answers with what to send, or says what is wrong. */
export function StartForm({ ask, path, page, title, allTitle, button, make, children }: {
  ask: Ask; path: string; page: string; title: string; allTitle: string; button: string; make: (form: FormData) => object | string; children: ComponentChildren;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  async function start(event: Event) {
    event.preventDefault();
    const body = make(new FormData(event.currentTarget as HTMLFormElement));
    if (typeof body === "string") { setNote({ kind: "err", text: body }); return; }
    setBusy(true);
    setNote(null);
    try { go(`${page}/${(await ask<Job>("POST", path, { body })).id}`); } catch (error) {
      setNote({ kind: "err", text: problemOf(error) });
      setBusy(false);
    }
  }
  return (
    <>
      <a class="link" href={`#${page}`}>{allTitle}</a>
      <section>
        <h1 style={{ fontSize: "30px" }}>{title}</h1>
        <form class="card form" aria-label={title} onSubmit={start}>
          {children}
          <Message note={note} />
          <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Starting…" : button}</button></div>
        </form>
      </section>
    </>
  );
}
