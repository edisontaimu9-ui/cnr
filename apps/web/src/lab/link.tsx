import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { useLoaded, type Ask } from "../admin/data";
import { Entry, Page, Part, type Mood } from "../admin/parts";
import { number } from "../lib/show";
import { Message } from "../ui/layout";
import { at, words, type View } from "./lab";
import { Empty, Figure, Words } from "./parts";
import { useSend } from "./send";

interface Link {
  cnr_api: { configured: boolean; problem: string | null; base_url: string | null; health_path: string }; webhook: { configured: boolean; problem: string | null; host: string | null; last_24h: { delivered: number; attempted: number } };
  service_keys: { id: number; name: string; prefix: string; created_at: string; last_used_at: string | null }[]; deployed_models: number; last_24h: { assessments: number; refused: number }; probe: { reachable: boolean; reason?: string; http_status?: number; latency_ms?: number } | null;
}
interface Last<R> { state: string; trigger: string; finished_at: string | null; error?: string; results: R[] }
interface Sync<R> { configured: boolean; problem: string | null; source: string | null; interval_hours: number; months: number; running: boolean; last_run: Last<R> | null }
interface Counted { population_group: string; indicator: string; status: string; error?: string; note?: string; version?: number; dataset_id?: number; analysis?: string; analysis_id?: number }
interface Fed { status: string; error?: string; label_counts?: Record<string, number>; ready_to_train?: boolean; not_ready_reason?: string }
interface Surveillance extends Sync<Counted> { targets: string[]; run_analysis: boolean }
interface Training extends Sync<Fed> { models: { slug: string; name: string; available: boolean; reason?: string; target?: string; exclude?: string[]; dataset_id?: number; dataset_name?: string; latest_version?: number; last_result?: Fed }[] }

const STATUS: Record<string, string> = { new_version: "new version", unchanged: "no change", no_data: "no data yet", no_source: "no source yet", error: "failed" };
const MOOD: Record<string, Mood | undefined> = { new_version: "good", error: "bad" };
const WHERE = "It is set in lab.env on the server.";

/** One sync: what it fetches, its last run, and a button to run it now. */
function SyncPart<R, S extends Sync<R>>({ ask, can, path, title, what, children }: { ask: Ask; can: View["can"]; path: string; title: string; what: (s: S) => string; children: (s: S) => ComponentChildren }) {
  const from = useLoaded(() => ask<S>("GET", path), path);
  const { busy, note, send } = useSend();
  const { data, at: loaded, reload } = from;
  useEffect(() => {
    if (!data?.running) return;
    const timer = setTimeout(() => void reload(), 3000);
    return () => clearTimeout(timer);
  }, [data, loaded, reload]);
  return (
    <>
      <h2>{title}</h2>
      <Part from={from}>
        {(s) => (
          <>
            {s.configured ? <p class="quiet">{what(s)} From {s.source}, every {s.interval_hours} hours, the last {s.months} months.</p> : <p class="warn">{s.problem} {WHERE}</p>}
            {s.last_run && <p>{s.running ? "Running now." : `Last run: ${words(s.last_run.state)}, ${at(s.last_run.finished_at)}, ${s.last_run.trigger === "manual" ? "started by an admin" : "on time"}.`}{s.last_run.error && ` ${s.last_run.error}`}</p>}
            {can("manage:sync") && <div class="actions"><button type="button" class="btn" aria-label={`Run now: ${title}`} disabled={busy || s.running || !s.configured} onClick={() => void send(async () => { await ask("POST", `${path}/run`); await reload(); })}>{s.running ? "Running…" : "Run it now"}</button></div>}
            <Message note={note} />
            {children(s)}
          </>
        )}
      </Part>
    </>
  );
}

function Reach({ ask, ready }: { ask: Ask; ready: boolean }) {
  const [says, setSays] = useState<{ ok: boolean; text: string } | null>(null);
  const { busy, note, send } = useSend();
  const look = () => send(async () => {
    const { probe: p } = await ask<Link>("GET", "/v1/integration/cnr/status?probe=true");
    if (p) setSays(p.reachable ? { ok: true, text: `It answered in ${p.latency_ms} ms.` } : { ok: false, text: p.reason ?? "It did not answer." });
  });
  return <><div class="actions"><button type="button" class="btn" disabled={busy || !ready} onClick={() => void look()}>{busy ? "Trying…" : "Try to reach it"}</button></div><Message note={note ?? (says && { kind: says.ok ? "ok" : "err", text: says.text })} /></>;
}

const fed = (r: Fed) => `${STATUS[r.status] ?? r.status}${r.error ? `: ${r.error}` : ""}${r.label_counts ? `. ${Object.entries(r.label_counts).map(([k, n]) => `${k} ${number(n)}`).join(", ")}` : ""}${r.ready_to_train === false ? `. Not ready to train: ${r.not_ready_reason}` : r.ready_to_train ? ". Ready to train" : ""}`;

export function LinkPage({ ask, can }: View) {
  const from = useLoaded(() => ask<Link>("GET", "/v1/integration/cnr/status"));
  return (
    <Page title="Registry link" from={from}>
      {(l) => (
        <>
          <p class="lead">The registry asks the laboratory with a service key. The laboratory never sends it patient data.</p>
          <div class="tiles"><Figure label="Deployed models">{l.deployed_models}</Figure><Figure label="Cases asked about in 24 hours">{number(l.last_24h.assessments)}</Figure><Figure label="Refused in 24 hours">{number(l.last_24h.refused)}</Figure></div>
          {!l.deployed_models && <p class="warn">No model is deployed, so the registry is told that no estimate can be given.</p>}
          <div class="card">
            <h2>The registry's address</h2>
            {l.cnr_api.configured ? <p><code>{l.cnr_api.base_url}{l.cnr_api.health_path}</code></p> : <p class="warn">{l.cnr_api.problem} {WHERE}</p>}
            <Reach ask={ask} ready={l.cnr_api.configured} />
          </div>
          <div class="card">
            <h2>Telling the registry</h2>
            {l.webhook.configured ? <p class="quiet">It is told when a model is deployed, taken back or withdrawn. In the last 24 hours {l.webhook.last_24h.delivered} of {l.webhook.last_24h.attempted} messages arrived.</p> : <p class="warn">{l.webhook.problem} The registry still gets the truth each time it asks, but is not told of a change.</p>}
          </div>
          <h2>Service keys</h2>
          {l.service_keys.length ? <Words label="Service keys" head={["Name", "Starts with", "Made", "Last used"]} rows={l.service_keys.map((k) => [k.name, <code>{k.prefix}…</code>, at(k.created_at), at(k.last_used_at)])} />
            : <Empty title="None yet">Make one with the role "service" under <a href="#access">Access</a>, and put it in the registry's .env as ML_LAB_KEY.</Empty>}
          <SyncPart<Counted, Surveillance> ask={ask} can={can} path="/v1/sync/surveillance" title="Surveillance counts" what={(s) => `Fetches ${s.targets.map((t) => words(t.replace(":", " "))).join(", ")}. A change becomes a new dataset version${s.run_analysis ? ", and its hotspots are looked for" : ""}.`}>
            {(s) => s.last_run && s.last_run.results.length > 0 && (
              <div class="list">{s.last_run.results.map((r) => (
                <Entry key={r.population_group + r.indicator} title={`${words(r.indicator)}, ${words(r.population_group)}`} mark={STATUS[r.status] ?? r.status} mood={MOOD[r.status]}>
                  {r.error ?? r.note}{r.dataset_id && <><a href={`#datasets/${r.dataset_id}`}>Dataset version {r.version}</a></>}{r.analysis && <> · {r.analysis_id ? <a href={`#hotspots/${r.analysis_id}`}>hotspots {r.analysis}</a> : `hotspots ${r.analysis}`}</>}
                </Entry>))}</div>
            )}
          </SyncPart>
          <SyncPart<Fed, Training> ask={ask} can={can} path="/v1/sync/training" title="Rows to train on" what={() => "Fetches de-identified rows. It only fetches, and never trains or deploys."}>
            {(s) => (
              <>
                <div class="list">{s.models.filter((m) => m.available).map((m) => (
                  <Entry key={m.slug} title={m.name} mark={m.last_result ? STATUS[m.last_result.status] ?? m.last_result.status : "not fetched"} mood={MOOD[m.last_result?.status ?? ""]}>
                    Predicts {m.target}. Leave out {m.exclude?.join(", ")}.{m.dataset_id && <> <a href={`#datasets/${m.dataset_id}`}>{m.dataset_name}</a>, version {m.latest_version}.</>}{m.last_result && <><br />{fed(m.last_result)}.</>}
                  </Entry>))}</div>
                <details><summary>Models the registry can't feed yet ({s.models.filter((m) => !m.available).length})</summary><dl class="does">{s.models.filter((m) => !m.available).map((m) => <div key={m.slug}><dt>{m.name}</dt><dd>{m.reason}</dd></div>)}</dl></details>
              </>
            )}
          </SyncPart>
        </>
      )}
    </Page>
  );
}
