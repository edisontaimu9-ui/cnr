import type { ComponentChildren } from "preact";
import { Live } from "../site/frame";
import { FEATURES } from "./features";
import { Cards, Code, Given, type Entry } from "./frame";
import { API, type Ask } from "./samples";
import { exampleOf, fieldsOf, perMinute, slugOf, type Route, type Spec } from "./spec";
import { Json, Line, Method, Table, Text } from "./words";

export interface Guide extends Entry { lead: ComponentChildren; parts: [id: string, title: string, content: ComponentChildren][]; under?: string }
export interface About { spec: Spec; routes: Route[]; lists: Entry[] }

const To = ({ m, p, name }: { m: string; p: string; name?: string }) => <a href={`/api/${slugOf(m, p)}/`}>{name ?? <code>{p}</code>}</a>;
const FOODS: Ask = { method: "GET", path: "/foods", query: "search=nsima&limit=5" };

const EXAMPLES: [group: string, title: string, says: ComponentChildren, ask: Ask][] = [
  ["foods", "Search foods", "Search our own table by name. Lists say how many there are in all, and where this page starts.", FOODS],
  ["foods", "Look up a food", "By name or barcode. What is not in our own table is looked for in USDA FoodData Central, Open Food Facts and FatSecret.", { method: "GET", path: "/foods/lookup", query: "q=nsima" }],
  ["foods", "Compare foods", "The nutrients of two to six foods, side by side.", { method: "GET", path: "/foods/compare", query: "foods=nsima,rice,potatoes" }],
  ["meals", "Analyse a meal", "Finds each food, turns its amount into grams, and gives totals, the share of each macronutrient and the food groups covered.", { method: "POST", path: "/meals/analyze", body: { meal_type: "lunch", ingredients: [{ food_name: "nsima", quantity: 1, unit: "chunk" }, { food_name: "beans", quantity: 1, unit: "cup" }, { food_name: "tomato", quantity: 1, unit: "medium" }] } }],
  ["meals", "Read ingredients from text", <>Turns plain text into the <code>ingredients</code> that <code>/recipes/calculate</code> and <code>/meals/analyze</code> take. A number with no unit becomes <code>"serving"</code>.</>, { method: "POST", path: "/ingredients/parse", body: { text: "2 eggs, 1 cup rice, 100g chicken and 1/2 avocado" } }],
  ["knowledge", "Find passages in documents", <>Searches by meaning. <code>context</code> is <code>clinical</code>, <code>general</code> or <code>both</code>.</>, { method: "POST", path: "/rag/retrieve", body: { query: "high potassium foods", context: "both", top_k: 5 } }]];

const Example = ({ of: [, title, says, ask] }: { of: (typeof EXAMPLES)[number] }) => <section><h2>{title}</h2><p>{says}</p><p class="route"><Method of={ask.method} /><To m={ask.method} p={ask.path} /></p><Code ask={ask} /><p><a href={`/api/${slugOf(ask.method, ask.path)}/#try`}>Try it live</a></p></section>;

const STATUSES: [string, string][] = [
  ["200, 201", "It worked."], ["400", "Something needed is missing or not valid, such as a cursor that is not a number."], ["401", "A key is needed, or the one sent is not valid."], ["403", "The key is valid but may not do this, or the account's email is not confirmed yet."],
  ["404", "There is no such thing, or no such route."], ["405", "This route does not take this method."], ["409", "It is there already: a barcode that waits for review, or a fourth active key."], ["413", "What was sent is too large."],
  ["422", "Well formed, but it can't be used. FHIR routes list every problem."], ["429", "Too many requests. Wait for the seconds in Retry-After."], ["500", "Something went wrong here. The answer has a request_id to quote."], ["502, 503", "A service that the API relies on failed, or is not set up."]];

const JS_SDK = `// npm install https://chakudya.xyz/clients/chakudya-sdk-2.0.0.tgz
import { ChakudyaClient } from "chakudya-sdk";

const cnr = new ChakudyaClient("${API}", { apiKey: "YOUR_API_KEY" });

const maize = await cnr.foods.search({ q: "maize" });
const growth = await cnr.growth.assess({ sex: "girls", age_months: 12, weight_kg: 9 });`;

const PY_SDK = `# pip install https://chakudya.xyz/clients/chakudya_sdk-2.0.0-py3-none-any.whl
from chakudya import ChakudyaClient

cnr = ChakudyaClient(api_key="YOUR_API_KEY")

maize = cnr.foods.search(q="maize")
growth = cnr.growth.assess(sex="girls", age_months=12, weight_kg=9)`;

const DART_SDK = `import 'package:chakudya_sdk/chakudya_sdk.dart';

final cnr = ChakudyaClient(apiKey: const String.fromEnvironment('CHAKUDYA_KEY'));

final maize = await cnr.foods.search(query: {'q': 'maize'});
final growth = await cnr.growth.assess(query: {'sex': 'girls', 'age_months': 12, 'weight_kg': 9});`;

const JS_CLIENT = `const BASE = "${API}";

async function chakudya(path, options = {}, retries = 2) {
  const res = await fetch(BASE + path, options);

  // Too many requests: wait as long as asked, then try again.
  if (res.status === 429 && retries > 0) {
    const wait = Number(res.headers.get("Retry-After") || 60);
    await new Promise((r) => setTimeout(r, wait * 1000));
    return chakudya(path, options, retries - 1);
  }

  const body = await res.json();
  if (!res.ok) {
    const error = new Error(body.message || body.issue?.[0]?.diagnostics || \`HTTP \${res.status}\`);
    error.status = res.status;
    error.requestId = res.headers.get("X-Request-Id");
    throw error;
  }
  return body;
}

const foods = await chakudya("/foods?search=nsima&limit=5", {
  headers: { Authorization: "Bearer YOUR_API_KEY" },
});`;
const PY_CLIENT = `import time
import requests

BASE = "${API}"
HEADERS = {"Authorization": "Bearer YOUR_API_KEY"}

def chakudya(path, method="GET", retries=2, **more):
    res = requests.request(method, BASE + path, headers=HEADERS, timeout=30, **more)

    # Too many requests: wait as long as asked, then try again.
    if res.status_code == 429 and retries > 0:
        time.sleep(int(res.headers.get("Retry-After", 60)))
        return chakudya(path, method, retries - 1, **more)

    body = res.json()
    if not res.ok:
        request_id = res.headers.get("X-Request-Id")
        raise RuntimeError(f"{body.get('message')} (HTTP {res.status_code}, request {request_id})")
    return body

foods = chakudya("/foods?search=nsima&limit=5")`;

/** The routes by how many requests a minute they take. */
function Limits({ routes }: { routes: Route[] }) {
  const by = new Map<number, Route[]>();
  for (const r of routes) by.set(perMinute(r), [...(by.get(perMinute(r)) ?? []), r]);
  return <Table head={["A minute", "Routes"]} rows={[...by].sort((a, b) => b[0] - a[0]).map(([n, all]) => [n, all.length > 60 ? `${all.length} routes, which is most of them` : <details><summary>{all.length} {all.length === 1 ? "route" : "routes"}</summary>{all.map((r) => <div key={r.slug}><To m={r.method} p={r.path} name={`${r.method} ${r.path}`} /></div>)}</details>])} />;
}

function Schemas({ spec }: { spec: Spec }) {
  return <>{Object.entries(spec.components?.schemas ?? {}).map(([name, s]) => {
    const fields = fieldsOf(spec, s);
    return <section key={name} id={`schema-${name}`}><h2><code>{name}</code></h2>{s.description && <Text of={s.description} />}{fields.length > 0 && <Table head={["Field", "Type", "Meaning"]} rows={fields.map((f) => [<><code>{f.name}</code>{f.required && " required"}</>, f.type, <Line of={f.says} />])} />}<details><summary>Example</summary><Json of={exampleOf(spec, s)} /></details></section>;
  })}</>;
}

const at = (id: string) => `/docs/${id}/`;

/** The guides, in the order they are read. Those with `under` belong to another one. */
export function guidesOf({ spec, routes, lists }: About): Guide[] {
  const fhir = routes.filter((r) => r.path.startsWith("/fhir"));
  const examples = (group: string) => <>{EXAMPLES.filter((e) => e[0] === group).map((e) => <Example key={e[1]} of={e} />)}</>;
  return [
    { path: at("getting-started"), title: "Getting started", says: "Your key, your first request, and whether the API is working.",
      lead: <p>The Chakudya API gives Malawian food data, WHO growth assessment, clinical nutrition tools, FHIR R4 workflows and answers from documents, as JSON over HTTPS. This documentation covers {routes.length} routes of version {spec.info.version}.</p>,
      parts: [
        ["start", "Four steps", <><ol><li><strong>Get a key.</strong> <a href="/account/">Sign in</a> and make one. It is free.</li><li><strong>Send it with each request</strong>, as <code>Authorization: Bearer YOUR_API_KEY</code>.</li><li><strong>Find your route</strong> in the <a href="/docs/api-reference/">API reference</a>. Each has its inputs, examples and a place to try it.</li><li><strong>Or make a client.</strong> <a href="/openapi.json" download>openapi.json</a> describes everything for OpenAPI tools.</li></ol><p>All requests go to one address:</p><pre class="code" tabIndex={0}>{API}</pre></>],
        ["first", "Your first request", <><p>Search our food table for nsima, with <To m="GET" p="/foods" />.</p><Code ask={FOODS} /></>],
        ["status", "Is it working?", <Live part="status" block><p class="quiet">This needs JavaScript. You can also open <code>{API}/health</code>.</p></Live>],
        ["next", "Then", <Cards of={[{ path: at("authentication"), title: "Keys and limits", says: "What a key can do, and how often." }, { path: at("examples"), title: "Examples", says: "Foods, meals and documents." }, { path: at("errors"), title: "Errors", says: "What they look like and how to handle them." }, { path: at("integrations"), title: "Integrations", says: "Browsers, FHIR, AI assistants and batches." }]} />]] },
    { path: at("endpoints"), title: "What it provides", says: "All that the API can do, by subject.", lead: <p>Everything the API can do. The complete list of routes is in the <a href="/docs/api-reference/">API reference</a>.</p>,
      parts: [["provides", "By subject", <dl class="says">{FEATURES.map(([name, paths, says]) => <div key={name}><dt>{name}</dt><dd><Line of={says} /> <small>{paths.map((p, i) => <><code key={p}>{p}</code>{i < paths.length - 1 && " "}</>)}</small></dd></div>)}</dl>],
        ["rules", "How routes are named", <p>Addresses are plain: <code>/foods</code> is a list and <code>/foods/{"{id}"}</code> is one of it. <code>GET</code> reads. <code>POST</code> calculates or sends something in. Lists all work in the same way, described under <a href={at("examples/response-format")}>Answers and pages</a>.</p>]] },
    { path: at("authentication"), title: "Keys and limits", says: "API keys, what needs none, and how many requests you can send.", lead: <p>Almost every route needs an API key. Make your own on the <a href="/account/">account page</a>.</p>,
      parts: [
        ["key", "Sending your key", <><p>Send it in the <code>Authorization</code> header of every request.</p><Code ask={FOODS} /><p class="warn"><strong>Keep it private.</strong> Do not put a key in a web page or an app that others can open. Call the API from a server instead.</p></>],
        ["rules", "What to know about keys", <Table head={["", ""]} rows={[["Before the first", "Confirm your account's email."], ["How many", "Three active keys. Revoke one to make another."], ["What they can do", "Read, calculate and use the FHIR operations. They can't change the registry."], ["Seeing it", "A key is shown once, when it is made. The account page shows when each was last used, and how often."]]} />],
        ["open", "Without a key", <><p>Only these work without one:</p><ul>{routes.filter((r) => r.open).map((r) => <li key={r.slug}><To m={r.method} p={r.path} name={`${r.method} ${r.path}`} /></li>)}</ul><p>Any other answers <code>401</code> with the code <code>api_key_required</code>.</p></>],
        ["limits", "Limits", <><p>Each route has its own limit, counted for each key, or for each address where no key is needed. With more than that in a minute it answers <code>429</code>, and <code>Retry-After</code> says how many seconds to wait. A request inside a batch counts too.</p><Limits routes={routes} /></>],
        ["others", "Routes you will not find here", <p>Some routes change the registry or show how it runs. They are for its maintainers, and an ordinary key is refused there.</p>]] },
    { path: at("examples"), title: "Examples", says: "What answers look like, and requests to start from.", lead: <p>What answers look like, and requests you can copy.</p>, parts: [["all", "In this guide", <Cards of={[{ path: at("examples/response-format"), title: "Answers and pages", says: "The shape of every answer, and how to go through a long list." }, { path: at("examples/foods"), title: "Foods", says: "Search, look up and compare." }, { path: at("examples/meals"), title: "Meals and ingredients", says: "Analyse a meal, and read ingredients from text." }, { path: at("examples/knowledge"), title: "Documents", says: "Find passages for an AI assistant." }]} />]] },
    { path: at("examples/response-format"), under: at("examples"), title: "Answers and pages", says: "The shape of every answer, and how to go through a long list.", lead: <p>The shape of every answer, and how to go through a long list.</p>,
      parts: [
        ["shape", "The shape of an answer", <><p>Every JSON answer has a <code>status</code>, <code>success</code> or <code>error</code>. FHIR routes answer with FHIR resources instead.</p><h3>A list</h3><Json of={{ status: "success", count: 123, limit: 50, offset: 0, data: [] }} /><h3>One thing</h3><Json of={{ status: "success", data: {} }} /><h3>An error</h3><Json of={{ status: "error", message: "What went wrong" }} /></>],
        ["pages", "Pages", <><p>Lists can be read in two ways. With <code>?limit=50&offset=100</code> you jump to any place. With <code>?cursor=</code> you go from one page to the next, and nothing is missed or repeated when rows change meanwhile. Leave the cursor empty for the first page, then send the <code>next_cursor</code> of each answer, until <code>has_more</code> is <code>false</code>. These pages are always in the order of their ids.</p><Json of={{ status: "success", limit: 50, has_more: true, next_cursor: 187, data: [] }} /><pre class="code" tabIndex={0}>{`curl "${API}/foods?limit=50&cursor=" -H "Authorization: Bearer YOUR_API_KEY"\ncurl "${API}/foods?limit=50&cursor=187" -H "Authorization: Bearer YOUR_API_KEY"`}</pre></>]] },
    { path: at("examples/foods"), under: at("examples"), title: "Foods", says: "Search, look up and compare foods.", lead: <p>Search, look up and compare foods.</p>, parts: [["", "", examples("foods")]] },
    { path: at("examples/meals"), under: at("examples"), title: "Meals and ingredients", says: "Analyse a meal, and read ingredients from text.", lead: <p>Analyse a meal, and read ingredients from text.</p>, parts: [["", "", examples("meals")]] },
    { path: at("examples/knowledge"), under: at("examples"), title: "Documents", says: "Find passages for an AI assistant.", lead: <p>Find passages in our documents, for an AI assistant to work from.</p>, parts: [["", "", examples("knowledge")]] },
    { path: at("schemas"), title: "Data shapes", says: "The objects that many routes share.", lead: <p>The objects that many routes share, from <a href="/openapi.json" download>openapi.json</a>. Most routes also show their own on their page.</p>, parts: [["", "", <><p class="pills">{Object.keys(spec.components?.schemas ?? {}).map((n) => <a key={n} class="pill" href={`#schema-${n}`}>{n}</a>)}</p><Schemas spec={spec} /></>]] },
    { path: at("errors"), title: "Errors", says: "Status codes, what errors look like, and a client that handles them.", lead: <p>An error is JSON with a matching HTTP status. Look at the status first, then at <code>message</code>.</p>,
      parts: [
        ["shape", "What an error looks like", <><Json of={{ status: "error", message: "What went wrong" }} /><p>A <code>500</code> also has a <code>request_id</code>. FHIR routes answer with an <code>OperationOutcome</code>, as in <a href={`${at("schemas")}#schema-FhirOperationOutcome`}>Data shapes</a>.</p></>],
        ["codes", "Status codes", <Table head={["Code", "Meaning"]} rows={STATUSES} />],
        ["headers", "Useful headers", <Table head={["Header", "Meaning"]} rows={[[<code>X-Request-Id</code>, "The id of this request. Quote it when you report a problem."], [<code>Retry-After</code>, "With a 429, the seconds to wait."], [<code>WWW-Authenticate</code>, "With a 401, how to sign in."]]} />],
        ["client", "A client that handles them", <><p>Wait after a <code>429</code>, stop at any other error, and keep the request's id.</p><Given samples={[["JavaScript", JS_CLIENT], ["Python", PY_CLIENT]]} /></>]] },
    { path: at("integrations"), title: "Integrations", says: "Browsers, FHIR, AI assistants and batches.", lead: <p>Ways to build the API into other systems.</p>, parts: [["all", "In this guide", <Cards of={[{ path: at("integrations/web-sdk"), title: "Browsers and clients", says: "CORS, clients for JavaScript, Python and Dart, and OpenAPI." }, { path: at("integrations/fhir"), title: "FHIR R4", says: "Growth and the Nutrition Care Process for clinical systems." }, { path: at("integrations/ai-rag"), title: "AI assistants", says: "Connect Claude, or give your own assistant facts to answer from." }, { path: at("integrations/batching"), title: "Batches", says: "Up to 20 requests in one." }]} />]] },
    { path: at("integrations/web-sdk"), under: at("integrations"), title: "Browsers and clients", says: "CORS, clients for JavaScript, Python and Dart, and OpenAPI.", lead: <p>Call the API from a browser, with one of our clients, or with one you make from the OpenAPI file.</p>,
      parts: [
        ["cors", "From a browser", <p>Any website may call the API: every answer allows it (CORS). Anybody who opens your page can read a key in it, though, so keep your key on a server and let your page ask that.</p>],
        ["client", "JavaScript, Python and Dart", <><p>Small clients with a method for each route, so your editor can show what each does and takes. An error tells you the status, how long to wait and the request's id.</p><Given samples={[["JavaScript", JS_SDK], ["Python", PY_SDK], ["Dart", DART_SDK]]} /><p>For a page with no build step: <code>{'<script src="/clients/chakudya-client.js">'}</code>, which gives <code>ChakudyaClient</code>. For Dart and Flutter, unpack <a href="/clients/chakudya_sdk-dart-2.0.0.tar.gz" download>chakudya_sdk</a> beside your app.</p></>],
        ["openapi", "OpenAPI", <><p>The whole API in one OpenAPI 3 file, to make a client in your language or to import into tools such as Postman.</p><p><a class="btn" href="/openapi.json" download>Download openapi.json</a></p></>]] },
    { path: at("integrations/fhir"), under: at("integrations"), title: "FHIR R4", says: "Growth and the Nutrition Care Process for clinical systems.", lead: <p>The <code>/fhir</code> routes evaluate growth and cover the Nutrition Care Process: screening, assessment, diagnosis, intervention, monitoring and ADIME documents. They keep nothing. An ordinary key works.</p>,
      parts: [["routes", "Routes", <Table head={["Route", "What it does"]} rows={fhir.map((r) => [<To m={r.method} p={r.path} name={`${r.method} ${r.path}`} />, r.title])} />]] },
    { path: at("integrations/ai-rag"), under: at("integrations"), title: "AI assistants", says: "Connect Claude, or give your own assistant facts to answer from.", lead: <p>Connect an assistant you already use, or give one you build real nutrition data to answer from.</p>,
      parts: [["connect", "Connect Claude or another assistant", <><p>The registry speaks the Model Context Protocol (MCP), so an assistant can look up foods, use the calculators and search the guidelines by itself. Add a custom connector, or MCP server, with this address:</p><Json of={`${API}/mcp`} /><p>The assistant then sends you here to sign in and allow it. It uses your limits, and you can remove it on your <a href="/account/">account page</a>. An app that asks for a token instead can use one of your API keys.</p><p>To offer it fewer tools, end the address with the sets you want, such as <code>?toolset=food,energy</code>. The sets are food, user, knowledge, energy, clinical, paediatric, burns and screening.</p><p>Results are for screening and decision support. Do not give an assistant what identifies a patient.</p></>],
        ["how", "Build your own", <><p><To m="POST" p="/rag/retrieve" /> finds passages for your own model. <To m="POST" p="/rag/ask" /> answers the question, with sources. <To m="POST" p="/memory/write" /> and <To m="GET" p="/memory/recall" /> keep what matters between turns. Do not store what identifies a patient.</p><Code ask={EXAMPLES[5]![3]} /></>]] },
    { path: at("integrations/batching"), under: at("integrations"), title: "Batches", says: "Up to 20 requests in one.", lead: <p>Send several requests in one round trip.</p>,
      parts: [["how", "How", <><p><To m="POST" p="/batch" /> runs up to 20 requests. Each needs the same key and counts against its own limit. Give each an <code>id</code> to tell the answers apart.</p><Code ask={{ method: "POST", path: "/batch", body: { requests: [{ id: "nsima", method: "GET", path: "/foods/lookup?q=nsima" }, { id: "beans", method: "GET", path: "/foods?search=beans&limit=3" }] } }} /></>]] },
    { path: at("api-reference"), title: "API reference", says: "Every route, with a page for each.", lead: <p>All {routes.length} routes, each with its inputs, examples and a place to try it.</p>, parts: [["lists", "By subject", <Cards of={lists} />]] },
  ];
}
