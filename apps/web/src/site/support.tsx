import { useEffect, useState } from "preact/hooks";
import { Chips } from "../admin/parts";
import { ApiError, call } from "../lib/api";
import { number } from "../lib/show";
import { Message, type Note } from "../ui/layout";
import { Contact } from "./contact";

type Currency = "MWK" | "USD";
/** Whole amounts only. The API checks them again. */
const MONEY: Record<Currency, { name: string; least: number; first: number; ideas: number[] }> = {
  MWK: { name: "Kwacha (MWK)", least: 500, first: 5000, ideas: [2000, 5000, 10_000, 20_000] },
  USD: { name: "US dollars (USD)", least: 1, first: 10, ideas: [5, 10, 25, 50] } };

type Back = "" | "asking" | "paid" | "waiting" | "failed" | "unsure";
const TRIES = 6, BETWEEN = 4000;

/** PayChangu sends people back with ?tx_ref=... The API asks PayChangu whether it was paid. Mobile money
 * can take a little while, so a payment that is still waiting is asked about a few times. */
function useReturn(): { back: Back; ref: string } {
  const [ref] = useState(() => new URLSearchParams(location.search).get("tx_ref") ?? "");
  const [back, setBack] = useState<Back>(ref ? "asking" : "");
  useEffect(() => {
    if (!ref) return;
    history.replaceState(null, "", location.pathname); // so that a refresh or a shared link doesn't ask again
    let timer = 0;
    async function ask(left: number) {
      let state: Back = "unsure";
      try { state = (await call<{ data: { state: Back } }>("POST", "/p/support/check", { body: { ref } })).data.state; }
      catch (error) { if (error instanceof ApiError && error.status === 404) left = 0; }
      if (state === "paid" || state === "failed" || left <= 0) setBack(state);
      else timer = window.setTimeout(() => void ask(left - 1), BETWEEN);
    }
    void ask(TRIES - 1);
    return () => clearTimeout(timer);
  }, [ref]);
  return { back, ref };
}

export function Support() {
  const [open, setOpen] = useState<boolean | null>(null);
  const [money, setMoney] = useState<Currency>("MWK");
  const [amount, setAmount] = useState(String(MONEY.MWK.first));
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  useEffect(() => { void call<{ data: { open: boolean } }>("GET", "/p/support").then((r) => setOpen(r.data.open), () => setOpen(false)); }, []);
  const { back, ref } = useReturn();
  const { least, first, ideas } = MONEY[money];
  const whole = /^\d+$/.test(amount.replace(/[,\s]/g, "")) ? Number(amount.replace(/[,\s]/g, "")) : NaN;

  async function pay(event: Event) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget as HTMLFormElement);
    if (!(whole >= least)) return setNote({ kind: "err", text: `Give a whole amount of at least ${money} ${number(least)}.` });
    setBusy(true);
    setNote(null);
    try {
      const { data } = await call<{ data: { checkout_url: string } }>("POST", "/p/support/pay", { wait: 30_000, body: { amount: whole, currency: money, name: String(typed.get("name")).trim(), email: String(typed.get("email")).trim() } });
      if (data.checkout_url.startsWith("https://")) { location.href = data.checkout_url; return; } // the button stays off while the page changes
      setNote({ kind: "err", text: "The payment could not be started. Try again." });
    } catch (error) { setNote({ kind: "err", text: error instanceof ApiError && error.status ? error.message : "Couldn't reach Chakudya. Check your connection and try again." }); }
    setBusy(false);
  }
  // What became of a payment is said even if no new one can be made
  const said = back && (
    <>
      {back === "asking" && <p class="note" role="status">Asking PayChangu about your payment…</p>}
      {back === "paid" && <p class="note note--ok" role="status">The payment was received. Thank you for supporting Chakudya.</p>}
      {back === "waiting" && <p class="note" role="status">PayChangu has not confirmed the payment yet. We keep checking, so you don't need to pay again or stay here. Your reference is <code>{ref}</code>.</p>}
      {back === "failed" && <p class="note note--err" role="alert">PayChangu says that the payment did not go through. You can try again below. If money left your account, tell us this reference: <code>{ref}</code>. <Contact /></p>}
      {back === "unsure" && <p class="note note--err" role="alert">We could not confirm that payment. If money left your account, tell us the time of the payment{/^[\w-]{6,60}$/.test(ref) && <> and this reference: <code>{ref}</code></>}. <Contact /></p>}
    </>
  );
  if (open === null) return <div class="list">{said}<p class="quiet" role="status">Loading…</p></div>;
  if (!open) return <div class="list">{said}<p class="warn">Contributions can't be taken here right now. <Contact /></p></div>;
  return (
    <div class="list">
      {said}
      <form class="card form" aria-label="Make a contribution" onSubmit={pay}>
        <h2>Make a contribution</h2>
        <Chips<Currency> label="Currency" options={[["MWK", MONEY.MWK.name], ["USD", MONEY.USD.name]]} value={money} onPick={(m) => { setMoney(m); setAmount(String(MONEY[m].first)); setNote(null); }} />
        <Chips label="Amount" options={ideas.map((i): [string, string] => [String(i), `${money} ${number(i)}`])} value={String(whole)} onPick={setAmount} />
        <div class="field"><label for="amount">Amount ({money})</label><input id="amount" type="text" inputMode="numeric" required value={amount} placeholder={String(first)} onInput={(e) => setAmount(e.currentTarget.value)} /><p class="field__hint">At least {money} {number(least)}.</p></div>
        <div class="grid">
          <div class="field"><label for="name">Name, if you like</label><input id="name" name="name" type="text" maxLength={60} autocomplete="name" /></div>
          <div class="field"><label for="email">Email, for a receipt</label><input id="email" name="email" type="email" maxLength={120} autocomplete="email" /></div>
        </div>
        <Message note={note} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Opening the payment page…" : whole > 0 ? `Contribute ${money} ${number(whole)}` : "Contribute"}</button></div>
      </form>
    </div>
  );
}
