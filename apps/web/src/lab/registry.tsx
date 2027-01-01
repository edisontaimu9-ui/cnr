import { useState } from "preact/hooks";
import { problemOf, useLoaded } from "../admin/data";
import { Entry, Page, type Mood } from "../admin/parts";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { at, fig, words, type View } from "./lab";
import { MatchResult, type Matching } from "./match-result";
import { Notes } from "./notes";
import { Empty, Warnings, Words } from "./parts";
import { Result, type Metrics } from "./report";

interface Row { id: number; model_slug: string; model_name: string | null; version: number; status: string; experiment_id: number | null; headline: { metric?: string; test?: number | null; baseline?: number | null; warnings?: number }; created_by: string | null; created_at: string }
interface Version extends Row {
  intended_use: string | null; clinical_validation_ref: string | null; review_notes: string | null; warnings_acknowledged: boolean; approved_by: string | null; reviewed_at: string | null; retired_reason: string | null; artifact_sha256: string | null;
  metrics_json: Metrics | (Matching & { task: "matching" }); history: { ts: string; action: string; by: string; note: string | null }[];
}
type Act = (path: string, body?: object) => Promise<void>;

export const MOOD: Record<string, Mood | undefined> = { deployed: "good", approved: "good", in_review: "fair", rejected: "bad" };
const title = (v: Row) => `${v.model_name ?? v.model_slug}, version ${v.version}`;

// ── what may be done with a version ─────────────────────────

/** A button that asks first. With `reason`, the person must say why. */
export function Step({ label, ask: question, danger = false, reason, run }: { label: string; ask: string; danger?: boolean; reason?: string; run: (why: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [why, setWhy] = useState("");
  return (
    <>
      <button type="button" class={`btn ${danger ? "btn--danger" : "btn--primary"}`} onClick={() => setAsking(true)}>{label}</button>
      {asking && (
        <Dialog title={`${label}?`} confirm={label} danger={danger} onClose={() => setAsking(false)} onConfirm={() => { setAsking(false); run(why.trim()); }}>
          <p>{question}</p>
          {reason && <div class="field"><label for="why">{reason}</label><input id="why" type="text" required minLength={10} maxLength={300} value={why} onInput={(e) => setWhy(e.currentTarget.value)} /></div>}
        </Dialog>
      )}
    </>
  );
}

function Review({ warnings, act }: { warnings: number; act: Act }) {
  const [evidence, setEvidence] = useState("");
  const [notes, setNotes] = useState("");
  const [read, setRead] = useState(false);
  const [asking, setAsking] = useState(false);
  return (
    <form class="card form" aria-label="Clinical review" onSubmit={(e) => { e.preventDefault(); void act("approve", { clinical_validation_ref: evidence.trim(), review_notes: notes.trim(), acknowledge_warnings: read }); }}>
      <h2>Clinical review</h2>
      <p class="quiet">The reviewer must be someone other than the person who registered or submitted it. An approval needs evidence from outside this laboratory.</p>
      <div class="field"><label for="evidence">Evidence of validation</label><input id="evidence" type="text" required minLength={5} maxLength={500} placeholder="e.g. the number of an external validation report" value={evidence} onInput={(e) => setEvidence(e.currentTarget.value)} /></div>
      <div class="field"><label for="notes">What you checked</label><textarea id="notes" required minLength={20} maxLength={3000} rows={3} placeholder="Results for each class, features used, limits, and whether the setting fits the use" value={notes} onInput={(e) => setNotes(e.currentTarget.value)} /></div>
      {warnings > 0 && <label class="check"><input type="checkbox" required checked={read} onChange={(e) => setRead(e.currentTarget.checked)} />I have read and considered the {warnings} warning{warnings === 1 ? "" : "s"}</label>}
      <div class="actions">
        <button class="btn btn--primary" type="submit">Approve</button>
        <button class="btn btn--danger" type="button" disabled={notes.trim().length < 10} onClick={() => setAsking(true)}>Reject</button>
      </div>
      {asking && <Dialog title="Reject this version?" confirm="Reject" danger onClose={() => setAsking(false)} onConfirm={() => { setAsking(false); void act("reject", { review_notes: notes.trim() }); }}>It can't be submitted again. Your notes are kept with it.</Dialog>}
    </form>
  );
}

function Actions({ of: v, can, act, rollBack }: { of: Version; can: View["can"]; act: Act; rollBack: () => void }) {
  const matching = v.metrics_json.task === "matching";
  const deploys = can("deploy:models");
  const withdraw = <Step label="Withdraw" danger reason="Why it is withdrawn" ask="Nobody can use this version again. A new one would have to be registered and reviewed." run={(reason) => void act("retire", { reason })} />;
  if (v.status === "candidate" && can("write:models")) return <div class="actions"><Step label="Submit for review" ask="A clinical reviewer decides next." run={() => void act("submit", {})} /></div>;
  if (v.status === "in_review") return can("approve:models") || (matching && can("approve:matchers")) ? <Review warnings={v.headline.warnings ?? 0} act={act} /> : <p class="warn">Waiting for a clinical reviewer{matching && " or the owner of the food registry"}.</p>;
  if (!deploys) return null;
  const again = v.status === "retired" && v.retired_reason === "superseded";
  const deploy = <Step label="Deploy" ask={`Version ${v.version} starts answering. The one answering now, if any, is retired.`} run={() => void act("deploy", {})} />;
  if (v.status === "approved") return <div class="actions">{deploy}{withdraw}</div>;
  if (again) return <div class="actions">{deploy}</div>;
  if (v.status === "deployed") return <div class="actions"><Step label="Go back to the version before" danger ask={`Version ${v.version} is retired and can't be deployed again.`} run={rollBack} />{withdraw}</div>;
  return null;
}

// ── pages ───────────────────────────────────────────────────

function OneVersion({ view }: { view: View }) {
  const { ask, can, id } = view;
  const from = useLoaded(() => ask<Version>("GET", `/v1/models/versions/${id}`), id);
  const [note, setNote] = useState<Note | null>(null);
  async function post(path: string, body: object = {}) {
    setNote(null);
    try { await ask("POST", path, { body }); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await from.reload();
  }
  return (
    <>
      <a class="link" href="#registry">All versions</a>
      <Page title={from.data ? title(from.data) : "Model version"} from={from}>
        {(v) => {
          const m = v.metrics_json;
          return (
            <>
              <p class="quiet"><span class={`pill ${MOOD[v.status] ? `pill--${MOOD[v.status]}` : ""}`}>{words(v.status)}</span> registered by {v.created_by ?? "unknown"}, {at(v.created_at)}
                {v.experiment_id && <> · <a href={`#experiments/${v.experiment_id}`}>experiment {v.experiment_id}</a></>}{v.artifact_sha256 && <> · <code>{v.artifact_sha256.slice(0, 12)}…</code></>}</p>
              <p class="warn"><b>For:</b> {v.intended_use ?? "not stated"} {m.task === "matching" ? "It only suggests foods for a person to confirm." : "It estimates risk to support a decision, and is never a diagnosis."}</p>
              <Message note={note} />
              <Actions of={v} can={can} act={(step, body) => post(`/v1/models/versions/${id}/${step}`, body)} rollBack={() => void post(`/v1/models/${v.model_slug}/rollback`)} />
              <Warnings of={m.warnings} />
              <h2>Results, frozen when it was registered</h2>
              {m.task === "matching" ? <MatchResult of={m} /> : <Result of={m} />}
              {v.reviewed_at && (
                <>
                  <h2>Review</h2>
                  <p>{v.approved_by ? `Approved by ${v.approved_by}` : "Not approved"}, {at(v.reviewed_at)}.{v.clinical_validation_ref && ` Evidence: ${v.clinical_validation_ref}.`}</p>
                  {v.review_notes && <p class="pre">{v.review_notes}</p>}
                  {v.warnings_acknowledged && <p class="quiet">The reviewer had read the warnings.</p>}
                  {v.retired_reason && <p class="quiet">Retired: {v.retired_reason}</p>}
                </>
              )}
              <h2>History</h2>
              <Words label="History" head={["When", "Who", "What", "Note"]} rows={v.history.map((h) => [at(h.ts), h.by, h.action, h.note ?? ""])} />
              {can("read:notes") && <Notes view={view} type="model_version" id={id} />}
            </>
          );
        }}
      </Page>
    </>
  );
}

function AllVersions({ view: { ask, can } }: { view: View }) {
  const from = useLoaded(() => ask<Row[]>("GET", "/v1/models/versions?limit=200"));
  return (
    <Page title="Registry" from={from}>
      {(all) => (
        <>
          <p class="lead">A version goes from candidate to review to approved. Only then can an admin deploy it, which makes it the one that answers.</p>
          {all.length ? (
            <div class="list">
              {all.map((v) => (
                <Entry key={v.id} title={<a href={`#registry/${v.id}`}>{title(v)}</a>} mark={words(v.status)} mood={MOOD[v.status]}>
                  {v.headline.test != null && <>{v.headline.metric} {fig(v.headline.test)}, baseline {fig(v.headline.baseline)}{v.headline.warnings ? `, ${v.headline.warnings} warning${v.headline.warnings === 1 ? "" : "s"}` : ""}<br /></>}
                  {v.created_by ?? "unknown"}, {at(v.created_at)}
                </Entry>
              ))}
            </div>
          ) : <Empty title="Nothing registered yet">{can("write:models") ? "Open a finished experiment and register it." : "A data scientist can register a finished experiment."}</Empty>}
        </>
      )}
    </Page>
  );
}

export const RegistryPage = (view: View) => (view.id ? <OneVersion key={view.id} view={view} /> : <AllVersions view={view} />);
