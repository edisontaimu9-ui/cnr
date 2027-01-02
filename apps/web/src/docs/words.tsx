import type { ComponentChildren } from "preact";

/** Text from the OpenAPI file: `code`, **bold** and paragraphs. */
const inline = (text: string): ComponentChildren => text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((part, i) =>
  i % 2 === 0 ? part : part.startsWith("`") ? <code key={i}>{part.slice(1, -1)}</code> : <strong key={i}>{part.slice(2, -2)}</strong>);

export const Text = ({ of }: { of: string }) => <>{of.split(/\n{2,}/).map((p) => p.trim()).filter(Boolean).map((p, i) => <p key={i}>{inline(p)}</p>)}</>;
export const Line = ({ of }: { of: string }) => <>{inline(of)}</>;

export const Json = ({ of }: { of: unknown }) => <pre class="code" tabIndex={0}>{typeof of === "string" ? of : JSON.stringify(of, null, 2)}</pre>;
export const Method = ({ of }: { of: string }) => <b class={`method method--${of.toLowerCase()}`}>{of}</b>;

export function Table({ head, rows }: { head: string[]; rows: ComponentChildren[][] }) {
  return <div class="scroll" tabIndex={0}><table class="table--words"><thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => (j ? <td key={j}>{c}</td> : <th key={j} scope="row">{c}</th>))}</tr>)}</tbody></table></div>;
}
