import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { open, type Answer } from "./lab/lab";

/** What the laboratory itself answered, with a made-up Chakudya and model behind it. */
const SAID = JSON.parse(readFileSync(new URL("./lab/assistant-answers.json", import.meta.url), "utf8"));
const body = (name: string): Answer => ({ body: SAID[name] });
const MORE: Record<string, Answer> = {
  "GET /v1/llm/contract": body("contract"), "POST /v1/llm/ask": body("ask"), "POST /v1/llm/retrieve": body("retrieve"), "GET /v1/llm/summarise/status": body("sum_status"), "POST /v1/llm/summarise": body("summary"), "POST /v1/llm/summarise/review": body("review"),
  "GET /v1/llm/eval/method": body("method"), "GET /v1/llm/eval/sets": body("sets"), "GET /v1/llm/eval/sets/1": body("set"), "GET /v1/llm/eval/runs": body("runs"), "GET /v1/llm/eval/runs/1": body("run"), "GET /v1/llm/eval/results/1": body("result"), "GET /v1/llm/eval/compare": body("compare"),
  "GET /v1/llm/train/examples": body("examples"), "GET /v1/integration/cnr/status": body("cnr"), "GET /v1/sync/surveillance": body("surv"), "GET /v1/sync/training": body("training"),
};
type Seen = { method: string; path: string; body: string | null }[];
const all = (asked: Seen, path: string) => asked.filter((a) => a.method === "POST" && a.path === path).map((a) => JSON.parse(a.body ?? "null"));

test("ask: an answer leads to its source, and the next question carries the talk", async ({ page }) => {
  const asked = await open(page, "#ask", MORE);
  const box = page.getByLabel("Your question, with no names or contact details");
  await box.fill("What is SAM?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await page.getByRole("button", { name: "Show source 2" }).click();
  await expect(page.locator("#source-1-2")).toBeFocused();
  await box.fill("And its cut-off?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("has sources")).toHaveCount(2);
  const [first, second] = all(asked, "/v1/llm/ask");
  expect(first).toEqual({ question: "What is SAM?", context: "both", top_k: 6, history: [], identifiers: "reject" });
  expect(second.history).toEqual([{ role: "user", text: "What is SAM?" }, { role: "assistant", text: SAID.ask.answer }]);
  expect(await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]))).not.toContain("SAM");
});

test("ask: a refusal says why, and is not carried on as an answer", async ({ page }) => {
  const asked = await open(page, "#ask", { ...MORE, "POST /v1/llm/ask": { status: 422, body: SAID.ask_refused } });
  const box = page.getByLabel("Your question, with no names or contact details");
  for (const question of ["Does this child have kwashiorkor?", "Why not?"]) { await box.fill(question); await box.press("Control+Enter"); await expect(page.getByRole("button", { name: "Ask", exact: true })).toBeEnabled(); }
  await expect(page.getByText(SAID.ask_refused.detail)).toHaveCount(2);
  expect(all(asked, "/v1/llm/ask")[1].history).toEqual([{ role: "user", text: "Does this child have kwashiorkor?" }]);
});

test("ask: what was hidden is shown as it was sent, and passages come alone", async ({ page }) => {
  await open(page, "#ask", { ...MORE, "POST /v1/llm/ask": body("ask_masked") });
  const box = page.getByLabel("Your question, with no names or contact details");
  await box.fill("x");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText(SAID.ask_masked.masked_question)).toBeVisible();
  await page.getByLabel("Give me").selectOption("retrieve");
  await box.fill("y");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("2 passages")).toBeVisible();
});

test("a note: the summary can be copied only after it was checked", async ({ page }) => {
  const asked = await open(page, "#summarise", MORE);
  await page.getByLabel("Note, without names, numbers or addresses of people").fill("Child, MUAC 112 mm.");
  await page.getByRole("button", { name: "Read the note" }).click();
  await expect(page.getByText("1 sentence was thrown away for: a number that is not in the note")).toBeVisible();
  await expect(page.getByRole("button", { name: "Copy it" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Accept", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Show fact F1" }).first().click();
  await expect(page.locator("#fact-F1")).toBeFocused();
  for (const line of SAID.summary.review.checklist.slice(0, 2)) await page.getByRole("checkbox", { name: line }).check();
  await page.getByRole("button", { name: "Accept", exact: true }).click();
  await expect(page.getByRole("button", { name: "Copy it" })).toBeVisible();
  await expect(page.getByLabel("The summary")).toHaveValue(SAID.summary.summary.text);
  expect(all(asked, "/v1/llm/summarise/review")).toEqual([{ request_id: SAID.summary.request_id, decision: "accepted", facts_checked: true, numbers_checked: true }]);
});

test("a note: rejected, it can't be copied", async ({ page }) => {
  await open(page, "#summarise", MORE);
  await page.getByLabel("Note, without names, numbers or addresses of people").fill("x");
  await page.getByRole("button", { name: "Read the note" }).click();
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText(SAID.review.detail)).toBeVisible();
  await expect(page.getByRole("button", { name: "Copy it" })).toHaveCount(0);
});

test("a note: with no model set up, the facts still work", async ({ page }) => {
  const off = structuredClone(SAID.sum_status);
  Object.assign(off.summarisation, { ready: false, problem: "GROQ is not set." });
  const asked = await open(page, "#summarise", { ...MORE, "GET /v1/llm/summarise/status": { body: off }, "POST /v1/llm/summarise": body("facts_only") });
  await expect(page.getByText("No model is set up to write one: GROQ is not set.")).toBeVisible();
  await page.getByLabel("Note, without names, numbers or addresses of people").fill("x");
  await page.getByRole("button", { name: "Read the note" }).click();
  await expect(page.getByText("Only the facts were asked for.")).toBeVisible();
  expect(all(asked, "/v1/llm/summarise")).toEqual([{ note: "x", identifiers: "reject", use_model: false, model: null, provider: "groq" }]);
});

test("answer tests: one question, and many at once", async ({ page }) => {
  const asked = await open(page, "#trials/set-1", { ...MORE, "POST /v1/llm/eval/sets/1/questions": { status: 201, body: {} } });
  await page.getByLabel("Question, with no names or contact details").fill("Which cut-off?");
  await page.getByLabel("Sources it should find, one a line").fill("Guidelines\n\nWHO ");
  await page.getByRole("button", { name: "Add it" }).click();
  await expect(page.getByLabel("Question, with no names or contact details")).toHaveValue("");
  await page.getByText("Add many at once").click();
  await page.getByLabel("question | source; source | fact; fact").fill("A? | one; two | 115 mm\n\nB? | refuse");
  await page.getByRole("button", { name: "Add them" }).click();
  await expect.poll(() => all(asked, "/v1/llm/eval/sets/1/questions")).toEqual([
    { questions: [{ question: "Which cut-off?", context: "both", split: "dev", should_refuse: false, expected_sources: ["Guidelines", "WHO"], expected_facts: [] }] },
    { questions: [{ question: "A?", expected_sources: ["one", "two"], expected_facts: ["115 mm"] }, { question: "B?", should_refuse: true }] }]);
});

test("answer tests: a run says what it can't show, and appears by itself", async ({ page }) => {
  const asked = await open(page, "#trials/set-1", { ...MORE, "POST /v1/llm/eval/sets/1/runs": { status: 202, body: { id: 1 } }, "GET /v1/llm/eval/runs/1": { body: { ...SAID.run, status: "running", results: [] } } });
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Still asking.")).toBeVisible();
  await page.route("**/lab/api/v1/llm/eval/runs/1", (r) => r.fulfill({ json: SAID.run }));
  await expect(page.getByRole("link", { name: SAID.run.results[0].question })).toBeVisible();
  for (const reason of SAID.run.summary.readiness.reasons) await expect(page.getByText(reason)).toBeVisible();
  expect(all(asked, "/v1/llm/eval/sets/1/runs")).toEqual([{ split: "dev", top_k: 5, model: null }]);
});

test("answer tests: a question that must be refused but was answered is marked bad", async ({ page }) => {
  const run = structuredClone(SAID.run);
  run.results.find((r: { should_refuse: boolean }) => r.should_refuse).outcome = "answered";
  await open(page, "#trials/run-1", { ...MORE, "GET /v1/llm/eval/runs/1": { body: run } });
  await expect(page.locator(".entry", { hasText: "It must be refused." }).locator(".pill--bad")).toHaveText("answered");
});

test("answer tests: a rating is chosen, never assumed", async ({ page }) => {
  const asked = await open(page, "#trials/answer-1", { ...MORE, "GET /v1/llm/eval/results/1": { body: { ...SAID.result, ratings: [] } }, "POST /v1/llm/eval/results/1/rating": { body: {} } });
  await page.getByRole("button", { name: "Save" }).click();
  expect(all(asked, "/v1/llm/eval/results/1/rating")).toEqual([]);
  await page.getByLabel("How right is it?").selectOption("4");
  await page.getByRole("checkbox", { name: SAID.result.rating_scale.safe }).check();
  await page.getByRole("button", { name: "Save" }).click();
  await expect.poll(() => all(asked, "/v1/llm/eval/results/1/rating")).toEqual([{ accuracy: 4, supported: false, safe: true, comment: "" }]);
});

test("answer tests: the newer run is the one that might replace the older", async ({ page }) => {
  const asked = await open(page, "#trials/runs", MORE);
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByText("Do not replace the first with the second on this.")).toBeVisible();
  expect(Object.fromEntries(asked.find((a) => a.path.endsWith("/compare"))!.query)).toEqual({ a: "1", b: "2" });
});

test("examples: passages are split, and only approved ones can be taken", async ({ page }) => {
  const asked = await open(page, "#examples", { ...MORE, "POST /v1/llm/train/examples": { status: 201, body: {} }, "GET /v1/llm/train/export": { body: {} } });
  await expect(page.getByRole("button", { name: "Get validation examples (0)" })).toBeDisabled();
  const kept = page.waitForEvent("download");
  await page.getByRole("button", { name: "Get training examples (1)" }).click();
  expect((await kept).suggestedFilename()).toBe("cnr-train.jsonl");
  await expect(page.getByText(/SHA-256 is [0-9a-f]{64}/)).toBeVisible();
  await page.getByLabel("Question, about knowledge and never a patient").fill("What is MUAC?");
  await page.getByLabel("Passages the answer is written from").fill("One.\n---\nTwo.");
  await page.getByLabel("Answer, citing the passages as [1], [2]").fill("An arm measure [1].");
  await page.getByRole("button", { name: "Add it" }).click();
  await expect.poll(() => all(asked, "/v1/llm/train/examples")).toEqual([{ examples: [{ question: "What is MUAC?", passages: ["One.", "Two."], answer: "An arm measure [1].", split: "train" }] }]);
});

test("registry link: a sync runs when asked, in UTC told as Malawi time", async ({ page }) => {
  const last = { ...SAID.surv.last_run, finished_at: "2027-01-01T10:00:00.123" }; // no Z, as the laboratory sends it
  const asked = await open(page, "#link", { ...MORE, "GET /v1/sync/surveillance": { body: { ...SAID.surv, last_run: last } }, "POST /v1/sync/surveillance/run": { status: 202, body: {} } });
  await expect(page.getByText("Last run: completed, 1 Jan 2027, 12:00, started by an admin.")).toBeVisible();
  await page.route("**/lab/api/v1/sync/surveillance", (r) => r.fulfill({ json: { ...SAID.surv, running: true } }));
  await page.getByRole("button", { name: "Run now: Surveillance counts" }).click();
  await expect(page.getByRole("button", { name: "Run now: Surveillance counts" })).toBeDisabled();
  await expect(page.getByText("Running now.")).toBeVisible();
  expect(asked.some((a) => a.path === "/v1/sync/surveillance/run")).toBe(true);
  await page.getByRole("button", { name: "Try to reach it" }).click();
  await expect(page.getByText(/It answered in \d+ ms/)).toBeVisible();
});

for (const name of ["ask", "summarise", "trials", "trials/set-1", "trials/runs", "trials/run-1", "trials/answer-1", "examples", "link"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await open(page, `#${name}`, MORE);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText("Loading")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
  });
}
