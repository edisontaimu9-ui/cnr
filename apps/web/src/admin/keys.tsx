import { useState } from "preact/hooks";
import { ago, number, weekday } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { NewKey } from "../ui/new-key";
import { overviewOf, problemOf, useLoaded, type Ask, type Overview } from "./data";
import { Chips, Page, Tile } from "./parts";

interface Key { id: number; label: string; role: string | null; key_prefix: string | null; owner_email: string | null; last_used_at: string | null; revoked_at: string | null }
type Role = "reviewer" | "admin";
type Filter = "active" | "revoked" | "all";
const DAY = 86_400_000;

function Trend({ days }: { days: Overview["api_keys"]["usage_daily"] }) {
  const most = Math.max(1, ...days.map((d) => d.count));
  return (
    <ul class="trend">
      {days.map((d) => (
        <li key={d.day}>
          <b>{number(d.count)}</b>
          <i style={{ height: `${Math.max(2, Math.round((d.count / most) * 110))}px` }} />
          <span>{weekday(d.day)[0]}<br />{weekday(d.day)[1]}</span>
        </li>
      ))}
    </ul>
  );
}

function PerKey({ usage }: { usage: Overview["api_keys"] }) {
  return (
    <div class="scroll" tabIndex={0} role="region" aria-label="Requests per key and day">
      <table>
        <thead><tr><th scope="col">Key</th><th scope="col">7 days</th>{usage.usage_daily.map((d) => <th scope="col" key={d.day}>{weekday(d.day).join(" ")}</th>)}</tr></thead>
        <tbody>
          {usage.top.map((k) => (
            <tr key={k.id}>
              <th scope="row">{k.label} <span class="pill">{k.role}</span></th>
              <td><b>{number(k.last_7_days)}</b></td>
              {k.daily.map((n, i) => <td key={i}>{n ? number(n) : "·"}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CreateKey({ ask, onMade }: { ask: Ask; onMade: () => void }) {
  const [label, setLabel] = useState("");
  const [role, setRole] = useState<Role>("reviewer");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const [made, setMade] = useState<string | null>(null);

  async function create() {
    setAsking(false);
    setBusy(true);
    setNote(null);
    try {
      setMade((await ask<{ key: string }>("POST", "/admin/keys", { body: { label, role } })).key);
      setLabel("");
      setRole("reviewer");
      onMade();
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }

  return (
    <div class="card">
      <h2>Create a key</h2>
      <p class="quiet">Reviewer keys can only review packaged foods. Admin keys can change the registry. Developers make their own keys on the account page.</p>
      {made && <NewKey value={made} onSaved={() => setMade(null)} />}
      <Message note={note} />
      <form class="form form--inline" onSubmit={(e) => { e.preventDefault(); if (role === "admin") setAsking(true); else void create(); }}>
        <div class="field">
          <label for="label">Name</label>
          <input id="label" type="text" required maxLength={80} placeholder="e.g. Grace, reviewer" value={label} onInput={(e) => setLabel(e.currentTarget.value)} />
        </div>
        <div class="field">
          <label for="role">What it may do</label>
          <select id="role" value={role} onChange={(e) => setRole(e.currentTarget.value as Role)}>
            <option value="reviewer">Review foods</option>
            <option value="admin">Everything (admin)</option>
          </select>
        </div>
        <button class="btn btn--primary" type="submit" disabled={busy}>Create key</button>
      </form>
      {asking && (
        <Dialog title="Create an admin key?" confirm="Create admin key" danger onClose={() => setAsking(false)} onConfirm={create}>
          Whoever has "{label}" can read and change everything in the registry. Only for people you trust completely.
        </Dialog>
      )}
    </div>
  );
}

function KeyRow({ item, usage, onRevoke }: { item: Key; usage?: { today: number; last_7_days: number }; onRevoke: () => void }) {
  return (
    <article class={`card key ${item.revoked_at ? "revoked" : ""}`}>
      <div class="key__head">
        <div>
          <h3>{item.label} <span class="pill">{item.role ?? "admin"}</span></h3>
          <p class="quiet">#{item.id}{item.owner_email && ` · ${item.owner_email}`}{item.key_prefix && <> · <code>{item.key_prefix}…</code></>}</p>
          <p class="quiet">{item.revoked_at ? `Revoked ${ago(item.revoked_at)}`
            : `${usage ? `Today ${number(usage.today)} · 7 days ${number(usage.last_7_days)} · ` : ""}Last used ${ago(item.last_used_at)}`}</p>
        </div>
        {!item.revoked_at && <button type="button" class="btn btn--sm btn--danger" aria-label={`Revoke ${item.label}`} onClick={onRevoke}>Revoke</button>}
      </div>
    </article>
  );
}

export function KeysPage({ ask }: { ask: Ask }) {
  const from = useLoaded<[Overview, Key[]]>(() => Promise.all([overviewOf(ask), ask<{ data: Key[] }>("GET", "/admin/keys").then((r) => r.data)]));
  const [filter, setFilter] = useState<Filter>("active");
  const [revoking, setRevoking] = useState<Key | null>(null);
  const [note, setNote] = useState<Note | null>(null);

  async function revoke(item: Key) {
    setRevoking(null);
    try {
      await ask("DELETE", `/admin/keys/${item.id}`);
      setNote({ kind: "ok", text: `"${item.label}" is revoked.` });
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await from.reload();
  }

  return (
    <Page title="API keys" from={from}>
      {([o, keys]) => {
        const shown = keys.filter((k) => filter === "all" || Boolean(k.revoked_at) === (filter === "revoked"));
        return (
          <>
            <div class="tiles">
              <Tile label="Active keys" value={o.api_keys.active} />
              {Object.entries(o.api_keys.by_role).map(([role, n]) => <Tile key={role} label={`Active ${role} keys`} value={n} />)}
              <Tile label="Requests today" value={o.api_keys.usage_today} />
              <Tile label="Last 7 days" value={o.api_keys.usage_last_7_days} />
            </div>
            <h2>Requests, last 7 days</h2>
            <div class="card">
              <Trend days={o.api_keys.usage_daily} />
              {o.api_keys.top.length > 0 && <PerKey usage={o.api_keys} />}
              <p class="quiet">By Malawi day, for active keys. Counts are approximate{o.api_keys.active > o.api_keys.top.length ? `, and only the ${o.api_keys.top.length} busiest keys are listed` : ""}.</p>
            </div>
            <CreateKey ask={ask} onMade={from.reload} />
            <h2>All keys</h2>
            <Chips label="Which keys" options={[["active", "Active"], ["revoked", "Revoked"], ["all", "All"]]} value={filter} onPick={setFilter} />
            <Message note={note} />
            <div class="list">
              {shown.map((k) => <KeyRow key={k.id} item={k} usage={o.api_keys.top.find((u) => u.id === k.id)} onRevoke={() => setRevoking(k)} />)}
              {!shown.length && <p class="quiet">No keys here.</p>}
              {keys.length >= 200 && <p class="quiet">Only the 200 newest keys are listed.</p>}
            </div>
            {revoking && (
              <Dialog title={`Revoke "${revoking.label}"?`} confirm="Revoke key" cancel="Keep it" danger onClose={() => setRevoking(null)} onConfirm={() => revoke(revoking)}>
                <p>Anything using this key stops working at once. This can't be undone.</p>
                {revoking.last_used_at && Date.now() - new Date(revoking.last_used_at).getTime() < DAY && <p class="warn">It was used in the last 24 hours.</p>}
              </Dialog>
            )}
          </>
        );
      }}
    </Page>
  );
}
