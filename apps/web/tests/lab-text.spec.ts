import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { ALL, open, type Answer } from "./lab/lab";

/** What the laboratory itself answered when it was given made-up data. */
const SAID = JSON.parse(readFileSync(new URL("./lab/text-answers.json", import.meta.url), "utf8"));
const body = (name: string): Answer => ({ body: SAID[name] });
const MORE: Record<string, Answer> = {
  "GET /v1/nlp/info": body("info"), "GET /v1/nlp/lexicon": body("lexicon"), "GET /v1/nlp/benchmark": body("benchmark"), "POST /v1/nlp/analyze": body("analyze"),
  "GET /v1/nlp/corpora": body("corpora"), "GET /v1/nlp/corpora/1": body("corpus"), "GET /v1/nlp/corpora/format": body("format"), "GET /v1/nlp/training/limits": body("limits"),
  "GET /v1/nlp/training": body("runs"), "GET /v1/nlp/training/1": body("run"), "GET /v1/nlp/training/2": body("run_classify"), "GET /v1/nlp/models": body("models"), "GET /v1/nlp/models/1": body("model_review"),
  "GET /v1/cm/info": body("cm_info"), "GET /v1/cm/corpora": body("cm_corpora"), "GET /v1/cm/corpora/1": body("cm_corpus"), "GET /v1/cm/corpora/1/quality": body("cm_quality"), "GET /v1/cm/corpora/1/records": body("cm_records"),
  "GET /v1/cm/corpora/3": body("cm_corpus_ok"), "GET /v1/cm/corpora/3/quality": body("cm_quality_ok"), "GET /v1/cm/corpora/3/records": body("cm_records"),
  "GET /v1/cm/masters": body("cm_masters"), "GET /v1/cm/masters/1": body("cm_master"),
};
const upload = (name: string) => ({ name, mimeType: "application/json", buffer: Buffer.from("{}") });
const sent = (asked: { method: string; path: string; body: string | null }[], path: string, method = "POST") => JSON.parse(asked.find((a) => a.method === method && a.path === path)?.body ?? "null");

test("a text: what it found, and what identifies a person stays hidden", async ({ page }) => {
  const text = "A 14 month old child had severe acute malnutrition. MUAC 10.8 cm. No fever. Mwana sakudya nsima. Call 0991234567. Possible anaemia.";
  const asked = await open(page, "#nlp", MORE);
  await page.getByLabel("Text without names or numbers of people").fill(text);
  await page.getByRole("button", { name: "Read it" }).click();
  await expect(page.getByText("It identifies a person")).toBeVisible();
  const marked = page.locator(".marked");
  await expect(marked).toContainText("nsima food");
  await expect(marked).toContainText("fever symptom, negated");
  await expect(marked).not.toContainText("0991234567");
  await expect(page.getByText("Conditions in doubt")).toBeVisible();
  expect(sent(asked, "/v1/nlp/analyze")).toEqual({ texts: [text], identifiers: "mask" });
  expect(await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]))).not.toContain("nsima");
});

test("marked texts: a file with people in it is refused, with the reasons", async ({ page }) => {
  const asked = await open(page, "#corpora", { ...MORE, "POST /v1/nlp/corpora/inspect": body("inspect_bad") });
  await page.getByLabel("Marked file").setInputFiles(upload("bad.jsonl"));
  await page.getByRole("button", { name: "Look at the file" }).click();
  await expect(page.getByText("It names or numbers people")).toBeVisible();
  await expect(page.getByText(SAID.inspect_bad.errors[0])).toBeVisible();
  await expect(page.getByRole("button", { name: "Store it" })).toHaveCount(0);
  expect(asked.filter((a) => a.method === "POST").map((a) => a.path)).toEqual(["/v1/nlp/corpora/inspect"]);
});

test("marked texts: a good file is looked at, then stored with its approval", async ({ page }) => {
  const asked = await open(page, "#corpora", { ...MORE, "POST /v1/nlp/corpora/inspect": body("inspect"), "POST /v1/nlp/corpora": { status: 201, body: { id: 1 } } });
  await page.getByLabel("Marked file").setInputFiles(upload("good.jsonl"));
  await page.getByRole("button", { name: "Look at the file" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Made-up meals");
  await page.getByLabel("Approval reference").fill("Made-up data");
  await page.getByRole("button", { name: "Store it" }).click();
  await expect(page).toHaveURL(/#corpora\/1$/);
  const form = asked.find((a) => a.method === "POST" && a.path === "/v1/nlp/corpora")?.body ?? "";
  for (const part of ["good.jsonl", "Made-up meals", "Made-up data"]) expect(form).toContain(part);
});

test("marked texts: a first guess is a file to keep", async ({ page }) => {
  await open(page, "#corpora", MORE);
  await page.route("**/lab/api/v1/nlp/corpora/prelabel", (r) => r.fulfill({ contentType: "text/csv", body: "text,notes\n[PHONE],identifiers removed: PHONE\n" }));
  await page.getByLabel("Text or document").setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  const kept = page.waitForEvent("download");
  await page.getByRole("button", { name: "Get a first guess" }).click();
  expect((await kept).suggestedFilename()).toBe("cnr-nlp-prelabel.csv");
  await expect(page.getByText("replaced in 1 line")).toBeVisible();
});

test("training: a language model is not sent the settings of an entity model", async ({ page }) => {
  const asked = await open(page, "#corpora/1", { ...MORE, "POST /v1/nlp/training": { status: 201, body: { id: 1 } } });
  await page.getByLabel("Learn to").selectOption("langid");
  await page.getByRole("button", { name: "Start training" }).click();
  await expect(page.getByRole("heading", { name: "Training run 1" })).toBeVisible();
  expect(sent(asked, "/v1/nlp/training")).toEqual({ task: "langid", corpus_id: 1, version: 1, trial: false, test_size: 0.2, val_size: 0.1, seed: 1 });
});

test("a training run: beside the rules, and a trial can't be registered", async ({ page }) => {
  await open(page, "#corpora/run-1", MORE);
  await expect(page.getByText("The gap in F1 is +0.231, on 56 things to find.")).toBeVisible();
  await expect(page.getByText("Register it as a model version")).toBeVisible();
  await page.goto("/lab/#corpora/run-2");
  await expect(page.getByText("Only tried out.")).toBeVisible();
  await expect(page.getByText("Register it as a model version")).toHaveCount(0);
});

test("a text model: a language that was not tested can't be approved", async ({ page }) => {
  const model = structuredClone(SAID.model_review);
  Object.assign(model.language_review.ny, { blocking: true, flags: ["No Chichewa text was in the test."] });
  const asked = await open(page, "#corpora/model-1", { ...MORE, "GET /v1/nlp/models/1": { body: model }, "POST /v1/nlp/models/1/approve": { body: {} } });
  await expect(page.getByText("No Chichewa text was in the test.")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "Chichewa, not tested" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Approve" })).toBeDisabled();
  await page.getByRole("checkbox", { name: "English" }).check();
  await page.getByLabel("Evidence of validation").fill("Made-up report 1");
  await page.getByLabel("What you checked").fill("Every label, in English only.");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect.poll(() => sent(asked, "/v1/nlp/models/1/approve")).toEqual({ approved_languages: ["en"], clinical_validation_ref: "Made-up report 1", review_notes: "Every label, in English only.", acknowledge_warnings: false });
});

test("a corpus: what stands in the way of a review, and repeats removed", async ({ page }) => {
  const asked = await open(page, "#builder/c1", { ...MORE, "POST /v1/cm/corpora/1/resolve-duplicates": { body: {} } });
  for (const b of SAID.cm_quality.blockers) await expect(page.getByText(b)).toBeVisible();
  await expect(page.getByRole("button", { name: "Submit for review" })).toBeDisabled();
  await page.getByRole("button", { name: "Keep the best copy of each" }).click();
  await expect.poll(() => asked.some((a) => a.path.endsWith("/resolve-duplicates"))).toBe(true);
});

test("a corpus: a file with people in it is refused when it is added", async ({ page }) => {
  await open(page, "#builder/c1", { ...MORE, "POST /v1/cm/corpora/1/inspect": body("cm_inspect"), "POST /v1/cm/corpora/1/uploads": { status: 422, body: SAID.cm_refused } });
  await page.getByLabel("File", { exact: true }).setInputFiles(upload("t.jsonl"));
  await page.getByRole("button", { name: "Look at the file" }).click();
  await page.getByRole("button", { name: "Add it" }).click();
  await expect(page.getByText("It names or numbers people")).toBeVisible();
});

test("marking a text: every whole word, counted as the laboratory counts", async ({ page }) => {
  const records = structuredClone(SAID.cm_records);
  records.records[0].text = "😀 Beans and beanstalks, then beans."; // the face is one character there, and two here
  const asked = await open(page, "#builder/c1", { ...MORE, "GET /v1/cm/corpora/1/records": { body: records }, "PATCH /v1/cm/corpora/1/records/31": { body: {} } });
  await page.getByRole("button", { name: "Mark text 31" }).click();
  const form = page.getByRole("form", { name: "Mark text 31" });
  await form.getByLabel("Mark it as").selectOption("FOOD");
  await form.getByLabel("Word or phrase").fill("beans");
  await form.getByLabel("Word or phrase").press("Enter");
  await expect(form.getByRole("listitem")).toHaveCount(2);
  await form.getByLabel("Kind of text").selectOption("dietary_record");
  await form.getByRole("button", { name: "Save", exact: true }).click();
  await expect(form).toHaveCount(0);
  expect(sent(asked, "/v1/cm/corpora/1/records/31", "PATCH")).toEqual({ status: "annotated", lang: "en", category: "dietary_record", entities: [{ start: 2, end: 7, label: "FOOD" }, { start: 29, end: 34, label: "FOOD" }] });
});

test("marking a text: what nobody looked at stays unsaid", async ({ page }) => {
  const asked = await open(page, "#builder/c1", { ...MORE, "PATCH /v1/cm/corpora/1/records/31": { body: {} } });
  await page.getByRole("button", { name: "Mark text 31" }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect.poll(() => sent(asked, "/v1/cm/corpora/1/records/31", "PATCH")).toEqual({ status: "annotated", lang: "en" });
});

test("a corpus in review: a data scientist waits, a reviewer decides", async ({ page }) => {
  const answers = { ...MORE, "GET /v1/cm/corpora/3": body("cm_in_review"), "POST /v1/cm/corpora/3/approve": { status: 403, body: { detail: "Somebody else must approve it." } } };
  await open(page, "#builder/c3", { ...answers, "GET /v1/me": { body: { name: "D", role: "data_scientist", permissions: ALL.filter((p) => !p.startsWith("approve:")) } } });
  await expect(page.getByText("Waiting for a clinical reviewer.")).toBeVisible();
  await page.unrouteAll();
  const asked = await open(page, "?again#builder/c3", answers);
  await page.getByLabel("What was checked, and by whom").fill("Made-up check");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Somebody else must approve it.")).toBeVisible();
  expect(asked.some((a) => a.path.endsWith("/approve"))).toBe(true);
});

test("merging: the order of ticking is the order of trust, and it can be tried first", async ({ page }) => {
  const ready = SAID.cm_approved;
  const asked = await open(page, "#builder/masters", { ...MORE, "GET /v1/cm/corpora": { body: ready }, "POST /v1/cm/masters/preview": body("cm_preview_drop_conflicts"), "POST /v1/cm/masters": { status: 409, body: SAID.cm_preview_refuse } });
  await page.getByRole("checkbox", { name: new RegExp(ready[1].name) }).check();
  await page.getByRole("checkbox", { name: new RegExp(ready[0].name) }).check();
  await expect(page.getByText(`1. ${ready[1].name}`)).toBeVisible();
  await page.getByRole("button", { name: "Try it first" }).click();
  await expect(page.getByText("6 texts left out")).toBeVisible();
  expect(sent(asked, "/v1/cm/masters/preview")).toEqual({ name: "cnr-nutrition-master", corpus_ids: [ready[1].id, ready[0].id], on_conflict: "drop_conflicts", note: null });
  await page.getByRole("button", { name: "Build it" }).click();
  await expect(page.getByRole("region", { name: "Texts marked differently" })).toBeVisible(); // why it was refused
});

test("a master dataset: the split for one task, and the file", async ({ page }) => {
  const asked = await open(page, "#builder/m1", { ...MORE, "GET /v1/cm/masters/1/tasks/ner/summary": body("cm_summary"), "GET /v1/cm/masters/1/tasks/ner/export": { body: {} } });
  await page.getByRole("button", { name: "See the split" }).click();
  await expect(page.getByText("By class: Chichewa 22, English 10.")).toBeVisible();
  const kept = page.waitForEvent("download");
  await page.getByRole("form", { name: "Get it for one task" }).getByRole("button", { name: "Download" }).click();
  expect((await kept).suggestedFilename()).toBe("made-up-v1-ner.jsonl");
  const q = asked.find((a) => a.path.endsWith("/export"))?.query;
  expect(Object.fromEntries(q!)).toEqual({ format: "jsonl", test_size: "0.1", val_size: "0.1", seed: "42", include_mixed: "false" });
});

for (const name of ["nlp", "corpora", "corpora/1", "corpora/runs", "corpora/run-1", "corpora/run-2", "corpora/models", "corpora/model-1", "builder", "builder/c1", "builder/c3", "builder/masters", "builder/m1"]) {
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
