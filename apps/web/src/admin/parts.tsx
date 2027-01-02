import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { clock, number, weekday } from "../lib/show";
import { Message } from "../ui/layout";
import type { Loaded } from "./data";

/** A page's title and refresh button, its trouble if any, and its content once loaded. */
export function Page<T>({ title, from, choose, children }: { title: string; from: Loaded<T>; choose?: ComponentChildren; children: (data: T) => ComponentChildren }) {
  return (
    <section>
      <div class="page-head">
        <h1>{title}</h1>
        <button type="button" class="btn btn--sm" disabled={from.busy} onClick={from.reload}>{from.busy ? "Loading…" : "Refresh"}</button>
      </div>
      {choose}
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

/** Requests per day. With many days only some are labelled, and the table below has every one. */
export function Trend({ days }: { days: { day: string; count: number }[] }) {
  const most = Math.max(1, ...days.map((d) => d.count));
  const few = days.length <= 7;
  return (
    <ul class={`trend ${few ? "" : "trend--many"}`}>
      {days.map((d, i) => {
        const [name, date] = weekday(d.day);
        const named = few || (days.length - 1 - i) % 5 === 0;
        return (
          <li key={d.day} title={`${name} ${date}: ${number(d.count)}`}>
            {few ? <b>{number(d.count)}</b> : <span class="hidden">{number(d.count)}</span>}
            <i style={{ height: `${Math.max(2, Math.round((d.count / most) * 110))}px` }} />
            <span class={named ? "" : "blank"}>{few && <>{name}<br /></>}{date}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** A list that grows by `step` each time "Show more" is pressed. */
export function Long<T>({ items, step = 10, none, children }: { items: T[]; step?: number; none: string; children: (item: T, i: number) => ComponentChildren }) {
  const [shown, setShown] = useState(step);
  if (!items.length) return <p class="quiet">{none}</p>;
  return (
    <div class="list">
      {items.slice(0, shown).map(children)}
      {items.length > shown && <button type="button" class="btn" onClick={() => setShown(shown + step)}>Show more</button>}
    </div>
  );
}

export type Mood = "good" | "fair" | "bad";

/** One thing in a list: a title, a marked figure beside it, an optional bar, a line of detail, and
 * whatever more there is. */
export function Entry({ title, code = false, mark, mood, bar, more, children }: { title: ComponentChildren; code?: boolean; mark: ComponentChildren; mood?: Mood; bar?: number; more?: ComponentChildren; children: ComponentChildren }) {
  return (
    <article class="entry">
      <div class="entry__head">
        <h3>{code ? <code>{title}</code> : title}</h3>
        <span class={`pill ${mood ? `pill--${mood}` : ""}`}>{mark}</span>
      </div>
      {bar !== undefined && <div class={`bar ${mood ? `bar--${mood}` : ""}`} aria-hidden="true"><span style={{ width: `${Math.min(100, Math.max(1, bar))}%` }} /></div>}
      <p class="quiet">{children}</p>
      {more}
    </article>
  );
}

/** Said when the server is not keeping these figures, or cannot read them. */
export function Storage({ of }: { of: { available: boolean; storage_enabled: boolean; truncated?: boolean; note?: string } }) {
  const says = !of.available ? of.note ?? "These figures cannot be read." : !of.storage_enabled ? "Recording is switched off on the server (REQUEST_LOG_STORE)."
    : of.truncated ? "It has been very busy, so only the newest records are counted." : "";
  return says ? <p class="warn">{says}</p> : null;
}

/** A part of a page with its own loading and its own trouble. */
export function Part<T>({ from, children }: { from: Loaded<T>; children: (data: T) => ComponentChildren }) {
  return (
    <>
      <Message note={from.problem ? { kind: "err", text: from.problem } : null} />
      {from.data ? children(from.data) : from.busy && <p class="quiet">Loading…</p>}
    </>
  );
}

export function Select<T extends string>({ label, options, value, onPick }: { label: string; options: [T, string][]; value: T; onPick: (v: T) => void }) {
  const id = `pick-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div class="field">
      <label for={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onPick(e.currentTarget.value as T)}>
        {options.map(([v, name]) => <option key={v} value={v}>{name}</option>)}
      </select>
    </div>
  );
}
