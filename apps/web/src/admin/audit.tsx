import { useState } from "preact/hooks";
import { number, when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Entry, Page, Select, type Mood } from "./parts";

interface AuditEvent { id?: string; recorded: string; outcome: string; outcomeDesc?: string; action?: string; agent?: { name?: string; network?: { address?: string } }[]; entity?: { name?: string }[] }
interface Bundle { total: number; entry?: { resource: AuditEvent }[] }
type Outcome = "" | "0" | "4" | "8" | "12";
type Since = "1" | "7" | "30" | "0";

const OUTCOME: Record<string, [string, Mood]> = { "0": ["worked", "good"], "4": ["refused", "fair"], "8": ["server error", "bad"], "12": ["major failure", "bad"] };
const PAGE = 25;
const MOST = 100;
const ONCE = 86_400_000; // no refreshing by itself: reading the log is logged too

export function AuditPage({ ask }: { ask: Ask }) {
  const [outcome, setOutcome] = useState<Outcome>("");
  const [since, setSince] = useState<Since>("7");
  const [typed, setTyped] = useState({ operation: "", agent: "" });
  const [sought, setSought] = useState(typed);
  const [limit, setLimit] = useState(PAGE);

  const from = useLoaded(() => {
    const q = new URLSearchParams({ _count: String(limit) });
    if (outcome) q.set("outcome", outcome);
    if (since !== "0") q.set("date", `ge${new Date(Date.now() - Number(since) * 86_400_000).toISOString()}`);
    if (sought.operation) q.set("operation", sought.operation);
    if (sought.agent) q.set("agent-name", sought.agent);
    return ask<Bundle>("GET", `/fhir/AuditEvent?${q}`);
  }, [outcome, since, sought.operation, sought.agent, limit].join("\n"), ONCE);

  const filters = (
    <form class="card form form--inline" onSubmit={(e) => { e.preventDefault(); setLimit(PAGE); setSought({ operation: typed.operation.trim(), agent: typed.agent.trim() }); }}>
      <Select label="Outcome" options={[["", "All"], ["0", "Worked"], ["4", "Refused"], ["8", "Server error"], ["12", "Major failure"]]} value={outcome} onPick={(o) => { setOutcome(o); setLimit(PAGE); }} />
      <Select label="Period" options={[["1", "24 hours"], ["7", "7 days"], ["30", "30 days"], ["0", "All time"]]} value={since} onPick={(s) => { setSince(s); setLimit(PAGE); }} />
      <div class="field"><label for="operation">Route contains</label><input id="operation" type="text" maxLength={80} placeholder="e.g. $diagnose" value={typed.operation} onInput={(e) => setTyped({ ...typed, operation: e.currentTarget.value })} /></div>
      <div class="field"><label for="agent">Key's exact name</label><input id="agent" type="text" maxLength={120} placeholder="or anonymous" value={typed.agent} onInput={(e) => setTyped({ ...typed, agent: e.currentTarget.value })} /></div>
      <button class="btn btn--primary" type="submit">Search</button>
    </form>
  );

  return (
    <Page title="FHIR audit" from={from} choose={filters}>
      {(found) => {
        const events = (found.entry ?? []).map((e) => e.resource);
        return (
          <>
            <p class="quiet">{events.length ? `${number(events.length)} of ${number(found.total)}, newest first. One for each clinical request under /fhir.` : "Nothing matches."}</p>
            <div class="list">
              {events.map((e, i) => {
                const [says, mood] = OUTCOME[e.outcome] ?? [e.outcome, undefined];
                const who = e.agent?.[0];
                return (
                  <div key={e.id ?? i} class="entry">
                    <Entry title={e.entity?.[0]?.name ?? "Unknown route"} code mark={says} mood={mood}>
                      {when(e.recorded)} · {who?.name ?? "anonymous"}{who?.network?.address && ` · ${who.network.address}`}{e.outcomeDesc && <><br />{e.outcomeDesc}</>}
                    </Entry>
                    <details><summary>Full record</summary><pre class="code">{JSON.stringify(e, null, 2)}</pre></details>
                  </div>
                );
              })}
              {events.length < found.total && limit < MOST && <button type="button" class="btn" onClick={() => setLimit(MOST)}>Show more</button>}
              {events.length >= MOST && found.total > MOST && <p class="quiet">Only the newest {MOST} are listed. Narrow the search to see others.</p>}
            </div>
          </>
        );
      }}
    </Page>
  );
}
