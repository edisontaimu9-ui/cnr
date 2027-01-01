import { useEffect, useRef, useState } from "preact/hooks";
import { apiBase } from "../lib/api";
import { CopyButton } from "./layout";

/** A key just made. It is only ever held in the page, never stored. */
export function NewKey({ value, example, onSaved }: { value: string; example?: string; onSaved: () => void }) {
  const [base, setBase] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { apiBase().then(setBase, () => undefined); box.current?.focus(); }, []);
  return (
    <div class="reveal" ref={box} tabIndex={-1} role="group" aria-label="The new key">
      <strong>Copy the new key now. It won't be shown again.</strong>
      <code class="reveal__key">{value}</code>
      <div class="actions">
        <CopyButton text={value} label="Copy key" primary />
        <button type="button" class="btn btn--sm" onClick={onSaved}>I've saved it</button>
      </div>
      {example && base && <pre class="code">{`curl -H "Authorization: Bearer ${value}" \\\n  ${base}${example}`}</pre>}
    </div>
  );
}
