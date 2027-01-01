import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { apiBase, ApiError, call, type Session } from "../lib/api";
import { CopyButton, DOCS, Message, type Note } from "../ui/layout";

interface Key {
  id: number; label: string; key_prefix: string | null; created_at: string; last_used_at: string | null;
  usage: { today: number; last_7_days: number };
}
interface KeyList { email: string; max_keys: number; data: Key[] }

const HEADER = "Authorization: Bearer YOUR_API_KEY";
const day = (at: string) => new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Africa/Blantyre" });
const count = (n: number, word: string) => `${n.toLocaleString("en")} ${word}${n === 1 ? "" : "s"}`;
const total = (keys: Key[], of: keyof Key["usage"]) => keys.reduce((sum, k) => sum + k.usage[of], 0);

function KeyCard({ item, busiest, onRevoke }: { item: Key; busiest: number; onRevoke: () => void }) {
  const week = item.usage.last_7_days;
  return (
    <article class="card key">
      <div class="key__head">
        <div>
          <h3>{item.label}</h3>
          <code>{item.key_prefix ?? "cnr_"}…</code>
        </div>
        <button type="button" class="btn btn--sm btn--danger" aria-label={`Revoke ${item.label}`} onClick={onRevoke}>Revoke</button>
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

function NewKey({ value, onSaved }: { value: string; onSaved: () => void }) {
  const [base, setBase] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { apiBase().then(setBase, () => undefined); box.current?.focus(); }, []);
  return (
    <div class="reveal" ref={box} tabIndex={-1} role="group" aria-label="Your new key">
      <strong>Copy your new key now. It won't be shown again.</strong>
      <code class="reveal__key">{value}</code>
      <div class="actions">
        <CopyButton text={value} label="Copy key" primary />
        <button type="button" class="btn btn--sm" onClick={onSaved}>I've saved it</button>
      </div>
      {base && <pre class="code">{`curl -H "Authorization: Bearer ${value}" \\\n  ${base}/foods/categories`}</pre>}
    </div>
  );
}

function RevokeDialog({ item, onClose, onConfirm }: { item: Key; onClose: () => void; onConfirm: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return (
    <dialog ref={dialog} class="dialog" aria-labelledby="revoke-title" onClose={onClose}>
      <h2 id="revoke-title">Revoke "{item.label}"?</h2>
      <p class="quiet">Apps using this key stop working at once. This can't be undone.</p>
      <div class="actions">
        <button type="button" class="btn" onClick={() => dialog.current?.close()}>Keep it</button>
        <button type="button" class="btn btn--danger" onClick={onConfirm}>Revoke key</button>
      </div>
    </dialog>
  );
}

function CreateKey({ list, busy, onCreate }: { list: KeyList; busy: boolean; onCreate: (label: string) => Promise<boolean> }) {
  const [label, setLabel] = useState("");
  const left = list.max_keys - list.data.length;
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
      setNote({ kind: "ok", text: `"${item.label}" is revoked.` });
      await load();
    }
  }

  async function signOut() {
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
      {made && <NewKey value={made} onSaved={() => setMade(null)} />}
      {!list ? (
        busy ? <p class="quiet" role="status">Loading your keys…</p> : <button type="button" class="btn" onClick={load}>Try again</button>
      ) : (
        <>
          <dl class="numbers">
            <div><dt>Requests today</dt><dd>{total(list.data, "today").toLocaleString("en")}</dd></div>
            <div><dt>Last 7 days</dt><dd>{total(list.data, "last_7_days").toLocaleString("en")}</dd></div>
            <div><dt>Keys in use</dt><dd>{list.data.length} <small>of {list.max_keys}</small></dd></div>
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
              <li><a href={`${DOCS}/docs/getting-started/`}>Quick start</a></li>
              <li><a href={`${DOCS}/docs/authentication/`}>Rate limits</a></li>
              <li><a href={`${DOCS}/docs/api-reference/`}>API reference</a></li>
            </ul>
          </div>
        </>
      )}
      {revoking && <RevokeDialog item={revoking} onClose={() => setRevoking(null)} onConfirm={() => revoke(revoking)} />}
    </section>
  );
}
