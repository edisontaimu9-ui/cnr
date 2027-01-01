import { useState } from "preact/hooks";
import { number, percent, took } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, Storage, Tile, Trend } from "./parts";

interface Route { method: string; route: string; calls: number; errors: number; avg_ms: number; p95_ms: number | null; error_rate: number; share: number }
interface Usage {
  available: boolean; storage_enabled: boolean; truncated?: boolean; note?: string;
  totals: { calls: number; errors: number; routes: number; p95_ms: number | null; p95_over_cap: boolean };
  daily: { day: string; count: number }[]; top: Route[];
}
type Days = "1" | "7" | "30";

export function UsagePage({ ask }: { ask: Ask }) {
  const [days, setDays] = useState<Days>("7");
  const from = useLoaded(() => ask<{ data: Usage }>("GET", `/admin/usage?days=${days}`).then((r) => r.data), days);
  return (
    <Page title="Usage" from={from} choose={<Chips label="Period" options={[["1", "Today"], ["7", "7 days"], ["30", "30 days"]]} value={days} onPick={setDays} />}>
      {(u) => (
        <>
          <Storage of={u} />
          <div class="tiles">
            <Tile label="Requests" value={u.totals.calls} />
            <Tile label="Failed" value={u.totals.errors} act />
            <Tile label="Routes used" value={u.totals.routes} />
          </div>
          {u.totals.p95_ms !== null && <p class="quiet">95 of every 100 requests were answered within about {took(u.totals.p95_ms)}{u.totals.p95_over_cap && " or longer"}.</p>}
          {u.daily.length > 1 && u.totals.calls > 0 && <div class="card"><Trend days={u.daily} /></div>}
          <h2>Busiest routes</h2>
          <Long items={u.top} none="No requests in this period.">
            {(r) => (
              <Entry key={`${r.method} ${r.route}`} title={`${r.method} ${r.route}`} code mark={number(r.calls)} bar={r.share}>
                {percent(r.share)} of requests · average {took(r.avg_ms)}{r.p95_ms !== null && ` · 95% within ${took(r.p95_ms)}`} · {r.errors ? `${number(r.errors)} failed (${percent(r.error_rate)})` : "none failed"}
              </Entry>
            )}
          </Long>
          <p class="quiet">Counted by Malawi day. Days copied from the old API may have been counted by UTC day.</p>
        </>
      )}
    </Page>
  );
}
