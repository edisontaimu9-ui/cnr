import { useCallback, useEffect, useState } from "preact/hooks";
import { ApiError, call, forget, type Session } from "../lib/api";
import { count, day } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { CopyButton, Message, type Note } from "../ui/layout";
import { NewKey } from "../ui/new-key";

interface Key {
  id: number; label: string; connected?: boolean; key_prefix: string | null; created_at: string; last_used_at: string | null;
  usage: { today: number; last_7_days: number };
}
interface KeyList { email: string; max_keys: number; data: Key[] }

const HEADER = "Authorization: Bearer YOUR_API_KEY";
/** Those the person made. An assistant that was connected has one too, which does not count. */
const own = (list: KeyList) => list.data.filter((k) => !k.connected);
const total = (keys: Key[], of: keyof Key["usage"]) => keys.reduce((sum, k) => sum + k.usage[of], 0);

function KeyCard({ item, busiest, onRevoke }: { item: Key; busiest: number; onRevoke: () => void }) {
  const week = item.usage.last_7_days;
  return (
    <article class="card key">
      <div class="key__head">
        <div>
          <h3>{item.label}</h3>
          {item.connected ? <span class="pill">connected app</span> : <code>{item.key_prefix ?? "cnr_"}…</code>}
        </div>
        <button type="button" class="btn btn--sm btn--danger" aria-label={`${item.connected ? "Remove" : "Revoke"} ${item.label}`} onClick={onRevoke}>{item.connected ? "Remove" : "Revoke"}</button>
      </div>
      <p class="quiet">Created {day(item.created_at)} · {item.last_used_at ? `Last used ${day(item.last_used_at)}` : "Never used"}</p>
      <dl class="key__usage">
        <div><dt>Today</dt><dd>{count(item.usage.today, "request")}</dd></div>
        <div><dt>Last 7 days</dt><dd>{count(week, "request")}</dd></div>
      </dl>
      {busiest > 0 && <div class="bar" aria-hidden="true"><span style={{ width: `${week ? Math.max(4, Math.round((week / busiest) * 100)) : 0}%` }} /></div>}
    </article>
  );
}

function CreateKey({ list, busy, onCreate }: { list: KeyList; busy: boolean; onCreate: (label: string) => Promise<boolean> }) {
  const [label, setLabel] = useState("");
  const left = list.max_keys - own(list).length;
  return (
    <div class="card">
      <h2>Create an API key</h2>
      <p class="quiet">Use a separate key for each app, so you can see its usage and revoke it on its own.</p>
      {left <= 0 ? <p class="quiet">You have all {list.max_keys} keys in use. Revoke one to create another.</p> : (
        <form class="form form--inline" onSubmit={async (e) => { e.preventDefault(); if (await onCreate(label)) setLabel(""); }}>
          <div class="field">
            <label for="label">Name</label>
            <input id="label" type="text" required maxLength={60} placeholder="e.g. Clinic app" value={label} onInput={(e) => setLabel(e.currentTarget.value)} />
          </div>
          <button class="btn btn--primary" type="submit" disabled={busy}>Create key</button>
        </form>
      )}
    </div>
  );
}

export function Console({ session, onSignOut }: { session: Session; onSignOut: (note: Note) => void }) {
  const [list, setList] = useState<KeyList | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [made, setMade] = useState<string | null>(null); // the new key, kept only here
  const [revoking, setRevoking] = useState<Key | null>(null);
  const [busy, setBusy] = useState(true);

  /** False after telling the person what went wrong. */
  const attempt = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
      return true;
    } catch (error) {
      const text = error instanceof ApiError ? error.message : "Something went wrong. Try again.";
      if (error instanceof ApiError && error.status === 401) onSignOut({ kind: "err", text: "Your session has ended. Sign in again." });
      else setNote({ kind: "err", text });
      return false;
    } finally { setBusy(false); }
  }, [onSignOut]);

  const keys = useCallback(<T,>(method: string, path = "", body?: unknown) =>
    call<T>(method, `/developer/keys${path}`, { token: session.token, body }), [session.token]);
  const load = useCallback(() => attempt(async () => setList(await keys<KeyList>("GET"))), [attempt, keys]);
  useEffect(() => { void load(); }, [load]);

  async function create(label: string) {
    setNote(null);
    const ok = await attempt(async () => setMade((await keys<{ key: string }>("POST", "", { label })).key));
    if (ok) await load();
    return ok;
  }

  async function revoke(item: Key) {
    setRevoking(null);
    setMade(null);
    if (await attempt(async () => { await keys("DELETE", `/${item.id}`); })) {
      setNote({ kind: "ok", text: `"${item.label}" is ${item.connected ? "removed" : "revoked"}.` });
      await load();
    }
  }

  async function signOut() {
    forget(); // first, so leaving the page at once still signs out here
    await call("POST", "/auth/logout", { token: session.token }).catch(() => undefined);
    onSignOut({ kind: "ok", text: "Signed out." });
  }

  const busiest = list && list.data.length > 1 ? Math.max(...list.data.map((k) => k.usage.last_7_days)) : 0;
  return (
    <section>
      <p class="eyebrow">Developer account</p>
      <h1>Your API keys</h1>
      <div class="who">
        <span>Signed in as <strong>{session.email}</strong></span>
        <button type="button" class="btn btn--sm" onClick={signOut}>Sign out</button>
      </div>
      <Message note={note} />
      {made && <NewKey value={made} example="/foods/categories" onSaved={() => setMade(null)} />}
      {!list ? (
        busy ? <p class="quiet" role="status">Loading your keys…</p> : <button type="button" class="btn" onClick={load}>Try again</button>
      ) : (
        <>
          <dl class="numbers">
            <div><dt>Requests today</dt><dd>{total(list.data, "today").toLocaleString("en")}</dd></div>
            <div><dt>Last 7 days</dt><dd>{total(list.data, "last_7_days").toLocaleString("en")}</dd></div>
            <div><dt>Keys in use</dt><dd>{own(list).length} <small>of {list.max_keys}</small></dd></div>
          </dl>
          {list.data.length > 0 && (
            <div class="keys">{list.data.map((k) => <KeyCard key={k.id} item={k} busiest={busiest} onRevoke={() => setRevoking(k)} />)}</div>
          )}
          <CreateKey list={list} busy={busy} onCreate={create} />
          <div class="card">
            <h2>Using your key</h2>
            <p class="quiet">Send it in the <code>Authorization</code> header of every request:</p>
            <pre class="code">{HEADER}</pre>
            <div class="actions"><CopyButton text={HEADER} label="Copy header" /></div>
            <p class="quiet">Keep your key private. Never put it in a public web page or app, and revoke it if anyone else sees it. Keys can read data and run calculations, but never change the registry.</p>
            <ul class="links">
              <li><a href="/docs/getting-started/">Quick start</a></li>
              <li><a href="/docs/authentication/">Rate limits</a></li>
              <li><a href="/docs/api-reference/">API reference</a></li>
            </ul>
          </div>
        </>
      )}
      {revoking && (
        <Dialog title={`${revoking.connected ? "Remove" : "Revoke"} "${revoking.label}"?`} confirm={revoking.connected ? "Remove app" : "Revoke key"} cancel="Keep it" danger onClose={() => setRevoking(null)} onConfirm={() => revoke(revoking)}>
          {revoking.connected ? "It stops working at once. You can connect it again from the app." : "Apps using this key stop working at once. This can't be undone."}
        </Dialog>
      )}
    </section>
  );
}
