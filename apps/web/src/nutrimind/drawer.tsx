import { useEffect, useRef, useState } from "preact/hooks";
import { ago } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { interests, newest, type Chat, type Kept } from "./kept";
import { TOPICS } from "./topics";

/** Saved chats, and what is remembered. */
export function Drawer({ of: k, onClose, onOpen, onNew, onDelete, onForget, onServer }: {
  of: Kept; onClose: () => void; onOpen: (id: string) => void; onNew: () => void; onDelete: (id: string) => void; onForget: () => void; onServer: (on: boolean) => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const [asking, setAsking] = useState<Chat | null>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  const chats = newest(k.chats.filter((c) => c.messages.length));
  const top = interests(k.memory, 5).map((t) => TOPICS[t]!);
  return (
    <>
      <dialog ref={box} class="nm-drawer" aria-label="Chats and memory" onClose={onClose} onClick={(e) => { if (e.target === box.current) box.current?.close(); }}>
        <div>
          <div class="nm-drawer__head"><h2>Your chats</h2><button type="button" class="btn btn--sm" onClick={() => box.current?.close()}>Close</button></div>
          <button type="button" class="btn btn--sm btn--primary" onClick={onNew}>Start a new chat</button>
          {chats.length ? <ul class="nm-chats">{chats.map((c) => (
            <li key={c.id}>
              <button type="button" aria-current={c.id === k.activeId ? "true" : undefined} onClick={() => onOpen(c.id)}><b>{c.branchOf && "⑂ "}{c.title || "New chat"}</b><small>{ago(new Date(c.updated).toISOString())}</small></button>
              <button type="button" aria-label={`Delete ${c.title || "New chat"}`} onClick={() => setAsking(c)}>✕</button>
            </li>))}</ul> : <p class="quiet">No saved chats yet.</p>}
          <section aria-label="What NutriMind remembers">
            <h2>What NutriMind remembers</h2>
            <p class="quiet">{top.length ? `You have been exploring: ${top.map(([name, icon]) => `${icon} ${name}`).join(", ")}.` : "Nothing yet. As you ask, it notices the topics you care about and suggests questions that fit."}</p>
            <label class="check"><input type="checkbox" checked={k.server} onChange={(e) => onServer(e.currentTarget.checked)} />Let it use my past questions to tailor answers</label>
            <button type="button" class="btn btn--sm" disabled={!top.length && !k.memory.recent.length} onClick={onForget}>Forget my interests</button>
            <p class="quiet">Chats stay in this browser. With the box ticked, a short note of each question is kept by Chakudya under a random id, with no name or account. Forgetting starts a new id.</p>
          </section>
        </div>
      </dialog>
      {asking && <Dialog title="Delete this chat?" confirm="Delete" danger onClose={() => setAsking(null)} onConfirm={() => { onDelete(asking.id); setAsking(null); }}>{asking.title || "New chat"}. This can't be undone.</Dialog>}
    </>
  );
}
