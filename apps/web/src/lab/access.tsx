import { useState } from "preact/hooks";
import { problemOf, useLoaded } from "../admin/data";
import { Page } from "../admin/parts";
import { ago, day } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { NewKey } from "../ui/new-key";
import { words, type View } from "./lab";

interface Key { id: number; name: string; role: string; prefix: string; created_by: string | null; created_at: string; last_used_at: string | null; revoked_at: string | null }
const ROLES: Record<string, string> = {
  viewer: "Reads everything except dataset rows",
  data_scientist: "Also uploads data, trains models and registers them",
  clinical_reviewer: "Approves or rejects models, and reads the audit log",
  registry_owner: "Approves or rejects food-name matchers only",
  service: "For the registry itself: predictions only",
  admin: "Everything, including keys and deployment",
};

export function AccessPage({ ask }: View) {
  const from = useLoaded(() => ask<Key[]>("GET", "/v1/admin/keys"));
  const [name, setName] = useState("");
  const [role, setRole] = useState("viewer");
  const [made, setMade] = useState<string | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [revoking, setRevoking] = useState<Key | null>(null);

  async function create(event: Event) {
    event.preventDefault();
    setNote(null);
    try {
      setMade((await ask<{ key: string }>("POST", "/v1/admin/keys", { body: { name: name.trim(), role } })).key);
      setName("");
      setRole("viewer");
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await from.reload();
  }
  async function revoke(key: Key) {
    setRevoking(null);
    try {
      await ask("DELETE", `/v1/admin/keys/${key.id}`);
      setNote({ kind: "ok", text: `"${key.name}" is revoked.` });
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await from.reload();
  }

  return (
    <Page title="Access" from={from}>
      {(keys) => (
        <>
          <p class="lead">One key for each person or service, so the audit log says who did what. Revoke a key as soon as it is not needed.</p>
          <form class="card form" onSubmit={create}>
            <h2>Create a key</h2>
            {made && <NewKey value={made} onSaved={() => setMade(null)} />}
            <div class="form form--inline">
              <div class="field"><label for="name">Name</label><input id="name" type="text" required minLength={2} maxLength={120} placeholder="e.g. Grace, reviewer" value={name} onInput={(e) => setName(e.currentTarget.value)} /></div>
              <div class="field"><label for="role">Role</label><select id="role" value={role} onChange={(e) => setRole(e.currentTarget.value)}>{Object.keys(ROLES).map((r) => <option key={r} value={r}>{words(r)}</option>)}</select></div>
              <button class="btn btn--primary" type="submit">Create key</button>
            </div>
            <p class="quiet">{ROLES[role]}.</p>
          </form>
          <Message note={note} />
          <div class="list">
            {keys.map((k) => (
              <article key={k.id} class={`card key ${k.revoked_at ? "revoked" : ""}`}>
                <div class="key__head">
                  <div>
                    <h3>{k.name} <span class="pill">{words(k.role)}</span></h3>
                    <p class="quiet"><code>{k.prefix}…</code> · made {day(k.created_at)}{k.created_by && ` by ${k.created_by}`} · {k.revoked_at ? `revoked ${ago(k.revoked_at)}` : `last used ${ago(k.last_used_at)}`}</p>
                  </div>
                  {!k.revoked_at && <button type="button" class="btn btn--sm btn--danger" aria-label={`Revoke ${k.name}`} onClick={() => setRevoking(k)}>Revoke</button>}
                </div>
              </article>
            ))}
          </div>
          {revoking && (
            <Dialog title={`Revoke "${revoking.name}"?`} confirm="Revoke key" cancel="Keep it" danger onClose={() => setRevoking(null)} onConfirm={() => revoke(revoking)}>
              Whoever uses this key is locked out at once. This can't be undone.
            </Dialog>
          )}
        </>
      )}
    </Page>
  );
}
