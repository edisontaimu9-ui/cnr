import { useState } from "preact/hooks";
import { curl } from "../docs/samples";
import { routesOf, type Route, type Spec } from "../docs/spec";
import { Json, Line, Method, Table, Text } from "../docs/words";
import { serverSettings } from "../lib/api";
import { count } from "../lib/show";
import { CopyButton } from "../ui/layout";
import { useLoaded, type Ask } from "./data";
import { Chips, Page } from "./parts";

type Which = "" | "GET" | "POST" | "PUT" | "DELETE";
const KEY = "read -rs CNR_KEY && export CNR_KEY";

/** The command, with the key read from the shell so that it is never in what is copied or in the history. */
function command(r: Route, api: string): string {
  const path = r.path.replace(/\{(\w+)\}/g, (_, name: string) => name.toUpperCase());
  const query = r.inputs.filter((i) => i.where === "query" && i.required).map((i) => `${i.name}=${encodeURIComponent(i.sample)}`).join("&");
  if (r.form) return `curl -X ${r.method} "${api}${path}" \\\n  -H "Authorization: Bearer $CNR_KEY" \\\n  -F "file=@FILE"`;
  return curl({ method: r.method, path, query, body: r.body }, `"${api}`, "$CNR_KEY");
}

function One({ of: r, api }: { of: Route; api: string }) {
  const code = command(r, api);
  return (
    <details class="entry">
      <summary><span class="route"><Method of={r.method} /><code>{r.path}</code></span>{r.title}</summary>
      <div class="list">
        {r.says && <Text of={r.says} />}
        {r.method === "DELETE" && <p class="warn">This deletes, and can't be undone.</p>}
        {r.inputs.length > 0 && <Table head={["In the address", "Type", "Meaning"]} rows={r.inputs.map((i) => [<><code>{i.name}</code>{i.required && " required"}</>, i.type, <Line of={i.says} />])} />}
        {r.fields.length > 0 && <Table head={["In the body", "Type", "Meaning"]} rows={r.fields.map((f) => [<><code>{f.name}</code>{f.required && " required"}</>, f.type, <Line of={f.says} />])} />}
        <Json of={code} />
        <div class="actions"><CopyButton text={code} label="Copy the command" /></div>
      </div>
    </details>
  );
}

/** What an ordinary key can't use. It is not on the website, and there is no button to send it from here. */
export function RoutesPage({ ask }: { ask: Ask }) {
  const from = useLoaded(() => Promise.all([ask<{ data: Spec }>("GET", "/admin/routes").then((r) => routesOf(r.data)), serverSettings().then((s) => s.api)]), null, 86_400_000);
  const [which, setWhich] = useState<Which>("");
  const [typed, setTyped] = useState("");
  return (
    <Page title="Admin API" from={from}>
      {([routes, api]) => {
        const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
        const shown = routes.filter((r) => (!which || r.method === which || (which === "PUT" && r.method === "PATCH")) && words.every((w) => `${r.method} ${r.path} ${r.title} ${r.tag}`.toLowerCase().includes(w)));
        const tags = [...new Set(shown.map((r) => r.tag))];
        return (
          <>
            <p class="lead">{count(routes.length, "route")} that an ordinary key can't use. They are only listed here, and are run from a terminal. Everything else is in the <a href="/docs/api-reference/">public reference</a>.</p>
            <div class="card"><h2>First, give the terminal your key</h2><p class="quiet">Paste this, press Enter, paste the key and press Enter again. It is not shown, and is forgotten when you close the terminal.</p><Json of={KEY} /><div class="actions"><CopyButton text={KEY} label="Copy" /></div><p class="quiet">Signed-in developers' routes take the token of a login instead, and webhooks take their own secret in <code>x-webhook-secret</code>.</p></div>
            <div class="field"><label for="find-route">Find a route</label><input id="find-route" type="search" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
            <Chips<Which> label="Kind" options={[["", "All"], ["GET", "Reads"], ["POST", "Adds or runs"], ["PUT", "Changes"], ["DELETE", "Deletes"]]} value={which} onPick={setWhich} />
            {tags.map((t) => <section key={t}><h2>{t}</h2><div class="list">{shown.filter((r) => r.tag === t).map((r) => <One key={r.slug} of={r} api={api} />)}</div></section>)}
            {!shown.length && <p class="quiet">None match.</p>}
          </>
        );
      }}
    </Page>
  );
}
