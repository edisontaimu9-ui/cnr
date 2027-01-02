import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { when } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { problemOf, type Ask } from "./data";
import { COLUMNS, labelOf, type Food } from "./food-fields";
import { Entry, type Mood } from "./parts";

type Values = Record<string, string | number | null>;
interface Change { id: number; at: string; food_id: number; food_name: string | null; action: "added" | "changed" | "deleted"; actor: string; before: Values | null; after: Values | null; undoes: number | null; can_undo: boolean }
const MOOD: Record<Change["action"], Mood> = { added: "good", changed: "fair", deleted: "bad" };
const PAGE = 20;
const nameOf = (c: Change) => c.food_name ?? `Food ${c.food_id}`;
const shown = (v: string | number | null | undefined) => (v === null || v === undefined ? "not known" : String(v));
const inOrder = (names: string[]) => names.sort((a, b) => COLUMNS.indexOf(a) - COLUMNS.indexOf(b));

/** Who changed what, with a button to put the old values back. Of one food, or of all. */
export function FoodHistory({ ask, food, unsaved = false, onUndone }: { ask: Ask; food?: Food; unsaved?: boolean; onUndone?: (says: string) => void }) {
  const [found, setFound] = useState<{ changes: Change[]; more: boolean } | null>(null);
  const [busy, setBusy] = useState(true);
  const [note, setNote] = useState<Note | null>(null);
  const [asking, setAsking] = useState<Change | null>(null);
  const latest = useRef(0);
  const id = food?.id;

  const load = useCallback(async (from: Change[]) => {
    const mine = ++latest.current;
    setBusy(true);
    try {
      const said = (await ask<{ data: { changes: Change[]; has_more: boolean } }>("GET", `/admin/food-changes?limit=${PAGE}&offset=${from.length}${id === undefined ? "" : `&food=${id}`}`)).data;
      if (mine !== latest.current) return;
      setFound({ changes: [...from, ...said.changes.filter((c) => !from.some((f) => f.id === c.id))], more: said.has_more });
    } catch (error) { if (mine === latest.current) setNote({ kind: "err", text: problemOf(error) }); }
    if (mine === latest.current) setBusy(false);
  }, [ask, id]);
  useEffect(() => { void load([]); return () => { latest.current++; }; }, [load]);

  async function undo(change: Change) {
    setAsking(null);
    setBusy(true);
    setNote(null);
    try {
      await ask("POST", `/admin/food-changes/${change.id}/undo`);
      const says = change.action === "deleted" ? `"${nameOf(change)}" is back.` : `The old values of "${nameOf(change)}" are back.`;
      if (onUndone) return onUndone(says);
      setNote({ kind: "ok", text: says });
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    await load([]);
  }
  return (
    <div class="list">
      <Message note={note} />
      {!found ? busy && <p class="quiet">Loading…</p> : !found.changes.length && <p class="quiet">No changes have been recorded yet.</p>}
      {found?.changes.map((c) => (
        <Entry key={c.id} title={nameOf(c)} mark={c.undoes ? "put back" : c.action} mood={c.undoes ? "good" : MOOD[c.action]}
          more={(c.action === "changed" || c.can_undo) && (
            <>
              {c.action === "changed" && <ul class="changes">{inOrder(Object.keys(c.after!)).map((k) => <li key={k}>{labelOf(k)}: <span class="was">{shown(c.before![k])}</span> → <strong>{shown(c.after![k])}</strong></li>)}</ul>}
              {c.can_undo && <div><button type="button" class="btn btn--sm" disabled={busy || unsaved} onClick={() => setAsking(c)}>{c.action === "deleted" ? "Bring it back" : "Put the old values back"}</button></div>}
            </>
          )}>
          {when(c.at)} · by {c.actor}
        </Entry>
      ))}
      {found?.changes.some((c) => c.can_undo) && unsaved && <p class="quiet">Save what you typed, or leave it, before putting old values back.</p>}
      {found?.more && <button type="button" class="btn" disabled={busy} onClick={() => void load(found.changes)}>Show more</button>}
      {asking && (
        <Dialog title={asking.action === "deleted" ? `Bring back "${nameOf(asking)}"?` : "Put the old values back?"} confirm={asking.action === "deleted" ? "Bring it back" : "Put back"} onClose={() => setAsking(null)} onConfirm={() => void undo(asking)}>
          {asking.action === "deleted" ? "It will have all the values it had, and can be found again at once."
            : <>In "{nameOf(asking)}", this puts back: {inOrder(Object.keys(asking.before!)).map((k) => `${labelOf(k)}: ${shown(asking.before![k])}`).join("; ")}. Its other values stay.</>}
        </Dialog>
      )}
    </div>
  );
}
