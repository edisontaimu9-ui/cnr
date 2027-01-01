import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Entry, Page } from "../admin/parts";
import { Message } from "../ui/layout";
import { Dialog } from "../ui/dialog";
import { at, fig, words, type View } from "./lab";
import { TrainedResult, type Trained } from "./nlp-runs";
import { Empty, Warnings, Words } from "./parts";
import { MOOD, Step } from "./registry";
import { useSend } from "./send";
import { language } from "./words";

interface Row { id: number; name: string; version: number; status: string; approved_languages: string[]; headline: { macro_f1_model?: number | null; macro_f1_rules?: number | null; overall_verdict?: string }; created_by: string | null; created_at: string }
interface Judged { documents: number; test_documents: number; test_entities: number; f1_model: number | null; f1_rules: number | null; verdict: string; flags: string[]; blocking: boolean }
interface Model extends Row {
  training_run_id: number; intended_use: string | null; notice?: string | null; artifact_sha256: string | null; language_review: Record<string, Judged>; metrics_json: Trained; approved_by: string | null; reviewed_at: string | null; clinical_validation_ref: string | null; review_notes: string | null;
  warnings_acknowledged: boolean; retired_reason: string | null; deployed_at: string | null; deployed_by: string | null; history: { ts: string; by: string; action: string; note: string | null }[];
}
type Act = (path: string, body?: object) => Promise<void>;
const spoken = (codes: string[]) => codes.map(language).join(", ");

function Review({ of: v, busy, act }: { of: Model; busy: boolean; act: Act }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [notes, setNotes] = useState("");
  const [asking, setAsking] = useState(false);
  const all = Object.entries(v.language_review);
  const doubts = all.some(([, l]) => l.flags.length > 0 && !l.blocking) || Boolean(v.metrics_json.skipped_misaligned) || Boolean(v.metrics_json.warnings?.length);
  return (
    <form class="card form" aria-label="Clinical review" onSubmit={(e) => {
      e.preventDefault();
      const form = new FormData(e.currentTarget);
      void act("approve", { approved_languages: chosen, clinical_validation_ref: String(form.get("evidence")).trim(), review_notes: notes.trim(), acknowledge_warnings: form.has("read") });
    }}>
      <h2>Clinical review</h2>
      <p class="quiet">The reviewer must be someone other than the person who registered or submitted it. Tick only the languages you can answer for.</p>
      <fieldset class="columns">
        <legend>Approve it for</legend>
        {all.map(([code, l]) => <label key={code} class="check"><input type="checkbox" disabled={l.blocking} checked={chosen.includes(code)} onChange={(e) => setChosen(e.currentTarget.checked ? [...chosen, code] : chosen.filter((c) => c !== code))} />{language(code)}{l.blocking ? ", not tested" : l.flags.length > 0 && ", see its doubts"}</label>)}
      </fieldset>
      <div class="field"><label for="evidence">Evidence of validation</label><input id="evidence" name="evidence" type="text" required minLength={5} maxLength={500} /></div>
      <div class="field"><label for="notes">What you checked</label><textarea id="notes" required minLength={20} maxLength={3000} rows={3} placeholder="Results for each label and language beside the rules, and whether the setting fits the use" value={notes} onInput={(e) => setNotes(e.currentTarget.value)} /></div>
      {doubts && <label class="check"><input type="checkbox" name="read" required />I have read and considered the doubts and warnings</label>}
      <div class="actions">
        <button class="btn btn--primary" type="submit" disabled={busy || !chosen.length}>Approve</button>
        <button class="btn btn--danger" type="button" disabled={busy || notes.trim().length < 10} onClick={() => setAsking(true)}>Reject</button>
      </div>
      {asking && <Dialog title="Reject this version?" confirm="Reject" danger onClose={() => setAsking(false)} onConfirm={() => { setAsking(false); void act("reject", { review_notes: notes.trim() }); }}>Your notes are kept with it.</Dialog>}
    </form>
  );
}

function Actions({ of: v, can, busy, act, rollBack }: { of: Model; can: View["can"]; busy: boolean; act: Act; rollBack: () => void }) {
  if (v.status === "candidate") return can("write:models") ? <div class="actions"><Step label="Submit for review" ask="A clinical reviewer decides next." run={() => void act("submit", {})} /></div> : null;
  if (v.status === "in_review") return can("approve:models") ? <Review of={v} busy={busy} act={act} /> : <p class="warn">Waiting for a clinical reviewer.</p>;
  if (v.status !== "approved" && v.status !== "deployed") return null;
  return (
    <div class="actions">
      {v.status === "approved" && can("deploy:models") && <Step label="Deploy" ask={`Version ${v.version} starts answering for ${spoken(v.approved_languages)}. The one answering now under this name, if any, is retired.`} run={() => void act("deploy", {})} />}
      {v.status === "deployed" && can("deploy:models") && <Step label="Go back to the version before" danger ask={`Version ${v.version} is withdrawn.`} run={rollBack} />}
      {can("approve:models") && <Step label="Withdraw" danger reason="Why it is withdrawn" ask="Nobody can use this version again." run={(reason) => void act("retire", { reason })} />}
    </div>
  );
}

export function NlpModel({ view: { ask, can, id } }: { view: View }) {
  const from = useLoaded(() => ask<Model>("GET", `/v1/nlp/models/${id}`), id);
  const { busy, note, send } = useSend();
  const post = async (path: string, body: object = {}) => { await send(async () => { await ask("POST", path, { body }); }); await from.reload(); };
  return (
    <>
      <a class="link" href="#corpora/models">All text models</a>
      <Page title={from.data ? `${from.data.name}, version ${from.data.version}` : "Text model"} from={from}>
        {(v) => (
          <>
            <p class="quiet"><span class={`pill ${MOOD[v.status] ? `pill--${MOOD[v.status]}` : ""}`}>{words(v.status)}</span> registered by {v.created_by ?? "unknown"}, {at(v.created_at)} · <a href={`#corpora/run-${v.training_run_id}`}>training run {v.training_run_id}</a>{v.artifact_sha256 && <> · <code>{v.artifact_sha256.slice(0, 12)}…</code></>}</p>
            <p class="warn"><b>For:</b> {v.intended_use ?? "not stated"}</p>
            {v.approved_languages.length > 0 && <p>Approved for {spoken(v.approved_languages)}.{v.status === "deployed" && ` Answering since ${at(v.deployed_at)}.`}</p>}
            <Message note={note} />
            <h2>Language by language</h2>
            <div class="list">
              {Object.entries(v.language_review).map(([code, l]) => (
                <Entry key={code} title={language(code)} mark={l.blocking ? "not tested" : l.flags.length ? "doubts" : l.verdict} mood={l.blocking ? "bad" : l.flags.length ? "fair" : undefined}>
                  F1 {fig(l.f1_model)}, rules {fig(l.f1_rules)}, on {l.test_entities} things in {l.test_documents} test texts.{l.flags.map((f) => <span key={f}><br />{f}</span>)}
                </Entry>
              ))}
            </div>
            <Actions of={v} can={can} busy={busy} act={(step, body) => post(`/v1/nlp/models/${id}/${step}`, body)} rollBack={() => void post(`/v1/nlp/models/by-name/${encodeURIComponent(v.name)}/rollback`)} />
            {v.notice && <p class="quiet">{v.notice}</p>}
            <Warnings of={v.metrics_json.warnings} />
            <h2>Results, frozen when it was registered</h2>
            <TrainedResult of={v.metrics_json} />
            {v.reviewed_at && <>
              <h2>Review</h2>
              <p>{v.approved_by ? `Approved by ${v.approved_by}` : "Not approved"}, {at(v.reviewed_at)}.{v.clinical_validation_ref && ` Evidence: ${v.clinical_validation_ref}.`}</p>
              {v.review_notes && <p class="pre">{v.review_notes}</p>}
              {v.warnings_acknowledged && <p class="quiet">The reviewer had read the doubts and warnings.</p>}
              {v.retired_reason && <p class="quiet">Retired: {v.retired_reason}</p>}
            </>}
            <h2>History</h2>
            <Words label="History" head={["When", "Who", "What", "Note"]} rows={v.history.map((h) => [at(h.ts), h.by, h.action, h.note ?? ""])} />
          </>
        )}
      </Page>
    </>
  );
}

export function NlpModels({ view: { ask, can } }: { view: View }) {
  const from = useLoaded(() => ask<Row[]>("GET", "/v1/nlp/models?limit=200"));
  return (
    <Page title="Text models" from={from}>
      {(all) => (
        <>
          <p class="lead">A version is approved one language at a time, and then an admin can deploy it. It answers only for those languages. Approval is not proof that it works in a clinic.</p>
          {all.length ? <div class="list">{all.map((v) => <Entry key={v.id} title={<a href={`#corpora/model-${v.id}`}>{v.name}, version {v.version}</a>} mark={words(v.status)} mood={MOOD[v.status]}>
            Macro F1 {fig(v.headline.macro_f1_model)}, rules {fig(v.headline.macro_f1_rules)}, {v.headline.overall_verdict}{v.approved_languages.length > 0 && `. For ${spoken(v.approved_languages)}`}<br />{v.created_by ?? "unknown"}, {at(v.created_at)}</Entry>)}</div>
            : <Empty title="Nothing registered yet">{can("write:models") ? "Open a finished training run and register it." : "A data scientist can register a finished training run."}</Empty>}
        </>
      )}
    </Page>
  );
}
