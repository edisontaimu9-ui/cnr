import { useEffect, useState } from "preact/hooks";
import { Chips } from "../admin/parts";
import { ApiError, call, serverSettings } from "../lib/api";
import { number } from "../lib/show";
import { Message, type Note } from "../ui/layout";
import { Contact } from "./contact";

type Currency = "MWK" | "USD";
/** The payment service takes whole amounts only. */
const MONEY: Record<Currency, { name: string; least: number; first: number; ideas: number[] }> = {
  MWK: { name: "Kwacha (MWK)", least: 500, first: 5000, ideas: [2000, 5000, 10_000, 20_000] },
  USD: { name: "US dollars (USD)", least: 1, first: 10, ideas: [5, 10, 25, 50] } };

/** PayChangu sends people back with ?tx_ref=... The payment service then says whether it was paid. */
function useReturn(service: string | null): "" | "paid" | "unsure" {
  const [state, setState] = useState<"" | "paid" | "unsure">("");
  useEffect(() => {
    const ref = new URLSearchParams(location.search).get("tx_ref");
    if (!ref || !service) return;
    history.replaceState(null, "", location.pathname); // so that a refresh or a shared link doesn't ask again
    if (!/^[\w-]{6,100}$/.test(ref)) return setState("unsure");
    void call<{ status?: string; data?: { status?: string } }>("GET", `/api/support/verify/${encodeURIComponent(ref)}`, { at: service })
      .then((r) => setState(r.status === "success" && r.data?.status === "success" ? "paid" : "unsure"), () => setState("unsure"));
  }, [service]);
  return state;
}

export function Support() {
  const [service, setService] = useState<string | null>(null);
  const [money, setMoney] = useState<Currency>("MWK");
  const [amount, setAmount] = useState(String(MONEY.MWK.first));
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  useEffect(() => { void serverSettings().then((s) => setService(s.support ?? ""), () => setService("")); }, []);
  const back = useReturn(service);
  const { least, first, ideas } = MONEY[money];
  const whole = /^\d+$/.test(amount.replace(/[,\s]/g, "")) ? Number(amount.replace(/[,\s]/g, "")) : NaN;

  async function pay(event: Event) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget as HTMLFormElement);
    if (!(whole >= least)) return setNote({ kind: "err", text: `Give a whole amount of at least ${money} ${number(least)}.` });
    setBusy(true);
    setNote(null);
    try {
      const { checkout_url: to, message } = await call<{ checkout_url?: string; message?: string }>("POST", "/api/support/initiate", { at: service!, body: { amount: whole, currency: money, first_name: String(typed.get("name")).trim() || undefined, email: String(typed.get("email")).trim() || undefined, title: "Support Chakudya", message: "Support the Chakudya Nutrition Registry", return_url: `${location.origin}/support/` } });
      if (to?.startsWith("https://")) { location.href = to; return; } // the button stays off while the page changes
      setNote({ kind: "err", text: message ?? "The payment could not be started. Try again." });
    } catch (error) { setNote({ kind: "err", text: error instanceof ApiError && error.status ? error.message : "Couldn't reach the payment service. Check your connection and try again." }); }
    setBusy(false);
  }
  if (service === null) return <p class="quiet" role="status">Loading…</p>;
  if (!service) return <p class="warn">Contributions can't be taken here right now. <Contact /></p>;
  return (
    <div class="list">
      {back === "paid" && <p class="note note--ok" role="status">The payment was received. Thank you for supporting Chakudya.</p>}
      {back === "unsure" && <p class="note note--err" role="alert">We could not confirm that payment. If money left your account, tell us the time of the payment. <Contact /></p>}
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
