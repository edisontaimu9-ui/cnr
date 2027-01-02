import { useState } from "preact/hooks";
import { apiBase } from "../lib/api";
import { thisTab } from "../lib/store";
import { Message } from "../ui/layout";

interface Input { name: string; where: "path" | "query"; required: boolean; sample: string }
/** `open` needs no key. `free` works without one from this page, through the website. */
export interface Trial { method: string; path: string; inputs: Input[]; body?: unknown; open: boolean; free: boolean }
interface Result { status: number; ms: number; text: string }

const KEY = "chakudya:try-key";
const LONGEST = 20_000;

/** The JSON set out to be read, or the text as it came. */
const readable = (text: string) => { try { return JSON.stringify(JSON.parse(text), null, 2); } catch { return text; } };

export function Try({ method, path, inputs, body, open, free }: Trial) {
  const [key, setKey] = useState(thisTab.get(KEY) ?? "");
  const [given, setGiven] = useState<Record<string, string>>(Object.fromEntries(inputs.map((i) => [i.name, i.sample])));
  const [text, setText] = useState(body === undefined ? "" : JSON.stringify(body, null, 2));
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [result, setResult] = useState<Result | null>(null);

  async function send(event: Event) {
    event.preventDefault();
    const mine = key.trim();
    setProblem("");
    setResult(null);
    if (body !== undefined) try { JSON.parse(text); } catch (e) { return setProblem(`The body is not valid JSON: ${(e as Error).message}`); }
    if (!open && !mine && !free) return setProblem("This route needs an API key.");
    const query = new URLSearchParams(inputs.filter((i) => i.where === "query" && given[i.name]).map((i) => [i.name, given[i.name]!]));
    const to = path.replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(given[name] ?? ""));
    setBusy(true);
    const started = performance.now();
    try {
      const reply = await fetch(`${await apiBase()}${!open && !mine ? "/p" : ""}${to}${query.size ? `?${query}` : ""}`, {
        method, signal: AbortSignal.timeout(90_000), body: body === undefined ? undefined : text,
        headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(mine && !open && { Authorization: `Bearer ${mine}` }) },
      });
      setResult({ status: reply.status, text: await reply.text(), ms: Math.round(performance.now() - started) });
    } catch { setProblem("Couldn't reach the API. Check your connection and try again."); }
    setBusy(false);
  }
  return (
    <form class="card form" aria-label="Try it" onSubmit={(e) => void send(e)}>
      {!open && (
        <div class="field">
          <label for="try-key">API key{free && ", if you have one"}</label>
          <input id="try-key" type="text" autocomplete="off" autocapitalize="off" spellcheck={false} value={key} onInput={(e) => { setKey(e.currentTarget.value); thisTab.set(KEY, e.currentTarget.value.trim() || null); }} />
          <p class="field__hint">{free ? "This one also works without a key from here. " : <><a href="/account/">Make a free key</a>. </>}It is kept until you close this tab.</p>
        </div>
      )}
      {inputs.length > 0 && <div class="grid">{inputs.map((i) => <div key={i.name} class="field"><label for={`try-${i.name}`}>{i.name}{i.required && " (required)"}</label><input id={`try-${i.name}`} type="text" autocomplete="off" required={i.required} value={given[i.name]} onInput={(e) => setGiven({ ...given, [i.name]: e.currentTarget.value })} /></div>)}</div>}
      {body !== undefined && <div class="field"><label for="try-body">Body</label><textarea id="try-body" class="mono" rows={Math.min(16, text.split("\n").length + 1)} spellcheck={false} value={text} onInput={(e) => setText(e.currentTarget.value)} /></div>}
      <Message note={problem ? { kind: "err", text: problem } : null} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Waiting for the answer…" : "Send"}</button></div>
      <div aria-live="polite">{result && <><p class="pills"><span class={`pill pill--${result.status < 400 ? "good" : "bad"}`}>{result.status}</span><span class="pill">{result.ms} ms</span></p><pre class="code code--tall" tabIndex={0} aria-label="The answer">{readable(result.text).slice(0, LONGEST)}{result.text.length > LONGEST && "\n… and more"}</pre></>}</div>
    </form>
  );
}
