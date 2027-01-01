import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Chips, Page, Select, type Mood } from "../admin/parts";
import { Dialog } from "../ui/dialog";
import { Message } from "../ui/layout";
import type { View } from "./lab";
import { Figure } from "./parts";
import { keep, useSend } from "./send";

interface Example { id: number; question: string; passages: string[]; answer: string; split: string; status: string; created_by: string | null; reviewed_by: string | null }
interface Kept { counts: Record<string, number>; approved_by_split: Record<string, number>; examples: Example[] }
const MOOD: Record<string, Mood> = { approved: "good", rejected: "bad", draft: "fair" };
const USE: Record<string, string> = { train: "training", val: "validation" };
const hex = (of: ArrayBuffer) => [...new Uint8Array(of)].map((b) => b.toString(16).padStart(2, "0")).join("");

function Take({ view, split, ready }: { view: View; split: string; ready: number }) {
  const [says, setSays] = useState("");
  const { busy, note, send } = useSend();
  const take = () => send(async () => {
    const made = await view.file("GET", `/v1/llm/train/export?split=${split}`);
    keep(made, `cnr-${split}.jsonl`);
    setSays(`Saved cnr-${split}.jsonl. Its SHA-256 is ${hex(await crypto.subtle.digest("SHA-256", await made.arrayBuffer()))}`);
  });
  return <><div class="actions"><button type="button" class="btn" disabled={busy || !ready} onClick={() => void take()}>Get {USE[split]} examples ({ready})</button></div><Message note={note ?? (says ? { kind: "ok", text: says } : null)} /></>;
}

function New({ ask, onDone }: { ask: View["ask"]; onDone: () => Promise<void> }) {
  const [split, setSplit] = useState("train");
  const { busy, note, send } = useSend();
  function add(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const typed = new FormData(form);
    const passages = String(typed.get("passages")).split(/\r?\n-{3,}\r?\n/).map((p) => p.trim()).filter(Boolean);
    void send(async () => {
      await ask("POST", "/v1/llm/train/examples", { body: { examples: [{ question: String(typed.get("question")).trim(), passages, answer: String(typed.get("answer")).trim(), split }] } });
      form.reset();
      await onDone();
    });
  }
  return (
    <form class="card form" aria-label="New example" onSubmit={add}>
      <h2>New example</h2>
      <div class="field"><label for="question">Question, about knowledge and never a patient</label><input id="question" name="question" type="text" required maxLength={1000} /></div>
      <div class="field"><label for="passages">Passages the answer is written from</label><textarea id="passages" name="passages" rows={5} placeholder="Put a line with only --- between two passages" /></div>
      <div class="field"><label for="answer">Answer, citing the passages as [1], [2]</label><textarea id="answer" name="answer" required rows={4} /></div>
      <Select label="Use it for" options={[["train", "Training"], ["val", "Validation"]]} value={split} onPick={setSplit} />
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Add it</button></div>
    </form>
  );
}

function One({ ask, can, of: x, reload }: { ask: View["ask"]; can: View["can"]; of: Example; reload: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  const { busy, note, send } = useSend();
  const act = (method: string, step = "", body?: object) => void send(async () => { await ask(method, `/v1/llm/train/examples/${x.id}${step}`, { body }); await reload(); });
  const judge = x.status === "draft" && can("rate:llm");
  const remove = x.status !== "approved" && can("write:llm_gold");
  return (
    <article class="entry">
      <div class="entry__head"><h3>{x.question}</h3><span class={`pill pill--${MOOD[x.status] ?? "fair"}`}>{x.status}</span></div>
      <p class="pre">{x.answer}</p>
      {x.passages.length > 0 && <details><summary>Passages ({x.passages.length})</summary><ol class="sources">{x.passages.map((p) => <li key={p}>{p}</li>)}</ol></details>}
      <p class="quiet">For {USE[x.split] ?? x.split} · by {x.created_by ?? "unknown"}{x.reviewed_by && ` · checked by ${x.reviewed_by}`}</p>
      <Message note={note} />
      {(judge || remove) && (
        <div class="actions">
          {judge && <><button type="button" class="btn btn--sm btn--primary" disabled={busy} aria-label={`Approve ${x.question}`} onClick={() => act("POST", "/review", { decision: "approved" })}>Approve</button><button type="button" class="btn btn--sm" disabled={busy} aria-label={`Reject ${x.question}`} onClick={() => act("POST", "/review", { decision: "rejected" })}>Reject</button></>}
          {remove && <button type="button" class="btn btn--sm btn--danger" disabled={busy} aria-label={`Delete ${x.question}`} onClick={() => setAsking(true)}>Delete</button>}
        </div>
      )}
      {asking && <Dialog title="Delete this example?" confirm="Delete" danger onClose={() => setAsking(false)} onConfirm={() => { setAsking(false); act("DELETE"); }}>This can't be undone.</Dialog>}
    </article>
  );
}

export function ExamplesPage(view: View) {
  const { ask, can } = view;
  const from = useLoaded(() => ask<Kept>("GET", "/v1/llm/train/examples"));
  const [status, setStatus] = useState("");
  return (
    <Page title="Examples" from={from}>
      {(d) => {
        const shown = d.examples.filter((x) => !status || x.status === status);
        return (
          <>
            <p class="lead">Questions and answers to teach an open model with. Each needs the approval of someone who did not write it. A question kept for the final test is refused, so a model can't learn the test.</p>
            <div class="tiles"><Figure label="Waiting for a check">{d.counts.draft ?? 0}</Figure><Figure label="Approved">{d.counts.approved ?? 0}</Figure><Figure label="Rejected">{d.counts.rejected ?? 0}</Figure></div>
            {can("export:llm_train") && <div class="card"><h2>Take them to train</h2><Take view={view} split="train" ready={d.approved_by_split.train ?? 0} /><Take view={view} split="val" ready={d.approved_by_split.val ?? 0} /><p class="quiet">Only approved ones. Train with <code>training/train_lora.py</code> on a machine with a graphics card.</p></div>}
            {can("write:llm_gold") && <New ask={ask} onDone={from.reload} />}
            <Chips label="Which" options={[["", "All"], ["draft", "Waiting"], ["approved", "Approved"], ["rejected", "Rejected"]]} value={status} onPick={setStatus} />
            <div class="list">{shown.map((x) => <One key={x.id} ask={ask} can={can} of={x} reload={from.reload} />)}{!shown.length && <p class="quiet">None here.</p>}</div>
          </>
        );
      }}
    </Page>
  );
}
