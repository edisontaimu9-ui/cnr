import type { ComponentChildren } from "preact";
import { clock, number } from "../lib/show";
import { Message } from "../ui/layout";
import type { Loaded } from "./data";

/** A page's title and refresh button, its trouble if any, and its content once loaded. */
export function Page<T>({ title, from, children }: { title: string; from: Loaded<T>; children: (data: T) => ComponentChildren }) {
  return (
    <section>
      <div class="page-head">
        <h1>{title}</h1>
        <button type="button" class="btn btn--sm" disabled={from.busy} onClick={from.reload}>{from.busy ? "Loading…" : "Refresh"}</button>
      </div>
      <Message note={from.problem ? { kind: "err", text: from.at ? `${from.problem.replace(/\.$/, "")}. These figures are from ${clock(from.at)}.` : from.problem } : null} />
      {from.data && children(from.data)}
    </section>
  );
}

export function Tile({ label, value, href, act = false }: { label: string; value: number | null | undefined; href?: string; act?: boolean }) {
  const inside = <><b>{number(value)}</b><span>{label}</span></>;
  const look = `tile ${act && value ? "tile--act" : ""}`;
  return href ? <a class={look} href={href}>{inside}</a> : <div class={look}>{inside}</div>;
}

export function Chips<T extends string>({ label, options, value, onPick }: { label: string; options: [T, string][]; value: T; onPick: (v: T) => void }) {
  return (
    <div class="chips" role="group" aria-label={label}>
      {options.map(([id, name]) => <button key={id} type="button" aria-pressed={id === value} onClick={() => onPick(id)}>{name}</button>)}
    </div>
  );
}
