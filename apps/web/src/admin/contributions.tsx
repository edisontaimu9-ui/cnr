import { useState } from "preact/hooks";
import { count, number, when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, type Mood } from "./parts";

type State = "paid" | "waiting" | "failed";
interface Given { ref: string; created_at: string; amount: number; currency: string; status: State; mode: string; method: string; receipt: string; paid_at: string | null }
interface Contributions { open: boolean; webhook: boolean; totals: { currency: string; amount: number; count: number; last_30_days: number }[]; contributions: Given[] }
const SAYS: Record<State, [string, Mood]> = { paid: ["paid", "good"], waiting: ["not paid yet", "fair"], failed: ["failed", "bad"] };

/** Who paid is not here: only PayChangu has names and emails. */
export function ContributionsPage({ ask }: { ask: Ask }) {
  const [which, setWhich] = useState<State | "">("paid");
  const from = useLoaded(() => ask<{ data: Contributions }>("GET", `/admin/contributions?limit=200${which && `&status=${which}`}`).then((r) => r.data), which);
  return (
    <Page title="Contributions" from={from} choose={<Chips<State | ""> label="Which payments" options={[["paid", "Paid"], ["waiting", "Not paid yet"], ["failed", "Failed"], ["", "All"]]} value={which} onPick={setWhich} />}>
      {(c) => (
        <>
          {!c.open && <p class="warn">Contributions are switched off. Set PAYCHANGU_SECRET_KEY and ACCOUNT_URL on the server.</p>}
          {c.open && !c.webhook && <p class="warn">PayChangu's messages are refused until PAYCHANGU_WEBHOOK_SECRET is set. Payments are still checked every few minutes.</p>}
          {c.totals.length > 0 && <div class="tiles">{c.totals.map((t) => <div key={t.currency} class="tile"><b>{t.currency} {number(t.amount)}</b><span>{count(t.count, "contribution")}, {number(t.last_30_days)} in the last 30 days</span></div>)}</div>}
          <Long key={which} items={c.contributions} step={15} none="Nothing here yet.">
            {(g) => (
              <Entry key={g.ref} title={`${g.currency} ${number(g.amount)}`} mark={g.mode === "test" ? `${SAYS[g.status][0]}, test` : SAYS[g.status][0]} mood={SAYS[g.status][1]}>
                {when(g.paid_at ?? g.created_at)}{g.method && ` · ${g.method}`} · {g.ref}{g.receipt && ` · PayChangu ${g.receipt}`}
              </Entry>
            )}
          </Long>
          <p class="quiet">Names and emails are only in PayChangu's dashboard. Payments nobody finished are removed after 30 days, and test payments are not in the totals.</p>
        </>
      )}
    </Page>
  );
}
