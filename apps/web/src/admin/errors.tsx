import { useState } from "preact/hooks";
import { ago, count, number, took, when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, Storage, Tile } from "./parts";

interface Failing { method: string; route: string; count: number; statuses: Record<string, number>; last_at: string }
interface Slow { method: string; route: string; count: number; avg_ms: number; max_ms: number; last_at: string }
interface Call { at: string; request_id: string | null; method: string; route: string; status: number; duration_ms: number; kind: "error" | "slow" | "both" }
interface Monitoring {
  available: boolean; storage_enabled: boolean; truncated?: boolean; note?: string; slow_ms: number;
  totals: { failed: number; slow: number; by_status: Record<string, number> };
  failing_endpoints: Failing[]; slow_endpoints: Slow[]; recent: Call[];
}
type Hours = "24" | "72" | "168";
const KIND = { error: "failed", slow: "slow", both: "failed and slow" };
const name = (r: { method: string; route: string }) => `${r.method} ${r.route}`;
const statuses = (of: Record<string, number>) => Object.entries(of).sort((a, b) => b[1] - a[1]).map(([status, n]) => `${status} ×${number(n)}`).join(", ");

export function ErrorsPage({ ask }: { ask: Ask }) {
  const [hours, setHours] = useState<Hours>("24");
  const from = useLoaded(() => ask<{ data: Monitoring }>("GET", `/admin/monitoring?hours=${hours}`).then((r) => r.data), hours);
  return (
    <Page title="Errors and speed" from={from} choose={<Chips label="Period" options={[["24", "24 hours"], ["72", "3 days"], ["168", "7 days"]]} value={hours} onPick={setHours} />}>
      {(m) => (
        <>
          <Storage of={m} />
          <div class="tiles">
            <Tile label="Failed requests" value={m.totals.failed} act />
            <Tile label="Slow requests" value={m.totals.slow} act />
          </div>
          <p class="quiet">{m.totals.failed > 0 && `Failures by status: ${statuses(m.totals.by_status)}. `}Slow means {took(m.slow_ms)} or more.</p>
          <h2>Failing routes</h2>
          <Long items={m.failing_endpoints} step={5} none="Nothing failed in this period.">
            {(f) => <Entry key={name(f)} title={name(f)} code mark={number(f.count)} mood="bad">{statuses(f.statuses)} · last {ago(f.last_at)}</Entry>}
          </Long>
          <h2>Slow routes</h2>
          <Long items={m.slow_endpoints} step={5} none="Nothing was slow in this period.">
            {(s) => <Entry key={name(s)} title={name(s)} code mark={`up to ${took(s.max_ms)}`} mood="fair">{count(s.count, "slow request")} · average {took(s.avg_ms)} · last {ago(s.last_at)}</Entry>}
          </Long>
          <h2>Latest</h2>
          <Long items={m.recent} none="Nothing to show.">
            {(c, i) => (
              <Entry key={c.request_id ?? i} title={name(c)} code mark={c.status} mood={c.status >= 500 ? "bad" : c.status >= 400 ? "fair" : undefined}>
                {KIND[c.kind]} · {took(c.duration_ms)} · {when(c.at)}{c.request_id && <><br />Request <code>{c.request_id}</code></>}
              </Entry>
            )}
          </Long>
        </>
      )}
    </Page>
  );
}
