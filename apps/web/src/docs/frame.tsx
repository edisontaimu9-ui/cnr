import type { ComponentChildren } from "preact";
import { Live } from "../site/frame";
import { samples, type Ask } from "./samples";

export interface Entry { path: string; title: string; says: string }
export interface Places { guides: Entry[]; lists: Entry[] }

const Menu = ({ of, here }: { of: Places; here: string }) => (
  <>
    <h2>Guides</h2>
    {of.guides.map((g) => <a key={g.path} href={g.path} aria-current={here === g.path ? "page" : undefined}>{g.title}</a>)}
    <h2>API reference</h2>
    {of.lists.map((l) => <a key={l.path} href={l.path} aria-current={here === l.path ? "page" : undefined}>{l.title}</a>)}
  </>
);

/** A page of the documentation. `here` is the entry of the menu it belongs to. */
export const Doc = ({ of, here, over, title, lead, before, after, children }: {
  of: Places; here: string; over: ComponentChildren; title: string; lead?: ComponentChildren; before?: Entry; after?: Entry; children: ComponentChildren;
}) => (
  <div class="docs">
    <nav class="docs__side" aria-label="Documentation"><Menu of={of} here={here} /></nav>
    <article class="read">
      <Live part="find" block />
      <details class="docs__menu"><summary>All pages</summary><nav aria-label="All pages"><Menu of={of} here={here} /></nav></details>
      <header><p class="eyebrow">{over}</p><h1>{title}</h1>{lead && <div class="lead">{lead}</div>}</header>
      {children}
      {(before || after) && <nav class="pager" aria-label="Before and after">{before ? <a href={before.path}><small>Before</small>{before.title}</a> : <span />}{after && <a href={after.path}><small>After</small>{after.title}</a>}</nav>}
    </article>
  </div>
);

/** A request in three languages. Without JavaScript it is only the first. */
export const Code = ({ ask }: { ask: Ask }) => <Given samples={samples(ask)} />;
export const Given = ({ samples: all }: { samples: [string, string][] }) => <Live part="samples" block props={{ samples: all }}><pre class="code" tabIndex={0}>{all[0]![1]}</pre></Live>;

export const Cards = ({ of }: { of: Entry[] }) => <div class="cards">{of.map((e) => <a key={e.path} class="card" href={e.path}><h3>{e.title}</h3><p class="quiet">{e.says}</p></a>)}</div>;
