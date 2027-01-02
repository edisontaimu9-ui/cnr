import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import vm from "node:vm";
import main, { ChakudyaApiError, ChakudyaClient, DEFAULT_BASE_URL } from "./index.js";

const answer = (body, { status = 200, type = "application/json", headers = {} } = {}) =>
  new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers: { "content-type": type, ...headers } });

/** A client whose requests are kept and get this answer. */
function make(reply = answer({ status: "success", data: { ok: true } }), options = {}) {
  const asked = [];
  globalThis.fetch = async (url, init) => {
    asked.push({ url: url.replace("http://t", ""), ...init });
    return typeof reply === "function" ? reply(init) : reply.clone();
  };
  return { cnr: new ChakudyaClient("http://t/", { apiKey: "k", ...options }), asked };
}

test("a query, a key, and the data", async () => {
  const { cnr, asked } = make();
  assert.deepEqual(await cnr.foods.search({ q: "maize flour", empty: "", none: null, zero: 0 }), { ok: true });
  assert.equal(asked[0].url, "/foods/search?q=maize+flour&zero=0");
  assert.equal(asked[0].method, "GET");
  assert.equal(asked[0].headers.Authorization, "Bearer k");
  assert.equal(asked[0].body, undefined);
});

test("a body, then a query", async () => {
  const { cnr, asked } = make();
  await cnr.activityEnergy.calculate({ weight_kg: 60 }, { debug: 1 });
  assert.equal(asked[0].url, "/activity-energy/calculate?debug=1");
  assert.deepEqual(JSON.parse(asked[0].body), { weight_kg: 60 });
  assert.equal(asked[0].headers["Content-Type"], "application/json");
});

test("what is in the path comes first and is made safe", async () => {
  const { cnr, asked } = make();
  await cnr.foods.get("a b/../c");
  await cnr.packaged.get(7);
  await cnr.fhir.conditionDiagnose({ x: 1 });
  assert.deepEqual(asked.map((a) => a.url), ["/foods/a%20b%2F..%2Fc", "/packaged/7", "/fhir/Condition/$diagnose"]);
  assert.throws(() => cnr.foods.get(), /missing path parameter/);
});

test("the helpers written by hand", async () => {
  const { cnr, asked } = make();
  await cnr.foods.autocomplete("mai");
  await cnr.rag.retrieve("anaemia", { topK: 3 });
  await cnr.memory.write("s1", "hello", { patientLabel: "P" });
  await cnr.memory.recall("s1", "hello");
  await cnr.packaged.scan(["a"]);
  assert.equal(asked[0].url, "/foods/autocomplete?q=mai&max_results=4");
  assert.deepEqual(asked.slice(1).map((a) => JSON.parse(a.body)), [
    { query: "anaemia", context: "both", top_k: 3 }, { session_id: "s1", content: "hello", kind: "fact", patient_label: "P" },
    { session_id: "s1", query: "hello", top_k: 5 }, { images: ["a"] }]);
});

test("errors say what, how long to wait, and which request", async () => {
  const { cnr } = make(answer({ status: "error", message: "Slow down" }, { status: 429, headers: { "retry-after": "7", "x-request-id": "r1" } }));
  await assert.rejects(cnr.foods.list(), (e) => e instanceof ChakudyaApiError && e.status === 429 && e.message === "Slow down" && e.retryAfter === 7 && e.requestId === "r1");
  await assert.rejects(make(answer({ resourceType: "OperationOutcome", issue: [{ diagnostics: "Missing sex" }] }, { status: 422 })).cnr.fhir.conditionDiagnose({}), /Missing sex/);
  await assert.rejects(make(answer("<html>", { status: 502, type: "text/html" })).cnr.foods.list(), (e) => e.status === 502 && e.body === "<html>");
});

test("no answer at all has status 0", async () => {
  await assert.rejects(make(() => Promise.reject(new TypeError("offline"))).cnr.foods.list(), (e) => e.status === 0 && /Network error: offline/.test(e.message));
  const slow = ({ signal }) => new Promise((_, no) => signal.addEventListener("abort", () => no(new Error("aborted"))));
  await assert.rejects(make(slow, { timeoutMs: 20 }).cnr.foods.list(), (e) => e.status === 0 && /timed out/.test(e.message));
});

test("text and plain JSON come as they are", async () => {
  assert.equal(await make(answer("a,b\n1,2", { type: "text/csv" })).cnr.export.reference(), "a,b\n1,2");
  assert.deepEqual(await make(answer([1, 2])).cnr.request("GET", "/x"), [1, 2]);
  assert.deepEqual(await make(answer({ resourceType: "Observation" })).cnr.fhir.metadata(), { resourceType: "Observation" });
});

test("import, require and the script tag give the same client", () => {
  const names = (client) => Object.fromEntries(Object.entries(client).filter(([, v]) => v && typeof v === "object").map(([k, v]) => [k, Object.keys(v).sort()]));
  const required = createRequire(import.meta.url)("./index.cjs");
  const window = {};
  vm.runInNewContext(readFileSync(new URL("./chakudya-client.js", import.meta.url), "utf8"), { window });
  const same = names(new ChakudyaClient());
  assert.deepEqual(names(new required.ChakudyaClient()), same);
  assert.deepEqual(JSON.parse(JSON.stringify(names(new window.ChakudyaClient()))), same);
  assert.equal(main.baseUrl, DEFAULT_BASE_URL);
  assert.equal(main.pediatric, main.paediatric);
  assert.equal(new ChakudyaClient("http://t", { adminKey: "older" }).apiKey, "older");
  assert.ok(!("admin" in same) && !("surveillance" in same));
});
