import { useEffect, useState } from "preact/hooks";
import { DOCS } from "../ui/layout";
import { LONGEST } from "./ask";
import { Again, Branch, Edit, Thumb } from "./icons";
import type { Message } from "./kept";
import { Words } from "./words";

export { DOCS };
const REASONS: [string, string][] = [["inaccurate", "Inaccurate"], ["incomplete", "Missing info"], ["unclear", "Unclear"], ["other", "Other"]];
const Face = () => <img class="nm-face" src="/images/nutrimind-mark-96.png" width="28" height="28" alt="" />;

/** Enter sends, except on a phone, where it starts a new line. */
export const sends = (e: KeyboardEvent) => e.key === "Enter" && !e.shiftKey && !matchMedia("(pointer: coarse)").matches;

/** Grows with what is typed in it, up to a limit. */
export function fit(box: HTMLTextAreaElement | null, most = 160) {
  if (!box) return;
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, most)}px`;
}

export const Thinking = () => <div class="nm-bot" role="status" aria-label="NutriMind is thinking"><Face /><div class="nm-bubble nm-dots"><i /><i /><i /></div></div>;

/** Shows the answer a few words at a time. The API sends it whole. */
function Reveal({ text, onDone }: { text: string; onDone: () => void }) {
  const [shown, setShown] = useState(0);
  const parts = text.split(/(\s+)/);
  useEffect(() => {
    const step = Math.max(2, Math.ceil(parts.length / 240));
    const timer = setInterval(() => setShown((n) => n + step), 28);
    return () => clearInterval(timer);
  }, [text]);
  useEffect(() => {
    if (shown >= parts.length) onDone();
    else if (innerHeight + scrollY >= document.documentElement.scrollHeight - 180) scrollTo(0, document.documentElement.scrollHeight);
  }, [shown]);
  const now = parts.slice(0, shown).join("");
  return <Words text={(now.match(/\*\*/g)?.length ?? 0) % 2 ? `${now}**` : now} />;
}

/** Good or bad, and why if bad. Pressing the same one again takes it back. */
function Rate({ of: m, onRate }: { of: Message; onRate: (fb?: "up" | "down", why?: string) => void }) {
  return (
    <div class="nm-rate" role="group" aria-label="Rate this answer">
      <button type="button" class="nm-act" aria-label="Good answer" aria-pressed={m.fb === "up"} onClick={() => onRate(m.fb === "up" ? undefined : "up")}><Thumb /></button>
      <button type="button" class="nm-act" aria-label="Bad answer" aria-pressed={m.fb === "down"} onClick={() => onRate(m.fb === "down" ? undefined : "down")}><Thumb down /></button>
      {m.fb === "down" && <div class="nm-why"><span>What went wrong?</span>{REASONS.map(([id, name]) => <button key={id} type="button" aria-pressed={m.fbReason === id} onClick={() => onRate("down", id)}>{name}</button>)}</div>}
    </div>
  );
}

function Copy({ text }: { text: string }) {
  const [says, setSays] = useState("Copy");
  return <button type="button" class="nm-act" onClick={() => void navigator.clipboard.writeText(text).then(() => setSays("Copied"), () => setSays("Press and hold to copy")).then(() => setTimeout(() => setSays("Copy"), 2000))}><span aria-live="polite">{says}</span></button>;
}

export function Answer({ of: m, last, busy, revealing, onShown, onRetry, onBranch, onRate }: {
  of: Message; last: boolean; busy: boolean; revealing: boolean; onShown: () => void; onRetry: () => void; onBranch: () => void; onRate: (fb?: "up" | "down", why?: string) => void;
}) {
  if (m.error) return <div class="nm-bot"><Face /><div class="nm-bubble nm-bubble--err" role="alert"><p>{m.text}</p>{last && <button type="button" class="btn btn--sm" disabled={busy} onClick={onRetry}>Try again</button>}</div></div>;
  return (
    <div class="nm-bot">
      <Face />
      <div class="nm-bubble">
        {revealing ? <Reveal text={m.text} onDone={onShown} /> : (
          <>
            <Words text={m.text} />
            <div class="nm-tools">
              {m.sources && m.sources.length > 0 && <details><summary>Sources ({m.sources.length})</summary><ol>{m.sources.map((s) => <li key={s.title + s.source}>{[s.title, s.source].filter(Boolean).join(" · ")}</li>)}</ol></details>}
              <Copy text={m.text} />
              {m.fid && <Rate of={m} onRate={onRate} />}
              {!busy && last && <button type="button" class="nm-act" onClick={onRetry}><Again />Retry</button>}
              {!busy && <button type="button" class="nm-act" title="Continue from here in a new chat" onClick={onBranch}><Branch />Branch</button>}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export function Question({ of: m, busy, onSend }: { of: Message; busy: boolean; onSend: (text: string, branch: boolean) => void }) {
  const [text, setText] = useState<string | null>(null);
  if (text === null) return <div class="nm-me"><p class="nm-said">{m.text}</p>{!busy && <button type="button" class="nm-act" onClick={() => setText(m.text)}><Edit />Edit</button>}</div>;
  const go = (branch: boolean) => { if (text.trim()) { setText(null); onSend(text, branch); } };
  return (
    <form class="nm-me nm-edit" aria-label="Edit your question" onSubmit={(e) => { e.preventDefault(); go(false); }}>
      <textarea aria-label="Your question, changed" rows={2} maxLength={LONGEST} value={text} ref={(box) => { if (box && document.activeElement !== box) { box.focus(); fit(box); } }}
        onInput={(e) => { setText(e.currentTarget.value); fit(e.currentTarget); }} onKeyDown={(e) => { if (sends(e)) { e.preventDefault(); go(false); } else if (e.key === "Escape") setText(null); }} />
      <div class="actions">
        <button type="button" class="btn btn--sm" onClick={() => setText(null)}>Cancel</button>
        <button type="button" class="btn btn--sm" onClick={() => go(true)}>Send as new branch</button>
        <button type="submit" class="btn btn--sm btn--primary">Save and send</button>
      </div>
    </form>
  );
}
