import type { SitePage } from "../site/pages";
import { Live } from "../site/frame";
import { CATEGORIES } from "./categories";
import { Code, Doc, type Entry, type Places } from "./frame";
import { guidesOf } from "./guides";
import type { Listed } from "./live";
import { perMinute, routesOf, type Route, type Spec } from "./spec";
import type { Trial } from "./try";
import { Json, Line, Method, Table, Text } from "./words";

/** What works without a key from this site: policy.FORWARDED in the API. */
const FREE = new Set(["GET /foods", "GET /foods/lookup", "GET /foods/compare", "POST /meals/analyze"]);

const addressOf = (r: Route) => `/api/${r.slug}/`;
const RouteRow = ({ of: r }: { of: Route }) => <li><a href={addressOf(r)}><span class="route"><Method of={r.method} /><code>{r.path}</code></span><small>{r.title}</small></a></li>;

function RoutePage({ of: r, list, places, before, after }: { of: Route; list: Entry; places: Places; before?: Route; after?: Route }) {
  const entry = (x?: Route): Entry | undefined => x && { path: addressOf(x), title: `${x.method} ${x.path}`, says: x.title };
  const example = Object.fromEntries(r.inputs.map((i) => [i.name, i.sample]));
  const query = new URLSearchParams(r.inputs.filter((i) => i.where === "query" && i.sample).map((i) => [i.name, i.sample])).toString();
  const path = r.path.replace(/\{(\w+)\}/g, (all, name: string) => example[name] || all);
  const trial: Trial = { method: r.method, path: r.path, inputs: r.inputs.map(({ name, where, required, sample }) => ({ name, where, required, sample })), body: r.body, open: r.open, free: FREE.has(`${r.method} ${r.path}`) };
  return (
    <Doc of={places} here={list.path} over={<a href={list.path}>{list.title}</a>} title={r.title} lead={<p class="route"><Method of={r.method} /><code>{r.path}</code></p>} before={entry(before)} after={entry(after)}>
      <p class="pills"><span class="pill">{r.open ? "No key needed" : "API key"}</span><span class="pill">Up to {perMinute(r)} requests a minute</span>{r.old && <span class="pill pill--bad">Old, use another</span>}</p>
      {r.says && <Text of={r.says} />}
      {r.inputs.length > 0 && <section><h2>Inputs in the address</h2><Table head={["Name", "Type", "Meaning"]} rows={r.inputs.map((i) => [<><code>{i.name}</code>{i.required && " required"}</>, i.type, <Line of={i.says} />])} /></section>}
      {(r.fields.length > 0 || r.body !== undefined) && <section><h2>Body</h2>{r.fields.length > 0 && <Table head={["Field", "Type", "Meaning"]} rows={r.fields.map((f) => [<><code>{f.name}</code>{f.required && " required"}</>, f.type, <Line of={f.says} />])} />}{r.body !== undefined && <Json of={r.body} />}</section>}
      <section><h2>Request</h2><Code ask={{ method: r.method, path, query, body: r.body, open: r.open }} /></section>
      <section id="try"><h2>Try it</h2><Live part="try" block props={trial}><p class="quiet">This needs JavaScript.</p></Live></section>
      <section><h2>Answers</h2>{r.answers.map((a) => <details key={a.code} open={a.code.startsWith("2")}><summary>{a.code} <Line of={a.says} /></summary>{a.example != null && <Json of={a.example} />}</details>)}</section>
    </Doc>
  );
}

const brief = (text: string) => { const plain = text.replace(/[`*]/g, "").replace(/\s+/g, " ").trim(); return plain.length > 155 ? `${plain.slice(0, 152).replace(/\s+\S*$/, "")}...` : plain; };

/** Every page of the documentation, and what the search looks through. */
export function docsOf(spec: Spec): { pages: SitePage[]; search: Listed[]; guides: Entry[]; lists: Entry[] } {
  const all = routesOf(spec);
  const named = new Set(CATEGORIES.flatMap((c) => c[3]));
  const groups = [...CATEGORIES, ["more", "More routes", "Other routes.", [...new Set(all.map((r) => r.tag))].filter((t) => !named.has(t))] as (typeof CATEGORIES)[number]]
    .map(([id, title, says, tags]) => ({ entry: { path: `/docs/api-reference/${id}/`, title, says }, tags: tags.map((t) => ({ name: t, routes: all.filter((r) => r.tag === t) })).filter((t) => t.routes.length) })).filter((g) => g.tags.length);
  const lists = groups.map((g) => g.entry);
  const guides = guidesOf({ spec, routes: all, lists });
  const places: Places = { guides: guides.filter((g) => !g.under), lists };
  const ordered = groups.flatMap((g) => g.tags.flatMap((t) => t.routes.map((r) => ({ r, list: g.entry }))));
  const pages: SitePage[] = [
    ...guides.map((g, i): SitePage => ({ path: g.path, title: `${g.title} - API documentation`, description: `${g.says} Documentation of the Chakudya nutrition API for Malawi.`, wide: true, view: (
      <Doc of={places} here={g.under ?? g.path} over={g.under ? <a href={g.under}>{guides.find((x) => x.path === g.under)!.title}</a> : "Guide"} title={g.title} lead={g.lead} before={guides[i - 1]} after={guides[i + 1]}>
        {g.parts.map(([id, title, content]) => (title ? <section key={id} id={id}><h2>{title}</h2>{content}</section> : content))}
      </Doc>) })),
    ...groups.map(({ entry, tags }): SitePage => ({ path: entry.path, title: `${entry.title} - API reference`, description: brief(entry.says), wide: true, view: (
      <Doc of={places} here={entry.path} over={<a href="/docs/api-reference/">API reference</a>} title={entry.title} lead={<p>{entry.says}</p>} before={lists[lists.indexOf(entry) - 1]} after={lists[lists.indexOf(entry) + 1]}>
        {tags.map((t) => <section key={t.name}><h2>{t.name}</h2><ul class="routes">{t.routes.map((r) => <RouteRow key={r.slug} of={r} />)}</ul></section>)}
      </Doc>) })),
    ...ordered.map(({ r, list }, i): SitePage => ({ path: addressOf(r), title: `${r.title} (${r.method} ${r.path})`, description: brief(`${r.method} ${r.path}: ${r.says || r.title}`), wide: true, view: <RoutePage of={r} list={list} places={places} before={ordered[i - 1]?.r} after={ordered[i + 1]?.r} /> })),
  ];
  const search: Listed[] = [...guides.map((g): Listed => [g.path, g.title, "Guide", g.says]), ...groups.map((g): Listed => [g.entry.path, g.entry.title, "Routes", g.entry.says]), ...ordered.map(({ r }): Listed => [addressOf(r), r.title, `${r.method} ${r.path}`, r.tag])];
  return { pages, search, guides, lists };
}
