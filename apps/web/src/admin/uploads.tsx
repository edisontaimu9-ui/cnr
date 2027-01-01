import { useState } from "preact/hooks";
import { ago, count } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { overviewOf, problemOf, useLoaded, type Ask, type Overview } from "./data";
import { Chips, Entry, Page, Tile, type Mood } from "./parts";

type Status = "queued" | "processing" | "done" | "failed";
interface Job { id: string; file_name: string | null; source: string | null; context: string | null; replace: boolean; status: Status; chunk_count: number | null; attempts: number; error: string | null; created_at: string; updated_at: string | null }
type Context = "clinical" | "general" | "both";

const TYPES = ["pdf", "docx", "txt", "md", "csv", "html"];
const MAX_MB = 25;
const PAGE = 20;
const IDLE = 10 * 60_000; // the API lets a running job be removed only after this long without news
const MOOD: Record<Status, Mood | undefined> = { queued: undefined, processing: "fair", done: "good", failed: "bad" };

const removable = (j: Job) => (j.status !== "queued" && j.status !== "processing") || Date.now() - new Date(j.updated_at ?? j.created_at).getTime() >= IDLE;

function refusal(file: File): string | null {
  if (!TYPES.includes(file.name.split(".").pop()?.toLowerCase() ?? "")) return "That kind of file can't be read. Use PDF, DOCX, TXT, MD, CSV or HTML.";
  if (file.size > MAX_MB * 1024 * 1024) return `That file is over ${MAX_MB} MB.`;
  return file.size ? null : "That file is empty.";
}

function Upload({ ask, onSent }: { ask: Ask; onSent: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState("");
  const [context, setContext] = useState<Context>("clinical");
  const [replace, setReplace] = useState(false);
  const [sent, setSent] = useState<number | null>(null);
  const [note, setNote] = useState<Note | null>(null);

  async function send(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    if (!file) return;
    const refused = refusal(file);
    if (refused) { setNote({ kind: "err", text: refused }); return; }
    const body = new FormData();
    body.set("file", file, file.name);
    body.set("context", context);
    if (source.trim()) body.set("source", source.trim());
    if (replace) body.set("replace", "true");
    setNote(null);
    setSent(0);
    try {
      await ask("POST", "/rag/upload", { body, onSent: setSent });
      setNote({ kind: "ok", text: `"${file.name}" is in the queue. The list below shows when it is done.` });
      form.reset();
      setFile(null);
      setSource("");
      setReplace(false);
      onSent();
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setSent(null);
  }

  return (
    <form class="card form" onSubmit={send}>
      <h2>Add a document</h2>
      <p class="quiet">What the assistant may quote. PDF, DOCX, TXT, MD, CSV or HTML, up to {MAX_MB} MB. A scanned PDF has no text to read.</p>
      <div class="field">
        <label for="file">Document</label>
        <input id="file" type="file" required accept={TYPES.map((t) => `.${t}`).join()} onChange={(e) => setFile(e.currentTarget.files?.[0] ?? null)} />
      </div>
      <div class="field">
        <label for="source">Name to cite it by</label>
        <input id="source" type="text" maxLength={200} placeholder="The file's name, if left empty" value={source} onInput={(e) => setSource(e.currentTarget.value)} />
      </div>
      <div class="field">
        <label for="context">Used for</label>
        <select id="context" value={context} onChange={(e) => setContext(e.currentTarget.value as Context)}>
          <option value="clinical">Clinical questions</option><option value="general">General questions</option><option value="both">Both</option>
        </select>
      </div>
      <label class="check"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.currentTarget.checked)} />Replace what was read before under the same name</label>
      <Message note={note} />
      {sent !== null && <progress max={1} value={sent} aria-label="Upload" style={{ width: "100%" }} />}
      <button class="btn btn--primary" type="submit" disabled={sent !== null}>{sent === null ? "Upload" : sent < 1 ? `Uploading, ${Math.round(sent * 100)}%` : "Saving…"}</button>
    </form>
  );
}

export function UploadsPage({ ask }: { ask: Ask }) {
  const [status, setStatus] = useState<Status | "all">("all");
  const [limit, setLimit] = useState(PAGE);
  const [note, setNote] = useState<Note | null>(null);
  const [removing, setRemoving] = useState<Job | null>(null);
  const from = useLoaded<[Overview, { data: Job[]; total: number }]>(() => Promise.all([overviewOf(ask), ask<{ data: Job[]; total: number }>("GET", `/rag/jobs?limit=${limit}${status === "all" ? "" : `&status=${status}`}`)]), `${status} ${limit}`, 15_000);

  async function act(says: string, work: () => Promise<unknown>) {
    setRemoving(null);
    try { await work(); setNote({ kind: "ok", text: says }); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await from.reload();
  }

  return (
    <>
      <section>
        <h1 style={{ fontSize: "30px" }}>Documents</h1>
        <Upload ask={ask} onSent={from.reload} />
      </section>
      <div style={{ height: "24px" }} />
      <Page title="Queue" from={from} choose={<Chips label="Status" options={[["all", "All"], ["queued", "Waiting"], ["processing", "Being read"], ["done", "Done"], ["failed", "Failed"]]} value={status} onPick={(s) => { setStatus(s); setLimit(PAGE); }} />}>
        {([o, jobs]) => (
          <>
            <div class="tiles">
              <Tile label="Waiting" value={o.rag_ingest_jobs.queued} />
              <Tile label="Being read" value={o.rag_ingest_jobs.processing} />
              <Tile label="Done" value={o.rag_ingest_jobs.done} />
              <Tile label="Failed" value={o.rag_ingest_jobs.failed} act />
            </div>
            <Message note={note} />
            <div class="list">
              {jobs.data.map((j) => (
                <div key={j.id} class="entry">
                  <Entry title={j.source ?? j.file_name ?? "Unnamed"} mark={j.status} mood={MOOD[j.status]}>
                    {j.file_name} · {j.context ?? "both"}{j.replace && " · replaces"} · added {ago(j.created_at)}{j.chunk_count !== null && ` · ${count(j.chunk_count, "passage")}`}{j.attempts > 1 && ` · ${count(j.attempts, "attempt")}`}
                  </Entry>
                  {j.error && <p class="warn">{j.error}</p>}
                  {removable(j) && (
                    <div class="actions">
                      {j.status === "failed" && <button type="button" class="btn btn--sm" aria-label={`Try ${j.file_name} again`} onClick={() => act(`"${j.file_name}" is in the queue again.`, () => ask("POST", "/rag/enqueue", { body: { job_id: j.id } }))}>Try again</button>}
                      <button type="button" class="btn btn--sm" aria-label={`Remove ${j.file_name} from the list`} onClick={() => setRemoving(j)}>Remove from list</button>
                    </div>
                  )}
                </div>
              ))}
              {!jobs.data.length && <p class="quiet">No documents here.</p>}
              {jobs.data.length < jobs.total && limit < 100 && <button type="button" class="btn" onClick={() => setLimit(100)}>Show more</button>}
              {jobs.data.length >= 100 && <p class="quiet">The newest 100 of {jobs.total}.</p>}
            </div>
            {removing && (
              <Dialog title="Remove it from the list?" confirm="Remove" onClose={() => setRemoving(null)} onConfirm={() => act("Removed from the list.", () => ask("DELETE", `/rag/jobs/${removing.id}`))}>
                Only this entry for "{removing.file_name}" goes. What was already read from it stays, and the assistant can still quote it.
              </Dialog>
            )}
          </>
        )}
      </Page>
    </>
  );
}
